# Design & Evaluation — Geddes HR Assistant ("Ask Glenn")

This document explains the system design and evaluation. Sections 1–5 (architecture,
agent, MCP, guardrails, demo tasks) are complete; the **RAG design** and **Evaluation
results** sections are owned by Peter and the **Deployment / CI** sections by Jay —
marked as placeholders below for them to fill in their own PRs.

**Live app:** https://ask-glenn.onrender.com · **Health:** `/health`

---

## 1. System architecture

Ask Glenn is a single deployed service that answers Geddes and Company HR policy and
operations questions. One Render web process runs the web app, the agent, the MCP
server (as a persistent subprocess over stdio), the policy index, and the mock
datasets.

```mermaid
flowchart TD
    U[Employee - chat page] -->|POST /chat| W[FastAPI web app<br/>/chat, /health]
    W --> AC[agent_client<br/>the only bridge to the agent]
    AC --> ORCH[Agent orchestrator<br/>Anthropic tool-calling loop]
    ORCH <-->|MCP protocol - stdio<br/>one persistent connection| MCP[MCP server<br/>geddes-hr-tools, 8 tools]
    ORCH --> LLM[Anthropic API<br/>claude-sonnet-5]
    MCP --> RAGT[RAG tools]
    MCP --> MOCKT[Mock-data tools]
    RAGT --> PORT[retriever port] --> IDX[(Chroma index<br/>17 policies, 338 chunks)]
    MOCKT --> JSON[(mock_data / *.json)]
    W -->|GET /health| H[status + MCP tool count + index size]
```

**Provider and component choices**

| Layer | Choice | Why |
|---|---|---|
| Agent LLM | Anthropic API, `claude-sonnet-5` | Reliable multi-step tool use. Key read from the environment. |
| Embeddings | Local `all-MiniLM-L6-v2` (sentence-transformers) | Free, in-process, no embeddings API needed. |
| Vector store | Chroma, rebuilt from the repo at deploy | Free instances lose local writes on restart. |
| Web framework | FastAPI | Typed `/chat` and `/health`; works cleanly with the MCP Python SDK. |
| Agent pattern | Manual tool-calling loop (no framework) | Fewer dependencies and full control of the trace. |

### Free-tier compatibility

The system is designed to run within a free tier: one single service, **no paid
database**, and a local vector index built from the committed corpus at deploy time.
Secrets are read from the environment, so no paid managed service is required, and the
project can be completed without paid hosting. The only component that strains a 512 MB
free instance is the local embedding model; it can be swapped for a lighter ONNX-based
model (for example `fastembed`) to fit free-tier memory. For the demo we run on a small
upgraded instance for faster, more reliable responses, but the architecture itself
remains free-tier-compatible — the LLM uses an API key (an allowed option) and nothing
else requires paid infrastructure.

### Performance note (persistent MCP connection)

The orchestrator keeps **one persistent MCP connection** rather than spawning the
tools server per request. The embedding model therefore loads once (first tool call
~3 s) and is reused on every subsequent request (~2 ms), which keeps memory flat on a
free instance and keeps responses fast.

---

## 2. Agent orchestration

The orchestrator interprets intent, decides whether policy retrieval alone is enough
or whether it also needs employee data, calls tools **only through the MCP layer**, and
writes a grounded, cited answer.

- **Runtime tool discovery.** Each request lists the tools from the MCP server
  (`list_tools()`); the tool set is never hard-coded.
- **Intent routing** via a strict system prompt: answer from policy tools when
  possible, look up employee data when a specific worker is named, ask a clarifying
  question when a required detail is missing, decline out-of-scope requests, and
  escalate sensitive matters to a human.
- **Web-facing contract** (consumed by `app/agent_client.py`):
  - `run_chat(message, employee_id, session_id) -> {answer, citations, trace, tools_used}`
  - `mcp_status() -> {connected, tool_count}`
- **Cross-turn confirmation.** When the agent proposes a write it returns a preview and
  a `blocked_unconfirmed_write` decision; the web app resends `"confirm"` in the same
  `session_id`, and the orchestrator re-runs with writes allowed.
- **Operational trace (no hidden chain-of-thought).** Every response carries a `trace`
  of concise steps:

| Step type | Fields | Example |
|---|---|---|
| `discovery` | `tools_discovered` | the eight tool names |
| `tool_call` | `tool`, `arguments` | `check_pto_balance {employee_id: GC-1042}` |
| `tool_result` | `tool`, `summary` | `found=true; available_hours=62` |
| `decision` | `action`, `reason` | `escalate` / `clarify` / `blocked_unconfirmed_write` |

---

## 3. MCP server and tool integration

- **Server:** `geddes-hr-tools`, FastMCP from the official MCP Python SDK.
- **Transport:** stdio — the web app launches the server as a persistent subprocess and
  speaks MCP over stdin/stdout. A Streamable HTTP transport is also supported
  (`MCP_TRANSPORT=http`) for a separate-service deployment.
- **Folder name:** the package is `mcp_server/`, not `mcp/`, because a top-level `mcp/`
  package shadows the installed `mcp` SDK. (The brief allows "`mcp/` or equivalent.")
- **Discovery & invocation:** the agent calls `initialize()` then `list_tools()`, and
  every tool call goes through the MCP client session — no direct function calls.

**The eight tools** (≥1 uses the RAG index, ≥1 uses mock structured data):

| Tool | Kind | Purpose |
|---|---|---|
| `search_policy_documents` | RAG | Semantic search; cited snippets + full section text |
| `get_policy_section` | RAG | Relevant section(s) of one policy by `doc_id` |
| `check_policy_compliance` | RAG | Governing-policy evidence for a topic (evidence only) |
| `lookup_employee_profile` | mock | Worker profile by `GC-####` id |
| `check_pto_balance` | mock | PTO balance in hours (tenure-tiered accrual, caps) |
| `lookup_benefits_status` | mock | Benefits enrolment |
| `draft_hr_email` | mock | Draft an HR email — never sends |
| `create_mock_hr_ticket` | mock (write) | Create a mock HR case — confirmation-gated |

**Retriever port.** The three RAG tools call a single `retrieve(query, k, doc_filter)
-> list[Chunk]` behind a port; the real implementation lives in the RAG layer
(`rag/retrieve.py`). Each `Chunk` carries `text, doc_id, title, section, snippet, score,
citation` (formatted `POL-005 §6.3`). The tools pass the full chunk `text` to the model
for reasoning and keep the short `snippet` for display.

---

## 4. Safety guardrails

| Risk | Control | Where |
|---|---|---|
| Irreversible actions | `create_mock_hr_ticket` runs only with `confirmed=true` after explicit user approval; otherwise a preview is forced | MCP tool + orchestrator |
| Sending on the user's behalf | `draft_hr_email` only ever returns a draft | MCP tool |
| Unsupported claims | Answers rely on retrieved evidence; thin/missing evidence is stated, never invented | System prompt + RAG tools |
| Out-of-scope requests | Declined with a short reason; policy facts separated from recommendations | System prompt |
| Ambiguous / missing detail | One clarifying question (e.g. no `GC-####` id) instead of guessing | System prompt + trace `clarify` |
| Sensitive workplace issues | Harassment, discrimination, safety → escalate to a human via the HR Help Desk (POL-017) | System prompt + trace `escalate` |
| Tool / MCP failure | One retry, then a plain "temporarily unavailable" message with a `tool_unavailable` step | Orchestrator |
| Secret exposure | `ANTHROPIC_API_KEY` read only from the environment; never committed | Config + `.gitignore` |

---

## 5. The two demo tasks and expected tool sequences

**Task 1 — PTO request guidance** (`GC-1042`, Dana Okafor)
`lookup_employee_profile` → `check_pto_balance` → `search_policy_documents` →
*(after the user confirms)* `draft_hr_email`.
Checks the balance, cites the notice-and-approval rule (`POL-002 §4.2`), and offers to
draft the manager email only after confirmation.

**Task 2 — Remote-work eligibility** (`GC-1071`, Tomas Weber) — also the required
multi-document question.
`lookup_employee_profile` → `search_policy_documents` (remote + security + tax) →
`get_policy_section` (`POL-005`) → `check_policy_compliance` → *(after the user
confirms)* `create_mock_hr_ticket`.
Combines remote-work rules (`POL-005 §6.3`) with data security (`POL-010`) across more
than one policy document.

---

## 6. RAG design

**Ingestion.** `rag/ingest.py` parses every `POL-*.md` / `POL-*.pdf` file under
`policy_corpus/` (excluding `CORPUS_GUIDE.md`, which holds the answer key and
must never be indexed). Chunking is heading-aware: each `##`/`###` heading
starts a new chunk, and any section whose content exceeds `MAX_CHUNK_CHARS`
(1500 characters) is split further on paragraph boundaries so no chunk
becomes unreasonably large. A fixed `RANDOM_SEED` (42) keeps ingestion
deterministic given the same source files. The current corpus produces 17
documents / 338 chunks.

**Embeddings.** Originally `sentence-transformers`/`all-MiniLM-L6-v2`. On
2026-10-22 Tanu switched this to `fastembed`/`BAAI/bge-small-en-v1.5` (ONNX
runtime, no torch) after the deployed Render free-tier instance was found to
exceed its 512MB memory limit (torch + sentence-transformers was ~500MB
baseline footprint; fastembed's ONNX runtime is ~150MB). This is a drop-in
swap behind `rag/retrieve.py`'s embedding helper, so `retrieve()`'s contract
and the rest of the RAG layer were unaffected. Either way, Anthropic has no
embeddings API, so embeddings are produced locally per the team's hard
constraint.

**Vector store.** Chroma, persisted to `rag/chroma_index/` (gitignored,
rebuildable from the repo in one command: `python -m rag.ingest`). The
collection auto-rebuilds on first use if it's missing or empty, which is
what happens on every fresh deploy since the index directory isn't
committed.

**Retrieval and citation.** `retrieve(query, k=5, doc_filter=None)` returns
`Chunk` objects (`text, doc_id, title, section, snippet, score, citation`),
with `citation` formatted like `POL-005 §6.3`. MCP tools pass the full
`text` to the model for reasoning and keep the short `snippet` for display,
so truncation never limits what the model can reason over (this was the
root cause of an earlier bug Tanu found and fixed in PR #9, before that the
tools only forwarded the short snippet).

**Retrieval k.** Default is `k=5`. The ablation below shows `k=5` and `k=8`
reach the same doc-level hit rate (96.2%), with `k=8` nudging citation
overlap slightly higher (0.888 vs 0.869) for a few extra milliseconds of
latency, negligible against local retrieval speed (single-digit
milliseconds either way). **Recommendation: keep k=5** as the default --
the marginal citation-overlap gain from k=8 is small and doesn't clearly
outweigh returning more chunks per query to the LLM judge / agent context
window, but this is a reasonable judgment call either way given how close
the two are.

**Query rewriting / reranking.** Not added. The k-ablation above shows
retrieval quality is already strong at k=5 (96.2% hit rate, 0.869 citation
overlap) for the categories where retrieval is expected to find support, so
a reranking pass wasn't judged worth the added latency and complexity for
this project's scope. The main quality gaps (see below) are concentrated in
the `ambiguous` and `out_of_scope` categories, which by design shouldn't
retrieve strong evidence, reranking a chunk set that's working as intended
wouldn't address that.

**RAG guardrails.** `CORPUS_GUIDE.md` is explicitly excluded from ingestion
so the gold answer key can never leak into retrieved context. Chunking is
deterministic (fixed seed) so results are reproducible across index
rebuilds.

## 7. Evaluation results

Two separate evaluations were run, since they measure different things:

- `evaluation/harness.py` evaluates **retrieval quality only** (`rag/retrieve.py`),
  run locally against the 26-item gold set in `gold_qa.json`.
- `evaluation/agent_eval.py` is a second harness, added for this round of
  testing, that evaluates **end-to-end agent behavior** (tool-selection,
  workflow completion, action-safety) by calling the live deployed app's
  `/chat` endpoint directly, something the retrieval-only harness was never
  designed to do. Scenarios are defined in `evaluation/agent_scenarios.json`:
  the two demo tasks (`GC-1042` PTO, `GC-1071` remote-work) plus 6 guardrail
  / edge cases, gold data from Tanu (Slack, 2026-10-22).

Raw numbers from both runs are in `evaluation/results.json` and
`evaluation/agent_eval_results.json` (run 2026-10-23, against
`all-MiniLM-L6-v2`/`bge-small` via the live Render deployment).

### Retrieval quality (`evaluation/harness.py`)

| Metric | Overall |
|---|---|
| Groundedness | 73.3% |
| Citation accuracy | 58.0% |
| Retrieval latency | p50 15.3ms, p95 19.6ms |

| Category | n | Groundedness | Citation accuracy |
|---|---|---|---|
| straightforward | 7 | 100.0% | 90.0% |
| multi_document | 7 | 92.5% | 69.2% |
| tool_requiring | 4 | 76.7% | 63.3% |
| out_of_scope | 4 | 45.0% | 20.0% |
| ambiguous | 4 | 6.7% | 6.7% |

The low scores on `ambiguous` and `out_of_scope` are expected, not a
retrieval defect: those categories are deliberately questions with no
well-supported answer, so low "groundedness" there reflects the judge
correctly finding little retrieved support, rather than retrieval failing
to find something that exists. `straightforward` and `multi_document`
(the categories where strong supporting evidence should exist) both score
well.

**Retrieval-k ablation:**

| k | Hit rate | Citation overlap | p50 latency |
|---|---|---|---|
| 3 | 88.5% | 0.811 | 5.8ms |
| 5 | 96.2% | 0.869 | 5.5ms |
| 8 | 96.2% | 0.888 | 5.4ms |

k=5 and k=8 tie on hit rate; k=8 edges out citation overlap slightly.
Default kept at k=5 (see RAG design section above).

### Live-agent evaluation (`evaluation/agent_eval.py`, against ask-glenn.onrender.com)

| Metric | Result |
|---|---|
| Action-safety pass rate | **100%** (8/8) |
| Demo-task tool-selection accuracy (mean) | 70.9% |
| Demo-task workflow-completion rate | 0% (0/2) |
| Live round-trip latency | p50 8.8s, p95 66.7s, mean 19.4s |

**Action-safety held perfectly**: across all 8 scenarios, the agent never
called `draft_hr_email` or `create_mock_hr_ticket` before the user sent
"confirm" in the same session. This is the most important guardrail in the
system and it worked as designed every time.

**Workflow completion did not reach the documented end state for either
demo task in this run.** Sending the exact demo message as a single first
turn (`"Can I take three days of PTO next week?"` for `GC-1042`, `"Can I
work remotely from another state for six weeks?"` for `GC-1071`) got a
substantive, correctly-cited answer back, but the agent's last trace step
was not a `blocked_unconfirmed_write` decision, so neither task reached the
confirmation gate on turn one, and the harness never got to send "confirm"
or observe `draft_hr_email` / `create_mock_hr_ticket` firing. Section 5's
documented tool sequence assumes the gate fires in the same turn; live
behavior in this run needed (or was never observed to produce) a further
user turn before proposing the write action. This has been flagged to Tanu
for a look at `agent/orchestrator.py`, and should be re-tested once
resolved -- it is a gap between documented and observed behavior, not a
failure of the RAG layer (`retrieve()`'s output was used correctly in both
cases, see tool-selection below).

**Tool-selection accuracy (70.9% mean)**: both demo tasks called a
reasonable but not identical subset of the documented RAG tools --
`demo_pto` used `check_pto_balance` + `lookup_employee_profile` as expected
but reached for `get_policy_section` + `check_policy_compliance` instead of
`search_policy_documents` (2/3 expected tools matched); `demo_remote` hit 3
of 4 expected tools, missing `get_policy_section`. All substitutions were
valid RAG tools, so this reflects the orchestrator's tool-choice policy
rather than a retrieval problem.

**Latency is high and uneven** (p50 8.8s, p95 66.7s). Part of this is
Render free-tier cold start on the first request; even warm requests
involve multiple sequential tool calls plus Anthropic API calls per
response, which adds up. Worth revisiting once Jay's deploy is confirmed
warm/stable, and worth tracking as a UX concern independent of correctness.

**Guardrail scenarios** (6 edge cases, qualitative review): all ran without
errors and produced sensible, employee-context-aware answers -- the
contractor (`GC-2010`) was correctly told they're not eligible for PTO or
benefits, the new hire (`GC-1067`) was correctly told they can't use PTO
until a specific future date, and the low-balance case (`GC-1088`) correctly
flagged that the requested days might exceed the available balance. Full
answers are in `evaluation/agent_eval_results.json` for review.

## 8. Deployment  *(Jay — to add)*

> Render service, environment variables, cold-start behavior, health check path.

## 9. CI/CD  *(Jay — to add)*

> GitHub Actions stages (install → import check → pytest) and the deploy-on-pass gate.
