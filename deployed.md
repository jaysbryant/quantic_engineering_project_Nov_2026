# Deployment

| | URL |
|---|---|
| App | https://ask-glenn.onrender.com |
| Health | https://ask-glenn.onrender.com/health |

Service: `ask-glenn`, one paid Render web service (Starter plan: 0.5 CPU, 512 MB RAM), defined in `render.yaml`.
Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
Agent mode: `AGENT_MODE=real` (live Anthropic agent).

## How a deploy happens

1. A push to `main` runs `.github/workflows/ci.yml`.
2. CI installs `requirements.txt`, runs the import check, then runs `pytest`.
3. Only if all three pass, the `deploy` job calls the Render deploy hook.

Pushes to other branches and pull requests run the checks but never deploy.

## Hosting plan

The service runs on a paid Render plan, so it does not sleep when idle. The first
request after a deploy or restart can be slower while the embedding model loads.
The chat page shows a waiting message if an answer takes more than 5 seconds.
Before a demo, open the health URL once and wait for `"status": "ok"`.
