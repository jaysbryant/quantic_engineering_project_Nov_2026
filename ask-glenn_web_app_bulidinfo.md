The Ask Glenn web app is built and packaged as a zip. All 6 tests pass, and I checked the page in a browser at desktop and phone width. It does not talk to Tanu’s agent yet, because I used the built-in test agent as you asked.

Unzip it into the repo root. It adds app/, tests/, requirements-web.txt, .env.example and APP_README.md. Merge requirements-web.txt into your main requirements.txt, then run uvicorn app.main:app --reload.

Web service: the service name is ask-glenn, and /health reports geddes-hr-tools as the MCP server.

Chat page: it has a light green header with the Geddes logo and a typed GC-#### field. The two demo buttons use the brief’s wording. It shows citation cards and a trace panel. It shows a “waking up” message after 5 seconds, which covers Render cold starts.

Endpoints: POST /chat returns answer, citations, trace and tools_used, as the spec freezes. GET /health returns app status, MCP status, tool count and index chunk count.

Write actions: when the last trace step is blocked_unconfirmed_write, the page shows Confirm and Cancel. Confirm sends the message “confirm” in the same session. Tanu’s orchestrator must treat that message as the approval.

Connecting Tanu’s agent: set AGENT_MODE=real. app/agent_client.py then calls her run_chat(message, employee_id, session_id) and mcp_status() in agent.orchestrator. Please send her those two signatures to confirm.

Check two things before the demo. The demo buttons fill GC-1042 when the ID field is empty, so change DEMO_ID in app/static/index.html to an ID that exists in Tanu’s mock data. The stub’s answers use sample numbers such as 62 PTO hours, so ignore them once the real agent is live.

For the next step, I can write the Render config and the GitHub Actions workflow (install, import check, tests, then deploy on pass).
