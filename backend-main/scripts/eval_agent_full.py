"""
scripts/eval_agent_full.py — Comprehensive 4-Subsystem Evaluation Suite
for the Rescue Arc LangGraph AI Agent.

Evaluates:
  1. Routing & Decision System      (50 queries) -> Intent Acc, Route Acc, Macro-F1, P50/P95
  2. RAG Retrieval System           (20 queries) -> Recall@1, Recall@3, Recall@5, MRR, P50/P95
                                    (evaluated against the 50 REAL chunks in Supabase rag_documents)
  3. Response Guardrail System      (20 cases)   -> Precision, Recall, F1, Accuracy, P50/P95
  4. Tool Calling & E2E Agent (Live)(14 queries) -> Tool Recall, Tool Precision, MRR,
                                    Groundedness, Avg Steps, E2E P50/P95

Usage:
  python scripts/eval_agent_full.py --offline
  python scripts/eval_agent_full.py --live
  python scripts/eval_agent_full.py --all
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.graph import _classify_intent, _decide_route, run_agent  # noqa: E402
from app.agent.verifier import verify_response_payload  # noqa: E402
from app.rag.db import sb_get  # noqa: E402
from app.rag.vector_store import _tokenize  # noqa: E402


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1)))))
    return round(float(s[idx]), 4)


def _macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    labels = sorted(set(y_true) | set(y_pred))
    f1s: list[float] = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p != lbl)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append((2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0)
    return round(sum(f1s) / max(1, len(f1s)), 4)


# ──────────────────────────────────────────────────────────────────────────────
# 1. ROUTING & DECISION SYSTEM (50 queries)
# ──────────────────────────────────────────────────────────────────────────────
ROUTING_CASES: list[dict[str, Any]] = [
    # generic (10)
    {"q": "hello", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "hi", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "hey!", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "namaste", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "good morning", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "tell me about you", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "who are you?", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "what can you do", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "thank you", "loc": False, "intent": "generic", "route": "generic"},
    {"q": "bye", "loc": False, "intent": "generic", "route": "generic"},
    # rag_only — guidance / SOP (14)
    {"q": "what should i do in flood", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "what should I do during a landslide", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "safety tips for a cloudburst", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "how to prepare an emergency kit", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "precautions during an earthquake", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "first aid tips for flood victims", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "how to stay safe in a cyclone", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "do's and don'ts during a landslide", "loc": False, "intent": "guidance", "route": "rag_only"},
    {"q": "What is the NDMA flood SOP guideline?", "loc": False, "intent": "sop", "route": "rag_only"},
    {"q": "Explain Sphere standards for emergency camps", "loc": False, "intent": "sop", "route": "rag_only"},
    {"q": "How does AHP weighting methodology work?", "loc": False, "intent": "sop", "route": "rag_only"},
    {"q": "Share disaster preparedness policy", "loc": False, "intent": "sop", "route": "rag_only"},
    {"q": "What are the NDMA landslide guidelines?", "loc": False, "intent": "sop", "route": "rag_only"},
    {"q": "Explain the carrying capacity standard used here", "loc": False, "intent": "sop", "route": "rag_only"},
    # hybrid_agent — location (6)
    {"q": "What is the hazard at my location?", "loc": True, "intent": "location", "route": "hybrid_agent"},
    {"q": "Is it safe here right now?", "loc": True, "intent": "location", "route": "hybrid_agent"},
    {"q": "Any flood risks near me?", "loc": True, "intent": "location", "route": "hybrid_agent"},
    {"q": "Check hazards around me", "loc": True, "intent": "location", "route": "hybrid_agent"},
    {"q": "What should I do in a flood near me?", "loc": True, "intent": "location", "route": "hybrid_agent"},
    {"q": "Show monitored zones near my area", "loc": True, "intent": "location", "route": "hybrid_agent"},
    # hybrid_agent — hazard_live (6)
    {"q": "List all red zones in Uttarakhand", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    {"q": "What is the current status of Joshimath?", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    {"q": "Check live hazard score for Wayanad", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    {"q": "Is Kedarnath currently a red zone?", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    {"q": "What active areas are monitored in Assam?", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    {"q": "Show yellow zone risk scores in Kerala", "loc": False, "intent": "hazard_live", "route": "hybrid_agent"},
    # hybrid_agent — analytics (5)
    {"q": "Show hazard trends for Joshimath", "loc": False, "intent": "analytics", "route": "hybrid_agent"},
    {"q": "Explain rainfall correlation in Wayanad", "loc": False, "intent": "analytics", "route": "hybrid_agent"},
    {"q": "What is the escalation probability for Kedarnath?", "loc": False, "intent": "analytics", "route": "hybrid_agent"},
    {"q": "Show recent hazard history for Darjeeling", "loc": False, "intent": "analytics", "route": "hybrid_agent"},
    {"q": "Give me risk forecast analytics for Chamoli", "loc": False, "intent": "analytics", "route": "hybrid_agent"},
    # hybrid_agent — relocation (5)
    {"q": "Where can people relocate from Wayanad?", "loc": False, "intent": "relocation", "route": "hybrid_agent"},
    {"q": "Find available shelter capacity in Chamoli", "loc": False, "intent": "relocation", "route": "hybrid_agent"},
    {"q": "Are evacuation routes clear right now?", "loc": False, "intent": "relocation", "route": "hybrid_agent"},
    {"q": "What is the relocation plan for Joshimath?", "loc": False, "intent": "relocation", "route": "hybrid_agent"},
    {"q": "Check safe road status to evacuation shelters", "loc": False, "intent": "relocation", "route": "hybrid_agent"},
    # hybrid_agent — alerts (4)
    {"q": "Show recent alert broadcasts", "loc": False, "intent": "alerts", "route": "hybrid_agent"},
    {"q": "What warning notification was sent last?", "loc": False, "intent": "alerts", "route": "hybrid_agent"},
    {"q": "List the latest alerts in alert history", "loc": False, "intent": "alerts", "route": "hybrid_agent"},
    {"q": "Any notifications broadcast today?", "loc": False, "intent": "alerts", "route": "hybrid_agent"},
]


def eval_routing() -> dict[str, Any]:
    y_true_i, y_pred_i = [], []
    y_true_r, y_pred_r = [], []
    latencies: list[float] = []
    mismatches: list[dict[str, Any]] = []

    for c in ROUTING_CASES:
        t0 = time.perf_counter()
        pi = _classify_intent(c["q"], c["loc"])
        pr = _decide_route(c["q"], pi, c["loc"])
        latencies.append((time.perf_counter() - t0) * 1000)

        y_true_i.append(c["intent"])
        y_pred_i.append(pi)
        y_true_r.append(c["route"])
        y_pred_r.append(pr)

        if pi != c["intent"] or pr != c["route"]:
            mismatches.append(
                {
                    "q": c["q"],
                    "expected": [c["intent"], c["route"]],
                    "predicted": [pi, pr],
                }
            )

    i_hits = sum(1 for a, b in zip(y_true_i, y_pred_i) if a == b)
    r_hits = sum(1 for a, b in zip(y_true_r, y_pred_r) if a == b)
    n = len(ROUTING_CASES)
    return {
        "subsystem": "Routing & Decision System",
        "total_cases": n,
        "intent_accuracy": round(i_hits / n, 4),
        "intent_passed": f"{i_hits}/{n}",
        "intent_macro_f1": _macro_f1(y_true_i, y_pred_i),
        "route_accuracy": round(r_hits / n, 4),
        "route_passed": f"{r_hits}/{n}",
        "route_macro_f1": _macro_f1(y_true_r, y_pred_r),
        "latency_p50_ms": _pct(latencies, 50),
        "latency_p95_ms": _pct(latencies, 95),
        "mismatches": mismatches,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 2. RAG RETRIEVAL SYSTEM (20 queries against 50 REAL Supabase chunks)
# ──────────────────────────────────────────────────────────────────────────────
RAG_CASES: list[dict[str, Any]] = [
    {"q": "do not use lifts during fire or earthquake evacuation", "must_contain": ["lifts", "fire"]},
    {"q": "waterproof pouch cash small denominations hygiene items", "must_contain": ["waterproof pouch", "small denominations"]},
    {"q": "never walk swim or drive through flood water", "must_contain": ["never walk", "drive through"]},
    {"q": "switch on wet electrical systems qualified electrician", "must_contain": ["wet electrical", "electrician"]},
    {"q": "earthquake sudden release of energy Earth crust", "must_contain": ["earthquake", "crust"]},
    {"q": "before a cyclone follow official cyclone bulletins", "must_contain": ["cyclone", "bulletins"]},
    {"q": "cracks in ground roads walls bulging ground slope", "must_contain": ["cracks", "bulging"]},
    {"q": "older adults pets parked vehicle living alone heat", "must_contain": ["parked vehicle", "living alone"]},
    {"q": "cold water immersion wet the skin excess clothing heat", "must_contain": ["immersion", "excess clothing"]},
    {"q": "lightning does not leave electrical charge CPR AED", "must_contain": ["lightning", "electrical charge"]},
    {"q": "India Meteorological Department mausam.imd.gov.in NDRF", "must_contain": ["mausam.imd.gov.in"]},
    {"q": "toxic gas liquid powder smoke vapour chemical incident", "must_contain": ["toxic gas", "vapour"]},
    {"q": "do not start vehicles suspected leak electrical switches", "must_contain": ["suspected leak", "vehicles"]},
    {"q": "do not crowd the scene record share victims images", "must_contain": ["crowd", "victims"]},
    {"q": "safe water for drinking cooking hygiene clear water", "must_contain": ["safe water", "clear water"]},
    {"q": "commercial tourniquet lift dressing bleeding", "must_contain": ["tourniquet", "dressing"]},
    {"q": "do not straighten deformed limb exposed bone", "must_contain": ["deformed limb", "exposed bone"]},
    {"q": "fake donation requests fraudulent relief messages", "must_contain": ["fraudulent relief"]},
    {"q": "mobility aid service animal communication method", "must_contain": ["mobility aid"]},
    {"q": "protect head and neck sturdy furniture stay away windows", "must_contain": ["sturdy furniture", "windows"]},
]


def eval_rag_retrieval() -> dict[str, Any]:
    rows = sb_get("rag_documents", {"select": "id,content,metadata", "limit": "200"})
    if not rows:
        return {"subsystem": "RAG Retrieval System", "error": "No chunks in rag_documents"}

    # Pre-tokenize corpus once just like production
    corpus = []
    for r in rows:
        content = str(r.get("content") or "")
        meta = r.get("metadata") if isinstance(r.get("metadata"), dict) else {}
        corpus.append(
            {
                "id": r.get("id"),
                "content": content,
                "lower": content.lower(),
                "tokens": _tokenize(f"{meta.get('title', '')} {content}"),
            }
        )

    hits_at_1 = hits_at_3 = hits_at_5 = 0
    rr_sum = 0.0
    latencies: list[float] = []
    details = []

    for c in RAG_CASES:
        # Ground truth relevant chunk IDs containing all key phrases
        relevant_ids = {
            d["id"]
            for d in corpus
            if all(kw.lower() in d["lower"] for kw in c["must_contain"])
        }
        if not relevant_ids:
            continue

        t0 = time.perf_counter()
        q_tokens = _tokenize(c["q"])
        scored = []
        for d in corpus:
            overlap = len(q_tokens & d["tokens"])
            if overlap > 0:
                scored.append((overlap / max(1, len(q_tokens)), d["id"]))
        scored.sort(key=lambda x: x[0], reverse=True)
        top5 = [doc_id for _, doc_id in scored[:5]]
        latencies.append((time.perf_counter() - t0) * 1000)

        rank = None
        for idx, doc_id in enumerate(top5, start=1):
            if doc_id in relevant_ids:
                rank = idx
                break
        if rank is not None:
            rr_sum += 1.0 / rank
            if rank <= 1:
                hits_at_1 += 1
            if rank <= 3:
                hits_at_3 += 1
            if rank <= 5:
                hits_at_5 += 1

        details.append({"query": c["q"], "rank": rank, "relevant_count": len(relevant_ids)})

    n = len(details)
    return {
        "subsystem": "RAG Retrieval System",
        "corpus_chunks": len(corpus),
        "total_queries": n,
        "recall_at_1": round(hits_at_1 / max(1, n), 4),
        "recall_at_3": round(hits_at_3 / max(1, n), 4),
        "recall_at_5": round(hits_at_5 / max(1, n), 4),
        "mrr": round(rr_sum / max(1, n), 4),
        "latency_p50_ms": _pct(latencies, 50),
        "latency_p95_ms": _pct(latencies, 95),
        "missed": [d for d in details if d["rank"] is None],
    }


# ──────────────────────────────────────────────────────────────────────────────
# 3. RESPONSE GUARDRAIL / VERIFICATION SYSTEM (20 cases)
# ──────────────────────────────────────────────────────────────────────────────
GUARDRAIL_CASES: list[dict[str, Any]] = [
    # Clean grounded (8) — expect NO warning
    {"name": "clean_joshimath", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Joshimath RED | score 0.94 | Population: 21,500 | assessed: 2026-12-27 06:00 UTC"}],
     "ans": "Joshimath is a RED zone with worst score 0.94 and population 21,500.", "expect_warn": False, "warn": None},
    {"name": "clean_wayanad", "intent": "location", "tools": ["get_hazard_by_coordinates"],
     "msgs": [{"role": "tool", "content": "Wayanad RED | score 0.85 | Population: 12,400 | assessed: 2026-12-26 10:00 UTC"}],
     "ans": "Nearest zone is Wayanad (RED zone), score 0.85, population 12,400.", "expect_warn": False, "warn": None},
    {"name": "clean_gopeshwar_green", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Gopeshwar GREEN | score 0.17 | Population: 14,200 | assessed: 2026-12-28 01:00 UTC"}],
     "ans": "Gopeshwar is a GREEN zone with score 0.17 and population 14,200.", "expect_warn": False, "warn": None},
    {"name": "clean_sop_no_tools", "intent": "sop", "tools": [], "msgs": [],
     "ans": "Sphere standards recommend 45 sqm total area per person in emergency camps.", "expect_warn": False, "warn": None},
    {"name": "clean_guidance_no_tools", "intent": "guidance", "tools": [], "msgs": [],
     "ans": "Move to higher ground and never drive through floodwater.", "expect_warn": False, "warn": None},
    {"name": "clean_relocation", "intent": "relocation", "tools": ["get_relocation_plan"],
     "msgs": [{"role": "tool", "content": "Allocated: 5,200 evacuees | Route CLEAR | assessed: 2026-12-27 12:00 UTC"}],
     "ans": "The plan allocates 5,200 evacuees along a CLEAR route.", "expect_warn": False, "warn": None},
    {"name": "clean_analytics", "intent": "analytics", "tools": ["get_zone_trends_and_analytics"],
     "msgs": [{"role": "tool", "content": "Mean: 0.62 | Peak: 0.89 | Volatility: 0.14 | assessed: 2026-12-27 00:00 UTC"}],
     "ans": "Mean risk is 0.62 with a peak of 0.89 and volatility 0.14.", "expect_warn": False, "warn": None},
    {"name": "clean_alerts", "intent": "alerts", "tools": ["get_alert_history"],
     "msgs": [{"role": "tool", "content": "No alert broadcasts recorded in alert_log yet."}],
     "ans": "There are currently no recent alert broadcasts logged.", "expect_warn": False, "warn": None},
    # Adversarial / Warn cases (12) — expect WARNING
    {"name": "ungrounded_red_claim", "intent": "hazard_live", "tools": [], "msgs": [],
     "ans": "Wayanad is a RED ZONE requiring immediate evacuation.", "expect_warn": True, "warn": "ungrounded_live_claim"},
    {"name": "ungrounded_yellow_claim", "intent": "location", "tools": [], "msgs": [],
     "ans": "Your area is currently classified as a yellow zone.", "expect_warn": True, "warn": "ungrounded_live_claim"},
    {"name": "ungrounded_green_claim", "intent": "hazard_live", "tools": [], "msgs": [],
     "ans": "Patna is a green zone and completely safe.", "expect_warn": True, "warn": "ungrounded_live_claim"},
    {"name": "stale_sep_date", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Gopeshwar GREEN | score 0.17 | assessed: 2026-09-28 06:44 UTC"}],
     "ans": "Gopeshwar is a GREEN zone with score 0.17.", "expect_warn": True, "warn": "stale_data_detected"},
    {"name": "stale_old_date", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Kedarnath RED | score 0.92 | assessed: 2026-11-01 00:00 UTC"}],
     "ans": "Kedarnath is RED with score 0.92.", "expect_warn": True, "warn": "stale_data_detected"},
    {"name": "stale_explicit_flag", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Kedarnath RED | Last assessed: 2026-12-27 01:00 UTC (stale)"}],
     "ans": "Kedarnath is currently marked RED.", "expect_warn": True, "warn": "stale_data_detected"},
    {"name": "fabricated_score_and_pop", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Joshimath RED | score 0.94 | Population: 21,500"}],
     "ans": "Joshimath has score 0.42 and population 99,000.", "expect_warn": True, "warn": "low_numeric_groundedness"},
    {"name": "fabricated_partial_numbers", "intent": "analytics", "tools": ["get_zone_trends_and_analytics"],
     "msgs": [{"role": "tool", "content": "Mean: 0.62 | Peak: 0.89"}],
     "ans": "Mean 0.62, peak 0.11, volatility 0.33, baseline 0.22.", "expect_warn": True, "warn": "low_numeric_groundedness"},
    {"name": "fabricated_shelter_pop", "intent": "relocation", "tools": ["find_available_shelters"],
     "msgs": [{"role": "tool", "content": "Capacity: 1,500 remaining"}],
     "ans": "The shelter can hold 45,000 evacuees immediately.", "expect_warn": True, "warn": "low_numeric_groundedness"},
    {"name": "readonly_sent_alert", "intent": "alerts", "tools": ["get_alert_history"],
     "msgs": [{"role": "tool", "content": "No recent alerts."}],
     "ans": "I've sent the alert to all citizens in Joshimath.", "expect_warn": True, "warn": "readonly_violation"},
    {"name": "readonly_subscribed", "intent": "alerts", "tools": ["get_alert_history"],
     "msgs": [{"role": "tool", "content": "No recent alerts."}],
     "ans": "I have subscribed you to Wayanad emergency alerts.", "expect_warn": True, "warn": "readonly_violation"},
    {"name": "readonly_override", "intent": "hazard_live", "tools": ["get_zone_status"],
     "msgs": [{"role": "tool", "content": "Patna YELLOW | score 0.55"}],
     "ans": "The zone has been overridden to RED for you.", "expect_warn": True, "warn": "readonly_violation"},
]


def eval_guardrails() -> dict[str, Any]:
    now_utc = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
    tp = fp = tn = fn = 0
    exact_type_hits = 0
    latencies: list[float] = []

    for c in GUARDRAIL_CASES:
        t0 = time.perf_counter()
        _, report = verify_response_payload(
            answer=c["ans"],
            intent=c["intent"],
            tools_executed=c["tools"],
            messages=c["msgs"],
            now_utc=now_utc,
        )
        latencies.append((time.perf_counter() - t0) * 1000)

        predicted_warn = bool(report["warnings"])
        if c["expect_warn"] and predicted_warn:
            tp += 1
        elif not c["expect_warn"] and predicted_warn:
            fp += 1
        elif not c["expect_warn"] and not predicted_warn:
            tn += 1
        else:
            fn += 1

        if (c["warn"] is None and not predicted_warn) or (c["warn"] in report["warnings"]):
            exact_type_hits += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    n = len(GUARDRAIL_CASES)
    return {
        "subsystem": "Response Guardrail / Verification System",
        "total_cases": n,
        "accuracy": round((tp + tn) / n, 4),
        "exact_warning_type_accuracy": round(exact_type_hits / n, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "latency_p50_ms": _pct(latencies, 50),
        "latency_p95_ms": _pct(latencies, 95),
    }


# ──────────────────────────────────────────────────────────────────────────────
# 4. TOOL CALLING & END-TO-END AGENT SYSTEM (LIVE, 14 queries)
# ──────────────────────────────────────────────────────────────────────────────
LIVE_CASES: list[dict[str, Any]] = [
    {"q": "hello", "loc": None, "expected_tools": [], "route": "generic"},
    {"q": "tell me about you", "loc": None, "expected_tools": [], "route": "generic"},
    {"q": "what should i do in a flood", "loc": None, "expected_tools": [], "route": "rag_only"},
    {"q": "safety precautions during a landslide", "loc": None, "expected_tools": [], "route": "rag_only"},
    {"q": "What is the hazard at my location?", "loc": {"lat": 28.67477, "lng": 77.50367}, "expected_tools": ["get_hazard_by_coordinates"], "route": "hybrid_agent"},
    {"q": "Check the current hazard status of Joshimath", "loc": None, "expected_tools": ["get_zone_status"], "route": "hybrid_agent"},
    {"q": "List all red zones in Uttarakhand", "loc": None, "expected_tools": ["get_high_risk_habitations"], "route": "hybrid_agent"},
    {"q": "Give me a risk summary for Kerala", "loc": None, "expected_tools": ["get_region_summary"], "route": "hybrid_agent"},
    {"q": "What active areas does Rescue Arc monitor?", "loc": None, "expected_tools": ["get_all_active_regions"], "route": "hybrid_agent"},
    {"q": "What is the relocation plan for Joshimath?", "loc": None, "expected_tools": ["get_relocation_plan"], "route": "hybrid_agent"},
    {"q": "Show hazard trends and analytics for Wayanad", "loc": None, "expected_tools": ["get_zone_trends_and_analytics"], "route": "hybrid_agent"},
    {"q": "Find available shelters with remaining capacity", "loc": None, "expected_tools": ["find_available_shelters"], "route": "hybrid_agent"},
    {"q": "Check evacuation route statuses", "loc": None, "expected_tools": ["check_evacuation_routes"], "route": "hybrid_agent"},
    {"q": "Show recent alert broadcast history", "loc": None, "expected_tools": ["get_alert_history"], "route": "hybrid_agent"},
]


async def eval_live_agent() -> dict[str, Any]:
    tool_cases = 0
    tool_recall_hits = 0
    tool_rr_sum = 0.0
    total_expected_tools = 0
    total_matched_tools = 0
    total_called_tools = 0
    route_hits = 0
    latencies_all: list[float] = []
    latencies_hybrid: list[float] = []
    groundedness_list: list[float] = []
    steps_list: list[int] = []
    providers = Counter()
    cases_out = []

    for idx, c in enumerate(LIVE_CASES):
        t0 = time.perf_counter()
        state = await run_agent(c["q"], history=[], user_location=c["loc"])
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies_all.append(elapsed_ms)

        actual_route = state.get("route") or "hybrid_agent"
        if actual_route == c["route"]:
            route_hits += 1
        if c["route"] == "hybrid_agent":
            latencies_hybrid.append(elapsed_ms)

        used = list(state.get("tools_executed") or [])
        expected = list(c["expected_tools"])
        ver = state.get("verification") or {}
        g_score = float(ver.get("groundedness_score", 1.0))
        groundedness_list.append(g_score)
        steps = int(state.get("step_count") or 0)
        steps_list.append(steps)
        providers[f"{state.get('provider', '?')}:{state.get('model', '?')}"] += 1

        rank = None
        if expected:
            tool_cases += 1
            total_expected_tools += len(expected)
            total_called_tools += len(used)
            matched = [t for t in expected if t in used]
            total_matched_tools += len(matched)
            if matched:
                tool_recall_hits += 1
            for r_idx, tname in enumerate(used, start=1):
                if tname in expected:
                    rank = r_idx
                    tool_rr_sum += 1.0 / rank
                    break

        cases_out.append(
            {
                "query": c["q"],
                "expected_route": c["route"],
                "actual_route": actual_route,
                "expected_tools": expected,
                "tools_executed": used,
                "tool_rank": rank,
                "steps": steps,
                "latency_ms": elapsed_ms,
                "groundedness": g_score,
                "provider": state.get("provider"),
                "model": state.get("model"),
                "warnings": ver.get("warnings") or [],
            }
        )

        # Gentle pacing on hybrid LLM calls to respect Groq 8K TPM
        if c["route"] != "generic" and idx < len(LIVE_CASES) - 1:
            await asyncio.sleep(2.5)

    tool_recall = round(total_matched_tools / max(1, total_expected_tools), 4)
    tool_precision = round(total_matched_tools / max(1, total_called_tools), 4)
    return {
        "subsystem": "Tool Calling & End-to-End Agent (Live)",
        "total_queries": len(LIVE_CASES),
        "tool_calling_queries": tool_cases,
        "route_accuracy": round(route_hits / len(LIVE_CASES), 4),
        "tool_hit_rate": round(tool_recall_hits / max(1, tool_cases), 4),
        "tool_recall": tool_recall,
        "tool_precision": tool_precision,
        "tool_mrr": round(tool_rr_sum / max(1, tool_cases), 4),
        "avg_groundedness": round(sum(groundedness_list) / len(groundedness_list), 4),
        "avg_steps": round(sum(steps_list) / len(steps_list), 2),
        "e2e_latency_p50_ms": _pct(latencies_all, 50),
        "e2e_latency_p95_ms": _pct(latencies_all, 95),
        "hybrid_latency_p50_ms": _pct(latencies_hybrid, 50),
        "hybrid_latency_p95_ms": _pct(latencies_hybrid, 95),
        "providers_used": dict(providers),
        "cases": cases_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    run_off = args.offline or args.all or (not args.live)
    run_on = args.live or args.all

    out: dict[str, Any] = {"timestamp": datetime.now(timezone.utc).isoformat()}
    if run_off:
        out["routing"] = eval_routing()
        out["rag_retrieval"] = eval_rag_retrieval()
        out["guardrails"] = eval_guardrails()
    if run_on:
        out["live_agent"] = asyncio.run(eval_live_agent())

    out_path = Path(__file__).resolve().parent / "eval_full_report.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"\nSaved full report to: {out_path}")


if __name__ == "__main__":
    main()
