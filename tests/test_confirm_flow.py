"""Confirmation flow end to end: real MCP server, scripted LLM, no API calls."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace as NS

from agent import orchestrator as O

TICKET = {"employee_id": "GC-1071", "category": "remote_work", "summary": "Six weeks in CO"}


class ScriptedLLM:
    """Previews a write when asked for a ticket or remote work; otherwise answers in text."""

    def __init__(self, tool_input):
        self.tool_input, self.calls = tool_input, 0
        self.messages = self

    async def create(self, messages, **_):
        self.calls += 1
        last = messages[-1]["content"]
        if isinstance(last, str) and ("ticket" in last or "state" in last):
            block = NS(type="tool_use", name="create_mock_hr_ticket", id="t1", input=self.tool_input)
            return NS(stop_reason="tool_use", content=[block])
        return NS(stop_reason="end_turn", content=[NS(type="text", text="Reply confirm to proceed.")])


def _run(tool_input, *messages):
    async def go():
        O._pending.clear()
        O.get_orchestrator().client = llm = ScriptedLLM(tool_input)
        try:
            return [await O.run_chat(m, "GC-1071", "s1") for m in messages], llm
        finally:
            await O._conn.aclose()
    return asyncio.run(go())


def test_preview_then_confirm_creates_the_previewed_ticket():
    (first, second), llm = _run(TICKET, "Can I work from another state?", "confirm")
    assert first["trace"][-1]["detail"]["action"] == "blocked_unconfirmed_write"
    assert "HR-" in second["answer"] and TICKET["summary"] in second["answer"]
    assert "status=created" in second["trace"][-1]["detail"]["summary"]
    assert llm.calls == 2  # confirm did not go back through the LLM


def test_model_cannot_confirm_on_its_own():
    (first,), _ = _run({**TICKET, "confirmed": True}, "Open a ticket")
    results = [s for s in first["trace"] if s["type"] == "tool_result"]
    assert "confirmation_required" in results[0]["detail"]["summary"]
    assert first["trace"][-1]["detail"]["action"] == "blocked_unconfirmed_write"


def test_changing_topic_discards_the_pending_action():
    (_, _, third), _ = _run(TICKET, "Open a ticket", "What are the holidays?", "yes")
    assert not any("status=created" in s["detail"].get("summary", "") for s in third["trace"])
