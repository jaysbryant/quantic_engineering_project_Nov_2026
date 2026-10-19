"""MCP tool tests (rubric requires a test that verifies MCP tool discovery or a
simple MCP tool call). These do NOT require an LLM API key.

  * Registry-level: >=5 tools, with >=1 RAG tool and >=1 mock-data tool.
  * Direct call:    a mock-data tool returns expected mock data.
  * MCP transport:  spawn the stdio MCP server, discover tools, and call one.
"""
from __future__ import annotations

import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server import tools as T


def test_registry_has_five_tools_of_both_kinds():
    assert len(T.TOOLS) >= 5, "Rubric requires at least 5 MCP tools"
    kinds = {name: spec["kind"] for name, spec in T.TOOLS.items()}
    assert "rag" in kinds.values(), "Need >=1 tool that uses the RAG index"
    assert "mock_data" in kinds.values(), "Need >=1 tool that uses mock data"


def test_direct_mock_data_tool_call():
    res = T.call_tool("lookup_employee_profile", {"employee_id": "GC-1042"})
    assert res["found"] is True
    assert res["name"] == "Dana Okafor"


def test_rag_tool_returns_citations_via_port():
    """RAG tool works through the retriever port (stub until Peter's layer ships)."""
    res = T.call_tool("search_policy_documents", {"query": "PTO accrual by tenure", "k": 3})
    assert res["results"], "expected at least one result"
    top = res["results"][0]
    assert top["citation"].startswith("POL-")
    assert "§" in top["citation"]


def test_write_tool_requires_confirmation():
    preview = T.call_tool(
        "create_mock_hr_ticket",
        {"employee_id": "GC-1042", "category": "pto", "summary": "x"},
    )
    assert preview["status"] == "confirmation_required"
    created = T.call_tool(
        "create_mock_hr_ticket",
        {"employee_id": "GC-1042", "category": "pto", "summary": "x", "confirmed": True},
    )
    assert created["status"] == "created"
    assert created["ticket"]["ticket_id"].startswith("HR-")


def test_mcp_stdio_discovery_and_call():
    """End-to-end MCP: launch server over stdio, discover tools, call one."""

    async def _run():
        params = StdioServerParameters(
            command="python", args=["-m", "mcp_server.server"], env=None
        )
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                names = {t.name for t in tools}
                assert "lookup_employee_profile" in names
                assert len(names) >= 5
                result = await session.call_tool(
                    "lookup_employee_profile", {"employee_id": "GC-1042"}
                )
                text = "".join(
                    c.text for c in result.content if getattr(c, "type", "") == "text"
                )
                assert "Dana Okafor" in text
                return names

    names = asyncio.run(_run())
    assert names
