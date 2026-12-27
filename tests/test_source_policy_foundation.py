"""Schema 0.2.6 policy foundation smoke and fail-closed tests."""
import os
import tempfile
import unittest

from novelforge_adapter import Adapter, SCHEMA_VERSION, VersionConflict
from novelforge_adapter.source_policy import source_digest


class SourcePolicyFoundationTests(unittest.TestCase):
    def setUp(self):
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        self.path = f.name
        self.adapter = Adapter(self.path, {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}})
        self.adapter.ensure_branch("main", "story", "chat")

    def tearDown(self):
        self.adapter.close()
        os.unlink(self.path)

    def test_schema_and_unclassified_fail_closed(self):
        self.assertEqual(SCHEMA_VERSION, "0.2.6")
        cols = {r["name"] for r in self.adapter.db.query("PRAGMA table_info(writing_source_policies)")}
        self.assertIn("source_hash", cols)
        self.assertFalse(self.adapter.can_read_writing_source("main", "scene_note", "missing", "pov"))
        with self.assertRaises(ValueError):
            self.adapter.set_source_policy("main", "unknown", "x", visibility="character",
                epistemic_role="world_fact", known_by=[], actor="author", expected_revision=0,
                expected_source_hash="0" * 64)

    def test_digest_binds_identity_and_text(self):
        row = dict(branch_uid="main", source_kind="scene_note", source_uid="n",
                   parent_uid="s", title="note", body="canonical")
        digest = source_digest(row)
        for field in row:
            changed = dict(row)
            changed[field] = str(row[field]) + "changed"
            self.assertNotEqual(digest, source_digest(changed))

    def test_audit_is_append_only(self):
        self.adapter.db.exec(
            "INSERT INTO writing_source_policy_audit VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("main", "scene_note", "n", 1, "a"*64, "character", "world_fact", "[]", "author", "now"))
        with self.assertRaises(Exception):
            self.adapter.db.exec("UPDATE writing_source_policy_audit SET changed_by='other'")
        with self.assertRaises(Exception):
            self.adapter.db.exec("DELETE FROM writing_source_policy_audit")


if __name__ == "__main__":
    unittest.main()
