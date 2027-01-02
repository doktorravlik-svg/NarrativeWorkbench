"""Synthetic SQLite baseline tests; no optional model dependencies."""
import unittest
from novelforge_runtime.retrieval_fts_baseline import SQLiteFTSBaseline


class SQLiteFTSBaselineTests(unittest.TestCase):
    def setUp(self):
        self.engine = SQLiteFTSBaseline({
            "allowed": "tower key keeper",
            "secret": "tower key keeper tower key keeper tower key",
            "foreign": "tower key keeper",
            "other": "rain garden",
        })
        self.addCleanup(self.engine.close)

    def test_scope_before_limit(self):
        self.assertEqual(self.engine.search("tower key", {"allowed"}, limit=1),
                         ["allowed"])
        self.assertEqual(self.engine.search("tower key", {"other"}, limit=1), [])

    def test_empty_scope_and_query(self):
        self.assertEqual(self.engine.search("tower", set()), [])
        self.assertEqual(self.engine.search('"""', {"allowed"}), [])
        self.assertEqual(self.engine.search("tower", {"allowed"}, limit=0), [])

    def test_untrusted_fts_syntax_is_tokenized(self):
        self.assertEqual(self.engine.search('tower OR "key"', {"allowed"}),
                         ["allowed"])
        self.assertEqual(self.engine.search("rain", {"other", "allowed"}), ["other"])

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            self.engine.search("tower", {"allowed"}, limit=-1)


if __name__ == "__main__":
    unittest.main()
