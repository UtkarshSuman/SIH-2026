"""
app/api/routes/rag.py — FastAPI routes for the RAG chatbot system.

Endpoints:
  POST   /api/v1/rag/chat                — SSE streaming answer (retrieve + tool call + real LLM)
  POST   /api/v1/rag/ingest              — Ingest text document into vector store
  POST   /api/v1/rag/ingest-file         — Ingest PDF / .txt / .md file upload
  GET    /api/v1/rag/documents           — List all ingested documents
  DELETE /api/v1/rag/documents/{doc_id}  — Delete a document and its vector chunks
  GET    /api/v1/rag/status              — RAG system status (provider, vector store, doc count)
  GET    /api/v1/rag/db-context          — Live DB dump for a region (debug/inspection)

All routes require the X-API-Key header (set INTERNAL_API_KEY in .env).
Heavy ML/vector dependencies are imported lazily inside handlers to ensure instant server startup on Render.
"""
from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, UploadFile, File, Query, HTTPException, Header
from fastapi.responses import StreamingResponse

from app.api.deps import verify_api_key
from app.core.config import settings
from app.rag.db import sb_delete, sb_get, sb_post
from app.schemas.rag import (
    ChatRequest,
    IngestRequest,
    IngestResponse,
    DocumentListResponse,
    DocumentRecord,
    DBContextResponse,
)

router = APIRouter(dependencies=[Depends(verify_api_key)])


# ──────────────────────────────────────────────────────────────────────────────
# GET /rag/status — health & configuration info (no secrets exposed)
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/rag/status")
async def rag_status():
    doc_count = 0
    try:
        rows = sb_get("rag_document_log", {"select": "id"})
        doc_count = len(rows)
    except Exception:
        doc_count = 0

    return {
        "ok": True,
        "vectorStore": settings.vector_store_type,
        "embeddingModel": settings.embedding_model,
        "documentsCount": doc_count,
        "providers": {
            "groq": bool(settings.effective_groq_api_key and settings.effective_groq_api_key.startswith("gsk_")),
            "gemini": bool(settings.effective_gemini_api_key),
        },
        "models": {
            "groq": settings.llm_model,
            "gemini": settings.gemini_model,
        },
    }


# ──────────────────────────────────────────────────────────────────────────────
# POST /rag/chat — SSE streaming
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/rag/chat")
async def rag_chat(
    req: ChatRequest,
    x_stream_mode: str = Header(default="plain"),
):
    """
    Stream a real LLM-generated multi-step LangGraph agent response.

    - If header `X-Stream-Mode: events` is set: emits live structured SSE
      events (`trace`, `meta`, `token`, `done`) for the reasoning-trace UI.
    - Otherwise: streams plain text chunks with metadata headers (backward compatible).
    """
    history = [m.model_dump() for m in req.history] if req.history else []
    user_location = req.user_location.model_dump() if req.user_location else None

    if x_stream_mode.strip().lower() == "events":
        from app.agent.graph import stream_agent_sse

        return StreamingResponse(
            stream_agent_sse(
                req.message,
                history=history,
                user_location=user_location,
                session_id=req.session_id,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Stream-Mode": "events",
            },
        )

    from app.agent import prepare_agent_stream

    token_stream, meta = await prepare_agent_stream(
        req.message, history=history, user_location=user_location
    )

    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Tools-Executed": ",".join(meta.tools_executed),
        "X-Rag-Sources": ",".join(meta.rag_sources),
        "X-LLM-Provider": meta.provider,
        "X-LLM-Model": meta.model,
        "X-Agent-Intent": meta.intent,
    }

    async def _event_stream():
        async for token in token_stream:
            yield token

    return StreamingResponse(_event_stream(), media_type="text/event-stream", headers=headers)


# ──────────────────────────────────────────────────────────────────────────────
# POST /rag/ingest — text paste
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/rag/ingest", response_model=IngestResponse)
async def rag_ingest(req: IngestRequest):
    """Ingest a pasted text document into the vector/keyword store."""
    from app.rag.retriever import ingest_text

    if not req.content.strip():
        return IngestResponse(success=False, chunksCreated=0, title=req.title, error="content is empty")

    doc_id = str(uuid.uuid4())
    try:
        chunk_count = ingest_text(
            req.content,
            metadata={"doc_id": doc_id, "title": req.title, "sourceType": req.sourceType},
        )
    except Exception as exc:
        return IngestResponse(
            success=False,
            chunksCreated=0,
            title=req.title,
            error=f"Ingest error: {exc}",
        )

    _log_document(doc_id=doc_id, title=req.title, source_type=req.sourceType, chunk_count=chunk_count)
    return IngestResponse(success=True, chunksCreated=chunk_count, title=req.title)


# ──────────────────────────────────────────────────────────────────────────────
# POST /rag/ingest-file — file upload (PDF, txt, md)
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/rag/ingest-file", response_model=IngestResponse)
async def rag_ingest_file(file: UploadFile = File(...)):
    """
    Upload a PDF, .txt, or .md file and ingest its text into the vector/keyword store.
    """
    from app.rag.retriever import ingest_file

    file_bytes = await file.read()
    filename = file.filename or "upload"
    title = filename.rsplit(".", 1)[0]  # strip extension for display
    doc_id = str(uuid.uuid4())

    try:
        chunk_count = ingest_file(
            file_bytes,
            filename=filename,
            metadata={"doc_id": doc_id, "title": title, "sourceType": "file", "filename": filename},
        )
    except Exception as exc:
        return IngestResponse(success=False, chunksCreated=0, title=title, error=str(exc))

    _log_document(doc_id=doc_id, title=title, source_type="file", chunk_count=chunk_count)
    return IngestResponse(success=True, chunksCreated=chunk_count, title=title)


# ──────────────────────────────────────────────────────────────────────────────
# GET /rag/documents — admin: list ingested docs
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/rag/documents", response_model=DocumentListResponse)
async def list_rag_documents():
    """List all documents ingested into Supabase (admin dashboard)."""
    try:
        docs = sb_get(
            "rag_document_log",
            {"select": "id,title,source_type,chunk_count,ingested_at", "order": "ingested_at.desc"},
        )
        records = [
            DocumentRecord(
                id=str(d.get("id") or ""),
                title=str(d.get("title") or "Untitled"),
                sourceType=str(d.get("source_type") or "text"),
                chunkCount=int(d.get("chunk_count") or 0),
                ingestedAt=str(d.get("ingested_at") or ""),
            )
            for d in docs
        ]
        return DocumentListResponse(documents=records, total=len(records))
    except Exception:
        return DocumentListResponse(documents=[], total=0)


# ──────────────────────────────────────────────────────────────────────────────
# DELETE /rag/documents/{doc_id} — admin: delete doc & vectors
# ──────────────────────────────────────────────────────────────────────────────
@router.delete("/rag/documents/{doc_id}")
async def delete_rag_document(doc_id: str):
    """Delete a document log record and its chunks from Supabase REST."""
    from app.rag.vector_store import delete_document_chunks

    title = None
    try:
        existing = sb_get(
            "rag_document_log",
            {"select": "id,title", "id": f"eq.{doc_id}", "limit": "1"},
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Document not found")
        title = existing[0].get("title")
        sb_delete("rag_document_log", {"id": f"eq.{doc_id}"})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    chunks_deleted = delete_document_chunks(doc_id, title=title)
    return {"success": True, "id": doc_id, "chunksDeleted": chunks_deleted}


# ──────────────────────────────────────────────────────────────────────────────
# GET /rag/db-context — live DB dump for debugging / inspection
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/rag/db-context", response_model=DBContextResponse)
async def rag_db_context(region: str = Query(default="", description="Region slug to filter (empty = all)")):
    """
    Returns a live snapshot of hazard zone counts and top RED-zone habitations
    from the PostGIS database.  Useful for testing tool connectivity.
    """
    from app.rag.db import get_pg_connection

    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()

        # Zone counts from the live Zone table (written by the hazard pipeline)
        if region:
            cur.execute(
                """
                SELECT
                  COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE) AS red,
                  COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'YELLOW') AS yellow,
                  COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'GREEN' OR z."zoneColor" IS NULL) AS green
                FROM "Zone" z
                WHERE z."state" ILIKE %s
                   OR z."district" ILIKE %s
                   OR z."name" ILIKE %s
                   OR z."zoneId" ILIKE %s
                """,
                (f"%{region}%", f"%{region}%", f"%{region}%", f"%{region}%"),
            )
        else:
            cur.execute(
                """
                SELECT
                  COUNT(*) FILTER (WHERE UPPER("zoneColor"::text) = 'RED' OR "isRedZone" = TRUE) AS red,
                  COUNT(*) FILTER (WHERE UPPER("zoneColor"::text) = 'YELLOW') AS yellow,
                  COUNT(*) FILTER (WHERE UPPER("zoneColor"::text) = 'GREEN' OR "zoneColor" IS NULL) AS green
                FROM "Zone"
                """
            )
        counts = cur.fetchone()
        red_count, yellow_count, green_count = (counts or (0, 0, 0))

        # Top 10 red zones
        if region:
            cur.execute(
                """
                SELECT z."name", z."population", z."state"
                FROM "Zone" z
                WHERE (UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE)
                  AND (
                    z."state" ILIKE %s
                    OR z."district" ILIKE %s
                    OR z."name" ILIKE %s
                    OR z."zoneId" ILIKE %s
                  )
                ORDER BY z."worstScore" DESC NULLS LAST LIMIT 10
                """,
                (f"%{region}%", f"%{region}%", f"%{region}%", f"%{region}%"),
            )
        else:
            cur.execute(
                """
                SELECT z."name", z."population", z."state"
                FROM "Zone" z
                WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE
                ORDER BY z."worstScore" DESC NULLS LAST LIMIT 10
                """
            )
        top_red = [
            {"name": r[0], "evacuees": r[1], "region": r[2]}
            for r in cur.fetchall()
        ]

        # All states present in Zone
        cur.execute('SELECT DISTINCT "state" FROM "Zone" ORDER BY "state";')
        regions_available = [r[0] for r in cur.fetchall()]

        return DBContextResponse(
            region=region or None,
            red_count=red_count,
            yellow_count=yellow_count,
            green_count=green_count,
            top_red_zones=top_red,
            regions_available=regions_available,
        )
    except Exception as exc:
        return DBContextResponse(
            region=region or None,
            red_count=0, yellow_count=0, green_count=0,
            top_red_zones=[{"error": str(exc)}],
            regions_available=[],
        )
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# GET /rag/observability — admin: session & request observability from Supabase
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/rag/observability")
async def rag_observability(limit: int = Query(default=200, ge=10, le=1000)):
    """Return aggregated session-level and request-level agent telemetry."""
    from app.agent.telemetry import get_observability_summary

    return get_observability_summary(limit=limit)


# ──────────────────────────────────────────────────────────────────────────────
# GET /rag/evals — admin: historical agent & LLM evaluation runs
# ──────────────────────────────────────────────────────────────────────────────
@router.get("/rag/evals")
async def rag_evals(limit: int = Query(default=20, ge=1, le=100)):
    """Return historical evaluation runs stored permanently in Supabase."""
    from app.agent.telemetry import list_eval_runs

    return list_eval_runs(limit=limit)


# ──────────────────────────────────────────────────────────────────────────────
# POST /rag/evals/run — admin: execute offline/live eval & persist to Supabase
# ──────────────────────────────────────────────────────────────────────────────
@router.post("/rag/evals/run")
async def rag_evals_run(mode: str = Query(default="offline")):
    """Run the offline or live evaluation suite and save results permanently."""
    from app.agent.telemetry import run_and_persist_eval

    try:
        return await run_and_persist_eval(mode=mode)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "mode": mode, "report": None}


# ──────────────────────────────────────────────────────────────────────────────
# Private helpers
# ──────────────────────────────────────────────────────────────────────────────
def _log_document(doc_id: str, title: str, source_type: str, chunk_count: int) -> None:
    """Write an ingestion log entry to rag_document_log via Supabase REST (best-effort)."""
    try:
        sb_post(
            "rag_document_log",
            {
                "id": doc_id,
                "title": title,
                "source_type": source_type,
                "chunk_count": chunk_count,
            },
        )
    except Exception:
        pass