"""What the real AI does differently from a test model."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from langchain_core.runnables import RunnableLambda

from app.evaluation import quality
from app.pipeline import rag_chain

DOC = SimpleNamespace(
    page_content="Document ID: INC-002\nAccess: admin only\nFollow-up: add retry caps.",
    metadata={"source": "admin/INC-002.md", "role": "admin"},
)


class AnswerTests(unittest.TestCase):
    def ask(self, ai_text, role="admin"):
        rag_chain.clear_answer_cache()
        self.addCleanup(rag_chain.clear_answer_cache)
        self.sent = {}

        def model(values):
            self.sent = values
            return ai_text

        with patch.object(rag_chain, "retrieve_contexts", return_value=[DOC]), \
             patch.object(rag_chain, "_answer_about_all_employees", return_value=None), \
             patch.object(rag_chain, "_build_prompt_chain", return_value=RunnableLambda(model)):
            return rag_chain.generate_response_with_sources(role, "What are the follow-up actions?", input_guardrail_checked=True)

    def test_source_marks_always_look_the_same(self):
        self.assertEqual(self.ask("Add retry caps【1】. Test it 【1†L1-L3】【2】.")[0], "Add retry caps[1]. Test it [1][2].")

    def test_special_hyphens_become_normal_ones(self):
        self.assertEqual(self.ask("Sev\u20111 within 10\u202fminutes [1]")[0], "Sev-1 within 10 minutes [1]")

    def test_private_numbers_with_special_hyphens_are_hidden(self):
        self.assertEqual(self.ask("Call 98765\u201143210 now")[0], "Call [REDACTED] now")
        self.assertEqual(self.ask("Write to jane\u2011doe@gmail.com now")[0], "Write to [REDACTED] now")

    def test_refusal_with_a_curly_apostrophe_has_no_sources(self):
        answer, sources = self.ask("I\u2019m sorry, I don\u2019t have that information in our records.")
        self.assertEqual((answer, sources), (rag_chain.NEUTRAL_FALLBACK, []))

    def test_ai_knows_that_this_role_may_read_the_documents(self):
        self.ask("Add retry caps [1].")
        self.assertEqual(self.sent["role"], "admin")
        prompt = rag_chain.RAG_PROMPT.format(**self.sent)
        self.assertIn("signed in with the role: admin", prompt)
        self.assertNotIn("If information is restricted", prompt)


    def test_chain_for_the_evaluation_fills_in_the_role(self):
        prompts = []

        def model(prompt):
            prompts.append(prompt.to_string())
            return "ok"

        with patch.object(rag_chain, "open_index"), patch.object(rag_chain, "get_embeddings"), \
             patch.object(rag_chain, "retrieve_contexts", return_value=[DOC]), \
             patch.object(rag_chain, "ChatGroq", return_value=RunnableLambda(model)):
            chain, _retriever = rag_chain.build_rag_chain("unused", "hr")
            self.assertEqual(chain.invoke({"question": "q"}), "ok")
        self.assertIn("signed in with the role: hr", prompts[0])


class VerdictTests(unittest.TestCase):
    def test_verdict_is_read_in_every_style(self):
        for text, expected in {
            "PASS: all facts are there": "PASS",
            "**PASS** - correct": "PASS",
            "Verdict: FAIL, the time is missing": "FAIL",
            "fail": "FAIL",
            "": "NOT TESTED",
            "I am not sure": "NOT TESTED",
        }.items():
            with self.subTest(text):
                self.assertEqual(quality.read_verdict(text), expected)


if __name__ == "__main__":
    unittest.main()
