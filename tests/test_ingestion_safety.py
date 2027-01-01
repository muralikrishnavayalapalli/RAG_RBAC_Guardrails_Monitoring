"""Every document gets the right role, and building the index is safe."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.ingestion import ingest
from app.pipeline.rag_chain import build_rag_chain, retrieve_contexts
from app.utils.index_state import get_active_collection_name


class SmallEmbeddings(Embeddings):
    """Fast stand-in for the real model."""

    def embed_query(self, text):
        return [float(len(text)), float(text.count("e")), 1.0]

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


class IngestionCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "data"
        self.db = str(Path(folder.name) / "chroma")
        patcher = patch("app.ingestion.ingest.get_embeddings", return_value=SmallEmbeddings())
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, text="# Title\nSome text."):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def collections(self):
        return {item.name for item in Chroma(persist_directory=self.db)._client.list_collections()} - {"langchain"}


class DocumentRoleTests(IngestionCase):
    def test_role_is_the_first_folder_also_for_deeper_folders(self):
        self.write("hr/pay.md")
        self.write("hr/2025/finance/bonus.md")
        self.write("Finance/budget.md")
        docs = ingest.load_documents(str(self.data))
        self.assertEqual(
            {doc.metadata["source"]: doc.metadata["role"] for doc in docs},
            {"hr/pay.md": "hr", "hr/2025/finance/bonus.md": "hr", "Finance/budget.md": "finance"},
        )

    def test_files_without_a_known_role_stop_the_ingestion(self):
        self.write("hr/pay.md")
        for name in ("notes.md", "Finance Team/budget.md"):
            with self.subTest(name=name):
                self.write(name)
                with self.assertRaises(ValueError) as error:
                    ingest.load_documents(str(self.data))
                self.assertIn(name, str(error.exception))
                (self.data / name).unlink()

    def test_files_that_cannot_be_read_are_named(self):
        self.write("hr/pay.md")
        self.write("hr/contract.pdf")
        with patch("builtins.print") as output:
            ingest.load_documents(str(self.data))
        self.assertIn("hr/contract.pdf", str(output.call_args_list))


class SafeIndexTests(IngestionCase):
    def setUp(self):
        super().setUp()
        self.write("hr/pay.md", "# Pay\nSalaries are paid on the last day.")

    def build(self, **options):
        ingest.build_index(str(self.data), self.db, **options)
        return get_active_collection_name(self.db)

    def test_nothing_is_built_again_when_the_documents_are_the_same(self):
        first = self.build(only_if_needed=True)
        self.assertEqual(self.build(only_if_needed=True), first)
        self.assertNotEqual(self.build(), first, "without the option it always builds")

    def test_changed_documents_are_built_again(self):
        first = self.build(only_if_needed=True)
        self.write("hr/pay.md", "# Pay\nSalaries are paid on the first day.")
        self.assertNotEqual(self.build(only_if_needed=True), first)

    def test_moving_a_file_to_another_role_builds_again(self):
        first = self.build(only_if_needed=True)
        (self.data / "finance").mkdir()
        (self.data / "hr/pay.md").rename(self.data / "finance/pay.md")
        self.assertNotEqual(self.build(only_if_needed=True), first)

    def test_a_crash_that_left_only_the_lock_file_is_repaired(self):
        Path(self.db).mkdir()
        (Path(self.db) / ".ingestion.lock").write_text("pid=1 started=1")
        self.assertTrue(self.build(only_if_needed=True).startswith("rag_"))

    def test_a_missing_collection_is_built_again(self):
        first = self.build(only_if_needed=True)
        Chroma(collection_name=first, persist_directory=self.db).delete_collection()
        self.assertNotEqual(self.build(only_if_needed=True), first)

    def test_two_starts_at_the_same_time_build_only_once(self):
        self.build()
        self.write("hr/new.md")
        before = self.collections()
        with ThreadPoolExecutor(2) as pool:
            names = set(pool.map(lambda _: self.build(only_if_needed=True), range(2)))
        self.assertEqual(len(names), 1)
        self.assertEqual(len(self.collections() - before), 1)

    def test_only_the_active_and_the_previous_index_are_kept(self):
        names = [self.build() for _ in range(4)]
        self.assertEqual(self.collections(), set(names[-2:]))

    def test_a_failed_build_keeps_the_old_index(self):
        first = self.build()
        with patch.object(Chroma, "add_documents", side_effect=RuntimeError("disk full")), self.assertRaises(RuntimeError):
            self.build()
        self.assertEqual(get_active_collection_name(self.db), first)
        self.assertEqual(self.collections(), {first})

    def test_no_documents_is_an_error(self):
        (self.data / "hr/pay.md").unlink()
        with self.assertRaises(ValueError):
            self.build()


class MissingIndexTests(IngestionCase):
    def test_search_without_an_index_is_an_error_and_not_an_empty_answer(self):
        with patch("app.pipeline.rag_chain.get_embeddings", return_value=SmallEmbeddings()), self.assertRaises(Exception):
            retrieve_contexts("hr", "When are salaries paid?", persist_directory=self.db)

    def test_the_chain_for_the_evaluation_opens_the_active_index(self):
        self.write("hr/pay.md")
        ingest.build_index(str(self.data), self.db)
        with patch("app.pipeline.rag_chain.get_embeddings", return_value=SmallEmbeddings()), \
             patch.dict("os.environ", {"GROQ_API_KEY": "test"}):
            _chain, retriever = build_rag_chain(self.db, "hr")
            self.assertEqual(len(retriever.invoke("pay")), 1)

    def test_health_check_does_not_create_an_empty_collection(self):
        from app.main import app
        with patch("app.main.open_index", side_effect=RuntimeError("missing")):
            response = TestClient(app).get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["vector_store"], {"status": "error"})


if __name__ == "__main__":
    unittest.main()
