import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from novelforge_runtime.observer_facade import META_OBSERVER_KEY, RuntimeObserverFacade


class RuntimeObserverIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "observer.db"
        with sqlite3.connect(self.path) as conn:
            conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def read(self):
        with sqlite3.connect(self.path) as conn:
            return conn.execute("SELECT value FROM meta WHERE key=?", (META_OBSERVER_KEY,)).fetchone()

    def test_repetition_persistence_and_recovery(self):
        f = RuntimeObserverFacade(self.path)
        for _ in range(3):
            f.on_llm_task_finished(duration_ms=20, schema_valid=True, output_text="repeat " * 40)
        self.assertTrue(f.should_use_deterministic_rollup_fallback())
        self.assertTrue(f.close())
        self.assertNotIn("repeat", self.read()[0])
        g = RuntimeObserverFacade(self.path)
        self.assertTrue(g.should_use_deterministic_rollup_fallback())
        for i in range(6):
            g.on_llm_task_finished(duration_ms=10, schema_valid=True, output_text="varied " + str(i))
        self.assertFalse(g.should_use_deterministic_rollup_fallback())
        self.assertTrue(g.close())
        self.assertFalse(RuntimeObserverFacade(self.path).should_use_deterministic_rollup_fallback())

    def test_stale_writer_cannot_overwrite_newer_baseline(self):
        a, b = RuntimeObserverFacade(self.path), RuntimeObserverFacade(self.path)
        self.assertTrue(a.close())
        self.assertFalse(b.close())
        self.assertEqual(json.loads(self.read()[0])["generation"], 1)

    def test_corrupt_baseline_is_not_silently_overwritten(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("INSERT INTO meta VALUES(?,?)", (META_OBSERVER_KEY, "{broken"))
        f = RuntimeObserverFacade(self.path)
        self.assertFalse(f.load_from_meta())
        self.assertFalse(f.close())
        self.assertEqual(self.read()[0], "{broken")

    def test_switch_does_not_clear_fallback_and_no_database_is_created(self):
        f = RuntimeObserverFacade(self.path)
        f.on_llm_task_finished(duration_ms=1, schema_valid=False, provider_unreachable=True)
        f.on_model_or_provider_switched()
        self.assertTrue(f.should_use_deterministic_rollup_fallback())
        missing = self.path.parent / "missing.db"
        self.assertFalse(RuntimeObserverFacade(missing).close())
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
