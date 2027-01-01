"""Schema 0.2.11: book lifecycle cascade + irreversible scene physical delete (introduced in 0.2.10)."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter, SceneDeleteBlocked, StorageError, VersionConflict

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class BookLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "book-lifecycle.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        self.adapter.ensure_branch("other", "story-main", "chat-other")
        project = self.adapter.create_writing_object("main", "project", "Story")
        self.book = self.adapter.create_writing_object(
            "main", "book", "Book One", project["project_uid"])
        self.ch1 = self.adapter.create_writing_object(
            "main", "chapter", "Chapter 1", self.book["book_uid"])
        self.ch2 = self.adapter.create_writing_object(
            "main", "chapter", "Chapter 2", self.book["book_uid"])
        self.sc1 = self.adapter.create_writing_object(
            "main", "scene", "Scene 1", self.ch1["chapter_uid"])
        self.sc2 = self.adapter.create_writing_object(
            "main", "scene", "Scene 2", self.ch2["chapter_uid"])

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def _state(self, branch="main"):
        rows = self.adapter.db.query(
            "SELECT object_type,object_uid,lifecycle_state,metadata FROM writing_object_state "
            "WHERE branch_uid=? ORDER BY object_type,object_uid", (branch,))
        return {str(r["object_type"]) + ":" + str(r["object_uid"]): dict(r) for r in rows}

    def test_book_archive_restore_cascades_chapters_and_scenes_branch_locally(self):
        a = self.adapter
        book_uid = self.book["book_uid"]
        ch1_uid, ch2_uid = self.ch1["chapter_uid"], self.ch2["chapter_uid"]
        sc1_uid, sc2_uid = self.sc1["scene_uid"], self.sc2["scene_uid"]
        draft = a.create_draft(
            "main", "scene", sc1_uid, "Accepted scene prose.",
            a.get_state_version("main"))
        a.accept_draft("main", "scene", sc1_uid, draft["draft_uid"], a.get_state_version("main"))
        version = a.get_state_version("main")
        preview = a.preview_writing_lifecycle("main", "book", book_uid, "archive")
        self.assertEqual(preview["target_type"], "book")
        self.assertEqual(preview["affected_chapter_count"], 2)
        self.assertEqual(preview["child_chapter_transition_count"], 2)
        self.assertEqual(preview["child_scene_transition_count"], 2)
        self.assertEqual(preview["expected_version"], version)
        result = a.set_writing_lifecycle(
            "main", "book", book_uid, "archive", version,
            preview["preview_digest"], "archive the whole book")
        self.assertEqual(result["lifecycle_state"], "tombstoned")
        self.assertEqual(result["child_chapter_transitions"], 2)
        self.assertEqual(result["child_scene_transitions"], 2)
        self.assertEqual(result["state_version"], version + 1 + 2 + 2)
        states = self._state("main")
        for key in ("book:" + book_uid, "chapter:" + ch1_uid, "chapter:" + ch2_uid,
                    "scene:" + sc1_uid, "scene:" + sc2_uid):
            self.assertEqual(states[key]["lifecycle_state"], "tombstoned")
        ch1_marker = json.loads(states["chapter:" + ch1_uid]["metadata"])["lifecycle"]
        self.assertEqual(ch1_marker["archived_by_book_uid"], book_uid)
        sc1_marker = json.loads(states["scene:" + sc1_uid]["metadata"])["lifecycle"]
        self.assertEqual(sc1_marker["archived_by_chapter_uid"], ch1_uid)
        # Branch isolation: the other branch has no states/placement changes.
        self.assertEqual(self._state("other"), {})
        other_placements = a.db.query(
            "SELECT visibility_state FROM writing_scene_placements "
            "WHERE branch_uid='other' AND scene_uid IN (?,?)", (sc1_uid, sc2_uid))
        self.assertEqual({r["visibility_state"] for r in other_placements}, {"active"})
        # Hierarchy hides the entire archived Book subtree and lists only the
        # Book itself for restore; the other branch still shows everything.
        hierarchy = a.get_writing_hierarchy("main")
        self.assertEqual(hierarchy["books"], [])
        self.assertEqual(hierarchy["chapters"], [])
        self.assertEqual(hierarchy["scenes"], [])
        self.assertEqual([item["object_type"] for item in hierarchy["archived"]], ["book"])
        self.assertEqual(hierarchy["archived"][0]["book_uid"], book_uid)
        other_hierarchy = a.get_writing_hierarchy("other")
        self.assertEqual(len(other_hierarchy["books"]), 1)
        self.assertEqual(len(other_hierarchy["chapters"]), 2)
        self.assertEqual(len(other_hierarchy["scenes"]), 2)
        self.assertEqual(other_hierarchy["archived"], [])
        # Direct child restore is refused while an ancestor is archived.
        with self.assertRaises(StorageError) as blocked_chapter:
            a.preview_writing_lifecycle("main", "chapter", ch1_uid, "restore")
        self.assertIn("parent book is archived", str(blocked_chapter.exception))
        with self.assertRaises(StorageError) as blocked_scene:
            a.preview_writing_lifecycle("main", "scene", sc1_uid, "restore")
        self.assertIn("parent chapter is archived", str(blocked_scene.exception))
        # Accepted candidate history is preserved.
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_drafts WHERE scene_uid=?", (sc1_uid,))[0]["n"], 1)
        # Restore returns exactly the cascade; the draft survives.
        version = a.get_state_version("main")
        restore_preview = a.preview_writing_lifecycle("main", "book", book_uid, "restore")
        self.assertEqual(restore_preview["child_chapter_transition_count"], 2)
        self.assertEqual(restore_preview["child_scene_transition_count"], 2)
        restored = a.set_writing_lifecycle(
            "main", "book", book_uid, "restore", version,
            restore_preview["preview_digest"], "restore the book")
        self.assertEqual(restored["lifecycle_state"], "active")
        self.assertEqual(restored["child_chapter_transitions"], 2)
        self.assertEqual(restored["child_scene_transitions"], 2)
        self.assertEqual(restored["state_version"], version + 1 + 2 + 2)
        states = self._state("main")
        for key in ("book:" + book_uid, "chapter:" + ch1_uid, "chapter:" + ch2_uid,
                    "scene:" + sc1_uid, "scene:" + sc2_uid):
            self.assertEqual(states[key]["lifecycle_state"], "active")
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_drafts WHERE scene_uid=?", (sc1_uid,))[0]["n"], 1)
        hierarchy = a.get_writing_hierarchy("main")
        self.assertEqual([b["book_uid"] for b in hierarchy["books"]], [book_uid])
        self.assertEqual({c["chapter_uid"] for c in hierarchy["chapters"]}, {ch1_uid, ch2_uid})
        self.assertEqual({s["scene_uid"] for s in hierarchy["scenes"]}, {sc1_uid, sc2_uid})
        self.assertEqual(hierarchy["archived"], [])
        # Archive-before-archive is invalid; foreign story target is refused.
        with self.assertRaises(StorageError):
            a.preview_writing_lifecycle("main", "book", book_uid, "restore")
        a.ensure_branch("foreign", "story-foreign", "chat-foreign")
        with self.assertRaises(StorageError):
            a.preview_writing_lifecycle("foreign", "book", book_uid, "archive")
        # Stale preview digest/version is rejected.
        version = a.get_state_version("main")
        stale = a.preview_writing_lifecycle("main", "book", book_uid, "archive")
        a.save_writing_outline("main", "scene", sc1_uid, "New outline", version)
        with self.assertRaises(VersionConflict):
            a.set_writing_lifecycle(
                "main", "book", book_uid, "archive", version,
                stale["preview_digest"], "stale book archive")

    def test_book_restore_preserves_independently_archived_scene(self):
        a = self.adapter
        book_uid = self.book["book_uid"]
        sc1_uid, sc2_uid = self.sc1["scene_uid"], self.sc2["scene_uid"]
        version = a.get_state_version("main")
        scene_preview = a.preview_writing_lifecycle("main", "scene", sc2_uid, "archive")
        a.set_writing_lifecycle(
            "main", "scene", sc2_uid, "archive", version,
            scene_preview["preview_digest"], "archive scene 2 alone")
        version = a.get_state_version("main")
        preview = a.preview_writing_lifecycle("main", "book", book_uid, "archive")
        self.assertEqual(preview["child_chapter_transition_count"], 2)
        self.assertEqual(preview["child_scene_transition_count"], 1)
        a.set_writing_lifecycle(
            "main", "book", book_uid, "archive", version,
            preview["preview_digest"], "archive book with one archived scene")
        version = a.get_state_version("main")
        restore_preview = a.preview_writing_lifecycle("main", "book", book_uid, "restore")
        self.assertEqual(restore_preview["child_chapter_transition_count"], 2)
        self.assertEqual(restore_preview["child_scene_transition_count"], 1)
        a.set_writing_lifecycle(
            "main", "book", book_uid, "restore", version,
            restore_preview["preview_digest"], "restore book")
        states = self._state("main")
        self.assertEqual(states["scene:" + sc1_uid]["lifecycle_state"], "active")
        self.assertEqual(states["scene:" + sc2_uid]["lifecycle_state"], "tombstoned")
        hierarchy = a.get_writing_hierarchy("main")
        self.assertEqual({s["scene_uid"] for s in hierarchy["scenes"]}, {sc1_uid})
        archived_scenes = [item for item in hierarchy["archived"] if item["object_type"] == "scene"]
        self.assertEqual([item["scene_uid"] for item in archived_scenes], [sc2_uid])
        self.assertFalse(any(item["object_type"] == "book" for item in hierarchy["archived"]))


class ScenePermanentDeleteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "scene-delete.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        project = self.adapter.create_writing_object("main", "project", "Story")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        self.scene = self.adapter.create_writing_object("main", "scene", "Doomed Scene", chapter["chapter_uid"])

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def _prepare_eligible_scene(self):
        a = self.adapter
        uid = self.scene["scene_uid"]
        note = a.add_scene_note("main", uid, "continuity", "Temporary note",
                                a.get_state_version("main"))
        beat = a.add_scene_beat("main", uid, "goal", "Temporary beat",
                                a.get_state_version("main"))
        a.save_writing_outline("main", "scene", uid, "Temporary outline",
                               a.get_state_version("main"))
        for kind, source_uid in (("scene_note", note["note_uid"]),
                                 ("scene_beat", beat["beat_uid"]),
                                 ("scene_outline", uid)):
            info = a.inspect_source_policy("main", kind, source_uid)
            a.set_source_policy("main", kind, source_uid, visibility="character",
                                epistemic_role="world_fact", known_by=[], actor="author",
                                reason="temporary policy",
                                expected_revision=0, expected_source_hash=info["source_hash"])
        return note["note_uid"], beat["beat_uid"]

    def test_blocked_scene_reports_complete_inventory_and_protected_dependencies(self):
        a = self.adapter
        uid = self.scene["scene_uid"]
        a.ensure_branch("other", "story-main", "chat-other")
        preview = a.preview_scene_permanent_delete("main", uid)
        self.assertTrue(preview["inventory_complete"])
        self.assertFalse(preview["delete_enabled"])
        self.assertIn("shared_scene_branches", preview["blockers"])
        with self.assertRaises(SceneDeleteBlocked) as caught:
            a.delete_scene_permanently(
                "main", uid, preview["state_version"], preview["preview_digest"],
                "blocked-key", explicit_confirmation=True)
        self.assertIn("shared_scene_branches", caught.exception.blockers)
        self.assertTrue(a.db.query("SELECT 1 FROM writing_scenes WHERE scene_uid=?", (uid,)))
        # A draft is immutable history and blocks deletion with a stable code.
        a.ensure_branch("private", "story-private", "chat-private")
        project = a.create_writing_object("private", "project", "P2")
        book = a.create_writing_object("private", "book", "B2", project["project_uid"])
        chapter = a.create_writing_object("private", "chapter", "C2", book["book_uid"])
        scene = a.create_writing_object("private", "scene", "S2", chapter["chapter_uid"])
        draft = a.create_draft("private", "scene", scene["scene_uid"], "Immutable prose.",
                               a.get_state_version("private"))
        a.accept_draft("private", "scene", scene["scene_uid"], draft["draft_uid"],
                       a.get_state_version("private"))
        preview = a.preview_scene_permanent_delete("private", scene["scene_uid"])
        self.assertTrue(preview["inventory_complete"])
        self.assertFalse(preview["delete_enabled"])
        self.assertIn("immutable_drafts", preview["blockers"])
        self.assertIn("writing_audit", preview["blockers"])

    def test_eligible_scene_is_physically_deleted_and_replays_idempotently(self):
        a = self.adapter
        uid = self.scene["scene_uid"]
        note_uid, beat_uid = self._prepare_eligible_scene()
        preview = a.preview_scene_permanent_delete("main", uid)
        self.assertTrue(preview["inventory_complete"])
        self.assertTrue(preview["delete_enabled"], preview["blockers"])
        self.assertEqual(preview["blockers"], [])
        self.assertEqual(preview["references"]["notes"], 1)
        self.assertEqual(preview["references"]["beats"], 1)
        self.assertEqual(preview["references"]["source_policies"], 3)
        version = preview["state_version"]
        digest = preview["preview_digest"]
        # Invalid confirmation, stale digest and stale version fail closed.
        with self.assertRaises(StorageError):
            a.delete_scene_permanently("main", uid, version, digest, "k-bad",
                                       explicit_confirmation=False)
        with self.assertRaises(VersionConflict):
            a.delete_scene_permanently("main", uid, version, "0" * 64, "k-stale",
                                       explicit_confirmation=True)
        with self.assertRaises(VersionConflict):
            a.delete_scene_permanently("main", uid, version + 1, digest, "k-version",
                                       explicit_confirmation=True)
        result = a.delete_scene_permanently(
            "main", uid, version, digest, "delete-key-1",
            explicit_confirmation=True, actor="author", reason="remove unused scene")
        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["replayed"])
        self.assertEqual(result["scene_uid"], uid)
        self.assertGreater(result["resulting_version"], version)
        self.assertEqual(result["deleted_counts"]["scene"], 1)
        self.assertEqual(result["deleted_counts"]["notes"], 1)
        self.assertEqual(result["deleted_counts"]["beats"], 1)
        self.assertEqual(result["deleted_counts"]["placements"], 1)
        self.assertEqual(result["deleted_counts"]["branch_states"], 1)
        self.assertEqual(result["deleted_counts"]["source_policies"], 3)
        # Physical rows are gone across the scene's mutable branch artifacts.
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scenes WHERE scene_uid=?", (uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_notes WHERE note_uid=?", (note_uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_beats WHERE beat_uid=?", (beat_uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_placements WHERE scene_uid=?", (uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_object_state WHERE object_uid=?", (uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM writing_source_policies WHERE source_uid IN (?,?,?)",
            (note_uid, beat_uid, uid))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=?",
            (note_uid,))[0]["n"], 0)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM scene_delete_receipts WHERE idempotency_key='delete-key-1'")[0]["n"], 1)
        # Replaying the same idempotency key returns the stored receipt without mutation.
        after_version = a.get_state_version("main")
        replay = a.delete_scene_permanently(
            "main", uid, version, digest, "delete-key-1",
            explicit_confirmation=True)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["receipt_uid"], result["receipt_uid"])
        self.assertEqual(replay["resulting_version"], result["resulting_version"])
        self.assertEqual(a.get_state_version("main"), after_version)
        self.assertEqual(a.db.query(
            "SELECT COUNT(*) AS n FROM scene_delete_receipts WHERE idempotency_key='delete-key-1'")[0]["n"], 1)
        # Receipts are append-only.
        with self.assertRaises(sqlite3.IntegrityError):
            a.db.exec("UPDATE scene_delete_receipts SET reason='changed'")
        with self.assertRaises(sqlite3.IntegrityError):
            a.db.exec("DELETE FROM scene_delete_receipts")
        with self.assertRaises(StorageError):
            a.preview_scene_permanent_delete("main", uid)


class SceneDeleteAndBookLifecycleHttpTests(unittest.TestCase):
    """HTTP surface for book lifecycle and permanent delete (real Adapter)."""

    def setUp(self):
        from novelforge_runtime.web import create_server
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "http-0210.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        project = self.adapter.create_writing_object("main", "project", "Story")
        self.book = self.adapter.create_writing_object(
            "main", "book", "Book", project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "main", "chapter", "Chapter", self.book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "main", "scene", "HTTPScene", self.chapter["chapter_uid"])
        self.runtime = _FakeRuntime(self.adapter)
        self.server = create_server(self.adapter, self.runtime, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.adapter.close()
        self.tmp.cleanup()

    def _get(self, path):
        try:
            with urlopen(self.base + path, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def _post(self, path, payload):
        req = Request(self.base + path, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def test_book_lifecycle_and_permanent_delete_routes(self):
        book_uid = self.book["book_uid"]
        status, body = self._get(
            "/api/writing/lifecycle-preview?branch_uid=main&target_type=book&target_uid="
            + book_uid + "&action=archive")
        self.assertEqual(status, 200, body)
        preview = body["preview"]
        self.assertEqual(preview["target_type"], "book")
        self.assertEqual(preview["child_chapter_transition_count"], 1)
        status, body = self._post("/api/writing/lifecycle", {
            "branch_uid": "main", "target_type": "book", "target_uid": book_uid,
            "action": "archive", "expected_version": preview["expected_version"],
            "preview_digest": preview["preview_digest"], "reason": "archive via HTTP",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["result"]["lifecycle_state"], "tombstoned")
        status, body = self._get(
            "/api/writing/lifecycle-preview?branch_uid=main&target_type=book&target_uid="
            + book_uid + "&action=restore")
        self.assertEqual(status, 200, body)
        status, body = self._post("/api/writing/lifecycle", {
            "branch_uid": "main", "target_type": "book", "target_uid": book_uid,
            "action": "restore", "expected_version": body["preview"]["expected_version"],
            "preview_digest": body["preview"]["preview_digest"], "reason": "restore via HTTP",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["result"]["lifecycle_state"], "active")
        # Permanent delete preview + confirmation validation + completed + replay.
        uid = self.scene["scene_uid"]
        status, body = self._get(
            "/api/writing/permanent-delete-preview?branch_uid=main&scene_uid=" + uid)
        self.assertEqual(status, 200, body)
        preview = body["preview"]
        self.assertTrue(preview["inventory_complete"])
        self.assertTrue(preview["delete_enabled"], preview["blockers"])
        payload = {
            "branch_uid": "main", "scene_uid": uid,
            "expected_version": preview["state_version"],
            "preview_digest": preview["preview_digest"],
            "idempotency_key": "http-delete-1",
            "explicit_confirmation": True,
            "reason": "remove via HTTP",
        }
        status, body = self._post("/api/writing/permanent-delete",
                                  dict(payload, explicit_confirmation=False))
        self.assertEqual(status, 400, body)
        status, body = self._post("/api/writing/permanent-delete", payload)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["result"]["status"], "completed")
        status, body = self._post("/api/writing/permanent-delete", payload)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["result"]["replayed"])
        # A protected (draft-bearing) scene returns 409 with structured blockers.
        scene2 = self.adapter.create_writing_object(
            "main", "scene", "Protected", self.chapter["chapter_uid"])
        draft = self.adapter.create_draft(
            "main", "scene", scene2["scene_uid"], "Protected prose.",
            self.adapter.get_state_version("main"))
        self.adapter.accept_draft("main", "scene", scene2["scene_uid"], draft["draft_uid"],
                                  self.adapter.get_state_version("main"))
        status, body = self._get(
            "/api/writing/permanent-delete-preview?branch_uid=main&scene_uid=" + scene2["scene_uid"])
        self.assertEqual(status, 200, body)
        preview = body["preview"]
        self.assertFalse(preview["delete_enabled"])
        status, body = self._post("/api/writing/permanent-delete", {
            "branch_uid": "main", "scene_uid": scene2["scene_uid"],
            "expected_version": preview["state_version"],
            "preview_digest": preview["preview_digest"],
            "idempotency_key": "http-delete-blocked",
            "explicit_confirmation": True,
        })
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "SceneDeleteBlocked")
        self.assertIn("immutable_drafts", body["blockers"])


class _FakeRuntime:
    def __init__(self, adapter):
        self.adapter = adapter
        self.client = None
        self.model = "mock-model"
        self.profile = {}
        self.profile_name = "default"
        self.system_prompt_lang = "en"
        self.role_provider_factory = None

    def cancel_generation(self, request_uid):
        return False


if __name__ == "__main__":
    unittest.main()
