import json
import logging
from uuid import uuid4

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
        allowed = {"elapsed_ms", "document_ids", "candidate_document_ids", "reranked_document_ids", "decision", "reason_code"}
        event = {"request_id": request_id or uuid4().hex, "step": str(step)[:40], "status": str(status)[:20]}
        for key, value in details.items():
            if key not in allowed:
                continue
            if key.endswith("document_ids"):
                event[key] = [str(item)[:100] for item in (value or [])[:20]]
            elif key == "elapsed_ms":
                event[key] = max(0.0, float(value))
            else:
                event[key] = str(value)[:40]
        _trace_logger.info(json.dumps(event, ensure_ascii=True))
    except Exception:
        # Tracing is best-effort and must not change chat behavior.
        pass
