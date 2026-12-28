/**
 * FEATURE: Admin-only page for AI Agent observability across anonymous sessions
 * and permanent LLM/agent evaluation runs stored in Supabase.
 */
import Link from "next/link";
import { getServerSession } from "next-auth";
import { redirect } from "next/navigation";
import { authOptions } from "@/server/auth/config";
import { AgentObservabilityPanel } from "@/components/admin/agent-observability-panel";

export default async function AdminObservabilityPage() {
  const session = await getServerSession(authOptions);
  if (!session?.user || !["ADMIN", "SUPER_ADMIN"].includes(session.user.role)) {
    redirect("/dashboard");
  }

  return (
    <div className="flex flex-col gap-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            AI Agent Observability &amp; Evaluations
          </h1>
          <p className="text-xs text-foreground/60">
            Session-level traces, tool latency, provider/model usage, guardrail checks, and permanent evaluation runs.
          </p>
        </div>
        <Link
          href="/dashboard/admin"
          className="rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-semibold text-foreground hover:bg-muted"
        >
          ← Back to Admin Portal
        </Link>
      </div>

      <AgentObservabilityPanel />
    </div>
  );
}
