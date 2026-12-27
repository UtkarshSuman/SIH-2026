/** Admin-only proxy returning RAG system status (vector store, LLM providers, doc count). */
import { NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/server/auth/config";
import { getRagStatus } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function GET() {
  const session = await getServerSession(authOptions);
  if (!session?.user || !["ADMIN", "SUPER_ADMIN"].includes(session.user.role)) {
    return NextResponse.json({ ok: false, error: "Forbidden — Admin access required" }, { status: 403 });
  }
  try {
    const status = await getRagStatus();
    return NextResponse.json(status);
  } catch (err) {
    return NextResponse.json(
      { ok: false, error: (err as Error).message },
      { status: 502 }
    );
  }
}
