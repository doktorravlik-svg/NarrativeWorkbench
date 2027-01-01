"""Playwright E2E: Narrative Style settings are sent in real /api/generate body.

This is a focused 3B contract check (dev/test-only). It boots the real
loopback UI, selects a real branch/scene from a real in-memory adapter,
sets narrative style controls, clicks Generate, and intercepts the POST
/api/generate request to assert narrative_settings payload.

If Chromium is unavailable the class is skipped explicitly.
Run with ``PYTHONPATH=. python tests/test_narrative_style_generate_e2e.py``.
"""
from __future__ import annotations

import json
import threading
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None  # type: ignore[assignment]

from novelforge_adapter import Adapter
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


class _E2E:
    def __init__(self):
        self.adapter = Adapter(":memory:", REGISTRY)
        self.adapter.ensure_branch("b1", "story-1", "chat-1")
        db = self.adapter.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                   ("book-1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("ch-1", "book-1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("sc-1", "ch-1", 1, 0, "Scene", "planned", None, None, None, "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                   ("b1", "sc-1", "ch-1", "0001", "active", 1))
        db.commit()
        self.server = create_server(self.adapter, _FakeRuntime(self.adapter), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.adapter.close()


class NarrativeStyleGenerateE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("playwright is not installed")
        try:
            cls._pw = sync_playwright().start()
            cls._browser = cls._pw.chromium.launch(headless=True)
        except Exception as e:
            try:
                cls._pw.stop()
            except Exception:
                pass
            raise unittest.SkipTest(f"Chromium unavailable: {e}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls._browser.close()
        finally:
            cls._pw.stop()

    def setUp(self):
        self.e2e = _E2E()
        # Prevent test from touching repo data/narrative_style_presets.json.
        self._tmp = __import__("tempfile").TemporaryDirectory()
        from novelforge_runtime.narrative_style import NarrativeStylePresetStore
        self.e2e.server._narrative_style_preset_store = NarrativeStylePresetStore(
            __import__("pathlib").Path(self._tmp.name) / "narrative_style_presets.json"
        )
        self.context = self._browser.new_context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()
        self.e2e.close()
        self._tmp.cleanup()

    def test_generate_request_includes_narrative_settings(self):
        captured = {}

        def handle_generate(route):
            captured["body"] = route.request.post_data_json
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"ok": True, "text": "ok", "draft": {"draft_uid": "d1"}, "state_version": 1}),
            )

        # Intercept generate to capture payload without needing real LLM runtime.
        self.page.route("**/api/generate", handle_generate)

        self.page.goto(self.e2e.base + "/", wait_until="domcontentloaded")
        # Wait for app to initialize and branches to load.
        self.page.wait_for_selector("#branchSelector option[value='b1']", state="attached", timeout=10000)
        self.page.select_option("#branchSelector", "b1")
        # Wait for hierarchy to load and scene to appear, then select it.
        self.page.wait_for_selector('[data-node-select-id="sc-1"]', timeout=10000)
        self.page.click('[data-node-select-id="sc-1"]')
        self.page.wait_for_timeout(500)

        # Set prompt and narrative controls via DOM (controls may be inside collapsed panels
        # depending on layout state; we care about the real generate payload wiring).
        self.page.evaluate("""() => {
          const setVal = (id, val) => { const el = document.getElementById(id); if(!el) return; el.value = val; el.dispatchEvent(new Event('input', {bubbles:true})); el.dispatchEvent(new Event('change', {bubbles:true})); };
          const setCheck = (id, val) => { const el = document.getElementById(id); if(!el) return; el.checked = !!val; el.dispatchEvent(new Event('change', {bubbles:true})); };
          setVal('prompt', 'Write the next beat.');
          setCheck('narrativeEnabled', true);
          setVal('narrativeStyle', 'style_cinematic');
          setVal('narrativeGenre', 'noir');
          setVal('narrativeTone', 'tense');
          setVal('narrativeCustom', 'Keep it sharp.');
        }""")

        # Click generate (dispatch click; button may be outside viewport in compact layouts).
        self.page.evaluate("() => document.getElementById('generate')?.click()")

        # Wait for intercepted request.
        self.page.wait_for_timeout(1000)
        self.assertIn("body", captured, "Generate request was not intercepted")
        body = captured["body"]
        ns = body.get("narrative_settings")
        self.assertIsInstance(ns, dict)
        self.assertEqual(ns.get("enabled"), True)
        self.assertEqual(ns.get("style_id"), "style_cinematic")
        self.assertEqual(ns.get("genre_id"), "noir")
        self.assertEqual(ns.get("tone_id"), "tense")
        self.assertEqual(ns.get("custom_instruction"), "Keep it sharp.")


if __name__ == "__main__":
    unittest.main()
