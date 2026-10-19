"""Pydantic models for the frozen /chat and /health contract (agent_layer_interface_spec.md, section 3)."""
from typing import Any, Literal
from pydantic import BaseModel, Field

EMPLOYEE_ID_PATTERN = r"^GC-\d{4}$"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    employee_id: str | None = Field(default=None, pattern=EMPLOYEE_ID_PATTERN, examples=["GC-1042"])
    session_id: str | None = Field(default=None, max_length=64)


class TraceStep(BaseModel):
    step: int
    type: Literal["discovery", "tool_call", "tool_result", "decision"]
    detail: dict[str, Any]


class Citation(BaseModel):
    doc_id: str
    section: str
    citation: str
    title: str | None = None
    snippet: str | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation] = []
    trace: list[TraceStep] = []
    tools_used: list[str] = []
    session_id: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    mcp_server: str
    mcp_status: Literal["connected", "stub", "unavailable"]
    mcp_tool_count: int
    index_chunks: int | None = None
