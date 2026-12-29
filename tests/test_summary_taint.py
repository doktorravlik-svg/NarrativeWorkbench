"""Branch Summary taint, author-only purge and worker fencing tests."""
import hashlib
import os
import sqlite3
import tempfile
import unittest

from novelforge_adapter import Adapter, StorageError, VersionConflict, SCHEMA_VERSION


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
        with self.assertRaises(StorageError):
            self.adapter.purge_author_only_ledger_record(
                "b1","public-1",self.adapter.get_state_version("b1"),1,"author","must reject")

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
