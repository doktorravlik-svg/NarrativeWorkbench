"""Verified SQLite backup and restore helpers for standalone NovelForge."""
import os
import sqlite3
import tempfile
from pathlib import Path
from novelforge_maintenance import MaintenanceLease, MaintenanceBusyError


class BackupError(RuntimeError):
    pass


def _open_existing_readonly(path, *, immutable=False):
    """Open an existing database without permitting implicit creation or writes."""
    uri = Path(path).resolve().as_uri() + "?mode=ro" + ("&immutable=1" if immutable else "")
    connection = sqlite3.connect(uri, uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        return connection
    except BaseException:
        connection.close()
        raise


def _validate(path, *, immutable=False):
    connection = _open_existing_readonly(path, immutable=immutable)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise BackupError("SQLite integrity_check failed: %s" % (result[0] if result else "no result"))
        foreign = connection.execute("PRAGMA foreign_key_check").fetchall()
        if foreign:
            raise BackupError("SQLite foreign_key_check failed with %d violation(s)" % len(foreign))
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "meta" not in tables or "branches" not in tables:
            raise BackupError("file is not a NovelForge database")
        version = connection.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        if not version:
            raise BackupError("NovelForge schema version marker is missing")
        return {"schema_version": version[0], "integrity": "ok", "foreign_key_violations": 0}
    except sqlite3.DatabaseError as exc:
        raise BackupError("backup is not a readable SQLite database: %s" % exc) from exc
    finally:
        connection.close()


def _sync_file(path):
    """Flush the closed staging database before publishing it."""
    with open(path, "r+b") as handle:
        os.fsync(handle.fileno())


def _sync_directory(path):
    """POSIX directory durability; Windows has no equivalent here."""
    if os.name != "posix":
        return
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copy_database(source, destination, *, immutable=False):
    src = _open_existing_readonly(source, immutable=immutable)
    try:
        dst = sqlite3.connect(str(destination))
    except BaseException:
        src.close()
        raise
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _normalize_staging(path):
    """Publish a self-contained rollback-journal snapshot, never a live WAL."""
    db = sqlite3.connect(str(path))
    try:
        mode = db.execute("PRAGMA journal_mode=DELETE").fetchone()
        if not mode or mode[0].lower() != "delete":
            raise BackupError("cannot normalize staging journal mode")
    finally:
        db.close()


def _reject_same_file(source, destination, message):
    """Reject path aliases, including hard links to the same existing file."""
    if source == destination:
        raise BackupError(message)
    if destination.exists():
        try:
            if os.path.samefile(str(source), str(destination)):
                raise BackupError(message)
        except OSError as exc:
            raise BackupError("cannot establish distinct database files: %s" % exc) from exc


def _reject_hardlinked(path):
    """Replacement must not leave another database pathname on the old inode."""
    if path.exists() and path.stat().st_nlink > 1:
        raise BackupError("cannot replace a hardlinked database: %s" % path)


def _reject_sidecars(path, message):
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise BackupError(message)


def _create_backup_locked(database_path, destination_path):
    """Create a consistent online backup using SQLite's backup API."""
    source = Path(database_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    if not source.is_file():
        raise BackupError("source database does not exist: %s" % source)
    _reject_same_file(source, destination, "backup destination must differ from the active database")
    _reject_hardlinked(destination)
    _reject_sidecars(destination, "close all SQLite processes; destination sidecars prevent safe backup replacement")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=destination.name + ".", suffix=".tmp", dir=str(destination.parent))
    try:
        os.close(fd)
        _copy_database(source, temporary)
        _normalize_staging(temporary)
        validation = _validate(temporary)
        _sync_file(temporary)
        _reject_hardlinked(destination)
        _reject_sidecars(destination, "close all SQLite processes; destination sidecars prevent safe backup replacement")
        os.replace(temporary, destination)
        _sync_directory(destination.parent)
        return {"path": str(destination), **validation}
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _restore_backup_locked(database_path, backup_path, keep_current=True):
    """Validate a backup first, then atomically replace the database file."""
    target = Path(database_path).expanduser().resolve()
    source = Path(backup_path).expanduser().resolve()
    if not source.is_file():
        raise BackupError("backup file does not exist: %s" % source)
    _reject_same_file(source, target, "restore source must differ from the active database")
    _reject_sidecars(source, "close all SQLite processes; snapshot sidecars prevent safe restore")
    _reject_hardlinked(target)
    _reject_sidecars(source, "close all SQLite processes; snapshot sidecars prevent safe restore")
    validation = _validate(source, immutable=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    _reject_sidecars(target, "close all NovelForge processes; SQLite sidecars prevent safe restore")
    fd, temporary = tempfile.mkstemp(prefix=target.name + ".restore.", suffix=".tmp", dir=str(target.parent))
    try:
        os.close(fd)
        _reject_sidecars(source, "close all SQLite processes; snapshot sidecars prevent safe restore")
        _copy_database(source, temporary, immutable=True)
        _reject_sidecars(source, "close all SQLite processes; snapshot sidecars prevent safe restore")
        _normalize_staging(temporary)
        copied_validation = _validate(temporary)
        _sync_file(temporary)
        if copied_validation["schema_version"] != validation["schema_version"]:
            raise BackupError("restored copy schema version changed during copy")
        _reject_hardlinked(target)
        _reject_sidecars(target, "close all NovelForge processes; SQLite sidecars prevent safe restore")
        preserved = None
        if target.exists() and keep_current:
            # Link the original inode before replacement: there is no interval
            # in which the active path is absent. Fail closed on filesystems that
            # cannot create the link; never downgrade to a destructive rename.
            counter = 0
            while True:
                suffix = ".pre-restore" if counter == 0 else ".pre-restore.%d" % counter
                candidate = target.with_name(target.name + suffix)
                try:
                    os.link(str(target), str(candidate))
                    preserved = candidate
                    break
                except FileExistsError:
                    counter += 1
                except OSError as exc:
                    raise BackupError("cannot preserve current database before restore: %s" % exc) from exc
        try:
            # Recheck after preservation, immediately before publication.
            if preserved is None:
                _reject_hardlinked(target)
            else:
                # The preservation link intentionally raises nlink to two.
                if not os.path.samefile(target, preserved) or target.stat().st_nlink != 2:
                    raise BackupError("restore target identity or hardlink count changed")
            _reject_sidecars(source, "close all SQLite processes; snapshot sidecars prevent safe restore")
            _reject_sidecars(target, "close all NovelForge processes; SQLite sidecars prevent safe restore")
            os.replace(temporary, target)
        except Exception:
            if preserved is not None:
                try:
                    os.unlink(str(preserved))
                except OSError:
                    pass  # Retaining an extra original copy is safer than masking the failure.
            raise
        _sync_directory(target.parent)
        return {"path": str(target), "schema_version": copied_validation["schema_version"],
                "integrity": "ok", "foreign_key_violations": 0,
                "preserved_previous_database": str(preserved) if preserved else None}
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def create_backup(database_path, destination_path):
    """Online backup under a cooperative shared source lease."""
    source = Path(database_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    _reject_same_file(source, destination, "backup destination must differ from the active database")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with MaintenanceLease(source), MaintenanceLease(destination, exclusive=True):
            return _create_backup_locked(source, destination)
    except MaintenanceBusyError as exc:
        raise BackupError("close all NovelForge processes; maintenance lease unavailable: %s" % exc) from exc


def restore_backup(database_path, backup_path, keep_current=True):
    """Exclusive lease covers validation, copy, preservation and publication."""
    target = Path(database_path).expanduser().resolve()
    source = Path(backup_path).expanduser().resolve()
    if not source.is_file():
        raise BackupError("backup file does not exist: %s" % source)
    _reject_same_file(source, target, "restore source must differ from the active database")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Nonblocking leases prevent deadlock and snapshot replacement while copying.
        with MaintenanceLease(target, exclusive=True), MaintenanceLease(source):
            return _restore_backup_locked(target, source, keep_current)
    except MaintenanceBusyError as exc:
        raise BackupError("close all NovelForge processes; maintenance lease unavailable: %s" % exc) from exc
