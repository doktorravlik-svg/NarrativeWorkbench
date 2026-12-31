import os
import sqlite3
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.common import SCHEMA_VERSION


REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {
        "character.name": "mutable",
        "location.name": "mutable",
        "secret.known_by": "mutable",
    },
}


class FtsSceneNoteTypeSyncTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story-fts-note", "chat-main")
        project = self.adapter.create_writing_object("main", "project", "Note Story")
        book = self.adapter.create_writing_object(
            "main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object(
            "main", "chapter", "Chapter", book["book_uid"])
        self.scene_uid = self.adapter.create_writing_object(
            "main", "scene", "Scene", chapter["chapter_uid"])["scene_uid"]

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _fts_note_titles(self, note_uid):
        rows = self.adapter.db.query(
            "SELECT title, body FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=?",
            (note_uid,))
        return [(row["title"], row["body"]) for row in rows]

    def test_update_only_note_type_resyncs_fts_title(self):
        version = self.adapter.get_state_version("main")
        note = self.adapter.add_scene_note(
            "main", self.scene_uid, "goal", "Find the hidden map.", version)
        self.assertEqual(self._fts_note_titles(note["note_uid"]), [("goal", "Find the hidden map.")])

        # Update only note_type (no content/lifecycle_state change). The FTS trigger
        # must resync the indexed title, otherwise title search stays stale.
        self.adapter.db.exec(
            "UPDATE writing_scene_notes SET note_type=?, updated_at=updated_at+1 WHERE note_uid=?",
            ("mood", note["note_uid"]))

        self.assertEqual(self._fts_note_titles(note["note_uid"]), [("mood", "Find the hidden map.")])
        by_new = self.adapter.db.query(
            "SELECT source_uid FROM fts_narrative WHERE source_kind='scene_note' AND title MATCH ?",
            ("mood",))
        by_old = self.adapter.db.query(
            "SELECT source_uid FROM fts_narrative WHERE source_kind='scene_note' AND title MATCH ?",
            ("goal",))
        self.assertEqual([row["source_uid"] for row in by_new], [note["note_uid"]])
        self.assertEqual([row["source_uid"] for row in by_old], [])

    def test_migration_0211_resyncs_drifted_note_title(self):
        version = self.adapter.get_state_version("main")
        note = self.adapter.add_scene_note(
            "main", self.scene_uid, "goal", "Find the hidden map.", version)
        note_uid = note["note_uid"]

        # Simulate a pre-0.2.11 DB: old trigger body (without note_type in UPDATE OF)
        # and a drifted FTS row where note_type changed but title was never resynced.
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_fts_scene_note_update")
        self.adapter.db.exec(
            """CREATE TRIGGER trg_fts_scene_note_update AFTER UPDATE OF lifecycle_state,content ON writing_scene_notes
               BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=NEW.note_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content
               WHERE NEW.lifecycle_state='active';
               END""")
        self.adapter.db.exec(
            "UPDATE writing_scene_notes SET note_type=? WHERE note_uid=?",
            ("mood", note_uid))
        # Old trigger did not fire on note_type-only change, so FTS title is stale.
        self.assertEqual(self._fts_note_titles(note_uid), [("goal", "Find the hidden map.")])

        # Mark schema as pre-0.2.11 and reopen so Adapter runs migration automatically.
        self.adapter.db.exec("UPDATE meta SET value='0.2.10' WHERE key='schema_version'")
        self.adapter.db.commit()
        self.adapter.close()

        self.adapter = Adapter(self.path, REGISTRY)
        self.assertEqual(SCHEMA_VERSION, "0.2.11")
        meta = self.adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
        self.assertEqual(meta, "0.2.11")
        rows = self.adapter.db.query(
            "SELECT title, body FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=?",
            (note_uid,))
        self.assertEqual([(row["title"], row["body"]) for row in rows], [("mood", "Find the hidden map.")])

        # After migration the recreated trigger must keep note_type in sync.
        self.adapter.db.exec(
            "UPDATE writing_scene_notes SET note_type=? WHERE note_uid=?",
            ("foreshadowing", note_uid))
        rows = self.adapter.db.query(
            "SELECT title FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=?",
            (note_uid,))
        self.assertEqual([row["title"] for row in rows], ["foreshadowing"])


if __name__ == "__main__":
    unittest.main()
