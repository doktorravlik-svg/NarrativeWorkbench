"""Deterministic schema/bootstrap tests for the current Adapter release.

Historical 0.1.x -> 0.2.x stepwise migrations were squashed into the 0.2.11
bootstrap. This file keeps fresh-schema contracts and fail-closed version gate
checks.

Run from repository root:
    python tests/test_adapter_015_migration.py
"""
import os
import sqlite3
import tempfile
import sys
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


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS", message)


def test_fresh_schema():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            check(bool(SCHEMA_VERSION), "adapter schema version is declared")
            check(adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'"
            )[0]["value"] == SCHEMA_VERSION, "fresh database version marker")
            adapter._verify_structure()
            check(True, "fresh schema structural and foreign-key verification")
            graph_indexes = {r["name"] for r in adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='index'")}
            required_graph_indexes = {
                "idx_entities_branch_name", "idx_ledger_branch_entity_lifecycle",
                "idx_ledger_branch_event_lifecycle", "idx_init_branch_entity_lifecycle",
                "idx_record_deps_child_parent",
            }
            check(required_graph_indexes.issubset(graph_indexes),
                  "0.1.26 creates all branch-leading cross-domain graph indexes")
            expected_columns = {
                "idx_entities_branch_name": ["branch_uid", "normalized_name", "entity_uid"],
                "idx_ledger_branch_entity_lifecycle": ["branch_uid", "lifecycle_state", "entity_uid", "record_uid"],
                "idx_ledger_branch_event_lifecycle": ["branch_uid", "lifecycle_state", "ref_event_uid", "record_uid"],
                "idx_init_branch_entity_lifecycle": ["branch_uid", "lifecycle_state", "entity_id", "card_uid"],
                "idx_record_deps_child_parent": ["child_record_uid", "parent_record_uid"],
            }
            for index_name, columns in expected_columns.items():
                actual = [row["name"] for row in adapter.db.query(
                    "PRAGMA index_info(" + index_name + ")")]
                check(actual == columns, index_name + " has the expected composite column order")
            tables = {r["name"] for r in adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            check("message_revisions" in tables and "scene_state" in tables,
                  "source registry, scene_state and manuscript structure exist")
            check({"cherry_pick_ledger_audit","record_dep_audit","writing_freeform_documents","writing_freeform_drafts","writing_freeform_state",
                   "writing_freeform_audit"}.issubset(tables),
                  "freeform manuscript and dependency audit schema migrated")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_old_schema_version_rejected_fail_closed():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        adapter.db.exec("UPDATE meta SET value='0.2.10' WHERE key='schema_version'")
        adapter.db.commit()
        adapter.close()
        failed = False
        try:
            Adapter(path, REGISTRY)
        except StorageError as exc:
            failed = "unsupported schema version" in str(exc) and "0.2.10" in str(exc)
        check(failed, "old schema version is rejected fail-closed")
    finally:
        cleanup(path)


def test_missing_schema_version_rejected_fail_closed():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        adapter.db.exec("DELETE FROM meta WHERE key='schema_version'")
        adapter.db.commit()
        adapter.close()
        failed = False
        try:
            Adapter(path, REGISTRY)
        except StorageError as exc:
            failed = "unsupported schema version" in str(exc) and "None" in str(exc)
        check(failed, "missing schema version is rejected fail-closed")
    finally:
        cleanup(path)


def test_structure_fails_closed():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            adapter.db.exec("DROP TABLE scene_state")
            failed = False
            try:
                adapter._verify_structure()
            except StorageError as exc:
                failed = "scene_state" in str(exc)
            check(failed, "missing scene_state fails structural verification")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_cherry_pick_ledger_audit_immutability():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            row = adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='cherry_pick_ledger_audit'")
            check(bool(row), "cherry_pick_ledger_audit table exists")
            adapter.ensure_branch("b1", "story-audit", "chat-audit")
            adapter.db.exec(
                "INSERT INTO cherry_pick_ledger_audit "
                "(audit_uid,source_branch_uid,target_branch_uid,source_record_uid,"
                "target_record_uid,source_component_hash,target_record_map,reason,created_at) "
                "VALUES ('audit-test','b1','b1','source','target','hash','{}','reason',1)")
            update_failed = False
            try:
                adapter.db.exec("UPDATE cherry_pick_ledger_audit SET reason='tampered' WHERE audit_uid='audit-test'")
            except Exception:
                update_failed = True
            delete_failed = False
            try:
                adapter.db.exec("DELETE FROM cherry_pick_ledger_audit WHERE audit_uid='audit-test'")
            except Exception:
                delete_failed = True
            check(update_failed and delete_failed, "Ledger cherry-pick audit is append-only")
        finally:
            adapter.close()
    finally:
        cleanup(path)


if __name__ == "__main__":
    test_fresh_schema()
    test_old_schema_version_rejected_fail_closed()
    test_missing_schema_version_rejected_fail_closed()
    test_structure_fails_closed()
    test_cherry_pick_ledger_audit_immutability()
    print("All Adapter schema/bootstrap tests passed.")


load_tests = __import__("helpers").make_load_tests()
