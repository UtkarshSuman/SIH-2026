/** Admin-only proxy to list ingested RAG documents. */
import { NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/server/auth/config";
import { listRagDocuments } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function GET() {
  const session = await getServerSession(authOptions);
  if (!session?.user || !["ADMIN", "SUPER_ADMIN"].includes(session.user.role)) {
    return NextResponse.json({ success: false, error: "Forbidden — Admin access required" }, { status: 403 });
  }
  try {
    const data = await listRagDocuments();
    return NextResponse.json(data);
  } catch (err) {
    return NextResponse.json(
      { success: false, documents: [], total: 0, error: (err as Error).message },
      { status: 502 }
    );
  }
}
