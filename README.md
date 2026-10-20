Read me file to be filled out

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
