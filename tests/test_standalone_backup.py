"""Standalone SQLite backup/restore tests with validation and rollback preservation."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from novelforge_adapter import Adapter
from novelforge_runtime.backup import BackupError, create_backup, restore_backup


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


class BackupTests(unittest.TestCase):
    def test_backup_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "backups" / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            result = create_backup(db, backup)
            self.assertEqual(result["integrity"], "ok")
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("later", "story-b", "local")
            adapter.close()
            restored = restore_backup(db, backup)
            self.assertEqual(restored["integrity"], "ok")
            self.assertTrue(restored["preserved_previous_database"])
            adapter = Adapter(str(db), REGISTRY)
            try:
                self.assertEqual([x["branch_uid"] for x in adapter.list_branches()], ["main"])
            finally:
                adapter.close()

    def test_online_backup_works_while_adapter_connection_remains_open(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "backups" / "live-snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            snapshot_adapter = None
            try:
                adapter.ensure_branch("main", "story-a", "local")
                result = create_backup(db, backup)
                self.assertEqual(result["integrity"], "ok")
                snapshot_adapter = Adapter(str(backup), REGISTRY)
                self.assertEqual(
                    [x["branch_uid"] for x in snapshot_adapter.list_branches()],
                    ["main"],
                )
                adapter.ensure_branch("later", "story-b", "local")
                self.assertEqual(
                    [x["branch_uid"] for x in snapshot_adapter.list_branches()],
                    ["main"],
                )
            finally:
                if snapshot_adapter is not None:
                    snapshot_adapter.close()
                adapter.close()

    def test_invalid_backup_does_not_replace_database(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            invalid = Path(directory) / "invalid.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            invalid.write_text("not a sqlite database", encoding="utf-8")
            with self.assertRaises(BackupError):
                restore_backup(db, invalid)
            adapter = Adapter(str(db), REGISTRY)
            try:
                self.assertEqual([x["branch_uid"] for x in adapter.list_branches()], ["main"])
            finally:
                adapter.close()

    def test_failed_atomic_replace_preserves_original_without_keep_current(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("later", "story-b", "local")
            adapter.close()
            original = db.read_bytes()
            with patch("novelforge_runtime.backup.os.replace",
                       side_effect=PermissionError("injected replace failure")):
                with self.assertRaisesRegex(PermissionError, "injected"):
                    restore_backup(db, backup, keep_current=False)
            self.assertEqual(db.read_bytes(), original)
            self.assertFalse(Path(str(db) + ".pre-restore").exists())
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                             ["novelforge.db", "snapshot.db"])
            adapter = Adapter(str(db), REGISTRY)
            try:
                self.assertEqual(set(x["branch_uid"] for x in adapter.list_branches()),
                                 {"main", "later"})
            finally:
                adapter.close()

    def test_keep_current_failed_replace_never_removes_active_path(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("later", "story-b", "local")
            adapter.close()
            original = db.read_bytes()

            def fail_replace(src, dst):
                self.assertTrue(db.is_file())
                self.assertEqual(db.read_bytes(), original)
                self.assertEqual(Path(str(db) + ".pre-restore").read_bytes(), original)
                raise PermissionError("injected replace failure")

            with patch("novelforge_runtime.backup.os.replace", side_effect=fail_replace):
                with self.assertRaisesRegex(PermissionError, "injected"):
                    restore_backup(db, backup, keep_current=True)
            self.assertEqual(db.read_bytes(), original)
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                             ["novelforge.db", "snapshot.db"])

    def test_keep_current_success_preserves_original_bytes_and_name_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("later", "story-b", "local")
            adapter.close()
            original = db.read_bytes()
            first = Path(str(db) + ".pre-restore")
            first.write_bytes(b"existing preserved copy")
            result = restore_backup(db, backup, keep_current=True)
            self.assertEqual(first.read_bytes(), b"existing preserved copy")
            self.assertEqual(Path(result["preserved_previous_database"]).read_bytes(), original)
            adapter = Adapter(str(db), REGISTRY)
            try:
                self.assertEqual([x["branch_uid"] for x in adapter.list_branches()], ["main"])
            finally:
                adapter.close()

    def test_restore_refuses_each_sqlite_sidecar_without_mutating_anything(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            original = db.read_bytes()
            for suffix in ("-wal", "-shm"):
                with self.subTest(sidecar=suffix):
                    sidecar = Path(str(db) + suffix)
                    marker_bytes = b"do-not-delete-or-rewrite"
                    sidecar.write_bytes(marker_bytes)
                    with self.assertRaisesRegex(BackupError, "sidecars prevent safe restore"):
                        restore_backup(db, backup)
                    self.assertEqual(db.read_bytes(), original)
                    self.assertEqual(sidecar.read_bytes(), marker_bytes)
                    self.assertFalse(Path(str(db) + ".pre-restore").exists())
                    sidecar.unlink()


if __name__ == "__main__":
    unittest.main()
