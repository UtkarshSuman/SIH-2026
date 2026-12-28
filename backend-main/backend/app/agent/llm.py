"""
app/agent/llm.py — Lightweight direct REST LLM client (zero LangChain).

Supports:
  1. Groq (OpenAI-compatible /openai/v1/chat/completions with tool calling)
  2. Google Gemini (v1beta generateContent with functionDeclarations)

Both providers share the same OpenAI-style message/tool-call representation
so the LangGraph `agent` node can fail over seamlessly mid-conversation.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_HTTP_TIMEOUT = 45.0


@dataclass
class LLMResponse:
    provider: str
    model: str
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def get_provider_order() -> list[str]:
    """Return available real LLM providers in priority order."""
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


# ──────────────────────────────────────────────────────────────────────────────
# Groq (OpenAI-compatible REST API)
# ──────────────────────────────────────────────────────────────────────────────
async def _call_groq(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> LLMResponse:
    api_key = settings.effective_groq_api_key
    models_to_try = [settings.llm_model]
    if "openai/gpt-oss-20b" not in models_to_try:
        models_to_try.append("openai/gpt-oss-20b")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    last_err = ""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for model in models_to_try:
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": 0.2,
            }
            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"
            resp = await client.post(GROQ_API_URL, headers=headers, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                break
            last_err = f"Groq API error {resp.status_code}: {resp.text[:350]}"
            if resp.status_code != 429:
                raise RuntimeError(last_err)
            logger.warning("Groq model '%s' hit 429 rate limit, trying fallback...", model)
        else:
            raise RuntimeError(last_err)

    msg = (data.get("choices") or [{}])[0].get("message") or {}
    raw_calls = msg.get("tool_calls") or []
    tool_calls: list[dict[str, Any]] = []
    for idx, tc in enumerate(raw_calls):
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except Exception:
            args = {}
        tool_calls.append(
            {
                "id": tc.get("id") or f"call_{idx}",
                "name": fn.get("name") or "",
                "args": args,
            }
        )

    return LLMResponse(
        provider="groq",
        model=model,
        content=(msg.get("content") or "").strip(),
        tool_calls=tool_calls,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Google Gemini (v1beta REST API with function calling)
# ──────────────────────────────────────────────────────────────────────────────
def _to_gemini_tools(openai_tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    declarations: list[dict[str, Any]] = []
    for t in openai_tools:
        fn = t.get("function") or {}
        params = fn.get("parameters") or {"type": "object", "properties": {}}
        declarations.append(
            {
                "name": fn.get("name", ""),
                "description": fn.get("description", ""),
                "parameters": params,
            }
        )
    return [{"functionDeclarations": declarations}] if declarations else []


def _to_gemini_contents(
    messages: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    system_parts: list[str] = []
    contents: list[dict[str, Any]] = []
    id_to_name: dict[str, str] = {}

    for m in messages:
        role = m.get("role")
        if role == "system":
            if m.get("content"):
                system_parts.append(str(m["content"]))
            continue

        if role == "user":
            contents.append(
                {"role": "user", "parts": [{"text": str(m.get("content") or "")}]}
            )
            continue

        if role == "assistant":
            parts: list[dict[str, Any]] = []
            if m.get("content"):
                parts.append({"text": str(m["content"])})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                name = fn.get("name") or ""
                if tc.get("id"):
                    id_to_name[tc["id"]] = name
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    args = {}
                parts.append({"functionCall": {"name": name, "args": args}})
            if parts:
                contents.append({"role": "model", "parts": parts})
            continue

        if role == "tool":
            name = m.get("name") or id_to_name.get(m.get("tool_call_id", ""), "tool")
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {
                            "functionResponse": {
                                "name": name,
                                "response": {"result": str(m.get("content") or "")},
                            }
                        }
                    ],
                }
            )

    system_inst = (
        {"parts": [{"text": "\n\n".join(system_parts)}]} if system_parts else None
    )
    return system_inst, contents


async def _call_gemini(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> LLMResponse:
    api_key = settings.effective_gemini_api_key
    model = settings.gemini_model
    url = f"{GEMINI_BASE_URL}/{model}:generateContent?key={api_key}"

    system_inst, contents = _to_gemini_contents(messages)
    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": 0.2},
    }
    if system_inst:
        payload["systemInstruction"] = system_inst
    gemini_tools = _to_gemini_tools(tools)
    if gemini_tools:
        payload["tools"] = gemini_tools

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API error {resp.status_code}: {resp.text[:350]}")
        data = resp.json()

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []

    text_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    for idx, part in enumerate(parts):
        if "text" in part and part["text"]:
            text_chunks.append(str(part["text"]))
        if "functionCall" in part:
            fc = part["functionCall"] or {}
            tool_calls.append(
                {
                    "id": f"gemini_call_{idx}_{fc.get('name', 'tool')}",
                    "name": fc.get("name") or "",
                    "args": fc.get("args") or {},
                }
            )

    return LLMResponse(
        provider="gemini",
        model=model,
        content="\n".join(text_chunks).strip(),
        tool_calls=tool_calls,
    )


async def call_llm_with_failover(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> LLMResponse:
    """Try configured real LLM providers in order and fail over automatically."""
    providers = get_provider_order()
    if not providers:
        raise RuntimeError(
            "No LLM API key configured. Set GROQ_API_KEY (gsk_...) or GEMINI_API_KEY."
        )

    errors: list[str] = []
    for provider in providers:
        try:
            if provider == "groq":
                return await _call_groq(messages, tools)
            if provider == "gemini":
                return await _call_gemini(messages, tools)
        except Exception as exc:
            logger.error("LLM provider '%s' failed: %s", provider, exc)
            errors.append(f"{provider}: {exc}")

    raise RuntimeError("; ".join(errors))
