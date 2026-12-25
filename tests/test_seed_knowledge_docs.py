import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "resources" / "data"
ROLE_DOCS = {
    "hr": ("HR-006_new_hire_first_month_faq.md", "first-month onboarding"),
    "engineering": ("ENG-006_service_release_runbook.md", "rollback"),
    "finance": ("FIN-006_employee_expense_process.md", "reimbursement cycle"),
    "general": ("GEN-006_company_services_faq.md", "visitor support"),
    "marketing": ("MKT-006_campaign_briefing_workflow.md", "campaign brief"),
}


class SeedKnowledgeDocumentsTests(unittest.TestCase):
    def test_each_existing_role_has_a_department_scoped_faq_or_runbook(self):
        for role, (filename, expected_topic) in ROLE_DOCS.items():
            path = ROOT / role / filename
            with self.subTest(role=role):
                self.assertTrue(path.is_file())
                text = path.read_text(encoding="utf-8").lower()
                self.assertIn(f"department: {role}", text)
                self.assertIn("document id:", text)
                self.assertIn(expected_topic, text)


if __name__ == "__main__":
    unittest.main()
