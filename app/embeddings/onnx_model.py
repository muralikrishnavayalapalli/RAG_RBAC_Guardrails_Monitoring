"""The two small local models, run with ONNX Runtime instead of PyTorch.

Same models and same results, but the installation is about 2 GB smaller and the API fits
on a small server.
"""
import ctypes
import sys
import threading
from pathlib import Path

import numpy as np

MODELS_DIR = Path(__file__).resolve().parents[2] / "resources" / "models"
EMBEDDING_REPO = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_REPO = "cross-encoder/ms-marco-MiniLM-L6-v2"
FILES = ("onnx/model.onnx", "tokenizer.json")


def model_folder(repo: str) -> Path:
    """The local folder of a model. Missing files are downloaded once."""
    folder = MODELS_DIR / repo.split("/")[1]
    for name in FILES:
        if not (folder / name).is_file():
            from huggingface_hub import hf_hub_download

            hf_hub_download(repo, name, local_dir=folder)
    return folder


def give_memory_back() -> None:
    """Loading a model needs much memory for a moment. Linux keeps it reserved until we ask."""
    if sys.platform == "linux":
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError):  # another C library, for example in Alpine
            pass


class OnnxModel:
    def __init__(self, folder: Path, max_tokens: int):
        import onnxruntime
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False  # gives memory back after a large batch
        self.session = onnxruntime.InferenceSession(
            str(folder / "onnx" / "model.onnx"), options, providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_tokens)
        self.tokenizer.enable_padding()
        self.lock = threading.Lock()  # one calculation at a time needs less memory
        self.input_names = {item.name for item in self.session.get_inputs()}
        give_memory_back()

    def run(self, texts: list) -> tuple:
        """(model output, attention mask)"""
        encoded = self.tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": [item.ids for item in encoded],
            "attention_mask": [item.attention_mask for item in encoded],
            "token_type_ids": [item.type_ids for item in encoded],
        }
        inputs = {name: np.array(value, dtype=np.int64) for name, value in inputs.items()}
        with self.lock:
            output = self.session.run(None, {name: inputs[name] for name in self.input_names})[0]
        return output, inputs["attention_mask"]


class EmbeddingModel:
    """Text -> 384 numbers. Mean of the word vectors, scaled to length 1."""

    dimension = 384

    def __init__(self, folder: Path = None):
        self.model = OnnxModel(folder or model_folder(EMBEDDING_REPO), max_tokens=256)

    def encode(self, texts: list, batch_size: int = 32) -> np.ndarray:
        parts = []
        for start in range(0, len(texts), batch_size):
            words, mask = self.model.run(list(texts[start:start + batch_size]))
            mask = mask[..., None]
            vectors = (words * mask).sum(axis=1) / mask.sum(axis=1)
            parts.append(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))
        return np.concatenate(parts)


class Reranker:
    """How well does this text answer this question? Higher is better."""

    def __init__(self, folder: Path = None):
        self.model = OnnxModel(folder or model_folder(RERANKER_REPO), max_tokens=512)

    def predict(self, pairs: list) -> np.ndarray:
        # One pair at a time: a batch would need 300 MB more memory and is not faster on a CPU.
        return np.array([self.model.run([tuple(pair)])[0][0, 0] for pair in pairs])


if __name__ == "__main__":  # used while the Docker image is built
    for repo in (EMBEDDING_REPO, RERANKER_REPO):
        print(f"Ready: {model_folder(repo)}")
