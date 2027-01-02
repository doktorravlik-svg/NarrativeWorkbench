import unittest
from novelforge_runtime.runtime import scene_steering_suffix

class SteeringTests(unittest.TestCase):
    def test_optional_unicode(self):
        self.assertEqual(scene_steering_suffix(None), "")
        self.assertEqual(scene_steering_suffix("  "), "")
        self.assertTrue(scene_steering_suffix("Не раскрывай карту").endswith("Не раскрывай карту"))

    def test_bounds(self):
        self.assertTrue(scene_steering_suffix("x" * 500))
        for value in ("x" * 501, "a\x00b", 42):
            with self.assertRaises(ValueError):
                scene_steering_suffix(value)
