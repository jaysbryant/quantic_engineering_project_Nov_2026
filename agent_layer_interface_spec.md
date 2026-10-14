# Agent Layer — Interface Spec (for kickoff freeze)

Owner: Tanu (agent layer) · For: Jay (product), Peter (quality) Status: DRAFT for the Oct 11 kickoff — once agreed, the tool schemas are frozen; later changes need team agreement. Repo: jaysbryant/quantic_engineering_project_Nov_2026 · Company: Geddes and Company (GC-#### employee IDs, cite policies as POL-005 §6.3).

This document pins the three contracts between my layer and yours so we can all build in parallel without collisions:

MCP tool schemas (I own; freeze for everyone).

Retriever interface (Peter provides to me by Oct 20).

Trace JSON schema (I provide to Jay for the UI trace panel).



## 1. MCP tool schemas (8 tools, stdio transport)

Server name: geddes-hr-tools. Transport: stdio (app spawns it as a subprocess). Tool kinds: rag (calls Peter's retriever) · mock (reads mock_data/*.json). Week-1 tools marked ⓵; Week-2 tools marked ⓶.

### Mock-data tools

#### lookup_employee_profile ⓵ (mock)

Look up a Geddes worker by ID.

Input:

```text
{ "employee_id": "GC-1042" }
```

Output:

```text
{ found, employee_id, name, email, worker_type, # "employee"|"contractor" hire_date, tenure_years, home_state, office, manager_id, manager_name, role, remote_status } — or { found: false, employee_id, message }.
```

#### check_pto_balance ⓵ (mock)

PTO balance in hours (Geddes accrues hourly; cap = 1.5× annual).

Input:

```text
{ "employee_id": "GC-1042" }
```

Output:

```text
{ found, employee_id, accrued_hours, used_hours, available_hours, annual_accrual_hours, # 120/160/200 by tenure tier accrual_cap_hours, # 180/240/300 carryover_hours, # 40 (CA: all up to cap) negative_allowed_hours, # -16 with manager approval sick_leave_hours, as_of_date }.
```

#### lookup_benefits_status ⓵ (mock)

Benefits enrollment.

Input:

```text
{ "employee_id": "GC-1042" }
```

Output:

```text
{ found, employee_id, medical_plan, dental, vision, hsa_enrolled, coverage_tier, retirement_401k_pct, enrollment_status, open_enrollment_window }.
```

#### create_mock_hr_ticket ⓶ (mock, WRITE — confirmation-gated)

Create a mock HR case in the HR Help Desk (POL-017).

Input:

```text
{ employee_id, category, summary, confirmed=false }
```

Behavior: with confirmed=false returns { status: "confirmation_required", preview:{...} }; only with confirmed=true (set after explicit user approval) returns { status: "created", ticket:{ ticket_id, ... } }.

#### draft_hr_email ⓶ (mock, draft only — never sends)

Input:

```text
{ to_name, subject, body }
```

Output:

```text
{ status: "draft", to, subject, body, note }.
```

### RAG-backed tools (call Peter's retriever — see §2)

#### search_policy_documents ⓶ (rag)

Semantic search across the whole policy corpus; returns cited snippets.

Input:

```text
{ query, k=5 }
```

Output:

```text
{ query, results:[ { doc_id, title, section, snippet, score, citation } ] } (citation like "POL-005 §6.3").
```

#### get_policy_section ⓶ (rag)

Fetch the most relevant section(s) of a specific policy.

Input:

```text
{ doc_id: "POL-005", query? } → filtered retrieval on that doc_id.
```

Output:

```text
{ doc_id, found, sections:[ { section, snippet, citation } ] }.
```

#### check_policy_compliance ⓶ (rag)

Retrieve governing policy evidence for a topic so the agent can reason. Returns evidence only — not an authoritative ruling.

Input:

```text
{ topic, details? }
```

Output:

```text
{ topic, evidence:[ { doc_id, section, snippet, citation } ], note }.
```

All tool schemas are defined formally (JSON Schema) in mcp/tools.py::TOOLS. This table is the human-readable freeze record.



## 2. Retriever interface — Peter provides to Tanu by Oct 20

My three RAG tools must call Peter's retriever rather than build retrieval. Proposed contract (matches what the tools need to return citations):

```python
# provided by the RAG layer (Peter). I import and call this; I do not build it.
def retrieve(
    query: str,
    k: int = 5,
    doc_filter: str | None = None,   # restrict to one doc_id, e.g. "POL-005"
) -> list[Chunk]: ...

# Chunk fields I depend on:
#   text: str          full chunk text (for the LLM context)
#   doc_id: str        e.g. "POL-005"
#   title: str         e.g. "Remote and Hybrid Work"
#   section: str       e.g. "6.3 Working from another state"
#   snippet: str       short quotable snippet for the UI/citation
#   score: float       similarity in [0,1], higher = better
#   citation: str      preformatted, e.g. "POL-005 §6.3"
```

Until Peter ships this, I develop against a stub retriever with the same signature so my tools and orchestrator are testable now, then swap in his import. Ask for Peter: please return citation preformatted as POL-xxx §y.z so the UI and eval are consistent, and exclude CORPUS_GUIDE.md from the index.



## 3. Trace JSON schema — Tanu provides to Jay (UI trace panel)

Every /chat response includes a trace array the UI renders. Step shapes:

```jsonc
{
  "trace": [
    { "step": 0, "type": "discovery",
      "detail": { "tools_discovered": ["lookup_employee_profile", "..."] } },
    { "step": 1, "type": "tool_call",
      "detail": { "tool": "check_pto_balance", "arguments": { "employee_id": "GC-1042" } } },
    { "step": 1, "type": "tool_result",
      "detail": { "tool": "check_pto_balance", "summary": "found=true; available_hours=62" } },
    { "step": 2, "type": "decision",
      "detail": { "action": "escalate" | "clarify" | "blocked_unconfirmed_write",
                  "reason": "..." } }
  ],
  "answer": "…grounded, cited answer…",
  "citations": [ { "doc_id": "POL-005", "section": "6.3", "citation": "POL-005 §6.3" } ],
  "tools_used": ["lookup_employee_profile", "check_pto_balance"]
}
```

type is one of discovery | tool_call | tool_result | decision. The panel can group by step. No hidden chain-of-thought is emitted — only these operational steps.



## 4. The two demo workflows (expected tool sequences)

PTO request guidance — lookup_employee_profile → check_pto_balance → search_policy_documents → draft_hr_email (after user confirms).

Remote-work eligibility (also the required multi-document question) — lookup_employee_profile → search_policy_documents (remote §POL-005 + security §POL-010 + tax) → get_policy_section → check_policy_compliance → create_mock_hr_ticket (after user confirms).



## 5. What I need from the team at kickoff

Agree & freeze the 8 tool schemas above (names + I/O).

Peter: confirm the retriever signature in §2 and the Oct 20 handoff; confirm citation format POL-xxx §y.z.

Jay: confirm the trace schema in §3 renders in the UI panel, and that /chat returns {answer, citations, trace, tools_used}.

Folder name: keep the MCP package as mcp_server/, not mcp/. A top-level mcp/ package shadows the installed mcp SDK (from mcp import ClientSession, from mcp.server.fastmcp import FastMCP), breaking both the server and the orchestrator. The brief allows "mcp/ or equivalent"; mcp_server/ is that equivalent. (Agree at kickoff.)

Confirm PTO is modeled in hours (per CORPUS_GUIDE), not days.
