"""Shared launcher for the three standalone MCP servers."""

import argparse
import os


def run(mcp_server, *, default_port: int) -> None:
    parser = argparse.ArgumentParser(description="Run an IncidentIQ MCP server.")
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--host", default=os.getenv("MCP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", str(default_port))))
    args = parser.parse_args()
    if args.transport == "stdio":
        mcp_server.run(transport="stdio")
    else:
        mcp_server.run(
            transport="streamable-http",
            host=args.host,
            port=args.port,
            stateless_http=True,
        )
