import { NextResponse } from "next/server";
import { callApi, fail, readSession } from "../../../../lib/session";

export const maxDuration = 60; // reading and indexing a large file takes some seconds

/** /api/documents/... -> the same path in the API, with the token of the user. */
async function forward(request, { params }) {
  const session = readSession(request);
  if (!session) return fail(401, "Your session has expired. Please sign in again.");
  const parts = (await params).path || [];
  const path = ["/api/v1/documents", ...parts.map(encodeURIComponent)].join("/");
  const upstream = await callApi(path, {
    session,
    method: request.method,
    body: request.method === "POST" ? await request.text() : undefined,
  });
  if (!upstream) return fail(502, "The server cannot be reached. Please try again in a minute.");
  const data = await upstream.json().catch(() => ({}));
  return upstream.ok ? NextResponse.json(data) : fail(upstream.status, data.detail || "The request failed.");
}

export { forward as GET, forward as POST, forward as DELETE };
