import contextlib
import io
import os
import unittest
from unittest.mock import patch

import tools.guard_repository_integrity as guard
from tools.guard_repository_integrity import (
    CRITICAL_PATHS,
    MINIMUM_TRACKED_FILES,
    deletion_limit,
    evaluate_tree,
)


class RepositoryIntegrityGuardTests(unittest.TestCase):
    def test_deletion_budget_has_floor_and_scales(self):
        self.assertEqual(deletion_limit(100), 20)
        self.assertEqual(deletion_limit(500), 25)
        self.assertEqual(deletion_limit(2000), 100)

    def test_rejects_missing_critical_project_files(self):
        paths = set(CRITICAL_PATHS) | {f"extra/{i}.txt" for i in range(MINIMUM_TRACKED_FILES)}
        paths.remove("PLAN2.md")
        errors = evaluate_tree(paths, len(paths), set())
        self.assertTrue(any("PLAN2.md" in error for error in errors))

    def test_rejects_mass_deletion(self):
        paths = set(CRITICAL_PATHS) | {f"extra/{i}.txt" for i in range(120)}
        deleted = {f"old/{i}.py" for i in range(30)}
        errors = evaluate_tree(paths, 500, deleted)
        self.assertTrue(any("deletes 30 files" in error for error in errors))

    def test_allows_small_cleanup(self):
        paths = set(CRITICAL_PATHS) | {f"extra/{i}.txt" for i in range(120)}
        errors = evaluate_tree(paths, 500, {"old/one.py", "old/two.py"})
        self.assertEqual(errors, [])

    def test_blocked_guard_reports_target_and_base_without_crashing(self):
        def fake_git(*args):
            if args[:2] == ("rev-parse", "--verify"):
                return (args[2] + "-resolved\\n").encode()
            if args[:3] == ("ls-tree", "-r", "-z"):
                if args[-1] == "target-resolved":
                    return b"only-one-file\\0"
                return b"PLAN2.md\\0PLAN3.md\\0Plan.md\\0README.md\\0"
            raise AssertionError(args)

        stderr = io.StringIO()
        with patch.dict(os.environ, {
            "REPOSITORY_GUARD_COMMIT": "target",
            "REPOSITORY_GUARD_BASE": "base",
        }), patch.object(guard, "git", side_effect=fake_git), contextlib.redirect_stderr(stderr):
            result = guard.main()

        self.assertEqual(result, 1)
        self.assertIn("REPOSITORY INTEGRITY GUARD: BLOCKED", stderr.getvalue())
        self.assertIn("target: target-resolved", stderr.getvalue())
        self.assertIn("base: base-resolved", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
