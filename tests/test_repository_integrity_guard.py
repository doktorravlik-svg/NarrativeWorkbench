import unittest
import io
import os
from contextlib import redirect_stderr
from unittest.mock import patch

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

    def test_blocked_guard_reports_comparison_base_without_secondary_error(self):
        parent_paths = set(CRITICAL_PATHS) | {f"extra/{i}.txt" for i in range(120)}
        encoded_parent = b"\\0".join(path.encode() for path in sorted(parent_paths)) + b"\\0"

        def fake_git(*args):
            if args == ("rev-parse", "--verify", "target"):
                return b"targetsha\\n"
            if args == ("rev-parse", "--verify", "base"):
                return b"basesha\\n"
            if args == ("ls-tree", "-r", "-z", "--name-only", "targetsha"):
                return b""
            if args == ("ls-tree", "-r", "-z", "--name-only", "basesha"):
                return encoded_parent
            if args == ("rev-parse", "HEAD"):
                return b"targetsha\\n"
            raise AssertionError(f"unexpected git invocation: {args!r}")

        stderr = io.StringIO()
        with patch.dict(os.environ, {
            "REPOSITORY_GUARD_COMMIT": "target",
            "REPOSITORY_GUARD_BASE": "base",
        }), patch("tools.guard_repository_integrity.git", side_effect=fake_git):
            from tools.guard_repository_integrity import main
            with redirect_stderr(stderr):
                result = main()

        self.assertEqual(result, 1)
        self.assertIn("REPOSITORY INTEGRITY GUARD: BLOCKED", stderr.getvalue())
        self.assertIn("comparison base: basesha", stderr.getvalue())
        self.assertNotIn("NameError", stderr.getvalue())

    def test_allows_small_cleanup(self):
        paths = set(CRITICAL_PATHS) | {f"extra/{i}.txt" for i in range(120)}
        errors = evaluate_tree(paths, 500, {"old/one.py", "old/two.py"})
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
