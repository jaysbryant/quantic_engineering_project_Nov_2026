"""The only place the web app touches the agent layer.

Contract with Tanu's orchestrator (agent/orchestrator.py), both async:

    async def run_chat(message: str, employee_id: str | None, session_id: str) -> dict
        -> {"answer": str, "citations": [...], "trace": [...], "tools_used": [...]}
    async def mcp_status() -> {"connected": bool, "tool_count": int}

With AGENT_MODE=stub (default) the demo agent below answers instead. It follows the
same response shape, so the UI and tests work before the real agent ships.
"""
from __future__ import annotations

import importlib
import re
from typing import Any

from .config import EXPECTED_TOOL_COUNT, get_settings

TOOLS = [
    "lookup_employee_profile", "check_pto_balance", "lookup_benefits_status",
    "create_mock_hr_ticket", "draft_hr_email", "search_policy_documents",
    "get_policy_section", "check_policy_compliance",
]
_pending: dict[str, str] = {}  # stub only: session_id -> pending write action


async def run_chat(message: str, employee_id: str | None, session_id: str) -> dict[str, Any]:
    if get_settings().agent_mode == "real":
        mod = importlib.import_module("agent.orchestrator")
        return await mod.run_chat(message, employee_id, session_id)
    return _stub_chat(message, employee_id, session_id)


async def mcp_status() -> dict[str, Any]:
    if get_settings().agent_mode == "real":
        try:
            mod = importlib.import_module("agent.orchestrator")
            info = await mod.mcp_status()
            return {"state": "connected" if info.get("connected") else "unavailable",
                    "tool_count": int(info.get("tool_count", 0))}
        except Exception:
            return {"state": "unavailable", "tool_count": 0}
    return {"state": "stub", "tool_count": EXPECTED_TOOL_COUNT}


def chunk_count() -> int | None:
    """Return the index chunk count when Peter's RAG layer offers one."""
    try:
        return int(importlib.import_module("rag.retrieve").chunk_count())
    except Exception:
        return None


# ---- demo agent (stub) -------------------------------------------------------

def _stub_chat(message: str, employee_id: str | None, session_id: str) -> dict[str, Any]:
    text = message.lower().strip()
    trace: list[dict] = [{"step": 0, "type": "discovery", "detail": {"tools_discovered": TOOLS}}]

    if text in ("confirm", "yes, confirm", "yes") and session_id in _pending:
        action = _pending.pop(session_id)
        tool = "draft_hr_email" if action == "pto" else "create_mock_hr_ticket"
        trace += [
            {"step": 1, "type": "tool_call", "detail": {"tool": tool, "arguments": {"confirmed": True}}},
            {"step": 1, "type": "tool_result", "detail": {"tool": tool,
             "summary": "status=draft" if action == "pto" else "status=created; ticket_id=HR-0001"}},
        ]
        answer = ("I saved a draft email to your manager. I did not send it. Please review it."
                  if action == "pto" else
                  "I created mock HR case HR-0001 for the People Operations team (POL-017).")
        return {"answer": answer, "citations": [], "trace": trace, "tools_used": [tool]}

    is_pto = "pto" in text or "time off" in text
    is_remote = "remote" in text or "another state" in text or "another country" in text
    if not (is_pto or is_remote):
        trace.append({"step": 1, "type": "decision", "detail": {"action": "clarify",
                      "reason": "The request does not match a supported HR task."}})
        return {"answer": "I can help with PTO, remote work, benefits, expenses and HR cases. "
                          "Which one do you need?", "citations": [], "trace": trace, "tools_used": []}
    if not employee_id:
        trace.append({"step": 1, "type": "decision", "detail": {"action": "clarify",
                      "reason": "An employee ID is needed before any employee tool runs."}})
        return {"answer": "Please enter your employee ID (format GC-1042) so I can look up your record.",
                "citations": [], "trace": trace, "tools_used": []}

    if is_pto:
        trace += [
            {"step": 1, "type": "tool_call", "detail": {"tool": "lookup_employee_profile", "arguments": {"employee_id": employee_id}}},
            {"step": 1, "type": "tool_result", "detail": {"tool": "lookup_employee_profile", "summary": "found=true; worker_type=employee"}},
            {"step": 2, "type": "tool_call", "detail": {"tool": "check_pto_balance", "arguments": {"employee_id": employee_id}}},
            {"step": 2, "type": "tool_result", "detail": {"tool": "check_pto_balance", "summary": "found=true; available_hours=62"}},
            {"step": 3, "type": "tool_call", "detail": {"tool": "search_policy_documents", "arguments": {"query": "PTO notice for 3 day request", "k": 5}}},
            {"step": 3, "type": "tool_result", "detail": {"tool": "search_policy_documents", "summary": "2 results; POL-002 §4.2, POL-002 §3.4"}},
            {"step": 4, "type": "decision", "detail": {"action": "blocked_unconfirmed_write",
             "reason": "A draft email needs your confirmation first."}},
        ]
        _pending[session_id] = "pto"
        answer = ("You have 62 hours available, and 3 days is 24 hours, so the balance covers it. "
                  "A 3 to 9 day request needs 10 business days notice, so next week is too soon "
                  "without manager approval (POL-002 §4.2). Recommendation: ask your manager now. "
                  "Reply Confirm and I will draft the email. This is demo data from the built-in test agent.")
        cites = [{"doc_id": "POL-002", "section": "4.2", "citation": "POL-002 §4.2", "title": "Paid Time Off and Sick Leave",
                  "snippet": "Requests of 3 to 9 days need 10 business days notice."}]
        return {"answer": answer, "citations": cites, "trace": trace,
                "tools_used": ["lookup_employee_profile", "check_pto_balance", "search_policy_documents"]}

    trace += [
        {"step": 1, "type": "tool_call", "detail": {"tool": "lookup_employee_profile", "arguments": {"employee_id": employee_id}}},
        {"step": 1, "type": "tool_result", "detail": {"tool": "lookup_employee_profile", "summary": "found=true; home_state=NM"}},
        {"step": 2, "type": "tool_call", "detail": {"tool": "search_policy_documents", "arguments": {"query": "work from another state six weeks", "k": 5}}},
        {"step": 2, "type": "tool_result", "detail": {"tool": "search_policy_documents", "summary": "3 results; POL-005 §6.3, POL-010 §5, POL-007 §3"}},
        {"step": 3, "type": "tool_call", "detail": {"tool": "get_policy_section", "arguments": {"doc_id": "POL-005"}}},
        {"step": 3, "type": "tool_result", "detail": {"tool": "get_policy_section", "summary": "1 section; POL-005 §6.3"}},
        {"step": 4, "type": "tool_call", "detail": {"tool": "check_policy_compliance", "arguments": {"topic": "remote work from another state"}}},
        {"step": 4, "type": "tool_result", "detail": {"tool": "check_policy_compliance", "summary": "3 evidence items"}},
        {"step": 5, "type": "decision", "detail": {"action": "blocked_unconfirmed_write",
         "reason": "A mock HR ticket needs your confirmation first."}},
    ]
    _pending[session_id] = "remote"
    answer = ("Yes, with approval. Six weeks is more than 4 weeks, so your manager, HR and Payroll Tax "
              "must review it, and you request it 20 business days ahead (POL-005 §6.3). Choose an "
              "approved state and follow the remote security rules (POL-010 §5). Confirm your health "
              "plan network (POL-007 §3). Reply Confirm and I will open a mock HR ticket. "
              "This is demo data from the built-in test agent.")
    cites = [
        {"doc_id": "POL-005", "section": "6.3", "citation": "POL-005 §6.3", "title": "Remote and Hybrid Work",
         "snippet": "Work from another state for 21 to 60 days needs manager, HR and Payroll Tax approval."},
        {"doc_id": "POL-010", "section": "5", "citation": "POL-010 §5", "title": "Information Security and Data Protection",
         "snippet": "Remote security rules apply in every location."},
        {"doc_id": "POL-007", "section": "3", "citation": "POL-007 §3", "title": "Benefits",
         "snippet": "Check the health plan network in your new location."},
    ]
    return {"answer": answer, "citations": cites, "trace": trace,
            "tools_used": ["lookup_employee_profile", "search_policy_documents", "get_policy_section", "check_policy_compliance"]}
