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
        self.assertEqual(SCHEMA_VERSION, "0.2.10")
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
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", uid, None))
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


    def test_author_only_is_denied_even_in_omniscient_mode(self):
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
        note = self.adapter.add_scene_note(
            "main", scene["scene_uid"], "author", "Author-only reveal",
            self.adapter.get_state_version("main"))
        policy = self.adapter.inspect_source_policy("main", "scene_note", note["note_uid"])
        self.adapter.set_source_policy(
            "main", "scene_note", note["note_uid"], visibility="author_only",
            epistemic_role="author_knowledge", known_by=[], actor="author",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        self.adapter.acl.pov_mode = "omniscient"
        self.assertFalse(self.adapter.can_read_writing_source(
            "main", "scene_note", note["note_uid"], "pov"))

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
        self.assertTrue(any(x.get("source_id") == uid for x in pack["sources"]))
        other_pack = self.adapter.build_writing_context("main", "other", ["other"],
            object_type="scene", object_uid=scene["scene_uid"], budget=3000)
        self.assertFalse(any(x.get("source_id") == uid for x in other_pack["sources"]))
        self.adapter.db.exec("UPDATE writing_scene_notes SET content=? WHERE branch_uid=? AND note_uid=?", ("Moonwell edited after policy", "main", uid))
        for mode in ("literal", "morphology"):
            self.assertFalse(any(x["source_uid"] == uid for x in self.adapter.search_narrative("main", "Moonwell", pov_char="pov", kinds=["scene_note"], mode=mode)))

    def test_audit_is_append_only(self):
        self.adapter.db.exec(
            "INSERT INTO writing_source_policy_audit(branch_uid,source_kind,source_uid,"
            "policy_revision,source_hash,visibility,epistemic_role,known_by,changed_by,changed_at,reason) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("main", "scene_note", "n", 1, "a"*64, "character", "world_fact", "[]", "author", "now", "audit test"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE writing_source_policy_audit SET changed_by='other'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("DELETE FROM writing_source_policy_audit")


    def test_fork_does_not_inherit_parent_source_policy(self):
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
        note = self.adapter.add_scene_note(
            "main", scene["scene_uid"], "continuity", "Parent-only classified note",
            self.adapter.get_state_version("main"))
        policy = self.adapter.inspect_source_policy("main", "scene_note", note["note_uid"])
        self.adapter.set_source_policy(
            "main", "scene_note", note["note_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov"], actor="author",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        self.adapter.ensure_branch("fork", "story", "chat-fork", parent="main")
        # Fork materialization remaps note identity. The new child-local source
        # exists, but the parent's branch-scoped policy is intentionally absent.
        fork_notes = self.adapter.db.query(
            "SELECT note_uid FROM writing_scene_notes WHERE branch_uid='fork' AND content=?",
            ("Parent-only classified note",))
        self.assertEqual(len(fork_notes), 1)
        fork_uid = fork_notes[0]["note_uid"]
        policy_rows = self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_source_policies "
            "WHERE branch_uid='fork' AND source_kind='scene_note' AND source_uid=?",
            (fork_uid,))
        self.assertEqual(policy_rows[0]["n"], 0)
        self.assertFalse(self.adapter.can_read_writing_source(
            "fork", "scene_note", fork_uid, "pov"))

    def test_schema_028_preserves_existing_registry_rows_and_extends_kinds(self):
        self.adapter.db.exec("DROP TABLE writing_source_policies")
        self.adapter.db.exec("""
            CREATE TABLE writing_source_policies (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
                source_kind TEXT NOT NULL CHECK(source_kind IN
                    ('scene_draft','chapter_draft','freeform_draft','scene_note')),
                source_uid TEXT NOT NULL CHECK(length(source_uid)>0),
                visibility TEXT NOT NULL CHECK(visibility IN ('character','author_only')),
                epistemic_role TEXT NOT NULL CHECK(epistemic_role IN
                    ('unspecified','world_fact','character_belief','rumor','author_knowledge')),
                known_by TEXT NOT NULL CHECK(json_valid(known_by) AND json_type(known_by)='array'),
                policy_revision INTEGER NOT NULL CHECK(policy_revision>0),
                changed_by TEXT NOT NULL CHECK(length(trim(changed_by))>0),
                changed_at TEXT NOT NULL, source_hash TEXT,
                PRIMARY KEY(branch_uid,source_kind,source_uid),
                CHECK((visibility='author_only')=(epistemic_role='author_knowledge'))
            ) WITHOUT ROWID
        """)
        self.adapter.db.exec("INSERT INTO writing_source_policies VALUES('main','scene_note','legacy-note','character','world_fact','[]',1,'author','now',?)",("a"*64,))
        self.adapter._mig_028()
        row=self.adapter.db.query("SELECT source_kind,source_uid,policy_revision,source_hash FROM writing_source_policies WHERE branch_uid='main' AND source_uid='legacy-note'")
        self.assertEqual(tuple(row[0]),("scene_note","legacy-note",1,"a"*64))
        ddl=self.adapter.db.query("SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_source_policies'")[0]["sql"]
        for kind in ("scene_beat","scene_outline","chapter_outline","scene_structure","character_arc"): self.assertIn("'"+kind+"'",ddl)
        self.assertFalse(self.adapter.db.query("PRAGMA foreign_key_check"))

    def test_extended_sources_share_hash_and_fail_closed_policy_resolver(self):
        project=self.adapter.create_writing_object("main","project","Story")
        book=self.adapter.create_writing_object("main","book","Book",project["project_uid"])
        chapter=self.adapter.create_writing_object("main","chapter","Chapter",book["book_uid"])
        scene=self.adapter.create_writing_object("main","scene","Scene",chapter["chapter_uid"])
        self.adapter.save_writing_outline("main","scene",scene["scene_uid"],"Outline text",self.adapter.get_state_version("main"))
        self.adapter.save_writing_outline("main","chapter",chapter["chapter_uid"],"Chapter outline text",self.adapter.get_state_version("main"))
        self.adapter.save_scene_structure("main",scene["scene_uid"],{
            "pattern":"sequel",
            "scene":{"goal":"Goal","conflict":"Conflict","disaster":"Disaster"},
            "sequel":{"reaction":"Reaction","dilemma":"Dilemma","decision":"Decision"},
            "value_shift":{"from_value":"Trust","to_value":"Doubt","direction":"negative","rationale":"Evidence"}
        },self.adapter.get_state_version("main"))
        self.adapter.save_character_arc("main","pov",{"ghost":"fear","lie":"alone","truth":"trust","want":"safety","need":"belonging"},self.adapter.get_state_version("main"))
        self.adapter.add_scene_beat("main",scene["scene_uid"],"turn","A private turning point",self.adapter.get_state_version("main"))
        beat=self.adapter.db.query("SELECT beat_uid FROM writing_scene_beats WHERE branch_uid='main' AND scene_uid=?",(scene["scene_uid"],))[0]["beat_uid"]
        for kind,uid in (("scene_outline",scene["scene_uid"]),("chapter_outline",chapter["chapter_uid"]),("scene_structure",scene["scene_uid"]),("character_arc","pov"),("scene_beat",beat)):
            inspected=self.adapter.inspect_source_policy("main",kind,uid)
            self.assertIsNotNone(inspected,kind); self.assertFalse(inspected["classified"],kind)
            self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"),kind)
            self.adapter.set_source_policy("main",kind,uid,visibility="character",epistemic_role="character_belief",known_by=["pov"],actor="author",expected_revision=0,expected_source_hash=inspected["source_hash"])
            self.assertTrue(self.adapter.can_read_writing_source("main",kind,uid,"pov"),kind)
            self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"other"),kind)
            if kind=="scene_beat":
                self.adapter.db.exec("UPDATE writing_scene_beats SET content='Edited beat' WHERE beat_uid=?",(uid,))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))
                self.adapter.db.exec("UPDATE writing_scene_beats SET status='skipped' WHERE beat_uid=?",(uid,))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))
            elif kind=="scene_outline":
                self.adapter.save_writing_outline(
                    "main", "scene", scene["scene_uid"], "Changed outline",
                    self.adapter.get_state_version("main"))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))
            elif kind=="chapter_outline":
                self.adapter.save_writing_outline(
                    "main", "chapter", chapter["chapter_uid"], "Changed chapter outline",
                    self.adapter.get_state_version("main"))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))
            elif kind=="scene_structure":
                self.adapter.save_scene_structure("main",scene["scene_uid"],{
                    "pattern":"sequel",
                    "scene":{"goal":"Changed","conflict":"Conflict","disaster":"Disaster"},
                    "sequel":{"reaction":"Reaction","dilemma":"Dilemma","decision":"Decision"},
                    "value_shift":{"from_value":"Trust","to_value":"Doubt","direction":"negative","rationale":"Evidence"}
                },self.adapter.get_state_version("main"))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))
            elif kind=="character_arc":
                self.adapter.save_character_arc("main","pov",{
                    "ghost":"changed fear","lie":"changed lie","truth":"truth",
                    "want":"want","need":"need"
                },self.adapter.get_state_version("main"))
                self.assertFalse(self.adapter.can_read_writing_source("main",kind,uid,"pov"))


if __name__ == "__main__":
    unittest.main()
