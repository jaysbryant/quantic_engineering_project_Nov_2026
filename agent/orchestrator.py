"""Agent orchestrator (agent layer — Tanu).

A manual Anthropic tool-calling loop that:
  * connects to the MCP server as a client and DISCOVERS tools at runtime (no
    hard-coded tool list) — the agent calls tools only through the MCP layer;
  * routes intent via a strict system prompt (RAG-only vs. employee-data vs.
    escalate vs. clarify vs. decline);
  * emits a structured, operational trace (discovery / tool_call / tool_result /
    decision) matching docs/agent_layer_interface_spec.md — no hidden chain-of-thought;
  * enforces guardrails: sensitive matters escalate to human HR, and write actions
    (create_mock_hr_ticket) are gated behind explicit user confirmation.

The web layer (Jay) imports `get_orchestrator().run(...)`. Retrieval is reached only
through the MCP RAG tools, which sit behind the retriever port (Peter's by Oct 20).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from anthropic import AsyncAnthropic
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from config import settings

log = logging.getLogger(__name__)

MAX_AGENT_TURNS = 8
HISTORY_EXCHANGES = 4   # earlier user/assistant pairs sent with each new message
MAX_SESSIONS = 500      # oldest sessions are dropped first, so memory stays bounded
DECISION_ACTIONS = ("answer", "clarify", "decline", "escalate")
_DECISION_RE = re.compile(
    r"^[ \t]*DECISION:[ \t]*(%s)\b[ \t:\-\u2013\u2014]*(.*?)[ \t]*$" % "|".join(DECISION_ACTIONS),
    re.IGNORECASE | re.MULTILINE)
WRITE_TOOLS = ("create_mock_hr_ticket", "draft_hr_email")

SYSTEM_PROMPT = """You are the Geddes and Company HR Assistant, an agent that helps
workers with HR policy and operations questions. Geddes and Company is an AI
consulting firm. Employee IDs look like GC-1042.

Rules:
1. GROUNDING: Answer policy questions ONLY from evidence returned by the policy
   tools (search_policy_documents, get_policy_section, check_policy_compliance).
   If the tools do not contain the answer, say so plainly — never invent policy.
2. CITATIONS: Every policy claim in your final answer must cite the source using
   the citation strings the tools return, e.g. "POL-002 §3.1". Distinguish policy
   FACTS from your own recommendations.
3. TOOL USE / INTENT ROUTING: Decide whether policy retrieval alone is enough or
   whether you also need worker data (lookup_employee_profile, check_pto_balance,
   lookup_benefits_status). Prefer looking up real mock data over guessing. When a
   question names or implies a specific worker, resolve their profile first. For
   policy: use search_policy_documents for a general or multi-topic question,
   get_policy_section when you know the specific policy (e.g. POL-005), and
   check_policy_compliance to gather governing evidence before giving a recommendation.
4. WORKER TYPE: Contractors (worker_type = "contractor") are not eligible for PTO or
   company benefits. Check the profile before answering eligibility questions.
5. SCOPE: If a question is outside Geddes HR policy (e.g. general legal/tax advice,
   or a topic absent from the corpus), decline and redirect.
6. CLARIFY: If the request is ambiguous or is missing a required detail (e.g. no
   employee ID when one is needed), ask a brief clarifying question instead of
   guessing.
7. ESCALATION: Sensitive matters — harassment, discrimination, safety, threats, or
   anything POL-017 routes to a human — must be escalated to a human HR
   representative via the HR Help Desk. Do not attempt to resolve them.
8. WRITES / IRREVERSIBLE ACTIONS: draft_hr_email and create_mock_hr_ticket are
   confirmation-gated. When the user's request implies an action — asking about
   taking PTO (draft the manager email) or about working remotely from another
   state (open an HR case) — then in the SAME turn as your answer, PROACTIVELY call
   the relevant tool with confirmed=false to produce a preview, show it, and ask the
   user to reply "confirm" to proceed. Never set confirmed=true yourself; the system
   completes the previewed action when the user confirms.
9. Keep answers concise, specific, and professional.
10. DECISION LINE: Start your final answer with exactly one line in this form:
    DECISION: <answer|clarify|decline|escalate> - <short reason>
    Use clarify for rule 6, decline for rule 5, escalate for rule 7, and answer
    otherwise (including when you show a confirmation preview). Use decline (rule 5)
    when the policy corpus does not cover the question, even if you add related policy
    points; if the corpus does answer the question, use answer. The system removes
    this line before the user sees your answer and records it in the trace.
"""


@dataclass
class AgentResult:
    answer: str
    citations: List[Dict[str, str]] = field(default_factory=list)
    trace: List[Dict[str, Any]] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)
    pending_action: Optional[Dict[str, Any]] = None  # not part of the /chat response

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "citations": self.citations,
            "trace": self.trace,
            "tools_used": self.tools_used,
        }


@asynccontextmanager
async def mcp_session():
    """Open an MCP client session against the configured transport."""
    if settings.MCP_TRANSPORT.lower() == "http":
        from mcp.client.streamable_http import streamablehttp_client

        async with streamablehttp_client(settings.MCP_SERVER_URL) as (r, w, _):
            async with ClientSession(r, w) as session:
                await session.initialize()
                yield session
    else:
        params = StdioServerParameters(
            command="python", args=["-m", "mcp_server.server"], env=None
        )
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                yield session


class _PersistentMcp:
    """One long-lived MCP connection shared across requests.

    Spawning the MCP server per request reloads the embedding model each time —
    slow and memory-heavy on a free instance. Instead we keep a single connection
    (one subprocess, model loaded once) owned by a dedicated task, so its context
    managers are entered and exited in the same task (anyio-safe). Request handlers
    use the session directly; a failed call drops the connection so the next request
    reconnects.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._session: Optional[ClientSession] = None
        self._owner: Optional[asyncio.Task] = None
        self._ready: Optional[asyncio.Event] = None
        self._stop: Optional[asyncio.Event] = None
        self._error: Optional[BaseException] = None

    async def ensure(self) -> None:
        if self._session is not None:
            return
        async with self._lock:
            if self._session is not None:
                return
            self._ready = asyncio.Event()
            self._stop = asyncio.Event()
            self._error = None
            self._owner = asyncio.create_task(self._serve())
            await self._ready.wait()
            if self._error is not None:
                err, self._error = self._error, None
                raise err

    async def _serve(self) -> None:
        try:
            async with mcp_session() as session:
                self._session = session
                assert self._ready is not None
                self._ready.set()
                assert self._stop is not None
                await self._stop.wait()
        except BaseException as exc:  # noqa: BLE001 - surfaced via ensure()
            self._error = exc
        finally:
            self._session = None
            if self._ready is not None and not self._ready.is_set():
                self._ready.set()

    @asynccontextmanager
    async def acquire(self):
        await self.ensure()
        try:
            yield self._session
        except BaseException:
            await self.reset()
            raise

    async def reset(self) -> None:
        async with self._lock:
            if self._stop is not None:
                self._stop.set()
            owner, self._owner = self._owner, None
            self._session = None
        if owner is not None:
            try:
                await asyncio.wait_for(asyncio.shield(owner), timeout=5)
            except Exception:
                owner.cancel()

    async def aclose(self) -> None:
        await self.reset()


_conn = _PersistentMcp()


def _to_anthropic_tools(mcp_tools) -> List[Dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description or "",
            "input_schema": t.inputSchema or {"type": "object", "properties": {}},
        }
        for t in mcp_tools
    ]


def _extract_citations(payload: Any, sink: Dict[str, Dict[str, str]]) -> None:
    """Walk a tool result and collect any {doc_id, section, citation, title, snippet}
    into sink. The first time a citation is seen wins, so repeats don't reorder it."""
    if isinstance(payload, dict):
        if "citation" in payload and "doc_id" in payload:
            sink.setdefault(payload["citation"], {
                "doc_id": payload.get("doc_id", ""),
                "section": str(payload.get("section", "")),
                "citation": payload.get("citation", ""),
                "title": payload.get("title", ""),
                "snippet": payload.get("snippet", ""),
            })
        for v in payload.values():
            _extract_citations(v, sink)
    elif isinstance(payload, list):
        for v in payload:
            _extract_citations(v, sink)


def _result_to_text(call_result) -> str:
    parts = []
    for c in call_result.content:
        parts.append(c.text if getattr(c, "type", None) == "text" else str(c))
    return "\n".join(parts)


def _summarize(parsed: Any) -> str:
    if isinstance(parsed, dict):
        if isinstance(parsed.get("results"), list):
            n = len(parsed["results"])
            top = parsed["results"][0].get("citation", "") if n else ""
            return f"{n} result(s)" + (f"; top {top}" if top else "")
        if "status" in parsed:
            return f"status={parsed['status']}"
        if "found" in parsed:
            extra = ""
            if parsed.get("found") and "available_hours" in parsed:
                extra = f"; available_hours={parsed['available_hours']}"
            return f"found={parsed['found']}{extra}"
        return "keys: " + ", ".join(list(parsed.keys())[:5])
    return str(parsed)[:160]


def _split_decision(text: str) -> tuple[Optional[Dict[str, str]], str]:
    """Pull the model's DECISION line (rule 10) out of its answer.
    Returns (decision or None, answer without the line)."""
    m = _DECISION_RE.search(text)
    if not m:
        return None, text
    decision = {"action": m.group(1).lower(), "reason": m.group(2) or "Not given."}
    before, after = text[:m.start()].strip(), text[m.end():].strip()
    return decision, "\n\n".join(part for part in (before, after) if part)


class Orchestrator:
    def __init__(self) -> None:
        self.client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    async def run(self, user_message: str, allow_writes: bool = False,
                  history: Optional[List[Dict[str, str]]] = None) -> AgentResult:
        citations: Dict[str, Dict[str, str]] = {}
        trace: List[Dict[str, Any]] = []
        tools_used: List[str] = []
        step = 0
        pending_action: Optional[Dict[str, Any]] = None

        async with _conn.acquire() as session:
            mcp_tools = (await session.list_tools()).tools
            anthropic_tools = _to_anthropic_tools(mcp_tools)
            trace.append({"step": 0, "type": "discovery",
                          "detail": {"tools_discovered": [t.name for t in mcp_tools]}})

            messages: List[Dict[str, Any]] = [
                *(history or []), {"role": "user", "content": user_message}
            ]
            final_text = ""

            for _turn in range(MAX_AGENT_TURNS):
                resp = await self.client.messages.create(
                    model=settings.ANTHROPIC_MODEL,
                    max_tokens=1024,
                    system=SYSTEM_PROMPT,
                    tools=anthropic_tools,
                    messages=messages,
                )

                if resp.stop_reason != "tool_use":
                    final_text = "".join(
                        b.text for b in resp.content if b.type == "text"
                    )
                    break

                messages.append({"role": "assistant", "content": resp.content})
                tool_results_content = []

                for block in resp.content:
                    if block.type != "tool_use":
                        continue
                    step += 1
                    name = block.name
                    args = dict(block.input or {})
                    tools_used.append(name)

                    # Guardrail: block unconfirmed writes unless caller allows them.
                    if name in WRITE_TOOLS and args.get("confirmed") and not allow_writes:
                        args["confirmed"] = False

                    trace.append({"step": step, "type": "tool_call",
                                  "detail": {"tool": name, "arguments": args}})

                    call_result = await session.call_tool(name, args)
                    text = _result_to_text(call_result)
                    try:
                        parsed = json.loads(text)
                        _extract_citations(parsed, citations)
                    except (json.JSONDecodeError, TypeError):
                        parsed = text

                    trace.append({"step": step, "type": "tool_result",
                                  "detail": {"tool": name, "summary": _summarize(parsed)}})

                    if name in WRITE_TOOLS and isinstance(parsed, dict) \
                            and parsed.get("status") == "confirmation_required":
                        pending_action = {"tool": name, "arguments": args}

                    tool_results_content.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": text,
                    })

                messages.append({"role": "user", "content": tool_results_content})
            else:
                final_text = final_text or (
                    "I couldn't complete this within the step budget. "
                    "Please refine the request."
                )

        decision, final_text = _split_decision(final_text)
        if decision is not None:
            step += 1
            trace.append({"step": step, "type": "decision", "detail": decision})

        # The web page shows Confirm/Cancel only when this is the LAST trace step.
        if pending_action is not None:
            trace.append({"step": step + 1, "type": "decision",
                          "detail": {"action": "blocked_unconfirmed_write",
                                     "tool": pending_action["tool"],
                                     "reason": "Waiting for the user to confirm."}})

        return AgentResult(
            answer=final_text.strip(),
            pending_action=pending_action,
            citations=list(citations.values()),
            trace=trace,
            tools_used=sorted(set(tools_used)),
        )


_orchestrator: Optional[Orchestrator] = None


def get_orchestrator() -> Orchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = Orchestrator()
    return _orchestrator


# --------------------------------------------------------------------------- #
# Web-facing API (contract consumed by the web app's app/agent_client.py).
#   run_chat(message, employee_id, session_id) -> {answer, citations, trace, tools_used}
#   mcp_status() -> {connected: bool, tool_count: int}
# The web app resends the literal message "confirm" in the same session_id to
# approve a pending write; we then run exactly the action the user previewed, without
# going back through the LLM, so what was approved is what happens.
# --------------------------------------------------------------------------- #
_CONFIRM_WORDS = {"confirm", "yes", "yes, confirm", "approve", "approved", "go ahead"}
_pending: Dict[str, Dict[str, Any]] = {}  # session_id -> {tool, arguments}
# session_id -> recent user/assistant text, so a reply to a clarifying question keeps
# its context. Text only: tool calls and results are not replayed.
_history: "OrderedDict[str, List[Dict[str, str]]]" = OrderedDict()


def _remember(session_id: str, prompt: str, answer: str) -> None:
    if not session_id or not answer:
        return
    turns = _history.pop(session_id, [])
    turns += [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]
    _history[session_id] = turns[-2 * HISTORY_EXCHANGES:]
    while len(_history) > MAX_SESSIONS:
        _history.popitem(last=False)


def _compose(message: str, employee_id: Optional[str]) -> str:
    return f"[Employee ID: {employee_id}]\n{message}" if employee_id else message


def _confirmed_answer(result: Dict[str, Any]) -> str:
    if result.get("status") == "created":
        ticket = result["ticket"]
        return (f"Done. I created mock HR case {ticket['ticket_id']} "
                f"({ticket['category']}): {ticket['summary']}")
    if result.get("status") == "draft":
        return (f"Here is your draft. It has not been sent.\n\nTo: {result['to']}\n"
                f"Subject: {result['subject']}\n\n{result['body']}")
    return "I could not complete that action. Please try again or contact the HR Help Desk."


async def _complete_pending(session_id: str, action: Dict[str, Any]) -> Dict[str, Any]:
    tool = action["tool"]
    arguments = {**action["arguments"], "confirmed": True}
    async with _conn.acquire() as session:
        text = _result_to_text(await session.call_tool(tool, arguments))
    result = json.loads(text)
    return {
        "answer": _confirmed_answer(result),
        "citations": [],
        "trace": [
            {"step": 1, "type": "tool_call", "detail": {"tool": tool, "arguments": arguments}},
            {"step": 1, "type": "tool_result", "detail": {"tool": tool, "summary": _summarize(result)}},
        ],
        "tools_used": [tool],
    }


async def run_chat(
    message: str,
    employee_id: Optional[str] = None,
    session_id: str = "",
) -> Dict[str, Any]:
    orch = get_orchestrator()
    # Any new message replaces a pending action, so a later "yes" can't approve a stale one.
    action = _pending.pop(session_id, None) if session_id else None
    confirming = action is not None and message.strip().lower() in _CONFIRM_WORDS
    prompt = _compose(message, employee_id)

    # One retry on a transient MCP/agent failure, then a graceful message.
    last_exc: Optional[Exception] = None
    for _attempt in range(2):
        try:
            if confirming:
                out = await _complete_pending(session_id, action)
            else:
                result = await orch.run(prompt, history=list(_history.get(session_id, [])))
                if result.pending_action is not None and session_id:
                    _pending[session_id] = result.pending_action
                out = result.to_dict()
            _remember(session_id, prompt, out["answer"])
            return out
        except Exception as exc:  # noqa: BLE001 - graceful degradation
            last_exc = exc

    if confirming:  # keep the approval so the user can retry
        _pending[session_id] = action
    # The detail stays in the server log; the client only sees a plain reason.
    log.error("agent/MCP error after retry", exc_info=last_exc)
    return {
        "answer": "The HR assistant is temporarily unavailable. Please try again in "
                  "a moment.",
        "citations": [],
        "trace": [{"step": 0, "type": "decision",
                   "detail": {"action": "tool_unavailable",
                              "reason": "The agent or tool server failed after one retry."}}],
        "tools_used": [],
    }


# Uses the shared persistent connection, so after the first connect this is a
# cheap round-trip (no new subprocess, no model reload) — fast enough for /health.
async def mcp_status() -> Dict[str, Any]:
    try:
        async with _conn.acquire() as session:
            tools = (await session.list_tools()).tools
            return {"connected": True, "tool_count": len(tools)}
    except Exception:
        return {"connected": False, "tool_count": 0}
