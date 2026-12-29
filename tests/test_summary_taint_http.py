"""HTTP Summary taint/clear and author-only Ledger purge routes + MCP/ST boundaries."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}
WORKER = ROOT / "sillytavern-server-plugin" / "worker.py"
FIELD_REGISTRY = ROOT / "novelforge_fields.registry.json"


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

    def _build_context(self, branch_uid, mode, task, target_type, target_uid,
                       pov_char, participants, context_budget, selected_draft_uid=None,
                       include_notes=True, include_beats=False, scene_window=1,
                       cancel_event=None):
        if mode == "RP":
            return self.adapter.build_context(
                branch_uid, pov_char=pov_char, participants=participants,
                budget=context_budget)
        return self.adapter.build_writing_context(
            branch_uid, pov_char=pov_char, participants=participants,
            object_type=target_type, object_uid=target_uid, budget=context_budget,
            mode={"Novel": "novel", "Co-writer": "co_writer",
                  "Universal": "universal"}[mode],
            task=task, selected_draft_uid=selected_draft_uid,
            include_notes=include_notes, include_beats=include_beats,
            scene_window=scene_window)


class SummaryTaintHttpTests(unittest.TestCase):
    def setUp(self):
        from novelforge_adapter import Adapter
        from novelforge_runtime.web import create_server
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "summary_taint.db"
        self.adapter = Adapter(str(self.db_path), REGISTRY)
        self.adapter.ensure_branch("b1", "story-1", "chat-1")
        project = self.adapter.create_writing_object("b1", "project", "Story")
        book = self.adapter.create_writing_object("b1", "book", "Book", project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "b1", "chapter", "Chapter", book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "b1", "scene", "Scene", self.chapter["chapter_uid"])
        draft = self.adapter.create_draft(
            "b1", "scene", self.scene["scene_uid"],
            "A traveler enters an observatory.", self.adapter.get_state_version("b1"))
        self.adapter.accept_draft(
            "b1", "scene", self.scene["scene_uid"], draft["draft_uid"],
            self.adapter.get_state_version("b1"))
        self.draft_uid = draft["draft_uid"]
        self.draft_hash = draft["content_hash"]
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

    def _mcp_fetch(self, method, path, body=None):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(self.base + path, data=data, headers=headers, method=method)
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _add_author_only(self, uid="secret-1"):
        digest = hashlib.sha256(("private:" + uid).encode()).hexdigest()
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,was_value,now_value,cause,certainty,assertion_status,lifecycle_state,known_by,visibility,epistemic_role,content_hash) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (uid, "b1", "b1|" + uid, "secret", "secret", "immutable", "unknown",
             "private knowledge", "author-only purge test", "confirmed", "active",
             "active", "[]", "author_only", "author_knowledge", digest))
        self.adapter.db.commit()
        return digest

    def _add_public(self, uid="public-1"):
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,cause,certainty,assertion_status,lifecycle_state,visibility,epistemic_role,content_hash) "
            "VALUES(?,'b1',?,'item','owner','mutable','test','confirmed','active','active','character','world_fact',?)",
            (uid, "b1|" + uid, "a" * 64))
        self.adapter.db.commit()

    def _add_summary(self, text="The traveler finds a private hidden message."):
        return self.adapter.put_summary_projection(
            "b1", "scene", self.scene["scene_uid"], "detailed", self.draft_uid,
            self.draft_hash, self.adapter.get_state_version("b1"), text)["summary_uid"]

    def _classify_scene_draft(self):
        policy = self.adapter.inspect_source_policy("b1", "scene_draft", self.draft_uid)
        self.adapter.set_source_policy(
            "b1", "scene_draft", self.draft_uid, visibility="character",
            epistemic_role="world_fact", known_by=[], actor="author",
            reason="test classification", expected_revision=0,
            expected_source_hash=policy["source_hash"])

    def _purge_payload(self, **overrides):
        payload = {
            "branch_uid": "b1", "record_uid": "secret-1",
            "expected_version": self.adapter.get_state_version("b1"),
            "expected_record_version": 1, "actor": "author",
            "reason": "approved privacy purge",
        }
        payload.update(overrides)
        return payload

    def test_status_purge_clear_roundtrip_over_http(self):
        self._add_summary()
        self._add_author_only("secret-1")
        status, body = self._get("/api/summary-taint?branch_uid=b1")
        self.assertEqual(status, 200, body)
        self.assertFalse(body["taint"]["active"])
        self.assertEqual(body["taint"]["generation"], 0)
        self.assertEqual(body["taint"]["sources"], [])
        self.assertEqual(self._get("/api/summary-taint")[0], 400)
        status, body = self._get("/api/summary-taint?branch_uid=missing-branch")
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["type"], "NotFoundError")
        status, body = self._get(
            "/api/summary-taint/manifest?branch_uid=b1")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "expected_version is required")
        status, body = self._get("/api/ledger/purge-preview?branch_uid=b1")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "record_uid is required")
        status, body = self._get(
            "/api/ledger/purge-preview?branch_uid=b1&record_uid=secret-1")
        self.assertEqual(status, 200, body)
        preview = body["preview"]
        self.assertTrue(preview["eligible"])
        self.assertEqual(preview["blockers"], [])
        self.assertEqual(preview["record_version"], 1)
        self.assertEqual(preview["visibility"], "author_only")
        self.assertNotIn("private knowledge", json.dumps(preview))
        # Malformed purge requests are rejected at the HTTP boundary.
        for overrides, needle in (
                ({"record_uid": ""}, "record_uid is required"),
                ({"reason": "   "}, "reason is required"),
                ({"actor": ""}, "actor is required"),
                ({"expected_version": True},
                 "expected_version must be a non-negative integer"),
                ({"expected_version": -1},
                 "expected_version must be a non-negative integer"),
                ({"expected_record_version": 0},
                 "expected_record_version must be a positive integer")):
            status, body = self._post(
                "/api/ledger/purge-author-only", self._purge_payload(**overrides))
            self.assertEqual(status, 400, (overrides, body))
            self.assertEqual(body["error"]["message"], needle, overrides)
        # Stale branch version and stale record version are 409 VersionConflict.
        status, body = self._post(
            "/api/ledger/purge-author-only",
            self._purge_payload(expected_version=999))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        status, body = self._post(
            "/api/ledger/purge-author-only",
            self._purge_payload(expected_record_version=7))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"], 1)
        # Successful purge atomically deletes the row and raises Summary taint.
        before_version = self.adapter.get_state_version("b1")
        status, body = self._post("/api/ledger/purge-author-only", self._purge_payload())
        self.assertEqual(status, 200, body)
        result = body["result"]
        self.assertTrue(result["deleted"])
        self.assertTrue(result["summary_taint"]["active"])
        self.assertEqual(result["state_version"], before_version + 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"], 0)
        status, body = self._get("/api/summary-taint?branch_uid=b1")
        self.assertEqual(status, 200, body)
        taint = body["taint"]
        self.assertTrue(taint["active"])
        self.assertEqual(taint["generation"], 1)
        self.assertEqual(taint["state_version"], before_version + 1)
        self.assertEqual(taint["sources"][-1]["action"], "author_only_purge")
        self.assertEqual(taint["sources"][-1]["source_record_uid"], "secret-1")
        self.assertEqual(taint["sources"][-1]["reason"], "approved privacy purge")
        self.assertEqual(taint["sources"][-1]["source_content_hash"],
                         hashlib.sha256(b"private:secret-1").hexdigest())
        self.assertNotIn("private knowledge", json.dumps(taint))
        self.assertGreaterEqual(taint["tainted_set"]["stale_summary_projections"], 1)
        self.assertTrue(taint["rebuild"]["ready"])
        self.assertEqual(taint["rebuild"]["blockers"], [])
        self.assertEqual(len(taint["rebuild"]["manifest_hash"]), 64)
        status, body = self._get(
            "/api/summary-taint/manifest?branch_uid=b1&expected_version=%d"
            % taint["state_version"])
        self.assertEqual(status, 200, body)
        manifest = body["manifest"]
        manifest_hash = body["manifest_hash"]
        self.assertEqual(manifest_hash, taint["rebuild"]["manifest_hash"])
        self.assertEqual(manifest["taint_generation"], 1)
        self.assertEqual(manifest["state_version"], taint["state_version"])
        self.assertEqual(manifest["branch_uid"], "b1")
        self.assertTrue(manifest["sources"])
        self.assertTrue(all(len(source["content_hash"]) == 64
                            for source in manifest["sources"]))
        # Clear requires actor/reason/SHA-256 manifest and a matching rebuild hash.
        for overrides, needle in (
                ({"actor": ""}, "actor is required"),
                ({"reason": " "}, "reason is required"),
                ({"expected_manifest_hash": "abc"},
                 "expected_manifest_hash must be a SHA-256 digest")):
            status, body = self._post("/api/summary-taint/clear", {
                "branch_uid": "b1", "expected_version": taint["state_version"],
                "expected_manifest_hash": manifest_hash,
                "actor": "author", "reason": "rebuild checked", **overrides})
            self.assertEqual(status, 400, (overrides, body))
            self.assertEqual(body["error"]["message"], needle, overrides)
        status, body = self._post("/api/summary-taint/clear", {
            "branch_uid": "b1", "expected_version": taint["state_version"],
            "expected_manifest_hash": "0" * 64,
            "actor": "author", "reason": "rebuild checked"})
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        self.assertTrue(self._get("/api/summary-taint?branch_uid=b1")[1]["taint"]["active"])
        status, body = self._post("/api/summary-taint/clear", {
            "branch_uid": "b1", "expected_version": taint["state_version"],
            "expected_manifest_hash": manifest_hash,
            "actor": "author", "reason": "rebuild checked"})
        self.assertEqual(status, 200, body)
        cleared = body["result"]
        self.assertEqual(cleared["status"], "cleared")
        self.assertEqual(cleared["manifest_hash"], manifest_hash)
        self.assertEqual(body["state_version"], taint["state_version"] + 1)
        status, body = self._post("/api/summary-taint/clear", {
            "branch_uid": "b1", "expected_version": cleared["state_version"],
            "expected_manifest_hash": manifest_hash,
            "actor": "author", "reason": "idempotent retry"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["result"]["status"], "already_clear")
        status, body = self._get("/api/summary-taint?branch_uid=b1")
        self.assertEqual(status, 200, body)
        after = body["taint"]
        self.assertFalse(after["active"])
        self.assertEqual(after["cleared_by"], "author")
        self.assertEqual(after["clear_reason"], "rebuild checked")
        self.assertFalse(after["rebuild"]["required"])
        self.assertEqual([row["action"] for row in after["sources"]],
                         ["author_only_purge", "trusted_rebuild"])

    def test_purge_dependency_blockers_and_failed_manifest_over_http(self):
        self._add_author_only("secret-1")
        self._add_author_only("secret-2")
        self._add_public("public-1")
        version = self.adapter.get_state_version("b1")
        self.assertEqual(self.adapter.add_record_dependency(
            "b1", "secret-1", "public-1", version, reason="depends on secret"),
            "committed")
        status, body = self._get(
            "/api/ledger/purge-preview?branch_uid=b1&record_uid=secret-1")
        self.assertEqual(status, 200, body)
        preview = body["preview"]
        self.assertFalse(preview["eligible"])
        self.assertEqual([item["code"] for item in preview["blockers"]],
                         ["record_dependencies", "record_dependency_audit"])
        self.assertEqual([item["count"] for item in preview["blockers"]], [1, 1])
        self.assertNotIn("private knowledge", json.dumps(preview))
        status, body = self._post(
            "/api/ledger/purge-author-only", self._purge_payload())
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "LedgerPurgeBlocked")
        self.assertEqual([item["code"] for item in body["blockers"]],
                         ["record_dependencies", "record_dependency_audit"])
        self.assertNotIn("private knowledge", json.dumps(body))
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE record_uid='secret-1'")[0]["n"], 1)
        self.assertFalse(self._get(
            "/api/summary-taint?branch_uid=b1")[1]["taint"]["active"])
        status, body = self._get(
            "/api/ledger/purge-preview?branch_uid=b1&record_uid=public-1")
        self.assertEqual(status, 200, body)
        self.assertFalse(body["preview"]["eligible"])
        self.assertEqual([item["code"] for item in body["preview"]["blockers"]],
                         ["not_author_only", "record_dependencies",
                          "record_dependency_audit"])
        status, body = self._post(
            "/api/ledger/purge-author-only", self._purge_payload(record_uid="public-1"))
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["type"], "StorageError")
        status, body = self._get(
            "/api/ledger/purge-preview?branch_uid=b1&record_uid=missing-record")
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["type"], "NotFoundError")
        # A clean purge raises taint, but a remaining author-only row still
        # blocks the trusted rebuild manifest fail-closed.
        status, body = self._post(
            "/api/ledger/purge-author-only", self._purge_payload(record_uid="secret-2"))
        self.assertEqual(status, 200, body)
        status, body = self._get("/api/summary-taint?branch_uid=b1")
        taint = body["taint"]
        self.assertTrue(taint["active"])
        self.assertFalse(taint["rebuild"]["ready"])
        self.assertEqual(taint["rebuild"]["blockers"],
                         [{"code": "author_only_ledger_rows_remaining", "count": 1}])
        self.assertIsNone(taint["rebuild"]["manifest_hash"])
        status, body = self._get(
            "/api/summary-taint/manifest?branch_uid=b1&expected_version=%d"
            % taint["state_version"])
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["type"], "StorageError")
        self.assertIn("author-only Ledger rows remain", body["error"]["message"])

    def test_context_and_mcp_get_context_respect_taint_over_http(self):
        from novelforge_runtime import mcp_server
        self._classify_scene_draft()
        self._add_summary()
        context_path = ("/api/context?branch_uid=b1&target_type=scene&target_uid="
                        + self.scene["scene_uid"] + "&pov_char=pov-a&mode=Novel&budget=6000")
        status, body = self._get(context_path)
        self.assertEqual(status, 200, body)
        self.assertIn("private hidden message", json.dumps(body["context"]["blocks"]))
        self._add_author_only("secret-1")
        status, body = self._post(
            "/api/ledger/purge-author-only", self._purge_payload())
        self.assertEqual(status, 200, body)
        status, body = self._get(context_path)
        self.assertEqual(status, 200, body)
        context = body["context"]
        self.assertNotIn("private hidden message", json.dumps(context["blocks"]))
        self.assertIn([self.scene["scene_uid"] + ":summary", "pov_filtered_summary"],
                      context["dropped"])
        # MCP get_context proxies the same HTTP context route and sees taint.
        response = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "get_context", "arguments": {
                "branch_uid": "b1", "target_type": "scene",
                "target_uid": self.scene["scene_uid"],
                "mode": "Novel", "budget": 6000}}}, self._mcp_fetch)
        self.assertFalse(response["result"]["isError"], response)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertNotIn("private hidden message", json.dumps(payload["context"]["blocks"]))
        self.assertIn([self.scene["scene_uid"] + ":summary", "pov_filtered_summary"],
                      payload["context"]["dropped"])
        # Trusted rebuild + clear lifts the hidden state and allows a fresh summary.
        status, body = self._get("/api/summary-taint?branch_uid=b1")
        taint = body["taint"]
        status, body = self._post("/api/summary-taint/clear", {
            "branch_uid": "b1", "expected_version": taint["state_version"],
            "expected_manifest_hash": taint["rebuild"]["manifest_hash"],
            "actor": "author", "reason": "rebuild checked"})
        self.assertEqual(status, 200, body)
        self.adapter.put_summary_projection(
            "b1", "scene", self.scene["scene_uid"], "detailed", self.draft_uid,
            self.draft_hash, self.adapter.get_state_version("b1"),
            "The traveler finds a public message.")
        status, body = self._get(context_path)
        self.assertEqual(status, 200, body)
        context = body["context"]
        self.assertIn("public message", json.dumps(context["blocks"]))
        self.assertNotIn([self.scene["scene_uid"] + ":summary", "pov_filtered_summary"],
                         context["dropped"])

    def test_sillytavern_worker_respects_branch_summary_taint(self):
        queued = self.adapter.enqueue_summary_generation(
            "b1", "scene", self.scene["scene_uid"], self.draft_uid,
            self.adapter.get_state_version("b1"), summary_kind="detailed")
        self._add_author_only("secret-1")
        status, body = self._post(
            "/api/ledger/purge-author-only", self._purge_payload())
        self.assertEqual(status, 200, body)
        env = os.environ.copy()
        env["NOVELFORGE_DB_PATH"] = str(self.db_path)
        env["NOVELFORGE_REGISTRY_PATH"] = str(FIELD_REGISTRY)
        process = subprocess.Popen(
            [sys.executable, str(WORKER)], cwd=str(ROOT), env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1)
        try:
            def call(op, args=None):
                process.stdin.write(json.dumps(
                    {"id": 1, "op": op, "args": args or {}}) + "\n")
                process.stdin.flush()
                return json.loads(process.stdout.readline())
            health = call("health")
            self.assertTrue(health["ok"], health)
            version = self.adapter.get_state_version("b1")
            response = call("enqueue_summary_generation", {
                "branch_uid": "b1", "target_type": "scene",
                "target_uid": self.scene["scene_uid"],
                "draft_uid": self.draft_uid, "expected_version": version})
            self.assertFalse(response["ok"])
            self.assertEqual(response["error"]["type"], "StorageError")
            self.assertIn("Summary taint", response["error"]["message"])
            claimed = call("claim_memory_task")
            self.assertTrue(claimed["ok"], claimed)
            self.assertIsNone(claimed["result"])
        finally:
            if process.poll() is None:
                process.stdin.close()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=5)
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream and not stream.closed:
                    stream.close()
        task = self.adapter.db.query(
            "SELECT status FROM memory_outbox WHERE task_uid=?",
            (queued["task_uid"],))[0]
        self.assertEqual(task["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
