/**
 * FEATURE: Handles streaming exchange with /api/chat.
 * Supports token streaming, tool execution headers, cancellation,
 * timestamps, and reset functionality.
 */
import { useCallback, useRef, useState } from "react";

export interface UserLocation {
  lat: number;
  lng: number;
}

export interface ToolTraceEvent {
  name: string;
  duration_ms: number;
  status: "ok" | "timeout" | "error";
}

export interface AgentTraceStep {
  node: "decision" | "router" | "generic" | "rag" | "agent" | "tools" | "verify" | "finalize";
  label: string;
  intent?: string;
  tool_calls?: string[];
  tools?: ToolTraceEvent[];
  parallel_ms?: number;
  rag_sources?: string[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  toolsUsed?: string[];
  ragSources?: string[];
  llmProvider?: string;
  llmModel?: string;
  intent?: string;
  totalLatencyMs?: number;
  stepCount?: number;
  traceSteps?: AgentTraceStep[];
  error?: boolean;
}

const SESSION_STORAGE_KEY = "rescue_arc_chat_session_id";

function getOrCreateSessionId(): string {
  if (typeof window === "undefined") return "anonymous";
  try {
    let existing = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (!existing) {
      existing = `sess_${crypto.randomUUID()}`;
      window.localStorage.setItem(SESSION_STORAGE_KEY, existing);
    }
    return existing;
  } catch {
    return `sess_${crypto.randomUUID()}`;
  }
}

export function useChatStream() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  messagesRef.current = messages;

  const clearMessages = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setMessages([]);
    setIsStreaming(false);
  }, []);

  const stopStreaming = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
  }, []);

  const sendMessage = useCallback(async (content: string, location?: UserLocation | null) => {
    const trimmed = content.trim();
    if (!trimmed) return;

    const history = messagesRef.current
      .filter((m) => !m.error && m.content.trim().length > 0)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    const userMessageId = crypto.randomUUID();
    const nowTime = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

    setMessages((prev) => [
      ...prev,
      { id: userMessageId, role: "user", content: trimmed, timestamp: nowTime },
    ]);
    setIsStreaming(true);

    const assistantId = crypto.randomUUID();
    setMessages((prev) => [
      ...prev,
      { id: assistantId, role: "assistant", content: "", timestamp: nowTime },
    ]);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const sessionId = getOrCreateSessionId();
      const payload: Record<string, unknown> = {
        message: trimmed,
        history,
        session_id: sessionId,
      };
      if (location) {
        payload.location = location;
      }
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      if (!res.ok) {
        const errorText = await res.text().catch(() => "Failed to get response");
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: `⚠️ **Error [${res.status}]**: ${errorText || "Could not connect to disaster intelligence service."}`,
                  error: true,
                }
              : m
          )
        );
        return;
      }

      // Read tools, RAG sources, and LLM metadata from headers (fallback for plain stream)
      const streamMode = res.headers.get("X-Stream-Mode");
      const toolsHeader = res.headers.get("X-Tools-Executed");
      const ragHeader = res.headers.get("X-Rag-Sources");
      const llmProvider = res.headers.get("X-LLM-Provider") || undefined;
      const llmModel = res.headers.get("X-LLM-Model") || undefined;
      const intentHeader = res.headers.get("X-Agent-Intent") || undefined;
      const toolsUsed = toolsHeader ? toolsHeader.split(",").filter(Boolean) : undefined;
      const ragSources = ragHeader ? ragHeader.split(",").filter(Boolean) : undefined;

      if (toolsUsed || ragSources || llmProvider || llmModel || intentHeader) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? { ...m, toolsUsed, ragSources, llmProvider, llmModel, intent: intentHeader }
              : m
          )
        );
      }

      const reader = res.body?.getReader();
      const decoder = new TextDecoder();
      if (!reader) return;

      const isEventMode = streamMode === "events";
      let buffer = "";

      const handleEventPayload = (rawJson: string) => {
        try {
          const evt = JSON.parse(rawJson);
          if (evt.type === "trace") {
            const step: AgentTraceStep = {
              node: evt.node,
              label: evt.label || evt.node,
              intent: evt.intent,
              tool_calls: evt.tool_calls,
              tools: evt.tools,
              parallel_ms: evt.parallel_ms,
              rag_sources: evt.rag_sources,
            };
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, traceSteps: [...(m.traceSteps || []), step] }
                  : m
              )
            );
          } else if (evt.type === "meta") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      llmProvider: evt.provider || m.llmProvider,
                      llmModel: evt.model || m.llmModel,
                      intent: evt.intent || m.intent,
                      totalLatencyMs:
                        typeof evt.latency_ms === "number" ? evt.latency_ms : m.totalLatencyMs,
                      stepCount:
                        typeof evt.step_count === "number" ? evt.step_count : m.stepCount,
                      toolsUsed:
                        Array.isArray(evt.tools_executed) && evt.tools_executed.length > 0
                          ? evt.tools_executed
                          : m.toolsUsed,
                      ragSources:
                        Array.isArray(evt.rag_sources) && evt.rag_sources.length > 0
                          ? evt.rag_sources
                          : m.ragSources,
                    }
                  : m
              )
            );
          } else if (evt.type === "token" && typeof evt.text === "string") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + evt.text } : m
              )
            );
          }
        } catch {
          // Ignore malformed event lines
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });

        if (!isEventMode && !chunk.trimStart().startsWith("data: {")) {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + chunk } : m))
          );
          continue;
        }

        buffer += chunk;
        const parts = buffer.split("\n\n");
        buffer = parts.pop() ?? "";
        for (const block of parts) {
          const lines = block.split("\n");
          for (const line of lines) {
            if (line.startsWith("data: ")) {
              handleEventPayload(line.slice(6).trim());
            }
          }
        }
      }

      if (buffer.trim()) {
        for (const line of buffer.split("\n")) {
          if (line.startsWith("data: ")) {
            handleEventPayload(line.slice(6).trim());
          }
        }
      }
    } catch (err: any) {
      if (err.name === "AbortError") {
        // User deliberately aborted stream
        return;
      }
      console.error("[useChatStream] Streaming failed:", err);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                content: `⚠️ **Connection Error**: ${err.message || "Failed to reach the Rescue Arc chatbot service. Please ensure the backend is available."}`,
                error: true,
              }
            : m
        )
      );
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  }, []);

  return { messages, sendMessage, isStreaming, clearMessages, stopStreaming };
}