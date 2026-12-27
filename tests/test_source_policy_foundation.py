"""Schema 0.2.6 policy foundation smoke and fail-closed tests."""
import os
import sqlite3
import tempfile
import unittest

from novelforge_adapter import Adapter, SCHEMA_VERSION, VersionConflict
from novelforge_adapter.source_policy import source_digest


class SourcePolicyFoundationTests(unittest.TestCase):
    def setUp(self):
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        self.path = f.name
        self.adapter = Adapter(self.path, {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}})
        self.adapter.ensure_branch("main", "story", "chat")

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except FileNotFoundError:
                pass

    def test_schema_and_unclassified_fail_closed(self):
        self.assertEqual(SCHEMA_VERSION, "0.2.6")
        cols = {r["name"] for r in self.adapter.db.query("PRAGMA table_info(writing_source_policies)")}
        self.assertIn("source_hash", cols)
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", "missing", "pov"))
        with self.assertRaises(ValueError):
            self.adapter.set_source_policy("main", "unknown", "x", visibility="character",
                epistemic_role="world_fact", known_by=[], actor="author", expected_revision=0,
                expected_source_hash="0" * 64)

    def test_digest_binds_identity_and_text(self):
        row = dict(branch_uid="main", source_kind="scene_note", source_uid="n",
                   parent_uid="s", title="note", body="canonical")
        digest = source_digest(row)
        for field in row:
            changed = dict(row)
            changed[field] = str(row[field]) + "changed"
            self.assertNotEqual(digest, source_digest(changed))

    def test_real_note_policy_cas_and_lifecycle(self):
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
        note = self.adapter.add_scene_note("main", scene["scene_uid"], "continuity",
            "Canonical private note", self.adapter.get_state_version("main"))
        uid = note["note_uid"]
        initial = self.adapter.inspect_source_policy("main", "scene_note", uid)
        self.assertFalse(initial["classified"])
        args = dict(visibility="character", epistemic_role="character_belief",
                    known_by=["pov"], actor="author", expected_revision=0,
                    expected_source_hash=initial["source_hash"])
        result = self.adapter.set_source_policy("main", "scene_note", uid, **args)
        self.assertEqual(result["policy_revision"], 1)
        self.assertTrue(self.adapter.can_read_writing_source("main", "scene_note", uid, "pov"))
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", uid, "other"))
        self.assertFalse(self.adapter.can_read_writing_source("sibling", "scene_note", uid, "pov"))
        with self.assertRaises(VersionConflict):
            self.adapter.set_source_policy("main", "scene_note", uid, **args)
        self.adapter.db.exec("UPDATE writing_scene_notes SET content=? WHERE branch_uid=? AND note_uid=?",
                             ("Changed canonical note", "main", uid))
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", uid, "pov"))
        with self.assertRaises(VersionConflict):
            self.adapter.set_source_policy("main", "scene_note", uid, **dict(args, expected_revision=1))
        self.adapter.archive_scene_item("main", scene["scene_uid"], "note", uid,
                                        self.adapter.get_state_version("main"))
        self.assertIsNone(self.adapter.inspect_source_policy("main", "scene_note", uid))
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", uid, "pov"))
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_source_policy_audit WHERE branch_uid=? AND source_uid=?",
            ("main", uid))[0]["n"], 1)

    def test_policy_gates_literal_and_ranked_search(self):
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
        note = self.adapter.add_scene_note("main", scene["scene_uid"], "continuity", "Moonwell note only for pov", self.adapter.get_state_version("main"))
        uid = note["note_uid"]
        self.assertFalse(self.adapter.search_narrative("main", "Moonwell", kinds=["scene_note"]))
        initial = self.adapter.inspect_source_policy("main", "scene_note", uid)
        self.adapter.set_source_policy("main", "scene_note", uid, visibility="character", epistemic_role="character_belief", known_by=["pov"], actor="author", expected_revision=0, expected_source_hash=initial["source_hash"])
        for mode in ("literal", "morphology"):
            self.assertTrue(any(x["source_uid"] == uid for x in self.adapter.search_narrative("main", "Moonwell", pov_char="pov", kinds=["scene_note"], mode=mode)))
            self.assertFalse(any(x["source_uid"] == uid for x in self.adapter.search_narrative("main", "Moonwell", pov_char="other", kinds=["scene_note"], mode=mode)))
        pack = self.adapter.build_writing_context("main", "pov", ["pov"],
            object_type="scene", object_uid=scene["scene_uid"], budget=3000)
        self.assertTrue(any(x.get("_source_id") == uid for x in pack["blocks"]))
        other_pack = self.adapter.build_writing_context("main", "other", ["other"],
            object_type="scene", object_uid=scene["scene_uid"], budget=3000)
        self.assertFalse(any(x.get("_source_id") == uid for x in other_pack["blocks"]))
        self.adapter.db.exec("UPDATE writing_scene_notes SET content=? WHERE branch_uid=? AND note_uid=?", ("Moonwell edited after policy", "main", uid))
        for mode in ("literal", "morphology"):
            self.assertFalse(any(x["source_uid"] == uid for x in self.adapter.search_narrative("main", "Moonwell", pov_char="pov", kinds=["scene_note"], mode=mode)))

    def test_audit_is_append_only(self):
        self.adapter.db.exec(
            "INSERT INTO writing_source_policy_audit VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("main", "scene_note", "n", 1, "a"*64, "character", "world_fact", "[]", "author", "now"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE writing_source_policy_audit SET changed_by='other'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("DELETE FROM writing_source_policy_audit")


if __name__ == "__main__":
    unittest.main()
