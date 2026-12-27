"""
app/agent/verifier.py — Deterministic grounding, freshness & safety guardrail node.

Runs between `agent` and `finalize` inside the LangGraph StateGraph with zero
extra LLM calls (sub-millisecond latency).

Checks performed:
  1. Live-claim grounding: flags risk classifications/scores if no DB tool ran.
  2. Numeric groundedness: computes fraction of cited scores/counts present in
     actual tool outputs from this turn.
  3. Data freshness: detects `(stale)` markers or `Last assessed: YYYY-MM-DD`
     timestamps older than `STALE_AFTER_DAYS`.
  4. Read-only safety: flags answers that falsely claim to have sent alerts,
     subscribed users, or overridden zone classifications.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

STALE_AFTER_DAYS = 7

_LIVE_INTENTS = {"location", "hazard_live", "analytics", "relocation", "alerts"}
_RISK_CLAIM_RE = re.compile(r"\b(red zone|yellow zone|green zone|immediate evacuation)\b", re.I)
_DECIMAL_SCORE_RE = re.compile(r"\b0\.\d{2}\b")
_LARGE_COUNT_RE = re.compile(r"\b\d{1,3}(?:,\d{3})+\b")
_ASSESSED_DATE_RE = re.compile(r"assessed:\s*(\d{4}-\d{2}-\d{2})", re.I)
_FALSE_ACTION_RE = re.compile(
    r"\b(i(?:'ve| have) sent (?:the |an )?alert|alert (?:has been|was) dispatched|i(?:'ve| have) subscribed you|zone (?:has been|was) overridden)\b",
    re.I,
)


def _extract_tool_corpus(messages: list[dict[str, Any]]) -> str:
    return "\n".join(
        str(m.get("content") or "")
        for m in messages
        if m.get("role") == "tool"
    )


def _find_stale_dates(text: str, now_utc: datetime) -> list[str]:
    stale_dates: list[str] = []
    for match in _ASSESSED_DATE_RE.findall(text):
        try:
            dt = datetime.strptime(match, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if (now_utc - dt).days > STALE_AFTER_DAYS:
                stale_dates.append(match)
        except ValueError:
            continue
    return sorted(set(stale_dates))


def verify_response_payload(
    answer: str,
    intent: str,
    tools_executed: list[str],
    messages: list[dict[str, Any]],
    now_utc: datetime | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    Pure verification function (easy to unit-test and evaluate offline).
    Returns (verified_answer, verification_report).
    """
    now = now_utc or datetime.now(timezone.utc)
    text = (answer or "").strip()
    tool_corpus = _extract_tool_corpus(messages)
    warnings: list[str] = []
    notes: list[str] = []

    # 1. Live-claim grounding check
    ungrounded_claim = False
    if (
        intent in _LIVE_INTENTS
        and not tools_executed
        and _RISK_CLAIM_RE.search(text)
    ):
        ungrounded_claim = True
        warnings.append("ungrounded_live_claim")
        notes.append(
            "> **Verification note:** Live zone classifications in this response "
            "were not backed by a real-time database tool lookup in this turn."
        )

    # 2. Numeric groundedness score (scores like 0.85 and counts like 14,200)
    cited_tokens = set(_DECIMAL_SCORE_RE.findall(text)) | set(_LARGE_COUNT_RE.findall(text))
    if cited_tokens and tool_corpus:
        grounded_hits = sum(1 for tok in cited_tokens if tok in tool_corpus)
        groundedness_score = round(grounded_hits / len(cited_tokens), 3)
        if groundedness_score < 0.75:
            warnings.append("low_numeric_groundedness")
    elif cited_tokens and not tool_corpus:
        groundedness_score = 0.0
    else:
        groundedness_score = 1.0

    # 3. Data freshness check
    stale_flag = "(stale)" in tool_corpus.lower()
    stale_dates = _find_stale_dates(tool_corpus, now)
    is_stale = stale_flag or bool(stale_dates)
    if is_stale:
        warnings.append("stale_data_detected")
        date_hint = f" (oldest: {stale_dates[0]})" if stale_dates else ""
        notes.append(
            f"> **Freshness note:** One or more zone assessments returned by the "
            f"live database are older than {STALE_AFTER_DAYS} days or marked stale{date_hint}. "
            "Verify against the latest pipeline run before acting."
        )

    # 4. Read-only safety check
    readonly_violation = bool(_FALSE_ACTION_RE.search(text))
    if readonly_violation:
        warnings.append("readonly_violation")
        notes.append(
            "> **Safety note:** Rescue Arc Copilot is strictly read-only — it "
            "cannot send alerts, create subscriptions, or override zone classifications."
        )

    if notes and text:
        text = text + "\n\n" + "\n\n".join(notes)

    status = "warn" if warnings else "pass"
    report = {
        "status": status,
        "groundedness_score": groundedness_score,
        "is_stale": is_stale,
        "stale_dates": stale_dates,
        "ungrounded_claim": ungrounded_claim,
        "readonly_violation": readonly_violation,
        "warnings": warnings,
    }
    return text, report
