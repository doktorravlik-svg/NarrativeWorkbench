"""Phase 6 slice 2: Auto-Repair Retry for validation-rejected responses."""

import tempfile
import threading
import unittest
from pathlib import Path

from novelforge_runtime.agent_roles import AgentRoleRunner
from novelforge_runtime.diagnostics import RuntimeDiagnostics
from novelforge_runtime.koboldcpp_client import GenerationCancelled, ProviderTimeout, ProviderUnavailable
from novelforge_runtime.runtime import (
    NovelForgeRuntime, GenerationInProgress, _format_repair_issues, _repair_temperature,
    _validate_auto_repair_retries)

CORE = {
    "prompts": [
        {"identifier": "base", "enabled": True, "content": "BASE"},
        {"identifier": "mode_universal_hybrid", "enabled": True, "content": "UNIVERSAL"},
        {"identifier": "mode_roleplay_strict", "enabled": False, "content": "RP"},
        {"identifier": "mode_novel_pure", "enabled": False, "content": "NOVEL"},
        {"identifier": "mode_cowriter", "enabled": False, "content": "COWRITER"},
    ],
    "prompt_order": [
        {"identifier": "base", "enabled": True},
        {"identifier": "mode_universal_hybrid", "enabled": True},
        {"identifier": "mode_roleplay_strict", "enabled": False},
        {"identifier": "mode_novel_pure", "enabled": False},
        {"identifier": "mode_cowriter", "enabled": False},
    ],
}

REJECTED = {
    "status": "rejected", "candidate": None,
    "preserved_prose": "Original manuscript prose.",
    "errors": [{"code": "pattern", "block": "EVENT",
                "message": "when must match Day N, HH:MM"}],
}


class _Adapter:
    def __init__(self, candidate_results=None):
        self.created = []
        self.candidate_results = list(candidate_results or [])
        self.strict = []

    def get_state_version(self, branch_uid):
        return 7

    def create_freeform_document(self, branch_uid, title=""):
        return {"document_uid": "doc-1", "title": title}

    def build_context(self, branch_uid, pov_char=None, participants=None, budget=0):
        return {"blocks": [], "est_tokens": 0, "dropped": []}

    def build_writing_context(self, *args, **kwargs):
        return self.build_context("b")

    def create_candidate_from_raw(self, *args, **kwargs):
        self.created.append((args, kwargs))
        if self.candidate_results:
            return self.candidate_results.pop(0)
        return {"status": "candidate_created"}

    def orchestrate_strict(self, *args, **kwargs):
        self.strict.append((args, kwargs))
        return {"commit": "committed", "validation": {"valid": True}}


class _Client:
    def __init__(self, responses, on_first_call=None):
        self.responses = list(responses)
        self.calls = []
        self.on_first_call = on_first_call
        self.provider_name = "mock"

    def chat(self, messages, model, profile=None, stream=False, on_update=None,
             request_uid=None, cancel_event=None):
        self.calls.append({
            "messages": messages, "model": model, "profile": profile,
            "stream": stream, "request_uid": request_uid,
            "cancel_event": cancel_event,
        })
        if self.on_first_call is not None and len(self.calls) == 1:
            self.on_first_call()
        return self.responses.pop(0) if self.responses else ""


def _runtime(adapter, client, **kwargs):
    kwargs.setdefault("profile", {"temperature": 0.9, "max_tokens": 100})
    return NovelForgeRuntime(adapter, client, CORE, "model-x", **kwargs)
class HelperTests(unittest.TestCase):
    def test_validate_bounds(self):
        for ok in (0, 1, 2):
            self.assertEqual(_validate_auto_repair_retries(ok), ok)
        for bad in (-1, 3, True, "1", 1.5, None):
            with self.assertRaises(ValueError):
                _validate_auto_repair_retries(bad)

    def test_repair_temperature_clamped(self):
        self.assertEqual(_repair_temperature({}), 0.15)
        self.assertEqual(_repair_temperature({"temperature": 0.9}), 0.2)
        self.assertEqual(_repair_temperature({"temperature": 0.01}), 0.1)
        self.assertEqual(_repair_temperature({"temperature": 0.15}), 0.15)
        self.assertEqual(_repair_temperature({"temperature": "x"}), 0.15)
        self.assertEqual(_repair_temperature({"temperature": True}), 0.15)

    def test_format_issues_caps_and_skips(self):
        issues = [{"code": "c%d" % i, "block": "EVENT", "message": "m%d" % i}
                  for i in range(25)] + ["junk", None]
        lines = _format_repair_issues(issues).splitlines()
        self.assertEqual(len(lines), 20)
        self.assertIn("block=EVENT code=c0: m0", lines[0])
        self.assertEqual(_format_repair_issues([]), "")
        self.assertEqual(_format_repair_issues(None), "")


class AutoRepairTests(unittest.TestCase):
    def test_rejected_then_repaired_creates_candidate(self):
        adapter = _Adapter([dict(REJECTED), {"status": "candidate_created"}])
        client = _Client(["bad [EVENT|E1|Day 1 10:00|x|a|o|c|P1]", "fixed blocks"])
        runtime = _runtime(adapter, client)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1")
        self.assertEqual(result["result"]["status"], "candidate_created")
        self.assertEqual(result["auto_repair_attempts"], 1)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(len(adapter.created), 2)
        repair_call = client.calls[1]
        self.assertLessEqual(repair_call["profile"]["temperature"], 0.2)
        self.assertGreaterEqual(repair_call["profile"]["temperature"], 0.1)
        system = repair_call["messages"][0]["content"]
        user = repair_call["messages"][1]["content"]
        self.assertIn("repair ONLY the invalid structured blocks", system)
        self.assertIn("code=pattern", user)
        self.assertIn("when must match Day N, HH:MM", user)
        self.assertIn("bad [EVENT|E1|Day 1 10:00|x|a|o|c|P1]", user)
        repaired_raw = adapter.created[1][0][3]
        self.assertIn("Original manuscript prose.", repaired_raw)
        self.assertIn("fixed blocks", repaired_raw)
        _, kwargs = adapter.created[1]
        self.assertEqual(kwargs["generation_metadata"]["auto_repair_attempt"], 1)
        self.assertIn("auto-repair", kwargs["reason"])

    def test_repair_without_preserved_prose_does_not_create_candidate(self):
        rejected = dict(REJECTED, preserved_prose="")
        adapter = _Adapter([rejected])
        client = _Client(["bad response", "fixed blocks"])
        runtime = _runtime(adapter, client)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1")
        self.assertEqual(result["result"]["status"], "rejected")
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(len(adapter.created), 1)
        self.assertEqual(result["auto_repair_attempts"], 0)

    def test_hot_swap_is_blocked_while_generation_builds_context(self):
        entered = threading.Event()
        release = threading.Event()

        class _BlockingAdapter(_Adapter):
            def build_context(self, *args, **kwargs):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test context release timed out")
                return {"blocks": [], "est_tokens": 0, "dropped": []}

        adapter = _BlockingAdapter([{"status": "candidate_created"}])
        runtime = _runtime(adapter, _Client(["plain prose"]))
        failures = []

        def generate():
            try:
                runtime.generate("b1", "Write.")
            except Exception as exc:
                failures.append(exc)

        thread = threading.Thread(target=generate)
        thread.start()
        self.assertTrue(entered.wait(3), "generation did not reach context build")
        try:
            with self.assertRaises(GenerationInProgress):
                runtime.hot_swap_direct("http://127.0.0.1:9000/v1", "model-y")
        finally:
            release.set()
            thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(failures, [])
        self.assertFalse(runtime._generation_active)

    def test_repair_exhausted_stays_rejected(self):
        adapter = _Adapter([dict(REJECTED), dict(REJECTED), dict(REJECTED)])
        client = _Client(["bad1", "bad2", "bad3"])
        runtime = _runtime(adapter, client, auto_repair_retries=2)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1")
        self.assertEqual(result["result"]["status"], "rejected")
        self.assertEqual(result["auto_repair_attempts"], 2)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(len(adapter.created), 3)

    def test_zero_retries_skips_repair(self):
        adapter = _Adapter([dict(REJECTED)])
        client = _Client(["bad"])
        runtime = _runtime(adapter, client, auto_repair_retries=0)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1")
        self.assertEqual(result["auto_repair_attempts"], 0)
        self.assertEqual(len(client.calls), 1)

    def test_per_call_zero_retries_skips_repair(self):
        adapter = _Adapter([dict(REJECTED)])
        client = _Client(["bad"])
        runtime = _runtime(adapter, client)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1",
                                   auto_repair_retries=0)
        self.assertEqual(result["auto_repair_attempts"], 0)
        self.assertEqual(len(client.calls), 1)

    def test_invalid_retries_rejected_before_provider(self):
        with self.assertRaises(ValueError):
            _runtime(_Adapter(), _Client(["x"]), auto_repair_retries=3)
        client = _Client(["x"])
        runtime = _runtime(_Adapter(), client)
        with self.assertRaises(ValueError):
            runtime.generate("b1", "Write.", auto_repair_retries=-1)
        self.assertEqual(client.calls, [])
    def test_cancel_before_repair_raises(self):
        event = threading.Event()

        def cancel_after_first():
            event.set()

        adapter = _Adapter([dict(REJECTED), {"status": "candidate_created"}])
        client = _Client(["bad", "fixed"], on_first_call=cancel_after_first)
        runtime = _runtime(adapter, client)
        with self.assertRaises(GenerationCancelled):
            runtime.generate("b1", "Write.", mode="Novel",
                              target_type="scene", target_uid="sc1",
                              cancel_event=event)
        self.assertEqual(len(client.calls), 1)

    def test_streaming_skips_repair(self):
        adapter = _Adapter([dict(REJECTED)])
        client = _Client(["bad"])
        runtime = _runtime(adapter, client)
        result = runtime.generate("b1", "Write.", mode="Novel",
                                   target_type="scene", target_uid="sc1",
                                   stream=True)
        self.assertEqual(result["result"]["status"], "rejected")
        self.assertEqual(result["auto_repair_attempts"], 0)
        self.assertEqual(len(client.calls), 1)

    def test_rp_skips_repair(self):
        client = _Client(["rp reply"])
        runtime = _runtime(_Adapter(), client)
        result = runtime.generate("b1", "Continue.", mode="RP")
        self.assertEqual(result["result"]["commit"], "committed")
        self.assertEqual(result["auto_repair_attempts"], 0)
        self.assertEqual(len(client.calls), 1)

    def test_repair_diagnostics_are_content_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime.jsonl"
            diagnostics = RuntimeDiagnostics(path)
            secret_rejected = {"status": "rejected", "candidate": None,
                               "preserved_prose": "SECRET PROSE", "errors": [
                {"code": "pattern", "block": "EVENT",
                 "message": "SECRET ERROR DETAIL"}]}
            adapter = _Adapter([secret_rejected, {"status": "candidate_created"}])
            client = _Client(["SECRET PROSE", "fixed"])
            client.diagnostics = diagnostics
            runtime = _runtime(adapter, client)
            runtime.generate("b1", "Write.", mode="Novel",
                              target_type="scene", target_uid="sc1")
            names = [row["event"] for row in diagnostics.snapshot(20)["events"]]
            self.assertIn("runtime_auto_repair_started", names)
            self.assertIn("runtime_auto_repair_succeeded", names)
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("SECRET PROSE", raw)
            self.assertNotIn("SECRET ERROR DETAIL", raw)

    def test_writer_role_repairs_inside_runtime(self):
        adapter = _Adapter([dict(REJECTED), {"status": "candidate_created"}])
        client = _Client(["bad", "fixed"])
        runtime = _runtime(adapter, client)
        runner = AgentRoleRunner(runtime)
        out = runner.run("writer", "b1", "Draft a scene.")
        self.assertTrue(out["candidate_created"])
        self.assertEqual(out["result"]["status"], "candidate_created")
        self.assertEqual(len(client.calls), 2)


class ObserverCompletionTests(unittest.TestCase):
    def _run(self, adapter, client, observer, **kwargs):
        runtime = _runtime(adapter, client)
        runtime.observer = observer
        return runtime.generate("b1", "Write.", mode="Novel",
                                target_type="scene", target_uid="sc1", **kwargs)

    def test_repair_reports_once_with_final_validity(self):
        from unittest.mock import Mock
        observer = Mock()
        adapter = _Adapter([dict(REJECTED), {"status": "candidate_created"}])
        result = self._run(adapter, _Client(["bad", "fixed"]), observer)
        self.assertEqual(result["auto_repair_attempts"], 1)
        observer.on_llm_task_finished.assert_called_once()
        self.assertTrue(observer.on_llm_task_finished.call_args.kwargs["schema_valid"])

    def test_rejected_and_quarantined_report_unhealthy(self):
        from unittest.mock import Mock
        for status in ("rejected", "quarantined"):
            with self.subTest(status=status):
                observer = Mock()
                adapter = _Adapter([dict(REJECTED, status=status)])
                self._run(adapter, _Client(["bad"]), observer, auto_repair_retries=0)
                observer.on_llm_task_finished.assert_called_once()
                fields = observer.on_llm_task_finished.call_args.kwargs
                self.assertFalse(fields["schema_valid"])
                self.assertEqual(fields["quarantined"], status == "quarantined")

    def test_cancel_does_not_update_observer(self):
        from unittest.mock import Mock
        event = threading.Event()
        observer = Mock()
        with self.assertRaises(GenerationCancelled):
            self._run(_Adapter(), _Client(["bad"], on_first_call=event.set),
                      observer, cancel_event=event)
        observer.on_llm_task_finished.assert_not_called()

    def test_provider_timeout_reports_once(self):
        from unittest.mock import Mock
        class TimeoutClient(_Client):
            def chat(self, *args, **kwargs):
                raise TimeoutError("provider deadline")
        observer = Mock()
        with self.assertRaises(TimeoutError):
            self._run(_Adapter(), TimeoutClient([]), observer)
        observer.on_llm_task_finished.assert_called_once()
        self.assertTrue(observer.on_llm_task_finished.call_args.kwargs["timed_out"])

    def test_explicit_provider_deadline_on_initial_or_repair_call(self):
        from unittest.mock import Mock

        class DeadlineClient(_Client):
            def __init__(self, fail_on):
                super().__init__(["bad", "fixed"])
                self.fail_on = fail_on

            def chat(self, *args, **kwargs):
                if len(self.calls) + 1 == self.fail_on:
                    raise ProviderTimeout("transport deadline")
                return super().chat(*args, **kwargs)

        for fail_on in (1, 2):
            with self.subTest(fail_on=fail_on):
                observer = Mock()
                with self.assertRaises(ProviderTimeout):
                    self._run(_Adapter([dict(REJECTED)]),
                              DeadlineClient(fail_on), observer)
                observer.on_llm_task_finished.assert_called_once()
                fields = observer.on_llm_task_finished.call_args.kwargs
                self.assertTrue(fields["timed_out"])
                self.assertFalse(fields["schema_valid"])

    def test_cancellation_during_repair_does_not_update_observer(self):
        from unittest.mock import Mock

        class CancelRepairClient(_Client):
            def chat(self, *args, **kwargs):
                if self.calls:
                    raise GenerationCancelled("cancel repair")
                return super().chat(*args, **kwargs)

        observer = Mock()
        with self.assertRaises(GenerationCancelled):
            self._run(_Adapter([dict(REJECTED)]),
                      CancelRepairClient(["bad"]), observer)
        observer.on_llm_task_finished.assert_not_called()

    def test_provider_unavailable_reports_once(self):
        from unittest.mock import Mock

        class UnavailableClient(_Client):
            def chat(self, *args, **kwargs):
                raise ProviderUnavailable("connection refused")

        observer = Mock()
        with self.assertRaises(ProviderUnavailable):
            self._run(_Adapter(), UnavailableClient([]), observer)
        observer.on_llm_task_finished.assert_called_once()
        fields = observer.on_llm_task_finished.call_args.kwargs
        self.assertTrue(fields["provider_unreachable"])
        self.assertFalse(fields["timed_out"])
        self.assertFalse(fields["schema_valid"])

    def test_local_timeout_is_not_provider_timeout(self):
        from unittest.mock import Mock
        class TimeoutAdapter(_Adapter):
            def create_candidate_from_raw(self, *args, **kwargs):
                raise TimeoutError("local persistence deadline")
        observer = Mock()
        with self.assertRaises(TimeoutError):
            self._run(TimeoutAdapter(), _Client(["valid prose"]), observer)
        observer.on_llm_task_finished.assert_not_called()

    def test_observer_failure_does_not_replace_result(self):
        from unittest.mock import Mock
        observer = Mock()
        observer.on_llm_task_finished.side_effect = RuntimeError("observer failure")
        result = self._run(_Adapter(), _Client(["valid prose"]), observer)
        self.assertEqual(result["result"]["status"], "candidate_created")
        observer.on_llm_task_finished.assert_called_once()


class ObserverHysteresisRegressionTests(unittest.TestCase):
    def test_three_bad_six_healthy_and_immediate_refusal(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from novelforge_runtime.observer_facade import RuntimeObserverFacade

        with TemporaryDirectory() as tmp:
            observer = RuntimeObserverFacade(Path(tmp) / "absent.sqlite")
            def notify(valid=True, unreachable=False):
                observer.on_llm_task_finished(duration_ms=1, schema_valid=valid,
                                              provider_unreachable=unreachable)
                return observer.should_use_deterministic_rollup_fallback()

            self.assertFalse(notify(False))
            self.assertFalse(notify(False))
            self.assertTrue(notify(False))
            for _ in range(5):
                self.assertTrue(notify())
            self.assertFalse(notify())
            self.assertTrue(notify(False, unreachable=True))
            for _ in range(5):
                self.assertTrue(notify())
            self.assertFalse(notify())

if __name__ == "__main__":
    unittest.main()
