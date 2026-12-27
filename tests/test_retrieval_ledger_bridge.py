import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_runtime.retrieval_boundary import RetrievalScope, SourceRef
from novelforge_runtime.retrieval_ledger_bridge import resolve_ledger_ref, materialize_ledger


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable", "secret.known_by": "mutable"}}


class RetrievalLedgerBridgeTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("main", "story", "chat")
        self.a.ingest_events("main", [{"seq": 1, "when": "Day 1, 10:00", "actors": "mira",
            "action": "finds key", "outcome": "key found", "consequence": "opens vault",
            "priority": "P1"}], "msg0")
        base = {"id": "key", "scope": "mutable", "ref": "E0001", "was": "unknown",
                "now": "vault", "cause": "found", "when": "Day 1, 10:00",
                "certainty": "confirmed", "status": "active"}
        self.a.commit("main", [dict(base, type="item", field="owner"),
            dict(base, id="heir", type="secret", field="known_by", now="Mira",
                 known_by=["mira"], source="letter", reveal_condition="reads letter")],
            "msg1", "sw1", expected_version=0)
        self.rows = {r["rec_type"]: dict(r) for r in self.a.db.query("SELECT * FROM ledger")}

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try: os.unlink(self.path + suffix)
            except OSError: pass

    def scope(self, pov="mira"):
        return RetrievalScope("main", pov, self.a.get_state_version("main"))

    def test_real_ledger_visibility_and_secret_acl(self):
        s = self.scope()
        public = resolve_ledger_ref(self.a, s, self.rows["item"]["record_uid"])
        secret = resolve_ledger_ref(self.a, s, self.rows["secret"]["record_uid"], ["mira"])
        self.assertIsNotNone(public)
        self.assertIsNotNone(secret)
        self.assertIsNone(resolve_ledger_ref(self.a, self.scope("other"),
                          self.rows["secret"]["record_uid"], ["other"]))
        out = materialize_ledger(self.a, s, [(public, ("fts",)), (secret, ("dense",))], ["mira"])
        self.assertEqual({x.ref.uid for x in out}, {public.uid, secret.uid})
        self.assertEqual({x.text for x in out}, {"vault", "Mira"})

    def test_stale_branch_state_rejects_whole_batch(self):
        s = self.scope()
        ref = resolve_ledger_ref(self.a, s, self.rows["item"]["record_uid"])
        self.a.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid='main'")
        self.assertEqual(materialize_ledger(self.a, s, [(ref, ("fts",))]), ())

    def test_stale_record_revision_rejected_even_without_branch_bump(self):
        s = self.scope()
        ref = resolve_ledger_ref(self.a, s, self.rows["item"]["record_uid"])
        self.a.db.exec("UPDATE ledger SET record_version=record_version+1 WHERE record_uid=?", (ref.uid,))
        self.assertEqual(materialize_ledger(self.a, s, [(ref, ("fts",))]), ())

    def test_lifecycle_and_assertion_rechecked(self):
        for field, value in (("lifecycle_state", "inactive"), ("assertion_status", "retracted")):
            with self.subTest(field=field):
                s = self.scope()
                ref = resolve_ledger_ref(self.a, s, self.rows["item"]["record_uid"])
                self.a.db.exec("UPDATE ledger SET " + field + "=? WHERE record_uid=?", (value, ref.uid))
                self.assertEqual(materialize_ledger(self.a, s, [(ref, ("fts",))]), ())
                self.a.db.exec("UPDATE ledger SET " + field + "='active' WHERE record_uid=?", (ref.uid,))

    def test_foreign_branch_and_forged_revision_rejected(self):
        s = self.scope()
        uid = self.rows["item"]["record_uid"]
        self.assertEqual(materialize_ledger(self.a, s,
            [(SourceRef(uid, "other", "1"), ("fts",)), (SourceRef(uid, "main", "999"), ("fts",))]), ())
        self.assertIsNone(resolve_ledger_ref(self.a, RetrievalScope("other", "mira", 0), uid))

    def test_acl_revocation_before_materialization(self):
        s = self.scope()
        ref = resolve_ledger_ref(self.a, s, self.rows["secret"]["record_uid"], ["mira"])
        self.a.db.exec("UPDATE ledger SET known_by=? WHERE record_uid=?", ('["other"]', ref.uid))
        self.assertEqual(materialize_ledger(self.a, s, [(ref, ("fts",))], ["mira"]), ())

    def test_second_connection_revision_and_branch_fences(self):
        other = Adapter(self.path, REGISTRY)
        try:
            scope = self.scope()
            uid = self.rows["item"]["record_uid"]
            ref = resolve_ledger_ref(self.a, scope, uid)
            other.db.exec(
                "UPDATE ledger SET record_version=record_version+1 WHERE branch_uid='main' AND record_uid=?",
                (uid,))
            self.assertEqual(materialize_ledger(self.a, scope, [(ref, ("fts",))]), ())

            fresh_scope = self.scope()
            fresh_ref = resolve_ledger_ref(self.a, fresh_scope, uid)
            self.assertIsNotNone(fresh_ref)
            other.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid='main'")
            self.assertEqual(materialize_ledger(
                self.a, fresh_scope, [(fresh_ref, ("fts",))]), ())
        finally:
            other.close()

    def test_fork_ledger_identity_and_parent_tombstone_are_isolated(self):
        parent_scope = self.scope()
        parent_uid = self.rows["item"]["record_uid"]
        parent_ref = resolve_ledger_ref(self.a, parent_scope, parent_uid)
        self.assertIsNotNone(parent_ref)

        self.a.ensure_branch("fork", "story", "chat-fork", parent="main")
        fork_scope = RetrievalScope("fork", "mira", 0)
        fork_rows = self.a.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='fork' AND rec_type='item'")
        self.assertEqual(len(fork_rows), 1)
        fork_uid = fork_rows[0]["record_uid"]
        self.assertNotEqual(fork_uid, parent_uid)
        fork_ref = resolve_ledger_ref(self.a, fork_scope, fork_uid)
        self.assertIsNotNone(fork_ref)

        # A parent message deletion tombstones only parent-owned projections.
        self.a.on_delete("msg1")
        self.assertEqual(materialize_ledger(
            self.a, self.scope(), [(parent_ref, ("fts",))]), ())
        self.assertEqual(materialize_ledger(
            self.a, fork_scope, [(parent_ref, ("fts",))]), ())
        fork_result = materialize_ledger(
            self.a, fork_scope, [(fork_ref, ("fts",))])
        self.assertEqual(len(fork_result), 1)
        self.assertEqual(fork_result[0].text, "vault")

    def test_open_snapshot_is_stable_during_second_connection_write(self):
        other = Adapter(self.path, REGISTRY)
        try:
            scope = self.scope()
            uid = self.rows["item"]["record_uid"]
            ref = resolve_ledger_ref(self.a, scope, uid)
            self.assertIsNotNone(ref)

            # Establish the read snapshot before the independent writer commits.
            with self.a.db.read_snapshot():
                self.a.db.query(
                    "SELECT state_version FROM branches WHERE branch_uid='main'")
                other.db.exec(
                    "UPDATE ledger SET record_version=record_version+1 "
                    "WHERE branch_uid='main' AND record_uid=?", (uid,))
                other.db.exec(
                    "UPDATE branches SET state_version=state_version+1 "
                    "WHERE branch_uid='main'")
                # Nested read_snapshot borrows the caller's established snapshot.
                inside = materialize_ledger(
                    self.a, scope, [(ref, ("fts",))])
                self.assertEqual(len(inside), 1)
                self.assertEqual(inside[0].text, "vault")

            # Once the snapshot ends, the exact same scope/ref pair is stale.
            self.assertEqual(
                materialize_ledger(self.a, scope, [(ref, ("fts",))]), ())
        finally:
            other.close()

    def test_swipe_deactivation_and_restore_recheck_visibility(self):
        uid = self.rows["item"]["record_uid"]
        first_scope = self.scope()
        first_ref = resolve_ledger_ref(self.a, first_scope, uid)
        self.assertIsNotNone(first_ref)

        self.a.on_swipe("msg1", "sw-other")
        inactive_scope = self.scope()
        self.assertIsNone(resolve_ledger_ref(self.a, inactive_scope, uid))
        self.assertEqual(
            materialize_ledger(self.a, first_scope, [(first_ref, ("fts",))]), ())

        # Selecting the original swipe restores only projections owned by it.
        self.a.on_swipe("msg1", "sw1")
        restored_scope = self.scope()
        restored_ref = resolve_ledger_ref(self.a, restored_scope, uid)
        self.assertIsNotNone(restored_ref)
        restored = materialize_ledger(
            self.a, restored_scope, [(restored_ref, ("fts",))])
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0].text, "vault")

    def test_invalid_scope_rejected_before_database_access(self):
        for invalid in (None, object()):
            with self.subTest(scope=type(invalid).__name__):
                with self.assertRaises(TypeError):
                    resolve_ledger_ref(self.a, invalid, "x")
                with self.assertRaises(TypeError):
                    materialize_ledger(self.a, invalid, ())


if __name__ == "__main__":
    unittest.main()
