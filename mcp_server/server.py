"""MCP server exposing the HR tools.

Transport is chosen by MCP_TRANSPORT:
  * stdio  (default) — single-service deployment; the web app spawns this as a
    subprocess and speaks MCP over stdin/stdout.
  * http             — run as a separate service (Streamable HTTP) and point the
    web app at MCP_SERVER_URL.

Run standalone:
  python -m mcp_server.server            # stdio
  MCP_TRANSPORT=http python -m mcp_server.server   # http on :8100
"""
from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from config import settings
from mcp_server import tools as T

mcp = FastMCP("geddes-hr-tools")


def _register(name: str) -> None:
    spec = T.TOOLS[name]
    fn = spec["fn"]
    # Register with the same name/description; FastMCP infers the schema from the
    # function signature + type hints, which mirror TOOLS[...]["schema"].
    mcp.add_tool(fn, name=name, description=spec["description"])


for _tool_name in T.TOOLS:
    _register(_tool_name)


def main() -> None:
    transport = settings.MCP_TRANSPORT.lower()
    if transport == "http":
        # Streamable HTTP on 0.0.0.0:8100/mcp
        mcp.settings.host = "0.0.0.0"
        mcp.settings.port = 8100
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
