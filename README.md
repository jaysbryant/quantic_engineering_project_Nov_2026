# Ask Glenn — Geddes and Company HR Agent

Ask Glenn is an AI HR assistant for Geddes and Company employees. It answers
HR policy questions (PTO, remote work, benefits, expenses, compliance) with
cited sources, looks up an employee's own records, and can draft a manager
email or open an HR case, always with a preview and explicit user
confirmation before anything is actually created. See
[`design-and-evaluation.md`](design-and-evaluation.md) for the full system
design and evaluation write-up.

**Live app:** https://ask-glenn.onrender.com
**Health check:** https://ask-glenn.onrender.com/health

## Cold starts (read this before a demo)

The live app runs on Render's free tier, which sleeps after about 15 minutes
of no traffic. The next request wakes it up, which can take up to a minute.
The chat page shows a "Glenn is waking up" message after 5 seconds, this is
expected, not an error. Before a demo or grading, open the health URL once
and wait for `"status": "ok"` before using the chat page.

## Project layout

| Folder | Owner | What it is |
|---|---|---|
| `app/` | Jay | FastAPI web app: chat page, `/chat`, `/health` |
| `agent/` | Tanu | Agent orchestrator (Anthropic tool-calling loop) |
| `mcp_server/` | Tanu | MCP server exposing the 8 HR tools |
| `rag/` | Peter | Policy ingestion, chunking, Chroma index, `retrieve()` |
| `evaluation/` | Peter | Gold Q&A set, retrieval harness, live-agent harness |
| `mock_data/` | Jay | Mock employee / PTO / benefits data |
| `policy_corpus/` | — | The 17 HR policy documents (source of truth) |

## Local setup

Requires Python 3.9+.

```bash
git clone https://github.com/jaysbryant/quantic_engineering_project_Nov_2026.git
cd quantic_engineering_project_Nov_2026
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Environment variables

Copy `.env.example` to `.env` (never commit `.env`) and set:

| Variable | Required | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes, for real agent / evaluation | Anthropic API key |
| `ANTHROPIC_MODEL` | No | Defaults to `claude-sonnet-5` |
| `AGENT_MODE` | No | `stub` (default, no key needed) or `real` (calls the live agent) |
| `MCP_TRANSPORT` | No | `stdio` (default, single-service) or `http` |
| `PORT` | No | Defaults to `8000` |

Embeddings, chunking, and the vector index are local and free (no key
needed): see [`design-and-evaluation.md` section 6](design-and-evaluation.md#6-rag-design)
for the current model and settings, `rag/config.py` is the source of truth.

## Running locally

```bash
export AGENT_MODE=real              # omit this to use the built-in stub agent instead
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --reload
```

Open http://localhost:8000. The RAG index builds automatically on first use
(downloads a small local embedding model, no API key needed for that part).
To rebuild it manually: `python -m rag.ingest`.

## Running tests

```bash
pytest
```

A handful of RAG tests skip (not fail) if the sandbox you're running in has
no internet access to download the embedding model, this is expected in
some restricted environments; they run normally with normal internet
access, including in CI.

## Running the evaluation

Two separate harnesses, see [`design-and-evaluation.md` section 7](design-and-evaluation.md#7-evaluation-results)
for what each measures and the latest results:

```bash
# Retrieval-only: groundedness, citation accuracy, latency, k-ablation
export ANTHROPIC_API_KEY=sk-ant-...
python -m evaluation.harness

# End-to-end live agent: tool-selection, workflow completion, action-safety
export AGENT_BASE_URL=https://ask-glenn.onrender.com   # optional, this is the default
python -m evaluation.agent_eval
```

Both write their raw results to `evaluation/results.json` and
`evaluation/agent_eval_results.json`.

## Deployment

The app runs as one free Render web service (`ask-glenn`), defined in `render.yaml`.
The live URL, health URL and cold-start notes are in `deployed.md`.

**CI and deploys.** `.github/workflows/ci.yml` runs on every push and pull request:
install `requirements.txt`, import check, then `pytest`. Only a push to `main` where
every step passes triggers a Render deploy.

**One-time setup**

1. In Render, choose **New > Blueprint** and select this repo. Render reads `render.yaml`.
2. In the service's **Environment** tab, set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`.
   `AGENT_MODE=real` is already set by `render.yaml`.
3. In the service's **Settings**, copy the **Deploy Hook** URL.
4. In GitHub, go to **Settings > Secrets and variables > Actions** and add a repository
   secret named `RENDER_DEPLOY_HOOK_URL` with that URL.
5. Put the service URL in `deployed.md`.

Never commit `.env` or any API key.
