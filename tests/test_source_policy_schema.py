import sqlite3
import unittest
from novelforge_adapter import Adapter

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}

class SourcePolicySchemaTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        self.a.ensure_branch("a", "story-a", "chat-a")
        self.a.ensure_branch("b", "story-b", "chat-b")
        self.db = self.a.db.conn

    def tearDown(self):
        self.a.close()

    def put(self, branch="a", kind="scene_note", uid="n", visibility="character",
            role="unspecified", known='[]', revision=1, actor="editor"):
        self.db.execute(
            "INSERT INTO writing_source_policies VALUES(?,?,?,?,?,?,?,?,'now')",
            (branch, kind, uid, visibility, role, known, revision, actor))

    def test_absence_is_not_public_and_branch_kind_are_identity(self):
        self.assertEqual(self.db.execute("SELECT count(*) FROM writing_source_policies").fetchone()[0], 0)
        self.put()
        self.put(branch="b")
        self.put(kind="scene_draft")
        self.assertEqual(self.db.execute("SELECT count(*) FROM writing_source_policies").fetchone()[0], 3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.put()

    def test_invalid_policy_fails_closed_at_storage_boundary(self):
        cases = [
            {"kind":"ledger"}, {"uid":""}, {"visibility":"public"},
            {"role":"unknown"}, {"visibility":"author_only"},
            {"role":"author_knowledge"}, {"known":"{}"}, {"known":"bad"},
            {"revision":0}, {"actor":" "}, {"branch":"missing"},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(sqlite3.IntegrityError):
                self.put(**case)

    def test_author_only_requires_author_knowledge_and_reopen_verification(self):
        self.put(visibility="author_only", role="author_knowledge", known='["chr_a"]')
        self.a._verify_source_policy_registry()
        row = self.db.execute("SELECT visibility, epistemic_role FROM writing_source_policies").fetchone()
        self.assertEqual(tuple(row), ("author_only", "author_knowledge"))

if __name__ == "__main__":
    unittest.main()
