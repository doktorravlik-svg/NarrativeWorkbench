import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.common import SCHEMA_VERSION, StorageError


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

    def test_fresh_0211_schema_has_note_type_in_scene_note_fts_trigger(self):
        row = self.adapter.db.query(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='trg_fts_scene_note_update'")
        self.assertTrue(row)
        sql = (row[0]["sql"] or "").lower()
        self.assertIn("note_type", sql)
        self.assertIn("after update of", sql)

    def test_old_schema_version_is_rejected_fail_closed(self):
        self.adapter.db.exec("UPDATE meta SET value='0.2.10' WHERE key='schema_version'")
        self.adapter.db.commit()
        self.adapter.close()

        with self.assertRaises(StorageError) as ctx:
            self.adapter = Adapter(self.path, REGISTRY)
        self.assertIn("unsupported schema version", str(ctx.exception))
        self.assertIn("0.2.10", str(ctx.exception))
        self.assertEqual(SCHEMA_VERSION, "0.2.11")


if __name__ == "__main__":
    unittest.main()
