import unittest
from unittest.mock import patch

from langchain_core.documents import Document

from app.pipeline.rag_chain import RAG_PROMPT, format_docs, format_sources


class VerifiableCitationTests(unittest.TestCase):
    def setUp(self):
        self.docs = [
            Document(
                page_content="# Leave Policy\nDocument ID: HR-001\nDocument Date: 2026-12-20\n## Eligibility\nEmployees may request leave by submitting a form. contact personal@example.org",
                metadata={"role": "hr", "source": "/docs/HR-001_leave_policy.md", "title": "Leave Policy", "section_heading": "Eligibility", "document_date": "2026-12-20"},
            ),
            Document(
                page_content="# Expense Policy\nDocument ID: FIN-002\n## Approval\nClaims require manager approval.",
                metadata={"role": "finance", "source": "/docs/FIN-002_expense_policy.md", "title": "Expense Policy", "section_heading": "Approval"},
            ),
        ]

    def test_split_chunk_gets_its_own_section_heading(self):
        from app.ingestion.ingest import split_documents
        full = Document(page_content="# Multi Section Guide\nDocument Date: 2026-12-26\n\n## First Section\n" + ("First section text. " * 60) + "\n\n## Second Section\n" + ("Second section content unique. " * 60), metadata={"document_id": "fixture-doc", "record_index": 0, "title": "Multi Section Guide", "document_date": "2026-12-26"})
        chunks = split_documents([full])
        second = next(chunk for chunk in chunks if "Second section content unique" in chunk.page_content and "First section text" not in chunk.page_content)
        self.assertEqual(second.metadata["section_heading"], "Second Section")
        self.assertEqual(second.metadata["title"], "Multi Section Guide")
        self.assertEqual(second.metadata["document_date"], "2026-12-26")

    def test_context_numbers_only_the_supplied_chunks(self):
        context = format_docs(self.docs)
        self.assertIn("[1] Source Document ID: HR-001", context)
        self.assertIn("[2] Source Document ID: FIN-002", context)
        self.assertNotIn("[3]", context)
        self.assertIn("Employees may request leave", context)

    def test_sources_return_required_metadata_and_full_guarded_passage(self):
        with patch("app.pipeline.rag_chain.check_output_guardrail", side_effect=lambda text, _context="": text.replace("personal@example.org", "[REDACTED]")) as guard:
            sources = format_sources(self.docs)
        self.assertEqual(sources[0]["number"], 1)
        self.assertEqual(sources[0]["file_name"], "HR-001_leave_policy.md")
        self.assertEqual(sources[0]["title"], "Leave Policy")
        self.assertEqual(sources[0]["department"], "HR")
        self.assertEqual(sources[0]["section_heading"], "Eligibility")
        self.assertEqual(sources[0]["document_date"], "2026-12-20")
        self.assertIn("Employees may request leave", sources[0]["passage"])
        self.assertIn("[REDACTED]", sources[0]["passage"])
        self.assertNotIn("personal@example.org", sources[0]["passage"])
        self.assertEqual(guard.call_count, 2)

    def test_missing_document_date_is_null_and_source_order_matches_context(self):
        sources = format_sources(self.docs)
        self.assertIsNone(sources[1]["document_date"])
        self.assertEqual([source["number"] for source in sources], [1, 2])

    def test_prompt_requires_inline_numbered_citations_and_no_source_line(self):
        self.assertIn("numbered source markers [1], [2]", RAG_PROMPT)
        self.assertIn("Place citations next to supported claims", RAG_PROMPT)
        self.assertNotIn("Source:", RAG_PROMPT)


if __name__ == "__main__":
    unittest.main()
