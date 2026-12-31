"""Fresh-schema contract tests for scene placements (Schema 0.2.11 bootstrap).

Historical migration-upgrade tests for 0.1.27/0.1.28 -> 0.2.0 were removed with
the migration squash; parity gate covers bootstrap equivalence.
"""
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.common import SCHEMA_VERSION, StorageError

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


class PlacementSchemaFreshTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        self.project = self.adapter.create_writing_object("main", "project", "Story")
        self.book = self.adapter.create_writing_object(
            "main", "book", "Book", self.project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "main", "chapter", "Chapter", self.book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "main", "scene", "Scene", self.chapter["chapter_uid"])
        self.adapter.ensure_branch("fork", "story-main", "chat-fork", parent="main")

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def test_fresh_schema_has_scene_placements_and_verify_passes(self):
        self.adapter._verify_scene_placements()
        self.adapter._verify_structure()
        rows = self.adapter.db.query(
            "SELECT branch_uid,scene_uid,chapter_uid,visibility_state FROM writing_scene_placements "
            "WHERE scene_uid=? ORDER BY branch_uid", (self.scene["scene_uid"],))
        self.assertEqual(
            [(row["branch_uid"], row["scene_uid"], row["chapter_uid"], row["visibility_state"]) for row in rows],
            [("fork", self.scene["scene_uid"], self.chapter["chapter_uid"], "active"),
             ("main", self.scene["scene_uid"], self.chapter["chapter_uid"], "active")])

    def test_lifecycle_state_trigger_keeps_placement_visibility_atomic(self):
        self.adapter.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,status,outline_text,metadata,content_hash,lifecycle_state,updated_at) "
            "VALUES ('main','scene',?,'planned','','{}','','active',1)",
            (self.scene["scene_uid"],))
        self.adapter.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='tombstoned' "
            "WHERE branch_uid='main' AND object_type='scene' AND object_uid=?",
            (self.scene["scene_uid"],))
        row = self.adapter.db.query(
            "SELECT visibility_state FROM writing_scene_placements "
            "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))[0]
        self.assertEqual(row["visibility_state"], "tombstoned")
        self.adapter.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='active' "
            "WHERE branch_uid='main' AND object_type='scene' AND object_uid=?",
            (self.scene["scene_uid"],))
        row = self.adapter.db.query(
            "SELECT visibility_state FROM writing_scene_placements "
            "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))[0]
        self.assertEqual(row["visibility_state"], "active")
        self.adapter._verify_scene_placements()

    def test_branch_owner_and_placement_identity_are_enforced(self):
        other = self.adapter.ensure_branch("other", "other-story", "other-chat")
        project = self.adapter.create_writing_object("other", "project", "Other Story")
        book = self.adapter.create_writing_object("other", "book", "Other Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("other", "chapter", "Other Chapter", book["book_uid"])
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "UPDATE writing_scene_placements SET chapter_uid=? "
                "WHERE branch_uid='main' AND scene_uid=?",
                (chapter["chapter_uid"], self.scene["scene_uid"]))
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "UPDATE writing_scene_placements SET scene_uid='forged' "
                "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))
        foreign_scene = self.adapter.create_writing_object(
            "other", "scene", "Other scene", chapter["chapter_uid"])
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "INSERT INTO writing_scene_placements "
                "(branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at) "
                "VALUES ('main',?,?,?,'active',1)",
                (foreign_scene["scene_uid"], self.chapter["chapter_uid"], "a0"))
        self.adapter._verify_scene_placements()

    def test_missing_guard_trigger_fails_structural_verification(self):
        self.adapter.db.exec("DROP TRIGGER trg_writing_scene_placement_state_ai")
        with self.assertRaisesRegex(Exception, "missing placement triggers"):
            self.adapter._verify_scene_placements()

    def test_old_schema_version_rejected_fail_closed(self):
        self.adapter.db.exec("UPDATE meta SET value='0.1.28' WHERE key='schema_version'")
        self.adapter.db.commit()
        self.adapter.close()
        with self.assertRaises(StorageError) as ctx:
            self.adapter = Adapter(self.path, REGISTRY)
        self.assertIn("unsupported schema version", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
