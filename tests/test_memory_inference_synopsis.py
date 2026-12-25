import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "sillytavern-server-plugin"
sys.path.insert(0, str(PLUGIN))

import memory_inference


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def chat(self, *args, **kwargs):
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def make_task():
    manifest = {
        "manifest_version": 2,
        "policy": "scene_summary_rollup",
        "branch_uid": "b1",
        "chapter_uid": "c1",
        "source_state_version": 7,
        "summary_kind": "detailed",
        "scenes": [
            {"scene_uid": "s1", "order_index": 0, "draft_uid": "d1"},
            {"scene_uid": "s2", "order_index": 1, "draft_uid": "d2"},
        ],
    }
    digest = hashlib.sha256(json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    source = "## Scene s1\nFirst scene summary. The protagonist makes a choice.\n\n## Scene s2\nSecond scene summary. Consequences follow."
    return {
        "task_uid": "task1",
        "task_type": "generate_chapter_summary_rollup",
        "target_type": "chapter",
        "target_uid": "c1",
        "branch_uid": "b1",
        "source_content_hash": digest,
        "source_state_version": 7,
        "provider_id": "local",
        "provider_type": "openai_compatible",
        "model_id": "model-v1",
        "config_fingerprint": "fingerprint",
        "provider_config_version": 1,
        "pin_policy": "strict",
        "profile_id": "chapter_synopsis",
        "profile_version": "1",
        "input_payload": {
            "mode": "scene_summary_rollup",
            "model_call_required": True,
            "chapter_projection_created": False,
            "manifest": manifest,
            "manifest_hash": digest,
            "source_content": source,
        },
    }


class ChapterSynopsisInferenceTests(unittest.TestCase):
    def setUp(self):
        memory_inference._CANCEL_EVENT.clear()

    def call(self, task, response):
        client = FakeClient(response)
        with patch.object(memory_inference, "load_provider_config", return_value={
            "id": "local", "type": "openai_compatible", "model": "model-v1"
        }), patch.object(memory_inference, "provider_config_fingerprint",
                         return_value="fingerprint"):
            result = memory_inference.dispatch_task(
                task, client_factory=lambda _config: client)
        return result, client

    def test_dispatch_routes_synopsis_task_to_pinned_model(self):
        task = make_task()
        result, client = self.call(task, json.dumps({"synopsis_text": "A faithful chapter synopsis."}))
        self.assertEqual(client.calls, 1)
        self.assertEqual(result["synopsis_text"], "A faithful chapter synopsis.")
        self.assertEqual(result["source_manifest_hash"], task["source_content_hash"])
        self.assertEqual(result["generator_version"], "model-v1")
        self.assertEqual(result["profile_version"], "1")
        self.assertEqual(result["generation_mode"], "llm")
        self.assertIsNone(result["fallback_reason"])

    def test_provider_failure_uses_ordered_deterministic_fallback(self):
        task = make_task()
        result, client = self.call(task, RuntimeError("offline"))
        self.assertEqual(client.calls, 1)
        self.assertEqual(result["generation_mode"], "deterministic_fallback")
        self.assertEqual(result["fallback_reason"], "provider_error")
        self.assertLess(result["synopsis_text"].index("Scene s1"), result["synopsis_text"].index("Scene s2"))
        self.assertIn("protagonist makes a choice", result["synopsis_text"])
        self.assertIn("Consequences follow", result["synopsis_text"])

    def test_repetitive_or_invalid_model_output_uses_fallback(self):
        for response, reason in (
            (json.dumps({"synopsis_text": "echo " * 100}), "loop_detected"),
            ("not json", "invalid_model_response"),
        ):
            with self.subTest(reason=reason):
                result, _ = self.call(make_task(), response)
                self.assertEqual(result["generation_mode"], "deterministic_fallback")
                self.assertEqual(result["fallback_reason"], reason)
                self.assertIn("Scene s1", result["synopsis_text"])

    def test_provider_pin_mismatch_is_not_hidden_by_fallback(self):
        task = make_task()
        with patch.object(memory_inference, "load_provider_config", return_value={
            "id": "local", "type": "openai_compatible", "model": "different-model"
        }), patch.object(memory_inference, "provider_config_fingerprint",
                         return_value="fingerprint"):
            with self.assertRaisesRegex(ValueError, "provider_pin_mismatch"):
                memory_inference.dispatch_task(task, client_factory=lambda _config: FakeClient("{}"))

    def test_manifest_mismatch_is_rejected_before_provider_call(self):
        task = make_task()
        task["input_payload"]["manifest"]["scenes"].reverse()
        with patch.object(memory_inference, "load_provider_config") as load:
            with self.assertRaisesRegex(ValueError, "synopsis_manifest_hash_mismatch"):
                memory_inference.dispatch_task(task, client_factory=lambda _config: FakeClient("{}"))
            load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
