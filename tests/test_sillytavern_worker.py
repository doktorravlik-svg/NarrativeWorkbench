"""Smoke tests for the persistent SillyTavern JSONL worker."""
import json
import os
import time
from contextlib import contextmanager
import subprocess
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter.common import SCHEMA_VERSION, ADAPTER_RELEASE

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "sillytavern-server-plugin" / "worker.py"
REGISTRY = ROOT / "novelforge_fields.registry.json"


@contextmanager
def opened_database(path):
    db = sqlite3.connect(path)
    try:
        yield db
        db.commit()
    finally:
        db.close()


class SillyTavernWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        env = os.environ.copy()
        self.db_path = Path(self.temp.name) / "worker.sqlite3"
        self.policy_registry_path = Path(self.temp.name) / "world-info-policy-registry.json"
        env["NOVELFORGE_DB_PATH"] = str(self.db_path)
        env["NOVELFORGE_REGISTRY_PATH"] = str(REGISTRY)
        env["NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH"] = str(self.policy_registry_path)
        self.next_id = 1
        self.process = subprocess.Popen(
            [sys.executable, str(WORKER)], cwd=ROOT, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1)
        health = self.call("health")
        self.assertEqual(health["schema_version"], SCHEMA_VERSION)
        self.assertEqual(health["adapter_release"], ADAPTER_RELEASE)
        self.assertEqual(health["world_info_policy_registry_path"],
                         str(self.policy_registry_path.resolve()))

    def tearDown(self):
        if self.process.poll() is None:
            if self.process.stdin and not self.process.stdin.closed:
                self.process.stdin.close()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=5)
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            if stream and not stream.closed:
                stream.close()
        # On Windows, SQLite file locks can linger briefly after process exit.
        # Retry the temp-dir cleanup to avoid spurious PermissionError.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                self.temp.cleanup()
                return
            except PermissionError:
                time.sleep(0.3)
        import shutil
        shutil.rmtree(self.temp.name, ignore_errors=True)
        self.temp._closed = True

    def call(self, op, args=None):
        request_id = self.next_id
        self.next_id += 1
        self.process.stdin.write(json.dumps({"id": request_id, "op": op, "args": args or {}}, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        response = json.loads(self.process.stdout.readline())
        self.assertEqual(response["id"], request_id)
        if not response["ok"]:
            raise AssertionError(response["error"])
        return response["result"]

    def test_worker_records_observer_degradation_without_persisting_raw_prose(self):
        for index in range(3):
            result = self.call("record_memory_task_observation", {
                "duration_ms": 123.5, "schema_valid": False,
                "output_text": "private synopsis prose " * 120})
            # Observer hysteresis requires three consecutive unhealthy events.
            self.assertEqual(result["deterministic_fallback_active"], index == 2)
        with opened_database(self.db_path) as db:
            row = db.execute("SELECT value FROM meta WHERE key='observer_baseline'").fetchone()
        self.assertIsNotNone(row)
        self.assertNotIn("private synopsis prose", row[0])
        self.assertTrue(json.loads(row[0])["fallback"])
        with self.assertRaisesRegex(AssertionError, "schema_valid must be a boolean"):
            self.call("record_memory_task_observation", {
                "duration_ms": 1, "schema_valid": "false"})

    def test_worker_exposes_opt_in_chapter_synopsis_dispatch_settings(self):
        default = self.call("get_chapter_synopsis_dispatch")
        self.assertEqual(default, {
            "enabled": False, "profile_id": "summary", "profile_version": "1"})
        enabled = self.call("set_chapter_synopsis_dispatch", {
            "enabled": True, "profile_id": "chapter-long", "profile_version": "2"})
        self.assertEqual(enabled, {
            "enabled": True, "profile_id": "chapter-long", "profile_version": "2"})
        self.assertEqual(self.call("get_chapter_synopsis_dispatch"), enabled)
        disabled = self.call("set_chapter_synopsis_dispatch", {"enabled": False})
        self.assertFalse(disabled["enabled"])
        self.assertEqual(disabled["profile_id"], "summary")
        with self.assertRaisesRegex(AssertionError, "enabled must be a boolean"):
            self.call("set_chapter_synopsis_dispatch", {"enabled": "yes"})

    def test_persistent_worker_creates_freeform_candidate(self):
        self.call("ensure_branch", {"branch_uid":"b1", "story_uid":"s1", "chat_uid":"c1"})
        with opened_database(self.db_path) as db:
            db.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                       ("p1","s1","Project","","{}",1,1))
            db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                       ("book1","p1",None,"Book",0,"planned","{}",1,1))
            db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("chapter1","book1",None,1,0,"Chapter","planned",None,None,None,"{}",1,1))
            db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("scene1","chapter1",1,0,"Scene","planned",None,None,None,"{}",1,1))
        targets = self.call("list_writing_targets", {"branch_uid":"b1"})
        self.assertEqual([row["chapter_uid"] for row in targets["chapters"]], ["chapter1"])
        self.assertEqual([row["scene_uid"] for row in targets["scenes"]], ["scene1"])
        document = self.call("create_freeform_document", {
            "branch_uid":"b1", "document_uid":"doc1", "title":"Standalone"})
        self.assertEqual(document["document_uid"], "doc1")
        result = self.call("create_candidate_from_raw", {
            "branch_uid":"b1", "object_type":"freeform", "object_uid":"doc1",
            "raw_text":"Дождь застучал по крыше. Путник вошёл в дом.",
            "expected_version":1, "mode":"Novel", "task":"freeform_generation",
            "source_message_uid":"m1", "source_swipe_uid":"sw1", "source_revision":1,
            "capture_fidelity":"stream_snapshot_pre_cleanup"})
        self.assertEqual(result["status"], "candidate_created")
        self.assertEqual(result["candidate"]["document_uid"], "doc1")
        metadata = json.loads(result["candidate"]["metadata"])
        self.assertEqual(metadata["generation"]["capture_fidelity"], "stream_snapshot_pre_cleanup")
        drafts = self.call("list_freeform_drafts", {"branch_uid":"b1", "document_uid":"doc1"})
        self.assertEqual(len(drafts["drafts"]), 1)
        draft_uid = drafts["drafts"][0]["draft_uid"]
        reviewed = self.call("review_freeform_draft", {
            "branch_uid":"b1", "document_uid":"doc1", "draft_uid":draft_uid})
        self.assertEqual(reviewed["status"], "review")
        accepted = self.call("accept_freeform_draft", {
            "branch_uid":"b1", "document_uid":"doc1", "draft_uid":draft_uid})
        self.assertEqual(accepted["status"], "accepted")

    def test_worker_creates_and_reviews_scene_candidate(self):
        self.call("ensure_branch", {"branch_uid":"scene-branch", "story_uid":"scene-story", "chat_uid":"scene-chat"})
        with sqlite3.connect(self.db_path) as db:
            db.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                       ("scene-project","scene-story","Project","","{}",1,1))
            db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                       ("scene-book","scene-project",None,"Book",0,"planned","{}",1,1))
            db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("scene-chapter","scene-book",None,1,0,"Chapter","planned",None,None,None,"{}",1,1))
            db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("scene-target","scene-chapter",1,0,"Scene","planned",None,None,None,"{}",1,1))
        result = self.call("create_candidate_from_raw", {
            "branch_uid":"scene-branch", "object_type":"scene", "object_uid":"scene-target",
            "raw_text":"Герой остановился у ворот.",
            "mode":"Novel", "task":"scene_generation",
            "source_message_uid":"scene-message", "source_swipe_uid":"scene-swipe", "source_revision":1})
        self.assertEqual(result["status"], "candidate_created")
        drafts = self.call("list_drafts", {
            "branch_uid":"scene-branch", "object_type":"scene", "object_uid":"scene-target"})
        self.assertEqual(len(drafts["drafts"]), 1)
        reviewed = self.call("review_draft", {
            "branch_uid":"scene-branch", "object_type":"scene", "object_uid":"scene-target",
            "draft_uid":drafts["drafts"][0]["draft_uid"]})
        self.assertEqual(reviewed["status"], "review")

    def test_rp_turn_persists_state_without_creating_manuscript_candidate(self):
        self.call("ensure_branch", {"branch_uid":"rp-branch", "story_uid":"rp-story", "chat_uid":"rp-chat"})
        raw = """Кай открыл дверь и вошёл в зал.
[EVENT|E1|Day 1, 10:05|chr_a|открыл дверь|дверь открыта|Кай вошёл в зал|P1]
[TRACKER_UPDATE]
type: item
id: key_a
field: owner
scope: mutable
ref: E1
was: nobody
now: chr_a
cause: Кай открыл дверь
when: Day 1, 10:05
certainty: confirmed
status: active
[/TRACKER_UPDATE]"""
        result = self.call("orchestrate_strict", {
            "branch_uid":"rp-branch", "message_uid":"rp-message", "swipe_uid":"rp-swipe",
            "source_revision":1, "raw_text":raw, "mode":"RP", "task":"rp_turn",
            "persist_state":True})
        self.assertEqual(result["commit"], "committed")
        self.assertEqual(result["validation"]["status"], "valid")
        with sqlite3.connect(self.db_path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE branch_uid='rp-branch'").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ledger WHERE branch_uid='rp-branch'").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM writing_freeform_drafts WHERE branch_uid='rp-branch'").fetchone()[0], 0)
        self.assertEqual(self.process.poll(), None)


    def test_worker_exposes_durable_memory_queue_operations(self):
        self.call("ensure_branch", {"branch_uid":"queue-branch", "story_uid":"queue-story", "chat_uid":"queue-chat"})
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "INSERT INTO messages(message_uid,branch_uid,current_revision,current_swipe_uid,content_hash) "
                "VALUES('queue-message','queue-branch',1,'queue-swipe',?)", ("a" * 64,))
            db.execute(
                "INSERT INTO message_revisions(message_uid,branch_uid,swipe_uid,revision,source_state_version,"
                "content_hash,parsed_payload,lifecycle_state,created_at) "
                "VALUES('queue-message','queue-branch','queue-swipe',1,0,?,'{}','active',1)", ("a" * 64,))
        document = self.call("create_freeform_document", {
            "branch_uid":"queue-branch", "document_uid":"queue-doc", "title":"Queue test"})
        self.assertEqual(document["document_uid"], "queue-doc")
        version = self.call("get_state_version", {"branch_uid":"queue-branch"})["state_version"]
        candidate = self.call("create_candidate_from_raw", {
            "branch_uid":"queue-branch", "object_type":"freeform", "object_uid":"queue-doc",
            "raw_text":"The traveller found a brass key.",
            "expected_version":version, "mode":"Novel", "task":"freeform_generation",
            "source_message_uid":"queue-message", "source_swipe_uid":"queue-swipe", "source_revision":1})
        self.assertEqual(candidate["status"], "candidate_created")
        drafts = self.call("list_freeform_drafts", {
            "branch_uid":"queue-branch", "document_uid":"queue-doc"})
        draft_uid = drafts["drafts"][0]["draft_uid"]
        version = self.call("get_state_version", {"branch_uid":"queue-branch"})["state_version"]
        queued = self.call("enqueue_memory_extraction", {
            "branch_uid":"queue-branch", "target_type":"freeform", "target_uid":"queue-doc",
            "draft_uid":draft_uid, "source_message_uid":"queue-message",
            "source_swipe_uid":"queue-swipe", "source_revision":1,
            "source_content_hash":"a" * 64, "expected_version":version,
            "profile_id":"queue-test", "profile_version":"1"})
        self.assertTrue(queued["created"])
        claimed = self.call("claim_memory_task")
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        self.assertTrue(self.call("heartbeat_memory_task", {
            "task_uid":claimed["task_uid"], "lease_token":claimed["lease_token"]})["renewed"])
        completed = self.call("complete_memory_task", {
            "task_uid":claimed["task_uid"], "lease_token":claimed["lease_token"],
            "result":{"records":[],"rationale":"No state changes proposed"}})
        self.assertEqual(completed["status"], "completed")

        version = self.call("get_state_version", {"branch_uid":"queue-branch"})["state_version"]
        queued2 = self.call("enqueue_memory_extraction", {
            "branch_uid":"queue-branch", "target_type":"freeform", "target_uid":"queue-doc",
            "draft_uid":draft_uid, "source_message_uid":"queue-message",
            "source_swipe_uid":"queue-swipe", "source_revision":1,
            "source_content_hash":"a" * 64, "expected_version":version,
            "profile_id":"queue-test", "profile_version":"2"})
        claimed2 = self.call("claim_memory_task")
        self.assertEqual(claimed2["task_uid"], queued2["task_uid"])
        quarantined = self.call("quarantine_memory_task", {
            "task_uid":claimed2["task_uid"], "lease_token":claimed2["lease_token"],
            "reason":"invalid test output"})
        self.assertTrue(quarantined["quarantined"])
        replay = self.call("replay_quarantined_memory_task", {
            "task_uid":claimed2["task_uid"], "actor":"local-test-admin"})
        self.assertEqual(replay["replay_of_task_uid"], claimed2["task_uid"])
        self.assertEqual(replay["status"], "pending")
        self.assertEqual(self.call("cancel_stale_memory_tasks", {
            "branch_uid":"queue-branch"})["cancelled"], 0)

    def test_worker_rejects_unknown_operation(self):
        self.process.stdin.write(json.dumps({"id":99,"op":"shell","args":{}}) + "\n")
        self.process.stdin.flush()
        response = json.loads(self.process.stdout.readline())
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["type"], "StorageError")


if __name__ == "__main__":
    unittest.main()