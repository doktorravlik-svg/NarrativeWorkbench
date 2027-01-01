import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter.sqlite_snapshot import create_verified_snapshot


class SQLiteSnapshotTests(unittest.TestCase):
    def test_snapshot_closes_all_connections_after_validation_failure(self):
        from unittest.mock import patch
        real_connect = sqlite3.connect
        opened = []
        def tracked(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            opened.append(connection)
            return connection
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.db"
            destination = Path(directory) / "snapshot.db"
            connection = real_connect(source)
            connection.execute("CREATE TABLE sample(id INTEGER)")
            connection.close()
            def reject(_):
                raise ValueError("injected validation failure")
            with patch("novelforge_adapter.sqlite_snapshot.sqlite3.connect", side_effect=tracked):
                with self.assertRaisesRegex(ValueError, "injected"):
                    create_verified_snapshot(source, destination, validate=reject)
            self.assertEqual(len(opened), 3)
            for connection in opened:
                with self.assertRaises(sqlite3.ProgrammingError):
                    connection.execute("SELECT 1")
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(directory).glob(".nw-backup-*")), [])

    def test_wal_committed_rows_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, snapshot = root / "live.db", root / "snapshot.db"
            with sqlite3.connect(source) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE sample(value TEXT)")
                db.execute("INSERT INTO sample VALUES ('committed')")
                db.commit()
                create_verified_snapshot(source, snapshot, pages=1)
                db.execute("INSERT INTO sample VALUES ('later')")
                db.commit()
            with sqlite3.connect(snapshot) as restored:
                self.assertEqual(restored.execute("SELECT value FROM sample").fetchall(), [("committed",)])
                self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_snapshot_excludes_uncommitted_wal_transaction(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, dest = root / "live.db", root / "backup.db"
            writer = sqlite3.connect(source)
            try:
                self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower(), "wal")
                writer.execute("CREATE TABLE sample(value TEXT)")
                writer.execute("INSERT INTO sample VALUES ('stable')")
                writer.commit()
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("INSERT INTO sample VALUES ('uncommitted')")
                create_verified_snapshot(source, dest, pages=1)
                self.assertTrue(writer.in_transaction)
                with sqlite3.connect(dest) as restored:
                    self.assertEqual(restored.execute("SELECT value FROM sample").fetchall(), [("stable",)])
                    self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                writer.rollback()
                self.assertEqual(writer.execute("SELECT value FROM sample").fetchall(), [("stable",)])
            finally:
                writer.close()

    def test_process_kill_recovers_wal_before_verified_snapshot(self):
        """Abrupt process termination must not publish its open transaction."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, dest = root / "live.db", root / "recovered.db"
            with sqlite3.connect(source) as setup:
                self.assertEqual(setup.execute(
                    "PRAGMA journal_mode=WAL").fetchone()[0].lower(), "wal")
                setup.execute("CREATE TABLE sample(value TEXT PRIMARY KEY)")
                setup.execute("INSERT INTO sample VALUES ('committed')")
                setup.commit()
            child_code = (
                "import sqlite3,sys; "
                "db=sqlite3.connect(sys.argv[1]); "
                "db.execute('BEGIN IMMEDIATE'); "
                "db.execute(\"INSERT INTO sample VALUES ('uncommitted')\"); "
                "print('transaction-ready',flush=True); "
                "sys.stdin.readline()"
            )
            child = subprocess.Popen(
                [sys.executable, "-u", "-c", child_code, str(source)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True)
            try:
                # Bound the handshake even if SQLite startup fails.
                import queue
                import threading
                signals = queue.Queue()
                threading.Thread(
                    target=lambda: signals.put(child.stdout.readline()),
                    daemon=True).start()
                try:
                    ready = signals.get(timeout=15)
                except queue.Empty:
                    self.fail("child did not reach its open transaction")
                self.assertEqual(ready.strip(), "transaction-ready")
                child.kill()
                child.wait(timeout=15)
                self.assertNotEqual(child.returncode, 0)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=15)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()
            with sqlite3.connect(source) as recovered:
                self.assertEqual(recovered.execute(
                    "PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(recovered.execute(
                    "SELECT value FROM sample").fetchall(), [("committed",)])
                recovered.execute("INSERT INTO sample VALUES ('after-recovery')")
                recovered.commit()
            create_verified_snapshot(source, dest, pages=1)
            with sqlite3.connect(dest) as restored:
                self.assertEqual(restored.execute(
                    "PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(restored.execute(
                    "SELECT value FROM sample ORDER BY value").fetchall(),
                    [("after-recovery",), ("committed",)])

    def test_validation_failure_never_publishes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, dest = root / "source.db", root / "backup.db"
            with sqlite3.connect(source) as db:
                db.execute("CREATE TABLE sample(value TEXT)")
            def reject(_db):
                raise ValueError("invalid snapshot")
            with self.assertRaisesRegex(ValueError, "invalid snapshot"):
                create_verified_snapshot(source, dest, validate=reject)
            self.assertFalse(dest.exists())
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["source.db"])

    def test_existing_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, dest = root / "source.db", root / "backup.db"
            with sqlite3.connect(source) as db:
                db.execute("CREATE TABLE sample(value TEXT)")
            dest.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                create_verified_snapshot(source, dest)
            self.assertEqual(dest.read_bytes(), b"existing")
            create_verified_snapshot(source, dest, overwrite=True)
            with sqlite3.connect(dest) as db:
                self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))

    def test_rejects_source_as_destination(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "source.db"
            with sqlite3.connect(source) as db:
                db.execute("CREATE TABLE sample(value TEXT)")
            with self.assertRaises(ValueError):
                create_verified_snapshot(source, source)


if __name__ == "__main__":
    unittest.main()
