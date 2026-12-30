import unittest
from scripts.benchmark_retrieval_models import validate_corpus


def _q(qid="q", authorized=("a",), relevant=None, **extra):
    data = {"id": qid, "text": "query", "authorized": list(authorized),
            "relevant": relevant if relevant is not None else {}}
    data.update(extra)
    return data


class BenchmarkInputTests(unittest.TestCase):
    def test_unknown_scope_rejected(self):
        data = {"synthetic": True, "documents": {"a": "text"},
                "queries": [_q(authorized=("secret",))]}
        with self.assertRaisesRegex(ValueError, "unknown authorized"):
            validate_corpus(data)

    def test_duplicate_query_rejected(self):
        q = _q()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_corpus({"synthetic": True, "documents": {"a": "text"},
                             "queries": [q, q]})

    def test_valid_and_non_synthetic(self):
        docs = {"a": "text"}
        self.assertEqual(validate_corpus({"synthetic": True, "documents": docs,
                                        "queries": [_q()]}), docs)
        with self.assertRaisesRegex(ValueError, "synthetic"):
            validate_corpus({"synthetic": False})

    def test_category_must_be_nonempty(self):
        with self.assertRaisesRegex(ValueError, "category"):
            validate_corpus({"synthetic": True, "documents": {"a": "text"},
                             "queries": [_q(category=" ")]})
        self.assertEqual(validate_corpus({
            "synthetic": True, "documents": {"a": "text"},
            "queries": [_q(category="exact")]}), {"a": "text"})


if __name__ == "__main__":
    unittest.main()
