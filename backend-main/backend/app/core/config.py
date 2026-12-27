"""
app/core/config.py — Pydantic v2 Settings for the entire backend.

All values are loaded from environment variables / .env file.
Every component imports `settings` from here — no scattered os.getenv() calls.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from dotenv import dotenv_values

# Resolve the .env file relative to this package's root (backend-main/ directory)
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
_ENV_LOCAL = Path(__file__).resolve().parents[3] / ".env.local"


def _is_placeholder(val: str | None) -> bool:
    if not val:
        return True
    v = val.strip().lower()
    return (
        not v
        or "your-" in v
        or "placeholder" in v
        or "fake" in v
        or v.startswith("example")
    )


def _fallback_env_value(key: str) -> str:
    """If the active settings value is missing/placeholder, check .env and .env.local."""
    for path in (_ENV_FILE, _ENV_LOCAL):
        if path.exists():
            vals = dotenv_values(path)
            candidate = vals.get(key)
            if candidate and not _is_placeholder(candidate):
                return candidate.strip()
    return ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(_ENV_FILE), str(_ENV_LOCAL)],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────────────────────
    db_url: str = ""            # DB_URL in .env
    database_url: str = ""      # DATABASE_URL fallback

    @property
    def pg_url(self) -> str:
        """Returns the first non-empty DB URL available."""
        return self.db_url or self.database_url

    # ── LLM — Gemini ──────────────────────────────────────────────────────────
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # ── LLM — Groq (OpenAI-compatible REST API) ───────────────────────────────
    groq_api_key: str = ""
    llm_model: str = "llama-3.3-70b-versatile"

    @property
    def effective_groq_api_key(self) -> str:
        if not _is_placeholder(self.groq_api_key):
            return self.groq_api_key.strip()
        return _fallback_env_value("GROQ_API_KEY")

    @property
    def effective_gemini_api_key(self) -> str:
        if not _is_placeholder(self.gemini_api_key):
            return self.gemini_api_key.strip()
        return _fallback_env_value("GEMINI_API_KEY")

    # ── Embeddings — local HuggingFace (no cost, no rate limit) ──────────────
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # ── Vector Store — local ChromaDB or Supabase pgvector ───────────────────
    vector_store_type: str = "chromadb"   # "chromadb" | "supabase" | "pgvector"
    chroma_path: str = "./chroma_db"
    chroma_collection: str = "rescue_arc_docs"

    # ── RAG chunking ──────────────────────────────────────────────────────────
    rag_chunk_size: int = 1000
    rag_chunk_overlap: int = 150
    rag_top_k: int = 4

    # ── Internal auth ─────────────────────────────────────────────────────────
    internal_api_key: str = "dev-key"


settings = Settings()