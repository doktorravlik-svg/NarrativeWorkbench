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
