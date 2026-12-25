import json
import tempfile
import unittest
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langchain_chroma import Chroma

from app.ingestion.ingest import load_documents, split_documents
from app.retrieval.hybrid_rerank import bm25_search, reset_bm25_cache

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "resources" / "data"
FIXTURE = ROOT / "tests" / "fixtures" / "departmental_expansion_qa.json"


class DeterministicTestEmbeddings(Embeddings):
    """Offline deterministic embedding stub; actual Chroma storage/filtering is exercised."""
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        tokens = set(text.lower().split())
        vocabulary = ["hr", "recruitment", "onboarding", "engineering", "sprint",
                      "release", "incident", "finance", "invoice", "payment",
                      "budget", "expense", "workflow", "report", "pending"]
        return [float(token in tokens) for token in vocabulary]


class DepartmentalExpansionAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.documents = load_documents(str(DATA))
        cls.chunks = split_documents(cls.documents)

    def test_fixture_questions_map_to_documents_loaded_by_ingestion(self):
        ids = {doc.metadata.get("document_id") for doc in self.documents}
        for doc_id, questions in self.fixture["documents"].items():
            with self.subTest(doc_id=doc_id):
                self.assertIn(doc_id, ids)
                self.assertEqual(3, len(questions))

    def test_real_chroma_dense_and_bm25_filters_exclude_restricted_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Chroma(collection_name="departmental_access_test",
                           persist_directory=directory,
                           embedding_function=DeterministicTestEmbeddings())
            store.add_documents(self.chunks, ids=[doc.metadata["chunk_id"] for doc in self.chunks])
            try:
                for department, cases in self.fixture["cross_role_cases"].items():
                    for role in cases["roles_that_must_not_access"]:
                        where = {"$or": [{"role": role}, {"role": "general"}]}
                        with self.subTest(department=department, role=role, method="dense"):
                            dense = store.as_retriever(search_kwargs={"k": 100, "filter": where}).invoke(
                                f"{department} workflow report pending")
                            self.assertFalse(any(d.metadata.get("role") == department for d in dense))
                        reset_bm25_cache(role)
                        with self.subTest(department=department, role=role, method="BM25"):
                            sparse = bm25_search(f"{department} workflow report pending", role,
                                top_k=100, vectorstore=store, persist_directory=directory)
                            self.assertFalse(any(d.metadata.get("role") == department for d in sparse))
            finally:
                store.delete_collection()


if __name__ == "__main__":
    unittest.main()
