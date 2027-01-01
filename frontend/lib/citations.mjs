/** Small steps on the answer before it is drawn: [1] becomes a button, number columns go to the right. */

const MARK = /\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g;
const BLOCKS = new Set(["p", "li", "tr", "h1", "h2", "h3", "h4", "blockquote"]);
const NUMBER = /^[\s₹$€£+\-–(]*\d[\d,.\s]*(?:%|[a-z]{1,8})?\)?$/i;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function textOf(node) {
  if (node.type === "text") return node.value;
  return (node.children || []).map(textOf).join(node.tagName === "tr" ? " " : "");
}

function walk(node, visit, block = null) {
  for (const child of [...(node.children || [])]) {
    if (child.type !== "element") continue;
    visit(child, node, block);
    walk(child, visit, BLOCKS.has(child.tagName) ? child : block);
  }
}

/** The sentence in front of the mark: this is what the source must prove. */
function claimBefore(text) {
  const clean = text.replace(MARK, " ").replace(/\s+/g, " ").trim().replace(/[.!?]+$/, "");
  return clean.split(/(?<=[.!?])\s+(?=[A-Z0-9₹])/).pop() || "";
}

/** "18 vacancies [1]" -> text + <cite data-number="1" data-claim="18 vacancies"> */
export function markCitations({ count }) {
  return (tree) => {
    const change = (parent, block) => {
      if (["code", "pre"].includes(parent.tagName)) return;
      const inside = block && BLOCKS.has(block.tagName) ? block : parent;
      const whole = textOf(inside);
      let from = 0;
      parent.children = parent.children.flatMap((child) => {
        if (child.type !== "text") return [child];
        const parts = [];
        let end = 0;
        for (const match of child.value.matchAll(MARK)) {
          const numbers = match[1].split(",").map(Number).filter((number) => number >= 1 && number <= count);
          if (!numbers.length) continue;
          const place = whole.indexOf(match[0], from);
          const claim = inside.tagName === "tr" ? whole.replace(MARK, " ").trim() : claimBefore(whole.slice(0, Math.max(place, 0)));
          from = place + match[0].length;
          const before = child.value.slice(end, match.index).replace(/\s+$/, "");
          if (before) parts.push({ type: "text", value: before });
          for (const number of numbers) {
            parts.push({ type: "element", tagName: "cite", properties: { dataNumber: String(number), dataClaim: claim }, children: [{ type: "text", value: String(number) }] });
          }
          end = match.index + match[0].length;
        }
        if (!parts.length) return [child];
        const rest = child.value.slice(end);
        return rest ? [...parts, { type: "text", value: rest }] : parts;
      });
    };
    const elements = [];
    walk(tree, (node, _parent, block) => elements.push([node, BLOCKS.has(node.tagName) ? node : block]));
    // A cell belongs to its row, also if it contains a paragraph.
    for (const [node, block] of elements) if (node.tagName !== "cite") change(node, block);
  };
}

/** A column of numbers is easier to compare when the last digits are below each other. */
export function alignNumbers() {
  return (tree) => walk(tree, (table) => {
    if (table.tagName !== "table") return;
    const rows = [];
    walk(table, (node) => node.tagName === "tr" && rows.push(node.children.filter((cell) => cell.type === "element")));
    const body = rows.slice(1);
    (rows[0] || []).forEach((_cell, column) => {
      const values = body.map((row) => row[column] && textOf(row[column]).replace(MARK, "").trim()).filter(Boolean);
      const kind = [["date", DATE], ["number", NUMBER]].find(([, pattern]) => values.length && values.every((value) => pattern.test(value)));
      if (kind) for (const row of rows) if (row[column]) row[column].properties = { ...row[column].properties, className: [kind[0]] };
    });
  });
}

/** Which sources the answer really uses. The others were only read. */
export function citedNumbers(answer, count) {
  const numbers = new Set([...String(answer).matchAll(MARK)].flatMap((match) => match[1].split(",").map(Number)));
  return [...numbers].filter((number) => number >= 1 && number <= count).sort((a, b) => a - b);
}
