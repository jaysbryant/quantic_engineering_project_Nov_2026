"""Tests for the PDF fallback chunker (rag/chunking.py::chunk_pdf_file).

Context (punch-list P2-4): every policy in this corpus currently exists as
both markdown and PDF (see ai-tooling.md section 2.1, the corpus was built
"in duplicate markdown and PDF"), and rag/ingest.py always prefers the
markdown version when both exist, since only markdown carries machine-usable
`##`/`###` heading structure for the heading-aware chunker
(chunk_markdown_file). chunk_pdf_file exists as a defensive fallback for any
policy that is PDF-only (see rag/ingest.py::_find_orphan_pdf_doc_ids), which
does not happen with the current corpus but would if a policy were ever
added as PDF-only. These tests exercise that fallback path directly against
a real PDF in the corpus, so it has test coverage even though the current
corpus never actually triggers it end-to-end through run_ingest().
"""

from __future__ import annotations

from pathlib import Path

import pytest

from rag.chunking import chunk_pdf_file
from rag.config import POLICY_CORPUS_PDF_DIR

POL_002_PDF = POLICY_CORPUS_PDF_DIR / "POL-002_paid_time_off_and_sick_leave.pdf"


@pytest.mark.skipif(not POL_002_PDF.exists(), reason="Corpus PDF not present in this checkout.")
def test_chunk_pdf_file_returns_nonempty_chunks():
    chunks = chunk_pdf_file(POL_002_PDF, doc_id="POL-002", title="Paid Time Off and Sick Leave")
    assert len(chunks) > 0


@pytest.mark.skipif(not POL_002_PDF.exists(), reason="Corpus PDF not present in this checkout.")
def test_chunk_pdf_file_sets_doc_id_and_title_on_every_chunk():
    chunks = chunk_pdf_file(POL_002_PDF, doc_id="POL-002", title="Paid Time Off and Sick Leave")
    assert all(c["doc_id"] == "POL-002" for c in chunks)
    assert all(c["title"] == "Paid Time Off and Sick Leave" for c in chunks)


@pytest.mark.skipif(not POL_002_PDF.exists(), reason="Corpus PDF not present in this checkout.")
def test_chunk_pdf_file_has_no_section_structure():
    """Unlike chunk_markdown_file, the PDF fallback has no heading
    structure to parse, so section/section_number are always blank/None
    (citations from these chunks degrade to doc_id-only, see
    rag/retrieve.py::_make_citation)."""
    chunks = chunk_pdf_file(POL_002_PDF, doc_id="POL-002", title="Paid Time Off and Sick Leave")
    assert all(c["section"] == "" for c in chunks)
    assert all(c["section_number"] is None for c in chunks)


@pytest.mark.skipif(not POL_002_PDF.exists(), reason="Corpus PDF not present in this checkout.")
def test_chunk_pdf_file_splits_into_multiple_chunks_for_a_multi_page_policy():
    """A small max_chars should still force multiple chunks for a
    multi-page policy, since chunk_pdf_file splits per page (pages are
    joined with a blank line and treated as "paragraphs" by
    _split_long_text). NOTE: unlike chunk_markdown_file, this does NOT
    strictly guarantee every chunk stays under max_chars: pypdf's
    extracted page text does not reliably contain the internal blank-line
    paragraph breaks that _split_long_text splits on, so a single page can
    still come out larger than max_chars (kept whole, per
    _split_long_text's documented behavior of never splitting
    mid-sentence). This is real, observed behavior, not a bug, and is one
    of the reasons markdown is the primary ingestion format -- see
    rag/ingest.py's module docstring and design-and-evaluation.md
    section 6."""
    chunks = chunk_pdf_file(POL_002_PDF, doc_id="POL-002", title="PTO", max_chars=500)
    assert len(chunks) > 1


def test_chunk_pdf_file_empty_pdf_returns_empty_list(tmp_path):
    """A PDF with no extractable text (e.g. a scanned image with no OCR
    layer) should return an empty list, not raise."""
    pypdf = pytest.importorskip("pypdf")
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    blank_pdf = tmp_path / "blank.pdf"
    with open(blank_pdf, "wb") as f:
        writer.write(f)

    chunks = chunk_pdf_file(blank_pdf, doc_id="POL-999", title="Blank")
    assert chunks == []
