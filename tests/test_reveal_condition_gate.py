import json
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.reveal_conditions import (
    RevealConditionValidationError,
    evaluate_reveal_rule,
    validate_reveal_rule,
)


REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {
        "item.owner": "mutable",
        "secret.known_by": "mutable",
        "secret.reveal": "mutable",
        "fact.value": "mutable",
    },
}


class RevealConditionEvaluatorTests(unittest.TestCase):
    def test_fact_exists_true_when_active_record_present(self):
        rule = {"fact": {"type": "item", "id": "key", "field": "owner"}, "exists": True}
        rows = [{"rec_type": "item", "idempotency_key": "b1|item:key|owner|E1|sw1",
                 "field_path": "owner", "now_value": "vault", "lifecycle_state": "active",
                 "assertion_status": "active", "record_version": 1}]
        self.assertTrue(evaluate_reveal_rule(rule, fact_rows=rows))

    def test_fact_equals_false_when_missing_or_wrong_value(self):
        rule = {"fact": {"type": "item", "id": "key", "field": "owner"}, "equals": "vault"}
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=[]))
        rows = [{"rec_type": "item", "idempotency_key": "b1|item:key|owner|E1|sw1",
                 "field_path": "owner", "now_value": "pocket", "lifecycle_state": "active",
                 "assertion_status": "active", "record_version": 1}]
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=rows))

    def test_event_exists_by_seq_and_uid(self):
        by_seq = {"event": {"seq": 2}, "exists": True}
        by_uid = {"event": {"event_uid": "evt-2"}, "exists": True}
        events = [{"event_uid": "evt-2", "seq": 2, "lifecycle_state": "active"}]
        self.assertTrue(evaluate_reveal_rule(by_seq, event_rows=events))
        self.assertTrue(evaluate_reveal_rule(by_uid, event_rows=events))
        self.assertFalse(evaluate_reveal_rule(by_seq, event_rows=[]))

    def test_inactive_or_non_active_assertion_rows_are_ignored(self):
        rule = {"fact": {"type": "secret", "id": "heir", "field": "known_by"}, "exists": True}
        rows = [{"rec_type": "secret", "idempotency_key": "b1|secret:heir|known_by|E1|sw1",
                 "field_path": "known_by", "now_value": "Mira", "lifecycle_state": "active",
                 "assertion_status": "retracted", "record_version": 2}]
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=rows))
        rows[0]["assertion_status"] = "active"
        rows[0]["lifecycle_state"] = "tombstoned"
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=rows))
        events = [{"event_uid": "evt-1", "seq": 1, "lifecycle_state": "tombstoned"}]
        self.assertFalse(evaluate_reveal_rule({"event": {"seq": 1}, "exists": True}, event_rows=events))

    def test_unknown_operator_fails_closed(self):
        bad = {"fact": {"type": "item", "id": "key", "field": "owner"}, "regex": ".*"}
        self.assertFalse(evaluate_reveal_rule(bad, fact_rows=[]))
        with self.assertRaises(RevealConditionValidationError):
            validate_reveal_rule(bad)

    def test_node_limit_fail_closed(self):
        # 65 leaves inside all() => 66 nodes total (root + 65 leaves) > 64
        rule = {"all": [{"fact": {"type": "item", "id": f"k{i}", "field": "owner"}, "exists": True}
                        for i in range(65)]}
        with self.assertRaises(RevealConditionValidationError):
            validate_reveal_rule(rule)
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=[]))

    def test_depth_limit_fail_closed(self):
        rule = {"not": {"not": {"not": {"not": {"not": {"not": {"not": {"not": {"not": {
            "fact": {"type": "item", "id": "k", "field": "owner"}, "exists": True}}}}}}}}}}
        with self.assertRaises(RevealConditionValidationError):
            validate_reveal_rule(rule)
        self.assertFalse(evaluate_reveal_rule(rule, fact_rows=[]))

    def test_all_any_not_composition(self):
        facts = [{"rec_type": "item", "idempotency_key": "b1|item:key|owner|E1|sw1",
                  "field_path": "owner", "now_value": "vault", "lifecycle_state": "active",
                  "assertion_status": "active", "record_version": 1}]
        rule = {"all": [
            {"fact": {"type": "item", "id": "key", "field": "owner"}, "equals": "vault"},
            {"not": {"event": {"seq": 99}, "exists": True}},
        ]}
        self.assertTrue(evaluate_reveal_rule(rule, fact_rows=facts, event_rows=[]))
        rule2 = {"any": [
            {"event": {"seq": 99}, "exists": True},
            {"fact": {"type": "item", "id": "key", "field": "owner"}, "equals": "vault"},
        ]}
        self.assertTrue(evaluate_reveal_rule(rule2, fact_rows=facts, event_rows=[]))


class RevealConditionGateIntegrationTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("main", "story", "chat")
        self.a.create_writing_object("main", "project", "Novel")
        self.a.ingest_events("main", [{"seq": 1, "when": "Day 1, 10:00", "actors": "mira",
            "action": "reads letter", "outcome": "learns clue", "consequence": "secret known",
            "priority": "P1"}], "msg0")
        base = {"id": "heir", "scope": "mutable", "ref": "E0001", "was": "unknown",
                "now": "Mira", "cause": "found", "when": "Day 1, 10:00",
                "certainty": "confirmed", "status": "active"}
        res = self.a.commit("main", [dict(base, type="secret", field="known_by",
                                     known_by=["mira"], source="letter",
                                     reveal_condition="reads letter")],
                      "msg1", "sw1", expected_version=self.a.get_state_version("main"))
        self.assertEqual(res, "committed")
        rows = self.a.db.query("SELECT * FROM ledger WHERE branch_uid=? AND rec_type='secret'", ("main",))
        self.assertEqual(len(rows), 1)
        self.secret = dict(rows[0])

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _set_reveal_rule(self, record_uid, rule, expected_version=None):
        if expected_version is None:
            expected_version = self.a.get_state_version("main")
        return self.a.update_project_metadata("main", {
            "reveal_rules_by_branch": {"main": {record_uid: rule}}
        }, expected_version)

    def test_rule_false_blocks_secret_even_when_acl_allows(self):
        # rule requires event seq 5 which does not exist
        rule = {"event": {"seq": 5}, "exists": True}
        version = self.a.get_state_version("main")
        self._set_reveal_rule(self.secret["record_uid"], rule, version)
        ctx = self.a.build_context("main", "mira", ["mira"], budget=4000)
        ids = {b.get("record_uid") for b in ctx["blocks"]}
        self.assertNotIn(self.secret["record_uid"], ids)
        dropped = {uid: reason for uid, reason in ctx["dropped"]}
        self.assertEqual(dropped.get(self.secret["record_uid"]), "reveal_condition_blocked")

    def test_acl_denies_even_when_rule_true(self):
        # rule is true (event 1 exists), but POV/known_by denies
        rule = {"event": {"seq": 1}, "exists": True}
        version = self.a.get_state_version("main")
        self._set_reveal_rule(self.secret["record_uid"], rule, version)
        # POV is outsider, not in known_by
        ctx = self.a.build_context("main", "outsider", ["outsider"], budget=4000)
        ids = {b.get("record_uid") for b in ctx["blocks"]}
        self.assertNotIn(self.secret["record_uid"], ids)
        dropped = {uid: reason for uid, reason in ctx["dropped"]}
        self.assertEqual(dropped.get(self.secret["record_uid"]), "pov_filtered")

    def test_reveal_transition_false_to_true_after_fact_commit(self):
        rule = {"fact": {"type": "item", "id": "key", "field": "owner"}, "equals": "vault"}
        version = self.a.get_state_version("main")
        self._set_reveal_rule(self.secret["record_uid"], rule, version)

        # Before fact exists: blocked.
        ctx1 = self.a.build_context("main", "mira", ["mira"], budget=4000)
        self.assertNotIn(self.secret["record_uid"], {b.get("record_uid") for b in ctx1["blocks"]})

        # Commit the fact that satisfies reveal rule.
        version = self.a.get_state_version("main")
        res = self.a.commit("main", [{"type": "item", "id": "key", "field": "owner",
                                      "scope": "mutable", "ref": "E0001", "was": "unknown", "now": "vault",
                                      "cause": "found", "when": "Day 1, 10:00", "certainty": "confirmed",
                                      "status": "active"}], "msg2", "sw2", expected_version=version)
        self.assertEqual(res, "committed")

        ctx2 = self.a.build_context("main", "mira", ["mira"], budget=4000)
        self.assertIn(self.secret["record_uid"], {b.get("record_uid") for b in ctx2["blocks"]})

    def test_missing_rule_preserves_existing_behavior(self):
        # no reveal rule set -> same as before
        ctx = self.a.build_context("main", "mira", ["mira"], budget=4000)
        self.assertIn(self.secret["record_uid"], {b.get("record_uid") for b in ctx["blocks"]})

    def test_invalid_rule_in_metadata_is_rejected_by_validation(self):
        version = self.a.get_state_version("main")
        bad = {"fact": {"type": "item", "id": "k", "field": "owner"}, "regex": "x"}
        with self.assertRaises(Exception):
            self._set_reveal_rule(self.secret["record_uid"], bad, version)

    def test_unknown_operator_rule_is_fail_closed_when_present(self):
        # Bypass validation by writing metadata directly (simulates corrupted/legacy data).
        version = self.a.get_state_version("main")
        # set a valid rule first
        self._set_reveal_rule(self.secret["record_uid"], {"event": {"seq": 1}, "exists": True}, version)
        # corrupt it directly in DB
        rows = self.a.db.query("SELECT metadata FROM writing_projects")
        meta = json.loads(rows[0]["metadata"] or "{}")
        meta["reveal_rules_by_branch"]["main"][self.secret["record_uid"]] = {
            "fact": {"type": "item", "id": "k", "field": "owner"}, "regex": ".*"}
        self.a.db.exec("UPDATE writing_projects SET metadata=? WHERE 1=1", (json.dumps(meta),))
        self.a.db.commit()
        ctx = self.a.build_context("main", "mira", ["mira"], budget=4000)
        self.assertNotIn(self.secret["record_uid"], {b.get("record_uid") for b in ctx["blocks"]})


if __name__ == "__main__":
    unittest.main()
