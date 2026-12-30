import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_runtime.module_policy_host import preview_module_policy
from novelforge_runtime.web import create_server

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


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


class ModulePolicyHostPreviewTests(unittest.TestCase):
    def test_preview_resolves_and_is_non_blocking(self):
        result = preview_module_policy(style="novel", preferences={"plot_threads": True, "travel": True})
        self.assertTrue(result["ok"])
        self.assertEqual(result["style"], "novel")
        self.assertFalse(result["blocking"])
        self.assertFalse(result["would_block_if_enforced"])
        self.assertEqual(result["enforcement_policy"], "block_only_missing_required_host_capabilities; unavailable optional modules never block")
        self.assertEqual(result["missing_required"], [])  # context_inspector+continuity are available
        self.assertIn("context_inspector", result["enabled"])
        self.assertIn("continuity", result["enabled"])
        self.assertIn("plot_threads", result["enabled"])  # requested and available
        self.assertNotIn("travel", result["enabled"])  # unavailable (cannot be enabled)
        # travel is neither required nor recommended for novel style; it stays unavailable.
        self.assertIn("travel", result["unavailable_selected"])
        self.assertIn("plot_threads", result["enabled_injectable"])  # plot_threads injector is implemented (opt-in)
        self.assertNotIn("plot_threads", result["enabled_available_not_injectable_yet"])
        budget = result["budget_estimate"]
        self.assertEqual(budget["mode"], "advisory_planned_only")
        self.assertGreater(budget["enabled_available_total_tokens"], 0)
        self.assertEqual(budget["default_cap_tokens"], 400)
        self.assertEqual(budget["hard_max_tokens"], 1200)
        plot = [m for m in result["modules"] if m["id"] == "plot_threads"][0]
        self.assertTrue(plot["available"])
        self.assertTrue(plot["injectable"])
        self.assertEqual(plot["injection_status"], "injectable")

    def test_preview_rejects_unknown_style(self):
        with self.assertRaises(ValueError):
            preview_module_policy(style="nope", preferences={})

    def test_preview_rejects_unknown_preference_key(self):
        with self.assertRaises(ValueError):
            preview_module_policy(style="novel", preferences={"bogus": True})


class ModulePolicyHttpTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.commit()
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()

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

    def test_preview_endpoint(self):
        status, body = self._post("/api/module-policy/preview", {
            "style": "novel",
            "preferences": {"plot_threads": True},
        })
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertEqual(preview.get("style"), "novel")
        self.assertFalse(preview.get("blocking"))
        self.assertFalse(preview.get("would_block_if_enforced"))
        self.assertIn("plot_threads", preview.get("enabled") or [])
        self.assertIn("plot_threads", preview.get("enabled_injectable") or [])
        self.assertNotIn("plot_threads", preview.get("enabled_available_not_injectable_yet") or [])
        self.assertIn("budget_estimate", preview)
        self.assertEqual((preview.get("budget_estimate") or {}).get("mode"), "advisory_planned_only")

    def test_project_metadata_accepts_module_style_and_preferences(self):
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1",
            "expected_version": v,
            "fields": {
                "module_style": "co_writer",
                "module_preferences": {"timeline": True, "mentions": False},
            },
        })
        self.assertEqual(status, 200)
        h = self.a.get_writing_hierarchy("b1")
        meta = h["project"]["metadata"] or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        self.assertEqual(meta.get("module_style"), "co_writer")
        self.assertEqual(meta.get("module_preferences", {}).get("timeline"), True)

    def test_project_metadata_rejects_unknown_module_style(self):
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1",
            "expected_version": v,
            "fields": {"module_style": "bogus"},
        })
        self.assertEqual(status, 400)

    def test_generate_rejects_unready_module_policy_with_422(self):
        self.a.db.conn.execute(
            "UPDATE writing_projects SET metadata=? WHERE project_uid='p1'",
            (json.dumps({"module_style": "novel", "module_preferences": {}}),),
        )
        self.a.db.conn.commit()
        import novelforge_runtime.module_context as mc
        old = mc.host_available_modules
        mc.host_available_modules = lambda: frozenset()
        try:
            status, body = self._post("/api/generate", {
                "branch_uid": "b1", "target_type": "freeform",
                "target_uid": "d1", "prompt": "test",
            })
        finally:
            mc.host_available_modules = old
        self.assertEqual(status, 422)
        err = body.get("error") or {}
        self.assertEqual(err.get("type"), "ModulePolicyNotReady")
        self.assertIn("context_inspector", err.get("missing_required") or [])
        self.assertIn("continuity", err.get("missing_required") or [])


if __name__ == "__main__":
    unittest.main()
