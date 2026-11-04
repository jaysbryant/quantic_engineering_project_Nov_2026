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

## 6. RAG design  *(Peter — to add)*

> Parsing, heading-aware chunking, embeddings, index build, retrieval k, citation
> strategy, and RAG guardrails.

## 7. Evaluation results  *(Peter — to add)*

> Groundedness, citation accuracy, tool-selection accuracy, workflow completion,
> action-safety pass rate, latency p50/p95 (cold vs warm), and the retrieval-k ablation.
> Gold answers for the two agentic tasks are provided by Tanu (see
> `evaluation/` additions).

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
