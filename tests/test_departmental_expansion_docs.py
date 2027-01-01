import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.embeddings import Embeddings
from langchain_chroma import Chroma

from app.ingestion.ingest import load_documents, split_documents
from app.pipeline.rag_chain import retrieve_contexts
from app.retrieval.hybrid_rerank import reset_bm25_cache

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "resources" / "data"
FIXTURE = ROOT / "tests" / "fixtures" / "departmental_expansion_qa.json"


class DeterministicTestEmbeddings(Embeddings):
    """Offline embedding stub; actual Chroma storage and role filters are exercised."""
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
        readable_ids = {
            line.split(":", 1)[1].strip().upper()
            for doc in self.documents
            for line in doc.page_content.splitlines()
            if line.strip().lower().startswith("document id:")
        }
        for doc_id, questions in self.fixture["documents"].items():
            with self.subTest(doc_id=doc_id):
                self.assertIn(doc_id, readable_ids)
                self.assertEqual(3, len(questions))

    def test_real_retrieve_contexts_enforces_department_access(self):
        # Windows cannot delete the files while Chroma still has them open.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            store = Chroma(
                collection_name="departmental_access_test",
                persist_directory=directory,
                embedding_function=DeterministicTestEmbeddings(),
            )
            store.add_documents(self.chunks, ids=[doc.metadata["chunk_id"] for doc in self.chunks])
            try:
                # Production retrieve_contexts runs dense, role-filtered BM25, RRF and reranking.
                # Only the external cross-encoder is stubbed.
                with patch("app.pipeline.rag_chain.rerank_documents", side_effect=lambda q, docs, top_k=3: docs[:top_k]):
                    for department, cases in self.fixture["cross_role_cases"].items():
                        question = {
                            "hr": "recruitment onboarding HR report vacancies",
                            "engineering": "engineering sprint release incident report",
                            "finance": "finance invoice payment budget expense",
                        }[department]
                        reset_bm25_cache()
                        with self.subTest(department=department, role=department):
                            own = retrieve_contexts(
                                department, question, persist_directory=directory,
                                vectorstore=store, top_k=100,
                            )
                            self.assertTrue(
                                any(doc.metadata.get("role") == department for doc in own),
                                f"{department} should retrieve its own chunks",
                            )
                        for role in cases["roles_that_must_not_access"]:
                            reset_bm25_cache()
                            with self.subTest(department=department, role=role):
                                other = retrieve_contexts(
                                    role, question, persist_directory=directory,
                                    vectorstore=store, top_k=100,
                                )
                                self.assertFalse(
                                    any(doc.metadata.get("role") == department for doc in other),
                                    f"{role} retrieved restricted {department} chunks",
                                )
            finally:
                reset_bm25_cache()
                store.delete_collection()


if __name__ == "__main__":
    unittest.main()
