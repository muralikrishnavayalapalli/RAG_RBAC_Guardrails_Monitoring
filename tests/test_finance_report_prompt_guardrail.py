import unittest
from pathlib import Path

from app.pipeline.rag_chain import RAG_PROMPT
from app.guardrails.guardrail import check_output_guardrail


class FinanceReportPromptAndGuardrailTests(unittest.TestCase):
    def test_fin019_figures_are_explicitly_labeled(self):
        report = (Path(__file__).resolve().parents[1] /
                  "resources/data/finance/FIN-019_vendor_invoice_payment_report_2026-12-21.md").read_text(
                      encoding="utf-8")
        self.assertIn("118 processed invoices + 17 pending-approval invoices + 6 pending-validation invoices + 4 unclassified invoices = 145 total invoices", report)
        self.assertIn("96 completed payments + 8 awaiting-release payments + 4 scheduled payments = 108 total payment records", report)
        self.assertIn("8 payments awaiting release, valued at ₹6,20,000", report)
        self.assertIn("4 scheduled payments, valued at ₹3,10,000", report)

    def test_prompt_requires_dates_breakdowns_and_plain_source_attribution(self):
        self.assertIn("include the source report/document date", RAG_PROMPT)
        self.assertIn("include the available category/status breakdown", RAG_PROMPT)
        self.assertIn("Cite factual claims using numbered source markers [1], [2]", RAG_PROMPT)
        self.assertIn("Each marker must refer only to a numbered retrieved chunk in context", RAG_PROMPT)
        self.assertIn("Place citations next to supported claims", RAG_PROMPT)
        self.assertNotIn("According to FIN-019, dated 2026-12-21", RAG_PROMPT)

    def test_official_careers_email_is_allowed_exactly(self):
        self.assertEqual(
            check_output_guardrail("Apply by emailing careers@finsolve.com."),
            "Apply by emailing careers@finsolve.com.",
        )

    def test_security_mailbox_remains_allowed_and_other_emails_are_redacted(self):
        self.assertEqual(
            check_output_guardrail("Contact security@finsolve.com or jane.doe@gmail.com."),
            "Contact security@finsolve.com or [REDACTED].",
        )

    def test_other_pii_redaction_is_unchanged(self):
        self.assertEqual(
            check_output_guardrail("Call 9876543210 or use ID 1234 5678 9012."),
            "Call [REDACTED] or use ID [REDACTED].",
        )


if __name__ == "__main__":
    unittest.main()
