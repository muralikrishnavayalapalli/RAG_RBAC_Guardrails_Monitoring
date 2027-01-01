import logging
import os
import re
from threading import Lock
from typing import Dict, List, Tuple

from langchain_core.documents import Document

from app.embeddings.onnx_model import Reranker
from app.utils.index_state import get_index_generation, get_active_collection_name

logger = logging.getLogger(__name__)
_reranker_instance = None
_reranker_lock = Lock()
USE_RERANKER = os.getenv("USE_RERANKER", "true").strip().lower() != "false"  # off saves about 100 MB
# Documents are statements, so a question word such as "how" is rare in them. BM25 takes a rare word
# for an important one. "it" and "who" stay: IT and WHO are names.
SMALL_WORDS = frozenset(
    "a an and any are as at be been but by can could did do does for from had has have how i if in into is many may me "
    "much must my of on or our shall should so than that the their them then there these they this those to was we were "
    "what when where which why will with would you your".split()
)
_bm25_cache: Dict[Tuple[str, str], dict] = {}


def get_reranker():
    global _reranker_instance
    if not USE_RERANKER:
        return None
    with _reranker_lock:
        if _reranker_instance is None:
            try:
                _reranker_instance = Reranker()
            except Exception:
                logger.exception("The reranker is not available; results keep the fusion order.")
    return _reranker_instance


def reciprocal_rank_fusion(dense_docs: List, sparse_docs: List, k: int = 60) -> List[Tuple[object, float]]:
    """Combine dense and sparse retrieval rankings using Reciprocal Rank Fusion."""
    scores = {}
    doc_map = {}
    for rank, doc in enumerate(dense_docs):
        doc_id = doc.page_content
        doc_map[doc_id] = doc
        scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (k + rank + 1))

    for rank, doc in enumerate(sparse_docs):
        doc_id = doc.page_content
        doc_map[doc_id] = doc
        scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (k + rank + 1))

    reranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [(doc_map[doc_id], score) for doc_id, score in reranked]


def rerank_documents(query: str, docs: List, top_k: int = 3, min_score: float = None) -> List:
    """Re-score candidate chunks with the cross-encoder; degrade gracefully if unavailable."""
    reranker = get_reranker()
    if not reranker or not docs:
        return docs[:top_k]
    pairs = [[query, doc.page_content] for doc in docs]
    scores = reranker.predict(pairs)
    scored_docs = sorted(zip(docs, scores), key=lambda item: item[1], reverse=True)
    return [doc for doc, score in scored_docs[:top_k] if min_score is None or score >= min_score]


def _tokenize(text: str) -> List[str]:
    """Lowercase word tokens without small words, and with light suffix stripping."""
    tokens = [token for token in re.findall(r"\w+", text.lower()) if token not in SMALL_WORDS]
    stemmed = []
    for token in tokens:
        if len(token) > 4:
            for suffix in ("ings", "ing", "ies", "ed", "es", "s"):
                if token.endswith(suffix) and len(token) - len(suffix) >= 3:
                    token = token[: -len(suffix)]
                    break
        stemmed.append(token)
    return stemmed


def reset_bm25_cache(role: str = None) -> None:
    """Drops cached BM25 indexes globally or for one role."""
    if role is None:
        _bm25_cache.clear()
    else:
        for cache_key in [key for key in _bm25_cache if key[0] == role]:
            _bm25_cache.pop(cache_key, None)


def _load_role_documents(role: str, vectorstore=None, persist_directory: str = "./chroma_db") -> List[Document]:
    """Load every chunk the role is permitted to see from the active Chroma collection."""
    try:
        if vectorstore is None:
            from app.embeddings import get_embeddings
            from langchain_chroma import Chroma
            vectorstore = Chroma(
                collection_name=get_active_collection_name(persist_directory),
                persist_directory=persist_directory,
                embedding_function=get_embeddings(),
            )
        role_filter = None if role == "admin" else {"$or": [{"role": role}, {"role": "general"}]}
        stored = vectorstore.get(where=role_filter) if role_filter else vectorstore.get()
        documents = stored.get("documents") or []
        metadatas = stored.get("metadatas") or []
        return [
            Document(page_content=doc, metadata=metadatas[i] if i < len(metadatas) else {})
            for i, doc in enumerate(documents)
        ]
    except Exception:
        return []


def get_bm25_index(role: str, vectorstore=None, persist_directory: str = "./chroma_db"):
    """Cache BM25 per role and active index generation."""
    generation = get_index_generation(persist_directory)
    cache_key = (role, generation)
    if cache_key in _bm25_cache:
        return _bm25_cache[cache_key]

    docs = _load_role_documents(role, vectorstore, persist_directory)
    if not docs:
        return None

    from rank_bm25 import BM25Okapi
    index = {"bm25": BM25Okapi([_tokenize(doc.page_content) for doc in docs]), "docs": docs}
    for old in [key for key in list(_bm25_cache) if key[0] == role]:
        _bm25_cache.pop(old, None)  # an upload makes a new generation; keep only the newest
    _bm25_cache[cache_key] = index
    return index


def bm25_search(
    query: str,
    role: str,
    top_k: int = 6,
    vectorstore=None,
    persist_directory: str = "./chroma_db",
    keep=lambda doc: True,
) -> List:
    """Sparse BM25 retrieval over role-permitted chunks; returns empty list on failure."""
    index = get_bm25_index(role, vectorstore, persist_directory)
    if not index:
        return []
    try:
        scores = index["bm25"].get_scores(_tokenize(query))
    except Exception:
        return []
    allowed = [(doc, score) for doc, score in zip(index["docs"], scores) if keep(doc)]
    ranked = sorted(allowed, key=lambda item: item[1], reverse=True)
    return [doc for doc, score in ranked[:top_k] if score > 0]
