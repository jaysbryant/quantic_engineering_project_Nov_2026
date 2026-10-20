"""Tests for rag.chunking -- pure text processing, no network/model needed."""

from __future__ import annotations

from rag.chunking import chunk_markdown_file, parse_front_matter
from rag.config import POLICY_CORPUS_MD_DIR

POL_005_PATH = POLICY_CORPUS_MD_DIR / "POL-005_remote_and_hybrid_work.md"
POL_002_PATH = POLICY_CORPUS_MD_DIR / "POL-002_paid_time_off_and_sick_leave.md"


def test_corpus_sample_files_exist():
    assert POL_005_PATH.is_file(), "expected sample policy file is missing"
    assert POL_002_PATH.is_file(), "expected sample policy file is missing"


def test_parse_front_matter_extracts_doc_id_and_title():
    raw_text = POL_005_PATH.read_text(encoding="utf-8")
    metadata, body = parse_front_matter(raw_text)
    assert metadata["doc_id"] == "POL-005"
    assert metadata["title"] == "Remote and Hybrid Work"
    assert "## 1. Purpose" in body


def test_chunk_markdown_file_basic_shape():
    chunks = chunk_markdown_file(POL_005_PATH)
    assert len(chunks) > 0
    for chunk in chunks:
        assert set(chunk.keys()) == {"text", "doc_id", "title", "section", "section_number"}
        assert chunk["doc_id"] == "POL-005"
        assert chunk["title"] == "Remote and Hybrid Work"
        assert isinstance(chunk["text"], str) and chunk["text"].strip()


def test_chunk_markdown_file_finds_known_subsection():
    """POL-005 section 6.3 is the canonical example cited throughout the
    project spec ("POL-005 §6.3", temporary work from another state)."""
    chunks = chunk_markdown_file(POL_005_PATH)
    matches = [c for c in chunks if c["section_number"] == "6.3"]
    assert matches, "expected to find a chunk for section 6.3"
    chunk = matches[0]
    assert "another state" in chunk["section"].lower()
    assert "workdays" in chunk["text"].lower()


def test_chunk_markdown_file_tracks_nested_subsections_distinctly():
    chunks = chunk_markdown_file(POL_005_PATH)
    section_numbers = {c["section_number"] for c in chunks}
    # Section 6 has subsections 6.1-6.4; each should be tracked separately,
    # distinct from a bare top-level "6".
    assert {"6.1", "6.2", "6.3", "6.4"}.issubset(section_numbers)


def test_chunk_markdown_file_deterministic_ordering():
    """Chunking the same file twice must give the same ordered output."""
    chunks_a = chunk_markdown_file(POL_005_PATH)
    chunks_b = chunk_markdown_file(POL_005_PATH)
    assert [c["section_number"] for c in chunks_a] == [c["section_number"] for c in chunks_b]
    assert [c["text"] for c in chunks_a] == [c["text"] for c in chunks_b]


def test_chunk_markdown_file_pto_policy_has_accrual_section():
    chunks = chunk_markdown_file(POL_002_PATH)
    assert any("accrual" in (c["section"] or "").lower() for c in chunks)
    assert any("15 days" in c["text"] or "120 hours" in c["text"] for c in chunks)
