"""§6.4 Stage A: read-only provider/model catalog in a real browser.

Proves that the Generate panel shows the effective provider/model line,
renders the catalog rows as text (a payload id carrying markup stays
text), lists fetched models only after the explicit Fetch button, marks
the configured model, and leaves the sampling/profile controls intact.
API routes are Playwright-fulfilled stubs so the real app bootstrap runs
without a database or a live provider.
"""
from __future__ import annotations

import json
import threading
import unittest
from urllib.parse import parse_qs, urlparse

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from novelforge_runtime.web import create_server


BRANCH = "provider-branch"
CHAPTER = "chapter-1"
SCENE = "scene-1"
EVIL_ID = "evil-<img src=x onerror=alert(1)>"
PROVIDERS = {
    "ok": True,
    "providers": [
        {"id": "koboldcpp", "type": "koboldcpp",
         "base_url": "http://127.0.0.1:5001", "model": "local-7b",
         "configured": True, "active": True, "api_key_env_set": False,
         "native_parameters": True},
        {"id": EVIL_ID, "type": "openai_compatible",
         "base_url": "https://api.example", "model": "vendor/model",
         "configured": True, "active": False, "api_key_env_set": True,
         "native_parameters": False,
         "limit": {"context_tokens": 128000, "max_output_tokens": 16384},
         "reasoning": True},
    ],
    "active_provider": "koboldcpp", "active_model": "local-7b",
    "source_name": "providers.json", "file_present": True,
}
MODELS = {
    "ok": True,
    "models": {"provider_id": "koboldcpp", "configured_model": "local-7b",
               "models_path": "/models",
               "models": ["local-7b", "other-<b>model</b>"], "truncated": False},
}
HIERARCHY = {
    "story_uid": "story-1",
    "project": {"project_uid": "project-1", "title": "Provider Novel",
                "metadata": {}},
    "series": [],
    "books": [{"book_uid": "book-1", "title": "Book One"}],
    "arcs": [],
    "chapters": [{"chapter_uid": CHAPTER, "title": "Opening",
                  "chapter_number": 1}],
    "scenes": [{"scene_uid": SCENE, "title": "First Scene",
                "scene_number": 1}],
}
DETAILS = {
    "object": {"title": "First Scene", "chapter_uid": CHAPTER,
               "pov_uid": None, "location_uid": None, "story_time_anchor": ""},
    "state": {"metadata": "{}", "outline_text": "", "state_version": 1},
    "notes": [], "beats": [],
}


class _Diagnostics:
    def snapshot(self, _limit=12):
        return {"events": []}

    def record(self, *_args, **_kwargs):
        return None


class _Client:
    provider_name = "provider-test"
    diagnostics = _Diagnostics()

    def health(self):
        return {"ok": True, "provider": "provider-test"}


class _Adapter:
    def list_branches(self):
        return []

    def get_state_version(self, branch_uid):
        return 1


class _Runtime:
    client = _Client()
    model = "provider-test"
    profile_name = "provider-test"
    profiles = {}

    def health(self):
        return {"ok": True}


def _fulfill(route, payload, status=200):
    route.fulfill(status=status, content_type="application/json; charset=utf-8",
                  body=json.dumps(payload, ensure_ascii=False))


def _install_routes(page):
    def handle(route):
        parsed = urlparse(route.request.url)
        path, query = parsed.path, parse_qs(parsed.query)

        def one(name):
            return (query.get(name) or [""])[0]

        if path == "/api/branches":
            _fulfill(route, {"ok": True, "branches": [{
                "branch_uid": BRANCH, "story_uid": "story-1",
                "state_version": 3}]})
        elif path == "/api/hierarchy":
            _fulfill(route, {"ok": True, "hierarchy": HIERARCHY})
        elif path == "/api/documents":
            _fulfill(route, {"ok": True, "documents": []})
        elif path == "/api/continuity/index":
            _fulfill(route, {"ok": True, "index": {
                "characters": [], "locations": [], "events": [], "facts": []}})
        elif path == "/api/drafts":
            _fulfill(route, {"ok": True, "drafts": []})
        elif path == "/api/writing/details":
            _fulfill(route, {"ok": True, "details": DETAILS})
        elif path == "/api/writing/timeline":
            _fulfill(route, {"ok": True, "timeline": {"scenes": []}})
        elif path == "/api/canon-proposals":
            _fulfill(route, {"ok": True, "proposals": []})
        elif path == "/api/agent-reports" or path.startswith("/api/agent-reports/"):
            _fulfill(route, {"ok": True, "reports": []})
        elif path == "/api/presets":
            _fulfill(route, {"ok": True, "presets": [], "genre_mixer": {},
                             "bound_preset_uid": None})
        elif path == "/api/health":
            _fulfill(route, {"ok": True, "adapter": "ready", "branches": 1,
                             "provider": {"id": "provider-test", "ok": True},
                             "model": "provider-test",
                             "profile": "provider-test",
                             "diagnostics": {"events": []}})
        elif path == "/api/profiles":
            _fulfill(route, {"ok": True, "active": "provider-test",
                             "profiles": {}})
        elif path == "/api/providers":
            _fulfill(route, PROVIDERS)
        elif path == "/api/providers/models":
            if one("provider_id") == "koboldcpp":
                _fulfill(route, MODELS)
            else:
                _fulfill(route, {"ok": False, "error": {
                    "type": "ProviderNotFound",
                    "message": "unknown provider id"}}, status=404)
        elif path == "/api/diagnostics/ui":
            _fulfill(route, {"ok": True, "recorded": False}, status=202)
        else:
            _fulfill(route, {"ok": True, "empty": {}}, status=404)

    page.route("**/api/**", handle)


def _catalog_state(page):
    return page.evaluate("""() => {
      const eff = document.getElementById('providerModelEffective');
      const cat = document.getElementById('providerModelCatalog');
      const fetched = document.getElementById('providerModelFetched');
      const imgs = document.querySelectorAll('#providerModelCatalog img, #providerModelFetched img');
      return {
        effective: eff ? eff.textContent : '',
        catalogText: cat ? cat.textContent : '',
        catalogHTML: cat ? cat.innerHTML : '',
        fetchedText: fetched ? fetched.textContent : '',
        imgCount: imgs.length,
        fetchBtnCount: cat ? cat.querySelectorAll('button[data-provider-id]').length : -1,
        profileSelect: !!document.getElementById('runtimeProfile'),
        presetSelect: !!document.getElementById('generatePreset'),
        samplingSelect: !!document.getElementById('presetSampling'),
      };
    }""")


class ProviderCatalogE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("Install playwright to run provider catalog E2E")
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(headless=True)
        except Exception as exc:
            cls.pw.stop()
            raise unittest.SkipTest(f"Chromium unavailable: {exc}")
        cls.server = create_server(_Adapter(), _Runtime(), port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server"):
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join(timeout=3)
        if hasattr(cls, "browser"):
            cls.browser.close()
        if hasattr(cls, "pw"):
            cls.pw.stop()

    def _open(self):
        page = self.browser.new_page()
        self.page_errors = []
        page.on("pageerror", lambda exc: self.page_errors.append(str(exc)))
        _install_routes(page)
        page.add_init_script(
            "localStorage.setItem('novelforge.ui.v1', %s);"
            % json.dumps({
                "theme": "obsidian", "tab": "generate", "navTab": "manuscript",
                "writingView": "editor", "runtimeProfile": "stable",
                "branchUid": BRANCH, "targetType": "scene",
                "targetUid": SCENE,
            }))
        page.goto(self.base + "/", wait_until="networkidle")
        page.wait_for_selector("#providerModelCatalog", state="attached",
                               timeout=15000)
        page.evaluate("""() => {
          document.querySelector('[data-inspector-tab="generate"]')?.click();
          const panel = document.getElementById('panelGenerate');
          if (panel) panel.hidden = false;
          const section = document.getElementById('providerModelPanel');
          if (section) section.open = true;
        }""")
        page.wait_for_function(
            "() => document.querySelectorAll('#providerModelCatalog button[data-provider-id]').length >= 2",
            timeout=15000)
        return page

    def test_catalog_renders_text_only_and_effective_line(self):
        page = self._open()
        try:
            state = _catalog_state(page)
            self.assertEqual(state["imgCount"], 0)
            self.assertNotIn("<img", state["catalogHTML"])
            self.assertIn(EVIL_ID, state["catalogText"])
            self.assertIn("koboldcpp", state["effective"])
            self.assertIn("local-7b", state["effective"])
            self.assertEqual(state["fetchBtnCount"], 2)
            self.assertTrue(state["profileSelect"])
            self.assertTrue(state["presetSelect"])
            self.assertTrue(state["samplingSelect"])
            self.assertEqual(self.page_errors, [])
        finally:
            page.close()

    def test_fetch_models_lists_ids_and_marks_configured(self):
        page = self._open()
        try:
            page.click("button[data-provider-id='koboldcpp']")
            page.wait_for_function(
                "() => document.getElementById('providerModelFetched')?.textContent.includes('other-')",
                timeout=15000)
            state = _catalog_state(page)
            self.assertIn("local-7b", state["fetchedText"])
            self.assertIn("other-<b>model</b>", state["fetchedText"])
            self.assertEqual(state["imgCount"], 0)
            # The configured marker is localized (ru in this env); the
            # capital configured_model id appears twice (list + manual hint).
            self.assertEqual(state["fetchedText"].count("local-7b"), 2)
            self.assertEqual(self.page_errors, [])
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
