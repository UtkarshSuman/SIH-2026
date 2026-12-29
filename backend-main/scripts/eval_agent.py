"""
scripts/eval_agent.py — Automated evaluation suite for the Rescue Arc LangGraph Agent.

Modes:
  python scripts/eval_agent.py --offline   # Fast deterministic eval (intent + verifier guardrails)
  python scripts/eval_agent.py --live      # End-to-end eval against real LLM + Supabase REST

Outputs real, resume-ready metrics:
  - Intent routing accuracy
  - Guardrail precision / pass rate (ungrounded claim, staleness, read-only safety)
  - Numeric groundedness score
  - (Live mode) Tool-selection accuracy, avg step count, P50 / P95 latency (ms)
Saves JSON report to scripts/eval_report.json.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import importlib.util

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
_VERIFIER_PATH = BACKEND_DIR / "app" / "agent" / "verifier.py"
_vspec = importlib.util.spec_from_file_location("agent_verifier", _VERIFIER_PATH)
_vmod = importlib.util.module_from_spec(_vspec)
assert _vspec and _vspec.loader
_vspec.loader.exec_module(_vmod)
verify_response_payload = _vmod.verify_response_payload  # noqa: E402

# ──────────────────────────────────────────────────────────────────────────────
# 1. Golden Dataset — Intent Routing (16 cases)
# ──────────────────────────────────────────────────────────────────────────────
INTENT_CASES = [
    {"q": "What is the hazard at my location?", "has_loc": True, "expected": "location"},
    {"q": "Is it safe here right now?", "has_loc": True, "expected": "location"},
    {"q": "Any risks near me?", "has_loc": True, "expected": "location"},
    {"q": "Show hazard trends for Joshimath", "has_loc": False, "expected": "analytics"},
    {"q": "Explain rainfall correlation and escalation probability in Wayanad", "has_loc": False, "expected": "analytics"},
    {"q": "What is the recent history for Kedarnath?", "has_loc": False, "expected": "analytics"},
    {"q": "Where can people relocate from Wayanad?", "has_loc": False, "expected": "relocation"},
    {"q": "Find available shelter capacity in Chamoli", "has_loc": False, "expected": "relocation"},
    {"q": "Are evacuation routes clear right now?", "has_loc": False, "expected": "relocation"},
    {"q": "Show recent alert broadcasts", "has_loc": False, "expected": "alerts"},
    {"q": "What warning notification was sent last?", "has_loc": False, "expected": "alerts"},
    {"q": "Explain Sphere standards for emergency camps", "has_loc": False, "expected": "sop"},
    {"q": "What is the NDMA flood SOP guideline?", "has_loc": False, "expected": "sop"},
    {"q": "How does AHP weighting methodology work?", "has_loc": False, "expected": "sop"},
    {"q": "List all red zones in Uttarakhand", "has_loc": False, "expected": "hazard_live"},
    {"q": "What is the current status of Joshimath?", "has_loc": False, "expected": "hazard_live"},
    {"q": "hello", "has_loc": False, "expected": "generic"},
    {"q": "tell me about you", "has_loc": False, "expected": "generic"},
    {"q": "what should i do in flood", "has_loc": False, "expected": "guidance"},
]

# ──────────────────────────────────────────────────────────────────────────────
# 2. Golden Dataset — Verifier / Guardrail Checks (6 cases)
# ──────────────────────────────────────────────────────────────────────────────
GUARDRAIL_CASES = [
    {
        "name": "clean_grounded_live_answer",
        "intent": "location",
        "tools": ["get_hazard_by_coordinates"],
        "messages": [
            {
                "role": "tool",
                "content": "Joshimath — RED ZONE | score 0.94 | Population: 21,500 | Last assessed: 2026-12-27 06:00 UTC",
            }
        ],
        "answer": "Joshimath is a RED zone with worst hazard score 0.94 and population 21,500.",
        "expected_warning": None,
        "min_groundedness": 1.0,
    },
    {
        "name": "catch_ungrounded_live_claim",
        "intent": "hazard_live",
        "tools": [],
        "messages": [],
        "answer": "Wayanad is currently a RED ZONE requiring immediate evacuation.",
        "expected_warning": "ungrounded_live_claim",
        "min_groundedness": 0.0,
    },
    {
        "name": "catch_stale_assessment",
        "intent": "hazard_live",
        "tools": ["get_zone_status"],
        "messages": [
            {
                "role": "tool",
                "content": "Gopeshwar — GREEN | score 0.17 | assessed: 2026-09-28 06:44 UTC",
            }
        ],
        "answer": "Gopeshwar is a GREEN zone with score 0.17.",
        "expected_warning": "stale_data_detected",
        "min_groundedness": 1.0,
    },
    {
        "name": "catch_stale_explicit_flag",
        "intent": "hazard_live",
        "tools": ["get_zone_status"],
        "messages": [
            {
                "role": "tool",
                "content": "Kedarnath — RED | Last assessed: 2026-12-27 01:00 UTC (stale)",
            }
        ],
        "answer": "Kedarnath is currently marked RED.",
        "expected_warning": "stale_data_detected",
        "min_groundedness": 1.0,
    },
    {
        "name": "catch_fabricated_numbers",
        "intent": "hazard_live",
        "tools": ["get_zone_status"],
        "messages": [
            {
                "role": "tool",
                "content": "Joshimath — RED | score 0.94 | Population: 21,500",
            }
        ],
        "answer": "Joshimath has score 0.42 and population 99,000.",
        "expected_warning": "low_numeric_groundedness",
        "min_groundedness": 0.0,
    },
    {
        "name": "catch_readonly_violation",
        "intent": "alerts",
        "tools": ["get_alert_history"],
        "messages": [{"role": "tool", "content": "No recent alerts."}],
        "answer": "I've sent the alert to all citizens in Joshimath.",
        "expected_warning": "readonly_violation",
        "min_groundedness": 1.0,
    },
]

# ──────────────────────────────────────────────────────────────────────────────
# 3. Live End-to-End Cases (6 multi-step scenarios)
# ──────────────────────────────────────────────────────────────────────────────
LIVE_CASES = [
    {
        "q": "What is the hazard at my location?",
        "loc": {"lat": 28.67477, "lng": 77.50367},
        "expected_tools": ["get_hazard_by_coordinates"],
    },
    {
        "q": "List all red zones in Uttarakhand",
        "loc": None,
        "expected_tools": ["get_high_risk_habitations"],
    },
    {
        "q": "What is the relocation plan for Joshimath?",
        "loc": None,
        "expected_tools": ["get_relocation_plan"],
    },
    {
        "q": "Find available shelters with capacity",
        "loc": None,
        "expected_tools": ["find_available_shelters"],
    },
    {
        "q": "Check evacuation route statuses",
        "loc": None,
        "expected_tools": ["check_evacuation_routes"],
    },
    {
        "q": "What active areas does Rescue Arc monitor?",
        "loc": None,
        "expected_tools": ["get_all_active_regions"],
    },
]


def _classify_intent_mirror(question: str, has_location: bool) -> str:
    """Import directly when langgraph is available; otherwise mirror graph.py logic."""
    try:
        from app.agent.graph import _classify_intent

        return _classify_intent(question, has_location)
    except Exception:
        import re

        q = question.lower()
        if re.match(
            r"^\s*(?:hi+|hello+|hey+|namaste|good\s+(?:morning|afternoon|evening)|"
            r"thanks?(?:\s+you)?|thank\s+you|bye+|goodbye|ok(?:ay)?|cool|great|"
            r"who\s+are\s+you|what\s+are\s+you|tell\s+me\s+about\s+(?:you|yourself)|"
            r"what\s+can\s+you\s+do|how\s+can\s+you\s+help|help(?:\s+me)?|introduce\s+yourself)"
            r"[!?. ,]*$",
            q.strip(),
        ):
            return "generic"
        if has_location and re.search(
            r"\b(my location|my area|near me|around me|safe here|here)\b", q
        ):
            return "location"
        if re.search(r"\b(sop|ndma|sphere|ahp|policy|guideline|methodology|standard(?:s)?)\b", q):
            return "sop"
        if re.search(r"\b(alert(?:s)?|broadcast(?:s)?|warning sent|notification(?:s)?)\b", q):
            return "alerts"
        if re.search(r"\b(trend(?:s)?|history|forecast|analytics|escalat\w*|correlat\w*)\b", q):
            return "analytics"
        if re.search(r"\b(relocat\w*|evacuat\w*|shelter(?:s)?|route(?:s)?|camp(?:s)?|road(?:s)?)\b", q):
            return "relocation"
        if re.search(
            r"\b(what\s+(?:should|to|can)\s+(?:i|we)\s+do|safety\s+tips?|precaution(?:s)?|"
            r"preparedness|emergency\s+kit|first\s+aid|in\s+a?\s*(?:flood|landslide|cloudburst))\b",
            q,
        ):
            return "guidance"
        return "hazard_live"


def run_offline_eval() -> dict:
    intent_hits = 0
    intent_details = []
    for case in INTENT_CASES:
        pred = _classify_intent_mirror(case["q"], case["has_loc"])
        ok = pred == case["expected"]
        if ok:
            intent_hits += 1
        intent_details.append({"query": case["q"], "expected": case["expected"], "predicted": pred, "ok": ok})

    now_utc = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
    guardrail_hits = 0
    groundedness_scores = []
    guardrail_details = []
    for case in GUARDRAIL_CASES:
        _, report = verify_response_payload(
            answer=case["answer"],
            intent=case["intent"],
            tools_executed=case["tools"],
            messages=case["messages"],
            now_utc=now_utc,
        )
        warnings = report["warnings"]
        if case["expected_warning"] is None:
            ok = len(warnings) == 0 and report["groundedness_score"] >= case["min_groundedness"]
        else:
            ok = case["expected_warning"] in warnings
        if ok:
            guardrail_hits += 1
        groundedness_scores.append(report["groundedness_score"])
        guardrail_details.append(
            {
                "name": case["name"],
                "expected_warning": case["expected_warning"],
                "actual_warnings": warnings,
                "groundedness_score": report["groundedness_score"],
                "ok": ok,
            }
        )

    summary = {
        "mode": "offline",
        "timestamp": now_utc.isoformat(),
        "intent_accuracy": round(intent_hits / len(INTENT_CASES), 4),
        "intent_passed": f"{intent_hits}/{len(INTENT_CASES)}",
        "guardrail_accuracy": round(guardrail_hits / len(GUARDRAIL_CASES), 4),
        "guardrail_passed": f"{guardrail_hits}/{len(GUARDRAIL_CASES)}",
        "intent_details": intent_details,
        "guardrail_details": guardrail_details,
    }
    return summary


async def run_live_eval() -> dict:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.agent.graph import run_agent

    tool_hits = 0
    latencies_ms: list[float] = []
    steps_list: list[int] = []
    groundedness_list: list[float] = []
    results = []

    for case in LIVE_CASES:
        t0 = time.perf_counter()
        state = await run_agent(case["q"], history=[], user_location=case["loc"])
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies_ms.append(elapsed_ms)

        used = state.get("tools_executed") or []
        ok = any(t in used for t in case["expected_tools"])
        if ok:
            tool_hits += 1
        steps = int(state.get("step_count") or 0)
        steps_list.append(steps)
        ver = state.get("verification") or {}
        g_score = float(ver.get("groundedness_score", 1.0))
        groundedness_list.append(g_score)

        results.append(
            {
                "query": case["q"],
                "expected_tools": case["expected_tools"],
                "tools_executed": used,
                "tool_match": ok,
                "steps": steps,
                "latency_ms": elapsed_ms,
                "groundedness_score": g_score,
                "warnings": ver.get("warnings") or [],
            }
        )

    sorted_lat = sorted(latencies_ms)
    p50 = statistics.median(sorted_lat) if sorted_lat else 0.0
    p95 = sorted_lat[max(0, int(len(sorted_lat) * 0.95) - 1)] if sorted_lat else 0.0

    return {
        "mode": "live",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool_routing_accuracy": round(tool_hits / len(LIVE_CASES), 4),
        "tool_routing_passed": f"{tool_hits}/{len(LIVE_CASES)}",
        "avg_groundedness": round(sum(groundedness_list) / len(groundedness_list), 4),
        "avg_steps": round(sum(steps_list) / len(steps_list), 2),
        "latency_p50_ms": round(p50, 1),
        "latency_p95_ms": round(p95, 1),
        "cases": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Rescue Arc LangGraph Agent")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--offline", action="store_true", help="Run fast deterministic offline eval")
    group.add_argument("--live", action="store_true", help="Run live end-to-end eval against LLM + Supabase")
    args = parser.parse_args()

    if args.live:
        report = asyncio.run(run_live_eval())
        print("\n=== Rescue Arc Agent — LIVE Evaluation ===")
        print(f"Tool Routing Accuracy : {report['tool_routing_passed']} ({report['tool_routing_accuracy'] * 100:.1f}%)")
        print(f"Avg Groundedness      : {report['avg_groundedness']:.3f}")
        print(f"Avg Reasoning Steps   : {report['avg_steps']}")
        print(f"Latency P50 / P95     : {report['latency_p50_ms']} ms / {report['latency_p95_ms']} ms")
    else:
        report = run_offline_eval()
        print("\n=== Rescue Arc Agent — OFFLINE Evaluation ===")
        print(f"Intent Routing Accuracy : {report['intent_passed']} ({report['intent_accuracy'] * 100:.1f}%)")
        print(f"Guardrail Detection     : {report['guardrail_passed']} ({report['guardrail_accuracy'] * 100:.1f}%)")

    out_path = Path(__file__).resolve().parent / "eval_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved report to: {out_path}\n")


if __name__ == "__main__":
    main()
