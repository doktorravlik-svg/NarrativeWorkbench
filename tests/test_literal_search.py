import unittest
from contextlib import nullcontext

from novelforge_adapter.literal_search import literal_contains, normalize_literal


class LiteralSearchTests(unittest.TestCase):
    def test_unicode_case_and_normalization(self):
        self.assertTrue(literal_contains("КИЇВ", "київ"))
        self.assertTrue(literal_contains("Ґанок", "ґанок"))
        self.assertTrue(literal_contains("e\u0301", "É"))
        self.assertTrue(literal_contains("Straße", "STRASSE"))
        self.assertTrue(literal_contains("日本語の文章", "本語"))
        self.assertFalse(literal_contains("ёлка", "елка"))

    def test_wildcards_are_literal(self):
        for text, query in [("50%", "%"), ("a_b", "_"), ("C:\\book", "\\"), ('a"b', '"')]:
            self.assertTrue(literal_contains(text, query))
        self.assertFalse(literal_contains("anything", ""))
        self.assertFalse(literal_contains("abc", "%"))
        self.assertFalse(literal_contains("abc", "_"))

    def test_acl_precedes_limit_and_uses_canonical_rows(self):
        import sqlite3
        from novelforge_adapter.search import SearchMixin

        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE branches(branch_uid TEXT);
            INSERT INTO branches VALUES ('b'),('other');
            CREATE TABLE writing_scene_drafts(branch_uid TEXT,draft_uid TEXT,scene_uid TEXT,status TEXT,content TEXT);
            CREATE TABLE writing_chapter_drafts(branch_uid TEXT,draft_uid TEXT,chapter_uid TEXT,status TEXT,content TEXT);
            CREATE TABLE writing_freeform_drafts(branch_uid TEXT,draft_uid TEXT,document_uid TEXT,status TEXT,content TEXT);
            CREATE TABLE writing_scene_notes(branch_uid TEXT,note_uid TEXT,scene_uid TEXT,note_type TEXT,content TEXT,lifecycle_state TEXT);
            CREATE TABLE ledger(branch_uid TEXT,record_uid TEXT,rec_type TEXT,field_path TEXT,now_value TEXT,lifecycle_state TEXT,assertion_status TEXT);
            INSERT INTO ledger VALUES ('b','01','secret','hidden','КИЇВ','active','active');
            INSERT INTO ledger VALUES ('b','02','fact','public','КИЇВ','active','active');
            INSERT INTO ledger VALUES ('other','03','fact','public','КИЇВ','active','active');
            INSERT INTO ledger VALUES ('b','04','fact','public','КИЇВ','inactive','active');
        """)
        class DB:
            def read_snapshot(self):
                return nullcontext()
            def query(self, sql, params=()):
                return db.execute(sql, params).fetchall()
        class ACL:
            def can_inject(self, rec, pov, participants):
                return rec["rec_type"] != "secret", None
            def can_narrate(self, rec, pov):
                return rec["rec_type"] != "secret"
        class Search(SearchMixin):
            pass
        search = Search()
        search.db, search.acl = DB(), ACL()
        result = search.search_narrative("b", "київ", kinds=["ledger"], limit=1, mode="literal")
        self.assertEqual([r["source_uid"] for r in result], ["02"])
        self.assertNotIn("hidden", str(result))
        self.assertEqual(search.search_narrative("b", "%", kinds=["ledger"], mode="literal"), [])
        db.close()


    def test_explicit_empty_and_unknown_kinds_do_not_scan(self):
        import sqlite3
        from novelforge_adapter.search import SearchMixin
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE branches(branch_uid TEXT)")
        db.execute("INSERT INTO branches VALUES ('b')")
        class DB:
            def read_snapshot(self):
                return nullcontext()
            def query(self, sql, params=()):
                return db.execute(sql, params).fetchall()
        class Search(SearchMixin):
            pass
        search = Search()
        search.db = DB()
        for kinds in ([], (), set(), ["unknown"]):
            self.assertEqual(search.search_narrative(
                "b", "query", kinds=kinds, mode="literal"), [])

    def test_title_only_match_does_not_return_unrelated_body(self):
        import sqlite3
        from novelforge_adapter.search import SearchMixin
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE branches(branch_uid TEXT);
            INSERT INTO branches VALUES ('b');
            CREATE TABLE ledger(branch_uid TEXT,record_uid TEXT,rec_type TEXT,field_path TEXT,now_value TEXT,lifecycle_state TEXT,assertion_status TEXT);
            INSERT INTO ledger VALUES ('b','n','fact','Київ','unrelated body','active','active');
        """)
        class DB:
            def read_snapshot(self):
                return nullcontext()
            def query(self, sql, params=()):
                return db.execute(sql, params).fetchall()
        class Search(SearchMixin):
            pass
        search = Search()
        search.db = DB()
        class ACL:
            def can_inject(self, rec, pov, participants): return True, None
            def can_narrate(self, rec, pov): return True
        search.acl = ACL()
        rows = search.search_narrative("b", "київ", kinds=["ledger"], mode="literal")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["snippet"], "Київ")
        self.assertNotIn("unrelated body", str(rows))

    def test_real_wal_snapshot_spans_pages_and_borrows_outer_transaction(self):
        import sqlite3
        import tempfile
        from pathlib import Path
        from novelforge_adapter.common import SQLiteStore
        from novelforge_adapter.search import SearchMixin

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "search.db"
            store = SQLiteStore(str(path))
            store.script("""
                CREATE TABLE branches(branch_uid TEXT);
                INSERT INTO branches VALUES ('b');
                CREATE TABLE ledger(branch_uid TEXT,record_uid TEXT,rec_type TEXT,field_path TEXT,now_value TEXT,lifecycle_state TEXT,assertion_status TEXT);
            """)
            store.conn.executemany(
                "INSERT INTO ledger VALUES ('b',?, 'fact','field',?, 'active','active')",
                [(f"{i:03}", "filler") for i in range(128)] +
                [("128", "target old")])
            writer = sqlite3.connect(path)
            class Search(SearchMixin):
                pass
            search = Search()
            search.db = store
            class ACL:
                def can_inject(self, rec, pov, participants): return True, None
                def can_narrate(self, rec, pov): return True
            search.acl = ACL()
            original = store.query
            changed = False
            def query(sql, params=()):
                nonlocal changed
                rows = original(sql, params)
                if not changed and "FROM ledger" in sql:
                    writer.execute("UPDATE ledger SET now_value='new' WHERE record_uid='128'")
                    writer.commit()
                    changed = True
                return rows
            store.query = query
            try:
                rows = search.search_narrative("b", "target", kinds=["ledger"], mode="literal")
                self.assertTrue(changed)
                self.assertEqual([r["source_uid"] for r in rows], ["128"])
                self.assertFalse(store.conn.in_transaction)
                store.query = original
                store.begin()
                search.search_narrative("b", "new", kinds=["ledger"], mode="literal")
                self.assertTrue(store.conn.in_transaction)
                store.rollback()
                self.assertFalse(store.conn.in_transaction)
                with self.assertRaisesRegex(RuntimeError, "injected"):
                    with store.read_snapshot():
                        raise RuntimeError("injected")
                self.assertFalse(store.conn.in_transaction)
            finally:
                writer.close()
                store.close()


    def test_query_only_reset_failure_releases_lock_and_quarantines_store(self):
        import threading
        from novelforge_adapter.common import SQLiteStore, StorageError

        class ConnectionProxy:
            def __init__(self, conn):
                self.conn = conn
                self.fail_reset = False

            def __getattr__(self, name):
                return getattr(self.conn, name)

            def execute(self, sql, *args):
                if self.fail_reset and sql == "PRAGMA query_only=OFF":
                    raise RuntimeError("injected reset failure")
                return self.conn.execute(sql, *args)

        store = SQLiteStore(":memory:")
        proxy = ConnectionProxy(store.conn)
        store.conn = proxy
        try:
            store.begin_read_only()
            proxy.fail_reset = True
            with self.assertRaisesRegex(StorageError, "query_only"):
                store.rollback()
            acquired = []
            def check_lock():
                ok = store.lock.acquire(timeout=1)
                acquired.append(ok)
                if ok:
                    store.lock.release()
            thread = threading.Thread(target=check_lock)
            thread.start()
            thread.join(timeout=2)
            self.assertEqual(acquired, [True])
            with self.assertRaises(StorageError):
                store.query("SELECT 1")
        finally:
            proxy.fail_reset = False
            store.close()


    def test_commit_and_rollback_double_failure_quarantines(self):
        from novelforge_adapter.common import SQLiteStore, StorageError

        class Proxy:
            def __init__(self, conn):
                self.conn = conn
            def __getattr__(self, name):
                return getattr(self.conn, name)
            def commit(self):
                raise RuntimeError("injected commit")
            def rollback(self):
                raise RuntimeError("injected rollback")

        store = SQLiteStore(":memory:")
        store.conn = Proxy(store.conn)
        try:
            store.begin()
            with self.assertRaises(StorageError) as caught:
                store.commit()
            self.assertIn("injected commit", str(caught.exception.__cause__))
            self.assertIn("injected rollback", store._broken_reason)
            self.assertFalse(store.lock._is_owned())
            with self.assertRaises(StorageError):
                store.query("SELECT 1")
        finally:
            store.close()

    def test_read_only_commit_reset_failure_quarantines(self):
        from novelforge_adapter.common import SQLiteStore, StorageError

        class Proxy:
            def __init__(self, conn):
                self.conn = conn
                self.fail = False
            def __getattr__(self, name):
                return getattr(self.conn, name)
            def execute(self, sql, *args):
                if self.fail and sql == "PRAGMA query_only=OFF":
                    raise RuntimeError("injected reset")
                return self.conn.execute(sql, *args)

        store = SQLiteStore(":memory:")
        proxy = Proxy(store.conn)
        store.conn = proxy
        try:
            store.begin_read_only()
            proxy.fail = True
            with self.assertRaisesRegex(StorageError, "query_only"):
                store.commit()
            self.assertFalse(store.lock._is_owned())
            with self.assertRaises(StorageError):
                store.query("SELECT 1")
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
