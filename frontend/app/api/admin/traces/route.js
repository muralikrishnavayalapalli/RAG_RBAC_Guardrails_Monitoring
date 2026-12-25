import { NextResponse } from "next/server";

const API_BASE = process.env.RAG_API_BASE_URL || "http://127.0.0.1:8000";

export async function GET(request) {
  const raw = request.cookies.get("rag_session")?.value;
  if (!raw) {
    return NextResponse.json({ detail: "Authentication required" }, { status: 401 });
  }

  let session;
  try {
    session = JSON.parse(raw);
    if (!session.access_token || !session.role) throw new Error("Invalid session payload");
  } catch {
    const response = NextResponse.json({ detail: "Invalid session" }, { status: 401 });
    response.cookies.set("rag_session", "", { path: "/", maxAge: 0, httpOnly: true, sameSite: "lax" });
    return response;
  }

  if (session.role !== "admin") {
    return NextResponse.json({ detail: "Admin role required" }, { status: 403 });
  }

  try {
    const upstream = await fetch(`${API_BASE}/api/v1/traces`, {
      method: "GET",
      headers: { Authorization: `Bearer ${session.access_token}`, Accept: "application/json" },
      cache: "no-store",
    });
    const contentType = upstream.headers.get("content-type") || "";
    const body = contentType.includes("application/json")
      ? await upstream.json().catch(() => ({}))
      : { detail: await upstream.text().catch(() => "Request trace request failed") };
    const response = NextResponse.json(body, { status: upstream.status });
    if (upstream.status === 401) {
      response.cookies.set("rag_session", "", { path: "/", maxAge: 0, httpOnly: true, sameSite: "lax" });
    }
    return response;
  } catch {
    return NextResponse.json({ detail: "Unable to reach the request trace service." }, { status: 502 });
  }
}
