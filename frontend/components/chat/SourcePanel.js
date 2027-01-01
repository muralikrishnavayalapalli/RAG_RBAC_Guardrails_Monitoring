import { useEffect, useMemo, useRef } from "react";
import { findProof, readBlocks } from "../../lib/passage.mjs";
import { trustOf } from "../../lib/sources.mjs";
import Icon from "../Icon";
import Trust from "./Trust";

function Block({ block, number, marked }) {
  const isMarked = (place) => marked.includes(`${number}.${place}`);
  if (block.type === "table") {
    return (
      <div className="my-3 overflow-x-auto"><table className="min-w-full font-sans text-sm"><tbody>
        {block.rows.map((row, place) => (
          <tr key={place} className={isMarked(place) ? "marked" : ""}>
            {row.map((cell, column) => place === 0
              ? <th key={column} scope="col" className="border-b border-text py-1.5 pr-4 text-left font-semibold">{cell}</th>
              : <td key={column} className="border-b border-border py-1.5 pr-4 align-top">{cell}</td>)}
          </tr>
        ))}
      </tbody></table></div>
    );
  }
  const text = block.sentences.map((sentence, place) => (
    <span key={place}>{isMarked(place) ? <mark>{sentence}</mark> : sentence}{" "}</span>
  ));
  if (block.type === "heading") return <h4 className="mb-1 mt-4 font-sans text-base font-semibold first:mt-0">{text}</h4>;
  if (block.type === "item") return <p className="my-1 border-l-2 border-border pl-3">{text}</p>;
  return <p className="my-2">{text}</p>;
}

/** The document beside the answer: on a computer at the right, on a phone from below. */
export default function SourcePanel({ sources, open, onSelect, onClose }) {
  const source = sources.find((item) => item.number === open.number);
  const bodyRef = useRef(null);
  const closeRef = useRef(null);
  const blocks = useMemo(() => readBlocks(source?.passage), [source]);
  const marked = useMemo(() => findProof(blocks, open.claim), [blocks, open.claim]);

  useEffect(() => closeRef.current?.focus({ preventScroll: true }), []);
  useEffect(() => {
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  useEffect(() => {
    const body = bodyRef.current;
    const mark = body?.querySelector("mark, tr.marked");
    if (body) body.scrollTop = mark ? mark.getBoundingClientRect().top - body.getBoundingClientRect().top + body.scrollTop - 90 : 0;
  }, [blocks, marked]);

  if (!source) return null;
  return (
    <>
      <button type="button" tabIndex={-1} aria-label="Close the document" onClick={onClose} className="fixed inset-0 z-40 bg-black/30 lg:hidden" />
      <aside aria-label="Source document" className="fixed inset-x-0 bottom-0 z-40 flex h-[78vh] flex-col rounded-t-2xl bg-surface shadow-2xl lg:sticky lg:top-0 lg:h-screen lg:w-[26rem] lg:shrink-0 lg:rounded-none lg:border-l lg:border-border lg:shadow-none xl:w-[30rem]">
        <header className="border-b border-border px-5 pb-4 pt-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex gap-1.5" role="group" aria-label="Sources of this answer">
              {sources.map((item) => (
                <button key={item.number} type="button" onClick={() => onSelect(item.number)} aria-pressed={item.number === source.number} aria-label={`Source ${item.number}: ${item.title}`} className="citation !ml-0 !h-7 !min-w-7 !text-sm">{item.number}</button>
              ))}
            </div>
            <button ref={closeRef} type="button" onClick={onClose} aria-label="Close the document" className="rounded-md p-2 text-muted hover:bg-soft"><Icon name="close" /></button>
          </div>
          <h2 className="mt-3 break-words text-lg font-semibold leading-snug">{source.title}</h2>
          <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
            <Trust source={source} /><span>{source.department}</span>{source.date && <span className="tabular-nums">{source.date}</span>}
          </p>
          {source.review && source.review !== "official" && <p className="mt-2 text-sm text-muted">{trustOf(source)[1]}</p>}
        </header>
        <div ref={bodyRef} tabIndex={0} role="region" aria-label="Passage" className="document-text min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {blocks.map((block, number) => <Block key={number} block={block} number={number} marked={marked} />)}
        </div>
        <footer className="border-t border-border px-5 py-3 text-xs leading-5 text-muted">
          {marked.length > 0 && <p>The marked text fits the sentence in the answer best. It is found by comparing words.</p>}
          <p className="break-all">File: {source.fileName}</p>
        </footer>
      </aside>
    </>
  );
}
