"""
app/rag/db.py — Database access helpers for RAG tools.

Provides:
  1. `sb_get(table, params)` — Supabase PostgREST API over HTTPS/443 (always
     reachable from Render's IPv4-only network and ISP-restricted environments).
  2. `get_pg_connection()` — Direct psycopg2 connection fallback.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
import psycopg2
from dotenv import load_dotenv

# Mirror backend/database.py's env-loading logic so this works whether you
# run uvicorn from backend/ or from backend-main/.
_here = Path(__file__).resolve()
for _candidate in [
    _here.parents[3] / ".env",          # backend-main/.env
    _here.parents[3] / ".env.local",
    _here.parents[4] / ".env",          # sih-main/.env
]:
    if _candidate.exists():
        load_dotenv(_candidate, override=False)


def sb_get(table: str, params: dict[str, str] | None = None, timeout: float = 10.0) -> list[dict[str, Any]]:
    """Query a Supabase table via PostgREST (HTTPS/443)."""
    sb_url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    sb_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    if not sb_url or not sb_key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_ANON_KEY) are not set."
        )
    headers = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
        "Accept": "application/json",
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(f"{sb_url}/rest/v1/{table}", headers=headers, params=params or {})
        if resp.status_code != 200:
            raise RuntimeError(
                f"Supabase REST query on '{table}' failed ({resp.status_code}): {resp.text[:300]}"
            )
        data = resp.json()
        return data if isinstance(data, list) else []


def get_pg_connection():
    """Return a new psycopg2 connection.  Caller is responsible for closing it."""
    url = os.getenv("DB_URL") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "No database URL found. Set DB_URL or DATABASE_URL in your .env file."
        )
    return psycopg2.connect(
        url,
        connect_timeout=8,
        sslmode=os.getenv("DB_SSLMODE", "require"),
    )
