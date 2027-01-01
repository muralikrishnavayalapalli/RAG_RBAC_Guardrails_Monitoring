import assert from "node:assert/strict";
import { test } from "node:test";
import { audience, readUpload, uploadResult } from "../lib/documents.mjs";
import { answerWithSources, readSources, trustOf } from "../lib/sources.mjs";

const file = (name, content) => new File([content], name);

const LIMITS = { max_characters: 100, max_file_bytes: 1000 };

test("text files are read, PDF and Word files are sent as they are", async () => {
  assert.deepEqual(await readUpload(file("a.md", "Hello తెలుగు"), LIMITS), { text: "Hello తెలుగు" });
  assert.deepEqual(await readUpload(file("a.PDF", "%PDF-"), LIMITS), { file: btoa("%PDF-") });
  await assert.rejects(readUpload(file("a.exe", "x"), LIMITS), /PDF, Word/);
  await assert.rejects(readUpload(file("a.txt", new Uint8Array([0xff, 0xfe, 0x00])), LIMITS), /not plain text/);
  await assert.rejects(readUpload(file("a.txt", "  \n"), LIMITS), /empty/);
  await assert.rejects(readUpload(file("a.pdf", ""), LIMITS), /empty/);
  await assert.rejects(readUpload(file("a.txt", "x".repeat(101)), LIMITS), /101 characters/);
  await assert.rejects(readUpload(file("a.pdf", "x".repeat(1001)), LIMITS), /too large/);
});

test("the page says before the upload what will happen", () => {
  assert.match(uploadResult({}), /at once/);
  assert.match(uploadResult({ policy: true }), /owner/);
  assert.match(uploadResult({ company: true }), /Everyone/);
  assert.match(uploadResult({ general: true }), /Everyone/);
});

test("the audience and the trust label are clear", () => {
  assert.equal(audience({ company: false, department: "hr" }), "HR only");
  assert.equal(audience({ company: true, department: "hr" }), "Whole company");
  const [source, official] = readSources([{ file_name: "a.md", uploaded_by: "bob", review: "not reviewed" }, { file_name: "b.md", review: "official", uploaded_by: null }]);
  assert.equal(trustOf(source)[0], "Not reviewed");
  assert.match(trustOf(source)[1], /bob/);
  assert.equal(trustOf(official)[0], "Official");
  assert.match(answerWithSources("18 [1]", [official]), /18 \[1\]\n\nSources:\n\[2\] b\.md/);
});
