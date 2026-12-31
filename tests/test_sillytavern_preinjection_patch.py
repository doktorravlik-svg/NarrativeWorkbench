import re
import unittest
from pathlib import Path


class SillyTavernPreInjectionPatchTests(unittest.TestCase):
    def test_patch_is_pinned_and_contains_fail_closed_hook_and_native_writer_fence(self):
        patch = (Path(__file__).resolve().parents[1] /
                 "patches/sillytavern-1.20.1/0001-world-info-preinjection.patch").read_text(encoding="utf-8")
        self.assertIn("SillyTavern/SillyTavern@591f1eb", patch)
        self.assertIn("WORLD_INFO_PRE_INJECTION", patch)
        self.assertIn("authorized: false", patch)
        self.assertIn("allActivatedEntries.clear()", patch)
        self.assertIn("withNovelForgeWorldInfoWriterFence", patch)
        self.assertIn("pathToWorldInfo", patch)
        self.assertIn("pathToNewFile", patch)
        self.assertIn("pathToFile", patch)
        self.assertIn("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH", patch)
        self.assertIn("randomUUID", patch)
        self.assertIn("created_at", patch)
        self.assertIn("novelforge_world_info", patch)
        self.assertIn("__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__", patch)
        self.assertIn("novelforgeWorldInfoGuardActive", patch)
        self.assertGreaterEqual(patch.count("novelforgeWorldInfoGuardActive"), 2)
        self.assertIn("worldInfoGenerationId", patch)
        self.assertIn("worldInfoAuthorization", patch)
        self.assertIn("novelforgeChatId", patch)
        self.assertIn("novelforgeCharacterAvatar", patch)
        root = Path(__file__).resolve().parents[1]
        extension = (root / "sillytavern-extension/index.js").read_text(encoding="utf-8")
        preinjection = (root / "sillytavern-extension/world-info-preinjection.mjs").read_text(encoding="utf-8")
        self.assertIn("createWorldInfoPreInjectionHandler", extension)
        self.assertIn("generationContext.chatId", preinjection)
        self.assertIn("latestIdentity?.branch_uid", preinjection)
        self.assertIn("Strict World Info ACL currently supports Chat Completion and Text Completion only.", patch)

    def test_120_2_patch_is_pinned_and_contains_fail_closed_hook_and_native_writer_fence(self):
        patch = (Path(__file__).resolve().parents[1] /
                 "patches/sillytavern-1.20.2/0001-world-info-preinjection.patch").read_text(encoding="utf-8")
        self.assertIn("SillyTavern/SillyTavern@ee4bd4fd", patch)
        self.assertIn("1.20.2", patch)
        self.assertIn("Identical to the 1.20.1 patch", patch)
        # All the same patch content markers must be present in the 1.20.2 copy.
        self.assertIn("WORLD_INFO_PRE_INJECTION", patch)
        self.assertIn("authorized: false", patch)
        self.assertIn("allActivatedEntries.clear()", patch)
        self.assertIn("withNovelForgeWorldInfoWriterFence", patch)
        self.assertIn("pathToWorldInfo", patch)
        self.assertIn("pathToNewFile", patch)
        self.assertIn("pathToFile", patch)
        self.assertIn("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH", patch)
        self.assertIn("randomUUID", patch)
        self.assertIn("created_at", patch)
        self.assertIn("novelforge_world_info", patch)
        self.assertIn("__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__", patch)
        self.assertIn("novelforgeWorldInfoGuardActive", patch)
        self.assertGreaterEqual(patch.count("novelforgeWorldInfoGuardActive"), 2)
        self.assertIn("worldInfoGenerationId", patch)
        self.assertIn("worldInfoAuthorization", patch)
        self.assertIn("novelforgeChatId", patch)
        self.assertIn("novelforgeCharacterAvatar", patch)
        self.assertIn("Strict World Info ACL currently supports Chat Completion and Text Completion only.", patch)

    def test_field_and_world_info_policy_registries_use_distinct_paths(self):
        root = Path(__file__).resolve().parents[1]
        plugin = (root / "sillytavern-server-plugin/index.mjs").read_text(encoding="utf-8")
        adapter = (root / "novelforge_adapter/writing_project_config.py").read_text(encoding="utf-8")
        self.assertIn("NOVELFORGE_REGISTRY_PATH: fieldRegistryPath", plugin)
        self.assertIn("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH: worldInfoPolicyRegistryPath", plugin)
        self.assertIn("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH", adapter)
        self.assertIn("world-info-policy-registry.json", plugin)
        self.assertIn("must be separate files", plugin)
        # Plugin preflight: the Adapter worker must resolve the exact same
        # canonical policy-registry path, and health rechecks it.
        self.assertIn("world_info_policy_registry_path !== worldInfoPolicyRegistryPath", plugin)
        self.assertIn("mismatch between SillyTavern plugin and Adapter worker", plugin)
        worker = (root / "sillytavern-server-plugin/worker.py").read_text(encoding="utf-8")
        self.assertIn("canonical_world_info_registry_path", worker)
        self.assertIn("world_info_policy_registry_path", worker)

    def test_unified_diff_hunk_counts_are_consistent(self):
        patch = (Path(__file__).resolve().parents[1] /
                 "patches/sillytavern-1.20.1/0001-world-info-preinjection.patch").read_text(encoding="utf-8")
        self._assert_unified_diff_hunks_consistent(patch)

    def test_120_2_unified_diff_hunk_counts_are_consistent(self):
        patch = (Path(__file__).resolve().parents[1] /
                 "patches/sillytavern-1.20.2/0001-world-info-preinjection.patch").read_text(encoding="utf-8")
        self._assert_unified_diff_hunks_consistent(patch)

    def _assert_unified_diff_hunks_consistent(self, patch):
        lines = patch.splitlines()
        i = 0
        while i < len(lines):
            match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[i])
            if not match:
                i += 1
                continue
            expected_old = int(match.group(2) or 1)
            expected_new = int(match.group(4) or 1)
            old_count = new_count = 0
            i += 1
            while i < len(lines) and (old_count < expected_old or new_count < expected_new):
                line = lines[i]
                if line.startswith("diff --git ") or line.startswith("@@ "):
                    break
                if line.startswith(" "):
                    old_count += 1
                    new_count += 1
                elif line.startswith("-"):
                    old_count += 1
                elif line.startswith("+"):
                    new_count += 1
                elif line.startswith("\\"):
                    pass
                else:
                    self.fail(f"unprefixed line inside unified diff hunk: {line!r}")
                i += 1
            self.assertEqual(old_count, expected_old, "old-side hunk line count")
            self.assertEqual(new_count, expected_new, "new-side hunk line count")


if __name__ == "__main__":
    unittest.main()
