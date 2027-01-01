"""The small reranker, one thread, small words in the keyword search, and "no answer" in the audit log."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.documents import Document

from app.embeddings import onnx_model
from app.main import app, get_current_user
from app.pipeline.rag_chain import NEUTRAL_FALLBACK
from app.retrieval import hybrid_rerank
from app.utils.audit_reader import summarize_events


class SmallRerankerTests(unittest.TestCase):
    def load(self, files):
        with tempfile.TemporaryDirectory() as folder, patch.object(onnx_model, "MODELS_DIR", Path(folder)), \
             patch.object(onnx_model, "OnnxModel") as model, patch.object(onnx_model, "model_folder", return_value=Path("full")) as download:
            place = Path(folder) / "ms-marco-MiniLM-L6-v2" / "onnx"
            place.mkdir(parents=True)
            for name in files:
                (place / name).touch()
            onnx_model.Reranker()
        return model.call_args, download.called

    def test_the_small_model_is_used_and_the_large_one_is_not_needed(self):
        call, downloaded = self.load(["model_small.onnx"])
        self.assertEqual((call.kwargs["name"], downloaded), ("model_small.onnx", False))

    def test_without_the_small_model_the_large_one_works(self):
        call, downloaded = self.load([])
        self.assertEqual((call.args[0], downloaded), (Path("full"), True))

    def test_a_model_uses_one_thread(self):
        with patch("onnxruntime.InferenceSession") as session, patch("tokenizers.Tokenizer.from_file"):
            session.return_value.get_inputs.return_value = [SimpleNamespace(name="input_ids")]
            onnx_model.OnnxModel(Path("x"), max_tokens=3)
        self.assertEqual(session.call_args.args[1].intra_op_num_threads, 1)


class SmallWordsTests(unittest.TestCase):
    def test_question_words_do_not_count(self):
        self.assertEqual(hybrid_rerank._tokenize("How many vacancies are open?"), ["vacanc", "open"])
        self.assertEqual(hybrid_rerank._tokenize("Who handles IT tickets?"), ["who", "handl", "it", "ticket"])

    def test_the_word_how_does_not_put_a_wrong_page_first(self):
        docs = [Document(page_content=text, metadata={"role": "hr"}) for text in (
            "How to apply: these are open days. How to reach us.", "Report. Open vacancies: 18.",
            "Leave rules for the team.", "Salary rules for the team.", "Travel rules for the team.",
        )]
        self.addCleanup(hybrid_rerank.reset_bm25_cache)
        with patch.object(hybrid_rerank, "get_index_generation", return_value="small-words"), \
             patch.object(hybrid_rerank, "_load_role_documents", return_value=docs):
            found = hybrid_rerank.bm25_search("How many vacancies are open?", "hr")
        self.assertIn("vacancies: 18", found[0].page_content)

    def test_a_question_of_small_words_finds_nothing_and_does_not_crash(self):
        with patch.object(hybrid_rerank, "get_bm25_index", return_value=None):
            self.assertEqual(hybrid_rerank.bm25_search("How are you?", "hr"), [])
        self.assertEqual(hybrid_rerank._tokenize("How are you?"), [])


class NoAnswerTests(unittest.TestCase):
    def ask(self, answer, sources):
        app.dependency_overrides[get_current_user] = lambda: {"username": "bob", "role": "hr"}
        self.addCleanup(app.dependency_overrides.clear)
        with patch("app.main.check_input_guardrail", return_value=None), patch("app.main.question_limit.allow", return_value=True), \
             patch("app.main.generate_response_with_sources", return_value=(answer, sources)), patch("app.main.log_audit_event") as log:
            TestClient(app).post("/api/v1/chat", json={"question": "Where is the zebra?"})
        return log.call_args.args[4]

    def test_the_audit_log_knows_if_there_was_an_answer(self):
        self.assertEqual(self.ask(NEUTRAL_FALLBACK, []), "NO_ANSWER")
        self.assertEqual(self.ask("Level 7 [1].", [{"file_name": "a.md"}]), "PASSED")

    def test_the_summary_counts_them_apart(self):
        summary = summarize_events([{"action": "STREAM", "guardrail_status": status} for status in ("PASSED", "NO_ANSWER", "FAILED")])
        self.assertEqual((summary["passed"], summary["no_answer"], summary["failed"], summary["blocked"]), (1, 1, 1, 0))


if __name__ == "__main__":
    unittest.main()
