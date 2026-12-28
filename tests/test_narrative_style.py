import unittest

from novelforge_runtime.narrative_style import compose_narrative_guidance


class NarrativeStyleTests(unittest.TestCase):
    def test_empty_and_disabled_settings_are_noops(self):
        self.assertEqual(compose_narrative_guidance(), "")
        self.assertEqual(compose_narrative_guidance(enabled=False, style_id="style_cinematic"), "")

    def test_composes_style_genre_tone_and_dimensions_deterministically(self):
        kwargs = dict(style_id="style_lyrical_sensory", genre_id="gothic_horror",
                      tone_id="ominous", intensity=80,
                      dimensions={"sensory_detail": 90, "pacing": 35})
        first = compose_narrative_guidance(**kwargs)
        self.assertEqual(first, compose_narrative_guidance(**kwargs))
        self.assertIn("lyrical sensory", first)
        self.assertIn("gothic horror", first)
        self.assertIn("Tone: ominous", first)
        self.assertIn("sensory detail: 90/100", first)
        self.assertIn("pacing intensity: 35/100", first)

    def test_canon_acl_and_output_contract_are_explicitly_higher_priority(self):
        text = compose_narrative_guidance(style_id="style_wry_sardonic")
        self.assertIn("Canon", text)
        self.assertIn("POV permissions", text)
        self.assertIn("required output format", text)

    def test_rejects_unknown_style_genre_tone_and_dimensions(self):
        for kwargs in ({"style_id": "style_invented"},
                       {"genre_id": "made_up_genre"},
                       {"tone_id": "sarcastic_extra"},
                       {"dimensions": {"unknown": 20}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                compose_narrative_guidance(**kwargs)

    def test_rejects_invalid_ranges_and_types(self):
        for kwargs in ({"intensity": True}, {"intensity": 101},
                       {"dimensions": {"pacing": -1}},
                       {"dimensions": {"pacing": 20.5}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                compose_narrative_guidance(**kwargs)

    def test_custom_instruction_is_bounded(self):
        with self.assertRaises(ValueError):
            compose_narrative_guidance(custom_instruction="x" * 1201)
        with self.assertRaises(ValueError):
            compose_narrative_guidance(custom_instruction="bad\x01text")
        self.assertIn("custom note", compose_narrative_guidance(
            custom_instruction="custom note"))


if __name__ == "__main__":
    unittest.main()
