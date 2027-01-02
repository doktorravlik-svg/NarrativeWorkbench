import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter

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


class NarrativeStyleStorageAdapterTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        self.db = self.a.db.conn
        # Minimal project for project metadata updates.
        self.db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                        ("p1", "story-1", "Project", "", "{}", 1, 1))
        # Minimal chapter/scene for object metadata updates.
        self.db.execute("INSERT OR IGNORE INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                        ("book-1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
        self.db.execute("INSERT OR IGNORE INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("ch-1", "book-1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
        self.db.execute("INSERT OR IGNORE INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("sc-1", "ch-1", 1, 0, "Scene", "planned", None, None, None, "{}", 1, 1))
        self.db.execute("INSERT OR IGNORE INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                        ("b1", "sc-1", "ch-1", "0001", "active", 1))
        self.db.commit()

    def tearDown(self):
        self.a.close()

    def _v(self):
        return self.a.get_state_version("b1")

    def test_project_metadata_round_trip_narrative_style(self):
        ns = {"enabled": True, "style_id": "style_cinematic", "genre_id": "noir",
              "tone_id": "tense", "intensity": 70,
              "dimensions": {"pacing": 80}, "custom_instruction": "keep it sharp"}
        self.a.update_project_metadata("b1", {"narrative_style": ns}, self._v())
        h = self.a.get_writing_hierarchy("b1")
        meta = (h.get("project") or {}).get("metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        self.assertEqual(meta.get("narrative_style"), ns)
        # clear
        self.a.update_project_metadata("b1", {"narrative_style": None}, self._v())
        h2 = self.a.get_writing_hierarchy("b1")
        meta2 = (h2.get("project") or {}).get("metadata") or {}
        if isinstance(meta2, str):
            meta2 = json.loads(meta2)
        self.assertNotIn("narrative_style", meta2)

    def test_project_metadata_branch_map(self):
        by_branch = {"b1": {"enabled": True, "style_id": "style_minimal"}}
        self.a.update_project_metadata("b1", {"narrative_style_by_branch": by_branch}, self._v())
        h = self.a.get_writing_hierarchy("b1")
        meta = (h.get("project") or {}).get("metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        self.assertEqual(meta.get("narrative_style_by_branch"), by_branch)

    def test_project_metadata_rejects_invalid_narrative_style(self):
        with self.assertRaises(Exception):
            self.a.update_project_metadata("b1", {"narrative_style": {"bogus": 1}}, self._v())
        with self.assertRaises(Exception):
            self.a.update_project_metadata("b1", {"narrative_style": {"intensity": 999}}, self._v())

    def test_scene_and_chapter_scope_storage(self):
        ns_scene = {"enabled": True, "genre_id": "mystery", "intensity": 40}
        ns_ch = {"enabled": False, "style_id": "style_minimal"}
        self.a.update_writing_narrative_style("b1", "scene", "sc-1", ns_scene, self._v())
        row = self.db.execute("SELECT metadata FROM writing_scenes WHERE scene_uid=?", ("sc-1",)).fetchone()
        self.assertEqual(json.loads(row[0]).get("narrative_style"), ns_scene)
        self.a.update_writing_narrative_style("b1", "chapter", "ch-1", ns_ch, self._v())
        row = self.db.execute("SELECT metadata FROM writing_chapters WHERE chapter_uid=?", ("ch-1",)).fetchone()
        self.assertEqual(json.loads(row[0]).get("narrative_style"), ns_ch)
        # clear
        self.a.update_writing_narrative_style("b1", "scene", "sc-1", None, self._v())
        row = self.db.execute("SELECT metadata FROM writing_scenes WHERE scene_uid=?", ("sc-1",)).fetchone()
        self.assertNotIn("narrative_style", json.loads(row[0]))

    def test_scene_scope_rejects_invalid_shape(self):
        with self.assertRaises(Exception):
            self.a.update_writing_narrative_style("b1", "scene", "sc-1", {"intensity": 999}, self._v())


class NarrativeStyleStorageHttpTests(unittest.TestCase):
    def setUp(self):
        from novelforge_runtime.web import create_server
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute("INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story-1", "Project", "", "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                   ("book-1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?, ?,?)",
                   ("ch-1", "book-1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("sc-1", "ch-1", 1, 0, "Scene", "planned", None, None, None, "{}", 1, 1))
        db.execute("INSERT OR IGNORE INTO writing_scene_placements VALUES(?,?,?,?,?,?)",
                   ("b1", "sc-1", "ch-1", "0001", "active", 1))
        db.commit()
        self.server = create_server(adapter=self.a, runtime=_FakeRuntime(self.a), host="127.0.0.1", port=0)
        import threading
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()

    def _post(self, path, payload):
        req = Request(f"http://127.0.0.1:{self.port}{path}",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_project_metadata_endpoint_accepts_narrative_style(self):
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": v,
            "fields": {"narrative_style": {"enabled": True, "style_id": "style_cinematic", "genre_id": "noir", "intensity": 55}},
        })
        self.assertEqual(status, 200)
        h = self.a.get_writing_hierarchy("b1")
        meta = h["project"]["metadata"] or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        self.assertEqual((meta.get("narrative_style") or {}).get("genre_id"), "noir")

    def test_project_metadata_endpoint_rejects_invalid_narrative_style(self):
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/project/metadata", {
            "branch_uid": "b1", "expected_version": v,
            "fields": {"narrative_style": {"style_id": "not_a_real_style"}},
        })
        self.assertEqual(status, 400)

    def test_writing_save_narrative_style_action(self):
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/writing/save", {
            "branch_uid": "b1", "target_type": "scene", "target_uid": "sc-1",
            "action": "narrative_style", "expected_version": v,
            "narrative_style": {"enabled": True, "tone_id": "ominous", "intensity": 60},
        })
        self.assertEqual(status, 200)
        row = self.a.db.conn.execute("SELECT metadata FROM writing_scenes WHERE scene_uid=?", ("sc-1",)).fetchone()
        self.assertEqual(json.loads(row[0])["narrative_style"]["tone_id"], "ominous")


if __name__ == "__main__":
    unittest.main()
