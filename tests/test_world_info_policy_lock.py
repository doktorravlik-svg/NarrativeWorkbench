import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from novelforge_adapter.world_info_policy_lock import world_info_policy_writer_lock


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
                    self.assertEqual(lock.read_text(encoding="ascii"), f"pid={os.getpid()}\\n")
            self.assertGreater(len(calls), 1)
            self.assertFalse(Path(registry + ".lock").exists())

    def test_unknown_existing_lock_is_never_reclaimed(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = str(Path(directory) / "registry.json")
            lock = Path(registry + ".lock")
            lock.write_text("unknown owner", encoding="ascii")
            with self.assertRaises(FileExistsError):
                with world_info_policy_writer_lock(registry):
                    self.fail("writer entered despite an existing lock")
            self.assertEqual(lock.read_text(encoding="ascii"), "unknown owner")


if __name__ == "__main__":
    unittest.main()
