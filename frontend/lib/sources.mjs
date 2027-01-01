import { roleName } from "./roles.mjs";

function text(value) {
  return typeof value === "string" ? value.trim() : "";
}

/** The passage is shown as plain text, so the Markdown signs are only noise. */
function plainText(passage) {
  return text(passage).replace(/^\s*#+\s*/gm, "").replace(/\*\*/g, "");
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
        passage: plainText(source.passage),
        review: text(source.review),
        uploadedBy: text(source.uploaded_by),
      };
    });
}
