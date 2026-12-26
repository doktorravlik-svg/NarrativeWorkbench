import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from novelforge_runtime.backup import (
    BackupError, _copy_database, _normalize_staging, _open_existing_readonly, _validate, create_backup,
)


class BackupReadOnlySourceTests(unittest.TestCase):
    def test_normalize_closes_connection_on_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            for fail in (False, True):
                db_path = Path(directory) / ("fail.db" if fail else "ok.db")
                real = sqlite3.connect(db_path)
                real.execute("PRAGMA journal_mode=WAL")
                real.execute("CREATE TABLE sample(id INTEGER)")
                real.commit()
                if fail:
                    real.execute("BEGIN")
                    real.execute("INSERT INTO sample VALUES (1)")
                with patch("novelforge_runtime.backup.sqlite3.connect", return_value=real):
                    if fail:
                        with self.assertRaises(sqlite3.OperationalError):
                            _normalize_staging(db_path)
                    else:
                        _normalize_staging(db_path)
                with self.assertRaises(sqlite3.ProgrammingError):
                    real.execute("SELECT 1")
                reopened = sqlite3.connect(db_path)
                try:
                    self.assertEqual(reopened.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                    self.assertEqual(reopened.execute("SELECT count(*) FROM sample").fetchone(), (0,))
                    if not fail:
                        self.assertEqual(reopened.execute("PRAGMA journal_mode").fetchone(), ("delete",))
                finally:
                    reopened.close()

    def test_missing_source_is_never_created_by_internal_openers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "missing.db"
            destination = Path(directory) / "copy.db"
            with self.assertRaises(sqlite3.OperationalError):
                _open_existing_readonly(source)
            with self.assertRaises(sqlite3.OperationalError):
                _copy_database(source, destination)
            self.assertFalse(source.exists())
            self.assertFalse(destination.exists())

    def test_restore_closed_wal_snapshot_without_creating_sidecars(self):
        from novelforge_runtime.backup import restore_backup
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "snapshot.db"
            target = Path(directory) / "target.db"
            db = sqlite3.connect(source)
            try:
                self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
                db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
                db.execute("CREATE TABLE branches(id TEXT)")
                db.execute("INSERT INTO meta VALUES ('schema_version', 'test')")
                db.commit()
            finally:
                db.close()
            restore_backup(target, source, keep_current=False)
            self.assertFalse(Path(str(source) + "-wal").exists())
            self.assertFalse(Path(str(source) + "-shm").exists())
            with sqlite3.connect(target) as restored:
                self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(restored.execute("SELECT value FROM meta").fetchone(), ("test",))

    def test_uri_special_characters_and_query_only(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "story #1?.db"
            destination = Path(directory) / "backup.db"
            with sqlite3.connect(source) as db:
                db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
                db.execute("CREATE TABLE branches(id TEXT)")
                db.execute("INSERT INTO meta VALUES ('schema_version', 'test')")
            with _open_existing_readonly(source) as db:
                self.assertEqual(db.execute("PRAGMA query_only").fetchone(), (1,))
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("INSERT INTO branches VALUES ('forbidden')")
                db.close()
            self.assertEqual(_validate(source)["schema_version"], "test")
            _copy_database(source, destination)
            with sqlite3.connect(destination) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM branches").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
