"""Durable Summary queue integration tests for Adapter 0.1.26."""
import hashlib
import os
import tempfile
import threading
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novelforge_adapter import Adapter, SCHEMA_VERSION, VersionConflict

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

    def tearDown(self):
        self.adapter.close()
        for suffix in ("","-wal","-shm"):
            try: os.unlink(self.path+suffix)
            except OSError: pass

    def accepted_scene(self, content):
        d = self.adapter.create_draft("b1","scene","sc1",content,self.adapter.get_state_version("b1"))
        self.adapter.accept_draft("b1","scene","sc1",d["draft_uid"],self.adapter.get_state_version("b1"))
        return d

    def test_schema_026_and_atomic_summary_completion(self):
        self.assertEqual(SCHEMA_VERSION,"0.1.26")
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



if __name__ == "__main__":
    unittest.main()
