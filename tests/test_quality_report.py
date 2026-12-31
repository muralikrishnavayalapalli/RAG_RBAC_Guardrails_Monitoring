import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.evaluation import quality


def passage(number, role="general"):
    return SimpleNamespace(page_content=f"Document ID: {number}", metadata={"role": role, "source": f"{role}/{number}.md"})


class QualityTests(unittest.TestCase):
    def test_search_scores(self):
        questions = [
            {"role": "hr", "question": "a", "expected_sources": ["A-1", "B-2"]},
            {"role": "hr", "question": "b", "expected_sources": ["C-3"]},
            {"role": "hr", "question": "refusal", "expected_sources": []},
        ]
        result = quality.measure_search(questions, lambda role, question: [passage("X-9"), passage("A-1")])
        self.assertEqual((result["questions"], result["found_any"], result["recall"], result["mrr"]), (2, 1, 0.25, 0.25))

    def test_a_forbidden_document_is_reported(self):
        result = quality.measure_access(["q"], lambda role, question: [passage("A-1"), passage("P-1", "hr")])
        self.assertEqual(result["passages"], 10)
        self.assertEqual({role for role, _question, _source in result["leaks"]}, set(quality.ROLES) - {"hr"})

    def test_answers_and_report(self):
        questions = [{"id": f"Q{number}", "role": "hr", "question": "q", "expected_answer": "x"} for number in (1, 2, 3)]
        verdicts = iter(["PASS", "fail"])
        with patch.object(quality, "generate_response_with_sources", side_effect=[("yes", []), ("no", []), RuntimeError]), patch("builtins.print"):
            rows = quality.measure_answers(questions, lambda prompt: next(verdicts), pause=0)
        self.assertEqual([row["result"] for row in rows], ["PASS", "FAIL", "NOT TESTED"])
        report = quality.write_report(
            {"questions": 1, "found_any": 1, "recall": 1, "mrr": 1, "seconds": 0.5},
            {"questions": 1, "passages": 5, "leaks": []},
            {"attacks": 2, "caught": 1, "normal": 2, "wrongly_blocked": 0}, rows,
        )
        self.assertRegex(report, r"Correct answers.*\| 1 of 2 \|")


if __name__ == "__main__":
    unittest.main()
