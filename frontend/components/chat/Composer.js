import { useEffect, useRef } from "react";
import Icon from "../Icon";

const MAX_LENGTH = 1000; // the API has the same limit

export default function Composer({ value, onChange, onSend, onStop, active, scope, placeholder }) {
  const inputRef = useRef(null);
  const length = value.trim().length;
  const tooLong = length > MAX_LENGTH;
  const canSend = length > 0 && !tooLong && !active;

  useEffect(() => {
    const input = inputRef.current;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
  }, [value]);

  return (
    <form onSubmit={(event) => { event.preventDefault(); if (canSend) onSend(value); }}>
      <div className="flex items-end gap-2 rounded-xl border border-border bg-surface p-2 shadow-sm focus-within:border-accent">
        <label htmlFor="question" className="sr-only">Ask a question</label>
        <textarea ref={inputRef} id="question" rows={1} value={value} placeholder={placeholder} aria-describedby="scope"
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            if (canSend) onSend(value);
          }}
          className="max-h-40 min-w-0 flex-1 resize-none bg-transparent px-2 py-2 leading-6 outline-none placeholder:text-muted" />
        {active ? (
          <button type="button" onClick={onStop} className="flex h-10 items-center gap-2 rounded-lg bg-accent px-3 text-sm font-semibold text-white hover:bg-accentHover">
            <span className="h-2.5 w-2.5 rounded-sm bg-white" aria-hidden="true" />Stop
          </button>
        ) : (
          <button type="submit" disabled={!canSend} aria-label="Send" className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent text-white hover:bg-accentHover disabled:bg-soft disabled:text-muted"><Icon name="send" /></button>
        )}
      </div>
      {tooLong
        ? <p role="alert" className="mt-2 text-xs text-error">Your question has {length.toLocaleString("en-US")} characters. The limit is {MAX_LENGTH.toLocaleString("en-US")}.</p>
        : <p id="scope" className="mt-2 flex items-center gap-1.5 text-xs text-muted"><Icon name="lock" size={13} />{scope}</p>}
    </form>
  );
}
