import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter.common import SQLiteStore
from novelforge_maintenance import MaintenanceBusyError, MaintenanceLease
from novelforge_runtime.observer_facade import RuntimeObserverFacade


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

    def test_memory_store_does_not_create_lock_file(self):
        store = SQLiteStore(":memory:")
        try:
            self.assertEqual(store.query("SELECT 1")[0][0], 1)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
