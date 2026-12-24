import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

from app.embeddings.local_embeddings import (
    QUERY_EMBEDDING_CACHE_MAX_SIZE,
    LocalSentenceTransformerEmbeddings,
)


class QueryEmbeddingCacheTests(unittest.TestCase):
    def make_embeddings(self, model_path=None):
        embeddings = LocalSentenceTransformerEmbeddings(model_path=model_path)
        model = Mock()
        model.encode.return_value = [[0.1, 0.2, 0.3]]
        model.get_sentence_embedding_dimension.return_value = 3
        embeddings._model = model
        return embeddings, model

    def test_repeated_exact_query_embeds_only_once_and_returns_copies(self):
        embeddings, model = self.make_embeddings()

        first = embeddings.embed_query("What is the policy?")
        first[0] = 99.0
        second = embeddings.embed_query("What is the policy?")

        self.assertEqual(model.encode.call_count, 1)
        self.assertEqual(second, [0.1, 0.2, 0.3])
        self.assertIsNot(first, second)

    def test_exact_query_text_is_not_normalized(self):
        embeddings, model = self.make_embeddings()

        embeddings.embed_query("Same query")
        embeddings.embed_query("same query")
        embeddings.embed_query("Same query ")

        self.assertEqual(model.encode.call_count, 3)

    def test_model_identity_is_part_of_cache_key(self):
        first, first_model = self.make_embeddings(model_path="/models/model-a")
        second, second_model = self.make_embeddings(model_path="/models/model-b")

        first.embed_query("shared text")
        first.embed_query("shared text")
        second.embed_query("shared text")

        self.assertEqual(first_model.encode.call_count, 1)
        self.assertEqual(second_model.encode.call_count, 1)

    def test_cache_is_bounded_and_evicts_least_recently_used(self):
        embeddings, model = self.make_embeddings()

        for index in range(QUERY_EMBEDDING_CACHE_MAX_SIZE + 1):
            model.encode.return_value = [[float(index), 0.2, 0.3]]
            embeddings.embed_query(f"query-{index}")

        self.assertEqual(len(embeddings._query_embedding_cache), QUERY_EMBEDDING_CACHE_MAX_SIZE)
        count_after_insert = model.encode.call_count
        embeddings.embed_query("query-0")
        self.assertEqual(model.encode.call_count, count_after_insert + 1)

    def test_concurrent_identical_queries_encode_once(self):
        embeddings, model = self.make_embeddings()
        barrier = threading.Barrier(8)
        original_encode = model.encode

        def slow_encode(*args, **kwargs):
            barrier_wait = False
            # A small synchronization window makes concurrent calls overlap.
            import time
            time.sleep(0.02)
            return original_encode(*args, **kwargs)

        model.encode.side_effect = slow_encode

        def run_query():
            return embeddings.embed_query("concurrent query")

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: run_query(), range(8)))

        self.assertEqual(model.encode.call_count, 1)
        self.assertTrue(all(result == [0.1, 0.2, 0.3] for result in results))


if __name__ == "__main__":
    unittest.main()
