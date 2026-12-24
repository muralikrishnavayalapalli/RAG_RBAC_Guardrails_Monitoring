"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);

    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setError(data.detail || "Unable to sign in. Check your credentials and try again.");
        return;
      }

      router.replace("/chat");
      router.refresh();
    } catch {
      setError("Could not reach the sign-in service. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen px-5 py-10 md:px-10">
      <div className="mx-auto grid min-h-[calc(100vh-5rem)] max-w-6xl overflow-hidden rounded-3xl bg-white shadow-panel md:grid-cols-[1.05fr_.95fr]">
        <section className="flex flex-col justify-between bg-ink p-8 text-white md:p-12">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand text-lg font-bold">K</span>
            <span className="text-sm font-semibold tracking-wide">KNOWLEDGE DESK</span>
          </div>
          <div className="my-12 max-w-md">
            <p className="mb-4 text-sm font-semibold uppercase tracking-[.18em] text-blue-200">Company knowledge, securely</p>
            <h1 className="text-3xl font-semibold leading-tight md:text-4xl">Answers grounded in your organization&apos;s knowledge.</h1>
            <p className="mt-5 leading-7 text-slate-300">Sign in to ask questions about approved company policies, procedures, and documentation.</p>
          </div>
          <p className="text-xs text-slate-400">Access and answers are governed by your organization&apos;s account permissions.</p>
        </section>

        <section className="flex items-center justify-center p-8 md:p-12">
          <form onSubmit={handleSubmit} className="w-full max-w-sm" aria-label="Sign in">
            <p className="text-sm font-semibold text-brand">WELCOME BACK</p>
            <h2 className="mt-2 text-2xl font-semibold">Sign in to your account</h2>
            <p className="mt-2 text-sm leading-6 text-muted">Use your company account to continue.</p>

            <label htmlFor="username" className="mt-8 block text-sm font-medium">Username</label>
            <input id="username" name="username" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 outline-none transition focus:border-brand" />

            <label htmlFor="password" className="mt-5 block text-sm font-medium">Password</label>
            <input id="password" name="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 outline-none transition focus:border-brand" />

            {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

            <button type="submit" disabled={busy} className="mt-7 w-full rounded-xl bg-brand px-4 py-3 font-semibold text-white transition hover:bg-blue-700 disabled:cursor-wait disabled:opacity-60">
              {busy ? "Signing in…" : "Sign in"}
            </button>
            <p className="mt-5 text-center text-xs leading-5 text-muted">Your session is stored in a secure, server-managed cookie.</p>
          </form>
        </section>
      </div>
    </main>
  );
}
