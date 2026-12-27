/**
 * Admin Document Ingestion Service UI
 * Supports:
 *   - Live RAG backend status (vector store, LLM providers, doc/chunk counts)
 *   - File upload (.pdf, .txt, .md) via multipart/form-data → backend /rag/ingest-file
 *   - Direct text paste with title → backend /rag/ingest
 *   - Listing & deleting ingested documents and their vector chunks
 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  FileText,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";

interface RagDoc {
  id: string;
  title: string;
  sourceType: string;
  chunkCount: number;
  ingestedAt: string;
}

interface RagStatus {
  ok: boolean;
  vectorStore?: string;
  embeddingModel?: string;
  documentsCount?: number;
  providers?: { groq?: boolean; gemini?: boolean };
  models?: { groq?: string; gemini?: string };
  error?: string;
}

export function RagDocumentUploadForm() {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [documents, setDocuments] = useState<RagDoc[]>([]);
  const [status, setStatus] = useState<RagStatus | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadData = useCallback(async (isManual = false) => {
    if (isManual) setRefreshing(true);
    setListError(null);
    try {
      const [docsRes, statusRes] = await Promise.all([
        fetch("/api/rag/documents", { cache: "no-store" }),
        fetch("/api/rag/status", { cache: "no-store" }),
      ]);

      const docsData = await docsRes.json().catch(() => ({}));
      if (!docsRes.ok) {
        setListError(docsData?.error || `Failed to load documents (${docsRes.status}).`);
      } else {
        setDocuments(Array.isArray(docsData.documents) ? docsData.documents : []);
      }

      const statusData = await statusRes.json().catch(() => ({ ok: false }));
      setStatus(statusData);
    } catch (err) {
      setListError((err as Error).message || "Unable to reach RAG backend.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".txt") && !lower.endsWith(".md")) {
      setFeedback({ type: "error", text: "Supported file types: .pdf, .txt, and .md." });
      return;
    }
    setSelectedFile(file);
    setFeedback(null);
    if (!title) {
      setTitle(file.name.replace(/\.(pdf|txt|md)$/i, ""));
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);

    if (mode === "file") {
      if (!selectedFile) {
        setFeedback({ type: "error", text: "Please select a .pdf, .txt, or .md file to upload." });
        return;
      }
      setLoading(true);
      try {
        const formData = new FormData();
        formData.append("file", selectedFile);
        const res = await fetch("/api/rag/ingest", { method: "POST", body: formData });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.success) {
          setFeedback({
            type: "error",
            text: data?.error || `Upload failed (${res.status}).`,
          });
          return;
        }
        setFeedback({
          type: "success",
          text: `Ingested "${data.title}" — ${data.chunksCreated} vector chunks created.`,
        });
        setSelectedFile(null);
        setTitle("");
        if (fileInputRef.current) fileInputRef.current.value = "";
        await loadData();
      } catch (err) {
        setFeedback({ type: "error", text: (err as Error).message || "Ingestion failed." });
      } finally {
        setLoading(false);
      }
      return;
    }

    // Text paste mode
    if (!title.trim() || !content.trim()) {
      setFeedback({ type: "error", text: "Both title and content are required." });
      return;
    }
    setLoading(true);
    try {
      const res = await fetch("/api/rag/ingest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), sourceType: "text", content }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.success) {
        setFeedback({
          type: "error",
          text: data?.error || `Ingestion failed (${res.status}).`,
        });
        return;
      }
      setFeedback({
        type: "success",
        text: `Ingested "${data.title}" — ${data.chunksCreated} vector chunks created.`,
      });
      setTitle("");
      setContent("");
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", text: (err as Error).message || "Ingestion failed." });
    } finally {
      setLoading(false);
    }
  }

  async function handleDelete(doc: RagDoc) {
    if (!confirm(`Delete "${doc.title}" and its ${doc.chunkCount} vector chunks?`)) return;
    setDeletingId(doc.id);
    setFeedback(null);
    try {
      const res = await fetch(`/api/rag/documents/${encodeURIComponent(doc.id)}`, {
        method: "DELETE",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.success) {
        setFeedback({ type: "error", text: data?.error || `Delete failed (${res.status}).` });
        return;
      }
      setFeedback({
        type: "success",
        text: `Deleted "${doc.title}" (${data.chunksDeleted ?? 0} vector chunks removed).`,
      });
      await loadData();
    } catch (err) {
      setFeedback({ type: "error", text: (err as Error).message || "Delete failed." });
    } finally {
      setDeletingId(null);
    }
  }

  const totalChunks = documents.reduce((acc, d) => acc + (d.chunkCount || 0), 0);

  return (
    <div className="flex flex-col gap-6">
      {/* Live RAG System Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold ${
              status?.ok
                ? "bg-emerald-100 text-emerald-800"
                : "bg-red-100 text-red-700"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                status?.ok ? "bg-emerald-500" : "bg-red-500"
              }`}
            />
            {status?.ok ? "RAG Backend Connected" : "RAG Backend Offline"}
          </span>

          {status?.ok && (
            <>
              <span className="inline-flex items-center gap-1 text-slate-600">
                <Database className="h-3.5 w-3.5" />
                Store: <strong className="font-mono">{status.vectorStore}</strong>
              </span>
              <span className="inline-flex items-center gap-1 text-slate-600">
                <Sparkles className="h-3.5 w-3.5 text-violet-600" />
                LLM:{" "}
                <strong>
                  {[
                    status.providers?.groq ? `Groq (${status.models?.groq})` : null,
                    status.providers?.gemini ? `Gemini (${status.models?.gemini})` : null,
                  ]
                    .filter(Boolean)
                    .join(" / ") || "None configured"}
                </strong>
              </span>
              <span className="text-slate-600">
                <strong>{documents.length}</strong> docs · <strong>{totalChunks}</strong> chunks
              </span>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => loadData(true)}
          disabled={refreshing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div
          className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-sm ${
            feedback.type === "success"
              ? "border-emerald-300 bg-emerald-50 text-emerald-900"
              : "border-red-300 bg-red-50 text-red-900"
          }`}
        >
          {feedback.type === "success" ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}

      {/* Ingestion Form */}
      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900">Ingest Knowledge Document</h2>
            <p className="text-xs text-slate-500">
              Chunks are embedded with sentence-transformers and indexed into the RAG vector store for real LLM answers.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setMode("file")}
              className={`rounded-md px-3 py-1 font-semibold transition ${
                mode === "file"
                  ? "bg-emerald-700 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Upload File (.pdf / .txt / .md)
            </button>
            <button
              type="button"
              onClick={() => setMode("text")}
              className={`rounded-md px-3 py-1 font-semibold transition ${
                mode === "text"
                  ? "bg-emerald-700 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Paste Text
            </button>
          </div>
        </div>

        {mode === "file" ? (
          <div className="flex flex-col gap-2">
            <label className="text-xs font-semibold text-slate-700">
              Select Document (.pdf, .txt, .md)
            </label>
            <div className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/60 px-4 py-6 text-center transition hover:border-emerald-400">
              <Upload className="mb-2 h-6 w-6 text-emerald-700" />
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
                onChange={handleFileChange}
                className="text-xs text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-emerald-700 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-emerald-800"
              />
              {selectedFile ? (
                <p className="mt-2 text-xs font-medium text-emerald-800">
                  Selected: <strong>{selectedFile.name}</strong> (
                  {(selectedFile.size / 1024).toFixed(1)} KB)
                </p>
              ) : (
                <p className="mt-2 text-[11px] text-slate-500">
                  PDF SOP manuals, NDMA guidelines, district reports, or markdown docs
                </p>
              )}
            </div>
          </div>
        ) : (
          <>
            <div className="flex flex-col gap-1">
              <label className="text-xs font-semibold text-slate-700">Document Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., NDMA Landslide Evacuation SOP 2026"
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label className="text-xs font-semibold text-slate-700">Document Content</label>
              <textarea
                value={content}
                onChange={(e) => setContent(e.target.value)}
                rows={8}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                placeholder="Paste SOP text, hazard report, or relocation guideline content here..."
              />
            </div>
          </>
        )}

        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-lg bg-emerald-700 px-4 py-2 text-xs font-bold text-white shadow-xs transition hover:bg-emerald-800 disabled:opacity-50"
        >
          {loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Chunking &amp; Embedding...
            </>
          ) : (
            <>
              <Upload className="h-4 w-4" />
              {mode === "file" ? "Upload & Ingest File" : "Ingest Text Document"}
            </>
          )}
        </button>
      </form>

      {/* Ingested Documents Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <FileText className="h-4 w-4 text-emerald-700" />
            Ingested Documents ({documents.length})
          </h2>
        </div>

        {listError && (
          <div className="mb-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            {listError}
          </div>
        )}

        {documents.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">
            No documents ingested yet. Upload a PDF, TXT, or Markdown file above to populate the RAG knowledge base.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3 font-semibold">Title</th>
                  <th className="py-2 px-3 font-semibold">Source</th>
                  <th className="py-2 px-3 font-semibold">Chunks</th>
                  <th className="py-2 px-3 font-semibold">Ingested</th>
                  <th className="py-2 pl-3 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((d) => (
                  <tr key={d.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-2.5 pr-3 font-medium text-slate-900">{d.title}</td>
                    <td className="py-2.5 px-3">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {d.sourceType}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-700">{d.chunkCount}</td>
                    <td className="py-2.5 px-3 text-slate-500">
                      {new Date(d.ingestedAt).toLocaleString()}
                    </td>
                    <td className="py-2.5 pl-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleDelete(d)}
                        disabled={deletingId === d.id}
                        className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                      >
                        {deletingId === d.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Trash2 className="h-3.5 w-3.5" />
                        )}
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
