import { roleName } from "./roles.mjs";

/** status of the API -> [label, explanation] */
export const STATUS = {
  waiting: ["Waiting for approval", "The chat does not use it yet."],
  "not reviewed": ["Not reviewed", "The chat uses it, but nobody has checked the facts."],
  verified: ["Verified", "Checked by the department owner."],
  rejected: ["Rejected", "The chat does not use it."],
};

export function audience(document) {
  return document.company ? "Whole company" : `${roleName(document.department)} only`;
}

/** What will happen after the upload, so nobody is surprised. */
export function uploadResult({ company, policy, general }) {
  if (company || general) return "Everyone in the company will see it, so the department owner must approve it first.";
  if (policy) return "The department owner must approve a policy first.";
  return "After an automatic check, your team can use it in the chat at once. It is marked “Not reviewed”.";
}

/** Reads a text file. Stops for Word, PDF and other files that only look like text. */
export async function readTextFile(file, maxCharacters) {
  if (!/\.(md|txt)$/i.test(file.name)) throw new Error("Please choose a .md or .txt file.");
  if (file.size > maxCharacters * 4) throw new Error(`The file is too large. The limit is ${maxCharacters.toLocaleString("en-US")} characters.`);
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  } catch {
    throw new Error("This file is not plain text. Save it as UTF-8 text and try again.");
  }
  if (!text.trim()) throw new Error("The file is empty.");
  if (text.length > maxCharacters) throw new Error(`The file has ${text.length.toLocaleString("en-US")} characters. The limit is ${maxCharacters.toLocaleString("en-US")}.`);
  return text;
}

/** "Uploaded by bob, not reviewed" below a source in the chat. Official files need no note. */
export function sourceNote(source) {
  if (!source.uploadedBy) return "";
  return `Uploaded by ${source.uploadedBy}, ${source.review === "verified" ? "verified by the department owner" : "not reviewed"}`;
}
