import json
import unittest
from unittest.mock import patch

from app.utils.request_trace import trace_event


class RequestTraceTests(unittest.TestCase):
    def test_trace_only_writes_allowlisted_safe_fields(self):
        with patch("app.utils.request_trace._trace_logger.info") as log_info:
            trace_event("req-1", "reranking", "ok", elapsed_ms=12.5,
                        reranked_document_ids=["SAFE-001", "chunk-2"],
                        prompt="sensitive prompt", answer="private answer", api_key="secret")
        event = json.loads(log_info.call_args.args[0])
        self.assertEqual(event["request_id"], "req-1")
        self.assertEqual(event["reranked_document_ids"], ["SAFE-001", "chunk-2"])
        self.assertNotIn("prompt", event)
        self.assertNotIn("answer", event)
        self.assertNotIn("api_key", event)
        self.assertNotIn("secret", log_info.call_args.args[0])

    def test_trace_logger_failure_is_swallowed(self):
        with patch("app.utils.request_trace._trace_logger.info", side_effect=OSError("trace sink unavailable")):
            trace_event("req-2", "generation", "error", reason_code="generation_error")

    def test_input_guardrail_block_is_traced_without_query_text(self):
        from app.guardrails import guardrail
        with patch("app.utils.request_trace._trace_logger.info") as log_info:
            with patch.object(guardrail, "detect_prompt_injection", return_value=True):
                result = guardrail.check_input_guardrail("private prompt content")
        self.assertIn("Security Violation", result)
        event = json.loads(log_info.call_args.args[0])
        self.assertEqual(event["step"], "input_guardrail")
        self.assertEqual(event["status"], "blocked")
        self.assertEqual(event["reason_code"], "prompt_injection")
        self.assertNotIn("private prompt content", log_info.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
