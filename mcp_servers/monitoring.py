"""Monitoring MCP server. Run with ``python -m mcp_servers.monitoring``."""

import json
from datetime import datetime

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as error:  # pragma: no cover - depends on optional MCP extra
    raise RuntimeError("Install the MCP Python SDK with: python -m pip install -r requirements.txt") from error

from investigation_tools import execute_tool
from mcp_servers.common import run


mcp = FastMCP(
    "IncidentIQ Monitoring",
    instructions="Read-only application health and Prometheus time-series evidence.",
)


@mcp.tool()
def get_service_health(service: str = "payments") -> dict:
    """Check local payment process and PostgreSQL health."""
    return execute_tool("get_service_health", locals())


@mcp.tool()
def get_latency_metrics(
    window: str = "5m",
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict:
    """Read API request rate, error rate, P95/P99 latency, and pool utilization from Prometheus."""
    return execute_tool("get_latency_metrics", locals())


@mcp.resource("incidentiq://monitoring/latency")
def latency_resource() -> str:
    """A read-only five-minute latency and error-rate snapshot from Prometheus."""
    return json.dumps(execute_tool("get_latency_metrics", {"window": "5m"}), default=str)


@mcp.prompt()
def investigate_monitoring(context: str) -> str:
    """Build a prompt for correlating application health and historical metrics."""
    return (
        "Compare request rate, 5xx rate, P95/P99 latency, and database pool utilization. "
        "Describe the observed time window and distinguish a metric correlation from a proven cause.\n\n"
        f"Incident context:\n{context}"
    )


if __name__ == "__main__":
    run(mcp, default_port=8103)
