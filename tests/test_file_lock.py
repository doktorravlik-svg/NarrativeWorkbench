"""Cross-process regression tests for file-backed runtime state."""
import json
import multiprocessing
import tempfile
import threading
from unittest.mock import patch
import unittest
from pathlib import Path


def _save_profile_worker(path, index):
    from novelforge_runtime.profiles import save_profile
    save_profile(path, "worker-%d" % index, {"temperature": 0.7 + index / 100})


def _save_provider_worker(path, index):
    from novelforge_runtime.providers import save_provider_entry
    save_provider_entry("worker-%d" % index, {
        "type": "openai_compatible",
        "base_url": "http://127.0.0.1:%d/v1" % (12000 + index),
        "model": "model-%d" % index,
    }, path=path, environ={})


def _usage_worker(path, index):
    from novelforge_runtime.token_usage import record_usage
    for item in range(20):
        record_usage(path, "p%d" % index, "stable", "m",
                     {"prompt_tokens": 10, "completion_tokens": 2,
                      "total_tokens": 12})


def _run_workers(target, path, count=6):
    context = multiprocessing.get_context("spawn")
    workers = [context.Process(target=target, args=(str(path), i))
               for i in range(count)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(60)
    for worker in workers:
        if worker.is_alive():
            worker.terminate()
            worker.join()
            raise AssertionError("worker did not finish")
        if worker.exitcode != 0:
            raise AssertionError("worker failed with exit code %s" % worker.exitcode)


class InterProcessStorageTests(unittest.TestCase):
    def test_independent_paths_do_not_block_each_other(self):
        from novelforge_runtime.file_lock import interprocess_lock
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "first.json"
            second = Path(tmp) / "second.json"
            first_held = threading.Event()
            release_first = threading.Event()
            second_acquired = threading.Event()

            def hold_first():
                with interprocess_lock(first):
                    first_held.set()
                    release_first.wait(2)

            def acquire_second():
                with interprocess_lock(second):
                    second_acquired.set()

            one = threading.Thread(target=hold_first, daemon=True)
            two = threading.Thread(target=acquire_second, daemon=True)
            one.start()
            self.assertTrue(first_held.wait(1))
            two.start()
            try:
                self.assertTrue(second_acquired.wait(0.5),
                                "a lock on one path must not serialize another path")
            finally:
                release_first.set()
                one.join(2)
                two.join(2)
            self.assertFalse(one.is_alive())
            self.assertFalse(two.is_alive())

    def test_concurrent_profile_updates_are_not_lost(self):
        from novelforge_runtime.profiles import load_profiles
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profiles.json"
            _run_workers(_save_profile_worker, path)
            profiles = load_profiles(path)
            self.assertTrue(all("worker-%d" % i in profiles for i in range(6)))

    def test_concurrent_provider_updates_are_not_lost(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            path.write_text(json.dumps({
                "version": 1, "active": "koboldcpp",
                "providers": {"koboldcpp": {
                    "type": "koboldcpp", "base_url": "http://127.0.0.1:5001/v1",
                    "model": "local"}},
            }), encoding="utf-8")
            _run_workers(_save_provider_worker, path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(all("worker-%d" % i in data["providers"]
                                for i in range(6)))

    def test_usage_rotation_keeps_valid_recent_jsonl_within_limit(self):
        from novelforge_runtime.token_usage import record_usage, load_usage_summary
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "token_usage.jsonl"
            row = json.dumps({
                "timestamp": "2026-12-22T00:00:00Z",
                "provider": "old", "profile": "stable", "model": "m",
                "prompt_tokens": 1, "completion_tokens": 1,
                "total_tokens": 2, "cached_tokens": None,
                "request_uid": "x" * 60,
            }, separators=(",", ":"))
            path.write_text((row + "\n") * 1200, encoding="utf-8")
            with patch.dict("os.environ", {"NOVELFORGE_TOKEN_USAGE_MAX_BYTES": "65536"}):
                record_usage(path, "new", "stable", "m",
                             {"prompt_tokens": 5, "completion_tokens": 2,
                              "total_tokens": 7})
            self.assertLessEqual(path.stat().st_size, 65536)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(all(isinstance(json.loads(line), dict)
                                for line in lines))
            self.assertEqual(load_usage_summary(path)["entries"], len(lines))
            self.assertEqual(json.loads(lines[-1])["provider"], "new")

    def test_concurrent_usage_appends_keep_every_jsonl_record(self):
        from novelforge_runtime.token_usage import load_usage_summary
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "token_usage.jsonl"
            _run_workers(_usage_worker, path)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 120)
            self.assertTrue(all(isinstance(json.loads(line), dict)
                                for line in lines))
            self.assertEqual(load_usage_summary(path)["entries"], 120)


if __name__ == "__main__":
    unittest.main()
