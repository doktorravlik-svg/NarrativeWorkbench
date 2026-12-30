import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_runtime.web import create_server


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {"item.owner": "mutable"}}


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


class ContinuityLintEndpointTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", book["book_uid"])
        self.first = self.a.create_writing_object("b1", "scene", "First", chapter["chapter_uid"])
        self.second = self.a.create_writing_object("b1", "scene", "Second", chapter["chapter_uid"])
        self._set_metadata(self.first["scene_uid"], {
            "continuity_review": {"establishes_presence": [{"character_uid": "char_a", "location_uid": "loc_hall"}]}
        })
        self._set_metadata(self.second["scene_uid"], {
            "continuity_review": {"requires_presence": [{"character_uid": "char_a", "location_uid": "loc_kitchen"}]}
        })

        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def _set_metadata(self, scene_uid, metadata):
        self.a.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", scene_uid, json.dumps(metadata), 1))
        self.a.db.commit()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _post(self, path, payload):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_lint_endpoint_returns_normalized_envelope(self):
        status, body = self._post("/api/continuity/lint", {
            "branch_uid": "b1",
            "scene_uid": self.second["scene_uid"],
        })
        self.assertEqual(status, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("protocol", {}).get("schema_version"), "continuity_lint.v1")
        self.assertEqual(body.get("scene_uid"), self.second["scene_uid"])
        self.assertEqual(body.get("scope"), "author_declared_metadata_only")
        self.assertFalse(body.get("natural_language_inference"))
        findings = body.get("findings") or []
        self.assertTrue(findings)
        f = findings[0]
        self.assertEqual(f.get("rule_id"), "declared_presence_prerequisite_unmet")
        self.assertEqual(f.get("code"), "declared_presence_prerequisite_unmet")
        self.assertEqual(f.get("rule_version"), "declared_continuity.v1")
        self.assertEqual(f.get("confidence_basis"), "deterministic_declared_metadata")
        self.assertIn("limitations", body)
        self.assertIn("no_natural_language_inference", body["limitations"])
        self.assertIsNone(body.get("pov_char"))

    def test_lint_endpoint_accepts_expected_version(self):
        version = self.a.get_state_version("b1")
        status, body = self._post("/api/continuity/lint", {
            "branch_uid": "b1",
            "scene_uid": self.second["scene_uid"],
            "expected_version": version,
            "pov_char": "Alice",
            "scope": "scene",
        })
        self.assertEqual(status, 200)
        self.assertEqual(body.get("state_version"), version)
        self.assertEqual(body.get("pov_char"), "Alice")

    def test_lint_endpoint_rejects_stale_expected_version(self):
        status, body = self._post("/api/continuity/lint", {
            "branch_uid": "b1",
            "scene_uid": self.second["scene_uid"],
            "expected_version": 999999,
        })
        self.assertEqual(status, 409)
        self.assertEqual((body.get("error") or {}).get("type"), "StaleAnalysisError")

    def test_lint_endpoint_rejects_bad_scope(self):
        status, _ = self._post("/api/continuity/lint", {
            "branch_uid": "b1",
            "scene_uid": self.second["scene_uid"],
            "scope": "book",
        })
        self.assertEqual(status, 400)

    def test_lint_endpoint_rejects_missing_scene(self):
        status, _ = self._post("/api/continuity/lint", {"branch_uid": "b1"})
        self.assertEqual(status, 400)

    def test_lint_endpoint_read_only_state_version_unchanged(self):
        before = self.a.get_state_version("b1")
        status, _ = self._post("/api/continuity/lint", {
            "branch_uid": "b1",
            "scene_uid": self.second["scene_uid"],
        })
        self.assertEqual(status, 200)
        after = self.a.get_state_version("b1")
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
