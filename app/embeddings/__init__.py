"""Local, CPU-only embeddings. The model is loaded on first use."""

from app.embeddings.local_embeddings import LocalEmbeddings, get_embeddings

__all__ = ["LocalEmbeddings", "get_embeddings"]
