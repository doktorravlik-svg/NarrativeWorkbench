"""Negative cross-domain impact fixtures for exact, branch-local actor resolution."""
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter import Adapter

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class LedgerActorResolutionNegativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "actor-resolution.db"), REGISTRY)
        self.adapter.ensure_branch("main", "story-main", "chat-main")
        self.adapter.ensure_branch("other", "story-other", "chat-other")
        self.adapter.ingest_events("main", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["Mira"],
            "action": "entered the archive", "outcome": "archive found",
            "consequence": "a new lead", "priority": "P2",
        }], "main-event")
        self.adapter.ingest_events("other", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["Mira"],
            "action": "entered elsewhere", "outcome": "unknown",
            "consequence": "none", "priority": "P2",
        }], "other-event")

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def _entity(self, uid, branch, normalized_name):
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES(?,?,?,?)", (uid, branch, "character", normalized_name))

    def _target_record(self):
        version = self.adapter.get_state_version("main")
        self.adapter.commit("main", [{
            "type": "item", "id": "archive-key", "field": "owner", "scope": "mutable",
            "ref": "E1", "was": "unknown", "now": "unassigned",
            "cause": "reference record for actor graph test",
            "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active",
        }], "target-message", "target-swipe", expected_version=version)
        rows = self.adapter.db.query("SELECT record_uid FROM ledger WHERE branch_uid='main' ORDER BY record_uid")
        self.assertEqual(len(rows), 1)
        return rows[0]["record_uid"]

    def _actor_status(self):
        record_uid = self._target_record()
        result = self.adapter.preview_cross_domain_impact(
            "main", record_uid,
            self.adapter.get_state_version("main"))
        return result["actor_resolution"]

    def test_actor_existing_only_in_another_branch_is_unresolved(self):
        self._entity("other-mira", "other", "Mira")
        matches = self._actor_status()
        self.assertEqual(matches, [{"actor": "Mira", "status": "unresolved"}])

    def test_duplicate_normalized_names_are_reported_ambiguous_not_guessed(self):
        self._entity("main-mira-a", "main", "Mira")
        self._entity("main-mira-b", "main", "Mira")
        matches = self._actor_status()
        self.assertEqual(matches, [{"actor": "Mira", "status": "ambiguous"}])

    def test_unique_exact_normalized_name_resolves_inside_branch(self):
        self._entity("main-mira", "main", "Mira")
        matches = self._actor_status()
        self.assertEqual(matches, [{
            "actor": "Mira", "status": "resolved", "entity_uid": "main-mira"
        }])


if __name__ == "__main__":
    unittest.main()
