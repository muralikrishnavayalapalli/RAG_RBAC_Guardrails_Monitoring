"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Icon from "../../components/Icon";
import Composer from "../../components/chat/Composer";
import Message from "../../components/chat/Message";
import Sidebar from "../../components/chat/Sidebar";
import SourcePanel from "../../components/chat/SourcePanel";
import { clearChats, earlierQuestions, loadChats, newChat, saveChats } from "../../lib/chat-history.mjs";
import { readEvents } from "../../lib/chat-stream.mjs";
import { roleName } from "../../lib/roles.mjs";
import { readSources } from "../../lib/sources.mjs";

const NO_INFORMATION = "I'm sorry, I don't have that information in our records.";
const REFUSED = /^(Out-of-Scope:|Security Violation:)\s*/i;

const SUGGESTIONS = {
  hr: ["How many vacancies are open and how many onboarding checklists are pending?", "What is the average salary in each department?", "Who has more than 28 days of leave balance?"],
  finance: ["How much budget is remaining and how many invoices are pending approval?", "How do expense claims get approved?", "Compare the revenue of Q1 and Q4 2024"],
  engineering: ["How many sprint tasks are incomplete?", "How many incidents are still open?", "What is the release process?"],
  marketing: ["Compare the marketing results of Q1, Q2 and Q3", "Can a campaign launch without approval?", "What goes in a campaign brief?"],
  general: ["What is the leave policy?", "How do I register a visitor?", "What are the office timings?"],
};
SUGGESTIONS.admin = ["How much budget is remaining, how many vacancies are open and how many incidents are under investigation?", SUGGESTIONS.hr[1], SUGGESTIONS.finance[1]];

function scopeOf(role) {
  if (role === "admin") return "Searches the documents of all departments";
  if (role === "general") return "Searches the documents for the whole company";
  return `Searches ${roleName(role)} documents and the documents for the whole company`;
}

export default function ChatPage() {
  const router = useRouter();
  const abortRef = useRef(null);
  const listRef = useRef(null);
  const [session, setSession] = useState(null);
  const [chats, setChats] = useState(() => [newChat()]);
  const [currentId, setCurrentId] = useState(chats[0].id);
  const [draft, setDraft] = useState("");
  const [active, setActive] = useState(false);
  const [step, setStep] = useState("");
  const [open, setOpen] = useState(null); // { messageId, number, claim }
  const [menuOpen, setMenuOpen] = useState(false);
  const [pageError, setPageError] = useState("");

  const chat = chats.find((item) => item.id === currentId) || chats[0];
  const messages = chat.messages;

  useEffect(() => {
    let mounted = true;
    fetch("/api/auth/session", { cache: "no-store" })
      .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.authenticated) return router.replace("/login");
        if (!mounted) return;
        const saved = loadChats(data.username, window.sessionStorage);
        if (saved.length) {
          setChats(saved);
          setCurrentId(saved[0].id);
        }
        setSession(data);
      })
      .catch(() => mounted && setPageError("Your session could not be checked. Refresh the page."));
    return () => {
      mounted = false;
      abortRef.current?.abort();
    };
  }, [router]);

  useEffect(() => {
    if (session) saveChats(session.username, chats, window.sessionStorage);
  }, [session, chats]);

  // Show the start of the newest question, so that a long answer is read from the top.
  const newestId = messages.at(-1)?.id;
  useEffect(() => {
    if (newestId) listRef.current?.lastElementChild?.scrollIntoView({ block: "start" });
  }, [newestId]);

  const closePanel = useCallback(() => setOpen(null), []);

  const change = (chatId, messageId, patch) => setChats((all) => all.map((item) => item.id !== chatId ? item : {
    ...item, messages: item.messages.map((message) => message.id === messageId ? { ...message, ...patch } : message),
  }));

  async function ask(text) {
    const question = text.trim();
    if (!question || abortRef.current) return;
    const controller = new AbortController();
    abortRef.current = controller;
    const chatId = chat.id;
    const id = Date.now();
    const update = (patch) => change(chatId, id, patch);
    const fail = (answer) => update({ status: "error", answer, sources: [] });

    setDraft("");
    setOpen(null);
    setActive(true);
    setStep("checking");
    // The chat with the newest question moves to the top of the list.
    setChats((all) => [{ ...chat, messages: [...messages, { id, question, answer: "", sources: [], status: "pending" }] }, ...all.filter((item) => item.id !== chatId)]);

    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, earlier: earlierQuestions(messages) }),
        signal: controller.signal,
      });
      if (response.status === 401) {
        fail("Your session has expired. Please sign in again.");
        return router.replace("/login");
      }
      if (!response.ok || !response.body) {
        const data = await response.json().catch(() => ({}));
        return fail(data.detail || "The assistant could not process this request.");
      }

      let answer = "";
      let finished = false;
      await readEvents(response.body, (event) => {
        if (event.event === "processing") {
          setStep("processing");
          if (event.understood) update({ understood: event.understood });
        } else if (event.event === "token") {
          answer += event.token || "";
        } else if (event.event === "done") {
          finished = true;
          update({
            answer, status: "complete", noInformation: answer === NO_INFORMATION, sources: readSources(event.sources),
            answerId: event.answer_id, next: (event.next_questions || []).filter((item) => typeof item === "string"),
          });
        } else if (event.event === "error") {
          finished = true;
          const message = event.message || "The request could not be completed.";
          update({ status: "error", answer: message.replace(REFUSED, ""), refused: REFUSED.test(message), sources: [] });
        }
      });
      if (!finished) fail("The connection ended before the answer was complete.");
    } catch (error) {
      if (error.name === "AbortError") update({ status: "stopped", answer: "" });
      else fail("The server cannot be reached. Please check your connection.");
    } finally {
      abortRef.current = null;
      setActive(false);
    }
  }

  async function rate(message, helpful) {
    change(chat.id, message.id, { rating: helpful, ratingNote: "" });
    const response = await fetch("/api/feedback", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answer_id: message.answerId, helpful }),
    }).catch(() => null);
    const data = await response?.json().catch(() => ({}));
    change(chat.id, message.id, { ratingNote: response?.ok ? "Thank you. The admin sees the file names, not your question." : data?.detail || "Your rating could not be saved." });
  }

  function select(id) {
    abortRef.current?.abort();
    setCurrentId(id);
    setOpen(null);
    setMenuOpen(false);
  }

  function startNew() {
    const empty = chats.find((item) => !item.messages.length) || newChat();
    setChats((all) => [empty, ...all.filter((item) => item.messages.length)]);
    select(empty.id);
  }

  function remove(id) {
    if (id === chat.id) abortRef.current?.abort();
    const rest = chats.filter((item) => item.id !== id);
    const left = rest.length ? rest : [newChat()];
    setChats(left);
    if (id === chat.id) {
      setCurrentId(left[0].id);
      setOpen(null);
    }
  }

  const logout = useCallback(async () => {
    abortRef.current?.abort();
    setSession(null); // without a user, nothing is saved again
    clearChats(window.sessionStorage);
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }, [router]);

  if (!session) {
    return <main className="flex min-h-screen items-center justify-center px-4 text-sm text-muted">{pageError || "Checking your session…"}</main>;
  }

  const suggestions = SUGGESTIONS[session.role] || SUGGESTIONS.general;
  const asked = new Set(messages.map((message) => message.question));
  const nextFor = (message, index) => index === messages.length - 1 && ["complete", "error"].includes(message.status)
    ? [...(message.next || []), ...suggestions].filter((question) => !asked.has(question)).slice(0, 3) : [];
  const openSources = messages.find((message) => message.id === open?.messageId)?.sources;
  const composer = (
    <Composer value={draft} onChange={setDraft} onSend={ask} onStop={() => abortRef.current?.abort()} active={active}
      scope={scopeOf(session.role)} placeholder={messages.length ? "Ask a follow-up question" : "Ask about company documents"} />
  );

  return (
    <div className="flex min-h-screen bg-surface">
      <Sidebar session={session} chats={chats} currentId={chat.id} open={menuOpen} onNew={startNew} onSelect={select} onDelete={remove} onClose={() => setMenuOpen(false)} onLogout={logout} />

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-border bg-surface px-2 py-2 md:hidden">
          <button type="button" onClick={() => setMenuOpen(true)} aria-label="Open menu" aria-expanded={menuOpen} className="rounded-md p-2 hover:bg-soft"><Icon name="menu" /></button>
          <p className="font-bold tracking-tight">Knowledge Desk</p>
          <button type="button" onClick={startNew} aria-label="New chat" className="ml-auto rounded-md p-2 hover:bg-soft"><Icon name="plus" /></button>
        </header>

        {messages.length === 0 ? (
          <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-4 py-10">
            <h1 className="mb-6 text-3xl font-bold leading-tight tracking-tight">What do you need to know, {session.username}?</h1>
            {composer}
            <ul className="mt-8 divide-y divide-border border-y border-border">
              {suggestions.map((question) => (
                <li key={question}><button type="button" onClick={() => ask(question)} className="w-full py-3 text-left hover:text-accent">{question}</button></li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 md:px-8">
            <div ref={listRef} className="flex-1" aria-live="polite">
              {messages.map((message, index) => (
                <Message key={message.id} message={message} step={step} last={index === messages.length - 1}
                  open={open?.messageId === message.id ? open : null} next={nextFor(message, index)}
                  onOpen={(number, claim) => setOpen({ messageId: message.id, number, claim: claim || message.answer })}
                  onRate={(helpful) => rate(message, helpful)} onAsk={ask} />
              ))}
            </div>
            <div className="sticky bottom-0 bg-surface pb-3 pt-2">{composer}</div>
          </div>
        )}
      </main>

      {openSources && <SourcePanel sources={openSources} open={open} onClose={closePanel} onSelect={(number) => setOpen((current) => ({ ...current, number }))} />}
    </div>
  );
}
