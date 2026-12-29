"""Tests for Narrative DNA composition contract."""
import unittest
from novelforge_runtime.narrative_dna import Facet, Module, compose

class NarrativeDNATests(unittest.TestCase):
    def test_mixed_traditions_and_author_style(self):
        modules = [Module("fantasy", "genre", "Use coherent speculative rules."),
                   Module("romance", "relationship", "Develop mutual agency."),
                   Module("myth", "mythology", "Use the selected fictional myth."),
                   Module("martial", "martial", "Keep fighting consequences."),
                   Module("faith", "belief", "Respect the fictional belief system.")]
        result = compose(modules, "Use quiet lyrical prose.")
        self.assertTrue(result.ready)
        self.assertEqual(result.source_map, ("faith", "myth", "martial", "romance", "fantasy", "author_guide"))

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

    def test_order_independent_and_facet_override(self):
        cultivation = Module("cultivation", "power", "Keep sects and training.",
            facets=(Facet("magic", "yes", "Allow spiritual magic."),
                    Facet("combat", "martial", "Use disciplined combat.")))
        no_magic = Module("grounded", "world", "Use grounded rules.",
            facets=(Facet("magic", "no", "No supernatural magic."),))
        a = compose([cultivation, no_magic], choices={"magic": "no"})
        b = compose([no_magic, cultivation], choices={"magic": "no"})
        self.assertEqual(a, b)
        self.assertTrue(a.ready)
        self.assertIn("Keep sects and training.", a.instructions)
        self.assertIn("Use disciplined combat.", a.instructions)
        self.assertNotIn("Allow spiritual magic.", a.instructions)
        self.assertIn("cultivation#combat", a.source_map)

    def test_invalid_choice_blocks_and_conflicts_are_stable(self):
        a = Module("a", "world", "A", facets=(Facet("magic", "yes", "Magic."),))
        b = Module("b", "world", "B", facets=(Facet("magic", "no", "No magic."),))
        self.assertFalse(compose([a], choices={"magic": "unknown"}).ready)
        self.assertEqual(compose([a,b]).conflicts, compose([b,a]).conflicts)

if __name__ == "__main__":
    unittest.main()
