"""What the agent returns to /chat: citation fields and the graceful error. No API calls."""
from __future__ import annotations

import asyncio
import logging

from agent import orchestrator as O

CHUNK = {"doc_id": "POL-005", "title": "Remote and Hybrid Work", "section": "6.3",
         "text": "Full section text.", "snippet": "Work from another state for 21 to 60 days...",
         "citation": "POL-005 §6.3"}


def test_citations_keep_title_and_snippet_from_every_rag_tool():
    # One payload shaped like each RAG tool's result.
    search = {"query": "remote", "results": [CHUNK]}
    section = {"doc_id": "POL-010", "found": True,
               "sections": [{**CHUNK, "doc_id": "POL-010", "title": "Information Security",
                             "section": "5", "citation": "POL-010 §5"}]}
    compliance = {"topic": "remote", "evidence": [CHUNK]}
    sink: dict = {}
    for payload in (search, section, compliance):
        O._extract_citations(payload, sink)

    assert list(sink) == ["POL-005 §6.3", "POL-010 §5"]
    assert sink["POL-005 §6.3"]["title"] == "Remote and Hybrid Work"
    assert sink["POL-005 §6.3"]["snippet"].startswith("Work from another state")
    assert sink["POL-010 §5"]["title"] == "Information Security"


def test_agent_error_is_logged_not_returned(monkeypatch, caplog):
    async def boom(_prompt, **_):
        raise RuntimeError("secret-internal-detail")

    monkeypatch.setattr(O.get_orchestrator(), "run", boom)
    with caplog.at_level(logging.ERROR, logger=O.__name__):
        out = asyncio.run(O.run_chat("What are the holidays?", "GC-1042", "err1"))

    step = out["trace"][-1]["detail"]
    assert step["action"] == "tool_unavailable"
    assert "secret-internal-detail" not in str(out)
    assert "secret-internal-detail" in caplog.text
