import os
import sqlite3
import tempfile
import unittest

from novelforge_adapter.placement_backfill import (
    prepare_placement_table,
    reorder_branch_placements,
    move_branch_placement,
    rebalance_branch_placements,
    read_branch_placements,
    REBALANCE_KEY_LENGTH,
)


class _DB:
    """Minimal adapter-like wrapper over a raw sqlite3 connection."""

    def __init__(self, conn):
        self.conn = conn

    def query(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def exec(self, sql, args=()):
        return self.conn.execute(sql, args)


def _create_schema(conn):
    for sql in (
        "CREATE TABLE branches(branch_uid TEXT PRIMARY KEY,story_uid TEXT)",
        "CREATE TABLE writing_projects(project_uid TEXT PRIMARY KEY,story_uid TEXT)",
        "CREATE TABLE writing_books(book_uid TEXT PRIMARY KEY,project_uid TEXT)",
        "CREATE TABLE writing_chapters(chapter_uid TEXT PRIMARY KEY,book_uid TEXT)",
        "CREATE TABLE writing_scenes(scene_uid TEXT PRIMARY KEY,chapter_uid TEXT,order_index INTEGER,status TEXT DEFAULT 'planned',updated_at INTEGER DEFAULT 1)",
        "CREATE TABLE writing_object_state(branch_uid TEXT,object_uid TEXT,object_type TEXT,status TEXT,lifecycle_state TEXT,updated_at INTEGER)",
        "INSERT INTO branches VALUES ('parent','story')",
        "INSERT INTO writing_projects VALUES ('p','story')",
        "INSERT INTO writing_books VALUES ('b','p')",
        "INSERT INTO writing_chapters VALUES ('c','b'),('c2','b')",
        "INSERT INTO writing_scenes(scene_uid,chapter_uid,order_index) VALUES ('s1','c',1),('s2','c',2)",
        "INSERT INTO writing_object_state VALUES ('parent','s1','scene','planned','active',1),('parent','s2','scene','planned','active',2)",
    ):
        conn.execute(sql)
    conn.commit()


class PlacementConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "placement_concurrency.db")
        self.conn1 = sqlite3.connect(self.db_path)
        self.conn1.row_factory = sqlite3.Row
        self.db1 = _DB(self.conn1)
        _create_schema(self.conn1)
        self.conn1.execute("BEGIN IMMEDIATE")
        prepare_placement_table(self.db1)
        self.conn1.commit()
        # Second connection simulates a second writer client.
        self.conn2 = sqlite3.connect(self.db_path)
        self.conn2.row_factory = sqlite3.Row
        self.db2 = _DB(self.conn2)

    def tearDown(self):
        self.conn2.close()
        self.conn1.close()
        self._tmp.cleanup()

    def _order(self, conn, branch="parent", chapter="c"):
        return [r["scene_uid"] for r in read_branch_placements(
            _DB(conn), branch, chapter,
            visibility=("active", "inactive", "archived", "tombstoned"))]

    def test_second_client_reorder_with_stale_order_fails_closed(self):
        # Client A reorders the chapter and commits.
        self.conn1.execute("BEGIN IMMEDIATE")
        self.assertTrue(reorder_branch_placements(
            self.db1, "parent", "c", ["s2", "s1"],
            expected_order=["s1", "s2"], updated_at=10))
        self.conn1.commit()
        # Client B still believes the chapter is [s1, s2]; the reorder must
        # fail closed instead of silently overwriting A's committed order.
        self.conn2.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(ValueError, "stale placement order"):
            reorder_branch_placements(
                self.db2, "parent", "c", ["s1", "s2"],
                expected_order=["s1", "s2"], updated_at=11)
        self.conn2.rollback()
        self.assertEqual(self._order(self.conn1), ["s2", "s1"])

    def test_second_client_move_with_stale_snapshot_fails_closed(self):
        # Client A moves s1 to chapter c2 and commits.
        self.conn1.execute("BEGIN IMMEDIATE")
        self.assertTrue(move_branch_placement(
            self.db1, "parent", "s1", "c", "c2",
            expected_source=["s1", "s2"], expected_target=[],
            target_index=0, updated_at=20))
        self.conn1.commit()
        # Client B attempts the same move with a pre-move snapshot: rejected.
        self.conn2.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(ValueError, "stale placement order"):
            move_branch_placement(
                self.db2, "parent", "s1", "c", "c2",
                expected_source=["s1", "s2"], expected_target=[],
                target_index=0, updated_at=21)
        self.conn2.rollback()
        self.assertEqual(self._order(self.conn1, "parent", "c"), ["s2"])
        self.assertEqual(self._order(self.conn1, "parent", "c2"), ["s1"])

    def test_rebalance_after_long_key_insert_keeps_unique_keys_and_order(self):
        # Mass-insert many scenes to force long fractional keys, then
        # rebalance and verify unique keys + preserved order.
        for i in range(3, 33):
            scene_uid = "s%d" % i
            self.conn1.execute(
                "INSERT INTO writing_scenes(scene_uid,chapter_uid,order_index) VALUES (?,'c',?)",
                (scene_uid, i))
            self.conn1.execute(
                "INSERT INTO writing_object_state VALUES ('parent',?,'scene','planned','active',?)",
                (scene_uid, i))
        self.conn1.commit()
        self.conn1.execute("BEGIN IMMEDIATE")
        # Append each new scene after the previous one, growing key length.
        rows = read_branch_placements(self.db1, "parent", "c",
                                      visibility=("active", "inactive", "archived", "tombstoned"))
        last_key = rows[-1]["sort_key"]
        for i in range(3, 33):
            scene_uid = "s%d" % i
            new_key = None
            # Generate a key strictly after last_key by repeatedly halving
            # the remaining gap; ordering.py guarantees uniqueness.
            from novelforge_adapter.ordering import generate_key_between
            new_key = generate_key_between(last_key, None)
            self.conn1.execute(
                "INSERT INTO writing_scene_placements "
                "(branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at) "
                "VALUES ('parent',?,'c',?,'active',?)",
                (scene_uid, new_key, i))
            last_key = new_key
        rebalance_branch_placements(self.db1, "parent", "c", updated_at=1000)
        self.conn1.commit()
        keys = [r["sort_key"] for r in read_branch_placements(
            self.db1, "parent", "c",
            visibility=("active", "inactive", "archived", "tombstoned"))]
        self.assertEqual(len(keys), len(set(keys)),
                         "sort_key duplicates within a sibling group are forbidden")
        self.assertTrue(all(len(k) <= REBALANCE_KEY_LENGTH for k in keys),
                        "rebalance must replace keys longer than the soft limit")
        order = [r["scene_uid"] for r in read_branch_placements(
            self.db1, "parent", "c",
            visibility=("active", "inactive", "archived", "tombstoned"))]
        self.assertEqual(order, ["s%d" % i for i in range(1, 33)])

    def test_rebalance_is_idempotent(self):
        self.conn1.execute("BEGIN IMMEDIATE")
        self.assertFalse(rebalance_branch_placements(
            self.db1, "parent", "c", updated_at=10),
            "fresh placements should not need a rebalance")
        self.conn1.rollback()

    def test_reorder_with_duplicate_uids_fails_closed(self):
        self.conn1.execute("BEGIN IMMEDIATE")
        for desired, expected in ((["s1", "s1"], ["s1", "s2"]),
                                  (["s1"], ["s1", "s2"]),
                                  (["s1", "s2", "s3"], ["s1", "s2"])):
            with self.assertRaises(ValueError):
                reorder_branch_placements(
                    self.db1, "parent", "c", desired,
                    expected_order=expected, updated_at=10)
        self.conn1.rollback()


if __name__ == "__main__":
    unittest.main()
