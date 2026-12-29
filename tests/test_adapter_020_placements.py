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
        # Exercise migration from a populated pre-0.2.0 physical schema.
        # Placement-state sync triggers are migration-owned too: remove them
        # with the projection so pre-migration writes do not target a missing table.
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_writing_scene_placement_state_ai")
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_writing_scene_placement_state_au")
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_writing_scene_placement_owner_insert")
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_writing_scene_placement_owner_update")
        self.adapter.db.exec("DROP TRIGGER IF EXISTS trg_writing_scene_placement_identity_immutable")
        self.adapter.db.exec("DROP INDEX IF EXISTS idx_writing_scene_placements_branch_chapter_order")
        self.adapter.db.exec("DROP TABLE IF EXISTS writing_scene_placements")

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
        # The scene fixture has no branch-local state until authoring starts.
        # Insert a real state row before migration so the AFTER UPDATE trigger
        # is exercised instead of silently updating zero rows.
        self.adapter.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,status,outline_text,metadata,content_hash,lifecycle_state,updated_at) "
            "VALUES ('main','scene',?,'planned','','{}','','active',1)",
            (self.scene["scene_uid"],))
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

    def test_null_actor_legacy_history_fails_closed_and_retry_is_safe(self):
        # Model an older audit table whose actor provenance was nullable;
        # the current 0.1.28 DDL correctly declares actor NOT NULL.
        self.adapter.db.exec("DROP TABLE writing_audit")
        self.adapter.db.exec("""CREATE TABLE writing_audit (
            audit_uid TEXT PRIMARY KEY,
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            object_type TEXT NOT NULL,
            object_uid TEXT NOT NULL,
            action TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            actor TEXT,
            is_baseline INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        )""")
        self.adapter.db.exec(
            "INSERT INTO writing_audit "
            "(audit_uid,branch_uid,object_type,object_uid,action,reason,actor,is_baseline,created_at) "
            "VALUES ('audit-null','main','scene',?,'scene_moved','unknown provenance',NULL,0,?)",
            (self.scene["scene_uid"], 9999999999))
        with self.assertRaisesRegex(Exception, "independent historical branch orders cannot be reconstructed"):
            self.migrate()
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
        self.adapter.db.exec("UPDATE writing_audit SET actor='branch-local:user' WHERE audit_uid='audit-null'")
        self.migrate()
        self.adapter._verify_scene_placements()
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_placements")[0]["n"], 2)

    def test_historical_missing_optional_state_uses_scene_baseline(self):
        # Old snapshots can omit branch-local state. A placement must still exist.
        self.adapter.db.exec(
            "DELETE FROM writing_object_state WHERE branch_uid='fork' "
            "AND object_type='scene' AND object_uid=?", (self.scene["scene_uid"],))
        self.migrate()
        rows = self.adapter.db.query(
            "SELECT branch_uid,visibility_state FROM writing_scene_placements "
            "WHERE scene_uid=? ORDER BY branch_uid", (self.scene["scene_uid"],))
        self.assertEqual([(r["branch_uid"],r["visibility_state"]) for r in rows],
                         [("fork","active"),("main","active")])
        self.adapter._verify_scene_placements()

    def test_missing_guard_trigger_fails_structural_verification(self):
        self.migrate()
        self.adapter.db.exec("DROP TRIGGER trg_writing_scene_placement_identity_immutable")
        with self.assertRaisesRegex(Exception, "missing placement triggers"):
            self.adapter._verify_scene_placements()
        # A migration rerun recreates the missing safeguard atomically.
        self.migrate()
        self.adapter._verify_scene_placements()

    def test_branch_local_audit_markers_do_not_block_migration(self):
        self.adapter.db.exec(
            "INSERT INTO writing_audit "
            "(audit_uid,branch_uid,object_type,object_uid,action,reason,actor,is_baseline,created_at) "
            "VALUES ('audit-local','main','scene',?,'scene_moved','local reorder','branch-local:user',0,?)",
            (self.scene["scene_uid"], 9999999999))
        self.migrate()
        self.adapter._verify_scene_placements()

    def test_registered_020_upgrade_from_populated_0128_database(self):
        from novelforge_adapter.common import SCHEMA_VERSION
        # The fixture has root and child branches; remove only the new
        # projection to model a populated 0.1.28 database.
        self.adapter.db.exec("UPDATE meta SET value='0.1.28' WHERE key='schema_version'")
        self.adapter._ensure_schema()
        version = self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
        # _ensure_schema applies every registered migration through the current head,
        # not only the historical 0.2.0 placement migration tested below.
        self.assertEqual(version, SCHEMA_VERSION)
        self.assertEqual(version, "0.2.10")
        rows = self.adapter.db.query(
            "SELECT branch_uid,scene_uid,chapter_uid,visibility_state FROM writing_scene_placements "
            "WHERE scene_uid=? ORDER BY branch_uid", (self.scene["scene_uid"],))
        self.assertEqual(
            [(row["branch_uid"],row["scene_uid"],row["chapter_uid"],row["visibility_state"]) for row in rows],
            [("fork",self.scene["scene_uid"],self.chapter["chapter_uid"],"active"),
             ("main",self.scene["scene_uid"],self.chapter["chapter_uid"],"active")])
        self.adapter._verify_structure()
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])
        self.adapter._ensure_schema()
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_placements WHERE scene_uid=?",
            (self.scene["scene_uid"],))[0]["n"], 2)

    def test_ordered_upgrade_version_marker_rolls_back_with_migration(self):
        from novelforge_adapter.common import SCHEMA_VERSION
        # Recreate a real 0.1.27 boundary, not merely an old version label.
        self.adapter.db.exec("DROP TABLE chapter_rollup_sources")
        self.adapter.db.exec("DROP TABLE chapter_rollup_projections")
        self.adapter.db.exec(
            "UPDATE meta SET value='0.1.27' WHERE key='schema_version'")
        with patch.object(self.adapter, "_verify_rollup_archive",
                          side_effect=RuntimeError("injected ordered verifier failure")):
            with self.assertRaisesRegex(RuntimeError, "ordered verifier failure"):
                self.adapter._ensure_schema()
        version = self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
        self.assertEqual(version, "0.1.27")
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='writing_scene_placements'"))
        self.adapter._ensure_schema()
        version = self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
        self.assertEqual(version, SCHEMA_VERSION)
        self.assertTrue(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chapter_rollup_projections'"))
        self.assertTrue(self.adapter.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chapter_rollup_sources'"))
        self.adapter._verify_structure()
        self.adapter._verify_rollup_archive()
        self.adapter._ensure_schema()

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
