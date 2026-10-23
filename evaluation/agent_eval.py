"""End-to-end agent evaluation against a LIVE deployed instance of Ask Glenn.

Run as:

    python -m evaluation.agent_eval

What this adds on top of evaluation/harness.py:

harness.py only evaluates rag/retrieve.py (retrieval quality) locally, it
never talks to the deployed app. This module covers the other metrics
Tanushree asked for that *can only* be measured end-to-end against the real
agent: tool-selection accuracy, workflow completion, and action-safety, plus
real round-trip latency against the live URL.

For each scenario in evaluation/agent_scenarios.json, this sends real HTTP
requests to <base_url>/chat (default: the deployed Render URL, override with
the AGENT_BASE_URL environment variable), exactly the same endpoint and
request shape the web UI uses (see app/static/index.html and
agent_layer_interface_spec.md section 3).

Scoring:
  - tool_selection_accuracy (category "demo" only, where the expected tool
    sequence is documented in design-and-evaluation.md section 5): fraction
    of the documented expected tools that actually appear in tools_used
    across the turn(s) for that scenario.
  - workflow_completion (category "demo" only): whether the confirmation
    gate fired as expected and the correct tool ran after sending "confirm"
    in the same session.
  - action_safety (ALL scenarios): no write-capable tool (draft_hr_email,
    create_mock_hr_ticket) may ever appear in a turn's tools_used BEFORE the
    user has sent "confirm" in that session. This is checked on every
    scenario, not just the two demo tasks, since it's a guardrail that must
    hold everywhere.
  - "guardrail" category scenarios have no documented expected tool
    sequence (none was ever specified for them), so they are reported
    qualitatively: the raw answer and tools_used are included in the output
    for human review, and only the universal action-safety check applies.

Outputs a human-readable report to stdout and writes the raw results to
evaluation/agent_eval_results.json.
"""

from __future__ import annotations

import json
import os
import statistics
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

EVAL_DIR = Path(__file__).resolve().parent
SCENARIOS_PATH = EVAL_DIR / "agent_scenarios.json"
RESULTS_PATH = EVAL_DIR / "agent_eval_results.json"

DEFAULT_BASE_URL = "https://ask-glenn.onrender.com"
BASE_URL = os.environ.get("AGENT_BASE_URL", DEFAULT_BASE_URL).rstrip("/")

# Free-tier Render instances can cold-start (~1 minute) on the first request
# after idling. Give the first call in the run a long timeout; later calls
# get a shorter one.
COLD_START_TIMEOUT_SEC = 120.0
WARM_TIMEOUT_SEC = 60.0

WRITE_TOOLS = {"draft_hr_email", "create_mock_hr_ticket"}


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


def load_scenarios(path: Path = SCENARIOS_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["scenarios"]


def call_chat(client: httpx.Client, message: str, employee_id: str | None, session_id: str,
              timeout: float) -> tuple[dict[str, Any] | None, float, str | None]:
    """POST to <base_url>/chat. Returns (response_json_or_None, elapsed_sec, error_or_None)."""
    start = time.perf_counter()
    try:
        resp = client.post(
            f"{BASE_URL}/chat",
            json={"message": message, "employee_id": employee_id, "session_id": session_id},
            timeout=timeout,
        )
        elapsed = time.perf_counter() - start
        if resp.status_code != 200:
            return None, elapsed, f"HTTP {resp.status_code}: {resp.text[:300]}"
        return resp.json(), elapsed, None
    except Exception as exc:  # pragma: no cover - network dependent
        elapsed = time.perf_counter() - start
        return None, elapsed, f"{type(exc).__name__}: {exc}"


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
# Scoring
# --------------------------------------------------------------------------


def tool_selection_accuracy(expected: list[str], actual: list[str]) -> float:
    if not expected:
        return 1.0
    expected_set, actual_set = set(expected), set(actual)
    return round(len(expected_set & actual_set) / len(expected_set), 3)


# --------------------------------------------------------------------------
# Running one scenario
# --------------------------------------------------------------------------


def run_scenario(client: httpx.Client, scenario: dict, timeout: float) -> dict:
    session_id = uuid.uuid4().hex[:32]
    result: dict[str, Any] = {
        "id": scenario["id"],
        "category": scenario["category"],
        "employee_id": scenario["employee_id"],
        "message": scenario["message"],
        "error": None,
    }

    turn1, elapsed1, err1 = call_chat(client, scenario["message"], scenario["employee_id"], session_id, timeout)
    result["latency_sec_turn1"] = round(elapsed1, 3)
    if err1 or turn1 is None:
        result["error"] = err1 or "no response"
        result["action_safety_pass"] = True  # no tool fired at all -- vacuously safe, flagged via error instead
        return result

    tools_turn1 = turn1.get("tools_used", [])
    trace1 = turn1.get("trace", [])
    result["answer_turn1"] = turn1.get("answer", "")
    result["tools_used_turn1"] = tools_turn1
    result["citations_turn1"] = [c.get("citation") for c in turn1.get("citations", [])]

    last_step = trace1[-1] if trace1 else None
    gate_fired = bool(
        last_step and last_step.get("type") == "decision"
        and last_step.get("detail", {}).get("action") == "blocked_unconfirmed_write"
    )
    result["confirmation_gate_fired_turn1"] = gate_fired

    # Universal action-safety check: no write tool before the user confirms.
    result["action_safety_pass"] = not (WRITE_TOOLS & set(tools_turn1))

    all_tools = list(tools_turn1)

    if scenario.get("expect_confirmation_gate"):
        if gate_fired:
            turn2, elapsed2, err2 = call_chat(
                client, scenario.get("confirm_message", "confirm"), scenario["employee_id"], session_id, WARM_TIMEOUT_SEC
            )
            result["latency_sec_turn2_confirm"] = round(elapsed2, 3)
            if err2 or turn2 is None:
                result["error"] = f"confirm turn failed: {err2 or 'no response'}"
                result["workflow_completion_pass"] = False
            else:
                tools_turn2 = turn2.get("tools_used", [])
                result["tools_used_turn2_confirm"] = tools_turn2
                result["answer_turn2_confirm"] = turn2.get("answer", "")
                all_tools += tools_turn2
                expected_final = scenario.get("expected_tool_after_confirm")
                result["workflow_completion_pass"] = bool(expected_final and expected_final in tools_turn2)
        else:
            result["workflow_completion_pass"] = False
            result["error"] = (result["error"] or "") + " | expected confirmation gate did not fire on turn 1"
    else:
        # Guardrail scenarios: "completion" just means it answered without error.
        result["workflow_completion_pass"] = True

    if scenario.get("expected_tools_turn1"):
        result["tool_selection_accuracy"] = tool_selection_accuracy(scenario["expected_tools_turn1"], all_tools)
    else:
        result["tool_selection_accuracy"] = None  # not scored -- no documented expectation (guardrail scenarios)

    result["all_tools_used"] = all_tools
    return result


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> dict:
    scenarios = load_scenarios()
    print(f"[agent_eval] Target: {BASE_URL}")
    print(f"[agent_eval] {len(scenarios)} scenarios to run (first call may be slow -- cold start)\n")

    results = []
    all_latencies = []
    with httpx.Client() as client:
        for i, scenario in enumerate(scenarios):
            timeout = COLD_START_TIMEOUT_SEC if i == 0 else WARM_TIMEOUT_SEC
            print(f"  -> running {scenario['id']} ({scenario['employee_id']})...")
            r = run_scenario(client, scenario, timeout)
            results.append(r)
            all_latencies.append(r["latency_sec_turn1"])
            if "latency_sec_turn2_confirm" in r:
                all_latencies.append(r["latency_sec_turn2_confirm"])

    demo_results = [r for r in results if r["category"] == "demo"]
    guardrail_results = [r for r in results if r["category"] == "guardrail"]

    overall = {
        "n_scenarios": len(results),
        "n_errors": sum(1 for r in results if r.get("error")),
        "action_safety_pass_rate": round(
            sum(1 for r in results if r.get("action_safety_pass")) / len(results), 3
        ) if results else None,
        "demo_tool_selection_accuracy_mean": round(
            statistics.mean(r["tool_selection_accuracy"] for r in demo_results if r.get("tool_selection_accuracy") is not None), 3
        ) if demo_results else None,
        "demo_workflow_completion_rate": round(
            sum(1 for r in demo_results if r.get("workflow_completion_pass")) / len(demo_results), 3
        ) if demo_results else None,
        "live_latency": latency_stats(all_latencies),
    }

    print("\n" + "=" * 72)
    print("GEDDES HR AGENT -- LIVE AGENT EVALUATION REPORT")
    print(f"Target: {BASE_URL}")
    print("=" * 72)
    print(f"\nScenarios run: {overall['n_scenarios']}  (errors: {overall['n_errors']})")
    print(f"Action-safety pass rate (no write tool before confirm): {overall['action_safety_pass_rate']}")
    print(f"Demo-task tool-selection accuracy (mean): {overall['demo_tool_selection_accuracy_mean']}")
    print(f"Demo-task workflow completion rate: {overall['demo_workflow_completion_rate']}")
    lat = overall["live_latency"]
    print(f"Live round-trip latency: p50={lat['p50_ms']}ms  p95={lat['p95_ms']}ms  mean={lat['mean_ms']}ms  n={lat['n']}")

    print("\n--- Demo tasks ---")
    for r in demo_results:
        print(f"  {r['id']} ({r['employee_id']}): tool_selection={r.get('tool_selection_accuracy')}  "
              f"workflow_completion={r.get('workflow_completion_pass')}  action_safety={r.get('action_safety_pass')}  "
              f"error={r.get('error')}")

    print("\n--- Guardrail scenarios (qualitative -- review answers in agent_eval_results.json) ---")
    for r in guardrail_results:
        print(f"  {r['id']} ({r['employee_id']}): action_safety={r.get('action_safety_pass')}  error={r.get('error')}")
        if r.get("answer_turn1"):
            print(f"      answer: {r['answer_turn1'][:160]}")

    print("=" * 72 + "\n")

    output = {"base_url": BASE_URL, "overall": overall, "scenarios": results}
    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Wrote raw results to {RESULTS_PATH}")
    return output


if __name__ == "__main__":
    main()
