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
    def test_restore_rejects_snapshot_sidecars_and_distinct_hardlinked_target(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            snapshot = Path(directory) / "snapshot.db"
            alias = Path(directory) / "alias.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, snapshot)
            original = db.read_bytes()
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = Path(str(snapshot) + suffix)
                sidecar.write_bytes(b"sentinel")
                try:
                    with self.assertRaisesRegex(BackupError, "snapshot sidecars"):
                        restore_backup(db, snapshot)
                    self.assertEqual(db.read_bytes(), original)
                finally:
                    sidecar.unlink()
            try:
                os.link(str(db), str(alias))
            except OSError as exc:
                self.skipTest("hard links unavailable: %s" % exc)
            with self.assertRaisesRegex(BackupError, "hardlinked"):
                restore_backup(db, snapshot)
            self.assertTrue(os.path.samefile(db, alias))
            self.assertEqual(db.read_bytes(), original)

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
                             ["novelforge.db", "novelforge.db.maintenance.lock", "snapshot.db", "snapshot.db.maintenance.lock"])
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
                             ["novelforge.db", "novelforge.db.maintenance.lock", "snapshot.db", "snapshot.db.maintenance.lock"])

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

    def test_hardlink_alias_is_rejected_for_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            alias = Path(directory) / "alias.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            original = db.read_bytes()
            try:
                os.link(str(db), str(alias))
            except OSError as exc:
                self.skipTest("hard links unavailable: %s" % exc)
            for operation in (create_backup, restore_backup):
                with self.subTest(operation=operation.__name__):
                    with self.assertRaisesRegex(BackupError, "must differ"):
                        operation(db, alias)
                    self.assertEqual(db.read_bytes(), original)
                    self.assertTrue(os.path.samefile(db, alias))
                    self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                                     ["alias.db", "novelforge.db", "novelforge.db.maintenance.lock"])

    def test_backup_destination_sidecars_are_never_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            original = backup.read_bytes()
            for suffix in ("-wal", "-shm", "-journal"):
                with self.subTest(suffix=suffix):
                    sidecar = Path(str(backup) + suffix)
                    sidecar.write_bytes(b"destination-sidecar")
                    with self.assertRaisesRegex(BackupError, "destination sidecars"):
                        create_backup(db, backup)
                    self.assertEqual(backup.read_bytes(), original)
                    self.assertEqual(sidecar.read_bytes(), b"destination-sidecar")
                    sidecar.unlink()

    def test_backup_rechecks_sidecars_before_publication(self):
        from novelforge_runtime import backup as backup_module
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            original = backup.read_bytes()
            sidecar = Path(str(backup) + "-wal")
            validate = backup_module._validate

            def validate_then_create_sidecar(path):
                result = validate(path)
                sidecar.write_bytes(b"late-sidecar")
                return result

            try:
                with patch.object(backup_module, "_validate", side_effect=validate_then_create_sidecar):
                    with self.assertRaisesRegex(BackupError, "destination sidecars"):
                        create_backup(db, backup)
                self.assertEqual(backup.read_bytes(), original)
                self.assertEqual(sidecar.read_bytes(), b"late-sidecar")
                # A live WAL-mode source may legitimately retain SQLite-owned
                # sidecars after read-only backup. Never remove or constrain them.
                entries = {p.name for p in Path(directory).iterdir()}
                expected = {"novelforge.db", "novelforge.db.maintenance.lock",
                            "snapshot.db", "snapshot.db-wal", "snapshot.db.maintenance.lock"}
                self.assertTrue(expected <= entries)
                self.assertLessEqual(entries - expected, {"novelforge.db-wal", "novelforge.db-shm"})
            finally:
                sidecar.unlink(missing_ok=True)

    def test_restore_rechecks_sidecars_after_preservation(self):
        from novelforge_runtime import backup as backup_module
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
            sidecar = Path(str(db) + "-journal")
            link = backup_module.os.link

            def link_then_create_sidecar(source, destination):
                link(source, destination)
                sidecar.write_bytes(b"late-after-preservation")

            try:
                with patch.object(backup_module.os, "link", side_effect=link_then_create_sidecar):
                    with self.assertRaisesRegex(BackupError, "sidecars prevent safe restore"):
                        restore_backup(db, backup, keep_current=True)
                self.assertEqual(db.read_bytes(), original)
                self.assertEqual(sidecar.read_bytes(), b"late-after-preservation")
                self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                                 ["novelforge.db", "novelforge.db-journal", "novelforge.db.maintenance.lock", "snapshot.db", "snapshot.db.maintenance.lock"])
            finally:
                sidecar.unlink(missing_ok=True)

    def test_restore_rechecks_sidecars_after_copy_before_preservation(self):
        from novelforge_runtime import backup as backup_module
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
            sidecar = Path(str(db) + "-journal")
            copy_database = backup_module._copy_database

            def copy_then_create_sidecar(source, destination, **kwargs):
                copy_database(source, destination, **kwargs)
                sidecar.write_bytes(b"late-restore-sidecar")

            try:
                with patch.object(backup_module, "_copy_database", side_effect=copy_then_create_sidecar):
                    with self.assertRaisesRegex(BackupError, "sidecars prevent safe restore"):
                        restore_backup(db, backup, keep_current=True)
                self.assertEqual(db.read_bytes(), original)
                self.assertEqual(sidecar.read_bytes(), b"late-restore-sidecar")
                self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                                 ["novelforge.db", "novelforge.db-journal", "novelforge.db.maintenance.lock", "snapshot.db", "snapshot.db.maintenance.lock"])
            finally:
                sidecar.unlink(missing_ok=True)

    def test_restore_refuses_each_sqlite_sidecar_without_mutating_anything(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "novelforge.db"
            backup = Path(directory) / "snapshot.db"
            adapter = Adapter(str(db), REGISTRY)
            adapter.ensure_branch("main", "story-a", "local")
            adapter.close()
            create_backup(db, backup)
            original = db.read_bytes()
            for suffix in ("-wal", "-shm", "-journal"):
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
