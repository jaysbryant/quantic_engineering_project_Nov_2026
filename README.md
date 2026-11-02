# Ask Glenn: Geddes and Company HR Agent

Ask Glenn is an agentic HR assistant for the fictional company Geddes and Company. Employees ask HR policy questions in a chat window. Glenn finds the policy text, calls HR tools through an MCP server, and gives an answer with citations such as `POL-005 §6.3`.

Quantic AI Engineering project, November 2026. Team: Jay, Peter, Tanu.

## Deployed app

| Item | URL |
| --- | --- |
| App | https://ask-glenn.onrender.com/ |
| Health check | https://ask-glenn.onrender.com/health |

> **Cold start.** The app runs on the Render free tier. The service sleeps after 15 minutes with no traffic. The first request after sleep takes about one minute. The page shows a waking message during this time. Later requests are fast. Open the `/health` URL first to wake the service.

## What Glenn does

- Answers HR policy questions from 17 synthetic Geddes policies (`POL-001` to `POL-017`).
- Looks up mock employee data: profile, PTO balance, and benefits. Employees enter their own `GC-####` ID.
- Drafts HR emails. Glenn never sends them.
- Creates mock HR Help Desk tickets only after the user confirms.
- Shows a trace panel with each tool call, its arguments, and its result.

Two demo buttons on the page run the two main workflows in one click:

| Workflow | Expected tool sequence |
| --- | --- |
| PTO request guidance | `lookup_employee_profile` → `check_pto_balance` → `search_policy_documents` → `draft_hr_email` (after confirmation) |
| Remote work eligibility | `lookup_employee_profile` → `search_policy_documents` → `get_policy_section` → `check_policy_compliance` → `create_mock_hr_ticket` (after confirmation) |

## Architecture

One Render web service holds the full stack.

| Layer | Technology | Folder |
| --- | --- | --- |
| Web app | Python 3.11, FastAPI, static HTML and JavaScript | `app/` |
| Agent orchestrator | Manual tool-calling loop, official MCP Python SDK client | `agent/` |
| MCP server | FastMCP over stdio, server name `geddes-hr-tools`, 8 tools | `mcp_server/` |
| RAG index | Chroma, fastembed `BAAI/bge-small-en-v1.5`, heading-aware chunks | `rag/` |
| Policy corpus | 17 policy files in Markdown and PDF | `corpus/` |
| Mock data | JSON files for employees, PTO, benefits, managers, tickets | `mock_data/` |
| LLM | Groq, Llama 3.3 70B | Environment variables |
| Evaluation | 25 gold items and the harness | `evaluation/` |
| Tests | App start, MCP discovery, MCP tool call, `/chat` smoke test | `tests/` |

**Note on `mcp_server/`.** The brief names an `mcp/` folder. A top-level `mcp/` folder hides the installed `mcp` SDK and breaks its imports. We use `mcp_server/` as the equivalent folder.

See `design-and-evaluation.md` for design reasons and the architecture diagram.

## Local setup

### Requirements

- Python 3.11
- Git
- A Groq API key (free tier)

### 1. Get the code

```bash
git clone https://github.com/jaysbryant/quantic_engineering_project_Nov_2026.git
cd quantic_engineering_project_Nov_2026
```

### 2. Make a virtual environment

macOS and Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Set the environment variables

Copy the example file and add your values:

```bash
cp .env.example .env
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | Yes | Key for the Groq LLM API |
| `GROQ_MODEL` | Yes | Model name, for example `llama-3.3-70b-versatile` |
| `LLM_TEMPERATURE` | No | Low value for repeatable answers |
| `RETRIEVAL_K` | No | Number of chunks to retrieve. Default is 5. |

`app/config.py` reads every key from the environment. The app stops at start with a clear message if a required key is missing. Do not commit `.env`. The `.gitignore` file excludes it.

### 4. Build the policy index

```bash
python -m rag.build_index
```

This step reads `corpus/` and writes the Chroma index. `CORPUS_GUIDE.md` stays out of the index because it holds test answers.

### 5. Run the app

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000. The health check is at http://localhost:8000/health. It returns the app status, the index chunk count, and the MCP tool count.

The app starts the MCP server as a subprocess. You do not start it yourself.

## API

| Method | Path | Returns |
| --- | --- | --- |
| `GET` | `/health` | App status, index chunk count, MCP status and tool count |
| `POST` | `/chat` | `answer`, `citations`, `trace`, `tools_used` |

Example request:

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How much PTO do I have?", "employee_id": "GC-1042", "session_id": "demo"}'
```

## Tests

```bash
pytest -q
```

The tests check four things:

1. The app starts and `GET /health` returns success.
2. MCP tool discovery lists all eight tools.
3. One MCP tool call returns the expected fields.
4. `POST /chat` returns an answer, citations, and a trace.

## Evaluation

The evaluation set is in `evaluation/eval_set.jsonl`. It has 25 items with gold answers:

| Category | Items |
| --- | --- |
| Single-document policy questions | 7 |
| Multi-document questions | 5 |
| Tool-required tasks | 7 |
| Ambiguous requests | 3 |
| Out-of-scope requests | 3 |

Run the evaluation against a local server:

```bash
python evaluation/run_eval.py --base-url http://localhost:8000
```

Run it against the deployed app:

```bash
python evaluation/run_eval.py --base-url https://ask-glenn.onrender.com
```

The harness calls `/chat` for each item. It records the answer, citations, trace, and latency. Results go to `evaluation/results/`.

Metrics:

- **Answer quality:** groundedness, citation accuracy, partial match to the gold answer.
- **Agent behavior:** tool selection accuracy, workflow completion rate, clarification and escalation accuracy, action-safety pass rate.
- **System:** latency p50 and p95, with cold start and warm start reported apart.
- **Ablation:** retrieval k of 3, 5, and 8.

See `design-and-evaluation.md` for the results.

## Deployment

The app runs as one free web service on Render. `render.yaml` holds the settings.

| Setting | Value |
| --- | --- |
| Service name | `ask-glenn` |
| Build command | `pip install -r requirements.txt && python -m rag.build_index` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Environment variables | `GROQ_API_KEY`, `GROQ_MODEL`, set in the Render dashboard |

The build step rebuilds the Chroma index each time. Render free instances lose local files on restart, so the index must come from the committed corpus.

### CI/CD

GitHub Actions runs `.github/workflows/ci.yml` on each push and pull request:

1. Install the pinned dependencies.
2. Import the app as a start check.
3. Build a small test index.
4. Run `pytest`.
5. Deploy to Render. This job runs only on `main` and only after all tests pass.

The deploy job calls the Render deploy hook from the `RENDER_DEPLOY_HOOK_URL` GitHub secret. Render auto-deploy is off, so only a passing pipeline deploys.

## Safety

- Ticket creation needs `confirmed=true`, set only after the user approves.
- Email tools make drafts only.
- Answers use retrieved policy text. Thin evidence leads to a limit statement or an offer to escalate to the HR Help Desk (`POL-017`).
- Glenn refuses or redirects out-of-scope questions.
- Keys live only in environment variables and GitHub secrets.
- The trace shows tool steps and sources. It holds no hidden reasoning.

## Other documents

| File | Content |
| --- | --- |
| `design-and-evaluation.md` | Design choices, architecture diagram, evaluation results |
| `deployed.md` | Deployed URL, health URL, cold-start notes |
| `ai-tooling.md` | How the team used AI coding tools |

All company data, employees, and policies in this project are synthetic.
