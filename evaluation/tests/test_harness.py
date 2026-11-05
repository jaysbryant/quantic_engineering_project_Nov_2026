"""Tests for evaluation.harness that do NOT require a live Anthropic API
key: LLM-judge calls are monkeypatched/skipped rather than hitting the
network. These tests verify:
  - gold_qa.json loads and spans all 5 categories with ~25 items
  - the latency/percentile helper computes correctly on synthetic data
  - the k-ablation loop calls retrieve() with each k value (3, 5, 8)
  - the judge plumbing behaves correctly with and without a client
"""

from __future__ import annotations

import os

import pytest

from evaluation import harness
from rag.retrieve import Chunk

EXPECTED_CATEGORIES = {
    "straightforward",
    "multi_document",
    "tool_requiring",
    "ambiguous",
    "out_of_scope",
    "escalation",
}

VALID_ACTIONS = {"answer", "clarify", "decline", "escalate", "confirm"}


def _fake_chunk(doc_id: str = "POL-002", section_number: str = "3.1") -> Chunk:
    return Chunk(
        text=f"Fake chunk text for {doc_id} section {section_number}.",
        doc_id=doc_id,
        title="Fake Title",
        section=f"{section_number} Fake Section",
        snippet="Fake snippet...",
        score=0.9,
        citation=f"{doc_id} §{section_number}",
    )


# --------------------------------------------------------------------------
# gold_qa.json
# --------------------------------------------------------------------------


def test_gold_qa_loads_and_spans_all_categories():
    items = harness.load_gold_qa()
    assert 20 <= len(items) <= 30, f"expected ~25 gold items, got {len(items)}"

    categories = {item["category"] for item in items}
    assert categories == EXPECTED_CATEGORIES

    for item in items:
        assert set(["id", "category", "question", "gold_answer", "gold_sources", "notes"]).issubset(
            item.keys()
        )
        assert item["question"].strip()
        assert item["gold_answer"].strip()
        assert isinstance(item["gold_sources"], list)


def test_gold_qa_items_carry_expected_tools_and_action_for_e2e_eval():
    """Every gold item has the fields evaluation/e2e_eval.py scores against."""
    for item in harness.load_gold_qa():
        assert item["expected_action"] in VALID_ACTIONS, item["id"]
        assert isinstance(item["expected_tools"], list), item["id"]
        if item["expected_action"] == "confirm":
            assert item.get("confirm_message"), item["id"]
            assert item.get("expected_tool_after_confirm"), item["id"]


def test_gold_doc_ids_parses_citation_strings():
    item = {"gold_sources": ["POL-005 §6.3", "POL-010 §5", "POL-005 §10"]}
    assert harness.gold_doc_ids(item) == {"POL-005", "POL-010"}


def test_gold_doc_ids_handles_missing_sources():
    assert harness.gold_doc_ids({"gold_sources": []}) == set()
    assert harness.gold_doc_ids({}) == set()


# --------------------------------------------------------------------------
# Latency / percentile helpers
# --------------------------------------------------------------------------


def test_percentile_on_synthetic_data():
    values = [float(i) for i in range(1, 11)]  # 1..10
    assert harness.percentile(values, 50) == pytest.approx(5.5, rel=1e-6)
    assert harness.percentile(values, 0) == pytest.approx(1.0)
    assert harness.percentile(values, 100) == pytest.approx(10.0)


def test_percentile_empty_list_returns_zero():
    assert harness.percentile([], 50) == 0.0


def test_latency_stats_converts_to_milliseconds():
    # 10ms, 20ms, 30ms, 40ms, 50ms (as seconds)
    latencies = [0.01, 0.02, 0.03, 0.04, 0.05]
    stats = harness.latency_stats(latencies)
    assert stats["n"] == 5
    assert stats["mean_ms"] == pytest.approx(30.0, rel=1e-6)
    assert stats["p50_ms"] == pytest.approx(30.0, rel=1e-6)
    assert stats["p95_ms"] > stats["p50_ms"]


def test_latency_stats_empty_list():
    stats = harness.latency_stats([])
    assert stats == {"p50_ms": 0.0, "p95_ms": 0.0, "mean_ms": 0.0, "n": 0}


# --------------------------------------------------------------------------
# k-ablation loop (retrieve() mocked -- no network/model needed)
# --------------------------------------------------------------------------


def test_run_k_ablation_calls_retrieve_with_each_k(monkeypatch):
    calls: list[int] = []

    def fake_retrieve(query, k=5, doc_filter=None):
        calls.append(k)
        return [_fake_chunk("POL-002", "3.1")]

    monkeypatch.setattr(harness, "retrieve", fake_retrieve)

    items = [
        {"question": "How many PTO days?", "gold_sources": ["POL-002 §3.1"]},
        {"question": "Can I expense a laptop?", "gold_sources": ["POL-006 §9.2"]},
    ]
    table = harness.run_k_ablation(items, k_values=[3, 5, 8])

    assert set(calls) == {3, 5, 8}
    assert set(table.keys()) == {"3", "5", "8"}
    for k_str, stats in table.items():
        assert stats["k"] == int(k_str)
        assert 0.0 <= stats["hit_rate"] <= 1.0
        assert 0.0 <= stats["citation_doc_overlap"] <= 1.0

    # Item 1's gold doc (POL-002) matches what fake_retrieve always returns,
    # so hit_rate should reflect at least that hit for every k.
    for stats in table.values():
        assert stats["hit_rate"] >= 0.5


def test_evaluate_without_client_skips_judging(monkeypatch):
    def fake_retrieve(query, k=5, doc_filter=None):
        return [_fake_chunk("POL-002", "3.1")]

    monkeypatch.setattr(harness, "retrieve", fake_retrieve)

    items = harness.load_gold_qa()[:3]
    result = harness.evaluate(items, client=None)

    assert len(result["per_item"]) == 3
    for item_result in result["per_item"]:
        assert item_result["judge"] is None
    assert result["overall"]["groundedness_pct"] is None
    assert result["overall"]["citation_accuracy_pct"] is None
    assert result["overall"]["latency"]["n"] == 3


# --------------------------------------------------------------------------
# LLM judge plumbing (mocked client -- no real Anthropic call)
# --------------------------------------------------------------------------


def test_judge_item_returns_none_without_client():
    item = {"question": "q", "gold_answer": "a", "gold_sources": []}
    assert harness.judge_item(None, item, []) is None


def test_judge_item_parses_valid_json_response():
    class FakeBlock:
        type = "text"
        text = '{"groundedness": 0.8, "citation_accuracy": 0.5, "explanation": "looks fine"}'

    class FakeResponse:
        content = [FakeBlock()]

    class FakeMessages:
        def create(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        messages = FakeMessages()

    item = {
        "question": "How many PTO days?",
        "gold_answer": "15/20/25 depending on tenure.",
        "gold_sources": ["POL-002 §3.1"],
    }
    result = harness.judge_item(FakeClient(), item, [_fake_chunk()])
    assert result == {"groundedness": 0.8, "citation_accuracy": 0.5, "explanation": "looks fine"}


def test_judge_item_handles_malformed_response_gracefully():
    class FakeBlock:
        type = "text"
        text = "not valid json at all"

    class FakeResponse:
        content = [FakeBlock()]

    class FakeMessages:
        def create(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        messages = FakeMessages()

    item = {"question": "q", "gold_answer": "a", "gold_sources": []}
    assert harness.judge_item(FakeClient(), item, []) is None


def test_get_anthropic_client_returns_none_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert harness.get_anthropic_client() is None


@pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set in this environment; skipping live client construction test",
)
def test_get_anthropic_client_returns_client_with_api_key():
    client = harness.get_anthropic_client()
    assert client is not None
