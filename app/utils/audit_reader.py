"""Read and aggregate structured security-audit events from active and rotated logs."""
import json
import os
from collections import Counter
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECENT_EVENTS = 50


def _audit_log_paths() -> list:
    configured_paths = os.getenv("AUDIT_LOG_PATHS", "").strip()
    if configured_paths:
        return [Path(item.strip()) for item in configured_paths.split(",") if item.strip()]
    return [Path(os.getenv("AUDIT_LOG_PATH", str(_PROJECT_ROOT / "security_audit.log")))]


def read_audit_events() -> list:
    """Return parseable events from rotated files in chronological file order."""
    events = []
    for log_path in _audit_log_paths():
        paths = [Path(f"{log_path}.{index}") for index in range(5, 0, -1)] + [log_path]
        for path in paths:
            if not path.exists():
                continue
            with path.open(encoding="utf-8") as audit_file:
                for line in audit_file:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        events.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    events.sort(key=lambda event: event.get("timestamp", ""))
    return events


def summarize_events(events: list) -> dict:
    """Count questions and logins apart, and list the newest events. Old formats still work."""

    def status(event: dict) -> str:
        return str(event.get("guardrail_status", ""))

    def result(event: dict) -> str:
        if status(event).startswith("BLOCKED"):
            return "blocked"
        return {"FAILED": "failed", "NO_ANSWER": "no_answer"}.get(status(event), "passed")

    def role(event: dict) -> str:
        return event.get("role", event.get("role_claim", "unknown"))

    def user(event: dict) -> str:
        return str(event.get("username", "unknown")).lower()

    questions = [event for event in events if event.get("action") not in {"LOGIN", "UPLOAD", "REVIEW", "DELETE", "FEEDBACK"}]
    results = Counter(result(event) for event in questions)
    logins = Counter(status(event).lower() for event in events if event.get("action") == "LOGIN")

    ratings = [event for event in events if event.get("action") == "FEEDBACK"]
    not_helpful = Counter(
        name for event in ratings if status(event) == "NOT_HELPFUL" for name in set(event.get("accessed_sources") or ["(no source)"])
    )

    return {
        "total_events": len(questions),
        "passed": results["passed"],
        "no_answer": results["no_answer"],
        "blocked": results["blocked"],
        "failed": results["failed"],
        "logins": {name: logins[name] for name in ("passed", "wrong_password", "locked")},
        "feedback": {name: sum(status(event) == name.upper() for event in ratings) for name in ("helpful", "not_helpful")},
        "not_helpful_files": dict(not_helpful),
        "by_role": dict(Counter(role(event) for event in questions)),
        "by_user": dict(Counter(user(event) for event in questions)),
        "by_action": dict(Counter(event.get("action", "unknown") for event in questions)),
        "blocked_reasons": dict(Counter(status(event) for event in questions if result(event) == "blocked")),
        "last_event_at": events[-1].get("timestamp") if events else None,
        "recent": [
            {
                "timestamp": event.get("timestamp"),
                "username": user(event),
                "role": role(event),
                "action": event.get("action", "unknown"),
                "status": status(event),
                "sources": event.get("accessed_sources") or [],
            }
            for event in reversed(events[-RECENT_EVENTS:])
        ],
    }
