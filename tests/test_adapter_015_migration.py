"""Deterministic schema migration tests for the current Adapter release.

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

LEGACY_SQL = ROOT / "tests" / "fixtures" / "novelforge_adapter_0.1.4.sql"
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


def test_upgrade_014_preserves_rows():
    path = temp_db()
    try:
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(LEGACY_SQL.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO meta(key,value) VALUES('schema_version','0.1.4')")
        conn.execute("INSERT INTO branches(branch_uid,story_uid,chat_uid,created_at,state_version) "
                     "VALUES('b1','story1','chat1',1,7)")
        conn.execute("INSERT INTO messages(message_uid,branch_uid,current_revision) "
                     "VALUES('m1','b1',2)")
        conn.execute(
            "INSERT INTO events(event_uid,branch_uid,seq,actors,action,outcome,consequence,priority,"
            "source_message_uid,content_hash,lifecycle_state) "
            "VALUES('evt-legacy','b1',3,'[]','legacy action','legacy outcome','legacy consequence',"
            "'P2','m1','legacy-hash','active')"
        )
        conn.commit()
        conn.close()

        adapter = Adapter(path, REGISTRY)
        try:
            check(adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'"
            )[0]["value"] == SCHEMA_VERSION, "0.1.4 database upgrades to current schema")
            event = adapter.db.query(
                "SELECT event_uid,content_hash,source_swipe_uid,source_revision "
                "FROM events WHERE event_uid='evt-legacy'"
            )[0]
            check(event["event_uid"] == "evt-legacy" and event["content_hash"] == "legacy-hash",
                  "legacy event identity and payload hash preserved")
            check(event["source_swipe_uid"] is None and event["source_revision"] is None,
                  "unknown historical swipe and revision remain unknown")
            check(adapter.get_state_version("b1") == 7, "branch state_version preserved")
            check(adapter.db.query(
                "SELECT current_revision FROM messages WHERE message_uid='m1'"
            )[0]["current_revision"] == 2, "message revision preserved")
            adapter._migrate()
            adapter._verify_structure()
            check(True, "second migration call is idempotent")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_upgrade_022_adds_epistemic_columns_without_reclassifying_legacy_rows():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        adapter.ensure_branch("b-legacy", "story-legacy", "chat-legacy")
        adapter.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,"
            "cause,certainty,assertion_status,lifecycle_state,known_by,links,source,reveal_condition,"
            "record_version,source_revision,content_hash) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("rec-legacy", "b-legacy", "b-legacy|knowledge:chr_a|belief|E1|sw1",
             "knowledge", "belief", "mutable", "legacy belief", "disproved", "active",
             "active", '["chr_a"]', "", "legacy source", "", 1, 1, "legacy-hash"))
        # Recreate the actual 0.2.2 layout. The new columns have no trigger/FK dependents.
        adapter.db.exec("ALTER TABLE ledger DROP COLUMN visibility")
        adapter.db.exec("ALTER TABLE ledger DROP COLUMN epistemic_role")
        adapter.db.exec("UPDATE meta SET value='0.2.2' WHERE key='schema_version'")
        adapter.db.commit()
        adapter.close()
        adapter = Adapter(path, REGISTRY)
        try:
            row = adapter.db.query(
                "SELECT visibility,epistemic_role,certainty,known_by,record_version "
                "FROM ledger WHERE record_uid='rec-legacy'")[0]
            check(row["visibility"] == "character" and row["epistemic_role"] == "unspecified",
                  "0.2.2 Ledger rows receive conservative character/unspecified defaults")
            check(row["certainty"] == "disproved" and row["known_by"] == '["chr_a"]' and
                  row["record_version"] == 1,
                  "epistemic migration preserves legacy payload, certainty and record version")
            check(adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"] == SCHEMA_VERSION,
                  "0.2.2 database upgrades to current epistemic schema version")
            check(not adapter.db.query("PRAGMA foreign_key_check"),
                  "epistemic migration preserves foreign-key integrity")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_epistemic_migration_failure_rolls_back_ddl_and_version():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        adapter.db.exec("ALTER TABLE ledger DROP COLUMN visibility")
        adapter.db.exec("ALTER TABLE ledger DROP COLUMN epistemic_role")
        adapter.db.exec("UPDATE meta SET value='0.2.2' WHERE key='schema_version'")
        adapter.db.commit()

        def fail_verify():
            raise StorageError("injected 0.2.3 verification failure")

        adapter._verify_structure = fail_verify
        failed = False
        try:
            adapter._migrate(write_version=True)
        except StorageError as exc:
            failed = "injected 0.2.3 verification failure" in str(exc)
        columns = {row["name"] for row in adapter.db.query("PRAGMA table_info(ledger)")}
        version = adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
        check(failed and "visibility" not in columns and "epistemic_role" not in columns,
              "failed 0.2.3 migration rolls back both Ledger columns")
        check(version == "0.2.2", "failed 0.2.3 migration preserves prior schema marker")
        adapter.close()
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


def test_migration_failure_rolls_back_ddl_and_version():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            adapter.db.exec("UPDATE meta SET value='0.1.18' WHERE key='schema_version'")
            adapter.db.commit()

            def fail_after_ddl():
                adapter.db.exec("CREATE TABLE migration_failure_probe(id INTEGER PRIMARY KEY)")
                raise StorageError("injected migration failure")

            adapter._mig_0119 = fail_after_ddl
            failed = False
            try:
                adapter._migrate()
            except StorageError as exc:
                failed = "injected migration failure" in str(exc)
            tables = {r["name"] for r in adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            version = adapter.db.query(
                "SELECT value FROM meta WHERE key='schema_version'")[0]["value"]
            check(failed and "migration_failure_probe" not in tables,
                  "failed migration rolls back its DDL")
            check(version == "0.1.18", "failed migration preserves prior schema version")
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_writing_audit_rebuilds_keep_foreign_keys_enabled():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            # Confirm no table has an inbound FK to writing_audit. This is
            # why the SQLite table rebuild is safe with enforcement left ON.
            tables = [r["name"] for r in adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            inbound = []
            for table in tables:
                for fk in adapter.db.query("PRAGMA foreign_key_list(%s)" % table):
                    if fk["table"] == "writing_audit":
                        inbound.append((table, fk["from"], fk["to"]))
            check(not inbound, "writing_audit has no inbound foreign-key references")

            adapter.db.begin()
            adapter._mig_0116()
            adapter._mig_0117()
            fk_enabled = adapter.db.query("PRAGMA foreign_keys")[0]["foreign_keys"]
            fk_errors = adapter.db.query("PRAGMA foreign_key_check")
            check(fk_enabled == 1, "writing_audit rebuilds retain FK enforcement inside migration transaction")
            check(not fk_errors, "writing_audit rebuilds pass foreign_key_check with enforcement enabled")
            adapter.db.rollback()
        finally:
            adapter.close()
    finally:
        cleanup(path)


def test_cherry_pick_ledger_audit_migration_and_immutability():
    path = temp_db()
    try:
        adapter = Adapter(path, REGISTRY)
        try:
            row = adapter.db.query(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='cherry_pick_ledger_audit'")
            check(bool(row), "0.1.20 creates Ledger cherry-pick audit table")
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
    test_upgrade_014_preserves_rows()
    test_upgrade_022_adds_epistemic_columns_without_reclassifying_legacy_rows()
    test_epistemic_migration_failure_rolls_back_ddl_and_version()
    test_structure_fails_closed()
    test_migration_failure_rolls_back_ddl_and_version()
    test_writing_audit_rebuilds_keep_foreign_keys_enabled()
    test_cherry_pick_ledger_audit_migration_and_immutability()
    print("All Adapter migration tests passed.")



load_tests = __import__("helpers").make_load_tests()