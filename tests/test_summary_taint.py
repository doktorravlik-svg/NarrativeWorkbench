"""Branch Summary taint, author-only purge and worker fencing tests."""
import hashlib
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from novelforge_adapter import (Adapter, LedgerPurgeBlocked, NotFoundError,
                                StorageError, VersionConflict, SCHEMA_VERSION)


class SummaryTaintTests(unittest.TestCase):
    def setUp(self):
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        self.path = f.name
        self.adapter = Adapter(self.path, {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{}})
        self.adapter.ensure_branch("b1","story","chat")
        p = self.adapter.create_writing_object("b1","project","Story")
        b = self.adapter.create_writing_object("b1","book","Book",p["project_uid"])
        self.chapter = self.adapter.create_writing_object("b1","chapter","Chapter",b["book_uid"])
        self.scene = self.adapter.create_writing_object("b1","scene","Scene",self.chapter["chapter_uid"])
        self.draft = self.adapter.create_draft("b1","scene",self.scene["scene_uid"],
            "A traveler enters an observatory.",self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1","scene",self.scene["scene_uid"],
            self.draft["draft_uid"],self.adapter.get_state_version("b1"))

    def tearDown(self):
        self.adapter.close()
        for suffix in ("","-wal","-shm"):
            try: os.unlink(self.path+suffix)
            except OSError: pass

    def add_author_only(self, uid="secret-1"):
        digest = hashlib.sha256(("private:"+uid).encode()).hexdigest()
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,was_value,now_value,cause,certainty,assertion_status,lifecycle_state,known_by,visibility,epistemic_role,content_hash) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (uid,"b1","b1|"+uid,"secret","secret","immutable","unknown","private knowledge",
             "author-only purge test","confirmed","active","active","[]","author_only","author_knowledge",digest))
        self.adapter.db.commit()
        return digest

    def add_summary(self):
        return self.adapter.put_summary_projection(
            "b1","scene",self.scene["scene_uid"],"detailed",self.draft["draft_uid"],
            self.draft["content_hash"],self.adapter.get_state_version("b1"),
            "The traveler finds a private hidden message.")["summary_uid"]

    def purge(self, uid="secret-1"):
        version = self.adapter.get_state_version("b1")
        return self.adapter.purge_author_only_ledger_record(
            "b1",uid,version,1,actor="author",reason="approved privacy purge",now=100)

    def test_schema_and_append_only_audit(self):
        self.assertEqual(SCHEMA_VERSION,"0.2.10")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint")[0]["n"],0)
        self.add_author_only()
        self.purge()
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("DELETE FROM branch_summary_taint_audit")
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE branch_summary_taint_audit SET reason='changed'")

    def test_purge_taints_branch_invalidates_summaries_and_fences_worker(self):
        summary_uid = self.add_summary()
        queued = self.adapter.enqueue_summary_generation(
            "b1","scene",self.scene["scene_uid"],self.draft["draft_uid"],
            self.adapter.get_state_version("b1"),summary_kind="one_line")
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"],queued["task_uid"])
        self.add_author_only()
        result = self.purge()
        self.assertTrue(result["deleted"])
        self.assertTrue(result["summary_taint"]["active"])
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"],0)
        state = self.adapter.db.query(
            "SELECT generation,active,taint_state_version FROM branch_summary_taint WHERE branch_uid='b1'")[0]
        self.assertEqual((state["generation"],state["active"]),(1,1))
        self.assertEqual(self.adapter.get_summary_projection(
            "b1","scene",self.scene["scene_uid"],"detailed"),[])
        task_state = self.adapter.db.query(
            "SELECT status FROM memory_outbox WHERE task_uid=?",(task["task_uid"],))[0]["status"]
        self.assertEqual(task_state,"cancelled")
        worker_result = {"summary_kind":"one_line","summary_text":"Stale output",
                         "source_draft_uid":self.draft["draft_uid"],
                         "source_content_hash":self.draft["content_hash"]}
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(task["task_uid"],task["lease_token"],worker_result)
        with self.assertRaises(StorageError):
            self.adapter.enqueue_summary_generation(
                "b1","scene",self.scene["scene_uid"],self.draft["draft_uid"],
                self.adapter.get_state_version("b1"),summary_kind="one_line")
        with self.assertRaises(StorageError):
            self.adapter.put_summary_projection(
                "b1","scene",self.scene["scene_uid"],"detailed",self.draft["draft_uid"],
                self.draft["content_hash"],self.adapter.get_state_version("b1"),"Must not publish")
        self.assertEqual(self.adapter.db.query(
            "SELECT status FROM memory_summaries WHERE summary_uid=?",(summary_uid,))[0]["status"],"stale")

    def test_trusted_clear_requires_clean_sources_and_manifest(self):
        self.add_summary()
        self.add_author_only()
        self.purge()
        version = self.adapter.get_state_version("b1")
        manifest = self.adapter.build_summary_rebuild_manifest("b1",version)
        with self.assertRaises(VersionConflict):
            self.adapter.clear_summary_taint_after_rebuild(
                "b1",version,"0"*64,"author","rebuild checked")
        cleared = self.adapter.clear_summary_taint_after_rebuild(
            "b1",version,manifest["manifest_hash"],"author","accepted sources revalidated",now=200)
        self.assertEqual(cleared["status"],"cleared")
        self.assertFalse(self.adapter._summary_taint_state("b1")["active"])
        self.assertEqual(self.adapter.get_summary_projection(
            "b1","scene",self.scene["scene_uid"],"detailed"),[])
        self.assertEqual(self.adapter.clear_summary_taint_after_rebuild(
            "b1",cleared["state_version"],manifest["manifest_hash"],"author","idempotent retry")["status"],
            "already_clear")

    def test_remaining_author_only_record_blocks_trusted_clear(self):
        self.add_author_only("secret-1")
        self.add_author_only("secret-2")
        self.purge("secret-1")
        with self.assertRaises(StorageError):
            self.adapter.build_summary_rebuild_manifest("b1",self.adapter.get_state_version("b1"))

    def test_non_author_only_purge_is_rejected(self):
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,cause,certainty,assertion_status,lifecycle_state,visibility,epistemic_role,content_hash) "
            "VALUES('public-1','b1','b1|public-1','item','owner','mutable','test','confirmed','active','active','character','world_fact',?)",
            ("a"*64,))
        self.adapter.db.commit()
        preview = self.adapter.preview_author_only_ledger_purge("b1", "public-1")
        self.assertFalse(preview["eligible"])
        self.assertEqual(preview["blockers"], [{"code": "not_author_only", "count": 1}])
        with self.assertRaises(StorageError):
            self.adapter.purge_author_only_ledger_record(
                "b1","public-1",self.adapter.get_state_version("b1"),1,"author","must reject")
        with self.assertRaises(NotFoundError):
            self.adapter.preview_author_only_ledger_purge("b1", "missing-record")

    def test_purge_failure_rolls_back_ledger_delete_and_taint(self):
        self.add_summary()
        self.add_author_only()
        version = self.adapter.get_state_version("b1")
        with mock.patch.object(
                self.adapter, "_record_summary_taint_in_transaction",
                side_effect=StorageError("simulated taint failure")):
            with self.assertRaises(StorageError):
                self.adapter.purge_author_only_ledger_record(
                    "b1", "secret-1", version, 1, actor="author",
                    reason="approved privacy purge", now=100)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"], 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint")[0]["n"], 0)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint_audit")[0]["n"], 0)
        self.assertEqual(self.adapter.db.query(
            "SELECT status FROM memory_summaries WHERE branch_uid='b1'")[0]["status"], "ready")
        self.assertEqual(self.adapter.get_state_version("b1"), version)

    def test_purge_dependency_history_returns_structured_blockers(self):
        self.add_author_only("secret-1")
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,cause,certainty,assertion_status,lifecycle_state,visibility,epistemic_role,content_hash) "
            "VALUES('public-1','b1','b1|public-1','item','owner','mutable','test','confirmed','active','active','character','world_fact',?)",
            ("a"*64,))
        self.adapter.db.commit()
        version = self.adapter.get_state_version("b1")
        self.assertEqual(self.adapter.add_record_dependency(
            "b1", "secret-1", "public-1", version, reason="depends on secret"), "committed")
        preview = self.adapter.preview_author_only_ledger_purge("b1", "secret-1")
        self.assertFalse(preview["eligible"])
        self.assertEqual([item["code"] for item in preview["blockers"]],
                         ["record_dependencies", "record_dependency_audit"])
        self.assertEqual([item["count"] for item in preview["blockers"]], [1, 1])
        self.assertNotIn("private knowledge", str(preview))
        current = self.adapter.get_state_version("b1")
        with self.assertRaises(LedgerPurgeBlocked) as caught:
            self.adapter.purge_author_only_ledger_record(
                "b1", "secret-1", current, 1, actor="author", reason="must block")
        self.assertEqual([item["code"] for item in caught.exception.blockers],
                         ["record_dependencies", "record_dependency_audit"])
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"], 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint")[0]["n"], 0)
        self.assertEqual(self.adapter.get_state_version("b1"), current)

    def test_repeated_purge_is_safely_rejected_without_extra_taint(self):
        self.add_author_only()
        first = self.purge()
        self.assertTrue(first["deleted"])
        version = self.adapter.get_state_version("b1")
        with self.assertRaises(StorageError):
            self.adapter.purge_author_only_ledger_record(
                "b1", "secret-1", version, 1, actor="author", reason="retry")
        state = self.adapter.db.query(
            "SELECT generation,active,taint_state_version FROM branch_summary_taint "
            "WHERE branch_uid='b1'")[0]
        self.assertEqual((state["generation"], state["active"], state["taint_state_version"]),
                         (1, 1, first["state_version"]))
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint_audit "
            "WHERE branch_uid='b1' AND action='author_only_purge'")[0]["n"], 1)
        self.assertEqual(self.adapter.get_state_version("b1"), version)

    def test_taint_status_sources_and_rebuild_manifest_state(self):
        self.add_summary()
        self.add_author_only("secret-1")
        self.add_author_only("secret-2")
        before = self.adapter.get_summary_taint_status("b1")
        self.assertFalse(before["active"])
        self.assertEqual(before["generation"], 0)
        self.assertFalse(before["rebuild"]["required"])
        self.assertEqual(before["sources"], [])
        self.purge("secret-1")
        status = self.adapter.get_summary_taint_status("b1")
        self.assertTrue(status["active"])
        self.assertEqual(status["generation"], 1)
        self.assertEqual(status["taint_state_version"], self.adapter.get_state_version("b1"))
        self.assertEqual(status["sources"][-1]["action"], "author_only_purge")
        self.assertEqual(status["sources"][-1]["source_record_uid"], "secret-1")
        self.assertEqual(status["sources"][-1]["reason"], "approved privacy purge")
        self.assertEqual(status["sources"][-1]["source_content_hash"],
                         hashlib.sha256(b"private:secret-1").hexdigest())
        self.assertGreaterEqual(status["tainted_set"]["stale_summary_projections"], 1)
        self.assertFalse(status["rebuild"]["ready"])
        self.assertEqual([item["code"] for item in status["rebuild"]["blockers"]],
                         ["author_only_ledger_rows_remaining"])
        self.assertIsNone(status["rebuild"]["manifest_hash"])
        with self.assertRaises(StorageError):
            self.adapter.build_summary_rebuild_manifest("b1", status["state_version"])
        self.purge("secret-2")
        status = self.adapter.get_summary_taint_status("b1")
        self.assertTrue(status["rebuild"]["ready"])
        self.assertEqual(status["rebuild"]["blockers"], [])
        manifest = self.adapter.build_summary_rebuild_manifest("b1", status["state_version"])
        self.assertEqual(manifest["manifest_hash"], status["rebuild"]["manifest_hash"])
        self.assertEqual(manifest["manifest"]["taint_generation"], status["generation"])
        self.assertEqual(manifest["manifest"]["state_version"], status["state_version"])
        self.assertEqual(status["rebuild"]["source_count"], len(manifest["manifest"]["sources"]))
        self.assertTrue(all(len(source["content_hash"]) == 64
                            for source in manifest["manifest"]["sources"]))
        cleared = self.adapter.clear_summary_taint_after_rebuild(
            "b1", status["state_version"], manifest["manifest_hash"], "author",
            "accepted sources revalidated", now=300)
        self.assertEqual(cleared["status"], "cleared")
        after = self.adapter.get_summary_taint_status("b1")
        self.assertFalse(after["active"])
        self.assertFalse(after["rebuild"]["required"])
        self.assertEqual(after["cleared_by"], "author")
        self.assertEqual(after["clear_reason"], "accepted sources revalidated")
        self.assertEqual([row["action"] for row in after["sources"]],
                         ["author_only_purge", "author_only_purge", "trusted_rebuild"])
        with self.assertRaises(NotFoundError):
            self.adapter.get_summary_taint_status("missing-branch")

    def test_context_hidden_flags_and_summary_suppression_until_clear(self):
        policy = self.adapter.inspect_source_policy(
            "b1", "scene_draft", self.draft["draft_uid"])
        self.adapter.set_source_policy(
            "b1", "scene_draft", self.draft["draft_uid"], visibility="character",
            epistemic_role="world_fact", known_by=[], actor="author",
            reason="test classification", expected_revision=0,
            expected_source_hash=policy["source_hash"])
        self.add_summary()
        before = self.adapter.build_writing_context(
            "b1", pov_char="pov-a", participants=["pov-a"], object_type="scene",
            object_uid=self.scene["scene_uid"], budget=6000, mode="novel")
        self.assertIn("private hidden message", str(before["blocks"]))
        self.add_author_only()
        self.purge()
        rp = self.adapter.build_context("b1", "pov-a", ["pov-a"])
        self.assertTrue(rp["hidden_author_only"])
        self.assertTrue(rp["hidden_knowledge"])
        self.assertNotIn("private hidden message", str(rp["blocks"]))
        writing = self.adapter.build_writing_context(
            "b1", pov_char="pov-a", participants=["pov-a"], object_type="scene",
            object_uid=self.scene["scene_uid"], budget=6000, mode="novel")
        self.assertNotIn("private hidden message", str(writing["blocks"]))
        self.assertIn((self.scene["scene_uid"] + ":summary", "pov_filtered_summary"),
                      [tuple(item) for item in writing["dropped"]])
        self.assertEqual(self.adapter.get_summary_projection(
            "b1", "scene", self.scene["scene_uid"], "detailed", pov_char="pov-a",
            participants=["pov-a"]), [])
        version = self.adapter.get_state_version("b1")
        manifest = self.adapter.build_summary_rebuild_manifest("b1", version)
        self.adapter.clear_summary_taint_after_rebuild(
            "b1", version, manifest["manifest_hash"], "author",
            "rebuild verified", now=200)
        rp_after = self.adapter.build_context("b1", "pov-a", ["pov-a"])
        self.assertFalse(rp_after["hidden_author_only"])
        self.assertFalse(rp_after["hidden_knowledge"])
        self.adapter.put_summary_projection(
            "b1", "scene", self.scene["scene_uid"], "detailed",
            self.draft["draft_uid"], self.draft["content_hash"],
            self.adapter.get_state_version("b1"),
            "The traveler finds a public message.")
        writing_after = self.adapter.build_writing_context(
            "b1", pov_char="pov-a", participants=["pov-a"], object_type="scene",
            object_uid=self.scene["scene_uid"], budget=6000, mode="novel")
        self.assertIn("public message", str(writing_after["blocks"]))
        self.assertNotIn((self.scene["scene_uid"] + ":summary", "pov_filtered_summary"),
                         [tuple(item) for item in writing_after["dropped"]])

    def test_tainted_fork_does_not_copy_summaries_or_taint(self):
        self.add_summary()
        self.add_author_only()
        self.purge()
        self.adapter.ensure_branch("fork","story","chat",parent="b1")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM branch_summary_taint WHERE branch_uid='fork'")[0]["n"],0)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM memory_summaries WHERE branch_uid='fork'")[0]["n"],0)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM summaries WHERE branch_uid='fork' AND lifecycle_state='active'")[0]["n"],0)


if __name__ == "__main__":
    unittest.main()
