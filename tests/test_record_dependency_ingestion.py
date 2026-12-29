"""Public Ledger dependency-edge ingestion contract and concurrency regressions."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter, StorageError, VersionConflict

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"item.owner": "mutable"},
}


class RecordDependencyIngestionTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story", "chat")
        self.adapter.ensure_branch("other", "story", "other-chat")
        self._insert_record("parent", "main")
        self._insert_record("child", "main")
        self._insert_record("foreign", "other")

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _insert_record(self, uid, branch, lifecycle="active"):
        self.adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,"
            "cause,certainty,assertion_status,lifecycle_state,content_hash) "
            "VALUES(?,?,?,'item','item.owner','mutable','test','confirmed','active',?,?)",
            (uid, branch, branch + "|" + uid, lifecycle, "hash-" + uid),
        )

    def test_insert_is_branch_scoped_versioned_audited_and_idempotent(self):
        self.assertEqual(
            self.adapter.add_record_dependency("main", "parent", "child", 0, "causal prerequisite"),
            "committed",
        )
        self.assertEqual(self.adapter.get_state_version("main"), 1)
        edges = self.adapter.db.query("SELECT parent_record_uid,child_record_uid FROM record_deps")
        self.assertEqual([dict(row) for row in edges],
                         [{"parent_record_uid": "parent", "child_record_uid": "child"}])
        audit = self.adapter.db.query("SELECT * FROM record_dep_audit")
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["branch_uid"], "main")
        self.assertEqual(audit[0]["expected_version"], 0)
        self.assertEqual(audit[0]["resulting_version"], 1)
        self.assertEqual(audit[0]["reason"], "causal prerequisite")

        self.assertEqual(
            self.adapter.add_record_dependency("main", "parent", "child", 1, "retry"),
            "noop",
        )
        self.assertEqual(self.adapter.get_state_version("main"), 1)
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM record_dep_audit")), 1)

    def test_rejects_cross_branch_missing_and_inactive_endpoints(self):
        with self.assertRaises(StorageError):
            self.adapter.add_record_dependency("main", "parent", "foreign", 0)
        with self.assertRaises(StorageError):
            self.adapter.add_record_dependency("main", "parent", "missing", 0)
        self._insert_record("inactive", "main", lifecycle="inactive")
        with self.assertRaises(StorageError):
            self.adapter.add_record_dependency("main", "parent", "inactive", 0)
        self.assertEqual(self.adapter.get_state_version("main"), 0)
        self.assertEqual(self.adapter.db.query("SELECT * FROM record_deps"), [])
        self.assertEqual(self.adapter.db.query("SELECT * FROM record_dep_audit"), [])

    def test_stale_version_and_invalid_reason_fail_without_partial_write(self):
        with self.assertRaises(VersionConflict):
            self.adapter.add_record_dependency("main", "parent", "child", 1)
        with self.assertRaises(StorageError):
            self.adapter.add_record_dependency("main", "parent", "child", 0, "  ")
        self.assertEqual(self.adapter.get_state_version("main"), 0)
        self.assertEqual(self.adapter.db.query("SELECT * FROM record_deps"), [])

    def test_cycles_and_self_edges_remain_permitted(self):
        self.assertEqual(self.adapter.add_record_dependency("main", "parent", "child", 0), "committed")
        self.assertEqual(self.adapter.add_record_dependency("main", "child", "parent", 1), "committed")
        self.assertEqual(self.adapter.add_record_dependency("main", "parent", "parent", 2), "committed")
        self.assertEqual(self.adapter.get_state_version("main"), 3)
        self.assertEqual(len(self.adapter.db.query("SELECT * FROM record_deps")), 3)

    def test_impact_preview_returns_branch_scoped_prerequisites_and_dependents(self):
        self.adapter.add_record_dependency("main", "parent", "child", 0)
        preview = self.adapter.preview_record_dependency_impact("main", "parent", 1)
        self.assertTrue(preview["read_only"])
        self.assertEqual(preview["state_version"], 1)
        self.assertEqual(preview["target"]["record_uid"], "parent")
        self.assertEqual(preview["prerequisites"], [])
        self.assertEqual([row["record_uid"] for row in preview["affected_dependents"]],
                         ["child"])
        self.assertEqual(preview["truncated"],
                         {"prerequisites": False, "affected_dependents": False})
        child_preview = self.adapter.preview_record_dependency_impact("main", "child", 1)
        self.assertEqual([row["record_uid"] for row in child_preview["prerequisites"]],
                         ["parent"])
        self.assertEqual(child_preview["affected_dependents"], [])
        self.assertEqual(self.adapter.get_state_version("main"), 1)

    def test_impact_preview_cycles_terminate_and_exclude_target(self):
        self.adapter.add_record_dependency("main", "parent", "child", 0)
        self.adapter.add_record_dependency("main", "child", "parent", 1)
        preview = self.adapter.preview_record_dependency_impact("main", "parent", 2)
        self.assertEqual([row["record_uid"] for row in preview["affected_dependents"]],
                         ["child"])
        self.assertEqual([row["record_uid"] for row in preview["prerequisites"]],
                         ["child"])
        self.assertNotIn("parent", [row["record_uid"] for row in preview["affected_dependents"]])
        self.assertNotIn("parent", [row["record_uid"] for row in preview["prerequisites"]])

    def test_impact_preview_is_version_bound_and_rejects_wrong_branch_or_inactive(self):
        with self.assertRaises(VersionConflict):
            self.adapter.preview_record_dependency_impact("main", "parent", 1)
        with self.assertRaises(StorageError):
            self.adapter.preview_record_dependency_impact("main", "foreign", 0)
        self._insert_record("inactive-target", "main", lifecycle="inactive")
        with self.assertRaises(StorageError):
            self.adapter.preview_record_dependency_impact("main", "inactive-target", 0)
        with self.assertRaises(StorageError):
            self.adapter.preview_record_dependency_impact("main", "parent", 0, limit=0)

    def test_transitive_preview_diamond_deduplicates_and_is_stably_limited(self):
        for uid in ("a", "b", "z"):
            self._insert_record(uid, "main")
        edges = [("parent", "b"), ("parent", "a"), ("a", "z"),
                 ("b", "z"), ("z", "child"), ("child", "parent"),
                 ("parent", "parent")]
        for version, (source, target) in enumerate(edges):
            self.adapter.add_record_dependency("main", source, target, version)
        preview = self.adapter.preview_record_dependency_impact("main", "parent", 7)
        expected = ["a", "b", "child", "z"]
        self.assertEqual([r["record_uid"] for r in preview["affected_dependents"]], expected)
        self.assertEqual([r["record_uid"] for r in preview["prerequisites"]], expected)
        limited = self.adapter.preview_record_dependency_impact("main", "parent", 7, limit=2)
        self.assertEqual([r["record_uid"] for r in limited["affected_dependents"]], expected[:2])
        self.assertEqual([r["record_uid"] for r in limited["prerequisites"]], expected[:2])
        self.assertEqual(limited["truncated"], {"prerequisites": True, "affected_dependents": True})
        self.assertEqual(self.adapter.get_state_version("main"), 7)

    def test_transitive_preview_never_crosses_foreign_or_inactive_bridge(self):
        self._insert_record("inactive", "main", lifecycle="inactive")
        self._insert_record("behind-foreign", "main")
        self._insert_record("behind-inactive", "main")
        # Simulate corrupt/legacy edges bypassing public ingestion; preview must fail closed.
        for source, target in [("parent", "foreign"), ("foreign", "behind-foreign"),
                               ("parent", "inactive"), ("inactive", "behind-inactive")]:
            self.adapter.db.exec("INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES (?,?)",
                                 (source, target))
        preview = self.adapter.preview_record_dependency_impact("main", "parent", 0)
        self.assertEqual(preview["affected_dependents"], [])
        self.assertEqual(preview["prerequisites"], [])
        self.assertEqual(preview["truncated"], {"prerequisites": False, "affected_dependents": False})
        self.assertEqual(self.adapter.get_state_version("main"), 0)

    def test_audit_rows_are_append_only(self):
        self.adapter.add_record_dependency("main", "parent", "child", 0)
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "UPDATE record_dep_audit SET reason='tampered' WHERE parent_record_uid='parent'"
            )
        with self.assertRaises(Exception):
            self.adapter.db.exec(
                "DELETE FROM record_dep_audit WHERE parent_record_uid='parent'"
            )


    def test_cross_domain_impact_resolves_explicit_entity_event_and_init_links(self):
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES('entity-ada','main','character','Ada')")
        self.adapter.db.exec(
            "INSERT INTO events(event_uid,branch_uid,seq,actors,action,content_hash) "
            "VALUES('event-1','main',1,?,'Ada opens the vault','event-hash')",
            ('["Ada"]',))
        self.adapter.db.exec(
            "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,content_hash,payload) "
            "VALUES('card-ada','main','character','Ada','card-hash','{}')")
        self.adapter.db.exec(
            "UPDATE ledger SET entity_uid='entity-ada',ref_event_uid='event-1' "
            "WHERE record_uid='parent'")
        self._insert_record("same-entity", "main")
        self.adapter.db.exec(
            "UPDATE ledger SET entity_uid='entity-ada' WHERE record_uid='same-entity'")
        self._insert_record("same-event", "main")
        self.adapter.db.exec(
            "UPDATE ledger SET ref_event_uid='event-1' WHERE record_uid='same-event'")

        preview = self.adapter.preview_cross_domain_impact("main", "parent", 0)
        self.assertTrue(preview["read_only"])
        self.assertEqual(preview["state_version"], 0)
        self.assertEqual([r["record_uid"] for r in preview["direct_cross_domain_records"]],
                         ["same-entity", "same-event"])
        self.assertEqual(preview["nodes"]["entities"][0]["entity_uid"], "entity-ada")
        self.assertEqual(preview["nodes"]["events"][0]["event_uid"], "event-1")
        self.assertEqual(preview["nodes"]["init_cards"][0]["card_uid"], "card-ada")
        self.assertEqual(preview["actor_resolution"][0]["status"], "resolved")
        self.assertEqual(preview["indirect_cross_domain_records"], [])
        self.assertEqual(self.adapter.get_state_version("main"), 0)

    def test_cross_domain_impact_reports_unresolved_and_ambiguous_event_actors(self):
        self.adapter.db.exec(
            "INSERT INTO events(event_uid,branch_uid,seq,actors,action,content_hash) "
            "VALUES('event-actors','main',1,?,'Actors','event-hash')",
            ('["Unknown","Alex"]',))
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES('alex-1','main','character','Alex')")
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES('alex-2','main','location','Alex')")
        self.adapter.db.exec(
            "UPDATE ledger SET ref_event_uid='event-actors' WHERE record_uid='parent'")
        preview = self.adapter.preview_cross_domain_impact("main", "parent", 0)
        statuses = {item["actor"]: item["status"] for item in preview["actor_resolution"]}
        self.assertEqual(statuses, {"Unknown": "unresolved", "Alex": "ambiguous"})

    def test_cross_domain_impact_rejects_stale_and_cross_branch_references(self):
        self.adapter.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES('foreign-entity','other','character','Foreign')")
        self.adapter.db.exec(
            "UPDATE ledger SET entity_uid='foreign-entity' WHERE record_uid='parent'")
        with self.assertRaises(VersionConflict):
            self.adapter.preview_cross_domain_impact("main", "parent", 1)
        preview = self.adapter.preview_cross_domain_impact("main", "parent", 0)
        self.assertEqual(preview["stale_or_unknown_references"][0]["status"], "cross_branch")
        self.assertEqual(preview["nodes"]["entities"], [])


    def test_cross_domain_actor_resolution_uses_bounded_query_batches(self):
        actors = ["Actor-%02d" % index for index in range(40)]
        for index, actor in enumerate(actors):
            self.adapter.db.exec(
                "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                "VALUES(?, 'main', 'character', ?)",
                ("actor-uid-%02d" % index, actor))
            self._insert_record("actor-record-%02d" % index, "main")
            self.adapter.db.exec(
                "UPDATE ledger SET entity_uid=? WHERE record_uid=?",
                ("actor-uid-%02d" % index, "actor-record-%02d" % index))
        self.adapter.db.exec(
            "INSERT INTO events(event_uid,branch_uid,seq,actors,action,content_hash) "
            "VALUES('large-cast-event','main',1,?,'Large cast','event-hash')",
            (json.dumps(actors),))
        self.adapter.db.exec(
            "UPDATE ledger SET ref_event_uid='large-cast-event' WHERE record_uid='parent'")

        original_query = self.adapter.db.query
        query_count = [0]

        def counted_query(sql, params=()):
            query_count[0] += 1
            return original_query(sql, params)

        self.adapter.db.query = counted_query
        connection = self.adapter.db.conn
        original_limit = connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
        connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
        try:
            preview = self.adapter.preview_cross_domain_impact("main", "parent", 0)
        finally:
            connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, original_limit)
            self.adapter.db.query = original_query

        self.assertEqual(len(preview["actor_resolution"]), 40)
        self.assertTrue(all(item["status"] == "resolved"
                            for item in preview["actor_resolution"]))
        self.assertEqual(len(preview["indirect_cross_domain_records"]), 40)
        self.assertLessEqual(
            query_count[0], 18,
            "actor graph query count should be batch-bounded, not proportional to actor count")


    def test_cross_domain_preview_uses_query_only_read_transaction(self):
        original_query = self.adapter.db.query
        observed = []

        def inspect_query(sql, params=()):
            if not observed:
                observed.append(self.adapter.db.conn.execute("PRAGMA query_only").fetchone()[0])
            return original_query(sql, params)

        self.adapter.db.query = inspect_query
        try:
            self.adapter.preview_cross_domain_impact("main", "parent", 0)
        finally:
            self.adapter.db.query = original_query
        self.assertEqual(observed, [1])
        self.assertEqual(
            self.adapter.db.query("PRAGMA query_only")[0][0], 0,
            "query_only must be disabled after the read snapshot is closed")

    def test_cross_domain_preview_holds_one_wal_snapshot_during_concurrent_commit(self):
        external = sqlite3.connect(self.path, isolation_level=None)
        original_query = self.adapter.db.query
        injected = []

        def concurrent_writer_after_snapshot(sql, params=()):
            rows = original_query(sql, params)
            if not injected:
                injected.append(True)
                external.execute("UPDATE branches SET state_version=1 WHERE branch_uid='main'")
            return rows

        self.adapter.db.query = concurrent_writer_after_snapshot
        try:
            preview = self.adapter.preview_cross_domain_impact("main", "parent", 0)
        finally:
            self.adapter.db.query = original_query
            external.close()
        self.assertEqual(preview["state_version"], 0)
        self.assertEqual(self.adapter.get_state_version("main"), 1)
        self.assertEqual(preview["target"]["record_uid"], "parent")

    def test_read_only_transaction_rejects_writes_and_rolls_back_cleanly(self):
        self.adapter.db.begin_read_only()
        try:
            with self.assertRaises(sqlite3.OperationalError):
                self.adapter.db.exec(
                    "UPDATE branches SET state_version=99 WHERE branch_uid='main'")
        finally:
            self.adapter.db.rollback()
        self.assertEqual(self.adapter.get_state_version("main"), 0)
        self.assertEqual(self.adapter.db.query("PRAGMA query_only")[0][0], 0)


    def test_two_independent_connections_have_one_version_winner(self):
        second = Adapter(self.path, REGISTRY)
        barrier = threading.Barrier(2)
        outcomes = []
        errors = []
        lock = threading.Lock()

        def writer(adapter, parent, child):
            try:
                barrier.wait(timeout=5)
                result = adapter.add_record_dependency("main", parent, child, 0)
                with lock:
                    outcomes.append(result)
            except VersionConflict:
                with lock:
                    outcomes.append("conflict")
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))

        try:
            threads = [
                threading.Thread(target=writer, args=(self.adapter, "parent", "child")),
                threading.Thread(target=writer, args=(second, "child", "parent")),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)
                self.assertFalse(thread.is_alive(), "dependency writer did not finish")
            self.assertEqual(errors, [])
            self.assertCountEqual(outcomes, ["committed", "conflict"])
            self.assertEqual(self.adapter.get_state_version("main"), 1)
            self.assertEqual(len(self.adapter.db.query("SELECT * FROM record_deps")), 1)
            self.assertEqual(len(self.adapter.db.query("SELECT * FROM record_dep_audit")), 1)
        finally:
            second.close()


if __name__ == "__main__":
    unittest.main()
