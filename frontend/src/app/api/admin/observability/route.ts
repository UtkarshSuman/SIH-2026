import { NextRequest, NextResponse } from "next/server";
import { getAgentObservability } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  try {
    const limitParam = Number(req.nextUrl.searchParams.get("limit") ?? "200");
    const limit = Number.isFinite(limitParam) ? Math.min(Math.max(10, limitParam), 1000) : 200;
    const data = await getAgentObservability(limit);
    return NextResponse.json(data);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Failed to load observability";
    return NextResponse.json({ ok: false, error: msg }, { status: 502 });
  }
}
