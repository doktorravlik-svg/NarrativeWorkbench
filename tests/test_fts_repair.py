import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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


class FtsRepairTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        db = self.a.db.conn
        db.execute(
            "INSERT INTO ledger (record_uid,branch_uid,rec_type,field_path,scope,"
            "assertion_status,lifecycle_state,now_value,known_by,visibility,epistemic_role,"
            "record_version,idempotency_key,cause,certainty,content_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("r1", "b1", "fact", "f1", "mutable", "active", "active",
             "lantern in the fog", "hero", "character", "unspecified", 1,
             "r1", "test", "certain", "hash-1"),
        )
        db.commit()

    def tearDown(self):
        self.a.close()

    def test_inspect_and_repair(self):
        healthy = self.a.inspect_fts_index("b1")
        self.assertTrue(healthy["healthy"])
        self.assertEqual(healthy["fts_narrative"]["index_count"], 1)
        # Simulate index drift by removing the derived FTS row.
        self.a.db.conn.execute("DELETE FROM fts_narrative WHERE branch_uid='b1' AND source_uid='r1'")
        self.a.db.conn.commit()
        broken = self.a.inspect_fts_index("b1")
        self.assertFalse(broken["healthy"])
        self.assertEqual(broken["fts_narrative"]["missing_count"], 1)
        v = self.a.get_state_version("b1")
        repaired = self.a.repair_fts_index("b1", v, "test repair")
        self.assertTrue(repaired["inspect"]["healthy"])
        self.assertEqual(repaired["rebuilt_counts"]["fts_narrative"], 1)


class FtsRepairHttpTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        self.a.db.conn.execute(
            "INSERT INTO ledger (record_uid,branch_uid,rec_type,field_path,scope,"
            "assertion_status,lifecycle_state,now_value,known_by,visibility,epistemic_role,"
            "record_version,idempotency_key,cause,certainty,content_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("r1", "b1", "fact", "f1", "mutable", "active", "active",
             "lantern in the fog", "hero", "character", "unspecified", 1,
             "r1", "test", "certain", "hash-1"),
        )
        self.a.db.conn.commit()
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()

    def _get(self, path):
        with urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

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

    def test_inspect_and_repair_endpoints(self):
        status, body = self._get("/api/search/fts-inspect?branch_uid=b1")
        self.assertEqual(status, 200)
        self.assertTrue(body["inspect"]["healthy"])
        self.a.db.conn.execute("DELETE FROM fts_narrative WHERE branch_uid='b1' AND source_uid='r1'")
        self.a.db.conn.commit()
        status, body = self._get("/api/search/fts-inspect?branch_uid=b1")
        self.assertEqual(status, 200)
        self.assertFalse(body["inspect"]["healthy"])
        v = self.a.get_state_version("b1")
        status, body = self._post("/api/search/fts-repair", {
            "branch_uid": "b1", "expected_version": v, "reason": "test",
        })
        self.assertEqual(status, 200)
        self.assertTrue(body["repair"]["inspect"]["healthy"])

    def test_repair_requires_reason(self):
        status, body = self._post("/api/search/fts-repair", {
            "branch_uid": "b1", "expected_version": 0,
        })
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
