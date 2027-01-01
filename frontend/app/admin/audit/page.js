"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { clearChats } from "../../../lib/chat-history.mjs";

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

const ACTIONS = { CHAT: "Question", STREAM: "Question", LOGIN: "Sign in", UPLOAD: "Upload", REVIEW: "Review", DELETE: "Delete", FEEDBACK: "Rating" };
const STATUSES = { PASSED: "Answered", NO_ANSWER: "No answer", FAILED: "Failed", WRONG_PASSWORD: "Wrong password", LOCKED: "Locked", WAITING: "Waiting for approval", "NOT REVIEWED": "Added, not reviewed", VERIFIED: "Approved", REJECTED: "Rejected", DELETED: "Deleted", HELPFUL: "Helpful", NOT_HELPFUL: "Not helpful" };
const PROBLEMS = /^(FAILED|WRONG_PASSWORD|LOCKED|BLOCKED|REJECTED|NOT_HELPFUL|NO_ANSWER)/;

function RecentEvents({ events }) {
  return (
    <section className="mt-5 overflow-hidden rounded-lg border border-border bg-surface">
      <h2 className="border-b border-border px-4 py-3 font-semibold">Recent events</h2>
      {events?.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="bg-canvas text-xs text-muted">
              <tr>{["Time", "User", "Role", "Action", "Result", "Files"].map((name) => <th key={name} scope="col" className="px-4 py-3 font-medium">{name}</th>)}</tr>
            </thead>
            <tbody>
              {events.map((event, index) => (
                <tr key={index} className="border-t border-border align-top">
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums">{event.timestamp ? new Date(event.timestamp).toLocaleString() : "—"}</td>
                  <td className="px-4 py-3">{event.username}</td>
                  <td className="px-4 py-3">{event.role}</td>
                  <td className="whitespace-nowrap px-4 py-3">{ACTIONS[event.action] || event.action}</td>
                  <td className={`min-w-28 px-4 py-3 ${PROBLEMS.test(event.status) ? "text-error" : ""}`}>{(event.action === "LOGIN" && event.status === "PASSED" ? "Signed in" : STATUSES[event.status]) || event.status.replace("BLOCKED: ", "Blocked: ")}</td>
                  <td className="break-words px-4 py-3">{[...new Set(event.sources)].join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="p-4 text-sm text-muted">No events recorded.</p>}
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
    clearChats(window.sessionStorage);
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
          <p className="mt-2 text-sm text-muted">Who signed in, who asked and which files were read. Questions and answers are never saved here.</p>
        </div>
        {loading && <p className="rounded-md border border-border bg-surface p-4 text-sm text-muted">Loading audit summary…</p>}
        {error && <p role="alert" className="rounded-md border border-error/30 bg-error/5 p-4 text-sm text-error">{error}</p>}
        {summary && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
              {[
                ["Questions", summary.total_events],
                ["Answered", summary.passed],
                ["No answer found", summary.no_answer],
                ["Blocked", summary.blocked],
                ["Failed", summary.failed],
                ["Failed sign-ins", summary.logins ? summary.logins.wrong_password + summary.logins.locked : null],
              ].map(([label, value]) => (
                <article key={label} className="rounded-lg border border-border bg-surface p-4">
                  <p className="text-sm text-muted">{label}</p>
                  <p className="mt-2 break-words text-xl font-semibold tabular-nums">{value ?? "—"}</p>
                </article>
              ))}
            </div>
            <div className="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
              <CountList title="Questions by role" values={summary.by_role} />
              <CountList title="Questions by user" values={summary.by_user} />
              <CountList title="Blocked reasons" values={summary.blocked_reasons} />
              <CountList title={`Files in answers rated “not helpful” (${summary.feedback?.not_helpful ?? 0} of ${(summary.feedback?.helpful ?? 0) + (summary.feedback?.not_helpful ?? 0)} ratings)`} values={summary.not_helpful_files} />
            </div>
            <RecentEvents events={summary.recent} />
          </>
        )}
      </section>
    </main>
  );
}
