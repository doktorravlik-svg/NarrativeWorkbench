"""Benchmark harness tests; synthetic IDs only."""
import unittest
import json
from pathlib import Path
from novelforge_runtime.retrieval_benchmark import (
    EvaluationQuery, evaluate, evaluate_by_category,
)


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

    def test_committed_smoke_fixture(self):
        path = Path(__file__).resolve().parents[1] / "benchmarks/retrieval/estaran_smoke.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(data["synthetic"])
        queries = [EvaluationQuery(q["id"], q["relevant"], frozenset(q["authorized"]))
                   for q in data["queries"]]
        result = evaluate(queries, data["rankings"]["baseline"])
        self.assertEqual(result.queries, 5)
        self.assertEqual(result.leakage, 0)
        self.assertGreater(result.mrr, 0)

    def test_metrics_by_category(self):
        queries = [
            EvaluationQuery("a", {"x": 1}, frozenset({"x"}), category="exact"),
            EvaluationQuery("b", {}, frozenset({"y"}), category="no_answer"),
        ]
        report = evaluate_by_category(queries, {"a": ["x"], "b": []}, k=5)
        self.assertEqual(set(report), {"exact", "no_answer"})
        self.assertEqual(report["exact"].mrr, 1.0)
        self.assertEqual(report["no_answer"].queries, 1)
        self.assertEqual(report["no_answer"].leakage, 0)

    def test_extended_corpus_categories_validate(self):
        from scripts.benchmark_retrieval_models import validate_corpus
        path = Path(__file__).resolve().parents[1] / "benchmarks/retrieval/estaran_extended_v1.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        docs = validate_corpus(data)
        self.assertGreaterEqual(len(docs), 20)
        categories = {q["category"] for q in data["queries"]}
        self.assertTrue({
            "exact", "paraphrase", "cross_language", "cjk_short",
            "hard_negative", "foreign_branch", "stale_revision",
            "secret_decoy", "no_answer",
        } <= categories)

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
