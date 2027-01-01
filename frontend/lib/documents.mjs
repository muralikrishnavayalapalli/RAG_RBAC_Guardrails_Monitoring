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

/** Returns what the API needs: { text } or, for PDF and Word, { file } in base64. */
export async function readUpload(file, { max_characters: maxCharacters, max_file_bytes: maxBytes }) {
  const count = (number) => number.toLocaleString("en-US");
  if (!/\.(md|txt|pdf|docx)$/i.test(file.name)) throw new Error("Please choose a PDF, Word (.docx), .md or .txt file.");
  if (file.size > maxBytes) throw new Error(`The file is too large. The limit is ${Math.floor(maxBytes / 1024 / 1024)} MB.`);
  if (!file.size) throw new Error("The file is empty.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (/\.(pdf|docx)$/i.test(file.name)) {
    let letters = "";
    for (let place = 0; place < bytes.length; place += 32768) letters += String.fromCharCode(...bytes.subarray(place, place + 32768));
    return { file: btoa(letters) };
  }
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    throw new Error("This file is not plain text. Save it as UTF-8 text and try again.");
  }
  if (!text.trim()) throw new Error("The file is empty.");
  if (text.length > maxCharacters) throw new Error(`The file has ${count(text.length)} characters. The limit is ${count(maxCharacters)}.`);
  return { text };
}
