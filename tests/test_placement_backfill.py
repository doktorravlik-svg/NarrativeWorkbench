import unittest

from novelforge_adapter.placement_backfill import ALPHABET, CAPACITY, evenly_spaced_keys


class PlacementKeyTests(unittest.TestCase):
    def test_binary_order_unique_and_bounded(self):
        for count in (0, 1, 2, 62, 1000):
            keys = evenly_spaced_keys(count)
            self.assertEqual(len(keys), count)
            self.assertEqual(keys, sorted(set(keys)))
            from novelforge_adapter.ordering import validate_key
            self.assertTrue(all(validate_key(k) == k and set(k) <= set(ALPHABET) for k in keys))

    def test_invalid_counts_fail_closed(self):
        for count in (-1, True, 1.5, CAPACITY - 1):
            with self.assertRaises(ValueError):
                evenly_spaced_keys(count)


class PlacementMigrationTests(unittest.TestCase):
    def make_db(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        for sql in (
            "CREATE TABLE branches(branch_uid TEXT PRIMARY KEY,story_uid TEXT)",
            "CREATE TABLE writing_projects(project_uid TEXT PRIMARY KEY,story_uid TEXT)",
            "CREATE TABLE writing_books(book_uid TEXT PRIMARY KEY,project_uid TEXT)",
            "CREATE TABLE writing_chapters(chapter_uid TEXT PRIMARY KEY,book_uid TEXT)",
            "CREATE TABLE writing_scenes(scene_uid TEXT PRIMARY KEY,chapter_uid TEXT,order_index INTEGER,status TEXT DEFAULT 'planned',updated_at INTEGER DEFAULT 1)",
            "CREATE TABLE writing_object_state(branch_uid TEXT,object_uid TEXT,object_type TEXT,status TEXT,lifecycle_state TEXT,updated_at INTEGER)",
            "INSERT INTO branches VALUES ('parent','story'),('fork','story'),('foreign','other')",
            "INSERT INTO writing_projects VALUES ('p','story')",
            "INSERT INTO writing_books VALUES ('b','p')",
            "INSERT INTO writing_chapters VALUES ('c','b')",
            "INSERT INTO writing_scenes(scene_uid,chapter_uid,order_index) VALUES ('s1','c',1),('s2','c',2)",
            "INSERT INTO writing_object_state VALUES ('parent','s1','scene','planned','active',1),('parent','s2','scene','archived','active',2),('fork','s1','scene','planned','tombstoned',3)",
        ):
            db.execute(sql)
        db.commit()
        return db

    @staticmethod
    def adapter(conn):
        class DB:
            def query(self, sql, args=()):
                return conn.execute(sql, args).fetchall()
            def exec(self, sql, args=()):
                return conn.execute(sql, args)
        return DB()

    def test_cross_chapter_move_is_branch_local_and_rejects_stale_order(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, move_branch_placement, read_branch_placements
        conn = self.make_db()
        db = self.adapter(conn)
        conn.execute("INSERT INTO writing_chapters VALUES ('c2','b')")
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        prepare_placement_table(db)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(ValueError, "stale"):
            move_branch_placement(db, "parent", "s1", "c", "c2",
                expected_source=[], expected_target=[], target_index=0, updated_at=9)
        move_branch_placement(db, "parent", "s1", "c", "c2",
            expected_source=["s1","s2"], expected_target=[], target_index=0, updated_at=9)
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(db,"parent","c2")], ["s1"])
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(db,"parent","c",visibility=("archived",))], ["s2"])
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(db,"fork","c",visibility=("tombstoned",))], ["s1"])
        # Once branch-local moves exist, verification must not compare against
        # the obsolete shared writing_scenes chapter/order baseline.
        self.assertEqual(prepare_placement_table(db), 4)
        conn.rollback()
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(db,"parent","c")], ["s1"])
        self.assertEqual(read_branch_placements(db,"parent","c2"), [])

    def test_branch_order_visibility_and_idempotency(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        db = self.adapter(conn)
        with conn:
            self.assertEqual(prepare_placement_table(db), 4)
        self.assertEqual(prepare_placement_table(db), 4)
        rows = conn.execute("SELECT branch_uid,scene_uid,visibility_state FROM writing_scene_placements ORDER BY branch_uid,scene_uid").fetchall()
        self.assertEqual([tuple(r) for r in rows], [('fork','s1','tombstoned'),('fork','s2','active'),('parent','s1','active'),('parent','s2','archived')])
        keys = conn.execute("SELECT sort_key FROM writing_scene_placements WHERE branch_uid='parent' ORDER BY sort_key COLLATE BINARY").fetchall()
        self.assertLess(keys[0][0], keys[1][0])

    def test_initialize_root_and_fork_branch_placements(self):
        from novelforge_adapter.placement_backfill import initialize_branch_placements, read_branch_placements
        conn = self.make_db()
        conn.execute("""CREATE TABLE writing_scene_placements(
            branch_uid TEXT NOT NULL, scene_uid TEXT NOT NULL, chapter_uid TEXT NOT NULL,
            sort_key TEXT NOT NULL, visibility_state TEXT NOT NULL, updated_at INTEGER NOT NULL,
            PRIMARY KEY(branch_uid,scene_uid), UNIQUE(branch_uid,chapter_uid,sort_key))""")
        db = self.adapter(conn)
        self.assertEqual(initialize_branch_placements(db, "parent"), 2)
        parent = [(r["scene_uid"],r["sort_key"],r["visibility_state"])
                  for r in read_branch_placements(db,"parent","c",
                      visibility=("active","inactive","archived","tombstoned"))]
        conn.execute("INSERT INTO branches VALUES ('child','story')")
        self.assertEqual(initialize_branch_placements(db, "child", "parent"), 2)
        child = [(r["scene_uid"],r["sort_key"],r["visibility_state"])
                 for r in read_branch_placements(db,"child","c",
                     visibility=("active","inactive","archived","tombstoned"))]
        self.assertEqual(child, parent)
        conn.rollback()

    def test_new_story_scene_is_inserted_after_anchor_in_each_branch_local_chapter(self):
        from novelforge_adapter.placement_backfill import (
            prepare_placement_table,move_branch_placement,insert_scene_placements_all_branches,
            read_branch_placements)
        conn = self.make_db()
        conn.execute("INSERT INTO writing_chapters VALUES ('c2','b')")
        conn.commit()
        db = self.adapter(conn)
        with conn:
            prepare_placement_table(db)
        conn.execute("BEGIN IMMEDIATE")
        move_branch_placement(db,"parent","s2","c","c2",
            expected_source=["s1","s2"],expected_target=[],target_index=0,updated_at=4)
        move_branch_placement(db,"fork","s1","c","c2",
            expected_source=["s1","s2"],expected_target=[],target_index=0,updated_at=5)
        conn.execute("INSERT INTO writing_scenes(scene_uid,chapter_uid,order_index) VALUES ('s3','c',3)")
        result = insert_scene_placements_all_branches(
            db,"s3","c",updated_at=6,after_scene_uid="s1")
        self.assertEqual({r["branch_uid"]:r["chapter_uid"] for r in result},
                         {"fork":"c2","parent":"c"})
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(
            db,"parent","c",visibility=("active","inactive","archived","tombstoned"))],
            ["s1","s3"])
        self.assertEqual([r["scene_uid"] for r in read_branch_placements(
            db,"fork","c2",visibility=("active","inactive","archived","tombstoned"))],
            ["s1","s3"])
        conn.rollback()

    def test_read_only_audit_reports_blockers_without_ddl(self):
        from novelforge_adapter.placement_backfill import audit_placement_ownership
        conn = self.make_db()
        db = self.adapter(conn)
        self.assertTrue(audit_placement_ownership(db)["safe_to_backfill"])
        # A branch can lack an optional state row without losing a shared scene.
        conn.execute("DELETE FROM writing_object_state WHERE branch_uid='parent' AND object_uid='s2'")
        conn.commit()
        report = audit_placement_ownership(db)
        self.assertEqual(report["orphan_scenes"], 0)
        self.assertTrue(report["safe_to_backfill"])
        self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='writing_scene_placements'").fetchone())
        conn.execute("UPDATE writing_object_state SET branch_uid='foreign' WHERE branch_uid='parent'")
        conn.commit()
        self.assertGreater(audit_placement_ownership(db)["unresolved_owners"], 0)

    def test_staged_reader_is_branch_scoped_and_filters_visibility(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, read_staged_chapter_placements
        conn = self.make_db()
        db = self.adapter(conn)
        conn.execute("BEGIN IMMEDIATE")
        prepare_placement_table(db)
        conn.commit()
        self.assertEqual([r["scene_uid"] for r in read_staged_chapter_placements(db,"parent","c")], ["s1"])
        self.assertEqual([r["scene_uid"] for r in read_staged_chapter_placements(db,"parent","c",True)], ["s1","s2"])
        self.assertEqual([r["scene_uid"] for r in read_staged_chapter_placements(db,"fork","c",True)], ["s2"])
        with self.assertRaises(ValueError):
            read_staged_chapter_placements(db,"foreign","c")
        with self.assertRaises(ValueError):
            read_staged_chapter_placements(db,"parent","c",1)

    def test_staged_reader_isolation_visibility_and_pagination(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, read_branch_placements
        conn = self.make_db()
        db = self.adapter(conn)
        with self.assertRaisesRegex(RuntimeError, "not prepared"):
            read_branch_placements(db, "parent", "c")
        with conn:
            prepare_placement_table(db)
        def ids(rows):
            return [r["scene_uid"] for r in rows]
        self.assertEqual(ids(read_branch_placements(db, "parent", "c")), ["s1"])
        self.assertEqual(ids(read_branch_placements(db, "fork", "c")), ["s2"])
        with self.assertRaises(ValueError):
            read_branch_placements(db, "foreign", "c")
        self.assertEqual(ids(read_branch_placements(db, "fork", "c", visibility=("tombstoned",))), ["s1"])
        states = ("active", "archived")
        all_rows = read_branch_placements(db, "parent", "c", visibility=states)
        first = read_branch_placements(db, "parent", "c", visibility=states, limit=1)
        second = read_branch_placements(db, "parent", "c", visibility=states, after_key=first[0]["sort_key"], limit=1)
        self.assertEqual(ids(first + second), ids(all_rows))
        for kwargs in ({"visibility":"active"}, {"visibility":()}, {"visibility":("unknown",)}, {"after_key":"bad!"}, {"limit":True}, {"limit":0}):
            with self.assertRaises(ValueError):
                read_branch_placements(db, "parent", "c", **kwargs)

    def test_reorder_branch_isolation_noop_and_stale_guard(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, reorder_branch_placements, read_branch_placements
        conn = self.make_db()
        db = self.adapter(conn)
        with conn:
            prepare_placement_table(db)
        before_fork = [tuple(r) for r in read_branch_placements(db, "fork", "c", visibility=("tombstoned",))]
        conn.execute("BEGIN IMMEDIATE")
        self.assertTrue(reorder_branch_placements(db, "parent", "c", ["s2","s1"], expected_order=["s1","s2"], updated_at=10))
        conn.commit()
        rows = read_branch_placements(db, "parent", "c", visibility=("active","archived"))
        self.assertEqual([r["scene_uid"] for r in rows], ["s2","s1"])
        self.assertEqual([r["updated_at"] for r in rows], [10,10])
        self.assertEqual(before_fork, [tuple(r) for r in read_branch_placements(db, "fork", "c", visibility=("tombstoned",))])
        conn.execute("BEGIN IMMEDIATE")
        self.assertFalse(reorder_branch_placements(db, "parent", "c", ["s2","s1"], expected_order=["s2","s1"], updated_at=11))
        conn.commit()
        self.assertEqual([r["updated_at"] for r in read_branch_placements(db, "parent", "c", visibility=("active","archived"))], [10,10])
        for desired, expected in ((["s1","s2"],["s1","s2"]), (["s1","s1"],["s2","s1"]), (["s1"],["s2","s1"])):
            with self.assertRaises(ValueError):
                reorder_branch_placements(db, "parent", "c", desired, expected_order=expected, updated_at=12)

    def test_reorder_failure_rolls_back_temporary_keys(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, reorder_branch_placements, read_branch_placements
        conn = self.make_db()
        db = self.adapter(conn)
        with conn:
            prepare_placement_table(db)
        states = ("active","archived")
        before = [tuple(r) for r in read_branch_placements(db, "parent", "c", visibility=states)]
        original = db.exec
        calls = [0]
        def fail(sql, args=()):
            if "UPDATE writing_scene_placements" in sql:
                calls[0] += 1
                if calls[0] == 3:
                    raise RuntimeError("injected reorder failure")
            return original(sql, args)
        conn.execute("BEGIN IMMEDIATE")
        db.exec = fail
        try:
            with self.assertRaisesRegex(RuntimeError, "injected"):
                reorder_branch_placements(db, "parent", "c", ["s2","s1"], expected_order=["s1","s2"], updated_at=20)
        finally:
            conn.rollback()
            db.exec = original
        self.assertEqual(before, [tuple(r) for r in read_branch_placements(db, "parent", "c", visibility=states)])
        conn.execute("BEGIN IMMEDIATE")
        self.assertTrue(reorder_branch_placements(db, "parent", "c", ["s2","s1"], expected_order=["s1","s2"], updated_at=20))
        conn.commit()

    def test_rebalance_long_fractional_keys_preserves_order(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, rebalance_branch_placements
        conn = self.make_db()
        db = self.adapter(conn)
        conn.execute("BEGIN IMMEDIATE")
        prepare_placement_table(db)
        long_key = "Zz" + "1" * 33
        second_key = db.query("SELECT sort_key FROM writing_scene_placements WHERE branch_uid='parent' AND scene_uid='s2'")[0]["sort_key"]
        self.assertLess(long_key, second_key)  # Exceeds the soft limit without changing sibling order.
        db.exec("UPDATE writing_scene_placements SET sort_key=? WHERE branch_uid='parent' AND scene_uid='s1'", (long_key,))
        self.assertTrue(rebalance_branch_placements(db, "parent", "c", updated_at=9))
        rows = db.query("SELECT scene_uid,sort_key FROM writing_scene_placements WHERE branch_uid='parent' ORDER BY sort_key COLLATE BINARY")
        self.assertEqual([r["scene_uid"] for r in rows], ["s1", "s2"])
        self.assertTrue(all(len(r["sort_key"]) <= 32 for r in rows))
        self.assertFalse(rebalance_branch_placements(db, "parent", "c", updated_at=10))
        conn.rollback()

    def test_fixed_width_staging_table_upgrade_preserves_order_and_recovers_missing_pairs(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table, read_branch_placements
        conn = self.make_db()
        conn.execute("""CREATE TABLE writing_scene_placements (
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
            chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
            sort_key TEXT COLLATE BINARY NOT NULL CHECK (
                length(sort_key)=10 AND sort_key NOT GLOB '*[^0-9A-Za-z]*'),
            visibility_state TEXT NOT NULL CHECK (
                visibility_state IN ('active','inactive','archived','tombstoned')),
            updated_at INTEGER NOT NULL,
            PRIMARY KEY(branch_uid,scene_uid),
            UNIQUE(branch_uid,chapter_uid,sort_key))""")
        conn.executemany("INSERT INTO writing_scene_placements VALUES(?,?,?,?,?,?)", [
            ("parent","s1","c","0000000001","active",1),
            ("parent","s2","c","0000000002","archived",2),
            ("fork","s1","c","0000000001","tombstoned",3),
        ])
        conn.commit()
        db = self.adapter(conn)
        conn.execute("BEGIN IMMEDIATE")
        self.assertEqual(prepare_placement_table(db), 4)
        parent = read_branch_placements(db,"parent","c",visibility=("active","inactive","archived","tombstoned"))
        fork = read_branch_placements(db,"fork","c",visibility=("active","inactive","archived","tombstoned"))
        self.assertEqual([r["scene_uid"] for r in parent], ["s1","s2"])
        self.assertEqual([r["scene_uid"] for r in fork], ["s1","s2"])
        self.assertNotEqual(parent[0]["sort_key"], "0000000001")
        self.assertEqual(prepare_placement_table(db), 4)
        conn.rollback()

    def test_fixed_width_conversion_rolls_back_with_indexes_and_foreign_keys(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        conn.execute("""CREATE TABLE writing_scene_placements (
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
            chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
            sort_key TEXT COLLATE BINARY NOT NULL CHECK (
                length(sort_key)=10 AND sort_key NOT GLOB '*[^0-9A-Za-z]*'),
            visibility_state TEXT NOT NULL CHECK (
                visibility_state IN ('active','inactive','archived','tombstoned')),
            updated_at INTEGER NOT NULL,
            PRIMARY KEY(branch_uid,scene_uid),
            UNIQUE(branch_uid,chapter_uid,sort_key))""")
        conn.execute("""CREATE INDEX idx_fixed_placement_order
            ON writing_scene_placements(branch_uid,chapter_uid,sort_key COLLATE BINARY)""")
        conn.execute("""CREATE TRIGGER trg_fixed_placement_touch
            AFTER UPDATE OF visibility_state ON writing_scene_placements
            BEGIN SELECT 1; END""")
        original_rows = [
            ("parent","s1","c","0000000001","active",1),
            ("parent","s2","c","0000000002","archived",2),
            ("fork","s1","c","0000000001","tombstoned",3),
        ]
        conn.executemany("INSERT INTO writing_scene_placements VALUES(?,?,?,?,?,?)", original_rows)
        conn.commit()
        db = self.adapter(conn)
        original_exec = db.exec

        def fail_before_legacy_drop(sql, args=()):
            normalized = " ".join(sql.lower().split())
            if normalized.startswith("drop table writing_scene_placements_fixed_legacy"):
                raise RuntimeError("injected fixed-width conversion failure")
            return original_exec(sql, args)

        conn.execute("BEGIN IMMEDIATE")
        db.exec = fail_before_legacy_drop
        with self.assertRaisesRegex(RuntimeError, "fixed-width conversion failure"):
            prepare_placement_table(db)
        conn.rollback()
        db.exec = original_exec

        definition = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"
        ).fetchone()[0]
        self.assertIn("length(sort_key)=10", definition)
        rows = conn.execute(
            "SELECT branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at "
            "FROM writing_scene_placements ORDER BY branch_uid,scene_uid"
        ).fetchall()
        self.assertEqual([tuple(row) for row in rows], sorted(original_rows))
        names = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('index','trigger')")}
        self.assertIn("idx_fixed_placement_order", names)
        self.assertIn("trg_fixed_placement_touch", names)
        self.assertFalse(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='writing_scene_placements_fixed_legacy'").fetchall())
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        conn.execute("BEGIN IMMEDIATE")
        self.assertEqual(prepare_placement_table(db), 4)
        conn.commit()
        upgraded_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"
        ).fetchone()[0]
        self.assertIn("length(sort_key) BETWEEN 2 AND 256", upgraded_sql)
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        upgraded = conn.execute(
            "SELECT branch_uid,scene_uid FROM writing_scene_placements "
            "ORDER BY branch_uid,chapter_uid,sort_key COLLATE BINARY,scene_uid"
        ).fetchall()
        self.assertEqual([tuple(row) for row in upgraded],
                         [("fork","s1"),("fork","s2"),("parent","s1"),("parent","s2")])
        self.assertFalse(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN "
            "('idx_fixed_placement_order','trg_fixed_placement_touch')").fetchall())

    def test_drift_fails_closed(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        db = self.adapter(conn)
        with conn:
            prepare_placement_table(db)
        with conn:
            conn.execute("UPDATE writing_scene_placements SET visibility_state='active' WHERE branch_uid='fork'")
        with self.assertRaises(ValueError):
            prepare_placement_table(db)

    def test_emptied_projection_fails_closed(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        db = self.adapter(conn)
        conn.execute("BEGIN IMMEDIATE")
        prepare_placement_table(db)
        conn.commit()
        conn.execute("DELETE FROM writing_scene_placements")
        conn.commit()
        with self.assertRaisesRegex(ValueError, "cardinality mismatch"):
            prepare_placement_table(db)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM writing_scene_placements").fetchone()[0], 0)

    def test_genuinely_empty_projection_is_idempotent(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        conn.execute("DELETE FROM writing_object_state")
        conn.execute("DELETE FROM writing_scenes")
        conn.commit()
        db = self.adapter(conn)
        conn.execute("BEGIN IMMEDIATE")
        self.assertEqual(prepare_placement_table(db), 0)
        conn.commit()
        self.assertEqual(prepare_placement_table(db), 0)

    def test_partial_backfill_rollback_and_retry(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        conn = self.make_db()
        db = self.adapter(conn)
        original = db.exec
        calls = [0]
        def fail_second(sql, args=()):
            if "INSERT INTO writing_scene_placements" in sql:
                calls[0] += 1
                if calls[0] == 2:
                    raise RuntimeError("injected failure")
            return original(sql, args)
        conn.execute("BEGIN IMMEDIATE")
        db.exec = fail_second
        try:
            with self.assertRaisesRegex(RuntimeError, "injected"):
                prepare_placement_table(db)
        finally:
            conn.rollback()
            db.exec = original
        self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='writing_scene_placements'").fetchone())
        conn.execute("BEGIN IMMEDIATE")
        self.assertEqual(prepare_placement_table(db), 4)
        conn.commit()

    def test_orphan_and_foreign_owner_roll_back_ddl(self):
        from novelforge_adapter.placement_backfill import prepare_placement_table
        for sql in ("DELETE FROM branches WHERE branch_uid IN ('parent','fork')",
                    "UPDATE writing_object_state SET branch_uid='foreign' WHERE branch_uid='parent'"):
            conn = self.make_db()
            conn.execute(sql)
            conn.commit()
            with self.assertRaises(ValueError):
                with conn:
                    conn.execute("BEGIN")
                    prepare_placement_table(self.adapter(conn))
            self.assertFalse(conn.execute("SELECT name FROM sqlite_master WHERE name='writing_scene_placements'").fetchall())


if __name__ == "__main__":
    unittest.main()
