import { roleName } from "./roles.mjs";

function text(value) {
  return typeof value === "string" ? value.trim() : "";
}

/** Turns the sources of the API into what the page shows. Anything unknown is left out. */
export function readSources(sources) {
  if (!Array.isArray(sources)) return [];
  return sources
    .filter((source) => source && typeof source === "object")
    .map((source, index) => {
      const fileName = text(source.file_name) || "Company document";
      const title = text(source.title) || fileName;
      const section = text(source.section_heading);
      return {
        number: Number.isInteger(source.number) ? source.number : index + 1,
        title,
        fileName,
        department: roleName(text(source.department)),
        section: section === title ? "" : section,
        date: text(source.document_date),
        passage: text(source.passage),
        review: text(source.review),
        uploadedBy: text(source.uploaded_by),
      };
    });
}

/** [label, explanation, style] - the same words as on the documents page. */
export function trustOf(source) {
  if (source.review === "verified") return ["Verified", `Uploaded by ${source.uploadedBy} and checked by the department owner.`, "verified"];
  if (source.review === "not reviewed") return ["Not reviewed", `Uploaded by ${source.uploadedBy}. Nobody has checked the facts yet.`, "open"];
  return ["Official", "A company document.", "official"];
}

/** For the copy button: the answer stays useful in an email. */
export function answerWithSources(answer, sources) {
  const list = sources.map((source) => `[${source.number}] ${[source.title, source.section, source.date].filter(Boolean).join(", ")}`);
  return list.length ? `${answer}\n\nSources:\n${list.join("\n")}` : answer;
}
