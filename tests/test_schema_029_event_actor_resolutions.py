"""Schema 0.2.9: Source Policy audit reason + explicit Event actor resolutions."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter import Adapter, SCHEMA_VERSION, StorageError, VersionConflict

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class Schema029Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "schema-029.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def _entity(self, uid, normalized_name, entity_type="character", branch="main"):
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES(?,?,?,?)", (uid, branch, entity_type, normalized_name))

    def _ingest_event(self, seq, actors, message_uid):
        mapping = self.adapter.ingest_events("main", [{
            "seq": seq, "when": "Day 1, 10:00", "actors": list(actors),
            "action": "entered the archive", "outcome": "archive found",
            "consequence": "a new lead", "priority": "P2",
        }], message_uid)
        return mapping[seq]

    def _target_record(self):
        version = self.adapter.get_state_version("main")
        self.adapter.commit("main", [{
            "type": "item", "id": "archive-key", "field": "owner", "scope": "mutable",
            "ref": "E1", "was": "unknown", "now": "unassigned",
            "cause": "reference record for actor resolution test",
            "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active",
        }], "target-message", "target-swipe", expected_version=version)
        rows = self.adapter.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='main' ORDER BY record_uid")
        self.assertEqual(len(rows), 1)
        return rows[0]["record_uid"]

    def test_fresh_schema_and_upgrade_from_028_preserves_policy_audit(self):
        self.assertEqual(SCHEMA_VERSION, "0.2.11")
        self.assertEqual(self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"], "0.2.11")
        tables = {r["name"] for r in self.adapter.db.query(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"event_actor_resolutions", "event_actor_resolution_audit"}.issubset(tables))
        triggers = {r["name"] for r in self.adapter.db.query(
            "SELECT name FROM sqlite_master WHERE type='trigger'")}
        self.assertTrue({"trg_event_actor_resolution_audit_no_update",
                         "trg_event_actor_resolution_audit_no_delete"}.issubset(triggers))
        audit_cols = {r["name"] for r in self.adapter.db.query(
            "PRAGMA table_info(writing_source_policy_audit)")}
        self.assertIn("reason", audit_cols)
        # Build a 0.2.8-shaped database with one existing policy audit row, then reopen.
        path = str(Path(self.tmp.name) / "upgrade.db")
        old = Adapter(path, REGISTRY)
        try:
            old.ensure_branch("main", "story-main", "chat-main")
            project = old.create_writing_object("main", "project", "Story")
            book = old.create_writing_object("main", "book", "Book", project["project_uid"])
            chapter = old.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
            scene = old.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
            note = old.add_scene_note("main", scene["scene_uid"], "continuity",
                                      "Legacy note", old.get_state_version("main"))
            info = old.inspect_source_policy("main", "scene_note", note["note_uid"])
            old.set_source_policy("main", "scene_note", note["note_uid"],
                                  visibility="character", epistemic_role="world_fact",
                                  known_by=[], actor="author", expected_revision=0,
                                  expected_source_hash=info["source_hash"])
            old.db.exec("DROP TRIGGER trg_event_actor_resolution_audit_no_update")
            old.db.exec("DROP TRIGGER trg_event_actor_resolution_audit_no_delete")
            old.db.exec("DROP TABLE event_actor_resolution_audit")
            old.db.exec("DROP TABLE event_actor_resolutions")
            old.db.exec("ALTER TABLE writing_source_policy_audit DROP COLUMN reason")
            old.db.exec("UPDATE meta SET value='0.2.8' WHERE key='schema_version'")
            old.db.commit()
        finally:
            old.close()
        upgraded = Adapter(path, REGISTRY)
        try:
            self.assertEqual(upgraded.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"], "0.2.11")
            audit_rows = upgraded.db.query(
                "SELECT policy_revision,changed_by,reason FROM writing_source_policy_audit "
                "WHERE branch_uid='main' AND source_uid=?", (note["note_uid"],))
            self.assertEqual([(r["policy_revision"], r["changed_by"], r["reason"]) for r in audit_rows],
                             [(1, "author", "")])
            self.assertEqual(upgraded.db.query("PRAGMA foreign_key_check"), [])
            tables = {r["name"] for r in upgraded.db.query(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"event_actor_resolutions", "event_actor_resolution_audit"}.issubset(tables))
        finally:
            upgraded.close()

    def test_source_policy_audit_records_reason(self):
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object("main", "scene", "Scene", chapter["chapter_uid"])
        note = self.adapter.add_scene_note(
            "main", scene["scene_uid"], "continuity", "Canonical note",
            self.adapter.get_state_version("main"))
        uid = note["note_uid"]
        info = self.adapter.inspect_source_policy("main", "scene_note", uid)
        result = self.adapter.set_source_policy(
            "main", "scene_note", uid, visibility="character", epistemic_role="world_fact",
            known_by=[], actor="author", reason="explicit classification",
            expected_revision=0, expected_source_hash=info["source_hash"])
        self.assertEqual(result["reason"], "explicit classification")
        row = self.adapter.db.query(
            "SELECT changed_by,reason FROM writing_source_policy_audit "
            "WHERE branch_uid='main' AND source_uid=? ORDER BY policy_revision", (uid,))[-1]
        self.assertEqual((row["changed_by"], row["reason"]), ("author", "explicit classification"))
        info = self.adapter.inspect_source_policy("main", "scene_note", uid)
        self.adapter.set_source_policy(
            "main", "scene_note", uid, visibility="character", epistemic_role="world_fact",
            known_by=[], actor="author", expected_revision=info["policy_revision"],
            expected_source_hash=info["source_hash"])
        row = self.adapter.db.query(
            "SELECT reason FROM writing_source_policy_audit "
            "WHERE branch_uid='main' AND source_uid=? ORDER BY policy_revision DESC LIMIT 1", (uid,))[0]
        self.assertEqual(row["reason"], "")
        for bad_reason in (123, "x" * 2001):
            info = self.adapter.inspect_source_policy("main", "scene_note", uid)
            with self.assertRaises(ValueError):
                self.adapter.set_source_policy(
                    "main", "scene_note", uid, visibility="character",
                    epistemic_role="world_fact", known_by=[], actor="author",
                    reason=bad_reason, expected_revision=info["policy_revision"],
                    expected_source_hash=info["source_hash"])

    def test_actor_resolution_cas_audit_stale_and_preview(self):
        event_uid = self._ingest_event(1, ["Mira"], "main-event")
        self._entity("main-mira-a", "Mira")
        self._entity("main-mira-b", "Mira", entity_type="item")
        record_uid = self._target_record()
        version = self.adapter.get_state_version("main")
        preview = self.adapter.preview_cross_domain_impact("main", record_uid, version)
        self.assertEqual(preview["actor_resolution"], [{"actor": "Mira", "status": "ambiguous"}])
        # Validation failures never mutate state or bump the version.
        with self.assertRaises(StorageError):
            self.adapter.set_event_actor_resolution(
                "main", event_uid, "Nobody", "main-mira-a",
                reason="not an event actor", actor="author", expected_version=version)
        with self.assertRaises(StorageError):
            self.adapter.set_event_actor_resolution(
                "main", event_uid, "Mira", "missing-entity",
                reason="unknown entity", actor="author", expected_version=version)
        with self.assertRaises(StorageError):
            self.adapter.set_event_actor_resolution(
                "main", event_uid, "Mira", "main-mira-a",
                reason="   ", actor="author", expected_version=version)
        with self.assertRaises(VersionConflict):
            self.adapter.set_event_actor_resolution(
                "main", event_uid, "Mira", "main-mira-a",
                reason="stale CAS", actor="author", expected_version=version + 5)
        self.assertEqual(self.adapter.get_state_version("main"), version)
        result = self.adapter.set_event_actor_resolution(
            "main", event_uid, "Mira", "main-mira-a",
            reason="Author decided: the older sister", actor="author",
            expected_version=version)
        self.assertEqual(result["resolution_revision"], 1)
        self.assertEqual(len(result["event_digest"]), 64)
        self.assertEqual(self.adapter.get_state_version("main"), version + 1)
        audit = self.adapter.db.query(
            "SELECT resolution_revision,resolved_entity_uid,actor,reason,expected_version,"
            "resulting_version FROM event_actor_resolution_audit "
            "WHERE branch_uid='main' AND event_uid=?", (event_uid,))
        self.assertEqual(
            [(r["resolution_revision"], r["resolved_entity_uid"], r["actor"], r["reason"],
              r["expected_version"], r["resulting_version"]) for r in audit],
            [(1, "main-mira-a", "author", "Author decided: the older sister",
              version, version + 1)])
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE event_actor_resolution_audit SET reason='changed'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("DELETE FROM event_actor_resolution_audit")
        listed = self.adapter.list_event_actor_resolutions("main", event_uid)
        self.assertEqual(len(listed), 1)
        self.assertFalse(listed[0]["stale"])
        self.assertTrue(listed[0]["applied"])
        preview = self.adapter.preview_cross_domain_impact(
            "main", record_uid, self.adapter.get_state_version("main"))
        self.assertEqual(preview["actor_resolution"], [{
            "actor": "Mira", "status": "resolved", "entity_uid": "main-mira-a",
            "resolution_source": "author_explicit"}])
        nodes = [n for n in preview["nodes"]["entities"] if n["entity_uid"] == "main-mira-a"]
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0]["resolution"], "author_explicit")
        # Event changed after the decision: stale is reported, never silently applied.
        self.adapter.db.exec(
            "UPDATE events SET content_hash=? WHERE event_uid=?", ("f" * 64, event_uid))
        self.adapter.db.commit()
        listed = self.adapter.list_event_actor_resolutions("main", event_uid)
        self.assertTrue(listed[0]["stale"])
        self.assertEqual(listed[0]["staleness_reason"], "event_changed")
        self.assertFalse(listed[0]["applied"])
        preview = self.adapter.preview_cross_domain_impact(
            "main", record_uid, self.adapter.get_state_version("main"))
        self.assertEqual(preview["actor_resolution"], [{
            "actor": "Mira", "status": "ambiguous", "author_resolution_stale": True}])
        # Re-resolving against the changed Event creates revision 2 with a fresh digest.
        version = self.adapter.get_state_version("main")
        again = self.adapter.set_event_actor_resolution(
            "main", event_uid, "Mira", "main-mira-b",
            reason="Reconfirmed after edit", actor="author", expected_version=version)
        self.assertEqual(again["resolution_revision"], 2)
        self.assertNotEqual(again["event_digest"], result["event_digest"])
        listed = self.adapter.list_event_actor_resolutions("main", event_uid)
        self.assertFalse(listed[0]["stale"])
        self.assertEqual(listed[0]["resolved_entity_uid"], "main-mira-b")

    def test_pov_view_filters_hidden_event_resolutions_and_context_omits_them(self):
        visible_event = self._ingest_event(1, ["pov"], "m1")
        hidden_event = self._ingest_event(2, ["Villain"], "m2")
        self._entity("pov-entity", "pov")
        self._entity("resolved-secret-entity", "Villain")
        version = self.adapter.get_state_version("main")
        self.adapter.set_event_actor_resolution(
            "main", visible_event, "pov", "pov-entity",
            reason="POV actor resolution", actor="author", expected_version=version)
        version = self.adapter.get_state_version("main")
        self.adapter.set_event_actor_resolution(
            "main", hidden_event, "Villain", "resolved-secret-entity",
            reason="Hidden event resolution", actor="author", expected_version=version)
        author_view = self.adapter.list_event_actor_resolutions("main")
        self.assertEqual({row["event_uid"] for row in author_view},
                         {visible_event, hidden_event})
        pov_view = self.adapter.list_event_actor_resolutions(
            "main", pov_char="pov", participants=["pov"])
        self.assertEqual([row["event_uid"] for row in pov_view], [visible_event])
        self.assertNotIn("resolved-secret-entity", json.dumps(pov_view))
        self.adapter.acl.pov_mode = "omniscient"
        omniscient_view = self.adapter.list_event_actor_resolutions(
            "main", pov_char="pov", participants=["pov"])
        self.assertEqual({row["event_uid"] for row in omniscient_view},
                         {visible_event, hidden_event})
        self.adapter.acl.pov_mode = "limited"
        # Resolution metadata never enters POV context.
        context = self.adapter.build_context("main", "pov", ["pov"], budget=2000)
        blob = json.dumps(context, ensure_ascii=False)
        self.assertNotIn("resolved-secret-entity", blob)
        self.assertNotIn("author_explicit", blob)
        self.assertNotIn("event_actor_resolutions", blob)


if __name__ == "__main__":
    unittest.main()
