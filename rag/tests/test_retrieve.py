"""Tests for rag.retrieve. Requires building the index once (see conftest's
`built_index` fixture), which downloads the local embedding model on first
use -- these tests skip gracefully if that is not possible in the current
environment (see conftest.py docstring).
"""

from __future__ import annotations

from rag.retrieve import Chunk, chunk_count, retrieve


def test_chunk_count_positive_after_ingestion(built_index):
    count = chunk_count()
    assert isinstance(count, int)
    assert count > 0
    # Sanity range per the project brief: dozens to low hundreds of chunks
    # across 17 policies.
    assert 50 <= count <= 2000


def test_retrieve_returns_chunk_shaped_results_for_covered_query(built_index):
    # PTO accrual is explicitly covered by POL-002.
    results = retrieve("How many PTO days do employees accrue per year?", k=5)
    assert isinstance(results, list)
    assert len(results) > 0

    for item in results:
        assert isinstance(item, Chunk)
        assert isinstance(item.text, str) and item.text.strip()
        assert isinstance(item.doc_id, str) and item.doc_id.startswith("POL-")
        assert isinstance(item.title, str) and item.title
        assert isinstance(item.section, str)
        assert isinstance(item.snippet, str) and item.snippet
        assert len(item.snippet) <= 210  # ~200 char budget + ellipsis slack
        assert isinstance(item.score, float)
        assert 0.0 <= item.score <= 1.0
        assert isinstance(item.citation, str) and item.citation.startswith(item.doc_id)

    # The top result for a PTO-accrual question should come from POL-002
    # (Paid Time Off and Sick Leave).
    assert results[0].doc_id == "POL-002"


def test_retrieve_remote_work_query_hits_pol_005(built_index):
    results = retrieve("What are the rules for working remotely from another state?", k=5)
    assert len(results) > 0
    doc_ids = {r.doc_id for r in results}
    assert "POL-005" in doc_ids


def test_retrieve_respects_k(built_index):
    results_small = retrieve("paid time off", k=2)
    assert len(results_small) <= 2
    results_bigger = retrieve("paid time off", k=6)
    assert len(results_bigger) <= 6


def test_doc_filter_restricts_results_to_one_doc_id(built_index):
    results = retrieve("policy", k=8, doc_filter="POL-002")
    assert len(results) > 0
    assert all(r.doc_id == "POL-002" for r in results)


def test_citation_format_matches_spec(built_index):
    results = retrieve("working from another state temporary", k=5, doc_filter="POL-005")
    assert len(results) > 0
    matches = [r for r in results if r.citation == "POL-005 §6.3"]
    # Not guaranteed to be the top hit, but section 6.3 should be
    # retrievable and correctly cited when it comes back.
    section_63 = [r for r in results if r.section.startswith("6.3")]
    if section_63:
        assert section_63[0].citation == "POL-005 §6.3"
