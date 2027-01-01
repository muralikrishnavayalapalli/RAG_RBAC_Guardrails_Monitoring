"""
Local, CPU-only embeddings.

The model remains lazy-loaded. Document embedding is performed in bounded
batches with smaller-batch retries and strict output validation so a partial
or malformed embedding result cannot be mistaken for a complete batch.
"""
import hashlib
import math
import threading
from collections import OrderedDict
from pathlib import Path
from typing import List

from langchain_core.embeddings import Embeddings

from app.embeddings.onnx_model import EmbeddingModel

DEFAULT_MODEL_NAME = "all-MiniLM-L6-v2"
QUERY_EMBEDDING_CACHE_MAX_SIZE = 256


class LocalEmbeddings(Embeddings):
    """Lazy CPU embeddings with validated batches and a bounded query cache."""

    def __init__(self, model_path: str = None, batch_size: int = 32):
        self._model_path = model_path
        self._batch_size = max(1, batch_size)
        self._model = None
        self._model_lock = threading.Lock()
        self._query_embedding_cache = OrderedDict()
        self._query_embedding_cache_lock = threading.RLock()

    @property
    def model_name(self) -> str:
        return self._model_path or DEFAULT_MODEL_NAME

    @property
    def model(self) -> EmbeddingModel:
        with self._model_lock:  # the first questions can come together; load it only once
            if self._model is None:
                self._model = EmbeddingModel(Path(self._model_path) if self._model_path else None)
        return self._model

    def _encode_batch(self, batch: List[str], start_index: int) -> List[List[float]]:
        last_error = None
        for attempt in range(3):
            effective_batch_size = max(1, self._batch_size // (2 ** attempt))
            try:
                encoded = self.model.encode(batch, batch_size=effective_batch_size)
                vectors = [vector.tolist() for vector in encoded]
                expected_count = len(batch)
                if len(vectors) != expected_count:
                    raise ValueError(
                        f"Expected {expected_count} vectors, received {len(vectors)}."
                    )

                expected_dimension = self.model.dimension
                for offset, vector in enumerate(vectors):
                    if expected_dimension and len(vector) != expected_dimension:
                        raise ValueError(
                            f"Vector {offset} has dimension {len(vector)}; "
                            f"expected {expected_dimension}."
                        )
                    if not all(math.isfinite(float(value)) for value in vector):
                        raise ValueError(f"Vector {offset} contains NaN or infinite values.")
                return vectors
            except Exception as exc:
                last_error = exc

        raise RuntimeError(
            f"Embedding batch starting at document {start_index} "
            f"(size={len(batch)}) failed after 3 attempts: {last_error}"
        ) from last_error

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        vectors: List[List[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start:start + self._batch_size])
            vectors.extend(self._encode_batch(batch, start))

        if len(vectors) != len(texts):
            raise RuntimeError(
                f"Incomplete embedding result: expected {len(texts)}, received {len(vectors)}."
            )
        return vectors

    def embed_query(self, text: str) -> List[float]:
        """Embed a query once per exact text/model identity, with bounded reuse."""
        query_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cache_key = (self.model_name, query_hash)

        # Serialize misses as well as cache access: simultaneous identical
        # queries wait for one encode instead of invoking the model repeatedly.
        with self._query_embedding_cache_lock:
            cached_vector = self._query_embedding_cache.get(cache_key)
            if cached_vector is not None:
                self._query_embedding_cache.move_to_end(cache_key)
                return list(cached_vector)

            vector = self.embed_documents([text])[0]
            self._query_embedding_cache[cache_key] = list(vector)
            self._query_embedding_cache.move_to_end(cache_key)
            while len(self._query_embedding_cache) > QUERY_EMBEDDING_CACHE_MAX_SIZE:
                self._query_embedding_cache.popitem(last=False)
            return list(vector)

    def __repr__(self) -> str:
        status = "loaded" if self._model is not None else "not loaded (lazy)"
        return (
            f"LocalEmbeddings(model={self._model_path or DEFAULT_MODEL_NAME}, "
            f"status={status})"
        )


_embeddings = None


def get_embeddings() -> LocalEmbeddings:
    """Return the shared embeddings instance. The model loads on first use."""
    global _embeddings
    if _embeddings is None:
        _embeddings = LocalEmbeddings()
    return _embeddings
