# SQLite connection inventory — initial slice (26.12.2026)

Scope: reviewed production files at f628cd2. This is not an exhaustive inventory.

| File | Connection | Initial assessment |
|---|---|---|
| novelforge_adapter/common.py | SQLiteStore, common.py:410 | Central adapter connection; foreign_keys enabled at :435. Verify readback and transaction lifecycle. |
| novelforge_adapter/sqlite_snapshot.py | reader, writer, check :43–46 | Source/check explicitly read-only; staging writer uses default RW connection. Audit FK requirements and validation semantics separately. |
| novelforge_runtime/backup.py | :14, :53–54 | Direct default connections. Review creation and accidental writes on source; migrate to explicit modes where compatible. |
| novelforge_runtime/observer_facade.py | :62 | Direct connection; inspect actual statement access and close semantics before changing mode. |
| novelforge_maintenance.py | No direct sqlite3.connect found in this slice | Verify indirect imports and complete call graph. |

## Acceptance criteria
- Enumerate all production connection sites and indirect wrappers.
- Classify read-only, writable, staging, migration and maintenance connections.
- Explicit read-only URI for existing source databases; avoid silent file creation.
- Enable and verify foreign_keys before writable transactions where relational writes occur.
- Test missing paths, failed configuration, connection cleanup and concurrent maintenance.
- Do not alter backup semantics without separate regression coverage.
