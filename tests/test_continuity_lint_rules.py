import json
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_runtime.declared_continuity_module import lint_branch_ledger


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {"item.owner": "mutable"}}


class ContinuityLintRulesTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _insert_ledger(self, **overrides):
        row = {
            "record_uid": "rec-" + os.urandom(4).hex(),
            "branch_uid": "b1",
            "entity_uid": None,
            "idempotency_key": "b1|character:alice|name|E1",
            "rec_type": "character",
            "field_path": "name",
            "scope": "mutable",
            "ref_event_uid": None,
            "was_value": "",
            "now_value": "Alice",
            "cause": "test",
            "when_day": None,
            "when_clock": None,
            "certainty": "confirmed",
            "assertion_status": "active",
            "lifecycle_state": "active",
            "known_by": "",
            "links": "",
            "source": "test",
            "reveal_condition": "",
            "visibility": "character",
            "epistemic_role": "unspecified",
            "record_version": 1,
            "source_message_uid": None,
            "source_swipe_uid": None,
            "source_revision": 1,
            "source_state_version": 0,
            "content_hash": "h-" + os.urandom(4).hex(),
        }
        row.update(overrides)
        cols = ",".join(row.keys())
        qs = ",".join(["?"] * len(row))
        self.a.db.exec(f"INSERT INTO ledger ({cols}) VALUES ({qs})", tuple(row.values()))
        self.a.db.commit()
        return row

    def _codes(self, result):
        return {f["code"] for f in result.get("findings", [])}

    def test_clean_active_record_has_no_findings(self):
        self._insert_ledger()
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["scope"], "branch_ledger_deterministic")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"]["finding_count"], 0)

    def test_active_lifecycle_with_retracted_assertion_flagged(self):
        self._insert_ledger(assertion_status="retracted", lifecycle_state="active")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_active_lifecycle_with_superseded_assertion_flagged(self):
        self._insert_ledger(assertion_status="superseded", lifecycle_state="active")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_superseded_lifecycle_with_active_assertion_flagged(self):
        self._insert_ledger(assertion_status="active", lifecycle_state="superseded")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_assertion_active_but_lifecycle_not_active", self._codes(result))

    def test_tombstoned_active_assertion_not_flagged_as_contradiction(self):
        # Tombstone is a normal delete lifecycle; not the same as superseded/retracted contradiction.
        self._insert_ledger(assertion_status="active", lifecycle_state="tombstoned")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_assertion_active_but_lifecycle_not_active", self._codes(result))
        self.assertNotIn("ledger_active_assertion_retracted_or_superseded", self._codes(result))

    def test_disproved_vs_confirmed_same_fact_flagged(self):
        self._insert_ledger(record_uid="rec-a", certainty="confirmed", assertion_status="active", lifecycle_state="active",
                            idempotency_key="b1|secret:s1|content|E1")
        self._insert_ledger(record_uid="rec-b", certainty="disproved", assertion_status="active", lifecycle_state="active",
                            idempotency_key="b1|secret:s1|content|E2", content_hash="h-other")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_disproved_confirmed_conflict", self._codes(result))

    def test_disproved_and_confirmed_different_fields_not_flagged(self):
        self._insert_ledger(record_uid="rec-a", certainty="confirmed", field_path="name",
                            idempotency_key="b1|character:alice|name|E1")
        self._insert_ledger(record_uid="rec-b", certainty="disproved", field_path="age",
                            idempotency_key="b1|character:alice|age|E2", content_hash="h-other")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_disproved_confirmed_conflict", self._codes(result))

    def test_author_knowledge_visibility_mismatch_flagged(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="character")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertIn("ledger_author_knowledge_visibility_mismatch", self._codes(result))

    def test_author_knowledge_author_only_not_flagged(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="author_only")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        self.assertNotIn("ledger_author_knowledge_visibility_mismatch", self._codes(result))

    def test_lint_is_read_only(self):
        self._insert_ledger(assertion_status="retracted", lifecycle_state="active")
        before = self.a.get_state_version("b1")
        lint_branch_ledger(self.a, "b1", author_access=True)
        after = self.a.get_state_version("b1")
        self.assertEqual(before, after)

    def test_expected_version_mismatch_rejected(self):
        from novelforge_runtime.declared_continuity_module import StaleAnalysisError
        with self.assertRaises(StaleAnalysisError):
            lint_branch_ledger(self.a, "b1", author_access=True, expected_version=999999)

    def test_author_access_required(self):
        with self.assertRaises(PermissionError):
            lint_branch_ledger(self.a, "b1", author_access=False)

    def test_findings_have_contract_fields(self):
        self._insert_ledger(epistemic_role="author_knowledge", visibility="character")
        result = lint_branch_ledger(self.a, "b1", author_access=True)
        finding = result["findings"][0]
        self.assertEqual(finding["code"], "ledger_author_knowledge_visibility_mismatch")
        for key in ("rule_id", "code", "severity", "message", "evidence", "source_refs", "rule_version", "confidence_basis", "limitations"):
            self.assertIn(key, finding)
        self.assertNotIn("now_value", finding["evidence"])
        self.assertNotIn("was_value", finding["evidence"])
        self.assertNotIn("source", finding["evidence"])



class ScenePovAclConflictLintTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", book["book_uid"])
        self.scene = self.a.create_writing_object("b1", "scene", "Scene", chapter["chapter_uid"])
        # Set POV and continuity requirement
        self.a.db.exec("UPDATE writing_scenes SET pov_uid=? WHERE scene_uid=?", ("char_pov", self.scene["scene_uid"]))
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", self.scene["scene_uid"], json.dumps({"continuity_review": {
                "requires": [{"character_uid": "char_pov", "fact_id": "secret_1"}]
            }}), 1))
        self.a.db.commit()

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _insert_secret(self, **overrides):
        row = {
            "record_uid": "rec-" + os.urandom(4).hex(),
            "branch_uid": "b1",
            "entity_uid": None,
            "idempotency_key": "b1|secret:secret_1|known_by|E1",
            "rec_type": "secret",
            "field_path": "known_by",
            "scope": "mutable",
            "ref_event_uid": None,
            "was_value": "",
            "now_value": "hidden",
            "cause": "test",
            "when_day": None,
            "when_clock": None,
            "certainty": "confirmed",
            "assertion_status": "active",
            "lifecycle_state": "active",
            "known_by": json.dumps(["char_other"]),
            "links": "",
            "source": "test",
            "reveal_condition": "later",
            "visibility": "character",
            "epistemic_role": "unspecified",
            "record_version": 1,
            "source_message_uid": None,
            "source_swipe_uid": None,
            "source_revision": 1,
            "source_state_version": 0,
            "content_hash": "h-" + os.urandom(4).hex(),
        }
        row.update(overrides)
        cols = ",".join(row.keys())
        qs = ",".join(["?"] * len(row))
        self.a.db.exec(f"INSERT INTO ledger ({cols}) VALUES ({qs})", tuple(row.values()))
        self.a.db.commit()
        return row

    def test_pov_requires_secret_not_in_known_by_flagged(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        self._insert_secret(known_by=json.dumps(["char_other"]))
        result = lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("declared_pov_knowledge_acl_conflict", codes)
        finding = next(f for f in result["findings"] if f["code"] == "declared_pov_knowledge_acl_conflict")
        self.assertEqual(finding["source_refs"]["pov_uid"], "char_pov")
        self.assertEqual(finding["source_refs"]["fact_id"], "secret_1")
        self.assertEqual(finding["evidence"]["match"], "exact_uid_and_entity_id")

    def test_pov_in_known_by_not_flagged(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        self._insert_secret(known_by=json.dumps(["char_pov", "char_other"]))
        result = lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)
        codes = {f["code"] for f in result["findings"]}
        self.assertNotIn("declared_pov_knowledge_acl_conflict", codes)

    def test_different_fact_id_not_flagged(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        self._insert_secret(idempotency_key="b1|secret:other_secret|known_by|E1", known_by=json.dumps(["char_other"]))
        result = lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)
        codes = {f["code"] for f in result["findings"]}
        self.assertNotIn("declared_pov_knowledge_acl_conflict", codes)

    def test_no_scene_pov_not_flagged(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        self.a.db.exec("UPDATE writing_scenes SET pov_uid=NULL WHERE scene_uid=?", (self.scene["scene_uid"],))
        self.a.db.commit()
        self._insert_secret(known_by=json.dumps(["char_other"]))
        result = lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)
        codes = {f["code"] for f in result["findings"]}
        self.assertNotIn("declared_pov_knowledge_acl_conflict", codes)

    def test_non_secret_ledger_type_not_flagged(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        # character record (not secret/knowledge/clue) should not trigger this ACL rule
        self._insert_secret(rec_type="character", idempotency_key="b1|character:secret_1|name|E1", known_by=json.dumps(["char_other"]))
        result = lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)
        codes = {f["code"] for f in result["findings"]}
        self.assertNotIn("declared_pov_knowledge_acl_conflict", codes)



class ContinuityLintRevealRuleConflictTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        reg = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {"item.owner": "mutable", "secret.known_by": "mutable"}}
        self.a = Adapter(self.path, reg)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", book["book_uid"])
        self.scene = self.a.create_writing_object("b1", "scene", "Scene 1", chapter["chapter_uid"])
        self.a.db.exec("UPDATE writing_scenes SET pov_uid=? WHERE scene_uid=?", ("char_pov", self.scene["scene_uid"]))
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", self.scene["scene_uid"], json.dumps({"continuity_review": {"requires": [{"character_uid": "char_pov", "fact_id": "secret_1"}]}}), 1))
        self.a.db.commit()
        self.a.ingest_events("b1", [{"seq": 1, "when": "Day 1, 10:00", "actors": "char_pov",
            "action": "finds key", "outcome": "key found", "consequence": "opens vault",
            "priority": "P1"}], "msg0")
        base = {"id": "secret_1", "scope": "mutable", "ref": "E0001", "was": "unknown",
                "now": "hidden", "cause": "found", "when": "Day 1, 10:00",
                "certainty": "confirmed", "status": "active"}
        res = self.a.commit("b1", [dict(base, type="secret", field="known_by", now="Mira",
                                        known_by=["char_pov"], source="letter",
                                        reveal_condition="reads letter")],
                            "msg1", "sw1", expected_version=self.a.get_state_version("b1"))
        self.assertEqual(res, "committed")
        rows = self.a.db.query("SELECT record_uid FROM ledger WHERE branch_uid=? AND rec_type='secret'", ("b1",))
        self.secret_uid = dict(rows[0])["record_uid"]

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _lint(self):
        from novelforge_runtime.declared_continuity_module import lint_author_declared_continuity
        return lint_author_declared_continuity(self.a, "b1", self.scene["scene_uid"], author_access=True)

    def _set_rule(self, rule):
        v = self.a.get_state_version("b1")
        self.a.update_project_metadata("b1", {"reveal_rules_by_branch": {"b1": {self.secret_uid: rule}}}, v)

    def test_reveal_rule_false_reports_conflict_even_when_known_by_allows(self):
        # rule requires event seq 99 which doesn't exist
        self._set_rule({"event": {"seq": 99}, "exists": True})
        result = self._lint()
        codes = [f["code"] for f in result["findings"]]
        self.assertIn("declared_pov_knowledge_acl_conflict", codes)
        f = next(x for x in result["findings"] if x["code"] == "declared_pov_knowledge_acl_conflict")
        self.assertEqual(f["severity"], "error")
        self.assertIn("reveal_rule_blocks", f["evidence"]["conflict_reasons"])
        self.assertTrue(f["evidence"]["reveal_rule_present"])

    def test_reveal_rule_true_does_not_report_reveal_conflict(self):
        # known_by allows POV, reveal rule is satisfied by existing event 1
        self._set_rule({"event": {"seq": 1}, "exists": True})
        result = self._lint()
        codes = [f["code"] for f in result["findings"]]
        self.assertNotIn("declared_pov_knowledge_acl_conflict", codes)

    def test_known_by_excludes_and_reveal_false_reports_both_reasons(self):
        # make known_by exclude POV
        self.a.db.exec("UPDATE ledger SET known_by=? WHERE record_uid=?", (json.dumps(["char_other"]), self.secret_uid))
        self.a.db.commit()
        self._set_rule({"event": {"seq": 99}, "exists": True})
        result = self._lint()
        f = next(x for x in result["findings"] if x["code"] == "declared_pov_knowledge_acl_conflict")
        self.assertIn("known_by_excludes_pov", f["evidence"]["conflict_reasons"])
        self.assertIn("reveal_rule_blocks", f["evidence"]["conflict_reasons"])


class ContinuityLintEventRefTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", book["book_uid"])
        self.scene = self.a.create_writing_object("b1", "scene", "Scene 1", chapter["chapter_uid"])
        self.a.ingest_events("b1", [{"seq": 1, "when": "Day 1, 10:00", "actors": "mira",
            "action": "finds key", "outcome": "key found", "consequence": "opens vault",
            "priority": "P1"}], "msg0")
        rows = self.a.db.query("SELECT event_uid FROM events WHERE branch_uid=? AND seq=1", ("b1",))
        self.event_uid = dict(rows[0])["event_uid"]

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _set_event_links(self, event_id):
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", self.scene["scene_uid"], json.dumps({"continuity_review": {"event_links": [{"event_id": event_id, "character_uid": "char_pov"}]}}), 1))
        self.a.db.commit()

    def _lint(self):
        from novelforge_runtime.declared_continuity_module import lint_branch_ledger
        return lint_branch_ledger(self.a, "b1", author_access=True)

    def test_recognizable_missing_seq_ref_reports_warning(self):
        self._set_event_links("E999")
        result = self._lint()
        hits = [f for f in result["findings"] if f["code"] == "declared_event_ref_missing_in_active_events"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["severity"], "warning")
        self.assertEqual(hits[0]["source_refs"]["event_ref"], "E999")
        self.assertEqual(hits[0]["evidence"]["ref_kind"], "seq")

    def test_recognizable_missing_evt_uid_ref_reports_warning(self):
        self._set_event_links("evt-missing-123")
        result = self._lint()
        hits = [f for f in result["findings"] if f["code"] == "declared_event_ref_missing_in_active_events"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["evidence"]["ref_kind"], "event_uid")

    def test_existing_seq_ref_not_reported(self):
        self._set_event_links("E1")
        result = self._lint()
        codes = [f["code"] for f in result["findings"]]
        self.assertNotIn("declared_event_ref_missing_in_active_events", codes)

    def test_existing_event_uid_ref_not_reported(self):
        self._set_event_links(self.event_uid)
        result = self._lint()
        codes = [f["code"] for f in result["findings"]]
        self.assertNotIn("declared_event_ref_missing_in_active_events", codes)

    def test_free_form_event_ref_not_reported(self):
        self._set_event_links("battle at dawn")
        result = self._lint()
        codes = [f["code"] for f in result["findings"]]
        self.assertNotIn("declared_event_ref_missing_in_active_events", codes)


if __name__ == "__main__":
    unittest.main()

