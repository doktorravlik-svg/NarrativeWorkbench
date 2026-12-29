import os
import json
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from novelforge_adapter import Adapter
from novelforge_adapter.common import StorageError
from novelforge_adapter.world_info_policy_lock import (
    canonical_world_info_registry_path, world_info_policy_writer_lock)


def _make_directory_alias(alias: Path, target: Path):
    if os.name == "nt":
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(alias), str(target)],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise unittest.SkipTest("directory junction unavailable: " + result.stderr)
    else:
        os.symlink(str(target), str(alias), target_is_directory=True)


class WorldInfoPolicyWriterLockTests(unittest.TestCase):
    def test_exclusive_lock_denies_overlapping_writer_and_releases(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            with world_info_policy_writer_lock(registry):
                self.assertTrue(Path(registry + ".lock").is_file())
                with self.assertRaises(FileExistsError):
                    with world_info_policy_writer_lock(registry):
                        self.fail("overlapping writer entered")
            self.assertFalse(Path(registry + ".lock").exists())

    def test_owner_record_handles_partial_os_write(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            real_write = os.write
            calls = []

            def partial_write(fd, payload):
                calls.append(bytes(payload))
                if len(payload) > 1:
                    return real_write(fd, payload[:1])
                return real_write(fd, payload)

            with patch("novelforge_adapter.world_info_policy_lock.os.write", side_effect=partial_write):
                with world_info_policy_writer_lock(registry):
                    lock = Path(registry + ".lock")
                    owner = json.loads(lock.read_text(encoding="utf-8"))
                    self.assertEqual(owner["version"], 1)
                    self.assertEqual(owner["pid"], os.getpid())
                    self.assertEqual(owner["host"], socket.gethostname())
                    self.assertRegex(owner["nonce"], r"^[a-f0-9]{32}$")
                    self.assertTrue(owner["created_at"])
            self.assertGreater(len(calls), 1)
            self.assertFalse(Path(registry + ".lock").exists())

    def test_public_adapter_mapping_mutation_owns_shared_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            adapter = object.__new__(Adapter)

            def mutation(*args, **kwargs):
                self.assertTrue(Path(registry + ".lock").is_file())
                return {"changed": True}

            with patch.dict(os.environ, {"NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH": registry}):
                with patch.object(Adapter, "_set_world_info_pov_mapping_unfenced", side_effect=mutation):
                    result = adapter.set_world_info_pov_mapping(
                        "branch", "alice.png", "pov-alice",
                        expected_version=0, expected_revision=0,
                        reason="test", actor="test")
            self.assertEqual(result, {"changed": True})
            self.assertFalse(Path(registry + ".lock").exists())

    def test_public_adapter_mapping_mutation_fails_closed_without_registry_path(self):
        adapter = object.__new__(Adapter)
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(Adapter, "_set_world_info_pov_mapping_unfenced") as mutation:
                with self.assertRaisesRegex(StorageError, "POLICY_REGISTRY_PATH is required"):
                    adapter.set_world_info_pov_mapping(
                        "branch", "alice.png", "pov-alice",
                        expected_version=0, expected_revision=0,
                        reason="test", actor="test")
                mutation.assert_not_called()

    def test_replaced_lock_path_is_never_unlinked(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            lock = Path(registry + ".lock")
            with self.assertRaisesRegex(OSError, "identity changed"):
                with world_info_policy_writer_lock(registry):
                    lock.unlink()
                    lock.write_text("replacement owner", encoding="ascii")
            self.assertEqual(lock.read_text(encoding="ascii"), "replacement owner")

    def test_relative_registry_path_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "must be absolute"):
            with world_info_policy_writer_lock("relative/registry.json"):
                self.fail("relative registry path must not create a divergent lock")

    def test_unknown_existing_lock_is_never_reclaimed(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            lock = Path(registry + ".lock")
            lock.write_text("unknown owner", encoding="ascii")
            with self.assertRaises(FileExistsError):
                with world_info_policy_writer_lock(registry):
                    self.fail("writer entered despite an existing lock")
            self.assertEqual(lock.read_text(encoding="ascii"), "unknown owner")

    def test_canonical_path_resolves_alias_to_same_lock_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            (target / "nested").mkdir(parents=True)
            alias = root / "alias"
            _make_directory_alias(alias, target)
            alias_path = str(alias / "nested" / "registry.json")
            direct_path = str(target / "nested" / "registry.json")
            self.assertEqual(canonical_world_info_registry_path(alias_path),
                             canonical_world_info_registry_path(direct_path))
            with world_info_policy_writer_lock(alias_path):
                self.assertTrue((target / "nested" / "registry.json.lock").is_file())
            self.assertFalse((target / "nested" / "registry.json.lock").exists())

    def test_canonical_path_rejects_relative_and_dangling_alias(self):
        for value in ("", "relative/registry.json", None):
            with self.assertRaises(RuntimeError):
                canonical_world_info_registry_path(value)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alias = root / "alias"
            try:
                os.symlink(str(root / "missing"), str(alias), target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlink creation unavailable")
            with self.assertRaises(FileNotFoundError):
                canonical_world_info_registry_path(str(alias / "registry.json"))


if __name__ == "__main__":
    unittest.main()
