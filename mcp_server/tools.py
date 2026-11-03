"""Tool implementations backing the MCP server.

Two classes of tools:
  * RAG-backed:  search_policy_documents, get_policy_section, check_policy_compliance
  * Mock-data:   lookup_employee_profile, check_pto_balance, lookup_benefits_status,
                 create_mock_hr_ticket, draft_hr_email

These are plain Python functions; mcp_server/server.py wraps each as an MCP tool.
Keeping them import-clean lets tests exercise the logic without a transport.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config import settings
from mcp_server.retrieval import retrieve

_MOCK = Path(settings.MOCK_DATA_DIR)


def _load(name: str) -> dict:
    return json.loads((_MOCK / name).read_text(encoding="utf-8"))


# In-memory ticket store, seeded from disk (writes are not persisted to keep the
# free-tier deployment stateless and side-effect-safe).
_TICKETS: List[Dict[str, Any]] = _load("hr_tickets.json").get("tickets", [])
_TICKET_SEQ = 1000 + len(_TICKETS)


# --------------------------------------------------------------------------- #
# RAG-backed tools
# --------------------------------------------------------------------------- #
def search_policy_documents(query: str, k: int = 5) -> Dict[str, Any]:
    """Semantic search over the HR policy corpus. Returns cited snippets."""
    chunks = retrieve(query, k=k)
    return {
        "query": query,
        "results": [
            {
                "doc_id": c.doc_id,
                "title": c.title,
                "section": c.section,
                "text": c.text,  # full chunk, so the agent reasons on complete text
                "snippet": c.snippet or c.text,  # short preview for display
                "score": c.score,
                "citation": c.citation,
            }
            for c in chunks
        ],
    }


def get_policy_section(doc_id: str, query: str = "") -> Dict[str, Any]:
    """Fetch the most relevant section(s) from a specific policy document."""
    chunks = retrieve(query or doc_id, k=3, doc_filter=doc_id)
    if not chunks:
        return {"doc_id": doc_id, "found": False,
                "message": f"No sections found for {doc_id}."}
    return {
        "doc_id": doc_id,
        "found": True,
        "sections": [
            {"doc_id": c.doc_id, "title": c.title, "section": c.section, "text": c.text,
             "snippet": c.snippet or c.text, "citation": c.citation}
            for c in chunks
        ],
    }


def check_policy_compliance(topic: str, details: str = "") -> Dict[str, Any]:
    """Retrieve the governing policy for a topic so the agent can reason about
    compliance. Returns evidence only — it does NOT make the final decision."""
    query = f"{topic}. {details}".strip()
    chunks = retrieve(query, k=5)
    return {
        "topic": topic,
        "evidence": [
            {"doc_id": c.doc_id, "title": c.title, "section": c.section, "text": c.text,
             "snippet": c.snippet or c.text, "citation": c.citation}
            for c in chunks
        ],
        "note": "Evidence for the agent to synthesize; not an authoritative ruling.",
    }


# --------------------------------------------------------------------------- #
# Mock-data tools
# --------------------------------------------------------------------------- #
def lookup_employee_profile(employee_id: str) -> Dict[str, Any]:
    """Return the mock employee profile for an employee ID (e.g. 'GC-1042')."""
    data = _load("employees.json")
    emp = data.get(employee_id.upper())
    if not emp:
        return {"found": False, "employee_id": employee_id,
                "message": f"No employee found with ID {employee_id}."}
    return {"found": True, **emp}


def check_pto_balance(employee_id: str) -> Dict[str, Any]:
    """Return the mock PTO balance for an employee ID."""
    data = _load("pto_balances.json")
    bal = data.get(employee_id.upper())
    if not bal:
        return {"found": False, "employee_id": employee_id,
                "message": f"No PTO record for {employee_id}."}
    return {"found": True, **bal}


def lookup_benefits_status(employee_id: str) -> Dict[str, Any]:
    """Return the mock benefits enrollment status for an employee ID."""
    data = _load("benefits.json")
    ben = data.get(employee_id.upper())
    if not ben:
        return {"found": False, "employee_id": employee_id,
                "message": f"No benefits record for {employee_id}."}
    return {"found": True, **ben}


def draft_hr_email(
    to_name: str, subject: str, body: str, confirmed: bool = False
) -> Dict[str, Any]:
    """Draft (but never send) an HR email. Confirmation-gated: without
    `confirmed=True` it returns a preview for the user to approve; only with
    `confirmed=True` (after explicit approval) does it return the final draft."""
    if not confirmed:
        return {
            "status": "confirmation_required",
            "preview": {"to": to_name, "subject": subject, "body": body},
            "message": "This will prepare an email draft. Re-call with confirmed=true "
                       "only after the user explicitly approves.",
        }
    return {
        "status": "draft",
        "to": to_name,
        "subject": subject,
        "body": body,
        "note": "Draft only — not sent. A human must review and send.",
    }


def create_mock_hr_ticket(
    employee_id: str, category: str, summary: str, confirmed: bool = False
) -> Dict[str, Any]:
    """Create a mock HR ticket. This is a WRITE action: it only proceeds when
    `confirmed=True`. Without confirmation it returns a preview for the user to
    approve (irreversible-action guardrail)."""
    global _TICKET_SEQ
    if not confirmed:
        return {
            "status": "confirmation_required",
            "preview": {
                "employee_id": employee_id,
                "category": category,
                "summary": summary,
            },
            "message": "This will create an HR ticket. Re-call with confirmed=true "
                       "only after the user explicitly approves.",
        }
    _TICKET_SEQ += 1
    ticket = {
        "ticket_id": f"HR-{_TICKET_SEQ}",
        "employee_id": employee_id,
        "category": category,
        "summary": summary,
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _TICKETS.append(ticket)
    return {"status": "created", "ticket": ticket}


# --------------------------------------------------------------------------- #
# Registry (single source of truth for schemas / discovery)
# --------------------------------------------------------------------------- #
def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


TOOLS: Dict[str, Dict[str, Any]] = {
    "search_policy_documents": {
        "fn": search_policy_documents,
        "description": _clean(search_policy_documents.__doc__),
        "kind": "rag",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural-language policy question."},
                "k": {"type": "integer", "description": "How many chunks to return.", "default": 5},
            },
            "required": ["query"],
        },
    },
    "get_policy_section": {
        "fn": get_policy_section,
        "description": _clean(get_policy_section.__doc__),
        "kind": "rag",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Policy doc ID, e.g. POL-002."},
                "query": {"type": "string", "description": "Optional focus query."},
            },
            "required": ["doc_id"],
        },
    },
    "check_policy_compliance": {
        "fn": check_policy_compliance,
        "description": _clean(check_policy_compliance.__doc__),
        "kind": "rag",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Compliance topic, e.g. 'expense reimbursement'."},
                "details": {"type": "string", "description": "Specifics of the situation."},
            },
            "required": ["topic"],
        },
    },
    "lookup_employee_profile": {
        "fn": lookup_employee_profile,
        "description": _clean(lookup_employee_profile.__doc__),
        "kind": "mock_data",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string", "description": "e.g. GC-1042"}},
            "required": ["employee_id"],
        },
    },
    "check_pto_balance": {
        "fn": check_pto_balance,
        "description": _clean(check_pto_balance.__doc__),
        "kind": "mock_data",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string", "description": "e.g. GC-1042"}},
            "required": ["employee_id"],
        },
    },
    "lookup_benefits_status": {
        "fn": lookup_benefits_status,
        "description": _clean(lookup_benefits_status.__doc__),
        "kind": "mock_data",
        "write": False,
        "schema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string", "description": "e.g. GC-1042"}},
            "required": ["employee_id"],
        },
    },
    "draft_hr_email": {
        "fn": draft_hr_email,
        "description": _clean(draft_hr_email.__doc__),
        "kind": "mock_data",
        "write": True,  # confirmation-gated
        "schema": {
            "type": "object",
            "properties": {
                "to_name": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "confirmed": {"type": "boolean", "default": False,
                              "description": "Must be true (post user approval) to return the draft."},
            },
            "required": ["to_name", "subject", "body"],
        },
    },
    "create_mock_hr_ticket": {
        "fn": create_mock_hr_ticket,
        "description": _clean(create_mock_hr_ticket.__doc__),
        "kind": "mock_data",
        "write": True,  # gated behind confirmation
        "schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string"},
                "category": {"type": "string"},
                "summary": {"type": "string"},
                "confirmed": {"type": "boolean", "default": False,
                              "description": "Must be true (post user approval) to actually create."},
            },
            "required": ["employee_id", "category", "summary"],
        },
    },
}


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name not in TOOLS:
        return {"error": f"Unknown tool: {name}"}
    try:
        return TOOLS[name]["fn"](**(arguments or {}))
    except TypeError as exc:
        return {"error": f"Bad arguments for {name}: {exc}"}
    except Exception as exc:  # graceful failure
        return {"error": f"Tool {name} failed: {exc}"}
