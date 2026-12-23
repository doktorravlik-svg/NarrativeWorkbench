"""Regression coverage for the six requested prose styles and five specialist presets."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_PATH = ROOT / "NovelForge_v2.2.4.json"
CATALOG_PATH = ROOT / "novelforge_runtime" / "presets_catalog.json"
LOCALES = ROOT / "novelforge_runtime" / "web" / "locales"

STYLE_IDS = {
    "style_free_indirect", "style_camera_objective", "style_epistolary",
    "style_wry_sardonic", "style_lyrical_sensory", "style_pulp_adventure",
}
PRESET_IDS = {
    "builtin_ultra_micro_local", "builtin_deslop_surgical",
    "builtin_genre_wry_adventure", "builtin_cinematic_screenplay",
    "builtin_epistolary_lore",
}
LOCALE_KEYS = {
    "ultra_micro_local", "deslop_surgical", "genre_wry_adventure",
    "cinematic_screenplay", "epistolary_lore",
}


class ExtendedStylePresetCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = json.loads(CORE_PATH.read_text(encoding="utf-8"))
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        cls.prompts = {p["identifier"]: p for p in cls.core["prompts"]}
        cls.order = {p["identifier"]: p for p in cls.core["prompt_order"]}
        cls.presets = {p["uid"]: p for p in cls.catalog["presets"]}

    def test_six_styles_exist_in_prompt_and_order_and_group(self):
        self.assertTrue(STYLE_IDS.issubset(self.prompts))
        self.assertTrue(STYLE_IDS.issubset(self.order))
        groups = self.core["novelforge_meta"]["groups"]
        self.assertTrue(all(groups.get(uid) == "style_module" for uid in STYLE_IDS))
        self.assertTrue(all(self.prompts[uid]["enabled"] is False for uid in STYLE_IDS))
        self.assertTrue(all(self.order[uid]["enabled"] is False for uid in STYLE_IDS))
        self.assertTrue(STYLE_IDS.issubset(set(self.catalog["genre_mixer"]["primary_styles"])))

    def test_five_presets_and_all_module_references_are_valid(self):
        self.assertTrue(PRESET_IDS.issubset(self.presets))
        known = set(self.prompts)
        for uid in PRESET_IDS:
            preset = self.presets[uid]
            self.assertTrue(preset.get("i18n_key"))
            unknown = set(preset.get("enabled_overrides", {})) - known
            self.assertEqual(unknown, set(), f"{uid}: unknown modules {sorted(unknown)}")
            active_styles = [
                key for key, enabled in preset.get("enabled_overrides", {}).items()
                if key.startswith("style_") and enabled is True
            ]
            self.assertLessEqual(len(active_styles), 1, f"{uid}: exclusive styles {active_styles}")

    def test_all_eight_locales_have_the_five_catalog_labels(self):
        for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
            data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
            catalog = data["presets"]["catalog"]
            missing = LOCALE_KEYS - set(catalog)
            self.assertEqual(missing, set(), f"{code}: missing labels {sorted(missing)}")
            self.assertTrue(all(str(catalog[key]).strip() for key in LOCALE_KEYS))


if __name__ == "__main__":
    unittest.main()
