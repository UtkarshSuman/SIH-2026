/**
 * Server-side client for the FastAPI RAG & real LLM service.
 * Never imported in client components — keeps ML_SERVICE_API_KEY server-only.
 */
import { env } from "@/lib/env";

function getBaseUrl(): string {
  const url = env.ML_SERVICE_URL ?? env.BACKEND2_URL ?? "http://localhost:8000";
  return url.replace(/\/+$/, "");
}

function getApiKey(): string {
  return env.ML_SERVICE_API_KEY ?? "";
}

export interface ChatHistoryTurn {
  role: "user" | "assistant";
  content: string;
}

export interface UserLocation {
  lat: number;
  lng: number;
}

export async function streamRagChat(
  message: string,
  history: ChatHistoryTurn[] = [],
  userLocation?: UserLocation | null,
  sessionId?: string | null
): Promise<Response> {
  const baseUrl = getBaseUrl();
  const body: Record<string, unknown> = { message, history };
  if (userLocation) {
    body.user_location = userLocation;
  }
  if (sessionId) {
    body.session_id = sessionId;
  }
  const res = await fetch(`${baseUrl}/api/v1/rag/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": getApiKey(),
      "X-Stream-Mode": "events",
    },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `RAG backend returned ${res.status}: ${errText || res.statusText}`
    );
  }
  if (!res.body) {
    throw new Error("RAG backend returned an empty stream body.");
  }
  return res;
}

export async function getRagStatus(): Promise<any> {
  const res = await fetch(`${getBaseUrl()}/api/v1/rag/status`, {
    headers: { "X-API-Key": getApiKey() },
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `RAG status check failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function listRagDocuments(): Promise<any> {
  const res = await fetch(`${getBaseUrl()}/api/v1/rag/documents`, {
    headers: { "X-API-Key": getApiKey() },
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `Failed to list documents (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function ingestDocument(body: {
  title: string;
  sourceType?: string;
  content: string;
}): Promise<any> {
  const res = await fetch(`${getBaseUrl()}/api/v1/rag/ingest`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": getApiKey(),
    },
    body: JSON.stringify({
      title: body.title,
      sourceType: body.sourceType ?? "text",
      content: body.content,
    }),
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(`Ingest failed (${res.status}): ${errText || res.statusText}`);
  }
  return res.json();
}

export async function ingestDocumentFile(formData: FormData): Promise<any> {
  const res = await fetch(`${getBaseUrl()}/api/v1/rag/ingest-file`, {
    method: "POST",
    headers: {
      "X-API-Key": getApiKey(),
    },
    body: formData,
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `File ingest failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function deleteRagDocument(docId: string): Promise<any> {
  const res = await fetch(
    `${getBaseUrl()}/api/v1/rag/documents/${encodeURIComponent(docId)}`,
    {
      method: "DELETE",
      headers: { "X-API-Key": getApiKey() },
      cache: "no-store",
    }
  );
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `Delete failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function getAgentObservability(limit = 200): Promise<any> {
  const res = await fetch(
    `${getBaseUrl()}/api/v1/rag/observability?limit=${encodeURIComponent(String(limit))}`,
    {
      headers: { "X-API-Key": getApiKey() },
      cache: "no-store",
    }
  );
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `Observability fetch failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function getAgentEvals(limit = 20): Promise<any> {
  const res = await fetch(
    `${getBaseUrl()}/api/v1/rag/evals?limit=${encodeURIComponent(String(limit))}`,
    {
      headers: { "X-API-Key": getApiKey() },
      cache: "no-store",
    }
  );
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `Eval history fetch failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}

export async function runAgentEval(mode: "offline" | "live" = "offline"): Promise<any> {
  const res = await fetch(
    `${getBaseUrl()}/api/v1/rag/evals/run?mode=${encodeURIComponent(mode)}`,
    {
      method: "POST",
      headers: { "X-API-Key": getApiKey() },
      cache: "no-store",
    }
  );
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(
      `Eval run failed (${res.status}): ${errText || res.statusText}`
    );
  }
  return res.json();
}
