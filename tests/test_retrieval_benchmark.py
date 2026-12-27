"""Benchmark harness tests; synthetic IDs only."""
import unittest
from novelforge_runtime.retrieval_benchmark import EvaluationQuery, evaluate


class RetrievalBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.queries = [
            EvaluationQuery("exact", {"scene:a": 2, "scene:b": 1},
                            frozenset({"scene:a", "scene:b", "scene:c"})),
            EvaluationQuery("no-answer", {}, frozenset({"scene:a"})),
        ]

    def test_perfect_ranking(self):
        m = evaluate(self.queries, {"exact": ["scene:a", "scene:b"],
                                    "no-answer": []}, k=10)
        self.assertEqual(m.recall, 0.5)
        self.assertEqual(m.mrr, 0.5)
        self.assertEqual(m.ndcg, 0.5)
        self.assertEqual(m.leakage, 0)

    def test_duplicate_does_not_inflate_metrics_and_leak_is_counted(self):
        m = evaluate(self.queries, {"exact": ["scene:a", "scene:a", "scene:b",
                                               "foreign", "foreign"],
                                    "no-answer": ["secret"]}, k=1)
        self.assertEqual(m.recall, 0.25)
        self.assertEqual(m.leakage, 2)

    def test_rank_penalty(self):
        m = evaluate(self.queries[:1], {"exact": ["scene:c", "scene:a"]}, k=2)
        self.assertEqual(m.recall, 0.5)
        self.assertEqual(m.mrr, 0.5)
        self.assertLess(m.ndcg, 1)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            evaluate([], {})
        with self.assertRaises(ValueError):
            evaluate(self.queries, {}, k=0)
        with self.assertRaises(ValueError):
            evaluate(self.queries, {"exact": []})
        with self.assertRaises(ValueError):
            evaluate([EvaluationQuery("q", {"secret": 1}, frozenset())],
                     {"q": []})
        with self.assertRaises(ValueError):
            evaluate([EvaluationQuery("q", {"a": -1}, frozenset({"a"}))],
                     {"q": []})


if __name__ == "__main__":
    unittest.main()
