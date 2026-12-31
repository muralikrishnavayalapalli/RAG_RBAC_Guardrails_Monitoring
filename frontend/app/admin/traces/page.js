"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { clearChats } from "../../../lib/chat-history.mjs";

function formatTime(value) {
  return Number.isFinite(Number(value)) ? `${Number(value).toFixed(2)} ms` : "—";
}

function StatusLabel({ status }) {
  const normalized = String(status || "unknown").toLowerCase();
  const error = normalized === "error";
  const refused = normalized === "refused";
  return (
    <span className={`inline-flex rounded-md px-2 py-1 text-xs font-medium ${error ? "bg-error/5 text-error" : refused ? "bg-canvas text-muted" : "bg-userBubble text-accent"}`}>
      {normalized}
    </span>
  );
}

export default function TracesPage() {
  const router = useRouter();
  const [session, setSession] = useState(null);
  const [traces, setTraces] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let mounted = true;
    async function load() {
      try {
        const sessionResponse = await fetch("/api/auth/session", { cache: "no-store" });
        const identity = await sessionResponse.json().catch(() => ({}));
        if (!sessionResponse.ok || !identity.authenticated) {
          router.replace("/login");
          return;
        }
        if (identity.role !== "admin") {
          router.replace("/chat");
          return;
        }
        if (mounted) setSession(identity);

        const response = await fetch("/api/admin/traces", { cache: "no-store" });
        const data = await response.json().catch(() => ({}));
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 403) {
          if (mounted) setError("The API denied access. Request trace access requires the current admin role.");
          return;
        }
        if (!response.ok) throw new Error(data.detail || "Could not load request traces.");
        if (mounted) setTraces(Array.isArray(data.traces) ? data.traces : []);
      } catch (loadError) {
        if (mounted) setError(loadError.message || "Unable to load request traces.");
      } finally {
        if (mounted) setLoading(false);
      }
    }
    load();
    return () => { mounted = false; };
  }, [router]);

  const summary = useMemo(() => {
    const requests = traces.length;
    const refusals = traces.filter((trace) => trace.status === "refused").length;
    const errors = traces.filter((trace) => trace.status === "error").length;
    const cacheHits = traces.filter((trace) => trace.cache_hit).length;
    const averageTime = requests
      ? traces.reduce((total, trace) => total + (Number(trace.total_ms) || 0), 0) / requests
      : 0;
    return { requests, refusals, errors, cacheHits, averageTime };
  }, [traces]);

  const selected = traces.find((trace) => trace.request_id === selectedId) || null;

  async function logout() {
    clearChats(window.sessionStorage);
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 md:px-8">
          <div>
            <p className="font-semibold">Knowledge Desk</p>
            <p className="text-xs text-muted">Admin · Request traces</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {session && <span className="hidden text-sm text-muted sm:inline">{session.username}</span>}
            <button onClick={() => router.push("/admin/audit")} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Audit</button>
            <button onClick={() => router.push("/chat")} className="rounded-md border border-border px-3 py-2 text-sm font-medium hover:bg-canvas">Back to chat</button>
            <button onClick={logout} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Sign out</button>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-4 py-8 md:px-8">
        <div className="mb-6">
          <h1 className="text-lg font-semibold">Request traces</h1>
          <p className="mt-2 text-sm text-muted">Content-free operational telemetry: prompts, answers, usernames and tokens are not recorded here.</p>
          <p className="mt-1 text-xs text-muted">Traces are held in memory and reset when the backend restarts.</p>
        </div>

        {loading && <p className="rounded-md border border-border bg-surface p-4 text-sm text-muted">Loading request traces…</p>}
        {error && <p role="alert" className="rounded-md border border-error/30 bg-error/5 p-4 text-sm text-error">{error}</p>}

        {!loading && !error && (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {[
                ["Requests", summary.requests],
                ["Refusals", summary.refusals],
                ["Errors", summary.errors],
                ["Cache hits", summary.cacheHits],
                ["Average time", formatTime(summary.averageTime)],
              ].map(([label, value]) => (
                <article key={label} className="rounded-lg border border-border bg-surface p-4">
                  <p className="text-sm text-muted">{label}</p>
                  <p className="mt-2 text-xl font-semibold tabular-nums">{value}</p>
                </article>
              ))}
            </div>

            <section className="mt-5 overflow-hidden rounded-lg border border-border bg-surface">
              <div className="border-b border-border px-4 py-3">
                <h2 className="text-sm font-semibold">Recent requests</h2>
                <p className="mt-1 text-xs text-muted">Select a row to inspect its recorded steps.</p>
              </div>
              {traces.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] text-left text-sm">
                    <thead className="bg-canvas text-xs text-muted">
                      <tr>
                        {["Timestamp", "Role", "Status", "Cache hit", "Total time", "Docs"].map((heading) => (
                          <th key={heading} scope="col" className="px-4 py-3 font-medium">{heading}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {traces.map((trace) => (
                        <tr key={trace.request_id} className={`border-t border-border ${selectedId === trace.request_id ? "bg-userBubble" : "hover:bg-canvas"}`}>
                          <td className="px-4 py-3">
                            <button className="text-left text-accent underline-offset-2 hover:underline" onClick={() => setSelectedId(selectedId === trace.request_id ? null : trace.request_id)}>
                              {trace.timestamp ? new Date(trace.timestamp).toLocaleString() : "—"}
                            </button>
                          </td>
                          <td className="px-4 py-3">{trace.role || "unknown"}</td>
                          <td className="px-4 py-3"><StatusLabel status={trace.status} /></td>
                          <td className="px-4 py-3">{trace.cache_hit ? "Yes" : "No"}</td>
                          <td className="px-4 py-3 tabular-nums">{formatTime(trace.total_ms)}</td>
                          <td className="px-4 py-3 tabular-nums">{Array.isArray(trace.document_ids) ? trace.document_ids.length : 0}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="p-4 text-sm text-muted">No request traces have been recorded yet.</p>}
            </section>

            {selected && (
              <section aria-label="Request step timeline" className="mt-5 rounded-lg border border-border bg-surface">
                <div className="flex items-start justify-between gap-4 border-b border-border px-4 py-3">
                  <div>
                    <h2 className="text-sm font-semibold">Step timeline</h2>
                    <p className="mt-1 text-xs text-muted">{selected.timestamp ? new Date(selected.timestamp).toLocaleString() : "Timestamp unavailable"} · {selected.role || "unknown"} · {selected.request_id}</p>
                  </div>
                  <button onClick={() => setSelectedId(null)} className="rounded-md border border-border px-3 py-1.5 text-xs font-medium hover:bg-canvas">Close</button>
                </div>
                {Array.isArray(selected.steps) && selected.steps.length ? (
                  <ol className="divide-y divide-border">
                    {selected.steps.map((step, index) => (
                      <li key={`${selected.request_id}-${index}`} className="grid gap-3 px-4 py-4 md:grid-cols-[150px_100px_100px_1fr]">
                        <div>
                          <p className="text-sm font-medium">{step.step || "Step"}</p>
                          <p className="mt-1 text-xs text-muted">{step.timestamp ? new Date(step.timestamp).toLocaleTimeString() : ""}</p>
                        </div>
                        <div><StatusLabel status={step.status} /></div>
                        <p className="text-sm tabular-nums">{formatTime(step.elapsed_ms)}</p>
                        <div className="text-sm">
                          {step.decision && <p><span className="text-muted">Decision:</span> {step.decision}</p>}
                          {step.reason_code && <p className="mt-1"><span className="text-muted">Reason:</span> {step.reason_code}</p>}
                        </div>
                      </li>
                    ))}
                  </ol>
                ) : <p className="p-4 text-sm text-muted">No step details recorded.</p>}
                <div className="border-t border-border px-4 py-3">
                  <p className="text-xs font-medium text-muted">Document IDs</p>
                  {selected.document_ids?.length ? (
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {selected.document_ids.map((docId) => <li key={docId} className="rounded-md border border-border bg-canvas px-2 py-1 font-mono text-xs">{docId}</li>)}
                    </ul>
                  ) : <p className="mt-1 text-sm text-muted">No document IDs recorded.</p>}
                </div>
              </section>
            )}
          </>
        )}
      </section>
    </main>
  );
}
