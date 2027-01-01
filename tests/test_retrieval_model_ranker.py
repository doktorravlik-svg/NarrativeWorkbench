import unittest
import numpy as np
from scipy.sparse import csr_matrix
from novelforge_runtime.retrieval_model_ranker import OfflineModelRanker, rank_scores


class Dense:
    def encode(self, texts):
        return np.array([[1., 0.] if "key" in t else [0., 1.] for t in texts])


class Sparse:
    def encode_document(self, texts):
        return csr_matrix([[1., 0.] if "key" in t else [0., 1.] for t in texts])
    def encode_query(self, texts):
        return csr_matrix([[1., 0.] if "key" in t else [0., 1.] for t in texts])


class ModelRankerTests(unittest.TestCase):
    def test_scope_before_limit_and_stable_tie(self):
        ranker = OfflineModelRanker({"secret": "key", "b": "key", "a": "key", "z": "rain"}, Dense(), Sparse())
        self.assertEqual(ranker.search("key", {"a", "b", "z"}, limit=1),
                         {"blink": ["a"], "shimmer": ["a"]})
        self.assertEqual(ranker.search("key", set(), limit=10), {"blink": [], "shimmer": []})

    def test_zero_sparse_scores_not_matches(self):
        ranker = OfflineModelRanker({"a": "rain"}, Dense(), Sparse())
        self.assertEqual(ranker.search("key", {"a"}, limit=10)["shimmer"], [])

    def test_invalid_scores_and_limit(self):
        with self.assertRaises(ValueError):
            rank_scores({"a": float("nan")}, {"a"}, limit=1)
        with self.assertRaises(ValueError):
            rank_scores({}, set(), limit=True)


    def test_timed_results_and_zero_dense_query(self):
        ranker = OfflineModelRanker({"a": "key", "b": "rain"}, Dense(), Sparse())
        result, times = ranker.search_timed("key", {"a", "b"}, limit=2)
        self.assertEqual(result, ranker.search("key", {"a", "b"}, limit=2))
        self.assertEqual(set(times), {"blink", "shimmer"})
        self.assertTrue(all(v >= 0 for v in times.values()))
        class ZeroDense(Dense):
            def encode(self, texts):
                return np.zeros((len(texts), 2), dtype=np.float32)
        zero = OfflineModelRanker({"a": "key"}, ZeroDense(), Sparse())
        self.assertEqual(zero.search("key", {"a"}, limit=1)["blink"], [])
        self.assertEqual(zero.search("key", {"a"}, limit=1)["shimmer"], ["a"])
