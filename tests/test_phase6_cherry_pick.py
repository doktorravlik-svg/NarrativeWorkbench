"""Phase 6 slice 14: cherry-pick between branches (Plan.md p. 307).

Contract: move the selected accepted draft / scene chain / ledger record
from one branch to another in ONE transaction with ``expected_version``
of both branches and an audit ``reason``. Fail-closed by the fork pattern
(``branches.py``): unresolved target references refuse the whole move,
nothing is written partially, and the source branch is never mutated.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter
from novelforge_adapter.common import StorageError, VersionConflict

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable"},
}


class _Fixture:
    def __init__(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.adapter = Adapter(self.path, REGISTRY)
        a = self.adapter
        a.ensure_branch("main", "story-1", "chat-1")
        a.ensure_branch("exp", "story-1", "chat-exp", parent="main")
        self.project = a.create_writing_object("main", "project", "Novel")
        self.book = a.create_writing_object(
            "main", "book", "Book 1", parent_uid=self.project["project_uid"])
        self.chapter = a.create_writing_object(
            "main", "chapter", "Chapter 1", parent_uid=self.book["book_uid"])
        self.scene = a.create_writing_object(
            "main", "scene", "Scene 1", parent_uid=self.chapter["chapter_uid"])

    def accept(self, branch, object_type, object_uid, body):
        a = self.adapter
        draft = a.create_draft(branch, object_type, object_uid, body,
                               a.get_state_version(branch), source_type="manual")
        a.accept_draft(branch, object_type, object_uid, draft["draft_uid"],
                       a.get_state_version(branch))
        return draft

    def versions(self):
        a = self.adapter
        return a.get_state_version("exp"), a.get_state_version("main")

    def close(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass


class SummaryIndexVerificationTests(unittest.TestCase):
    """Fresh databases and the 0.1.25 index repair must satisfy the verifier."""

    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def indexes(self):
        return {row["name"] for row in self.fx.adapter.db.query(
            "SELECT name FROM sqlite_master WHERE type='index'")}

    def test_fresh_database_has_both_summary_indexes(self):
        expected = {"idx_memory_summaries_lookup", "idx_memory_summary_lineage_child"}
        self.assertTrue(expected.issubset(self.indexes()))
        self.fx.adapter._verify_structure()
        self.assertEqual(self.fx.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_missing_summary_index_fails_closed_then_0125_repairs(self):
        a = self.fx.adapter
        expected = {"idx_memory_summaries_lookup", "idx_memory_summary_lineage_child"}
        a.db.exec("DROP INDEX idx_memory_summary_lineage_child")
        with self.assertRaisesRegex(StorageError, "idx_memory_summary_lineage_child"):
            a._verify_structure()
        a.db.begin()
        try:
            a._mig_0125()
            a._verify_structure()
            a.db.commit()
        except Exception:
            a.db.rollback()
            raise
        self.assertTrue(expected.issubset(self.indexes()))
        self.assertEqual(a.db.query("PRAGMA foreign_key_check"), [])
        # Migration repair is idempotent.
        a.db.begin()
        try:
            a._mig_0125()
            a.db.commit()
        except Exception:
            a.db.rollback()
            raise
        self.assertTrue(expected.issubset(self.indexes()))


class LedgerRecoveryStatusTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_needs_manual_is_visible_without_exposing_payload(self):
        a = self.fx.adapter
        a.db.exec(
            "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) "
            "VALUES (?,?,?,?,?,?)",
            ("tx-manual", 1, "prepared", "main",
             '{"pre_image":{"secret":"do not expose"}}', 100))
        a.db.exec(
            "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) "
            "VALUES (?,?,?,?,?,?)",
            ("tx-manual", 2, "needs_manual", "main",
             '{"reason":"rollback failed","pre_image":{"secret":"do not expose"}}', 101))
        a.db.exec(
            "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) "
            "VALUES (?,?,?,?,?,?)",
            ("tx-done", 1, "committed", "main", "{}", 99))

        status = a.get_recovery_status()
        self.assertFalse(status["ok"])
        self.assertEqual(status["needs_manual_count"], 1)
        self.assertEqual(status["unresolved_count"], 1)
        self.assertEqual(status["needs_manual"][0]["txid"], "tx-manual")
        self.assertEqual(status["needs_manual"][0]["reason"], "rollback failed")
        self.assertNotIn("secret", repr(status))
        self.assertEqual(status["counts"]["needs_manual"], 1)
        self.assertNotIn("tx-done", repr(status))

    def test_recovery_status_limit_is_bounded_and_invalid_input_is_safe(self):
        a = self.fx.adapter
        for i in range(3):
            a.db.exec(
                "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) "
                "VALUES (?,?,?,?,?,?)",
                ("tx-%d" % i, 1, "needs_manual", "main",
                 '{"reason":"manual review"}', 100 + i))
        status = a.get_recovery_status(limit=1)
        self.assertEqual(status["needs_manual_count"], 3)
        self.assertEqual(len(status["needs_manual"]), 1)
        self.assertTrue(status["truncated"])
        self.assertEqual(len(a.get_recovery_status(limit="bad")["needs_manual"]), 3)


class CherryPickDraftTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_accepted_draft_moves_as_new_accepted_child(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        main_draft = self.fx.accept("main", "scene", scene_uid, "Main body.")
        exp_draft = self.fx.accept("exp", "scene", scene_uid, "Experiment body.")
        sv, tv = self.fx.versions()
        result = a.cherry_pick_accepted_draft(
            "exp", "main", "scene", scene_uid, exp_draft["draft_uid"],
            sv, tv, reason="keep the experiment ending")
        exp_after, main_after = self.fx.versions()
        self.assertEqual(exp_after, sv)          # source untouched
        self.assertEqual(main_after, tv + 1)     # exactly one bump
        drafts = a.list_drafts("main", "scene", scene_uid)
        self.assertEqual(len(drafts), 2)
        accepted = [d for d in drafts if d["status"] == "accepted"]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["draft_uid"], result["draft_uid"])
        self.assertEqual(accepted[0]["content"], "Experiment body.")
        self.assertEqual(accepted[0]["parent_draft_uid"], main_draft["draft_uid"])
        archived = [d for d in drafts if d["status"] == "archived"]
        self.assertEqual([d["draft_uid"] for d in archived],
                         [main_draft["draft_uid"]])
        audit = a.db.query(
            "SELECT action,reason FROM writing_audit WHERE branch_uid='main' "
            "AND action='accepted' ORDER BY created_at DESC LIMIT 1")
        self.assertIn("cherry-picked from exp", audit[0]["reason"])

    def test_cherry_pick_schedules_both_rollups_at_authoritative_version(self):
        a = self.fx.adapter
        scene = self.fx.scene["scene_uid"]
        draft = self.fx.accept("exp", "scene", scene, "Source accepted.")
        sv, tv = self.fx.versions()
        with patch.object(a, "_schedule_chapter_rollup_in_transaction",
                          wraps=a._schedule_chapter_rollup_in_transaction) as schedule:
            a.cherry_pick_accepted_draft("exp", "main", "scene", scene,
                                         draft["draft_uid"], sv, tv, reason="rollup")
            version = a.get_state_version("main")
            calls = [call.args for call in schedule.call_args_list]
            self.assertEqual(calls, [
                ("main", self.fx.chapter["chapter_uid"], version, "one_line"),
                ("main", self.fx.chapter["chapter_uid"], version, "detailed")])
        self.assertEqual(a.get_state_version("exp"), sv)

    def test_second_rollup_failure_rolls_back_cherry_pick_and_first_rollup(self):
        a = self.fx.adapter
        scene = self.fx.scene["scene_uid"]
        self.fx.accept("main", "scene", scene, "Original accepted.")
        draft = self.fx.accept("exp", "scene", scene, "Source accepted.")
        sv, tv = self.fx.versions()
        before_drafts = a.list_drafts("main", "scene", scene)
        before_rollups = a.db.query(
            "SELECT * FROM chapter_rollup_projections WHERE branch_uid=? ORDER BY rowid", ("main",))
        before_audit = a.db.query(
            "SELECT * FROM writing_audit WHERE branch_uid=? ORDER BY rowid", ("main",))
        original = a._schedule_chapter_rollup_in_transaction
        def fail_second(branch, chapter, version, kind):
            if kind == "detailed":
                raise StorageError("injected rollup failure")
            return original(branch, chapter, version, kind)
        with patch.object(a, "_schedule_chapter_rollup_in_transaction", side_effect=fail_second):
            with self.assertRaisesRegex(StorageError, "injected rollup failure"):
                a.cherry_pick_accepted_draft("exp", "main", "scene", scene,
                                             draft["draft_uid"], sv, tv, reason="rollback")
        self.assertEqual(self.fx.versions(), (sv, tv))
        self.assertEqual(a.list_drafts("main", "scene", scene), before_drafts)
        self.assertEqual(a.db.query(
            "SELECT * FROM chapter_rollup_projections WHERE branch_uid=? ORDER BY rowid", ("main",)),
            before_rollups)
        self.assertEqual(a.db.query(
            "SELECT * FROM writing_audit WHERE branch_uid=? ORDER BY rowid", ("main",)),
            before_audit)

    def test_non_accepted_or_stale_versions_refused_without_writes(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        candidate = a.create_draft("exp", "scene", scene_uid, "Draft only.",
                                   a.get_state_version("exp"),
                                   source_type="manual")
        sv, tv = self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_accepted_draft(
                "exp", "main", "scene", scene_uid, candidate["draft_uid"],
                sv, tv, reason="not accepted")
        with self.assertRaises(VersionConflict):
            a.cherry_pick_accepted_draft(
                "exp", "main", "scene", scene_uid, candidate["draft_uid"],
                sv + 5, tv, reason="stale source")
        self.assertEqual(self.fx.versions(), (sv, tv))
        self.assertEqual(a.list_drafts("main", "scene", scene_uid), [])

    def test_missing_reason_refused(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        draft = self.fx.accept("exp", "scene", scene_uid, "Body.")
        sv, tv = self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_accepted_draft(
                "exp", "main", "scene", scene_uid, draft["draft_uid"],
                sv, tv, reason="")

    def test_same_branch_and_foreign_stories_refused(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        draft = self.fx.accept("exp", "scene", scene_uid, "Body.")
        sv = a.get_state_version("exp")
        with self.assertRaises(StorageError):
            a.cherry_pick_accepted_draft(
                "exp", "exp", "scene", scene_uid, draft["draft_uid"],
                sv, sv, reason="same branch")
        a.ensure_branch("other", "story-2", "chat-2")
        with self.assertRaises(StorageError):
            a.cherry_pick_accepted_draft(
                "exp", "other", "scene", scene_uid, draft["draft_uid"],
                sv, a.get_state_version("other"), reason="foreign story")


class CherryPickSceneTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_scene_chain_moves_atomically(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        first = self.fx.accept("exp", "scene", scene_uid, "V1 body.")
        second = a.create_draft("exp", "scene", scene_uid, "V2 body.",
                                a.get_state_version("exp"),
                                source_type="revision",
                                parent_draft_uid=first["draft_uid"])
        a.accept_draft("exp", "scene", scene_uid, second["draft_uid"],
                       a.get_state_version("exp"))
        a.add_scene_note("exp", scene_uid, "general", "Exp note",
                         a.get_state_version("exp"))
        a.add_scene_beat("exp", scene_uid, "hook", "Exp beat",
                         a.get_state_version("exp"))
        sv, tv = self.fx.versions()
        result = a.cherry_pick_scene("exp", "main", scene_uid, sv, tv,
                                     reason="take the whole scene")
        self.assertEqual(result["drafts"], 2)
        self.assertEqual(result["notes"], 1)
        self.assertEqual(result["beats"], 1)
        # Target version advances by the copied rows (trigger bumps); the
        # exact count is an implementation detail — assert progress only.
        self.assertGreater(self.fx.versions()[1], tv)
        drafts = a.list_drafts("main", "scene", scene_uid)
        self.assertEqual([d["content"] for d in drafts], ["V1 body.", "V2 body."])
        self.assertEqual(drafts[1]["parent_draft_uid"], drafts[0]["draft_uid"])
        accepted = [d for d in drafts if d["status"] == "accepted"]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["content"], "V2 body.")
        notes = a.db.query(
            "SELECT content FROM writing_scene_notes WHERE branch_uid='main' "
            "AND scene_uid=?", (scene_uid,))
        self.assertEqual([r["content"] for r in notes], ["Exp note"])

    def test_scene_without_drafts_refused(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        sv, tv = self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_scene("exp", "main", scene_uid, sv, tv,
                                reason="nothing to move")
        self.assertEqual(self.fx.versions(), (sv, tv))


class CherryPickLedgerTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def _seed_refs(self, a):
        # Fork materialization remaps IDs, but stable identity remains.
        for branch, entity_uid, event_uid in (
            ("exp", "ent-exp", "evt-exp"),
            ("main", "ent-main", "evt-main"),
        ):
            a.db.exec(
                "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                "VALUES (?,?,?,?)", (entity_uid, branch, "character", "mira"))
            a.db.exec(
                "INSERT INTO events(event_uid,branch_uid,seq,actors,action,outcome,consequence,"
                "priority,content_hash,lifecycle_state) "
                "VALUES (?,?,41,'[]','opens door','door opens','none','P2','event-hash','active')",
                (event_uid, branch))

    def _ledger_row(self, branch, record_uid, key, entity=None, ref_event=None):
        self.fx.adapter.db.exec(
            "INSERT INTO ledger (record_uid,branch_uid,entity_uid,idempotency_key,"
            "rec_type,field_path,scope,ref_event_uid,cause,certainty,assertion_status,"
            "lifecycle_state,known_by,content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record_uid, branch, entity, key, "character", "character.name",
             "immutable", ref_event, "cause-" + record_uid, "certain",
             "active", "active", "[]", "hash-" + record_uid))

    def test_transitive_component_cycle_diamond_and_reference_remapping(self):
        a = self.fx.adapter
        self._seed_refs(a)
        for uid in ("a", "b", "c", "d"):
            self._ledger_row("exp", "rec-" + uid, "exp|" + uid,
                             "ent-exp", "evt-exp")
        # Diamond plus a cycle; closure must include all four rows and each
        # dependency edge exactly once.
        edges = (("rec-a","rec-b"),("rec-a","rec-c"),
                 ("rec-b","rec-d"),("rec-c","rec-d"),("rec-d","rec-a"))
        for parent, child in edges:
            a.db.exec("INSERT INTO record_deps VALUES (?,?)", (parent, child))
        sv, tv = self.fx.versions()
        result = a.cherry_pick_ledger_record(
            "exp","main","rec-a",sv,tv,reason="preserve connected canon facts")
        self.assertEqual(result["records_moved"],4)
        self.assertEqual(result["dependencies_moved"],5)
        self.assertFalse(result["reused"])
        self.assertEqual(self.fx.versions(), (sv,tv+1))
        mapping = {r["record_uid"]:r for r in a.db.query(
            "SELECT record_uid,entity_uid,ref_event_uid,idempotency_key "
            "FROM ledger WHERE branch_uid='main' AND idempotency_key LIKE 'main|cherrypick|%'")}
        self.assertEqual(len(mapping),4)
        self.assertTrue(all(r["entity_uid"]=="ent-main" for r in mapping.values()))
        self.assertTrue(all(r["ref_event_uid"]=="evt-main" for r in mapping.values()))
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM record_deps d JOIN ledger p "
            "ON p.record_uid=d.parent_record_uid WHERE p.branch_uid='main'")[0]["n"],5)
        audit=a.db.query("SELECT reason,target_record_map FROM cherry_pick_ledger_audit "
                         "WHERE source_branch_uid='exp' AND target_branch_uid='main' "
                         "AND source_record_uid='rec-a'")
        self.assertEqual(audit[0]["reason"],"preserve connected canon facts")
        self.assertEqual(len(__import__("json").loads(audit[0]["target_record_map"])),4)
        self.assertEqual(a.db.query(
            "SELECT branch_uid FROM ledger WHERE record_uid='rec-a'")[0]["branch_uid"],"exp")

    def test_concurrent_ledger_cherry_pick_has_one_winner_and_one_audit(self):
        a = self.fx.adapter
        self._seed_refs(a)
        self._ledger_row("exp", "rec-race", "exp|race", "ent-exp", "evt-exp")
        second = Adapter(self.fx.path, REGISTRY)
        self.addCleanup(second.close)

        source_version, target_version = self.fx.versions()
        self.assertEqual(second.get_state_version("exp"), source_version)
        self.assertEqual(second.get_state_version("main"), target_version)
        barrier = __import__("threading").Barrier(2)
        outcomes = []
        errors = []
        lock = __import__("threading").Lock()

        def worker(adapter, reason):
            try:
                barrier.wait(timeout=5)
                result = adapter.cherry_pick_ledger_record(
                    "exp", "main", "rec-race", source_version, target_version,
                    reason=reason)
                outcome = ("committed", result)
            except VersionConflict:
                outcome = ("conflict", None)
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))
                return
            with lock:
                outcomes.append(outcome)

        threads = [
            __import__("threading").Thread(target=worker, args=(a, "race-a")),
            __import__("threading").Thread(target=worker, args=(second, "race-b")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
            self.assertFalse(thread.is_alive(), "cherry-pick worker did not finish")

        self.assertEqual(errors, [])
        self.assertCountEqual([item[0] for item in outcomes],
                              ["committed", "conflict"])
        self.assertEqual(self.fx.versions(), (source_version, target_version + 1))
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='main' "
            "AND idempotency_key='main|cherrypick|rec-race'")[0]["n"], 1)
        audit = a.db.query(
            "SELECT reason,target_record_uid FROM cherry_pick_ledger_audit "
            "WHERE source_branch_uid='exp' AND target_branch_uid='main' "
            "AND source_record_uid='rec-race'")
        self.assertEqual(len(audit), 1)
        committed = next(item[1] for item in outcomes if item[0] == "committed")
        self.assertEqual(audit[0]["target_record_uid"], committed["record_uid"])

    def test_idempotent_retry_reuses_mapping_without_second_write(self):
        a=self.fx.adapter
        self._seed_refs(a)
        self._ledger_row("exp","rec-once","exp|once","ent-exp","evt-exp")
        sv,tv=self.fx.versions()
        first=a.cherry_pick_ledger_record("exp","main","rec-once",sv,tv,reason="first reason")
        sv2,tv2=self.fx.versions()
        second=a.cherry_pick_ledger_record("exp","main","rec-once",sv2,tv2,reason="retry reason")
        self.assertTrue(second["reused"])
        self.assertEqual(first["record_uid"],second["record_uid"])
        self.assertEqual(self.fx.versions(),(sv2,tv2))
        audit=a.db.query("SELECT reason FROM cherry_pick_ledger_audit")
        self.assertEqual(len(audit),1)
        self.assertEqual(audit[0]["reason"],"first reason")

    def test_missing_target_entity_or_event_refuses_atomically(self):
        a=self.fx.adapter
        a.db.exec("INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                  "VALUES ('ent-source-only','exp','character','orphan')")
        self._ledger_row("exp","rec-missing","exp|missing","ent-source-only")
        sv,tv=self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_ledger_record("exp","main","rec-missing",sv,tv,reason="missing entity")
        self.assertEqual(self.fx.versions(),(sv,tv))
        self.assertEqual(a.db.query("SELECT 1 FROM cherry_pick_ledger_audit"),[])
        self.assertEqual(a.db.query("SELECT 1 FROM ledger WHERE branch_uid='main'"),[])

        # Entity counterpart exists, but no target Event with matching
        # sequence and content hash: no partial Ledger rows or audit.
        a.db.exec("INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                  "VALUES ('ent-main-orphan','main','character','orphan')")
        a.db.exec("INSERT INTO events(event_uid,branch_uid,seq,actors,action,outcome,consequence,"
                  "priority,content_hash,lifecycle_state) "
                  "VALUES ('evt-source-only','exp',99,'[]','x','y','z','P2','only-source','active')")
        self._ledger_row("exp","rec-event-missing","exp|event-missing",
                         "ent-source-only","evt-source-only")
        sv,tv=self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_ledger_record("exp","main","rec-event-missing",sv,tv,reason="missing event")
        self.assertEqual(self.fx.versions(),(sv,tv))
        self.assertEqual(a.db.query("SELECT 1 FROM cherry_pick_ledger_audit"),[])
        self.assertEqual(a.db.query("SELECT 1 FROM ledger WHERE branch_uid='main'"),[])

    def test_matching_target_row_is_reused_but_conflicting_content_is_not(self):
        a=self.fx.adapter
        self._seed_refs(a)
        self._ledger_row("exp","rec-reuse","exp|reuse","ent-exp","evt-exp")
        # An equivalent row created by an earlier/manual import can be
        # safely adopted only when every non-remapped field and both
        # stable references match exactly.
        self._ledger_row("main","rec-existing","main|cherrypick|rec-reuse",
                         "ent-main","evt-main")
        # Make the imported target row genuinely equivalent to the source
        # record. The technical record_uid differs by design, but content
        # fields and remapped references must match exactly for safe reuse.
        a.db.exec(
            "UPDATE ledger SET cause='cause-rec-reuse',content_hash='hash-rec-reuse' "
            "WHERE record_uid='rec-existing' AND branch_uid='main'")
        sv,tv=self.fx.versions()
        result=a.cherry_pick_ledger_record("exp","main","rec-reuse",sv,tv,
                                            reason="reuse verified target")
        self.assertEqual(result["record_uid"],"rec-existing")
        self.assertEqual(result["records_reused"],1)
        self.assertEqual(result["records_moved"],1)
        self.assertEqual(self.fx.versions(),(sv,tv+1))
        self.assertEqual(a.db.query("SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='main'")[0]["n"],1)

    def test_cross_branch_dependency_and_unaudited_key_conflict_refuse(self):
        a=self.fx.adapter
        self._ledger_row("exp","rec-cross","exp|cross")
        self._ledger_row("main","rec-foreign","main|foreign")
        a.db.exec("INSERT INTO record_deps VALUES ('rec-cross','rec-foreign')")
        sv,tv=self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_ledger_record("exp","main","rec-cross",sv,tv,reason="cross branch")
        self.assertEqual(self.fx.versions(),(sv,tv))
        self.assertEqual(a.db.query("SELECT 1 FROM cherry_pick_ledger_audit"),[])

        a.db.exec("DELETE FROM record_deps WHERE parent_record_uid='rec-cross'")
        a.db.exec("INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,"
                  "scope,cause,certainty,content_hash) VALUES "
                  "('rec-conflict','main','main|cherrypick|rec-cross','character',"
                  "'character.name','immutable','conflict','certain','different')")
        sv,tv=self.fx.versions()
        with self.assertRaises(StorageError):
            a.cherry_pick_ledger_record("exp","main","rec-cross",sv,tv,reason="conflict")
        self.assertEqual(self.fx.versions(),(sv,tv))
        self.assertEqual(a.db.query("SELECT 1 FROM cherry_pick_ledger_audit"),[])

    def test_audit_is_append_only(self):
        a=self.fx.adapter
        self._seed_refs(a)
        self._ledger_row("exp","rec-audit","exp|audit","ent-exp","evt-exp")
        sv,tv=self.fx.versions()
        a.cherry_pick_ledger_record("exp","main","rec-audit",sv,tv,reason="audit proof")
        with self.assertRaises(Exception):
            a.db.exec("UPDATE cherry_pick_ledger_audit SET reason='tampered'")
        with self.assertRaises(Exception):
            a.db.exec("DELETE FROM cherry_pick_ledger_audit")


class CherryPickHttpTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()
        import threading
        from novelforge_runtime.web import create_server

        class _Client:
            provider_name = "mock-provider"

            def health(self):
                return {"model": "mock"}

            def chat(self, messages, model=None, profile=None, **kwargs):
                return "Mock prose."

        class _Runtime:
            def __init__(self):
                self.client = _Client()
                self.model = "mock-model"
                self.profile_name = "custom"

            def cancel_generation(self, request_uid):
                return False

        self.server = create_server(self.fx.adapter, _Runtime(), port=0)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.fx.close()

    def _post(self, payload, expect_error=False):
        import json
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        req = Request(self.base + "/api/branches/cherry-pick",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            if expect_error:
                return exc.code, json.loads(
                    exc.read().decode("utf-8", errors="replace") or "{}")
            raise

    def test_http_accepted_draft_and_rolling_backup_gate(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        draft = self.fx.accept("exp", "scene", scene_uid, "HTTP body.")
        sv, tv = self.fx.versions()
        status, data = self._post({
            "source_branch_uid": "exp", "target_branch_uid": "main",
            "kind": "accepted_draft", "object_type": "scene",
            "object_uid": scene_uid, "draft_uid": draft["draft_uid"],
            "source_version": sv, "target_version": tv,
            "reason": "http cherry-pick"})
        self.assertEqual(status, 200)
        self.assertEqual(data["source_version"], sv)
        self.assertGreater(data["target_version"], tv)
        # The destructive gate created a rolling snapshot beside the DB.
        from novelforge_runtime.rolling_backup import (
            backups_dir, list_snapshots)
        snapshots = list_snapshots(backups_dir(self.fx.path))
        self.assertTrue(any("cherry_pick" in p.name for p in snapshots))

    def test_http_validation(self):
        status, _ = self._post({"kind": "accepted_draft"}, expect_error=True)
        self.assertEqual(status, 400)
        status, _ = self._post({
            "source_branch_uid": "exp", "target_branch_uid": "main",
            "kind": "bogus", "source_version": 0, "target_version": 0,
            "reason": "x"}, expect_error=True)
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
