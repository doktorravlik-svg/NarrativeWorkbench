import copy
import json
import tempfile
import unittest
from pathlib import Path

from novelforge_runtime.presets import (
    PresetError,
    PresetNotFoundError,
    PresetReadOnlyError,
    PresetStore,
)


def _sample_base_preset() -> dict:
    return {
        "name": "NovelForge v2.2.4",
        "version": "2.2.4",
        "settings_reference": {
            "temperature": 0.9,
            "top_p": 0.92,
            "top_k": 0,
            "min_p": 0.05,
            "repetition_penalty": 1.05,
            "dry_multiplier": 0.8,
            "dry_base": 1.75,
            "dry_allowed_length": 2,
            "max_context": 32768,
            "max_tokens": 2048,
        },
        "prompts": [
            {"identifier": "core_output_contract", "name": "Output Contract", "role": "system", "enabled": True, "content": "Emit [TRACKER_UPDATE] and [EVENT] in English."},
            {"identifier": "tracker_update_contract", "name": "Tracker Contract", "role": "system", "enabled": True, "content": "[TRACKER_UPDATE] schema."},
            {"identifier": "core_uncertainty", "name": "Core Uncertainty", "role": "system", "enabled": False, "content": "Track uncertainty."},
            {"identifier": "engine_knowledge", "name": "Engine Knowledge", "role": "system", "enabled": False, "content": "Track knowledge."},
            {"identifier": "tracker_secrets", "name": "Tracker Secrets", "role": "system", "enabled": False, "content": "Track secrets."},
            {"identifier": "mode_novel_pure", "name": "Pure Novel", "role": "system", "enabled": False, "content": "Pure novel mode."},
            {"identifier": "mode_universal_hybrid", "name": "Universal Hybrid", "role": "system", "enabled": True, "content": "Hybrid mode."},
            {"identifier": "style_restrained_literary", "name": "Literary", "role": "system", "enabled": True, "content": "Literary prose."},
            {"identifier": "style_atmospheric_magic_realism", "name": "Magic Realism", "role": "system", "enabled": False, "content": "Magic realism."},
            {"identifier": "tonal_literary", "name": "Tonal Literary", "role": "system", "enabled": True, "content": "Literary tone."},
            {"identifier": "tonal_technoir", "name": "Tonal Tech-Noir", "role": "system", "enabled": False, "content": "Tech-noir tone."},
            {"identifier": "engine_world_core", "name": "World Core", "role": "system", "enabled": False, "content": "World rules."},
            {"identifier": "engine_mystery_logic", "name": "Mystery Logic", "role": "system", "enabled": False, "content": "Mystery logic."},
            {"identifier": "engine_factions", "name": "Factions", "role": "system", "enabled": False, "content": "Factions."},
            {"identifier": "engine_character_perception", "name": "Perception", "role": "system", "enabled": False, "content": "Perception."},
            {"identifier": "tracker_clues", "name": "Clues", "role": "system", "enabled": False, "content": "Clues."},
            {"identifier": "tracker_factions", "name": "Tracker Factions", "role": "system", "enabled": False, "content": "Tracker factions."},
            {"identifier": "tracker_scene", "name": "Tracker Scene", "role": "system", "enabled": True, "content": "Scene state."},
            {"identifier": "post_history", "name": "Post History", "role": "system", "enabled": True, "content": "Follow active output_language; keep tags in English."},
        ],
        "prompt_order": [
            {"identifier": "core_output_contract", "enabled": True},
            {"identifier": "tracker_update_contract", "enabled": True},
            {"identifier": "core_uncertainty", "enabled": False},
            {"identifier": "engine_knowledge", "enabled": False},
            {"identifier": "tracker_secrets", "enabled": False},
            {"identifier": "mode_novel_pure", "enabled": False},
            {"identifier": "mode_universal_hybrid", "enabled": True},
            {"identifier": "style_restrained_literary", "enabled": True},
            {"identifier": "style_atmospheric_magic_realism", "enabled": False},
            {"identifier": "tonal_literary", "enabled": True},
            {"identifier": "tonal_technoir", "enabled": False},
            {"identifier": "engine_world_core", "enabled": False},
            {"identifier": "engine_mystery_logic", "enabled": False},
            {"identifier": "engine_factions", "enabled": False},
            {"identifier": "engine_character_perception", "enabled": False},
            {"identifier": "tracker_clues", "enabled": False},
            {"identifier": "tracker_factions", "enabled": False},
            {"identifier": "tracker_scene", "enabled": True},
            {"identifier": "post_history", "enabled": True},
        ],
        "novelforge_meta": {
            "pick_one": {
                "execution_mode": ["mode_novel_pure", "mode_universal_hybrid"],
                "style_module": ["style_restrained_literary", "style_atmospheric_magic_realism"],
                "tonal_range": ["tonal_literary", "tonal_technoir"],
            },
            "requires": {
                "tracker_secrets": ["engine_knowledge"],
                "engine_knowledge": ["core_uncertainty"],
            },
            "groups": {},
        },
    }


class PresetSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.base_path = root / "NovelForge_v2.2.4.json"
        self.base_raw = json.dumps(_sample_base_preset(), indent=2)
        self.base_path.write_text(self.base_raw, encoding="utf-8")

        real_catalog = Path(__file__).resolve().parents[1] / "novelforge_runtime" / "presets_catalog.json"
        self.catalog_path = real_catalog
        self.user_dir = root / "data" / "presets"
        self.store = PresetStore(self.base_path, self.catalog_path, self.user_dir)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_builtin_catalog_has_26_plus_presets_and_9_languages(self) -> None:
        catalog = self.store.load_catalog()
        self.assertGreaterEqual(len(catalog["presets"]), 26)
        self.assertEqual(len(catalog["output_language_modules"]), 9)
        listed = self.store.list_presets()
        self.assertTrue(all(item["builtin"] for item in listed))

    def test_base_preset_is_immutable_and_never_modified_on_disk(self) -> None:
        with self.assertRaises(PresetReadOnlyError):
            self.store.save_user_preset(
                name="Hack Base",
                preset_data=self.store.load_base(),
                uid="builtin_default",
            )
        with self.assertRaises(PresetReadOnlyError):
            self.store.delete_user_preset("builtin_novel_literary")

        self.assertEqual(self.base_path.read_text(encoding="utf-8"), self.base_raw)

    def test_delta_and_full_storage_formats_and_mandatory_warning(self) -> None:
        base = self.store.get_resolved_preset("builtin_default")
        modified = copy.deepcopy(base)
        modified["settings_reference"]["temperature"] = 0.62
        self.store.apply_toggles(
            modified,
            modified["prompt_order"],
            {"tracker_secrets": True, "lang_uk": True, "core_output_contract": False},
        )

        saved_delta = self.store.save_user_preset(name="My Delta Mix", preset_data=modified, storage_format="delta")
        self.assertTrue(any("core_output_contract" in w for w in saved_delta["warnings"]))

        delta_file = json.loads((self.user_dir / f"{saved_delta['uid']}.json").read_text(encoding="utf-8"))
        self.assertEqual(delta_file["novelforge_meta"]["storage_format"], "delta")
        self.assertNotIn("prompts", delta_file)
        self.assertTrue(delta_file["enabled_overrides"]["core_uncertainty"])
        self.assertTrue(delta_file["enabled_overrides"]["engine_knowledge"])
        self.assertTrue(delta_file["enabled_overrides"]["lang_uk"])
        self.assertFalse(delta_file["enabled_overrides"]["lang_en"])

        resolved_delta = self.store.get_resolved_preset(saved_delta["uid"])
        self.assertEqual(resolved_delta["settings_reference"]["temperature"], 0.62)

        saved_full = self.store.save_user_preset(name="My Full Preset", preset_data=modified, storage_format="full")
        full_file = json.loads((self.user_dir / f"{saved_full['uid']}.json").read_text(encoding="utf-8"))
        self.assertEqual(full_file["novelforge_meta"]["storage_format"], "full")
        self.assertIn("prompts", full_file)

        self.store.delete_user_preset(saved_full["uid"])
        with self.assertRaises(PresetNotFoundError):
            self.store.get_resolved_preset(saved_full["uid"])

    def test_genre_mixer_combines_layers_and_weirdness(self) -> None:
        mixed = self.store.compose_genre_mix(
            name="Urban Magic Noir",
            primary_style="style_atmospheric_magic_realism",
            secondary_flavors=["flavor_noir_investigation", "flavor_magic_rules"],
            weirdness="high",
            model_profile="local_12b_32b",
            output_lang_module="lang_ru",
        )
        preview = self.store.render_system_preview(mixed)
        self.assertIn("mix_weirdness_dial", preview["active_modules"])
        self.assertIn("mix_flavor_noir_investigation", preview["active_modules"])
        self.assertIn("mix_flavor_magic_rules", preview["active_modules"])
        self.assertIn("lang_ru", preview["active_modules"])
        self.assertNotIn("lang_en", preview["active_modules"])
        self.assertIn("[TRACKER_UPDATE]", preview["compiled_prompt"])

    def test_sillytavern_1_19_1_roundtrip_and_size_guard(self) -> None:
        with self.assertRaises(PresetError):
            self.store.import_sillytavern(b"x" * (2 * 1024 * 1024 + 10))

        mixed = self.store.compose_genre_mix(
            name="ST Export Test",
            primary_style="style_restrained_literary",
            secondary_flavors=["flavor_noir_investigation"],
            weirdness="medium",
            output_lang_module="lang_ja",
        )
        saved = self.store.save_user_preset(name="ST Export Test", preset_data=mixed, storage_format="full")
        st_json = self.store.export_sillytavern(saved["uid"])
        self.assertEqual(len(st_json["prompt_order"]), 2)
        self.assertEqual(st_json["prompt_order"][0]["character_id"], 100000)
        self.assertEqual(st_json["prompt_order"][1]["character_id"], 100001)
        order_ids = [x["identifier"] for x in st_json["prompt_order"][0]["order"]]
        self.assertIn("chatHistory", order_ids)
        self.assertIn("worldInfoBefore", order_ids)
        self.assertLess(order_ids.index("chatHistory"), order_ids.index("post_history"))
        post_entry = next(p for p in st_json["prompts"] if p["identifier"] == "post_history")
        self.assertEqual(post_entry["injection_position"], 1)
        self.assertEqual(post_entry["injection_depth"], 0)
        contract_entry = next(p for p in st_json["prompts"] if p["identifier"] == "core_output_contract")
        self.assertTrue(contract_entry["forbid_overrides"])
        imported = self.store.import_sillytavern(
        json.dumps(st_json).encode("utf-8"),
        name_override="Reimported ST",
        storage_format="delta",
        )
        reloaded = self.store.get_resolved_preset(imported["uid"])
        self.assertIn("chatHistory", reloaded["novelforge_meta"]["st_markers"])
        active_order = {x["identifier"]: x["enabled"] for x in reloaded["prompt_order"]}
        self.assertTrue(active_order["lang_ja"])
        self.assertFalse(active_order["lang_en"])

if __name__ == "__main__":
    unittest.main()
