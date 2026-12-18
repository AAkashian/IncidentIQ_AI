"""Database MCP server. Run with ``python -m mcp_servers.database``."""

import json

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as error:  # pragma: no cover - depends on optional MCP extra
    raise RuntimeError("Install the MCP Python SDK with: python -m pip install -r requirements.txt") from error

from investigation_tools import execute_tool
from mcp_servers.common import run


mcp = FastMCP(
    "IncidentIQ Database",
    instructions="Read-only PostgreSQL and SQLAlchemy pool evidence. SQL literals are redacted in slow-query output.",
)


@mcp.tool()
def get_database_metrics() -> dict:
    """Read SQLAlchemy pool use and PostgreSQL connection counts."""
    return execute_tool("get_database_metrics", {})


@mcp.tool()
def get_slow_queries(min_duration_seconds: float = 0.1, limit: int = 20) -> dict:
    """Find active slow PostgreSQL statements with SQL string and number literals redacted."""
    return execute_tool("get_slow_queries", locals())


@mcp.resource("incidentiq://database/pool")
def database_pool_resource() -> str:
    """A read-only snapshot of SQLAlchemy pool and PostgreSQL connection metrics."""
    return json.dumps(execute_tool("get_database_metrics", {}), default=str)


@mcp.prompt()
def investigate_database(context: str) -> str:
    """Build a prompt for evidence-led database incident analysis."""
    return (
        "Analyze PostgreSQL and connection-pool evidence. Explain what each metric supports, "
        "what is still unknown, and cite the returned query duration and wait events. Do not suggest writes.\n\n"
        f"Incident context:\n{context}"
    )


if __name__ == "__main__":
    run(mcp, default_port=8102)
