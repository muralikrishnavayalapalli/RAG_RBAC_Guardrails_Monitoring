"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { clearChats, loadChat, saveChat } from "../../lib/chat-history.mjs";
import { sourceNote } from "../../lib/documents.mjs";
import { roleName } from "../../lib/roles.mjs";
import { readSources } from "../../lib/sources.mjs";

const NO_INFORMATION = "I'm sorry, I don't have that information in our records.";

const MAX_QUESTION_LENGTH = 1000; // the API has the same limit

const SUGGESTIONS = {
  hr: ["How many vacancies are open?", "What is the average salary in each department?", "Who has more than 28 days of leave balance?"],
  finance: ["How much budget is remaining?", "What is stuck with invoices?", "How do expense claims get approved?"],
  engineering: ["How many sprint tasks are incomplete?", "How many incidents are still open?", "What is the release process?"],
  marketing: ["Can a campaign launch without approval?", "What goes in a campaign brief?", "How do I request a campaign review?"],
  general: ["What is the leave policy?", "How do I register a visitor?", "What are the office timings?"],
};
SUGGESTIONS.admin = [SUGGESTIONS.hr[0], SUGGESTIONS.finance[0], SUGGESTIONS.engineering[0]];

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
  const [session, setSession] = useState(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [active, setActive] = useState(false);
  const [streamState, setStreamState] = useState("");
  const [pageError, setPageError] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [copiedId, setCopiedId] = useState(null);

  useEffect(() => {
    let mounted = true;
    fetch("/api/auth/session", { cache: "no-store" })
      .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.authenticated) {
          router.replace("/login");
          return;
        }
        if (mounted) {
          setMessages(loadChat(data.username, window.sessionStorage));
          setSession(data);
        }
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
    if (session) saveChat(session.username, messages, window.sessionStorage);
  }, [session, messages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages, streamState]);

  const logout = useCallback(async () => {
    abortRef.current?.abort();
    setSessionLoading(true);
    setSession(null); // without a user, nothing is saved again
    clearChats(window.sessionStorage);
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }, [router]);

  async function submitQuestion(event, suggestion) {
    event?.preventDefault();
    const text = (suggestion || question).trim();
    if (!text || text.length > MAX_QUESTION_LENGTH || active || submittingRef.current) return;

    submittingRef.current = true;
    setQuestion("");
    if (inputRef.current) inputRef.current.style.height = "auto";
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
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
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
            sources = readSources(event.sources);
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

  function newChat() {
    abortRef.current?.abort();
    setMessages([]);
    setQuestion("");
    setPageError("");
    setMenuOpen(false);
    if (inputRef.current) inputRef.current.style.height = "auto";
  }

  async function copyAnswer(message) {
    try {
      await navigator.clipboard.writeText(message.answer);
      setCopiedId(message.id);
    } catch {
      setPageError("Could not copy. Select the text and copy it manually.");
    }
  }

  if (sessionLoading) {
    return <main className="flex min-h-screen items-center justify-center text-sm text-muted">Checking your session…</main>;
  }

  const empty = messages.length === 0;
  const navButton = "w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-soft";

  const tooLong = question.trim().length > MAX_QUESTION_LENGTH;

  const composer = (
    <form onSubmit={submitQuestion} className="rounded-xl border border-border bg-surface p-2 focus-within:border-muted">
      <label htmlFor="question" className="sr-only">Ask a question</label>
      <div className="flex items-end gap-2">
        <textarea ref={inputRef} id="question" rows={1} value={question} disabled={active}
          onChange={(event) => { setQuestion(event.target.value); event.target.style.height = "auto"; event.target.style.height = `${Math.min(event.target.scrollHeight, 120)}px`; }}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            if (!question.trim() || active || submittingRef.current) return;
            event.currentTarget.form?.requestSubmit();
          }}
          placeholder="Ask about company knowledge" className="max-h-[120px] flex-1 resize-none bg-transparent px-3 py-2 text-sm leading-5 outline-none" />
        {active ? (
          <button key="stop" type="button" onClick={stopResponse} aria-label="Stop" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent text-white hover:bg-accentHover">
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><rect width="12" height="12" rx="2" fill="currentColor" /></svg>
          </button>
        ) : (
          <button key="send" type="submit" disabled={!question.trim() || tooLong} aria-label="Send" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent text-white hover:bg-accentHover disabled:opacity-40">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </button>
        )}
      </div>
      {tooLong && (
        <p role="alert" className="px-3 pt-1 text-xs text-error">
          Your question has {question.trim().length.toLocaleString("en-US")} characters. The limit is {MAX_QUESTION_LENGTH.toLocaleString("en-US")}.
        </p>
      )}
    </form>
  );

  return (
    <main className="min-h-screen bg-surface md:pl-60">
      <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-border bg-surface px-4 py-3 md:hidden">
        <button type="button" onClick={() => setMenuOpen(true)} aria-expanded={menuOpen} className="rounded-lg border border-border px-3 py-1 text-sm">Menu</button>
        <p className="font-semibold">Knowledge Desk</p>
      </header>
      {menuOpen && <button type="button" aria-label="Close menu" onClick={() => setMenuOpen(false)} className="fixed inset-0 z-20 bg-black/20 md:hidden" />}

      <aside className={`fixed inset-y-0 left-0 z-30 w-60 flex-col border-r border-border bg-sidebar p-3 md:flex ${menuOpen ? "flex" : "hidden"}`}>
        <p className="px-3 py-2 font-semibold">Knowledge Desk</p>
        <button type="button" onClick={newChat} className="mt-2 rounded-lg border border-border bg-surface px-3 py-2 text-left text-sm font-medium hover:bg-soft">New chat</button>
        <nav className="mt-4 space-y-1">
          <button type="button" onClick={() => router.push("/documents")} className={navButton}>Documents</button>
        </nav>
        {session?.role === "admin" && (
          <nav className="space-y-1">
            <button type="button" onClick={() => router.push("/admin/audit")} className={navButton}>Audit</button>
            <button type="button" onClick={() => router.push("/admin/traces")} className={navButton}>Request traces</button>
          </nav>
        )}
        <div className="mt-auto border-t border-border pt-3">
          <p className="px-3 text-sm font-medium">{session?.username}</p>
          <p className="px-3 pb-2 text-xs text-muted">{roleName(session?.role)} role</p>
          <button type="button" onClick={logout} className={navButton}>Sign out</button>
        </div>
      </aside>

      <section className={`mx-auto flex min-h-[calc(100vh-57px)] w-full max-w-[760px] flex-col px-4 md:min-h-screen ${empty ? "justify-center py-8" : "pt-8"}`}>
        {pageError && <p role="alert" className="mb-4 rounded-lg border border-error p-3 text-sm text-error">{pageError}</p>}

        {empty ? (
          <div>
            <h1 className="text-2xl font-semibold">Hi {session?.username}, how can I help?</h1>
            <p className="mb-5 mt-1 text-sm text-muted">Answers come from the documents your role can access.</p>
            {composer}
            <ul className="mt-4">
              {(SUGGESTIONS[session?.role] || SUGGESTIONS.general).map((example) => (
                <li key={example}>
                  <button type="button" disabled={active} onClick={() => submitQuestion(null, example)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-soft">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="shrink-0 text-accent" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></svg>
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            <div className="flex-1 space-y-8 pb-6" aria-live="polite">
              {messages.map((message) => {
                const refusal = /^(Out-of-Scope:|Security Violation:)/i.test(message.answer.trim());
                const failed = message.status === "error" && !refusal;
                return (
                  <article key={message.id} className="space-y-4">
                    <div className="flex justify-end">
                      <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-xl bg-soft px-4 py-2 text-sm">{message.question}</p>
                    </div>
                    <div className="text-sm">
                      {message.status === "pending" && !message.answer ? (
                        <p className="animate-pulse text-muted">{streamState === "processing" ? "Searching records and preparing an answer…" : "Checking your question…"}</p>
                      ) : (
                        <div className={`answer-markdown ${failed ? "rounded-lg border border-error p-3 !text-error" : refusal || message.noInformation ? "rounded-lg bg-sidebar p-3 !text-muted" : ""}`}>
                          <ReactMarkdown remarkPlugins={[remarkGfm]} disallowedElements={["img", "a"]} unwrapDisallowed>{message.answer}</ReactMarkdown>
                        </div>
                      )}
                      {failed && <p className="mt-2 text-xs font-medium text-error">Request failed</p>}
                      {message.status === "stopped" && <p className="mt-2 text-xs text-muted">You stopped this response.</p>}
                      {message.sources?.length > 0 && (
                        <details className="mt-3">
                          <summary className="cursor-pointer font-medium text-muted">Sources ({message.sources.length})</summary>
                          <ul className="mt-2 divide-y divide-border rounded-xl border border-border">
                            {message.sources.map((source) => (
                              <li key={source.number}>
                                <details className="px-3 py-2">
                                  <summary className="cursor-pointer break-words">
                                    [{source.number}] {source.title}
                                    <span className="mt-1 block text-xs text-muted">
                                      {[source.department, source.section, source.date].filter(Boolean).join(", ")}
                                      {sourceNote(source) && <strong className="block font-medium">{sourceNote(source)}</strong>}
                                    </span>
                                  </summary>
                                  <p className="mt-2 whitespace-pre-wrap break-words leading-6 text-muted">{source.passage}</p>
                                  <p className="mt-2 break-all text-xs text-muted">File: {source.fileName}</p>
                                </details>
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                      {message.status === "complete" && message.answer && (
                        <button type="button" onClick={() => copyAnswer(message)} className="mt-2 rounded-md px-2 py-1 text-xs text-muted hover:bg-soft">{copiedId === message.id ? "Copied" : "Copy"}</button>
                      )}
                    </div>
                  </article>
                );
              })}
              <div ref={bottomRef} className="scroll-mb-28" />
            </div>
            <div className="sticky bottom-0 bg-surface pb-4 pt-2">{composer}</div>
          </>
        )}
      </section>
    </main>
  );
}
