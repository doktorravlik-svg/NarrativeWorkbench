"""HTTP Event actor resolution routes: CAS, audit, staleness and POV filtering."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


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


class EventActorResolutionHttpTests(unittest.TestCase):
    def setUp(self):
        from novelforge_adapter import Adapter
        from novelforge_runtime.web import create_server
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "actor-resolutions.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        self.runtime = _FakeRuntime(self.adapter)
        self.server = create_server(self.adapter, self.runtime, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.adapter.close()
        self.tmp.cleanup()

    def _get(self, path):
        try:
            with urlopen(self.base + path, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def _post(self, path, payload):
        req = Request(self.base + path, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def _entity(self, uid, normalized_name, entity_type="character"):
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES(?,?,?,?)", (uid, "main", entity_type, normalized_name))

    def _ingest_event(self, seq, actors, message_uid):
        mapping = self.adapter.ingest_events("main", [{
            "seq": seq, "when": "Day 1, 10:00", "actors": list(actors),
            "action": "entered the archive", "outcome": "archive found",
            "consequence": "a new lead", "priority": "P2",
        }], message_uid)
        return mapping[seq]

    def _payload(self, **overrides):
        payload = {
            "branch_uid": "main", "event_uid": self.event_uid,
            "actor_ref": "Mira", "entity_uid": "main-mira-a",
            "reason": "Author decided: the older sister", "actor": "author",
            "expected_version": self.adapter.get_state_version("main"),
        }
        payload.update(overrides)
        return payload

    def _target_record(self, ref="E1"):
        version = self.adapter.get_state_version("main")
        self.adapter.commit("main", [{
            "type": "item", "id": "archive-key", "field": "owner", "scope": "mutable",
            "ref": ref, "was": "unknown", "now": "unassigned",
            "cause": "reference record for actor resolution test",
            "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active",
        }], "target-message", "target-swipe", expected_version=version)
        rows = self.adapter.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='main' ORDER BY record_uid")
        self.assertEqual(len(rows), 1)
        return rows[0]["record_uid"]

    def test_set_list_stale_and_validation_over_http(self):
        self.event_uid = self._ingest_event(1, ["Mira"], "main-event")
        self._entity("main-mira-a", "Mira")
        self._entity("main-mira-b", "Mira", entity_type="item")
        status, body = self._get("/api/event-actor-resolutions?branch_uid=main")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["resolutions"], [])
        status, body = self._get("/api/event-actor-resolutions")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "branch_uid is required")
        for overrides, needle in (
                ({"branch_uid": ""}, "branch_uid is required"),
                ({"event_uid": ""}, "event_uid is required"),
                ({"actor_ref": ""}, "actor_ref is required"),
                ({"entity_uid": "  "}, "entity_uid is required"),
                ({"reason": ""}, "reason is required"),
                ({"actor": ""}, "actor is required"),
                ({"reason": "x" * 2001}, "reason exceeds 2000 characters"),
                ({"expected_version": True},
                 "expected_version must be a non-negative integer"),
                ({"expected_version": -1},
                 "expected_version must be a non-negative integer")):
            status, body = self._post("/api/event-actor-resolutions",
                                      self._payload(**overrides))
            self.assertEqual(status, 400, (overrides, body))
            self.assertEqual(body["error"]["message"], needle, overrides)
        status, body = self._post("/api/event-actor-resolutions",
                                  self._payload(event_uid="missing-event"))
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["type"], "NotFoundError")
        status, body = self._post("/api/event-actor-resolutions",
                                  self._payload(actor_ref="Nobody"))
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["message"], "actor_ref is not an actor of this Event")
        status, body = self._post("/api/event-actor-resolutions",
                                  self._payload(entity_uid="missing-entity"))
        self.assertEqual(status, 422, body)
        self.assertEqual(body["error"]["message"], "resolved entity does not exist in this branch")
        status, body = self._post("/api/event-actor-resolutions",
                                  self._payload(expected_version=999))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM event_actor_resolutions")[0]["n"], 0)
        version = self.adapter.get_state_version("main")
        status, body = self._post("/api/event-actor-resolutions", self._payload())
        self.assertEqual(status, 200, body)
        resolution = body["resolution"]
        self.assertEqual(resolution["resolution_revision"], 1)
        self.assertEqual(len(resolution["event_digest"]), 64)
        self.assertEqual(resolution["reason"], "Author decided: the older sister")
        self.assertEqual(resolution["changed_by"], "author")
        self.assertEqual(body["state_version"], version + 1)
        audit = self.adapter.db.query(
            "SELECT resolution_revision,resolved_entity_uid,actor,reason,expected_version,"
            "resulting_version FROM event_actor_resolution_audit "
            "WHERE branch_uid='main' AND event_uid=?", (self.event_uid,))
        self.assertEqual(
            [(row["resolution_revision"], row["resolved_entity_uid"], row["actor"],
              row["reason"], row["expected_version"], row["resulting_version"])
             for row in audit],
            [(1, "main-mira-a", "author", "Author decided: the older sister",
              version, version + 1)])
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.db.exec("UPDATE event_actor_resolution_audit SET reason='changed'")
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&event_uid=" + self.event_uid)
        self.assertEqual(status, 200, body)
        self.assertEqual(len(body["resolutions"]), 1)
        self.assertFalse(body["resolutions"][0]["stale"])
        self.assertTrue(body["resolutions"][0]["applied"])
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&event_uid=missing-event")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["resolutions"], [])
        # Event changed after the decision: reported stale, never silently applied.
        self.adapter.db.exec(
            "UPDATE events SET content_hash=? WHERE event_uid=?", ("f" * 64, self.event_uid))
        self.adapter.db.commit()
        status, body = self._get("/api/event-actor-resolutions?branch_uid=main")
        self.assertEqual(status, 200, body)
        row = body["resolutions"][0]
        self.assertTrue(row["stale"])
        self.assertEqual(row["staleness_reason"], "event_changed")
        self.assertFalse(row["applied"])
        status, body = self._post("/api/event-actor-resolutions",
                                  self._payload(entity_uid="main-mira-b",
                                                reason="Reconfirmed after edit"))
        self.assertEqual(status, 200, body)
        again = body["resolution"]
        self.assertEqual(again["resolution_revision"], 2)
        self.assertNotEqual(again["event_digest"], resolution["event_digest"])
        status, body = self._get("/api/event-actor-resolutions?branch_uid=main")
        self.assertFalse(body["resolutions"][0]["stale"])
        self.assertEqual(body["resolutions"][0]["resolved_entity_uid"], "main-mira-b")

    def test_pov_filter_and_impact_preview_roundtrip_over_http(self):
        visible_event = self._ingest_event(1, ["pov"], "m1")
        hidden_event = self._ingest_event(2, ["Villain"], "m2")
        self._entity("pov-entity", "pov")
        self._entity("resolved-secret-entity", "Villain")
        status, body = self._post("/api/event-actor-resolutions", {
            "branch_uid": "main", "event_uid": visible_event, "actor_ref": "pov",
            "entity_uid": "pov-entity", "reason": "POV actor resolution",
            "actor": "author", "expected_version": self.adapter.get_state_version("main")})
        self.assertEqual(status, 200, body)
        status, body = self._post("/api/event-actor-resolutions", {
            "branch_uid": "main", "event_uid": hidden_event, "actor_ref": "Villain",
            "entity_uid": "resolved-secret-entity", "reason": "Hidden event resolution",
            "actor": "author", "expected_version": self.adapter.get_state_version("main")})
        self.assertEqual(status, 200, body)
        status, body = self._get("/api/event-actor-resolutions?branch_uid=main")
        self.assertEqual(status, 200, body)
        self.assertEqual({row["event_uid"] for row in body["resolutions"]},
                         {visible_event, hidden_event})
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&pov_char=pov&participants=pov")
        self.assertEqual(status, 200, body)
        self.assertEqual([row["event_uid"] for row in body["resolutions"]], [visible_event])
        self.assertNotIn("resolved-secret-entity", json.dumps(body))
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&participants=pov")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"], "participants requires pov_char")
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&pov_char=pov&participants=pov,")
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["message"],
                         "participants must be non-empty comma-separated identifiers")
        self.adapter.acl.pov_mode = "omniscient"
        status, body = self._get(
            "/api/event-actor-resolutions?branch_uid=main&pov_char=pov&participants=pov")
        self.assertEqual(status, 200, body)
        self.assertEqual({row["event_uid"] for row in body["resolutions"]},
                         {visible_event, hidden_event})
        self.adapter.acl.pov_mode = "limited"
        # Cross-domain impact preview reflects the explicit author resolution.
        event_uid = self._ingest_event(3, ["Mira"], "impact-message")
        self._entity("impact-mira-a", "Mira")
        self._entity("impact-mira-b", "Mira", entity_type="item")
        record_uid = self._target_record(ref="E3")
        version = self.adapter.get_state_version("main")
        status, body = self._get(
            "/api/impact/cross-domain?branch_uid=main&record_uid=%s&expected_version=%d"
            % (record_uid, version))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["preview"]["actor_resolution"],
                         [{"actor": "Mira", "status": "ambiguous"}])
        status, body = self._post("/api/event-actor-resolutions", {
            "branch_uid": "main", "event_uid": event_uid, "actor_ref": "Mira",
            "entity_uid": "impact-mira-a", "reason": "Impact preview resolution",
            "actor": "author", "expected_version": version})
        self.assertEqual(status, 200, body)
        status, body = self._get(
            "/api/impact/cross-domain?branch_uid=main&record_uid=%s&expected_version=%d"
            % (record_uid, self.adapter.get_state_version("main")))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["preview"]["actor_resolution"], [{
            "actor": "Mira", "status": "resolved", "entity_uid": "impact-mira-a",
            "resolution_source": "author_explicit"}])
        self.adapter.db.exec(
            "UPDATE events SET content_hash=? WHERE event_uid=?", ("e" * 64, event_uid))
        self.adapter.db.commit()
        status, body = self._get(
            "/api/impact/cross-domain?branch_uid=main&record_uid=%s&expected_version=%d"
            % (record_uid, self.adapter.get_state_version("main")))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["preview"]["actor_resolution"], [{
            "actor": "Mira", "status": "ambiguous", "author_resolution_stale": True}])


if __name__ == "__main__":
    unittest.main()
