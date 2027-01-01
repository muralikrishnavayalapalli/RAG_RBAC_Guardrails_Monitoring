"""Adds uploaded documents to the running search index and removes them again."""
import hashlib

from filelock import FileLock
from langchain_core.documents import Document as Text
from sqlalchemy import inspect

from app.auth import database
from app.auth.models import Document
from app.embeddings import get_embeddings
from app.ingestion.ingest import LOCK_WAIT_SECONDS, fingerprint_of, lock_file, split_documents
from app.utils.index_state import get_active_collection_name, open_index, write_index_generation

INDEX_DIR = "./chroma_db"
IN_THE_SEARCH = ("not reviewed", "verified")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunks_of(document: Document) -> list:
    """The role comes from the database, never from the text. "general" means: everyone may read it."""
    return split_documents([Text(page_content=document.text, metadata={
        "title": document.name,
        "document_date": None,
        "role": "general" if document.company else document.department,
        "source": f"{document.department}/uploads/{document.id}/{document.name}",
        "document_id": document.id,
        "content_hash": document.content_hash,
        "document_version_id": _sha(f"{document.id}:{document.content_hash}"),
        "record_index": 0,
        "record_hash": document.content_hash,
        "uploaded_by": document.uploaded_by,
        "review": document.status,
    })])


def uploaded_chunks() -> list:
    """For a full rebuild: everything that the search may find now."""
    with database.SessionLocal() as db:
        # Docker builds the index before the first start, so there is no table yet. Any other
        # error must stop the rebuild, because it would lose the uploads.
        if not inspect(db.get_bind()).has_table(Document.__tablename__):
            return []
        documents = db.query(Document).filter(Document.status.in_(IN_THE_SEARCH)).all()
        return [chunk for document in documents for chunk in chunks_of(document)]


def publish(add: Document = None, remove: list = ()) -> None:
    """Change the active index. The new generation tells the API to forget saved answers."""
    with FileLock(lock_file(INDEX_DIR), timeout=LOCK_WAIT_SECONDS):
        index = open_index(INDEX_DIR, get_embeddings())
        if add is not None:
            chunks = chunks_of(add)
            index.add_documents(chunks, ids=[chunk.metadata["chunk_id"] for chunk in chunks])
        for document_id in remove:
            index._collection.delete(where={"document_id": document_id})
        write_index_generation(
            INDEX_DIR,
            collection_name=get_active_collection_name(INDEX_DIR),
            fingerprint=fingerprint_of(index._collection.get(include=[])["ids"]),
        )
