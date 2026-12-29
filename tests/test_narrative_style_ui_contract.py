from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class NarrativeStyleUiContractTests(unittest.TestCase):
    def test_author_controls_cover_style_genre_tone_and_all_dimensions(self):
        html = (ROOT / "novelforge_runtime/web/index.html").read_text(encoding="utf-8")
        for control in ("narrativeStyle", "narrativeGenre", "narrativeTone",
                        "narrativeIntensity", "narrativeCustom", "resetNarrativeStyle"):
            self.assertIn(f'id="{control}"', html)
        dimensions = {
            "pov_distance", "description_density", "dialogue_density", "sentence_rhythm",
            "pacing", "sensory_detail", "internal_thought", "metaphor_density",
            "formality", "emotional_restraint", "show_tell_balance",
        }
        for dimension in dimensions:
            self.assertIn(f'data-style-dimension="{dimension}"', html)

    def test_controls_persist_locally_and_are_sent_to_single_and_variant_generation(self):
        js = (ROOT / "novelforge_runtime/web/app.js").read_text(encoding="utf-8")
        self.assertIn('localStorage.setItem(NARRATIVE_STYLE_STORAGE_KEY', js)
        self.assertIn("narrative_settings:getNarrativeStyleSettings()", js)
        self.assertIn("narrative_settings: getNarrativeStyleSettings()", js)
        self.assertIn("bindNarrativeStyleControls();", js)

    def test_backend_generation_api_validates_and_forwards_settings(self):
        web = (ROOT / "novelforge_runtime/web.py").read_text(encoding="utf-8")
        self.assertIn("compose_narrative_guidance(**narrative_settings)", web)
        self.assertIn("narrative_settings=narrative_settings", web)
        runtime = (ROOT / "novelforge_runtime/runtime.py").read_text(encoding="utf-8")
        self.assertIn("compose_narrative_guidance(**narrative_settings)", runtime)
        self.assertIn('"narrative_settings":narrative_settings', runtime)


if __name__ == "__main__":
    unittest.main()
