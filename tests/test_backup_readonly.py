import sqlite3
import tempfile
import unittest
from pathlib import Path

from novelforge_runtime.backup import (
    _copy_database, _open_existing_readonly, _validate, create_backup,
)


class BackupReadOnlySourceTests(unittest.TestCase):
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
