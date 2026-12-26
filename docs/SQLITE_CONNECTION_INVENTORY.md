# SQLite connection inventory — Package 4A

Evidence checkpoint: d0ba5eb; source changes for FK readback follow that checkpoint.
This is a source audit, not proof of complete indirect coverage.

## Verified direct connection sites

| File | Ownership / purpose | Maintenance and safety |
|---|---|---|
| novelforge_adapter/common.py:397–435 | SQLiteStore primary writable connection | Shared lease before open through close; WAL, synchronous NORMAL, explicit FK ON; startup now verifies FK readback. |
| novelforge_adapter/sqlite_snapshot.py:43–46 | Read-only source, temporary writable destination, read-only validation | Explicit close; online backup and quick_check; helper does not acquire maintenance lease. Caller owns coordination. |
| novelforge_runtime/backup.py | Read-only source and writable staging/destination | Shared source / exclusive destination or restore target via backup API; immutable source only in restore after sidecar checks. |
| novelforge_runtime/observer_facade.py | Short-lived optional metadata read/write | Scoped shared lease, explicit close, URI mode=rw prevents implicit database creation; failures remain optional. |
| novelforge_maintenance.py | No sqlite3 connection | Cooperative file lease only; persistent lock inode. |

## Verified entry-point delegation

| Entry point | Source evidence |
|---|---|
| novelforge_adapter/__init__.py | Adapter constructs SQLiteStore. |
| novelforge_runtime/cli.py | Backup/restore call backup API; ordinary commands construct Adapter. |
| novelforge_runtime/web.py | Backup route delegates to backup API; server ownership/shutdown requires separate lifecycle audit. |
| novelforge_runtime/rolling_backup.py | Delegates to create_backup. |
| sillytavern-server-plugin/worker.py | Constructs Adapter, not a separate direct SQLite connection. |
| schema.py, placement_backfill.py, runtime.py, mcp_server.py, diagnostics.py, importer.py, exporter.py, token_usage.py, plugin memory_inference.py | Inspected for sqlite3 / SQLiteStore / Adapter constructor references; no direct sqlite3 connection found in inspected source. This is not proof against indirect dynamic calls. |

## Remaining audit and acceptance criteria

- Enumerate all remaining production files, historical standalone scripts and tools; distinguish shipped code from compatibility artifacts.
- Trace all callers of create_verified_snapshot and verify caller-level lease ownership before source access and destination publication.
- Inspect web server shutdown and worker lifetime for close-before-restore guarantees.
- Verify foreign_keys before relational writes; do not apply writable pragmas indiscriminately to read-only snapshots.
- Test missing paths, failed configuration, connection cleanup and concurrent maintenance.
- External SQLite clients, path aliases, network filesystems and physical power-loss durability remain outside the current guarantee.
