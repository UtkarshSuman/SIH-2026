"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  Database,
  Play,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";

interface ObservabilitySummary {
  total_requests: number;
  total_sessions: number;
  avg_latency_ms: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  avg_steps: number;
  avg_groundedness: number;
  warning_rate: number;
  error_rate: number;
}

interface ProviderStat {
  provider: string;
  model: string;
  count: number;
  avg_latency_ms: number;
  errors: number;
}

interface IntentStat {
  intent: string;
  count: number;
}

interface ToolStat {
  name: string;
  calls: number;
  avg_duration_ms: number;
  errors: number;
  timeouts: number;
}

interface SessionRequestItem {
  id: string;
  question: string;
  intent: string;
  provider: string;
  model: string;
  total_latency_ms: number;
  step_count: number;
  tools_executed: string[];
  groundedness_score: number;
  warnings: string[];
  created_at: string;
}

interface SessionRow {
  session_id: string;
  request_count: number;
  total_latency_ms: number;
  avg_latency_ms: number;
  avg_steps: number;
  warnings_count: number;
  intents: string[];
  tools: string[];
  providers: string[];
  last_seen: string;
  requests: SessionRequestItem[];
}

interface ObservabilityResponse {
  ok: boolean;
  error: string | null;
  summary: ObservabilitySummary;
  by_provider: ProviderStat[];
  by_intent: IntentStat[];
  by_tool: ToolStat[];
  sessions: SessionRow[];
  recent_traces: any[];
}

interface EvalRunRow {
  id: string;
  mode: string;
  intent_accuracy: number | null;
  guardrail_accuracy: number | null;
  tool_routing_accuracy: number | null;
  avg_groundedness: number | null;
  avg_steps: number | null;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  summary_json: any;
  created_at: string;
}

function fmtPct(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return `${(val * 100).toFixed(1)}%`;
}

function fmtMs(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return val >= 1000 ? `${(val / 1000).toFixed(2)}s` : `${Math.round(val)} ms`;
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function AgentObservabilityPanel() {
  const [tab, setTab] = useState<"overview" | "traces" | "evals">("overview");
  const [obs, setObs] = useState<ObservabilityResponse | null>(null);
  const [evalRuns, setEvalRuns] = useState<EvalRunRow[]>([]);
  const [evalError, setEvalError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningEval, setRunningEval] = useState<"offline" | "live" | null>(null);
  const [evalMessage, setEvalMessage] = useState<string | null>(null);
  const [expandedSession, setExpandedSession] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [obsRes, evalRes] = await Promise.all([
        fetch("/api/admin/observability?limit=200", { cache: "no-store" }),
        fetch("/api/admin/evals?limit=20", { cache: "no-store" }),
      ]);
      const obsData = await obsRes.json();
      const evalData = await evalRes.json();
      setObs(obsData);
      setEvalRuns(Array.isArray(evalData?.runs) ? evalData.runs : []);
      setEvalError(evalData?.ok === false ? evalData.error || "Eval history unavailable" : null);
    } catch (err) {
      setObs({
        ok: false,
        error: err instanceof Error ? err.message : "Failed to reach backend",
        summary: {
          total_requests: 0,
          total_sessions: 0,
          avg_latency_ms: 0,
          p50_latency_ms: 0,
          p95_latency_ms: 0,
          avg_steps: 0,
          avg_groundedness: 1,
          warning_rate: 0,
          error_rate: 0,
        },
        by_provider: [],
        by_intent: [],
        by_tool: [],
        sessions: [],
        recent_traces: [],
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleRunEval(mode: "offline" | "live") {
    setRunningEval(mode);
    setEvalMessage(null);
    try {
      const res = await fetch(`/api/admin/evals/run?mode=${mode}`, {
        method: "POST",
        cache: "no-store",
      });
      const data = await res.json();
      if (data?.ok) {
        setEvalMessage(`Saved new ${mode} evaluation run to Supabase.`);
      } else {
        setEvalMessage(`Eval finished with warning: ${data?.error || "could not save"}`);
      }
      await loadAll();
    } catch (err) {
      setEvalMessage(err instanceof Error ? err.message : "Eval request failed.");
    } finally {
      setRunningEval(null);
    }
  }

  const s = obs?.summary;
  const latestOffline = evalRuns.find((r) => r.mode === "offline");
  const latestLive = evalRuns.find((r) => r.mode === "live");

  return (
    <div className="flex flex-col gap-5">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 rounded-xl border border-border bg-card p-1">
          {[
            { id: "overview", label: "Overview & Sessions" },
            { id: "traces", label: "Recent Traces" },
            { id: "evals", label: "Agent & LLM Evals" },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id as "overview" | "traces" | "evals")}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                tab === t.id
                  ? "bg-emerald-700 text-white shadow-xs"
                  : "text-foreground/70 hover:bg-muted hover:text-foreground"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={loadAll}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-semibold text-foreground hover:bg-muted disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Data
        </button>
      </div>

      {/* DB Setup Notice if tables aren't created yet */}
      {obs?.ok === false && obs.error && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Telemetry database notice
          </div>
          <p className="mt-1 font-mono text-[11px] break-all">{obs.error}</p>
          <p className="mt-1 text-amber-800">
            Run <code>backend-main/supabase_agent_observability.sql</code> once in the Supabase SQL Editor to enable permanent storage.
          </p>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-foreground/60">
            <Activity className="h-3.5 w-3.5 text-emerald-700" />
            Total Requests
          </div>
          <div className="mt-2 text-2xl font-bold text-foreground">
            {s?.total_requests ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-foreground/60">
            Avg {s?.avg_steps ?? 0} steps/turn
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-foreground/60">
            <Users className="h-3.5 w-3.5 text-blue-600" />
            Anonymous Sessions
          </div>
          <div className="mt-2 text-2xl font-bold text-foreground">
            {s?.total_sessions ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-foreground/60">
            Grouped by persistent session_id
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-foreground/60">
            <Clock className="h-3.5 w-3.5 text-violet-600" />
            Latency (P50 / P95)
          </div>
          <div className="mt-2 text-2xl font-bold text-foreground">
            {fmtMs(s?.p50_latency_ms)}
          </div>
          <div className="mt-1 text-[11px] text-foreground/60">
            P95: {fmtMs(s?.p95_latency_ms)} · Avg: {fmtMs(s?.avg_latency_ms)}
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-foreground/60">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-700" />
            Groundedness
          </div>
          <div className="mt-2 text-2xl font-bold text-foreground">
            {fmtPct(s?.avg_groundedness ?? 1)}
          </div>
          <div className="mt-1 text-[11px] text-foreground/60">
            Warnings: {fmtPct(s?.warning_rate ?? 0)} · Errors: {fmtPct(s?.error_rate ?? 0)}
          </div>
        </div>
      </div>

      {/* TAB 1: OVERVIEW & SESSIONS */}
      {tab === "overview" && (
        <div className="flex flex-col gap-5">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {/* Providers / Models */}
            <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
              <div className="mb-3 flex items-center gap-2 text-sm font-bold text-foreground">
                <Cpu className="h-4 w-4 text-violet-600" />
                LLM Providers &amp; Models
              </div>
              {obs?.by_provider.length ? (
                <div className="space-y-2 text-xs">
                  {obs.by_provider.map((p) => (
                    <div
                      key={`${p.provider}-${p.model}`}
                      className="flex items-center justify-between rounded-xl border border-border/70 bg-background px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-[11px] font-bold text-foreground truncate">
                          {p.provider} · {p.model}
                        </div>
                        <div className="text-[10px] text-foreground/60">
                          Avg {fmtMs(p.avg_latency_ms)} · Errors: {p.errors}
                        </div>
                      </div>
                      <span className="ml-2 shrink-0 rounded-md bg-violet-100 px-2 py-0.5 text-[11px] font-bold text-violet-800">
                        {p.count}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-foreground/50">No provider telemetry yet.</p>
              )}
            </div>

            {/* Tool Latency */}
            <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
              <div className="mb-3 flex items-center gap-2 text-sm font-bold text-foreground">
                <Database className="h-4 w-4 text-emerald-700" />
                Tool Latency &amp; Reliability
              </div>
              {obs?.by_tool.length ? (
                <div className="space-y-2 text-xs max-h-64 overflow-y-auto pr-1">
                  {obs.by_tool.map((t) => (
                    <div
                      key={t.name}
                      className="flex items-center justify-between rounded-xl border border-border/70 bg-background px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-[11px] font-semibold text-foreground truncate">
                          {t.name}()
                        </div>
                        <div className="text-[10px] text-foreground/60">
                          Avg {fmtMs(t.avg_duration_ms)} · Timeouts: {t.timeouts} · Err: {t.errors}
                        </div>
                      </div>
                      <span className="ml-2 shrink-0 rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
                        {t.calls}×
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-foreground/50">No tool calls recorded yet.</p>
              )}
            </div>

            {/* Intent Distribution */}
            <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
              <div className="mb-3 flex items-center gap-2 text-sm font-bold text-foreground">
                <Activity className="h-4 w-4 text-blue-600" />
                Intent Distribution
              </div>
              {obs?.by_intent.length ? (
                <div className="space-y-2 text-xs">
                  {obs.by_intent.map((it) => {
                    const pct = s?.total_requests
                      ? Math.round((it.count / s.total_requests) * 100)
                      : 0;
                    return (
                      <div key={it.intent} className="space-y-1">
                        <div className="flex justify-between text-[11px]">
                          <span className="font-mono font-semibold text-foreground">
                            {it.intent}
                          </span>
                          <span className="text-foreground/60">
                            {it.count} ({pct}%)
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-blue-600"
                            style={{ width: `${Math.max(4, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-foreground/50">No intents recorded yet.</p>
              )}
            </div>
          </div>

          {/* Anonymous Sessions Table */}
          <div className="rounded-2xl border border-border bg-card p-5 shadow-xs">
            <h2 className="text-base font-bold text-foreground mb-1">
              Observability Across Anonymous Sessions
            </h2>
            <p className="text-xs text-foreground/60 mb-4">
              Click any session to inspect individual prompts, latencies, tools invoked, and guardrail results.
            </p>
            {obs?.sessions.length ? (
              <div className="space-y-2">
                {obs.sessions.map((sess) => {
                  const isOpen = expandedSession === sess.session_id;
                  return (
                    <div
                      key={sess.session_id}
                      className="overflow-hidden rounded-xl border border-border bg-background"
                    >
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedSession(isOpen ? null : sess.session_id)
                        }
                        className="flex w-full flex-wrap items-center justify-between gap-2 px-4 py-3 text-left text-xs hover:bg-muted/60 transition-colors"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <ChevronDown
                            className={`h-4 w-4 text-foreground/50 transition-transform ${
                              isOpen ? "rotate-180" : ""
                            }`}
                          />
                          <span className="font-mono font-bold text-foreground truncate max-w-[200px]">
                            {sess.session_id}
                          </span>
                          <span className="rounded bg-blue-100 px-2 py-0.5 text-[10px] font-bold text-blue-800">
                            {sess.request_count} turn{sess.request_count === 1 ? "" : "s"}
                          </span>
                          {sess.warnings_count > 0 && (
                            <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                              {sess.warnings_count} warn
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-3 text-[11px] text-foreground/70">
                          <span>Avg {fmtMs(sess.avg_latency_ms)}</span>
                          <span>Total {fmtMs(sess.total_latency_ms)}</span>
                          <span>{sess.avg_steps} steps</span>
                          <span className="text-foreground/50">{fmtTime(sess.last_seen)}</span>
                        </div>
                      </button>

                      {isOpen && (
                        <div className="border-t border-border bg-muted/20 px-4 py-3 space-y-2">
                          {sess.requests.map((r) => (
                            <div
                              key={r.id}
                              className="rounded-lg border border-border/70 bg-card p-3 text-xs"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-semibold text-foreground">
                                  {r.question || "(empty query)"}
                                </span>
                                <span className="font-mono text-[11px] text-foreground/60">
                                  {fmtMs(r.total_latency_ms)} · {r.step_count} step(s)
                                </span>
                              </div>
                              <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-700">
                                  {r.intent}
                                </span>
                                <span className="rounded bg-violet-50 border border-violet-200 px-1.5 py-0.5 font-mono text-violet-800">
                                  {r.provider} · {r.model}
                                </span>
                                <span className="rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 font-semibold text-emerald-800">
                                  grounded {fmtPct(r.groundedness_score)}
                                </span>
                                {r.tools_executed.map((t) => (
                                  <span
                                    key={t}
                                    className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-emerald-700"
                                  >
                                    {t}()
                                  </span>
                                ))}
                                {r.warnings.map((w) => (
                                  <span
                                    key={w}
                                    className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-800"
                                  >
                                    ⚠ {w}
                                  </span>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-foreground/50">
                No sessions recorded yet. Send a message in the chatbot to populate live observability.
              </p>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: RECENT REQUEST TRACES */}
      {tab === "traces" && (
        <div className="rounded-2xl border border-border bg-card p-5 shadow-xs overflow-x-auto">
          <h2 className="text-base font-bold text-foreground mb-3">
            Latest Request Traces (up to 50)
          </h2>
          {obs?.recent_traces.length ? (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-[11px] text-foreground/60">
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 pr-3">Session</th>
                  <th className="py-2 pr-3">Intent</th>
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Latency</th>
                  <th className="py-2 pr-3">Steps</th>
                  <th className="py-2 pr-3">Grounded</th>
                  <th className="py-2">Tools</th>
                </tr>
              </thead>
              <tbody>
                {obs.recent_traces.map((tr: any) => (
                  <tr key={tr.id} className="border-b border-border/50 align-top">
                    <td className="py-2.5 pr-3 whitespace-nowrap text-foreground/60">
                      {fmtTime(tr.created_at)}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[10px] max-w-[120px] truncate">
                      {tr.session_id}
                    </td>
                    <td className="py-2.5 pr-3 font-mono">{tr.intent}</td>
                    <td className="py-2.5 pr-3 font-mono text-[10px]">
                      {tr.provider} · {tr.model}
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap font-semibold">
                      {fmtMs(tr.total_latency_ms)}
                    </td>
                    <td className="py-2.5 pr-3">{tr.step_count}</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                          tr.verification_status === "warn"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-emerald-100 text-emerald-800"
                        }`}
                      >
                        {fmtPct(tr.groundedness_score)}
                      </span>
                    </td>
                    <td className="py-2.5 font-mono text-[10px] text-foreground/70">
                      {(tr.tools_executed || []).join(", ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-xs text-foreground/50">No traces recorded yet.</p>
          )}
        </div>
      )}

      {/* TAB 3: AGENT & LLM EVALUATIONS */}
      {tab === "evals" && (
        <div className="flex flex-col gap-4">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-foreground">
                  Run Agent &amp; LLM Evaluations
                </h2>
                <p className="mt-0.5 text-xs text-foreground/60 max-w-xl">
                  Execute the golden evaluation suite and permanently save metrics to <code>public.agent_eval_runs</code> in Supabase.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={runningEval !== null}
                  onClick={() => handleRunEval("offline")}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-800 disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runningEval === "offline" ? "Running Offline..." : "Run Offline Eval"}
                </button>
                <button
                  type="button"
                  disabled={runningEval !== null}
                  onClick={() => handleRunEval("live")}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-violet-700 px-3.5 py-2 text-xs font-bold text-white hover:bg-violet-800 disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runningEval === "live" ? "Running Live..." : "Run Live Eval"}
                </button>
              </div>
            </div>
            {evalMessage && (
              <div className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-white border border-emerald-200 px-3 py-1.5 text-xs font-medium text-emerald-900">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                {evalMessage}
              </div>
            )}
            {evalError && (
              <p className="mt-2 font-mono text-[11px] text-amber-800">{evalError}</p>
            )}
          </div>

          {/* Latest Summary Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
              <div className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                Latest Offline Eval (Deterministic)
              </div>
              {latestOffline ? (
                <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <div className="text-foreground/60">Intent Accuracy</div>
                    <div className="text-xl font-bold text-foreground">
                      {fmtPct(latestOffline.intent_accuracy)}
                    </div>
                  </div>
                  <div>
                    <div className="text-foreground/60">Guardrail Detection</div>
                    <div className="text-xl font-bold text-foreground">
                      {fmtPct(latestOffline.guardrail_accuracy)}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="mt-2 text-xs text-foreground/50">No offline eval runs stored yet.</p>
              )}
            </div>

            <div className="rounded-2xl border border-border bg-card p-4 shadow-xs">
              <div className="text-[11px] font-bold uppercase tracking-wider text-violet-700">
                Latest Live Eval (Real LLM + DB)
              </div>
              {latestLive ? (
                <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
                  <div>
                    <div className="text-foreground/60">Tool Routing</div>
                    <div className="text-xl font-bold text-foreground">
                      {fmtPct(latestLive.tool_routing_accuracy)}
                    </div>
                  </div>
                  <div>
                    <div className="text-foreground/60">Groundedness</div>
                    <div className="text-xl font-bold text-foreground">
                      {fmtPct(latestLive.avg_groundedness)}
                    </div>
                  </div>
                  <div>
                    <div className="text-foreground/60">P50 / P95</div>
                    <div className="text-sm font-bold text-foreground">
                      {fmtMs(latestLive.latency_p50_ms)} / {fmtMs(latestLive.latency_p95_ms)}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="mt-2 text-xs text-foreground/50">No live eval runs stored yet.</p>
              )}
            </div>
          </div>

          {/* Historical Eval Runs Table */}
          <div className="rounded-2xl border border-border bg-card p-5 shadow-xs overflow-x-auto">
            <h3 className="text-base font-bold text-foreground mb-3">
              Historical Evaluation Runs (Stored Permanently)
            </h3>
            {evalRuns.length ? (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-[11px] text-foreground/60">
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3">Intent Acc</th>
                    <th className="py-2 pr-3">Guardrails</th>
                    <th className="py-2 pr-3">Tool Routing</th>
                    <th className="py-2 pr-3">Groundedness</th>
                    <th className="py-2 pr-3">Avg Steps</th>
                    <th className="py-2">Latency P50 / P95</th>
                  </tr>
                </thead>
                <tbody>
                  {evalRuns.map((run) => (
                    <tr key={run.id} className="border-b border-border/50">
                      <td className="py-2.5 pr-3 whitespace-nowrap text-foreground/60">
                        {fmtTime(run.created_at)}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                            run.mode === "live"
                              ? "bg-violet-100 text-violet-800"
                              : "bg-emerald-100 text-emerald-800"
                          }`}
                        >
                          {run.mode}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 font-semibold">{fmtPct(run.intent_accuracy)}</td>
                      <td className="py-2.5 pr-3 font-semibold">{fmtPct(run.guardrail_accuracy)}</td>
                      <td className="py-2.5 pr-3 font-semibold">{fmtPct(run.tool_routing_accuracy)}</td>
                      <td className="py-2.5 pr-3">{fmtPct(run.avg_groundedness)}</td>
                      <td className="py-2.5 pr-3">{run.avg_steps ?? "—"}</td>
                      <td className="py-2.5 whitespace-nowrap">
                        {run.latency_p50_ms !== null ? `${fmtMs(run.latency_p50_ms)} / ${fmtMs(run.latency_p95_ms)}` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-xs text-foreground/50">
                No evaluation runs stored yet. Click &ldquo;Run Offline Eval&rdquo; or &ldquo;Run Live Eval&rdquo; above.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
