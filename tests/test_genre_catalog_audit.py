"""Catalog invariants for genre prompt wrappers and locale parity."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

class GenreCatalogAudit(unittest.TestCase):
    def test_genre_prompt_wrappers_and_core_references(self):
        catalog = load(ROOT / "novelforge_runtime" / "presets_catalog.json")
        core = load(ROOT / "NovelForge_v2.2.4.json")
        known = {p["identifier"] for p in core["prompts"]}
        seen = set()
        for preset in catalog["presets"]:
            if preset.get("category") != "genre":
                continue
            uid = preset["uid"]
            self.assertNotIn(uid, seen)
            seen.add(uid)
            overrides = preset.get("enabled_overrides", {})
            self.assertFalse(set(overrides) - known, uid)
            self.assertLessEqual(sum(k.startswith("style_") and v is True for k,v in overrides.items()), 1, uid)
            for prompt in preset.get("custom_prompts", []):
                tag = prompt["identifier"]
                self.assertRegex(tag, r"^[A-Za-z][A-Za-z0-9_]*$")
                self.assertEqual(prompt["role"], "system")
                self.assertTrue(prompt["content"].strip())
                self.assertTrue(re.search(r"<" + re.escape(tag) + r">.*?</" + re.escape(tag) + r">", prompt["content"], re.DOTALL), uid)

    def test_existing_locale_catalog_labels_are_nonempty(self):
        catalog = load(ROOT / "novelforge_runtime" / "presets_catalog.json")
        keys = {p["i18n_key"].split(".")[-1] for p in catalog["presets"] if p.get("i18n_key", "").startswith("presets.catalog.")}
        for code in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
            labels = load(ROOT / "novelforge_runtime" / "web" / "locales" / (code + ".json"))["presets"]["catalog"]
            for key in keys & labels.keys():
                self.assertTrue(isinstance(labels[key], str) and labels[key].strip(), (code, key))

if __name__ == "__main__":
    unittest.main()
