"""The two required demo workflows (agent layer — Tanu).

Each workflow is realized by the LLM orchestrator calling MCP tools. This module
(1) documents the canonical tool sequence for each, used by the design docs and the
evaluation, and (2) provides a deterministic `simulate()` that runs the tool
sequence directly WITHOUT the LLM — a no-API-key smoke harness and a safe fallback
for Jay's one-click demo buttons.

`simulate()` does not synthesize a natural-language answer (that is the LLM's job);
it proves the tools compose and returns the trace + collected citations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from mcp_server.tools import call_tool


@dataclass
class Workflow:
    id: str
    name: str
    description: str
    tool_sequence: List[str]
    requires_confirmation: bool


WORKFLOWS: Dict[str, Workflow] = {
    "pto_request": Workflow(
        id="pto_request",
        name="PTO request guidance",
        description="Check a worker's PTO balance and the governing policy, then "
                    "draft (after confirmation) a request email.",
        tool_sequence=[
            "lookup_employee_profile",
            "check_pto_balance",
            "search_policy_documents",
            "draft_hr_email",  # after user confirms
        ],
        requires_confirmation=True,
    ),
    "remote_work_eligibility": Workflow(
        id="remote_work_eligibility",
        name="Remote-work eligibility",
        description="Determine whether a worker can work remotely from another "
                    "state/country by combining their profile with remote, security, "
                    "and tax policy, then open (after confirmation) an HR ticket. "
                    "Also covers the required multi-document question.",
        tool_sequence=[
            "lookup_employee_profile",
            "search_policy_documents",
            "get_policy_section",
            "check_policy_compliance",
            "create_mock_hr_ticket",  # after user confirms
        ],
        requires_confirmation=True,
    ),
}


@dataclass
class SimStep:
    tool: str
    arguments: Dict[str, Any]
    result_summary: str


@dataclass
class SimResult:
    workflow: str
    steps: List[SimStep] = field(default_factory=list)
    citations: List[str] = field(default_factory=list)
    confirmed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workflow": self.workflow,
            "confirmed": self.confirmed,
            "steps": [s.__dict__ for s in self.steps],
            "citations": self.citations,
        }


def _summ(res: Dict[str, Any]) -> str:
    if "results" in res:
        return f"{len(res['results'])} snippet(s)"
    if "sections" in res:
        return f"{len(res['sections'])} section(s)"
    if "evidence" in res:
        return f"{len(res['evidence'])} evidence item(s)"
    if "status" in res:
        return f"status={res['status']}"
    if "found" in res:
        return f"found={res['found']}"
    return "ok"


def _collect_citations(res: Dict[str, Any], sink: List[str]) -> None:
    for key in ("results", "sections", "evidence"):
        for item in res.get(key, []) or []:
            c = item.get("citation")
            if c and c not in sink:
                sink.append(c)


def simulate(
    workflow_id: str,
    employee_id: str,
    query: str,
    confirm: bool = False,
) -> SimResult:
    """Run a workflow's tool sequence directly (no LLM). Write/draft steps only
    execute for real when confirm=True (otherwise they return a preview)."""
    wf = WORKFLOWS[workflow_id]
    out = SimResult(workflow=workflow_id, confirmed=confirm)

    def record(tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
        res = call_tool(tool, args)
        out.steps.append(SimStep(tool=tool, arguments=args, result_summary=_summ(res)))
        _collect_citations(res, out.citations)
        return res

    if workflow_id == "pto_request":
        record("lookup_employee_profile", {"employee_id": employee_id})
        record("check_pto_balance", {"employee_id": employee_id})
        record("search_policy_documents", {"query": query or "PTO request notice and approval"})
        record("draft_hr_email", {
            "to_name": "People Operations",
            "subject": f"PTO request for {employee_id}",
            "body": "Draft PTO request pending employee confirmation.",
        })

    elif workflow_id == "remote_work_eligibility":
        record("lookup_employee_profile", {"employee_id": employee_id})
        record("search_policy_documents", {"query": query or "work remotely from another state or country"})
        record("get_policy_section", {"doc_id": "POL-005", "query": query or "another state international"})
        record("check_policy_compliance", {"topic": "remote work eligibility", "details": query})
        record("create_mock_hr_ticket", {
            "employee_id": employee_id,
            "category": "remote_work_request",
            "summary": query or "Remote-work eligibility review",
            "confirmed": confirm,
        })

    else:  # pragma: no cover
        raise ValueError(f"Unknown workflow: {workflow_id}")

    return out
