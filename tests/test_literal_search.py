import unittest

from novelforge_adapter.literal_search import literal_contains, normalize_literal


class LiteralSearchTests(unittest.TestCase):
    def test_unicode_case_and_normalization(self):
        self.assertTrue(literal_contains("КИЇВ", "київ"))
        self.assertTrue(literal_contains("Ґанок", "ґанок"))
        self.assertTrue(literal_contains("e\u0301", "É"))
        self.assertTrue(literal_contains("Straße", "STRASSE"))
        self.assertTrue(literal_contains("日本語の文章", "本語"))
        self.assertFalse(literal_contains("ёлка", "елка"))

    def test_wildcards_are_literal(self):
        for text, query in [("50%", "%"), ("a_b", "_"), ("C:\\book", "\\"), ('a"b', '"')]:
            self.assertTrue(literal_contains(text, query))
        self.assertFalse(literal_contains("anything", ""))
        self.assertFalse(literal_contains("abc", "%"))
        self.assertFalse(literal_contains("abc", "_"))


if __name__ == "__main__":
    unittest.main()
