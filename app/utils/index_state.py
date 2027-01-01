"""Atomic active-index pointer for the single-company local Chroma deployment.

The active pointer is a tiny JSON file in the Chroma persistence directory.
New indexes are written into a separate collection and become visible only
when this pointer is atomically replaced.
"""
import json
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

GENERATION_FILENAME = ".index_generation"
DEFAULT_COLLECTION_NAME = "langchain"
_open_lock = Lock()


def _read_index_state(persist_directory: str = "./chroma_db") -> dict:
    marker = Path(persist_directory) / GENERATION_FILENAME
    try:
        raw = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return {"generation": "legacy", "collection_name": DEFAULT_COLLECTION_NAME}

    if not raw:
        return {"generation": "legacy", "collection_name": DEFAULT_COLLECTION_NAME}

    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return {
                "generation": str(value.get("generation") or "legacy"),
                "collection_name": str(value.get("collection_name") or DEFAULT_COLLECTION_NAME),
                "fingerprint": value.get("fingerprint"),
            }
    except json.JSONDecodeError:
        # Backward compatibility with the earlier plain-text generation marker.
        pass

    return {"generation": raw, "collection_name": DEFAULT_COLLECTION_NAME}


def get_index_generation(persist_directory: str = "./chroma_db") -> str:
    return _read_index_state(persist_directory)["generation"]


def get_active_collection_name(persist_directory: str = "./chroma_db") -> str:
    return _read_index_state(persist_directory)["collection_name"]


def get_index_fingerprint(persist_directory: str = "./chroma_db") -> str:
    """Which documents the index was built from, or None for an old index."""
    return _read_index_state(persist_directory).get("fingerprint")


def open_index(persist_directory: str = "./chroma_db", embedding_function=None):
    """Open the active collection. A missing one is an error: Chroma would create an empty one."""
    from langchain_chroma import Chroma

    if not (Path(persist_directory) / GENERATION_FILENAME).is_file():
        raise RuntimeError("There is no search index. Run: python -m app.ingestion.ingest")
    with _open_lock:  # Chroma fails if the first two requests open it at the same moment
        return Chroma(
            collection_name=get_active_collection_name(persist_directory),
            persist_directory=persist_directory,
            embedding_function=embedding_function,
            create_collection_if_not_exists=False,
        )


def write_index_generation(
    persist_directory: str = "./chroma_db",
    collection_name: str = DEFAULT_COLLECTION_NAME,
    generation: str = None,
    fingerprint: str = None,
) -> str:
    """Atomically publish the collection that retrieval should use."""
    directory = Path(persist_directory)
    directory.mkdir(parents=True, exist_ok=True)
    generation = generation or uuid4().hex
    state = {
        "generation": generation,
        "collection_name": collection_name,
        "fingerprint": fingerprint,
    }
    marker = directory / GENERATION_FILENAME
    temporary = directory / f"{GENERATION_FILENAME}.tmp"
    temporary.write_text(json.dumps(state), encoding="utf-8")
    os.replace(temporary, marker)
    return generation
