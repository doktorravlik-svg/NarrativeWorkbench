import unittest

from novelforge_runtime.declared_continuity_module import (
    StaleAnalysisError,
    review_author_declared_continuity,
)


class FakeAdapter:
    def __init__(self):
        self.versions = [4, 4]
        self.calls = 0

    def get_state_version(self, branch):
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


if __name__ == "__main__":
    unittest.main()
