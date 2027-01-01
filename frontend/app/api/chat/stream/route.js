import { callApi, fail, readSession } from "../../../../lib/session";

export const maxDuration = 60;

export async function POST(request) {
  const session = readSession(request);
  if (!session) return fail(401, "Your session has expired. Please sign in again.");

  const { question, earlier } = await request.json().catch(() => ({}));
  const upstream = await callApi("/api/v1/chat/stream", {
    session, method: "POST", body: JSON.stringify({ question, earlier }), signal: request.signal,
  });
  if (!upstream) return fail(502, "The server cannot be reached. Please try again in a minute.");
  if (upstream.status === 401) return fail(401, "Your session has expired. Please sign in again.");
  if (!upstream.ok) {
    const data = await upstream.json().catch(() => ({}));
    return fail(upstream.status, data.detail || "The assistant could not process this request.");
  }
  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
