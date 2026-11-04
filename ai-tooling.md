# AI Tooling Summary for AI Engineering and Architecture Project

- **Team:** Jay Bryant, Tanushree Panigrahy, Peter Wong
- **Project:** Geddes and Company HR AI agent for Quantic AI Engineering Technologies and Architecture Project.
- **Repository this copy lives in:** https://github.com/jaysbryant/quantic_engineering_project_Nov_2026

## 1. Project-level tooling

The team used two AI tools from Anthropic. Jay and Tanu coded with Claude Code and Peter used Claude in Cowork mode. Jay also used Claude.ai for planning and content.

| Tool | Who used it | What we used it for |
| --- | --- | --- |
| Claude.ai | Jay | Project plan and weekly deliverables (Oct 11 to Nov 13, 2026), team task assignments, the 17-policy Geddes and Company corpus in Markdown and PDF, the first build of the Ask Glenn web app, and the demo script |
| Claude Code | Jay, Tanu | Code in each workstream: Render deployment and GitHub Actions (Jay); mock data, the MCP server and its 8 tools, the agent orchestrator and integration (Tanu) |
| Claude (Cowork mode) | Peter | The RAG layer and the evaluation harnesses, run with the working folder connected to the repo |

The agent also uses Anthropic at run time. The orchestrator calls the Anthropic API (team decision, Oct 17), and `ANTHROPIC_MODEL` sets the model.

### How the team worked with AI

- **Contracts first.** Before the build, Tanu wrote `agent_layer_interface_spec.md` for the Oct 11 kickoff. It froze the 8 MCP tool schemas, the retriever interface (from Peter by Oct 20) and the trace format (for Jay's UI). Each person then asked Claude to build against these contracts. Later changes needed team agreement.
- **Stubs for parallel work.** A stub retriever let the agent run before the real index existed. A stub agent (`AGENT_MODE=stub`) let the web app and its tests run before the real agent was ready.
- **Fixed rules in prompts.** Prompts for Claude Code included rules that the AI must not break. For example, the deployment prompt said: use the Anthropic API only, keep the MCP package at `mcp_server/`, edit only your own folders, work on a feature branch, and never push to `main`.
- **Pull requests and review.** Work reached `main` through pull requests. Tanu reviewed and merged the work of all three workstreams.
- **CI as the gate.** GitHub Actions runs the import check and `pytest` on each push and pull request. Render deploys only after all tests pass on `main`.

### What worked and what did not

**What worked**

- The frozen interface spec let three people build at the same time with no collisions.
- The stubs made the agent and the web app work end to end before the RAG index was ready.
- Claude was fast and consistent at scaffolding code that matched the spec.
- Clear prompts with fixed rules kept the AI inside decisions the team had already made.

**What did not work, and how we fixed it**

- **Wrong LLM provider.** The AI suggested Groq or Ollama. We reverted to the agreed Anthropic API.
- **Package name.** A top-level `mcp/` folder hid the installed MCP SDK. We kept the package as `mcp_server/`.
- **Memory on a 512 MB instance.** A per-request MCP subprocess reloaded the embedding model on each call and caused out-of-memory restarts. We changed to one persistent MCP connection. The torch-based embedding model also ran the instance out of memory, so we switched to fastembed with `bge-small-en-v1.5` (ONNX) and removed a leftover torch install step (PRs #12 and #13). Jay also had to correct memory settings that the AI gave. We moved to a paid Render Starter plan to get enough memory and good response times. The app stays free-tier compatible.
- **Truncated policy text.** One tool sent only a short snippet to the model. We changed it to send the full chunk text.
- **Confirm step.** After the confirmation gate change in PR #15, Peter's live evaluation showed that "confirm" did not complete the previewed action (0 of 2 demo workflows). Tanu fixed the orchestrator so "confirm" runs exactly the previewed action (PR #16), and added scripted-LLM tests to CI.

### Human review

A team member reviewed, tested and, where necessary, corrected all AI-generated code and documents before merge. Tests run in `pytest` and in CI on each push. The team made all design decisions and is responsible for the correctness and security of the submitted work.

## 2. Individual contributions

### 2.1 Jay Bryant

#### Prompts used in Claude

##### Project plan prompt

Looking at the attached document break out what needs to be done to complete the project by section. Completion date by Nov 13, 2026. How much can be done with AI? IF so list out the tasks and suggested prompts to use to complete the project. Before you start ask me any clarifying questions you may have.

With this response:

**Q:** Will you work alone or with a team (max three people)?  
**A:** Team of three

**Q:** Which AI coding tool do you plan to use for most of the build?  
**A:** Claude Code

**Q:** Which back-end stack do you prefer?  
**A:** No preference, recommend one

##### Team assignments

Using the attached documents (LinkedIin profiles of each team member) delegate tasks based on the attached profiles that best match the work required and evenly distribute the work load. Create a project plan with weekly deliverables with work starting on October 11, 2026 and everything completed by Nov 13 2026. Before you start ask me any clarifying questions you may have.

With this response:

**Q:** Who on the team will do hands-on coding with Claude Code? (Select all that apply)  
**A:** Jay, Tanu, Peter

**Q:** How does availability compare across the three of you from Oct 11 to Nov 13?  
**A:** Equal hours, no conflicts

**Q:** What format do you want for the project plan?  
**A:** Shareable document

##### HR Corpus Documents

Build a corpus of documents in Markdown and PDF for the following instructions:

assemble a small but coherent corpus of documents outlining company policies and procedures - about 5-20 short markdown, PDF, files totaling 360-120 pages. The corpus should support realistic employee questions about topics such as PTO, holidays, remote work, expenses, data security, benefits, onboarding, equipment, leave, diversity policy, clean desk, insider trading, ethical use of AI and workplace conduct. The company named Quantic AI Consulting provides AI consulting services and has 100 full time employees and 70 1099 employees based in the United States. Before you start ask me any clarifying questions you may have.

With response:

1. yes, 60-80 pages is a good target.
2. Make the files in duplicate markdown and PDF files.
3. Company name of Geddes and Company.
4. Location in Silver Ciity NM with offices in New York NY, Boston MA and San Jose, CA.
5. use the default values you suggested.
6. covers both full time and 1099 workers.
7. No decision on workflows yet.
8. citations are ok you suggested.
9. Put in rules that span two or more documents.
10. Publish both as a zip download and to this github repo: [https://github.com/jaysbryant/quantic_engineering_project_Nov_2026](https://github.com/jaysbryant/quantic_engineering_project_Nov_2026) prompt me to log in with my account.

    #### WEB App prompt
    I need to start building the web application for the project using FastAPI that will interface with the rest of the project.  The server used will be called geddes-hr-tools.  The name of the page will be named "Ask Glenn, your company HR agent"  to provide employee support, answer HR related questions about company policies, access HR records and compliance issues.  Please tell me the steps and what input you need from me to complete this.   Use the information that has been provide for context.

Used 6 tools
I read the interface spec, tech stack map, both project plans, the corpus guide and the brief. The web app belongs to you (app/ folder). It calls Tanu’s agent, which calls the MCP server, so I can build the page, the API and the tests now and plug in the agent when it ships.

Steps I will take

Scaffold the app/ package: main.py, config.py, models.py, and static/index.html, plus the web dependencies for requirements.txt.
Define the Pydantic models for the frozen contract. POST /chat takes message, optional employee_id and optional session_id. It returns answer, citations, trace and tools_used, with the trace steps typed as discovery, tool_call, tool_result and decision.
Write a thin adapter, run_agent(message, employee_id, session_id), that is the only place the web app touches the agent. Until Tanu’s orchestrator is ready, a stub returns a realistic canned PTO trace so the UI and tests work today.
Build GET /health. It reports app status, MCP connectivity to geddes-hr-tools with the tool count (8 expected), and the index chunk count.
Build the chat page titled “Ask Glenn, your company HR agent”. It has an employee ID field (GC-####), a message thread, citation cards such as POL-005 §6.3, a collapsible trace panel, and two one-click buttons for the PTO and remote work tasks. It also shows a “waking up” message for Render cold starts and a Confirm button for ticket and email actions. The layout works on a phone and a desktop.
Add tests: /health returns success, and /chat returns answer, citations and trace. These feed the CI stage Peter and you need.
Run it locally with uvicorn app.main:app, then check the layout at phone width. After that I can prepare the Render and GitHub Actions steps.
What I need from you

Server name. The spec gives geddes-hr-tools to the MCP server, which Tanu owns. Do you want that name on the MCP connection only, or also on the web service (for example the Render service name)? My default is MCP only, with the web service named ask-glenn.
Repo access. I cannot see jaysbryant/quantic_engineering_project_Nov_2026 from here. Should I build the app/ folder as files for you to drop into the repo, or can you attach the current repo as a zip?
Agent hookup. Do you have Tanu’s orchestrator code or its function signature? If not, I use my stub and the signature above, and you confirm it with her.
Demo employees and prompts. Which GC-#### IDs from Tanu’s mock data should the two buttons use, and do you want the prompts as written in the brief (“three days of PTO next week” and “work remotely from another state for six weeks”)? My default is the brief’s wording.
Employee identity. The demo has no login. Should the user type their own GC-#### ID, or choose from a dropdown of sample employees? My default is a typed field with a sample dropdown.
Glenn’s voice and look. Give me a greeting line and tone (friendly and plain is my default). I will use Geddeslogo.jpg from the project, and I need a brand color if you have one.
Response shape. The 6 Oct plan lists an escalation field, and the 14 Oct spec lists tools_used. I will follow the spec and add escalation as an optional field only if you want it.
If you accept my defaults, reply “use defaults” and send the repo (item 2), and I will start building.

use the web service ask-glenn 2. give me the zip file to drop into the repo. 3. use your stud for the agent hookup 4. use the brief's wording 5. Use their GC-#### ID, 6. Friendly and plain is fine for voice. brand color of light green. 7 follow the spec


** Instructions for creating the Render service:
You're helping on my team's GitHub project:
https://github.com/jaysbryant/quantic_engineering_project_Nov_2026
Clone it and work in it with Claude Code.

FIRST, read and follow these exactly — do not change decisions already made:
- agent_layer_interface_spec.md
- README.md
- policy_corpus/CORPUS_GUIDE.md   (do NOT add this file to any index)

RULES YOU MUST NOT BREAK:
- The LLM provider is the Anthropic API. Never switch to Groq, Ollama, or OpenAI.
- Single service: packages live at the repo root. The MCP folder is `mcp_server/`
  (never `mcp/` — it clashes with the SDK).
- Only create or edit files in MY folders: .github/, render.yaml, deployed.md
  (plus deploy notes in README.md). Do not modify app/, agent/, mcp_server/,
  mock_data/, or rag/.

MY TASK (deployment + auto-checks):
- Add render.yaml for ONE free Render web service that runs:
      uvicorn app.main:app --host 0.0.0.0 --port $PORT
  Read ANTHROPIC_API_KEY and ANTHROPIC_MODEL from environment variables.
  Set AGENT_MODE=real so the live agent is used.
- Add a GitHub Actions workflow at .github/workflows/ci.yml that runs on every push
  and pull request and, in order: installs requirements.txt, does an import check,
  runs `pytest`, and ONLY deploys if every step passes.
- Write deployed.md with the deployed URL, the health URL, and a short note on
  Render cold-start behavior (free services sleep after ~15 min).

GIT WORKFLOW (important):
- Create a new branch: feature/deploy-ci
- NEVER commit or push to `main`.
- Run `pytest`; only when the tests pass, push the branch and open a Pull Request to
  `main` with a short, plain description.
- Do NOT merge the PR — Tanu reviews and merges everyone's work.

If you can't run git here, just put the files in the right folders and list them for
me so I can share them with Tanu.

** Instructions for creating demo script:
based on the requirements for a demo in attached document develop a 10-15 minute script for Jay, Peter and Tanu   before you start ask me any clarifying questions you may have.
### 2.1.1 What worked/Did not work
All of the prompts used in Claude.ai for creation of code and documents delivered results as expected. Of note is we had to pay for a render.com account to provide enough memory to run the application to get decent response times.  Had to keep doing human verification of output to ensure desired outcomes.  No significant problems were encountered. One correction to AI output was having to adjust memory settings that were provided by AI. 

### 2.2. Tanushree Panigrahy

**Tool:** Claude Code (Anthropic), used as an engineering pair for the agent layer and for cross-team integration.

**My workstream:** mock data, the MCP server and its 8 tools, the agent orchestrator and the two workflows, the safety guardrails, and (as integrator) wiring the three workstreams together.

**How I used it.** I started from the brief and an interface spec I authored to freeze the tool schemas, the retriever contract, and the trace format, then used Claude to build each piece against that contract. I reviewed every output against the plan and the tech-stack before merging. Representative work: generating the Geddes mock datasets aligned to the CORPUS_GUIDE numbers; building the stdio MCP server and the retriever "port" so the agent could be developed and tested before the RAG layer shipped; and building the orchestrator's Anthropic tool-calling loop, trace, confirmation gate, and the `run_chat` / `mcp_status` seam the web app calls.

**What worked well.** Fixing the interface boundaries up front let all three of us build in parallel without colliding; the stub retriever meant the agent worked end-to-end before Peter's index existed; and Claude was fast and consistent at spec-aligned scaffolding.

**What needed human oversight / correction (reviewed and fixed before merge):**
- Reverted an AI-suggested drift to Groq/Ollama back to the team's agreed Anthropic.
- Kept the package as `mcp_server/` because a top-level `mcp/` shadows the installed MCP SDK.
- Replaced a per-request subprocess (which reloaded the embedding model each call and caused free-tier out-of-memory restarts) with one persistent MCP connection.
- Fixed a tool that passed only a truncated snippet to the model instead of the full policy text.
- Switched the embeddings from sentence-transformers (which pulled in torch) to fastembed with `bge-small-en-v1.5` (ONNX), because the torch-based model ran the 512 MB free instance out of memory, then removed a leftover torch install step that broke the build (PRs #12 and #13).
- Concrete example of a correction: after the confirmation gate change in PR #15, Peter's live evaluation showed that typing "confirm" never completed the previewed action (0 of 2 demo workflows), because the pending action was only saved on the old code path. I traced it in the orchestrator and changed it so "confirm" runs exactly the previewed action without another LLM call (PR #16). I also added scripted-LLM tests to CI so it cannot regress.

All AI-generated code in my area was reviewed and tested (pytest + CI) before merge, and the design decisions were my own.

### 2.3 Peter Wong

**Tool:** Claude (Claude Code / Cowork), used as an engineering pair for the RAG layer and all of the project's evaluation.

**My workstream:** `rag/` (heading-aware ingestion, the Chroma index, `retrieve()` against the frozen interface spec) and `evaluation/` (the 28-item gold Q&A set, and three evaluation harnesses: retrieval-only, live-agent, and the unified end-to-end run covering tool-selection, workflow completion, clarify/escalation/decline accuracy, action-safety and latency). Also cleaned up a config/docs mismatch between `rag/config.py` and the root `config.py`/`.env.example`, and added the evaluation run commands to `README.md`.

**How I used it.** Built the RAG layer and both the retrieval harness and the gold set from the policy corpus and the interface spec, then kept iterating: every time a live evaluation run surfaced something unexpected, I had it trace through the actual code (not just assume) before reporting anything back to the team.

**What worked well.** Fast to stand up a working RAG pipeline and a real evaluation harness from scratch; good at tracing an unexpected result back to the exact line of code responsible, for example finding the precise reason typing "confirm" did not complete the previewed action in `agent/orchestrator.py` (`_has_block()` not recognizing the new confirmation-preview path) by reading the actual diff rather than guessing. Tanu fixed it in PR #16.

**What needed human oversight / correction (reviewed before trusting or reporting):**
- My own first live-agent evaluation run misreported a "safety regression" (action-safety dropped to 50%) because the check only looked at whether a write tool's *name* appeared in the response, not whether it actually completed. Caught this before telling the team anything was broken, fixed the check, and confirmed real behavior was safe the whole time.
- Repeatedly checked team planning docs (the tech-stack map, `.env.example`, `config.py`) against the actual merged code rather than trusting them, since they went stale more than once as the embedding model and settings changed.
- The evaluation harnesses need real internet access (to download the embedding model, and to reach the live deployed URL) that an AI agent's own sandboxed environment doesn't have; actual evaluation runs were executed on my own machine, not inside the assistant's sandbox.
- Verified git/GitHub steps (tokens, pull requests) by hand at every step rather than letting them run unconfirmed, since I was new to the workflow.
