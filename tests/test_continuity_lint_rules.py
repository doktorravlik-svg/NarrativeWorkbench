import json
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_runtime.declared_continuity_module import lint_branch_ledger


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {"item.owner": "mutable"}}


class ContinuityLintRulesTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _insert_ledger(self, **overrides):
        row = {
            "record_uid": "rec-" + os.urandom(4).hex(),
            "branch_uid": "b1",
            "entity_uid": None,
            "idempotency_key": "b1|character:alice|name|E1",
            "rec_type": "character",
            "field_path": "name",
            "scope": "mutable",
            "ref_event_uid": None,
            "was_value": "",
            "now_value": "Alice",
            "cause": "test",
            "when_day": None,
            "when_clock": None,
            "certainty": "confirmed",
            "assertion_status": "active",
            "lifecycle_state": "active",
            "known_by": "",
            "links": "",
            "source": "test",
            "reveal_condition": "",
            "visibility": "character",
            "epistemic_role": "unspecified",
            "record_version": 1,
            "source_message_uid": None,
            "source_swipe_uid": None,
            "source_revision": 1,
            "source_state_version": 0,
            "content_hash": "h-" + os.urandom(4).hex(),
        }
        row.update(overrides)
        cols = ",".join(row.keys())
        qs = ",".join(["?"] * len(row))
        self.a.db.exec(f"INSERT INTO ledger ({cols}) VALUES ({qs})", tuple(row.values()))
        self.a.db.commit()
        return row

    def _codes(self, result):
        return {f["code"] for f in result.get("findings", [])}

    def test_clean_active_record_has_no_findings(self):
        self._insert_ledger()
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["scope"], "branch_ledger_deterministic")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"]["finding_count"], 0)

    def test_active_lifecycle_with_retracted_assertion_flagged(self):
        self._insert_ledger(assertion_status="retracted", lifecycle_state="active")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_active_lifecycle_with_superseded_assertion_flagged(self):
        self._insert_ledger(assertion_status="superseded", lifecycle_state="active")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_superseded_lifecycle_with_active_assertion_flagged(self):
        self._insert_ledger(assertion_status="active", lifecycle_state="superseded")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_assertion_active_but_lifecycle_not_active", self._codes(result))

    def test_tombstoned_active_assertion_not_flagged_as_contradiction(self):
        # Tombstone is a normal delete lifecycle; not the same as superseded/retracted contradiction.
        self._insert_ledger(assertion_status="active", lifecycle_state="tombstoned")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_assertion_active_but_lifecycle_not_active", self._codes(result))
        self.assertNotIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_disproved_vs_confirmed_same_fact_flagged(self):
        self._insert_ledger(record_uid="rec-a", certainty="confirmed", assertion_status="active", lifecycle_state="active",
                            idempotency_key="b1|secret:s1|content|E1")
        self._insert_ledger(record_uid="rec-b", certainty="disproved", assertion_status="active", lifecycle_state="active",
                            idempotency_key="b1|secret:s1|content|E2", content_hash="h-other")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_disproved_confirmed_conflict", self._codes(result))

    def test_disproved_and_confirmed_different_fields_not_flagged(self):
        self._insert_ledger(record_uid="rec-a", certainty="confirmed", field_path="name",
                            idempotency_key="b1|character:alice|name|E1")
        self._insert_ledger(record_uid="rec-b", certainty="disproved", field_path="age",
                            idempotency_key="b1|character:alice|age|E2", content_hash="h-other")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_disproved_confirmed_conflict", self._codes(result))

    def test_author_knowledge_visibility_mismatch_flagged(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="character")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_author_knowledge_visibility_mismatch", self._codes(result))

    def test_author_knowledge_author_only_not_flagged(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="author_only")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_author_knowledge_visibility_mismatch", self._codes(result))

    def test_lint_is_read_only(self):
        self._insert_ledger(assertion_status="retracted", lifecycle_state="active")
        before = self.a.get_state_version("b1")
        lint_branch_ledger(self.a, "b1", author_access=True)
        after = self.a.get_state_version("b1")
        self.assertEqual(before, after)

    def test_expected_version_mismatch_rejected(self):
        from novelforge_runtime.declared_continuity_module import StaleAnalysisError
        with self.assertRaises(StaleAnalysisError):
            lint_branch_ledger(self.a, "b1", author_access=True, expected_version=999999)

    def test_author_access_required(self):
        with self.assertRaises(PermissionError):
            lint_branch_ledger(self.a, "b1", author_access=False)

    def test_findings_have_contract_fields(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="character")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        finding = result["findings"][0]
        self.assertEqual(finding["code"], "ledger_author_knowledge_visibility_mismatch")
        for key in ("rule_id", "code", "severity", "message", "evidence", "source_refs", "rule_version", "confidence_basis", "limitations"):
            self.assertIn(key, finding)
        self.assertNotIn("now_value", finding["evidence"])
        self.assertNotIn("was_value", finding["evidence"])
        self.assertNotIn("source", finding["evidence"])


if __name__ == "__main__":
    unittest.main()
