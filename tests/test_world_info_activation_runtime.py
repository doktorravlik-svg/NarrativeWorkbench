"""4B: World Info deterministic turn semantics, recursion and dry-run HTTP."""
import hashlib
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_adapter.world_info import (
    dry_run_world_info, select_world_info_entries, world_info_source_digest,
)
from novelforge_runtime.web import create_server
from novelforge_runtime.worldinfo import normalize_world_info

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


def _by_uid(decisions):
    return {d["uid"]: d for d in decisions}


class TurnSemanticsTests(unittest.TestCase):
    def test_policy_digest_covers_keys_and_turn_metadata(self):
        from novelforge_adapter.world_info import authorize_world_info_entry
        class ACL:
            def can_inject(self, record, pov, participants):
                return True, None
            def can_narrate(self, record, pov):
                return True
        entry = {"uid": 1, "content": "Lore", "key": ["alpha"], "sticky": 0}
        entry["host_revision"] = 1
        entry["source_policy"] = {
            "source_uid": 1, "source_hash": world_info_source_digest(entry),
            "policy_revision": 1, "host_revision": "1",
            "visibility": "character", "epistemic_role": "world_fact",
            "known_by": [],
        }
        self.assertTrue(authorize_world_info_entry(entry, ACL(), "pov"))
        entry["sticky"] = 3
        self.assertNotEqual(world_info_source_digest(entry),
                            entry["source_policy"]["source_hash"])
        self.assertFalse(authorize_world_info_entry(entry, ACL(), "pov"))

    def test_probability_is_deterministic_per_seed_and_uid(self):
        book = {"entries": [{
            "uid": 7, "constant": True, "content": "rare lore",
            "useProbability": True, "probability": 50,
        }]}
        seed = "branch:message:swipe:1:4"
        expected_roll = int.from_bytes(
            hashlib.sha256(("%s|7" % seed).encode("utf-8")).digest()[:4], "big") % 100
        turn = {"identity": seed, "ordinal": 4, "history": {}}
        first = dry_run_world_info(book, [], state_snapshot={"turn": turn})[0]
        second = dry_run_world_info(book, [], state_snapshot={"turn": turn})[0]
        self.assertEqual(first, second)
        if expected_roll < 50:
            self.assertTrue(first["activated"])
            self.assertEqual(first["reason"], "constant")
        else:
            self.assertFalse(first["activated"])
            self.assertEqual(first["reason"], "probability_roll")
        # probability=0 always rolls out when a turn seed is supplied
        book["entries"][0]["probability"] = 0
        failed = dry_run_world_info(book, [], state_snapshot={"turn": turn})[0]
        self.assertFalse(failed["activated"])
        self.assertEqual(failed["reason"], "probability_roll")

    def test_delay_blocks_early_turns(self):
        book = {"entries": [{"uid": 1, "key": ["trigger"], "content": "lore", "delay": 2}]}
        early = dry_run_world_info(book, ["trigger"], state_snapshot={
            "turn": {"ordinal": 1, "identity": "t1", "history": {}}})[0]
        self.assertFalse(early["activated"])
        self.assertEqual(early["reason"], "delayed")
        ready = dry_run_world_info(book, ["trigger"], state_snapshot={
            "turn": {"ordinal": 2, "identity": "t2", "history": {}}})[0]
        self.assertTrue(ready["activated"])

    def test_sticky_and_cooldown_use_last_activation_ordinal(self):
        book = {"entries": [{
            "uid": 3, "key": ["trigger"], "content": "lore",
            "sticky": 2, "cooldown": 3,
        }]}
        sticky = dry_run_world_info(book, [], state_snapshot={
            "turn": {"ordinal": 6, "identity": "t6", "history": {"3": 5}}})[0]
        self.assertTrue(sticky["activated"])
        self.assertEqual(sticky["reason"], "sticky_active")
        self.assertEqual(sticky["content"], "lore")
        cooldown = dry_run_world_info(book, ["trigger"], state_snapshot={
            "turn": {"ordinal": 8, "identity": "t8", "history": {"3": 5}}})[0]
        self.assertFalse(cooldown["activated"])
        self.assertEqual(cooldown["reason"], "cooldown")
        after = dry_run_world_info(book, ["trigger"], state_snapshot={
            "turn": {"ordinal": 11, "identity": "t11", "history": {"3": 5}}})[0]
        self.assertTrue(after["activated"])
        self.assertEqual(after["reason"], "keyword_match")

    def test_no_turn_descriptor_keeps_legacy_reasons(self):
        book = {"entries": [{"uid": 1, "key": ["x"], "content": "lore", "delay": 5}]}
        decision = dry_run_world_info(book, ["x"])[0]
        self.assertTrue(decision["activated"])
        self.assertEqual(decision["reason"], "keyword_match")


class RecursionTests(unittest.TestCase):
    def test_recursive_scanning_activates_dependent_entry_bounded(self):
        book = {
            "recursiveScanning": True,
            "entries": [
                {"uid": 1, "constant": True, "content": "mentions secondkey"},
                {"uid": 2, "key": ["secondkey"], "content": "second lore"},
            ],
        }
        decisions = _by_uid(dry_run_world_info(book, []))
        self.assertTrue(decisions[1]["activated"])
        self.assertTrue(decisions[2]["activated"])
        self.assertEqual(decisions[2]["reason"], "recursion_match")

    def test_prevent_recursion_stops_dependent_activation(self):
        book = {
            "recursiveScanning": True,
            "entries": [
                {"uid": 1, "constant": True, "content": "mentions secondkey",
                 "preventRecursion": True},
                {"uid": 2, "key": ["secondkey"], "content": "second lore"},
            ],
        }
        decisions = _by_uid(dry_run_world_info(book, []))
        self.assertFalse(decisions[2]["activated"])

    def test_recursion_depth_cap_reports_reason_and_terminates_cycles(self):
        book = {
            "recursiveScanning": True, "recursionDepth": 1,
            "entries": [
                {"uid": 1, "constant": True, "content": "a t2"},
                {"uid": 2, "key": ["t2"], "content": "b t3"},
                {"uid": 3, "key": ["t3"], "content": "c t4"},
            ],
        }
        decisions = _by_uid(dry_run_world_info(book, []))
        self.assertTrue(decisions[1]["activated"])
        self.assertTrue(decisions[2]["activated"])
        self.assertFalse(decisions[3]["activated"])
        self.assertEqual(decisions[3]["reason"], "recursion_cap")

    def test_cycle_without_cap_progress_selection_terminates(self):
        book = {
            "recursiveScanning": True,
            "entries": [
                {"uid": 1, "key": ["a"], "content": "b"},
                {"uid": 2, "key": ["b"], "content": "a"},
            ],
        }
        selected = select_world_info_entries(book, ["a"])
        self.assertEqual([x["uid"] for x in selected], [1, 2])


class _FakeRuntime:
    def __init__(self, adapter):
        self.adapter = adapter
        self.client = None
        self.model = "mock-model"
        self.profile = {}
        self.profile_name = "default"
        self.system_prompt_lang = "en"

    def cancel_generation(self, request_uid):
        return False


class WorldInfoDryRunHttpTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("b1", "story-1", "chat-1")
        self.a.db.conn.execute(
            "INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
            ("p1", "story-1", "Project", "", "{}", 1, 1))
        self.a.db.conn.commit()
        self.book = normalize_world_info({"entries": [
            {"uid": 1, "constant": True, "content": "Secret visible lore."},
            {"uid": 2, "key": ["trigger"], "content": "Unclassified lore."},
        ]})
        self.a.update_project_metadata(
            "b1", {"world_info": self.book}, self.a.get_state_version("b1"))
        entry = self.book["entries"][0]
        self.a.set_world_info_entry_policy(
            "b1", 1, visibility="character", epistemic_role="world_fact",
            known_by=[], expected_version=self.a.get_state_version("b1"),
            expected_revision=0,
            expected_source_hash=world_info_source_digest(entry), reason="test")
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()

    def _post(self, payload):
        req = Request(
            f"http://127.0.0.1:{self.port}/api/world-info",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_dry_run_shows_reasons_and_hides_unauthorized_content(self):
        status, body = self._post({
            "branch_uid": "b1", "action": "dry_run", "scan_texts": ["trigger"],
            "pov_char": "Alice",
            "turn": {"ordinal": 0, "identity": "b1:m:s:1:0", "history": {}},
        })
        self.assertEqual(status, 200)
        entries = {e["uid"]: e for e in body["dry_run"]["entries"]}
        self.assertTrue(entries[1]["authorized"])
        self.assertTrue(entries[1]["activated"])
        self.assertEqual(entries[1]["content"], "Secret visible lore.")
        self.assertFalse(entries[2]["authorized"])
        self.assertEqual(entries[2]["reason"], "source_policy_denied")
        self.assertEqual(entries[2]["content"], "")

    def test_dry_run_accepts_turn_and_state_snapshot_for_state_condition(self):
        book = json.loads(json.dumps(self.book))
        book["entries"].append({
            "uid": 3, "key": ["forest"], "content": "Forest lore.",
            "state_condition": {"op": "eq", "path": "scene.location", "value": "forest"},
        })
        self.a.update_project_metadata("b1", {"world_info": book}, self.a.get_state_version("b1"))
        # Classify uid 3 so dry-run can authorize it for pov_char Alice.
        status, body = self._get("/api/world-info?branch_uid=b1")
        self.assertEqual(status, 200)
        entries = {item["uid"]: item for item in body["policy_entries"]}
        target = entries[3]
        self.assertTrue(target["has_state_condition"])
        status, classified = self._post({
            "branch_uid": "b1", "action": "classify", "uid": 3,
            "visibility": "character", "epistemic_role": "world_fact",
            "known_by": [],
            "expected_version": body["state_version"],
            "expected_revision": target["policy_revision"],
            "expected_source_hash": target["source_hash"],
            "reason": "test classify state-condition entry",
        })
        self.assertEqual(status, 200)
        # Matching state.
        status, body = self._post({
            "branch_uid": "b1", "action": "dry_run", "scan_texts": ["forest"],
            "pov_char": "Alice",
            "state_snapshot": {"scene": {"location": "forest"}},
            "turn": {"ordinal": 5, "identity": "b1:m:s:1:5", "history": {}},
        })
        self.assertEqual(status, 200)
        entries = {e["uid"]: e for e in body["dry_run"]["entries"]}
        self.assertTrue(entries[3]["authorized"])
        self.assertTrue(entries[3]["activated"])
        self.assertEqual(entries[3]["reason"], "keyword_match")
        # Non-matching state.
        status, body = self._post({
            "branch_uid": "b1", "action": "dry_run", "scan_texts": ["forest"],
            "pov_char": "Alice",
            "state_snapshot": {"scene": {"location": "castle"}},
            "turn": {"ordinal": 5, "identity": "b1:m:s:1:5", "history": {}},
        })
        self.assertEqual(status, 200)
        entries = {e["uid"]: e for e in body["dry_run"]["entries"]}
        self.assertTrue(entries[3]["authorized"])
        self.assertFalse(entries[3]["activated"])
        self.assertEqual(entries[3]["reason"], "state_condition_false_or_invalid")

    def test_dry_run_rejects_bad_scan_texts(self):
        status, body = self._post({
            "branch_uid": "b1", "action": "dry_run", "scan_texts": "not-a-list",
        })
        self.assertEqual(status, 400)

    def _get(self, path):
        with urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_get_exposes_policy_entries_with_digest_and_state_version(self):
        status, body = self._get("/api/world-info?branch_uid=b1")
        self.assertEqual(status, 200)
        self.assertIsInstance(body["state_version"], int)
        entries = {item["uid"]: item for item in body["policy_entries"]}
        self.assertEqual(set(entries), {1, 2})
        self.assertTrue(entries[1]["policy_valid"])
        self.assertEqual(entries[1]["source_policy"]["visibility"], "character")
        self.assertEqual(entries[1]["policy_revision"], 1)
        self.assertFalse(entries[2]["policy_valid"])
        self.assertIsNone(entries[2]["source_policy"])
        stored = {item["uid"]: item for item in body["world_info"]["entries"]}
        for uid, item in entries.items():
            self.assertEqual(item["source_hash"], world_info_source_digest(stored[uid]))
            self.assertRegex(item["source_hash"], r"^[0-9a-f]{64}$")
            # Additive activation metadata (4B wiring): UI can display it without
            # loading raw world_info content.
            for field in ("sticky", "cooldown", "delay", "probability", "useProbability",
                          "selective", "selectiveLogic", "excludeRecursion", "preventRecursion",
                          "delayUntilRecursion", "depth", "caseSensitive", "matchWholeWords",
                          "has_state_condition"):
                self.assertIn(field, item)
            self.assertIsNone(item["state_condition"])

    def test_classify_and_unclassify_http_roundtrip_uses_cas(self):
        status, body = self._get("/api/world-info?branch_uid=b1")
        entries = {item["uid"]: item for item in body["policy_entries"]}
        target = entries[2]
        classify_payload = {
            "branch_uid": "b1", "action": "classify", "uid": 2,
            "visibility": "character", "epistemic_role": "character_belief",
            "known_by": ["Alice"],
            "expected_version": body["state_version"],
            "expected_revision": target["policy_revision"],
            "expected_source_hash": target["source_hash"],
            "reason": "UI classification",
        }
        status, classified = self._post(classify_payload)
        self.assertEqual(status, 200)
        self.assertEqual(classified["policy_revision"], 1)
        self.assertEqual(classified["state_version"], body["state_version"] + 1)
        self.assertEqual(classified["host_revision"], target["host_revision"] + 1)
        # Stale CAS must conflict rather than overwrite.
        status, conflict = self._post(classify_payload)
        self.assertEqual(status, 409)
        self.assertEqual(conflict["error"]["type"], "VersionConflict")
        # Reload and clear the classification; host revision advances.
        status, fresh = self._get("/api/world-info?branch_uid=b1")
        cleared_entry = {item["uid"]: item for item in fresh["policy_entries"]}[2]
        self.assertTrue(cleared_entry["policy_valid"])
        status, cleared = self._post({
            "branch_uid": "b1", "action": "unclassify", "uid": 2,
            "expected_version": fresh["state_version"],
            "expected_revision": cleared_entry["policy_revision"],
            "expected_source_hash": cleared_entry["source_hash"],
            "reason": "UI clear",
        })
        self.assertEqual(status, 200)
        self.assertEqual(cleared["policy_revision"], cleared_entry["policy_revision"] + 1)
        self.assertEqual(cleared["host_revision"], target["host_revision"] + 2)
        status, after = self._get("/api/world-info?branch_uid=b1")
        after_entry = {item["uid"]: item for item in after["policy_entries"]}[2]
        self.assertIsNone(after_entry["source_policy"])
        self.assertFalse(after_entry["policy_valid"])
        self.assertEqual(after_entry["host_revision"], cleared["host_revision"])
        self.assertEqual(after_entry["policy_revision"], 0)


if __name__ == "__main__":
    unittest.main()
