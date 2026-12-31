"""At most QUESTIONS_PER_MINUTE questions for each user, so nobody can use up the AI quota."""
import os
import threading
import time
from collections import defaultdict, deque

QUESTIONS_PER_MINUTE = int(os.getenv("QUESTIONS_PER_MINUTE", "20"))

_questions = defaultdict(deque)  # username -> times of the last questions
_lock = threading.Lock()


def allow(username: str) -> bool:
    now = time.monotonic()
    with _lock:
        times = _questions[username]
        while times and times[0] <= now - 60:
            times.popleft()
        if len(times) >= QUESTIONS_PER_MINUTE:
            return False
        times.append(now)
        return True


def clear() -> None:
    with _lock:
        _questions.clear()
