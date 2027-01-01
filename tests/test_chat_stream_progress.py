import json
import unittest
from unittest.mock import patch

from app.main import ChatRequest, chat_stream


def event(chunk):
    text = chunk.decode() if isinstance(chunk, bytes) else chunk
    return json.loads(text.removeprefix("data: ").strip())


async def collect(response):
    result = []
    async for chunk in response.body_iterator:
        result.append(event(chunk))
    return result


class StreamProgressTests(unittest.IsolatedAsyncioTestCase):
    user = {"username": "tester", "role": "employee"}

    async def test_progress_yields_before_slow_steps_and_answer_after_pipeline(self):
        calls = []
        def guardrail(*args, **kwargs):
            calls.append("guardrail")
            return None
        def pipeline(*args, **kwargs):
            calls.append("pipeline")
            return "guardrail checked", ["permitted source"]

        with patch("app.main.new_request_id", return_value="trace"), \
             patch("app.main.trace_event") as trace, \
             patch("app.main.check_input_guardrail", side_effect=guardrail), \
             patch("app.main.generate_response_with_sources", side_effect=pipeline), \
             patch("app.main.log_audit_event") as audit:
            response = chat_stream(ChatRequest(question="q"), user=self.user)
            iterator = response.body_iterator
            self.assertEqual(event(await anext(iterator))["event"], "metadata")
            self.assertEqual(event(await anext(iterator))["event"], "checking")
            self.assertEqual(calls, [])
            self.assertEqual(event(await anext(iterator))["event"], "processing")
            self.assertEqual(calls, ["guardrail"])
            self.assertEqual(event(await anext(iterator)), {"event": "token", "token": "guardrail checked"})
            self.assertEqual(calls, ["guardrail", "pipeline"])
            self.assertEqual(event(await anext(iterator)), {"event": "done", "sources": ["permitted source"], "answer_id": "trace"})
            with self.assertRaises(StopAsyncIteration):
                await anext(iterator)
            self.assertEqual(audit.call_args.args[4], "PASSED")
            self.assertTrue(trace.called)
            self.assertEqual(response.headers["cache-control"], "no-cache")
            self.assertEqual(response.headers["x-accel-buffering"], "no")

    async def test_refusal_message_is_preserved_and_pipeline_skipped(self):
        refusal = "Existing guardrail refusal text"
        with patch("app.main.new_request_id", return_value="trace"), \
             patch("app.main.trace_event") as trace, \
             patch("app.main.check_input_guardrail", return_value=refusal), \
             patch("app.main.generate_response_with_sources") as pipeline, \
             patch("app.main.log_audit_event") as audit:
            events = await collect(chat_stream(ChatRequest(question="blocked"), user=self.user))
        self.assertEqual([x["event"] for x in events], ["metadata", "checking", "error"])
        self.assertEqual(events[-1]["message"], refusal)
        pipeline.assert_not_called()
        self.assertEqual(audit.call_args.args[4], f"BLOCKED: {refusal}")
        self.assertTrue(trace.called)

    async def test_pipeline_exception_is_generic_traced_and_audited(self):
        secret = "restricted filename and internal stack"
        with patch("app.main.new_request_id", return_value="trace"), \
             patch("app.main.trace_event") as trace, \
             patch("app.main.check_input_guardrail", return_value=None), \
             patch("app.main.generate_response_with_sources", side_effect=RuntimeError(secret)), \
             patch("app.main.log_audit_event") as audit:
            events = await collect(chat_stream(ChatRequest(question="q"), user=self.user))
        self.assertEqual([x["event"] for x in events], ["metadata", "checking", "processing", "error"])
        self.assertEqual(events[-1]["message"], "Request could not be completed.")
        self.assertNotIn(secret, json.dumps(events))
        self.assertEqual(audit.call_args.args[4], "FAILED")
        self.assertTrue(trace.called)
        self.assertNotIn(secret, json.dumps(trace.call_args_list))

    async def test_input_guardrail_exception_is_generic_traced_and_audited(self):
        secret = "internal classifier detail"
        with patch("app.main.new_request_id", return_value="trace"), \
             patch("app.main.trace_event") as trace, \
             patch("app.main.check_input_guardrail", side_effect=RuntimeError(secret)), \
             patch("app.main.generate_response_with_sources") as pipeline, \
             patch("app.main.log_audit_event") as audit:
            events = await collect(chat_stream(ChatRequest(question="q"), user=self.user))
        self.assertEqual([x["event"] for x in events], ["metadata", "checking", "error"])
        self.assertEqual(events[-1]["message"], "Request could not be completed.")
        self.assertNotIn(secret, json.dumps(events))
        pipeline.assert_not_called()
        self.assertEqual(audit.call_args.args[4], "FAILED")
        self.assertTrue(trace.called)


if __name__ == "__main__":
    unittest.main()
