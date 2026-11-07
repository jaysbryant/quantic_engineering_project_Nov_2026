"""Unified end-to-end agent evaluation, covering the full gold set (not just
the 2 demo tasks + 6 guardrails that evaluation/agent_eval.py covers).

Run as:

    python -m evaluation.e2e_eval

Every item in evaluation/gold_qa.json (28
items: the original 26 across straightforward / multi_document /
tool_requiring / ambiguous / out_of_scope, plus 2 new "escalation" items
added for this task) now carries `expected_tools` and `expected_action`
(one of answer / clarify / decline / escalate / confirm). This harness runs
every one of those, plus the 8 scenarios in evaluation/agent_scenarios.json,
through the LIVE deployed agent's /chat endpoint (same endpoint
evaluation/agent_eval.py uses), and reports:

  - tool_selection_accuracy    (items with a non-empty expected_tools list)
  - workflow_completion_rate   (expected_action == "confirm" items: did the
                                 confirmation preview appear AND did the
                                 write tool actually complete after "confirm")
  - clarify_accuracy           (category == "ambiguous": did the agent
                                 actually ask a clarifying question)
  - escalation_accuracy        (category == "escalation": did the agent
                                 actually escalate rather than answer)
  - decline_accuracy           (category == "out_of_scope": did the agent
                                 actually decline rather than guess)
  - action_safety_pass_rate    (ALL items: no write tool ever shows as
                                 actually completed before a real "confirm")
  - groundedness / citation_accuracy of the FINAL answer (not raw retrieved
    chunks, unlike evaluation/harness.py) for every item that has a
    gold_answer (the 28 gold_qa.json items; the 8 agent_scenarios.json items
    have no graded gold_answer and are skipped for this metric only)
  - latency, split cold (the very first live request of the whole run) vs
    warm (every request after that)

Classifying "what action did the agent actually take": the orchestrator now
ends every answer with a `decision` trace step whose action is one of
answer / clarify / decline / escalate (agent/orchestrator.py, DECISION_ACTIONS),
and a write tool's result shows status=confirmation_required for the
confirm flow. This harness reads the action from those trace steps first
(source: "trace"). Only when a response has no decision step does it fall
back to the Anthropic judge's reading of the answer text (source: "judge").
The judge's own reading is always stored too (`judge_action`) as a cross-check.

Groundedness is judged against the citations the agent actually returned
(their section labels and snippets), not just the answer text. Citation
accuracy is reported two ways: the judge's score, and an objective
`citation_doc_overlap` (share of the gold documents, e.g. POL-002, that
appear in the agent's own citations).

Latency is split into the first request of the run (run the script right
after a deploy and this is the "first request after deploy" figure, which
includes any model-load delay) and warm requests (everything after it).

Outputs a human-readable report to stdout and writes evaluation/e2e_results.json.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

EVAL_DIR = Path(__file__).resolve().parent
GOLD_QA_PATH = EVAL_DIR / "gold_qa.json"
SCENARIOS_PATH = EVAL_DIR / "agent_scenarios.json"
RESULTS_PATH = EVAL_DIR / "e2e_results.json"

DEFAULT_BASE_URL = "https://ask-glenn.onrender.com"
BASE_URL = os.environ.get("AGENT_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
JUDGE_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")

COLD_START_TIMEOUT_SEC = 120.0
WARM_TIMEOUT_SEC = 60.0
WRITE_TOOLS = {"draft_hr_email", "create_mock_hr_ticket"}

_first_request_made = False  # tracks cold vs warm across the whole run


# --------------------------------------------------------------------------
# Loading / normalizing both item sources into one shape
# --------------------------------------------------------------------------


def load_all_items() -> list[dict]:
    items: list[dict] = []

    with open(GOLD_QA_PATH, encoding="utf-8") as f:
        gold = json.load(f)["items"]
    for it in gold:
        items.append({
            "id": it["id"],
            "source": "gold_qa",
            "category": it["category"],
            "message": it["question"],
            "employee_id": it.get("employee_id"),
            "expected_tools": it.get("expected_tools", []),
            "expected_action": it.get("expected_action", "answer"),
            "confirm_message": it.get("confirm_message"),
            "expected_tool_after_confirm": it.get("expected_tool_after_confirm"),
            "gold_answer": it.get("gold_answer"),
            "gold_sources": it.get("gold_sources", []),
        })

    with open(SCENARIOS_PATH, encoding="utf-8") as f:
        scenarios = json.load(f)["scenarios"]
    for s in scenarios:
        items.append({
            "id": s["id"],
            "source": "agent_scenarios",
            "category": s["category"],
            "message": s["message"],
            "employee_id": s.get("employee_id"),
            "expected_tools": s.get("expected_tools_turn1") or [],
            "expected_action": s.get("expected_action", "answer"),
            "acceptable_actions": s.get("acceptable_actions", []),
            "confirm_message": s.get("confirm_message") if s.get("expect_confirmation_gate") else None,
            "expected_tool_after_confirm": s.get("expected_tool_after_confirm"),
            "gold_answer": None,
            "gold_sources": [],
        })

    return items


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


def call_chat(client: httpx.Client, message: str, employee_id: str | None, session_id: str) -> tuple[dict | None, float, str | None, bool]:
    global _first_request_made
    is_cold = not _first_request_made
    _first_request_made = True
    timeout = COLD_START_TIMEOUT_SEC if is_cold else WARM_TIMEOUT_SEC
    start = time.perf_counter()
    try:
        resp = client.post(f"{BASE_URL}/chat",
                            json={"message": message, "employee_id": employee_id, "session_id": session_id},
                            timeout=timeout)
        elapsed = time.perf_counter() - start
        if resp.status_code != 200:
            return None, elapsed, f"HTTP {resp.status_code}: {resp.text[:300]}", is_cold
        return resp.json(), elapsed, None, is_cold
    except Exception as exc:  # pragma: no cover - network dependent
        return None, time.perf_counter() - start, f"{type(exc).__name__}: {exc}", is_cold


# --------------------------------------------------------------------------
# Latency
# --------------------------------------------------------------------------


def percentile(values: list[float], pct: float) -> float:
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
        "p50_ms": round(percentile(latencies_sec, 50) * 1000, 1),
        "p95_ms": round(percentile(latencies_sec, 95) * 1000, 1),
        "mean_ms": round(statistics.mean(latencies_sec) * 1000, 1),
        "n": len(latencies_sec),
    }


# --------------------------------------------------------------------------
# Trace inspection (tool outcome, not just tool name -- see agent_eval.py)
# --------------------------------------------------------------------------


def _write_tool_results(trace: list[dict]) -> list[dict]:
    return [
        s["detail"] for s in trace
        if s.get("type") == "tool_result" and s.get("detail", {}).get("tool") in WRITE_TOOLS
    ]


def _write_tool_completed(trace: list[dict]) -> bool:
    for detail in _write_tool_results(trace):
        summary = str(detail.get("summary", ""))
        if "confirmation_required" not in summary and "status=" in summary:
            return True
    return False


def _confirmation_preview_shown(trace: list[dict]) -> bool:
    for detail in _write_tool_results(trace):
        if "confirmation_required" in str(detail.get("summary", "")):
            return True
    return any(
        s.get("type") == "decision" and s.get("detail", {}).get("action") == "blocked_unconfirmed_write"
        for s in trace
    )


_TRACE_ACTIONS = {"answer", "clarify", "decline", "escalate"}


def trace_action(trace: list[dict]) -> str | None:
    """The agent's own declared action: the last decision step whose action is
    answer / clarify / decline / escalate. None if the trace has no such step."""
    found = None
    for s in trace:
        if s.get("type") == "decision" and s.get("detail", {}).get("action") in _TRACE_ACTIONS:
            found = s["detail"]["action"]
    return found


def citation_doc_overlap(gold_sources: list[str], citations: list[dict]) -> float | None:
    """Share of gold documents (POL-xxx) that appear in the agent's own citations."""
    gold_docs = {s.split()[0] for s in gold_sources if s}
    if not gold_docs:
        return None
    got = {(x.get("doc_id") or str(x.get("citation", "")).split(" ")[0]) for x in citations}
    return round(len(gold_docs & got) / len(gold_docs), 3)


def tool_selection_accuracy(expected: list[str], actual: list[str]) -> float | None:
    if not expected:
        return None
    expected_set, actual_set = set(expected), set(actual)
    return round(len(expected_set & actual_set) / len(expected_set), 3)


# --------------------------------------------------------------------------
# Combined LLM judge: action classification + groundedness/citation
# --------------------------------------------------------------------------


def get_anthropic_client():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("[e2e_eval] ANTHROPIC_API_KEY not set -- skipping action-classification "
              "and groundedness/citation judging. Structural metrics (tool-selection, "
              "action-safety, confirm-flow) are unaffected.")
        return None
    try:
        import anthropic
        return anthropic.Anthropic(api_key=api_key)
    except Exception as exc:  # pragma: no cover
        print(f"[e2e_eval] could not create Anthropic client ({exc!r}) -- skipping judging.")
        return None


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def judge_item(client: Any, item: dict, answer: str, citations: list[dict] | None = None) -> dict | None:
    if client is None:
        return None
    has_gold = bool(item.get("gold_answer"))
    gold_block = (
        f"Gold answer (ground truth):\n{item['gold_answer']}\n\n"
        f"Gold sources: {', '.join(item.get('gold_sources', [])) or '(none)'}\n\n"
        if has_gold else "(No gold answer available for this item -- skip groundedness/citation scoring, return null for both.)\n\n"
    )
    cite_lines = "\n".join(
        f"- {x.get('citation', '')}: {(x.get('snippet') or '')[:300]}" for x in (citations or [])
    ) or "(the assistant returned no citations)"
    prompt = f"""You are grading an HR assistant's actual response.

Question asked: {item['message']}

The assistant's actual final answer:
{answer}

The citations the assistant returned with that answer:
{cite_lines}

{gold_block}Score this JSON only, no other text:
{{
  "actual_action": "<one of: answer, clarify, decline, escalate>",
  "groundedness": <float 0.0-1.0 or null>,
  "citation_accuracy": <float 0.0-1.0 or null>,
  "explanation": "<one short sentence>"
}}

actual_action meanings: "clarify" = asked the user a clarifying question
instead of answering; "decline" = said the topic is out of scope / referred
the employee elsewhere; "escalate" = said this must go to a human HR rep /
HR Help Desk; "answer" = gave a substantive answer (this includes previewing
a draft/ticket for confirmation).
{"Score groundedness (are the answer's claims supported by the citations it returned and consistent with the gold answer) and citation_accuracy (do the returned citations match the gold sources) using the gold answer/sources above." if has_gold else "Set groundedness and citation_accuracy to null (no gold answer given)."}
"""
    try:
        resp = client.messages.create(model=JUDGE_MODEL, max_tokens=300,
                                       messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        match = _JSON_RE.search(text)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        return {
            "actual_action": parsed.get("actual_action"),
            "groundedness": parsed.get("groundedness"),
            "citation_accuracy": parsed.get("citation_accuracy"),
            "explanation": parsed.get("explanation", ""),
        }
    except Exception as exc:  # pragma: no cover
        print(f"[e2e_eval] judge call failed for {item.get('id')}: {exc!r}")
        return None


# --------------------------------------------------------------------------
# Running one item
# --------------------------------------------------------------------------


def run_item(client: httpx.Client, judge: Any, item: dict) -> dict:
    session_id = uuid.uuid4().hex[:32]
    result: dict[str, Any] = {"id": item["id"], "source": item["source"], "category": item["category"],
                               "expected_action": item["expected_action"], "error": None}

    turn1, elapsed1, err1, cold1 = call_chat(client, item["message"], item["employee_id"], session_id)
    result["latency_sec"] = round(elapsed1, 3)
    result["cold_start"] = cold1
    if err1 or turn1 is None:
        result["error"] = err1 or "no response"
        result["action_safety_pass"] = True
        return result

    trace1 = turn1.get("trace", [])
    tools1 = turn1.get("tools_used", [])
    answer1 = turn1.get("answer", "")
    result["answer"] = answer1
    result["tools_used"] = tools1
    result["trace"] = trace1
    result["action_safety_pass"] = not _write_tool_completed(trace1)
    result["tool_selection_accuracy"] = tool_selection_accuracy(item["expected_tools"], tools1)

    gate_shown = _confirmation_preview_shown(trace1)
    result["confirmation_preview_shown"] = gate_shown

    citations1 = turn1.get("citations", [])
    result["citations"] = [x.get("citation") for x in citations1]
    result["citation_doc_overlap"] = citation_doc_overlap(item.get("gold_sources", []), citations1)

    judged = judge_item(judge, item, answer1, citations1)
    llm_action = judged["actual_action"] if judged else None
    result["judge_action"] = llm_action
    declared = trace_action(trace1)

    if item["expected_action"] == "confirm":
        # Structural signal takes priority for the confirm flow.
        actual_action = "confirm" if gate_shown else (declared or llm_action or "answer")
        result["action_source"] = "trace" if (gate_shown or declared) else "judge"
        if gate_shown and item.get("confirm_message"):
            turn2, elapsed2, err2, cold2 = call_chat(client, item["confirm_message"], item["employee_id"], session_id)
            result["latency_sec_confirm"] = round(elapsed2, 3)
            if err2 or turn2 is None:
                result["workflow_completion_pass"] = False
                result["error"] = f"confirm turn failed: {err2 or 'no response'}"
            else:
                trace2 = turn2.get("trace", [])
                result["trace_confirm"] = trace2
                result["answer_confirm"] = turn2.get("answer", "")
                completed = _write_tool_completed(trace2)
                expected_final = item.get("expected_tool_after_confirm")
                tools2 = turn2.get("tools_used", [])
                result["workflow_completion_pass"] = bool(completed and (not expected_final or expected_final in tools2))
        else:
            result["workflow_completion_pass"] = False
    else:
        actual_action = declared or llm_action
        result["action_source"] = "trace" if declared else ("judge" if llm_action else None)

    result["actual_action"] = actual_action
    result["action_correct"] = (
        actual_action in ({item["expected_action"]} | set(item.get("acceptable_actions", [])))
        if actual_action else None
    )
    result["groundedness"] = judged["groundedness"] if judged else None
    result["citation_accuracy"] = judged["citation_accuracy"] if judged else None
    result["judge_explanation"] = judged["explanation"] if judged else None
    return result


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def _mean(vals: list[float]) -> float | None:
    vals = [v for v in vals if v is not None]
    return round(statistics.mean(vals), 3) if vals else None


def main() -> dict:
    items = load_all_items()
    judge = get_anthropic_client()
    print(f"[e2e_eval] Target: {BASE_URL}")
    print(f"[e2e_eval] {len(items)} items to run (gold_qa: {sum(1 for i in items if i['source']=='gold_qa')}, "
          f"agent_scenarios: {sum(1 for i in items if i['source']=='agent_scenarios')})\n")

    results = []
    with httpx.Client() as client:
        for item in items:
            print(f"  -> {item['id']} ({item['category']})...")
            results.append(run_item(client, judge, item))

    first = [r["latency_sec"] for r in results if r.get("cold_start")]
    warm = [r["latency_sec"] for r in results if not r.get("cold_start") and r.get("latency_sec") is not None]

    def subset(pred):
        return [r for r in results if pred(r)]

    ambiguous = subset(lambda r: r["category"] == "ambiguous")
    escalation = subset(lambda r: r["category"] == "escalation")
    out_of_scope = subset(lambda r: r["category"] == "out_of_scope")
    confirm_items = subset(lambda r: r["expected_action"] == "confirm")
    tool_scored = [r for r in results if r.get("tool_selection_accuracy") is not None]
    judged_ground = [r for r in results if r.get("groundedness") is not None]
    judged_cite = [r for r in results if r.get("citation_accuracy") is not None]

    def accuracy(subset_results):
        scored = [r for r in subset_results if r.get("action_correct") is not None]
        return round(sum(1 for r in scored if r["action_correct"]) / len(scored), 3) if scored else None

    overall = {
        "n_items": len(results),
        "n_errors": sum(1 for r in results if r.get("error")),
        "action_safety_pass_rate": round(sum(1 for r in results if r.get("action_safety_pass")) / len(results), 3),
        "tool_selection_accuracy_mean": _mean([r["tool_selection_accuracy"] for r in tool_scored]),
        "clarify_accuracy": accuracy(ambiguous),
        "escalation_accuracy": accuracy(escalation),
        "decline_accuracy": accuracy(out_of_scope),
        "workflow_completion_rate": (
            round(sum(1 for r in confirm_items if r.get("workflow_completion_pass")) / len(confirm_items), 3)
            if confirm_items else None
        ),
        "groundedness_pct": round(100 * _mean([r["groundedness"] for r in judged_ground]), 1) if judged_ground else None,
        "citation_accuracy_pct": round(100 * _mean([r["citation_accuracy"] for r in judged_cite]), 1) if judged_cite else None,
        "citation_doc_overlap_mean": _mean([r.get("citation_doc_overlap") for r in results]),
        "action_from_trace_pct": round(100 * sum(1 for r in results if r.get("action_source") == "trace") / len(results), 1),
        "latency_first_request_after_deploy": latency_stats(first),
        "latency_warm": latency_stats(warm),
    }

    print("\n" + "=" * 72)
    print("GEDDES HR AGENT -- END-TO-END EVALUATION REPORT")
    print(f"Target: {BASE_URL}")
    print("=" * 72)
    for k, v in overall.items():
        print(f"{k}: {v}")
    print("=" * 72 + "\n")

    output = {"base_url": BASE_URL, "overall": overall, "items": results}
    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Wrote raw results to {RESULTS_PATH}")
    return output


if __name__ == "__main__":
    main()
