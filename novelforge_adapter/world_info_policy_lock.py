"""Cross-store cooperative lock shared with the SillyTavern server plugin.

The lock is intentionally fail-fast. Unknown/stale locks are never reclaimed
automatically; operator recovery remains required after a process crash.
"""
from __future__ import annotations

import os
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def world_info_policy_writer_lock(registry_path: str):
    if not isinstance(registry_path, str) or not registry_path.strip():
        raise RuntimeError("World Info policy registry path is required")
    lock_path = Path(registry_path + ".lock")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = None
    identity = None
    try:
        fd = os.open(lock_path, flags, 0o600)
        stat = os.fstat(fd)
        identity = (stat.st_dev, stat.st_ino)
        payload = memoryview(f"pid={os.getpid()}\n".encode("ascii"))
        while payload:
            written = os.write(fd, payload)
            if written <= 0:
                raise OSError("short write while recording World Info lock owner")
            payload = payload[written:]
        os.fsync(fd)
        yield
    except BaseException as error:
        primary = error
    else:
        primary = None
    cleanup = []
    if fd is not None:
        try:
            os.close(fd)
        except OSError as error:
            cleanup.append(error)
        try:
            current = lock_path.stat()
            if identity == (current.st_dev, current.st_ino):
                lock_path.unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            cleanup.append(error)
    if primary is not None:
        for error in cleanup:
            if hasattr(primary, "add_note"):
                primary.add_note(f"World Info lock cleanup failed: {error}")
        raise primary
    if cleanup:
        raise OSError("World Info policy lock cleanup failed: " + "; ".join(str(e) for e in cleanup)) from cleanup[0]
