import unittest
from scripts.benchmark_retrieval_models import validate_corpus


class BenchmarkInputTests(unittest.TestCase):
    def test_unknown_scope_rejected(self):
        data = {"synthetic": True, "documents": {"a": "text"},
                "queries": [{"id": "q", "authorized": ["secret"]}]}
        with self.assertRaisesRegex(ValueError, "unknown authorized"):
            validate_corpus(data)

    def test_duplicate_query_rejected(self):
        q = {"id": "q", "authorized": ["a"]}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_corpus({"synthetic": True, "documents": {"a": "text"},
                             "queries": [q, q]})

    def test_valid_and_non_synthetic(self):
        docs = {"a": "text"}
        self.assertEqual(validate_corpus({"synthetic": True, "documents": docs,
                                        "queries": [{"id": "q", "authorized": ["a"]}]}), docs)
        with self.assertRaisesRegex(ValueError, "synthetic"):
            validate_corpus({"synthetic": False})
