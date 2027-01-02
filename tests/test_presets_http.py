"""§6.2 prompt presets over HTTP: catalog CRUD routes, Genre Mixer,
SillyTavern export/import, preset-bound generation, and project metadata
binding. Real baseline + real catalog; user presets go to a temp dir."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


class _FakeClient:
    provider_name = "mock"

    def chat(self, messages, model=None, profile=None, **kwargs):
        return "[SCENE]\nMock prose."

    def health(self):
        return {"ok": True}


class _FakeRuntime:
    def __init__(self, adapter):
        self.adapter = adapter
        self.client = _FakeClient()
        self.model = "mock-model"
        self.profile = {"temperature": 0.75}
        self.profile_name = "stable"
        self.system_prompt_lang = "en"
        self.role_provider_factory = None
        self.calls = []

    def generate(self, branch_uid, prompt, **kwargs):
        self.calls.append((branch_uid, prompt, dict(kwargs)))
        return {"provider": "mock", "model": "mock-model",
                "system_prompt_lang": "en",
                "preset_uid": kwargs.get("preset_uid"),
                "result": {"draft_uid": "draft-1"}, "raw_response": "Mock prose."}

    def cancel_generation(self, request_uid):
        return False


class _Adapter:
    def __init__(self, db_path, registry_path):
        from novelforge_adapter import Adapter
        registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
        self._adapter = Adapter(db_path, registry)
        self.metadata = {"output_lang": "English"}
        self.version = 3

    def __getattr__(self, name):
        return getattr(self._adapter, name)

    def get_state_version(self, branch_uid):
        return self.version

    def get_writing_hierarchy(self, branch_uid):
        return {"story_uid": "s1", "project": {"metadata": dict(self.metadata)},
                "series": [], "books": [], "arcs": [], "chapters": [], "scenes": []}

    def list_branches(self):
        return [{"branch_uid": "b1"}]

    def update_project_metadata(self, branch_uid, fields, expected):
        if expected != self.version:
            raise ValueError("version conflict")
        self.metadata.update(fields)
        self.version += 1
        return {"project": {"metadata": dict(self.metadata)}}


class PresetsHttpTests(unittest.TestCase):
    def setUp(self):
        from novelforge_runtime.presets import PresetStore
        from novelforge_runtime.web import create_server
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.user_dir = root / "data" / "presets"
        self.store = PresetStore(
            ROOT / "NovelForge_v2.2.4.json",
            ROOT / "novelforge_runtime" / "presets_catalog.json",
            self.user_dir)
        registry = ROOT / "novelforge_fields.registry.json"
        self.adapter = _Adapter(root / "test.db", registry)
        self.runtime = _FakeRuntime(self.adapter)
        self.server = create_server(self.adapter, self.runtime, port=0)
        self.server._preset_store = self.store
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        try:
            # Adapter.close() closes the SQLite connection *and* releases the
            # maintenance lease; closing conn directly leaked the lease file
            # handle, so Windows could not delete test.db.maintenance.lock.
            self.adapter._adapter.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def _get(self, path):
        with urlopen(self.base + path, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _post(self, path, payload):
        req = Request(self.base + path, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = exc.read().decode("utf-8")
            finally:
                exc.close()
            return exc.code, json.loads(body)

    def test_catalog_get_preview_and_binding(self):
        status, body = self._get("/api/presets?branch_uid=b1")
        self.assertEqual(status, 200, body)
        self.assertGreaterEqual(len(body["presets"]), 27)
        self.assertIn("genre_mixer", body)
        self.assertEqual(body["bound_preset_uid"], "builtin_default")
        status, body = self._get("/api/presets/get?uid=builtin_novel_literary")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["preset"]["name"], "Novel Writing — Literary")
        status, body = self._post("/api/presets/preview", {"uid": "builtin_default"})
        self.assertEqual(status, 200, body)
        self.assertIn("[TRACKER_UPDATE]", body["preview"]["compiled_prompt"])
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": 3,
            "fields": {"preset_uid": "builtin_genre_mystery"},
        })
        self.assertEqual(status, 200, body)
        status, body = self._get("/api/presets?branch_uid=b1")
        self.assertEqual(body["bound_preset_uid"], "builtin_genre_mystery")

    def test_runtime_mode_and_scene_rule_metadata_validation(self):
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": 3,
            "fields": {
                "preset_mode": "auto",
                "preset_rules": {
                    "combat": {
                        "preset_uid": "builtin_action_combat",
                        "match_any": ["draws a sword", "ambush"],
                        "enabled_overrides": {"engine_action_combat": True}
                    },
                    "secrets": {"enabled_overrides": {"tracker_secrets": True}}
                }
            }
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(self.adapter.metadata["preset_mode"], "auto")
        self.assertIn("secrets", self.adapter.metadata["preset_rules"])
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": 4,
            "fields": {"preset_mode": "automatic"}
        })
        self.assertEqual(status, 400, body)
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": 4,
            "fields": {"preset_rules": {"bad": {"enabled_overrides": {"not_a_core_module": "yes"}}}}
        })
        self.assertEqual(status, 400, body)

    def test_save_delete_and_readonly_guards(self):
        resolved = self.store.get_resolved_preset("builtin_default")
        status, body = self._post("/api/presets/save", {
            "name": "HTTP User Preset", "preset": resolved, "storage_format": "delta"})
        self.assertEqual(status, 201, body)
        uid = body["result"]["uid"]
        self.assertTrue((self.user_dir / (uid + ".json")).is_file())
        status, body = self._post("/api/presets/delete", {"uid": "builtin_default"})
        self.assertEqual(status, 403, body)
        status, body = self._post("/api/presets/delete", {"uid": uid})
        self.assertEqual(status, 200, body)
        self.assertFalse((self.user_dir / (uid + ".json")).exists())
        status, body = self._post("/api/presets/delete", {"uid": "user_missing_1"})
        self.assertEqual(status, 404, body)

    def test_mix_and_sillytavern_roundtrip(self):
        status, body = self._post("/api/presets/mix", {
            "name": "HTTP Mix",
            "primary_style": "style_atmospheric_magic_realism",
            "secondary_flavors": ["flavor_noir_investigation"],
            "weirdness": "high",
            "model_profile": "local_12b_32b",
            "output_lang_module": "lang_ru",
            "storage_format": "delta",
            "save": True,
        })
        self.assertEqual(status, 201, body)
        uid = body["result"]["uid"]
        with urlopen(self.base + "/api/presets/export?uid=" + uid, timeout=10) as resp:
            st = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(len(st["prompt_order"]), 2)
        self.assertEqual(st["prompt_order"][0]["character_id"], 100000)
        status, body = self._post("/api/presets/import", {
            "preset": st, "name": "HTTP Reimport", "storage_format": "delta"})
        self.assertEqual(status, 201, body)
        reloaded = self.store.get_resolved_preset(body["result"]["uid"])
        order = {x["identifier"]: x["enabled"] for x in reloaded["prompt_order"]}
        self.assertTrue(order["lang_ru"])
        self.assertFalse(order["lang_en"])

    def test_runtime_dry_run_is_read_only_and_auto_switch_can_be_undone(self):
        self.adapter.metadata.update({
            "preset_mode": "auto",
            "preset_uid": "builtin_default",
            "preset_rules": {
                "combat": {
                    "preset_uid": "builtin_action_combat",
                    "match_any": ["draws a sword"],
                    "enabled_overrides": {"engine_action_combat": True},
                }
            },
        })
        before_version = self.adapter.version
        status, body = self._post("/api/presets/dry-run", {
            "branch_uid": "b1",
            "prompt": "The guard draws a sword and blocks the doorway.",
        })
        self.assertEqual(status, 200, body)
        preview = body["dry_run"]
        self.assertEqual(preview["preset_uid"], "builtin_action_combat")
        self.assertEqual(preview["reason"], "auto_tag:combat")
        self.assertIn("engine_action_combat", preview["active_modules"])
        self.assertFalse(preview["mutated_project"])
        self.assertFalse(preview["generation_started"])
        self.assertEqual(self.adapter.version, before_version)
        self.assertNotIn("preset_change_journal", self.adapter.metadata)
        self.assertEqual(self.runtime.calls, [])

        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "The guard draws a sword and blocks the doorway.", "mode": "Novel",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(self.runtime.calls[-1][2].get("preset_uid"), "builtin_action_combat")
        journal = self.adapter.metadata.get("preset_change_journal") or []
        self.assertEqual(len(journal), 1)
        self.assertEqual(journal[0]["old_uid"], "builtin_default")
        self.assertEqual(journal[0]["new_uid"], "builtin_action_combat")
        self.assertEqual(journal[0]["action"], "auto_switch")

        status, body = self._post("/api/presets/undo", {"branch_uid": "b1"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["preset_uid"], "builtin_default")
        self.assertEqual(body["preset_mode"], "manual")
        self.assertEqual(self.adapter.metadata["preset_uid"], "builtin_default")
        self.assertEqual(self.adapter.metadata["preset_mode"], "manual")
        self.assertEqual(self.adapter.metadata["preset_change_journal"][-1]["action"], "undo")

        status, body = self._post("/api/presets/undo", {"branch_uid": "b1"})
        self.assertEqual(status, 400, body)

        # A later automatic switch can be undone only while its rule/binding
        # configuration is unchanged.
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": self.adapter.version,
            "fields": {"preset_mode": "auto"},
        })
        self.assertEqual(status, 200, body)
        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "The guard draws a sword and blocks the doorway.", "mode": "Novel",
        })
        self.assertEqual(status, 200, body)
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": self.adapter.version,
            "fields": {"preset_rules": {
                "combat": {"preset_uid": "builtin_genre_mystery", "match_any": ["ambush"]}
            }},
        })
        self.assertEqual(status, 200, body)
        status, body = self._post("/api/presets/undo", {"branch_uid": "b1"})
        self.assertEqual(status, 400, body)
        self.assertIn("changed", body["error"]["message"].lower())

    def test_generate_binds_preset_and_override_wins(self):
        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "Write a scene", "mode": "Novel",
            "preset_uid": "builtin_genre_mystery",
            "profile_override": {"temperature": 1.1},
        })
        self.assertEqual(status, 200, body)
        kwargs = self.runtime.calls[-1][2]
        self.assertEqual(kwargs.get("preset_uid"), "builtin_genre_mystery")
        self.assertIsNotNone(kwargs.get("core_source"))
        self.assertEqual(kwargs.get("profile_override"), {"temperature": 1.1})
        self.assertIn("temperature", kwargs.get("preset_profile") or {})

    def test_generate_validates_and_forwards_narrative_settings(self):
        settings = {"enabled": True, "style_id": "style_cinematic", "tone_id": "wry",
                    "intensity": 70, "dimensions": {"pacing": 80},
                    "custom_instruction": "Keep paragraphs short."}
        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "Write a scene", "mode": "Novel", "narrative_settings": settings,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(self.runtime.calls[-1][2].get("narrative_settings"), settings)

        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "Write a scene", "mode": "Novel",
            "narrative_settings": {"enabled": True, "style_id": "not_a_style"},
        })
        self.assertEqual(status, 400, body)
        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "Write a scene", "mode": "Novel",
            "narrative_settings": {"enabled": True, "surprise": True},
        })
        self.assertEqual(status, 400, body)
        status, body = self._post("/api/generate", {
            "branch_uid": "b1", "target_uid": "doc-1", "target_type": "freeform",
            "prompt": "Write a scene", "mode": "Novel", "narrative_settings": "nope",
        })
        self.assertEqual(status, 400, body)

    def test_providers_catalog_and_models_routes(self):
        status, body = self._get("/api/providers")
        self.assertEqual(status, 200, body)
        self.assertTrue(body["providers"])
        self.assertIn("active_provider", body)
        blob = json.dumps(body)
        self.assertNotIn("OPENROUTER_API_KEY", blob)
        self.assertNotIn('"api_key":', blob)
        with self.assertRaises(HTTPError) as caught:
            self._get("/api/providers/models?provider_id=nope")
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()
        with self.assertRaises(HTTPError) as caught:
            self._get("/api/providers/models")
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()

    def test_static_module_delivery(self):
        with urlopen(self.base + "/modules/presets.js", timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
        self.assertIn("createPresetsFeature", body)
        self.assertIn("/api/presets/save", body)
        self.assertNotIn(".innerHTML", body)


if __name__ == "__main__":
    unittest.main()

