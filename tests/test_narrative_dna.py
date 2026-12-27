"""Tests for Narrative DNA composition contract."""
import unittest
from novelforge_runtime.narrative_dna import Module, compose

class NarrativeDNATests(unittest.TestCase):
    def test_mixed_traditions_and_author_style(self):
        modules = [Module("fantasy", "genre", "Use coherent speculative rules."),
                   Module("romance", "relationship", "Develop mutual agency."),
                   Module("myth", "mythology", "Use the selected fictional myth."),
                   Module("martial", "martial", "Keep fighting consequences."),
                   Module("faith", "belief", "Respect the fictional belief system.")]
        result = compose(modules, "Use quiet lyrical prose.")
        self.assertTrue(result.ready)
        self.assertEqual(result.source_map, tuple(m.uid for m in modules) + ("author_guide",))

    def test_conflicting_worlds_require_explicit_choice(self):
        a = Module("earth", "world", "Use Earth.", (("world", "earth"),))
        b = Module("other", "world", "Use secondary world.", (("world", "other"),))
        self.assertFalse(compose([a,b]).ready)
        result = compose([a,b], choices={"world":"other"})
        self.assertTrue(result.ready)
        self.assertEqual(result.source_map, ("other",))

    def test_duplicate_and_unknown_modules_block(self):
        a = Module("a", "genre", "A")
        self.assertFalse(compose([a,a]).ready)
        self.assertFalse(compose([Module("x","invalid","X")]).ready)

    def test_composition_is_deterministic(self):
        a = Module("a","style","A")
        self.assertEqual(compose([a]), compose([a]))

if __name__ == "__main__":
    unittest.main()
