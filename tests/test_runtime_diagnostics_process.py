"""Cross-process RuntimeDiagnostics append and rotation tests."""
import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path


def _diagnostic_worker(path, index):
    from novelforge_runtime.diagnostics import RuntimeDiagnostics
    sink = RuntimeDiagnostics(path, max_bytes=1024 * 1024)
    for item in range(25):
        sink.record("worker-event", request_uid="w%d-%d" % (index, item),
                    elapsed_ms=item, endpoint="http://localhost:5001/v1/private")


class RuntimeDiagnosticsProcessTests(unittest.TestCase):
    def test_concurrent_processes_append_complete_jsonl_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime.jsonl"
            context = multiprocessing.get_context("spawn")
            workers = [context.Process(target=_diagnostic_worker,
                                       args=(str(path), index))
                       for index in range(6)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(60)
            for worker in workers:
                if worker.is_alive():
                    worker.terminate()
                    worker.join()
                    self.fail("diagnostics writer did not finish")
                self.assertEqual(worker.exitcode, 0)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 150)
            rows = [json.loads(line) for line in lines]
            self.assertEqual(len({row["request_uid"] for row in rows}), 150)
            self.assertTrue(all(row["endpoint"] == "http://localhost:5001"
                                for row in rows))

    def test_rotation_keeps_active_jsonl_valid_and_bounded(self):
        from novelforge_runtime.diagnostics import RuntimeDiagnostics
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime.jsonl"
            sink = RuntimeDiagnostics(path, max_bytes=1024)
            for index in range(80):
                sink.record("rotate", request_uid="r%d" % index,
                            model="local-model")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(lines)
            self.assertLessEqual(path.stat().st_size, 1024)
            self.assertTrue(all(isinstance(json.loads(line), dict)
                                for line in lines))
            self.assertTrue(path.with_suffix(".jsonl.1").exists())
            self.assertLessEqual(len(sink.snapshot(limit=100)["events"]), 100)


if __name__ == "__main__":
    unittest.main()
