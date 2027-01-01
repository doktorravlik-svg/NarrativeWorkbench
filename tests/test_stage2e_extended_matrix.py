"""Stage 2E extended matrix: crash-injection atomicity checks.

These tests deliberately terminate a child interpreter before its SQLite
transaction COMMIT. They verify SQLite rollback on reopen and that the Adapter
does not publish partial state for source policy, summary taint, or memory
outbox operations.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable", "item.owner": "mutable"},
}

CHILD_SCRIPT = str(ROOT / "tests" / "stage2e_crash_child.py")


class Stage2ECrashMatrixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = str(Path(self.tmp.name) / "stage2e.db")
        adapter = Adapter(self.db_path, REGISTRY)
        adapter.ensure_branch("main", "story", "chat")
        self.initial_version = adapter.get_state_version("main")
        adapter.close()

    def _run_child(self, mode):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        return subprocess.run(
            [sys.executable, CHILD_SCRIPT, self.db_path, mode],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=30)

    def test_set_source_policy_cas_rollback_after_kill(self):
        result = self._run_child("set_source_policy")
        self.assertEqual(result.returncode, 74, result.stdout + result.stderr)

        adapter = Adapter(self.db_path, REGISTRY)
        try:
            rows = adapter.db.query(
                "SELECT source_kind, source_uid FROM writing_source_policies "
                "WHERE branch_uid='main'")
            self.assertEqual(rows, [])
            self.assertTrue(adapter.get_recovery_status()["ok"])
        finally:
            adapter.close()

    def test_summary_taint_and_purge_are_atomic(self):
        result = self._run_child("summary_taint")
        self.assertEqual(result.returncode, 74, result.stdout + result.stderr)

        adapter = Adapter(self.db_path, REGISTRY)
        try:
            self.assertEqual(adapter.get_state_version("main"), self.initial_version)
            rows = adapter.db.query(
                "SELECT 1 FROM branch_summary_taint WHERE branch_uid='main'")
            self.assertEqual(rows, [])
            self.assertTrue(adapter.get_recovery_status()["ok"])
        finally:
            adapter.close()

    def test_retry_memory_task_crash_rolls_back_lease(self):
        result = self._run_child("memory_task_retry")
        self.assertEqual(result.returncode, 74, result.stdout + result.stderr)

        adapter = Adapter(self.db_path, REGISTRY)
        try:
            rows = adapter.db.query(
                "SELECT task_uid, status, lease_token, attempts FROM memory_outbox "
                "WHERE branch_uid='main'")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "leased")
            self.assertEqual(rows[0]["attempts"], 1)
            self.assertTrue(adapter.get_recovery_status()["ok"])
        finally:
            adapter.close()

    def test_complete_memory_task_crash_rolls_back_completion(self):
        result = self._run_child("memory_task_complete")
        self.assertEqual(result.returncode, 74, result.stdout + result.stderr)

        adapter = Adapter(self.db_path, REGISTRY)
        try:
            rows = adapter.db.query(
                "SELECT task_uid, status FROM memory_outbox "
                "WHERE branch_uid='main'")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "leased")
            proposals = adapter.db.query(
                "SELECT 1 FROM writing_canon_proposals WHERE branch_uid='main'")
            self.assertEqual(proposals, [])
            self.assertTrue(adapter.get_recovery_status()["ok"])
        finally:
            adapter.close()


if __name__ == "__main__":
    unittest.main()