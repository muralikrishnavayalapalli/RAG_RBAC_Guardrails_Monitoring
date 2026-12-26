"""Real ingestion and role-filtered dense/BM25 access smoke test.

Run from the repository root with the project's activated virtual environment:
    python resources/test_data/check_access.py
This script rebuilds/activates the app's Chroma index before checking retrieval.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ingestion.ingest import load_documents, split_documents, store_in_chroma
from app.embeddings import get_embeddings
from app.retrieval.hybrid_rerank import bm25_search, reset_bm25_cache
from app.utils.index_state import get_active_collection_name
from langchain_chroma import Chroma

DATA_DIR = ROOT / "resources" / "data"
DB_DIR = ROOT / "chroma_db"
ROLES = ("hr", "engineering", "admin")
QUERIES = (
    "employee security storage and phishing reporting",
    "support escalation Sev-1 acknowledgement incident channel",
    "restricted invoice notification production incident retry loop release 4.8.2",
    "privileged account lockout audited break-glass recovery",
    "security quiet hours reminder schedule 8 PM 9 PM",
)
ALL_ROLES = {"general", "hr", "marketing", "finance", "engineering", "admin"}

def permitted(role, doc_role):
    if role == "admin":
        return doc_role in ALL_ROLES
    return doc_role in {role, "general"}

def check_results(role, method, results):
    violations = []
    for doc in results:
        doc_role = (doc.metadata or {}).get("role", "")
        source = (doc.metadata or {}).get("source", "<unknown source>")
        if not permitted(role, doc_role):
            violations.append(f"{source} [role={doc_role}]")
    status = "FAIL" if violations else "PASS"
    print(f"{status} | role={role:<12} | search={method:<6} | results={len(results)}")
    for violation in violations:
        print(f"  UNAUTHORIZED: {violation}")
    return not violations

def main():
    print(f"Data directory: {DATA_DIR}")
    print(f"Chroma directory: {DB_DIR}")
    raw = load_documents(str(DATA_DIR))
    chunks = split_documents(raw)
    store_in_chroma(chunks, str(DB_DIR))
    reset_bm25_cache()

    vectorstore = Chroma(
        collection_name=get_active_collection_name(str(DB_DIR)),
        persist_directory=str(DB_DIR),
        embedding_function=get_embeddings(),
    )
    all_pass = True
    for role in ROLES:
        dense_filter = None if role == "admin" else {"$or": [{"role": role}, {"role": "general"}]}
        retriever = vectorstore.as_retriever(search_kwargs={"k": 8, **({"filter": dense_filter} if dense_filter else {})})
        for query in QUERIES:
            dense = retriever.invoke(query)
            sparse = bm25_search(query, role, top_k=8, vectorstore=vectorstore, persist_directory=str(DB_DIR))
            all_pass &= check_results(role, "dense", dense)
            all_pass &= check_results(role, "BM25", sparse)

    print("\nRESULT:", "PASS — no unauthorized documents in tested retrieval results" if all_pass
          else "FAIL — unauthorized document(s) returned")
    return 0 if all_pass else 1

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BLOCKED/ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("Check installed project dependencies and local embedding model/network access.", file=sys.stderr)
        raise
