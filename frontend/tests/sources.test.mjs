import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { readSources } from "../lib/sources.mjs";

// The API test tests/test_source_contract.py checks the same file, so both sides must agree.
const example = JSON.parse(readFileSync(new URL("./source-example.json", import.meta.url)));

test("shows a source that the API sends", () => {
  assert.deepEqual(readSources([example]), [{
    number: 1,
    title: "FIN-018 — Department Budget Report",
    fileName: "FIN-018_department_budget_report_2026-12-20.md",
    department: "Finance",
    section: "Executive summary",
    date: "2026-12-20",
    passage: "## Executive summary\nRemaining budget: **42 lakh**",
    review: "official",
    uploadedBy: "",
  }]);
});

test("writes HR in capitals", () => {
  assert.equal(readSources([{ ...example, department: "HR" }])[0].department, "HR");
});

test("does not repeat the title as the section", () => {
  assert.equal(readSources([{ ...example, section_heading: example.title }])[0].section, "");
});

test("keeps names with underscores readable", () => {
  assert.equal(readSources([{ ...example, passage: "See hr_data and leave_balance" }])[0].passage, "See hr_data and leave_balance");
});

test("a source with missing details does not break the page", () => {
  const [source] = readSources([{ file_name: "careers.md" }]);
  assert.equal(source.title, "careers.md");
  assert.equal(source.number, 1);
  assert.equal(source.passage, "");
});

test("ignores anything that is not a source", () => {
  assert.deepEqual(readSources(undefined), []);
  assert.deepEqual(readSources([null, "old text", 5]), []);
});
