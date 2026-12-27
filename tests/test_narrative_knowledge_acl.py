"""Focused regression tests for the fail-closed narrative knowledge ACL."""
import unittest

from novelforge_adapter.common import KnowledgeAccessController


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

    def test_disproved_belief_is_not_rewritten_by_access_policy(self):
        rec = {"rec_type": "knowledge", "known_by": '["pov-a"]',
               "certainty": "disproved", "now_value": "The king is immortal"}
        self.assertTrue(self.limited.can_inject(rec, "pov-a", [])[0])
        self.assertEqual(rec["certainty"], "disproved")
        self.assertEqual(rec["now_value"], "The king is immortal")


if __name__ == "__main__":
    unittest.main()
