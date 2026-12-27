"""
app/rag/embeddings.py — Lightweight API-based embeddings (zero PyTorch / local ML).

Uses Google Gemini's REST Embeddings API via httpx so the backend stays well
under Render's 512 MB RAM limit with instant cold starts.

Requests 384-dimensional vectors to stay compatible with the existing
Supabase pgvector `rag_documents.embedding vector(384)` column.

Falls back cleanly if no valid GEMINI_API_KEY is configured (raising a clear
RuntimeError that retriever/chain handle gracefully as best-effort).
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_DEFAULT_GEMINI_EMBED_MODEL = "text-embedding-004"
_EMBED_DIM = 384
_TIMEOUT_SECONDS = 15.0

_embeddings: GeminiRESTEmbeddings | None = None


def _resolve_model_name(raw_model: str) -> str:
    """Ignore legacy sentence-transformers model names left in old .env files."""
    name = (raw_model or "").strip()
    if not name or name.startswith("sentence-transformers/"):
        return _DEFAULT_GEMINI_EMBED_MODEL
    if name.startswith("models/"):
        return name[len("models/") :]
    return name


class GeminiRESTEmbeddings:
    """Minimal LangChain-compatible embeddings client over Gemini REST API."""

    def __init__(self, api_key: str, model: str = _DEFAULT_GEMINI_EMBED_MODEL, dim: int = _EMBED_DIM):
        self.api_key = api_key
        self.model = _resolve_model_name(model)
        self.dim = dim

    def _endpoint(self, action: str) -> str:
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:{action}?key={self.api_key}"
        )

    def embed_query(self, text: str) -> list[float]:
        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not configured — cannot generate query embeddings."
            )
        payload: dict[str, Any] = {
            "model": f"models/{self.model}",
            "content": {"parts": [{"text": text}]},
            "outputDimensionality": self.dim,
        }
        with httpx.Client(timeout=_TIMEOUT_SECONDS) as client:
            resp = client.post(self._endpoint("embedContent"), json=payload)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Gemini embedContent failed ({resp.status_code}): {resp.text[:300]}"
                )
            data = resp.json()
        values = data.get("embedding", {}).get("values")
        if not values:
            raise RuntimeError("Gemini embedContent returned an empty embedding vector.")
        return values

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not configured — cannot generate document embeddings."
            )
        # Batch requests in chunks of 50 to respect API payload limits
        all_vectors: list[list[float]] = []
        batch_size = 50
        with httpx.Client(timeout=_TIMEOUT_SECONDS) as client:
            for i in range(0, len(texts), batch_size):
                batch = texts[i : i + batch_size]
                requests_payload = [
                    {
                        "model": f"models/{self.model}",
                        "content": {"parts": [{"text": t}]},
                        "outputDimensionality": self.dim,
                    }
                    for t in batch
                ]
                resp = client.post(
                    self._endpoint("batchEmbedContents"),
                    json={"requests": requests_payload},
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"Gemini batchEmbedContents failed ({resp.status_code}): {resp.text[:300]}"
                    )
                data = resp.json()
                embeddings = data.get("embeddings") or []
                if len(embeddings) != len(batch):
                    raise RuntimeError(
                        f"Gemini batchEmbedContents returned {len(embeddings)} vectors for {len(batch)} texts."
                    )
                for item in embeddings:
                    all_vectors.append(item.get("values") or [])
        return all_vectors


def get_embeddings() -> GeminiRESTEmbeddings:
    """Singleton — reuses one lightweight client per process."""
    global _embeddings
    if _embeddings is None:
        _embeddings = GeminiRESTEmbeddings(
            api_key=settings.effective_gemini_api_key,
            model=settings.embedding_model,
            dim=_EMBED_DIM,
        )
    return _embeddings
