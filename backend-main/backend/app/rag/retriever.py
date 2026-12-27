"""
app/rag/retriever.py — Pure-Python document chunking, ingestion, and retrieval.

Zero LangChain dependency: uses a lightweight recursive separator splitter
and the configured vector store (Supabase pgvector by default).
"""
from __future__ import annotations

import io
from app.core.config import settings
from app.rag.vector_store import Document, get_vector_store


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Pure-Python overlapping text splitter favoring paragraph/sentence boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    separators = ["\n\n", "\n", ". ", " "]
    chunks: list[str] = []
    start = 0
    total = len(cleaned)
    step_floor = max(1, chunk_size - chunk_overlap)

    while start < total:
        end = min(total, start + chunk_size)
        if end < total:
            split_at = -1
            window = cleaned[start:end]
            for sep in separators:
                pos = window.rfind(sep)
                if pos > chunk_size // 3:
                    split_at = start + pos + len(sep)
                    break
            if split_at > start:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= total:
            break
        start = max(start + step_floor, end - chunk_overlap)
    return chunks


def ingest_text(text: str, metadata: dict) -> int:
    """
    Split `text` into overlapping chunks, embed each, and store in the vector store.
    Returns the number of chunks created.
    """
    chunks = _split_text(text, settings.rag_chunk_size, settings.rag_chunk_overlap)
    if not chunks:
        return 0
    store = get_vector_store()
    metadatas = [dict(metadata) for _ in chunks]
    store.add_texts(texts=chunks, metadatas=metadatas)
    return len(chunks)


def ingest_file(file_bytes: bytes, filename: str, metadata: dict) -> int:
    """
    Detect file type by extension and extract text, then ingest.
    Supported: .pdf, .txt, .md
    Returns the number of chunks created.
    """
    fname_lower = filename.lower()
    if fname_lower.endswith(".pdf"):
        text = _extract_pdf(file_bytes)
    elif fname_lower.endswith((".txt", ".md")):
        text = file_bytes.decode("utf-8", errors="replace")
    else:
        raise ValueError(
            f"Unsupported file type: {filename}. Supported: .pdf, .txt, .md"
        )
    meta = dict(metadata)
    meta["filename"] = filename
    return ingest_text(text, meta)


def _extract_pdf(file_bytes: bytes) -> str:
    """Extract all text from a PDF's pages using pypdf."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportError(
            "pypdf is required for PDF ingestion. "
            "Install it: pip install pypdf"
        ) from exc

    reader = PdfReader(io.BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages)


def get_retriever():
    """Return a retriever over the configured vector store."""
    return get_vector_store().as_retriever(
        search_type="similarity",
        search_kwargs={"k": settings.rag_top_k},
    )


def retrieve_documents(query: str, k: int | None = None) -> list[Document]:
    """Safely retrieve top-K matching chunks from the active vector store."""
    store = get_vector_store()
    return store.similarity_search(query, k=k or settings.rag_top_k)