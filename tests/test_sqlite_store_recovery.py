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

    def test_foreign_keys_are_enabled_and_enforced(self):
        store = self._store("foreign-keys.db")
        self.addCleanup(store.close)
        self.assertEqual(store.query("PRAGMA foreign_keys")[0][0], 1)
        store.script("CREATE TABLE parent(id INTEGER PRIMARY KEY)")
        store.script("CREATE TABLE child(parent_id INTEGER REFERENCES parent(id))")
        with self.assertRaises(sqlite3.IntegrityError):
            store.exec("INSERT INTO child VALUES (42)")
        self.assertEqual(store.query("SELECT * FROM child"), [])

    def test_failed_foreign_key_readback_closes_connection_and_releases_lease(self):
        from unittest.mock import patch
        from novelforge_maintenance import MaintenanceLease
        real_connect = sqlite3.connect
        opened = []
        class CursorProxy:
            def fetchone(self):
                return (0,)
        class ConnectionProxy:
            def __init__(self, inner):
                self.inner = inner
                self.closed = False
            def __setattr__(self, key, value):
                if key == "row_factory" and "inner" in self.__dict__:
                    self.inner.row_factory = value
                else:
                    object.__setattr__(self, key, value)
            def execute(self, sql, *args):
                if sql == "PRAGMA foreign_keys":
                    return CursorProxy()
                return self.inner.execute(sql, *args)
            def close(self):
                self.inner.close()
                self.closed = True
        def connect(*args, **kwargs):
            proxy = ConnectionProxy(real_connect(*args, **kwargs))
            opened.append(proxy)
            return proxy
        path = os.path.join(self._tmp.name, "failed-config.db")
        with patch("novelforge_adapter.common.sqlite3.connect", side_effect=connect):
            with self.assertRaisesRegex(StorageError, "foreign key enforcement"):
                SQLiteStore(path)
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        with MaintenanceLease(path, exclusive=True):
            pass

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


    def test_begin_failure_releases_lock_and_can_be_retried(self):
        store = self._store("begin-failure.db")
        self.addCleanup(store.close)
        store.script("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")

        real_conn = store.conn

        class _FailBeginProxy:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def execute(self, sql, params=()):
                if sql == "BEGIN IMMEDIATE":
                    raise sqlite3.OperationalError("simulated begin failure")
                return self._inner.execute(sql, params)

        store.conn = _FailBeginProxy(real_conn)
        try:
            with self.assertRaisesRegex(sqlite3.OperationalError, "begin failure"):
                store.begin()
        finally:
            store.conn = real_conn

        self.assertTrue(store.lock.acquire(timeout=1), "lock leaked after failed BEGIN")
        store.lock.release()
        store.begin()
        store.exec("INSERT INTO t (v) VALUES ('retry')")
        store.commit()
        self.assertEqual([r["v"] for r in store.query("SELECT v FROM t")], ["retry"])

    def test_explicit_rollback_failure_quarantines_and_releases_lock(self):
        store = self._store("rollback-failure.db")
        self.addCleanup(store.close)
        store.script("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        store.begin()
        store.exec("INSERT INTO t (v) VALUES ('uncertain')")

        real_conn = store.conn

        class _FailRollbackProxy:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def rollback(self):
                raise sqlite3.OperationalError("simulated rollback failure")

        store.conn = _FailRollbackProxy(real_conn)
        try:
            with self.assertRaisesRegex(StorageError, "quarantined"):
                store.rollback()
        finally:
            store.conn = real_conn

        self.assertTrue(store.lock.acquire(timeout=1), "lock leaked after failed ROLLBACK")
        store.lock.release()
        with self.assertRaisesRegex(StorageError, "quarantined"):
            store.query("SELECT 1")
        with self.assertRaisesRegex(StorageError, "quarantined"):
            store.begin()

    def test_closed_store_rejects_all_database_operations_but_close_is_idempotent(self):
        store = self._store("closed.db")
        store.close()
        store.close()

        operations = (
            lambda: store.exec("SELECT 1"),
            lambda: store.query("SELECT 1"),
            lambda: store.script("SELECT 1"),
            store.begin,
            store.commit,
            store.rollback,
        )
        for operation in operations:
            with self.subTest(operation=operation):
                with self.assertRaisesRegex(StorageError, "closed"):
                    operation()



if __name__ == "__main__":
    unittest.main()
