"""Durable Summary queue schema and integration tests for Adapter 0.1.27."""
import hashlib
import json
import sqlite3
from copy import deepcopy
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novelforge_adapter import Adapter, SCHEMA_VERSION, StorageError, VersionConflict

REGISTRY = {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{"item.owner":"mutable"}}


class SummaryQueueTests(unittest.TestCase):
    def setUp(self):
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        self.path = f.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("b1", "story1", "chat1")
        db = self.adapter.db
        db.exec("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)", ("p1","story1","Project","","{}",1,1))
        db.exec("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)", ("book1","p1",None,"Book",0,"planned","{}",1,1))
        db.exec("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("ch1","book1",None,1,0,"Chapter","planned",None,None,None,"{}",1,1))
        db.exec("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                ("sc1","ch1",1,0,"Scene","planned",None,None,None,"{}",1,1))
        db.commit()
        from novelforge_adapter.placement_backfill import initialize_branch_placements
        initialize_branch_placements(db, "b1")
        db.commit()
        # Tests model an explicit host/author decision for each accepted source.
        original_accept = self.adapter.accept_draft
        def accept_with_policy(branch_uid, object_type, object_uid, draft_uid, expected_version, *args, **kwargs):
            result = original_accept(branch_uid, object_type, object_uid, draft_uid,
                                     expected_version, *args, **kwargs)
            kind = "scene_draft" if object_type == "scene" else "chapter_draft"
            policy = self.adapter.inspect_source_policy(branch_uid, kind, draft_uid)
            self.adapter.set_source_policy(
                branch_uid, kind, draft_uid, visibility="character",
                epistemic_role="character_belief", known_by=["pov"], actor="test-fixture",
                expected_revision=0, expected_source_hash=policy["source_hash"])
            return result
        self.adapter.accept_draft = accept_with_policy
        original_getter = self.adapter.get_summary_projection
        def get_projection_for_test(*args, **kwargs):
            kwargs.setdefault("pov_char", "pov")
            kwargs.setdefault("participants", ["pov"])
            return original_getter(*args, **kwargs)
        self.adapter.get_summary_projection = get_projection_for_test

    def tearDown(self):
        self.adapter.close()
        for suffix in ("","-wal","-shm"):
            try: os.unlink(self.path+suffix)
            except OSError: pass

    def add_raw_scene(self, scene_uid, title, order_index):
        self.adapter.db.exec(
            "INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (scene_uid, "ch1", order_index + 1, order_index, title,
             "planned", None, None, None, "{}", 1, 1))
        from novelforge_adapter.placement_backfill import insert_scene_placements_all_branches
        insert_scene_placements_all_branches(
            self.adapter.db, scene_uid, "ch1", updated_at=1)
        self.adapter.db.commit()

    def accepted_scene(self, content):
        d = self.adapter.create_draft("b1","scene","sc1",content,self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1","scene","sc1",d["draft_uid"],self.adapter.get_state_version("b1"))
        return d

    def test_child_summary_update_invalidates_parent_but_identical_write_does_not(self):
        scene = self.accepted_scene("Original scene.")
        chapter = self.adapter.create_draft("b1", "chapter", "ch1", "Chapter prose",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"))
        def put(kind, target, draft, text, generator="1"):
            return self.adapter.put_summary_projection("b1", kind, target, "detailed",
                draft["draft_uid"], draft["content_hash"], self.adapter.get_state_version("b1"),
                text, generator_version=generator)["summary_uid"]
        child = put("scene", "sc1", scene, "Original summary")
        parent = put("chapter", "ch1", chapter, "Parent summary")
        self.adapter.link_summary_lineage(parent, child)
        def status(uid):
            return self.adapter.db.query("SELECT status FROM memory_summaries WHERE summary_uid=?", (uid,))[0]["status"]
        self.assertEqual(put("scene", "sc1", scene, "Original summary"), child)
        self.assertEqual(status(parent), "ready")
        self.adapter.db.exec("CREATE TRIGGER fail_ancestor BEFORE UPDATE OF status ON memory_summaries WHEN OLD.summary_uid='%s' AND NEW.status='stale' BEGIN SELECT RAISE(ABORT,'injected'); END" % parent)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                put("scene", "sc1", scene, "Changed summary")
            self.assertEqual(status(parent), "ready")
            self.assertEqual(self.adapter.db.query("SELECT summary_text FROM memory_summaries WHERE summary_uid=?", (child,))[0]["summary_text"], "Original summary")
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_ancestor")
        self.assertEqual(put("scene", "sc1", scene, "Changed summary"), child)
        self.assertEqual(status(child), "ready")
        self.assertEqual(status(parent), "stale")

    def test_link_rejects_scene_summary_from_replaced_accepted_draft(self):
        scene = self.accepted_scene("Original scene")
        chapter = self.adapter.create_draft("b1", "chapter", "ch1", "Chapter prose",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"))
        def put(kind, target, draft):
            return self.adapter.put_summary_projection("b1", kind, target, "detailed",
                draft["draft_uid"], draft["content_hash"],
                self.adapter.get_state_version("b1"), "Summary")["summary_uid"]
        child = put("scene", "sc1", scene)
        parent = put("chapter", "ch1", chapter)
        self.accepted_scene("Replacement scene")
        with self.assertRaises(VersionConflict):
            self.adapter.link_summary_lineage(parent, child)
        links = self.adapter.db.query("SELECT * FROM memory_summary_lineage WHERE parent_summary_uid=? AND child_summary_uid=?", (parent, child))
        self.assertEqual(len(links), 0)

    def test_summary_invalidation_child_and_parent_roll_back_together(self):
        scene = self.accepted_scene("Original scene.")
        chapter = self.adapter.create_draft(
            "b1", "chapter", "ch1", "Original chapter.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"))
        def put(kind, target, draft, text):
            return self.adapter.put_summary_projection(
                "b1", kind, target, "detailed", draft["draft_uid"],
                draft["content_hash"], self.adapter.get_state_version("b1"), text)["summary_uid"]
        child = put("scene", "sc1", scene, "Scene summary.")
        parent = put("chapter", "ch1", chapter, "Chapter summary.")
        self.adapter.link_summary_lineage(parent, child)
        replacement = self.adapter.create_draft(
            "b1", "scene", "sc1", "Replacement scene.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc1", replacement["draft_uid"],
            self.adapter.get_state_version("b1"))
        def statuses():
            return {row["summary_uid"]: row["status"] for row in self.adapter.db.query(
                "SELECT summary_uid,status FROM memory_summaries WHERE summary_uid IN (?,?)",
                (child, parent))}
        self.assertEqual(statuses(), {child: "ready", parent: "ready"})
        self.adapter.db.exec(
            "CREATE TRIGGER test_fail_parent BEFORE UPDATE OF status ON memory_summaries "
            "WHEN OLD.summary_uid='%s' AND NEW.status='stale' "
            "BEGIN SELECT RAISE(ABORT,'injected parent failure'); END" % parent)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed")
            self.assertEqual(statuses(), {child: "ready", parent: "ready"})
        finally:
            self.adapter.db.exec("DROP TRIGGER test_fail_parent")
        self.assertEqual(self.adapter.get_summary_projection(
            "b1", "scene", "sc1", "detailed"), [])
        self.assertEqual(statuses(), {child: "stale", parent: "stale"})

    def test_scene_summary_survives_unrelated_candidate_version_advance(self):
        draft = self.accepted_scene("Accepted source remains unchanged.")
        version = self.adapter.get_state_version("b1")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc1", draft["draft_uid"], version)
        task = self.adapter.claim_memory_task()
        candidate = self.adapter.create_draft(
            "b1", "scene", "sc1", "Unaccepted candidate.", version)
        self.assertNotEqual(candidate["draft_uid"], draft["draft_uid"])
        self.assertGreater(self.adapter.get_state_version("b1"), version)
        result = {"summary_kind":"detailed", "summary_text":"Accepted source summary.",
                  "source_draft_uid":draft["draft_uid"],
                  "source_content_hash":draft["content_hash"]}
        done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.adapter.get_summary_projection(
            "b1", "scene", "sc1", "detailed")[0]["source_draft_uid"], draft["draft_uid"])
        self.assertEqual(self.adapter.get_summary_projection(
            "b1", "scene", "sc1", "detailed")[0]["source_state_version"],
            self.adapter.get_state_version("b1"))
        self.assertEqual(self.adapter.db.query(
            "SELECT source_state_version FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]["source_state_version"], version)

    def test_chapter_synopsis_survives_unrelated_candidate_version_advance(self):
        version, queued, task = self._synopsis_task()
        original = self._synopsis_result(task)
        candidate = self.adapter.create_draft(
            "b1", "scene", "sc1", "Unaccepted candidate.", version)
        self.assertGreater(self.adapter.get_state_version("b1"), version)
        self.assertNotEqual(candidate["draft_uid"],
                            task["input_payload"]["manifest"]["scenes"][0]["draft_uid"])
        done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], original)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.adapter.get_current_chapter_llm_synopsis(queued["task_uid"]), original)

    def test_wal_prepared_version_mismatch_is_manual_and_idempotent(self):
        draft = self.accepted_scene("Recovery source.")
        version = self.adapter.get_state_version("b1")
        txid = "test-prepared-recovery-fence"
        self.adapter._wal(txid, "prepared", "b1",
                          {"staged": {}, "pre_image": {}, "expected_version": version})
        self.adapter.db.commit()
        self.adapter.create_draft("b1", "scene", "sc1", "Later candidate.", version)
        current = self.adapter.get_state_version("b1")
        self.adapter._recover_on_startup()
        self.assertEqual(self.adapter._tx_last_state(txid), "needs_manual")
        self.assertEqual(self.adapter.get_state_version("b1"), current)
        self.assertFalse(self.adapter.db.conn.in_transaction)
        count = len(self.adapter.db.query("SELECT seq FROM wal WHERE txid=?", (txid,)))
        self.adapter._recover_on_startup()
        self.assertEqual(len(self.adapter.db.query("SELECT seq FROM wal WHERE txid=?", (txid,))), count)

    def test_wal_multiple_prepared_recoveries_close_each_transaction(self):
        version = self.adapter.get_state_version("b1")
        txids = ("test-prepared-finalize-a", "test-prepared-finalize-b")
        for txid in txids:
            self.adapter._wal(txid, "prepared", "b1",
                              {"staged": {}, "pre_image": {}, "expected_version": version})
        self.adapter.db.commit()
        self.adapter._recover_on_startup()
        for txid in txids:
            self.assertEqual(self.adapter._tx_last_state(txid), "rolled_back")
        self.assertFalse(self.adapter.db.conn.in_transaction)
        counts = [len(self.adapter.db.query("SELECT seq FROM wal WHERE txid=?", (t,)))
                  for t in txids]
        self.adapter._recover_on_startup()
        self.assertEqual(counts, [len(self.adapter.db.query(
            "SELECT seq FROM wal WHERE txid=?", (t,))) for t in txids])
        self.adapter.create_draft("b1", "scene", "sc1", "Post recovery write.", version)
        self.assertFalse(self.adapter.db.conn.in_transaction)

    def test_schema_027_and_atomic_summary_completion(self):
        self.assertGreaterEqual(tuple(map(int, SCHEMA_VERSION.split("."))), (0, 2, 0))
        draft = self.accepted_scene("The traveler enters the old observatory and discovers a hidden map.")
        queued = self.adapter.enqueue_summary_generation("b1","scene","sc1",draft["draft_uid"],
            self.adapter.get_state_version("b1"),summary_kind="one_line")
        self.assertTrue(queued["created"])
        again = self.adapter.enqueue_summary_generation("b1","scene","sc1",draft["draft_uid"],
            self.adapter.get_state_version("b1"),summary_kind="one_line")
        self.assertFalse(again["created"])
        self.assertEqual(queued["task_uid"],again["task_uid"])
        row = self.adapter.db.query("SELECT task_type,source_message_uid,source_swipe_uid,source_revision FROM memory_outbox WHERE task_uid=?",
                                    (queued["task_uid"],))[0]
        self.assertEqual(row["task_type"],"generate_summary")
        self.assertIsNone(row["source_message_uid"])
        self.assertIsNone(row["source_swipe_uid"])
        self.assertIsNone(row["source_revision"])
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"],queued["task_uid"])
        result = {"summary_kind":"one_line","summary_text":"A traveler finds a hidden map in an old observatory.",
                  "source_draft_uid":draft["draft_uid"],"source_content_hash":draft["content_hash"]}
        done = self.adapter.complete_memory_task(task["task_uid"],task["lease_token"],result)
        self.assertEqual(done["status"],"completed")
        projection = self.adapter.get_summary_projection("b1","scene","sc1","one_line")
        self.assertEqual(len(projection),1)
        self.assertEqual(projection[0]["summary_text"],result["summary_text"])
        state = self.adapter.db.query("SELECT status FROM memory_outbox WHERE task_uid=?",(task["task_uid"],))[0]
        self.assertEqual(state["status"],"completed")

    def test_schema_027_rollup_task_has_manifest_identity_not_single_draft_identity(self):
        self.assertGreaterEqual(tuple(map(int, SCHEMA_VERSION.split("."))), (0, 2, 0))
        columns = {row["name"]: row for row in self.adapter.db.query("PRAGMA table_info(memory_outbox)")}
        self.assertEqual(columns["source_draft_uid"]["notnull"], 0)
        self.assertEqual(columns["source_draft_hash"]["notnull"], 0)
        scenes = []
        for index, uid in enumerate(("sc1", "sc2")):
            scenes.append({
                "scene_uid": uid, "order_index": index, "draft_uid": "draft-" + uid,
                "draft_hash": ("a" if index == 0 else "b") * 64,
                "summary_uid": "summary-" + uid, "summary_hash": ("c" if index == 0 else "d") * 64,
                "summary_kind": "detailed", "summary_source_draft_uid": "draft-" + uid,
                "summary_source_content_hash": ("a" if index == 0 else "b") * 64})
        manifest = {"manifest_version": 2, "policy": "scene_summary_rollup",
            "branch_uid": "b1", "chapter_uid": "ch1",
            "source_state_version": self.adapter.get_state_version("b1"),
            "summary_kind": "detailed", "scenes": scenes}
        manifest_hash = hashlib.sha256(self.adapter._memory_json_bytes(manifest)).hexdigest()
        payload = {"manifest": manifest, "manifest_hash": manifest_hash,
            "source_content": "## Scene sc1\\nFirst summary.\\n\\n## Scene sc2\\nSecond summary.",
            "mode": "scene_summary_rollup", "model_call_required": True,
            "chapter_projection_created": False}
        encoded = self.adapter._memory_json_bytes(payload)
        columns_sql = ("task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,"
            "source_swipe_uid,source_revision,source_content_hash,source_state_version,task_type,"
            "task_schema_version,result_schema_version,target_type,target_uid,source_draft_uid,"
            "source_draft_hash,profile_id,profile_version,idempotency_key,input_payload,input_hash,"
            "status,attempts,max_attempts,available_at,created_at,updated_at")
        values = ("rollup-task-shape", None, "", "b1", None, None, None, manifest_hash,
            self.adapter.get_state_version("b1"), "generate_chapter_summary_rollup", 1, 1,
            "chapter", "ch1", None, None, "summary", "1", "c" * 64,
            encoded.decode("utf-8"), hashlib.sha256(encoded).hexdigest(), "pending", 0, 5, 0, 1, 1)
        placeholders = ",".join("?" for _ in values)
        self.adapter.db.exec("INSERT INTO memory_outbox (" + columns_sql + ") VALUES (" + placeholders + ")", values)
        self.adapter.db.exec("DELETE FROM memory_outbox WHERE task_uid='rollup-task-shape'")
        self.adapter.db.commit()
        bad = dict(payload)
        bad["manifest"] = dict(manifest, chapter_uid="other-chapter")
        bad_encoded = self.adapter._memory_json_bytes(bad)
        with self.assertRaises(Exception):
            self.adapter.db.exec("INSERT INTO memory_outbox (" + columns_sql + ") VALUES (" + placeholders + ")",
                ("bad-rollup", None, "", "b1", None, None, None, manifest_hash,
                 self.adapter.get_state_version("b1"), "generate_chapter_summary_rollup", 1, 1,
                 "chapter", "ch1", None, None, "summary", "1", "d" * 64,
                 bad_encoded.decode("utf-8"), hashlib.sha256(bad_encoded).hexdigest(),
                 "pending", 0, 5, 0, 1, 1))

    def test_accepted_pointer_change_fences_leased_result(self):
        draft = self.accepted_scene("First accepted scene text.")
        queued = self.adapter.enqueue_summary_generation("b1","scene","sc1",draft["draft_uid"],
            self.adapter.get_state_version("b1"),summary_kind="detailed")
        task = self.adapter.claim_memory_task()
        replacement = self.adapter.create_draft("b1","scene","sc1","Replacement accepted scene text.",
                                                 self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1","scene","sc1",replacement["draft_uid"],self.adapter.get_state_version("b1"))
        state = self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "cancelled")
        self.assertIsNone(state["lease_token"])
        self.assertIsNone(state["lease_expires_at"])
        result = {"summary_kind":"detailed","summary_text":"Stale summary must not persist.",
                  "source_draft_uid":draft["draft_uid"],"source_content_hash":draft["content_hash"]}
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(task["task_uid"],task["lease_token"],result)
        self.assertEqual(self.adapter.get_summary_projection("b1","scene","sc1","detailed"),[])

    def test_summary_input_rejects_rehashed_foreign_identity_and_content(self):
        import hashlib
        import json
        draft = self.accepted_scene("Immutable source for envelope validation.")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc1", draft["draft_uid"],
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        task = dict(self.adapter.db.query(
            "SELECT * FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0])
        original = json.loads(task["input_payload"])
        self.assertEqual(self.adapter._validated_queue_input(task), original)
        for key, value in (("target_uid", "foreign-scene"),
                           ("source_draft_uid", "foreign-draft"),
                           ("source_content", "foreign content"),
                           ("profile_version", "foreign-profile")):
            with self.subTest(key=key):
                payload = dict(original)
                payload[key] = value
                raw = self.adapter._memory_json_bytes(payload)
                changed = dict(task, input_payload=raw.decode("utf-8"),
                               input_hash=hashlib.sha256(raw).hexdigest())
                with self.assertRaises(ValueError):
                    self.adapter._validated_queue_input(changed)
        self.assertEqual(self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed"), [])

    def test_summary_projection_and_task_completion_roll_back_together(self):
        draft = self.accepted_scene("A scene whose summary transaction must roll back.")
        queued = self.adapter.enqueue_summary_generation("b1","scene","sc1",draft["draft_uid"],
            self.adapter.get_state_version("b1"),summary_kind="detailed")
        task = self.adapter.claim_memory_task()
        self.adapter.db.exec("CREATE TRIGGER reject_summary BEFORE INSERT ON memory_summaries BEGIN SELECT RAISE(ABORT,'forced summary failure'); END")
        result = {"summary_kind":"detailed","summary_text":"A detailed summary.",
                  "source_draft_uid":draft["draft_uid"],"source_content_hash":draft["content_hash"]}
        with self.assertRaises(Exception):
            self.adapter.complete_memory_task(task["task_uid"],task["lease_token"],result)
        state = self.adapter.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",(queued["task_uid"],))[0]
        self.assertEqual(state["status"],"leased")
        self.assertEqual(state["lease_token"],task["lease_token"])
        self.assertEqual(self.adapter.get_summary_projection("b1","scene","sc1","detailed"),[])


    def test_two_workers_cannot_complete_the_same_summary_lease(self):
        draft = self.accepted_scene("Two workers race to summarize one accepted scene.")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc1", draft["draft_uid"],
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        task = self.adapter.claim_memory_task()
        second = Adapter(self.path, REGISTRY)
        barrier = threading.Barrier(2)
        outcomes = []
        lock = threading.Lock()
        result = {"summary_kind": "detailed",
                  "summary_text": "A single durable summary wins the race.",
                  "source_draft_uid": draft["draft_uid"],
                  "source_content_hash": draft["content_hash"]}

        def complete(adapter):
            barrier.wait()
            try:
                value = adapter.complete_memory_task(
                    task["task_uid"], task["lease_token"], result)
                outcome = ("completed", value["status"])
            except VersionConflict:
                outcome = ("conflict", None)
            with lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=complete, args=(self.adapter,)),
            threading.Thread(target=complete, args=(second,)),
        ]
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
            self.assertEqual(sum(kind == "completed" for kind, _ in outcomes), 1)
            self.assertEqual(sum(kind == "conflict" for kind, _ in outcomes), 1)
            rows = self.adapter.db.query(
                "SELECT status FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))
            self.assertEqual(rows[0]["status"], "completed")
            projections = self.adapter.get_summary_projection(
                "b1", "scene", "sc1", "detailed")
            self.assertEqual(len(projections), 1)
            self.assertEqual(projections[0]["summary_text"], result["summary_text"])
        finally:
            second.close()


    def test_chapter_manifest_is_deterministic_and_tracks_all_accepted_scenes(self):
        first = self.accepted_scene("First scene: the traveler enters the observatory.")
        # Add a second scene at the end of the same chapter before creating its Draft.
        self.add_raw_scene("sc2", "Second Scene", 1)
        second = self.adapter.create_draft(
            "b1", "scene", "sc2", "Second scene: the map reveals a hidden route.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc2", second["draft_uid"],
            self.adapter.get_state_version("b1"))
        version = self.adapter.get_state_version("b1")
        manifest = self.adapter.build_chapter_summary_manifest("b1", "ch1", version)
        again = self.adapter.build_chapter_summary_manifest("b1", "ch1", version)
        self.assertEqual(manifest, again)
        self.assertEqual([x["scene_uid"] for x in manifest["manifest"]["scenes"]], ["sc1", "sc2"])
        self.assertEqual(manifest["manifest"]["scenes"][0]["draft_uid"], first["draft_uid"])
        self.assertEqual(manifest["manifest"]["scenes"][1]["draft_uid"], second["draft_uid"])
        self.assertEqual(
            manifest["manifest_hash"],
            hashlib.sha256(self.adapter._memory_json_bytes(manifest["manifest"])).hexdigest())
        self.assertIn("First scene", manifest["source_content"])
        self.assertIn("Second scene", manifest["source_content"])

    def _add_second_accepted_scene(self):
        self.add_raw_scene("sc2", "Second Scene", 1)
        draft = self.adapter.create_draft(
            "b1", "scene", "sc2", "Second scene accepted prose.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc2", draft["draft_uid"],
            self.adapter.get_state_version("b1"))
        return draft

    def _put_scene_summary(self, scene_uid, draft, summary_text, kind="detailed"):
        return self.adapter.put_summary_projection(
            "b1", "scene", scene_uid, kind, draft["draft_uid"],
            draft["content_hash"], self.adapter.get_state_version("b1"),
            summary_text, reconcile_rollup=False)

    def test_rollup_readiness_waits_without_exposing_partial_sources(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        version = self.adapter.get_state_version("b1")
        result = self.adapter.inspect_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(result, {"status": "waiting_for_sources",
            "reason": "scene_summary_not_ready", "scene_uid": "sc2", "snapshot": None})
        self.assertFalse(self.adapter.db.conn.in_transaction)
        self.assertEqual(self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])
        self._put_scene_summary("sc2", second, "Second summary.")
        result = self.adapter.inspect_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["snapshot"]["mode"], "scene_summary_rollup")
        self.assertFalse(result["snapshot"]["model_call_required"])
        self.assertFalse(result["snapshot"]["chapter_projection_created"])
        self.assertEqual(self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])

    def test_rollup_readiness_does_not_mask_version_or_integrity_errors(self):
        draft = self.accepted_scene("Accepted prose.")
        self._put_scene_summary("sc1", draft, "Summary.")
        version = self.adapter.get_state_version("b1")
        with self.assertRaises(VersionConflict):
            self.adapter.inspect_chapter_scene_summary_rollup("b1", "ch1", version + 1)
        snapshot = self.adapter.inspect_chapter_scene_summary_rollup(
            "b1", "ch1", version)["snapshot"]
        self.assertTrue(self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot))
        # The database must reject mutation of accepted Draft content. Do not
        # disable the immutability trigger merely to manufacture corrupt data.
        with self.assertRaisesRegex(sqlite3.IntegrityError, "scene draft version content is immutable"):
            self.adapter.db.exec("UPDATE writing_scene_drafts SET content_hash=? WHERE draft_uid=?",
                                 ("0" * 64, draft["draft_uid"]))
        self.adapter.db.commit()
        # Independently verify that a forged manifest cannot pass validation.
        forged = deepcopy(snapshot)
        forged["manifest"]["scenes"][0]["draft_hash"] = "0" * 64
        with self.assertRaisesRegex(StorageError, "manifest hash mismatch"):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(forged)
        self.assertFalse(self.adapter.db.conn.in_transaction)
        self.assertTrue(self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot))

    def test_chapter_scene_summary_rollup_pins_current_projections_in_scene_order(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "The traveler enters the observatory.")
        self._put_scene_summary("sc2", second, "The map reveals a hidden route.")
        version = self.adapter.get_state_version("b1")
        manifest = self.adapter.build_chapter_scene_summary_rollup_manifest("b1", "ch1", version)
        again = self.adapter.build_chapter_scene_summary_rollup_manifest("b1", "ch1", version)
        self.assertEqual(manifest, again)
        self.assertEqual(manifest["mode"], "scene_summary_rollup")
        self.assertFalse(manifest["model_call_required"])
        self.assertFalse(manifest["chapter_projection_created"])
        self.assertEqual([x["scene_uid"] for x in manifest["manifest"]["scenes"]], ["sc1", "sc2"])
        self.assertEqual(
            [x["summary_uid"] for x in manifest["manifest"]["scenes"]],
            [self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed")[0]["summary_uid"],
             self.adapter.get_summary_projection("b1", "scene", "sc2", "detailed")[0]["summary_uid"]])
        self.assertIn("The traveler enters", manifest["source_content"])
        self.assertIn("The map reveals", manifest["source_content"])
        self.assertIn("\n\n## Scene sc2\n", manifest["source_content"])
        self.assertNotIn("\\n", manifest["source_content"])

    def test_rollup_manifest_read_only_transaction_leaves_no_chapter_writes(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        self._put_scene_summary("sc2", second, "Second summary.")
        version = self.adapter.get_state_version("b1")
        conn = self.adapter.db.conn
        before_changes = conn.total_changes
        statements = []
        conn.set_trace_callback(statements.append)
        try:
            first_snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
                "b1", "ch1", version)
            second_snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
                "b1", "ch1", version)
        finally:
            conn.set_trace_callback(None)
        self.assertEqual(first_snapshot, second_snapshot)
        self.assertEqual(conn.total_changes, before_changes)
        self.assertFalse(conn.in_transaction)
        self.assertEqual(self.adapter.db.query("PRAGMA query_only")[0][0], 0)
        self.assertEqual(self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])
        normalized = [statement.strip().upper() for statement in statements]
        self.assertEqual([s for s in normalized if s == "BEGIN" or s.startswith("BEGIN ")], ["BEGIN", "BEGIN"])
        self.assertEqual(normalized.count("COMMIT"), 2)
        self.assertFalse(any(statement.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE"))
                             for statement in normalized))

    def _archive_ready(self):
        first = self.accepted_scene("First accepted prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        self._put_scene_summary("sc2", second, "Second summary.")
        return self.adapter.get_state_version("b1")

    def test_fork_remaps_summary_sources_and_preserves_parent_isolation(self):
        self._archive_ready()
        before = [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM memory_summaries WHERE branch_uid='b1' ORDER BY target_uid")]
        self.adapter.ensure_branch("fork-summary", "story1", "chat1", parent="b1")
        child = [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM memory_summaries WHERE branch_uid='fork-summary' ORDER BY target_uid")]
        self.assertEqual(len(child), len(before))
        self.assertTrue(child)
        for old, new in zip(before, child):
            self.assertNotEqual(old["summary_uid"], new["summary_uid"])
            self.assertNotEqual(old["source_draft_uid"], new["source_draft_uid"])
            self.assertEqual(old["source_content_hash"], new["source_content_hash"])
            self.assertEqual(old["summary_text"], new["summary_text"])
        self.assertEqual(before, [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM memory_summaries WHERE branch_uid='b1' ORDER BY target_uid")])
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fork_summary_lineage_remaps_both_endpoints(self):
        draft = self.accepted_scene("Lineage source.")
        chapter = self.adapter.create_draft("b1", "chapter", "ch1", "Chapter source.", self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1", "chapter", "ch1", chapter["draft_uid"], self.adapter.get_state_version("b1"))
        version = self.adapter.get_state_version("b1")
        child = self.adapter.put_summary_projection("b1", "scene", "sc1", "detailed", draft["draft_uid"], draft["content_hash"], version, "Child")
        parent = self.adapter.put_summary_projection("b1", "chapter", "ch1", "detailed", chapter["draft_uid"], chapter["content_hash"], version, "Parent")
        self.adapter.link_summary_lineage(parent["summary_uid"], child["summary_uid"])
        self.adapter.ensure_branch("fork-lineage", "story1", "chat1", parent="b1")
        rows = self.adapter.db.query(
            "SELECT p.summary_uid AS p,c.summary_uid AS c,p.branch_uid AS pb,c.branch_uid AS cb "
            "FROM memory_summary_lineage l JOIN memory_summaries p ON p.summary_uid=l.parent_summary_uid "
            "JOIN memory_summaries c ON c.summary_uid=l.child_summary_uid WHERE p.branch_uid='fork-lineage'")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["pb"], rows[0]["cb"]), ("fork-lineage", "fork-lineage"))
        self.assertNotEqual(rows[0]["p"], parent["summary_uid"])
        self.assertNotEqual(rows[0]["c"], child["summary_uid"])

    def test_fork_rejects_corrupt_summary_source_without_partial_child(self):
        self._archive_ready()
        self.adapter.db.exec("UPDATE memory_summaries SET source_content_hash=? WHERE branch_uid='b1'", ("0"*64,))
        self.adapter.db.commit()
        with self.assertRaises(StorageError):
            self.adapter.ensure_branch("fork-corrupt", "story1", "chat1", parent="b1")
        self.assertEqual(self.adapter.db.query("SELECT branch_uid FROM branches WHERE branch_uid='fork-corrupt'"), [])
        self.assertEqual(self.adapter.db.query("SELECT branch_uid FROM memory_summaries WHERE branch_uid='fork-corrupt'"), [])
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fork_rebuilds_rollup_without_copying_parent_archive_or_tasks(self):
        version = self._archive_ready()
        self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version, profile_version="fork-pending")
        parent_archive = [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM chapter_rollup_projections WHERE branch_uid='b1'")]
        self.assertEqual(len(parent_archive), 1)
        self.adapter.ensure_branch("fork-rollup", "story1", "chat1", parent="b1")
        child = self.adapter.db.query("SELECT * FROM chapter_rollup_projections WHERE branch_uid='fork-rollup'")
        self.assertEqual(len(child), 1)
        self.assertNotEqual(child[0]["projection_uid"], parent_archive[0]["projection_uid"])
        self.assertEqual(child[0]["source_content"], parent_archive[0]["source_content"])
        self.assertEqual(child[0]["source_state_version"], 0)
        sources = self.adapter.db.query("SELECT * FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position", (child[0]["projection_uid"],))
        self.assertEqual(len(sources), 2)
        parent_sources = self.adapter.db.query("SELECT * FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position", (parent_archive[0]["projection_uid"],))
        for old, new in zip(parent_sources, sources):
            self.assertNotEqual(old["draft_uid"], new["draft_uid"])
            self.assertNotEqual(old["summary_uid"], new["summary_uid"])
        self.assertEqual(self.adapter.db.query("SELECT * FROM memory_outbox WHERE branch_uid='fork-rollup'"), [])
        self.assertTrue(self.adapter.db.query("SELECT * FROM memory_outbox WHERE branch_uid='b1'"))
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fork_active_lease_stays_parent_local(self):
        version = self._archive_ready()
        self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version, profile_version="fork-leased")
        lease = self.adapter.claim_memory_task()
        self.assertEqual(lease["status"], "leased")
        self.adapter.ensure_branch("fork-leased", "story1", "chat1", parent="b1")
        self.assertFalse(self.adapter.db.query("SELECT 1 FROM memory_outbox WHERE branch_uid='fork-leased'"))
        parent = self.adapter.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?", (lease["task_uid"],))[0]
        self.assertEqual((parent["status"], parent["lease_token"]), ("leased", lease["lease_token"]))
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fork_missing_summary_does_not_publish_partial_archive(self):
        first = self.accepted_scene("First accepted prose.")
        self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        self.adapter.ensure_branch("fork-wait", "story1", "chat1", parent="b1")
        self.assertFalse(self.adapter.db.query("SELECT 1 FROM chapter_rollup_projections WHERE branch_uid='fork-wait'"))
        self.assertFalse(self.adapter.db.query("SELECT 1 FROM memory_outbox WHERE branch_uid='fork-wait'"))
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fork_archive_insert_failure_rolls_back_child(self):
        self._archive_ready()
        before = [dict(r) for r in self.adapter.db.query("SELECT * FROM chapter_rollup_projections ORDER BY projection_uid")]
        self.adapter.db.exec("""CREATE TRIGGER fail_fork_archive BEFORE INSERT ON chapter_rollup_projections
            WHEN NEW.branch_uid='fork-fail' BEGIN SELECT RAISE(ABORT,'injected fork archive failure'); END""")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.adapter.ensure_branch("fork-fail", "story1", "chat1", parent="b1")
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_fork_archive")
        self.assertFalse(self.adapter.db.query("SELECT 1 FROM branches WHERE branch_uid='fork-fail'"))
        self.assertFalse(self.adapter.db.query("SELECT 1 FROM branch_snapshots WHERE child_branch_uid='fork-fail'"))
        self.assertEqual([dict(r) for r in self.adapter.db.query("SELECT * FROM chapter_rollup_projections ORDER BY projection_uid")], before)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_scene_worker_completion_automatically_publishes_ready_chapter(self):
        first = self.accepted_scene("First accepted prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        version = self.adapter.get_state_version("b1")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc2", second["draft_uid"], version)
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        result = {"summary_kind":"detailed", "summary_text":"Second summary.",
                  "source_draft_uid":second["draft_uid"], "source_content_hash":second["content_hash"]}
        done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
        self.assertEqual(done["status"], "completed")
        current = self.adapter.get_current_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(current["status"], "current")
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_projections")), 1)
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_sources")), 2)

    def test_scene_worker_rollup_failure_rolls_back_completion(self):
        first = self.accepted_scene("First accepted prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        version = self.adapter.get_state_version("b1")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc2", second["draft_uid"], version)
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        result = {"summary_kind":"detailed", "summary_text":"Second summary.",
                  "source_draft_uid":second["draft_uid"], "source_content_hash":second["content_hash"]}
        self.adapter.db.exec("""CREATE TRIGGER fail_auto_rollup BEFORE INSERT ON chapter_rollup_projections
            BEGIN SELECT RAISE(ABORT,'injected rollup failure'); END""")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
            self.assertEqual(self.adapter.db.query("SELECT status FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]["status"], "leased")
            self.assertFalse(self.adapter.db.query("SELECT * FROM memory_summaries WHERE target_uid='sc2'"))
            self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_auto_rollup")
        self.assertEqual(self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)["status"], "completed")
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup("b1","ch1",version)["status"], "current")

    def test_rollup_reconcile_waits_then_reuses_without_duplicate_archive(self):
        first = self.accepted_scene("First accepted prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "First summary.")
        version = self.adapter.get_state_version("b1")
        waiting = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(waiting["status"], "waiting_for_sources")
        self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
        self._put_scene_summary("sc2", second, "Second summary.")
        version = self.adapter.get_state_version("b1")
        created = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        reused = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(created["status"], "created")
        self.assertEqual(reused["status"], "reused")
        self.assertEqual(created["projection"]["projection_uid"], reused["projection"]["projection_uid"])
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_projections")), 1)
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_sources")), 2)
        with self.assertRaises(VersionConflict):
            self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version - 1)

    def test_explicit_two_kind_reconcile_sqlite_rolls_back_first_archive_on_second_failure(self):
        first = self.accepted_scene("First accepted prose.")
        second = self._add_second_accepted_scene()
        for scene, draft in (("sc1", first), ("sc2", second)):
            self._put_scene_summary(scene, draft, "Short " + scene, "one_line")
            self._put_scene_summary(scene, draft, "Detailed " + scene, "detailed")
        version = self.adapter.get_state_version("b1")
        self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
        self.adapter.db.exec(
            "CREATE TRIGGER fail_second_explicit_rollup BEFORE INSERT ON chapter_rollup_projections "
            "WHEN NEW.summary_kind='detailed' BEGIN SELECT RAISE(ABORT,'second kind failure'); END")
        self.adapter.db.commit()
        try:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "second kind failure"):
                self.adapter.reconcile_chapter_scene_summary_rollups("b1", "ch1", version)
            self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
            self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_sources"))
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_second_explicit_rollup")
            self.adapter.db.commit()
        result = self.adapter.reconcile_chapter_scene_summary_rollups("b1", "ch1", version)
        self.assertEqual({kind: result[kind]["status"] for kind in result},
                         {"one_line": "created", "detailed": "created"})
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_projections")), 2)
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_sources")), 4)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])
        repeated = self.adapter.reconcile_chapter_scene_summary_rollups("b1", "ch1", version)
        self.assertEqual({kind: repeated[kind]["status"] for kind in repeated},
                         {"one_line": "reused", "detailed": "reused"})

    def test_rollup_reuses_archive_after_unaccepted_draft_advances_branch(self):
        version = self._archive_ready()
        first = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(first["status"], "created")
        archived = first["projection"]
        self.adapter.create_draft("b1", "scene", "sc1", "Unaccepted alternate prose.", version)
        current = self.adapter.get_state_version("b1")
        self.assertGreater(current, version)
        live = self.adapter.build_chapter_scene_summary_rollup_manifest("b1", "ch1", current)
        self.assertNotEqual(live["manifest_hash"], archived["manifest_hash"])
        read = self.adapter.get_current_chapter_scene_summary_rollup("b1", "ch1", current)
        self.assertEqual(read["status"], "current")
        self.assertEqual(read["projection"]["projection_uid"], archived["projection_uid"])
        self.assertEqual(read["projection"]["source_state_version"], version)
        again = self.adapter.persist_chapter_scene_summary_rollup(
            "b1", "ch1", current, expected_manifest_hash=live["manifest_hash"])
        self.assertEqual(again["status"], "reused")
        self.assertEqual(again["projection"], archived)
        self.assertEqual(len(self.adapter.db.query("SELECT projection_uid FROM chapter_rollup_projections")), 1)
        self.assertEqual(len(self.adapter.db.query("SELECT position FROM chapter_rollup_sources")), 2)
        with self.assertRaises(VersionConflict):
            self.adapter.persist_chapter_scene_summary_rollup(
                "b1", "ch1", current, expected_manifest_hash=archived["manifest_hash"])

    def test_rollup_equivalent_lookup_rejects_changed_accepted_draft(self):
        version = self._archive_ready()
        old = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        candidate = self.adapter.create_draft(
            "b1", "scene", "sc1", "New accepted prose.", version)
        self.adapter.accept_draft(
            "b1", "scene", "sc1", candidate["draft_uid"],
            self.adapter.get_state_version("b1"))
        current = self.adapter.get_state_version("b1")
        self.assertEqual(self.adapter.inspect_chapter_scene_summary_rollup(
            "b1", "ch1", current)["status"], "waiting_for_sources")
        self._put_scene_summary("sc1", candidate, "New accepted summary.")
        current = self.adapter.get_state_version("b1")
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", current)["status"], "missing")
        new = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", current)
        self.assertEqual(new["status"], "created")
        self.assertNotEqual(old["projection"]["projection_uid"], new["projection"]["projection_uid"])
        self.assertEqual(len(self.adapter.db.query("SELECT projection_uid FROM chapter_rollup_projections")), 2)

    def test_rollup_equivalent_lookup_rejects_reordered_sources_after_candidate(self):
        version = self._archive_ready()
        old = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        self.adapter.create_draft("b1", "scene", "sc1", "Unaccepted candidate.", version)
        current = self.adapter.get_state_version("b1")
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", current)["projection"]["projection_uid"],
            old["projection"]["projection_uid"])
        moved = self.adapter.move_writing_object(
            "b1", "scene", "sc1", "chapter", "ch1", 1, current,
            "Exercise branch-local summary order")
        self.assertTrue(moved["moved"])
        current = self.adapter.get_state_version("b1")
        published = self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", current)
        self.assertEqual(published["status"], "current")
        self.assertNotEqual(old["projection"]["projection_uid"],
                            published["projection"]["projection_uid"])
        new = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", current)
        self.assertEqual(new["status"], "reused")
        self.assertEqual(new["projection"]["projection_uid"],
                         published["projection"]["projection_uid"])
        sources = self.adapter.db.query(
            "SELECT scene_uid FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position",
            (new["projection"]["projection_uid"],))
        self.assertEqual([r["scene_uid"] for r in sources], ["sc2", "sc1"])

    def test_rollup_public_scene_reorder_preserves_history_and_changes_lineage(self):
        version = self._archive_ready()
        old = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        old_projection = old["projection"]
        before = [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position",
            (old_projection["projection_uid"],))]
        self.assertEqual([r["scene_uid"] for r in before], ["sc1", "sc2"])
        move = self.adapter.move_writing_object(
            "b1", "scene", "sc2", "chapter", "ch1", 0, version,
            reason="Author reorders accepted scenes")
        self.assertTrue(move["moved"])
        current = self.adapter.get_state_version("b1")
        self.assertGreater(current, version)
        # The reorder transaction publishes the ready deterministic Rollup.
        published = self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", current)
        self.assertEqual(published["status"], "current")
        new = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", current)
        self.assertEqual(new["status"], "reused")
        self.assertEqual(new["projection"]["projection_uid"],
                         published["projection"]["projection_uid"])
        self.assertNotEqual(old_projection["projection_uid"], new["projection"]["projection_uid"])
        after = [dict(r) for r in self.adapter.db.query(
            "SELECT * FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position",
            (old_projection["projection_uid"],))]
        self.assertEqual(before, after)
        sources = self.adapter.db.query(
            "SELECT scene_uid FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position",
            (new["projection"]["projection_uid"],))
        self.assertEqual([r["scene_uid"] for r in sources], ["sc2", "sc1"])
        back = self.adapter.move_writing_object(
            "b1", "scene", "sc2", "chapter", "ch1", 1, current,
            reason="Author restores original scene order")
        self.assertTrue(back["moved"])
        restored_version = self.adapter.get_state_version("b1")
        restored = self.adapter.persist_chapter_scene_summary_rollup(
            "b1", "ch1", restored_version)
        self.assertEqual(restored["status"], "reused")
        self.assertEqual(restored["projection"]["projection_uid"],
                         old_projection["projection_uid"])
        self.assertEqual(restored["projection"]["source_state_version"], version)
        self.assertEqual(len(self.adapter.db.query(
            "SELECT projection_uid FROM chapter_rollup_projections")), 2)

    def test_old_schema_version_rejected_fail_closed(self):
        self.adapter.db.exec("UPDATE meta SET value='0.1.27' WHERE key='schema_version'")
        self.adapter.db.commit()
        self.adapter.close()
        with self.assertRaises(Exception) as ctx:
            self.adapter = Adapter(self.path, REGISTRY)
        self.assertIn("unsupported schema version", str(ctx.exception))


    def test_legacy_synopsis_replay_rebinds_only_on_explicit_request(self):
        from unittest.mock import patch
        from novelforge_runtime.providers import provider_config_fingerprint
        version = self._archive_ready()
        request = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        lease = self.adapter.claim_memory_task()
        invalid = self._synopsis_result(lease)
        invalid["source_manifest_hash"] = "0" * 64
        self.assertEqual(self.adapter.complete_memory_task(
            lease["task_uid"], lease["lease_token"], invalid)["status"], "quarantined")
        db = self.adapter.db
        # Historical rows are inserted as legacy; never bypass identity or
        # terminal immutability triggers with an UPDATE.
        original_strict = dict(db.query("SELECT * FROM memory_outbox WHERE task_uid=?",
                                        (request["task_uid"],))[0])
        legacy = dict(original_strict)
        legacy["task_uid"] = "legacy-replay-fixture"
        legacy["idempotency_key"] = __import__("hashlib").sha256(
            b"legacy-replay-fixture-key").hexdigest()
        legacy["pin_policy"] = "legacy_unpinned"
        legacy["provider_config_version"] = 0
        columns = list(legacy)
        db.exec("INSERT INTO memory_outbox (" + ",".join(columns) + ") VALUES (" +
                ",".join("?" for _ in columns) + ")", tuple(legacy[k] for k in columns))
        db.commit()
        original = dict(db.query("SELECT * FROM memory_outbox WHERE task_uid=?",
                                 (legacy["task_uid"],))[0])
        with patch("novelforge_runtime.providers.load_provider_config") as loader:
            loader.side_effect = RuntimeError("provider unavailable")
            with self.assertRaises(RuntimeError):
                self.adapter.replay_quarantined_memory_task(legacy["task_uid"])
            self.assertEqual(len(db.query("SELECT task_uid FROM memory_outbox")), 2)
            loader.side_effect = None
            loader.return_value = {"id": "new-provider", "type": "openai", "model": "new-model"}
            replay = self.adapter.replay_quarantined_memory_task(
                legacy["task_uid"], actor="explicit-rebind")
        row = dict(db.query("SELECT * FROM memory_outbox WHERE task_uid=?",
                            (replay["task_uid"],))[0])
        self.assertEqual(row["pin_policy"], "strict")
        self.assertEqual(row["provider_id"], "new-provider")
        self.assertEqual(row["model_id"], "new-model")
        self.assertEqual(row["config_fingerprint"], provider_config_fingerprint(loader.return_value))
        self.assertEqual(row["replay_of_task_uid"], legacy["task_uid"])
        self.assertEqual(dict(db.query("SELECT * FROM memory_outbox WHERE task_uid=?",
                                      (legacy["task_uid"],))[0]), original)

    def test_synopsis_expired_lease_recovery_after_restart_fences_old_worker(self):
        version = self._archive_ready()
        queued = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        first = self.adapter.claim_memory_task()
        self.assertEqual(first["task_uid"], queued["task_uid"])
        self.adapter.close()
        self.adapter = Adapter(self.path, REGISTRY)
        expired_at = first["lease_expires_at"]
        self.assertIsNone(self.adapter.claim_memory_task(now=expired_at))
        row = dict(self.adapter.db.query(
            "SELECT * FROM memory_outbox WHERE task_uid=?", (first["task_uid"],))[0])
        self.assertEqual(row["status"], "retry_wait")
        self.assertIsNone(row["lease_token"])
        self.assertIsNone(row["lease_expires_at"])
        self.assertIsNone(row["hard_deadline_at"])
        self.assertGreater(row["available_at"], expired_at)
        self.assertFalse(self.adapter.heartbeat_memory_task(
            first["task_uid"], first["lease_token"], now=expired_at))
        second = self.adapter.claim_memory_task(now=row["available_at"])
        self.assertEqual(second["task_uid"], first["task_uid"])
        self.assertNotEqual(second["lease_token"], first["lease_token"])
        self.assertEqual(second["attempts"], first["attempts"] + 1)
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(first["task_uid"], first["lease_token"],
                self._synopsis_result(first), now=row["available_at"])
        current = dict(self.adapter.db.query(
            "SELECT * FROM memory_outbox WHERE task_uid=?", (first["task_uid"],))[0])
        self.assertEqual(current["status"], "leased")
        self.assertEqual(current["lease_token"], second["lease_token"])
        done = self.adapter.complete_memory_task(second["task_uid"], second["lease_token"],
            self._synopsis_result(second), now=row["available_at"])
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.adapter.get_current_chapter_llm_synopsis(second["task_uid"]),
                         self._synopsis_result(second))
        self.assertFalse(self.adapter.db.query("PRAGMA foreign_key_check"))
        self.assertEqual(self.adapter.db.query("PRAGMA integrity_check")[0][0], "ok")

    def test_expired_hard_deadline_quarantines_even_before_attempt_limit(self):
        version = self._archive_ready()
        queued = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        self.assertLess(task["attempts"], self.adapter.MEMORY_MAX_ATTEMPTS)
        hard_deadline = int(task["lease_expires_at"]) + 1
        self.adapter.db.exec(
            "UPDATE memory_outbox SET hard_deadline_at=? WHERE task_uid=? AND status='leased' AND lease_token=?",
            (hard_deadline, task["task_uid"], task["lease_token"]))
        self.adapter.db.commit()
        self.assertIsNone(self.adapter.claim_memory_task(now=hard_deadline))
        row = dict(self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,hard_deadline_at,quarantine_reason "
            "FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0])
        self.assertEqual(row["status"], "quarantined")
        self.assertEqual(row["quarantine_reason"], "hard deadline expired")
        for field in ("lease_token", "lease_expires_at", "hard_deadline_at"):
            self.assertIsNone(row[field])

    def test_archive_transaction_primitive_never_commits_caller_work(self):
        version = self._archive_ready()
        expected = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", version)["manifest_hash"]
        self.adapter.db.begin()
        try:
            first = self.adapter._persist_chapter_scene_summary_rollup_in_transaction(
                "b1", "ch1", version, expected_manifest_hash=expected)
            second = self.adapter._persist_chapter_scene_summary_rollup_in_transaction(
                "b1", "ch1", version, expected_manifest_hash=expected)
            self.assertEqual((first["status"], second["status"]), ("created", "reused"))
            self.assertTrue(self.adapter.db.conn.in_transaction)
        finally:
            self.adapter.db.rollback()
        self.assertFalse(self.adapter.db.conn.in_transaction)
        self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
        self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_sources"))
        self.assertEqual(self.adapter.persist_chapter_scene_summary_rollup(
            "b1", "ch1", version, expected_manifest_hash=expected)["status"], "created")

    def test_archive_process_death_rolls_back_aggregate_and_partial_lineage(self):
        version = self._archive_ready()
        script = """
import os, sys
from novelforge_adapter import Adapter
path, version, phase = sys.argv[1], int(sys.argv[2]), sys.argv[3]
a = Adapter(path, {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{"item.owner":"mutable"}})
original = a.db.exec
def crash(sql, *args, **kwargs):
    result = original(sql, *args, **kwargs)
    if phase == "aggregate" and sql.startswith("INSERT INTO chapter_rollup_projections"):
        os._exit(91)
    if phase == "lineage" and sql.startswith("INSERT INTO chapter_rollup_sources"):
        os._exit(92)
    return result
a.db.exec = crash
a.persist_chapter_scene_summary_rollup("b1","ch1",version)
os._exit(93)
"""
        for phase, code in (("aggregate",91),("lineage",92)):
            self.adapter.close()
            result = subprocess.run([sys.executable,"-c",script,self.path,str(version),phase],
                                    cwd=str(ROOT),timeout=30,capture_output=True,text=True)
            self.adapter = Adapter(self.path, REGISTRY)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
            self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_sources"))
            self.assertFalse(self.adapter.db.query("PRAGMA foreign_key_check"))
            self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup("b1","ch1",version)["status"],"missing")
        self.assertEqual(self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)["status"],"created")

    def test_archive_persist_idempotence_and_ordered_lineage(self):
        version = self._archive_ready()
        a = self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)
        b = self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)
        self.assertEqual(a["status"],"created")
        self.assertEqual(b["status"],"reused")
        self.assertEqual(a["projection"]["projection_uid"],b["projection"]["projection_uid"])
        rows = self.adapter.db.query("SELECT position,scene_uid FROM chapter_rollup_sources ORDER BY position")
        self.assertEqual([(r["position"],r["scene_uid"]) for r in rows],[(0,"sc1"),(1,"sc2")])
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup("b1","ch1",version)["status"],"current")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE chapter_rollup_projections SET source_content='tampered'")
        self.adapter.db.rollback()

    def test_archive_two_independent_connections_converge_on_one_projection(self):
        version = self._archive_ready()
        expected = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", version)["manifest_hash"]
        barrier = threading.Barrier(2, timeout=10)
        results = []
        errors = []
        guard = threading.Lock()

        def writer():
            adapter = None
            try:
                adapter = Adapter(self.path, REGISTRY)
                self.assertNotEqual(adapter.db.conn, self.adapter.db.conn)
                barrier.wait()
                result = adapter.persist_chapter_scene_summary_rollup(
                    "b1", "ch1", version, expected_manifest_hash=expected)
                with guard:
                    results.append(result)
            except BaseException as exc:
                with guard:
                    errors.append(exc)
            finally:
                if adapter is not None:
                    adapter.close()

        workers = [threading.Thread(target=writer) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(20)
        self.assertFalse(any(worker.is_alive() for worker in workers))
        self.assertEqual(errors, [])
        self.assertEqual(sorted(r["status"] for r in results), ["created", "reused"])
        self.assertEqual(len({r["projection"]["projection_uid"] for r in results}), 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_sources")[0]["n"], 2)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", version)["status"], "current")

    def test_archive_expected_manifest_mismatch_rolls_back_without_writes(self):
        version = self._archive_ready()
        with self.assertRaises(VersionConflict):
            self.adapter.persist_chapter_scene_summary_rollup(
                "b1", "ch1", version, expected_manifest_hash="0" * 64)
        self.assertFalse(self.adapter.db.conn.in_transaction)
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 0)
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_sources")[0]["n"], 0)
        self.assertEqual(self.adapter.persist_chapter_scene_summary_rollup(
            "b1", "ch1", version)["status"], "created")

    def test_archive_source_drift_does_not_return_history(self):
        version = self._archive_ready()
        self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)
        from novelforge_adapter.ordering import generate_key_between
        placements = self.adapter.db.query(
            "SELECT scene_uid,sort_key FROM writing_scene_placements "
            "WHERE branch_uid='b1' AND chapter_uid='ch1' ORDER BY sort_key COLLATE BINARY")
        self.assertEqual([row["scene_uid"] for row in placements], ["sc1", "sc2"])
        # Simulate a placement change outside the publication transaction: the
        # read-time manifest fence must not return the old equivalent archive.
        reordered_key = generate_key_between(placements[1]["sort_key"], None)
        self.adapter.db.exec(
            "UPDATE writing_scene_placements SET sort_key=?,updated_at=updated_at+1 "
            "WHERE branch_uid='b1' AND scene_uid='sc1'", (reordered_key,))
        self.adapter.db.commit()
        self.assertEqual(
            [row["scene_uid"] for row in self.adapter.db.query(
                "SELECT scene_uid FROM writing_scene_placements WHERE branch_uid='b1' "
                "AND chapter_uid='ch1' ORDER BY sort_key COLLATE BINARY")],
            ["sc2", "sc1"])
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup(
            "b1","ch1",version)["status"],"missing")
        self.assertEqual(self.adapter.db.query("SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"],1)

    def test_archive_lookup_rechecks_summary_text_replaced_without_branch_bump(self):
        version = self._archive_ready()
        original = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest("b1", "ch1", version)
        source = snapshot["manifest"]["scenes"][1]
        draft = self.adapter.db.query(
            "SELECT content_hash FROM writing_scene_drafts WHERE draft_uid=?", (source["draft_uid"],))[0]
        replacement = self.adapter.put_summary_projection(
            "b1", "scene", "sc2", "detailed", source["draft_uid"],
            draft["content_hash"], version, "Revised second scene summary.")
        self.assertEqual(replacement["summary_uid"], source["summary_uid"])
        self.assertEqual(self.adapter.get_state_version("b1"), version)
        with self.assertRaises(VersionConflict):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot)
        current = self.adapter.get_current_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(current["status"], "current")
        revised = self.adapter.persist_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(revised["status"], "reused")
        self.assertNotEqual(original["projection"]["projection_uid"], revised["projection"]["projection_uid"])
        self.assertEqual(self.adapter.db.query("SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 2)

    def test_archive_rollback_after_lineage_failure(self):
        version = self._archive_ready()
        self.adapter.db.exec("CREATE TRIGGER fail_rollup_source BEFORE INSERT ON chapter_rollup_sources WHEN NEW.position=1 BEGIN SELECT RAISE(ABORT,'injected'); END")
        self.adapter.db.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"injected"):
            self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)
        self.assertEqual(self.adapter.db.query("SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"],0)
        self.assertEqual(self.adapter.db.query("SELECT count(*) AS n FROM chapter_rollup_sources")[0]["n"],0)
        self.assertFalse(self.adapter.db.conn.in_transaction)

    def test_archive_single_scene_reuses_without_chapter_row(self):
        draft = self.accepted_scene("Single accepted scene.")
        self._put_scene_summary("sc1",draft,"Single summary.")
        version = self.adapter.get_state_version("b1")
        result = self.adapter.persist_chapter_scene_summary_rollup("b1","ch1",version)
        self.assertEqual(result["status"],"reused_scene")
        self.assertEqual(self.adapter.db.query("SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"],0)

    def test_chapter_scene_summary_rollup_fails_closed_when_projection_missing_or_stale(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "Fresh first summary.")
        with self.assertRaises(VersionConflict):
            self.adapter.build_chapter_scene_summary_rollup_manifest(
                "b1", "ch1", self.adapter.get_state_version("b1"))
        self._put_scene_summary("sc2", second, "Fresh second summary.")
        replacement = self.adapter.create_draft(
            "b1", "scene", "sc2", "Replacement scene prose.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc2", replacement["draft_uid"],
            self.adapter.get_state_version("b1"))
        with self.assertRaises(VersionConflict):
            self.adapter.build_chapter_scene_summary_rollup_manifest(
                "b1", "ch1", self.adapter.get_state_version("b1"))

    def test_rollup_manifest_revalidation_accepts_unchanged_sources_and_rejects_tampering(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "Fresh first summary.")
        self._put_scene_summary("sc2", second, "Fresh second summary.")
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", self.adapter.get_state_version("b1"))
        self.assertTrue(self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot))
        tampered = dict(snapshot)
        tampered["source_content"] += "\\nInjected text"
        # The manifest hash is intact, but the supplied source snapshot no longer
        # matches the rebuilt live source set; classify this as source staleness.
        with self.assertRaises(VersionConflict):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(tampered)

    def test_rollup_manifest_revalidation_detects_projection_staleness_without_version_bump(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "Fresh first summary.")
        self._put_scene_summary("sc2", second, "Fresh second summary.")
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", self.adapter.get_state_version("b1"))
        summary_uid = snapshot["manifest"]["scenes"][1]["summary_uid"]
        # Simulate an out-of-band invalidation: completion validation must inspect
        # each Projection, not rely solely on branch state_version.
        self.adapter.db.exec(
            "UPDATE memory_summaries SET status='stale' WHERE summary_uid=?", (summary_uid,))
        self.adapter.db.commit()
        with self.assertRaises(VersionConflict):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot)

    def test_rollup_manifest_revalidation_detects_scene_order_change(self):
        first = self.accepted_scene("First accepted scene prose.")
        second = self._add_second_accepted_scene()
        self._put_scene_summary("sc1", first, "Fresh first summary.")
        self._put_scene_summary("sc2", second, "Fresh second summary.")
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", self.adapter.get_state_version("b1"))
        self.adapter.move_writing_object(
            "b1", "scene", "sc1", "chapter", "ch1", 1,
            self.adapter.get_state_version("b1"),
            "Invalidate the captured source manifest by reordering")
        with self.assertRaises(VersionConflict):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot)

    def test_single_scene_chapter_reuses_existing_scene_projection(self):
        draft = self.accepted_scene("A single scene chapter.")
        self._put_scene_summary("sc1", draft, "A traveler reaches the observatory.")
        result = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", self.adapter.get_state_version("b1"))
        self.assertEqual(result["mode"], "reuse_scene_projection")
        self.assertEqual(result["source_content"], "A traveler reaches the observatory.")
        self.assertFalse(result["model_call_required"])
        self.assertEqual(len(result["manifest"]["scenes"]), 1)

    def test_chapter_manifest_refuses_scene_without_accepted_draft(self):
        self.accepted_scene("Only the first scene is accepted.")
        self.add_raw_scene("sc2", "Unaccepted Scene", 1)
        with self.assertRaises(VersionConflict):
            self.adapter.build_chapter_summary_manifest(
                "b1", "ch1", self.adapter.get_state_version("b1"))

    def _accepted_chapter_summary_task(self):
        chapter = self.adapter.create_draft(
            "b1", "chapter", "ch1", "Chapter working manuscript.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"))
        queued = self.adapter.enqueue_summary_generation(
            "b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        return chapter, queued

    def test_corkboard_marks_unverifiable_summary_stale(self):
        draft = self.accepted_scene("Accepted scene.")
        def metadata(summary):
            self.adapter.db.exec(
                "UPDATE writing_object_state SET metadata=? WHERE branch_uid=? AND object_type='scene' AND object_uid='sc1'",
                (json.dumps({} if summary is None else {"scene_summary": summary}), "b1"))
            self.adapter.db.commit()
        def stale():
            return self.adapter.get_scene_timeline("b1", "ch1")["scenes"][0]["summary_stale"]
        metadata(None)
        self.assertEqual(stale(), 0)
        metadata({"text": "Legacy summary without provenance"})
        self.assertEqual(stale(), 1)
        metadata({"text": "Verified summary", "draft_uid": draft["draft_uid"]})
        self.assertEqual(stale(), 0)
        metadata({"text": "Old summary", "draft_uid": "old-draft"})
        self.assertEqual(stale(), 1)
        metadata({"text": "Verified summary", "draft_uid": draft["draft_uid"]})
        self.adapter.db.exec("UPDATE writing_object_state SET accepted_draft_uid=NULL WHERE branch_uid='b1' AND object_type='scene' AND object_uid='sc1'")
        self.adapter.db.commit()
        self.assertEqual(stale(), 1)

    def test_corkboard_public_replacement_marks_saved_summary_stale(self):
        original = self.accepted_scene("Original accepted prose.")
        self.adapter.save_summary(
            "b1", "scene", "sc1",
            {"text": "Original synopsis", "draft_uid": original["draft_uid"]},
            self.adapter.get_state_version("b1"), reason="Save source-bound synopsis")
        def card():
            return self.adapter.get_scene_timeline("b1", "ch1")["scenes"][0]
        self.assertEqual(card()["synopsis"], "Original synopsis")
        self.assertFalse(card()["summary_stale"])
        candidate = self.adapter.create_draft(
            "b1", "scene", "sc1", "Replacement candidate.",
            self.adapter.get_state_version("b1"))
        self.assertFalse(card()["summary_stale"])
        self.adapter.accept_draft(
            "b1", "scene", "sc1", candidate["draft_uid"],
            self.adapter.get_state_version("b1"))
        self.assertEqual(card()["synopsis"], "Original synopsis")
        self.assertTrue(card()["summary_stale"])
        with self.assertRaises(StorageError):
            self.adapter.save_summary(
                "b1", "scene", "sc1",
                {"text": "Invalid old source", "draft_uid": original["draft_uid"]},
                self.adapter.get_state_version("b1"), reason="Reject superseded source")
        self.assertTrue(card()["summary_stale"])
        self.adapter.save_summary(
            "b1", "scene", "sc1",
            {"text": "Replacement synopsis", "draft_uid": candidate["draft_uid"]},
            self.adapter.get_state_version("b1"), reason="Save replacement synopsis")
        self.assertEqual(card()["synopsis"], "Replacement synopsis")
        self.assertFalse(card()["summary_stale"])

    def test_scene_split_failure_rolls_back_text_order_and_leased_task(self):
        original = "First half of the scene. Second half of the scene."
        draft = self.accepted_scene(original)
        self._add_second_accepted_scene()
        _, queued = self._accepted_chapter_summary_task()
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        db = self.adapter.db
        def snapshot():
            return (
                [dict(row) for row in db.query("SELECT scene_uid,scene_number,order_index FROM writing_scenes ORDER BY order_index")],
                [dict(row) for row in db.query("SELECT draft_uid,scene_uid,status,content FROM writing_scene_drafts ORDER BY draft_uid")],
                [dict(row) for row in db.query("SELECT object_uid,accepted_draft_uid FROM writing_object_state WHERE branch_uid='b1' AND object_type='scene' ORDER BY object_uid")],
                [dict(row) for row in db.query("SELECT * FROM writing_audit ORDER BY rowid")],
                [dict(row) for row in db.query("SELECT status,lease_token,lease_expires_at FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))],
                self.adapter.get_state_version("b1"),
            )
        before = snapshot()
        db.exec("CREATE TRIGGER fail_split_tail BEFORE INSERT ON writing_scene_drafts WHEN NEW.scene_uid <> 'sc1' BEGIN SELECT RAISE(ABORT,'injected tail failure'); END")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.adapter.split_scene_at("b1", "sc1", 25, before[-1], reason="Rollback regression")
        finally:
            db.exec("DROP TRIGGER fail_split_tail")
        self.assertEqual(snapshot(), before)
        accepted = db.query("SELECT draft_uid,content,status FROM writing_scene_drafts WHERE draft_uid=?", (draft["draft_uid"],))[0]
        self.assertEqual(accepted["content"], original)
        self.assertEqual(accepted["status"], "accepted")

    def test_scene_split_cancellation_failure_rolls_back_entire_operation(self):
        self.accepted_scene("First half of the scene. Second half of the scene.")
        self._add_second_accepted_scene()
        _, queued = self._accepted_chapter_summary_task()
        task = self.adapter.claim_memory_task()
        db = self.adapter.db
        def snapshot():
            return (
                [dict(row) for row in db.query("SELECT * FROM writing_scenes ORDER BY scene_uid")],
                [dict(row) for row in db.query("SELECT * FROM writing_scene_drafts ORDER BY draft_uid")],
                [dict(row) for row in db.query("SELECT * FROM writing_object_state ORDER BY object_uid")],
                [dict(row) for row in db.query("SELECT * FROM writing_audit ORDER BY rowid")],
                [dict(row) for row in db.query("SELECT * FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))],
                self.adapter.get_state_version("b1"),
            )
        before = snapshot()
        db.exec("CREATE TRIGGER fail_split_cancel BEFORE UPDATE OF status ON memory_outbox WHEN OLD.task_uid='%s' AND NEW.status='cancelled' BEGIN SELECT RAISE(ABORT,'injected cancellation failure'); END" % task["task_uid"])
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.adapter.split_scene_at("b1", "sc1", 25, before[-1], reason="Cancellation rollback regression")
        finally:
            db.exec("DROP TRIGGER fail_split_cancel")
        self.assertEqual(snapshot(), before)
        self.assertEqual(snapshot()[4][0]["lease_token"], task["lease_token"])

    def test_scene_split_cancels_leased_chapter_summary_atomically(self):
        self.accepted_scene("First half of the scene. Second half of the scene.")
        chapter, queued = self._accepted_chapter_summary_task()
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        version = self.adapter.get_state_version("b1")
        result = self.adapter.split_scene_at(
            "b1", "sc1", 25, version, reason="Split for lifecycle regression")
        self.assertTrue(result["new_scene_uid"])
        state = self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,hard_deadline_at "
            "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "cancelled")
        self.assertIsNone(state["lease_token"])
        self.assertIsNone(state["lease_expires_at"])
        self.assertIsNone(state["hard_deadline_at"])
        stale = {"summary_kind": "detailed", "summary_text": "Must not complete.",
                 "source_draft_uid": chapter["draft_uid"],
                 "source_content_hash": chapter["content_hash"]}
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(
                task["task_uid"], task["lease_token"], stale)
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])

    def test_scene_merge_cancels_chapter_summary_work(self):
        self.accepted_scene("First scene text.")
        self._add_second_accepted_scene()
        _, queued = self._accepted_chapter_summary_task()
        version = self.adapter.get_state_version("b1")
        self.adapter.merge_scene_with_previous(
            "b1", "sc2", version, reason="Merge for lifecycle regression")
        state = self.adapter.db.query(
            "SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "cancelled")
        self.assertIsNone(state["lease_token"])

    def test_scene_merge_cancels_leased_chapter_task_and_rejects_late_result(self):
        self.accepted_scene("First scene text.")
        self._add_second_accepted_scene()
        chapter, queued = self._accepted_chapter_summary_task()
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        version = self.adapter.get_state_version("b1")
        self.adapter.merge_scene_with_previous(
            "b1", "sc2", version, reason="Merge leased lifecycle regression")
        state = self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,heartbeat_at,hard_deadline_at "
            "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "cancelled")
        for field in ("lease_token", "lease_expires_at", "heartbeat_at", "hard_deadline_at"):
            self.assertIsNone(state[field])
        stale = {"summary_kind": "detailed", "summary_text": "Must not complete after merge.",
                 "source_draft_uid": chapter["draft_uid"],
                 "source_content_hash": chapter["content_hash"]}
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(
                task["task_uid"], task["lease_token"], stale)
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])

    def test_archiving_scene_note_does_not_cancel_chapter_summary_task(self):
        self.accepted_scene("Accepted scene prose remains unchanged.")
        chapter, queued = self._accepted_chapter_summary_task()
        note = self.adapter.add_scene_note(
            "b1", "sc1", "research", "A non-prose research note.",
            self.adapter.get_state_version("b1"))
        self.adapter.archive_scene_item(
            "b1", "sc1", "note", note["note_uid"],
            self.adapter.get_state_version("b1"))
        state = self.adapter.db.query(
            "SELECT status FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "pending")
        # Scene notes are not part of the accepted chapter Draft source.

    def test_scene_move_cancels_source_and_destination_chapter_tasks(self):
        self.accepted_scene("Scene to move between chapters.")
        self.adapter.db.exec(
            "INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("ch2", "book1", None, 2, 1, "Destination Chapter", "planned",
             None, None, None, "{}", 1, 1))
        self.adapter.db.commit()
        tasks = []
        for chapter_uid in ("ch1", "ch2"):
            draft = self.adapter.create_draft(
                "b1", "chapter", chapter_uid, "Chapter manuscript " + chapter_uid,
                self.adapter.get_state_version("b1"))
            self.adapter.accept_draft(
                "b1", "chapter", chapter_uid, draft["draft_uid"],
                self.adapter.get_state_version("b1"))
            queued = self.adapter.enqueue_summary_generation(
                "b1", "chapter", chapter_uid, draft["draft_uid"],
                self.adapter.get_state_version("b1"), summary_kind="detailed")
            tasks.append(queued)
        version = self.adapter.get_state_version("b1")
        moved = self.adapter.move_writing_object(
            "b1", "scene", "sc1", "chapter", "ch2", 0, version,
            reason="Move for lifecycle regression")
        self.assertTrue(moved["moved"])
        states = self.adapter.db.query(
            "SELECT target_uid,status,lease_token FROM memory_outbox "
            "WHERE task_uid IN (?,?) ORDER BY target_uid",
            (tasks[0]["task_uid"], tasks[1]["task_uid"]))
        self.assertEqual([row["status"] for row in states], ["cancelled", "cancelled"])
        self.assertTrue(all(row["lease_token"] is None for row in states))

    def test_manual_publication_waits_then_rebuilds_each_kind_without_cross_kind_leak(self):
        first = self.accepted_scene("First accepted manuscript.")
        second = self._add_second_accepted_scene()
        version = self.adapter.get_state_version("b1")

        def publish(scene, draft, kind, text):
            return self.adapter.put_summary_projection(
                "b1", "scene", scene, kind, draft["draft_uid"],
                draft["content_hash"], version, text)

        publish("sc1", first, "one_line", "First short.")
        publish("sc1", first, "detailed", "First detailed.")
        for kind in ("one_line", "detailed"):
            self.assertEqual(self.adapter.reconcile_chapter_scene_summary_rollup(
                "b1", "ch1", version, kind)["status"], "waiting_for_sources")
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 0)

        publish("sc2", second, "one_line", "Second short.")
        short = self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", version, "one_line")
        self.assertEqual(short["status"], "current")
        self.assertEqual(self.adapter.reconcile_chapter_scene_summary_rollup(
            "b1", "ch1", version, "detailed")["status"], "waiting_for_sources")
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 1)

        publish("sc2", second, "detailed", "Second detailed.")
        detail = self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", version, "detailed")
        self.assertEqual(detail["status"], "current")
        self.assertNotEqual(short["projection"]["projection_uid"],
                            detail["projection"]["projection_uid"])
        for kind, expected in (("one_line", short), ("detailed", detail)):
            current = self.adapter.get_current_chapter_scene_summary_rollup(
                "b1", "ch1", version, kind)
            self.assertEqual(current["projection"]["projection_uid"],
                             expected["projection"]["projection_uid"])
            sources = self.adapter.db.query(
                "SELECT scene_uid,position FROM chapter_rollup_sources "
                "WHERE projection_uid=? ORDER BY position",
                (current["projection"]["projection_uid"],))
            self.assertEqual([row["scene_uid"] for row in sources], ["sc1", "sc2"])
            self.assertEqual([row["position"] for row in sources], [0, 1])
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 2)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_manual_scene_summary_rollup_insert_failure_rolls_back_projection(self):
        version = self._archive_ready()
        initial = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(initial["status"], "created")
        before = self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed")[0]
        source = self.adapter.db.query(
            "SELECT draft_uid,content_hash FROM writing_scene_drafts "
            "WHERE branch_uid='b1' AND scene_uid='sc1' AND status='accepted'")[0]
        self.adapter.db.exec(
            "CREATE TRIGGER fail_manual_rollup BEFORE INSERT ON chapter_rollup_projections "
            "BEGIN SELECT RAISE(ABORT,'manual rollup failure'); END")
        self.adapter.db.commit()
        try:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "manual rollup failure"):
                self.adapter.put_summary_projection(
                    "b1", "scene", "sc1", "detailed", source["draft_uid"],
                    source["content_hash"], version, "Must not survive failure.")
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_manual_rollup")
            self.adapter.db.commit()
        after = self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed")[0]
        self.assertEqual(after["summary_text"], before["summary_text"])
        self.assertEqual(self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", version)["projection"]["projection_uid"],
            initial["projection"]["projection_uid"])
        self.assertEqual(self.adapter.db.query(
            "SELECT count(*) AS n FROM chapter_rollup_projections")[0]["n"], 1)

    def test_manual_scene_summary_publication_rebuilds_ready_rollup_atomically(self):
        version = self._archive_ready()
        # Both detailed sources are already published by the fixture. A
        # changed manual projection must create a new immutable aggregate.
        initial = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(initial["status"], "created")
        old = self.adapter.get_current_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(old["status"], "current")
        self.assertIsNotNone(old["projection"])
        source = self.adapter.db.query(
            "SELECT draft_uid,content_hash FROM writing_scene_drafts "
            "WHERE branch_uid='b1' AND scene_uid='sc1' AND status='accepted'")[0]
        self.adapter.put_summary_projection(
            "b1", "scene", "sc1", "detailed", source["draft_uid"],
            source["content_hash"], version, "Changed manual scene summary.")
        current = self.adapter.get_current_chapter_scene_summary_rollup(
            "b1", "ch1", version)
        self.assertEqual(current["status"], "current")
        self.assertNotEqual(current["projection"]["projection_uid"], old["projection"]["projection_uid"])
        self.assertEqual(self.adapter.reconcile_chapter_scene_summary_rollup(
            "b1", "ch1", version)["status"], "reused")

    def test_scene_acceptance_reconciles_both_rollup_kinds_without_partial_archive(self):
        version = self._archive_ready()
        initial = self.adapter.reconcile_chapter_scene_summary_rollup("b1", "ch1", version)
        self.assertEqual(initial["status"], "created")
        before = [dict(row) for row in self.adapter.db.query(
            "SELECT * FROM chapter_rollup_projections ORDER BY projection_uid")]
        candidate = self.adapter.create_draft(
            "b1", "scene", "sc1", "New accepted text with no generated summary.",
            self.adapter.get_state_version("b1"))
        accepted = self.adapter.accept_draft(
            "b1", "scene", "sc1", candidate["draft_uid"],
            self.adapter.get_state_version("b1"))
        self.assertEqual(accepted["accepted_draft_uid"], candidate["draft_uid"])
        after = [dict(row) for row in self.adapter.db.query(
            "SELECT * FROM chapter_rollup_projections ORDER BY projection_uid")]
        self.assertEqual(after, before)
        for kind in ("one_line", "detailed"):
            result = self.adapter.reconcile_chapter_scene_summary_rollup(
                "b1", "ch1", self.adapter.get_state_version("b1"), kind)
            self.assertEqual(result["status"], "waiting_for_sources")
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM chapter_rollup_sources")), 2)

    def test_scene_acceptance_eagerly_cancels_chapter_summary_work(self):
        chapter = self.adapter.create_draft(
            "b1", "chapter", "ch1", "Chapter working manuscript.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"))
        queued = self.adapter.enqueue_summary_generation(
            "b1", "chapter", "ch1", chapter["draft_uid"],
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        task = self.adapter.claim_memory_task()
        replacement = self.adapter.create_draft(
            "b1", "scene", "sc1", "Updated accepted scene content.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc1", replacement["draft_uid"],
            self.adapter.get_state_version("b1"))
        state = self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,hard_deadline_at "
            "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(state["status"], "cancelled")
        self.assertIsNone(state["lease_token"])
        self.assertIsNone(state["lease_expires_at"])
        self.assertIsNone(state["hard_deadline_at"])
        stale = {"summary_kind": "detailed", "summary_text": "Stale chapter summary.",
                 "source_draft_uid": chapter["draft_uid"],
                 "source_content_hash": chapter["content_hash"]}
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(
                task["task_uid"], task["lease_token"], stale)
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])


    def test_archive_structure_rejects_wrong_primary_key_order(self):
        db = self.adapter.db
        db.exec("DROP TABLE chapter_rollup_sources")
        db.exec("""CREATE TABLE chapter_rollup_sources (
            projection_uid TEXT NOT NULL REFERENCES chapter_rollup_projections(projection_uid) ON DELETE RESTRICT,
            position INTEGER NOT NULL CHECK(position>=0),
            scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
            order_index INTEGER NOT NULL,
            draft_uid TEXT NOT NULL REFERENCES writing_scene_drafts(draft_uid) ON DELETE RESTRICT,
            draft_hash TEXT NOT NULL CHECK(length(draft_hash)=64),
            summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
            summary_hash TEXT NOT NULL CHECK(length(summary_hash)=64),
            PRIMARY KEY(position,projection_uid), UNIQUE(projection_uid,scene_uid))""")
        db.commit()
        with self.assertRaisesRegex(StorageError,"column layout"):
            self.adapter._verify_rollup_archive()

    def test_archive_structure_rejects_same_named_noop_trigger(self):
        db = self.adapter.db
        name = "chapter_rollup_sources_no_delete"
        db.exec("DROP TRIGGER "+name)
        db.exec("CREATE TRIGGER "+name+" BEFORE DELETE ON chapter_rollup_sources BEGIN SELECT 1; END")
        db.commit()
        with self.assertRaises(StorageError):
            self.adapter._verify_rollup_archive()

    def test_archive_structure_rejects_wrong_lookup_column_order(self):
        db = self.adapter.db
        db.exec("DROP INDEX idx_rollup_lookup")
        db.exec("CREATE INDEX idx_rollup_lookup ON chapter_rollup_projections(chapter_uid,branch_uid,summary_kind,manifest_hash)")
        db.commit()
        with self.assertRaises(StorageError):
            self.adapter._verify_rollup_archive()

    def test_single_scene_rollup_reuses_projection_without_creating_chapter_projection(self):
        draft = self.accepted_scene("Accepted prose remains the only manuscript source.")
        self._put_scene_summary("sc1", draft, "A traveler enters the observatory.")
        version = self.adapter.get_state_version("b1")
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", version, summary_kind="detailed")
        self.assertEqual(snapshot["mode"], "reuse_scene_projection")
        self.assertFalse(snapshot["model_call_required"])
        self.assertFalse(snapshot["chapter_projection_created"])
        self.assertEqual(snapshot["source_content"], "A traveler enters the observatory.")
        self.assertTrue(self.adapter.validate_chapter_scene_summary_rollup_manifest(snapshot))
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])
        tampered = dict(snapshot)
        tampered["mode"] = "scene_summary_rollup"
        with self.assertRaises(VersionConflict):
            self.adapter.validate_chapter_scene_summary_rollup_manifest(tampered)
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "chapter", "ch1", "detailed"), [])


    def test_rollup_snapshot_transaction_is_released_after_success_and_failure(self):
        draft = self.accepted_scene("Accepted scene text for snapshot transaction.")
        version = self.adapter.get_state_version("b1")
        # Missing Projection fails inside the snapshot transaction and must roll it back.
        with self.assertRaises(VersionConflict):
            self.adapter.build_chapter_scene_summary_rollup_manifest(
                "b1", "ch1", version, summary_kind="detailed")
        self._put_scene_summary("sc1", draft, "A fresh scene summary.")
        snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
            "b1", "ch1", self.adapter.get_state_version("b1"), summary_kind="detailed")
        self.assertEqual(snapshot["mode"], "reuse_scene_projection")
        # A successful read snapshot must also commit/release its transaction so
        # the normal accepted-Draft lifecycle can immediately acquire the writer.
        replacement = self.adapter.create_draft(
            "b1", "scene", "sc1", "Replacement prose after snapshot.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", "sc1", replacement["draft_uid"],
            self.adapter.get_state_version("b1"))
        self.assertEqual(
            self.adapter.get_summary_projection("b1", "scene", "sc1", "detailed"), [])




    def _synopsis_task(self):
        version = self._archive_ready()
        queued = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        return version, queued, self.adapter.claim_memory_task()

    def _synopsis_result(self, task):
        return {"synopsis_text": "The traveler discovers a route.",
                "source_manifest_hash": task["source_content_hash"],
                "generator_version": task["model_id"],
                "profile_version": task["profile_version"]}

    def test_synopsis_real_enqueue_idempotency_and_completion(self):
        version, queued, task = self._synopsis_task()
        again = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        self.assertFalse(again["created"])
        self.assertEqual(again["task_uid"], queued["task_uid"])
        self.assertEqual(task["task_uid"], queued["task_uid"])
        self.assertTrue(task["input_payload"]["model_call_required"])
        self.assertFalse(task["input_payload"]["chapter_projection_created"])
        self.assertEqual(task["input_payload"]["summary_kind"], "detailed")
        result = self._synopsis_result(task)
        done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.adapter.get_current_chapter_llm_synopsis(task["task_uid"]), result)
        row = self.adapter.db.query("SELECT * FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
        self.assertEqual(row["result_hash"], hashlib.sha256(row["result_payload"].encode()).hexdigest())
        self.assertFalse(self.adapter.db.query("SELECT * FROM chapter_rollup_projections"))
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)

    def test_synopsis_rejects_single_scene_and_rolls_back(self):
        first = self.accepted_scene("Single scene.")
        self._put_scene_summary("sc1", first, "Single summary.")
        with self.assertRaises(StorageError):
            self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", self.adapter.get_state_version("b1"))
        self.assertFalse(self.adapter.db.conn.in_transaction)
        self.assertFalse(self.adapter.db.query("SELECT * FROM memory_outbox"))

    def test_synopsis_invalid_result_and_identity_are_quarantined(self):
        version = self._archive_ready()
        for mutation in ("extra", "hash", "model", "profile", "oversize"):
            with self.subTest(mutation=mutation):
                queued = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version, profile_version=mutation)
                task = self.adapter.claim_memory_task()
                result = self._synopsis_result(task)
                if mutation == "extra": result["unexpected"] = True
                if mutation == "hash": result["source_manifest_hash"] = "0" * 64
                if mutation == "model": result["generator_version"] = "wrong"
                if mutation == "profile": result["profile_version"] = "wrong"
                if mutation == "oversize": result["synopsis_text"] = "x" * 200000
                done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
                self.assertEqual(done["status"], "quarantined")
                self.assertIsNone(self.adapter.get_current_chapter_llm_synopsis(task["task_uid"]))
                row = self.adapter.db.query("SELECT status,result_payload,lease_token FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
                self.assertEqual(row["status"], "quarantined")
                self.assertIsNone(row["result_payload"])
                self.assertIsNone(row["lease_token"])

    def test_synopsis_stale_projection_cancels_leased_task(self):
        version, queued, task = self._synopsis_task()
        source = task["input_payload"]["manifest"]["scenes"][0]
        self.adapter.db.exec("UPDATE memory_summaries SET status='stale' WHERE summary_uid=?", (source["summary_uid"],))
        self.adapter.db.commit()
        done = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], self._synopsis_result(task))
        self.assertEqual(done["status"], "cancelled")
        self.assertIsNone(self.adapter.get_current_chapter_llm_synopsis(task["task_uid"]))

    def test_synopsis_lease_fencing_across_connections(self):
        version, queued, task = self._synopsis_task()
        other = Adapter(self.path, REGISTRY)
        try:
            self.assertIsNone(other.claim_memory_task())
            with self.assertRaises(VersionConflict):
                other.complete_memory_task(task["task_uid"], "wrong-token", self._synopsis_result(task))
            self.assertEqual(other.complete_memory_task(task["task_uid"], task["lease_token"], self._synopsis_result(task))["status"], "completed")
            self.assertEqual(self.adapter.get_current_chapter_llm_synopsis(task["task_uid"]), self._synopsis_result(task))
        finally:
            other.close()

    def test_synopsis_completed_result_hidden_after_source_change(self):
        version, queued, task = self._synopsis_task()
        self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], self._synopsis_result(task))
        self.adapter.move_writing_object(
            "b1", "scene", "sc1", "chapter", "ch1", 1,
            self.adapter.get_state_version("b1"),
            "Invalidate the completed synopsis by reordering")
        self.assertIsNone(self.adapter.get_current_chapter_llm_synopsis(task["task_uid"]))
        row = self.adapter.db.query("SELECT status,result_payload FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
        self.assertEqual(row["status"], "completed")
        self.assertIsNotNone(row["result_payload"])


    def test_synopsis_worker_transport_runs_outside_transaction(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        from novelforge_runtime.providers import load_provider_config
        version, queued, task = self._synopsis_task()
        def generate(config, source, profile, revision, checkpoint):
            self.assertFalse(self.adapter.db.conn.in_transaction)
            self.assertIn("First summary.", source)
            checkpoint()
            return "A generated chapter synopsis."
        result = run_chapter_synopsis(self.adapter, task, generate)
        self.assertEqual(result["status"], "completed")

    def test_synopsis_worker_rejects_tampered_claim_before_transport(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        version, queued, task = self._synopsis_task()
        task["input_payload"]["source_content"] = "Tampered source"
        def forbidden(*args):
            self.fail("transport called with invalid snapshot")
        result = run_chapter_synopsis(self.adapter, task, forbidden)
        self.assertEqual(result["status"], "quarantined")
        row = self.adapter.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",
                                    (task["task_uid"],))[0]
        self.assertEqual(row["status"], "quarantined")
        self.assertIsNone(row["lease_token"])

    def test_synopsis_worker_configuration_io_failure_retries_safely(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        version, queued, task = self._synopsis_task()
        def unavailable(**kwargs):
            raise OSError("private filesystem path")
        def forbidden(*args):
            self.fail("transport called without configuration")
        result = run_chapter_synopsis(self.adapter, task, forbidden, config_loader=unavailable)
        self.assertEqual(result["status"], "retry_wait")
        row = self.adapter.db.query("SELECT status,last_error,lease_token FROM memory_outbox WHERE task_uid=?",
                                    (task["task_uid"],))[0]
        self.assertEqual(row["status"], "retry_wait")
        self.assertNotIn("private", row["last_error"])
        self.assertIsNone(row["lease_token"])

    def test_synopsis_worker_stale_source_cancels_before_transport(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis, SynopsisLeaseLost
        version, queued, task = self._synopsis_task()
        self.accepted_scene("Replacement after synopsis claim.")
        def forbidden(*args):
            self.fail("transport called after source replacement")
        with self.assertRaises(SynopsisLeaseLost):
            run_chapter_synopsis(self.adapter, task, forbidden)
        row = self.adapter.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",
                                    (task["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["lease_token"])

    def test_synopsis_worker_provider_drift_never_calls_transport(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        from novelforge_runtime.providers import load_provider_config
        version, queued, task = self._synopsis_task()
        def drift(**kwargs):
            config = load_provider_config(**kwargs)
            config["model"] = "different-model"
            return config
        def forbidden(*args):
            self.fail("transport called after provider drift")
        result = run_chapter_synopsis(self.adapter, task, forbidden, config_loader=drift)
        self.assertEqual(result["status"], "quarantined")

    def test_synopsis_worker_transport_failure_retries_without_raw_error(self):
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        version, queued, task = self._synopsis_task()
        def fail(*args):
            raise RuntimeError("secret transport detail")
        result = run_chapter_synopsis(self.adapter, task, fail)
        self.assertEqual(result["status"], "retry_wait")
        row = self.adapter.db.query("SELECT status,last_error,lease_token FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
        self.assertEqual(row["status"], "retry_wait")
        self.assertNotIn("secret", row["last_error"])
        self.assertIsNone(row["lease_token"])

    def test_synopsis_heartbeat_at_expiry_before_reclaim_is_rejected(self):
        _, queued, task = self._synopsis_task()
        expiry = task["lease_expires_at"]
        self.assertTrue(self.adapter.heartbeat_memory_task(task["task_uid"], task["lease_token"], now=expiry-1))
        before = dict(self.adapter.db.query("SELECT * FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0])
        self.assertFalse(self.adapter.heartbeat_memory_task(task["task_uid"], task["lease_token"], now=before["lease_expires_at"]))
        after = dict(self.adapter.db.query("SELECT * FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0])
        self.assertEqual(after["lease_expires_at"], before["lease_expires_at"])
        self.assertEqual(after["lease_token"], before["lease_token"])
        self.assertEqual(after["status"], "leased")
        self.assertEqual(queued["task_uid"], task["task_uid"])

    def test_four_workers_race_for_one_synopsis_claim(self):
        version = self._archive_ready()
        queued = self.adapter.enqueue_chapter_llm_synopsis("b1", "ch1", version)
        adapters = [Adapter(self.path, REGISTRY) for _ in range(4)]
        barrier = threading.Barrier(4)
        lock = threading.Lock()
        outcomes = []
        def claim(adapter):
            try:
                barrier.wait(timeout=15)
                value = adapter.claim_memory_task()
                outcome = ("claimed", value["task_uid"]) if value else ("empty", None)
            except Exception as exc:
                outcome = ("error", repr(exc))
            with lock:
                outcomes.append(outcome)
        threads = [threading.Thread(target=claim, args=(adapter,)) for adapter in adapters]
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(len(outcomes), 4)
            self.assertFalse([o for o in outcomes if o[0] == "error"], outcomes)
            self.assertEqual([o for o in outcomes if o[0] == "claimed"], [("claimed", queued["task_uid"])])
            self.assertEqual(sum(o[0] == "empty" for o in outcomes), 3)
            row = dict(self.adapter.db.query("SELECT status,attempts FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0])
            self.assertEqual((row["status"], row["attempts"]), ("leased", 1))
        finally:
            for adapter in adapters:
                adapter.close()

    def test_synopsis_scene_acceptance_rejects_old_completion_without_result(self):
        _, queued, task = self._synopsis_task()
        self.accepted_scene("Replacement while synopsis worker holds its lease.")
        result = self._synopsis_result(task)
        try:
            outcome = self.adapter.complete_memory_task(task["task_uid"], task["lease_token"], result)
        except VersionConflict:
            outcome = None
        if outcome is not None:
            self.assertEqual(outcome["status"], "cancelled")
        row = dict(self.adapter.db.query("SELECT status,result_payload,result_hash FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0])
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["result_payload"])
        self.assertIsNone(row["result_hash"])
        self.assertIsNone(self.adapter.get_current_chapter_llm_synopsis(queued["task_uid"]))


    def test_auto_synopsis_dispatch_is_opt_in_and_waits_for_all_scene_summaries(self):
        first = self.accepted_scene("First accepted prose.")
        self._add_second_accepted_scene()
        self.assertEqual(
            self.adapter.get_chapter_synopsis_dispatch(),
            {"enabled": False, "profile_id": "summary", "profile_version": "1"})
        self._put_scene_summary("sc1", first, "First summary.")
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM memory_outbox WHERE task_type=?",
            (self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS,)))
        setting = self.adapter.set_chapter_synopsis_dispatch(
            True, profile_id="summary", profile_version="auto-1")
        self.assertEqual(setting["enabled"], True)
        from unittest.mock import patch
        config = {"id":"test-provider","type":"openai_compatible","model":"test-model",
                  "base_url":"http://localhost:1234/v1","sampling_mode":"profile",
                  "sampling_overrides":{},"system_prompt_lang":"en","chat_path":"/chat/completions",
                  "models_path":"/models","reasoning":False,"capabilities":{}}
        with patch("novelforge_runtime.providers.load_provider_config", return_value=config):
            self.adapter.put_summary_projection(
                "b1","scene","sc2","detailed",
                self.adapter.db.query(
                    "SELECT accepted_draft_uid FROM writing_object_state "
                    "WHERE branch_uid='b1' AND object_type='scene' AND object_uid='sc2'")[0]["accepted_draft_uid"],
                self.adapter.db.query(
                    "SELECT content_hash FROM writing_scene_drafts "
                    "WHERE branch_uid='b1' AND scene_uid='sc2' AND status='accepted'")[0]["content_hash"],
                self.adapter.get_state_version("b1"),"Second summary.")
            tasks = self.adapter.db.query(
                "SELECT * FROM memory_outbox WHERE task_type=?",
                (self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS,))
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["status"], "pending")
        self.assertEqual(tasks[0]["profile_version"], "auto-1")
        self.assertEqual(tasks[0]["pin_policy"], "strict")
        self.assertEqual(self.adapter.get_current_chapter_llm_synopsis(tasks[0]["task_uid"]), None)
        with patch("novelforge_runtime.providers.load_provider_config", return_value=config):
            duplicate = self.adapter.reconcile_auto_chapter_synopsis("b1","ch1","detailed")
        self.assertFalse(duplicate["created"])
        self.assertEqual(len(self.adapter.db.query(
            "SELECT * FROM memory_outbox WHERE task_type=?",
            (self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS,))), 1)

    def test_observer_fallback_blocks_auto_synopsis_and_recovery_allows_it(self):
        from novelforge_runtime.observer_facade import RuntimeObserverFacade
        from unittest.mock import patch
        first = self.accepted_scene("First accepted prose.")
        self._add_second_accepted_scene()
        self.adapter.set_chapter_synopsis_dispatch(True, profile_version="recovery-1")
        observer = RuntimeObserverFacade(self.path)
        for _ in range(3):
            observer.on_llm_task_finished(duration_ms=1, schema_valid=False)
        self.assertTrue(observer.should_use_deterministic_rollup_fallback())
        self._put_scene_summary("sc1", first, "First summary.")
        second_uid = self.adapter.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state "
            "WHERE branch_uid='b1' AND object_type='scene' AND object_uid='sc2'")[0]["accepted_draft_uid"]
        second_hash = self.adapter.db.query(
            "SELECT content_hash FROM writing_scene_drafts WHERE draft_uid=?",
            (second_uid,))[0]["content_hash"]
        config = {"id":"test-provider","type":"openai_compatible","model":"test-model",
                  "base_url":"http://localhost:1234/v1","sampling_mode":"profile",
                  "sampling_overrides":{},"system_prompt_lang":"en","chat_path":"/chat/completions",
                  "models_path":"/models","reasoning":False,"capabilities":{}}
        with patch("novelforge_runtime.providers.load_provider_config", return_value=config):
            self.adapter.put_summary_projection(
                "b1","scene","sc2","detailed",second_uid,second_hash,
                self.adapter.get_state_version("b1"),"Second summary.")
        self.assertFalse(self.adapter.db.query(
            "SELECT 1 FROM memory_outbox WHERE task_type=?",
            (self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS,)))
        for n in range(6):
            observer.on_llm_task_finished(duration_ms=1, schema_valid=True,
                                          output_text="Distinct valid synopsis %d." % n)
        self.assertFalse(observer.should_use_deterministic_rollup_fallback())
        with patch("novelforge_runtime.providers.load_provider_config", return_value=config):
            recovered = self.adapter.reconcile_auto_chapter_synopsis("b1","ch1","detailed")
        self.assertTrue(recovered["created"])
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM memory_outbox WHERE task_type=?",
            (self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS,))[0]["n"], 1)
        observer.close()




    def test_manual_queue_run_fails_closed_without_stranding_a_fake_lease(self):
        draft = self.accepted_scene("Accepted source for dispatch boundary.")
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", "sc1", draft["draft_uid"],
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        before = dict(self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,hard_deadline_at,attempts "
            "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0])
        from novelforge_runtime.web_maintenance import handle_memory_queue_run_post
        class Handler:
            response = None
            def _send(self, status, payload):
                self.response = (status, payload)
        handler = Handler()
        handle_memory_queue_run_post(handler, self.adapter, {
            "branch_uid": "b1", "task_type": "generate_summary", "batch": 10,
        })
        self.assertEqual(handler.response[0], 503)
        self.assertFalse(handler.response[1]["dispatch_available"])
        self.assertEqual(handler.response[1]["dispatched"], 0)
        after = dict(self.adapter.db.query(
            "SELECT status,lease_token,lease_expires_at,hard_deadline_at,attempts "
            "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0])
        self.assertEqual(after, before)
        self.assertEqual(after["status"], "pending")
        self.assertIsNone(after["lease_token"])

    def test_runner_status_reports_no_worker_and_counts_chapter_synopsis_tasks(self):
        first = self.accepted_scene("First accepted prose.")
        self._add_second_accepted_scene()
        self.adapter.set_chapter_synopsis_dispatch(True, profile_version="runner-test-1")
        from unittest.mock import patch
        config = {"id":"test-provider","type":"openai_compatible","model":"test-model",
                  "base_url":"http://localhost:1234/v1","sampling_mode":"profile",
                  "sampling_overrides":{},"system_prompt_lang":"en","chat_path":"/chat/completions",
                  "models_path":"/models","reasoning":False,"capabilities":{}}
        self._put_scene_summary("sc1", first, "First summary.")
        second_uid = self.adapter.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state "
            "WHERE branch_uid='b1' AND object_type='scene' AND object_uid='sc2'")[0]["accepted_draft_uid"]
        second_hash = self.adapter.db.query(
            "SELECT content_hash FROM writing_scene_drafts WHERE draft_uid=?",
            (second_uid,))[0]["content_hash"]
        with patch("novelforge_runtime.providers.load_provider_config", return_value=config):
            self.adapter.put_summary_projection(
                "b1", "scene", "sc2", "detailed", second_uid, second_hash,
                self.adapter.get_state_version("b1"), "Second summary.")
        from novelforge_runtime.web_maintenance import handle_memory_queue_runner_get
        class Handler:
            response = None
            def _send(self, status, payload):
                self.response = (status, payload)
        handler = Handler()
        handle_memory_queue_runner_get(handler, self.adapter, {"branch_uid": ["b1"]})
        self.assertEqual(handler.response[0], 200)
        payload = handler.response[1]
        self.assertFalse(payload["dispatch_available"])
        self.assertEqual(payload["worker_state"], "not_connected")
        self.assertTrue(payload["dispatch"]["enabled"])
        self.assertEqual(
            payload["counts"].get(self.adapter.MEMORY_TASK_CHAPTER_SYNOPSIS + ":pending"), 1)


class RollupReconciliationBoundaryTests(unittest.TestCase):
    """Contract-level tests independent of provider configuration and wall time."""

    def test_explicit_reconciliation_rejects_coercible_versions_before_begin(self):
        from unittest.mock import Mock
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        api = ChapterRollupArchiveMixin()
        api.db = Mock()
        for version in (None, True, False, "1", 1.0, -1):
            for method in (api.reconcile_chapter_scene_summary_rollup,
                           api.reconcile_chapter_scene_summary_rollups):
                with self.subTest(version=version, method=method.__name__):
                    with self.assertRaises(ValueError):
                        method("branch", "chapter", version)
        api.db.begin.assert_not_called()

    def test_two_kind_failure_rolls_back_without_commit(self):
        from unittest.mock import Mock
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        api = ChapterRollupArchiveMixin()
        api.db = Mock()
        api._schedule_chapter_rollup_in_transaction = Mock(
            side_effect=[{"status": "created"}, RuntimeError("injected second-kind failure")])
        with self.assertRaisesRegex(RuntimeError, "injected second-kind failure"):
            api.reconcile_chapter_scene_summary_rollups("branch", "chapter", 7)
        self.assertEqual([c.args[-1] for c in api._schedule_chapter_rollup_in_transaction.call_args_list],
                         ["one_line", "detailed"])
        api.db.begin.assert_called_once()
        api.db.rollback.assert_called_once()
        api.db.commit.assert_not_called()

    def test_waiting_is_normal_and_commits_both_results(self):
        from unittest.mock import Mock
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        api = ChapterRollupArchiveMixin()
        api.db = Mock()
        expected = [{"status": "waiting_for_sources"}, {"status": "reused"}]
        api._schedule_chapter_rollup_in_transaction = Mock(side_effect=expected)
        result = api.reconcile_chapter_scene_summary_rollups("branch", "chapter", 0)
        self.assertEqual(result, dict(zip(("one_line", "detailed"), expected)))
        api.db.commit.assert_called_once()
        api.db.rollback.assert_not_called()




if __name__ == "__main__":
    unittest.main()
