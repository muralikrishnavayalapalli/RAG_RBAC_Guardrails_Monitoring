import json
import logging
import time
from collections import OrderedDict
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

_TRACE_LIMIT = 200
_TRACE_LOCK = Lock()
_REQUEST_TRACES = OrderedDict()

_trace_logger = logging.getLogger("request_trace")
_trace_logger.setLevel(logging.INFO)
if not _trace_logger.hasHandlers():
    _trace_handler = logging.StreamHandler()
    _trace_handler.setFormatter(logging.Formatter("%(message)s"))
    _trace_logger.addHandler(_trace_handler)


def new_request_id() -> str:
    """Create a correlation ID shared by events in one chat request."""
    return uuid4().hex


def trace_event(request_id: str = None, step: str = "unknown", status: str = "ok", **details) -> None:
    """Emit an allowlisted, content-free trace; telemetry must never fail a request."""
    try:
        allowed = {"elapsed_ms", "document_ids", "candidate_document_ids", "reranked_document_ids", "decision", "reason_code", "role"}
        event = {"request_id": request_id or uuid4().hex, "timestamp": datetime.now(timezone.utc).isoformat(), "step": str(step)[:40], "status": str(status)[:20]}
        for key, value in details.items():
            if key not in allowed:
                continue
            if key.endswith("document_ids"):
                event[key] = [str(item)[:100] for item in (value or [])[:20]]
            elif key == "elapsed_ms":
                event[key] = max(0.0, float(value))
            else:
                event[key] = str(value)[:40]
        with _TRACE_LOCK:
            record = _REQUEST_TRACES.setdefault(event["request_id"], {"request_id": event["request_id"], "timestamp": event["timestamp"], "role": event.get("role", "unknown"), "steps": [], "status": "in_progress", "total_ms": 0.0, "_started_perf": time.perf_counter(), "document_ids": [], "cache_hit": False})
            record["steps"].append({"step": event["step"], "status": event["status"], "elapsed_ms": event.get("elapsed_ms", 0.0), "timestamp": event["timestamp"], "decision": event.get("decision"), "reason_code": event.get("reason_code")})
            for key in ("document_ids", "candidate_document_ids", "reranked_document_ids"):
                for doc_id in event.get(key, []):
                    if doc_id not in record["document_ids"]:
                        record["document_ids"].append(doc_id)
            if event.get("step") == "cache_lookup":
                record["cache_hit"] = event.get("decision") == "hit"
            if event.get("step") == "final_decision":
                record["status"] = "refused" if event.get("status") == "refused" or event.get("decision") == "input_guardrail_block" else ("error" if event.get("status") == "error" else "completed")
                record["total_ms"] = round((time.perf_counter() - record.pop("_started_perf", time.perf_counter())) * 1000, 2)
            _REQUEST_TRACES.move_to_end(event["request_id"])
            while len(_REQUEST_TRACES) > _TRACE_LIMIT:
                _REQUEST_TRACES.popitem(last=False)
        _trace_logger.info(json.dumps(event, ensure_ascii=True))
    except Exception:
        # Tracing is best-effort and must not change chat behavior.
        pass


def get_request_traces(limit: int = _TRACE_LIMIT) -> list:
    """Return recent content-free request traces, newest first."""
    try:
        with _TRACE_LOCK:
            records = list(_REQUEST_TRACES.values())[-max(1, min(int(limit), _TRACE_LIMIT)):]
            return [dict(record, steps=list(record["steps"]), document_ids=list(record["document_ids"])) for record in reversed(records)]
    except Exception:
        return []
