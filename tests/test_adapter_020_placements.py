"""Direct migration and invariant tests for the staged Schema 0.2.0 placements."""
import os
import tempfile
import unittest
from unittest.mock import patch

from novelforge_adapter import Adapter

REGISTRY = {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{}}


class PlacementSchema020Tests(unittest.TestCase):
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

    def migrate(self):
        self.adapter.db.begin()
        try:
            self.adapter._mig_020()
            self.adapter.db.commit()
        except Exception:
            self.adapter.db.rollback()
            raise

    def test_migration_backfills_root_and_fork_and_is_idempotent(self):
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
        self.migrate()
        self.adapter._verify_scene_placements()
        rows = self.adapter.db.query(
            "SELECT branch_uid,scene_uid,chapter_uid,visibility_state "
            "FROM writing_scene_placements ORDER BY branch_uid,scene_uid")
        self.assertEqual(
            [(r["branch_uid"],r["scene_uid"],r["chapter_uid"],r["visibility_state"]) for r in rows],
            [("fork",self.scene["scene_uid"],self.chapter["chapter_uid"],"active"),
             ("main",self.scene["scene_uid"],self.chapter["chapter_uid"],"active")])
        self.migrate()
        self.assertEqual(len(self.adapter.db.query(
            "SELECT 1 FROM writing_scene_placements")), 2)

    def test_lifecycle_state_trigger_keeps_placement_visibility_atomic(self):
        self.migrate()
        self.adapter.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='tombstoned' "
            "WHERE branch_uid='main' AND object_type='scene' AND object_uid=?",
            (self.scene["scene_uid"],))
        row = self.adapter.db.query(
            "SELECT visibility_state FROM writing_scene_placements "
            "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))[0]
        self.assertEqual(row["visibility_state"],"tombstoned")
        self.adapter.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='active' "
            "WHERE branch_uid='main' AND object_type='scene' AND object_uid=?",
            (self.scene["scene_uid"],))
        row = self.adapter.db.query(
            "SELECT visibility_state FROM writing_scene_placements "
            "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))[0]
        self.assertEqual(row["visibility_state"],"active")
        self.adapter._verify_scene_placements()

    def test_branch_owner_and_placement_identity_are_enforced(self):
        self.migrate()
        other = self.adapter.ensure_branch("other","other-story","other-chat")
        project = self.adapter.create_writing_object("other","project","Other Story")
        book = self.adapter.create_writing_object("other","book","Other Book",project["project_uid"])
        chapter = self.adapter.create_writing_object("other","chapter","Other Chapter",book["book_uid"])
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "UPDATE writing_scene_placements SET chapter_uid=? "
                "WHERE branch_uid='main' AND scene_uid=?",
                (chapter["chapter_uid"],self.scene["scene_uid"]))
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "UPDATE writing_scene_placements SET scene_uid='forged' "
                "WHERE branch_uid='main' AND scene_uid=?",(self.scene["scene_uid"],))
        foreign_scene = self.adapter.create_writing_object(
            "other","scene","Other scene",chapter["chapter_uid"])
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "INSERT INTO writing_scene_placements "
                "(branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at) "
                "VALUES ('main',?,?,?,'active',1)",
                (foreign_scene["scene_uid"],self.chapter["chapter_uid"],"a0"))
        self.adapter._verify_scene_placements()

    def test_legacy_shared_order_history_blocks_ambiguous_migration(self):
        self.adapter.db.exec(
            "INSERT INTO writing_audit "
            "(audit_uid,branch_uid,object_type,object_uid,action,reason,actor,is_baseline,created_at) "
            "VALUES ('audit-old','main','scene',?,'scene_moved','legacy global reorder','user',0,?)",
            (self.scene["scene_uid"], 9999999999))
        self.adapter.db.begin()
        try:
            with self.assertRaisesRegex(Exception,"independent historical branch orders cannot be reconstructed"):
                self.adapter._mig_020()
        finally:
            self.adapter.db.rollback()
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))

    def test_branch_local_audit_markers_do_not_block_migration(self):
        self.adapter.db.exec(
            "INSERT INTO writing_audit "
            "(audit_uid,branch_uid,object_type,object_uid,action,reason,actor,is_baseline,created_at) "
            "VALUES ('audit-local','main','scene',?,'scene_moved','local reorder','branch-local:user',0,?)",
            (self.scene["scene_uid"], 9999999999))
        self.migrate()
        self.adapter._verify_scene_placements()

    def test_migration_ddl_and_backfill_roll_back_together(self):
        self.adapter.db.begin()
        with patch.object(self.adapter, "_verify_scene_placements",
                          side_effect=RuntimeError("injected verifier failure")):
            with self.assertRaisesRegex(RuntimeError,"injected verifier failure"):
                self.adapter._mig_020()
        self.adapter.db.rollback()
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='trigger' "
            "AND name='trg_writing_scene_placement_owner_insert'"))
        # The adapter remains on the pre-0.2 schema and can keep using its legacy path.
        self.assertEqual(self.adapter.get_writing_hierarchy("main")["scenes"][0]["scene_uid"],
                         self.scene["scene_uid"])


if __name__ == "__main__":
    unittest.main()
