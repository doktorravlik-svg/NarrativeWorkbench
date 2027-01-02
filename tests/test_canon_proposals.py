import os
import sqlite3
import tempfile
import threading
import traceback
import unittest


from novelforge_adapter import Adapter, StorageError, VersionConflict

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class CanonProposalTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("branch-a", "story-a", "chat-a")
        self.adapter.ingest_events("branch-a", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["chr_a"],
            "action": "found a key", "outcome": "key found",
            "consequence": "key is with hero", "priority": "P1",
        }], None)
        self.doc = self.adapter.create_freeform_document("branch-a", title="Novel")
        record = {"type": "item", "id": "key_a", "field": "owner", "scope": "mutable",
                  "ref": "E1", "was": "nobody", "now": "chr_a", "cause": "hero picked up key",
                  "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active"}
        version = self.adapter.get_state_version("branch-a")
        self.draft = self.adapter.create_freeform_draft(
            "branch-a", self.doc["document_uid"], "The hero picked up the key.", version,
            metadata={"proposed_state": [record]})

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def test_explicit_proposal_review_and_apply(self):
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        self.assertEqual(created["count"], 1)
        proposal_uid = created["created"][0]
        proposal = self.adapter.list_canon_proposals("branch-a", status="pending")[0]
        self.assertEqual(proposal["proposed_record"]["id"], "key_a")
        version = self.adapter.get_state_version("branch-a")
        approved = self.adapter.review_canon_proposal(
            "branch-a", proposal_uid, "approved", version, reason="Reviewed by author")
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(self.adapter.db.query("SELECT COUNT(*) AS n FROM ledger")[0]["n"], 0)
        version = self.adapter.get_state_version("branch-a")
        applied = self.adapter.apply_canon_proposal(
            "branch-a", proposal_uid, version, reason="Add confirmed key ownership")
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(self.adapter.db.query("SELECT COUNT(*) AS n FROM ledger")[0]["n"], 1)
        self.assertEqual(self.adapter.list_canon_proposals("branch-a", status="applied")[0]["applied_record_uid"],
                         applied["record_uid"])
        actions = [x["action"] for x in self.adapter.db.query(
            "SELECT action FROM writing_canon_proposal_audit WHERE proposal_uid=? ORDER BY created_at,audit_uid",
            (proposal_uid,))]
        self.assertEqual(set(actions), {"created", "approved", "applied"})

    def _create_approved_proposal(self):
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        proposal_uid = created["created"][0]
        version = self.adapter.get_state_version("branch-a")
        self.adapter.review_canon_proposal(
            "branch-a", proposal_uid, "approved", version, reason="Ready for atomic apply")
        return proposal_uid, self.adapter.get_state_version("branch-a")

    def test_apply_failure_rolls_back_ledger_and_proposal_finalization(self):
        proposal_uid, version = self._create_approved_proposal()
        original_exec = self.adapter.db.exec
        injected = {"raised": False, "in_transaction": None, "version_at_failure": None, "ledger_count_at_failure": None, "trace": []}

        def fail_proposal_audit(sql, params=()):
            before = self.adapter.db.conn.execute(
                "SELECT state_version FROM branches WHERE branch_uid='branch-a'").fetchone()[0]
            if ("INSERT INTO writing_canon_proposal_audit" in sql
                    and not injected["raised"]):
                injected["raised"] = True
                injected["in_transaction"] = self.adapter.db.conn.in_transaction
                injected["version_at_failure"] = before
                injected["ledger_count_at_failure"] = self.adapter.db.conn.execute(
                    "SELECT COUNT(*) FROM ledger WHERE branch_uid='branch-a'").fetchone()[0]
                raise sqlite3.OperationalError("injected proposal audit failure")
            result = original_exec(sql, params)
            after = self.adapter.db.conn.execute(
                "SELECT state_version FROM branches WHERE branch_uid='branch-a'").fetchone()[0]
            if before != after:
                injected["trace"].append((sql[:140], before, after, self.adapter.db.conn.in_transaction, traceback.format_stack(limit=8)))
            return result

        self.adapter.db.exec = fail_proposal_audit
        try:
            with self.assertRaises(sqlite3.OperationalError):
                self.adapter.apply_canon_proposal("branch-a", proposal_uid, version)
        finally:
            self.adapter.db.exec = original_exec

        self.assertTrue(injected["raised"])
        self.assertTrue(injected["in_transaction"], "proposal audit must fail inside the Ledger transaction")
        self.assertEqual(injected["version_at_failure"], version, "branch version changed before audit insert: %r" % (injected["trace"],))
        self.assertEqual(injected["ledger_count_at_failure"], 1, "staged Ledger row should exist only inside the open transaction")
        self.assertFalse(self.adapter.db.conn.in_transaction, "failed apply must leave no open transaction")
        self.assertEqual(self.adapter.get_state_version("branch-a"), version)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='branch-a'")[0]["n"], 0)
        self.assertEqual(self.adapter.list_canon_proposals(
            "branch-a", status="approved")[0]["proposal_uid"], proposal_uid)
        self.assertEqual([x["action"] for x in self.adapter.db.query(
            "SELECT action FROM writing_canon_proposal_audit WHERE proposal_uid=?",
            (proposal_uid,))].count("applied"), 0)

    def test_apply_is_serialized_across_independent_adapter_connections(self):
        proposal_uid, version = self._create_approved_proposal()
        other = Adapter(self.path, REGISTRY)
        barrier = threading.Barrier(2)
        outcomes = []
        lock = threading.Lock()

        def apply(adapter):
            barrier.wait()
            try:
                result = adapter.apply_canon_proposal("branch-a", proposal_uid, version)
                value = ("applied", result["record_uid"])
            except VersionConflict:
                value = ("conflict", None)
            with lock:
                outcomes.append(value)

        threads = [
            threading.Thread(target=apply, args=(self.adapter,)),
            threading.Thread(target=apply, args=(other,)),
        ]
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
        finally:
            other.close()

        self.assertEqual(sorted(x[0] for x in outcomes), ["applied", "conflict"])
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='branch-a'")[0]["n"], 1)
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_canon_proposal_audit "
            "WHERE proposal_uid=? AND action='applied'", (proposal_uid,))[0]["n"], 1)
        self.assertEqual(self.adapter.list_canon_proposals(
            "branch-a", status="applied")[0]["proposal_uid"], proposal_uid)

    def test_rejected_proposal_cannot_be_applied(self):
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        proposal_uid = created["created"][0]
        version = self.adapter.get_state_version("branch-a")
        self.adapter.review_canon_proposal("branch-a", proposal_uid, "rejected", version, reason="Not canon")
        with self.assertRaises(StorageError):
            self.adapter.apply_canon_proposal(
                "branch-a", proposal_uid, self.adapter.get_state_version("branch-a"))

    def test_candidate_extraction_is_idempotent(self):
        version = self.adapter.get_state_version("branch-a")
        first = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        version = self.adapter.get_state_version("branch-a")
        second = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        self.assertEqual(first["created"], second["created"])
        self.assertEqual(self.adapter.db.query("SELECT COUNT(*) AS n FROM writing_canon_proposals")[0]["n"], 1)



class LedgerPolicyProposalTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("branch-a", "story-a", "chat-a")
        self.adapter.ingest_events("branch-a", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["chr_a"],
            "action": "found a key", "outcome": "key found",
            "consequence": "key is with hero", "priority": "P1",
        }], None)
        self.doc = self.adapter.create_freeform_document("branch-a", title="Novel")
        record = {"type": "item", "id": "key_a", "field": "owner", "scope": "mutable",
                  "ref": "E1", "was": "nobody", "now": "chr_a", "cause": "hero picked up key",
                  "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active"}
        version = self.adapter.get_state_version("branch-a")
        self.draft = self.adapter.create_freeform_draft(
            "branch-a", self.doc["document_uid"], "The hero picked up the key.", version,
            metadata={"proposed_state": [record]})
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_canon_proposals_from_candidate(
            "branch-a", "freeform", self.doc["document_uid"], self.draft["draft_uid"], version)
        self.proposal_uid = created["created"][0]
        version = self.adapter.get_state_version("branch-a")
        self.adapter.review_canon_proposal("branch-a", self.proposal_uid, "approved", version, reason="ok")
        version = self.adapter.get_state_version("branch-a")
        applied = self.adapter.apply_canon_proposal("branch-a", self.proposal_uid, version, reason="apply")
        self.record_uid = applied["record_uid"]

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _policy_draft(self):
        version = self.adapter.get_state_version("branch-a")
        return self.adapter.create_freeform_draft(
            "branch-a", self.doc["document_uid"], "Policy edit source.", version,
            parent_draft_uid=self.draft["draft_uid"], reason="policy source")

    def test_author_knowledge_policy_requires_explicit_user_correction(self):
        policy_draft = self._policy_draft()
        version = self.adapter.get_state_version("branch-a")
        with self.assertRaises(StorageError):
            self.adapter.create_ledger_policy_proposal(
                "branch-a", "freeform", self.doc["document_uid"], policy_draft["draft_uid"],
                self.record_uid, "author_only", "author_knowledge", version,
                known_by=[], actor="user", rationale="hide", user_correction=False)

    def test_author_knowledge_policy_apply_requires_explicit_user_correction(self):
        policy_draft = self._policy_draft()
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_ledger_policy_proposal(
            "branch-a", "freeform", self.doc["document_uid"], policy_draft["draft_uid"],
            self.record_uid, "author_only", "author_knowledge", version,
            known_by=[], actor="user", rationale="hide", user_correction=True)
        proposal_uid = created["created"][0]
        version = self.adapter.get_state_version("branch-a")
        self.adapter.review_canon_proposal("branch-a", proposal_uid, "approved", version, reason="ok")
        version = self.adapter.get_state_version("branch-a")
        with self.assertRaises(StorageError):
            self.adapter.apply_canon_proposal(
                "branch-a", proposal_uid, version, reason="apply", user_correction=False)
        # still approved, can apply with explicit correction
        version = self.adapter.get_state_version("branch-a")
        applied = self.adapter.apply_canon_proposal(
            "branch-a", proposal_uid, version, reason="apply", user_correction=True)
        self.assertEqual(applied["status"], "applied")
        row = self.adapter.db.query(
            "SELECT visibility,epistemic_role,record_version FROM ledger WHERE record_uid=?",
            (self.record_uid,))[0]
        self.assertEqual(row["visibility"], "author_only")
        self.assertEqual(row["epistemic_role"], "author_knowledge")
        self.assertEqual(int(row["record_version"]), 2)

    def test_policy_pair_and_known_by_rules_fail_closed(self):
        policy_draft = self._policy_draft()
        version = self.adapter.get_state_version("branch-a")
        # pair mismatch
        with self.assertRaises(StorageError):
            self.adapter.create_ledger_policy_proposal(
                "branch-a", "freeform", self.doc["document_uid"], policy_draft["draft_uid"],
                self.record_uid, "author_only", "world_fact", version,
                known_by=[], actor="user", rationale="bad pair", user_correction=True)
        # rumor requires known_by and restricted type; item is not restricted
        policy_draft2 = self._policy_draft()
        version = self.adapter.get_state_version("branch-a")
        with self.assertRaises(StorageError):
            self.adapter.create_ledger_policy_proposal(
                "branch-a", "freeform", self.doc["document_uid"], policy_draft2["draft_uid"],
                self.record_uid, "character", "rumor", version,
                known_by=["chr_a"], actor="user", rationale="bad type", user_correction=False)

    def test_world_fact_policy_update_applies_without_user_correction(self):
        policy_draft = self._policy_draft()
        version = self.adapter.get_state_version("branch-a")
        created = self.adapter.create_ledger_policy_proposal(
            "branch-a", "freeform", self.doc["document_uid"], policy_draft["draft_uid"],
            self.record_uid, "character", "world_fact", version,
            known_by=[], actor="user", rationale="classify as world fact", user_correction=False)
        proposal_uid = created["created"][0]
        version = self.adapter.get_state_version("branch-a")
        self.adapter.review_canon_proposal("branch-a", proposal_uid, "approved", version, reason="ok")
        version = self.adapter.get_state_version("branch-a")
        applied = self.adapter.apply_canon_proposal("branch-a", proposal_uid, version, reason="apply")
        self.assertEqual(applied["ledger_result"], "policy_updated")
        row = self.adapter.db.query(
            "SELECT visibility,epistemic_role,record_version FROM ledger WHERE record_uid=?",
            (self.record_uid,))[0]
        self.assertEqual(row["visibility"], "character")
        self.assertEqual(row["epistemic_role"], "world_fact")
        self.assertEqual(int(row["record_version"]), 2)

    def test_list_ledger_records_returns_policy_fields(self):
        rows = self.adapter.list_ledger_records("branch-a")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["record_uid"], self.record_uid)
        self.assertEqual(row["visibility"], "character")
        self.assertEqual(row["epistemic_role"], "unspecified")
        self.assertEqual(row["id"], "key_a")
        self.assertEqual(row["type"], "item")
        self.assertEqual(row["field"], "owner")


if __name__ == "__main__":
    unittest.main()
