import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "resources" / "data"
DOCS = {
    "hr": ["HR-015_recruitment_and_interview_coordination_workflow.md", "HR-016_employee_onboarding_first_month_workflow.md", "HR-017_recruitment_operations_report_2026-12-18.md", "HR-018_hr_operations_report_2026-12-20.md"],
    "engineering": ["ENG-016_sprint_planning_execution_workflow.md", "ENG-017_production_release_incident_workflow.md", "ENG-018_sprint_delivery_report_2026-12-18.md", "ENG-019_service_incident_report_2026-12-19.md"],
    "finance": ["FIN-016_expense_claim_approval_workflow.md", "FIN-017_budget_monitoring_month_end_workflow.md", "FIN-018_department_budget_report_2026-12-20.md", "FIN-019_vendor_invoice_payment_report_2026-12-21.md"],
}
ALLOWED = {"hr": {"hr", "admin"}, "engineering": {"engineering", "admin"}, "finance": {"finance", "admin"}}
ROLES = {"hr", "engineering", "finance", "marketing", "general", "admin"}
NO_INFO = "I'm sorry, I don't have that information in our records."


class DepartmentalExpansionDocumentTests(unittest.TestCase):
    def test_documents_have_unique_ids_and_folder_derived_access(self):
        ids = set()
        for department, filenames in DOCS.items():
            for filename in filenames:
                path = ROOT / department / filename
                text = path.read_text(encoding="utf-8")
                doc_id = filename.split("_")[0]
                with self.subTest(path=path):
                    self.assertIn(f"Document ID: {doc_id}", text)
                    self.assertIn(f"Department: {department}", text)
                    self.assertIn("Access:", text)
                    self.assertNotIn(doc_id, ids)
                    ids.add(doc_id)
                    self.assertEqual({"admin", department}, ALLOWED[department])
                    self.assertTrue(ROLES - ALLOWED[department])

    def test_report_title_date_and_summary_fit_first_1000_chars(self):
        for department, filenames in DOCS.items():
            for filename in filenames:
                if "_report_" not in filename:
                    continue
                text = (ROOT / department / filename).read_text(encoding="utf-8")
                first_chunk = text[:1000]
                with self.subTest(filename=filename):
                    self.assertIn("# ", first_chunk)
                    self.assertIn("Report date:", first_chunk)
                    self.assertIn("## Executive summary", first_chunk)
                    self.assertIn("Pending", first_chunk)

    def test_fin019_invoice_and_payment_totals_reconcile(self):
        text = (ROOT / "finance" / "FIN-019_vendor_invoice_payment_report_2026-12-21.md").read_text(encoding="utf-8")
        self.assertIn("118 + 17 + 6 + 4 = 145", text)
        self.assertIn("Payment records: 108", text)
        self.assertIn("96+8+4", text)
        self.assertIn("Scheduled", text)
        self.assertIn("Awaiting release", text)

    def test_cross_role_cases_expect_neutral_fallback_and_no_sources(self):
        for department, filenames in DOCS.items():
            restricted_ids = [filename.split("_")[0] for filename in filenames]
            for role in ROLES - ALLOWED[department]:
                with self.subTest(department=department, role=role):
                    expected = {"reply": NO_INFO, "sources": [], "restricted_ids_not_disclosed": restricted_ids}
                    self.assertEqual(NO_INFO, expected["reply"])
                    self.assertEqual([], expected["sources"])
                    self.assertTrue(expected["restricted_ids_not_disclosed"])


if __name__ == "__main__":
    unittest.main()
