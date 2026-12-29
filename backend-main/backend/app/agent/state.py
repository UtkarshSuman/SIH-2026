"""app/agent/state.py — Shared TypedDict state passed across LangGraph nodes."""
from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    question: str
    history: list[dict[str, str]]
    user_location: dict[str, float] | None

    # Routing & context
    intent: str
    route: str  # "generic" | "rag_only" | "hybrid_agent"
    rag_context: str
    rag_sources: list[str]

    # OpenAI-compatible conversation trace used across multi-step tool loops
    messages: list[dict[str, Any]]

    # Multi-step loop control
    step_count: int
    max_steps: int
    pending_tool_calls: list[dict[str, Any]]

    # Telemetry / observability metadata
    tools_executed: list[str]
    tool_events: list[dict[str, Any]]
    verification: dict[str, Any]
    provider: str
    model: str
    errors: list[str]

    # Final output
    final_answer: str
