"""Built-in help («?» button + #helpDialog, modules/help.js).

Contract: the header «?» button opens a native modal <dialog> whose
sections are rendered lazily from the `help.*` dictionary keys into
grouped <details name="helpSections"> accordions (reuseing the
.advanced-details primitive), Escape/backdrop/close return focus to
the opener, and the shortcuts section delegates to the modern-layer
hotkeys dialog (#nfShortcutsBtn). All copy renders via textContent —
no markup from dictionaries is parsed. The browser part uses the same
harness as the Phase 8 E2E tests and skips honestly without Chromium.
"""

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable"},
}


class HelpDialogE2ETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("playwright unavailable")
        fd, cls.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        cls.adapter = Adapter(cls.db_path, REGISTRY)
        cls.adapter.ensure_branch("b1", "story-1", "chat-1")
        from novelforge_runtime.web import create_server
        from novelforge_runtime.runtime import NovelForgeRuntime

        # A minimal runtime double: the help dialog needs no backend calls.
        class _Runtime:
            profile_name = "balanced"
            profiles = {}
            client = None
        cls.server = create_server(cls.adapter, _Runtime(), host="127.0.0.1", port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.server.shutdown()
            cls.server.server_close()
        finally:
            try:
                os.remove(cls.db_path)
            except OSError:
                pass

    def test_help_module_is_served(self):
        with urlopen(self.base + "/modules/help.js", timeout=3) as response:
            self.assertEqual(response.status, 200)
            body = response.read().decode("utf-8")
            self.assertIn("export function createHelpFeature", body)

    def test_help_dialog_opens_renders_and_closes(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 800})
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(self.base + "/")
                page.wait_for_selector("#helpBtn")
                page.click("#helpBtn")
                page.wait_for_selector("#helpDialog[open]")
                sections = page.query_selector_all("#helpBody details.help-section")
                self.assertEqual(len(sections), 10)
                names = {s.get_attribute("name") for s in sections}
                self.assertEqual(names, {"helpSections"})
                titles = [s.query_selector("summary").inner_text() for s in sections]
                self.assertTrue(any("Overview" in t or "Обзор" in t for t in titles), titles)
                self.assertTrue(any("Reference project" in t or "Эталонный проект" in t for t in titles), titles)
                # Language changes while the modal is already open must
                # refresh the cached help copy without closing/reopening it.
                page.select_option("#langSelect", "en")
                page.wait_for_selector("html[lang='en']")
                page.wait_for_selector("#helpBody details.help-section summary:has-text('Overview')")
                self.assertTrue(page.locator("#helpDialog").is_visible())
                page.locator("#helpBody summary").filter(has_text="Manuscript").click()
                self.assertIn("Scene planning is available", page.locator("#helpBody").inner_text())
                page.locator("#helpBody summary").filter(has_text="Reference project").click()
                self.assertIn("not a general project-import format", page.locator("#helpBody").inner_text())
                self.assertEqual(
                    page.locator("#helpBody .help-reference-action").count(), 5)
                self.assertEqual(
                    page.locator("#helpBody button[data-help-action='entityForm']").inner_text(),
                    "Open new Entity form")
                action_buttons = page.locator("#helpBody .help-reference-action")
                self.assertEqual(action_buttons.count(), 5)
                # Guided actions must use real workspace controls, not stale
                # labels or invented destinations.
                page.locator("#helpBody button[data-help-action='manuscript']").click()
                page.wait_for_selector("#helpDialog:not([open])")
                self.assertTrue(page.locator("#navPanelManuscript").is_visible())
                page.click("#helpBtn")
                page.wait_for_selector("#helpDialog[open]")
                # The accordion remains open when the native dialog closes.
                page.locator("#helpBody button[data-help-action='entityForm']").click()
                page.wait_for_selector("#loreEntityFormDialog[open]")
                page.locator("#loreEntityFormCancel").click()
                page.wait_for_selector("#loreEntityFormDialog:not([open])")
                page.click("#helpBtn")
                page.wait_for_selector("#helpDialog[open]")
                page.select_option("#langSelect", "ru")
                page.wait_for_selector("html[lang='ru']")
                page.wait_for_selector("#helpBody details.help-section summary:has-text('Обзор')")
                self.assertTrue(page.locator("#helpDialog").is_visible())
                page.locator("#helpBody summary").filter(has_text="Рукопись").click()
                self.assertIn("Для выбранной сцены доступно планирование", page.locator("#helpBody").inner_text())
                page.locator("#helpBody summary").filter(has_text="Эталонный проект").click()
                self.assertIn("не универсальный формат импорта проекта", page.locator("#helpBody").inner_text())
                page.select_option("#langSelect", "uk")
                page.wait_for_selector("html[lang='uk']")
                page.wait_for_selector("#helpBody details.help-section summary:has-text('Огляд')")
                self.assertTrue(page.locator("#helpBody").inner_text().find("Навігатор") >= 0)
                self.assertTrue(page.locator("#helpDialog").is_visible())
                # Accordion: opening one section closes the others.
                page.click("#helpBody details.help-section:first-of-type summary")
                page.wait_for_timeout(50)
                open_count = page.evaluate(
                    "document.querySelectorAll('#helpBody details.help-section[open]').length")
                self.assertEqual(open_count, 1)
                # Shortcuts delegation button exists in its section.
                delegation = page.query_selector(".help-shortcuts-btn")
                self.assertIsNotNone(delegation)
                # Escape closes and focus returns to the opener.
                page.keyboard.press("Escape")
                page.wait_for_selector("#helpDialog:not([open])")
                focused_id = page.evaluate("document.activeElement && document.activeElement.id")
                self.assertEqual(focused_id, "helpBtn")
                # Backdrop click closes too.
                page.click("#helpBtn")
                page.wait_for_selector("#helpDialog[open]")
                dialog_box = page.query_selector("#helpDialog").bounding_box()
                page.mouse.click(dialog_box["x"] + dialog_box["width"] + 12,
                                 dialog_box["y"] + dialog_box["height"] / 2)
                page.wait_for_selector("#helpDialog:not([open])")
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
