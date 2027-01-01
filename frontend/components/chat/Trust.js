import { trustOf } from "../../lib/sources.mjs";

const STYLES = {
  official: "text-accent",
  verified: "text-accent",
  open: "rounded bg-amber-100 px-1.5 text-warn",
};

/** "Official", "Verified" or "Not reviewed": can I rely on this document? */
export default function Trust({ source }) {
  const [label, help, kind] = trustOf(source);
  return <span title={help} className={`whitespace-nowrap text-xs font-semibold ${STYLES[kind]}`}>{label}</span>;
}
