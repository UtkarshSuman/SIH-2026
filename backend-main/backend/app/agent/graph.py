"""
app/agent/graph.py — Pure LangGraph multi-step disaster intelligence agent.

Graph topology:
  START -> decision --(route == "generic")------> generic -------------> finalize -> END
                    --(route == "rag_only")-----> rag -----------------> verify -> finalize -> END
                    --(route == "hybrid_agent")-> agent <--(tools)---> tools
                                                    --(done/max_steps)-> verify -> finalize -> END

Features:
  - Explicit `decision` node chooses the cheapest, safest execution path:
      1. `generic`      — greetings & "about you" questions (instant, zero DB/RAG/LLM calls).
      2. `rag_only`     — safety guides, SOPs & preparedness ("what should I do in a flood?")
                          using retrieved docs only (no DB tool spiral).
      3. `hybrid_agent` — live zone/GPS/analytics/relocation/alert queries (multi-step tools).
  - Forced synthesis fallback if `max_steps` is reached so users never see an empty summary.
  - Zero LangChain dependency (uses LangGraph StateGraph + direct httpx REST).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.llm import call_llm_with_failover
from app.agent.state import AgentState
from app.agent.tools import TOOL_SCHEMAS, execute_tool
from app.agent.verifier import verify_response_payload
from app.core.config import settings
from app.rag.retriever import retrieve_documents

logger = logging.getLogger(__name__)

DEFAULT_MAX_STEPS = 4
TOOL_TIMEOUT_SECONDS = 12.0

AGENT_SYSTEM_PROMPT = """You are the Rescue Arc Disaster Intelligence Agent — a multi-step AI copilot for India's GIS-based hazard monitoring, early warning, and relocation planning platform.

You have READ-ONLY tools to inspect:
- Live multi-hazard zone classifications & scores ("Zone" table)
- Nearest monitored zones by GPS coordinates (Haversine distance)
- Trend analytics & historical readings ("ZoneAnalytics", "HazardHistory")
- Relocation plans, active shelter sites (Sphere standards), and evacuation route statuses
- Recent alert broadcast history ("alert_log")
- Custom point hazard analysis (/api/analyze-point)
- Ingested NDMA SOPs & policy documents (search_sops_and_docs)

MULTI-STEP PLANNING RULES:
1. For complex questions (e.g. "Is my location safe and where should I go if not?"), chain multiple tools in sequence:
   - First check live hazard status (`get_hazard_by_coordinates` or `get_zone_status`).
   - If RED/YELLOW or the user asks about safety/evacuation, also call `get_relocation_plan`, `find_available_shelters`, `check_evacuation_routes`, and/or `get_zone_trends_and_analytics`.
2. For policy, SOP, or methodology questions, call `search_sops_and_docs` or cite the retrieved document context below.
3. Never invent live risk levels or shelter capacities — always ground claims in tool outputs.
4. You are strictly read-only: do not claim to have sent alerts, subscribed users, or overridden zones.
5. Format final responses clearly with concise markdown (headings, bullets, bold key metrics) and distinguish live DB data from policy documents.
"""


@dataclass
class AgentStreamMetadata:
    provider: str = ""
    model: str = ""
    tools_executed: list[str] = field(default_factory=list)
    rag_sources: list[str] = field(default_factory=list)
    intent: str = "general"


_GENERIC_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|namaste|good\s+(?:morning|afternoon|evening)|"
    r"thanks?(?:\s+you)?|thank\s+you|bye+|goodbye|ok(?:ay)?|cool|great|"
    r"who\s+are\s+you|what\s+are\s+you|tell\s+me\s+about\s+(?:you|yourself)|"
    r"what\s+can\s+you\s+do|how\s+can\s+you\s+help|help(?:\s+me)?|introduce\s+yourself)"
    r"[!?. ,]*$",
    re.I,
)

_LIVE_DATA_RE = re.compile(
    r"\b(my location|my area|near me|around me|safe here|right here|current status|"
    r"live|score(?:s)?|red zone(?:s)?|yellow zone(?:s)?|green zone(?:s)?|"
    r"monitored|trend(?:s)?|history|forecast|analytics|escalat\w*|correlat\w*|"
    r"alert(?:s)?|broadcast(?:s)?|notification(?:s)?|shelter(?:s)?|capacity|"
    r"route(?:s)?|road(?:s)?|relocation plan|evacuation plan|"
    r"joshimath|wayanad|kedarnath|gopeshwar|darjeeling|chamoli|rudraprayag|"
    r"uttarakhand|kerala|assam|odisha|gujarat|bihar|west bengal|tamil nadu|himachal)\b",
    re.I,
)

_GUIDANCE_OR_SOP_RE = re.compile(
    r"\b(sop|ndma|sphere|ahp|policy|guideline(?:s)?|methodology|standard(?:s)?|"
    r"what\s+(?:should|to|can)\s+(?:i|we)\s+do|"
    r"how\s+(?:to|should\s+i)\s+(?:prepare|stay\s+safe|survive|respond|handle|protect)|"
    r"safety\s+tips?|precaution(?:s)?|preparedness|emergency\s+kit|"
    r"do'?s\s+and\s+don'?ts|first\s+aid|during\s+a?\s*(?:flood|landslide|cloudburst|erosion|earthquake|cyclone)|"
    r"in\s+a?\s*(?:flood|landslide|cloudburst|erosion|earthquake|cyclone))\b",
    re.I,
)

RAG_SYSTEM_PROMPT = """You are the Rescue Arc Disaster Intelligence Assistant.
Answer the user's preparedness, safety, SOP, or methodology question clearly using the Document Context below (and standard NDMA disaster-safety best practices when documents don't cover every detail).
- Clearly distinguish between cited ingested documents (mention source title) and general safety guidance.
- Format cleanly with concise markdown headings and bullet points.
- Do NOT invent live zone scores, alert statuses, or shelter capacities.
"""


def _classify_intent(question: str, has_location: bool) -> str:
    q = question.lower()
    if _GENERIC_RE.match(q.strip()):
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
    if _GUIDANCE_OR_SOP_RE.search(q) and not _LIVE_DATA_RE.search(q):
        return "guidance"
    return "hazard_live"


def _decide_route(question: str, intent: str, has_location: bool) -> str:
    """
    Decide which execution branch to take:
      - "generic"      -> instant reply (no DB tools, no RAG, no LLM loop)
      - "rag_only"     -> retrieve docs + single LLM answer (NO DB tools)
      - "hybrid_agent" -> multi-step DB + RAG tool-calling agent
    """
    q = question.strip()
    if intent == "generic" or _GENERIC_RE.match(q):
        return "generic"

    needs_live = bool(_LIVE_DATA_RE.search(q)) or intent in (
        "location",
        "alerts",
        "analytics",
        "relocation",
    )
    is_sop_or_guidance = intent in ("sop", "guidance") or bool(_GUIDANCE_OR_SOP_RE.search(q))

    if is_sop_or_guidance and not needs_live:
        return "rag_only"

    if is_sop_or_guidance and needs_live:
        return "hybrid_agent"

    if has_location and re.search(r"\b(my location|my area|near me|safe here|here)\b", q.lower()):
        return "hybrid_agent"

    return "hybrid_agent"


def _retrieve_context(question: str) -> tuple[str, list[str]]:
    rag_context = "(no matching documents found in the knowledge base)"
    rag_sources: list[str] = []
    try:
        docs = retrieve_documents(question, k=settings.rag_top_k)
        if docs:
            parts: list[str] = []
            for idx, d in enumerate(docs, start=1):
                title = (
                    (d.metadata or {}).get("title")
                    or (d.metadata or {}).get("filename")
                    or f"Document {idx}"
                )
                if title not in rag_sources:
                    rag_sources.append(title)
                parts.append(f"[Source: {title}]\n{d.page_content}")
            rag_context = "\n\n---\n\n".join(parts)
    except Exception as exc:
        logger.debug("RAG retrieval skipped: %s", exc)
    return rag_context, rag_sources


def _build_initial_messages(
    question: str,
    history: list[dict[str, str]],
    user_location: dict[str, float] | None,
    rag_context: str,
    intent: str,
) -> list[dict[str, Any]]:
    if user_location and "lat" in user_location and "lng" in user_location:
        lat = user_location["lat"]
        lng = user_location["lng"]
        location_block = (
            f"\n\nUser GPS Location (shared with permission): lat={lat:.5f}, lng={lng:.5f}\n"
            "When answering about the user's current location, nearby risk, or safety, "
            "call get_hazard_by_coordinates(lat, lng). Mention distance in km. If the nearest "
            "monitored zone is far away (>100 km), also consider calling analyze_custom_point(lat, lng)."
        )
    else:
        location_block = (
            "\n\nUser GPS Location: NOT shared.\n"
            "If the user asks about hazards at their current location, do NOT ask them to "
            "manually type latitude/longitude coordinates. Invite them to allow location access "
            "when prompted (or name a city, district, or state)."
        )

    system_prompt = (
        f"{AGENT_SYSTEM_PROMPT}"
        f"\nDetected intent: {intent}"
        f"{location_block}"
        f"\n\nPre-retrieved document context:\n{rag_context}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for turn in history[-6:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question})
    return messages


# ──────────────────────────────────────────────────────────────────────────────
# LangGraph Nodes
# ──────────────────────────────────────────────────────────────────────────────
def decision_node(state: AgentState) -> dict[str, Any]:
    """Classify intent and decide whether to use generic reply, RAG-only, or hybrid agent."""
    question = state["question"]
    history = state.get("history") or []
    user_location = state.get("user_location")
    has_loc = bool(user_location)

    intent = _classify_intent(question, has_loc)
    route = _decide_route(question, intent, has_loc)

    rag_context = "(no matching documents found in the knowledge base)"
    rag_sources: list[str] = []
    if route == "hybrid_agent":
        rag_context, rag_sources = _retrieve_context(question)

    messages: list[dict[str, Any]] = []
    if route == "hybrid_agent":
        messages = _build_initial_messages(
            question=question,
            history=history,
            user_location=user_location,
            rag_context=rag_context,
            intent=intent,
        )

    return {
        "intent": intent,
        "route": route,
        "rag_context": rag_context,
        "rag_sources": rag_sources,
        "messages": messages,
        "step_count": 0,
        "max_steps": state.get("max_steps") or DEFAULT_MAX_STEPS,
        "pending_tool_calls": [],
        "tools_executed": [],
        "tool_events": [],
        "errors": [],
    }


def route_from_decision(state: AgentState) -> str:
    route = state.get("route") or "hybrid_agent"
    if route == "generic":
        return "generic"
    if route == "rag_only":
        return "rag"
    return "agent"


def generic_node(state: AgentState) -> dict[str, Any]:
    """Instant answer for greetings and assistant-info queries (zero DB/RAG/LLM calls)."""
    q = (state.get("question") or "").strip().lower()
    if any(k in q for k in ("thank", "thanks")):
        answer = "You're welcome! Stay safe, and let me know whenever you want to check a hazard zone, shelter, or safety guideline."
    elif any(k in q for k in ("bye", "goodbye")):
        answer = "Take care and stay safe! You can return anytime for live hazard updates or emergency guidance."
    else:
        answer = (
            "Hello! I'm the **Rescue Arc Disaster Intelligence Copilot** — a read-only AI assistant "
            "built for India's GIS-based hazard monitoring and relocation platform.\n\n"
            "### What I can help you with\n"
            "- **Live hazard checks:** Current RED/YELLOW/GREEN status and scores for monitored zones or near your GPS location.\n"
            "- **Safety & SOP guidance:** Flood, landslide, cloudburst preparedness and NDMA / Sphere standards (using our knowledge base — no unnecessary DB calls).\n"
            "- **Relocation & shelters:** Assigned evacuation plans, Sphere-standard shelter capacities, and route statuses.\n"
            "- **Trends & alert history:** Risk analytics, historical readings, and recent alert broadcasts.\n\n"
            "Try asking *\"What should I do during a flood?\"* or *\"List all red zones in Uttarakhand.\"* "
        )
    return {
        "provider": "system",
        "model": "generic-fast-path",
        "final_answer": answer,
        "verification": {
            "status": "pass",
            "groundedness_score": 1.0,
            "is_stale": False,
            "stale_dates": [],
            "ungrounded_claim": False,
            "readonly_violation": False,
            "warnings": [],
        },
    }


async def rag_node(state: AgentState) -> dict[str, Any]:
    """Answer SOP / preparedness questions using retrieved docs only (zero DB tools)."""
    question = state["question"]
    history = state.get("history") or []
    rag_context, rag_sources = _retrieve_context(question)

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{RAG_SYSTEM_PROMPT}\n\nDocument context:\n{rag_context}"}
    ]
    for turn in history[-4:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question})

    try:
        res = await call_llm_with_failover(messages=messages, tools=[])
    except Exception as exc:
        err = str(exc)
        return {
            "rag_context": rag_context,
            "rag_sources": rag_sources,
            "errors": [err],
            "final_answer": f"⚠️ **Real LLM API call failed.** ({err})",
        }

    return {
        "rag_context": rag_context,
        "rag_sources": rag_sources,
        "provider": res.provider,
        "model": res.model,
        "final_answer": res.content,
        "step_count": 1,
    }


async def agent_node(state: AgentState) -> dict[str, Any]:
    messages = list(state.get("messages") or [])
    try:
        res = await call_llm_with_failover(messages=messages, tools=TOOL_SCHEMAS)
    except Exception as exc:
        err = str(exc)
        return {
            "errors": [*(state.get("errors") or []), err],
            "pending_tool_calls": [],
            "final_answer": f"⚠️ **Real LLM API call failed.** ({err})",
        }

    assistant_msg: dict[str, Any] = {"role": "assistant", "content": res.content}
    if res.tool_calls:
        assistant_msg["tool_calls"] = [
            {
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": json.dumps(tc.get("args") or {}),
                },
            }
            for tc in res.tool_calls
        ]
    messages.append(assistant_msg)

    update: dict[str, Any] = {
        "messages": messages,
        "provider": res.provider,
        "model": res.model,
        "pending_tool_calls": res.tool_calls,
    }
    if not res.tool_calls:
        update["final_answer"] = res.content
    return update


async def _run_single_tool(tc: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Execute one tool call in a thread with a strict timeout."""
    name = tc.get("name") or ""
    args = tc.get("args") or {}
    call_id = tc.get("id") or "tool_call"
    started = time.perf_counter()
    status = "ok"
    try:
        output = await asyncio.wait_for(
            asyncio.to_thread(execute_tool, name, args),
            timeout=TOOL_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        status = "timeout"
        output = (
            f"Tool '{name}' timed out after {TOOL_TIMEOUT_SECONDS:.0f}s. "
            "Continue with other available data or inform the user."
        )
    except Exception as exc:
        status = "error"
        output = f"Tool execution error ({name}): {exc}"

    duration_ms = round((time.perf_counter() - started) * 1000)
    tool_msg = {
        "role": "tool",
        "tool_call_id": call_id,
        "name": name,
        "content": str(output),
    }
    event = {
        "name": name,
        "duration_ms": duration_ms,
        "status": status,
    }
    return tool_msg, event


async def tools_node(state: AgentState) -> dict[str, Any]:
    """Execute all requested tool calls concurrently with per-tool timeouts."""
    messages = list(state.get("messages") or [])
    executed = list(state.get("tools_executed") or [])
    pending = state.get("pending_tool_calls") or []

    results = await asyncio.gather(*(_run_single_tool(tc) for tc in pending))
    batch_events: list[dict[str, Any]] = []
    for tool_msg, event in results:
        name = event["name"]
        if name and name not in executed:
            executed.append(name)
        messages.append(tool_msg)
        batch_events.append(event)

    return {
        "messages": messages,
        "tools_executed": executed,
        "tool_events": batch_events,
        "pending_tool_calls": [],
        "step_count": int(state.get("step_count") or 0) + 1,
    }


def should_continue(state: AgentState) -> str:
    pending = state.get("pending_tool_calls") or []
    step_count = int(state.get("step_count") or 0)
    max_steps = int(state.get("max_steps") or DEFAULT_MAX_STEPS)
    if pending and step_count < max_steps:
        return "tools"
    return "verify"


def verify_node(state: AgentState) -> dict[str, Any]:
    """Run deterministic grounding, freshness, and read-only safety checks."""
    verified_answer, report = verify_response_payload(
        answer=state.get("final_answer") or "",
        intent=state.get("intent") or "general",
        tools_executed=list(state.get("tools_executed") or []),
        messages=list(state.get("messages") or []),
    )
    return {
        "final_answer": verified_answer,
        "verification": report,
    }


async def finalize_node(state: AgentState) -> dict[str, Any]:
    answer = (state.get("final_answer") or "").strip()
    if answer:
        return {"final_answer": answer}

    # If step limit was reached with tool observations already gathered, force one
    # final synthesis call with tools=[] so the user always gets a real summary.
    messages = list(state.get("messages") or [])
    has_tool_outputs = any(m.get("role") == "tool" for m in messages)
    if has_tool_outputs:
        try:
            synth_messages = messages + [
                {
                    "role": "user",
                    "content": (
                        "You have gathered enough data. Do NOT call any more tools. "
                        "Provide a clear, concise markdown summary answering my question "
                        "using only the tool outputs and document context above."
                    ),
                }
            ]
            res = await call_llm_with_failover(messages=synth_messages, tools=[])
            if (res.content or "").strip():
                return {
                    "final_answer": res.content.strip(),
                    "provider": res.provider,
                    "model": res.model,
                }
        except Exception as exc:
            logger.warning("Forced synthesis failed: %s", exc)

    return {
        "final_answer": (
            "I gathered the available live data but could not complete the final summary. "
            "Please try asking a more specific question."
        )
    }


def _compile_graph():
    builder = StateGraph(AgentState)
    builder.add_node("decision", decision_node)
    builder.add_node("generic", generic_node)
    builder.add_node("rag", rag_node)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tools_node)
    builder.add_node("verify", verify_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "decision")
    builder.add_conditional_edges(
        "decision",
        route_from_decision,
        {"generic": "generic", "rag": "rag", "agent": "agent"},
    )
    builder.add_edge("generic", "finalize")
    builder.add_edge("rag", "verify")
    builder.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "verify": "verify"},
    )
    builder.add_edge("tools", "agent")
    builder.add_edge("verify", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile()


_AGENT_GRAPH = _compile_graph()


async def run_agent(
    question: str,
    history: list[dict[str, str]] | None = None,
    user_location: dict[str, float] | None = None,
) -> AgentState:
    return await _AGENT_GRAPH.ainvoke(
        {
            "question": question,
            "history": history or [],
            "user_location": user_location,
            "max_steps": DEFAULT_MAX_STEPS,
        }
    )


async def prepare_agent_stream(
    question: str,
    history: list[dict[str, str]] | None = None,
    user_location: dict[str, float] | None = None,
) -> tuple[AsyncIterator[str], AgentStreamMetadata]:
    """Run the multi-step LangGraph agent and return an SSE-friendly token stream + headers."""
    result = await run_agent(question, history=history, user_location=user_location)
    meta = AgentStreamMetadata(
        provider=result.get("provider") or "",
        model=result.get("model") or "",
        tools_executed=list(result.get("tools_executed") or []),
        rag_sources=list(result.get("rag_sources") or []),
        intent=result.get("intent") or "general",
    )
    answer = result.get("final_answer") or ""

    async def _stream_answer() -> AsyncIterator[str]:
        if answer:
            # Yield cleanly in small chunks for smooth SSE streaming UI
            chunk_size = 48
            for i in range(0, len(answer), chunk_size):
                yield answer[i : i + chunk_size]

    return _stream_answer(), meta


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def stream_agent_sse(
    question: str,
    history: list[dict[str, str]] | None = None,
    user_location: dict[str, float] | None = None,
    session_id: str | None = None,
) -> AsyncIterator[str]:
    """
    Stream live LangGraph node updates (`router` -> `agent` -> parallel `tools` -> `verify` -> `finalize`)
    followed by metadata and answer token chunks as Server-Sent Events, and persist
    session-level observability to Supabase (`public.agent_telemetry`).
    """
    from app.agent.telemetry import log_agent_trace

    initial_state: AgentState = {
        "question": question,
        "history": history or [],
        "user_location": user_location,
        "max_steps": DEFAULT_MAX_STEPS,
    }

    started = time.perf_counter()
    provider = ""
    model = ""
    intent = "general"
    rag_sources: list[str] = []
    tools_executed: list[str] = []
    all_tool_events: list[dict[str, Any]] = []
    verification_report: dict[str, Any] = {}
    final_answer = ""
    agent_step = 0
    stream_error: str | None = None

    try:
        async for chunk in _AGENT_GRAPH.astream(initial_state, stream_mode="updates"):
            for node_name, update in chunk.items():
                if not isinstance(update, dict):
                    continue

                if node_name == "decision":
                    intent = update.get("intent") or intent
                    route = update.get("route") or "hybrid_agent"
                    rag_sources = list(update.get("rag_sources") or [])
                    route_labels = {
                        "generic": "Generic reply (skipped DB & RAG)",
                        "rag_only": "RAG-only (docs only, skipped DB tools)",
                        "hybrid_agent": "Hybrid agent (DB tools + RAG)",
                    }
                    yield _sse(
                        {
                            "type": "trace",
                            "node": "decision",
                            "label": f"Route: {route_labels.get(route, route)} · intent={intent}",
                            "intent": intent,
                            "rag_sources": rag_sources,
                        }
                    )

                elif node_name == "generic":
                    provider = update.get("provider") or provider
                    model = update.get("model") or model
                    final_answer = update.get("final_answer") or final_answer
                    verification_report = update.get("verification") or {}
                    yield _sse(
                        {
                            "type": "trace",
                            "node": "generic",
                            "label": "Answered instantly via generic node (0 DB/LLM calls)",
                            "provider": provider,
                            "model": model,
                        }
                    )

                elif node_name == "rag":
                    agent_step += 1
                    provider = update.get("provider") or provider
                    model = update.get("model") or model
                    rag_sources = list(update.get("rag_sources") or rag_sources)
                    final_answer = update.get("final_answer") or final_answer
                    yield _sse(
                        {
                            "type": "trace",
                            "node": "rag",
                            "label": f"Answered via RAG-only ({len(rag_sources)} doc(s), 0 DB tools)",
                            "provider": provider,
                            "model": model,
                            "rag_sources": rag_sources,
                        }
                    )

                elif node_name == "agent":
                    agent_step += 1
                    provider = update.get("provider") or provider
                    model = update.get("model") or model
                    if update.get("errors"):
                        stream_error = "; ".join(str(e) for e in update["errors"])
                    pending = update.get("pending_tool_calls") or []
                    if pending:
                        names = [tc.get("name") for tc in pending if tc.get("name")]
                        yield _sse(
                            {
                                "type": "trace",
                                "node": "agent",
                                "label": f"Step {agent_step}: calling {len(names)} tool(s)"
                                + (" in parallel" if len(names) > 1 else ""),
                                "provider": provider,
                                "model": model,
                                "tool_calls": names,
                            }
                        )
                    else:
                        final_answer = update.get("final_answer") or final_answer
                        yield _sse(
                            {
                                "type": "trace",
                                "node": "agent",
                                "label": f"Step {agent_step}: synthesizing grounded answer",
                                "provider": provider,
                                "model": model,
                            }
                        )

                elif node_name == "tools":
                    tool_events = list(update.get("tool_events") or [])
                    all_tool_events.extend(tool_events)
                    tools_executed = list(update.get("tools_executed") or tools_executed)
                    max_ms = max((int(ev.get("duration_ms") or 0) for ev in tool_events), default=0)
                    label = (
                        f"Executed {len(tool_events)} tool(s) in parallel ({max_ms} ms)"
                        if len(tool_events) > 1
                        else f"Executed {tool_events[0]['name']}() ({max_ms} ms)"
                        if tool_events
                        else "Tools completed"
                    )
                    yield _sse(
                        {
                            "type": "trace",
                            "node": "tools",
                            "label": label,
                            "tools": tool_events,
                            "parallel_ms": max_ms,
                        }
                    )

                elif node_name == "verify":
                    final_answer = update.get("final_answer") or final_answer
                    report = update.get("verification") or {}
                    verification_report = report
                    g_pct = round(float(report.get("groundedness_score", 1.0)) * 100)
                    warnings = report.get("warnings") or []
                    label = (
                        f"Verified: grounded ({g_pct}%)"
                        if not warnings
                        else f"Guardrail flags: {', '.join(warnings)} (groundedness {g_pct}%)"
                    )
                    yield _sse(
                        {
                            "type": "trace",
                            "node": "verify",
                            "label": label,
                            "verification": report,
                        }
                    )

                elif node_name == "finalize":
                    final_answer = update.get("final_answer") or final_answer
    except Exception as exc:
        logger.error("LangGraph SSE stream error: %s", exc)
        stream_error = str(exc)
        final_answer = f"⚠️ **Agent execution error.** ({exc})"

    total_latency_ms = round((time.perf_counter() - started) * 1000)

    # Best-effort persistent logging (non-blocking thread)
    try:
        await asyncio.to_thread(
            log_agent_trace,
            session_id=session_id,
            question=question,
            intent=intent,
            provider=provider,
            model=model,
            total_latency_ms=total_latency_ms,
            step_count=agent_step,
            tools_executed=tools_executed,
            tool_events=all_tool_events,
            rag_sources=rag_sources,
            verification=verification_report,
            error=stream_error,
        )
    except Exception:
        pass

    yield _sse(
        {
            "type": "meta",
            "provider": provider,
            "model": model,
            "intent": intent,
            "tools_executed": tools_executed,
            "rag_sources": rag_sources,
            "latency_ms": total_latency_ms,
            "step_count": agent_step,
        }
    )

    if final_answer:
        chunk_size = 48
        for i in range(0, len(final_answer), chunk_size):
            yield _sse({"type": "token", "text": final_answer[i : i + chunk_size]})
            await asyncio.sleep(0.01)

    yield _sse({"type": "done"})
