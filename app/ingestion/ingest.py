import argparse
import hashlib
import logging
from pathlib import Path
from uuid import uuid4

from filelock import FileLock
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma

from app.auth.models import RoleEnum
from app.documents.readers import UnreadableFile, read_file
from app.embeddings import get_embeddings
from app.guardrails.document_check import check_document
from app.utils.index_state import (
    get_active_collection_name,
    get_index_fingerprint,
    open_index,
    write_index_generation,
)

logger = logging.getLogger(__name__)
ROLES = {role.value for role in RoleEnum}
FILE_TYPES = {".md", ".csv", ".pdf", ".docx"}
LOCK_WAIT_SECONDS = 15 * 60


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _role_of(relative_source: str) -> str:
    """The first folder is the role: hr/2025/bonus.md belongs to hr."""
    return relative_source.split("/", 1)[0].lower()


def _check_files(root: Path) -> None:
    """Stop if a file has no known role. A guess could show it to the wrong people."""
    names = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
    readable = [name for name in names if Path(name).suffix in FILE_TYPES]
    wrong = [name for name in readable if "/" not in name or _role_of(name) not in ROLES]
    if wrong:
        raise ValueError(
            f"These files are not in a role folder ({', '.join(sorted(ROLES))}): {', '.join(wrong)}. "
            "The old index stays active."
        )
    skipped = [name for name in names if name not in readable]
    if skipped:
        print(f"Not loaded (only {', '.join(sorted(FILE_TYPES))}): {', '.join(skipped)}")


def _without_suspicious_files(docs: list) -> list:
    """Leave out every file with at least one suspicious record, and say which and why."""
    texts = {}
    for doc in docs:
        texts[doc.metadata["source"]] = f"{texts.get(doc.metadata['source'], '')}\n\n{doc.page_content}"
    held = {source: reasons for source, text in texts.items() if (reasons := check_document(text))}
    for source, reasons in held.items():
        print(f"Held back, please check this file: {Path(source).as_posix()} ({'; '.join(reasons)})")
    return [doc for doc in docs if doc.metadata["source"] not in held]


def load_documents(data_path: str):
    """Load records with stable document IDs and content-derived version identifiers."""
    # Imported here, because the API uses this file too and does not need these large packages.
    from langchain_community.document_loaders import CSVLoader, TextLoader, DirectoryLoader

    root = Path(data_path).resolve()
    _check_files(root)
    loaders = [
        DirectoryLoader(
            data_path,
            glob="**/*.md",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"},
        ),
        DirectoryLoader(data_path, glob="**/*.csv", loader_cls=CSVLoader),
    ]

    all_docs = []
    for loader in loaders:
        all_docs.extend(loader.load())
    for path in sorted(path for path in root.rglob("*") if path.suffix in {".pdf", ".docx"}):
        try:
            text = read_file(path.name, path.read_bytes())
        except UnreadableFile as error:
            print(f"Not loaded: {path.relative_to(root).as_posix()} ({error})")
            continue
        all_docs.append(Document(page_content=text, metadata={"source": str(Path(data_path) / path.relative_to(root))}))
    all_docs = _without_suspicious_files(all_docs)

    file_hashes = {}
    record_indexes = {}
    for doc in all_docs:
        source_value = doc.metadata.get("source")
        if not source_value:
            continue
        source_path = Path(source_value).absolute()
        relative_source = source_path.relative_to(Path(data_path).absolute()).as_posix()
        role = _role_of(relative_source)

        document_id = hashlib.sha256(
            f"{role}:{relative_source}".encode("utf-8")
        ).hexdigest()
        source_key = str(source_path)

        if source_key not in file_hashes:
            try:
                file_hashes[source_key] = _sha256_bytes(source_path.read_bytes())
            except OSError:
                file_hashes[source_key] = _sha256_bytes(doc.page_content.encode("utf-8"))

        record_index = record_indexes.get(source_key, 0)
        record_indexes[source_key] = record_index + 1
        content_hash = file_hashes[source_key]
        document_version_id = hashlib.sha256(
            f"{document_id}:{content_hash}".encode("utf-8")
        ).hexdigest()

        full_text = doc.page_content or ""
        headings = [line.strip().lstrip("#").strip() for line in full_text.splitlines() if line.strip().startswith("#")]
        title = headings[0] if headings else source_path.stem.replace("_", " ").title()
        document_date = None
        for line in full_text.splitlines():
            if line.strip().lower().startswith(("document date:", "report date:", "date:")):
                document_date = line.split(":", 1)[1].strip()
                break
        doc.metadata["title"] = title
        doc.metadata["document_date"] = document_date
        doc.metadata["role"] = role
        doc.metadata["source"] = relative_source
        doc.metadata["document_id"] = document_id
        doc.metadata["content_hash"] = content_hash
        doc.metadata["document_version_id"] = document_version_id
        doc.metadata["record_index"] = record_index
        doc.metadata["record_hash"] = _sha256_bytes(doc.page_content.encode("utf-8"))

    print(f"Loaded {len(all_docs)} document records.")
    return all_docs


def split_documents(all_docs: list):
    """Split records into chunks and assign deterministic chunk identifiers."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", ".", " ", ""],
    )
    chunks = splitter.split_documents(all_docs)
    chunk_indexes = {}
    for chunk in chunks:
        full_text = next((doc.page_content for doc in all_docs if doc.metadata.get("document_id") == chunk.metadata.get("document_id") and doc.metadata.get("record_index") == chunk.metadata.get("record_index")), "")
        heading = chunk.metadata.get("title")
        chunk_start = full_text.find(chunk.page_content[:80]) if chunk.page_content else 0
        prefix = full_text[:chunk_start] if chunk_start >= 0 else ""
        for line in prefix.splitlines():
            if line.strip().startswith("#"):
                heading = line.strip().lstrip("#").strip()
        chunk.metadata["section_heading"] = heading or chunk.metadata.get("title")
    for chunk in chunks:
        chunk_hash = _sha256_bytes(chunk.page_content.encode("utf-8"))
        document_version_id = chunk.metadata.get("document_version_id", "unknown")
        record_index = chunk.metadata.get("record_index", 0)
        record_key = (document_version_id, record_index)
        chunk_index = chunk_indexes.get(record_key, 0)
        chunk_indexes[record_key] = chunk_index + 1
        chunk.metadata["chunk_index"] = chunk_index
        chunk.metadata["chunk_hash"] = chunk_hash
        chunk.metadata["chunk_id"] = hashlib.sha256(
            f"{document_version_id}:{record_index}:{chunk_index}:{chunk_hash}".encode("utf-8")
        ).hexdigest()
    print(f"Success: Split into {len(chunks)} chunks.")
    return chunks


def fingerprint_of(chunk_ids: list) -> str:
    """Changes when a document, its role or the splitting changes."""
    return _sha256_bytes("\n".join(sorted(chunk_ids)).encode("utf-8"))


def lock_file(persist_directory: str) -> str:
    """Only one process may change the index."""
    return str(Path(persist_directory) / ".ingestion.lock")


def _index_is_current(persist_directory: str, fingerprint: str) -> bool:
    if get_index_fingerprint(persist_directory) != fingerprint:
        return False
    try:
        return open_index(persist_directory)._collection.count() > 0
    except Exception:  # the marker is there, but the collection is not
        return False


def _delete_old_collections(vector_db, keep: set) -> None:
    """Remove indexes that nobody uses, also those of a crashed build."""
    for collection in vector_db._client.list_collections():
        if collection.name.startswith("rag_") and collection.name not in keep:
            try:
                vector_db._client.delete_collection(collection.name)
            except Exception:
                logger.warning("Could not delete the old collection %s.", collection.name)


def store_in_chroma(chunks: list, persist_directory: str, only_if_needed: bool = False) -> None:
    """Build a new collection, check it, and only then make it the active one."""
    if not chunks:
        raise ValueError("No documents found. The old index stays active.")

    store_path = Path(persist_directory)
    store_path.mkdir(parents=True, exist_ok=True)
    fingerprint = fingerprint_of([chunk.metadata["chunk_id"] for chunk in chunks])

    # The operating system frees this lock when a process stops, even after a crash.
    # A second start waits here, and then finds a finished index.
    with FileLock(lock_file(persist_directory), timeout=LOCK_WAIT_SECONDS):
        if only_if_needed and _index_is_current(persist_directory, fingerprint):
            print("The index is up to date.")
            return

        previous_collection = get_active_collection_name(persist_directory)
        generation = uuid4().hex
        collection_name = f"rag_{generation[:16]}"
        vector_db = Chroma(
            collection_name=collection_name,
            persist_directory=persist_directory,
            embedding_function=get_embeddings(),
        )
        try:
            vector_db.add_documents(chunks, ids=[chunk.metadata["chunk_id"] for chunk in chunks])
            stored_count = vector_db._collection.count()
            if stored_count != len(chunks):
                raise RuntimeError(f"Index check failed: expected {len(chunks)} chunks, found {stored_count}.")
            write_index_generation(
                persist_directory, collection_name=collection_name, generation=generation, fingerprint=fingerprint,
            )
        except Exception:
            try:
                vector_db.delete_collection()
            except Exception:
                logger.warning("Could not delete the unfinished collection %s.", collection_name)
            raise

        # A running API may still be reading the previous index, so that one stays.
        _delete_old_collections(vector_db, keep={collection_name, previous_collection})
        print(f"Activated {collection_name} with {stored_count} chunks.")


def build_index(data_path: str, persist_directory: str, only_if_needed: bool = False, extra_chunks: list = ()) -> None:
    chunks = split_documents(load_documents(data_path)) + list(extra_chunks)
    store_in_chroma(chunks, persist_directory, only_if_needed=only_if_needed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the search index from resources/data.")
    parser.add_argument("--if-needed", action="store_true", help="do nothing if the documents have not changed")
    options = parser.parse_args()
    from app.documents.indexer import uploaded_chunks  # uploads must survive a rebuild

    build_index("./resources/data", "./chroma_db", only_if_needed=options.if_needed, extra_chunks=uploaded_chunks())
