import sqlite3
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter.sqlite_snapshot import create_verified_snapshot


class SQLiteSnapshotTests(unittest.TestCase):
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
