"""Run one independent IncidentIQ specialist as an A2A 1.0 server."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Any

from investigation_tools import execute_tool


AGENTS = {
    "logs": {
        "name": "IncidentIQ Log Analysis Agent",
        "description": "Finds recurring errors and affected requests in IncidentIQ JSON logs.",
        "skill": "log-analysis",
        "tag": "logs",
        "port": 8201,
    },
    "database": {
        "name": "IncidentIQ Database Analysis Agent",
        "description": "Reads PostgreSQL connection, pool, and slow query evidence.",
        "skill": "database-analysis",
        "tag": "database",
        "port": 8202,
    },
    "github": {
        "name": "IncidentIQ GitHub Analysis Agent",
        "description": "Correlates read-only GitHub or local commits, changed files, and deployment metadata with an incident.",
        "skill": "change-analysis",
        "tag": "github",
        "port": 8203,
    },
    "monitoring": {
        "name": "IncidentIQ Monitoring Agent",
        "description": "Interprets service health, Prometheus error rates, and latency evidence.",
        "skill": "monitoring-analysis",
        "tag": "monitoring",
        "port": 8204,
    },
}


def _read_only_investigation(agent_name: str, message: str) -> dict[str, Any]:
    service = "payments"
    since = None
    until = datetime.now(timezone.utc).isoformat()
    try:
        context = json.loads(message)
        if isinstance(context, dict):
            if context.get("service") == "payments":
                service = context["service"]
            if context.get("started_at"):
                try:
                    started_at = datetime.fromisoformat(str(context["started_at"]).replace("Z", "+00:00"))
                    if started_at.tzinfo is None:
                        started_at = started_at.replace(tzinfo=timezone.utc)
                    since = started_at.astimezone(timezone.utc).isoformat()
                except ValueError:
                    pass
    except json.JSONDecodeError:
        pass

    if agent_name == "logs":
        findings = [
            execute_tool("search_logs", {"service": service, "since": since, "until": until, "limit": 200}),
            execute_tool("get_error_count", {"hours": 24, "service": service, "since": since, "until": until}),
        ]
    elif agent_name == "database":
        findings = [
            execute_tool("get_database_metrics", {}),
            execute_tool("get_slow_queries", {"min_duration_seconds": 0.1, "limit": 20}),
        ]
    elif agent_name == "github":
        commits_result = execute_tool("get_recent_commits", {"limit": 3})
        commits = commits_result.get("data", {}).get("commits", []) if commits_result.get("ok") else []
        findings = [commits_result]
        findings.extend(
            execute_tool("get_commit_changes", {"sha": commit["sha"]})
            for commit in commits[:3]
            if commit.get("sha")
        )
        findings.append(execute_tool("get_deployment_metadata", {"limit": 3}))
    else:
        findings = [
            execute_tool("get_service_health", {"service": service}),
            execute_tool("get_latency_metrics", {"window": "5m", "since": since, "until": until}),
        ]
    return {"agent": agent_name, "status": "completed", "findings": findings}


def create_agent_app(agent_name: str, *, host: str = "127.0.0.1", port: int | None = None):
    """Build an A2A agent application using the official A2A Python SDK."""
    if agent_name not in AGENTS:
        raise ValueError(f"Unknown agent '{agent_name}'. Choose one of: {', '.join(AGENTS)}")
    port = port or AGENTS[agent_name]["port"]
    agent_info = AGENTS[agent_name]
    public_url = os.getenv(
        f"INCIDENTIQ_A2A_{agent_name.upper()}_PUBLIC_URL",
        f"http://{host}:{port}",
    ).rstrip("/")
    rpc_url = f"{public_url}/a2a"

    try:
        from a2a.helpers import get_message_text, new_task_from_user_message, new_text_message, new_text_part
        from a2a.server.agent_execution import AgentExecutor, RequestContext
        from a2a.server.events import EventQueue
        from a2a.server.request_handlers import DefaultRequestHandler
        from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
        from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
        from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, TaskState
        from starlette.applications import Starlette
    except ImportError as error:  # pragma: no cover - depends on optional A2A extra
        raise RuntimeError(
            "The A2A Python SDK is not installed. Install the optional AI dependencies from requirements.txt."
        ) from error

    class InvestigationExecutor(AgentExecutor):
        async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
            task = context.current_task
            if task is None:
                task = new_task_from_user_message(context.message)
                await event_queue.enqueue_event(task)
            updater = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
            await updater.update_status(
                state=TaskState.TASK_STATE_WORKING,
                message=new_text_message(f"{agent_info['name']} is collecting read-only evidence."),
            )
            query = get_message_text(context.message)
            if not query or len(query) > 4000:
                raise ValueError("A text incident context of 1–4000 characters is required.")
            result = await asyncio.to_thread(_read_only_investigation, agent_name, query)
            artifact_text = json.dumps(result, ensure_ascii=False, default=str)
            await updater.add_artifact(
                name=f"{agent_name}_evidence",
                parts=[new_text_part(text=artifact_text, media_type="application/json")],
            )
            await updater.update_status(
                state=TaskState.TASK_STATE_COMPLETED,
                message=new_text_message("Read-only evidence collection completed."),
            )

        async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
            raise NotImplementedError("This read-only investigation task cannot be canceled after tool execution starts.")

    card = AgentCard(
        name=agent_info["name"],
        description=agent_info["description"],
        version="1.0.0",
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["application/json"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", url=rpc_url, protocol_version="1.0"),
            AgentInterface(protocol_binding="JSONRPC", url=rpc_url, protocol_version="0.3"),
        ],
        skills=[
            AgentSkill(
                id=agent_info["skill"],
                name=agent_info["name"].replace("IncidentIQ ", ""),
                description=agent_info["description"],
                tags=["incident-investigation", agent_info["tag"], "read-only"],
                examples=["Investigate the recent payments incident and return evidence."],
                input_modes=["text/plain", "application/json"],
                output_modes=["application/json"],
            )
        ],
    )
    handler = DefaultRequestHandler(
        agent_executor=InvestigationExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes = create_agent_card_routes(card)
    routes.extend(create_jsonrpc_routes(handler, rpc_url="/a2a", enable_v0_3_compat=True))
    return Starlette(routes=routes)


def main():
    parser = argparse.ArgumentParser(description="Run one IncidentIQ specialist A2A server.")
    parser.add_argument("agent", choices=tuple(AGENTS))
    parser.add_argument("--host", default=os.getenv("INCIDENTIQ_A2A_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    port = args.port or AGENTS[args.agent]["port"]
    try:
        import uvicorn
    except ImportError as error:
        raise RuntimeError("Install uvicorn from requirements.txt to run an A2A server.") from error
    uvicorn.run(create_agent_app(args.agent, host=args.host, port=port), host=args.host, port=port)


if __name__ == "__main__":
    main()
