import unittest

from novelforge_runtime.module_policy import MODULE_IDS, STYLE_POLICIES, resolve_modules


class ModulePolicyTests(unittest.TestCase):
    def test_every_style_has_inspector_required(self):
        for style, policy in STYLE_POLICIES.items():
            with self.subTest(style=style):
                self.assertIn("context_inspector", policy.required)
                self.assertFalse(policy.required & policy.recommended)

    def test_required_overrides_disable_and_recommendations_stay_off(self):
        result = resolve_modules("novel", {"continuity": False}, MODULE_IDS)
        self.assertTrue(result.ready)
        self.assertIn("continuity", result.enabled)
        self.assertNotIn("timeline", result.enabled)
        self.assertIn("timeline", result.recommended)

    def test_missing_required_blocks_without_auto_install(self):
        result = resolve_modules("novel", {}, frozenset({"context_inspector"}))
        self.assertFalse(result.ready)
        self.assertEqual(result.missing_required, frozenset({"continuity"}))
        self.assertNotIn("continuity", result.enabled)

    def test_explicit_optional_enable_and_disable(self):
        result = resolve_modules("descriptive", {"voice": True, "pacing": False}, MODULE_IDS)
        self.assertIn("voice", result.enabled)
        self.assertNotIn("pacing", result.enabled)
        self.assertIn("pacing", result.recommended)

    def test_rp_does_not_force_author_continuity(self):
        result = resolve_modules("rp", {}, MODULE_IDS)
        self.assertTrue(result.ready)
        self.assertNotIn("continuity", result.enabled)
        self.assertIn("continuity", result.recommended)

    def test_unknown_and_non_boolean_preferences_rejected(self):
        with self.assertRaises(ValueError):
            resolve_modules("novel", {"typo": True}, MODULE_IDS)
        with self.assertRaises(TypeError):
            resolve_modules("novel", {"voice": 1}, MODULE_IDS)
        with self.assertRaises(ValueError):
            resolve_modules("unknown", {}, MODULE_IDS)


if __name__ == "__main__":
    unittest.main()
