import unittest

from novelforge_runtime.declared_continuity_module import (
    StaleAnalysisError,
    declared_continuity_protocol,
    lint_author_declared_continuity,
    review_author_declared_continuity,
)


class FakeAdapter:
    def __init__(self):
        self.versions = [4, 4, 4]
        self.calls = 0

    def get_state_version(self, branch):
        if len(self.versions) == 1:
            return self.versions[0]
        return self.versions.pop(0)

    def review_declared_continuity(self, branch, scene):
        self.calls += 1
        return {
            "scene_uid": scene,
            "findings": [{
                "code": "declared_presence_state_unknown",
                "severity": "info",
                "message": "Presence cannot be verified.",
                "source_refs": {"scene_uid": "private-other-scene"},
                "evidence": {"private": "secret"},
            }],
        }


class DeclaredContinuityModuleTests(unittest.TestCase):
    def test_author_review_returns_only_sanitized_finding(self):
        adapter = FakeAdapter()
        result = review_author_declared_continuity(adapter, "branch", "scene", author_access=True)
        self.assertEqual(result[0].rule_id, "declared_presence_state_unknown")
        self.assertEqual(result[0].evidence[0].source_id, "scene")
        self.assertEqual(result[0].evidence[0].source_revision, "branch-state:4")
        self.assertNotIn("secret", repr(result))
        self.assertNotIn("private-other-scene", repr(result))
        self.assertEqual(adapter.calls, 1)

    def test_missing_author_access_fails_before_adapter_call(self):
        adapter = FakeAdapter()
        for access in (False, None, 1):
            with self.subTest(access=access), self.assertRaises(PermissionError):
                review_author_declared_continuity(adapter, "branch", "scene", author_access=access)
        self.assertEqual(adapter.calls, 0)

    def test_changed_branch_rejects_result(self):
        adapter = FakeAdapter()
        adapter.versions = [4, 5]
        with self.assertRaises(StaleAnalysisError):
            review_author_declared_continuity(adapter, "branch", "scene", author_access=True)



class DeclaredContinuityLintEnvelopeTests(unittest.TestCase):
    def test_lint_returns_stable_read_only_envelope(self):
        adapter = FakeAdapter()
        result = lint_author_declared_continuity(adapter, "branch", "scene", author_access=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["protocol"]["schema_version"], "continuity_lint.v1")
        self.assertEqual(result["protocol"]["rule_version"], "declared_continuity.v1")
        self.assertEqual(result["protocol"]["read_only"], True)
        self.assertEqual(result["protocol"]["mutates_canon"], False)
        self.assertEqual(result["protocol"]["mutates_outbox"], False)
        self.assertEqual(result["state_version"], 4)
        self.assertEqual(result["scene_uid"], "scene")
        self.assertEqual(result["scope"], "author_declared_metadata_only")
        self.assertFalse(result["natural_language_inference"])
        self.assertEqual(result["earlier_scene_count"], 0)
        self.assertIn("limitations", result)
        self.assertEqual(len(result["findings"]), 1)
        finding = result["findings"][0]
        self.assertEqual(finding["rule_id"], "declared_presence_state_unknown")
        self.assertEqual(finding["code"], "declared_presence_state_unknown")
        self.assertEqual(finding["severity"], "info")
        self.assertEqual(finding["rule_version"], "declared_continuity.v1")
        self.assertEqual(finding["confidence_basis"], "deterministic_declared_metadata")
        # Public lint envelope keeps declared-metadata evidence/source refs for author tooling.
        self.assertEqual(finding["source_refs"]["scene_uid"], "private-other-scene")
        self.assertEqual(adapter.calls, 1)

    def test_lint_rejects_bad_expected_version(self):
        adapter = FakeAdapter()
        with self.assertRaises(StaleAnalysisError):
            lint_author_declared_continuity(adapter, "branch", "scene", author_access=True, expected_version=3)

    def test_lint_rejects_missing_author_access(self):
        adapter = FakeAdapter()
        with self.assertRaises(PermissionError):
            lint_author_declared_continuity(adapter, "branch", "scene", author_access=False)

    def test_protocol_descriptor_is_stable(self):
        proto = declared_continuity_protocol()
        self.assertEqual(proto["module_id"], "declared_continuity")
        self.assertIn("scene_uid", proto["input"])
        self.assertIn("no_auto_fix", proto["limitations"])


if __name__ == "__main__":
    unittest.main()
