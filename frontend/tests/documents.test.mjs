import assert from "node:assert/strict";
import { test } from "node:test";
import { audience, readTextFile, sourceNote, uploadResult } from "../lib/documents.mjs";
import { readSources } from "../lib/sources.mjs";

const file = (name, content) => new File([content], name);

test("only real text files are accepted", async () => {
  assert.equal(await readTextFile(file("a.md", "Hello తెలుగు"), 100), "Hello తెలుగు");
  await assert.rejects(readTextFile(file("a.pdf", "x"), 100), /\.md or \.txt/);
  await assert.rejects(readTextFile(file("a.txt", new Uint8Array([0xff, 0xfe, 0x00])), 100), /not plain text/);
  await assert.rejects(readTextFile(file("a.txt", "  \n"), 100), /empty/);
  await assert.rejects(readTextFile(file("a.txt", "x".repeat(101)), 100), /101 characters/);
  await assert.rejects(readTextFile(file("a.txt", "x".repeat(401)), 100), /too large/);
});

test("the page says before the upload what will happen", () => {
  assert.match(uploadResult({}), /at once/);
  assert.match(uploadResult({ policy: true }), /owner/);
  assert.match(uploadResult({ company: true }), /Everyone/);
  assert.match(uploadResult({ general: true }), /Everyone/);
});

test("the audience and the source note are clear", () => {
  assert.equal(audience({ company: false, department: "hr" }), "HR only");
  assert.equal(audience({ company: true, department: "hr" }), "Whole company");
  const [source, official] = readSources([{ file_name: "a.md", uploaded_by: "bob", review: "not reviewed" }, { file_name: "b.md", review: "official", uploaded_by: null }]);
  assert.equal(sourceNote(source), "Uploaded by bob, not reviewed");
  assert.equal(sourceNote(official), "");
});
