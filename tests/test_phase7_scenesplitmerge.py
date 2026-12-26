"""Phase 7 slice 5: Split/Merge Scene (Plan.md p. 333 tail).

Contract: split_scene_at / merge_scene_with_previous run in ONE transaction
with expected_version + audit reason. Split keeps the head on the original
scene and creates a new scene right after it with the tail; both halves
become NEW accepted Candidates (parent = previously accepted draft), so
history stays append-only. Merge concatenates the accepted texts of this
scene and the previous branch-visible sibling into ONE new accepted
Candidate here, and hides the previous scene for THIS branch only
(writing_object_state.lifecycle_state='tombstoned') — the physical row and
its drafts survive and other branches keep seeing it. Audit actions
scene_split/scene_merge ride the 0.1.16 CHECK widening. HTTP goes through
POST /api/writing/save actions split_scene/merge_scene (existing route,
validation before adapter).
"""

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
        self.adapter.ensure_branch("b1", "story-1", "chat-1")
        self.adapter.ensure_branch("other", "story-1", "chat-2")
        self.project = self.adapter.create_writing_object("b1", "project", "Novel")
        self.book = self.adapter.create_writing_object(
            "b1", "book", "Book 1", parent_uid=self.project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "b1", "chapter", "Chapter 1", parent_uid=self.book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "b1", "scene", "Opening", parent_uid=self.chapter["chapter_uid"])
        self.scene2 = self.adapter.create_writing_object(
            "b1", "scene", "Second", parent_uid=self.chapter["chapter_uid"])
        self.scene3 = self.adapter.create_writing_object(
            "b1", "scene", "Third", parent_uid=self.chapter["chapter_uid"])

    def accept(self, scene_uid, body, branch="b1"):
        a = self.adapter
        draft = a.create_draft(branch, "scene", scene_uid, body,
                               a.get_state_version(branch), source_type="manual")
        a.accept_draft(branch, "scene", scene_uid, draft["draft_uid"],
                       a.get_state_version(branch))
        return draft

    def accepted_content(self, scene_uid, branch="b1"):
        rows = [d for d in self.adapter.list_drafts(branch, "scene", scene_uid)
                if d["status"] == "accepted"]
        return rows[0]["content"] if rows else None

    def visible_scenes(self, branch="b1"):
        return self.adapter.get_writing_hierarchy(branch)["scenes"]

    def close(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass


class SplitSceneTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_split_moves_tail_to_new_scene_and_accepts_both_halves(self):
        a, fx = self.fx.adapter, self.fx
        text = "Alpha one.\n\nBeta two tailword."
        draft = fx.accept(fx.scene["scene_uid"], text)
        offset = text.index("Beta") + len("Beta ")
        before = a.get_state_version("b1")
        result = a.split_scene_at("b1", fx.scene["scene_uid"], offset, before,
                                  reason="split at paragraph")
        self.assertEqual(a.get_state_version("b1"), before + 2)
        visible = fx.visible_scenes()
        self.assertEqual([s["scene_uid"] for s in visible],
                         [fx.scene["scene_uid"], result["new_scene_uid"],
                          fx.scene2["scene_uid"], fx.scene3["scene_uid"]])
        self.assertEqual([s["scene_number"] for s in visible], [1, 2, 3, 4])
        self.assertEqual([s["order_index"] for s in visible], [0, 1, 2, 3])
        self.assertEqual(fx.accepted_content(fx.scene["scene_uid"]),
                         "Alpha one.\n\nBeta")
        self.assertEqual(fx.accepted_content(result["new_scene_uid"]),
                         "two tailword.")
        head = [d for d in a.list_drafts("b1", "scene", fx.scene["scene_uid"])
                if d["draft_uid"] == result["head_draft_uid"]][0]
        self.assertEqual(head["parent_draft_uid"], draft["draft_uid"])
        self.assertEqual(head["status"], "accepted")
        tail = [d for d in a.list_drafts("b1", "scene", result["new_scene_uid"])
                if d["draft_uid"] == result["tail_draft_uid"]][0]
        self.assertIsNone(tail["parent_draft_uid"])
        self.assertEqual(tail["status"], "accepted")
        old = [d for d in a.list_drafts("b1", "scene", fx.scene["scene_uid"])
               if d["draft_uid"] == draft["draft_uid"]][0]
        self.assertEqual(old["status"], "archived")
        self.assertEqual(old["content"], text)
        audits = a.db.query(
            "SELECT object_uid,action,reason FROM writing_audit "
            "WHERE branch_uid='b1' AND action='scene_split' ORDER BY created_at")
        self.assertEqual(len(audits), 2)
        self.assertEqual({r["object_uid"] for r in audits},
                         {fx.scene["scene_uid"], result["new_scene_uid"]})
        self.assertTrue(all(r["reason"] == "split at paragraph" for r in audits))

    def test_split_title_override_and_inherited_pov(self):
        a, fx = self.fx.adapter, self.fx
        text = "Head part. Tail part."
        fx.accept(fx.scene["scene_uid"], text)
        a.update_writing_metadata("b1", "scene", fx.scene["scene_uid"],
                                  {"pov_uid": "chr_mara"}, a.get_state_version("b1"))
        result = a.split_scene_at("b1", fx.scene["scene_uid"], text.index("Tail"),
                                  a.get_state_version("b1"), reason="split",
                                  title="Climax")
        self.assertEqual(result["scene"]["title"], "Climax")
        self.assertEqual(result["scene"]["pov_uid"], "chr_mara")

    def test_split_refuses_bad_inputs_without_writing(self):
        a, fx = self.fx.adapter, self.fx
        text = "Alpha one.\n\nBeta two."
        fx.accept(fx.scene["scene_uid"], text)
        before = a.get_state_version("b1")
        for kwargs in (
                dict(split_offset=0, reason="x"),
                dict(split_offset=len(text), reason="x"),
                dict(split_offset=3.5, reason="x"),
                dict(split_offset=True, reason="x"),
                dict(split_offset=text.index("Beta"), reason=""),
                dict(split_offset=text.index("Beta"), reason="  ")):
            with self.assertRaises(StorageError):
                a.split_scene_at("b1", fx.scene["scene_uid"],
                                 expected_version=before, **kwargs)
        with self.assertRaises(StorageError):
            a.split_scene_at("b1", fx.scene2["scene_uid"], 5, before, reason="x")
        with self.assertRaises(StorageError):
            a.split_scene_at("b1", "no-such-scene", 5, before, reason="x")
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertEqual(len(fx.visible_scenes()), 3)
        self.assertEqual(fx.accepted_content(fx.scene["scene_uid"]), text)
        self.assertEqual(
            a.db.query("SELECT COUNT(*) AS n FROM writing_audit "
                       "WHERE action='scene_split'")[0]["n"], 0)

    def test_split_version_conflict_writes_nothing(self):
        a, fx = self.fx.adapter, self.fx
        text = "Alpha one. Beta two."
        fx.accept(fx.scene["scene_uid"], text)
        before = a.get_state_version("b1")
        with self.assertRaises(VersionConflict):
            a.split_scene_at("b1", fx.scene["scene_uid"], text.index("Beta"),
                             before + 3, reason="conflict")
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertEqual(len(fx.visible_scenes()), 3)
        self.assertEqual(fx.accepted_content(fx.scene["scene_uid"]), text)
        self.assertEqual(
            a.db.query("SELECT COUNT(*) AS n FROM writing_audit "
                       "WHERE action='scene_split'")[0]["n"], 0)


class MergeSceneTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_merge_concatenates_and_hides_previous_in_this_branch_only(self):
        a, fx = self.fx.adapter, self.fx
        fx.accept(fx.scene["scene_uid"], "First part.")
        second = fx.accept(fx.scene2["scene_uid"], "Second part.")
        before = a.get_state_version("b1")
        result = a.merge_scene_with_previous(
            "b1", fx.scene2["scene_uid"], before, reason="join scenes")
        self.assertEqual(a.get_state_version("b1"), before + 2)
        self.assertEqual(result["previous_scene_uid"], fx.scene["scene_uid"])
        self.assertEqual(fx.accepted_content(fx.scene2["scene_uid"]),
                         "First part.\n\nSecond part.")
        merged = [d for d in a.list_drafts("b1", "scene", fx.scene2["scene_uid"])
                  if d["draft_uid"] == result["merged_draft_uid"]][0]
        self.assertEqual(merged["parent_draft_uid"], second["draft_uid"])
        self.assertEqual(merged["status"], "accepted")
        self.assertEqual([s["scene_uid"] for s in fx.visible_scenes("b1")],
                         [fx.scene2["scene_uid"], fx.scene3["scene_uid"]])
        self.assertEqual([s["scene_uid"] for s in fx.visible_scenes("other")],
                         [fx.scene["scene_uid"], fx.scene2["scene_uid"],
                          fx.scene3["scene_uid"]])
        row = a.db.query("SELECT COUNT(*) AS n FROM writing_scenes WHERE scene_uid=?",
                         (fx.scene["scene_uid"],))[0]
        self.assertEqual(row["n"], 1)
        audits = a.db.query(
            "SELECT object_uid,action,reason FROM writing_audit "
            "WHERE branch_uid='b1' AND action='scene_merge' ORDER BY created_at")
        self.assertEqual(len(audits), 2)
        self.assertEqual({r["object_uid"] for r in audits},
                         {fx.scene["scene_uid"], fx.scene2["scene_uid"]})
        self.assertTrue(all(r["reason"] == "join scenes" for r in audits))

    def test_merge_first_scene_and_missing_accepted_refused(self):
        a, fx = self.fx.adapter, self.fx
        fx.accept(fx.scene["scene_uid"], "First part.")
        before = a.get_state_version("b1")
        with self.assertRaises(StorageError):
            a.merge_scene_with_previous("b1", fx.scene["scene_uid"], before, reason="x")
        with self.assertRaises(StorageError):
            a.merge_scene_with_previous("b1", fx.scene2["scene_uid"], before, reason="x")
        fx.accept(fx.scene2["scene_uid"], "Second part.")
        with self.assertRaises(StorageError):
            a.merge_scene_with_previous(
                "b1", fx.scene2["scene_uid"], a.get_state_version("b1"), reason="")
        self.assertEqual(len(fx.visible_scenes()), 3)

    def test_merge_version_conflict_writes_nothing(self):
        a, fx = self.fx.adapter, self.fx
        fx.accept(fx.scene["scene_uid"], "First part.")
        fx.accept(fx.scene2["scene_uid"], "Second part.")
        before = a.get_state_version("b1")
        with self.assertRaises(VersionConflict):
            a.merge_scene_with_previous("b1", fx.scene2["scene_uid"], before + 3,
                                        reason="conflict")
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertEqual(len(fx.visible_scenes()), 3)
        self.assertEqual(fx.accepted_content(fx.scene2["scene_uid"]), "Second part.")

    def test_merged_scene_disappears_from_timeline_context_and_compile(self):
        a, fx = self.fx.adapter, self.fx
        fx.accept(fx.scene["scene_uid"], "First part.")
        fx.accept(fx.scene2["scene_uid"], "Second part tailword.")
        fx.accept(fx.scene3["scene_uid"], "Third part.")
        a.merge_scene_with_previous("b1", fx.scene2["scene_uid"],
                                    a.get_state_version("b1"), reason="join")
        timeline = a.get_scene_timeline("b1", fx.chapter["chapter_uid"])
        self.assertEqual([s["scene_uid"] for s in timeline["scenes"]],
                         [fx.scene2["scene_uid"], fx.scene3["scene_uid"]])
        ctx = a.build_writing_context("b1", object_type="scene",
                                      object_uid=fx.scene3["scene_uid"],
                                      budget=6000, scene_window=3)
        window_blocks = [b for b in ctx["blocks"]
                         if b.get("rec_type") == "writing_scene_index"]
        self.assertTrue(window_blocks)
        self.assertNotIn(fx.scene["scene_uid"], window_blocks[0]["now_value"])
        model = a.compile_branch("b1")
        scene_texts = [(s["scene_uid"], s["content"])
                       for book in model["books"] for ch in book["chapters"]
                       for s in ch["scenes"]]
        self.assertEqual([u for u, _ in scene_texts],
                         [fx.scene2["scene_uid"], fx.scene3["scene_uid"]])
        self.assertEqual(scene_texts[0][1], "First part.\n\nSecond part tailword.")
        # FTS: the hidden scene's accepted draft was archived in this branch,
        # so its text matches only through the merged draft (this scene),
        # never as a hit attributed to the hidden scene itself.
        hits = a.search_narrative("b1", "First")
        self.assertEqual([h["parent_uid"] for h in hits], [fx.scene2["scene_uid"]])
        self.assertTrue(a.search_narrative("b1", "tailword"))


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


class SplitMergeHttpTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()
        from novelforge_runtime.web import create_server
        self.server = create_server(self.fx.adapter, _Runtime(), port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.fx.close()

    def _post(self, payload, expect_error=False):
        req = Request(self.base + "/api/writing/save",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            if expect_error:
                return exc.code, json.loads(
                    exc.read().decode("utf-8", errors="replace") or "{}")
            raise

    def _payload(self, action, scene_uid, **extra):
        payload = {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": scene_uid,
            "expected_version": self.fx.adapter.get_state_version("b1"),
            "action": action, "reason": "author split/merge",
        }
        payload.update(extra)
        return payload

    def test_split_over_http(self):
        a, fx = self.fx.adapter, self.fx
        text = "Alpha one. Beta two."
        fx.accept(fx.scene["scene_uid"], text)
        before = a.get_state_version("b1")
        status, data = self._post(self._payload(
            "split_scene", fx.scene["scene_uid"],
            split_offset=text.index("Beta")))
        self.assertEqual(status, 200)
        self.assertEqual(data["state_version"], before + 2)
        self.assertTrue(data["result"]["new_scene_uid"])
        self.assertEqual(fx.accepted_content(fx.scene["scene_uid"]), "Alpha one.")
        self.assertEqual(
            fx.accepted_content(data["result"]["new_scene_uid"]), "Beta two.")

    def test_merge_over_http(self):
        a, fx = self.fx.adapter, self.fx
        fx.accept(fx.scene["scene_uid"], "First part.")
        fx.accept(fx.scene2["scene_uid"], "Second part.")
        before = a.get_state_version("b1")
        status, data = self._post(self._payload(
            "merge_scene", fx.scene2["scene_uid"]))
        self.assertEqual(status, 200)
        self.assertEqual(data["state_version"], before + 2)
        self.assertEqual(fx.accepted_content(fx.scene2["scene_uid"]),
                         "First part.\n\nSecond part.")

    def test_http_requires_reason_and_valid_offset(self):
        a, fx = self.fx.adapter, self.fx
        text = "Alpha one. Beta two."
        fx.accept(fx.scene["scene_uid"], text)
        before = a.get_state_version("b1")
        for payload in (
                self._payload("split_scene", fx.scene["scene_uid"],
                              split_offset=text.index("Beta"), reason=""),
                self._payload("split_scene", fx.scene["scene_uid"],
                              split_offset=0),
                self._payload("split_scene", fx.scene["scene_uid"],
                              split_offset="soon"),
                self._payload("split_scene", fx.scene["scene_uid"],
                              split_offset=True),
                self._payload("merge_scene", fx.scene2["scene_uid"], reason="")):
            status, _ = self._post(payload, expect_error=True)
            self.assertEqual(status, 400, payload)
        # Merging the first scene is refused by the adapter (422), still a
        # clean rejection with nothing written.
        status, _ = self._post(self._payload("merge_scene", fx.scene["scene_uid"]),
                               expect_error=True)
        self.assertEqual(status, 422)
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertEqual(len(fx.visible_scenes()), 3)

    def test_static_module_delivery(self):
        with urlopen(self.base + "/modules/scenesplitmerge.js", timeout=3) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("createSceneSplitMergeFeature",
                          resp.read().decode("utf-8"))


class SceneArchiveLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_permanent_delete_preview_is_read_only_and_tracks_references(self):
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        before = a.get_state_version("b1")
        first = a.preview_scene_permanent_delete("b1", uid)
        self.assertFalse(first["delete_enabled"])
        self.assertEqual(first["state_version"], before)
        self.assertEqual(first, a.preview_scene_permanent_delete("b1", uid))
        self.assertEqual(a.get_state_version("b1"), before)
        fx.accept(uid, "Reference inventory draft")
        second = a.preview_scene_permanent_delete("b1", uid)
        self.assertGreater(second["references"]["drafts"], first["references"]["drafts"])
        self.assertNotEqual(second["preview_digest"], first["preview_digest"])
        self.assertFalse(second["delete_enabled"])
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes("other")])

    def test_archive_restore_preserves_draft_and_other_branch(self):
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Preserved accepted prose.")
        before = a.get_state_version("b1")
        result = a.archive_scene("b1", uid, before)
        self.assertTrue(result["changed"])
        self.assertEqual(a.get_state_version("b1"), before + 1)
        self.assertEqual(set(result["rollups"]), {"one_line", "detailed"})
        self.assertNotIn(uid, [s["scene_uid"] for s in fx.visible_scenes()])
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes("other")])
        self.assertEqual(fx.accepted_content(uid), "Preserved accepted prose.")
        self.assertEqual(fx.accepted_content(uid, "other"), None)
        repeated = a.archive_scene("b1", uid, before + 1)
        self.assertFalse(repeated["changed"])
        self.assertEqual(a.get_state_version("b1"), before + 1)
        with self.assertRaises(VersionConflict):
            a.restore_scene("b1", uid, before)
        restored = a.restore_scene("b1", uid, before + 1)
        self.assertTrue(restored["changed"])
        self.assertEqual(a.get_state_version("b1"), before + 2)
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes()])
        self.assertEqual(fx.accepted_content(uid), "Preserved accepted prose.")
        rows = a.db.query("SELECT COUNT(*) AS n FROM writing_scene_drafts WHERE draft_uid=?",
                          (draft["draft_uid"],))
        self.assertEqual(rows[0]["n"], 1)

    def test_rollup_failure_rolls_back_real_sqlite_lifecycle(self):
        from unittest.mock import patch
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        before = a.get_state_version("b1")
        with patch.object(a, "_schedule_chapter_rollup_in_transaction",
                          side_effect=[{"status": "waiting_for_sources"}, RuntimeError("failure")]):
            with self.assertRaisesRegex(RuntimeError, "failure"):
                a.archive_scene("b1", uid, before)
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes()])
        self.assertFalse(a.db.query(
            "SELECT 1 FROM writing_object_state WHERE branch_uid=? AND object_type='scene' "
            "AND object_uid=? AND lifecycle_state='tombstoned'", ("b1", uid)))
        result = a.archive_scene("b1", uid, before)
        self.assertTrue(result["changed"])

    def test_strict_version_and_cross_story_refusal(self):
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        before = a.get_state_version("b1")
        for invalid in (True, None, -1, "1"):
            with self.subTest(invalid=invalid), self.assertRaises(StorageError):
                a.archive_scene("b1", uid, invalid)
        a.ensure_branch("foreign", "story-foreign", "chat-foreign")
        with self.assertRaises(StorageError):
            a.archive_scene("foreign", uid, a.get_state_version("foreign"))
        self.assertEqual(a.get_state_version("b1"), before)


class SceneArchiveQueueRegression(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_scene_and_chapter_summary_cancellation_is_branch_scoped(self):
        from unittest.mock import patch
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Accepted text.")
        v = a.get_state_version("b1")
        with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
            task = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], v)
            other = a.enqueue_summary_generation("other", "scene", uid,
                fx.accept(uid, "Other branch.", "other")["draft_uid"], a.get_state_version("other"))
        before = a.get_state_version("b1")
        with patch.object(a, "_schedule_chapter_rollup_in_transaction",
                          return_value={"status":"waiting_for_sources"}):
            a.archive_scene("b1", uid, before)
        row = a.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?",(task["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        self.assertIsNone(row["lease_token"])
        row = a.db.query("SELECT status FROM memory_outbox WHERE task_uid=?",(other["task_uid"],))[0]
        self.assertEqual(row["status"], "pending")




class SceneLifecycleConsolidatedTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_archive_restore_repeat_is_true_noop_and_branch_local(self):
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        fx.accept(uid, "accepted content")
        v = a.get_state_version("b1")
        self.assertTrue(a.archive_scene("b1", uid, v)["changed"])
        archived = a.get_state_version("b1")
        self.assertFalse(a.archive_scene("b1", uid, archived)["changed"])
        self.assertEqual(a.get_state_version("b1"), archived)
        self.assertNotIn(uid, [s["scene_uid"] for s in fx.visible_scenes()])
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes("other")])
        self.assertTrue(a.restore_scene("b1", uid, archived)["changed"])
        current = a.get_state_version("b1")
        self.assertFalse(a.restore_scene("b1", uid, current)["changed"])
        self.assertEqual(a.get_state_version("b1"), current)
        self.assertEqual(fx.accepted_content(uid), "accepted content")
        with self.assertRaises(VersionConflict):
            a.archive_scene("b1", uid, v)

    def test_preview_reports_parent_queue_and_never_mutates(self):
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        v = a.get_state_version("b1")
        first = a.preview_scene_permanent_delete("b1", uid)
        self.assertEqual(first, a.preview_scene_permanent_delete("b1", uid))
        self.assertEqual(first["chapter_uid"], fx.chapter["chapter_uid"])
        self.assertIn("scene_queue", first["references"])
        self.assertFalse(first["inventory_complete"])
        self.assertFalse(first["delete_enabled"])
        self.assertEqual(a.get_state_version("b1"), v)


class ConsolidatedCancellationMatrix(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_pending_retry_and_leased_are_cancelled_on_archive_and_restore(self):
        from unittest.mock import patch
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Matrix source")
        v = a.get_state_version("b1")
        with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
            task = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], v)
        tid = task["task_uid"]
        for status in ("pending", "retry_wait", "leased"):
            with self.subTest(status=status):
                # Exercise the real SQL cancellation against the real queue row.
                a.db.exec("UPDATE memory_outbox SET status=?,lease_token=NULL,lease_expires_at=NULL WHERE task_uid=?", (status, tid))
                count = a._cancel_scene_summary_tasks_for_lifecycle_in_transaction("other", uid)
                self.assertEqual(count, 0)
                self.assertEqual(a._cancel_scene_summary_tasks_for_lifecycle_in_transaction("b1", uid), 1)
                row = a.db.query("SELECT status,lease_token,lease_expires_at FROM memory_outbox WHERE task_uid=?", (tid,))[0]
                self.assertEqual(row["status"], "cancelled")
                self.assertIsNone(row["lease_token"])
                self.assertIsNone(row["lease_expires_at"])
                self.assertEqual(a._cancel_scene_summary_tasks_for_lifecycle_in_transaction("b1", uid), 0)

class RealLeaseLifecycleP0(unittest.TestCase):
    """Use an actual claim/lease, not a synthetic status-only update."""
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_archive_cancels_real_lease_and_old_token_cannot_heartbeat(self):
        from unittest.mock import patch
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Real lease source")
        v = a.get_state_version("b1")
        with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
            queued = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], v)
        claimed = a.claim_memory_task()
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        token = claimed["lease_token"]
        self.assertTrue(token)
        before = a.get_state_version("b1")
        a.archive_scene("b1", uid, before)
        self.assertFalse(a.heartbeat_memory_task(queued["task_uid"], token))
        row = a.db.query("SELECT status,lease_token,lease_expires_at,hard_deadline_at FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(row["status"], "cancelled")
        for key in ("lease_token", "lease_expires_at", "hard_deadline_at"):
            self.assertIsNone(row[key])
        self.assertEqual(a.get_state_version("b1"), before + 1)

    def test_rollup_failure_rolls_back_real_lease_cancellation(self):
        from unittest.mock import patch
        a, fx = self.fx.adapter, self.fx
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Rollback lease source")
        v = a.get_state_version("b1")
        with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
            queued = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], v)
        claimed = a.claim_memory_task()
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        before = a.get_state_version("b1")
        with patch.object(a, "_schedule_chapter_rollup_in_transaction", side_effect=RuntimeError("injected rollup failure")):
            with self.assertRaisesRegex(RuntimeError, "injected"):
                a.archive_scene("b1", uid, before)
        row = a.db.query("SELECT status,lease_token FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
        self.assertEqual(row["status"], "leased")
        self.assertEqual(row["lease_token"], claimed["lease_token"])
        self.assertEqual(a.get_state_version("b1"), before)
        self.assertIn(uid, [s["scene_uid"] for s in fx.visible_scenes()])
        self.assertTrue(a.heartbeat_memory_task(queued["task_uid"], claimed["lease_token"]))



class DeletePreviewReadTransactionTests(unittest.TestCase):
    def test_preview_error_releases_transaction_and_does_not_block_write(self):
        from unittest.mock import patch
        fx = _Fixture()
        try:
            a = fx.adapter
            uid = fx.scene["scene_uid"]
            v = a.get_state_version("b1")
            with patch.object(a, "_writing_object_belongs", side_effect=RuntimeError("injected preview failure")):
                with self.assertRaisesRegex(RuntimeError, "preview failure"):
                    a.preview_scene_permanent_delete("b1", uid)
            self.assertEqual(a.get_state_version("b1"), v)
            result = a.archive_scene("b1", uid, v)
            self.assertTrue(result["changed"])
            self.assertEqual(a.get_state_version("b1"), v + 1)
        finally:
            fx.close()



class SummaryCompletionArchiveInterleavingTests(unittest.TestCase):
    """Deterministic interleavings on two independent SQLite connections."""
    def _enqueue(self, fx):
        from unittest.mock import patch
        a = fx.adapter
        uid = fx.scene["scene_uid"]
        draft = fx.accept(uid, "Immutable source")
        with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
            queued = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], a.get_state_version("b1"))
        claimed = a.claim_memory_task()
        self.assertEqual(claimed["task_uid"], queued["task_uid"])
        result = {"summary_kind":"detailed","summary_text":"Completed source summary","source_draft_uid":draft["draft_uid"],"source_content_hash":draft["content_hash"]}
        return uid, queued, claimed, result

    def test_archive_first_rejects_stale_completion_from_second_connection(self):
        fx = _Fixture()
        second = None
        try:
            a = fx.adapter
            uid, queued, claimed, result = self._enqueue(fx)
            second = Adapter(fx.path, REGISTRY)
            version = a.get_state_version("b1")
            a.archive_scene("b1", uid, version)
            with self.assertRaises(VersionConflict):
                second.complete_memory_task(queued["task_uid"], claimed["lease_token"], result)
            row = a.db.query("SELECT status,result_payload,result_hash FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
            self.assertEqual(row["status"], "cancelled")
            self.assertIsNone(row["result_payload"])
            self.assertIsNone(row["result_hash"])
            self.assertEqual(a.get_state_version("b1"), version + 1)
        finally:
            if second is not None:
                second.close()
            fx.close()

    def test_completion_first_preserves_completed_history(self):
        fx = _Fixture()
        second = None
        try:
            a = fx.adapter
            uid, queued, claimed, result = self._enqueue(fx)
            second = Adapter(fx.path, REGISTRY)
            version = a.get_state_version("b1")
            completed = second.complete_memory_task(queued["task_uid"], claimed["lease_token"], result)
            self.assertEqual(completed["status"], "completed")
            a.archive_scene("b1", uid, version)
            row = a.db.query("SELECT status,result_payload,result_hash,lease_token FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
            self.assertEqual(row["status"], "completed")
            self.assertIsNotNone(row["result_payload"])
            self.assertIsNotNone(row["result_hash"])
            self.assertIsNone(row["lease_token"])
            with self.assertRaises(VersionConflict):
                second.complete_memory_task(queued["task_uid"], claimed["lease_token"], result)
            self.assertEqual(a.get_state_version("b1"), version + 1)
        finally:
            if second is not None:
                second.close()
            fx.close()

    def test_completion_rollup_failure_rolls_back_lease(self):
        from unittest.mock import patch
        fx = _Fixture()
        try:
            a = fx.adapter
            uid, queued, claimed, result = self._enqueue(fx)
            with patch.object(a, "_schedule_chapter_rollup_in_transaction", side_effect=RuntimeError("injected completion failure")):
                with self.assertRaisesRegex(RuntimeError, "completion failure"):
                    a.complete_memory_task(queued["task_uid"], claimed["lease_token"], result)
            row = a.db.query("SELECT status,lease_token,result_payload,result_hash FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
            self.assertEqual(row["status"], "leased")
            self.assertEqual(row["lease_token"], claimed["lease_token"])
            self.assertIsNone(row["result_payload"])
            self.assertIsNone(row["result_hash"])
            self.assertTrue(a.heartbeat_memory_task(queued["task_uid"], claimed["lease_token"]))
        finally:
            fx.close()


class HistoricalRollupVersionFenceTests(unittest.TestCase):
    def test_invalid_and_future_versions(self):
        from unittest.mock import Mock, patch
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(ChapterRollupArchiveMixin, MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        scene = {"scene_uid":"s","order_index":0,"draft_uid":"d","draft_hash":"h","summary_uid":"u","summary_hash":"sh"}
        live = {"branch_uid":"b","chapter_uid":"c","summary_kind":"detailed","source_state_version":5,"scenes":[scene]}
        snapshot = {"manifest":live,"manifest_hash":"unused","source_content":"text"}
        for invalid in (-1, True, "4", None):
            archived = dict(live, source_state_version=invalid)
            h.db.query.return_value = [{"manifest_json":h._memory_json_bytes(archived).decode("utf-8")}]
            with patch.object(h, "_rollup_archive_row", return_value=None):
                with self.assertRaises(StorageError):
                    h._rollup_archive_equivalent(snapshot)
        future = dict(live, source_state_version=6)
        older = dict(live, source_state_version=4)
        h.db.query.return_value = [{"manifest_json":h._memory_json_bytes(x).decode("utf-8")} for x in (future, older)]
        with patch.object(h, "_rollup_archive_row", side_effect=[None, {"projection_uid":"older"}]) as row:
            self.assertEqual(h._rollup_archive_equivalent(snapshot)["projection_uid"], "older")
            self.assertEqual(row.call_count, 2)



class CrossParentMoveRollbackP0(unittest.TestCase):
    def test_rollup_failure_restores_both_parents_and_version(self):
        from unittest.mock import patch
        fx = _Fixture()
        try:
            a = fx.adapter
            chapter = a.create_writing_object("b1", "chapter", "Destination",
                                               parent_uid=fx.book["book_uid"])
            uid = fx.scene["scene_uid"]
            version = a.get_state_version("b1")
            def layout():
                return [tuple(r) for r in a.db.query(
                    "SELECT scene_uid,chapter_uid,order_index,scene_number FROM writing_scenes ORDER BY scene_uid")]
            before = layout()
            with patch.object(a, "_schedule_chapter_rollup_in_transaction",
                              side_effect=RuntimeError("injected move rollback")):
                with self.assertRaisesRegex(RuntimeError, "move rollback"):
                    a.move_writing_object("b1", "scene", uid, "chapter",
                        chapter["chapter_uid"], 0, version, reason="test rollback")
            self.assertEqual(layout(), before)
            self.assertEqual(a.get_state_version("b1"), version)
            result = a.move_writing_object("b1", "scene", uid, "chapter",
                        chapter["chapter_uid"], 0, version, reason="retry move")
            self.assertTrue(result["moved"])
            self.assertEqual(result["state_version"], version + 1)
        finally:
            fx.close()


class P0LifecycleTerminalAndPreviewTests(unittest.TestCase):
    def test_terminal_scene_tasks_are_not_cancelled(self):
        from unittest.mock import patch
        fx = _Fixture()
        try:
            a = fx.adapter
            uid = fx.scene["scene_uid"]
            draft = fx.accept(uid, "terminal history")
            with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
                task = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], a.get_state_version("b1"))
            for status in ("completed", "cancelled", "quarantined"):
                with self.subTest(status=status):
                    a.db.exec("UPDATE memory_outbox SET status=? WHERE task_uid=?", (status, task["task_uid"]))
                    self.assertEqual(a._cancel_scene_summary_tasks_for_lifecycle_in_transaction("b1", uid), 0)
                    row = a.db.query("SELECT status FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
                    self.assertEqual(row["status"], status)
        finally:
            fx.close()

    def test_preview_snapshot_allows_independent_writer(self):
        fx = _Fixture()
        second = None
        try:
            a = fx.adapter
            second = Adapter(fx.path, REGISTRY)
            uid = fx.scene["scene_uid"]
            version = a.get_state_version("b1")
            # Hold the exact read-only transaction while the other connection writes.
            a.db.begin_read_only()
            try:
                before = a.db.query("SELECT lifecycle_state FROM writing_object_state WHERE branch_uid='b1' AND object_type='scene' AND object_uid=?", (uid,))
                result = second.archive_scene("b1", uid, version)
                self.assertTrue(result["changed"])
                during = a.db.query("SELECT lifecycle_state FROM writing_object_state WHERE branch_uid='b1' AND object_type='scene' AND object_uid=?", (uid,))
                self.assertEqual([dict(r) for r in before], [dict(r) for r in during])
            finally:
                a.db.rollback()
            preview = a.preview_scene_permanent_delete("b1", uid)
            self.assertEqual(preview["lifecycle_state"], "tombstoned")
            self.assertFalse(preview["delete_enabled"])
            self.assertFalse(preview["inventory_complete"])
        finally:
            if second is not None:
                second.close()
            fx.close()

class RealMultiSceneRollupP0(unittest.TestCase):
    def test_partial_and_deterministic_sources(self):
        fx = _Fixture()
        try:
            a = fx.adapter
            ids = [fx.scene["scene_uid"], fx.scene2["scene_uid"], fx.scene3["scene_uid"]]
            def project(uid, text):
                draft = fx.accept(uid, "Draft: " + text)
                a.put_summary_projection("b1", "scene", uid, "detailed",
                    draft["draft_uid"], draft["content_hash"], a.get_state_version("b1"), text,
                    generator_version="test", profile_version="test")
            project(ids[0], "Alpha")
            v = a.get_state_version("b1")
            pending = a.inspect_chapter_scene_summary_rollup("b1", fx.chapter["chapter_uid"], v)
            self.assertEqual(pending["status"], "waiting_for_sources")
            self.assertIsNone(pending["snapshot"])
            self.assertEqual(pending["scene_uid"], ids[1])
            project(ids[1], "Beta")
            project(ids[2], "Gamma")
            v = a.get_state_version("b1")
            first = a.build_chapter_scene_summary_rollup_manifest("b1", fx.chapter["chapter_uid"], v)
            second = a.build_chapter_scene_summary_rollup_manifest("b1", fx.chapter["chapter_uid"], v)
            self.assertEqual(first, second)
            self.assertEqual([s["scene_uid"] for s in first["manifest"]["scenes"]], ids)
            self.assertLess(first["source_content"].index("Alpha"), first["source_content"].index("Beta"))
            self.assertLess(first["source_content"].index("Beta"), first["source_content"].index("Gamma"))
            self.assertEqual(a.get_state_version("b1"), v)
            with self.assertRaises(VersionConflict):
                a.build_chapter_scene_summary_rollup_manifest("b1", fx.chapter["chapter_uid"], v-1)
            fx.accept(ids[1], "Changed source")
            pending = a.inspect_chapter_scene_summary_rollup("b1", fx.chapter["chapter_uid"], a.get_state_version("b1"))
            self.assertEqual(pending["status"], "waiting_for_sources")
            self.assertIsNone(pending["snapshot"])
        finally:
            fx.close()


class P1BranchContractTests(unittest.TestCase):
    def test_foreign_preview_and_stale_retry(self):
        fx = _Fixture()
        try:
            a = fx.adapter
            uid = fx.scene["scene_uid"]
            a.ensure_branch("foreign", "foreign-story", "foreign-chat")
            foreign_version = a.get_state_version("foreign")
            with self.assertRaises(StorageError):
                a.preview_scene_permanent_delete("foreign", uid)
            self.assertEqual(a.get_state_version("foreign"), foreign_version)
            v = a.get_state_version("b1")
            self.assertTrue(a.archive_scene("b1", uid, v)["changed"])
            current = a.get_state_version("b1")
            with self.assertRaises(VersionConflict):
                a.archive_scene("b1", uid, v)
            self.assertFalse(a.archive_scene("b1", uid, current)["changed"])
            self.assertEqual(a.get_state_version("b1"), current)
        finally:
            fx.close()




class P0ExpiredLeaseCancellationRegression(unittest.TestCase):
    def test_expired_obsolete_lease_is_cancelled_not_retried(self):
        from unittest.mock import patch
        fx = _Fixture()
        try:
            a = fx.adapter
            uid = fx.scene["scene_uid"]
            draft = fx.accept(uid, "lease source")
            with patch("novelforge_runtime.providers.load_provider_config", return_value={"id":"p","type":"openai","model":"m"}), patch("novelforge_runtime.providers.provider_config_fingerprint", return_value="f"):
                task = a.enqueue_summary_generation("b1", "scene", uid, draft["draft_uid"], a.get_state_version("b1"))
            claimed = a.claim_memory_task()
            self.assertEqual(claimed["task_uid"], task["task_uid"])
            with patch.object(a, "_memory_task_source_is_current", return_value=False):
                a.claim_memory_task(now=claimed["lease_expires_at"] + 1)
            row = a.db.query("SELECT status,lease_token,lease_expires_at,hard_deadline_at,heartbeat_at FROM memory_outbox WHERE task_uid=?", (task["task_uid"],))[0]
            self.assertEqual(row["status"], "cancelled")
            for key in ("lease_token","lease_expires_at","hard_deadline_at","heartbeat_at"):
                self.assertIsNone(row[key])
        finally:
            fx.close()

    def test_move_rejects_non_integer_version_before_mutation(self):
        fx = _Fixture()
        try:
            a = fx.adapter
            uid = fx.scene["scene_uid"]
            version = a.get_state_version("b1")
            before = [dict(r) for r in a.db.query("SELECT scene_uid,chapter_uid,order_index FROM writing_scenes ORDER BY scene_uid")]
            for invalid in (True, False, None, -1, str(version)):
                with self.subTest(invalid=invalid), self.assertRaises(StorageError):
                    a.move_writing_object("b1", "scene", uid, "chapter", fx.chapter["chapter_uid"], 0, invalid, reason="invalid version")
                self.assertEqual(a.get_state_version("b1"), version)
                self.assertEqual([dict(r) for r in a.db.query("SELECT scene_uid,chapter_uid,order_index FROM writing_scenes ORDER BY scene_uid")], before)
        finally:
            fx.close()



class P1UnknownQueueTargetRegression(unittest.TestCase):
    def test_unknown_target_fails_closed_without_draft_lookup(self):
        from unittest.mock import Mock
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        h.db.query.side_effect = [[{"state_version": 7}], [{"branch_uid":"b","current_revision":1,"current_swipe_uid":"s","content_hash":"h"}], [{"lifecycle_state":"active","content_hash":"h"}]]
        task = {"branch_uid":"b","task_type":"extract_proposals_from_candidate","source_state_version":7,"source_message_uid":"m","source_revision":1,"source_swipe_uid":"s","source_content_hash":"h","target_type":"future_target"}
        self.assertFalse(h._memory_task_source_is_current(task))
        self.assertEqual(h.db.query.call_count, 3)

    def test_backoff_is_deterministic_bounded_and_non_decreasing_base(self):
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        values = [MemoryQueueMixin._memory_backoff("task", i) for i in range(1, 16)]
        self.assertEqual(values, [MemoryQueueMixin._memory_backoff("task", i) for i in range(1, 16)])
        self.assertTrue(all(5 <= v <= 1080 for v in values))
        self.assertTrue(all(values[i] >= min(5 * 2**i, 900) for i in range(15)))

class P0P1P2RecoveryDeterminismTests(unittest.TestCase):
    def test_future_noncanonical_archive_is_not_silently_skipped(self):
        import json
        from unittest.mock import Mock
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        class Harness(ChapterRollupArchiveMixin):
            pass
        h = Harness()
        h.db = Mock()
        h._rollup_archive_row = Mock(return_value=None)
        h._memory_json_bytes = Mock(side_effect=lambda value: json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
        live = {"branch_uid":"b","chapter_uid":"c","summary_kind":"detailed","source_state_version":3,
                "scenes":[{"scene_uid":"s","order_index":0,"draft_uid":"d","draft_hash":"dh","summary_uid":"u","summary_hash":"sh"}]}
        future = dict(live, source_state_version=4)
        h.db.query.return_value = [{"manifest_json":json.dumps(future, indent=2)}]
        with self.assertRaises(StorageError):
            h._rollup_archive_equivalent({"manifest":live})
        self.assertEqual(h._rollup_archive_row.call_count, 1)

    def test_expired_recovery_uses_stable_order(self):
        from unittest.mock import Mock
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        h.db.query.side_effect = [[], []]
        self.assertIsNone(h.claim_memory_task(now=100))
        sql = h.db.query.call_args_list[0].args[0]
        self.assertIn("ORDER BY MIN(COALESCE(lease_expires_at,hard_deadline_at),COALESCE(hard_deadline_at,lease_expires_at)),created_at,task_uid", sql)
        h.db.commit.assert_called_once()
        h.db.rollback.assert_not_called()


class P0P1P2PoisonTaskRegression(unittest.TestCase):
    def test_invalid_payload_is_quarantined_before_valid_task_is_claimed(self):
        from unittest.mock import Mock
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        h._memory_task_source_is_current = Mock(return_value=True)
        bad = {"task_uid":"bad","input_payload":"[]","input_hash":__import__("hashlib").sha256(b"[]").hexdigest()}
        good = {"task_uid":"good","input_payload":"{}","input_hash":__import__("hashlib").sha256(b"{}").hexdigest()}
        h.db.query.side_effect = [[], [bad, good], [{"task_uid":"good","input_payload":"{}"}]]
        claimed = h.claim_memory_task(now=100)
        self.assertEqual(claimed["task_uid"], "good")
        self.assertEqual(claimed["input_payload"], {})
        sql = [c.args[0] for c in h.db.exec.call_args_list]
        self.assertTrue(any("status='quarantined'" in s and "invalid input payload" in s for s in sql))
        self.assertTrue(any("status='leased'" in s for s in sql))
        h.db.commit.assert_called_once()
        h.db.rollback.assert_not_called()

class DurableQueueIntegrityP0P1P2(unittest.TestCase):
    def test_hash_mismatch_quarantined_before_source_lookup(self):
        from unittest.mock import Mock
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        h._memory_task_source_is_current = Mock()
        h.db.query.side_effect = [[], [{"task_uid":"bad","input_payload":"{}","input_hash":"0"*64}]]
        self.assertIsNone(h.claim_memory_task(now=100))
        h._memory_task_source_is_current.assert_not_called()
        self.assertIn("status='quarantined'", h.db.exec.call_args.args[0])

    def test_expired_corrupt_lease_is_quarantined_and_fenced(self):
        from unittest.mock import Mock
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        h.db = Mock()
        h._memory_task_source_is_current = Mock()
        h.db.query.side_effect = [[{"task_uid":"bad","lease_token":"old","input_payload":"{","input_hash":"0"*64}], []]
        self.assertIsNone(h.claim_memory_task(now=100))
        h._memory_task_source_is_current.assert_not_called()
        sql, args = h.db.exec.call_args.args
        self.assertIn("status='quarantined'", sql)
        self.assertIn("lease_token=?", sql)
        self.assertEqual(args[-1], "old")

    def test_oversized_payload_is_rejected(self):
        import hashlib
        from novelforge_adapter.memory_queue import MemoryQueueMixin
        class Harness(MemoryQueueMixin):
            pass
        h = Harness()
        raw = "{}" + " " * (h.MEMORY_INPUT_MAX_BYTES + 1)
        with self.assertRaises(ValueError):
            h._validated_queue_input({"input_payload":raw,"input_hash":hashlib.sha256(raw.encode()).hexdigest()})

if __name__ == "__main__":
    unittest.main()
