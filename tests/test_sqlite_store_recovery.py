"""Regression: SQLiteStore must recover after a failed COMMIT.

A COMMIT that raises (e.g. SQLITE_BUSY) leaves the SQLite transaction open on
the shared connection. The store must roll it back and release its lock so the
next begin() succeeds instead of failing with
"cannot start a transaction within a transaction".
"""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from novelforge_adapter.common import SQLiteStore, StorageError


class SQLiteStoreRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self, name: str) -> SQLiteStore:
        return SQLiteStore(os.path.join(self._tmp.name, name))

    def test_failed_commit_rolls_back_and_keeps_store_usable(self):
        store = self._store("recovery.db")
        self.addCleanup(store.close)
        store.script("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        store.script("INSERT INTO t (v) VALUES ('seed')")

        store.begin()
        store.exec("INSERT INTO t (v) VALUES ('pending')")

        real_conn = store.conn

        class _FailCommitProxy:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def commit(self):
                raise sqlite3.OperationalError("simulated commit failure")

        store.conn = _FailCommitProxy(real_conn)
        try:
            store.commit()
        except sqlite3.OperationalError:
            pass
        else:
            raise AssertionError("commit() should propagate the OperationalError")
        finally:
            store.conn = real_conn

        # The failed transaction must have been rolled back: 'pending' is gone.
        rows = [r["v"] for r in store.query("SELECT v FROM t ORDER BY id")]
        self.assertEqual(rows, ["seed"], rows)

        # And the store must be usable again (no lingering open transaction/lock).
        store.begin()
        store.exec("INSERT INTO t (v) VALUES ('after')")
        store.commit()
        rows = [r["v"] for r in store.query("SELECT v FROM t ORDER BY id")]
        self.assertEqual(rows, ["seed", "after"], rows)

    def test_failed_commit_and_rollback_never_deadlocks(self):
        """Even if both COMMIT and ROLLBACK raise, the lock must be released.

        The release lives in a finally block, so a failing rollback cannot leave
        the store locked forever.
        """
        store = self._store("deadlock.db")
        self.addCleanup(store.close)
        store.script("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        store.begin()
        store.exec("INSERT INTO t (v) VALUES ('pending')")

        real_conn = store.conn

        class _FailAllProxy:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def commit(self):
                raise sqlite3.OperationalError("simulated commit failure")

            def rollback(self):
                raise sqlite3.OperationalError("simulated rollback failure")

        store.conn = _FailAllProxy(real_conn)
        try:
            with self.assertRaises(StorageError):
                store.commit()
        finally:
            store.conn = real_conn

        # The lock must be released, but the uncertain connection must be
        # quarantined: no later statement or transaction may reuse it.
        self.assertTrue(store.lock.acquire(timeout=1), "lock leaked after failed commit+rollback")
        store.lock.release()
        with self.assertRaisesRegex(StorageError, "quarantined"):
            store.query("SELECT 1")
        with self.assertRaisesRegex(StorageError, "quarantined"):
            store.begin()


if __name__ == "__main__":
    unittest.main()