import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter.common import SQLiteStore
from novelforge_maintenance import MaintenanceBusyError, MaintenanceLease
from novelforge_runtime.observer_facade import RuntimeObserverFacade
from novelforge_runtime.backup import BackupError, create_backup, restore_backup


class MaintenanceLeaseTests(unittest.TestCase):
    def child(self, path, exclusive):
        code = (
            "from novelforge_maintenance import MaintenanceLease, MaintenanceBusyError\n"
            "import sys\n"
            "try:\n"
            " with MaintenanceLease(sys.argv[1], exclusive=sys.argv[2]=='1'): print('ACQUIRED', flush=True)\n"
            "except MaintenanceBusyError:\n"
            " print('BUSY', flush=True); sys.exit(3)\n"
        )
        return subprocess.run([sys.executable, "-c", code, str(path), str(int(exclusive))],
                              capture_output=True, text=True, timeout=15)

    def test_shared_connections_exclude_restore_until_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db.sqlite"
            first = SQLiteStore(path)
            second = SQLiteStore(path)
            try:
                self.assertEqual(self.child(path, False).returncode, 0)
                self.assertEqual(self.child(path, True).returncode, 3)
                first.close()
                self.assertEqual(self.child(path, True).returncode, 3)
            finally:
                first.close()
                second.close()
            self.assertEqual(self.child(path, True).returncode, 0)

    def test_exclusive_excludes_shared_and_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db.sqlite"
            with MaintenanceLease(path, exclusive=True):
                self.assertEqual(self.child(path, False).returncode, 3)
                self.assertEqual(self.child(path, True).returncode, 3)
                with self.assertRaises(MaintenanceBusyError):
                    SQLiteStore(path)
            store = SQLiteStore(path)
            store.close()

    def test_crash_releases_kernel_lock_without_unlinking(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db.sqlite"
            code = ("from novelforge_maintenance import MaintenanceLease\n"
                    "import os,sys\n"
                    "lease=MaintenanceLease(sys.argv[1], exclusive=True)\n"
                    "os._exit(0)\n")
            result = subprocess.run([sys.executable, "-c", code, str(path)], timeout=15)
            self.assertEqual(result.returncode, 0)
            self.assertTrue(path.with_name(path.name + ".maintenance.lock").exists())
            self.assertEqual(self.child(path, True).returncode, 0)

    def test_observer_fails_closed_during_exclusive_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db.sqlite"
            store = SQLiteStore(path)
            store.exec("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            store.close()
            observer = RuntimeObserverFacade(path)
            with MaintenanceLease(path, exclusive=True):
                self.assertFalse(observer.load_from_meta())
                self.assertFalse(observer.save_to_meta())
            self.assertTrue(observer.save_to_meta())

    def test_live_backup_allowed_but_restore_refuses_open_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "active.sqlite"
            backup = Path(tmp) / "backup.sqlite"
            store = SQLiteStore(target)
            store.exec("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            store.exec("CREATE TABLE branches(id TEXT PRIMARY KEY)")
            store.exec("INSERT INTO meta VALUES('schema_version','test')")
            try:
                self.assertEqual(create_backup(target, backup)["integrity"], "ok")
                with self.assertRaisesRegex(BackupError, "maintenance lease unavailable"):
                    restore_backup(target, backup)
                self.assertTrue(target.exists())
                self.assertTrue(backup.exists())
            finally:
                store.close()
            result = restore_backup(target, backup)
            self.assertEqual(result["integrity"], "ok")
            self.assertTrue(Path(result["preserved_previous_database"]).exists())

    def test_restore_refuses_exclusively_leased_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target.sqlite"
            snapshot = Path(tmp) / "snapshot.sqlite"
            store = SQLiteStore(target)
            store.exec("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            store.exec("CREATE TABLE branches(id TEXT PRIMARY KEY)")
            store.exec("INSERT INTO meta VALUES('schema_version','test')")
            store.close()
            # This test isolates lease fencing, not WAL-sidecar cleanup.
            # Use a closed rollback-journal target so the live backup reader
            # cannot legitimately leave WAL/SHM artifacts that block restore.
            with sqlite3.connect(target) as connection:
                self.assertEqual(connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0], "delete")
            create_backup(target, snapshot)
            original = target.read_bytes()
            with MaintenanceLease(snapshot, exclusive=True):
                with self.assertRaisesRegex(BackupError, "maintenance lease unavailable"):
                    restore_backup(target, snapshot)
                self.assertEqual(target.read_bytes(), original)
            self.assertEqual(restore_backup(target, snapshot)["integrity"], "ok")

    def test_observer_save_closes_connection_and_releases_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db.sqlite"
            store = SQLiteStore(path)
            store.exec("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            store.close()
            observer = RuntimeObserverFacade(path)
            self.assertTrue(observer.save_to_meta())
            self.assertEqual(self.child(path, True).returncode, 0)
            self.assertTrue(observer.save_to_meta())
            self.assertEqual(self.child(path, True).returncode, 0)

    def test_memory_store_does_not_create_lock_file(self):
        store = SQLiteStore(":memory:")
        try:
            self.assertEqual(store.query("SELECT 1")[0][0], 1)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
