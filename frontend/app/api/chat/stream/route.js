import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function clearSession(response) {
  response.cookies.set("rag_session", "", {
    httpOnly: true,
    secure: process.env.AUTH_COOKIE_SECURE === "true",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return response;
}

export async function GET(request) {
  const raw = request.cookies.get("rag_session")?.value;
  if (!raw) {
    return NextResponse.json({ detail: "Your session has expired. Please sign in again." }, { status: 401 });
  }

  let session;
  try {
    session = JSON.parse(raw);
    if (!session.access_token) throw new Error("Missing access token");
  } catch {
    return clearSession(NextResponse.json({ detail: "Invalid session. Please sign in again." }, { status: 401 }));
  }

  const question = new URL(request.url).searchParams.get("question");
  if (!question?.trim()) {
    return NextResponse.json({ detail: "Question is required" }, { status: 400 });
  }

  const apiBase = process.env.RAG_API_BASE_URL || "http://127.0.0.1:8000";
  const upstreamUrl = new URL("/api/v1/chat/stream", apiBase);
  upstreamUrl.searchParams.set("question", question);

  try {
    const upstream = await fetch(upstreamUrl, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${session.access_token}`,
        Accept: "text/event-stream",
      },
      cache: "no-store",
      signal: request.signal,
    });

    if (upstream.status === 401) {
      return clearSession(NextResponse.json({ detail: "Your session has expired. Please sign in again." }, { status: 401 }));
    }

    if (!upstream.ok || !upstream.body) {
      const payload = await upstream.json().catch(() => ({}));
      return NextResponse.json(
        { detail: payload.detail || "The chat service could not accept this request." },
        { status: upstream.status || 502 },
      );
    }

    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return NextResponse.json({ detail: "Could not connect to the chat service." }, { status: 502 });
  }
}
