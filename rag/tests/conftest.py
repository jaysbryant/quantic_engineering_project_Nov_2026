"""Shared pytest fixtures for rag/tests.

A single module-scoped fixture builds the Chroma index once (not per
test) so tests that exercise retrieve()/chunk_count() stay fast.

The embedding model (bge-small-en-v1.5, via fastembed) is downloaded on
first use. In network-restricted environments (e.g. some sandboxed agent
shells with an egress allowlist that does not include huggingface.co) that
download can fail; in a genuinely restricted *local dev* environment the
embedding-dependent tests are skipped with a clear message, since that is
an environment limitation, not a code defect. Pure chunking tests (no
network involved) always run either way.

In CI (GitHub Actions sets CI=true automatically), there is no such
restriction, a real network is available, so a failure there is a real
regression, not an environment limitation. The fixture fails hard (not
skip) when CI=true, per punch-list item P2-6: RAG tests should not be able
to silently skip retrieval testing in the pipeline that actually gates
deploys.
"""

from __future__ import annotations

import os

import pytest

_IN_CI = os.environ.get("CI", "").lower() == "true"


@pytest.fixture(scope="session")
def built_index():
    """Ensure the Chroma index is built once for the whole test session.

    Skips dependent tests only outside CI, when the local embedding model
    cannot be downloaded/loaded (e.g. a restricted sandbox). In CI, the
    same failure fails the test run instead, since CI has real network
    access and a failure there is a genuine regression.
    """
    try:
        from rag.ingest import run_ingest

        summary = run_ingest(verbose=False)
    except Exception as exc:  # pragma: no cover - environment-dependent
        message = (
            "Could not build the RAG index (likely no network access to "
            f"download the bge-small-en-v1.5 embedding model in this "
            f"environment): {exc!r}"
        )
        if _IN_CI:
            pytest.fail(message)
        pytest.skip(message)
    if summary["chunk_count"] == 0:
        msg = "Ingestion produced zero chunks; check POLICY_CORPUS_MD_DIR."
        if _IN_CI:
            pytest.fail(msg)
        pytest.skip(msg)
    return summary
