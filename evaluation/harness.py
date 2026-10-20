"""Evaluation harness for the Geddes HR Agent RAG layer.

Run as:

    python -m evaluation.harness

What it does, per gold_qa.json item (see evaluation/gold_qa.json):

1. Calls rag.retrieve.retrieve(query, k=5) and times it (time.perf_counter).
   This is done for every category, including tool_requiring/ambiguous/
   out_of_scope -- this module only owns rag/ + evaluation/, so it
   evaluates retrieval quality only. Full end-to-end agent behavior
   (tool-calling, confirmation gates, decline/deflect wording for
   out-of-scope questions) is the agent layer's responsibility (see
   agent_layer_interface_spec.md) and is out of scope here.
2. Runs a retrieval ablation across k = 3, 5, 8, reporting a doc-level
   hit-rate and citation (doc_id) overlap for each k.
3. If ANTHROPIC_API_KEY is set, uses the Anthropic API (model
   claude-sonnet-4-5) as an LLM judge to score, per item:
     - groundedness: does the retrieved context actually support the
       gold_answer?
     - citation_accuracy: do the retrieved chunks' citations match/overlap
       the gold_sources?
   If the key is not set (or the anthropic package errors), judging is
   skipped with a clear message -- the rest of the harness (retrieval,
   latency, k-ablation) still runs and is reported.

Outputs a human-readable report to stdout, and writes the raw numbers to
evaluation/results.json.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import time
from pathlib import Path
from typing import Any

from rag.retrieve import Chunk, retrieve

EVAL_DIR = Path(__file__).resolve().parent
GOLD_QA_PATH = EVAL_DIR / "gold_qa.json"
RESULTS_PATH = EVAL_DIR / "results.json"

ABLATION_K_VALUES = [3, 5, 8]
PRIMARY_K = 5
JUDGE_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------


def load_gold_qa(path: Path = GOLD_QA_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["items"]


# --------------------------------------------------------------------------
# Latency stats
# --------------------------------------------------------------------------


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (pct in [0, 100]) of a list of numbers.

    Returns 0.0 for an empty list rather than raising, so summary code can
    call this unconditionally.
    """
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    frac = rank - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * frac


def latency_stats(latencies_sec: list[float]) -> dict[str, float]:
    if not latencies_sec:
        return {"p50_ms": 0.0, "p95_ms": 0.0, "mean_ms": 0.0, "n": 0}
    return {
        "p50_ms": round(percentile(latencies_sec, 50) * 1000, 2),
        "p95_ms": round(percentile(latencies_sec, 95) * 1000, 2),
        "mean_ms": round(statistics.mean(latencies_sec) * 1000, 2),
        "n": len(latencies_sec),
    }


# --------------------------------------------------------------------------
# Retrieval-only metrics (no LLM needed)
# --------------------------------------------------------------------------


def gold_doc_ids(item: dict) -> set[str]:
    """Extract unique doc_ids from an item's gold_sources, e.g.
    "POL-005 §6.3" -> "POL-005"."""
    ids = set()
    for src in item.get("gold_sources", []):
        doc_id = src.split()[0] if src else ""
        if doc_id:
            ids.add(doc_id)
    return ids


def run_k_ablation(items: list[dict], k_values: list[int] = ABLATION_K_VALUES) -> dict:
    """For each k, measure doc-level hit-rate and citation (doc_id)
    overlap across all gold items, plus latency.

    hit-rate: fraction of items where at least one retrieved chunk's
    doc_id is among the item's gold doc_ids.
    citation overlap: average, per item, of
        |gold_doc_ids ∩ retrieved_doc_ids| / |gold_doc_ids|
    (items with no gold_sources are excluded from this average.)
    """
    table: dict[str, dict] = {}
    for k in k_values:
        hits = 0
        overlap_scores = []
        latencies = []
        for item in items:
            start = time.perf_counter()
            chunks = retrieve(item["question"], k=k)
            latencies.append(time.perf_counter() - start)

            expected = gold_doc_ids(item)
            retrieved_doc_ids = {c.doc_id for c in chunks}

            if expected:
                overlap = len(expected & retrieved_doc_ids) / len(expected)
                overlap_scores.append(overlap)
                if expected & retrieved_doc_ids:
                    hits += 1

        table[str(k)] = {
            "k": k,
            "hit_rate": round(hits / len(items), 3) if items else 0.0,
            "citation_doc_overlap": round(statistics.mean(overlap_scores), 3)
            if overlap_scores
            else 0.0,
            "latency": latency_stats(latencies),
        }
    return table


# --------------------------------------------------------------------------
# LLM judge (Anthropic API only -- per the team's hard constraint)
# --------------------------------------------------------------------------


def get_anthropic_client():
    """Return an anthropic.Anthropic client, or None (with a printed
    message) if the API key isn't set or the package is unavailable.
    Never falls back to another provider (Groq/Ollama/OpenAI) -- if
    Anthropic isn't usable, judging is simply skipped.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(
            "[harness] ANTHROPIC_API_KEY is not set -- skipping LLM-judge "
            "scoring (groundedness/citation accuracy). Retrieval, latency, "
            "and k-ablation metrics below are unaffected."
        )
        return None
    try:
        import anthropic
    except ImportError:
        print(
            "[harness] the 'anthropic' package is not installed -- skipping "
            "LLM-judge scoring. See evaluation/requirements.txt."
        )
        return None
    try:
        return anthropic.Anthropic(api_key=api_key)
    except Exception as exc:  # pragma: no cover - defensive
        print(f"[harness] could not create Anthropic client ({exc!r}) -- skipping LLM-judge scoring.")
        return None


_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def judge_item(client: Any, item: dict, chunks: list[Chunk]) -> dict | None:
    """Ask the Anthropic model to score groundedness and citation accuracy
    for one gold item against the chunks actually retrieved for it.

    Returns {"groundedness": float in [0,1], "citation_accuracy": float in
    [0,1], "explanation": str}, or None if the call/parse failed.
    """
    if client is None:
        return None

    context_block = "\n\n".join(
        f"[{c.citation}] {c.text}" for c in chunks
    ) or "(no chunks retrieved)"
    retrieved_citations = ", ".join(c.citation for c in chunks) or "(none)"

    prompt = f"""You are grading a policy-retrieval system for an HR assistant.

Question: {item['question']}

Gold answer (ground truth, written by a human reviewer):
{item['gold_answer']}

Gold citation sources (ground truth):
{', '.join(item.get('gold_sources', [])) or '(none)'}

Retrieved context chunks (what the retrieval system actually returned):
{context_block}

Retrieved citations: {retrieved_citations}

Score two things on a 0.0-1.0 scale:
1. "groundedness": does the retrieved context actually contain the
   information needed to support the gold answer? (1.0 = fully supports
   it, 0.0 = retrieved context is irrelevant or contradicts it.)
2. "citation_accuracy": do the retrieved chunks' citations match or
   meaningfully overlap the gold citation sources? (1.0 = same
   document(s)/section(s), 0.0 = no overlap at all.)

Respond with ONLY a JSON object, no other text:
{{"groundedness": <float>, "citation_accuracy": <float>, "explanation": "<one short sentence>"}}
"""

    try:
        response = client.messages.create(
            model=JUDGE_MODEL,
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        match = _JSON_BLOCK_RE.search(text)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        return {
            "groundedness": float(parsed.get("groundedness", 0.0)),
            "citation_accuracy": float(parsed.get("citation_accuracy", 0.0)),
            "explanation": parsed.get("explanation", ""),
        }
    except Exception as exc:  # pragma: no cover - network/parse dependent
        print(f"[harness] LLM judge call failed for item {item.get('id')}: {exc!r}")
        return None


# --------------------------------------------------------------------------
# Main evaluation run
# --------------------------------------------------------------------------


def evaluate(items: list[dict], client: Any) -> dict:
    """Run retrieval (+ optional LLM judging) for every item at
    PRIMARY_K. Returns per-item results plus per-category rollups."""
    per_item: list[dict] = []
    latencies: list[float] = []

    for item in items:
        start = time.perf_counter()
        chunks = retrieve(item["question"], k=PRIMARY_K)
        elapsed = time.perf_counter() - start
        latencies.append(elapsed)

        judge_result = judge_item(client, item, chunks) if client is not None else None

        per_item.append(
            {
                "id": item["id"],
                "category": item["category"],
                "question": item["question"],
                "retrieved_citations": [c.citation for c in chunks],
                "retrieved_doc_ids": sorted({c.doc_id for c in chunks}),
                "gold_sources": item.get("gold_sources", []),
                "latency_sec": round(elapsed, 4),
                "judge": judge_result,
            }
        )

    categories = sorted({item["category"] for item in items})
    per_category: dict[str, dict] = {}
    for category in categories:
        cat_results = [r for r in per_item if r["category"] == category]
        judged = [r["judge"] for r in cat_results if r["judge"] is not None]
        per_category[category] = {
            "n_items": len(cat_results),
            "n_judged": len(judged),
            "groundedness_pct": round(
                100 * statistics.mean(j["groundedness"] for j in judged), 1
            )
            if judged
            else None,
            "citation_accuracy_pct": round(
                100 * statistics.mean(j["citation_accuracy"] for j in judged), 1
            )
            if judged
            else None,
            "latency": latency_stats([r["latency_sec"] for r in cat_results]),
        }

    all_judged = [r["judge"] for r in per_item if r["judge"] is not None]
    overall = {
        "n_items": len(per_item),
        "n_judged": len(all_judged),
        "groundedness_pct": round(100 * statistics.mean(j["groundedness"] for j in all_judged), 1)
        if all_judged
        else None,
        "citation_accuracy_pct": round(
            100 * statistics.mean(j["citation_accuracy"] for j in all_judged), 1
        )
        if all_judged
        else None,
        "latency": latency_stats(latencies),
    }

    return {"per_item": per_item, "per_category": per_category, "overall": overall}


def print_report(eval_result: dict, ablation_table: dict) -> None:
    overall = eval_result["overall"]
    print("\n" + "=" * 72)
    print("GEDDES HR AGENT -- RAG EVALUATION REPORT")
    print("=" * 72)

    print(f"\nTotal gold items: {overall['n_items']} (LLM-judged: {overall['n_judged']})")
    if overall["groundedness_pct"] is not None:
        print(f"Overall groundedness:      {overall['groundedness_pct']}%")
        print(f"Overall citation accuracy: {overall['citation_accuracy_pct']}%")
    else:
        print("Overall groundedness / citation accuracy: N/A (no ANTHROPIC_API_KEY)")
    lat = overall["latency"]
    print(f"Overall retrieval latency: p50={lat['p50_ms']}ms  p95={lat['p95_ms']}ms  mean={lat['mean_ms']}ms")

    print("\n--- Per-category ---")
    header = f"{'category':<16}{'n':>4}{'judged':>8}{'ground%':>10}{'cite%':>8}{'p50ms':>9}{'p95ms':>9}"
    print(header)
    print("-" * len(header))
    for category, stats in sorted(eval_result["per_category"].items()):
        ground = f"{stats['groundedness_pct']}" if stats["groundedness_pct"] is not None else "N/A"
        cite = f"{stats['citation_accuracy_pct']}" if stats["citation_accuracy_pct"] is not None else "N/A"
        print(
            f"{category:<16}{stats['n_items']:>4}{stats['n_judged']:>8}"
            f"{ground:>10}{cite:>8}{stats['latency']['p50_ms']:>9}{stats['latency']['p95_ms']:>9}"
        )

    print("\n--- Retrieval ablation (k = 3, 5, 8) ---")
    header2 = f"{'k':>4}{'hit_rate':>10}{'cite_overlap':>14}{'p50ms':>9}{'p95ms':>9}"
    print(header2)
    print("-" * len(header2))
    for k_str, stats in ablation_table.items():
        print(
            f"{stats['k']:>4}{stats['hit_rate']:>10}{stats['citation_doc_overlap']:>14}"
            f"{stats['latency']['p50_ms']:>9}{stats['latency']['p95_ms']:>9}"
        )
    print("=" * 72 + "\n")


def main() -> dict:
    items = load_gold_qa()
    client = get_anthropic_client()

    ablation_table = run_k_ablation(items)
    eval_result = evaluate(items, client)

    print_report(eval_result, ablation_table)

    results = {
        "judge_model": JUDGE_MODEL,
        "llm_judge_enabled": client is not None,
        "n_items": len(items),
        "overall": eval_result["overall"],
        "per_category": eval_result["per_category"],
        "per_item": eval_result["per_item"],
        "k_ablation": ablation_table,
    }
    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Wrote raw results to {RESULTS_PATH}")
    return results


if __name__ == "__main__":
    main()
