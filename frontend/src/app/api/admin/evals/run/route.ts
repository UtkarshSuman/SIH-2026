import { NextRequest, NextResponse } from "next/server";
import { runAgentEval } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  try {
    const modeParam = (req.nextUrl.searchParams.get("mode") ?? "offline").toLowerCase();
    const mode = modeParam === "live" ? "live" : "offline";
    const data = await runAgentEval(mode);
    return NextResponse.json(data);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Failed to run evaluation";
    return NextResponse.json({ ok: false, error: msg }, { status: 502 });
  }
}
