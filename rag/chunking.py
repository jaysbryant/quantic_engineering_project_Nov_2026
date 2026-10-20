"""Heading-aware chunker for the Geddes policy corpus.

Primary path: parse YAML front matter from a markdown policy file to get
doc_id/title, then walk the body splitting on "## " (section) and "### "
(subsection) headings. Each chunk is tagged with the nearest enclosing
section/subsection so it can be cited as e.g. "POL-005 §6.3".

Fallback path (chunk_pdf): a defensive, heading-less chunker used only if
a doc_id has no corresponding markdown file (shouldn't happen today, since
every POL-xxx has both a markdown and a PDF version, but the PDF directory
is kept as a fallback source per the project spec).

Chunking is deterministic: for a fixed input file, the same ordered list of
chunk dicts is produced every time. RANDOM_SEED is wired in (even though no
true randomness is used today) so any future sampling/ordering logic stays
reproducible.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from rag.config import MAX_CHUNK_CHARS, RANDOM_SEED

# Matches a leading numeric heading label, e.g. "6.3 Temporary work..." or
# "6. Working from another U.S. state" -> number group "6.3" / "6".
_HEADING_NUMBER_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s*(.*)$")

_FRONT_MATTER_RE = re.compile(r"^---\s*\n(.*?\n)---\s*\n(.*)$", re.DOTALL)

# Wire the fixed seed in for any future ordering/sampling needs.
_rng = random.Random(RANDOM_SEED)


@dataclass
class _Heading:
    number: str | None
    title: str
    raw: str  # original heading text, e.g. "6.3 Temporary work from another state"


def parse_front_matter(raw_text: str) -> tuple[dict, str]:
    """Split a markdown file's YAML front matter from its body.

    Returns (metadata_dict, body_text). If there is no front matter block,
    returns ({}, raw_text) unchanged.
    """
    match = _FRONT_MATTER_RE.match(raw_text)
    if not match:
        return {}, raw_text
    yaml_block, body = match.group(1), match.group(2)
    metadata = yaml.safe_load(yaml_block) or {}
    return metadata, body


def _parse_heading_text(text: str) -> _Heading:
    text = text.strip()
    m = _HEADING_NUMBER_RE.match(text)
    if m and m.group(1):
        number, rest = m.group(1), m.group(2).strip()
        return _Heading(number=number, title=rest, raw=f"{number} {rest}".strip())
    return _Heading(number=None, title=text, raw=text)


def _split_on_headings(body: str) -> list[dict]:
    """Walk the body line by line, bucketing content under the nearest
    enclosing ## section and ### subsection.

    Returns a list of raw section records (pre char-budget splitting):
        {"section": str, "section_number": str | None, "text": str}
    """
    lines = body.splitlines()

    current_h2: _Heading | None = None
    current_h3: _Heading | None = None
    buffer: list[str] = []
    records: list[dict] = []

    def flush() -> None:
        content = "\n".join(buffer).strip()
        buffer.clear()
        if not content:
            return
        heading = current_h3 or current_h2
        if heading is None:
            # Content before the first ## heading (title/disclaimer block) --
            # not tied to a citable section, so it is not indexed.
            return
        records.append(
            {
                "section": heading.raw,
                "section_number": heading.number,
                "text": content,
            }
        )

    for line in lines:
        if line.startswith("### "):
            flush()
            current_h3 = _parse_heading_text(line[4:])
            continue
        if line.startswith("## "):
            flush()
            current_h2 = _parse_heading_text(line[3:])
            current_h3 = None
            continue
        if line.startswith("# "):
            # Top-level document title -- not a citable section.
            flush()
            current_h2 = None
            current_h3 = None
            continue
        buffer.append(line)

    flush()
    return records


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """Split text on paragraph (blank-line) boundaries, keeping each part
    under max_chars where possible. If a single paragraph itself exceeds
    max_chars, it is kept whole (we do not split mid-sentence)."""
    if len(text) <= max_chars:
        return [text]

    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    parts: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para) + 2
        if current and current_len + para_len > max_chars:
            parts.append("\n\n".join(current))
            current, current_len = [], 0
        current.append(para)
        current_len += para_len

    if current:
        parts.append("\n\n".join(current))

    return parts or [text]


def chunk_markdown_file(path: Path, max_chars: int = MAX_CHUNK_CHARS) -> list[dict]:
    """Chunk a single POL-xxx markdown file into heading-aware chunks.

    Each returned dict: {text, doc_id, title, section, section_number}.
    Order is stable (document order, top to bottom).
    """
    raw_text = Path(path).read_text(encoding="utf-8")
    metadata, body = parse_front_matter(raw_text)

    doc_id = metadata.get("doc_id") or path.stem.split("_")[0]
    title = metadata.get("title") or doc_id

    raw_sections = _split_on_headings(body)

    chunks: list[dict] = []
    for sec in raw_sections:
        parts = _split_long_text(sec["text"], max_chars)
        for part in parts:
            # Keep heading context prefixed on every chunk so the embedded
            # text (and anything an LLM reads later) carries its section
            # label even when a long section has been split further.
            prefixed_text = f"{sec['section']}\n\n{part}" if sec["section"] else part
            chunks.append(
                {
                    "text": prefixed_text,
                    "doc_id": doc_id,
                    "title": title,
                    "section": sec["section"],
                    "section_number": sec["section_number"],
                }
            )
    return chunks


def chunk_pdf_file(path: Path, doc_id: str, title: str, max_chars: int = MAX_CHUNK_CHARS) -> list[dict]:
    """Defensive fallback chunker for a policy that only exists as a PDF
    (no markdown counterpart). PDFs in this corpus have no machine-usable
    heading structure, so this produces coarser, section-less chunks.
    Citations built from these chunks degrade gracefully to just the
    doc_id (no "§" section), per rag/retrieve.py.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - exercised only if pypdf missing
        raise RuntimeError(
            "pypdf is required for the PDF fallback ingestion path "
            "(see rag/requirements.txt)"
        ) from exc

    reader = PdfReader(str(path))
    full_text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    full_text = full_text.strip()
    if not full_text:
        return []

    parts = _split_long_text(full_text, max_chars)
    chunks: list[dict] = []
    for part in parts:
        chunks.append(
            {
                "text": part,
                "doc_id": doc_id,
                "title": title,
                "section": "",
                "section_number": None,
            }
        )
    return chunks
