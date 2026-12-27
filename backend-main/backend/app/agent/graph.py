"""
app/agent/graph.py — Pure LangGraph multi-step disaster intelligence agent.

Graph topology:
  START -> router -> agent --(tool_calls & steps < max_steps)--> tools -> agent
                             --(no tool_calls or max_steps)----> finalize -> END

Features:
  - True multi-step tool loop (up to `max_steps=5`), so the agent can chain:
    e.g., get_hazard_by_coordinates -> get_relocation_plan -> check_evacuation_routes
    -> get_zone_trends_and_analytics in one unified turn.
  - Zero LangChain dependency (uses LangGraph StateGraph + direct httpx REST).
  - Read-only tools only (no write/alert/override actions).
"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.llm import call_llm_with_failover
from app.agent.state import AgentState
from app.agent.tools import TOOL_SCHEMAS, execute_tool
from app.core.config import settings
from app.rag.retriever import retrieve_documents

logger = logging.getLogger(__name__)

DEFAULT_MAX_STEPS = 5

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


def _classify_intent(question: str, has_location: bool) -> str:
    q = question.lower()
    if has_location and any(
        k in q for k in ("my location", "my area", "near me", "around me", "safe here", "here")
    ):
        return "location"
    if any(k in q for k in ("trend", "history", "forecast", "analytics", "escalat", "correlat")):
        return "analytics"
    if any(k in q for k in ("relocat", "evacuat", "shelter", "route", "camp", "road")):
        return "relocation"
    if any(k in q for k in ("alert", "broadcast", "warning sent", "notification")):
        return "alerts"
    if any(k in q for k in ("sop", "ndma", "sphere", "ahp", "policy", "guideline", "methodology")):
        return "sop"
    return "hazard_live"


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
def router_node(state: AgentState) -> dict[str, Any]:
    question = state["question"]
    history = state.get("history") or []
    user_location = state.get("user_location")
    intent = _classify_intent(question, bool(user_location))

    rag_context = "(no matching documents found in the vector store)"
    rag_sources: list[str] = []
    if intent in ("sop", "hazard_live"):
        try:
            docs = retrieve_documents(question, k=settings.rag_top_k)
            if docs:
                parts: list[str] = []
                for idx, d in enumerate(docs, start=1):
                    title = (d.metadata or {}).get("title") or (d.metadata or {}).get("filename") or f"Document {idx}"
                    if title not in rag_sources:
                        rag_sources.append(title)
                    parts.append(f"[Source: {title}]\n{d.page_content}")
                rag_context = "\n\n---\n\n".join(parts)
        except Exception as exc:
            logger.debug("Pre-retrieval skipped: %s", exc)

    messages = _build_initial_messages(
        question=question,
        history=history,
        user_location=user_location,
        rag_context=rag_context,
        intent=intent,
    )
    return {
        "intent": intent,
        "rag_context": rag_context,
        "rag_sources": rag_sources,
        "messages": messages,
        "step_count": 0,
        "max_steps": state.get("max_steps") or DEFAULT_MAX_STEPS,
        "pending_tool_calls": [],
        "tools_executed": [],
        "errors": [],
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


def tools_node(state: AgentState) -> dict[str, Any]:
    messages = list(state.get("messages") or [])
    executed = list(state.get("tools_executed") or [])
    pending = state.get("pending_tool_calls") or []

    for tc in pending:
        name = tc.get("name") or ""
        args = tc.get("args") or {}
        output = execute_tool(name, args)
        if name and name not in executed:
            executed.append(name)
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.get("id") or "tool_call",
                "name": name,
                "content": output,
            }
        )

    return {
        "messages": messages,
        "tools_executed": executed,
        "pending_tool_calls": [],
        "step_count": int(state.get("step_count") or 0) + 1,
    }


def should_continue(state: AgentState) -> str:
    pending = state.get("pending_tool_calls") or []
    step_count = int(state.get("step_count") or 0)
    max_steps = int(state.get("max_steps") or DEFAULT_MAX_STEPS)
    if pending and step_count < max_steps:
        return "tools"
    return "finalize"


def finalize_node(state: AgentState) -> dict[str, Any]:
    answer = (state.get("final_answer") or "").strip()
    if not answer:
        answer = (
            "I gathered the available live data but reached the reasoning step limit "
            "before summarizing. Please try asking a more specific question."
        )
    return {"final_answer": answer}


def _compile_graph():
    builder = StateGraph(AgentState)
    builder.add_node("router", router_node)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tools_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "router")
    builder.add_edge("router", "agent")
    builder.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "finalize": "finalize"},
    )
    builder.add_edge("tools", "agent")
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
