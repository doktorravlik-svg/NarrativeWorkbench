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


NEW_PRESETS = {"builtin_" + k for k in ["voyage_micro_rp","reasoning_architect","dialogue_banter_spark"]}
NEW_FLAVORS = {"flavor_" + k for k in ["slow_burn_tension","unreliable_narrator"]}
NEW_MODELS = ["gemma4_26b_moe","qwen4_deepseek_v4"]
NEW_LABELS = {"voyage_micro_rp", "reasoning_architect", "dialogue_banter_spark"}


class ExtendedStylePresetCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = json.loads(CORE_PATH.read_text(encoding="utf-8"))
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        cls.prompts = {p["identifier"]: p for p in cls.core["prompts"]}
        cls.order = {p["identifier"]: p for p in cls.core["prompt_order"]}
        cls.presets = {p["uid"]: p for p in cls.catalog["presets"]}

    def test_glm53_profile_has_resolvable_sampling_contract(self):
        profile = self.catalog["genre_mixer"]["model_profiles"]["glm5_3_balanced"]
        self.assertEqual(profile["i18n_key"], "presets.mixer.model.glm5_3_balanced")
        self.assertEqual(profile["settings_overrides"], {
            "temperature": 0.8,
            "top_p": 0.9,
            "repetition_penalty": 1.02,
            "dry_multiplier": 0.5,
        })
        self.assertFalse({"temperature", "top_p", "rep_pen", "dry_multiplier"} & profile.keys())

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

    def test_plan3_catalog_additions_are_unique_and_reference_core(self):
        mixer = self.catalog["genre_mixer"]
        ids = [p["uid"] for p in self.catalog["presets"]]
        flavors = {f["id"]: f for f in mixer["secondary_flavors"]}
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(NEW_PRESETS.issubset(ids))
        self.assertTrue(NEW_FLAVORS.issubset(flavors))
        self.assertTrue(set(NEW_MODELS).issubset(mixer["model_profiles"]))
        known = set(self.prompts)
        for uid in NEW_PRESETS:
            preset = self.presets[uid]
            self.assertFalse(set(preset["enabled_overrides"]) - known)
            self.assertFalse(set(preset.get("content_overrides", {})) - known)
            self.assertLessEqual(sum(v is True for k, v in preset["enabled_overrides"].items()
                                     if k.startswith("style_")), 1)
        for uid in NEW_FLAVORS:
            self.assertFalse(set(flavors[uid]["enable"]) - known)
        micro = self.presets["builtin_voyage_micro_rp"]["enabled_overrides"]
        self.assertTrue(micro["tracker_scene"])
        self.assertTrue(micro["tracker_event_log"])
        self.assertTrue(micro["tracker_update_contract"])
        self.assertTrue(all(not value for key, value in micro.items()
                            if key.startswith("tracker_") and key not in
                            {"tracker_scene", "tracker_event_log", "tracker_update_contract"}))
        for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
            locale = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))["presets"]
            self.assertTrue(NEW_LABELS.issubset(locale["catalog"]))
            self.assertTrue({"slow_burn_tension", "unreliable_narrator"}.issubset(locale["mixer"]["flavor"]))
            self.assertTrue(set(NEW_MODELS).issubset(locale["mixer"]["model"]))

    def test_all_eight_locales_have_the_five_catalog_labels(self):
        for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
            data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
            catalog = data["presets"]["catalog"]
            missing = LOCALE_KEYS - set(catalog)
            self.assertEqual(missing, set(), f"{code}: missing labels {sorted(missing)}")
            self.assertTrue(all(str(catalog[key]).strip() for key in LOCALE_KEYS))



    def test_genre_expansion_contract_and_localization(self):
        slugs = ["gothic_horror","psychological_horror","cosmic_horror","folk_horror","romance","dark_romance","romantic_fantasy","cozy_mystery","space_opera","urban_fantasy","progression_fantasy","slice_of_life","family_saga","comedy_satire","heist_caper"]
        for slug in slugs:
            uid = "builtin_genre_" + slug
            preset = self.presets[uid]
            self.assertEqual(preset["category"], "genre")
            self.assertFalse(set(preset["enabled_overrides"]) - set(self.prompts))
            self.assertEqual(sum(v is True for k, v in preset["enabled_overrides"].items()
                                 if k.startswith("style_")), 1, uid)
            prompt = preset["custom_prompts"][0]
            self.assertEqual(prompt["identifier"], "nf_genre_" + slug + "_instructions")
            self.assertEqual(prompt["role"], "system")
            self.assertTrue(prompt["enabled"])
            self.assertTrue(prompt["content"].strip())
            for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
                labels = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))["presets"]["catalog"]
                self.assertTrue(labels["genre_" + slug].strip(), (code, slug))
        ids = [p["uid"] for p in self.catalog["presets"]]
        self.assertEqual(len(ids), len(set(ids)))

if __name__ == "__main__":
    unittest.main()
