"""REST endpoints for investigation lifecycle and human approval."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

import incident_store
from security import get_current_user, require_roles
from observability import observe


router = APIRouter(tags=["incident investigations"])


class IncidentCreate(BaseModel):
    incident_id: str | None = Field(default=None, max_length=80)
    service: str = Field(default="payments", min_length=1, max_length=64)
    description: str = Field(min_length=5, max_length=4000)
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    started_at: datetime | None = None


class ApprovalRequest(BaseModel):
    reviewer: str | None = Field(default=None, max_length=120)
    comment: str = Field(default="", max_length=1000)


class RemediationRequest(BaseModel):
    action_id: str = Field(min_length=1, max_length=80)
    acknowledge_local_action: bool = False


def _get_or_404(incident_id: str) -> dict:
    incident = incident_store.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return incident


@router.post("/incidents", status_code=201)
async def create_incident(body: IncidentCreate):
    incident_id = body.incident_id or f"INC-{uuid4().hex[:8].upper()}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", incident_id):
        raise HTTPException(status_code=422, detail="incident_id may contain letters, numbers, underscores, and dashes.")
    if body.service != "payments":
        raise HTTPException(status_code=422, detail="Only the local 'payments' service is registered.")
    started_at = body.started_at
    if started_at:
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        started_at = started_at.astimezone(timezone.utc)
        if started_at > datetime.now(timezone.utc):
            raise HTTPException(status_code=422, detail="started_at cannot be in the future.")
    try:
        incident = incident_store.create_incident({
            "incident_id": incident_id,
            "service": body.service,
            "description": body.description,
            "priority": body.priority,
            "started_at": started_at.isoformat() if started_at else None,
        })
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            raise HTTPException(status_code=409, detail="An incident with this ID already exists.") from error
        raise HTTPException(status_code=503, detail="Incident storage is unavailable.") from error
    return incident


@router.get("/incidents")
async def list_incidents(limit: int = Query(default=50, ge=1, le=200)):
    return {"incidents": incident_store.list_incidents(limit)}


@router.get("/incidents/{incident_id}")
async def get_incident(incident_id: str):
    incident = _get_or_404(incident_id)
    incident["audit"] = incident_store.audit_events(incident_id)
    return incident


_active_runs: set[str] = set()
_recovery_tasks: set[asyncio.Task] = set()


async def _run_investigation_background(incident_id: str) -> None:
    if incident_id in _active_runs:
        return
    incident = incident_store.get_incident(incident_id)
    if not incident or incident.get("status") not in {"queued", "investigating"}:
        return
    if incident.get("status") == "queued":
        if not incident_store.transition_status(incident_id, ["queued"], "investigating"):
            return
    _active_runs.add(incident_id)
    incident_store.add_audit_event(incident_id, "investigation_started", "system", {"status": "investigating"})
    try:
        from workflow import run_investigation

        async def persist_progress(node_name: str, update: dict):
            current = incident_store.get_incident(incident_id) or {}
            timeline = list(current.get("timeline") or [])
            entries = update.get("timeline", []) if isinstance(update.get("timeline"), list) else []
            for entry in entries:
                if entry not in timeline:
                    timeline.append(entry)
                    incident_store.add_audit_event(
                        incident_id,
                        "agent_stage",
                        "system",
                        {"stage": entry.get("stage", node_name), "status": entry.get("status"), "elapsed_ms": entry.get("elapsed_ms")},
                    )
            next_status = update.get("status", current.get("status", "investigating"))
            if next_status == "awaiting_approval":
                next_status = "investigating"
            incident_store.update_incident(
                incident_id,
                status=next_status,
                plan=update.get("plan"),
                report=update.get("report"),
                timeline=timeline if entries else None,
            )

        with observe("incident_investigation", incident_id=incident_id, service=incident.get("service", "unknown")) as span:
            result = await asyncio.wait_for(
                run_investigation({
                    "incident_id": incident_id,
                    "service": incident["service"],
                    "description": incident["description"],
                    "priority": incident["priority"],
                    "started_at": incident["started_at"],
                }, progress_callback=persist_progress),
                timeout=180,
            )
            span.update(status=result.get("status", "failed"))
        updated = incident_store.update_incident(
            incident_id,
            status=result.get("status", "failed"),
            plan=result.get("plan"),
            report=result.get("report"),
            timeline=result.get("timeline", []),
        )
        incident_store.add_audit_event(
            incident_id,
            "investigation_completed",
            "system",
            {"status": result.get("status"), "plan": result.get("plan"), "interrupt": result.get("interrupt", [])},
        )
        if updated and updated.get("report"):
            try:
                from knowledge_base import ingest_document

                report = updated["report"]
                text = "\n".join([
                    f"Incident {incident_id}",
                    f"Service: {updated.get('service')}",
                    f"Description: {updated.get('description')}",
                    f"Summary: {report.get('summary', '')}",
                    f"Root cause: {(report.get('root_cause') or {}).get('cause', '')}",
                ])
                await asyncio.to_thread(ingest_document, source_id=f"incident:{incident_id}", title=f"Historical incident {incident_id}", text=text, metadata={"document_type": "historical_incident", "incident_id": incident_id, "service": updated.get("service", "unknown"), "created_at": updated.get("created_at", "")})
            except Exception:
                pass
    except asyncio.TimeoutError:
        incident_store.update_incident(incident_id, status="failed")
        incident_store.add_audit_event(incident_id, "investigation_failed", "system", {"error": "workflow_timeout"})
    except Exception as error:
        incident_store.update_incident(incident_id, status="failed")
        incident_store.add_audit_event(incident_id, "investigation_failed", "system", {"error_type": type(error).__name__})
    finally:
        _active_runs.discard(incident_id)


async def recover_pending_investigations() -> None:
    """Resume queued/running records after startup using the existing graph checkpoint."""
    for incident in incident_store.active_incidents():
        incident_id = incident.get("incident_id")
        if incident_id:
            task = asyncio.create_task(_run_investigation_background(incident_id))
            _recovery_tasks.add(task)
            task.add_done_callback(_recovery_tasks.discard)


@router.post("/incidents/{incident_id}/investigate", status_code=202)
async def investigate_incident(incident_id: str, background_tasks: BackgroundTasks):
    incident = _get_or_404(incident_id)
    if incident["status"] != "created":
        raise HTTPException(status_code=409, detail="This incident already has an investigation. Create a new incident to start a separate checkpointed run.")
    if not incident_store.transition_status(incident_id, ["created"], "queued"):
        raise HTTPException(status_code=409, detail="Another request already queued this incident.")
    incident_store.add_audit_event(incident_id, "investigation_queued", "system", {"status": "queued"})
    background_tasks.add_task(_run_investigation_background, incident_id)
    return {**incident_store.get_incident(incident_id), "message": "Investigation queued. Follow the event stream for updates."}


async def _resolve_approval(incident_id: str, body: ApprovalRequest, *, approved: bool, actor: str):
    incident = _get_or_404(incident_id)
    if incident["status"] != "awaiting_approval":
        raise HTTPException(status_code=409, detail="This incident is not waiting for an approval decision.")
    try:
        from workflow import resume_investigation

        result = await resume_investigation(
            incident_id,
            approved=approved,
            reviewer=actor,
            comment=body.comment,
        )
    except (ImportError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Approval checkpoint could not resume ({type(error).__name__}).") from error

    status = result.get("status", "failed")
    updated = incident_store.update_incident(
        incident_id,
        status=status,
        report=result.get("report"),
        timeline=result.get("timeline", incident.get("timeline") or []),
    )
    incident_store.add_audit_event(
        incident_id,
        "approved" if approved else "rejected",
        actor,
        {"comment": body.comment, "status": status},
    )
    return updated or result


@router.post("/incidents/{incident_id}/approve")
async def approve_incident(incident_id: str, body: ApprovalRequest, user: dict[str, str] = Depends(require_roles("oncall", "admin"))):
    return await _resolve_approval(incident_id, body, approved=True, actor=user["username"])


@router.post("/incidents/{incident_id}/reject")
async def reject_incident(incident_id: str, body: ApprovalRequest, user: dict[str, str] = Depends(require_roles("oncall", "admin"))):
    return await _resolve_approval(incident_id, body, approved=False, actor=user["username"])


@router.get("/incidents/{incident_id}/stream")
async def stream_incident(incident_id: str, request: Request, after_id: int = Query(default=0, ge=0)):
    _get_or_404(incident_id)

    async def events():
        cursor = after_id
        last_snapshot = None
        deadline = asyncio.get_running_loop().time() + 1800
        while asyncio.get_running_loop().time() < deadline:
            if await request.is_disconnected():
                break
            incident = incident_store.get_incident(incident_id)
            if incident is None:
                break
            audit = incident_store.audit_events(incident_id, after_id=cursor)
            for item in audit:
                cursor = max(cursor, int(item.get("audit_id", cursor)))
                yield f"id: {cursor}\nevent: audit\ndata: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
            snapshot = {key: incident.get(key) for key in ("status", "plan", "report", "timeline", "updated_at")}
            if snapshot != last_snapshot:
                last_snapshot = snapshot
                yield f"event: incident\ndata: {json.dumps(snapshot, ensure_ascii=False, default=str)}\n\n"
            if incident.get("status") in {"awaiting_approval", "approved", "rejected", "resolved", "failed"}:
                break
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/incidents/{incident_id}/remediate")
async def remediate_incident(
    incident_id: str,
    body: RemediationRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    user: dict[str, str] = Depends(require_roles("oncall", "admin")),
):
    incident = _get_or_404(incident_id)
    if incident.get("status") != "approved":
        raise HTTPException(status_code=409, detail="The incident must be human-approved before remediation.")
    if not body.acknowledge_local_action:
        raise HTTPException(status_code=422, detail="Set acknowledge_local_action=true to confirm this local simulator change.")
    approved = [item.get("action_id") for item in (incident.get("report") or {}).get("recommended_actions", [])]
    if body.action_id not in approved:
        raise HTTPException(status_code=403, detail="The action was not recommended in the approved incident report.")
    row = incident_store.claim_remediation(incident_id, idempotency_key, body.action_id)
    if not row.get("newly_claimed"):
        if row.get("action_id") != body.action_id:
            raise HTTPException(status_code=409, detail="This idempotency key is already bound to another action.")
        if row.get("result"):
            return row["result"]
        raise HTTPException(status_code=409, detail="This idempotency key is already being processed or was used for a different action.")
    incident_store.add_audit_event(incident_id, "remediation_started", user["username"], {"action_id": body.action_id, "idempotency_key": idempotency_key})
    from remediation import execute_approved_action

    try:
        with observe("remediation_execution", incident_id=incident_id, action_id=body.action_id, actor=user["username"]) as span:
            result = await execute_approved_action(body.action_id)
            span.update(ok=bool(result.get("ok")), rolled_back=bool(result.get("rolled_back", False)))
    except Exception as error:
        result = {"ok": False, "action_id": body.action_id, "error": f"Action execution failed ({type(error).__name__})."}
    incident_store.finish_remediation(incident_id, idempotency_key, "completed" if result.get("ok") else "failed", result)
    incident_store.add_audit_event(incident_id, "remediation_completed" if result.get("ok") else "remediation_failed", user["username"], result)
    if result.get("ok"):
        incident_store.update_incident(incident_id, status="resolved")
    return result


@router.get("/incidents/{incident_id}/report")
async def get_incident_report(incident_id: str):
    incident = _get_or_404(incident_id)
    if not incident.get("report"):
        raise HTTPException(status_code=409, detail="This incident does not have an investigation report yet.")
    return {
        "incident_id": incident_id,
        "status": incident["status"],
        "report": incident["report"],
    }
