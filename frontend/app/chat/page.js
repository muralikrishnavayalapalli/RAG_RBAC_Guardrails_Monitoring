"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const NO_INFORMATION = "I'm sorry, I don't have that information in our records.";

function parseSource(source) {
  const match = source.match(/^\[([^\]]+)\]\s*([^:]+):\s*["“]?([\s\S]*?)["”]?\s*$/);
  if (!match) return { department: "Source", fileName: "Source text", excerpt: source };
  return {
    department: match[1].trim(),
    fileName: match[2].trim(),
    excerpt: match[3].trim().replace(/^["“]/, "").replace(/["”]$/, "").trim(),
  };
}

function parseSseFrame(frame) {
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart())
    .join("\n");
  if (!data) return null;
  try {
    return JSON.parse(data);
  } catch {
    return null;
  }
}

export default function ChatPage() {
  const router = useRouter();
  const abortRef = useRef(null);
  const submittingRef = useRef(false);
  const bottomRef = useRef(null);
  const [session, setSession] = useState(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [active, setActive] = useState(false);
  const [streamState, setStreamState] = useState("");
  const [pageError, setPageError] = useState("");

  useEffect(() => {
    let mounted = true;
    fetch("/api/auth/session", { cache: "no-store" })
      .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.authenticated) {
          router.replace("/login");
          return;
        }
        if (mounted) setSession(data);
      })
      .catch(() => {
        if (mounted) setPageError("Unable to check your session. Refresh the page or sign in again.");
      })
      .finally(() => {
        if (mounted) setSessionLoading(false);
      });
    return () => {
      mounted = false;
      abortRef.current?.abort();
    };
  }, [router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, streamState]);

  const logout = useCallback(async () => {
    abortRef.current?.abort();
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }, [router]);

  async function submitQuestion(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || active || submittingRef.current) return;

    submittingRef.current = true;
    setQuestion("");
    setPageError("");
    setActive(true);
    setStreamState("checking");
    const userMessage = { id: Date.now(), question: text, answer: "", sources: [], status: "pending" };
    setMessages((current) => [...current, userMessage]);
    const controller = new AbortController();
    abortRef.current = controller;

    const updateLast = (patch) => setMessages((current) =>
      current.map((message, index) => index === current.length - 1 ? { ...message, ...patch } : message),
    );

    try {
      const params = new URLSearchParams({ question: text });
      const response = await fetch(`/api/chat/stream?${params.toString()}`, {
        method: "GET",
        headers: { Accept: "text/event-stream" },
        cache: "no-store",
        signal: controller.signal,
      });

      if (response.status === 401) {
        updateLast({ status: "error", answer: "Your session has expired. Please sign in again." });
        router.replace("/login");
        return;
      }
      if (!response.ok || !response.body) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "The assistant could not process this request.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let answer = "";
      let sources = [];
      let finalStatus = "complete";
      let receivedDone = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";

        for (const frame of frames) {
          const event = parseSseFrame(frame);
          if (!event) continue;

          if (event.event === "metadata") {
            setSession((current) => current ? { ...current, role: event.role || current.role } : current);
          } else if (event.event === "checking") {
            setStreamState("checking");
          } else if (event.event === "processing") {
            setStreamState("processing");
          } else if (event.event === "token") {
            answer += event.token || "";
            updateLast({ answer, status: "complete" });
          } else if (event.event === "done") {
            receivedDone = true;
            sources = Array.isArray(event.sources) ? event.sources.filter((source) => typeof source === "string") : [];
            updateLast({ answer, sources, status: "complete", noInformation: answer === NO_INFORMATION });
          } else if (event.event === "error") {
            finalStatus = "error";
            updateLast({ answer: event.message || "The request was blocked or could not be completed.", status: "error", sources: [] });
          }
        }
      }

      if (finalStatus === "complete" && !receivedDone) {
        updateLast({ status: "error", answer: "The stream ended before completion was confirmed." });
      }
    } catch (error) {
      if (error.name === "AbortError") {
        updateLast({ status: "stopped", answer: "Response stopped." });
      } else {
        updateLast({ status: "error", answer: error.message || "Something went wrong while receiving the answer." });
      }
    } finally {
      abortRef.current = null;
      submittingRef.current = false;
      setActive(false);
      setStreamState("");
    }
  }

  function stopResponse() {
    abortRef.current?.abort();
  }

  if (sessionLoading) {
    return <main className="flex min-h-screen items-center justify-center text-sm text-muted">Checking your session…</main>;
  }

  return (
    <main className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-4 md:px-8">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand font-bold text-white">K</span>
            <div>
              <p className="font-semibold">Knowledge Desk</p>
              <p className="text-xs text-muted">Company assistant</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {session && <div className="hidden text-right sm:block"><p className="text-sm font-medium">{session.username}</p><p className="text-xs capitalize text-muted">{session.role} role</p></div>}
            {session?.role === "admin" && <button onClick={() => router.push("/admin/audit")} className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium hover:bg-slate-50">Audit</button>}
            <button onClick={logout} className="rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium hover:bg-slate-50">Sign out</button>
          </div>
        </div>
      </header>

      <section className="mx-auto flex min-h-[calc(100vh-73px)] max-w-5xl flex-col px-4 py-6 md:px-8">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold">Ask your company knowledge</h1>
          <p className="mt-2 text-sm text-muted">Answers are generated from the records your account is allowed to access.</p>
        </div>

        {pageError && <p role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{pageError}</p>}

        <div className="flex-1 space-y-5 pb-6" aria-live="polite">
          {messages.length === 0 && (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-xl text-brand">✦</div>
              <h2 className="mt-4 font-semibold">What would you like to know?</h2>
              <p className="mt-2 text-sm text-muted">Ask a question about policies, procedures, or internal documentation.</p>
            </div>
          )}

          {messages.map((message) => (
            <article key={message.id} className="space-y-4">
              <div className="ml-auto max-w-[90%] rounded-2xl rounded-br-md bg-brand px-5 py-3 text-white md:max-w-[75%]">
                <p className="whitespace-pre-wrap">{message.question}</p>
              </div>
              <div className="max-w-[95%] rounded-2xl rounded-bl-md border border-slate-200 bg-white p-5 shadow-sm md:max-w-[85%]">
                {message.status === "pending" && !message.answer ? (
                  <div className="flex items-center gap-3 text-sm text-muted">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-brand" />
                    {streamState === "processing" ? "Searching records and preparing an answer…" : "Checking your question…"}
                  </div>
                ) : (
                  <div className="answer-markdown">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.answer}</ReactMarkdown>
                  </div>
                )}
                {message.status === "error" && <p className="mt-3 text-xs text-red-600">Request refused or failed</p>}
                {message.noInformation && <p className="mt-3 text-xs text-muted">No matching information was found in the available records.</p>}
                {message.status === "stopped" && <p className="mt-2 text-xs text-muted">You stopped this response.</p>}
                {message.sources?.length > 0 && (
                  <details className="mt-5 border-t border-slate-100 pt-4">
                    <summary className="cursor-pointer text-sm font-semibold text-brand">Sources ({message.sources.length})</summary>
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                      {message.sources.map((source, index) => {
                        const parsed = parseSource(source);
                        return (
                          <article key={index} className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
                            <div className="flex items-start justify-between gap-3">
                              <span className="rounded-full bg-blue-100 px-2.5 py-1 text-xs font-semibold uppercase tracking-wide text-blue-800">{parsed.department}</span>
                              <span className="text-xs font-medium text-muted">Source {index + 1}</span>
                            </div>
                            <p className="mt-3 break-words font-semibold text-slate-800">{parsed.fileName}</p>
                            <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-muted">Excerpt</p>
                            <p className="mt-1 whitespace-pre-wrap break-words leading-6 text-slate-600">{parsed.excerpt}</p>
                          </article>
                        );
                      })}
                    </div>
                  </details>
                )}
              </div>
            </article>
          ))}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={submitQuestion} className="sticky bottom-0 rounded-2xl border border-slate-200 bg-white p-3 shadow-panel">
          <label htmlFor="question" className="sr-only">Ask a question</label>
          <div className="flex items-end gap-3">
            <textarea id="question" rows={2} value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => {
              if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
              event.preventDefault();
              if (!question.trim() || active || submittingRef.current) return;
              event.currentTarget.form?.requestSubmit();
            }} disabled={active} placeholder="Ask a question about company knowledge…" className="max-h-40 min-h-[52px] flex-1 resize-y rounded-xl border-0 px-3 py-2 outline-none focus:ring-2 focus:ring-blue-100 disabled:bg-slate-50" />
            {active ? (
              <button type="button" onClick={stopResponse} className="rounded-xl border border-slate-200 px-4 py-3 text-sm font-semibold hover:bg-slate-50">Stop</button>
            ) : (
              <button type="submit" disabled={!question.trim()} className="rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">Send</button>
            )}
          </div>
          <p className="mt-2 px-2 text-xs text-muted">The assistant answers each question independently; it does not retain prior chat turns as context.</p>
        </form>
      </section>
    </main>
  );
}
