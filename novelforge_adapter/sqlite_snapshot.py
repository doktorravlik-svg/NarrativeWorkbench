"""Verified SQLite online snapshots for maintenance workflows.

Uses only the Python standard library; callers own restore and migration policy.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Callable


def create_verified_snapshot(
    source: str | Path,
    destination: str | Path,
    *,
    pages: int = 256,
    sleep: float = 0.05,
    overwrite: bool = False,
    validate: Callable[[sqlite3.Connection], None] | None = None,
) -> Path:
    """Publish a consistent snapshot only after quick_check and optional validation.

    Online backup includes committed WAL content. The source is opened read-only.
    The destination must be on a filesystem supporting atomic rename/link.
    This does not restore databases or coordinate application maintenance.
    """
    src = Path(source).resolve(strict=True)
    dst = Path(destination).resolve()
    if src == dst:
        raise ValueError("source and destination must differ")
    if pages <= 0 or sleep < 0:
        raise ValueError("invalid backup parameters")
    if not dst.parent.is_dir():
        raise FileNotFoundError(dst.parent)
    if dst.exists() and not overwrite:
        raise FileExistsError(dst)
    fd, name = tempfile.mkstemp(prefix=".nw-backup-", suffix=".sqlite", dir=dst.parent)
    os.close(fd)
    tmp = Path(name)
    try:
        with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as reader:
            with closing(sqlite3.connect(tmp)) as writer:
                reader.backup(writer, pages=pages, sleep=sleep)
        with closing(sqlite3.connect(tmp.as_uri() + "?mode=ro", uri=True)) as check:
            rows = check.execute("PRAGMA quick_check").fetchall()
            if rows != [("ok",)]:
                raise sqlite3.DatabaseError(f"snapshot quick_check failed: {rows!r}")
            if validate is not None:
                validate(check)
        if overwrite:
            os.replace(tmp, dst)
        else:
            # Hard-link publication is atomic and refuses a racing destination.
            os.link(tmp, dst)
            tmp.unlink()
        return dst
    finally:
        tmp.unlink(missing_ok=True)
