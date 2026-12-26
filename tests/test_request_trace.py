import json
import logging
import unittest
from io import StringIO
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

    def test_info_trace_reaches_root_handler_without_mocking_logger_method(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        root = logging.getLogger()
        original_handlers = root.handlers[:]
        original_level = root.level
        try:
            root.handlers[:] = [handler]
            root.setLevel(logging.WARNING)
            trace_event("real-log-req", "test_step", "ok", decision="visible")
            handler.flush()
            output = stream.getvalue()
        finally:
            root.handlers[:] = original_handlers
            root.setLevel(original_level)
            handler.close()
        self.assertIn("real-log-req", output)
        self.assertIn("visible", output)

    def test_trace_logger_adds_one_handler_when_root_has_none(self):
        import importlib
        import app.utils.request_trace as trace_module

        logger = logging.getLogger("request_trace")
        root = logging.getLogger()
        saved_root = root.handlers[:]
        saved_logger = logger.handlers[:]
        stream = StringIO()
        try:
            root.handlers[:] = []
            logger.handlers[:] = []
            with patch.object(logging, "StreamHandler", return_value=logging.StreamHandler(stream)):
                importlib.reload(trace_module)
                self.assertEqual(len(logger.handlers), 1)
                importlib.reload(trace_module)
                self.assertEqual(len(logger.handlers), 1)
            trace_module.trace_event("isolated-log", "test", "ok")
            self.assertIn("isolated-log", stream.getvalue())
        finally:
            logger.handlers[:] = saved_logger
            root.handlers[:] = saved_root
            importlib.reload(trace_module)

    def test_document_id_collection_failure_does_not_raise(self):
        from app.pipeline.rag_chain import _safe_document_ids

        class BrokenDocument:
            @property
            def metadata(self):
                raise RuntimeError("metadata unavailable")

        self.assertEqual(_safe_document_ids([BrokenDocument()]), [])

    def test_guardrail_event_reuses_supplied_request_id(self):
        from app.guardrails import guardrail
        with patch("app.utils.request_trace._trace_logger.info") as log_info:
            with patch.object(guardrail, "detect_prompt_injection", return_value=True):
                guardrail.check_input_guardrail("private prompt content", trace_id="shared-request-id")
        event = json.loads(log_info.call_args.args[0])
        self.assertEqual(event["request_id"], "shared-request-id")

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
