"""Which answer belongs to which user, so that nobody can rate the answers of others."""
from collections import OrderedDict
from threading import Lock

MAX_ANSWERS = 500
_answers: OrderedDict = OrderedDict()
_lock = Lock()


def remember(answer_id: str, username: str, sources: list) -> None:
    with _lock:
        _answers[answer_id] = (username, sources)
        while len(_answers) > MAX_ANSWERS:
            _answers.popitem(last=False)


def take(answer_id: str, username: str) -> list | None:
    """The sources of the answer, only once and only for the person who asked."""
    with _lock:
        owner, sources = _answers.get(answer_id, (None, None))
        if owner != username:
            return None
        del _answers[answer_id]
        return sources
