/** Prepares a document passage for reading, and finds the sentence that proves the answer. */

const SMALL_WORDS = new Set("the and for are was were has have had with from that this these those which will would can not but its their there than then into over under per all any each who what when where how why does did been being also only more most such".split(" "));

const plain = (text) => text.replace(/\*\*|__|`/g, "").trim();
const cellsOf = (line) => line.replace(/^\s*\||\|\s*$/g, "").split("|").map(plain);

/** Sentences can be marked one by one. */
function sentencesOf(text) {
  return plain(text).split(/(?<=[.!?])\s+(?=[A-Z0-9₹"“])/).filter(Boolean);
}

export function readBlocks(passage) {
  const blocks = [];
  let paragraph = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ type: "text", sentences: sentencesOf(paragraph.join(" ")) });
    paragraph = [];
  };
  for (const line of String(passage || "").split("\n")) {
    const text = line.trim();
    const last = blocks.at(-1);
    if (!text || /^([-*_])\1{2,}$/.test(text)) flush();
    else if (/^#+\s/.test(text)) { flush(); blocks.push({ type: "heading", sentences: [plain(text.replace(/^#+\s*/, ""))] }); }
    else if (/^\|.*\|$/.test(text)) {
      flush();
      const table = blocks.at(-1)?.type === "table" ? blocks.at(-1) : null;
      if (/^[|\s:-]+$/.test(text)) continue;
      if (table) table.rows.push(cellsOf(text));
      else blocks.push({ type: "table", rows: [cellsOf(text)] });
    }
    else if (/^([-*•]|\d+[.)])\s+/.test(text)) { flush(); blocks.push({ type: "item", sentences: sentencesOf(text.replace(/^[-*•]\s+/, "")) }); }
    else if (text.includes(" | ")) { flush(); blocks.push({ type: "text", field: true, sentences: [plain(text)] }); } // "Checklists: 19 | Pending: 5" belongs together
    else if (/^[A-Z][\w ]{2,24}:\s/.test(text) && !paragraph.length && (!last || last.type !== "text" || last.field)) blocks.push({ type: "text", field: true, sentences: sentencesOf(text) });
    else paragraph.push(text);
  }
  flush();
  return blocks;
}

function wordsOf(text) {
  const words = new Map();
  const dates = String(text).match(/\d{4}-\d{2}-\d{2}/g) || [];
  dates.forEach((date) => words.set(date, 1)); // a date alone proves little
  for (const word of String(text).replace(/\d{4}-\d{2}-\d{2}/g, " ").toLowerCase().replace(/(\d)[,\s](?=\d)/g, "$1").match(/\d+(?:\.\d+)?|[\p{L}]{3,}/gu) || []) {
    if (/^\d/.test(word)) words.set(word, 4); // numbers prove the most
    else if (!SMALL_WORDS.has(word)) words.set(word.slice(0, 6), 1); // "approves" and "approval" are the same
  }
  return words;
}

function score(claim, text) {
  const words = wordsOf(text);
  let points = 0;
  for (const [word, weight] of claim) if (words.has(word)) points += weight;
  return points / Math.sqrt(4 + words.size); // a short exact sentence is better than a long one
}

/** Returns the blocks with `marked` places ("block.sentence"). Marks nothing if nothing really fits. */
export function findProof(blocks, claimText) {
  const claim = wordsOf(claimText || "");
  const all = [...claim.values()].reduce((sum, weight) => sum + weight, 0);
  if (!all) return [];
  const places = blocks.flatMap((block, number) => {
    if (block.type === "heading") return [];
    const texts = block.rows ? block.rows.map((row) => row.join(" ")) : block.sentences;
    return texts.map((text, place) => ({ key: `${number}.${place}`, points: score(claim, text) })).slice(block.rows ? 1 : 0);
  });
  const best = Math.max(0, ...places.map((place) => place.points));
  if (best < 0.45) return [];
  return places.filter((place) => place.points >= best * 0.85).slice(0, 3).map((place) => place.key);
}
