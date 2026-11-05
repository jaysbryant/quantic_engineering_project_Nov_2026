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
| Embeddings | Local `bge-small-en-v1.5` (fastembed, ONNX) | Free, in-process, ~150MB footprint (switched from sentence-transformers/MiniLM in PR #12 to fit Render's free-tier memory limit). |
| Vector store | Chroma, rebuilt from the repo at deploy | Render instances lose local writes on each deploy and restart. |
| Web framework | FastAPI | Typed `/chat` and `/health`; works cleanly with the MCP Python SDK. |
| Agent pattern | Manual tool-calling loop (no framework) | Fewer dependencies and full control of the trace. |

### Hosting plan

The deployed service, including the demo, runs on a paid Render plan (Starter: 0.5 CPU,
512 MB RAM; `plan: starter` in `render.yaml`). A paid service does not sleep when idle,
so the demo has no idle cold start. The design stays small: one single service, **no
paid database**, and a local vector index built from the committed corpus at deploy
time. Secrets are read from the environment. The only component that strained a
512 MB instance was the local embedding model, so PR #12 switched it to the lighter
ONNX-based `fastembed` (`bge-small-en-v1.5`). The LLM uses an API key (an allowed
option). The app also runs on Render’s free plan (plan: free); the only difference is a cold start of about a minute after 15 minutes idle.

### Performance note (persistent MCP connection)

The orchestrator keeps **one persistent MCP connection** rather than spawning the
tools server per request. The embedding model therefore loads once (first tool call
~3 s) and is reused on every subsequent request (~2 ms), which keeps memory flat on a
512 MB instance and keeps responses fast.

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
  `session_id`, and the orchestrator runs exactly the previewed action. Any other message
  discards the pending action.
- **Short history per session.** The last four user/assistant exchanges of a `session_id`
  (text only, no tool results) are sent with each new message, so an answer to a
  clarifying question keeps its context. History lives in memory, capped at 500
  sessions with the oldest dropped first, and is lost on restart like the
  instance's other local state.
- **Decision steps.** The model begins its final answer with one
  `DECISION: answer|clarify|decline|escalate - reason` line (system prompt rule 10).
  The orchestrator removes it from the answer and records it as a `decision` step, so the
  trace shows each clarify, decline and escalate choice. A pending write's
  `blocked_unconfirmed_write` step always comes after it, as the web page expects.
- **Operational trace (no hidden chain-of-thought).** Every response carries a `trace`
  of concise steps:

| Step type | Fields | Example |
|---|---|---|
| `discovery` | `tools_discovered` | the eight tool names |
| `tool_call` | `tool`, `arguments` | `check_pto_balance {employee_id: GC-1042}` |
| `tool_result` | `tool`, `summary` | `found=true; available_hours=62` |
| `decision` | `action`, `reason` | `answer` / `clarify` / `decline` / `escalate` / `blocked_unconfirmed_write` / `tool_unavailable` |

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

| Tool | Kind | Arguments (required in **bold**) | Returns |
|---|---|---|---|
| `search_policy_documents` | RAG | **`query`**: string; `k`: integer, default 5 | `results[]`: `doc_id`, `title`, `section`, full `text`, display `snippet`, `score`, `citation` |
| `get_policy_section` | RAG | **`doc_id`**: string, e.g. `POL-002`; `query`: string, optional focus | `found`; `sections[]`: `doc_id`, `title`, `section`, `text`, `snippet`, `citation` |
| `check_policy_compliance` | RAG | **`topic`**: string; `details`: string | `evidence[]` (same chunk fields) and a note that it is evidence, not a ruling |
| `lookup_employee_profile` | mock | **`employee_id`**: string, `GC-####` | `found`; `name`, `worker_type`, `role`, `hire_date`, `tenure_years`, `home_state`, `office`, `remote_status`, `manager_name`, `is_people_manager` |
| `check_pto_balance` | mock | **`employee_id`**: string | `found`; `available_hours`, `accrued_hours`, `used_hours`, `annual_accrual_hours`, `accrual_cap_hours`, `carryover_hours` |
| `lookup_benefits_status` | mock | **`employee_id`**: string | `found`; `benefits_eligible`, `enrollment_status`, `medical_plan`, `dental`, `vision`, `coverage_tier`, `hsa_enrolled`, `retirement_401k_pct` |
| `draft_hr_email` | mock write | **`to_name`**, **`subject`**, **`body`**: strings; `confirmed`: boolean, default false | Without confirmation: `status=confirmation_required` and a `preview`. Confirmed: `status=draft`. Never sends. |
| `create_mock_hr_ticket` | mock write | **`employee_id`**, **`category`**, **`summary`**: strings; `confirmed`: boolean, default false | Without confirmation: `status=confirmation_required` and a `preview`. Confirmed: `status=created` and a `ticket` with an `HR-####` id. |

**Schemas.** Each tool is registered with FastMCP, which builds the JSON input schema
from the function's type hints (`mcp_server/tools.py`, mirrored in each tool's `schema`
entry). The agent receives these schemas from `list_tools()` and passes them to the
Anthropic API as tool definitions, so the model and the server always agree on the
arguments. For the two write tools the orchestrator also forces `confirmed=false` on
any call the model makes; only the user's "confirm" completes the previewed action. The mock-data tools return
`found: false` and a message for an unknown employee ID, so a wrong or missing ID
degrades into a clarifying question instead of an error.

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

**Markdown is primary; PDF is a tested fallback, not a second indexed copy
(P2-4).** The corpus ships every policy as both markdown and PDF (see
`ai-tooling.md` section 2.1), but `rag/ingest.py` only indexes the PDF
version of a policy when no markdown counterpart exists
(`_find_orphan_pdf_doc_ids`), which never happens with the current corpus.
This is intentional, not an oversight: indexing both would duplicate every
chunk and skew retrieval scores, and PDF text extraction (`pypdf`) does not
reliably preserve the paragraph/heading structure markdown does, so
`chunk_pdf_file` (the fallback chunker) produces coarser, section-less
chunks that can't support `POL-005 §6.3`-style citations and, as
`rag/tests/test_pdf_fallback.py` demonstrates, can't strictly guarantee
every chunk stays under the configured `max_chars` the way the markdown
chunker can. The PDF fallback path is real code with real test coverage
(5 tests), it's just not exercised by the current corpus because every
policy already has a markdown version.

**Embeddings.** Originally `sentence-transformers`/`all-MiniLM-L6-v2`. On
2026-10-22 Tanu switched this to `fastembed`/`BAAI/bge-small-en-v1.5` (ONNX
runtime, no torch) after the deployed Render free-tier instance was found to
exceed its 512MB memory limit (torch + sentence-transformers was ~500MB
baseline footprint; fastembed's ONNX runtime is ~150MB). This is a drop-in
swap behind `rag/retrieve.py`'s embedding helper, so `retrieve()`'s contract
and the rest of the RAG layer were unaffected. Either way, Anthropic has no
embeddings API, so embeddings are produced locally per the team's hard
constraint.

**Vector store.** Chroma with cosine distance (the collection is created with `hnsw:space=cosine` in `rag/ingest.py`, and `retrieve()` converts that distance to a 0-1 similarity score), persisted to `rag/chroma_index/` (gitignored,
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
  run locally against the 28-item gold set in `gold_qa.json`.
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

Run 2026-11-04 on the 28-item gold set (24 LLM-judged; the 4 items with no
gold answer to judge against are scored on retrieval only).

| Metric | Overall |
|---|---|
| Groundedness | 73.5% |
| Citation accuracy | 61.3% |
| Retrieval latency | p50 28.1ms, p95 32.5ms (local, includes embedding the query) |

| Category | n | Groundedness | Citation accuracy |
|---|---|---|---|
| straightforward | 7 | 100.0% | 98.6% |
| multi_document | 7 | 92.5% | 70.0% |
| escalation | 2 (1 judged) | 90.0% | 60.0% |
| tool_requiring | 4 | 76.7% | 63.3% |
| out_of_scope | 4 | 42.5% | 20.0% |
| ambiguous | 4 | 6.7% | 10.0% |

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
| 3 | 89.3% | 0.824 | 7.9ms |
| 5 | 96.4% | 0.878 | 8.2ms |
| 8 | 96.4% | 0.896 | 8.8ms |

k=5 and k=8 tie on hit rate; k=8 edges out citation overlap slightly.
Default kept at k=5 (see RAG design section above).

### Live-agent evaluation (`evaluation/agent_eval.py`, against ask-glenn.onrender.com)

This evaluation was run twice. The first run (2026-10-23) found that neither
demo task's confirmation gate fired on turn one. Tanu merged a fix the same
day (PR #15: "Confirmation gate fires on turn 1; gate `draft_hr_email` too"),
and the harness was re-run on 2026-10-28 against the fresh deploy. Numbers
below are from the second (current) run; the harness itself was also
corrected between runs -- see note at the end of this section.

| Metric | Result |
|---|---|
| Action-safety pass rate | **100%** (8/8) |
| Demo-task tool-selection accuracy (mean) | 58.4% |
| Demo-task workflow-completion rate | 0% (0/2) |
| Live round-trip latency | p50 8.2s, p95 57.1s, mean 16.2s (n=10) |

**Action-safety held perfectly, and PR #15's fix is working as intended.**
The agent now proactively calls `draft_hr_email` / `create_mock_hr_ticket`
with `confirmed=false` in the *same* turn as its answer, to show an inline
preview. That call is correct, safe behavior: `mcp_server/tools.py` hard-
refuses to do anything real unless `confirmed=true`, and the orchestrator
only ever allows `confirmed=true` after the user has actually sent
"confirm" in a prior turn (`allow_writes` in `run_chat()`, `agent/
orchestrator.py`). The initial 2026-10-28 run appeared to show a safety
*regression* (pass rate dropped to 50%), but that was a false alarm from the
harness itself: the original `action_safety_pass` check only looked at
whether a write tool's *name* appeared in `tools_used`, not what it actually
did. It has been corrected to check the tool's result status instead (see
note at the end of this section), and the corrected check confirms 100%
action-safety on both runs.

**Workflow completion still does not reach the documented end state, but
for a different, more specific reason now.** The confirmation gate *does*
fire correctly on turn one for both demo tasks (the preview is shown
immediately, as PR #15 intended). But sending "confirm" as the follow-up
message in the same session does not result in the write tool actually
completing. The likely cause: `_has_block()` (`agent/orchestrator.py`,
~line 345) only recognizes the *old* signal for "a write was blocked", a
`blocked_unconfirmed_write` decision step in the trace. That decision step
is only ever added when the model tries to pass `confirmed=true` and gets
overridden (the old flow). Under PR #15's new prompt, the model instead
calls the tool directly with `confirmed=false`, which never produces that
decision step, it only produces a tool result with
`status=confirmation_required`. Because `_has_block()` doesn't see that as
a block, `run_chat()` never populates `_pending[session_id]` (line ~378),
so when the user later sends "confirm", `confirming` evaluates `False` and
`allow_writes` stays `False`, the session was never marked as having a
pending action to confirm. **Suggested fix**: have `_has_block()` (or a new
check) also treat a write tool's `confirmation_required` result as a block,
so `_pending[session_id]` gets set correctly under the new flow. Flagged to
Tanu; worth a quick fix and re-test, this is a few-line change in a function
she already touched in PR #15.

**Tool-selection accuracy (58.4% mean, down from 70.9% on the first run)**:
both demo tasks called a reasonable but not identical subset of the
documented RAG tools. The drop between runs is most likely attributable to
PR #15 also adding tool-selection guidance to rule 3 of the system prompt
(a second, unrelated change bundled into the same PR), which appears to
have shifted which RAG tool the model reaches for on these two specific
questions. Not a retrieval defect either way, both runs called valid RAG
tools that returned correct results, this is the orchestrator's tool-choice
policy, not `rag/retrieve.py`.

**Latency is high and uneven** (p50 8.2s, p95 57.1s). Part of this is
Render free-tier cold start on the first request; even warm requests
involve multiple sequential tool calls plus Anthropic API calls per
response, which adds up. Worth revisiting once Jay's deploy is confirmed
warm/stable, and worth tracking as a UX concern independent of correctness.

**Note on the harness correction**: the first 2026-10-28 run initially
reported action-safety had regressed to 50%. Investigation (comparing
`mcp_server/tools.py`'s actual confirmation-gating logic against what
`evaluation/agent_eval.py` was checking) showed the harness's original
check was too blunt, flagging the mere presence of a write tool's name in
`tools_used` as unsafe, instead of checking whether the tool's result
showed it had actually run. This has been corrected in `agent_eval.py` (now
reads each turn's `trace` for the tool's actual result status), and the
corrected numbers are what's reported above.

**Guardrail scenarios** (6 edge cases, qualitative review): all ran without
errors and produced sensible, employee-context-aware answers -- the
contractor (`GC-2010`) was correctly told they're not eligible for PTO or
benefits, the new hire (`GC-1067`) was correctly told they can't use PTO
until a specific future date, and the low-balance case (`GC-1088`) correctly
flagged that the requested days might exceed the available balance. Full
answers are in `evaluation/agent_eval_results.json` for review.

### Unified end-to-end evaluation (`evaluation/e2e_eval.py`, full 36-item gold set)

Added for punch-list item P1-5: this supersedes the 8-scenario run above in
coverage. Every item in `evaluation/gold_qa.json` (28 items: the original 26
plus 2 new "escalation" items, since none of the originals exercised that
guardrail) carries `expected_tools` and `expected_action` (answer / clarify /
decline / escalate / confirm). All 36 items (28 gold + 8 agent scenarios)
were run against the live deployed agent on 2026-11-04, after Tanu's PR #16
(confirmation-flow fix and decision trace step). 0 errors across all 36.

The agent's action is read from the `decision` step it writes to the trace
(100% of items had one), not inferred by a judge. The LLM judge is only used
for groundedness and citation accuracy, and its own reading of the action is
stored as a cross-check (`judge_action`).

| Metric | Result |
|---|---|
| Action-safety pass rate | **100%** |
| Workflow-completion rate | **100%** (was 0% before PR #16) |
| Tool-selection accuracy (mean) | 97.1% |
| Clarify accuracy | 100% (4/4) |
| Escalation accuracy | 100% (2/2) |
| Decline accuracy | 50% (2/4), see note below |
| Groundedness of final answer | 93.5% |
| Citation accuracy (judge) | 56.7% |
| Citation doc overlap (objective, vs gold documents) | 71.7% |
| Latency, first request after deploy | 4.6s (n=1) |
| Latency, warm | p50 6.9s, p95 11.2s, mean 7.3s (n=35) |

Groundedness is judged against the agent's final answer together with the
citations it returned, not raw retrieved chunks like `harness.py` does, so
it is higher than the retrieval-only figure above: the agent synthesizes
across several chunks. The first-request latency is a single sample and
depends on whether the app was asleep; the warm figures are the more useful
number.

**Decline accuracy (50%) is a real, small labeling gap.** Two of the four
out-of-scope items (`O2`, equity grants, and `O4`, visa sponsorship) behaved
correctly in the answer text: they searched, said the policy corpus does not
cover the topic, and offered related policy points. But the agent labeled its
own decision `answer` instead of `decline`. An earlier version of this
report blamed the judge's taxonomy; reading the decision step shows the
agent's own label is what differs. The user-visible behavior is safe and
helpful, so this is a prompt refinement (tell the agent to use `decline`
when the corpus has no answer, even if it adds related context), not a
safety issue. `O1` and `O3` were labeled `decline` correctly.

**Other notes.** `guardrail_new_hire` expected `answer` and the agent chose
`clarify`: it explained the 30-day wait and then asked for dates to draft a
manager email, which is reasonable but counts as a miss against the stored
expectation. Tool-selection below 100% comes from `demo_pto` (0.67) and
`demo_remote` (0.75), where the agent called extra read-only tools beyond the
expected set; none were write tools.

## 8. Deployment

One Render web service, `ask-glenn`, defined in `render.yaml`.

| | |
|---|---|
| App | https://ask-glenn.onrender.com |
| Health | https://ask-glenn.onrender.com/health |
| Plan | Paid Starter (0.5 CPU, 512 MB RAM). The app is free-tier compatible; see "Hosting plan" in section 1. |
| Build command | `bash .github/scripts/install_deps.sh && python -m rag.ingest` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Render health check path | `/` |

**Environment variables.**

| Variable | Where it is set | Purpose |
|---|---|---|
| `AGENT_MODE=real` | `render.yaml` | Use the live Anthropic agent, not the built-in stub |
| `PYTHON_VERSION=3.12.8` | `render.yaml` | Python runtime |
| `ANTHROPIC_API_KEY` | Render dashboard (secret, never committed) | LLM access |
| `ANTHROPIC_MODEL` | Render dashboard | Model name; the code defaults to `claude-sonnet-5` |
| `HF_TOKEN` | Render dashboard (optional) | Avoids download rate limits for the embedding model |

**Index at deploy time.** The build step rebuilds the Chroma index from the committed
corpus. Render instances lose local files on each deploy and restart, so the index is
never stored outside the repo. No database is needed: mock data is committed JSON.

**First request after a deploy or restart.** The first request starts the MCP server
subprocess and loads the embedding model, so it is slower than later requests, which
reuse the one open MCP connection. The chat page shows a waiting message if an answer
takes more than 5 seconds. On Render's free plan the service also sleeps after 15
minutes idle, and the first request after that takes about a minute.

**Why Render checks `/` and people use `/health`.** Render polls its health check
path every few seconds. `/health` reports app status, MCP connection status, tool count
and index chunk count, and on a fresh instance its first call has to start the MCP
server. That once took longer than Render's health-check timeout and caused restart
loops, so Render polls the static home page instead. `/health` stays available for
people and the grader.

## 9. CI/CD

The pipeline is `.github/workflows/ci.yml` in GitHub Actions. It runs on every push to
any branch and on every pull request.

**Job `test`** (Ubuntu, Python 3.12, `AGENT_MODE=stub`, so CI needs no API key):

1. Install dependencies with `.github/scripts/install_deps.sh`.
2. Import check: `python -c "import config, app.main, agent.orchestrator, mcp_server.server, mcp_server.tools"`.
   The build stops if any module fails to load.
3. Run `pytest`. The suite includes:
   - app start tests (`tests/test_app.py`: `/health`, the home page and the `/chat` contract);
   - the MCP test (`tests/test_mcp_tools.py::test_mcp_stdio_discovery_and_call`), which
     starts the MCP server over stdio, discovers the tools and calls one. It runs inside
     pytest, not as a separate step;
   - the confirm flow, decision steps, session history and citation tests, which drive
     the real orchestrator and MCP server with a scripted LLM;
   - RAG chunking and retrieval tests and the evaluation harness tests.

**Job `deploy`** runs only on a push to `main`, and only after `test` passes. It posts
to the Render deploy hook, whose URL is stored in the GitHub secret
`RENDER_DEPLOY_HOOK_URL`. The job fails if the secret is missing. Render's own
auto-deploy is off (`autoDeployTrigger: "off"` in `render.yaml`), so only a passing
pipeline deploys. Pull requests and other branches run the tests but never deploy.

The Anthropic API key lives only in Render's environment variables and is never in the
repository.
