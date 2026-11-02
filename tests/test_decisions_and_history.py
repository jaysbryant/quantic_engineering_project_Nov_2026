"""Decision steps in the trace (P2-1) and history per session (P2-2): real MCP server,
scripted LLM, no API calls."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace as NS

from agent import orchestrator as O

TICKET = {"employee_id": "GC-1071", "category": "remote_work", "summary": "Six weeks in CO"}


class ScriptedLLM:
    """Returns the scripted replies in order and records the messages it was sent."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []
        self.messages = self

    async def create(self, messages, **_):
        self.seen.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, dict):  # a tool call
            block = NS(type="tool_use", name="create_mock_hr_ticket", id="t1", input=reply)
            return NS(stop_reason="tool_use", content=[block])
        return NS(stop_reason="end_turn", content=[NS(type="text", text=reply)])


def _run(llm, *turns, session="s1"):
    """turns: messages sent in order on one session."""
    async def go():
        O._pending.clear()
        O._history.clear()
        O.get_orchestrator().client = llm
        try:
            return [await O.run_chat(m, "GC-1071", session) for m in turns]
        finally:
            await O._conn.aclose()
    return asyncio.run(go())


def test_clarify_is_a_decision_step_and_hidden_from_the_answer():
    llm = ScriptedLLM("DECISION: clarify - which state is missing\nWhich state would you work from?")
    (out,) = _run(llm, "Can I work remotely for a while?")
    assert out["trace"][-1] == {"step": 1, "type": "decision",
                                "detail": {"action": "clarify", "reason": "which state is missing"}}
    assert out["answer"] == "Which state would you work from?"


def test_escalate_is_a_decision_step():
    llm = ScriptedLLM("DECISION: escalate - harassment report (POL-017)\nPlease contact the HR Help Desk.")
    (out,) = _run(llm, "My manager keeps making comments about me.")
    assert out["trace"][-1]["detail"]["action"] == "escalate"
    assert "DECISION" not in out["answer"]


def test_preview_stays_the_last_step_after_the_decision():
    llm = ScriptedLLM(TICKET, "DECISION: answer - eligible with approval\nReply confirm to open the case.")
    (out,) = _run(llm, "Can I work from another state for six weeks?")
    actions = [s["detail"].get("action") for s in out["trace"] if s["type"] == "decision"]
    assert actions == ["answer", "blocked_unconfirmed_write"]


def test_answer_without_a_decision_line_adds_no_step():
    (out,) = _run(ScriptedLLM("Holidays are listed in POL-003 §2."), "What are the holidays?")
    assert not [s for s in out["trace"] if s["type"] == "decision"]
    assert out["answer"] == "Holidays are listed in POL-003 §2."


def test_reply_to_a_clarifying_question_keeps_its_context():
    llm = ScriptedLLM("DECISION: clarify - no state\nWhich state?",
                      "DECISION: answer - CO is allowed with approval\nColorado works with approval.")
    _run(llm, "Can I work remotely for six weeks?", "Colorado")
    second_call = llm.seen[1]
    assert [m["role"] for m in second_call] == ["user", "assistant", "user"]
    assert "six weeks" in second_call[0]["content"]
    assert second_call[1]["content"] == "Which state?"  # the DECISION line is not replayed


def test_history_is_per_session_and_bounded():
    O._history.clear()
    for i in range(O.HISTORY_EXCHANGES + 3):
        O._remember("a", f"q{i}", f"a{i}")
    assert len(O._history["a"]) == 2 * O.HISTORY_EXCHANGES
    assert O._history["a"][0]["content"] == "q3"
    assert "b" not in O._history

    for i in range(O.MAX_SESSIONS + 1):
        O._remember(f"s{i}", "q", "a")
    assert len(O._history) == O.MAX_SESSIONS
    assert "a" not in O._history  # oldest session dropped first
    O._history.clear()
