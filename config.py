"""Central configuration, loaded from environment variables (.env in dev).

Secrets (e.g. ANTHROPIC_API_KEY) are read from the environment and never
hard-coded, per the project's Environment & Reproducibility requirement.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


class Settings:
    # LLM (agent)
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")

    # NOTE: RAG settings (embedding model, chunk size, retrieval k, vector
    # store location, collection name) are NOT environment-configurable.
    # They are fixed constants in rag/config.py, which is the single source
    # of truth for the RAG layer. This file used to duplicate them with
    # different (stale) defaults -- e.g. sentence-transformers/MiniLM instead
    # of the fastembed/bge-small-en-v1.5 the code actually uses, and a 800
    # char / k=4 default instead of the real 1500 char / k=5 -- which never
    # took effect since nothing read these fields. Removed to avoid
    # confusion; see rag/config.py and design-and-evaluation.md section 6.

    # MCP
    MCP_TRANSPORT: str = os.getenv("MCP_TRANSPORT", "stdio")
    MCP_SERVER_URL: str = os.getenv("MCP_SERVER_URL", "http://localhost:8100/mcp")

    # Mock data
    MOCK_DATA_DIR: str = os.getenv("MOCK_DATA_DIR", str(ROOT / "mock_data"))

    # Misc
    PORT: int = _int("PORT", 8000)
    RANDOM_SEED: int = _int("RANDOM_SEED", 42)


settings = Settings()
