"""HTTP Source Policy routes: explicit CAS classification and generic denials."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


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


class SourcePolicyHttpTests(unittest.TestCase):
    def setUp(self):
        from novelforge_adapter import Adapter
        from novelforge_runtime.web import create_server
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "source_policy.db"), REGISTRY)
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

    def _inspect_path(self, kind="scene_draft", uid=None):
        uid = self.draft_uid if uid is None else uid
        return ("/api/source-policy?branch_uid=b1&source_kind=" + kind +
                "&source_uid=" + uid)

    def test_inspect_classify_and_reclassify_roundtrip(self):
        status, body = self._get(self._inspect_path())
        self.assertEqual(status, 200, body)
        initial = body["policy"]
        self.assertFalse(initial["classified"])
        self.assertEqual(initial["policy_revision"], 0)
        self.assertEqual(len(initial["source_hash"]), 64)
        status, body = self._post("/api/source-policy", {
            "branch_uid": "b1", "source_kind": "scene_draft", "source_uid": self.draft_uid,
            "visibility": "character", "epistemic_role": "world_fact", "known_by": [],
            "actor": "author", "reason": "author classification",
            "expected_revision": 0, "expected_source_hash": initial["source_hash"],
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["policy"]["policy_revision"], 1)
        self.assertEqual(body["policy"]["source_hash"], initial["source_hash"])
        self.assertEqual(body["policy"]["reason"], "author classification")
        status, body = self._get(self._inspect_path())
        self.assertTrue(body["policy"]["classified"])
        self.assertEqual(body["policy"]["policy_revision"], 1)
        # Reclassification to author-only must still use compare-and-swap and is audited.
        status, body = self._post("/api/source-policy", {
            "branch_uid": "b1", "source_kind": "scene_draft", "source_uid": self.draft_uid,
            "visibility": "author_only", "epistemic_role": "author_knowledge",
            "known_by": [], "actor": "author", "reason": "author-only reveal",
            "expected_revision": 1, "expected_source_hash": initial["source_hash"],
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["policy"]["policy_revision"], 2)
        audit = self.adapter.db.query(
            "SELECT policy_revision,changed_by,reason FROM writing_source_policy_audit "
            "WHERE branch_uid='b1' AND source_kind='scene_draft' AND source_uid=? "
            "ORDER BY policy_revision", (self.draft_uid,))
        self.assertEqual([(row["policy_revision"], row["changed_by"], row["reason"]) for row in audit],
                         [(1, "author", "author classification"), (2, "author", "author-only reveal")])

    def test_cas_conflicts_and_validation_errors(self):
        initial = self._get(self._inspect_path())[1]["policy"]
        base = {"branch_uid": "b1", "source_kind": "scene_draft",
                "source_uid": self.draft_uid, "visibility": "character",
                "epistemic_role": "world_fact", "known_by": [], "actor": "author",
                "reason": "initial classification",
                "expected_revision": 0, "expected_source_hash": initial["source_hash"]}
        self.assertEqual(self._post("/api/source-policy", base)[0], 200)
        # Stale revision and stale digest both map to 409 VersionConflict.
        status, body = self._post("/api/source-policy", base)
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        status, body = self._post("/api/source-policy", dict(
            base, expected_revision=1, expected_source_hash="0" * 64))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        # Missing reason is rejected at the HTTP boundary.
        without_reason = {k: v for k, v in base.items() if k != "reason"}
        status, body = self._post("/api/source-policy", without_reason)
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "reason is required")
        # Unsupported kind, invalid pairs and malformed CAS fields are 400.
        for overrides, needle in (
                ({"source_kind": "mystery_kind"}, "unsupported source kind"),
                ({"visibility": "author_only", "epistemic_role": "world_fact"},
                 "invalid visibility/role pair"),
                ({"visibility": "character", "epistemic_role": "character_belief",
                  "known_by": []}, "restricted knowledge requires known_by"),
                ({"expected_revision": "1"}, "expected_revision must be a non-negative integer"),
                ({"expected_revision": True}, "expected_revision must be a non-negative integer"),
                ({"actor": ""}, "actor is required"),
                ({"reason": "   "}, "reason is required"),
                ({"expected_source_hash": "abc"}, "expected_source_hash must be a SHA-256 digest"),
                ({"source_uid": ""}, "source_uid is required")):
            status, body = self._post("/api/source-policy", dict(base, **overrides))
            self.assertEqual(status, 400, (overrides, body))
            self.assertEqual(body["error"]["message"], needle, overrides)

    def test_generic_denial_for_unknown_sources(self):
        status, body = self._get(self._inspect_path(uid="missing-draft"))
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["message"], "source policy target not found")
        status, body = self._get(
            "/api/source-policy?branch_uid=no-such-branch&source_kind=scene_draft&source_uid="
            + self.draft_uid)
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["message"], "source policy target not found")
        status, body = self._get(self._inspect_path(kind="mystery_kind"))
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "unsupported source kind")
        status, body = self._get("/api/source-policy?branch_uid=b1&source_kind=scene_draft")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"],
                         "branch_uid, source_kind and source_uid are required")

    def test_repeated_phrases_narrative_audience_policy_gate(self):
        path = ("/api/repeated-phrases?branch_uid=b1&target_type=scene&target_uid=" +
                self.scene["scene_uid"])
        # Editor default is the author-tooling surface and needs no policy.
        status, body = self._get(path)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["repeats"]["repeat_count"], 1)
        status, body = self._get(path + "&audience=narrative&pov_char=pov-a")
        self.assertEqual(status, 422, body)
        generic = body["error"]["message"]
        self.assertEqual(generic, "accepted draft is unavailable for this audience")
        # An unknown target returns the same generic denial (no existence oracle).
        status, body = self._get(
            "/api/repeated-phrases?branch_uid=b1&target_type=scene&target_uid=missing-scene"
            "&audience=narrative&pov_char=pov-a")
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["message"], generic)
        status, body = self._get(path + "&audience=narrative")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"],
                         "pov_char is required for narrative audience")
        # Character policy known to pov-a: allowed for pov-a only.
        initial = self._get(self._inspect_path())[1]["policy"]
        status, body = self._post("/api/source-policy", {
            "branch_uid": "b1", "source_kind": "scene_draft", "source_uid": self.draft_uid,
            "visibility": "character", "epistemic_role": "character_belief",
            "known_by": ["pov-a"], "actor": "author", "reason": "restricted to pov-a",
            "expected_revision": 0, "expected_source_hash": initial["source_hash"],
        })
        self.assertEqual(status, 200, body)
        status, body = self._get(path + "&audience=narrative&pov_char=pov-a")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["repeats"]["repeat_count"], 1)
        status, body = self._get(path + "&audience=narrative&pov_char=pov-b")
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["message"], generic)
        # Author-only blocks narrative egress; the editor surface still works.
        status, body = self._post("/api/source-policy", {
            "branch_uid": "b1", "source_kind": "scene_draft", "source_uid": self.draft_uid,
            "visibility": "author_only", "epistemic_role": "author_knowledge",
            "known_by": [], "actor": "author", "reason": "author-only reveal",
            "expected_revision": 1, "expected_source_hash": initial["source_hash"],
        })
        self.assertEqual(status, 200, body)
        status, body = self._get(path + "&audience=narrative&pov_char=pov-a")
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["message"], generic)
        status, body = self._get(path)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["repeats"]["repeat_count"], 1)


if __name__ == "__main__":
    unittest.main()
