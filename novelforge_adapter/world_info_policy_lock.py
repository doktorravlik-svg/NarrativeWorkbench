"""Cross-store cooperative lock shared with the SillyTavern server plugin.

The lock is intentionally fail-fast. Unknown/stale locks are never reclaimed
automatically; operator recovery remains required after a process crash.
"""
from __future__ import annotations

import os
import stat
import json
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def world_info_policy_writer_lock(registry_path: str):
    if not isinstance(registry_path, str) or not registry_path.strip():
        raise RuntimeError("World Info policy registry path is required")
    registry = Path(registry_path)
    if not registry.is_absolute():
        raise RuntimeError("World Info policy registry path must be absolute")
    lock_path = Path(str(registry) + ".lock")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = None
    identity = None
    try:
        fd = os.open(lock_path, flags, 0o600)
        opened_stat = os.fstat(fd)
        identity = (opened_stat.st_dev, opened_stat.st_ino)
        owner = {"version": 1, "pid": os.getpid(), "host": socket.gethostname(),\n                 "nonce": uuid.uuid4().hex, "created_at": datetime.now(timezone.utc).isoformat()}\n        payload = memoryview(json.dumps(owner, separators=(",", ":")).encode("utf-8"))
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
            current = lock_path.lstat()
            if stat.S_ISREG(current.st_mode) and identity == (current.st_dev, current.st_ino):
                lock_path.unlink()
            else:
                cleanup.append(OSError("World Info lock identity changed; refusing to unlink"))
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
