import os
import tempfile
import unittest

import novelforge_adapter.branches as branches_mod
from novelforge_adapter import Adapter

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable"},
}


class CherryPickLedgerChunkingTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.adapter = Adapter(self.path, REGISTRY)
        a = self.adapter
        a.ensure_branch("main", "story-1", "chat-1")
        a.ensure_branch("exp", "story-1", "chat-exp", parent="main")
        project = a.create_writing_object("main", "project", "Novel")
        book = a.create_writing_object("main", "book", "Book 1", parent_uid=project["project_uid"])
        chapter = a.create_writing_object("main", "chapter", "Chapter 1", parent_uid=book["book_uid"])
        a.create_writing_object("main", "scene", "Scene 1", parent_uid=chapter["chapter_uid"])

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _seed_refs(self):
        a = self.adapter
        for branch in ("exp", "main"):
            entity_uid = "ent-" + branch
            event_uid = "evt-" + branch
            a.db.exec(
                "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                "VALUES (?,?,?,?)", (entity_uid, branch, "character", "mira"))
            a.db.exec(
                "INSERT INTO events(event_uid,branch_uid,seq,actors,action,outcome,consequence,"
                "priority,content_hash,lifecycle_state) "
                "VALUES (?,?,41,'[]','opens door','door opens','none','P2','event-hash','active')",
                (event_uid, branch))

    def _ledger_row(self, branch, record_uid, key):
        self.adapter.db.exec(
            "INSERT INTO ledger (record_uid,branch_uid,entity_uid,idempotency_key,"
            "rec_type,field_path,scope,ref_event_uid,cause,certainty,assertion_status,"
            "lifecycle_state,known_by,content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record_uid, branch, "ent-" + branch, key, "character", "character.name",
             "immutable", "evt-" + branch, "cause-" + record_uid, "certain",
             "active", "active", "[]", "hash-" + record_uid))

    def test_cherry_pick_ledger_record_chunks_cross_chunk_edges(self):
        a = self.adapter
        self._seed_refs()
        # 12 records => multiple chunks when chunk size is forced to 3.
        uids = [f"rec-{i:02d}" for i in range(12)]
        for i, uid in enumerate(uids):
            self._ledger_row("exp", uid, f"exp|{uid}")

        # A chain plus cross-chunk edges (early -> late, late -> middle) and a cycle.
        edges = []
        for i in range(len(uids) - 1):
            edges.append((uids[i], uids[i + 1]))
        edges.extend([
            (uids[0], uids[-1]),   # crosses chunks
            (uids[-1], uids[3]),   # crosses chunks
            (uids[5], uids[1]),    # back edge / cycle
        ])
        expected_edges = sorted(set(edges))
        for parent, child in edges:
            a.db.exec("INSERT INTO record_deps VALUES (?,?)", (parent, child))

        source_version = a.get_state_version("exp")
        target_version = a.get_state_version("main")

        original = branches_mod.chunk_size_for_sqlite
        branches_mod.chunk_size_for_sqlite = lambda db, reserve=2: 3
        try:
            result = a.cherry_pick_ledger_record(
                "exp", "main", uids[0], source_version, target_version,
                reason="chunked graph copy")
        finally:
            branches_mod.chunk_size_for_sqlite = original

        self.assertFalse(result["reused"])
        self.assertEqual(result["records_moved"], len(uids))
        self.assertEqual(result["records_inserted"], len(uids))
        self.assertEqual(result["dependencies_moved"], len(expected_edges))
        self.assertEqual(result["dependencies_inserted"], len(expected_edges))
        self.assertEqual(
            a.get_state_version("exp"), source_version)
        self.assertEqual(
            a.get_state_version("main"), target_version + 1)

        copied = a.db.query(
            "SELECT record_uid,entity_uid,ref_event_uid,idempotency_key "
            "FROM ledger WHERE branch_uid='main' AND idempotency_key LIKE 'main|cherrypick|%' "
            "ORDER BY idempotency_key")
        self.assertEqual(len(copied), len(uids))
        self.assertTrue(all(row["entity_uid"] == "ent-main" for row in copied))
        self.assertTrue(all(row["ref_event_uid"] == "evt-main" for row in copied))

        copied_keys = {row["idempotency_key"] for row in copied}
        self.assertEqual(copied_keys, {f"main|cherrypick|{uid}" for uid in uids})

        target_deps = a.db.query(
            "SELECT d.parent_record_uid,d.child_record_uid FROM record_deps d "
            "JOIN ledger p ON p.record_uid=d.parent_record_uid "
            "JOIN ledger c ON c.record_uid=d.child_record_uid "
            "WHERE p.branch_uid='main' AND c.branch_uid='main' "
            "ORDER BY d.parent_record_uid,d.child_record_uid")
        copied_map = {}
        for uid in uids:
            rows = a.db.query(
                "SELECT record_uid FROM ledger WHERE branch_uid='main' AND idempotency_key=?",
                (f"main|cherrypick|{uid}",))
            copied_map[uid] = rows[0]["record_uid"]
        expected_target_edges = sorted((copied_map[p], copied_map[c]) for p, c in expected_edges)
        actual_target_edges = sorted((row["parent_record_uid"], row["child_record_uid"]) for row in target_deps)
        self.assertEqual(actual_target_edges, expected_target_edges)


if __name__ == "__main__":
    unittest.main()
