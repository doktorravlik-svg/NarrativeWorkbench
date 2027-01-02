import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_runtime.module_context import preview_module_context, build_generation_module_context, resolve_continuity_filter, module_policy_readiness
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


class ModuleContextPreviewTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.commit()

    def tearDown(self):
        self.a.close()

    def test_preview_is_dry_run_and_not_injected(self):
        result = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={"plot_threads": True, "graph_analysis": True},
            generation_mode="Novel",
        )
        self.assertTrue(result["ok"])
        self.assertFalse(result["blocking"])
        self.assertFalse(result["injected"])
        self.assertTrue(result["advisory_only"])
        self.assertIn("NOT INJECTED", result["text"])
        self.assertEqual(result["style"], "novel")
        self.assertEqual(result["missing_required"], [])
        mods = {m["id"]: m for m in result["modules"]}
        self.assertEqual(mods["plot_threads"]["status"], "preview_ok")
        self.assertEqual(mods["plot_threads"]["source"], "audit_narrative_threads")
        self.assertEqual(mods["graph_analysis"]["status"], "preview_ok")
        self.assertEqual(mods["graph_analysis"]["source"], "get_knowledge_graph")
        self.assertEqual(mods["context_inspector"]["status"], "baseline")
        # continuity enabled by novel style: POV-safe counts-only slice (no actors)
        self.assertEqual(mods["continuity"]["status"], "preview_ok")
        self.assertFalse(mods["continuity"].get("pov_filtered"))
        self.assertIn("declared_targets:", "\n".join(mods["continuity"].get("lines") or []))

    def test_rp_mode_omits_continuity_for_safety(self):
        result = preview_module_context(
            self.a,
            branch_uid="b1",
            style="rp",
            preferences={"continuity": True},  # explicitly enabled; RP safety must still omit it
            generation_mode="RP",
        )
        mods = {m["id"]: m for m in result["modules"]}
        self.assertEqual(mods["continuity"]["status"], "omitted")
        self.assertEqual(mods["continuity"]["reason"], "omitted_for_rp_pov_safety")

    def test_budget_cap_trims_block(self):
        result = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={"plot_threads": True, "graph_analysis": True},
            generation_mode="Novel",
            budget_tokens=40,
        )
        self.assertLessEqual(result["budget"]["estimated_tokens"], 40)
        self.assertEqual(result["budget"]["cap_tokens_used"], 40)


class ModulePolicyReadinessTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.commit()

    def tearDown(self):
        self.a.close()

    def _set_project_meta(self, meta):
        self.a.db.conn.execute("UPDATE writing_projects SET metadata=? WHERE project_uid='p1'", (json.dumps(meta),))
        self.a.db.conn.commit()

    def test_unconfigured_is_ready(self):
        r = module_policy_readiness(self.a, "b1")
        self.assertFalse(r["configured"])
        self.assertTrue(r["ready"])

    def test_configured_novel_ready_with_default_registry(self):
        self._set_project_meta({"module_style": "novel", "module_preferences": {}})
        r = module_policy_readiness(self.a, "b1")
        self.assertTrue(r["configured"])
        self.assertTrue(r["ready"])
        self.assertEqual(r["missing_required"], [])

    def test_missing_required_reported(self):
        self._set_project_meta({"module_style": "novel", "module_preferences": {}})
        r = module_policy_readiness(self.a, "b1", available_modules=frozenset())
        self.assertFalse(r["ready"])
        self.assertIn("context_inspector", r["missing_required"])
        self.assertIn("continuity", r["missing_required"])


class ModuleContextPreviewHttpTests(unittest.TestCase):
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

    def test_context_preview_endpoint(self):
        status, body = self._post("/api/module-policy/context-preview", {
            "branch_uid": "b1",
            "style": "novel",
            "preferences": {"plot_threads": True},
            "mode": "Novel",
        })
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertTrue(preview.get("ok"))
        self.assertFalse(preview.get("injected"))
        self.assertTrue(preview.get("advisory_only"))
        self.assertFalse(preview.get("blocking"))
        self.assertIn("NOT INJECTED", preview.get("text") or "")

    def test_context_preview_rejects_unknown_style(self):
        status, body = self._post("/api/module-policy/context-preview", {
            "branch_uid": "b1",
            "style": "bogus",
        })
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()


class ModuleContextGenerationInjectionTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.commit()

    def tearDown(self):
        self.a.close()

    def _set_project_meta(self, meta):
        db = self.a.db.conn
        db.execute("UPDATE writing_projects SET metadata=? WHERE project_uid='p1'", (json.dumps(meta),))
        db.commit()

    def test_no_module_style_returns_none(self):
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))

    def test_enabled_injectable_plot_threads_builds_block(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {"plot_threads": True},
        })
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsInstance(text, str)
        self.assertIn("[Module Context]", text)
        self.assertIn("[plot_threads]", text)
        self.assertTrue(meta.get("injected"))
        self.assertIn("plot_threads", meta.get("enabled_injectable") or [])
        self.assertIn("plot_threads", meta.get("injected_modules") or [])

    def test_non_injectable_modules_do_not_create_block(self):
        # descriptive required: context_inspector (baseline, not injectable);
        # continuity/voice/pacing are only recommended and not enabled here.
        self._set_project_meta({
            "module_style": "descriptive",
            "module_preferences": {},
        })
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))
        self.assertEqual(meta.get("enabled_injectable"), [])

    def test_unknown_style_returns_none(self):
        self._set_project_meta({
            "module_style": "bogus",
            "module_preferences": {"plot_threads": True},
        })
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))

    def test_enabled_injectable_graph_analysis_builds_block(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {"graph_analysis": True},
        })
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsInstance(text, str)
        self.assertIn("[Module Context]", text)
        self.assertIn("[graph_analysis]", text)
        self.assertTrue(meta.get("injected"))
        self.assertIn("graph_analysis", meta.get("enabled_injectable") or [])

    def test_enabled_injectable_mentions_builds_block(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {"mentions": True},
        })
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}, {"id": "villain", "label": "Villain"}],
            "locations": [{"id": "loc1", "label": "Secret Tower"}],
            "events": [],
            "facts": [{"id": "f1", "label": "Hidden fact"}],
        }
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsInstance(text, str)
        self.assertIn("[Module Context]", text)
        self.assertIn("[mentions]", text)
        self.assertIn("Hero", text)
        self.assertIn("Villain", text)
        self.assertTrue(meta.get("injected"))
        self.assertIn("mentions", meta.get("enabled_injectable") or [])
        self.assertIn("mentions", meta.get("injected_modules") or [])

    def test_mentions_pov_filter_only_known_actors(self):
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}, {"id": "villain", "label": "Villain"}],
            "locations": [{"id": "loc1", "label": "Secret Tower"}],
            "events": [{"id": "e1", "label": "Hidden event"}],
            "facts": [{"id": "f1", "label": "Hidden fact"}],
        }
        preview = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={"mentions": True},
            generation_mode="Novel",
            pov_char="hero",
        )
        mods = {m["id"]: m for m in preview["modules"]}
        mentions = mods["mentions"]
        self.assertEqual(mentions["status"], "preview_ok")
        self.assertTrue(mentions.get("pov_filtered"))
        joined = "\n".join(mentions.get("lines") or [])
        self.assertIn("Hero", joined)
        self.assertNotIn("Villain", joined)
        self.assertNotIn("Secret Tower", joined)
        self.assertNotIn("Hidden event", joined)
        self.assertNotIn("Hidden fact", joined)

    def test_mentions_rp_without_pov_omitted(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {"mentions": True},
        })
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [], "events": [], "facts": [],
        }
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="RP")
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))

    def test_continuity_pov_filter_only_allowed_actors(self):
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}, {"id": "villain", "label": "Villain"}],
            "locations": [{"id": "loc1", "label": "Secret Tower"}],
            "events": [{"id": "e1", "label": "Hidden event"}],
            "facts": [{"id": "f1", "label": "Hidden fact"}],
        }
        preview = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={},
            generation_mode="Novel",
            pov_char="hero",
        )
        mods = {m["id"]: m for m in preview["modules"]}
        continuity = mods["continuity"]
        self.assertEqual(continuity["status"], "preview_ok")
        self.assertTrue(continuity.get("pov_filtered"))
        joined = "\n".join(continuity.get("lines") or [])
        self.assertIn("Hero", joined)
        self.assertNotIn("Villain", joined)
        self.assertNotIn("Secret Tower", joined)
        self.assertNotIn("Hidden event", joined)
        self.assertNotIn("Hidden fact", joined)

    def test_continuity_actor_match_uses_parsed_actor_list_not_substring(self):
        # Regression: "ann" must NOT match "annabelle" via raw JSON/text substring.
        self._insert_event("e_ann", json.dumps(["ann"]), "Ann-only event")
        self._insert_event("e_annabelle", json.dumps(["annabelle"]), "Annabelle-only event")
        self._insert_event("e_both", json.dumps(["ann", "annabelle"]), "Shared event")
        self._insert_event("e_badjson", "not-json-annabelle", "Malformed actors payload")
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "ann", "label": "Ann"}, {"id": "annabelle", "label": "Annabelle"}],
            "locations": [],
            "events": [
                {"id": "e_ann", "label": "A1"},
                {"id": "e_annabelle", "label": "A2"},
                {"id": "e_both", "label": "A3"},
                {"id": "e_badjson", "label": "A4"},
            ],
            "facts": [],
        }
        preview = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={},
            generation_mode="Novel",
            pov_char="ann",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        joined = "\n".join(continuity.get("lines") or [])
        self.assertIn("Ann-only event", joined)
        self.assertIn("Shared event", joined)
        self.assertNotIn("Annabelle-only event", joined)
        # Malformed actors text is fail-soft (no crash) and must not match by substring.
        self.assertNotIn("Malformed actors payload", joined)

    def test_continuity_counts_only_without_pov(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {},
        })
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [], "events": [], "facts": [],
        }
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsInstance(text, str)
        self.assertIn("[continuity]", text)
        self.assertNotIn("Hero", text)
        self.assertEqual(meta.get("injected_modules"), ["continuity"])

    def _insert_ledger_fact(self, record_uid, now_value, visibility="character", ref_event_uid=None, known_by="hero", rec_type="fact"):
        db = self.a.db.conn
        db.execute(
            "INSERT INTO ledger (record_uid,branch_uid,rec_type,field_path,scope,"
            "assertion_status,lifecycle_state,now_value,known_by,visibility,epistemic_role,"
            "record_version,idempotency_key,cause,certainty,content_hash,ref_event_uid) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record_uid, "b1", rec_type, record_uid, "mutable", "active", "active",
             now_value, known_by, visibility, "unspecified", 1, record_uid, "test",
             "certain", "h-" + record_uid, ref_event_uid),
        )
        db.commit()

    def _insert_event(self, event_uid, actors, action):
        db = self.a.db.conn
        seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE branch_uid='b1'").fetchone()[0]
        db.execute(
            "INSERT INTO events (event_uid,branch_uid,seq,actors,action,outcome,lifecycle_state,content_hash) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (event_uid, "b1", seq, actors, action, "ok", "active", "h-" + event_uid),
        )
        db.commit()

    def test_continuity_acl_validated_facts_and_events(self):
        self._insert_ledger_fact("f1", "Visible alliance")
        self._insert_ledger_fact("f2", "Author secret", visibility="author_only")
        self._insert_ledger_fact("f3", "Hidden from POV", known_by="villain", rec_type="secret")
        self._insert_event("e1", "hero", "Arrival at harbor")
        self._insert_event("e2", "hero", "Secret ambush")
        self._insert_ledger_fact("f4", "secret event fact", visibility="author_only", ref_event_uid="e2")
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [],
            "events": [{"id": "e1", "label": "Arrival"}, {"id": "e2", "label": "Ambush"}],
            "facts": [{"id": "f1", "label": "F1"}, {"id": "f2", "label": "F2"}, {"id": "f3", "label": "F3"}],
        }
        preview = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={},
            generation_mode="Novel",
            pov_char="hero",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        joined = "\n".join(continuity.get("lines") or [])
        self.assertIn("Visible alliance", joined)
        self.assertNotIn("Author secret", joined)
        self.assertNotIn("Hidden from POV", joined)
        self.assertIn("Arrival at harbor", joined)
        self.assertNotIn("Secret ambush", joined)

    def test_continuity_preview_batches_fact_event_and_linked_ledger_reads(self):
        self._insert_ledger_fact("f1", "Visible fact")
        self._insert_ledger_fact("f2", "Another visible fact")
        self._insert_ledger_fact("f3", "Event-linked fact", ref_event_uid="e1")
        self._insert_event("e1", "hero", "Arrival at harbor")
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [],
            "events": [{"id": "e1", "label": "Arrival"}],
            "facts": [{"id": "f1"}, {"id": "f2"}],
        }
        original_query = self.a.db.query
        statements = []

        def tracked_query(sql, params=()):
            statements.append(sql)
            return original_query(sql, params)

        with patch.object(self.a.db, "query", side_effect=tracked_query):
            preview_module_context(
                self.a, branch_uid="b1", style="novel", preferences={},
                generation_mode="Novel", pov_char="hero")
        ledger_fact_queries = [sql for sql in statements
                               if "FROM ledger WHERE branch_uid=?" in sql
                               and "record_uid IN (" in sql]
        event_queries = [sql for sql in statements
                         if "FROM events WHERE branch_uid=?" in sql
                         and "event_uid IN (" in sql]
        event_ledger_queries = [sql for sql in statements
                                if "FROM ledger WHERE branch_uid=?" in sql
                                and "ref_event_uid IN (" in sql]
        self.assertEqual(len(ledger_fact_queries), 1)
        self.assertEqual(len(event_queries), 1)
        self.assertEqual(len(event_ledger_queries), 1)

    def test_continuity_character_location_current(self):
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [], "events": [], "facts": [],
        }
        self.a.get_character_location_timeline = lambda branch_uid, character_uid, book_uid=None: {
            "current_locations": ["harbor"],
        }
        preview = preview_module_context(
            self.a,
            branch_uid="b1",
            style="novel",
            preferences={},
            generation_mode="Novel",
            pov_char="hero",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        joined = "\n".join(continuity.get("lines") or [])
        self.assertIn("location[hero]: harbor", joined)

    def test_continuity_pinned_author_only_fact_still_dropped(self):
        self._insert_ledger_fact("f1", "Author secret", visibility="author_only")
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {},
            "continuity_filter_by_branch": {"b1": {"pinned_uids": ["f1"]}},
        })
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [], "events": [], "facts": [{"id": "f1", "label": "F1"}],
        }
        preview = preview_module_context(
            self.a, branch_uid="b1", style="novel", preferences={},
            generation_mode="Novel", pov_char="hero",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        joined = "\n".join(continuity.get("lines") or [])
        self.assertNotIn("Author secret", joined)
        dropped = continuity.get("dropped_links_total") or {}
        self.assertGreaterEqual(dropped.get("acl_denied", 0), 1)

    def test_continuity_user_blocklist_blocks_fact_and_counts(self):
        self._insert_ledger_fact("f1", "Blocked fact")
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {},
            "continuity_filter_by_branch": {"b1": {"blocked_uids": ["f1"]}},
        })
        self.a.get_continuity_index = lambda branch_uid: {
            "characters": [{"id": "hero", "label": "Hero"}],
            "locations": [], "events": [], "facts": [{"id": "f1", "label": "F1"}],
        }
        preview = preview_module_context(
            self.a, branch_uid="b1", style="novel", preferences={},
            generation_mode="Novel", pov_char="hero",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        joined = "\n".join(continuity.get("lines") or [])
        self.assertNotIn("Blocked fact", joined)
        dropped = continuity.get("dropped_links_total") or {}
        self.assertGreaterEqual(dropped.get("user_blocked", 0), 1)

    def test_continuity_rp_guard_wins_over_user_settings(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {},
            "continuity_filter_by_branch": {"b1": {"pinned_uids": ["f1"]}},
        })
        preview = preview_module_context(
            self.a, branch_uid="b1", style="novel", preferences={},
            generation_mode="RP",
        )
        continuity = {m["id"]: m for m in preview["modules"]}["continuity"]
        self.assertEqual(continuity["status"], "omitted")
        self.assertEqual(continuity["reason"], "omitted_for_rp_pov_safety")

    def test_continuity_filter_scene_override(self):
        self._set_project_meta({
            "continuity_filter_by_branch": {"b1": {"blocked_uids": ["branch-fact"]}},
        })
        self.a.get_writing_target = lambda b, t, u: {
            "object": {"metadata": json.dumps({"continuity_filter": {"blocked_uids": ["scene-fact"]}})},
        }
        cfg = resolve_continuity_filter(self.a, "b1", "scene-1")
        self.assertEqual(cfg.blocked_uids, {"scene-fact"})

    def test_previously_unavailable_modules_build_blocks(self):
        self._set_project_meta({
            "module_style": "novel",
            "module_preferences": {
                "timeline": True, "character_arcs": True, "voice": True,
                "pacing": True, "travel": True, "lexicon": True,
            },
        })
        text, meta = build_generation_module_context(self.a, branch_uid="b1", generation_mode="Novel")
        self.assertIsInstance(text, str)
        for mid in ("timeline", "character_arcs", "voice", "pacing", "travel", "lexicon"):
            self.assertIn(f"[{mid}]", text)
            self.assertIn(mid, meta.get("injected_modules") or [])
