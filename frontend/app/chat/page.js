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
    excerpt: match[3].trim().replace(/^["“]/, "").replace(/["”]$/, "").replace(/[*_~`>#|]/g, "").trim(),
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
  const inputRef = useRef(null);
  const [expandedSources, setExpandedSources] = useState({});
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
    if (inputRef.current) inputRef.current.style.height = "40px";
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
      <header className="sticky top-0 z-10 border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 md:px-8">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-md border border-border text-sm font-semibold text-accent">KD</span>
            <div>
              <p className="font-semibold">Knowledge Desk</p>
              <p className="text-xs text-muted">Company assistant</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {session && <div className="hidden text-right sm:block"><p className="text-sm font-medium">{session.username}</p><p className="text-xs capitalize text-muted">{session.role} role</p></div>}
            {session?.role === "admin" && <button onClick={() => router.push("/admin/audit")} className="rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-canvas">Audit</button>}
            <button onClick={logout} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Sign out</button>
          </div>
        </div>
      </header>

      <section className="mx-auto flex min-h-[calc(100vh-65px)] w-full max-w-6xl flex-col px-4 py-5 md:px-8">
        <div className="mb-6">
          <h1 className="text-lg font-semibold">Company knowledge</h1>
          <p className="mt-2 text-sm text-muted">Answers are generated from the records your account is allowed to access.</p>
        </div>

        {pageError && <p role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{pageError}</p>}

        <div className="flex-1 space-y-5 pb-6" aria-live="polite">
          {messages.length === 0 && (
            <div className="rounded-lg border border-border bg-surface p-5">
              <p className="text-sm font-medium">Try asking</p>
              <div className="mt-3 flex flex-wrap gap-2 text-sm">{["What is the leave policy?", "Summarize the latest department report", "How does invoice approval work?"].map((example) => <button key={example} type="button" onClick={() => setQuestion(example)} className="rounded-md border border-border px-3 py-2 text-left text-muted hover:border-accent hover:text-accent">{example}</button>)}</div>
            </div>
          )}

          {messages.map((message) => (
            <article key={message.id} className="space-y-3">
              <div className="flex justify-end">
                <div className="w-fit max-w-[90%] rounded-xl rounded-br-sm bg-userBubble px-4 py-3 text-text md:max-w-[70%]">
                  <p className="whitespace-pre-wrap">{message.question}</p>
                </div>
              </div>
              <div className="flex justify-start">
                <div className="w-fit max-w-[90%] rounded-xl rounded-bl-sm border border-border bg-surface px-4 py-3 text-text md:max-w-[70%]">
                {message.status === "pending" && !message.answer ? (
                  <div className="flex items-center gap-3 text-sm text-muted">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-brand" />
                    {streamState === "processing" ? "Searching records and preparing an answer…" : "Checking your question…"}
                  </div>
                ) : (
                  <div className={message.status === "error" && !/^(Out-of-Scope:|Security Violation:)/i.test(message.answer.trim()) ? "answer-markdown rounded-md border border-error/30 bg-error/5 p-3 text-error" : /^(Out-of-Scope:|Security Violation:)/i.test(message.answer.trim()) ? "answer-markdown rounded-md bg-canvas p-3 text-muted" : message.noInformation ? "answer-markdown rounded-md bg-canvas p-3 text-muted" : "answer-markdown"}>
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.answer}</ReactMarkdown>
                  </div>
                )}
                {message.status === "error" && !/^(Out-of-Scope:|Security Violation:)/i.test(message.answer.trim()) && <p className="mt-3 text-xs font-medium text-error">Request failed</p>}
                {message.noInformation && <p className="mt-3 text-xs text-muted">No matching information was found in the available records.</p>}
                {message.status === "stopped" && <p className="mt-2 text-xs text-muted">You stopped this response.</p>}
                {message.sources?.length > 0 && (
                  <details className="mt-4 border-t border-border pt-3">
                    <summary className="cursor-pointer text-sm font-semibold text-accent">Retrieved sources ({message.sources.length})</summary>
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                      {message.sources.map((source, index) => {
                        const parsed = parseSource(source);
                        return (
                          <article key={index} className="rounded-md border border-border bg-canvas p-3 text-sm">
                            <div className="flex items-start justify-between gap-3">
                              <span className="rounded border border-border bg-surface px-2 py-1 text-xs font-medium text-muted">{parsed.department}</span>
                              <span className="text-xs font-medium text-muted">Source {index + 1}</span>
                            </div>
                            <p className="mt-3 break-words font-semibold text-text">{parsed.fileName}</p>
                            <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-muted">Excerpt</p>
                            <p className={`mt-1 break-words text-sm leading-6 text-muted ${expandedSources[`${message.id}:${index}`] ? "whitespace-pre-wrap" : "line-clamp-3"}`}>{parsed.excerpt}</p>
                            {parsed.excerpt.length > 180 && <button type="button" onClick={() => setExpandedSources((current) => ({ ...current, [`${message.id}:${index}`]: !current[`${message.id}:${index}`] }))} className="mt-1 text-xs font-medium text-accent hover:text-accentHover">{expandedSources[`${message.id}:${index}`] ? "Show less" : "Show more"}</button>}
                          </article>
                        );
                      })}
                    </div>
                  </details>
                )}
                </div>
              </div>
            </article>
          ))}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={submitQuestion} className="mt-4 rounded-lg border border-border bg-surface p-2">
          <label htmlFor="question" className="sr-only">Ask a question</label>
          <div className="flex items-end gap-3">
            <textarea ref={inputRef} id="question" rows={1} value={question} onChange={(event) => { setQuestion(event.target.value); event.target.style.height = "auto"; event.target.style.height = `${Math.min(event.target.scrollHeight, 120)}px`; }} onKeyDown={(event) => {
              if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
              event.preventDefault();
              if (!question.trim() || active || submittingRef.current) return;
              event.currentTarget.form?.requestSubmit();
            }} disabled={active} placeholder="Ask a question about company knowledge…" className="max-h-[120px] min-h-[40px] flex-1 resize-none overflow-y-auto rounded-md border-0 bg-transparent px-3 py-2 text-sm leading-5 outline-none disabled:bg-canvas" />
            {active ? (
              <button type="button" onClick={stopResponse} className="rounded-md border border-border px-3 py-2 text-sm font-medium text-accent hover:bg-canvas">Stop</button>
            ) : (
              <button type="submit" disabled={!question.trim()} className="rounded-md bg-accent px-3 py-2 text-sm font-medium text-white hover:bg-accentHover disabled:cursor-not-allowed disabled:opacity-50">Send</button>
            )}
          </div>
          <p className="mt-2 px-2 text-xs text-muted">Enter to send · Shift+Enter for a new line</p>
        </form>
      </section>
    </main>
  );
}
