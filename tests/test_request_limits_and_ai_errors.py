"""Bad questions are refused early, and AI problems get a clear message."""
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from app.guardrails import guardrail
from app.main import app, get_current_user
from app.pipeline import rag_chain
from app.utils import question_limit

CHAT = "/api/v1/chat"
STREAM = "/api/v1/chat/stream"
AI_DOWN = "The AI service is not available right now. Please try again in a minute."
SECRET = "internal address 10.0.0.7"


def broken(_input):
    raise RuntimeError(SECRET)


class ApiCase(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "bob", "role": "hr"}
        self.addCleanup(app.dependency_overrides.clear)
        for name in ("log_audit_event", "trace_event"):
            patcher = patch(f"app.main.{name}")
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        rag_chain.clear_answer_cache()
        question_limit.clear()
        self.client = TestClient(app, raise_server_exceptions=False)

    def last_event(self, question):
        body = self.client.post(STREAM, json={"question": question}).text
        return json.loads(body.strip().split("\n\n")[-1][len("data: "):])


class QuestionLimitTests(ApiCase):
    def test_empty_and_too_long_questions_never_reach_the_ai(self):
        with patch("app.main.check_input_guardrail", return_value="stop") as check:
            for question in ("", "   \n ", "a" * 1001):
                for response in (
                    self.client.post(CHAT, json={"question": question}),
                    self.client.post(STREAM, json={"question": question}),
                ):
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json(), {"detail": "Please write a question of 1 to 1,000 characters."})
            check.assert_not_called()

    def test_longest_allowed_question_is_accepted(self):
        with patch("app.main.check_input_guardrail", return_value="stop") as check:
            self.assertEqual(self.client.post(CHAT, json={"question": "a" * 1000}).status_code, 200)
            self.assertEqual(self.client.post(STREAM, json={"question": "a" * 1000}).status_code, 200)
        self.assertEqual(check.call_count, 2)

    def test_bad_login_does_not_repeat_the_password(self):
        response = self.client.post("/api/v1/auth/login", json={"username": "a" * 101, "password": "my-secret"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "Please enter a valid username and password."})


class QuestionRateTests(ApiCase):
    def test_too_many_questions_in_a_minute_must_wait(self):
        with patch("app.main.check_input_guardrail", return_value="stop"), \
             patch("app.utils.question_limit.time.monotonic", side_effect=lambda: self.now):
            self.now = 0
            ask = lambda: self.client.post(CHAT, json={"question": "What is the leave policy?"}).status_code  # noqa: E731
            codes = [ask() for _ in range(question_limit.QUESTIONS_PER_MINUTE + 1)]
            self.assertEqual((set(codes[:-1]), codes[-1]), ({200}, 429))
            self.assertEqual(self.client.post(STREAM, json={"question": "hi"}).status_code, 429)
            self.now = 61
            self.assertEqual(ask(), 200)

    def test_question_cannot_be_sent_in_the_web_address(self):
        self.assertEqual(self.client.get(STREAM, params={"question": "hi"}).status_code, 405)


class AiErrorTests(ApiCase):
    def check_both(self, status, message):
        with self.subTest("chat"):
            response = self.client.post(CHAT, json={"question": "What is the leave policy?"})
            self.assertEqual((response.status_code, response.json()), (status, {"detail": message}))
            self.check_records("CHAT")
        with self.subTest("stream"):
            self.assertEqual(self.last_event("What is the leave policy?"), {"event": "error", "message": message})
            self.check_records("STREAM")

    def check_records(self, action):
        self.assertEqual(self.log_audit_event.call_args.args[2::2], (action, "FAILED"))
        self.assertEqual(self.trace_event.call_args.args[1:3], ("final_decision", "error"))

    def test_scope_check_down_is_not_called_out_of_scope(self):
        with patch.object(guardrail, "get_llm", return_value=RunnableLambda(broken)):
            self.check_both(503, AI_DOWN)

    def test_answer_model_down(self):
        with patch("app.main.check_input_guardrail", return_value=None), \
             patch.object(rag_chain, "retrieve_contexts", return_value=[]), \
             patch.object(rag_chain, "_build_prompt_chain", return_value=RunnableLambda(broken)):
            self.check_both(503, AI_DOWN)

    def test_other_errors_are_not_blamed_on_the_ai(self):
        with patch("app.main.check_input_guardrail", return_value=None), \
             patch.object(rag_chain, "retrieve_contexts", side_effect=RuntimeError(SECRET)):
            self.check_both(500, "Request could not be completed.")


if __name__ == "__main__":
    unittest.main()
