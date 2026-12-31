"""The ONNX models and the demo accounts."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from langchain_chroma import Chroma
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace

from app.embeddings import LocalEmbeddings
from app.embeddings.onnx_model import EmbeddingModel, OnnxModel, Reranker, model_folder
from app.retrieval import hybrid_rerank
from app.utils.index_state import write_index_generation

ROOT = Path(__file__).resolve().parents[1]


class OnnxModelTests(unittest.TestCase):
    def test_vector_is_the_mean_of_the_real_words_with_length_one(self):
        words = np.array([[[3.0, 0.0], [3.0, 8.0], [99.0, 99.0]]])  # the last word is only padding
        with patch("app.embeddings.onnx_model.OnnxModel", return_value=Mock(run=Mock(return_value=(words, np.array([[1, 1, 0]]))))):
            vector = EmbeddingModel(Path("x")).encode(["two words"])
        np.testing.assert_allclose(vector, [[0.6, 0.8]])

    def test_reranker_gives_one_score_for_each_pair(self):
        with patch("app.embeddings.onnx_model.OnnxModel", return_value=Mock(run=Mock(side_effect=[(np.array([[1.5]]), None), (np.array([[-2.0]]), None)]))):
            self.assertEqual(Reranker(Path("x")).predict([["q", "a"], ["q", "b"]]).tolist(), [1.5, -2.0])

    def test_files_are_downloaded_only_if_they_are_missing(self):
        with patch("app.embeddings.onnx_model.MODELS_DIR", ROOT / "does-not-exist"), patch("huggingface_hub.hf_hub_download") as download:
            model_folder("owner/name")
        self.assertEqual([call.args[1] for call in download.call_args_list], ["onnx/model.onnx", "tokenizer.json"])

    def test_search_still_works_without_the_reranker(self):
        docs = [SimpleNamespace(page_content=str(number)) for number in range(5)]
        with patch.object(hybrid_rerank, "_reranker_instance", None), patch.object(hybrid_rerank, "Reranker", side_effect=OSError):
            self.assertEqual(hybrid_rerank.rerank_documents("q", docs), docs[:3])
        with patch.object(hybrid_rerank, "USE_RERANKER", False), patch.object(hybrid_rerank, "Reranker") as load:
            self.assertEqual(hybrid_rerank.rerank_documents("q", docs), docs[:3])
            load.assert_not_called()


class RealTokenizerTests(unittest.TestCase):
    def test_text_is_cut_and_filled_up(self):
        """Fails if a new tokenizers version works differently."""
        tokenizer = Tokenizer(WordLevel({"[PAD]": 0, "a": 1, "b": 2}, unk_token="[PAD]"))
        tokenizer.pre_tokenizer = Whitespace()
        with tempfile.TemporaryDirectory() as folder, patch("onnxruntime.InferenceSession") as session:
            tokenizer.save(str(Path(folder) / "tokenizer.json"))
            session.return_value.get_inputs.return_value = [SimpleNamespace(name="input_ids"), SimpleNamespace(name="attention_mask")]
            session.return_value.run.return_value = ["output"]
            output, mask = OnnxModel(Path(folder), max_tokens=3).run(["a b a b", "a"])
        inputs = session.return_value.run.call_args.args[1]
        self.assertEqual((output, inputs["input_ids"].tolist(), mask.tolist()), ("output", [[1, 2, 1], [1, 0, 0]], [[1, 1, 1], [1, 0, 0]]))


class FirstRequestsTogetherTests(unittest.TestCase):
    """Five people ask the first question at the same moment."""

    def together(self, action):
        with ThreadPoolExecutor(5) as pool:
            return list(pool.map(lambda _: action(), range(5)))

    def slow(self, *_args):
        time.sleep(0.05)
        return Mock()

    def test_each_model_is_loaded_once(self):
        with patch("app.embeddings.local_embeddings.EmbeddingModel", side_effect=self.slow) as load:
            embeddings = LocalEmbeddings()
            self.together(lambda: embeddings.model)
            self.assertEqual(load.call_count, 1)
        with patch.object(hybrid_rerank, "_reranker_instance", None), patch.object(hybrid_rerank, "Reranker", side_effect=self.slow) as load:
            self.together(hybrid_rerank.get_reranker)
            self.assertEqual(load.call_count, 1)

    def test_the_index_opens_without_an_error(self):
        code = (
            "import sys; from concurrent.futures import ThreadPoolExecutor as Pool; from app.utils.index_state import open_index\n"
            "with Pool(8) as pool: print(sum(pool.map(lambda _: open_index(sys.argv[1])._collection.count(), range(8))))"
        )
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            Chroma(collection_name="rag_x", persist_directory=folder)
            write_index_generation(folder, collection_name="rag_x")
            result = subprocess.run([sys.executable, "-c", code, folder], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(result.stdout.strip(), "0", result.stderr[-500:])


class DemoModeTests(unittest.TestCase):
    def users(self, **settings):
        """Start a fresh Python process, because the settings are read at the start."""
        environment = {**os.environ, "DATABASE_URL": "sqlite://", "JWT_SECRET_KEY": "x" * 40, "PYTHONPATH": str(ROOT), **settings}
        code = "from app.auth.users import demo_users_allowed; print(demo_users_allowed())"
        result = subprocess.run([sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True, cwd=ROOT)
        return result.stdout.split()[-1]

    def test_production_has_demo_accounts_only_in_demo_mode(self):
        self.assertEqual(self.users(APP_ENV="production", DEMO_MODE="false", ENABLE_DEMO_USERS="true"), "False")
        self.assertEqual(self.users(APP_ENV="production", DEMO_MODE="true"), "True")
        self.assertEqual(self.users(APP_ENV="development", DEMO_MODE="false", ENABLE_DEMO_USERS="true"), "True")


if __name__ == "__main__":
    unittest.main()
