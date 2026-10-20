"""RAG (retrieval-augmented generation) layer for the Geddes HR Agent.

This package provides the policy-corpus retriever that the agent layer's
MCP tools (search_policy_documents, get_policy_section, check_policy_compliance)
call, per agent_layer_interface_spec.md section 2.

Public entry points:
    rag.retrieve.retrieve(query, k=5, doc_filter=None) -> list[Chunk]
    rag.retrieve.chunk_count() -> int

To build/rebuild the vector index from the policy corpus, run:
    python -m rag.ingest
"""
