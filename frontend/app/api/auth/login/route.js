import { NextResponse } from "next/server";
import { callApi, saveSession } from "../../../../lib/session";

export const maxDuration = 60; // a free API server needs up to a minute to wake up

export async function POST(request) {
  const { username, password } = await request.json().catch(() => ({}));
  if (!username || !password) {
    return NextResponse.json({ detail: "Please enter your username and password." }, { status: 400 });
  }
  const upstream = await callApi("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
  const data = await upstream?.json().catch(() => null);
  if (!data || (upstream.ok && !data.access_token)) {
    return NextResponse.json({ detail: "The server cannot be reached. Please try again in a minute." }, { status: 502 });
  }
  if (!upstream.ok) return NextResponse.json({ detail: data.detail || "Sign in failed." }, { status: upstream.status });
  const { access_token, role } = data;
  return saveSession(NextResponse.json({ username: data.username, role }), { access_token, username: data.username, role });
}
