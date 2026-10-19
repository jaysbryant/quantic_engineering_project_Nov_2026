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

    # Embeddings (local, free)
    EMBEDDING_MODEL: str = os.getenv(
        "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    )

    # Vector store / corpus
    CHROMA_DIR: str = os.getenv("CHROMA_DIR", str(ROOT / "chroma_db"))
    CORPUS_DIR: str = os.getenv("CORPUS_DIR", str(ROOT / "corpus"))
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "hr_policies")

    # RAG params (tunable for the ablation study)
    RETRIEVAL_K: int = _int("RETRIEVAL_K", 4)
    CHUNK_SIZE: int = _int("CHUNK_SIZE", 800)
    CHUNK_OVERLAP: int = _int("CHUNK_OVERLAP", 120)

    # MCP
    MCP_TRANSPORT: str = os.getenv("MCP_TRANSPORT", "stdio")
    MCP_SERVER_URL: str = os.getenv("MCP_SERVER_URL", "http://localhost:8100/mcp")

    # Mock data
    MOCK_DATA_DIR: str = os.getenv("MOCK_DATA_DIR", str(ROOT / "mock_data"))

    # Misc
    PORT: int = _int("PORT", 8000)
    RANDOM_SEED: int = _int("RANDOM_SEED", 42)


settings = Settings()
