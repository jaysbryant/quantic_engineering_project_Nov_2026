"""Retriever interface for the Geddes HR Agent RAG layer.

Matches agent_layer_interface_spec.md section 2 EXACTLY:

    def retrieve(query: str, k: int = 5, doc_filter: str | None = None) -> list[Chunk]: ...
    def chunk_count() -> int: ...

The agent layer's RAG-backed MCP tools (search_policy_documents,
get_policy_section, check_policy_compliance) import and call `retrieve`
directly; they do not build their own retrieval.

Cold start: if the persisted Chroma collection under rag/chroma_index/
does not exist yet (or is empty), this module runs the ingestion pipeline
(rag.ingest.run_ingest) once automatically on first use, so importing this
module cold still "just works" without a manual step. For a deliberate,
explicit rebuild (e.g. after editing the policy corpus), run:

    python -m rag.ingest
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag.config import CHROMA_PERSIST_DIR, COLLECTION_NAME, EMBEDDING_MODEL_NAME

SNIPPET_MAX_CHARS = 200


@dataclass
class Chunk:
    text: str
    doc_id: str
    title: str
    section: str
    snippet: str
    score: float
    citation: str


# Module-level singletons, created lazily on first use so importing this
# module has no side effects (and so tests can import it without needing
# a GPU/model download unless retrieve()/chunk_count() is actually called).
_client = None
_collection = None
_embedding_model = None


def _get_client():
    global _client
    if _client is None:
        import chromadb

        CHROMA_PERSIST_DIR.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(CHROMA_PERSIST_DIR))
    return _client


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from fastembed import TextEmbedding

        _embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL_NAME)
    return _embedding_model


def _get_collection(auto_ingest: bool = True):
    """Return the Chroma collection, auto-building the index on first use
    if it does not exist yet or is empty."""
    global _collection

    client = _get_client()
    try:
        collection = client.get_collection(COLLECTION_NAME)
    except Exception:
        collection = None

    needs_ingest = collection is None or (auto_ingest and collection.count() == 0)
    if needs_ingest and auto_ingest:
        from rag.ingest import run_ingest

        run_ingest(verbose=True)
        collection = client.get_collection(COLLECTION_NAME)

    _collection = collection
    return _collection


def _make_snippet(text: str, max_chars: int = SNIPPET_MAX_CHARS) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    truncated = cleaned[:max_chars].rsplit(" ", 1)[0]
    return truncated.rstrip(",.;:") + "..."


def _make_citation(doc_id: str, section_number: str | None) -> str:
    """Format a citation exactly like "POL-005 §6.3".

    Degrades gracefully to just the doc_id if no section number was
    parsed for this chunk (e.g. a PDF-fallback chunk with no heading
    structure).
    """
    if section_number:
        return f"{doc_id} §{section_number}"
    return doc_id


def _distance_to_score(distance: float) -> float:
    """Convert a Chroma cosine distance to a similarity score in [0, 1].

    Chroma's cosine distance is 1 - cosine_similarity, in range [0, 2].
    We clamp to [0, 1] since near-duplicate/duplicate text (distance ~0)
    is the practically relevant end of the range for this corpus.
    """
    similarity = 1.0 - (distance / 2.0)
    return max(0.0, min(1.0, similarity))


def retrieve(query: str, k: int = 5, doc_filter: str | None = None) -> list[Chunk]:
    """Semantic search over the policy corpus.

    Args:
        query: natural-language question or search string.
        k: number of chunks to return.
        doc_filter: if set, restrict results to this one doc_id
            (e.g. "POL-005"), via a Chroma `where` filter.

    Returns:
        list[Chunk], best match first (highest score).
    """
    collection = _get_collection()
    if collection is None or collection.count() == 0:
        return []

    model = _get_embedding_model()
    # fastembed bge models use a query-specific prefix via query_embed().
    query_embedding = [vec.tolist() for vec in model.query_embed([query])]

    where = {"doc_id": doc_filter} if doc_filter else None

    result = collection.query(
        query_embeddings=query_embedding,
        n_results=max(1, k),
        where=where,
    )

    chunks: list[Chunk] = []
    ids = result.get("ids") or [[]]
    documents = result.get("documents") or [[]]
    metadatas = result.get("metadatas") or [[]]
    distances = result.get("distances") or [[]]

    if not ids or not ids[0]:
        return []

    for text, meta, distance in zip(documents[0], metadatas[0], distances[0]):
        doc_id = meta.get("doc_id", "")
        title = meta.get("title", "")
        section = meta.get("section", "") or ""
        section_number = meta.get("section_number") or None

        chunks.append(
            Chunk(
                text=text,
                doc_id=doc_id,
                title=title,
                section=section,
                snippet=_make_snippet(text),
                score=_distance_to_score(distance),
                citation=_make_citation(doc_id, section_number),
            )
        )

    return chunks


def chunk_count() -> int:
    """Total number of chunks currently in the index (auto-ingests if the
    index does not exist yet, same as retrieve())."""
    collection = _get_collection()
    if collection is None:
        return 0
    return collection.count()
