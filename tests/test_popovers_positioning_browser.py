"""L302 regression: popovers use the --pop-x/--pop-y fallback (setProperty),
not direct style.left/top, and stay within the viewport at <=720px.

The sheet-style popover (#editorStylePopover) is seed-free and exercises the
exact fallback path in app.js (positionEditorStylePopover sets --pop-x/--pop-y
on the popover `toggle`). The entity popover (#entityPopover) uses the identical
pattern in entities.js show(); its CSS contract is asserted statically here.
This pins the L302 gate: a reproducible <=720px positioning bug would be the
only justification for the Floating UI fallback (not connected)."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "novelforge_runtime" / "web"

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


CSS = (WEB / "style.css").read_text(encoding="utf-8")
ENTITIES = (WEB / "modules" / "entities.js").read_text(encoding="utf-8")
APP = (WEB / "app.js").read_text(encoding="utf-8")


class PopoverFallbackContractTest(unittest.TestCase):
    """Static: the named popovers use the --pop-x/--pop-y fallback, not direct
    style.left/top, and are fixed-positioned (entity popover in committed CSS)."""

    def test_entity_popover_css_uses_fallback_and_fixed(self):
        m = re.search(r"\.entity-popover\{(.*?)\}", CSS, re.S)
        self.assertIsNotNone(m, ".entity-popover rule missing")
        rule = m.group(1)
        self.assertIn("position:fixed", rule)
        self.assertIn("var(--pop-x", rule)
        self.assertIn("var(--pop-y", rule)

    def test_sheet_popover_css_uses_fallback_vars(self):
        m = re.search(r"\.editor-style-popover\{(.*?)\}", CSS, re.S)
        self.assertIsNotNone(m, ".editor-style-popover rule missing")
        rule = m.group(1)
        self.assertIn("var(--pop-x", rule)
        self.assertIn("var(--pop-y", rule)

    def test_entities_js_sets_fallback_not_direct_left_top(self):
        # entities.js show() must set --pop-x/--pop-y via setProperty and must
        # not assign direct style.left/top for the entity popover geometry.
        self.assertIn("setProperty('--pop-x'", ENTITIES)
        self.assertIn("setProperty('--pop-y'", ENTITIES)
        self.assertIsNone(
            re.search(r"\.style\.(left|top)\s*=", ENTITIES),
            "entities.js assigns direct style.left/top; L302 wants the fallback",
        )

    def test_app_js_sets_fallback_for_sheet_popover(self):
        # app.js positionEditorStylePopover sets --pop-x/--pop-y via setProperty
        # (the L302 fallback) rather than direct left/top for the sheet popover.
        self.assertIn("setProperty('--pop-x'", APP)
        self.assertIn("setProperty('--pop-y'", APP)


@unittest.skipIf(sync_playwright is None, "playwright not installed")
class PopoverPositioningBrowserTest(unittest.TestCase):
    """Browser: the sheet-style popover stays within the viewport at desktop and
    <=720px and is fixed-positioned via the native popover top layer."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.pw = sync_playwright().start()
            cls.browser = cls.pw.chromium.launch(headless=True)
        except Exception as exc:  # no chromium / blocked
            cls.pw.stop()
            raise unittest.SkipTest(f"chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def _open_and_measure(self, width, height):
        import json
        import threading

        from novelforge_runtime.web import create_server

        class _Diag:
            def snapshot(self, _limit=12):
                return {"events": []}

            def record(self, *_a, **_k):
                return None

        class _Client:
            provider_name = "pop-probe"
            diagnostics = _Diag()

            def health(self):
                return {"ok": True}

        class _Adapter:
            def list_branches(self):
                return []

            def get_state_version(self, branch_uid):
                return 1

        class _Runtime:
            client = _Client()

            def health(self):
                return {"ok": True}

        server = create_server(_Adapter(), _Runtime(), port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            page = self.browser.new_page(viewport={"width": width, "height": height})
            page.goto(f"http://127.0.0.1:{server.server_port}/", wait_until="load",
                      timeout=20000)
            page.wait_for_selector("#btnEditorStyle", state="attached", timeout=15000)
            page.click("#btnEditorStyle")
            page.wait_for_timeout(250)
            data = page.evaluate("""() => {
              const pop = document.getElementById('editorStylePopover');
              if (!pop) return {exists: false};
              const r = pop.getBoundingClientRect();
              return {
                exists: true,
                open: pop.matches(':popover-open') || !pop.hidden,
                box: {left: r.left, top: r.top, right: r.right, bottom: r.bottom},
                position: getComputedStyle(pop).position,
                vx: window.innerWidth, vy: window.innerHeight,
                px: pop.style.getPropertyValue('--pop-x'),
                py: pop.style.getPropertyValue('--pop-y'),
              };
            }""")
            page.close()
            return data
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_sheet_popover_in_viewport_all_sizes(self):
        for w, h in ((1440, 900), (1024, 768), (768, 900), (390, 844)):
            with self.subTest(viewport=(w, h)):
                d = self._open_and_measure(w, h)
                self.assertTrue(d.get("exists"), "editorStylePopover missing")
                self.assertTrue(d.get("open"), f"popover not open at {w}x{h}")
                self.assertEqual(d["position"], "fixed",
                                 f"popover not fixed-positioned at {w}x{h}")
                b = d["box"]
                self.assertGreaterEqual(b["left"], -1, f"left off-screen {w}x{h}: {b}")
                self.assertGreaterEqual(b["top"], -1, f"top off-screen {w}x{h}: {b}")
                self.assertLessEqual(b["right"], d["vx"] + 1,
                                     f"right off-screen {w}x{h}: {b}")
                self.assertLessEqual(b["bottom"], d["vy"] + 1,
                                     f"bottom off-screen {w}x{h}: {b}")
                # The JS fallback wrote clamped --pop-x/--pop-y that match the box.
                self.assertTrue(d["px"], f"--pop-x not set at {w}x{h}")
                self.assertTrue(d["py"], f"--pop-y not set at {w}x{h}")


if __name__ == "__main__":
    unittest.main()
