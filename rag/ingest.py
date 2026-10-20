"""Build (or rebuild) the Chroma vector index for the Geddes policy corpus.

Run as:

    python -m rag.ingest

This is "the one command" referenced in agent_layer_interface_spec.md --
it finds every POL-xxx markdown file in policy_corpus/markdown/ (skipping
CORPUS_GUIDE.md and anything that isn't a POL-*.md file), chunks each one
with rag.chunking, embeds each chunk with a local sentence-transformers
model, and (re)writes a persistent Chroma collection under
rag/chroma_index/.

Idempotent / rebuildable: the collection is dropped and recreated fresh on
every run, so running this script twice in a row (or after editing the
corpus) always produces a clean, consistent index.

PDF fallback: if a doc_id under policy_corpus/pdf/ has no corresponding
markdown file, it is ingested via the coarser chunk_pdf_file() path in
rag.chunking so the corpus is still fully covered. As of this writing
every POL-xxx doc has both formats, so this path is defensive rather than
exercised in practice.
"""

from __future__ import annotations

import sys
from pathlib import Path

from rag.chunking import chunk_markdown_file, chunk_pdf_file
from rag.config import (
    CHROMA_PERSIST_DIR,
    COLLECTION_NAME,
    CORPUS_GUIDE_FILENAME,
    EMBEDDING_MODEL_NAME,
    POLICY_CORPUS_MD_DIR,
    POLICY_CORPUS_PDF_DIR,
)


def _find_markdown_policy_files() -> list[Path]:
    """All POL-*.md files in the markdown corpus dir, sorted for determinism.

    Excludes CORPUS_GUIDE.md defensively (it lives in a different
    directory, but this is a belt-and-suspenders safety check per the
    project's ingestion rule: "Index only files that match
    markdown/POL-*.md ... Do not index this guide.").
    """
    if not POLICY_CORPUS_MD_DIR.is_dir():
        return []
    files = [
        p
        for p in POLICY_CORPUS_MD_DIR.glob("POL-*.md")
        if p.name != CORPUS_GUIDE_FILENAME
    ]
    return sorted(files)


def _find_orphan_pdf_doc_ids(markdown_doc_ids: set[str]) -> list[Path]:
    """PDF policy files whose doc_id has no markdown counterpart.

    doc_id is inferred from the filename prefix (e.g. "POL-005" from
    "POL-005_remote_and_hybrid_work.pdf") since we have not opened the
    PDF yet at this point.
    """
    if not POLICY_CORPUS_PDF_DIR.is_dir():
        return []
    orphans = []
    for p in sorted(POLICY_CORPUS_PDF_DIR.glob("POL-*.pdf")):
        doc_id = p.stem.split("_")[0]
        if doc_id not in markdown_doc_ids:
            orphans.append(p)
    return orphans


def build_chunks() -> list[dict]:
    """Chunk every markdown policy doc (and any PDF-only orphan docs)."""
    all_chunks: list[dict] = []
    seen_doc_ids: set[str] = set()

    for md_path in _find_markdown_policy_files():
        doc_chunks = chunk_markdown_file(md_path)
        if doc_chunks:
            seen_doc_ids.add(doc_chunks[0]["doc_id"])
        all_chunks.extend(doc_chunks)

    for pdf_path in _find_orphan_pdf_doc_ids(seen_doc_ids):
        doc_id = pdf_path.stem.split("_")[0]
        title = pdf_path.stem.split("_", 1)[-1].replace("_", " ").title()
        pdf_chunks = chunk_pdf_file(pdf_path, doc_id=doc_id, title=title)
        all_chunks.extend(pdf_chunks)
        seen_doc_ids.add(doc_id)

    return all_chunks


def _make_chunk_id(doc_id: str, index: int) -> str:
    """Deterministic chunk ID: same corpus -> same IDs every run."""
    return f"{doc_id}::chunk{index:04d}"


def run_ingest(verbose: bool = True) -> dict:
    """(Re)build the Chroma collection from scratch. Returns a summary dict."""
    import chromadb
    from sentence_transformers import SentenceTransformer

    chunks = build_chunks()
    doc_ids = sorted({c["doc_id"] for c in chunks})

    if verbose:
        print(f"Found {len(doc_ids)} policy document(s), {len(chunks)} chunk(s) total.")

    CHROMA_PERSIST_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_PERSIST_DIR))

    # Recreate fresh each run so ingestion is idempotent/rebuildable.
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    if not chunks:
        if verbose:
            print("No chunks found -- nothing to ingest. Check POLICY_CORPUS_MD_DIR.")
        return {"doc_count": 0, "chunk_count": 0}

    model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    texts = [c["text"] for c in chunks]
    embeddings = model.encode(
        texts,
        show_progress_bar=verbose,
        convert_to_numpy=True,
    ).tolist()

    # Chroma metadata values must be str/int/float/bool (no None).
    metadatas = [
        {
            "doc_id": c["doc_id"],
            "title": c["title"],
            "section": c["section"] or "",
            "section_number": c["section_number"] or "",
        }
        for c in chunks
    ]
    ids = [_make_chunk_id(c["doc_id"], i) for i, c in enumerate(chunks)]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )

    summary = {"doc_count": len(doc_ids), "chunk_count": len(chunks), "doc_ids": doc_ids}
    if verbose:
        print(f"Ingested {summary['chunk_count']} chunks from {summary['doc_count']} documents.")
        print(f"Persisted Chroma collection '{COLLECTION_NAME}' at {CHROMA_PERSIST_DIR}")
    return summary


if __name__ == "__main__":
    result = run_ingest(verbose=True)
    if result["chunk_count"] == 0:
        sys.exit(1)
