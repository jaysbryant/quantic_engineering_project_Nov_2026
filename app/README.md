# Ask Glenn web app (service: ask-glenn)

FastAPI app that serves the chat page and the `/chat` and `/health` endpoints. Setup,
environment variables and deployment are in the root `README.md`.

## Run locally
    pip install -r requirements.txt          # from the repo root
    uvicorn app.main:app --reload
Open http://localhost:8000 (chat page) or http://localhost:8000/docs (API test page).
With `AGENT_MODE=stub` (the default in `.env.example`) the app gives built-in demo
answers and needs no API key. Set `AGENT_MODE=real` and `ANTHROPIC_API_KEY` to use the
live agent.

## Test
    pytest tests/test_app.py

## Endpoints
- `GET /health` returns app status, MCP server name (`geddes-hr-tools`), MCP status, tool count and index chunk count.
- `POST /chat` takes `{message, employee_id?, session_id?}` and returns `{answer, citations, trace, tools_used, session_id}`. Each citation has `doc_id`, `section`, `citation`, `title` and `snippet`.

## How the app reaches the agent
`app/agent_client.py` is the only bridge. With `AGENT_MODE=real` it calls two async
functions in `agent.orchestrator`:
- `run_chat(message, employee_id, session_id) -> {answer, citations, trace, tools_used}`
- `mcp_status() -> {"connected": bool, "tool_count": int}`

## Notes
- Write actions: the page shows Confirm and Cancel when the last trace step is `blocked_unconfirmed_write`. Confirm sends "confirm" in the same session, and the orchestrator runs exactly the previewed action. Any other message cancels it.
- Demo buttons: "PTO request" runs as GC-1042 (Dana Okafor) and "Remote work" as GC-1071 (Tomas Weber), the employees in design-and-evaluation.md section 5.
