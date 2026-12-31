"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

function CountList({ title, values }) {
  const entries = Object.entries(values || {}).sort((a, b) => b[1] - a[1]);
  return (
    <section className="rounded-lg border border-border bg-surface p-4">
      <h2 className="font-semibold">{title}</h2>
      {entries.length ? (
        <ul className="mt-4 space-y-3">
          {entries.map(([name, count]) => (
            <li key={name} className="flex items-center justify-between gap-4 text-sm">
              <span className="break-all text-slate-600">{name}</span>
              <span className="rounded-md bg-canvas px-2 py-1 font-semibold tabular-nums">{count}</span>
            </li>
          ))}
        </ul>
      ) : <p className="mt-3 text-sm text-muted">No events recorded.</p>}
    </section>
  );
}

export default function AuditPage() {
  const router = useRouter();
  const [session, setSession] = useState(null);
  const [summary, setSummary] = useState(null);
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

        const response = await fetch("/api/audit/summary", { cache: "no-store" });
        const data = await response.json().catch(() => ({}));
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 403) {
          if (mounted) setError("The API denied access. Audit access is controlled by your current server-side role.");
          return;
        }
        if (!response.ok) throw new Error(data.detail || "Could not load audit summary.");
        if (mounted) setSummary(data);
      } catch (loadError) {
        if (mounted) setError(loadError.message || "Unable to load the audit summary.");
      } finally {
        if (mounted) setLoading(false);
      }
    }
    load();
    return () => { mounted = false; };
  }, [router]);

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 md:px-8">
          <div>
            <p className="font-semibold">Knowledge Desk</p>
            <p className="text-xs text-muted">Admin · Security audit summary</p>
          </div>
          <div className="flex items-center gap-3">
            {session && <span className="hidden text-sm text-muted sm:inline">{session.username}</span>}
            <button onClick={() => router.push("/admin/traces")} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Request traces</button>
            <button onClick={() => router.push("/chat")} className="rounded-md border border-border px-3 py-2 text-sm font-medium hover:bg-canvas">Back to chat</button>
            <button onClick={logout} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Sign out</button>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-4 py-8 md:px-8">
        <div className="mb-6">
          <h1 className="text-lg font-semibold">Audit overview</h1>
          <p className="mt-2 text-sm text-muted">Aggregated security audit counts. This view does not expose raw prompts or individual log entries.</p>
        </div>
        {loading && <p className="rounded-md border border-border bg-surface p-4 text-sm text-muted">Loading audit summary…</p>}
        {error && <p role="alert" className="rounded-md border border-error/30 bg-error/5 p-4 text-sm text-error">{error}</p>}
        {summary && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {[
                ["Total events", summary.total_events],
                ["Passed", summary.passed],
                ["Blocked", summary.blocked],
                ["Last event", summary.last_event_at ? new Date(summary.last_event_at).toLocaleString() : "—"],
              ].map(([label, value]) => (
                <article key={label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <p className="text-sm text-muted">{label}</p>
                  <p className="mt-2 break-words text-xl font-semibold tabular-nums">{value ?? "—"}</p>
                </article>
              ))}
            </div>
            <div className="mt-5 grid gap-5 md:grid-cols-2">
              <CountList title="Events by role" values={summary.by_role} />
              <CountList title="Events by user" values={summary.by_user} />
              <CountList title="Events by action" values={summary.by_action} />
              <CountList title="Blocked reasons" values={summary.blocked_reasons} />
            </div>
          </>
        )}
      </section>
    </main>
  );
}
