/**
 * API Route: /api/chat
 * Streams real LLM-generated RAG + Tool-Calling answers from the FastAPI backend.
 *
 * NO predefined or hardcoded answers are served here.
 * Forwards response metadata headers:
 *   - X-Tools-Executed
 *   - X-Rag-Sources
 *   - X-LLM-Provider
 *   - X-LLM-Model
 */

import { NextRequest } from "next/server";
import {
  streamRagChat,
  type ChatHistoryTurn,
  type UserLocation,
} from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  try {
    let userMessage = "";
    let history: ChatHistoryTurn[] = [];
    let userLocation: UserLocation | null = null;
    let sessionId: string | null = null;

    try {
      const body = await req.json();
      userMessage = typeof body.message === "string" ? body.message.trim() : "";
      if (typeof body.session_id === "string" && body.session_id.trim().length > 0) {
        sessionId = body.session_id.trim().slice(0, 128);
      }
      if (Array.isArray(body.history)) {
        history = body.history
          .filter(
            (m: any) =>
              m &&
              (m.role === "user" || m.role === "assistant") &&
              typeof m.content === "string" &&
              m.content.trim().length > 0
          )
          .slice(-6)
          .map((m: any) => ({ role: m.role, content: m.content.trim() }));
      }
      if (
        body.location &&
        typeof body.location.lat === "number" &&
        typeof body.location.lng === "number" &&
        Number.isFinite(body.location.lat) &&
        Number.isFinite(body.location.lng) &&
        body.location.lat >= -90 &&
        body.location.lat <= 90 &&
        body.location.lng >= -180 &&
        body.location.lng <= 180
      ) {
        userLocation = { lat: body.location.lat, lng: body.location.lng };
      }
    } catch {
      return new Response("Invalid JSON request body.", { status: 400 });
    }

    if (!userMessage) {
      return new Response("Missing message field.", { status: 400 });
    }

    const upstream = await streamRagChat(userMessage, history, userLocation, sessionId);

    const responseHeaders: Record<string, string> = {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
    };

    for (const h of [
      "X-Tools-Executed",
      "X-Rag-Sources",
      "X-LLM-Provider",
      "X-LLM-Model",
      "X-Agent-Intent",
      "X-Stream-Mode",
    ]) {
      const val = upstream.headers.get(h);
      if (val) responseHeaders[h] = val;
    }

    return new Response(upstream.body, {
      status: 200,
      headers: responseHeaders,
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Unknown error contacting RAG backend.";
    console.error("[/api/chat] Real LLM RAG backend error:", message);
    return new Response(
      `Unable to reach the real LLM RAG backend: ${message}. Make sure the FastAPI backend is running and ML_SERVICE_URL / ML_SERVICE_API_KEY match INTERNAL_API_KEY.`,
      {
        status: 502,
        headers: { "Content-Type": "text/plain; charset=utf-8" },
      }
    );
  }
}
