"""Small cross-platform inter-process file locks and atomic text replacement.

Lock files are stable siblings of their data files and are never replaced.
The OS releases locks when a process exits or crashes.
"""
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

_LOCAL = threading.local()
_PATH_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS = {}


class FileLockTimeout(TimeoutError):
    pass


@contextmanager
def interprocess_lock(path, timeout=10.0, poll_interval=0.05):
    """Lock *path* across processes (POSIX flock / Windows msvcrt).

    Nested acquisitions of the same canonical path in one thread are
    re-entrant. A process-wide thread guard prevents same-process races.
    """
    target = str(Path(path).expanduser().resolve())
    lock_path = target + ".lock"
    held = getattr(_LOCAL, "held", None)
    if held is None:
        held = _LOCAL.held = {}
    if target in held:
        held[target] += 1
        try:
            yield
        finally:
            held[target] -= 1
        return

    deadline = time.monotonic() + max(0.0, float(timeout))
    Path(lock_path).parent.mkdir(parents=True, exist_ok=True)
    with _PATH_LOCKS_GUARD:
        path_guard = _PATH_LOCKS.setdefault(target, threading.RLock())
    with path_guard:
        stream = open(lock_path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                if not stream.read(1):
                    stream.seek(0)
                    stream.write(b"0")
                    stream.flush()
                acquired = False
                while time.monotonic() <= deadline:
                    try:
                        stream.seek(0)
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                        acquired = True
                        break
                    except OSError:
                        time.sleep(poll_interval)
                if not acquired:
                    raise FileLockTimeout("timed out waiting for file lock: " + lock_path)
                unlock = lambda: (stream.seek(0), msvcrt.locking(
                    stream.fileno(), msvcrt.LK_UNLCK, 1))
            else:
                import fcntl
                acquired = False
                while time.monotonic() <= deadline:
                    try:
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        acquired = True
                        break
                    except BlockingIOError:
                        time.sleep(poll_interval)
                if not acquired:
                    raise FileLockTimeout("timed out waiting for file lock: " + lock_path)
                unlock = lambda: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
            held[target] = 1
            try:
                yield
            finally:
                held.pop(target, None)
                unlock()
        finally:
            stream.close()


def atomic_write_text(path, content, encoding="utf-8"):
    """Replace a text file atomically using a same-directory temporary file."""
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        if os.name != "nt":
            try:
                directory_fd = os.open(str(target.parent), os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
