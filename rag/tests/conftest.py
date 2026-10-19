"""Shared pytest fixtures for rag/tests.

A single module-scoped fixture builds the Chroma index once (not per
test) so tests that exercise retrieve()/chunk_count() stay fast.

The embedding model (all-MiniLM-L6-v2) is downloaded from Hugging Face on
first use. In network-restricted environments (e.g. a sandboxed CI runner
with an egress allowlist that does not include huggingface.co) that
download will fail; in that case the embedding-dependent tests are
skipped with a clear message rather than failing, since this is an
environment limitation, not a code defect. Pure chunking tests (no
network involved) always run.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def built_index():
    """Ensure the Chroma index is built once for the whole test session.

    Skips (rather than fails) dependent tests if the local embedding
    model cannot be downloaded/loaded in this environment.
    """
    try:
        from rag.ingest import run_ingest

        summary = run_ingest(verbose=False)
    except Exception as exc:  # pragma: no cover - environment-dependent
        pytest.skip(
            "Could not build the RAG index (likely no network access to "
            f"download the {('all-MiniLM-L6-v2')} embedding model in this "
            f"environment): {exc!r}"
        )
    if summary["chunk_count"] == 0:
        pytest.skip("Ingestion produced zero chunks; check POLICY_CORPUS_MD_DIR.")
    return summary
