import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.common import VersionConflict


REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"knowledge.belief": "mutable"},
}


class LedgerCommitAtomicityTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story-1", "chat-1")
        self.adapter.ingest_events("main", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["chr-a"],
            "action": "heard a claim", "outcome": "claim repeated",
            "consequence": "belief formed", "priority": "P1"}], None)

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _valid_record(self):
        return {
            "type": "knowledge", "id": "chr-a", "field": "belief", "scope": "mutable",
            "ref": "E1", "was": "unknown", "now": "The king is immortal",
            "cause": "heard a market rumor", "when": "Day 1, 10:01",
            "certainty": "disproved", "status": "active", "source": "market witness",
            "known_by": ["chr-a"], "visibility": "character", "epistemic_role": "character_belief",
        }

    def _validator_rejected_record(self):
        # author_only/author_knowledge requires user_correction; without it the
        # validator rejects and _stage() quarantines the record.
        return {
            "type": "knowledge", "id": "chr-a", "field": "belief", "scope": "mutable",
            "ref": "E1", "was": "unknown", "now": "bad", "cause": "c", "when": "Day 1, 10:01",
            "certainty": "disproved", "status": "active", "source": "author", "known_by": ["chr-a"],
            "visibility": "author_only", "epistemic_role": "author_knowledge",
        }

    def test_stale_expected_version_does_not_write_orphan_quarantine_rows(self):
        before = self.adapter.db.query("SELECT COUNT(*) AS n FROM quarantine")[0]["n"]
        stale = self.adapter.get_state_version("main") + 99
        with self.assertRaises(VersionConflict):
            self.adapter.commit("main", [self._validator_rejected_record()], "msg-stale", "sw1", stale)
        after = self.adapter.db.query("SELECT COUNT(*) AS n FROM quarantine")[0]["n"]
        self.assertEqual(after, before)

    def test_exception_after_stage_rolls_back_quarantine_rows(self):
        before_q = self.adapter.db.query("SELECT COUNT(*) AS n FROM quarantine")[0]["n"]
        before_ledger = self.adapter.db.query("SELECT COUNT(*) AS n FROM ledger")[0]["n"]
        version = self.adapter.get_state_version("main")

        original_exec = self.adapter.db.exec

        def boom_on_ledger_insert(sql, params=()):
            if isinstance(sql, str) and sql.lstrip().upper().startswith("INSERT INTO LEDGER"):
                raise RuntimeError("forced failure after stage")
            return original_exec(sql, params)

        self.adapter.db.exec = boom_on_ledger_insert
        try:
            with self.assertRaises(RuntimeError):
                self.adapter.commit(
                    "main",
                    [self._validator_rejected_record(), self._valid_record()],
                    "msg-boom",
                    "sw1",
                    version,
                )
        finally:
            self.adapter.db.exec = original_exec

        after_q = self.adapter.db.query("SELECT COUNT(*) AS n FROM quarantine")[0]["n"]
        after_ledger = self.adapter.db.query("SELECT COUNT(*) AS n FROM ledger")[0]["n"]
        # Quarantine row written by _stage() must be rolled back with the transaction.
        self.assertEqual(after_q, before_q)
        self.assertEqual(after_ledger, before_ledger)
        # Branch version must remain unchanged after rollback.
        self.assertEqual(self.adapter.get_state_version("main"), version)


if __name__ == "__main__":
    unittest.main()
