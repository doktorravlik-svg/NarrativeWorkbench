"""End-to-end contract checks for the deterministic Estaran reference project."""
import json
import sys
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from load_reference_project import load_fixture
from novelforge_adapter import Adapter

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


class ReferenceProjectFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "estaran.db"
        load_fixture(self.db_path, reset=True)
        self.adapter = Adapter(str(self.db_path), REGISTRY)

    def tearDown(self):
        self.adapter.close()
        self.temp.cleanup()

    def test_known_pov_visibility_and_secret_non_disclosure(self):
        lyra = self.adapter.build_context("ref-main", "lyra", ["lyra"], budget=5000)
        lyra_text = json.dumps(lyra, ensure_ascii=False)
        lyra_blocks = json.dumps(lyra.get("blocks", []), ensure_ascii=False)
        lyra_sources = {item.get("source_id") for item in lyra.get("sources", [])}
        self.assertNotIn("A second bell rings beneath the drowned tower", lyra_blocks)
        self.assertNotIn("rec-secret", lyra_sources)
        self.assertIn("rec-chart", lyra_sources)

        maelin = self.adapter.build_context("ref-main", "maelin", ["maelin"], budget=5000)
        maelin_text = json.dumps(maelin, ensure_ascii=False)
        self.assertIn("A second bell rings beneath the drowned tower", maelin_text)
        self.assertIn("rec-secret", maelin_text)

    def test_fork_has_independent_copied_reference_data(self):
        self.adapter.ensure_branch("ref-branch-lyra-choice", "ref-story-estaran",
                                   "reference-fixture-child", parent="ref-main")
        child = self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM events WHERE branch_uid='ref-branch-lyra-choice'")[0]["n"]
        parent = self.adapter.db.query(
            "SELECT COUNT(*) AS n FROM events WHERE branch_uid='ref-main'")[0]["n"]
        self.assertEqual(child, 3)
        self.assertEqual(parent, 3)
        self.adapter.db.exec(
            "UPDATE scene_state SET goal='Child-only alternate goal' WHERE branch_uid='ref-branch-lyra-choice'")
        parent_goal = self.adapter.db.query(
            "SELECT goal FROM scene_state WHERE branch_uid='ref-main'")[0]["goal"]
        self.assertEqual(parent_goal, "Identify the missing register page")

    def test_public_example_and_authoring_guide_stay_aligned(self):
        public_example = json.loads(
            (ROOT / "examples" / "estaran_reference_project.json").read_text(encoding="utf-8"))
        test_fixture = json.loads(
            (ROOT / "tests" / "fixtures" / "novelforge_reference_project.json").read_text(encoding="utf-8"))
        self.assertEqual(public_example, test_fixture)

        guide = (ROOT / "docs" / "ESTARAN_REFERENCE_GUIDE_RU.md").read_text(encoding="utf-8")
        for required in ("Entities", "Lore / INIT", "Events", "Ledger", "Dependencies",
                         "Scene", "known_by", "reveal_condition", "POV", "Candidate",
                         "не является таким форматом", "нагруз"):
            self.assertIn(required, guide)

    def test_reference_expectations_and_loader_check_only(self):
        fixture = json.loads((ROOT / "examples" / "estaran_reference_project.json").read_text(encoding="utf-8"))
        self.assertEqual(fixture["fixture_version"], "1.0.0")
        self.assertEqual(fixture["scene"]["scene_uid"], fixture["scene"]["payload"]["scene_id"])
        records = {row["record_uid"] for row in fixture["ledger"]}
        events = {row["event_uid"] for row in fixture["events"]}
        for row in fixture["ledger"]:
            self.assertIn(row["ref_event_uid"], events)
        for row in fixture["record_dependencies"]:
            self.assertIn(row["parent_record_uid"], records)
            self.assertIn(row["child_record_uid"], records)
        for pov, expectation in fixture["expected"]["pov_visibility"].items():
            self.assertTrue(set(expectation.get("must_include", [])) <= records)
            self.assertTrue(set(expectation.get("must_exclude", [])) <= records)
        self.adapter.close()
        result = subprocess.run(
            [sys.executable, str(ROOT / "tests" / "load_reference_project.py"),
             "--db", str(self.db_path), "--check-only"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Reference fixture verification: PASS", result.stdout)

    def test_reference_backup_restore_roundtrip(self):
        from novelforge_runtime.backup import create_backup, restore_backup
        snapshot = self.db_path.parent / "estaran-snapshot.db"
        self.adapter.close()
        # Use a closed rollback-journal target so this test isolates reference data.
        with sqlite3.connect(str(self.db_path)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0], "delete")
        backup = create_backup(self.db_path, snapshot)
        self.assertEqual(backup["integrity"], "ok")
        with sqlite3.connect(str(self.db_path)) as connection:
            connection.execute("DELETE FROM record_deps")
        restored = restore_backup(self.db_path, snapshot)
        self.assertEqual(restored["integrity"], "ok")
        self.adapter = Adapter(str(self.db_path), REGISTRY)
        self.assertEqual(self.adapter.db.query("SELECT COUNT(*) AS n FROM record_deps")[0]["n"], 3)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_fixture_has_stable_counts_and_foreign_keys(self):
        for table, expected in (("entities", 6), ("init_cards", 5), ("events", 3), ("ledger", 4)):
            actual = self.adapter.db.query(
                "SELECT COUNT(*) AS n FROM %s WHERE branch_uid=?" % table, ("ref-main",))[0]["n"]
            self.assertEqual(actual, expected, table)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

if __name__ == "__main__":
    unittest.main()
