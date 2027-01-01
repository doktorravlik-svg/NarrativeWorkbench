"""Source Policy egress boundaries: analytics audience, Summary/Synopsis gate,
L1 scene_state runtime state and Agent Report non-injection."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter import Adapter, StorageError, VersionConflict
from novelforge_adapter.chapter_synopsis_worker import SynopsisLeaseLost, run_chapter_synopsis
from novelforge_adapter.source_policy import SUPPORTED_SOURCE_KINDS

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class SourcePolicyEgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "egress.db"), REGISTRY)
        self.adapter.ensure_branch("b1", "story-1", "chat-1")
        project = self.adapter.create_writing_object("b1", "project", "Story")
        book = self.adapter.create_writing_object("b1", "book", "Book", project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "b1", "chapter", "Chapter", book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "b1", "scene", "Scene", self.chapter["chapter_uid"])
        draft = self.adapter.create_draft(
            "b1", "scene", self.scene["scene_uid"],
            "The lantern swung. The lantern fell.", self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", self.scene["scene_uid"], draft["draft_uid"],
            self.adapter.get_state_version("b1"))
        self.draft_uid = draft["draft_uid"]

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def classify(self, kind, uid, *, visibility="character", epistemic_role="world_fact",
                 known_by=None, branch="b1"):
        info = self.adapter.inspect_source_policy(branch, kind, uid)
        return self.adapter.set_source_policy(
            branch, kind, uid, visibility=visibility, epistemic_role=epistemic_role,
            known_by=[] if known_by is None else known_by, actor="author",
            expected_revision=info["policy_revision"],
            expected_source_hash=info["source_hash"])

    # --- analytics audience gate -------------------------------------------
    def test_analytics_and_repeats_audience_contract(self):
        scene_uid = self.scene["scene_uid"]
        # Editor default is the trusted author-tooling surface.
        self.assertGreater(
            self.adapter.analyze_writing_metrics("b1", "scene", scene_uid)["word_count"], 0)
        self.assertEqual(
            self.adapter.find_repeated_phrases("b1", "scene", scene_uid)["repeat_count"], 1)
        # Narrative audience requires explicit pov_char and fails closed generically.
        for call in (
                lambda: self.adapter.analyze_writing_metrics(
                    "b1", "scene", scene_uid, audience="narrative"),
                lambda: self.adapter.find_repeated_phrases(
                    "b1", "scene", scene_uid, audience="narrative")):
            with self.assertRaises(ValueError):
                call()
        with self.assertRaises(ValueError):
            self.adapter.analyze_writing_metrics("b1", "scene", scene_uid, audience="bogus")
        with self.assertRaises(StorageError) as denied:
            self.adapter.analyze_writing_metrics(
                "b1", "scene", scene_uid, audience="narrative", pov_char="pov-a")
        with self.assertRaises(StorageError) as missing:
            self.adapter.analyze_writing_metrics(
                "b1", "scene", "missing", audience="narrative", pov_char="pov-a")
        self.assertEqual(str(denied.exception), str(missing.exception))
        self.assertEqual(str(denied.exception), "accepted draft is unavailable for this audience")
        # Character policy with known_by: allowed only for the listed POV.
        self.classify("scene_draft", self.draft_uid, visibility="character",
                      epistemic_role="character_belief", known_by=["pov-a"])
        self.assertGreater(self.adapter.analyze_writing_metrics(
            "b1", "scene", scene_uid, audience="narrative", pov_char="pov-a")["word_count"], 0)
        self.assertEqual(self.adapter.find_repeated_phrases(
            "b1", "scene", scene_uid, audience="narrative", pov_char="pov-a")["repeat_count"], 1)
        for call in (
                lambda: self.adapter.analyze_writing_metrics(
                    "b1", "scene", scene_uid, audience="narrative", pov_char="pov-b"),
                lambda: self.adapter.find_repeated_phrases(
                    "b1", "scene", scene_uid, audience="narrative", pov_char="pov-b")):
            with self.assertRaises(StorageError):
                call()
        # Author-only blocks narrative egress; the editor surface still works.
        self.classify("scene_draft", self.draft_uid, visibility="author_only",
                      epistemic_role="author_knowledge")
        for call in (
                lambda: self.adapter.analyze_writing_metrics(
                    "b1", "scene", scene_uid, audience="narrative", pov_char="pov-a"),
                lambda: self.adapter.find_repeated_phrases(
                    "b1", "scene", scene_uid, audience="narrative", pov_char="pov-a")):
            with self.assertRaises(StorageError):
                call()
        self.assertEqual(
            self.adapter.find_repeated_phrases("b1", "scene", scene_uid)["repeat_count"], 1)
        self.assertGreater(
            self.adapter.analyze_writing_metrics("b1", "scene", scene_uid)["word_count"], 0)

    # --- summary egress gate -----------------------------------------------
    def _enqueue_scene_summary(self, profile_version="1"):
        return self.adapter.enqueue_summary_generation(
            "b1", "scene", self.scene["scene_uid"], self.draft_uid,
            self.adapter.get_state_version("b1"), summary_kind="detailed",
            profile_version=profile_version)

    def _summary_result(self):
        return {"summary_kind": "detailed", "summary_text": "The lantern fell.",
                "source_draft_uid": self.draft_uid,
                "source_content_hash": self.adapter.db.query(
                    "SELECT content_hash FROM writing_scene_drafts WHERE draft_uid=?",
                    (self.draft_uid,))[0]["content_hash"]}

    def test_summary_egress_requires_current_non_author_only_policy(self):
        # Unclassified sources keep the pre-policy author-triggered path.
        queued = self._enqueue_scene_summary()
        self.assertTrue(queued["created"])
        claimed = self.adapter.claim_memory_task()
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        result = self.adapter.complete_memory_task(
            claimed["task_uid"], claimed["lease_token"], self._summary_result())
        self.assertEqual(result["status"], "completed")
        # Explicit character policy allows enqueue.
        self.classify("scene_draft", self.draft_uid, visibility="character",
                      epistemic_role="character_belief", known_by=["pov"])
        queued = self._enqueue_scene_summary(profile_version="2")
        self.assertTrue(queued["created"])
        # Policy changed to author-only after enqueue: claim fails closed.
        self.classify("scene_draft", self.draft_uid, visibility="author_only",
                      epistemic_role="author_knowledge")
        self.assertIsNone(self.adapter.claim_memory_task())
        row = self.adapter.db.query(
            "SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["lease_token"])
        with self.assertRaises(StorageError):
            self._enqueue_scene_summary()
        # Claimed under character policy, flipped mid-flight: heartbeat cancels
        # and completion of the stale lease is rejected.
        self.classify("scene_draft", self.draft_uid, visibility="character",
                      epistemic_role="world_fact")
        queued = self._enqueue_scene_summary(profile_version="3")
        claimed = self.adapter.claim_memory_task()
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        self.classify("scene_draft", self.draft_uid, visibility="author_only",
                      epistemic_role="author_knowledge")
        self.assertFalse(self.adapter.heartbeat_memory_task(
            claimed["task_uid"], claimed["lease_token"]))
        row = self.adapter.db.query(
            "SELECT status FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        with self.assertRaises(VersionConflict):
            self.adapter.complete_memory_task(
                claimed["task_uid"], claimed["lease_token"], self._summary_result())

    # --- chapter synopsis egress gate --------------------------------------
    def test_chapter_synopsis_egress_blocked_before_provider_and_at_enqueue(self):
        scene2 = self.adapter.create_writing_object(
            "b1", "scene", "Scene 2", self.chapter["chapter_uid"])
        draft2 = self.adapter.create_draft(
            "b1", "scene", scene2["scene_uid"], "The gate closed. The gate held.",
            self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", scene2["scene_uid"], draft2["draft_uid"],
            self.adapter.get_state_version("b1"))
        for scene, label in ((self.scene, "scene-1"), (scene2, "scene-2")):
            row = self.adapter.db.query(
                "SELECT draft_uid,content_hash FROM writing_scene_drafts "
                "WHERE branch_uid='b1' AND scene_uid=? AND status='accepted'",
                (scene["scene_uid"],))[0]
            self.adapter.put_summary_projection(
                "b1", "scene", scene["scene_uid"], "detailed",
                row["draft_uid"], row["content_hash"],
                self.adapter.get_state_version("b1"), "Projection of " + label)
        version = self.adapter.get_state_version("b1")
        queued = self.adapter.enqueue_chapter_llm_synopsis(
            "b1", self.chapter["chapter_uid"], version)
        self.assertTrue(queued["created"])
        task = self.adapter.claim_memory_task()
        self.assertEqual(task["task_uid"], queued["task_uid"])
        # Policy change after enqueue/claim: one scene draft becomes author-only.
        self.classify("scene_draft", draft2["draft_uid"], visibility="author_only",
                      epistemic_role="author_knowledge")
        calls = []

        def forbidden(*args):
            calls.append(args)
            self.fail("provider transport must not be called after policy change")

        with self.assertRaises(SynopsisLeaseLost):
            run_chapter_synopsis(self.adapter, task, forbidden)
        self.assertEqual(calls, [])
        row = self.adapter.db.query(
            "SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",
            (task["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["lease_token"])
        # A fresh enqueue is refused while the author-only classification stands.
        with self.assertRaises(StorageError):
            self.adapter.enqueue_chapter_llm_synopsis(
                "b1", self.chapter["chapter_uid"], self.adapter.get_state_version("b1"))

    # --- L1 scene_state runtime-state boundary -----------------------------
    def test_scene_state_l1_is_trusted_structured_runtime_state(self):
        self.assertNotIn("scene_state", SUPPORTED_SOURCE_KINDS)
        note = self.adapter.add_scene_note(
            "b1", self.scene["scene_uid"], "author", "AUTHOR_ONLY_SENTINEL",
            self.adapter.get_state_version("b1"))
        self.classify("scene_note", note["note_uid"], visibility="author_only",
                      epistemic_role="author_knowledge")
        scene_payload = {
            "region": "North", "location": "Observatory", "when": "Night",
            "weather": "Clear", "present": "pov", "goal": "Find the lens",
            "unfinished": "", "intents": "", "hooks": "",
        }
        self.adapter.save_scenes("b1", [scene_payload])
        context = self.adapter.build_context("b1", "pov", ["pov"], budget=2000)
        blocks = [b for b in context["blocks"] if b.get("rec_type") == "scene"]
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["field_path"], "scene")
        self.assertIn("Observatory", blocks[0]["now_value"])
        self.assertNotIn("AUTHOR_ONLY_SENTINEL", json.dumps(context, ensure_ascii=False))

    # --- Agent Reports stay out of context/compile -------------------------
    def test_agent_reports_stay_out_of_context_and_compile(self):
        report_text = "REPORT_SENTINEL: the lantern motif repeats too often."
        prompt = "Review the scene."
        payload = {
            "kind": "report", "role_id": "line_editor", "branch_uid": "b1",
            "request_uid": "req-report-1", "prompt": prompt, "report": report_text,
            "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "report_hash": hashlib.sha256(report_text.encode("utf-8")).hexdigest(),
            "context": {"source_refs": [], "block_count": 0, "estimated_tokens": 0,
                        "dropped_count": 0},
            "source": None,
            "branch_state_version": self.adapter.get_state_version("b1"),
            "provider": "mock", "model": "mock-model",
        }
        saved = self.adapter.save_agent_report(payload)
        self.assertEqual(saved["report_text"], report_text)
        self.assertEqual(len(self.adapter.list_agent_reports("b1")), 1)
        self.classify("scene_draft", self.draft_uid, visibility="character",
                      epistemic_role="world_fact")
        context = self.adapter.build_writing_context(
            "b1", "pov", ["pov"], object_type="scene",
            object_uid=self.scene["scene_uid"], budget=3000)
        model = self.adapter.compile_branch(
            "b1", mode="accepted", audience="narrative", pov_char="pov")
        self.assertNotIn("REPORT_SENTINEL", json.dumps(context, ensure_ascii=False))
        self.assertNotIn("REPORT_SENTINEL", json.dumps(model, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
