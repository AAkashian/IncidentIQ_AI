"""Small MCP client example for tool discovery and calls."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any


PROJECT_DIRECTORY = Path(__file__).resolve().parent
SERVER_MODULES = {"logs", "database", "monitoring"}


@asynccontextmanager
async def _connection(server: str, transport: str, url: str | None):
    try:
        from mcp import StdioServerParameters
        from mcp.client.stdio import stdio_client
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError as error:  # pragma: no cover - depends on optional MCP extra
        raise RuntimeError("Install the MCP Python SDK from requirements.txt.") from error

    if transport == "http":
        if not url:
            raise ValueError("--url is required for Streamable HTTP transport.")
        async with streamablehttp_client(url) as streams:
            yield streams[0], streams[1]
        return

    module = f"mcp_servers.{server}"
    runner = (
        "import runpy,sys; sys.path.insert(0, "
        + repr(str(PROJECT_DIRECTORY))
        + f"); runpy.run_module('{module}', run_name='__main__')"
    )
    params = StdioServerParameters(command=sys.executable, args=["-c", runner])
    async with stdio_client(params) as streams:
        yield streams[0], streams[1]


async def discover_and_call(
    server: str,
    tool_name: str | None,
    arguments: dict[str, Any] | None = None,
    *,
    transport: str = "stdio",
    url: str | None = None,
) -> dict[str, Any]:
    """Discover an MCP server's tools, resources, and prompts; optionally call one tool."""
    if server not in SERVER_MODULES:
        raise ValueError(f"server must be one of {', '.join(sorted(SERVER_MODULES))}")
    try:
        from mcp import ClientSession
    except ImportError as error:  # pragma: no cover - depends on optional MCP extra
        raise RuntimeError("Install the MCP Python SDK from requirements.txt.") from error

    async with _connection(server, transport, url) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            resources = await session.list_resources()
            prompts = await session.list_prompts()
            discovered = {
                "server": server,
                "tools": [
                    {"name": item.name, "description": item.description, "input_schema": item.inputSchema}
                    for item in tools.tools
                ],
                "resources": [{"name": item.name, "uri": str(item.uri)} for item in resources.resources],
                "prompts": [{"name": item.name, "description": item.description} for item in prompts.prompts],
            }
            if not tool_name:
                return discovered
            available = {item.name for item in tools.tools}
            if tool_name not in available:
                raise ValueError(f"Tool '{tool_name}' is not exposed by the {server} MCP server.")
            result = await session.call_tool(tool_name, arguments=arguments or {})
            discovered["result"] = {
                "is_error": bool(result.isError),
                "structured_content": getattr(result, "structuredContent", None),
                "content": [getattr(item, "text", str(item)) for item in result.content],
            }
            return discovered


def main():
    parser = argparse.ArgumentParser(description="Discover or call an IncidentIQ MCP tool.")
    parser.add_argument("server", choices=tuple(sorted(SERVER_MODULES)))
    parser.add_argument("tool", nargs="?", help="Omit to only discover tools, resources, and prompts.")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--url", help="MCP endpoint URL for --transport http.")
    parser.add_argument("--arguments", default="{}", help="Tool arguments as a JSON object.")
    args = parser.parse_args()
    parsed_arguments = json.loads(args.arguments)
    if not isinstance(parsed_arguments, dict):
        parser.error("--arguments must decode to a JSON object")
    result = asyncio.run(
        discover_and_call(
            args.server,
            args.tool,
            parsed_arguments,
            transport=args.transport,
            url=args.url,
        )
    )
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
