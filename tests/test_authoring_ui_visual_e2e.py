"""Playwright visual regression checks for the NovelForge authoring workspace.

Runs the real loopback HTTP server and production UI in Chromium. It records
screenshots, browser errors, HTTP failures and layout geometry at desktop,
tablet and mobile widths.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from novelforge_runtime.web import create_server
from novelforge_adapter import Adapter


_INBOX_REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
                   "fields": {"item.owner": "mutable"}}


class _Diagnostics:
    def snapshot(self, _limit=12):
        return {"events": []}

    def record(self, *_args, **_kwargs):
        return None


class _Client:
    provider_name = "visual-test"
    diagnostics = _Diagnostics()

    def health(self):
        return {"ok": True, "provider": "visual-test"}


class _Adapter:
    def list_branches(self):
        return []

    def get_state_version(self, branch_uid):
        return 1


class _Runtime:
    client = _Client()
    model = "visual-test"
    profile_name = "visual-test"
    profiles = {}

    def health(self):
        return {"ok": True}


class NovelForgeVisualE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("Install playwright to run UI visual E2E")
        cls.out = Path(os.environ.get("NOVELFORGE_VISUAL_OUT", "test-results/novelforge-ui"))
        cls.out.mkdir(parents=True, exist_ok=True)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(headless=True)
        except Exception as exc:
            cls.pw.stop()
            raise unittest.SkipTest(f"Chromium unavailable: {exc}")
        cls.adapter = _Adapter()
        cls.server = create_server(cls.adapter, _Runtime(), port=0)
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

    def test_preset_runtime_dry_run_and_journal_controls_are_present(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.locator("#presetsBtn").click()
            page.wait_for_selector("#presetsDialog[open]")
            page.locator('#presetsDialog [data-tab="bindings"]').click()
            for selector in (
                "#presetDryRunPrompt", "#presetDryRunTags", "#presetDryRunBtn",
                "#presetUndoBtn", "#presetChangeJournal", "#presetDryRunOutput",
            ):
                self.assertTrue(page.locator(selector).is_visible(), selector)
            self.assertIn("dry-run", page.locator("#presetDryRunBtn").inner_text().lower())
        finally:
            page.close()

    def test_cross_domain_impact_panel_renders_populated_read_only_preview(self):
        with tempfile.TemporaryDirectory() as td:
            adapter = Adapter(str(Path(td) / "impact.db"), _INBOX_REGISTRY)
            adapter.ensure_branch("impact-branch", "impact-story", "visual-chat")
            adapter.preview_cross_domain_impact = lambda branch_uid, record_uid, expected_version, limit=100: {
                "branch_uid": branch_uid, "record_uid": record_uid, "state_version": expected_version,
                "target": {"record_uid": record_uid, "rec_type": "fact", "field_path": "facts.identity"},
                "nodes": {
                    "entities": [{"entity_uid": "entity-ada", "entity_type": "character",
                                  "normalized_name": "Ada", "branch_uid": branch_uid}],
                    "events": [{"event_uid": "event-1", "seq": 4, "action": "Ada opens the vault",
                                "branch_uid": branch_uid}],
                    "init_cards": [{"card_uid": "init-ada", "card_type": "character",
                                    "entity_id": "Ada", "lifecycle_state": "active"}],
                },
                "direct_cross_domain_records": [{"record_uid": "rec-direct", "rec_type": "fact",
                    "field_path": "facts.location", "via": ["shared_entity"]}],
                "indirect_cross_domain_records": [{"record_uid": "rec-indirect", "rec_type": "state",
                    "field_path": "state.secret", "via": ["event_actor_entity"]}],
                "record_dependencies": {"prerequisites": [{"record_uid": "rec-parent", "rec_type": "fact",
                    "field_path": "facts.origin", "via": []}], "affected_dependents": [],
                    "truncated": {"prerequisites": False, "affected_dependents": False}},
                "actor_resolution": [{"actor": "Ada", "status": "resolved", "entity_uid": "entity-ada"}],
                "stale_or_unknown_references": [{"kind": "ledger_event_ref", "uid": "event-old",
                    "status": "inactive", "actual_branch_uid": branch_uid}],
                "truncated": {"direct_cross_domain_records": False, "indirect_cross_domain_records": False,
                    "actor_resolution": False, "nodes": False},
                "read_only": True, "graph_contract": "explicit-refs-only; no ledger.links inference",
            }
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            page = self.browser.new_page(viewport={"width": 1280, "height": 900})
            try:
                page.add_init_script("""
                    localStorage.setItem("novelforge.ui.v1", JSON.stringify({
                        branchUid: "impact-branch", tab: "checks", theme: "obsidian"
                    }));
                """)
                page.goto(f"http://127.0.0.1:{server.server_port}/", wait_until="networkidle")
                page.wait_for_function(
                    "() => document.querySelector('#branchSelector')?.value === 'impact-branch'"
                )
                page.locator("#tabChecks").click()
                page.locator("#panelChecks details").filter(has_text="Cross-domain impact graph").locator("summary").click()
                page.locator("#crossDomainImpactRecordUid").fill("rec-target")
                page.locator("#runCrossDomainImpactPreview").click()
                page.wait_for_function(
                    "() => document.querySelector('#crossDomainImpactStatus')?.textContent.includes('complete')"
                )
                output = page.locator("#crossDomainImpactOutput").inner_text()
                for phrase in ("Ada", "event-1", "init-ada", "rec-direct", "rec-indirect",
                               "rec-parent", "resolved", "event-old", "inactive"):
                    self.assertIn(phrase, output)
                self.assertIn("read-only", page.locator("#crossDomainImpactStatus").inner_text().lower())
            finally:
                page.close()
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
                adapter.close()

    def test_about_copy_and_restrained_theme_tokens(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            response = page.goto(self.base + "/", wait_until="networkidle")
            self.assertEqual(response.status, 200)
            theme_asset = page.request.get(self.base + "/theme-refinement.css")
            self.assertEqual(theme_asset.status, 200)
            page.locator("#helpBtn").click()
            page.wait_for_selector("#helpDialog[open]")
            about = page.locator("#helpBody .help-about")
            self.assertTrue(about.is_visible())
            about.locator("summary").click()
            copy = about.inner_text()
            for phrase in ("local-first authoring workspace", "Accepted Manuscript",
                           "stored in SQLite", "KoboldCpp", "Markdown", "EPUB", "DOCX",
                           "remote provider"):
                self.assertIn(phrase.lower(), copy.lower())

            export_format = page.locator("#exportFormat")
            self.assertEqual(export_format.locator('option[value="docx"]').count(), 1)
            self.assertEqual(export_format.locator('option[value="pdf"]').count(), 1)

            expected = {
                "obsidian": "#7894b8",
                "paper": "#46688f",
                "sepia": "#805d3e",
                "oled": "#8299ba",
            }
            for theme, accent in expected.items():
                page.locator("#helpDialog").evaluate("(el) => el.close()")
                page.locator("#themeSelect").select_option(theme)
                actual = page.evaluate(
                    "() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"
                )
                self.assertEqual(actual.lower(), accent, theme)
                page.locator("#helpBtn").click()
                page.wait_for_selector("#helpDialog[open]")
        finally:
            page.close()

    def test_block_c_lore_backup_and_voice_controls_are_present(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            for selector in (
                "#loreEntityFormDialog", "#loreNameStyle", "#loreGenerateName",
                "#projectMenuBackup", "#downloadBackup", "#backupStatus",
                "#checkAuthorVoiceDrift",
            ):
                self.assertGreater(page.locator(selector).count(), 0, selector)
            options = page.locator("#loreNameStyle option").evaluate_all(
                "(els) => els.map(el => el.value)"
            )
            self.assertEqual(options, ["neutral", "slavic", "nordic", "elvish", "scifi"])
            self.assertIn("Check author voice drift", page.locator("#checkAuthorVoiceDrift").inner_text())
        finally:
            page.close()

    def test_companion_counts_added_and_net_words_separately(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.wait_for_selector("#nfCompanionAdded", state="attached")
            values = page.evaluate("""() => {
              const ed = document.querySelector('#editor + .an-container .an-editable')
                || document.querySelector('#editor .an-editable')
                || document.querySelector('#editor');
              if (!ed) throw new Error('Companion editor surface is missing');
              const emit = () => ed.dispatchEvent(new InputEvent('input', {
                bubbles: true, inputType: 'insertText', data: 'x'
              }));
              const initial = (ed.innerText || '').trim();
              // Establish a stable baseline regardless of whether the editor
              // MutationObserver has already initialized the Companion.
              emit();
              const prefix = initial ? initial + ' ' : '';
              ed.innerText = prefix + 'NF_added_a';
              emit();                         // +1 Added, +1 Net
              ed.innerText = prefix + 'NF_added_a NF_added_b';
              emit();                         // +1 Added, +1 Net
              ed.innerText = prefix + 'NF_added_a';
              emit();                         // delete: Added unchanged, Net -1
              ed.innerText = prefix + 'NF_replaced_c';
              emit();                         // replace: Added +1, Net unchanged
              return {
                added: document.querySelector('#nfCompanionAdded')?.textContent,
                net: document.querySelector('#nfCompanionNet')?.textContent
              };
            }""")
            self.assertEqual(values, {"added": "3", "net": "+1"})
        finally:
            page.close()

    def test_scene_blueprint_pattern_toggle_and_same_value_warning(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.wait_for_selector("#sceneStructurePattern", state="attached")
            state = page.evaluate("""() => {
              const pattern = document.querySelector('#sceneStructurePattern');
              const scene = document.querySelector('#sceneStructureSceneFields');
              const sequel = document.querySelector('#sceneStructureSequelFields');
              const from = document.querySelector('#valueShiftFrom');
              const to = document.querySelector('#valueShiftTo');
              const warning = document.querySelector('#sceneStructureValueWarning');
              pattern.value = 'sequel';
              pattern.dispatchEvent(new Event('change', { bubbles: true }));
              const sequelMode = { sceneHidden: scene.hidden, sequelHidden: sequel.hidden };
              from.value = 'Trust';
              to.value = ' trust ';
              to.dispatchEvent(new Event('input', { bubbles: true }));
              const sameValueWarns = !warning.hidden;
              to.value = 'Betrayal';
              to.dispatchEvent(new Event('input', { bubbles: true }));
              return {
                ...sequelMode,
                sameValueWarns,
                warningClearsWhenDifferent: warning.hidden
              };
            }""")
            self.assertEqual(state, {
                "sceneHidden": True,
                "sequelHidden": False,
                "sameValueWarns": True,
                "warningClearsWhenDifferent": True
            })
        finally:
            page.close()

    def test_project_menu_opens_find_replace_in_checks(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            button = page.locator("#projectMenuFindReplace")
            self.assertTrue(button.is_enabled(), "Project menu Find & Replace must be available")
            page.locator("#projectMenuButton").click()
            button.click()
            page.wait_for_selector('[data-inspector-panel="checks"]:not([hidden])')
            self.assertTrue(page.locator("#findReplacePanel").is_visible())
            self.assertTrue(page.locator("#findReplaceFind").evaluate(
                "(el) => document.activeElement === el"))
            self.assertFalse(page.locator("#projectMenu").evaluate("(el) => el.open"))
        finally:
            page.close()

    def test_feature_registry_help_disable_enable_rebinds_without_duplicate_handlers(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            page.wait_for_selector("#settingsFeatureModules .feature-module-card")
            card = page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text=re.compile(r"^help$", re.IGNORECASE))
            )
            self.assertEqual(card.count(), 1, "Help must have one registry entry")
            toggle = card.locator("button")
            self.assertTrue(toggle.is_enabled(), "Help has a real destroy() lifecycle and must be unloadable")
            self.assertEqual(toggle.inner_text().strip().lower(), "disable")
            toggle.click()
            page.wait_for_function("""() => {
              const card = [...document.querySelectorAll('#settingsFeatureModules .feature-module-card')]
                .find(node => node.querySelector('strong')?.textContent.trim() === 'help');
              return card?.querySelector('.feature-module-state')?.textContent.trim().toLowerCase() === 'disabled';
            }""")
            page.locator("#settingsClose").click()
            page.locator("#helpBtn").click()
            self.assertFalse(page.locator("#helpDialog").evaluate("(el) => el.open"),
                             "Disabled Help must not retain its click handler")
            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            card = page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text=re.compile(r"^help$", re.IGNORECASE))
            )
            card.locator("button").click()
            page.wait_for_function("""() => {
              const card = [...document.querySelectorAll('#settingsFeatureModules .feature-module-card')]
                .find(node => node.querySelector('strong')?.textContent.trim() === 'help');
              return card?.querySelector('.feature-module-state')?.textContent.trim().toLowerCase() === 'active';
            }""")
            page.locator("#settingsClose").click()
            page.locator("#helpBtn").click()
            page.wait_for_function("() => document.querySelector('#helpDialog')?.open === true")
            self.assertTrue(page.locator("#helpDialog").is_visible())
            page.locator("#helpClose").click()
        finally:
            page.close()

    def test_populated_quick_idea_inbox_archive_restore_round_trip(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        diagnostics = {"console": [], "page_errors": [], "api": []}
        page.on("console", lambda msg: diagnostics["console"].append(
            {"type": msg.type, "text": msg.text}) if msg.type in ("error", "warning") else None)
        page.on("pageerror", lambda exc: diagnostics["page_errors"].append(str(exc)))
        page.on("response", lambda response: diagnostics["api"].append({"url": response.url, "status": response.status}) if "/api/" in response.url else None)
        try:
            adapter.ensure_branch("inbox-other", "other-story", "other-chat")
            adapter.ensure_branch("inbox-branch", "inbox-story", "inbox-chat")
            captured = adapter.capture_quick_idea(
                "inbox-branch", "A letter under the floorboards",
                "The letter changes the apparent motive of the witness.",
                category="plot", expected_version=adapter.get_state_version("inbox-branch"))
            draft_uid = captured["draft"]["draft_uid"]
            original = adapter.db.query(
                "SELECT content,content_hash FROM writing_freeform_drafts WHERE draft_uid=?",
                (draft_uid,))[0]
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""localStorage.setItem('novelforge.ui.v1',
                JSON.stringify({branchUid: 'inbox-branch', navTab: 'manuscript'}));""")
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_selector("#branchSelector option[value='inbox-branch']", state="attached")
            # The initial option is rendered before asynchronous session restore
            # has necessarily completed. Assert the selected branch itself,
            # not merely the existence of its option, before trusting its lists.
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'inbox-branch'
            """)
            inbox_response = page.request.get(
                base + "/api/quick-ideas?branch_uid=inbox-branch")
            self.assertEqual(inbox_response.status, 200)
            inbox_payload = inbox_response.json()
            self.assertEqual(inbox_payload.get("ideas", [{}])[0].get("title"),
                             "A letter under the floorboards",
                             f"Quick Idea API did not return the populated Candidate: {inbox_payload}")
            try:
                page.wait_for_function("""() => {
                  const list = document.querySelector('#quickIdeaList');
                  return !!list && list.textContent.includes('A letter under the floorboards');
                }""", timeout=6000)
            except Exception as exc:
                self.fail(
                    "Quick Idea API returned the fixture but the UI did not render it. "
                    f"branches={page.locator('#branches').inner_text()!r}; "
                    f"documents={page.locator('#documents').inner_html()!r}; "
                    f"quickIdeas={page.locator('#quickIdeaList').inner_html()!r}; "
                    f"diagnostics={diagnostics!r}; wait={exc}"
                )
            # Re-activating the panel is unnecessary once branch restoration and
            # the API payload have both been observed; the DOM wait above now
            # verifies the actual render rather than masking a lifecycle race.
            page.locator("#quickIdeaInboxPanel > summary").click()
            card = page.locator("#quickIdeaList .item").filter(has_text="A letter under the floorboards")
            card.wait_for(state="visible")
            self.assertTrue(card.get_by_role("button", name="Archive").is_visible())
            card.get_by_role("button", name="Archive").click()
            page.wait_for_function("""() => {
              const card = [...document.querySelectorAll('#quickIdeaList .item')]
                .find(node => node.textContent.includes('A letter under the floorboards'));
              return !!card && card.textContent.includes('Archived') &&
                !!card.querySelector('[data-quick-idea-lifecycle="restore"]');
            }""")
            archived = adapter.db.query(
                "SELECT status FROM writing_freeform_drafts WHERE draft_uid=?", (draft_uid,))[0]["status"]
            self.assertEqual(archived, "archived")
            card = page.locator("#quickIdeaList .item").filter(has_text="A letter under the floorboards")
            card.get_by_role("button", name="Restore").click()
            page.wait_for_function("""() => {
              const card = [...document.querySelectorAll('#quickIdeaList .item')]
                .find(node => node.textContent.includes('A letter under the floorboards'));
              return !!card && card.textContent.includes('Candidate') &&
                !!card.querySelector('[data-quick-idea-lifecycle="archive"]');
            }""")
            restored = adapter.db.query(
                "SELECT status,content,content_hash FROM writing_freeform_drafts WHERE draft_uid=?",
                (draft_uid,))[0]
            self.assertEqual(restored["status"], "candidate")
            self.assertEqual(restored["content"], original["content"])
            self.assertEqual(restored["content_hash"], original["content_hash"])
            actions = [row["action"] for row in adapter.db.query(
                "SELECT action FROM writing_freeform_audit WHERE draft_uid=? ORDER BY created_at,audit_uid",
                (draft_uid,))]
            self.assertEqual(actions[-2:], ["archived", "restored"])
            self.assertEqual(adapter.db.query("PRAGMA foreign_key_check"), [])
        finally:
            page.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_book_progress_uses_accepted_text_and_is_branch_scoped(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            adapter.ensure_branch("book-progress", "book-story", "book-chat")
            c = adapter.db.conn
            c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                      ("book-project", "book-story", "Progress Project", "", "{}", 1, 1))
            c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                      ("book-1", "book-project", None, "Progress Book", 0, "planned", "{}", 1, 1))
            c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("chapter-1", "book-1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
            c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("scene-1", "chapter-1", 1, 0, "Scene", "planned", None, None, None, "{}", 1, 1))
            c.execute("INSERT INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                      ("book-progress", "scene-1", "chapter-1", "a0", "active", 1))
            c.commit()
            accepted = adapter.create_draft(
                "book-progress", "scene", "scene-1", "one two three four five",
                adapter.get_state_version("book-progress"))
            adapter.accept_draft("book-progress", "scene", "scene-1", accepted["draft_uid"],
                                 adapter.get_state_version("book-progress"))
            # A longer Candidate must not inflate the accepted manuscript count.
            adapter.create_draft(
                "book-progress", "scene", "scene-1",
                "candidate words must not count toward accepted book progress",
                adapter.get_state_version("book-progress"))
            adapter.ensure_branch("book-progress-child", "book-story", "book-child-chat",
                                  parent="book-progress")
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""localStorage.setItem('novelforge.ui.v1',
                JSON.stringify({branchUid: 'book-progress', navTab: 'manuscript'}));
                localStorage.setItem('nf.book-progress.goal.v1:book-progress:book-1', '10');""")
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'book-progress'
            """)
            page.wait_for_selector('#hierarchy [data-book-goal="book-1"]')
            page.wait_for_selector('#hierarchy .book-progress progress[max="10"][value="5"]')
            progress_text = page.locator("#hierarchy .book-progress-label").inner_text()
            self.assertIn("5 / 10", progress_text)
            self.assertEqual(adapter.get_branch_manuscript_stats("book-progress")["totals"]["words"], 5)
            # Same book UID in a fork has no inherited browser-local goal.
            page.locator("#branchSelector").select_option("book-progress-child")
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'book-progress-child'
            """)
            page.wait_for_function("""() =>
              document.querySelectorAll('#hierarchy .book-progress').length === 0
            """)
        finally:
            page.close()
            if server is not None:
                server.shutdown()
                server.server_close()
            if thread is not None:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_navigator_refreshes_after_chapter_archive_restore(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            adapter.ensure_branch("nav-life", "nav-life-story", "nav-life-chat")
            c = adapter.db.conn
            c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                      ("nav-project", "nav-life-story", "Navigator Lifecycle", "", "{}", 1, 1))
            c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                      ("nav-book", "nav-project", None, "Lifecycle Book", 0, "planned", "{}", 1, 1))
            c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("nav-chapter", "nav-book", None, 1, 0, "Lifecycle Chapter", "planned", None, None, None, "{}", 1, 1))
            c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("nav-scene", "nav-chapter", 1, 0, "Lifecycle Scene", "planned", None, None, None, "{}", 1, 1))
            c.execute("INSERT INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                      ("nav-life", "nav-scene", "nav-chapter", "a0", "active", 1))
            c.commit()
            accepted = adapter.create_draft(
                "nav-life", "scene", "nav-scene", "Accepted scene words stay preserved.",
                adapter.get_state_version("nav-life"))
            adapter.accept_draft("nav-life", "scene", "nav-scene", accepted["draft_uid"],
                                 adapter.get_state_version("nav-life"))
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""localStorage.setItem('novelforge.ui.v1',
                JSON.stringify({branchUid:'nav-life',navTab:'manuscript'}));
                localStorage.setItem('nf.book-progress.goal.v1:nav-life:nav-book','100');""")
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_function("() => document.querySelector('#branchSelector')?.value === 'nav-life'")
            page.wait_for_selector('#hierarchy [data-lifecycle-action="archive"][data-lifecycle-id="nav-chapter"]')
            page.wait_for_selector('#hierarchy [data-node-select="scene"][data-node-select-id="nav-scene"]')
            page.wait_for_selector('#hierarchy .book-progress progress[max="100"]')

            page.locator('#hierarchy [data-lifecycle-action="archive"][data-lifecycle-type="chapter"][data-lifecycle-id="nav-chapter"]').click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogInput").fill("Verify chapter archive refresh")
            page.locator("#promptDialogOk").click()

            page.wait_for_selector('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-id="nav-chapter"]')
            self.assertEqual(page.locator('#hierarchy [data-node-select-id="nav-chapter"]').count(), 0)
            self.assertEqual(page.locator('#hierarchy [data-node-select-id="nav-scene"]').count(), 0)
            self.assertTrue(page.locator('#hierarchy [data-book-goal="nav-book"]').is_visible())
            page.wait_for_selector('#hierarchy .book-progress progress[max="100"]')

            hierarchy_after_archive = page.request.get(base + "/api/hierarchy?branch_uid=nav-life").json()["hierarchy"]
            self.assertFalse(any(x.get("chapter_uid") == "nav-chapter" for x in hierarchy_after_archive.get("chapters", [])))
            self.assertTrue(any(x.get("chapter_uid") == "nav-chapter" for x in hierarchy_after_archive.get("archived", [])))

            page.locator('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-id="nav-chapter"]').click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogInput").fill("Verify chapter restore refresh")
            page.locator("#promptDialogOk").click()

            page.wait_for_selector('#hierarchy [data-node-select="chapter"][data-node-select-id="nav-chapter"]')
            page.wait_for_selector('#hierarchy [data-node-select="scene"][data-node-select-id="nav-scene"]')
            self.assertEqual(page.locator('.navigator-archived-item').count(), 0)
            self.assertTrue(page.locator('#hierarchy [data-book-goal="nav-book"]').is_visible())
            page.wait_for_selector('#hierarchy .book-progress progress[max="100"]')
            self.assertEqual(adapter.get_branch_manuscript_stats("nav-life")["totals"]["words"], 5)
            self.assertEqual(adapter.db.query("PRAGMA foreign_key_check"), [])

            # Book lifecycle: Archive on the Book node previews chapters and
            # hides the whole subtree; Restore returns it from the archived list.
            page.locator('#hierarchy [data-lifecycle-action="archive"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]').click()
            page.wait_for_selector("#promptDialog[open]")
            book_summary = page.locator("#promptDialogMessage").inner_text()
            chapters_label = page.evaluate("() => window.NF_I18N.t('navigator.lifecycle.chapters', {count: 1})")
            scenes_label = page.evaluate("() => window.NF_I18N.t('navigator.lifecycle.scenes', {count: 1})")
            self.assertIn(chapters_label, book_summary)
            self.assertIn(scenes_label, book_summary)
            page.locator("#promptDialogOk").click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogInput").fill("Verify book archive refresh")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]')
            self.assertEqual(page.locator('#hierarchy [data-node-select-id="nav-book"]').count(), 0)
            self.assertEqual(page.locator('#hierarchy [data-node-select-id="nav-chapter"]').count(), 0)
            self.assertEqual(page.locator('#hierarchy [data-node-select-id="nav-scene"]').count(), 0)
            hierarchy_after_book_archive = page.request.get(base + "/api/hierarchy?branch_uid=nav-life").json()["hierarchy"]
            self.assertEqual(hierarchy_after_book_archive.get("books", []), [])
            self.assertEqual(hierarchy_after_book_archive.get("chapters", []), [])
            self.assertEqual(hierarchy_after_book_archive.get("scenes", []), [])
            self.assertEqual([item["object_type"] for item in hierarchy_after_book_archive.get("archived", [])], ["book"])

            page.locator('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]').click()
            page.wait_for_selector("#promptDialog[open]")
            self.assertIn(chapters_label, page.locator("#promptDialogMessage").inner_text())
            page.locator("#promptDialogOk").click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogInput").fill("Verify book restore refresh")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector('#hierarchy [data-node-select="book"][data-node-select-id="nav-book"]')
            page.wait_for_selector('#hierarchy [data-node-select="chapter"][data-node-select-id="nav-chapter"]')
            page.wait_for_selector('#hierarchy [data-node-select="scene"][data-node-select-id="nav-scene"]')
            self.assertEqual(page.locator('.navigator-archived-item').count(), 0)

            # VersionConflict on the mutation re-fetches the preview and asks
            # for a fresh confirmation instead of silently retrying.
            conflict_left = {"remaining": 1}
            lifecycle_route = re.compile(r"/api/writing/lifecycle$")
            def _conflict_once(route):
                if conflict_left["remaining"] > 0:
                    conflict_left["remaining"] -= 1
                    route.fulfill(status=409, content_type="application/json",
                                  body=json.dumps({"ok": False, "error": {
                                      "type": "VersionConflict", "message": "stale preview"}}))
                else:
                    route.continue_()
            page.route(lifecycle_route, _conflict_once)
            try:
                page.locator('#hierarchy [data-lifecycle-action="archive"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]').click()
                page.wait_for_selector("#promptDialog[open]")
                page.locator("#promptDialogOk").click()
                page.wait_for_selector("#promptDialog[open]")
                page.locator("#promptDialogInput").fill("First attempt hits stale version")
                page.locator("#promptDialogOk").click()
                page.wait_for_function("""() => {
                  const dlg = document.querySelector("#promptDialog");
                  const field = document.querySelector("#promptDialogFieldLabel");
                  return !!(dlg && dlg.open && field && field.hidden);
                }""")
                self.assertIn(chapters_label, page.locator("#promptDialogMessage").inner_text())
                page.locator("#promptDialogOk").click()
                page.wait_for_selector("#promptDialog[open]")
                page.locator("#promptDialogInput").fill("Retry after refreshed preview")
                page.locator("#promptDialogOk").click()
                page.wait_for_selector('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]')
            finally:
                page.unroute(lifecycle_route, _conflict_once)
            page.locator('.navigator-archived-item [data-lifecycle-action="restore"][data-lifecycle-type="book"][data-lifecycle-id="nav-book"]').click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector("#promptDialog[open]")
            page.locator("#promptDialogInput").fill("Restore after conflict retry")
            page.locator("#promptDialogOk").click()
            page.wait_for_selector('#hierarchy [data-node-select="book"][data-node-select-id="nav-book"]')
            page.wait_for_selector('#hierarchy [data-node-select="scene"][data-node-select-id="nav-scene"]')
            self.assertEqual(page.locator('.navigator-archived-item').count(), 0)
            self.assertEqual(adapter.db.query("PRAGMA foreign_key_check"), [])
        finally:
            page.close()
            if server is not None:
                server.shutdown()
                server.server_close()
            if thread is not None:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass


    def test_find_replace_preview_counts_and_partial_apply_are_behavioral(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            result = page.evaluate("""async () => {
              const ids = ["findReplaceFind", "findReplaceReplace", "findReplaceWholeWord",
                "findReplaceRegex", "findReplaceFreeform", "findReplacePreviewBtn",
                "findReplaceApply", "findReplaceLocal", "findReplacePreview", "findReplaceStatus"];
              document.body.insertAdjacentHTML("beforeend",
                ids.map(id => id.endsWith("Btn") || id === "findReplaceApply" || id === "findReplaceLocal"
                  ? '<button id="' + id + '"></button>'
                  : id === "findReplacePreview" || id === "findReplaceStatus"
                    ? '<div id="' + id + '"></div>'
                    : '<input id="' + id + '"' +
                      (["findReplaceWholeWord", "findReplaceRegex", "findReplaceFreeform"].includes(id) ? ' type="checkbox"' : '') +
                      '>').join(""));
              document.querySelector("#findReplaceFreeform").checked = true;
              document.querySelector("#findReplaceFind").value = "Ada";
              document.querySelector("#findReplaceReplace").value = "Mira";
              const calls = [];
              let freeformApplyFailed = false;
              const api = async (url, body) => {
                calls.push({url, body});
                if (url.startsWith("/api/search?")) return {results: [
                  {source_kind:"scene_draft", parent_uid:"scene-a", source_uid:"accepted-scene", title:"Scene A", snippet:"Ada"},
                  {source_kind:"chapter_draft", parent_uid:"chapter-b", source_uid:"accepted-chapter", title:"Chapter B", snippet:"Ada"},
                  {source_kind:"freeform_draft", parent_uid:"freeform-c", source_uid:"accepted-freeform", title:"Freeform C", snippet:"Ada"}
                ], truncated:false};
                if (url.startsWith("/api/drafts?")) {
                  const target = new URL("http://local" + url).searchParams.get("target_uid");
                  if (target === "chapter-b") throw new Error("simulated draft read failure");
                  return {drafts:[{draft_uid:"accepted-" + target, status:"accepted",
                    content: target === "scene-a" ? "Ada meets Ada" : "Ada writes Ada"}]};
                }
                if (url === "/api/drafts/manual") {
                  if (body.target_uid === "freeform-c" && !freeformApplyFailed) {
                    freeformApplyFailed = true;
                    throw new Error("simulated Candidate write failure");
                  }
                  return {draft_uid:"candidate-" + body.target_uid, status:"candidate"};
                }
                throw new Error("Unexpected API call: " + url);
              };
              window.NF_I18N = {t:(key, params) => {
                const templates = {
                  "findReplace.applyPartial":"Created {created} Candidate(s); {failed} scene(s) failed.",
                  "findReplace.occurrences":"{count} match(es) in accepted text",
                  "findReplace.previewStatus":"{scenes} scene(s) in preview · {hits} with matches in accepted text."
                };
                let value = templates[key] || key;
                for (const [name, val] of Object.entries(params || {}))
                  value = value.replaceAll("{" + name + "}", String(val));
                return value;
              }};
              const state = {branch:"behavior-branch", navigationEpoch:1};
              const feature = (await import("/modules/findreplace.js")).createFindReplaceFeature({
                $: id => document.getElementById(id), api, state,
                editor:{getEditorContent:() => "", replaceBufferKeepingBaseline:() => {}},
                captureNavigationContext:() => ({branch:"behavior-branch", epoch:1}),
                isNavigationContextCurrent:() => true,
                askConfirm:async () => true
              });
              await feature.runPreview();
              const preview = document.querySelector("#findReplacePreview").innerText;
              await feature.runApply();
              return {
                preview,
                status:document.querySelector("#findReplaceStatus").textContent,
                manualWrites:calls.filter(x => x.url === "/api/drafts/manual").map(x => x.body),
                draftReads:calls.filter(x => x.url.startsWith("/api/drafts?")).length
              };
            }""")
            self.assertIn("2 match(es) in accepted text", result["preview"])
            self.assertIn("could not load accepted text", result["preview"])
            self.assertIn("Created 1 Candidate(s); 1 scene(s) failed.", result["status"])
            self.assertEqual(len(result["manualWrites"]), 2)
            self.assertEqual(result["manualWrites"][0]["target_uid"], "scene-a")
            self.assertEqual(result["manualWrites"][0]["content"], "Mira meets Mira")
            self.assertEqual(result["manualWrites"][0]["parent_draft_uid"], "accepted-scene-a")
            self.assertEqual(result["manualWrites"][1]["target_uid"], "freeform-c")
            self.assertEqual(result["draftReads"], 5)
        finally:
            page.close()

    def test_author_notes_audit_renders_multilingual_markers_and_source_link(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        diagnostics = {"console": [], "page_errors": [], "api": []}
        page.on("console", lambda msg: diagnostics["console"].append(
            {"type": msg.type, "text": msg.text}) if msg.type in ("error", "warning") else None)
        page.on("pageerror", lambda exc: diagnostics["page_errors"].append(str(exc)))
        page.on("response", lambda response: diagnostics["api"].append({"url": response.url, "status": response.status}) if "/api/" in response.url else None)
        try:
            adapter.ensure_branch("audit-other", "other-story", "other-chat")
            adapter.ensure_branch("audit-branch", "audit-story", "audit-chat")
            db = adapter.db.conn
            db.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                       ("audit-project", "audit-story", "Audit Project", "", "{}", 1, 1))
            db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                       ("audit-book", "audit-project", None, "Book", 0, "planned", "{}", 1, 1))
            db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("audit-chapter", "audit-book", None, 1, 0, "Chapter", "planned",
                        None, None, None, "{}", 1, 1))
            db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("audit-scene", "audit-chapter", 1, 0, "Audit Scene", "planned",
                        "character-a", None, None, "{}", 1, 1))
            db.execute("INSERT INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                       ("audit-branch", "audit-scene", "audit-chapter", "a0", "active", 1))
            db.commit()
            adapter.save_author_note(
                "audit-branch", "scene", "audit-scene",
                {"text": "TODO: check the clue. TBD: confirm the date. NEEDS_RESEARCH: verify the source. [CHECK]"},
                adapter.get_state_version("audit-branch"))
            freeform = adapter.create_freeform_document(
                "audit-branch", "Loose Notes", document_uid="audit-freeform")
            adapter.create_freeform_draft(
                "audit-branch", freeform["document_uid"],
                "TODO: connect this fragment to the chapter.",
                adapter.get_state_version("audit-branch"), source_type="manual")
            version_before_audit = adapter.get_state_version("audit-branch")
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""localStorage.setItem('novelforge.ui.v1',
                JSON.stringify({branchUid: 'audit-branch', navTab: 'manuscript'}));""")
            # Seed the session before the first application load so the normal
            # startup restoration path is exercised without a second reload.
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_selector("#branchSelector option[value='audit-branch']", state="attached")
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'audit-branch'
            """)
            documents_response = page.request.get(
                base + "/api/documents?branch_uid=audit-branch")
            self.assertEqual(documents_response.status, 200)
            documents_payload = documents_response.json()
            self.assertIn("audit-freeform",
                          [item.get("document_uid") for item in documents_payload.get("documents", [])],
                          f"Freeform Documents API did not return the fixture: {documents_payload}")
            try:
                page.wait_for_selector('#documents [data-doc="audit-freeform"]',
                                       state="attached", timeout=6000)
            except Exception as exc:
                self.fail(
                    "Documents API returned the fixture but the UI did not render it. "
                    f"branches={page.locator('#branches').inner_text()!r}; "
                    f"documents={page.locator('#documents').inner_html()!r}; "
                    f"diagnostics={diagnostics!r}; wait={exc}"
                )
            page.locator("[data-inspector-group=checks]").click()
            page.locator("#tabChecks").click()
            page.locator("#runAuthorNotesAudit").click()
            page.wait_for_function("""() => {
              const output = document.querySelector('#authorNotesAuditOutput');
              return !!output && output.textContent.includes('TODO') &&
                output.textContent.includes('TBD') &&
                !!output.querySelector('[data-author-audit-open="scene"][data-author-audit-uid="audit-scene"]');
            }""")
            source_buttons = page.locator("#authorNotesAuditOutput").get_by_role(
                "button", name="Open source")
            self.assertEqual(source_buttons.count(), 5)
            self.assertTrue(source_buttons.first.is_visible())
            source_buttons.first.click()
            page.wait_for_function("""() => document.querySelector('#metaTitle')?.value === 'Audit Scene'""")
            freeform_source = page.locator(
                '#authorNotesAuditOutput [data-author-audit-open="freeform"][data-author-audit-uid="audit-freeform"]'
            ).first
            freeform_source.click()
            page.wait_for_function("""() => {
              const card = document.querySelector('#documents [data-doc="audit-freeform"]');
              const breadcrumb = document.querySelector('#breadcrumb')?.textContent || '';
              return card?.classList.contains('active') && breadcrumb.includes('Loose Notes');
            }""")
            self.assertEqual(adapter.get_state_version("audit-branch"), version_before_audit,
                             "Author Notes Audit must not mutate branch state")
            self.assertEqual(adapter.audit_author_notes("audit-branch")["finding_count"], 5)
        finally:
            page.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_writer_block_helper_is_local_non_mutating_and_unloadable(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        post_requests = []
        page.on("request", lambda request: post_requests.append(request.url)
                if request.method == "POST" else None)
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            panel = page.locator("#writerBlockPanel")
            self.assertTrue(panel.is_visible(), "Writer's Block Helper should be active by default")
            page.locator("#writerBlockObstacle").select_option("transition")
            page.locator("#writerBlockProblem").fill("The protagonist leaves the archive, but the next beat feels unearned.")
            page.locator("#writerBlockGoal").fill("Move the protagonist toward the witness.")
            page.locator("#writerBlockConstraints").fill("POV has not learned the witness's identity yet.")
            before_posts = len(post_requests)
            page.locator("#writerBlockGenerate").click()
            page.wait_for_function("""() => document.querySelectorAll('#writerBlockOutput article.item').length === 5""")
            self.assertIn("What cause", page.locator("#writerBlockOutput").inner_text())
            self.assertIn("Anchor the scene goal", page.locator("#writerBlockOutput").inner_text())
            self.assertIn("Add pressure or stakes", page.locator("#writerBlockOutput").inner_text())
            self.assertIn("Choose one small next step", page.locator("#writerBlockOutput").inner_text())
            self.assertTrue(page.locator("#writerBlockCopy").is_enabled())
            self.assertEqual(len(post_requests), before_posts,
                             "Writer's Block Helper must not call a model or mutate backend state")
            page.locator("#writerBlockReset").click()
            self.assertEqual(page.locator("#writerBlockOutput").inner_text().strip(), "")
            self.assertFalse(page.locator("#writerBlockCopy").is_enabled())

            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            page.wait_for_selector("#settingsFeatureModules .feature-module-card")
            card = page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text="writer-block-helper")
            )
            self.assertEqual(card.count(), 1, "Writer's Block Helper must have one registry entry")
            toggle = card.locator("button")
            self.assertEqual(toggle.inner_text().strip().lower(), "disable")
            toggle.click()
            page.wait_for_function("() => document.querySelector('#writerBlockPanel')?.hidden === true")
            page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text="writer-block-helper")
            ).locator("button").click()
            page.wait_for_function("() => document.querySelector('#writerBlockPanel')?.hidden === false")
        finally:
            page.close()

    def test_author_voice_drift_report_is_ephemeral_and_does_not_mutate_candidate(self):
        class _VoiceClient:
            provider_name = "voice-test"

            def __init__(self):
                self.calls = []

            def chat(self, messages, model, profile, stream=False, on_update=None,
                     cancel_event=None, request_uid=None):
                self.calls.append(messages)
                if on_update:
                    on_update("Voice drift report prepared.")
                return (
                    "# Author Voice Drift Report\\n\\n"
                    "- The Candidate follows the saved voice sample's restrained imagery.\\n"
                    "- No rewrite or Canon proposal is recommended."
                )

        class _VoiceRuntime:
            def __init__(self, adapter):
                self.adapter = adapter
                self.client = _VoiceClient()
                self.model = "voice-test-model"
                self.profile = {"temperature": 0.2, "max_tokens": 512}
                self.profile_name = "voice-test"
                self.profiles = {}
                self.context_budget = 2000
                self.system_prompt_lang = "en"

            def _context_text(self, context):
                return ""

            def health(self):
                return {"ok": True, "provider": "voice-test"}

            def cancel_generation(self, request_uid):
                return False

        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        runtime = _VoiceRuntime(adapter)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        post_api = []
        page.on("request", lambda request: post_api.append(request.url)
                if request.method == "POST" and "/api/" in request.url else None)
        try:
            adapter.ensure_branch("voice-branch", "voice-story", "voice-chat")
            project = adapter.create_writing_object("voice-branch", "project", "Voice test novel")
            voice_sample = (
                "Use restrained, tactile imagery and varied sentence rhythm. "
                "Keep dialogue understated; let emotional shifts emerge through action."
            )
            adapter.db.exec(
                "UPDATE writing_projects SET metadata=? WHERE project_uid=?",
                (json.dumps({"author_voice_sample": voice_sample}), project["project_uid"]))
            book = adapter.create_writing_object("voice-branch", "book", "Book")
            chapter = adapter.create_writing_object(
                "voice-branch", "chapter", "Chapter 1", book["book_uid"])
            scene = adapter.create_writing_object(
                "voice-branch", "scene", "Scene 1", chapter["chapter_uid"])
            draft = adapter.create_draft(
                "voice-branch", "scene", scene["scene_uid"],
                "The witness waited by the door. The room was quiet.",
                adapter.get_state_version("voice-branch"))
            draft_uid = draft["draft_uid"]
            before_draft = adapter.db.query(
                "SELECT status,content,content_hash FROM writing_scene_drafts WHERE draft_uid=?",
                (draft_uid,))[0]
            before_version = adapter.get_state_version("voice-branch")

            server = create_server(adapter, runtime, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""localStorage.setItem('novelforge.ui.v1',
                JSON.stringify({
                  branchUid: 'voice-branch',
                  targetType: 'scene',
                  targetUid: %s,
                  navTab: 'manuscript',
                  writingView: 'editor'
                }));""" % json.dumps(scene["scene_uid"]))
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'voice-branch'
            """)
            page.locator("[data-inspector-group=materials]").click()
            page.locator("#tabAgents").click()
            page.locator("#agentRole").select_option("line_editor")
            page.wait_for_function(
                "() => [...document.querySelector('#agentSourceDraft').options].some(o => o.value === %s)"
                % json.dumps(draft_uid))
            page.locator("#agentSourceDraft").select_option(draft_uid)
            page.locator("#checkAuthorVoiceDrift").click()
            self.assertEqual(page.locator("#agentRole").input_value(), "line_editor")
            self.assertEqual(page.locator("#agentSourceDraft").input_value(), draft_uid)
            prepared_prompt = page.locator("#agentPrompt").input_value()
            self.assertIn("AUTHOR VOICE DRIFT CHECK", prepared_prompt)
            self.assertIn(voice_sample, prepared_prompt)

            page.locator("#runAgentRole").click()
            page.wait_for_function("""() =>
              document.querySelector('#saveAgentReport') &&
              !document.querySelector('#saveAgentReport').hidden &&
              (document.querySelector('#agentRoleOutput')?.textContent || '').includes('No rewrite or Canon proposal')
            """)
            report_output = page.locator("#agentRoleOutput").inner_text()
            self.assertIn("Author Voice Drift Report", report_output)
            self.assertIn("Manuscript changed: no", report_output)
            self.assertIn("Candidate changed: no", report_output)
            self.assertIn("Canon changed: no", report_output)
            self.assertEqual(len(runtime.client.calls), 1,
                             "The report role should run once against the selected Candidate")
            self.assertIn(voice_sample, prepared_prompt)
            post_paths = [urlparse(url).path for url in post_api]
            self.assertEqual(post_paths.count("/api/agent-roles/run"), 1,
                             "The report must invoke the read-only role endpoint exactly once")
            self.assertTrue(set(post_paths).issubset({
                "/api/narrative-style-presets/list", "/api/agent-roles/run"
            }), f"The report must not save an Agent Report or mutate Candidate/Canon: {post_paths}")
            after_draft = adapter.db.query(
                "SELECT status,content,content_hash FROM writing_scene_drafts WHERE draft_uid=?",
                (draft_uid,))[0]
            self.assertEqual(dict(after_draft), dict(before_draft))
            self.assertEqual(adapter.get_state_version("voice-branch"), before_version,
                             "The report role must not change Candidate or branch Canon/state")
        finally:
            page.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_populated_lore_audit_shows_dormant_entity_and_last_seen_source(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        diagnostics = []
        page.on("pageerror", lambda error: diagnostics.append(str(error)))
        page.on("console", lambda message: diagnostics.append(f"{message.type}: {message.text}") if message.type in ("error", "warning") else None)
        try:
            adapter.ensure_branch("lore-branch", "lore-story", "lore-chat")
            adapter.create_writing_object("lore-branch", "project", "Lore test novel")
            book = adapter.create_writing_object("lore-branch", "book", "Book")
            chapter = adapter.create_writing_object(
                "lore-branch", "chapter", "Chapter 1", book["book_uid"])
            scenes = []
            for index in range(6):
                scene = adapter.create_writing_object(
                    "lore-branch", "scene", f"Scene {index + 1}", chapter["chapter_uid"])
                scenes.append(scene)
                declarations = []
                if index == 0:
                    declarations.append({"character_uid": "old_witness", "fact_id": "knows_secret"})
                if index == 5:
                    declarations.append({"character_uid": "recent_ally", "fact_id": "owns_key"})
                metadata = {"continuity_review": {"establishes": declarations}}
                adapter.db.exec(
                    "INSERT INTO writing_object_state "
                    "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                    "VALUES (?,'scene',?,'drafting','',?,?) "
                    "ON CONFLICT(branch_uid,object_type,object_uid) "
                    "DO UPDATE SET metadata=excluded.metadata",
                    ("lore-branch", scene["scene_uid"], json.dumps(metadata), index + 1))
            adapter.db.conn.commit()

            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.add_init_script("""
                localStorage.removeItem('nf_feature_preferences_v1');
                localStorage.setItem('novelforge.ui.v1',
                    JSON.stringify({branchUid: 'lore-branch', navTab: 'manuscript'}));
            """)
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_function("""() =>
              document.querySelector('#branchSelector')?.value === 'lore-branch'
            """)
            index_response = page.request.get(
                base + "/api/continuity/index?branch_uid=lore-branch")
            self.assertEqual(index_response.status, 200)
            index_payload = index_response.json().get("index", {})
            indexed_ids = {item.get("id") for kind in ("characters", "locations", "events", "facts")
                           for item in index_payload.get(kind, [])}
            self.assertTrue({"old_witness", "recent_ally"}.issubset(indexed_ids),
                            f"Continuity index fixture is incomplete: {index_payload}")
            hierarchy_response = page.request.get(
                base + "/api/hierarchy?branch_uid=lore-branch")
            self.assertEqual(hierarchy_response.status, 200)
            hierarchy_payload = hierarchy_response.json().get("hierarchy", {})
            self.assertEqual(len(hierarchy_payload.get("scenes", [])), 6,
                             f"Hierarchy must expose all six ordered scenes: {hierarchy_payload}")
            page.locator("#navTabLore").click()
            page.locator("#navPanelLore").wait_for(state="visible")
            try:
                page.wait_for_function("""() => {
                  const list = document.querySelector('#loreList');
                  return !!list && list.textContent.includes('old_witness') &&
                    list.textContent.includes('recent_ally');
                }""")
            except Exception as exc:
                self.fail(
                    "Continuity API returned the expected fixture but Lore did not render it. "
                    f"lore={page.locator('#loreList').inner_text()!r}; "
                    f"diagnostics={diagnostics!r}; wait={exc}"
                )
            registry = page.locator("#loreRegistryBody")
            # The registry table may be inside a collapsed Lore subpanel;
            # text_content still verifies the rendered source-ref row.
            registry_text = registry.text_content() or ""
            self.assertIn("old_witness", registry_text)
            self.assertIn("1×", registry_text)
            lore_audit_panel = page.locator('details[name="lore-tools"]').filter(
                has_text="Lore audit (preflight)"
            )
            # Explicitly open rather than blindly toggling: native disclosure
            # state may already have been restored by the workspace preferences.
            lore_audit_panel.evaluate("(element) => { element.open = true; }")
            audit_button = page.locator("#runLoreAudit")
            audit_button.wait_for(state="visible")
            try:
                page.wait_for_function("""() => {
                  const button = document.querySelector('#runLoreAudit');
                  return !!button && typeof button.onclick === 'function';
                }""")
            except Exception as exc:
                feature_preferences = page.evaluate(
                    "localStorage.getItem('nf_feature_preferences_v1')"
                )
                self.fail(
                    "Lore feature did not bind its audit button. "
                    f"diagnostics={diagnostics!r}; "
                    f"feature_preferences={feature_preferences!r}; "
                    f"wait={exc}"
                )
            # Trigger the actual bound DOM handler after checking that the Lore
            # feature lifecycle has attached it (avoids a misleading click on
            # an inert control if activation was skipped).
            audit_button.evaluate("(element) => element.click()")
            try:
                page.wait_for_function("""() => {
                  const output = document.querySelector('#loreAuditOutput')?.textContent || '';
                  return output !== 'Run the audit to see findings.' &&
                    output.includes('Dormant entities') &&
                    output.includes('old_witness') && output.includes('Scene 1') &&
                    output.includes('5 scenes ago');
                }""")
            except Exception as exc:
                self.fail(
                    "Lore audit did not report the explicitly dormant entity. "
                    f"output={page.locator('#loreAuditOutput').inner_text()!r}; "
                    f"hierarchy={hierarchy_payload!r}; index={index_payload!r}; "
                    f"browser_diagnostics={diagnostics!r}; wait={exc}"
                )
            output = page.locator("#loreAuditOutput").inner_text()
            self.assertIn("recent_ally", page.locator("#loreList").inner_text())
            self.assertNotIn("recent_ally", output,
                             "An entity referenced in the latest five scenes is not dormant")
            self.assertEqual(adapter.db.query("PRAGMA foreign_key_check"), [])
        finally:
            page.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_verified_backup_download_is_single_and_contains_valid_sqlite(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        adapter = Adapter(handle.name, _INBOX_REGISTRY)
        server = None
        thread = None
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        downloads = []
        page.on("download", lambda download: downloads.append(download.suggested_filename))
        try:
            adapter.ensure_branch("backup-branch", "backup-story", "backup-chat")
            server = create_server(adapter, _Runtime(), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            page.goto(base + "/", wait_until="networkidle")

            # Project-menu and diagnostics controls must each produce exactly
            # one verified download and share the same attachment contract.
            page.locator("#projectMenuButton").click()
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and response.url.rstrip("/").endswith("/api/backup/download")
            ) as first_response:
                with page.expect_download() as first_download:
                    page.locator("#projectMenuBackup").click()
            response = first_response.value
            download = first_download.value
            self.assertEqual(response.status, 200)
            disposition = response.headers.get("content-disposition", "")
            self.assertIn("attachment", disposition.lower())
            self.assertIn(download.suggested_filename, disposition)
            self.assertRegex(download.suggested_filename,
                             r"^novelforge-backup-\d{8}-\d{6}\.db$")
            self.assertEqual(response.headers.get("content-type"), "application/octet-stream")

            with tempfile.TemporaryDirectory() as output_dir:
                backup_path = Path(output_dir) / download.suggested_filename
                download.save_as(str(backup_path))
                self.assertTrue(backup_path.is_file())
                self.assertGreater(backup_path.stat().st_size, 0)
                connection = sqlite3.connect(str(backup_path))
                try:
                    self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
                    branch = connection.execute(
                        "SELECT branch_uid FROM branches WHERE branch_uid=?",
                        ("backup-branch",)
                    ).fetchone()
                    self.assertIsNotNone(branch, "Downloaded SQLite snapshot must contain the live branch")
                    schema = connection.execute(
                        "SELECT value FROM meta WHERE key='schema_version'"
                    ).fetchone()
                    self.assertIsNotNone(schema, "Downloaded SQLite snapshot must retain the schema marker")
                finally:
                    connection.close()

            self.assertEqual(downloads, [download.suggested_filename],
                             "One Project menu click must produce exactly one download")
            page.locator(".header-diagnostics summary").click()
            with page.expect_response(
                lambda response: response.request.method == "GET"
                and response.url.rstrip("/").endswith("/api/backup/download")
            ) as second_response:
                with page.expect_download() as second_download:
                    page.locator("#downloadBackup").click()
            second = second_download.value
            self.assertEqual(second_response.value.status, 200)
            self.assertIn(second.suggested_filename,
                          second_response.value.headers.get("content-disposition", ""))
            self.assertEqual(downloads, [download.suggested_filename, second.suggested_filename],
                             "One Diagnostics click must produce exactly one additional download")
        finally:
            page.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=3)
            adapter.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(handle.name + suffix)
                except OSError:
                    pass

    def test_feature_registry_preflights_mandatory_module_bind_targets(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            result = page.evaluate("""() => {
              const required = new Set(['editor', 'workspace', 'help', 'writer-block-helper', 'agents', 'canon', 'continuity', 'details', 'status-board', 'palette']);
              const entries = window.NF_FEATURE_REGISTRY.snapshot()
                .filter(item => required.has(item.name));
              return entries.map(item => ({
                name: item.name,
                status: item.status,
                selectors: item.requiredElements,
                missing: item.requiredElements.filter(selector => !document.querySelector(selector))
              }));
            }""")
            self.assertEqual({item["name"] for item in result},
                             {"editor", "workspace", "help", "writer-block-helper", "agents", "canon", "continuity", "details", "status-board", "palette"})
            for item in result:
                self.assertEqual(item["status"], "active", item["name"] + " must pass DOM preflight")
                self.assertTrue(item["selectors"], item["name"] + " must declare mandatory bind targets")
                self.assertEqual(item["missing"], [], item["name"] + " has missing mandatory DOM controls")
        finally:
            page.close()

    def test_module_preferences_reconcile_transitive_dependency_graph(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.evaluate("""() => {
              const registry = window.NF_FEATURE_REGISTRY;
              const make = (unloadable = true) => {
                const feature = { bind() {} };
                if (unloadable) feature.destroy = () => {};
                return feature;
              };
              registry.register("deferred-root", make(true));
              registry.register("deferred-middle", make(true), ["deferred-root"]);
              registry.register("deferred-leaf", make(false), ["deferred-middle"]);
              registry.activate("deferred-root");
              registry.activate("deferred-middle");
              registry.activate("deferred-leaf");
              registry.register("live-root", make(true));
              registry.register("live-middle", make(true), ["live-root"]);
              registry.register("live-leaf", make(true), ["live-middle"]);
              registry.activate("live-root");
              registry.activate("live-middle");
              registry.activate("live-leaf");
            }""")
            page.on("dialog", lambda dialog: dialog.accept())
            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            page.wait_for_selector("#settingsFeatureModules .feature-module-card")

            def card(name):
                return page.locator("#settingsFeatureModules .feature-module-card").filter(
                    has=page.locator("strong").filter(
                        has_text=re.compile(r"^" + re.escape(name) + r"$", re.IGNORECASE)
                    )
                )

            card("deferred-root").locator("button").click()
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}');
              return prefs['deferred-root'] === false &&
                prefs['deferred-middle'] === false && prefs['deferred-leaf'] === false;
            }""")
            self.assertEqual(
                page.locator("#settingsFeatureModules").inner_text().count("Disable scheduled"),
                3,
                "A non-unloadable transitive dependent must defer the entire active chain"
            )
            # Re-enable from the root: all transitive dependent preferences
            # must be restored together, not left disabled for next startup.
            card("deferred-root").locator("button").click()
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}');
              return prefs['deferred-root'] === true &&
                prefs['deferred-middle'] === true && prefs['deferred-leaf'] === true;
            }""")

            # Preserve a child that the author explicitly scheduled off
            # before disabling its parent; re-enabling the parent must not
            # silently opt that child back in.
            card("deferred-leaf").locator("button").click()
            page.wait_for_function("""() =>
              JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}')['deferred-leaf'] === false
            """)
            card("deferred-root").locator("button").click()
            page.wait_for_function("""() => {
              const restore = JSON.parse(localStorage.getItem('nf_feature_cascade_restore_v1') || '{}');
              return Array.isArray(restore['deferred-root']) &&
                restore['deferred-root'].includes('deferred-middle') &&
                !restore['deferred-root'].includes('deferred-leaf');
            }""")
            card("deferred-root").locator("button").click()
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}');
              return prefs['deferred-root'] === true &&
                prefs['deferred-middle'] === true && prefs['deferred-leaf'] === false;
            }""")

            # A fully unloadable chain is disabled live in reverse order. If
            # the user then enables the leaf, prerequisites must activate
            # first and their persisted preferences must be reconciled.
            card("live-root").locator("button").click()
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}');
              return prefs['live-root'] === false &&
                prefs['live-middle'] === false && prefs['live-leaf'] === false;
            }""")
            card("live-leaf").locator("button").click()
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem('nf_feature_preferences_v1') || '{}');
              const states = Object.fromEntries(
                [...document.querySelectorAll('#settingsFeatureModules .feature-module-card')]
                  .map(node => [node.querySelector('strong')?.textContent.trim(),
                    node.querySelector('.feature-module-state')?.textContent.trim().toLowerCase()])
              );
              return prefs['live-root'] === true && prefs['live-middle'] === true &&
                prefs['live-leaf'] === true && states['live-root'] === 'active' &&
                states['live-middle'] === 'active' && states['live-leaf'] === 'active';
            }""")
        finally:
            page.close()

    def test_non_unloadable_module_disable_is_deferred_until_restart(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            page.wait_for_selector("#settingsFeatureModules .feature-module-card")
            card = page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text="agents")
            )
            self.assertEqual(card.count(), 1, "Agent Roles must have one registry entry")
            toggle = card.locator("button")
            self.assertEqual(toggle.inner_text().strip().lower(), "disable after restart")
            self.assertIn("next application start", card.inner_text().lower())
            toggle.click()
            page.wait_for_function("""() => {
              const card = [...document.querySelectorAll('#settingsFeatureModules .feature-module-card')]
                .find(el => el.querySelector('strong')?.textContent.trim() === 'agents');
              return !!card && /disable scheduled/i.test(card.innerText);
            }""")
            self.assertEqual(page.evaluate("localStorage.getItem('nf_feature_preferences_v1')"),
                             '{"agents":false}')
            # The running module remains active until a real application restart.
            self.assertEqual(card.locator(".feature-module-state").inner_text().strip().lower(), "active")
            page.reload(wait_until="networkidle")
            page.locator("#settingsBtn").click()
            page.locator("#tabModules").click()
            page.wait_for_selector("#settingsFeatureModules .feature-module-card")
            card = page.locator("#settingsFeatureModules .feature-module-card").filter(
                has=page.locator("strong").filter(has_text="agents")
            )
            self.assertEqual(card.locator(".feature-module-state").inner_text().strip().lower(), "disabled")
            self.assertEqual(card.locator("button").inner_text().strip().lower(), "enable")
            card.locator("button").click()
            self.assertEqual(card.locator(".feature-module-state").inner_text().strip().lower(), "active")
            self.assertEqual(page.evaluate("localStorage.getItem('nf_feature_preferences_v1')"),
                             '{"agents":true}')
        finally:
            page.close()

    def test_character_arc_canon_review_handoff_is_explicit(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            page.wait_for_selector("#characterArcCanonReview", state="attached")
            arc_note = page.locator("#characterArcPanel")
            # The visual fixture intentionally has no branch/POV, so the Arc
            # panel is hidden by production UI state. Reveal only this source
            # panel to exercise its real handoff handler; do not fake a branch.
            self.assertIn("never copied into", arc_note.inner_text().lower())
            arc_note.evaluate("(el) => { el.hidden = false; }")
            # The empty fixture also leaves the authoring controls disabled
            # without an active POV. Dispatch the button's handler directly:
            # this test covers the handoff contract, not POV enablement.
            page.locator("#characterArcCanonReview").evaluate(
                "(el) => el.dispatchEvent(new MouseEvent('click', {bubbles: true}))"
            )
            page.wait_for_function("""() => {
              const panel = document.querySelector('#canonReviewPanel');
              const status = document.querySelector('#characterArcStatus')?.textContent || '';
              return !!panel && status.includes('remains authoring-only');
            }""")
            # Canon Review may live in an inactive inspector section in
            # the empty fixture; the handoff's contract is the explicit status
            # plus a valid destination, not forcing unrelated section state.
            self.assertTrue(page.locator("#canonReviewPanel").count() == 1)
        finally:
            page.close()

    def test_navigator_freeform_documents_disclosure_preserves_controls(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            panel = page.locator("#documentsPanel")
            self.assertEqual(panel.count(), 1)
            self.assertFalse(panel.evaluate("(el) => el.open"),
                             "Freeform documents should not expand the left pane by default")
            for selector in ("#documents", "#refreshDocs", "#newDocument", "#createDocument"):
                self.assertEqual(page.locator(selector).count(), 1,
                                 f"Compaction must preserve the original controller target {selector}")
            page.locator("#documentsPanel > summary").click()
            self.assertTrue(panel.evaluate("(el) => el.open"))
            self.assertTrue(page.locator("#documents").is_visible())
            self.assertTrue(page.locator("#createDocument").is_visible())
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem("novelforge.ui.v1") || "{}");
              return prefs.navSections?.documentsPanel === true;
            }""")
            page.reload(wait_until="networkidle")
            panel = page.locator("#documentsPanel")
            self.assertTrue(panel.evaluate("(el) => el.open"),
                            "Navigator disclosure state must survive reload")
            # Keyboard activation must persist the collapsed state too.
            page.locator("#documentsPanel > summary").focus()
            page.keyboard.press("Space")
            self.assertFalse(panel.evaluate("(el) => el.open"))
            page.wait_for_function("""() => {
              const prefs = JSON.parse(localStorage.getItem("novelforge.ui.v1") || "{}");
              return prefs.navSections?.documentsPanel === false;
            }""")
        finally:
            page.close()

    def test_responsive_layout_and_key_controls(self):
        report = {
            "base_url": self.base,
            "viewports": [],
            "checks": {},
            "page_errors": [],
            "console_errors": [],
            "failed_requests": [],
            "bad_responses": [],
        }
        page = self.browser.new_page()
        page.on("pageerror", lambda exc: report["page_errors"].append(str(exc)))
        page.on("console", lambda msg: report["console_errors"].append(msg.text)
                if msg.type == "error" else None)
        def _on_failed(req):
            # The diagnostics unload beacon is aborted by the looped goto
            # navigations between viewports; ignore only that known case.
            if "/api/diagnostics/ui" in req.url and req.failure == "net::ERR_ABORTED":
                return
            report["failed_requests"].append({"url": req.url, "error": req.failure})
        page.on("requestfailed", _on_failed)
        page.on("response", lambda resp: report["bad_responses"].append(
            {"url": resp.url, "status": resp.status})
                if resp.status >= 400 else None)

        for width, height in ((1440, 900), (1024, 768), (768, 900), (390, 844), (360, 800), (320, 720)):
            page.set_viewport_size({"width": width, "height": height})
            response = page.goto(self.base + "/", wait_until="networkidle")
            self.assertIsNotNone(response, "UI navigation returned no response")
            self.assertEqual(response.status, 200, "UI document did not load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(150)
            data = page.evaluate("""() => {
              const rect = (selector) => {
                const el = document.querySelector(selector);
                if (!el) return { found: false };
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return {found:true, x:r.x, y:r.y, width:r.width, height:r.height,
                  right:r.right, bottom:r.bottom, display:s.display,
                  overflowX:s.overflowX, flexWrap:s.flexWrap, maxHeight:s.maxHeight,
                  scrollWidth:el.scrollWidth, clientWidth:el.clientWidth};
              };
              const selectors = {
                workspace: '#workspace',
                navigatorPane: '#navigatorPane',
                inspectorPane: '#inspectorPane',
                navResize: '#navResize',
                inspectorResize: '#inspectorResize',
                writingPane: '.writing-pane',
                writingViewEditor: '#writingViewEditor',
                writingToolbar: '.writing-toolbar',
                workspaceControls: '.workspace-controls',
                language: '#langSelect',
                theme: '#themeSelect',
                revisionRow: '.revision-row',
                parentLabel: '#editParentLabel',
                sceneSaveRow: '.scene-save-row',
                sceneSaveButtons: '.scene-save-row .field-grow',
                autumnToolbar: '#writingViewEditor .an-toolbar',
                autumnSelect: '#writingViewEditor .an-select',
                documents: '#documents'
              };
              const elements = Object.fromEntries(Object.entries(selectors)
                .map(([k,v]) => [k, rect(v)]));
              // Stress the same status slot that can contain Freeform target
              // feedback; long text must wrap below/alongside actions, not
              // collide with Save details / outline / target buttons.
              const detailsStatus = document.querySelector('.scene-save-row > #detailsStatus');
              if (detailsStatus) detailsStatus.textContent =
                'Freeform target: 5,000 words · current draft is below target · saved locally';
              const doc = document.documentElement;
              return {viewport:{width:innerWidth,height:innerHeight},
                document:{scrollWidth:doc.scrollWidth,clientWidth:doc.clientWidth,
                  scrollHeight:doc.scrollHeight,clientHeight:doc.clientHeight},
                elements,
                autumnSelects: [...document.querySelectorAll('#writingViewEditor .an-toolbar .an-select')]
                  .map(el => { const r=el.getBoundingClientRect(); return {width:r.width,right:r.right}; }),
                sceneActionItems: [...document.querySelectorAll(
                  '.scene-save-row .field-grow button, .scene-save-row > #detailsStatus'
                )].map(el => { const r=el.getBoundingClientRect(); return {
                  tag:el.tagName, text:(el.textContent||'').trim().slice(0,60),
                  x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height
                }; })};
            }""")
            report["viewports"].append(data)
            page.screenshot(path=str(self.out / f"workspace-{width}x{height}.png"),
                            full_page=True, animations="disabled")

        # Exercise the real exported factory rather than assuming formatDate is
        # a top-level module export. This catches both module and API regressions.
        date_result = page.evaluate("""async () => {
          const module = await import('/modules/i18n.js');
          if (typeof module.createI18n !== 'function') {
            throw new Error('i18n.js does not export createI18n');
          }
          const i18n = module.createI18n({
            $: selector => document.querySelector(selector),
            state: {}
          });
          return {
            seconds: i18n.formatDate(1765281600, 'en-US'),
            milliseconds: i18n.formatDate(1765281600000, 'en-US'),
            numericString: i18n.formatDate('1765281600', 'en-US'),
            zero: i18n.formatDate(0, 'en-US'),
            nullValue: i18n.formatDate(null, 'en-US')
          };
        }""")
        report["checks"]["dateFormatting"] = date_result
        report["checks"]["pageErrors"] = report["page_errors"]
        report["checks"]["consoleErrors"] = report["console_errors"]
        report["checks"]["failedRequests"] = report["failed_requests"]
        report["checks"]["badResponses"] = report["bad_responses"]
        (self.out / "visual-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        # The diagnostics unload beacon fires on each looped goto; let the
        # last one complete before closing so it is not ERR_ABORTED.
        page.wait_for_timeout(800)
        page.close()

        self.assertEqual(report["page_errors"], [], "Browser JavaScript errors detected")
        self.assertEqual(report["failed_requests"], [], "Browser requests failed")
        self.assertEqual(report["bad_responses"], [], "UI/API returned HTTP errors")
        self.assertEqual(date_result["seconds"], date_result["milliseconds"])
        self.assertEqual(date_result["seconds"], date_result["numericString"])
        self.assertEqual(date_result["seconds"], "12/9/2025",
                         "Unix seconds must format to the expected calendar date, not 1970")
        self.assertEqual(date_result["zero"], "")
        self.assertEqual(date_result["nullValue"], "")

        for viewport in report["viewports"]:
            w = viewport["viewport"]["width"]
            doc = viewport["document"]
            els = viewport["elements"]
            self.assertLessEqual(doc["scrollWidth"], doc["clientWidth"] + 1,
                                 f"Horizontal page overflow at {w}px: {doc}")

            for key in ("workspace", "navigatorPane", "inspectorPane", "writingPane", "writingToolbar", "language"):
                self.assertTrue(els[key]["found"], f"Missing {key} at {w}px")

            if w <= 760:
                nav = els["navigatorPane"]
                writing = els["writingPane"]
                inspector = els["inspectorPane"]
                self.assertEqual(els["navResize"]["display"], "none",
                                 f"Navigator resize handle should be hidden on mobile ({w}px)")
                self.assertEqual(els["inspectorResize"]["display"], "none",
                                 f"Inspector resize handle should be hidden on mobile ({w}px)")
                self.assertLessEqual(abs(nav["x"] - writing["x"]), 2,
                                     f"Navigator and writing pane should share mobile column ({w}px)")
                self.assertGreaterEqual(writing["y"], nav["bottom"] - 1,
                                        f"Writing pane should follow navigator on mobile ({w}px)")
                self.assertGreaterEqual(inspector["y"], writing["bottom"] - 1,
                                        f"Inspector should follow writing pane on mobile ({w}px)")

            # The side panes must not carry hidden horizontal overflow;
            # this catches wide controls and long tree rows even when the
            # document itself happens to clip them.
            for pane_key in ("navigatorPane", "inspectorPane"):
                pane = els[pane_key]
                self.assertLessEqual(
                    pane["scrollWidth"], pane["clientWidth"] + 2,
                    f"{pane_key} horizontal overflow at {w}px: {pane}")

            lang = els["language"]
            self.assertGreaterEqual(lang["width"], 72,
                                    f"Language selector collapsed at {w}px")
            self.assertLessEqual(lang["right"], els["writingToolbar"]["right"] + 2,
                                 f"Language selector escapes toolbar at {w}px")

            if 761 <= w <= 1100:
                editor_view = els["writingViewEditor"]
                self.assertTrue(editor_view["found"], f"Missing editor view at {w}px")
                self.assertGreaterEqual(
                    editor_view["height"], 440,
                    f"Tablet editor row is too short at {w}px: {editor_view}")

            row = els["sceneSaveButtons"]
            if row["found"] and row["width"] > 0:
                self.assertLessEqual(row["scrollWidth"], row["clientWidth"] + 2,
                                     f"Scene action row overflows at {w}px")

            toolbar = els["autumnToolbar"]
            if toolbar["found"] and toolbar["width"] > 0:
                if w <= 1024:
                    self.assertEqual(toolbar["flexWrap"], "nowrap",
                                     f"AutumnNote toolbar must be a single strip at {w}px")
                    self.assertEqual(toolbar["maxHeight"], "40px",
                                     f"AutumnNote toolbar must stay compact at {w}px")
                    self.assertIn(toolbar["overflowX"], ("auto", "scroll"),
                                  f"AutumnNote toolbar must scroll horizontally at {w}px")
                    self.assertLessEqual(toolbar["height"], 40,
                                         f"AutumnNote toolbar exceeds 40px at {w}px")
                else:
                    self.assertEqual(toolbar["flexWrap"], "wrap",
                                     f"Desktop AutumnNote toolbar should retain wrapping at {w}px")
                    self.assertEqual(toolbar["maxHeight"], "none",
                                     f"Desktop AutumnNote toolbar should not be clamped at {w}px")
                for select in viewport["autumnSelects"]:
                    self.assertGreaterEqual(select["width"], 30,
                                            f"AutumnNote selector is unusably squeezed ({select['width']}px) at {w}px")

            # Scene action controls and status text must not overlap after wrapping.
            actions = viewport["sceneActionItems"]
            scene_row = els["sceneSaveRow"]
            for action in actions:
                self.assertGreaterEqual(action["x"], scene_row["x"] - 1,
                                        f"Scene action/status begins outside its row at {w}px: {action}")
                self.assertLessEqual(action["right"], scene_row["right"] + 2,
                                     f"Scene action/status escapes its row at {w}px: {action}")
            for i, first in enumerate(actions):
                for second in actions[i + 1:]:
                    overlap_x = min(first["right"], second["right"]) - max(first["x"], second["x"])
                    overlap_y = min(first["bottom"], second["bottom"]) - max(first["y"], second["y"])
                    self.assertFalse(overlap_x > 1 and overlap_y > 1,
                                     f"Scene action items overlap at {w}px: {first} / {second}")

            parent = els["parentLabel"]
            revision = els["revisionRow"]
            if parent["found"] and parent["width"] > 0 and revision["found"]:
                self.assertLessEqual(parent["right"], revision["right"] + 2,
                                     f"Revision parent label escapes its row at {w}px")

        # Browser console errors are recorded for diagnosis, but only uncaught
        # exceptions and failed network/API responses fail this test. Third-party
        # editor warnings may be benign and should not create false negatives.


    def test_editor_buffer_restore_latest_navigation_wins_across_freeform_chapter_scene(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(self.base + "/", wait_until="networkidle")
            result = page.evaluate("""async () => {
              document.body.insertAdjacentHTML("beforeend", '<textarea id="editor"></textarea><span id="editorWordCount"></span><div id="editorBufferStatus"></div><button id="extractCanon"></button><button id="extractCanonLlm"></button><button id="saveRevision"></button><span id="editParentLabel"></span><progress id="editorTargetProgress"></progress><div id="editorTargetHint"></div>');
              window.NF_I18N = {t:(key) => key, getRegionProfile:() => ({wordDisplay:true,characterDisplay:false})};
              const state = {branch:"buffer-branch",targetType:"freeform",targetUid:"doc-1",navigationEpoch:1,editorOriginalContent:"FREEFORM BASELINE",editorBufferVersion:1,editorDirty:false,editorBufferConflict:null,editorFixedVersion:null,editorBufferSavedAt:null};
              const key = (type,uid) => "nf_draft_buffer:buffer-branch:" + type + ":" + uid;
              const seed = (type,uid,content) => localStorage.setItem(key(type,uid),JSON.stringify({content,saved_at:"2026-12-22T10:00:00.000Z",version:1}));
              seed("freeform","doc-1","FREEFORM BUFFER"); seed("chapter","chapter-1","CHAPTER BUFFER"); seed("scene","scene-1","SCENE BUFFER");
              let editorContent = "FREEFORM BASELINE"; const pending = [];
              const $ = id => document.getElementById(id);
              const context = () => ({branch:state.branch,targetType:state.targetType,targetUid:state.targetUid,epoch:state.navigationEpoch});
              const current = (_state,ctx) => ctx.branch===state.branch && ctx.targetType===state.targetType && ctx.targetUid===state.targetUid && ctx.epoch===state.navigationEpoch;
              const feature = (await import("/modules/editor.js")).createEditor({api:async()=>({}),$:id=>document.getElementById(id), $$:selector=>[...document.querySelectorAll(selector)],esc:value=>String(value),status:()=>{},notify:()=>{},state,captureNavigationContext:context,isNavigationContextCurrent:current,diff:()=>"",getEditorContent:()=>editorContent,setEditorContent:value=>{editorContent=String(value);$("editor").value=editorContent;state.editorOriginalContent=editorContent;},withLock:async(_id,fn)=>fn(),toolbarLangFor:()=>"en",onCandidateAccepted:()=>{},askConfirm:()=>new Promise(resolve=>pending.push(resolve))});
              const first = feature.attemptRestoreEditorBuffer(context()); await Promise.resolve(); const promptsAfterFreeform=pending.length;
              state.targetType="chapter";state.targetUid="chapter-1";state.navigationEpoch=2;state.editorOriginalContent="CHAPTER BASELINE";editorContent="CHAPTER BASELINE";await feature.attemptRestoreEditorBuffer(context());
              state.targetType="scene";state.targetUid="scene-1";state.navigationEpoch=3;state.editorOriginalContent="SCENE BASELINE";editorContent="SCENE BASELINE";await feature.attemptRestoreEditorBuffer(context());
              pending[0](true);await first;for(let i=0;i<20&&pending.length<2;i++)await new Promise(r=>setTimeout(r,0));const promptsAfterStaleResolution=pending.length;if(pending[1])pending[1](true);for(let i=0;i<30&&editorContent!=="SCENE BUFFER";i++)await new Promise(r=>setTimeout(r,0));
              return {promptsAfterFreeform,promptsAfterStaleResolution,finalTarget:state.targetType+":"+state.targetUid,editorContent,editorOriginalContent:state.editorOriginalContent,editorDirty:state.editorDirty,freeformBufferRetained:!!localStorage.getItem(key("freeform","doc-1")),chapterBufferRetained:!!localStorage.getItem(key("chapter","chapter-1")),sceneBufferRetained:!!localStorage.getItem(key("scene","scene-1"))};
            }""")
            self.assertEqual(result["promptsAfterFreeform"], 1)
            self.assertEqual(result["promptsAfterStaleResolution"], 2, "only the latest queued target should be prompted after stale confirmation")
            self.assertEqual(result["finalTarget"], "scene:scene-1")
            self.assertEqual(result["editorContent"], "SCENE BUFFER", "the stale Freeform confirmation must not paint its text into Scene")
            self.assertEqual(result["editorOriginalContent"], "SCENE BASELINE", "restoring a buffer must preserve the target's original dirty baseline")
            self.assertTrue(result["editorDirty"])
            self.assertTrue(result["freeformBufferRetained"])
            self.assertTrue(result["chapterBufferRetained"])
            self.assertTrue(result["sceneBufferRetained"])
        finally:
            page.close()


    def test_scene_inspector_long_content_stays_inside_pane(self):
        for width in (390, 768, 1280):
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width": width, "height": 844})
                try:
                    page.goto(self.base + "/", wait_until="networkidle")
                    page.wait_for_selector("#panelScene.active")
                    pane = page.locator("#inspectorPane")
                    if not pane.is_visible():
                        page.locator("#restoreInspector").click()
                    pane.scroll_into_view_if_needed()
                    page.evaluate("""() => {
                        const f=document.querySelector('#sceneDetailsFieldset');
                        f.disabled=false;
                        f.querySelectorAll('details').forEach(d=>d.open=true);
                        const label=f.querySelector('label');
                        if(label) label.textContent='LongSceneLabel'.repeat(20);
                        const ta=f.querySelector('textarea');
                        if(ta) ta.value='LongUnbrokenSceneText'.repeat(30);
                    }""")
                    result = pane.evaluate("""el => {
                        const p=el.getBoundingClientRect();
                        const nodes=[...el.querySelectorAll('#sceneDetailsFieldset input,#sceneDetailsFieldset textarea,#sceneDetailsFieldset select,#sceneDetailsFieldset label,#continuityEditor details')].filter(n=>n.getClientRects().length);
                        return {client:el.clientWidth,scroll:el.scrollWidth,pane:[p.left,p.right],nodes:nodes.map(n=>{const r=n.getBoundingClientRect();return [r.left,r.right]}),overflow:nodes.filter(n=>{const r=n.getBoundingClientRect();return r.right>p.right+2}).map(n=>({tag:n.tagName,id:n.id,cls:n.className,display:getComputedStyle(n).display,width:getComputedStyle(n).width,parent:n.parentElement?.id}))};
                    }""")
                    self.assertLessEqual(result["scroll"], result["client"] + 1, result)
                    self.assertTrue(all(a >= result["pane"][0]-2 and b <= result["pane"][1]+2 for a,b in result["nodes"]), result)
                finally:
                    page.close()

    def test_scene_at_a_glance_wraps_without_horizontal_overflow(self):
        for width in (320, 360, 390):
            page = self.browser.new_page(viewport={"width": width, "height": 844})
            try:
                page.goto(self.base + "/", wait_until="networkidle")
                page.evaluate("""() => {
                  const hud = document.querySelector('#sceneHud');
                  if (hud) hud.hidden = false;
                  const details = document.querySelector('#sceneHudDetails');
                  if (details) details.open = true;
                }""")
                row = page.locator(".scene-hud-context")
                self.assertEqual(row.count(), 1)
                self.assertEqual(row.locator("dd").count(), 4)
                geometry = row.evaluate("""el => {
                  const hud = el.closest('.scene-hud');
                  const bounds = hud.getBoundingClientRect();
                  const cells = [...el.children].map(node => {
                    const r = node.getBoundingClientRect();
                    return {left: r.left, right: r.right, width: r.width};
                  });
                  return {
                    clientWidth: document.documentElement.clientWidth,
                    scrollWidth: document.documentElement.scrollWidth,
                    hudLeft: bounds.left,
                    hudRight: bounds.right,
                    cells
                  };
                }""")
                self.assertLessEqual(geometry["scrollWidth"], geometry["clientWidth"] + 1,
                                     f"page overflow at {width}px: {geometry}")
                self.assertTrue(all(cell["width"] > 0 and cell["left"] >= geometry["hudLeft"] - 1
                                    and cell["right"] <= geometry["hudRight"] + 1
                                    for cell in geometry["cells"]), f"HUD cells overflow at {width}px: {geometry}")
            finally:
                page.close()



if __name__ == "__main__":
    unittest.main(verbosity=2)
