"""Schema 0.2.1 CJK trigram index, synchronization and ACL coverage."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from novelforge_adapter import Adapter

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable",
               "secret.known_by": "mutable"},
}


class CJKTrigramSearchTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story-cjk", "chat-main")
        project = self.adapter.create_writing_object("main", "project", "CJK Story")
        book = self.adapter.create_writing_object(
            "main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object(
            "main", "chapter", "Chapter", book["book_uid"])
        scene = self.adapter.create_writing_object(
            "main", "scene", "Scene", chapter["chapter_uid"])
        self.scene_uid = scene["scene_uid"]
        self.mode = self.adapter.db.query(
            "SELECT value FROM meta WHERE key='search_trigram_mode'")[0]["value"]

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _accept_scene(self, content):
        draft = self.adapter.create_draft(
            "main", "scene", self.scene_uid, content,
            self.adapter.get_state_version("main"), source_type="manual")
        self.adapter.accept_draft(
            "main", "scene", self.scene_uid, draft["draft_uid"],
            self.adapter.get_state_version("main"))
        return draft

    def test_migration_dry_run_rolls_back_version_and_derived_state(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("Україна 東京駅")
        identity = ("main", "scene_draft", draft["draft_uid"])
        self.adapter.db.exec(
            "DELETE FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)
        # Model the real 0.2.1 table layout before injecting a version-marker failure.
        self.adapter.db.exec("ALTER TABLE ledger DROP COLUMN visibility")
        self.adapter.db.exec("ALTER TABLE ledger DROP COLUMN epistemic_role")
        self.adapter.db.exec("UPDATE meta SET value='0.2.1' WHERE key='schema_version'")
        before = [(r["name"], r["sql"]) for r in self.adapter.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")]
        self.assertTrue(self.adapter._migrate(write_version=True, dry_run=True))
        self.assertEqual(self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"], "0.2.1")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)[0]["n"], 0)
        self.assertEqual([(r["name"], r["sql"]) for r in self.adapter.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")], before)
        self.assertTrue(self.adapter._migrate(write_version=True))
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)[0]["n"], 1)
        self.assertFalse(self.adapter._migrate(write_version=True))

    def test_version_write_failure_rolls_back_real_migration(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("Україна 東京駅")
        identity = ("main", "scene_draft", draft["draft_uid"])
        self.adapter.db.exec(
            "DELETE FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)
        # Start from the true 0.2.1 Ledger layout so rollback must remove added columns.
        self.adapter.db.exec("ALTER TABLE ledger DROP COLUMN visibility")
        self.adapter.db.exec("ALTER TABLE ledger DROP COLUMN epistemic_role")
        self.adapter.db.exec("UPDATE meta SET value='0.2.1' WHERE key='schema_version'")
        self.adapter.db.exec(
            "CREATE TEMP TRIGGER fail_on_version_write BEFORE INSERT ON meta "
            "WHEN NEW.key='schema_version' AND NEW.value='0.2.10' "
            "BEGIN SELECT RAISE(ABORT,'injected_version_write_failure'); END")
        try:
            with self.assertRaisesRegex(Exception, "injected_version_write_failure"):
                self.adapter._migrate(write_version=True)
        finally:
            self.adapter.db.exec("DROP TRIGGER fail_on_version_write")
        self.assertEqual(self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"], "0.2.1")
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)[0]["n"], 0)
        ledger_columns = {row["name"] for row in self.adapter.db.query("PRAGMA table_info(ledger)")}
        self.assertNotIn("visibility", ledger_columns)
        self.assertNotIn("epistemic_role", ledger_columns)
        self.assertTrue(self.adapter._migrate(write_version=True))
        self.adapter._verify_trigram_search_index()

    def test_forward_repair_backfills_canonical_rows_and_is_idempotent(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("旅人は古い手紙を見つけた。")
        self.adapter.db.exec(
            "DELETE FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            ("main", "scene_draft", draft["draft_uid"]))
        with self.assertRaises(Exception):
            self.adapter._verify_trigram_search_index()
        self.adapter.db.begin()
        try:
            self.adapter._mig_022()
            self.adapter._verify_trigram_search_index()
            self.adapter._mig_022()
            self.adapter._verify_trigram_search_index()
            rows = self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?",
                ("main", "scene_draft", draft["draft_uid"]))
            self.assertEqual(rows[0]["n"], 1)
            self.adapter.db.commit()
        except Exception:
            self.adapter.db.rollback()
            raise

    def test_trigram_verifier_ignores_independent_unicode61_drift(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("旅人は古い手紙を見つけた。")
        self.adapter.db.begin()
        try:
            self.adapter.db.exec(
                "DELETE FROM fts_narrative WHERE branch_uid=? "
                "AND source_kind='scene_draft' AND source_uid=?",
                ("main", draft["draft_uid"]))
            self.assertEqual(self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM fts_narrative WHERE branch_uid=? "
                "AND source_kind='scene_draft' AND source_uid=?",
                ("main", draft["draft_uid"]))[0]["n"], 0)
            self.adapter._verify_trigram_search_index()
        finally:
            self.adapter.db.rollback()

    def test_trigram_verifier_rejects_equal_count_semantic_drift(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("旅人は古い手紙を見つけた。")
        self.adapter.db.begin()
        try:
            self.adapter.db.exec(
                "UPDATE fts_narrative_trigram SET body=? WHERE branch_uid=? "
                "AND source_kind='scene_draft' AND source_uid=?",
                ("別の物語", "main", draft["draft_uid"]))
            with self.assertRaisesRegex(Exception, "semantic parity"):
                self.adapter._verify_trigram_search_index()
        finally:
            self.adapter.db.rollback()
        self.adapter._verify_trigram_search_index()

    def test_forward_repair_rolls_back_backfill_and_trigger_ddl(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("旅人は古い手紙を見つけた。")
        identity = ("main", "scene_draft", draft["draft_uid"])
        self.adapter.db.exec(
            "DELETE FROM fts_narrative_trigram WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            identity)
        before = [(r["name"], r["sql"]) for r in self.adapter.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND name LIKE 'trg_fts_trigram_%' ORDER BY name")]
        self.adapter.db.begin()
        try:
            self.adapter._mig_022()
            self.assertEqual(self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM fts_narrative_trigram "
                "WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)[0]["n"], 1)
        finally:
            self.adapter.db.rollback()
        self.assertEqual(self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative_trigram "
            "WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity)[0]["n"], 0)
        after = [(r["name"], r["sql"]) for r in self.adapter.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND name LIKE 'trg_fts_trigram_%' ORDER BY name")]
        self.assertEqual(after, before)
        self.adapter.db.begin()
        try:
            self.adapter._mig_022()
            self.adapter._verify_trigram_search_index()
            self.adapter.db.commit()
        except Exception:
            self.adapter.db.rollback()
            raise

    def test_unsupported_downgrade_removes_only_derived_trigram_objects(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        import sqlite3
        from unittest.mock import patch
        draft = self._accept_scene("旅人は古い手紙を見つけた。")
        original_exec = self.adapter.db.exec

        def without_trigram(sql, *args, **kwargs):
            if "CREATE VIRTUAL TABLE temp.nf_fts5_trigram_probe" in sql:
                raise sqlite3.OperationalError("no such tokenizer: trigram")
            return original_exec(sql, *args, **kwargs)

        with patch.object(self.adapter.db, "exec", side_effect=without_trigram):
            self.adapter.db.begin()
            try:
                self.adapter._mig_022()
                self.assertEqual(self.adapter.db.query(
                    "SELECT value FROM meta WHERE key='search_trigram_mode'")[0]["value"],
                    "unicode61_fallback")
                self.assertFalse(self.adapter.db.query(
                    "SELECT name FROM sqlite_master WHERE name='fts_narrative_trigram' "
                    "OR name LIKE 'trg_fts_trigram_%'"))
                self.assertTrue(self.adapter.db.query(
                    "SELECT source_uid FROM fts_narrative WHERE source_uid=?",
                    (draft["draft_uid"],)))
            finally:
                self.adapter.db.rollback()
        self.adapter._verify_trigram_search_index()
        self.assertEqual(self.adapter.db.query(
            "SELECT value FROM meta WHERE key='search_trigram_mode'")[0]["value"], "trigram")

    def test_forward_repair_reprobes_historical_fallback_marker(self):
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        self.adapter.db.exec(
            "UPDATE meta SET value='unicode61_fallback' WHERE key='search_trigram_mode'")
        self.adapter.db.begin()
        try:
            self.adapter._mig_022()
            self.assertEqual(self.adapter.db.query(
                "SELECT value FROM meta WHERE key='search_trigram_mode'")[0]["value"],
                "trigram")
            self.adapter._verify_trigram_search_index()
            self.adapter.db.commit()
        except Exception:
            self.adapter.db.rollback()
            raise

    def test_migration_records_runtime_capability_and_index_parity(self):
        self.assertIn(self.mode, ("trigram", "unicode61_fallback"))
        if self.mode == "trigram":
            self.adapter._verify_trigram_search_index()
            base = self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM fts_narrative")[0]["n"]
            trigram = self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM fts_narrative_trigram")[0]["n"]
            self.assertEqual(trigram, base)
        else:
            self.assertFalse(self.adapter.db.query(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='fts_narrative_trigram'"))

    def _indexed_candidate(self, branch, query, kind, uid):
        rows = self.adapter.db.query(
            "SELECT source_uid FROM fts_narrative_trigram "
            "WHERE fts_narrative_trigram MATCH ? AND branch_uid=? AND source_kind=?",
            ('"' + query.replace('"', '""') + '"', branch, kind))
        return uid in {row["source_uid"] for row in rows}

    def test_internal_cjk_substring_search_and_branch_isolation(self):
        draft = self._accept_scene(
            "旅人は山奥で古い手紙を見つけ、秘密の場所へ向かった。")
        self.adapter.ensure_branch("sibling", "story-cjk", "chat-sibling")
        if self.mode == "trigram":
            self.assertTrue(self._indexed_candidate("main", "古い手紙", "scene_draft", draft["draft_uid"]))
            self.assertFalse(self._indexed_candidate("sibling", "古い手紙", "scene_draft", draft["draft_uid"]))
            self.assertFalse(self.adapter.search_narrative("main", "古い手紙"))
            self.assertFalse(self.adapter.search_narrative("sibling", "古い手紙"))
        else:
            self.assertFalse(self.adapter.search_narrative("main", "旅人"))

    def test_accepted_revision_update_removes_old_trigram_match(self):
        first = self._accept_scene("旅人は古い手紙を読み、山へ向かった。")
        second = self.adapter.create_draft(
            "main", "scene", self.scene_uid, "旅人は青い宝石を探し続けた。",
            self.adapter.get_state_version("main"), source_type="revision",
            parent_draft_uid=first["draft_uid"])
        self.adapter.accept_draft(
            "main", "scene", self.scene_uid, second["draft_uid"],
            self.adapter.get_state_version("main"))
        if self.mode == "trigram":
            old_hits = self.adapter.search_narrative("main", "古い手紙")
            new_hits = self.adapter.search_narrative("main", "青い宝石")
            self.assertFalse(old_hits)
            self.assertFalse(new_hits)
            self.assertFalse(self._indexed_candidate("main", "古い手紙", "scene_draft", first["draft_uid"]))
            self.assertTrue(self._indexed_candidate("main", "青い宝石", "scene_draft", second["draft_uid"]))
            self.adapter._verify_trigram_search_index()

    def test_cross_source_identity_collision_isolated_on_update_and_delete(self):
        """Equal UIDs in different canonical sources must not alias."""
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("旅人は古い手紙を読んだ。")
        note = self.adapter.add_scene_note(
            "main", self.scene_uid, "continuity", "別の秘密の部屋。",
            self.adapter.get_state_version("main"))
        uid = draft["draft_uid"]
        self.adapter.db.begin()
        try:
            self.adapter.db.exec(
                "UPDATE writing_scene_notes SET note_uid=? WHERE branch_uid=? AND note_uid=?",
                (uid, "main", note["note_uid"]))
            rows = self.adapter.db.query(
                "SELECT source_kind,body FROM fts_narrative_trigram "
                "WHERE branch_uid=? AND source_uid=? ORDER BY source_kind",
                ("main", uid))
            self.assertEqual([(r["source_kind"], r["body"]) for r in rows],
                             [("scene_draft", "旅人は古い手紙を読んだ。"),
                              ("scene_note", "別の秘密の部屋。")])
            self.adapter._verify_trigram_search_index()
            self.adapter.db.exec(
                "UPDATE writing_scene_notes SET content=? WHERE branch_uid=? AND note_uid=?",
                ("更新された秘密の部屋。", "main", uid))
            self.adapter.db.exec(
                "DELETE FROM writing_scene_notes WHERE branch_uid=? AND note_uid=?",
                ("main", uid))
            rows = self.adapter.db.query(
                "SELECT source_kind,body FROM fts_narrative_trigram "
                "WHERE branch_uid=? AND source_uid=?", ("main", uid))
            self.assertEqual([(r["source_kind"], r["body"]) for r in rows],
                             [("scene_draft", "旅人は古い手紙を読んだ。")])
            self.adapter._verify_trigram_search_index()
        finally:
            self.adapter.db.rollback()
        self.adapter._verify_trigram_search_index()

    def test_scene_note_lifecycle_updates_the_trigram_index(self):
        self._accept_scene("開始した物語。")
        version = self.adapter.get_state_version("main")
        note = self.adapter.add_scene_note(
            "main", self.scene_uid, "continuity", "壁の奥に秘密の部屋がある。", version)
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        self.assertTrue(self._indexed_candidate("main", "秘密の部屋", "scene_note", note["note_uid"]))
        self.assertFalse(self.adapter.search_narrative("main", "秘密の部屋"))
        version = self.adapter.get_state_version("main")
        self.adapter.archive_scene_item(
            "main", self.scene_uid, "note", note["note_uid"], version)
        self.assertFalse(self._indexed_candidate("main", "秘密の部屋", "scene_note", note["note_uid"]))
        self.assertFalse(self.adapter.search_narrative("main", "秘密の部屋"))
        self.adapter._verify_trigram_search_index()

    def test_cjk_secret_search_still_obeys_pov_acl(self):
        text = (
            "[EVENT|E1|Day 1, 10:00|chr_a|whispers|秘密を伝えた|誰にも聞こえない|P1]\n"
            "[TRACKER_UPDATE]\n"
            "type: secret\nid: cjk_secret\nfield: known_by\nscope: mutable\n"
            "ref: E1\nwas: unknown\nnow: 龍の秘密\ncause: overheard\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n"
            "source: chr_a\nreveal_condition: trust\nknown_by: chr_a\n[/TRACKER_UPDATE]"
        )
        self.adapter.orchestrate(
            "main", "message-cjk-secret", "swipe-a",
            self.adapter.get_state_version("main"), text)
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        # Verify canonical ingestion and the FTS candidate independently of ACL.
        records = self.adapter.db.query(
            "SELECT record_uid, known_by FROM ledger WHERE branch_uid=? "
            "AND rec_type='secret' AND lifecycle_state='active' "
            "AND assertion_status='active' AND now_value LIKE ?",
            ("main", "%龍の秘密%"))
        self.assertEqual(len(records), 1, records)
        candidates = self.adapter.db.query(
            "SELECT source_uid FROM fts_narrative_trigram "
            "WHERE fts_narrative_trigram MATCH ? AND branch_uid=? "
            "AND source_kind='ledger'",
            ('"龍の秘"', "main"))
        self.assertIn(records[0]["record_uid"], [row["source_uid"] for row in candidates])
        outsider = self.adapter.search_narrative("main", "龍の秘", pov_char="chr_b")
        insider = self.adapter.search_narrative("main", "龍の秘", pov_char="chr_a")
        self.assertFalse(any(row["source_kind"] == "ledger" for row in outsider), outsider)
        self.assertTrue(any(row["source_kind"] == "ledger" for row in insider), insider)

    def test_reopen_preserves_qualified_trigger_definitions_and_index(self):
        """A persisted database must retain executable row-bound triggers."""
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        self.adapter.close()
        self.adapter = Adapter(self.path, REGISTRY)
        definitions = self.adapter.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND name LIKE 'trg_fts_trigram_%'")
        self.assertEqual(len(definitions), 15)
        by_name = {row["name"]: row["sql"].lower() for row in definitions}
        for kind in ("scene_draft", "chapter_draft", "freeform_draft"):
            for suffix in ("insert", "update"):
                self.assertIn("new.content", by_name["trg_fts_trigram_" + kind + "_" + suffix])
        for suffix in ("insert", "update"):
            self.assertIn("new.content", by_name["trg_fts_trigram_scene_note_" + suffix])
            self.assertIn("new.now_value", by_name["trg_fts_trigram_ledger_" + suffix])
        draft = self._accept_scene("古い手紙を見つけた旅人。")
        self.assertTrue(self._indexed_candidate("main", "古い手紙", "scene_draft", draft["draft_uid"]))
        self.assertFalse(self.adapter.search_narrative("main", "古い手紙"))
        self.adapter._verify_trigram_search_index()

    def test_reopened_triggers_preserve_all_five_source_identities(self):
        """Inspect executable DDL, including OLD deletion and NEW reindexing."""
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        self.adapter.close()
        self.adapter = Adapter(self.path, REGISTRY)
        definitions = {
            row["name"]: "".join(row["sql"].lower().split())
            for row in self.adapter.db.query(
                "SELECT name,sql FROM sqlite_master WHERE type='trigger' "
                "AND name LIKE 'trg_fts_trigram_%'")
        }
        identities = {
            "scene_draft": ("draft_uid", "scene_uid", "content", "status"),
            "chapter_draft": ("draft_uid", "chapter_uid", "content", "status"),
            "freeform_draft": ("draft_uid", "document_uid", "content", "status"),
            "scene_note": ("note_uid", "scene_uid", "content", "lifecycle_state"),
            "ledger": ("record_uid", "rec_type", "now_value", "assertion_status"),
        }
        self.assertEqual(len(definitions), 3 * len(identities))
        for kind, (uid, parent, body, eligibility) in identities.items():
            with self.subTest(source=kind):
                prefix = "trg_fts_trigram_" + kind + "_"
                insert = definitions[prefix + "insert"]
                update = definitions[prefix + "update"]
                delete = definitions[prefix + "delete"]
                for sql in (insert, update):
                    for field in ("branch_uid", uid, parent, body):
                        self.assertIn("new." + field, sql)
                self.assertIn("new." + eligibility, update)
                for sql in (update, delete):
                    self.assertIn("branch_uid=old.branch_uid", sql)
                    self.assertIn("source_kind='" + kind + "'", sql)
                    self.assertIn("source_uid=old." + uid, sql)
                self.assertIn("afterupdateofbranch_uid," + uid, update)
                self.assertIn("where", update)

    def test_process_exit_during_real_migration_preserves_marker_and_derived_rows(self):
        """Kill after the real migration clears FTS; reopen must see no partial state."""
        if self.mode != "trigram":
            self.skipTest("SQLite FTS5 trigram tokenizer unavailable")
        draft = self._accept_scene("Міграція 東京 crash recovery")
        identity = ("main", "scene_draft", draft["draft_uid"])
        self.adapter.db.exec("UPDATE meta SET value='0.2.1' WHERE key='schema_version'")
        self.adapter.close()
        script = """
import os, sys
from novelforge_adapter import Adapter
a = Adapter(sys.argv[1], {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{}})
original = a.db.exec
def crash_after_delete(sql, *args, **kwargs):
    result = original(sql, *args, **kwargs)
    if sql == "DELETE FROM fts_narrative_trigram":
        os._exit(73)
    return result
a.db.exec = crash_after_delete
a._migrate(write_version=True)
os._exit(74)
"""
        # Opening Adapter would auto-migrate the downgraded marker. Patch the
        # migration entry point before construction, then invoke it explicitly.
        script = script.replace(
            "a = Adapter(sys.argv[1],",
            "from novelforge_adapter.schema import SchemaMixin\n"
            "original_migrate = SchemaMixin._migrate\n"
            "SchemaMixin._migrate = lambda self, **kwargs: False\n"
            "a = Adapter(sys.argv[1],").replace(
            "original = a.db.exec",
            "SchemaMixin._migrate = original_migrate\noriginal = a.db.exec")
        result = subprocess.run(
            [sys.executable, "-c", script, self.path], capture_output=True,
            text=True, timeout=30)
        self.assertEqual(result.returncode, 73, result.stdout + result.stderr)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute(
                "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "0.2.1")
            self.assertEqual(db.execute(
                "SELECT count(*) FROM fts_narrative_trigram "
                "WHERE branch_uid=? AND source_kind=? AND source_uid=?", identity).fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.adapter = Adapter(self.path, REGISTRY)
        self.assertEqual(self.adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"], "0.2.10")
        self.adapter._verify_trigram_search_index()
        self.assertFalse(self.adapter._migrate(write_version=True))

    def test_short_cjk_queries_keep_unicode61_semantics(self):
        self.assertIsNone(self.adapter._cjk_trigram_query("手紙"))
        self.assertTrue(self.adapter._fts_query("手紙"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
