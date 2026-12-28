"""
app/agent/telemetry.py — Persistent observability & evaluation storage via Supabase REST.

Stores:
  - Per-request agent traces grouped by anonymous `session_id` in `public.agent_telemetry`
  - Historical offline/live evaluation runs in `public.agent_eval_runs`

Uses HTTPS/443 (Supabase PostgREST) so it works cleanly on Render's IPv4-only network.
All writes are best-effort and never break live user chat responses.
"""
from __future__ import annotations

import logging
import statistics
import uuid
from datetime import datetime, timezone
from typing import Any

from app.rag.db import sb_get, sb_post

logger = logging.getLogger(__name__)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int(round((pct / 100.0) * (len(s) - 1)))))
    return round(float(s[idx]), 1)


def log_agent_trace(
    *,
    session_id: str | None,
    question: str,
    intent: str,
    provider: str,
    model: str,
    total_latency_ms: int,
    step_count: int,
    tools_executed: list[str],
    tool_events: list[dict[str, Any]],
    rag_sources: list[str],
    verification: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    """Persist one agent request trace into `public.agent_telemetry`."""
    ver = verification or {}
    payload = {
        "id": str(uuid.uuid4()),
        "session_id": (session_id or "").strip() or "anonymous",
        "question": (question or "")[:500],
        "intent": intent or "general",
        "provider": provider or "",
        "model": model or "",
        "total_latency_ms": max(0, int(total_latency_ms)),
        "step_count": max(0, int(step_count)),
        "tools_executed": tools_executed or [],
        "tool_events": tool_events or [],
        "rag_sources": rag_sources or [],
        "groundedness_score": float(ver.get("groundedness_score", 1.0)),
        "is_stale": bool(ver.get("is_stale", False)),
        "warnings": list(ver.get("warnings") or []),
        "verification_status": str(ver.get("status") or "pass"),
        "error": (error or "")[:500] or None,
    }
    try:
        sb_post("agent_telemetry", payload)
    except Exception as exc:
        logger.debug("Telemetry write skipped: %s", exc)


def get_observability_summary(limit: int = 200) -> dict[str, Any]:
    """Aggregate request-level and session-level metrics from `public.agent_telemetry`."""
    safe_limit = max(10, min(int(limit or 200), 1000))
    try:
        rows = sb_get(
            "agent_telemetry",
            {
                "select": "*",
                "order": "created_at.desc",
                "limit": str(safe_limit),
            },
        )
        db_ok = True
        db_error = None
    except Exception as exc:
        rows = []
        db_ok = False
        db_error = str(exc)

    total_requests = len(rows)
    if total_requests == 0:
        return {
            "ok": db_ok,
            "error": db_error,
            "summary": {
                "total_requests": 0,
                "total_sessions": 0,
                "avg_latency_ms": 0.0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "avg_steps": 0.0,
                "avg_groundedness": 1.0,
                "warning_rate": 0.0,
                "error_rate": 0.0,
            },
            "by_provider": [],
            "by_intent": [],
            "by_tool": [],
            "sessions": [],
            "recent_traces": [],
        }

    latencies = [float(r.get("total_latency_ms") or 0) for r in rows]
    steps = [float(r.get("step_count") or 0) for r in rows]
    grounded = [float(r.get("groundedness_score") if r.get("groundedness_score") is not None else 1.0) for r in rows]
    warn_count = sum(1 for r in rows if (r.get("warnings") or []) or r.get("verification_status") == "warn")
    err_count = sum(1 for r in rows if r.get("error"))

    provider_map: dict[str, dict[str, Any]] = {}
    intent_map: dict[str, int] = {}
    tool_map: dict[str, dict[str, Any]] = {}
    session_map: dict[str, dict[str, Any]] = {}

    for r in rows:
        # Provider/model stats
        prov = r.get("provider") or "unknown"
        mod = r.get("model") or "unknown"
        pm_key = f"{prov} · {mod}"
        pm = provider_map.setdefault(
            pm_key,
            {"provider": prov, "model": mod, "count": 0, "latencies": [], "errors": 0},
        )
        pm["count"] += 1
        pm["latencies"].append(float(r.get("total_latency_ms") or 0))
        if r.get("error"):
            pm["errors"] += 1

        # Intent stats
        intent = r.get("intent") or "general"
        intent_map[intent] = intent_map.get(intent, 0) + 1

        # Tool stats
        for ev in (r.get("tool_events") or []):
            if not isinstance(ev, dict):
                continue
            tname = str(ev.get("name") or "unknown")
            tm = tool_map.setdefault(
                tname,
                {"name": tname, "calls": 0, "durations": [], "errors": 0, "timeouts": 0},
            )
            tm["calls"] += 1
            tm["durations"].append(float(ev.get("duration_ms") or 0))
            st = str(ev.get("status") or "ok")
            if st == "timeout":
                tm["timeouts"] += 1
            elif st != "ok":
                tm["errors"] += 1

        # Session rollup
        sid = str(r.get("session_id") or "anonymous")
        sm = session_map.setdefault(
            sid,
            {
                "session_id": sid,
                "request_count": 0,
                "total_latency_ms": 0,
                "total_steps": 0,
                "warnings_count": 0,
                "intents": set(),
                "tools": set(),
                "providers": set(),
                "last_seen": r.get("created_at") or "",
                "requests": [],
            },
        )
        sm["request_count"] += 1
        sm["total_latency_ms"] += int(r.get("total_latency_ms") or 0)
        sm["total_steps"] += int(r.get("step_count") or 0)
        if (r.get("warnings") or []) or r.get("verification_status") == "warn":
            sm["warnings_count"] += 1
        sm["intents"].add(intent)
        for t in (r.get("tools_executed") or []):
            sm["tools"].add(str(t))
        if prov != "unknown":
            sm["providers"].add(prov)
        if (r.get("created_at") or "") > sm["last_seen"]:
            sm["last_seen"] = r.get("created_at") or ""
        if len(sm["requests"]) < 15:
            sm["requests"].append(
                {
                    "id": r.get("id"),
                    "question": r.get("question") or "",
                    "intent": intent,
                    "provider": prov,
                    "model": mod,
                    "total_latency_ms": int(r.get("total_latency_ms") or 0),
                    "step_count": int(r.get("step_count") or 0),
                    "tools_executed": r.get("tools_executed") or [],
                    "groundedness_score": float(r.get("groundedness_score") if r.get("groundedness_score") is not None else 1.0),
                    "warnings": r.get("warnings") or [],
                    "created_at": r.get("created_at") or "",
                }
            )

    by_provider = sorted(
        [
            {
                "provider": v["provider"],
                "model": v["model"],
                "count": v["count"],
                "avg_latency_ms": round(sum(v["latencies"]) / len(v["latencies"]), 1),
                "errors": v["errors"],
            }
            for v in provider_map.values()
        ],
        key=lambda x: x["count"],
        reverse=True,
    )

    by_intent = sorted(
        [{"intent": k, "count": v} for k, v in intent_map.items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    by_tool = sorted(
        [
            {
                "name": v["name"],
                "calls": v["calls"],
                "avg_duration_ms": round(sum(v["durations"]) / len(v["durations"]), 1),
                "errors": v["errors"],
                "timeouts": v["timeouts"],
            }
            for v in tool_map.values()
        ],
        key=lambda x: x["calls"],
        reverse=True,
    )

    sessions = sorted(
        [
            {
                "session_id": v["session_id"],
                "request_count": v["request_count"],
                "total_latency_ms": v["total_latency_ms"],
                "avg_latency_ms": round(v["total_latency_ms"] / max(1, v["request_count"]), 1),
                "avg_steps": round(v["total_steps"] / max(1, v["request_count"]), 2),
                "warnings_count": v["warnings_count"],
                "intents": sorted(v["intents"]),
                "tools": sorted(v["tools"]),
                "providers": sorted(v["providers"]),
                "last_seen": v["last_seen"],
                "requests": v["requests"],
            }
            for v in session_map.values()
        ],
        key=lambda x: x["last_seen"],
        reverse=True,
    )

    return {
        "ok": db_ok,
        "error": db_error,
        "summary": {
            "total_requests": total_requests,
            "total_sessions": len(sessions),
            "avg_latency_ms": round(sum(latencies) / total_requests, 1),
            "p50_latency_ms": round(statistics.median(latencies), 1),
            "p95_latency_ms": _percentile(latencies, 95),
            "avg_steps": round(sum(steps) / total_requests, 2),
            "avg_groundedness": round(sum(grounded) / total_requests, 4),
            "warning_rate": round(warn_count / total_requests, 4),
            "error_rate": round(err_count / total_requests, 4),
        },
        "by_provider": by_provider,
        "by_intent": by_intent,
        "by_tool": by_tool,
        "sessions": sessions[:50],
        "recent_traces": rows[:50],
    }


def save_eval_run(report: dict[str, Any]) -> dict[str, Any]:
    """Persist an evaluation run permanently in `public.agent_eval_runs`."""
    row = {
        "id": str(uuid.uuid4()),
        "mode": str(report.get("mode") or "offline"),
        "intent_accuracy": report.get("intent_accuracy"),
        "guardrail_accuracy": report.get("guardrail_accuracy"),
        "tool_routing_accuracy": report.get("tool_routing_accuracy"),
        "avg_groundedness": report.get("avg_groundedness"),
        "avg_steps": report.get("avg_steps"),
        "latency_p50_ms": report.get("latency_p50_ms"),
        "latency_p95_ms": report.get("latency_p95_ms"),
        "summary_json": report,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    saved = sb_post("agent_eval_runs", row)
    return saved[0] if saved else row


def list_eval_runs(limit: int = 20) -> dict[str, Any]:
    """Fetch historical evaluation runs from `public.agent_eval_runs`."""
    safe_limit = max(1, min(int(limit or 20), 100))
    try:
        rows = sb_get(
            "agent_eval_runs",
            {"select": "*", "order": "created_at.desc", "limit": str(safe_limit)},
        )
        return {"ok": True, "error": None, "runs": rows}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "runs": []}


async def run_and_persist_eval(mode: str = "offline") -> dict[str, Any]:
    """Execute the offline or live evaluation suite and store the result in Supabase."""
    import importlib.util
    from pathlib import Path

    eval_path = Path(__file__).resolve().parents[3] / "scripts" / "eval_agent.py"
    spec = importlib.util.spec_from_file_location("rescue_eval_agent", eval_path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Evaluation script not found at {eval_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    safe_mode = "live" if str(mode).strip().lower() == "live" else "offline"
    if safe_mode == "live":
        report = await mod.run_live_eval()
    else:
        report = mod.run_offline_eval()

    saved_error = None
    saved_row = None
    try:
        saved_row = save_eval_run(report)
    except Exception as exc:
        saved_error = str(exc)

    return {
        "ok": saved_error is None,
        "error": saved_error,
        "mode": safe_mode,
        "report": report,
        "saved_run": saved_row,
    }
