"""Ask Glenn web app (service: ask-glenn). Run: uvicorn app.main:app --reload"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import agent_client
from .config import APP_TITLE, EXPECTED_TOOL_COUNT, MCP_SERVER_NAME, SERVICE_NAME, get_settings
from .models import ChatRequest, ChatResponse, HealthResponse

STATIC = Path(__file__).parent / "static"

get_settings()  # fail at start with a clear message when a key is missing
app = FastAPI(title=APP_TITLE, description="Employee support for HR policies, records and compliance.", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    mcp = await agent_client.mcp_status()
    ok = mcp["state"] in ("connected", "stub") and mcp["tool_count"] == EXPECTED_TOOL_COUNT
    return HealthResponse(status="ok" if ok else "degraded", app=SERVICE_NAME, mcp_server=MCP_SERVER_NAME,
                          mcp_status=mcp["state"], mcp_tool_count=mcp["tool_count"],
                          index_chunks=agent_client.chunk_count())


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    session_id = req.session_id or uuid.uuid4().hex
    try:
        result = await agent_client.run_chat(req.message, req.employee_id, session_id)
    except Exception as exc:  # the UI shows a plain message, the log keeps the detail
        raise HTTPException(status_code=502, detail="The HR agent is not available right now. Please try again.") from exc
    return ChatResponse(**result, session_id=session_id)
