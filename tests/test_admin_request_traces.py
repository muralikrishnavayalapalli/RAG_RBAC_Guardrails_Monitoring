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
        request_trace.trace_event("trace-safe", "request", "started", role="hr", decision="pending", question="secret question", answer="secret answer", username="person", token="jwt")
        request_trace.trace_event("trace-safe", "retrieval", "ok", elapsed_ms=21.5, document_ids=["HR-001"])
        request_trace.trace_event("trace-safe", "final_decision", "ok", elapsed_ms=2, decision="answer_returned")
        record = request_trace.get_request_traces()[0]
        self.assertEqual(record["role"], "hr")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["document_ids"], ["HR-001"])
        self.assertEqual(len(record["steps"]), 3)
        self.assertEqual(record["total_ms"], 23.5)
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


if __name__ == "__main__":
    unittest.main()
