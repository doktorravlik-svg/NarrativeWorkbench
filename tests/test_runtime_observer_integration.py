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


    def test_loop_detector_uses_utf8_byte_bounds_and_multilingual_variety(self):
        from unittest.mock import patch
        from novelforge_runtime import observer_facade
        detector = observer_facade.looks_like_generation_loop
        self.assertFalse(detector("x" * 79))
        self.assertTrue(detector("я" * 40))
        varied = " ".join(
            "记录%d：旅人发现第%d封信，决定继续前往北方。" % (n,n)
            for n in range(120))
        varied += " " + " ".join(
            "مقطع%d: وصل المسافر إلى مدينة جديدة واختار طريقاً مختلفاً." % n
            for n in range(120))
        self.assertFalse(detector(varied))
        observed = []
        original = observer_facade.zlib.compress
        def bounded(data, level=6):
            observed.append(len(data))
            return original(data, level=level)
        with patch.object(observer_facade.zlib, "compress", side_effect=bounded):
            detector("界" * 10000)
        self.assertTrue(observed)
        self.assertLessEqual(max(observed), 8192)

    def test_zlib_loop_detector_flags_repeated_output_without_false_positive_on_varied_text(self):
        from novelforge_runtime.observer_facade import looks_like_generation_loop
        self.assertTrue(looks_like_generation_loop("repeat the same phrase " * 80))
        self.assertFalse(looks_like_generation_loop(
            " ".join("unique%d" % i for i in range(120))))
        self.assertFalse(looks_like_generation_loop("short repeated repeated"))

    def test_runtime_opt_in_fallback_uses_adapter_fence_without_enqueue(self):
        from unittest.mock import Mock
        from novelforge_runtime.runtime import NovelForgeRuntime
        runtime = NovelForgeRuntime.__new__(NovelForgeRuntime)
        runtime.adapter = Mock()
        runtime.adapter.persist_chapter_scene_summary_rollup.return_value = {"status": "created"}
        with self.assertRaises(RuntimeError):
            runtime.persist_observer_fallback_rollup("main", "chapter", 7)
        observer = runtime.enable_runtime_observer(self.path)
        with self.assertRaises(RuntimeError):
            runtime.persist_observer_fallback_rollup("main", "chapter", 7)
        for _ in range(3):
            observer.on_llm_task_finished(duration_ms=1, schema_valid=False)
        for invalid in (None, True, "7", -1):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                runtime.persist_observer_fallback_rollup("main", "chapter", invalid)
        result = runtime.persist_observer_fallback_rollup("main", "chapter", 7)
        self.assertEqual(result["status"], "created")
        runtime.adapter.persist_chapter_scene_summary_rollup.assert_called_once_with(
            "main", "chapter", 7, "detailed")
        runtime.adapter.enqueue_chapter_llm_synopsis.assert_not_called()
        self.assertTrue(runtime.close_runtime_observer())

    def test_worker_observer_does_not_change_result_or_persist_raw_text(self):
        from unittest.mock import Mock, patch
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        observer = Mock()
        observer.on_llm_task_finished.side_effect = RuntimeError("telemetry failed")
        expected = {"status": "completed", "task_uid": "task"}
        with patch("novelforge_adapter.chapter_synopsis_worker._run_chapter_synopsis") as worker:
            worker.side_effect = lambda adapter, task, generate, loader: (
                generate(None, None, None, None, None) and expected)
            result = run_chapter_synopsis(Mock(), {}, lambda *args: "private prose", observer=observer)
        self.assertIs(result, expected)
        observer.on_llm_task_finished.assert_called_once()
        self.assertFalse(observer.on_llm_task_finished.call_args.kwargs.get("quarantined", False))

    def test_swallowed_transport_errors_reach_observer_without_changing_retry(self):
        from unittest.mock import Mock, patch
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        for error, flag in ((TimeoutError("secret"), "timed_out"),
                            (ConnectionError("secret"), "provider_unreachable")):
            observer = Mock()
            expected = {"status": "retry_wait", "task_uid": "task"}
            def swallowed(adapter, task, generate, loader):
                try:
                    generate(None, None, None, None, None)
                except Exception:
                    return expected
            with self.subTest(flag=flag), patch(
                    "novelforge_adapter.chapter_synopsis_worker._run_chapter_synopsis",
                    side_effect=swallowed):
                result = run_chapter_synopsis(
                    Mock(), {}, Mock(side_effect=error), observer=observer)
                self.assertIs(result, expected)
                observer.on_llm_task_finished.assert_called_once()
                kwargs = observer.on_llm_task_finished.call_args.kwargs
                self.assertTrue(kwargs[flag])
                self.assertNotIn("secret", repr(kwargs))

    def test_runtime_context_flushes_observer_and_preserves_body_exception(self):
        from novelforge_runtime.runtime import NovelForgeRuntime
        runtime = NovelForgeRuntime.__new__(NovelForgeRuntime)
        observer = runtime.enable_runtime_observer(self.path)
        observer.on_llm_task_finished(duration_ms=1, schema_valid=False)
        with self.assertRaisesRegex(RuntimeError, "body failure"):
            with runtime as entered:
                self.assertIs(entered, runtime)
                raise RuntimeError("body failure")
        self.assertIsNotNone(self.read())
        from unittest.mock import Mock
        runtime.observer = Mock()
        runtime.observer.close.side_effect = ValueError("close failure")
        with self.assertRaisesRegex(RuntimeError, "body failure"):
            with runtime:
                raise RuntimeError("body failure")
        with self.assertRaisesRegex(ValueError, "close failure"):
            with runtime:
                pass

    def test_dual_rollup_reconciliation_is_atomic_and_version_fenced(self):
        from unittest.mock import Mock
        from novelforge_adapter.chapter_rollup_archive import ChapterRollupArchiveMixin
        adapter = ChapterRollupArchiveMixin.__new__(ChapterRollupArchiveMixin)
        adapter.db = Mock()
        adapter._schedule_chapter_rollup_in_transaction = Mock(
            side_effect=[{"status": "created"}, {"status": "waiting_for_sources"}])
        result = adapter.reconcile_chapter_scene_summary_rollups("main", "chapter", 7)
        self.assertEqual(result["one_line"]["status"], "created")
        self.assertEqual(result["detailed"]["status"], "waiting_for_sources")
        adapter.db.commit.assert_called_once()
        adapter.db.reset_mock()
        adapter._schedule_chapter_rollup_in_transaction.side_effect = [
            {"status": "created"}, RuntimeError("integrity failure")]
        with self.assertRaises(RuntimeError):
            adapter.reconcile_chapter_scene_summary_rollups("main", "chapter", 7)
        adapter.db.rollback.assert_called_once()
        adapter.db.commit.assert_not_called()
        adapter.db.reset_mock()
        for invalid in (None, True, -1, "7"):
            with self.assertRaises(ValueError):
                adapter.reconcile_chapter_scene_summary_rollups("main", "chapter", invalid)
        adapter.db.begin.assert_not_called()

    def test_observer_does_not_recreate_database_removed_during_lease_wait(self):
        from contextlib import contextmanager
        from unittest.mock import patch

        observer = RuntimeObserverFacade(self.path)

        @contextmanager
        def remove_before_open(_path):
            self.path.unlink()
            yield

        # The initial is_file() succeeds; simulate removal before sqlite opens.
        with patch("novelforge_runtime.observer_facade.MaintenanceLease",
                   side_effect=remove_before_open):
            self.assertFalse(observer.close())
        self.assertFalse(self.path.exists())

    def test_observer_existing_uri_special_character_path(self):
        path = self.path.parent / "observer #? unicode.db"
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        observer = RuntimeObserverFacade(path)
        self.assertTrue(observer.close())
        with sqlite3.connect(path) as conn:
            self.assertIsNotNone(conn.execute(
                "SELECT value FROM meta WHERE key=?", (META_OBSERVER_KEY,)).fetchone())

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
