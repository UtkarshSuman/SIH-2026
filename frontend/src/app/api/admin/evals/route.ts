import { NextRequest, NextResponse } from "next/server";
import { getAgentEvals } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  try {
    const limitParam = Number(req.nextUrl.searchParams.get("limit") ?? "20");
    const limit = Number.isFinite(limitParam) ? Math.min(Math.max(1, limitParam), 100) : 20;
    const data = await getAgentEvals(limit);
    return NextResponse.json(data);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Failed to load eval history";
    return NextResponse.json({ ok: false, error: msg }, { status: 502 });
  }
}
