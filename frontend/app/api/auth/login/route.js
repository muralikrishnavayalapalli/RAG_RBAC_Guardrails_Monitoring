import { NextResponse } from "next/server";

export const runtime = "nodejs";

const COOKIE_NAME = "rag_session";
const MAX_AGE_SECONDS = 60 * 60;

export async function POST(request) {
  let credentials;

  try {
    credentials = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 });
  }

  if (!credentials?.username || !credentials?.password) {
    return NextResponse.json({ detail: "Username and password are required" }, { status: 400 });
  }

  const apiBase = process.env.RAG_API_BASE_URL || "http://127.0.0.1:8000";

  try {
    const upstream = await fetch(new URL("/api/v1/auth/login", apiBase), {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        username: credentials.username,
        password: credentials.password,
      }),
      cache: "no-store",
    });

    const data = await upstream.json().catch(() => ({}));

    if (!upstream.ok) {
      return NextResponse.json(
        { detail: data.detail || "Sign in failed" },
        { status: upstream.status },
      );
    }

    if (!data.access_token || !data.username || !data.role || data.token_type?.toLowerCase() !== "bearer") {
      return NextResponse.json({ detail: "Unexpected authentication response from API" }, { status: 502 });
    }

    const response = NextResponse.json({ username: data.username, role: data.role });
    response.cookies.set(COOKIE_NAME, JSON.stringify({
      access_token: data.access_token,
      username: data.username,
      role: data.role,
    }), {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production" || process.env.AUTH_COOKIE_SECURE === "true",
      sameSite: "lax",
      path: "/",
      maxAge: MAX_AGE_SECONDS,
    });

    return response;
  } catch {
    return NextResponse.json({ detail: "Authentication service is unavailable" }, { status: 502 });
  }
}
