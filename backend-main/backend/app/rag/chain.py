"""
app/rag/chain.py — Real end-to-end RAG + Tool-Calling pipeline.

Supports two real LLM providers with automatic failover:
  1. Groq (OpenAI-compatible REST API via httpx — supports tool calling & SSE streaming)
  2. Google Gemini (langchain-google-genai — supports tool calling & streaming)

Flow:
  1. Retrieve top-K relevant document chunks from ChromaDB / Supabase pgvector
  2. Build system prompt (with source-labeled document context) + conversation history + user question
  3. Call real LLM API with PostGIS database tools bound → LLM decides if live DB data is needed
  4. Execute any requested tool calls against the real database → append tool outputs
  5. Stream the final LLM-generated answer token-by-token

NO predefined or mocked answers are returned. If no real LLM provider succeeds,
an explicit error is raised/streamed.
"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from app.core.config import settings
from app.rag.retriever import retrieve_documents
from app.rag.tools import AVAILABLE_TOOLS

logger = logging.getLogger(__name__)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are the Rescue Arc Disaster Intelligence Copilot — an AI assistant for India's GIS-based hazard monitoring, early warning, and relocation planning platform.

You assist NDRF/SDRF officers, disaster management administrators, policymakers, and citizens with:
- Live hazard zone classifications (Red/Yellow/Green) and telemetry for monitored regions/habitations
- Relocation plans, shelter sites, carrying capacities (Sphere standards), and evacuation routes
- Disaster management SOPs, guidelines, AHP weighting methodology, and uploaded policy documents

RULES:
1. For questions about CURRENT risk levels, live zone status, evacuee counts, or relocation plans for specific places → call the available database tools. Never guess live status from documents.
2. For conceptual, policy, SOP, or uploaded-document questions → answer strictly from the retrieved Document Context provided below, citing the document title(s).
3. If neither the retrieved documents nor the database tools contain the requested information, say so clearly and suggest what data or document could be ingested.
4. Format answers clearly with concise markdown (headings, bullet points, bold key metrics).
5. Always distinguish between data coming from the live database vs. ingested documents.
"""


@dataclass
class RagStreamMetadata:
    provider: str = ""
    model: str = ""
    tools_executed: list[str] = field(default_factory=list)
    rag_sources: list[str] = field(default_factory=list)


def _format_docs_context(docs: list[Any]) -> tuple[str, list[str]]:
    if not docs:
        return "(no matching documents found in the vector store)", []
    parts: list[str] = []
    sources: list[str] = []
    for idx, d in enumerate(docs, start=1):
        meta = d.metadata or {}
        title = meta.get("title") or meta.get("filename") or f"Document {idx}"
        if title not in sources:
            sources.append(title)
        parts.append(f"[Source: {title}]\n{d.page_content}")
    return "\n\n---\n\n".join(parts), sources


def _provider_order() -> list[str]:
    """Determine which real LLM providers to try and in what order."""
    groq_key = settings.effective_groq_api_key
    gemini_key = settings.effective_gemini_api_key

    has_groq = bool(groq_key and groq_key.startswith("gsk_"))
    has_gemini = bool(gemini_key)
    gemini_is_aiza = bool(gemini_key and gemini_key.startswith("AIza"))

    order: list[str] = []
    if gemini_is_aiza:
        order.append("gemini")
    if has_groq:
        order.append("groq")
    if has_gemini and "gemini" not in order:
        order.append("gemini")
    return order


def _execute_tool(name: str, args: dict[str, Any]) -> str:
    tool_map = {t.name: t for t in AVAILABLE_TOOLS}
    tool_fn = tool_map.get(name)
    if not tool_fn:
        return f"Tool '{name}' not found."
    try:
        return str(tool_fn.invoke(args or {}))
    except Exception as exc:
        logger.warning("Tool %s failed: %s", name, exc)
        return f"Tool execution error ({name}): {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Provider 1: Groq (OpenAI-compatible REST API with tools + SSE streaming)
# ──────────────────────────────────────────────────────────────────────────────
def _openai_tools_schema() -> list[dict[str, Any]]:
    return [convert_to_openai_tool(t) for t in AVAILABLE_TOOLS]


async def _run_groq_with_tools(
    system_prompt: str,
    question: str,
    history: list[dict[str, str]],
    meta: RagStreamMetadata,
) -> tuple[list[dict[str, Any]], str]:
    api_key = settings.effective_groq_api_key
    model = settings.llm_model or "llama-3.3-70b-versatile"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for item in history[-6:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question})

    # Step 1: Non-streaming call with tools so the LLM decides if DB queries are needed
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "tools": _openai_tools_schema(),
        "tool_choice": "auto",
        "temperature": 0.1,
        "max_tokens": 2048,
    }

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(GROQ_API_URL, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Groq API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()

    choice = data["choices"][0]["message"]
    tool_calls = choice.get("tool_calls") or []

    meta.provider = "groq"
    meta.model = model

    if tool_calls:
        messages.append(
            {
                "role": "assistant",
                "content": choice.get("content") or "",
                "tool_calls": tool_calls,
            }
        )
        for tc in tool_calls:
            fn = tc.get("function") or {}
            fn_name = fn.get("name", "")
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                args = {}
            result = _execute_tool(fn_name, args)
            if fn_name and fn_name not in meta.tools_executed:
                meta.tools_executed.append(fn_name)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", fn_name),
                    "content": result,
                }
            )
        return messages, ""

    # No tool calls needed: we already have the real LLM answer from Groq
    return messages, (choice.get("content") or "")


async def _stream_groq_messages(
    messages: list[dict[str, Any]],
    model: str,
) -> AsyncIterator[str]:
    api_key = settings.effective_groq_api_key
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 2048,
        "stream": True,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream("POST", GROQ_API_URL, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                body = await resp.aread()
                raise RuntimeError(
                    f"Groq stream error {resp.status_code}: {body.decode('utf-8', 'replace')[:300]}"
                )
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    break
                try:
                    event = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                delta = event.get("choices", [{}])[0].get("delta", {})
                token = delta.get("content")
                if token:
                    yield token


# ──────────────────────────────────────────────────────────────────────────────
# Provider 2: Google Gemini (langchain-google-genai)
# ──────────────────────────────────────────────────────────────────────────────
def _get_gemini_llm(streaming: bool):
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.effective_gemini_api_key,
        streaming=streaming,
        temperature=0.1,
        max_tokens=2048,
    )


async def _run_gemini_with_tools(
    system_prompt: str,
    question: str,
    history: list[dict[str, str]],
    meta: RagStreamMetadata,
) -> tuple[list[Any], str]:
    messages: list[Any] = [SystemMessage(content=system_prompt)]
    for item in history[-6:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role == "user" and content:
            messages.append(HumanMessage(content=content))
        elif role == "assistant" and content:
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=question))

    tool_llm = _get_gemini_llm(streaming=False).bind_tools(AVAILABLE_TOOLS)
    first_response: AIMessage = await tool_llm.ainvoke(messages)

    meta.provider = "gemini"
    meta.model = settings.gemini_model

    if first_response.tool_calls:
        messages.append(first_response)
        for call in first_response.tool_calls:
            fn_name = call["name"]
            result = _execute_tool(fn_name, call.get("args") or {})
            if fn_name and fn_name not in meta.tools_executed:
                meta.tools_executed.append(fn_name)
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))
        return messages, ""

    content = first_response.content
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    return messages, str(content or "")


async def _stream_gemini_messages(messages: list[Any]) -> AsyncIterator[str]:
    final_llm = _get_gemini_llm(streaming=True)
    async for chunk in final_llm.astream(messages):
        if chunk.content:
            if isinstance(chunk.content, list):
                text = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in chunk.content
                )
                if text:
                    yield text
            else:
                yield str(chunk.content)


# ──────────────────────────────────────────────────────────────────────────────
# Public Entrypoints
# ──────────────────────────────────────────────────────────────────────────────
async def prepare_rag_stream(
    question: str,
    history: list[dict[str, str]] | None = None,
    user_location: dict[str, float] | None = None,
) -> tuple[AsyncIterator[str], RagStreamMetadata]:
    """
    Retrieve vector context and run tool-calling decision BEFORE returning
    the streaming iterator so callers can attach accurate response headers.
    """
    meta = RagStreamMetadata()
    chat_history = history or []

    # Step 1: Vector similarity retrieval (best-effort if store is empty/unavailable)
    try:
        docs = retrieve_documents(question, k=settings.rag_top_k)
    except Exception as exc:
        logger.warning("Vector retrieval failed: %s", exc)
        docs = []

    context, sources = _format_docs_context(docs)
    meta.rag_sources = sources

    location_block = ""
    if user_location and "lat" in user_location and "lng" in user_location:
        lat = user_location["lat"]
        lng = user_location["lng"]
        location_block = (
            f"\n\nUser GPS Location (shared with permission): lat={lat:.5f}, lng={lng:.5f}\n"
            "If the user asks about their current location, nearby risks, 'my area', "
            "'here', or general safety, call get_hazard_by_coordinates(lat, lng) to "
            "check the nearest monitored hazard zone(s) in the live database. Always "
            "mention how far away the nearest monitored zone is in km."
        )
    else:
        location_block = (
            "\n\nUser GPS Location: NOT shared.\n"
            "If the user asks about hazards at their current location, do NOT ask them "
            "to manually type latitude/longitude coordinates. Briefly explain that "
            "location access is off and ask them to allow location access when prompted "
            "(or name their city/district/state) so you can check live hazards."
        )

    system_prompt = f"{SYSTEM_PROMPT}{location_block}\n\nDocument context:\n{context}"

    providers = _provider_order()
    if not providers:
        async def _no_key_error() -> AsyncIterator[str]:
            yield (
                "⚠️ **No LLM API key configured.** Set a valid `GROQ_API_KEY` "
                "(starting with `gsk_`) or `GEMINI_API_KEY` in `backend-main/.env` "
                "and restart the backend server."
            )
        return _no_key_error(), meta

    errors: list[str] = []
    for provider in providers:
        try:
            if provider == "groq":
                messages, direct_answer = await _run_groq_with_tools(
                    system_prompt, question, chat_history, meta
                )
                if direct_answer:
                    async def _yield_direct(text: str = direct_answer) -> AsyncIterator[str]:
                        yield text
                    return _yield_direct(), meta

                model = meta.model
                return _stream_groq_messages(messages, model), meta

            if provider == "gemini":
                messages, direct_answer = await _run_gemini_with_tools(
                    system_prompt, question, chat_history, meta
                )
                if direct_answer:
                    async def _yield_gemini_direct(text: str = direct_answer) -> AsyncIterator[str]:
                        yield text
                    return _yield_gemini_direct(), meta

                return _stream_gemini_messages(messages), meta

        except Exception as exc:
            logger.error("LLM provider '%s' failed: %s", provider, exc)
            errors.append(f"{provider}: {exc}")
            meta.tools_executed = []

    err_summary = "; ".join(errors)

    async def _provider_failed() -> AsyncIterator[str]:
        yield f"⚠️ **Real LLM API call failed.** ({err_summary})"

    return _provider_failed(), meta


async def stream_rag_answer(
    question: str,
    history: list[dict[str, str]] | None = None,
) -> AsyncIterator[str]:
    """Convenience wrapper that yields tokens directly."""
    stream, _ = await prepare_rag_stream(question, history=history)
    async for token in stream:
        yield token
