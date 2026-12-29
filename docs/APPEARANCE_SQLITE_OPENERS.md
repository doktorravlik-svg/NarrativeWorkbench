# SQLite opener inventory (2026-12-29)

Append-only inventory of every `sqlite3.connect` call site in the runtime
(non-test) code and whether it takes/observes a `MaintenanceLease`.

## Adapter (novelforge_adapter)

1. `common.py` (`sqlite3.Store.__init__`, line ~474)
   - `self._maintenance_lease = MaintenanceLease(path)` is created **before**
     `sqlite3.connect(path, **connect_options)`.
   - The lease is held through connection configuration, all adapter
     operations, and closed on `Store.close()`.
   - This is the main Adapter DB connection; it takes the shared lease.

2. `sqlite_snapshot.py` (`create_verified_snapshot`, line ~44)
   - Two connections: `reader` (URI `mode=ro`) and `writer`
     (temp file), both wrapped in `closing(...)`.
   - No `MaintenanceLease`.
   - Read-only reader never writes; writer targets a temporary file.
   - Snapshot is a consistent copy for restore/verification, not an
     active Adapter connection.

## Runtime (novelforge_runtime)

3. `backup.py`
   - `_open_existing_readonly()` (line 16): `sqlite3.connect(uri, uri=True)`
     with `?mode=ro`; then `PRAGMA query_only=ON`. No lease.
   - `_copy_database()` (line 67): `sqlite3.connect(str(destination))`.
     No lease (destination is a temp file created by the caller).
   - `create_backup()` (line ~221): `with MaintenanceLease(source),
     MaintenanceLease(destination, exclusive=True):` around
     `_create_backup_locked`.
   - `restore_backup()` (line ~237): `with MaintenanceLease(target,
     exclusive=True), MaintenanceLease(source):` around
     `_restore_backup_locked`.
   - `_normalize_staging()` (line 80): connects to a temp file only.

4. `observer_facade.py` (`RuntimeObserverFacade._connect`, line ~61)
   - `with MaintenanceLease(self.db_path):` wraps the scoped
     `sqlite3.connect(uri, uri=True, timeout=2)` with `?mode=rw`.
   - Connection closes when the context exits; lease released there.

## Remaining open items (next tasks)

- `web.py` observer database acceptance path (explicit flag/port).
- Runtime worker `Adapter` connection opening (confirm it uses the
  `sqlite3.Store` lease path).
- Hard-link alias checks (`os.path.samefile`, inode/file-id verification
  before restore/delete).
- Sidecar (`-wal`, `-shm`, `-journal`) race guards after final checks
  (defense-in-depth re-check inside exclusive maintenance lock).
- Network filesystem (SMB/NFS) fail-closed policy.
- Physical power-loss durability documentation.
- Help boundary statement: «только локальный диск, закрытые/кооперативные клиенты».
