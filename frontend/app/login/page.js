"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { keepOnlyChats } from "../../lib/chat-history.mjs";
import { DEMO_ACCOUNTS, DEMO_OWNERS, roleName } from "../../lib/roles.mjs";

const DEMO = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const FIELD = "mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 outline-none focus:border-accent";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);

  async function signIn(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    const timer = setTimeout(() => setSlow(true), 4000);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok) {
        keepOnlyChats(data.username, window.sessionStorage);
        router.replace("/chat");
        return;
      }
      setError(data.detail || "Sign in failed. Please try again.");
    } catch {
      setError("The server cannot be reached. Please check your connection.");
    } finally {
      clearTimeout(timer);
      setSlow(false);
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-sidebar px-4 py-10">
      <div className="w-full max-w-sm">
        <h1 className="text-2xl font-semibold">Knowledge Desk</h1>
        <p className="mt-1 text-sm text-muted">Ask about company documents. You see only what your role may read.</p>

        <form onSubmit={signIn} className="mt-6 rounded-xl border border-border bg-surface p-6">
          <label htmlFor="username" className="block text-sm font-medium">Username</label>
          <input id="username" autoComplete="username" autoCapitalize="none" required value={username} onChange={(event) => setUsername(event.target.value)} className={FIELD} />

          <label htmlFor="password" className="mt-4 block text-sm font-medium">Password</label>
          <input id="password" type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} className={FIELD} />

          {error && <p role="alert" className="mt-4 text-sm text-error">{error}</p>}

          <button type="submit" disabled={busy} className="mt-6 w-full rounded-lg bg-accent px-4 py-2 font-medium text-white hover:bg-accentHover disabled:opacity-60">
            {busy ? "Signing in…" : "Sign in"}
          </button>
          {slow && <p role="status" className="mt-3 text-sm text-muted">The free server is waking up. This can take a minute.</p>}
        </form>

        {DEMO && (
          <section className="mt-6">
            {[["Try a demo account", DEMO_ACCOUNTS], ["Department owners (they approve documents)", DEMO_OWNERS]].map(([title, accounts]) => (
              <div key={title} className="mb-4">
                <h2 className="text-sm font-medium">{title}</h2>
                <div className="mt-2 grid grid-cols-3 gap-2">
                  {accounts.map((account) => (
                    <button key={account.username} type="button" aria-pressed={username === account.username}
                      aria-label={accounts === DEMO_OWNERS ? `${roleName(account.role)} owner` : roleName(account.role)}
                      onClick={() => { setUsername(account.username); setPassword(account.password); setError(""); }}
                      className={`rounded-lg border px-2 py-2 text-sm hover:bg-soft ${username === account.username ? "border-accent bg-soft" : "border-border bg-surface"}`}>
                      {roleName(account.role)}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            <p className="mt-2 text-xs text-muted">The company and all its data are invented.</p>
          </section>
        )}
      </div>
    </main>
  );
}
