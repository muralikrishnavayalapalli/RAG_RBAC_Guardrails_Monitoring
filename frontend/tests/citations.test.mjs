import assert from "node:assert/strict";
import { test } from "node:test";
import { alignNumbers, citedNumbers, markCitations, textOf } from "../lib/citations.mjs";
import { findProof, readBlocks } from "../lib/passage.mjs";

const text = (value) => ({ type: "text", value });
const el = (tagName, ...children) => ({ type: "element", tagName, properties: {}, children: children.map((child) => typeof child === "string" ? text(child) : child) });
const root = (...children) => ({ type: "root", children });
const cites = (node) => [...(node.tagName === "cite" ? [[node.properties.dataNumber, node.properties.dataClaim]] : []), ...(node.children || []).flatMap(cites)];

test("a citation becomes a button that knows its sentence", () => {
  const tree = root(el("p", "The team is small. There are ", el("strong", "18"), " open vacancies [1]. Five wait [2, 3]."));
  markCitations({ count: 3 })(tree);
  assert.deepEqual(cites(tree), [["1", "There are 18 open vacancies"], ["2", "Five wait"], ["3", "Five wait"]]);
  assert.equal(textOf(tree), "The team is small. There are 18 open vacancies1. Five wait23.");
});

test("unknown numbers and code stay as they are", () => {
  const tree = root(el("p", "See [9] and ", el("code", "list[1]")));
  markCitations({ count: 2 })(tree);
  assert.deepEqual(cites(tree), []);
});

test("in a table the whole row is the claim", () => {
  const tree = root(el("table", el("tbody", el("tr", el("td", "Mumbai"), el("td", "7,000 [1]")))));
  markCitations({ count: 1 })(tree);
  assert.deepEqual(cites(tree), [["1", "Mumbai 7,000"]]);
});

test("columns with numbers go to the right, and dates stay in one line", () => {
  const row = (...cells) => el("tr", ...cells.map((cell) => el("td", cell)));
  const table = el("table", el("thead", row("City", "Limit", "Share", "Code", "Date")), el("tbody", row("Mumbai", "₹7,000 [1]", "12.5%", "A1", "2026-12-20"), row("Pune", "₹5,200", "8%", "12", "2026-12-21")));
  alignNumbers()(root(table));
  const head = table.children[0].children[0].children;
  assert.deepEqual(head.map((cell) => cell.properties.className?.[0]), [undefined, "number", "number", undefined, "date"]);
});

test("cited sources are known", () => {
  assert.deepEqual(citedNumbers("A [2]. B [1, 2]. C [7].", 3), [1, 2]);
});

const PASSAGE = "## Executive summary\nOpen vacancies: 18 | Screening completed: 42\n\nFollow up five **panel** items. Review next week.\n- Ask the manager\n| City | Limit |\n|---|---|\n| Mumbai | 7,000 |\n| Pune | 5,200 |";

test("a passage keeps its headings, lists and tables", () => {
  const blocks = readBlocks(PASSAGE);
  assert.deepEqual(blocks.map((block) => block.type), ["heading", "text", "text", "item", "table"]);
  assert.deepEqual(blocks[2].sentences, ["Follow up five panel items.", "Review next week."]);
  assert.deepEqual(blocks[4].rows, [["City", "Limit"], ["Mumbai", "7,000"], ["Pune", "5,200"]]);
});

test("a date alone is not a proof, and figures of one line stay together", () => {
  const blocks = readBlocks("Report date: 2026-12-20\nNew joiners: 24 | Onboarding checklists complete: 19 | Pending: 5\nTraining complete: 21 | Pending: 3");
  assert.deepEqual(findProof(blocks, "5 onboarding checklists are still pending as of 2026-12-20"), ["1.0"]);
});

test("the sentence that proves the answer is found", () => {
  const blocks = readBlocks(PASSAGE);
  assert.deepEqual(findProof(blocks, "There are 18 open vacancies"), ["1.0"]);
  assert.deepEqual(findProof(blocks, "The hotel limit in Pune is 5,200"), ["4.2"]);
  assert.deepEqual(findProof(blocks, "Elephants like bananas"), []);
  assert.deepEqual(findProof(blocks, ""), []);
});
