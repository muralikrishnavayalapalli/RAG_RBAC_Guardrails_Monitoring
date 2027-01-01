import { useState } from "react";
import { answerWithSources } from "../../lib/sources.mjs";
import Icon from "../Icon";
import Answer from "./Answer";
import Sources from "./Sources";

const ACTION = "flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-muted hover:bg-soft disabled:hover:bg-transparent";

function Steps({ step }) {
  const steps = ["Checking your question", "Reading the documents and writing the answer"];
  const current = step === "processing" ? 1 : 0;
  return (
    <div role="status" className="max-w-sm">
      <ol className="space-y-2 text-sm">
        {steps.map((name, number) => (
          <li key={name} className={`flex items-center gap-2 ${number > current ? "text-muted opacity-60" : ""}`}>
            <span className={`flex h-5 w-5 items-center justify-center rounded-full ${number < current ? "bg-accent text-white" : "border border-border"}`}>{number < current && <Icon name="check" size={12} />}</span>{name}
          </li>
        ))}
      </ol>
      <div className="step-bar mt-3" />
    </div>
  );
}

function Actions({ message, onRate }) {
  const [copied, setCopied] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(answerWithSources(message.answer, message.sources));
      setCopied("Copied");
    } catch {
      setCopied("Copying is blocked. Select the text instead.");
    }
  }
  return (
    <div className="-ml-2 mt-3 flex flex-wrap items-center gap-1">
      <button type="button" onClick={copy} className={ACTION}><Icon name={copied === "Copied" ? "check" : "copy"} size={15} />{copied || "Copy"}</button>
      {message.answerId && [[true, "up", "Helpful"], [false, "down", "Not helpful"]].map(([helpful, icon, label]) => (
        (message.rating === undefined || message.rating === helpful) && (
          <button key={icon} type="button" disabled={message.rating !== undefined} aria-pressed={message.rating === helpful} onClick={() => onRate(helpful)} className={`${ACTION} ${message.rating === helpful ? "text-accent" : ""}`}><Icon name={icon} size={15} />{label}</button>
        )
      ))}
      <span role="status" className="text-xs text-muted">{message.ratingNote}</span>
    </div>
  );
}

/** One question with its answer, its documents and the possible next questions. */
export default function Message({ message, step, open, onOpen, onRate, onAsk, next, last }) {
  const pending = message.status === "pending";
  const failed = message.status === "error" && !message.refused;
  return (
    <article className={`scroll-mt-16 border-b border-border py-8 last:border-0 md:scroll-mt-0 ${last ? "min-h-[70vh]" : ""}`}>
      <h2 className="whitespace-pre-wrap break-words text-xl font-semibold leading-snug">{message.question}</h2>
      {message.understood && <p className="mt-1.5 flex gap-2 text-sm text-muted"><Icon name="turn" size={16} className="mt-0.5" /><span>Understood as: {message.understood}</span></p>}
      <div className="mt-4">
        {pending && <Steps step={step} />}
        {!pending && message.answer && (
          message.refused || failed || message.noInformation
            ? (
              <div role={failed ? "alert" : undefined} className={`border-l-4 py-1 pl-4 ${failed ? "border-error" : "border-border"}`}>
                <p>{message.answer}</p>
                {message.noInformation && <p className="mt-1 text-sm text-muted">The documents you may read do not answer this. Try other words, or ask the department.</p>}
              </div>
            )
            : <Answer text={message.answer} count={message.sources.length} open={open} onOpen={onOpen} />
        )}
        {message.status === "stopped" && <p className="text-sm text-muted">You stopped this answer.</p>}
        {(failed || message.status === "stopped") && <button type="button" onClick={() => onAsk(message.question)} className="mt-3 flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-semibold hover:border-accent"><Icon name="retry" size={15} />Ask again</button>}
        {message.status === "complete" && (
          <>
            <Sources message={message} openNumber={open?.number} onOpen={onOpen} />
            {!message.noInformation && <Actions message={message} onRate={onRate} />}
          </>
        )}
        {next.length > 0 && (
          <section className="mt-6">
            <h3 className="text-sm font-semibold">Ask next</h3>
            <ul className="mt-1 divide-y divide-border">
              {next.map((question) => (
                <li key={question}><button type="button" onClick={() => onAsk(question)} className="flex w-full items-start gap-2.5 py-2.5 text-left text-sm hover:text-accent"><Icon name="turn" size={16} className="mt-0.5 text-muted" />{question}</button></li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </article>
  );
}
