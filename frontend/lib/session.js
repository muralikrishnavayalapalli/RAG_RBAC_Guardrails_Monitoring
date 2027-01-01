import { NextResponse } from "next/server";

const COOKIE = "rag_session";
const API = process.env.RAG_API_BASE_URL || "http://127.0.0.1:8000";

function cookieOptions(maxAge) {
  const secure = process.env.AUTH_COOKIE_SECURE
    ? process.env.AUTH_COOKIE_SECURE === "true"
    : process.env.NODE_ENV === "production";
  return { httpOnly: true, secure, sameSite: "lax", path: "/", maxAge };
}

/** { access_token, username, role } or null. Browser code can never read the token. */
export function readSession(request) {
  try {
    const session = JSON.parse(request.cookies.get(COOKIE)?.value || "");
    return session.access_token && session.username && session.role ? session : null;
  } catch {
    return null;
  }
}

export function saveSession(response, session) {
  response.cookies.set(COOKIE, JSON.stringify(session), cookieOptions(60 * 60));
  return response;
}

export function clearSession(response) {
  response.cookies.set(COOKIE, "", cookieOptions(0));
  return response;
}

export function fail(status, detail) {
  const response = NextResponse.json({ detail }, { status });
  return status === 401 ? clearSession(response) : response;
}

/** Calls the API. Returns its response, or null if it cannot be reached. */
export async function callApi(path, { session, ...options } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (session) headers.Authorization = `Bearer ${session.access_token}`;
  try {
    return await fetch(new URL(path, API), { ...options, headers, cache: "no-store" });
  } catch {
    return null;
  }
}

/** For the admin pages: passes the JSON of the API on to the browser. */
export async function passJson(request, path) {
  const session = readSession(request);
  if (!session) return fail(401, "Please sign in again.");
  const upstream = await callApi(path, { session });
  if (!upstream) return fail(502, "The server cannot be reached. Please try again in a minute.");
  const data = await upstream.json().catch(() => ({}));
  return upstream.ok ? NextResponse.json(data) : fail(upstream.status, data.detail || "The request failed.");
}
