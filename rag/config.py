"""Configuration constants for the RAG layer.

All paths are resolved relative to the repo root via pathlib so that
behavior is robust to the current working directory a caller happens
to be running from (e.g. `python -m rag.ingest` from repo root vs.
importing `rag` from elsewhere).
"""

from __future__ import annotations

from pathlib import Path

# repo root = two levels up from this file (rag/config.py -> rag/ -> repo root)
REPO_ROOT: Path = Path(__file__).resolve().parent.parent

# Policy corpus locations (see policy_corpus/CORPUS_GUIDE.md).
POLICY_CORPUS_DIR: Path = REPO_ROOT / "policy_corpus"
POLICY_CORPUS_MD_DIR: Path = POLICY_CORPUS_DIR / "markdown"
POLICY_CORPUS_PDF_DIR: Path = POLICY_CORPUS_DIR / "pdf"

# Never index this file -- it contains the gold Q&A answer key.
CORPUS_GUIDE_FILENAME: str = "CORPUS_GUIDE.md"

# Chroma persistent vector store, local to this component.
# Gitignored (see rag/.gitignore) -- rebuildable with `python -m rag.ingest`.
CHROMA_PERSIST_DIR: Path = Path(__file__).resolve().parent / "chroma_index"
COLLECTION_NAME: str = "geddes_policy_corpus"

# Local, free embedding model (sentence-transformers). Anthropic has no
# embeddings API, so embeddings are produced locally per the team's
# agreed hard constraint.
EMBEDDING_MODEL_NAME: str = "BAAI/bge-small-en-v1.5"

# Fixed seed for any ordering/sampling/hashing that needs determinism,
# so ingestion is reproducible given the same source files.
RANDOM_SEED: int = 42

# Chunking: soft max size (characters) before we split a section's content
# further on paragraph boundaries. Most heading-delimited sections are
# already well under this budget.
MAX_CHUNK_CHARS: int = 1500
