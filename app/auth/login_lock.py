"""Lock a username for a short time after too many wrong passwords.

The counts are kept in memory: they are for one API process and are empty after a restart.
"""
import math
import threading
import time

MAX_TRIES = 5
LOCK_SECONDS = 5 * 60
MAX_NAMES = 1000

_tries = {}  # username -> [number of tries, time when the count ends]
_lock = threading.Lock()


def start_try(username: str) -> int:
    """Count one try. Returns 0 if it is allowed, or the seconds to wait."""
    name = username.lower()
    now = time.monotonic()
    with _lock:
        count, ends_at = _tries.get(name, (0, 0))
        if ends_at <= now:
            count = 0
        if count >= MAX_TRIES:
            return math.ceil(ends_at - now)
        if name not in _tries and len(_tries) >= MAX_NAMES:
            _make_room(now)
        # Counted before the password check, so parallel requests get no extra tries.
        _tries[name] = [count + 1, now + LOCK_SECONDS]
        return 0


def _make_room(now: float) -> None:
    for name in [name for name, (_, ends_at) in _tries.items() if ends_at <= now]:
        del _tries[name]
    if len(_tries) >= MAX_NAMES:
        del _tries[min(_tries, key=lambda name: _tries[name][0])]  # keeps locked names


def login_worked(username: str) -> None:
    with _lock:
        _tries.pop(username.lower(), None)


def clear() -> None:
    with _lock:
        _tries.clear()
