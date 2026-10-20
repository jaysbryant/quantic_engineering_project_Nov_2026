# Deployment

| | URL |
|---|---|
| App | https://ask-glenn.onrender.com *(placeholder: replace with the URL Render shows after the first deploy)* |
| Health | https://ask-glenn.onrender.com/health |

Service: `ask-glenn`, one free Render web service, defined in `render.yaml`.
Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
Agent mode: `AGENT_MODE=real` (live Anthropic agent).

## How a deploy happens

1. A push to `main` runs `.github/workflows/ci.yml`.
2. CI installs `requirements.txt`, runs the import check, then runs `pytest`.
3. Only if all three pass, the `deploy` job calls the Render deploy hook.

Pushes to other branches and pull requests run the checks but never deploy.

## Cold starts on the free plan

Render's free web services go to sleep after about 15 minutes with no traffic.
The next request wakes the service, which can take up to a minute. The chat page
shows a "waking up" message after 5 seconds, so this is expected, not an error.
Before a demo, open the health URL once and wait for `"status": "ok"`.
