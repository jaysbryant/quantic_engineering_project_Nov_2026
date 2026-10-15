"""Settings for the Ask Glenn web app. All values come from environment variables."""
import os
from dataclasses import dataclass

APP_TITLE = "Ask Glenn, your company HR agent"
SERVICE_NAME = "ask-glenn"
MCP_SERVER_NAME = "geddes-hr-tools"
EXPECTED_TOOL_COUNT = 8


@dataclass(frozen=True)
class Settings:
    # "stub" uses the built-in demo agent. "real" imports agent.orchestrator.
    agent_mode: str = os.getenv("AGENT_MODE", "stub")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")


def get_settings() -> Settings:
    s = Settings()
    if s.agent_mode not in ("stub", "real"):
        raise RuntimeError("AGENT_MODE must be 'stub' or 'real'.")
    if s.agent_mode == "real" and not s.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is missing. Set it in the environment before you start the app.")
    return s
