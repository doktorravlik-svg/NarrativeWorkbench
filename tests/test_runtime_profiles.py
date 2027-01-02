import tempfile
import unittest
from pathlib import Path

from novelforge_runtime.runtime import NovelForgeRuntime
from novelforge_runtime.profiles import (
    BUILTIN_PROFILES, ProfileError, delete_profile, get_profile, load_profiles, save_profile,
)


class RuntimeProfileTests(unittest.TestCase):
    def test_builtin_profiles_are_available(self):
        with tempfile.TemporaryDirectory() as directory:
            profiles = load_profiles(Path(directory) / "profiles.json")
            self.assertTrue(set(BUILTIN_PROFILES).issubset(profiles))
            self.assertEqual(get_profile(Path(directory) / "profiles.json", "stable")["temperature"], 0.75)

    def test_custom_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            profile = {"temperature": 0.82, "top_p": 0.91, "max_tokens": 4096}
            save_profile(path, "my-novel", profile)
            loaded = get_profile(path, "my-novel")
            self.assertEqual(loaded["temperature"], 0.82)
            self.assertEqual(loaded["top_p"], 0.91)
            self.assertEqual(loaded["max_tokens"], 4096)
            self.assertIn("min_p", loaded)
            delete_profile(path, "my-novel")
            self.assertNotIn("my-novel", load_profiles(path))

    def test_invalid_and_builtin_mutations_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            with self.assertRaises(ProfileError):
                save_profile(path, "too-hot", {"temperature": 9})
            with self.assertRaises(ProfileError):
                save_profile(path, "stable", {"temperature": 0.5})
            with self.assertRaises(ProfileError):
                delete_profile(path, "stable")

    def test_runtime_profile_preparation_handles_reasoning_dialects(self):
        profile = {
            "temperature": 0.7, "top_p": 0.9, "max_tokens": 2048,
            "reasoning_effort": "high", "reasoning_trigger": "api_effort",
            "dry_multiplier": 0.8,
        }
        runtime = NovelForgeRuntime(None, object(), {}, "reasoning-model",
                                    profile=profile, is_reasoning=True)
        prepared, messages = runtime.prepare_profile(
            messages=[{"role": "user", "content": "Hello"}])
        self.assertNotIn("temperature", prepared)
        self.assertNotIn("top_p", prepared)
        self.assertNotIn("dry_multiplier", prepared)
        self.assertEqual(prepared["max_tokens"], 2048)
        self.assertEqual(messages[0]["content"], "Hello")

        local = NovelForgeRuntime(None, object(), {}, "local-model",
            profile={**profile, "reasoning_trigger": "template_kwargs"},
            is_reasoning=False)
        prepared, _ = local.prepare_profile(messages=[{"role": "user", "content": "Hello"}])
        self.assertEqual(prepared["temperature"], 0.7)
        self.assertEqual(prepared["chat_template_kwargs"], {"enable_thinking": True})

    def test_runtime_profile_preparation_applies_message_dialects_without_mutation(self):
        source = [{"role": "user", "content": "Hello"}]
        runtime = NovelForgeRuntime(None, object(), {}, "local-model",
            profile={"reasoning_effort": "high", "reasoning_trigger": "slash_think"})
        prepared, messages = runtime.prepare_profile(messages=source)
        self.assertNotIn("reasoning_effort", prepared)
        self.assertEqual(messages[-1]["content"], "Hello /think")
        self.assertEqual(source[-1]["content"], "Hello")

        tag_runtime = NovelForgeRuntime(None, object(), {}, "local-model",
            profile={"reasoning_effort": "none", "reasoning_trigger": "tag_think"})
        _, tag_messages = tag_runtime.prepare_profile(messages=source)
        self.assertEqual(tag_messages[-1]["content"], "<think>\\n</think>\\n")

    def test_new_sampler_and_reasoning_fields_are_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            profile = {
                "reasoning_effort": "minimal", "ignore_eos": True,
                "xtc_threshold": 0.5, "xtc_probability": 0.3,
                "dynatemp_range": 1.0, "dynatemp_exponent": 2.0,
            }
            save_profile(path, "kobold", profile)
            loaded = get_profile(path, "kobold")
            self.assertEqual(loaded["reasoning_effort"], "minimal")
            self.assertTrue(loaded["ignore_eos"])
            self.assertEqual(loaded["xtc_threshold"], 0.5)
            with self.assertRaises(ProfileError):
                save_profile(path, "bad-effort", {"reasoning_effort": "turbo"})
            with self.assertRaises(ProfileError):
                save_profile(path, "bad-eos", {"ignore_eos": "yes"})


if __name__ == "__main__":
    unittest.main()
