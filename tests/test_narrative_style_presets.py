import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_runtime.narrative_style import NarrativeStylePresetStore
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


class NarrativeStylePresetStoreTests(unittest.TestCase):
    def test_crud_export_import_and_revision(self):
        with tempfile.TemporaryDirectory() as td:
            store = NarrativeStylePresetStore(Path(td) / "narrative_style_presets.json")
            self.assertEqual(store.list_presets(), [])

            created = store.save_preset(
                name="Noir tense",
                settings={"enabled": True, "style_id": "style_cinematic", "genre_id": "noir", "tone_id": "tense", "intensity": 70,
                          "dimensions": {"pacing": 80}, "custom_instruction": "keep it sharp"},
            )
            self.assertEqual(created["name"], "Noir tense")
            self.assertEqual(created["revision"], 1)
            uid = created["uid"]

            listed = store.list_presets()
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["uid"], uid)

            updated = store.save_preset(uid=uid, name="Noir tense v2", settings={"enabled": True, "style_id": "style_cinematic", "intensity": 60}, base_revision=1)
            self.assertEqual(updated["revision"], 2)
            self.assertEqual(updated["name"], "Noir tense v2")

            with self.assertRaises(ValueError):
                store.save_preset(uid=uid, name="Conflict", settings={"enabled": True}, base_revision=1)

            exported = store.export_preset(uid)
            self.assertEqual(exported["format"], "novelforge_narrative_style_preset_v1")
            self.assertEqual(exported["preset"]["uid"], uid)

            # Import into fresh store.
            store2 = NarrativeStylePresetStore(Path(td) / "other.json")
            imported = store2.import_preset(exported)
            self.assertEqual(imported["uid"], uid)
            self.assertEqual(imported["name"], "Noir tense v2")

            with self.assertRaises(ValueError):
                store2.import_preset(exported, overwrite=False)

            imported2 = store2.import_preset(exported, overwrite=True)
            self.assertEqual(imported2["uid"], uid)
            self.assertEqual(imported2["revision"], 2)  # incremented on overwrite

            deleted = store2.delete_preset(uid)
            self.assertEqual(deleted["deleted"], True)
            self.assertEqual(store2.list_presets(), [])

    def test_validation_and_pollution_guard(self):
        with tempfile.TemporaryDirectory() as td:
            store = NarrativeStylePresetStore(Path(td) / "narrative_style_presets.json")
            with self.assertRaises(ValueError):
                store.save_preset(name="", settings={"enabled": True})
            with self.assertRaises(ValueError):
                store.save_preset(name="Bad", settings={"style_id": "not_real"})
            with self.assertRaises(ValueError):
                store.save_preset(name="Bad", settings={"intensity": 999})
            with self.assertRaises(ValueError):
                store.import_preset({"format": "novelforge_narrative_style_preset_v1", "preset": {"name": "X", "settings": {"enabled": True}, "__proto__": {"polluted": True}}})
            with self.assertRaises(ValueError):
                store.import_preset({"format": "wrong", "preset": {}})


class NarrativeStylePresetHttpTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.td.name)
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        # Point the server's preset store at temp dir to avoid touching repo data/.
        self.server._narrative_style_preset_store = NarrativeStylePresetStore(self.data_dir / "narrative_style_presets.json")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()
        self.td.cleanup()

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

    def test_http_crud_export_import(self):
        status, body = self._post("/api/narrative-style-presets/list", {})
        self.assertEqual(status, 200)
        self.assertEqual(body.get("presets"), [])

        status, body = self._post("/api/narrative-style-presets/save", {
            "name": "My preset",
            "settings": {"enabled": True, "genre_id": "mystery", "intensity": 40},
        })
        self.assertEqual(status, 200)
        uid = body["preset"]["uid"]
        self.assertEqual(body["preset"]["revision"], 1)

        status, body = self._post("/api/narrative-style-presets/list", {})
        self.assertEqual(status, 200)
        self.assertEqual(len(body["presets"]), 1)

        status, body = self._post("/api/narrative-style-presets/export", {"uid": uid})
        self.assertEqual(status, 200)
        exported = body["export"]
        self.assertEqual(exported["format"], "novelforge_narrative_style_preset_v1")

        status, body = self._post("/api/narrative-style-presets/delete", {"uid": uid})
        self.assertEqual(status, 200)
        self.assertTrue(body.get("deleted"))

        status, body = self._post("/api/narrative-style-presets/import", {"payload": exported, "overwrite": False})
        self.assertEqual(status, 200)
        self.assertEqual(body["preset"]["uid"], uid)

        status, body = self._post("/api/narrative-style-presets/import", {"payload": exported, "overwrite": False})
        self.assertEqual(status, 400)

    def test_http_rejects_invalid_settings(self):
        status, body = self._post("/api/narrative-style-presets/save", {
            "name": "Bad",
            "settings": {"style_id": "nope"},
        })
        self.assertEqual(status, 400)


class NarrativeStylePreviewHttpTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.td.name)
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()
        self.td.cleanup()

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

    def test_preview_returns_guidance_conflicts_and_mapping(self):
        status, body = self._post("/api/narrative-style/preview", {
            "settings": {"enabled": True, "style_id": "style_camera_objective", "genre_id": "mystery", "intensity": 60,
                         "dimensions": {"internal_thought": 90}},
            "mode": "novel",
            "pov_char": "Alice",
        })
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertTrue(preview.get("guidance_text"))
        self.assertGreater(int(preview.get("estimated_tokens_approx") or 0), 0)
        codes = {c.get("code") for c in (preview.get("conflicts") or [])}
        self.assertIn("camera_vs_internal_thought", codes)
        self.assertEqual(preview.get("priority_order")[0], "canon_acl_output_contract")
        self.assertEqual((preview.get("mapping") or {}).get("genre", {}).get("recommended", [None])[0], "continuity")
        self.assertEqual((preview.get("mapping") or {}).get("advisory"), True)

    def test_preview_empty_settings(self):
        status, body = self._post("/api/narrative-style/preview", {"settings": {}})
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertEqual(preview.get("guidance_text"), "")
        self.assertEqual(preview.get("estimated_tokens_approx"), 0)


if __name__ == "__main__":
    unittest.main()
