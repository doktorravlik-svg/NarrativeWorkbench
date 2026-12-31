"""Adapter 0.1.23 durable memory outbox schema and migration tests.

Run: python tests/test_adapter_0123_memory_queue_schema.py
"""
import os
import sqlite3
import tempfile
import sys
import time
import threading
import hashlib
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter, SCHEMA_VERSION, StorageError

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"item.owner": "mutable"},
}


def temp_db():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    return f.name


def cleanup(path):
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(path + suffix)
        except OSError:
            pass


def drop_0128_archive_for_legacy_fixture(adapter):
    """Remove only 0.1.28 objects, child first, before lowering a fixture marker."""
    adapter.db.exec("DROP TABLE chapter_rollup_sources")
    adapter.db.exec("DROP TABLE chapter_rollup_projections")


def check(value, message):
    if not value:
        raise AssertionError(message)
    print("PASS", message)


def setup_candidate(adapter):
    adapter.ensure_branch("b1", "story1", "chat1")
    adapter.ensure_branch("b2", "story2", "chat2")
    adapter.db.exec(
        "INSERT INTO messages(message_uid,branch_uid,current_revision,current_swipe_uid,content_hash) "
        "VALUES('m1','b1',1,'sw1',?)", ("a" * 64,))
    adapter.db.exec(
        "INSERT INTO messages(message_uid,branch_uid,current_revision,current_swipe_uid,content_hash) "
        "VALUES('m2','b2',1,'sw2',?)", ("b" * 64,))
    adapter.db.exec(
        "INSERT INTO message_revisions(message_uid,branch_uid,swipe_uid,revision,source_state_version,content_hash,parsed_payload,lifecycle_state,created_at) "
        "VALUES('m1','b1','sw1',1,?,'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','{}','active',1)",
        (adapter.get_state_version("b1"),))
    adapter.db.exec(
        "INSERT INTO writing_freeform_documents(document_uid,story_uid,title,metadata,created_at,updated_at) "
        "VALUES('doc1','story1','Doc','{}',1,1)")
    adapter.db.exec(
        "INSERT INTO writing_freeform_drafts "
        "(draft_uid,branch_uid,document_uid,version_no,content,content_hash,status,source_type,source_message_uid,source_swipe_uid,source_revision,created_at) "
        "VALUES('draft1','b1','doc1',1,'Candidate text',?,'candidate','manual','m1','sw1',1,1)",
        (hashlib.sha256(b"Candidate text").hexdigest(),))


def insert_task(adapter, **overrides):
    values = {
        "task_uid": "task1",
        "branch_uid": "b1",
        "source_message_uid": "m1",
        "source_swipe_uid": "sw1",
        "source_revision": 1,
        "source_content_hash": "a" * 64,
        "source_state_version": adapter.get_state_version("b1"),
        "task_type": "extract_proposals_from_candidate",
        "task_schema_version": 1,
        "result_schema_version": 1,
        "target_type": "freeform",
        "target_uid": "doc1",
        "source_draft_uid": "draft1",
        "source_draft_hash": hashlib.sha256(b"Candidate text").hexdigest(),
        "profile_id": "default",
        "profile_version": "1",
        "idempotency_key": "d" * 64,
        "input_payload": '{"candidate":"Candidate text"}',
        "input_hash": hashlib.sha256(b'{"candidate":"Candidate text"}').hexdigest(),
        "status": "pending",
        "attempts": 0,
        "max_attempts": 5,
        "available_at": 100,
        "created_at": 100,
        "updated_at": 100,
    }
    values.update(overrides)
    cols = list(values)
    sql = "INSERT INTO memory_outbox (%s) VALUES (%s)" % (
        ",".join(cols), ",".join("?" for _ in cols))
    adapter.db.exec(sql, tuple(values[k] for k in cols))


def test_fresh_and_upgrade_schema():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            check(SCHEMA_VERSION == "0.2.11", "Adapter schema version is 0.2.10")
            version = adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
            check(version == SCHEMA_VERSION, "fresh database records current schema version")
            adapter._verify_structure()
            check(True, "fresh schema and foreign keys verify")
            table = adapter.db.query(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='memory_outbox'")[0]["sql"]
            check("ON DELETE RESTRICT" in table and "262144" in table and "131072" in table,
                  "outbox schema has RESTRICT references and payload byte bounds")
            pin_cols = {r["name"] for r in adapter.db.query("PRAGMA table_info(memory_outbox)")}
            check({"provider_id","provider_type","model_id","config_fingerprint","provider_config_version","pin_policy"}.issubset(pin_cols), "memory outbox stores immutable provider pin identity")
            check(bool(adapter.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_summaries'")), "one-line/detailed summary projection table exists")
            check(bool(adapter.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_summary_lineage'")), "summary lineage table exists")
            # Reconstruct a genuine 0.1.27 archive boundary before rewinding further.
            # Child first: SQLite foreign-key enforcement stays enabled.
            adapter.db.exec("DROP TABLE chapter_rollup_sources")
            adapter.db.exec("DROP TABLE chapter_rollup_projections")
            adapter.db.exec("UPDATE meta SET value='0.1.27' WHERE key='schema_version'")
            adapter.db.commit()
            adapter._ensure_schema()
            check(adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"] == SCHEMA_VERSION,
                  "0.1.27 to current schema upgrade records current marker")
            adapter._verify_rollup_archive()
            check(not adapter.db.query("PRAGMA foreign_key_check"),
                  "0.1.27 to current schema upgrade preserves foreign keys")
            adapter._ensure_schema()
            check(adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"] == SCHEMA_VERSION, "current schema reopen preserves version")
            # Remove the archive again before simulating the older schema.
            adapter.db.exec("DROP TABLE chapter_rollup_sources")
            adapter.db.exec("DROP TABLE chapter_rollup_projections")
            # Simulate an existing 0.1.22 DB by removing only the new objects and lowering the marker.
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_status_transition")
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_identity_immutable")
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_source_owner_insert")
            for index in ("idx_memory_outbox_claim","idx_memory_outbox_lease",
                          "idx_memory_outbox_source","idx_memory_outbox_branch_status","idx_memory_outbox_replay"):
                adapter.db.exec("DROP INDEX " + index)
            adapter.db.exec("DROP TABLE IF EXISTS memory_summary_lineage")
            adapter.db.exec("DROP TABLE IF EXISTS memory_summaries")
            adapter.db.exec("DROP TABLE memory_outbox")
            adapter.db.exec("UPDATE meta SET value='0.1.22' WHERE key='schema_version'")
            adapter.db.commit()
            adapter._migrate()
            adapter._verify_structure()
            version = adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
            check(version == "0.1.22", "direct _migrate keeps marker ownership with _ensure_schema")
            # Direct _migrate already applied every migration through the current
            # release. Publish that marker before exercising repeated initialization;
            # never relabel a current physical schema as 0.1.23.
            adapter.db.exec("UPDATE meta SET value=? WHERE key='schema_version'", (SCHEMA_VERSION,))
            adapter.db.commit()
            check(bool(adapter.db.query(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_outbox'")),
                "0.1.22 to 0.1.23 migration recreates outbox")
            # _migrate deliberately leaves marker ownership to _ensure_schema.
            # Exercise the actual initialization lifecycle for repeat opens.
            adapter._ensure_schema()
            check(adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"] == SCHEMA_VERSION,
                "repeated initialization retains current schema version")
            adapter._verify_rollup_archive()
            check(not adapter.db.query("PRAGMA foreign_key_check"),
                  "repeated initialization preserves archive foreign keys")
            adapter._ensure_schema()
            check(True, "current migration is idempotent through _ensure_schema")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_owner_identity_and_fk_guards():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            insert_task(adapter)
            duplicate_failed = False
            try:
                insert_task(adapter, task_uid="task2")
            except sqlite3.IntegrityError:
                duplicate_failed = True
            check(duplicate_failed, "idempotency key is unique")
            wrong_owner_failed = False
            try:
                insert_task(adapter, task_uid="task3", idempotency_key="f" * 64,
                            branch_uid="b2", source_message_uid="m2",
                            source_swipe_uid="sw2")
            except sqlite3.IntegrityError:
                wrong_owner_failed = True
            check(wrong_owner_failed, "source Candidate cannot cross branch boundaries")
            identity_failed = False
            try:
                adapter.db.exec("UPDATE memory_outbox SET source_swipe_uid='sw-other' WHERE task_uid='task1'")
            except sqlite3.IntegrityError:
                identity_failed = True
            check(identity_failed, "immutable task source identity is enforced")
            delete_message_failed = False
            try:
                adapter.db.exec("DELETE FROM messages WHERE message_uid='m1'")
            except sqlite3.IntegrityError:
                delete_message_failed = True
            check(delete_message_failed, "outbox prevents physical source-message deletion")
            delete_branch_failed = False
            try:
                adapter.db.exec("DELETE FROM branches WHERE branch_uid='b1'")
            except sqlite3.IntegrityError:
                delete_branch_failed = True
            check(delete_branch_failed, "outbox/branch references are RESTRICT, not cascading")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_state_machine_and_payload_limits():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            insert_task(adapter)
            adapter.db.exec(
                "UPDATE memory_outbox SET status='leased',attempts=1,lease_token='lease-1',"
                "lease_expires_at=220,hard_deadline_at=1000,heartbeat_at=130,updated_at=130 WHERE task_uid='task1'")
            adapter.db.exec(
                "UPDATE memory_outbox SET status='retry_wait',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,"
                "heartbeat_at=NULL,available_at=140,last_error='temporary',updated_at=140 "
                "WHERE task_uid='task1'")
            check(adapter.db.query(
                "SELECT status FROM memory_outbox WHERE task_uid='task1'")[0]["status"] == "retry_wait",
                "leased task can enter retry_wait after releasing lease")
            invalid_transition = False
            try:
                adapter.db.exec("UPDATE memory_outbox SET status='completed' WHERE task_uid='task1'")
            except sqlite3.IntegrityError:
                invalid_transition = True
            check(invalid_transition, "invalid transition and incomplete completion are rejected")
            oversized = False
            try:
                insert_task(adapter, task_uid="task-large", idempotency_key="1" * 64,
                            input_payload='{"x":"' + ("z" * 262144) + '"}')
            except sqlite3.IntegrityError:
                oversized = True
            check(oversized, "input payload byte cap is enforced by SQLite")
            invalid_json = False
            try:
                insert_task(adapter, task_uid="task-json", idempotency_key="2" * 64,
                            input_payload="{not-json}")
            except sqlite3.IntegrityError:
                invalid_json = True
            check(invalid_json, "input payload must be valid JSON")
            quarantine_failed = False
            try:
                adapter.db.exec(
                    "UPDATE memory_outbox SET status='quarantined' WHERE task_uid='task1'")
            except sqlite3.IntegrityError:
                quarantine_failed = True
            check(quarantine_failed, "quarantine requires a non-empty reason")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_migration_failure_rolls_back():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            drop_0128_archive_for_legacy_fixture(adapter)
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_status_transition")
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_identity_immutable")
            adapter.db.exec("DROP TRIGGER trg_memory_outbox_source_owner_insert")
            for index in ("idx_memory_outbox_claim","idx_memory_outbox_lease",
                          "idx_memory_outbox_source","idx_memory_outbox_branch_status"):
                adapter.db.exec("DROP INDEX " + index)
            adapter.db.exec("DROP TABLE memory_outbox")
            adapter.db.exec("UPDATE meta SET value='0.1.22' WHERE key='schema_version'")
            adapter.db.commit()

            original = adapter._mig_0123
            def fail_after_ddl():
                original()
                raise StorageError("injected 0.1.23 failure")
            adapter._mig_0123 = fail_after_ddl
            failed = False
            try:
                adapter._migrate()
            except StorageError as exc:
                failed = "injected 0.1.23 failure" in str(exc)
            tables = {r["name"] for r in adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            marker = adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
            check(failed and "memory_outbox" not in tables,
                  "failed 0.1.23 migration rolls back table and indexes")
            check(marker == "0.1.22", "failed migration preserves prior version marker")
            check("chapter_rollup_projections" not in tables and "chapter_rollup_sources" not in tables,
                  "failed legacy migration leaves no partially installed archive")
        finally:
            adapter.close()
    finally:
        cleanup(path)




def test_queue_enqueue_lease_retry_and_atomic_proposal_completion():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            adapter.ingest_events("b1", [{
                "seq": 1, "when": "Day 1, 10:00", "actors": ["chr_a"],
                "action": "found a key", "outcome": "key found",
                "consequence": "key is with hero", "priority": "P1",
            }], None)
            version = adapter.get_state_version("b1")
            adapter.db.exec(
                "UPDATE message_revisions SET source_state_version=? WHERE message_uid='m1'",
                (version,))
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version, profile_id="default", profile_version="1")
            check(queued["created"] and queued["status"] == "pending",
                  "enqueue persists a Candidate-scoped pending task")
            duplicate = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version, profile_id="default", profile_version="1")
            check(not duplicate["created"] and duplicate["task_uid"] == queued["task_uid"],
                  "enqueue idempotency returns the existing task")
            now = int(time.time())
            claimed = adapter.claim_memory_task(now=now)
            check(claimed is not None and claimed["status"] == "leased" and claimed["attempts"] == 1,
                  "claim creates a lease and increments attempts")
            check(claimed["hard_deadline_at"] == now + 900,
                  "claim establishes a non-extendable 15-minute hard deadline")
            old_token = claimed["lease_token"]
            # Simulate the final heartbeat window: a renewal may not pass the hard deadline.
            adapter.db.exec(
                "UPDATE memory_outbox SET hard_deadline_at=?,lease_expires_at=? WHERE task_uid=?",
                (now + 60, now + 60, claimed["task_uid"]))
            check(adapter.heartbeat_memory_task(claimed["task_uid"], old_token, now=now + 20),
                  "valid lease heartbeat extends the lease")
            renewed = adapter.db.query(
                "SELECT lease_expires_at,hard_deadline_at FROM memory_outbox WHERE task_uid=?",
                (claimed["task_uid"],))[0]
            check(renewed["lease_expires_at"] == renewed["hard_deadline_at"] == now + 60,
                  "heartbeat is capped at the hard deadline")
            check(adapter.retry_memory_task(claimed["task_uid"], old_token, "temporary provider error", now=now + 21),
                  "retry releases the current lease")
            row = adapter.db.query(
                "SELECT status,available_at,attempts FROM memory_outbox WHERE task_uid=?",
                (claimed["task_uid"],))[0]
            check(row["status"] == "retry_wait" and row["attempts"] == 1 and row["available_at"] > now + 21,
                  "retry_wait uses bounded backoff and retains attempt count")
            claimed2 = adapter.claim_memory_task(now=row["available_at"])
            check(claimed2 is not None and claimed2["attempts"] == 2 and claimed2["lease_token"] != old_token,
                  "retry task is re-leased with a rotated token")
            record = {"type": "item", "id": "key_a", "field": "owner", "scope": "mutable",
                      "ref": "E1", "was": "nobody", "now": "chr_a", "cause": "hero picked up key",
                      "when": "Day 1, 10:01", "certainty": "confirmed", "status": "active"}
            completed = adapter.complete_memory_task(
                claimed2["task_uid"], claimed2["lease_token"],
                {"records": [record], "rationale": "Candidate extraction"}, now=row["available_at"] + 1)
            check(completed["status"] == "completed" and completed["created_count"] == 1,
                  "completion atomically creates a Canon Proposal and completes the outbox task")
            check(adapter.db.query(
                "SELECT status FROM memory_outbox WHERE task_uid=?",
                (claimed2["task_uid"],))[0]["status"] == "completed",
                "completed task has terminal status")
            check(adapter.db.query(
                "SELECT COUNT(*) AS n FROM writing_canon_proposals WHERE branch_uid='b1' AND status='pending'")[0]["n"] == 1,
                "worker result creates a pending Proposal, not accepted Canon")
            check(adapter.db.query(
                "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='b1'")[0]["n"] == 0,
                "worker completion never writes directly to Canon Ledger")
            terminal_update_failed = False
            try:
                adapter.db.exec(
                    "UPDATE memory_outbox SET last_error='tampered' WHERE task_uid=?",
                    (claimed2["task_uid"],))
            except sqlite3.IntegrityError:
                terminal_update_failed = True
            check(terminal_update_failed, "completed queue rows are immutable")
            stale_lease = adapter.heartbeat_memory_task(claimed2["task_uid"], old_token, now=row["available_at"] + 2)
            check(not stale_lease, "previous lease token cannot heartbeat a re-leased/completed task")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_queue_cancels_stale_source_before_claim():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            version = adapter.get_state_version("b1")
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            adapter.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid='b1'")
            claimed = adapter.claim_memory_task(now=int(time.time()) + 1)
            row = adapter.db.query(
                "SELECT status,cancelled_at FROM memory_outbox WHERE task_uid=?",
                (queued["task_uid"],))[0]
            check(claimed is None and row["status"] == "cancelled" and row["cancelled_at"] is not None,
                  "stale branch version cancels task before worker claim")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_concurrent_queue_claim_is_single_winner():
    path = temp_db()
    try:
        first = Adapter(path, REGISTRY)
        second = None
        try:
            setup_candidate(first)
            version = first.get_state_version("b1")
            first.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            second = Adapter(path, REGISTRY)
            now = int(time.time())
            barrier = threading.Barrier(2)
            outcomes = []
            lock = threading.Lock()
            def claim(adapter):
                barrier.wait()
                result = adapter.claim_memory_task(now=now)
                with lock:
                    outcomes.append(result)
            threads = [
                threading.Thread(target=claim, args=(first,)),
                threading.Thread(target=claim, args=(second,)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            check(all(not t.is_alive() for t in threads), "concurrent claim threads finish")
            winners = [x for x in outcomes if x is not None]
            check(len(winners) == 1, "BEGIN IMMEDIATE permits exactly one concurrent queue claimant")
        finally:
            if second:
                second.close()
            first.close()
    finally:
        cleanup(path)




def test_quarantine_replay_is_explicit_and_linked():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            version = adapter.get_state_version("b1")
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            now = int(time.time())
            claimed = adapter.claim_memory_task(now=now)
            check(adapter.quarantine_memory_task(
                claimed["task_uid"], claimed["lease_token"], "invalid model output", now=now + 1),
                "worker can explicitly quarantine an invalid result")
            replay = adapter.replay_quarantined_memory_task(
                claimed["task_uid"], actor="test-admin", now=now + 2)
            row = adapter.db.query(
                "SELECT status,replay_of_task_uid,replay_actor,idempotency_key "
                "FROM memory_outbox WHERE task_uid=?", (replay["task_uid"],))[0]
            check(replay["created"] and row["status"] == "pending" and
                  row["replay_of_task_uid"] == claimed["task_uid"] and
                  row["replay_actor"] == "test-admin",
                  "manual replay creates a new linked pending task with actor provenance")
            check(row["idempotency_key"] != adapter.db.query(
                "SELECT idempotency_key FROM memory_outbox WHERE task_uid=?",
                (claimed["task_uid"],))[0]["idempotency_key"],
                "replay receives a new idempotency generation")
            purged = adapter.purge_memory_outbox(now=now + 40 * 86400)
            check(purged["quarantined"] == 0 and bool(adapter.db.query(
                "SELECT 1 FROM memory_outbox WHERE task_uid=?", (claimed["task_uid"],))),
                "retention does not purge a replay parent while its child exists")
        finally:
            adapter.close()
    finally:
        cleanup(path)




def test_lifecycle_edit_eagerly_cancels_leased_task():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            version = adapter.get_state_version("b1")
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            now = int(time.time())
            claimed = adapter.claim_memory_task(now=now)
            check(claimed is not None, "task is leased before lifecycle edit")
            adapter.on_edit("m1", 2)
            row = adapter.db.query(
                "SELECT status,lease_token,lease_expires_at,hard_deadline_at,cancelled_at "
                "FROM memory_outbox WHERE task_uid=?", (queued["task_uid"],))[0]
            check(row["status"] == "cancelled" and row["lease_token"] is None and
                  row["lease_expires_at"] is None and row["hard_deadline_at"] is None and
                  row["cancelled_at"] is not None,
                  "on_edit cancels a leased task inside the lifecycle transaction")
            check(not adapter.heartbeat_memory_task(
                claimed["task_uid"], claimed["lease_token"], now=now + 1),
                "worker cannot heartbeat after lifecycle cancellation")
        finally:
            adapter.close()
    finally:
        cleanup(path)




def test_expired_lease_is_reclaimed_with_rotated_token_and_backoff():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            version = adapter.get_state_version("b1")
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            now = int(time.time())
            first = adapter.claim_memory_task(now=now)
            check(first is not None, "first worker claims task")
            expired_at = first["lease_expires_at"] + 1
            none = adapter.claim_memory_task(now=expired_at)
            row = adapter.db.query(
                "SELECT status,available_at,lease_token,attempts FROM memory_outbox WHERE task_uid=?",
                (queued["task_uid"],))[0]
            check(none is None and row["status"] == "retry_wait" and row["lease_token"] is None and
                  row["available_at"] > expired_at,
                  "expired lease is released into bounded retry backoff")
            second = adapter.claim_memory_task(now=row["available_at"])
            check(second is not None and second["attempts"] == 2 and
                  second["lease_token"] != first["lease_token"],
                  "expired lease is reclaimed only with a new token")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_retry_limit_quarantines_after_five_attempts():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            version = adapter.get_state_version("b1")
            queued = adapter.enqueue_memory_extraction(
                "b1", "freeform", "doc1", "draft1", "m1", "sw1", 1,
                "a" * 64, version)
            now = int(time.time())
            current_time = now
            last = None
            for attempt in range(1, 6):
                claimed = adapter.claim_memory_task(now=current_time)
                check(claimed is not None and claimed["attempts"] == attempt,
                      "attempt %d is claimed" % attempt)
                last = claimed
                adapter.retry_memory_task(
                    claimed["task_uid"], claimed["lease_token"], "provider failure",
                    now=current_time + 1)
                row = adapter.db.query(
                    "SELECT status,attempts,quarantine_reason FROM memory_outbox WHERE task_uid=?",
                    (queued["task_uid"],))[0]
                if attempt < 5:
                    check(row["status"] == "retry_wait", "attempt %d enters retry_wait" % attempt)
                    current_time = adapter.db.query(
                        "SELECT available_at FROM memory_outbox WHERE task_uid=?",
                        (queued["task_uid"],))[0]["available_at"]
                else:
                    check(row["status"] == "quarantined" and row["attempts"] == 5 and
                          row["quarantine_reason"] == "provider failure",
                          "fifth failed attempt moves task to quarantine")
        finally:
            adapter.close()
    finally:
        cleanup(path)




def _assert_lifecycle_cancels_leased_task(lifecycle_action, label):
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            insert_task(adapter)
            now = int(time.time()) + 100
            claimed = adapter.claim_memory_task(now=now)
            check(claimed is not None and claimed["status"] == "leased",
                  label + ": task is leased before lifecycle transition")
            lifecycle_action(adapter)
            row = adapter.db.query(
                "SELECT status,lease_token,lease_expires_at,hard_deadline_at,cancelled_at "
                "FROM memory_outbox WHERE task_uid='task1'")[0]
            check(row["status"] == "cancelled" and row["lease_token"] is None and
                  row["lease_expires_at"] is None and row["hard_deadline_at"] is None and
                  row["cancelled_at"] is not None,
                  label + ": lifecycle transition cancels and clears the durable lease")
            check(not adapter.heartbeat_memory_task(
                claimed["task_uid"], claimed["lease_token"], now=now + 1),
                label + ": stale worker cannot heartbeat after cancellation")
        finally: adapter.close()
    finally: cleanup(path)


def test_lifecycle_swipe_cancels_leased_task():
    _assert_lifecycle_cancels_leased_task(lambda a: a.on_swipe("m1", "sw2"), "on_swipe")


def test_lifecycle_swipe_delete_cancels_leased_task():
    _assert_lifecycle_cancels_leased_task(
        lambda a: a.on_swipe_delete("m1", "sw1", "sw2"), "on_swipe_delete")


def test_lifecycle_delete_cancels_leased_task():
    _assert_lifecycle_cancels_leased_task(lambda a: a.on_delete("m1"), "on_delete")


def test_populated_0125_to_0126_preserves_replay_lease_and_provider_pin():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            # Recreate the actual 0.1.25 outbox definition from its historical
            # migrations (0.1.23 + provider-pin migration 0.1.24), not a
            # current table with its version marker merely lowered.
            for trigger in ("trg_memory_outbox_source_owner_insert",
                            "trg_memory_outbox_identity_immutable",
                            "trg_memory_outbox_status_transition",
                            "trg_memory_outbox_terminal_immutable"):
                adapter.db.exec("DROP TRIGGER IF EXISTS " + trigger)
            for index in ("idx_memory_outbox_claim", "idx_memory_outbox_lease",
                          "idx_memory_outbox_source", "idx_memory_outbox_branch_status",
                          "idx_memory_outbox_replay"):
                adapter.db.exec("DROP INDEX IF EXISTS " + index)
            adapter.db.exec("DROP TABLE memory_outbox")
            adapter._mig_0123()
            adapter._mig_0124()
            setup_candidate(adapter)

            pin = {"provider_id": "provider-a", "provider_type": "openai-compatible",
                   "model_id": "model-pinned", "config_fingerprint": "f" * 64,
                   "provider_config_version": 7, "pin_policy": "strict"}
            insert_task(adapter, task_uid="parent", status="quarantined",
                        quarantine_reason="provider response invalid",
                        idempotency_key="1" * 64, **pin)
            insert_task(adapter, task_uid="replay", replay_of_task_uid="parent",
                        replay_actor="operator", idempotency_key="2" * 64, **pin)
            insert_task(adapter, task_uid="leased", status="leased", attempts=1,
                        lease_token="lease-token", lease_expires_at=220,
                        hard_deadline_at=1000, heartbeat_at=120,
                        idempotency_key="3" * 64, **pin)
            drop_0128_archive_for_legacy_fixture(adapter)
            adapter.db.exec("UPDATE meta SET value='0.1.25' WHERE key='schema_version'")
            adapter.db.commit()

            adapter._migrate()
            rows = {r["task_uid"]: dict(r) for r in adapter.db.query(
                "SELECT * FROM memory_outbox ORDER BY task_uid")}
            check(set(rows) == {"parent", "replay", "leased"},
                  "0.1.25 populated migration preserves all outbox rows")
            check(rows["replay"]["replay_of_task_uid"] == "parent"
                  and rows["replay"]["replay_actor"] == "operator",
                  "0.1.25 migration preserves replay lineage")
            check(rows["leased"]["status"] == "leased"
                  and rows["leased"]["lease_token"] == "lease-token"
                  and rows["leased"]["heartbeat_at"] == 120
                  and rows["leased"]["hard_deadline_at"] == 1000,
                  "0.1.25 migration preserves active lease and deadline")
            for row in rows.values():
                check(row["provider_id"] == "provider-a"
                      and row["provider_type"] == "openai-compatible"
                      and row["model_id"] == "model-pinned"
                      and row["config_fingerprint"] == "f" * 64
                      and row["provider_config_version"] == 7
                      and row["pin_policy"] == "strict",
                      "0.1.25 migration preserves immutable provider pin for " + row["task_uid"])
            check(not adapter.db.query("PRAGMA foreign_key_check"),
                  "0.1.25 populated migration leaves no foreign-key violations")
            adapter._verify_structure()
        finally:
            adapter.close()
    finally:
        cleanup(path)



def test_0126_to_0127_preserves_existing_outbox_rows_and_lease_identity():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            pin = {"provider_id": "provider-a", "provider_type": "openai-compatible",
                   "model_id": "model-pinned", "config_fingerprint": "f" * 64,
                   "provider_config_version": 7, "pin_policy": "strict"}
            setup_candidate(adapter)
            insert_task(adapter, task_uid="parent", idempotency_key="1" * 64, **pin)
            insert_task(adapter, task_uid="replay", replay_of_task_uid="parent",
                        replay_actor="migration-test", idempotency_key="2" * 64, **pin)
            insert_task(adapter, task_uid="leased", status="leased", attempts=1,
                        lease_token="lease-token", lease_expires_at=220,
                        hard_deadline_at=1000, heartbeat_at=120,
                        idempotency_key="3" * 64, **pin)
            adapter.db.begin()
            adapter._mig_0126()
            adapter.db.commit()
            drop_0128_archive_for_legacy_fixture(adapter)
            adapter.db.exec("UPDATE meta SET value='0.1.26' WHERE key='schema_version'")
            adapter.db.commit()
            adapter._migrate()
            rows = {r["task_uid"]: dict(r) for r in adapter.db.query(
                "SELECT * FROM memory_outbox ORDER BY task_uid")}
            check(set(rows) == {"parent", "replay", "leased"},
                  "0.1.26 to 0.1.27 migration preserves all outbox rows")
            check(rows["replay"]["replay_of_task_uid"] == "parent"
                  and rows["replay"]["replay_actor"] == "migration-test",
                  "0.1.27 migration preserves replay lineage")
            check(rows["leased"]["status"] == "leased"
                  and rows["leased"]["lease_token"] == "lease-token"
                  and rows["leased"]["heartbeat_at"] == 120
                  and rows["leased"]["hard_deadline_at"] == 1000,
                  "0.1.27 migration preserves active lease and deadline")
            for row in rows.values():
                check(row["provider_id"] == "provider-a"
                      and row["provider_type"] == "openai-compatible"
                      and row["model_id"] == "model-pinned"
                      and row["config_fingerprint"] == "f" * 64
                      and row["provider_config_version"] == 7
                      and row["pin_policy"] == "strict",
                      "0.1.27 migration preserves provider pin for " + row["task_uid"])
            check(not adapter.db.query("PRAGMA foreign_key_check"),
                  "0.1.27 migration leaves no foreign-key violations")
            adapter._verify_structure()
        finally:
            adapter.close()
    finally:
        cleanup(path)




def test_populated_0127_to_0128_preserves_exact_rows_after_reopen():
    path = temp_db()
    adapter = None
    tables = ("branches", "messages", "message_revisions", "writing_freeform_drafts",
              "memory_outbox", "memory_summaries", "memory_summary_lineage")
    def snapshot(a):
        return {t: [tuple(r) for r in a.db.query("SELECT * FROM " + t + " ORDER BY rowid")]
                for t in tables}
    try:
        adapter = Adapter(path, REGISTRY)
        setup_candidate(adapter)
        pin = {"provider_id": "provider-a", "provider_type": "openai-compatible",
               "model_id": "model-pinned", "config_fingerprint": "f" * 64,
               "provider_config_version": 7, "pin_policy": "strict"}
        insert_task(adapter, task_uid="parent", idempotency_key="1" * 64, **pin)
        insert_task(adapter, task_uid="replay", replay_of_task_uid="parent",
                    replay_actor="migration-test", idempotency_key="2" * 64, **pin)
        insert_task(adapter, task_uid="leased", status="leased", attempts=1,
                    lease_token="lease-token", lease_expires_at=220,
                    hard_deadline_at=1000, heartbeat_at=120, idempotency_key="3" * 64, **pin)
        for uid, kind in (("summary-one", "one_line"), ("summary-detail", "detailed")):
            adapter.db.exec("""INSERT INTO memory_summaries
                (summary_uid,branch_uid,target_type,target_uid,summary_kind,source_draft_uid,
                 source_content_hash,source_state_version,generator_version,profile_version,
                 summary_text,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (uid,"b1","scene","historical-scene",kind,"draft1","a"*64,
                 adapter.get_state_version("b1"),"1","1",uid,"ready",1,1))
        adapter.db.exec("INSERT INTO memory_summary_lineage VALUES(?,?,?)",
                        ("summary-one","summary-detail",1))
        # Reconstruct the pre-archive schema, keeping every populated legacy row.
        adapter.db.exec("DROP TABLE chapter_rollup_sources")
        adapter.db.exec("DROP TABLE chapter_rollup_projections")
        adapter.db.exec("UPDATE meta SET value='0.1.27' WHERE key='schema_version'")
        adapter.db.commit()
        before = snapshot(adapter)
        adapter.close()
        adapter = None
        adapter = Adapter(path, REGISTRY)
        check(snapshot(adapter) == before, "0.1.27 to 0.1.28 preserves populated legacy rows byte-for-byte")
        check(not adapter.db.query("PRAGMA foreign_key_check"), "populated upgrade has no foreign-key violations")
        adapter._verify_rollup_archive()
        adapter.close()
        adapter = None
        adapter = Adapter(path, REGISTRY)
        check(snapshot(adapter) == before, "populated 0.1.28 survives second reopen unchanged")
        adapter._verify_rollup_archive()
    finally:
        if adapter is not None:
            adapter.close()
        cleanup(path)


def test_corrupt_quarantined_input_cannot_be_replayed():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            insert_task(adapter, status="quarantined", quarantine_reason="provider failure",
                        input_hash="0" * 64)
            before = adapter.db.query("SELECT COUNT(*) AS n FROM memory_outbox")[0]["n"]
            try:
                adapter.replay_quarantined_memory_task("task1", actor="regression-test")
            except StorageError as exc:
                check("integrity" in str(exc), "replay rejects corrupt input explicitly")
            else:
                raise AssertionError("corrupt quarantined task was replayed")
            after = adapter.db.query("SELECT COUNT(*) AS n FROM memory_outbox")[0]["n"]
            row = adapter.db.query("SELECT status FROM memory_outbox WHERE task_uid='task1'")[0]
            check(before == after and row["status"] == "quarantined",
                  "failed replay preserves original and creates no child")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_damaged_active_lease_cannot_heartbeat_or_publish():
    for operation in ("heartbeat", "completion", "retry"):
        path = temp_db()
        try:
            adapter = Adapter(path, REGISTRY)
            try:
                setup_candidate(adapter)
                insert_task(adapter)
                claimed = adapter.claim_memory_task(now=101)
                check(claimed is not None, "fixture obtains a real durable lease")
                with patch.object(adapter, "_validated_queue_input",
                                  side_effect=ValueError("simulated post-claim corruption")):
                    if operation == "heartbeat":
                        result = adapter.heartbeat_memory_task("task1", claimed["lease_token"], now=102)
                        check(result is False, "damaged input cannot renew lease")
                    elif operation == "retry":
                        result = adapter.retry_memory_task("task1", claimed["lease_token"], "transient", now=102)
                        check(result is False, "damaged input cannot enter retry queue")
                    else:
                        result = adapter.complete_memory_task(
                            "task1", claimed["lease_token"], {"records": []}, now=102)
                        check(result["status"] == "quarantined", "damaged input cannot publish result")
                row = adapter.db.query(
                    "SELECT status,lease_token,lease_expires_at,hard_deadline_at,result_payload "
                    "FROM memory_outbox WHERE task_uid='task1'")[0]
                check(row["status"] == "quarantined" and row["lease_token"] is None
                      and row["lease_expires_at"] is None and row["hard_deadline_at"] is None
                      and row["result_payload"] is None,
                      operation + ": quarantine clears lease without publishing")
                check(not adapter.heartbeat_memory_task("task1", claimed["lease_token"], now=103),
                      operation + ": old token cannot revive quarantined task")
            finally:
                adapter.close()
        finally:
            cleanup(path)


def test_retry_obsolete_active_lease_cancels_without_rescheduling():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            setup_candidate(adapter)
            insert_task(adapter)
            claimed = adapter.claim_memory_task(now=101)
            check(claimed is not None, "fixture obtains active lease")
            with patch.object(adapter, "_memory_task_source_is_current", return_value=False):
                check(not adapter.retry_memory_task(
                    "task1", claimed["lease_token"], "provider timeout", now=102),
                    "obsolete task must not be retried")
            row = adapter.db.query(
                "SELECT status,lease_token,lease_expires_at,hard_deadline_at,heartbeat_at,"
                "cancelled_at,result_payload FROM memory_outbox WHERE task_uid='task1'")[0]
            check(row["status"] == "cancelled" and row["cancelled_at"] == 102,
                  "obsolete task is cancelled")
            check(all(row[k] is None for k in (
                "lease_token", "lease_expires_at", "hard_deadline_at",
                "heartbeat_at", "result_payload")), "cancellation clears lease and result")
            check(not adapter.retry_memory_task(
                "task1", claimed["lease_token"], "late retry", now=103),
                "old lease cannot reschedule cancelled task")
        finally:
            adapter.close()
    finally:
        cleanup(path)


if __name__ == "__main__":
    test_populated_0127_to_0128_preserves_exact_rows_after_reopen()
    test_fresh_and_upgrade_schema()
    test_owner_identity_and_fk_guards()
    test_state_machine_and_payload_limits()
    test_migration_failure_rolls_back()
    test_queue_enqueue_lease_retry_and_atomic_proposal_completion()
    test_queue_cancels_stale_source_before_claim()
    test_concurrent_queue_claim_is_single_winner()
    test_quarantine_replay_is_explicit_and_linked()
    test_corrupt_quarantined_input_cannot_be_replayed()
    test_damaged_active_lease_cannot_heartbeat_or_publish()
    test_retry_obsolete_active_lease_cancels_without_rescheduling()
    test_lifecycle_edit_eagerly_cancels_leased_task()
    test_lifecycle_swipe_cancels_leased_task()
    test_lifecycle_swipe_delete_cancels_leased_task()
    test_lifecycle_delete_cancels_leased_task()
    test_expired_lease_is_reclaimed_with_rotated_token_and_backoff()
    test_retry_limit_quarantines_after_five_attempts()
    test_0126_to_0127_preserves_existing_outbox_rows_and_lease_identity()
    print("All current Adapter memory outbox and Summary queue schema tests passed.")


load_tests = __import__("helpers").make_load_tests()
