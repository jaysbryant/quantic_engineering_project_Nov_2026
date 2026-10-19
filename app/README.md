# Ask Glenn web app (service: ask-glenn)

Page title: "Ask Glenn, your company HR agent". Put these in the repo root: `app/`, `tests/`, `requirements-web.txt`, `.env.example`.
Merge `requirements-web.txt` into the main `requirements.txt`.

## Run locally
    python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements-web.txt
    uvicorn app.main:app --reload
Open http://localhost:8000 (chat page) or http://localhost:8000/docs (API test page).

## Test
    pytest tests/test_app.py

## Endpoints
- `GET /health` returns app status, MCP server name (geddes-hr-tools), MCP status, tool count and index chunk count.
- `POST /chat` takes `{message, employee_id?, session_id?}` and returns `{answer, citations, trace, tools_used, session_id}`.

## Connect Tanu's agent
Set `AGENT_MODE=real`. `app/agent_client.py` then imports `agent.orchestrator` and calls two async functions:
- `run_chat(message, employee_id, session_id) -> {answer, citations, trace, tools_used}`
- `mcp_status() -> {"connected": bool, "tool_count": int}`

For the index chunk count, Peter's `rag/retrieve.py` can offer `chunk_count() -> int`.
Render start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

## Notes
- Write actions: the page shows Confirm and Cancel when the last trace step is `blocked_unconfirmed_write`. Confirm sends the message "confirm" in the same session. The orchestrator must treat that message as the approval.
- Demo buttons use employee ID GC-1042 when the field is empty. Change `DEMO_ID` in `app/static/index.html` to match Tanu's mock data.
- The stub answers use sample numbers. Set `AGENT_MODE=real` to switch the stub off.
