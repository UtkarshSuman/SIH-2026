"""
app/rag/vector_store.py — Vector store supporting both local ChromaDB and Supabase (pgvector).

Configurations (via .env):
  VECTOR_STORE_TYPE=chromadb   — Local ChromaDB SQLite file (default, no DB setup required)
  VECTOR_STORE_TYPE=supabase   — Supabase cloud PostgreSQL with pgvector extension

Supabase pgvector mode requires:
  - Supabase DB connection via DB_URL / DATABASE_URL
  - Vector extension enabled: 'CREATE EXTENSION IF NOT EXISTS vector;' (auto-initialized)
  - Table 'rag_documents' (auto-initialized)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import math
import re
import uuid
from typing import Any

from app.core.config import settings
from app.rag.db import sb_delete, sb_get, sb_post
from app.rag.embeddings import get_embeddings

logger = logging.getLogger(__name__)


@dataclass
class Document:
    """Lightweight replacement for langchain_core.documents.Document."""

    page_content: str
    metadata: dict[str, Any] = field(default_factory=dict)


_chroma_store = None
_supabase_store = None

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "what",
    "when", "where", "which", "who", "why", "with", "me", "my",
}


def _tokenize(text: str) -> set[str]:
    return {
        tok for tok in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(tok) > 1 and tok not in _STOPWORDS
    }


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _parse_embedding(raw: Any) -> list[float] | None:
    if isinstance(raw, list) and raw:
        try:
            return [float(v) for v in raw]
        except Exception:
            return None
    if isinstance(raw, str) and raw.startswith("["):
        try:
            parsed = json.loads(raw)
            return [float(v) for v in parsed] if isinstance(parsed, list) else None
        except Exception:
            return None
    return None


# ──────────────────────────────────────────────────────────────────────────────
# Supabase REST Store (HTTPS/443 — vector search + keyword fallback)
# ──────────────────────────────────────────────────────────────────────────────
class SupabaseRetriever:
    """Lightweight retriever wrapper for SupabaseVectorStore."""

    def __init__(self, store: SupabaseVectorStore, k: int = 4):
        self.store = store
        self.k = k

    def invoke(self, input: str, **kwargs: Any) -> list[Document]:
        return self.store.similarity_search(input, k=self.k)

    async def ainvoke(self, input: str, **kwargs: Any) -> list[Document]:
        return self.store.similarity_search(input, k=self.k)


class SupabaseVectorStore:
    """
    Supabase PostgREST-backed document store (HTTPS/443 — works on Render IPv4).
    - Generates embeddings via Gemini REST API when available.
    - Cleanly falls back to storing chunks without embeddings and ranking via
      keyword overlap if no embedding-enabled Gemini key is configured.
    """

    def add_texts(self, texts: list[str], metadatas: list[dict] | None = None) -> list[str]:
        if not texts:
            return []

        ids = [str(uuid.uuid4()) for _ in texts]
        metas = metadatas or [{}] * len(texts)

        vectors: list[list[float] | None] = [None] * len(texts)
        try:
            emb = get_embeddings().embed_documents(texts)
            if len(emb) == len(texts):
                vectors = emb
        except Exception as exc:
            logger.warning(
                "Embeddings unavailable during ingest (%s) — storing chunks for keyword search.",
                exc,
            )

        rows: list[dict[str, Any]] = []
        for doc_id, text, meta, vec in zip(ids, texts, metas, vectors):
            row: dict[str, Any] = {
                "id": doc_id,
                "content": text,
                "metadata": meta,
            }
            if vec is not None:
                row["embedding"] = vec
            rows.append(row)

        # Insert in batches of 50 to keep payloads small
        for i in range(0, len(rows), 50):
            sb_post("rag_documents", rows[i : i + 50])
        return ids

    def similarity_search(self, query: str, k: int = 4) -> list[Document]:
        try:
            rows = sb_get(
                "rag_documents",
                {"select": "content,metadata,embedding", "limit": "500"},
            )
        except Exception as exc:
            logger.warning("Supabase rag_documents lookup failed: %s", exc)
            return []

        if not rows:
            return []

        query_vec: list[float] | None = None
        try:
            query_vec = get_embeddings().embed_query(query)
        except Exception:
            query_vec = None

        q_tokens = _tokenize(query)
        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            content = str(r.get("content") or "")
            meta = r.get("metadata") if isinstance(r.get("metadata"), dict) else {}
            vec = _parse_embedding(r.get("embedding"))

            if query_vec is not None and vec is not None and len(vec) == len(query_vec):
                score = _cosine_similarity(query_vec, vec)
            else:
                doc_tokens = _tokenize(f"{meta.get('title', '')} {content}")
                overlap = len(q_tokens & doc_tokens)
                score = (overlap / max(1, len(q_tokens))) if overlap > 0 else 0.0

            if score > 0:
                scored.append((score, {"content": content, "metadata": meta}))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            Document(page_content=item["content"], metadata=item["metadata"])
            for _, item in scored[:k]
        ]

    def delete_document(self, doc_id: str, title: str | None = None) -> int:
        deleted = 0
        try:
            res = sb_delete("rag_documents", {"metadata->>doc_id": f"eq.{doc_id}"})
            deleted = len(res)
            if deleted == 0 and title:
                res = sb_delete("rag_documents", {"metadata->>title": f"eq.{title}"})
                deleted = len(res)
        except Exception as exc:
            logger.error("Error deleting document from Supabase REST: %s", exc)
        return deleted

    def as_retriever(self, search_type: str = "similarity", search_kwargs: dict | None = None) -> SupabaseRetriever:
        kwargs = search_kwargs or {}
        k = kwargs.get("k", settings.rag_top_k)
        return SupabaseRetriever(store=self, k=k)


# ──────────────────────────────────────────────────────────────────────────────
# Vector Store Accessor
# ──────────────────────────────────────────────────────────────────────────────
def get_vector_store():
    """
    Returns the configured vector store:
    - If VECTOR_STORE_TYPE is 'supabase' or 'pgvector' -> SupabaseVectorStore
    - Otherwise -> Local ChromaDB store
    """
    global _chroma_store, _supabase_store

    store_type = settings.vector_store_type.strip().lower()

    if store_type in ("supabase", "pgvector"):
        if _supabase_store is None:
            _supabase_store = SupabaseVectorStore()
        return _supabase_store

    # Default to ChromaDB
    if _chroma_store is None:
        from langchain_chroma import Chroma

        _chroma_store = Chroma(
            collection_name=settings.chroma_collection,
            embedding_function=get_embeddings(),
            persist_directory=settings.chroma_path,
        )
    return _chroma_store


def delete_document_chunks(doc_id: str, title: str | None = None) -> int:
    """Remove all vector chunks belonging to a document from the active store."""
    store = get_vector_store()
    if isinstance(store, SupabaseVectorStore):
        return store.delete_document(doc_id, title=title)

    # ChromaDB deletion via metadata filter
    try:
        existing = store.get(where={"doc_id": doc_id})
        ids = existing.get("ids") or []
        if not ids and title:
            existing = store.get(where={"title": title})
            ids = existing.get("ids") or []
        if ids:
            store.delete(ids=ids)
        return len(ids)
    except Exception as exc:
        logger.error(f"Error deleting document chunks from ChromaDB: {exc}")
        return 0


def reset_store() -> None:
    """Force re-initialization (e.g. for testing)."""
    global _chroma_store, _supabase_store
    _chroma_store = None
    _supabase_store = None