"""Regression tests for revision-scoped recursive edit invalidation."""
import sqlite3
import unittest
from novelforge_adapter.lifecycle import LifecycleMixin


class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE ledger(record_uid TEXT PRIMARY KEY, branch_uid TEXT,
                source_message_uid TEXT, source_swipe_uid TEXT, source_revision INTEGER,
                lifecycle_state TEXT);
            CREATE TABLE record_deps(parent_record_uid TEXT, child_record_uid TEXT);
        """)

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def exec(self, sql, params=()):
        return self.conn.execute(sql, params)


class Cascade(LifecycleMixin):
    def __init__(self):
        self.db = DB()


class LifecycleCascadeEditTests(unittest.TestCase):
    def test_invalidated_old_revision_cascades_but_new_revision_and_other_branch_do_not(self):
        c = Cascade()
        rows = [
            ("old", "b1", "m1", "s1", 1, "invalidated"),
            ("child", "b1", "m2", "s2", 1, "active"),
            ("grand", "b1", "m3", "s3", 1, "inactive"),
            ("new", "b1", "m1", "s4", 2, "invalidated"),
            ("newchild", "b1", "m4", "s5", 2, "active"),
            ("foreign", "b2", "m5", "s6", 1, "active"),
        ]
        c.db.conn.executemany("INSERT INTO ledger VALUES(?,?,?,?,?,?)", rows)
        c.db.conn.executemany("INSERT INTO record_deps VALUES(?,?)",
            [("old","child"),("child","grand"),("grand","child"),
             ("new","newchild"),("old","foreign")])
        c._invalidate_dependents("b1", "m1", parent_states=("invalidated",), before_revision=2)
        states = dict(c.db.conn.execute("SELECT record_uid,lifecycle_state FROM ledger"))
        self.assertEqual(states["child"], "invalidated")
        self.assertEqual(states["grand"], "invalidated")
        self.assertEqual(states["newchild"], "active")
        self.assertEqual(states["foreign"], "active")

    def test_edit_dependency_roots_are_swipe_scoped(self):
        c = Cascade()
        c.db.conn.executemany("INSERT INTO ledger VALUES(?,?,?,?,?,?)", [
            ("p1","b","m","s1",1,"invalidated"),("p2","b","m","s2",1,"invalidated"),
            ("c1","b","x","s1",1,"active"),("c2","b","x","s2",1,"active")])
        c.db.conn.executemany("INSERT INTO record_deps VALUES(?,?)",[("p1","c1"),("p2","c2")])
        c._invalidate_dependents("b","m","s1",parent_states=("invalidated",),before_revision=2)
        states = dict(c.db.conn.execute("SELECT record_uid,lifecycle_state FROM ledger"))
        self.assertEqual(states["c1"],"invalidated")
        self.assertEqual(states["c2"],"active")

    def test_default_tombstone_and_swipe_filter_remain_compatible(self):
        c = Cascade()
        c.db.conn.executemany("INSERT INTO ledger VALUES(?,?,?,?,?,?)", [
            ("p1","b","m","s1",1,"tombstoned"),("p2","b","m","s2",1,"tombstoned"),
            ("c1","b","x","s1",1,"active"),("c2","b","x","s2",1,"active")])
        c.db.conn.executemany("INSERT INTO record_deps VALUES(?,?)",[("p1","c1"),("p2","c2")])
        c._invalidate_dependents("b","m","s1")
        states = dict(c.db.conn.execute("SELECT record_uid,lifecycle_state FROM ledger"))
        self.assertEqual(states["c1"],"invalidated")
        self.assertEqual(states["c2"],"active")


if __name__ == "__main__":
    unittest.main()
