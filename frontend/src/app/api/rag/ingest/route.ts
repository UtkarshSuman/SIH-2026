/**
 * Admin-only proxy for RAG document ingestion.
 * Supports BOTH:
 *   - multipart/form-data file upload (.pdf, .txt, .md) → /api/v1/rag/ingest-file
 *   - application/json pasted text                     → /api/v1/rag/ingest
 *
 * Adds X-API-Key server-side (never exposed to browser).
 */
import { NextRequest, NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/server/auth/config";
import { ingestDocument, ingestDocumentFile } from "@/server/services/rag-client";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const session = await getServerSession(authOptions);
  if (!session?.user || !["ADMIN", "SUPER_ADMIN"].includes(session.user.role)) {
    return NextResponse.json({ success: false, error: "Forbidden — Admin access required" }, { status: 403 });
  }

  try {
    const contentType = req.headers.get("content-type") || "";
    if (contentType.includes("multipart/form-data")) {
      const formData = await req.formData();
      const file = formData.get("file");
      if (!file || !(file instanceof Blob)) {
        return NextResponse.json({ success: false, error: "No file provided" }, { status: 400 });
      }
      const forwardForm = new FormData();
      const filename = (file as File).name || "upload.txt";
      forwardForm.append("file", file, filename);
      const result = await ingestDocumentFile(forwardForm);
      return NextResponse.json(result);
    }

    const body = await req.json();
    if (!body?.title?.trim() || !body?.content?.trim()) {
      return NextResponse.json(
        { success: false, error: "Title and content are both required." },
        { status: 400 }
      );
    }
    const result = await ingestDocument({
      title: body.title.trim(),
      sourceType: body.sourceType || "text",
      content: body.content,
    });
    return NextResponse.json(result);
  } catch (err) {
    return NextResponse.json(
      { success: false, error: (err as Error).message },
      { status: 502 }
    );
  }
}
