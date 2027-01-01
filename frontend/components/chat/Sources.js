import { citedNumbers } from "../../lib/citations.mjs";
import Trust from "./Trust";

function Card({ source, open, onOpen }) {
  return (
    <li className="min-w-0">
      <button type="button" onClick={() => onOpen(source.number)} aria-pressed={open}
        className={`flex h-full w-full gap-3 rounded-lg border p-3 text-left hover:border-accent ${open ? "border-accent bg-sidebar" : "border-border"}`}>
        <span className={`citation !ml-0 shrink-0 ${open ? "!bg-marker !text-text" : ""}`}>{source.number}</span>
        <span className="flex min-w-0 flex-col gap-1">
          <span className="line-clamp-2 break-words text-sm font-semibold leading-snug">{source.title}</span>
          {source.section && <span className="line-clamp-1 break-words text-xs text-muted">{source.section}</span>}
          <span className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 text-xs text-muted">
            <Trust source={source} /><span>{source.department}</span>{source.date && <span className="tabular-nums">{source.date}</span>}
          </span>
        </span>
      </button>
    </li>
  );
}

/** First the documents that the answer uses, then the ones that were only read. */
export default function Sources({ message, openNumber, onOpen }) {
  const { sources, answer } = message;
  if (!sources?.length) return null;
  const cited = citedNumbers(answer, sources.length);
  const used = cited.length ? sources.filter((source) => cited.includes(source.number)) : sources;
  const others = sources.filter((source) => !used.includes(source));
  return (
    <section aria-label="Sources" className="mt-5">
      <h3 className="text-sm font-semibold">{used.length === 1 ? "The answer comes from this document" : `The answer comes from ${used.length} passages`}</h3>
      <ul className="mt-2 grid gap-2 sm:grid-cols-2">
        {used.map((source) => <Card key={source.number} source={source} open={openNumber === source.number} onOpen={onOpen} />)}
      </ul>
      {others.length > 0 && (
        <p className="mt-2 text-xs leading-6 text-muted">
          Also read, but not used:{" "}
          {others.map((source, index) => (
            <span key={source.number}>{index > 0 && ", "}<button type="button" onClick={() => onOpen(source.number)} className="text-left underline decoration-border underline-offset-4 hover:decoration-accent">{source.title}</button></span>
          ))}
        </p>
      )}
    </section>
  );
}
