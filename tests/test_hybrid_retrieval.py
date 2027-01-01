import unittest
from novelforge_runtime.hybrid_retrieval import reciprocal_rank_fusion

class HybridRetrievalTests(unittest.TestCase):
    def test_hybrid_promotes_cross_channel_agreement(self):
        rows = reciprocal_rank_fusion({"fts":["a","b"],"dense":["c","b"],"sparse":["b","a"]},{"a","b","c"})
        self.assertEqual(rows[0].uid,"b")
        self.assertEqual(rows[0].channels,("dense","fts","sparse"))

    def test_unauthorized_and_duplicate_candidates_do_not_affect_scores(self):
        rankings={"dense":["secret","a","a","b"],"fts":["secret","b","a"]}
        scoped=reciprocal_rank_fusion(rankings,{"a","b"})
        clean=reciprocal_rank_fusion({"dense":["a","b"],"fts":["b","a"]},{"a","b"})
        self.assertEqual(scoped,clean)

    def test_ties_are_stable_and_limit_applies_after_fusion(self):
        self.assertEqual([x.uid for x in reciprocal_rank_fusion({"dense":["b","a"]},{"a","b"},limit=1)],["b"])
        self.assertEqual([x.uid for x in reciprocal_rank_fusion({"a":["b"],"b":["a"]},{"a","b"})],["a","b"])

    def test_empty_and_invalid_parameters(self):
        self.assertEqual(reciprocal_rank_fusion({},set()),[])
        self.assertEqual(reciprocal_rank_fusion({"fts":["a"]},{"a"},limit=0),[])
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion({},set(),rank_constant=0)

if __name__ == "__main__":
    unittest.main()
