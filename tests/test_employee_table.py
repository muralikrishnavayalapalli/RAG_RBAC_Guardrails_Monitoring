"""Questions about all employees get exact numbers, and only HR and admin get them."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from langchain_core.embeddings import Embeddings

from app.ingestion import ingest
from app.pipeline import rag_chain
from app.pipeline.employee_table import answer_from_table, read_employees

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "resources" / "data" / "hr" / "hr_data.csv"


class SmallEmbeddings(Embeddings):
    def embed_query(self, text):
        return [float(len(text)), float(text.count("e")), 1.0]

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


class TableCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = ingest.load_documents(str(ROOT / "resources" / "data"))
        with FILE.open(encoding="utf-8", newline="") as file:
            cls.rows = list(csv.DictReader(file))

    def answer(self, question):
        result = answer_from_table(question, self.docs)
        self.assertIsNotNone(result, question)
        return result[0]

    def count(self, check):
        return sum(1 for row in self.rows if check(row))


class NumberTests(TableCase):
    """The expected numbers are calculated here again, straight from the file."""

    def test_counts(self):
        for question, check in {
            "How many employees do we have?": lambda row: True,
            "How many people work in Finance?": lambda row: row["department"] == "Finance",
            "What is the headcount of the technology department?": lambda row: row["department"] == "Technology",
            "How many QA engineers work in Bangalore?": lambda row: (row["role"], row["location"]) == ("QA Engineer", "Bengaluru"),
            "How many employees joined in 2021?": lambda row: row["date_of_joining"].startswith("2021"),
            "How many people joined after 2021?": lambda row: int(row["date_of_joining"][:4]) > 2021,
            "How many employees earn more than 15 lakhs?": lambda row: float(row["salary"]) > 1_500_000,
            "How many employees have a salary between 10 and 15 lakh?": lambda row: 1_000_000 <= float(row["salary"]) <= 1_500_000,
            "How many employees have salaries below ₹5,00,000?": lambda row: float(row["salary"]) < 500_000,
            "How many employees have attendance below 85%?": lambda row: float(row["attendance_pct"]) < 85,
            "How many employees in Pune have a rating of 4 or above?": lambda row: row["location"] == "Pune" and int(row["performance_rating"]) >= 4,
        }.items():
            with self.subTest(question):
                self.assertRegex(self.answer(question), rf"\*\*{self.count(check)} employees?\*\*")

    def test_average_total_and_highest(self):
        finance = [row for row in self.rows if row["department"] == "Finance"]
        average = mean(float(row["salary"]) for row in finance)
        self.assertEqual(f"{average:.2f}", "1182976.75")
        self.assertIn("**₹11,82,976.75**, from 16 employees", self.answer("What is the average salary in Finance?"))
        leaves = sum(int(row["leaves_taken"]) for row in finance)
        self.assertIn(f"**{leaves}**", self.answer("How many leaves were taken by the finance team?"))
        best = max(self.rows, key=lambda row: float(row["salary"]))
        self.assertIn(best["employee_id"], self.answer("Who has the highest salary?"))

    def test_top_list_and_ties(self):
        lowest = sorted(self.rows, key=lambda row: float(row["salary"]))[:3]
        answer = self.answer("Top 3 lowest paid employees")
        self.assertEqual([line.split(" | ")[1] for line in answer.splitlines() if "FINEMP" in line], [row["employee_id"] for row in lowest])
        self.assertIn(f"{self.count(lambda row: row['performance_rating'] == '5')} employees", self.answer("Who are the top performers?"))

    def test_groups_are_sorted(self):
        self.assertIn("| Risk | ₹16,54,766.95 | 5 |", self.answer("Which department has the highest average salary?").splitlines()[4])
        self.assertIn("| Jaipur | 6 |", self.answer("Which city has the fewest employees?").splitlines()[4])
        compared = self.answer("Compare the average salary of Finance and Sales").splitlines()[4:]
        self.assertEqual([line.split(" | ")[0] for line in compared], ["| Sales", "| Finance"])


class CarefulTests(TableCase):
    def test_questions_with_an_unknown_part_go_to_the_search(self):
        for question in (
            "How many employees are not in Finance?", "How many employees left the company?",
            "How many employees except HR managers work in Pune?", "How many employees are in Finance or in Pune?",
            "How many employees joined in March 2021?", "How many employees joined in 2021 and 2022?",
            "What was the average salary in Finance in 2023?", "Which employees earn above the average salary?",
            "Who has the second highest salary?", "Show the top 10% highest paid employees",
            "Top 3 paid employees in each department", "How many employees can work from Pune?",
            "How many sales did we have?", "How many vacancies are open?", "What does HR do for employees?",
            "What is the leave policy?", "What is my leave balance?", "What is the minimum attendance?",
            "What is the finance department budget?", "What is the salary of FINEMP1001?", "How many employees work in Paris?",
        ):
            with self.subTest(question):
                self.assertIsNone(answer_from_table(question, self.docs))

    def test_an_incomplete_table_is_not_used(self):
        record = next(doc for doc in self.docs if doc.metadata["source"] == "hr/hr_data.csv")
        broken = record.model_copy(update={"page_content": record.page_content.replace("salary:", "pay:")})
        self.assertEqual(read_employees([record, broken]), [])


class PipelineTests(TableCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        embeddings = SmallEmbeddings()  # the real model is not needed here
        for module in ("app.ingestion.ingest", "app.pipeline.rag_chain"):
            patcher = patch(f"{module}.get_embeddings", return_value=embeddings)
            patcher.start()
            cls.addClassCleanup(patcher.stop)
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        ingest.build_index(str(ROOT / "resources" / "data"), cls.folder.name)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def ask(self, role, question="What is the average salary in Finance?"):
        rag_chain.clear_answer_cache()
        with patch.object(rag_chain, "retrieve_contexts", return_value=[]) as search, \
             patch.object(rag_chain, "_build_prompt_chain") as chain:
            chain.return_value.invoke.return_value = rag_chain.NEUTRAL_FALLBACK
            answer, sources = rag_chain.generate_response_with_sources(
                role, question, persist_directory=self.folder.name, input_guardrail_checked=True,
            )
        return answer, sources, search.called

    def test_hr_and_admin_get_the_number_without_the_ai(self):
        for role in ("hr", "admin"):
            with self.subTest(role):
                answer, sources, searched = self.ask(role)
                self.assertIn("₹11,82,976.75", answer)
                self.assertEqual((sources[0]["file_name"], searched), ("hr_data.csv", False))
                json.dumps(sources)

    def test_other_roles_never_reach_the_employee_records(self):
        for role in ("finance", "engineering", "marketing", "general"):
            with self.subTest(role):
                self.assertEqual(self.ask(role), (rag_chain.NEUTRAL_FALLBACK, [], True))


if __name__ == "__main__":
    unittest.main()
