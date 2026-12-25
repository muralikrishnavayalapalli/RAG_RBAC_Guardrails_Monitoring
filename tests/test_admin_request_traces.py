import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app, get_current_user
from app.utils import request_trace


class RequestTraceStoreTests(unittest.TestCase):
    def setUp(self):
        with request_trace._TRACE_LOCK:
            request_trace._REQUEST_TRACES.clear()

    def test_trace_retains_safe_fields_and_excludes_private_content(self):
        with patch("app.utils.request_trace.time.perf_counter", side_effect=[100.0, 100.0, 100.0, 100.023, 100.023]):
            request_trace.trace_event("trace-safe", "request", "started", role="hr", decision="pending", question="secret question", answer="secret answer", username="person", token="jwt")
            request_trace.trace_event("trace-safe", "retrieval", "ok", elapsed_ms=21.5, document_ids=["HR-001"])
            request_trace.trace_event("trace-safe", "final_decision", "ok", elapsed_ms=2, decision="answer_returned")
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "hr")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["document_ids"], ["HR-001"])
        self.assertEqual(len(record["steps"]), 3)
        self.assertEqual(record["total_ms"], 23.0)
        serialized = str(record)
        for private in ("secret question", "secret answer", "person", "jwt"):
            self.assertNotIn(private, serialized)

    def test_store_keeps_only_last_200_requests(self):
        for index in range(205):
            request_trace.trace_event(f"req-{index}", "request", "started", role="employee")
        records = request_trace.get_request_traces()
        self.assertEqual(len(records), 200)
        self.assertEqual(records[0]["request_id"], "req-204")
        self.assertEqual(records[-1]["request_id"], "req-5")


class AdminTraceRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_admin_can_read_traces_and_non_admin_gets_403(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "not-in-response", "role": "admin"}
        self.assertEqual(self.client.get("/api/v1/traces").status_code, 200)
        app.dependency_overrides[get_current_user] = lambda: {"username": "not-in-response", "role": "hr"}
        response = self.client.get("/api/v1/traces")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("not-in-response", response.text)

    def tearDown(self):
        app.dependency_overrides.clear()


    def test_streaming_endpoint_trace_includes_role_and_small_talk_completion(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "private-user", "role": "finance"}
        response = self.client.get("/api/v1/chat/stream", params={"question": "bye"})
        self.assertEqual(response.status_code, 200)
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "finance")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["steps"][-1]["decision"], "small_talk_completed")
        self.assertNotIn("private-user", str(record))

    def test_streaming_endpoint_total_ms_is_wall_clock_duration(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "private-user", "role": "hr"}
        with patch("app.main.check_input_guardrail", return_value=None), patch("app.pipeline.rag_chain._cache_lookup_entry", return_value={"answer": "answer", "sources": []}), patch("app.main.log_audit_event"):
            response = self.client.get("/api/v1/chat/stream", params={"question": "What is the leave policy?"})
        self.assertEqual(response.status_code, 200)
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "hr")
        self.assertEqual(record["status"], "completed")
        self.assertGreater(record["total_ms"], 0)
        self.assertGreaterEqual(record["total_ms"], sum(step["elapsed_ms"] for step in record["steps"]))

    def tearDown(self):
        app.dependency_overrides.clear()
if __name__ == "__main__":
    unittest.main()

    def test_streaming_endpoint_trace_includes_role_and_small_talk_completion(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "private-user", "role": "finance"}
        response = self.client.get("/api/v1/chat/stream", params={"question": "bye"})
        self.assertEqual(response.status_code, 200)
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "finance")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["steps"][-1]["decision"], "small_talk_completed")
        self.assertNotIn("private-user", str(record))

    def test_streaming_endpoint_total_ms_is_wall_clock_duration(self):
        app.dependency_overrides[get_current_user] = lambda: {"username": "private-user", "role": "hr"}
        with patch("app.main.check_input_guardrail", return_value=None), patch("app.main.generate_response_with_sources", return_value=("answer", [])), patch("app.main.log_audit_event"):
            response = self.client.get("/api/v1/chat/stream", params={"question": "What is the leave policy?"})
        self.assertEqual(response.status_code, 200)
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "hr")
        self.assertEqual(record["status"], "completed")
        self.assertGreater(record["total_ms"], 0)
        self.assertGreaterEqual(record["total_ms"], sum(step["elapsed_ms"] for step in record["steps"]))

    def tearDown(self):
        app.dependency_overrides.clear()
