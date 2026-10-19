"""Settings for the Ask Glenn web app. All values come from environment variables."""
import os
from dataclasses import dataclass

APP_TITLE = "Ask Glenn, your company HR agent"
SERVICE_NAME = "ask-glenn"
MCP_SERVER_NAME = "geddes-hr-tools"
EXPECTED_TOOL_COUNT = 8


@dataclass(frozen=True)
class Settings:
    # "stub" uses the built-in demo agent. "real" imports agent.orchestrator,
    # which calls the Anthropic API (see the root config.py for model + key).
    agent_mode: str = os.getenv("AGENT_MODE", "stub")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")


def get_settings() -> Settings:
    s = Settings()
    if s.agent_mode not in ("stub", "real"):
        raise RuntimeError("AGENT_MODE must be 'stub' or 'real'.")
    if s.agent_mode == "real" and not s.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is missing. Set it in the environment before you start the app.")
    return s
