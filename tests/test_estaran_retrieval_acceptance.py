import json
import unittest
from pathlib import Path

from scripts.benchmark_retrieval_models import latency_summary, validate_corpus
from novelforge_runtime.retrieval_benchmark import EvaluationQuery, evaluate
from novelforge_runtime.retrieval_fts_baseline import SQLiteFTSBaseline


class EstaranAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((Path(__file__).resolve().parents[1] /
            "benchmarks/retrieval/estaran_acceptance_v1.json").read_text(encoding="utf-8"))

    def test_fixture_languages_and_scope(self):
        docs = validate_corpus(self.data)
        self.assertEqual(len(self.data["queries"]), 12)
        self.assertTrue({"ru", "uk", "en", "ja", "zh"} <= {uid.split(":")[0] for uid in docs})
        self.assertTrue(any(not q["relevant"] for q in self.data["queries"]))

    def test_scoped_fts_has_no_leakage(self):
        docs = validate_corpus(self.data)
        queries = []
        rankings = {}
        with SQLiteFTSBaseline(docs) as fts:
            for q in self.data["queries"]:
                scope = set(q["authorized"])
                queries.append(EvaluationQuery(q["id"], q["relevant"], frozenset(scope)))
                rankings[q["id"]] = fts.search(q["text"], scope, limit=10)
        self.assertEqual(evaluate(queries, rankings, k=10).leakage, 0)

    def test_nearest_rank_percentiles(self):
        self.assertEqual(latency_summary([1., 2., 3., 4.]),
                         {"samples": 4, "p50_ms": 2., "p95_ms": 4.})
        with self.assertRaises(ValueError):
            latency_summary([float("nan")])

    def test_invalid_grade_and_cutoff(self):
        q = EvaluationQuery("q", {"a": 10000}, frozenset({"a"}))
        with self.assertRaises(ValueError):
            evaluate([q], {"q": ["a"]})
        with self.assertRaises(ValueError):
            evaluate([EvaluationQuery("q", {}, frozenset())], {"q": []}, k=True)

    def test_ground_truth_must_be_authorized(self):
        bad = dict(self.data)
        bad["queries"] = [dict(self.data["queries"][0], authorized=[])]
        with self.assertRaisesRegex(ValueError, "unauthorized"):
            validate_corpus(bad)
