"""Cooperative local-file maintenance leases. Never unlink the lock inode."""
import os
from pathlib import Path


class MaintenanceBusyError(OSError):
    """Another cooperating process holds an incompatible maintenance lease."""


class MaintenanceLease:
    def __init__(self, database_path, *, exclusive=False):
        self._fd = None
        if os.fspath(database_path) == ":memory:":
            return
        path = Path(database_path).expanduser().resolve()
        lock_path = path.with_name(path.name + ".maintenance.lock")
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            if os.name == "nt":
                self._windows_lock(fd, exclusive, False)
            elif os.name == "posix":
                import fcntl
                fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            else:
                raise OSError("unsupported maintenance locking platform: " + os.name)
        except OSError as exc:
            os.close(fd)
            raise MaintenanceBusyError("cannot acquire maintenance lease for %s: %s" % (path, exc)) from exc
        self._fd = fd

    @staticmethod
    def _windows_lock(fd, exclusive, unlock):
        import ctypes
        from ctypes import wintypes
        import msvcrt

        class Overlapped(ctypes.Structure):
            _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                        ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                        ("hEvent", wintypes.HANDLE)]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = msvcrt.get_osfhandle(fd)
        overlapped = Overlapped()
        if unlock:
            fn = kernel.UnlockFileEx
            fn.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                           wintypes.DWORD, ctypes.POINTER(Overlapped)]
            ok = fn(handle, 0, 1, 0, ctypes.byref(overlapped))
        else:
            fn = kernel.LockFileEx
            fn.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                           wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped)]
            flags = 1 | (2 if exclusive else 0)
            ok = fn(handle, flags, 0, 1, 0, ctypes.byref(overlapped))
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            if os.name == "nt":
                self._windows_lock(fd, False, True)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
