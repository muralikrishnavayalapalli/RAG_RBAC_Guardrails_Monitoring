import { NextResponse } from "next/server";
import { callApi, fail, readSession } from "../../../lib/session";

export async function POST(request) {
  const session = readSession(request);
  if (!session) return fail(401, "Your session has expired. Please sign in again.");
  const upstream = await callApi("/api/v1/feedback", { session, method: "POST", body: await request.text() });
  if (!upstream) return fail(502, "The server cannot be reached. Please try again in a minute.");
  const data = await upstream.json().catch(() => ({}));
  return upstream.ok ? NextResponse.json(data) : fail(upstream.status, data.detail || "The request failed.");
}
