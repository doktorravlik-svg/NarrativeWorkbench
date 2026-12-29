"""Focused regression tests for the fail-closed narrative knowledge ACL."""
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.common import KnowledgeAccessController, Validator


class KnowledgeAccessPolicyTests(unittest.TestCase):
    def setUp(self):
        self.limited = KnowledgeAccessController("limited")
        self.omniscient = KnowledgeAccessController("omniscient")

    def test_missing_pov_does_not_inherit_participant_knowledge(self):
        rec = {"rec_type": "secret", "known_by": '["pov-b"]'}
        self.assertFalse(self.limited.can_inject(rec, None, ["pov-b"])[0])
        self.assertFalse(self.limited.can_narrate(rec, None))

    def test_only_explicit_pov_identity_grants_limited_knowledge(self):
        rec = {"rec_type": "knowledge", "known_by": '["pov-a"]'}
        self.assertTrue(self.limited.can_inject(rec, "pov-a", ["pov-b"])[0])
        self.assertTrue(self.limited.can_narrate(rec, "pov-a"))
        self.assertFalse(self.limited.can_inject(rec, "pov-b", ["pov-a"])[0])

    def test_omniscient_mode_does_not_override_author_only_visibility(self):
        rec = {"rec_type": "knowledge", "known_by": '["pov-a"]',
               "visibility": "author_only"}
        self.assertFalse(self.omniscient.can_inject(rec, "pov-a", ["pov-a"])[0])
        self.assertFalse(self.omniscient.can_narrate(rec, "pov-a"))
        self.assertFalse(self.omniscient.can_act_on(rec, "pov-a"))

    def test_malformed_records_fail_closed(self):
        self.assertFalse(self.limited.can_inject(None, "pov-a", [])[0])
        self.assertFalse(self.limited.can_narrate({}, "pov-a"))
        self.assertFalse(self.limited.can_act_on({"rec_type": None}, "pov-a"))
        self.assertFalse(self.limited.can_inject(
            {"rec_type": "secret", "known_by": 123}, "pov-a", [])[0])
        self.assertFalse(self.limited.can_inject(
            {"rec_type": "item", "visibility": ["character"]}, "pov-a", [])[0])

    def test_disproved_belief_is_not_rewritten_by_access_policy(self):
        rec = {"rec_type": "knowledge", "known_by": '["pov-a"]',
               "certainty": "disproved", "now_value": "The king is immortal"}
        self.assertTrue(self.limited.can_inject(rec, "pov-a", [])[0])
        self.assertEqual(rec["certainty"], "disproved")
        self.assertEqual(rec["now_value"], "The king is immortal")

    def test_character_belief_and_rumor_require_explicit_known_by(self):
        validator = Validator(type("Registry", (), {
            "resolve": lambda self, rec_type, field: ("mutable", rec_type + "." + field)
        })())
        base = {"type": "knowledge", "id": "chr-a", "field": "belief",
                "scope": "mutable", "ref": "E1", "was": "unknown", "now": "The king is immortal",
                "cause": "heard a rumor", "when": "Day 1, 10:00", "certainty": "disproved",
                "status": "active", "source": "market rumor",
                "epistemic_role": "character_belief"}
        self.assertEqual(validator.validate_update(dict(base), False)[0], "reject")
        with_known = dict(base, known_by=["chr-a"])
        self.assertEqual(validator.validate_update(with_known, False)[0], "accept")
        rumor = dict(with_known, epistemic_role="rumor")
        self.assertEqual(validator.validate_update(rumor, False)[0], "accept")

    def test_author_knowledge_requires_explicit_author_correction(self):
        validator = Validator(type("Registry", (), {
            "resolve": lambda self, rec_type, field: ("mutable", rec_type + "." + field)
        })())
        rec = {"type": "knowledge", "id": "author", "field": "belief",
               "scope": "mutable", "ref": "E1", "was": "unknown", "now": "Hidden author truth",
               "cause": "author note", "when": "Day 1, 10:00", "certainty": "confirmed",
               "status": "active", "source": "author", "visibility": "author_only",
               "epistemic_role": "author_knowledge"}
        self.assertEqual(validator.validate_update(dict(rec), False)[0], "reject")
        self.assertEqual(validator.validate_update(dict(rec), True)[0], "accept")
        self.assertFalse(self.omniscient.can_inject({
            "rec_type": "knowledge", "known_by": [], "visibility": "author_only",
            "epistemic_role": "author_knowledge"}, None, [])[0])


class PersistedEpistemicContractTests(unittest.TestCase):
    def setUp(self):
        self.path = tempfile.mktemp(suffix=".db")
        registry = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
                    "fields": {"knowledge.belief": "mutable"}}
        self.adapter = Adapter(self.path, registry)
        self.adapter.ensure_branch("b", "story", "chat")
        self.adapter.ingest_events("b", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": ["chr-a"],
            "action": "heard a claim", "outcome": "claim repeated",
            "consequence": "belief formed", "priority": "P1"}], None)

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _record(self, role="character_belief", visibility="character"):
        return {"type": "knowledge", "id": "chr-a", "field": "belief", "scope": "mutable",
                "ref": "E1", "was": "unknown", "now": "The king is immortal",
                "cause": "heard a market rumor", "when": "Day 1, 10:01",
                "certainty": "disproved", "status": "active", "source": "market witness",
                "known_by": ["chr-a"], "visibility": visibility, "epistemic_role": role}

    def test_persisted_character_belief_is_not_visible_to_other_pov_or_search(self):
        version = self.adapter.get_state_version("b")
        self.assertEqual(self.adapter.commit("b", [self._record()], "m-belief", "sw1", version), "committed")
        row = self.adapter.db.query(
            "SELECT visibility,epistemic_role,certainty FROM ledger WHERE branch_uid='b'")[0]
        self.assertEqual((row["visibility"], row["epistemic_role"], row["certainty"]),
                         ("character", "character_belief", "disproved"))
        visible = self.adapter.search_narrative("b", "immortal", pov_char="chr-a", participants=["chr-a"],
                                                mode="literal")
        self.assertEqual(visible[0]["epistemic_role"], "character_belief")
        self.assertEqual(visible[0]["certainty"], "disproved")
        # WAL pre-image rollback must restore the new typed fields too.
        pre_image = dict(self.adapter.db.query("SELECT * FROM ledger WHERE branch_uid='b'")[0])
        self.adapter.db.exec(
            "UPDATE ledger SET visibility='author_only',epistemic_role='author_knowledge' "
            "WHERE record_uid=?", (pre_image["record_uid"],))
        self.adapter._rollback({pre_image["idempotency_key"]: pre_image})
        restored = self.adapter.db.query(
            "SELECT visibility,epistemic_role FROM ledger WHERE record_uid=?",
            (pre_image["record_uid"],))[0]
        self.assertEqual((restored["visibility"], restored["epistemic_role"]),
                         ("character", "character_belief"))
        # Fork copies the complete Ledger row, including the new dimensions.
        self.adapter.ensure_branch("child", "story", "child-chat", parent="b")
        child = self.adapter.db.query(
            "SELECT visibility,epistemic_role,certainty FROM ledger WHERE branch_uid='child'")[0]
        self.assertEqual((child["visibility"], child["epistemic_role"], child["certainty"]),
                         ("character", "character_belief", "disproved"))
        hidden = self.adapter.search_narrative("b", "immortal", pov_char="chr-b", participants=["chr-b"],
                                               mode="literal")
        self.assertEqual(hidden, [])
        context = self.adapter.build_context("b", "chr-b", ["chr-b"])
        self.assertNotIn("The king is immortal", str(context["blocks"]))

    def test_persisted_author_knowledge_is_never_narrated_even_omniscient(self):
        rec = self._record("author_knowledge", "author_only")
        rec["known_by"] = []
        version = self.adapter.get_state_version("b")
        self.assertEqual(self.adapter.commit("b", [rec], "m-author", "sw1", version), "noop")
        self.assertEqual(self.adapter.db.query("SELECT COUNT(*) AS n FROM ledger WHERE branch_uid='b'")[0]["n"], 0)
        version = self.adapter.get_state_version("b")
        self.assertEqual(self.adapter.commit("b", [rec], "m-author", "sw1", version, user_correction=True),
                         "committed")
        self.adapter.acl.pov_mode = "omniscient"
        self.assertEqual(self.adapter.search_narrative("b", "immortal", pov_char=None, participants=[],
                                                       mode="literal"), [])
        # Even an archived author-only row may still be represented in an
        # older unqualified Summary, so it must continue to block Summary injection.
        self.adapter.db.exec(
            "UPDATE ledger SET lifecycle_state='archived' WHERE branch_uid='b'")
        context = self.adapter.build_context("b", None, [])
        self.assertTrue(context["hidden_knowledge"])
        self.assertTrue(context["hidden_author_only"])


if __name__ == "__main__":
    unittest.main()
