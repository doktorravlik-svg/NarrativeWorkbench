"""Unit tests for the provider-neutral memory inference subprocess."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "sillytavern-server-plugin" / "memory_inference.py"
SPEC = importlib.util.spec_from_file_location("novelforge_memory_inference", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.call = None

    def chat(self, messages, model, profile=None, stream=False, cancel_event=None, request_uid=None):
        self.call = (messages, model, profile, stream, request_uid)
        return self.response


class MemoryInferenceTests(unittest.TestCase):
    def test_extract_uses_shared_provider_factory_and_returns_proposals_only(self):
        client = FakeClient('[{"type":"item","id":"key_a","field":"owner","scope":"mutable",'
                            '"ref":"E1","was":"nobody","now":"hero","cause":"found it",'
                            '"when":"Day 1","certainty":"confirmed","status":"active"}]')
        task = {
            "task_uid": "mtask-test",
            "task_type": "extract_proposals_from_candidate",
            "input_payload": {
                "candidate_content": "The hero found the key.",
                "target_type": "freeform", "target_uid": "doc_a", "draft_uid": "draft_a",
            },
        }
        with patch.object(MODULE, "load_provider_config", return_value={"model": "test-model"}), \
             patch.object(MODULE, "create_provider", return_value=client):
            result = MODULE.extract(task)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["id"], "key_a")
        self.assertEqual(client.call[1], "test-model")
        self.assertEqual(client.call[2]["max_tokens"], 4096)
        self.assertFalse(client.call[3])
        self.assertIn("Candidate", client.call[0][1]["content"])
        self.assertEqual(result["rationale"].startswith("Extracted"), True)

    def test_extract_rejects_wrong_task_type_and_invalid_model_json(self):
        with self.assertRaisesRegex(ValueError, "unsupported_task_type"):
            MODULE.extract({"task_type": "other", "input_payload": {}})
        client = FakeClient("not JSON")
        task = {
            "task_uid": "mtask-invalid", "task_type": "extract_proposals_from_candidate",
            "input_payload": {"candidate_content": "Text", "target_type": "freeform",
                              "target_uid": "doc_a", "draft_uid": "draft_a"},
        }
        with patch.object(MODULE, "load_provider_config", return_value={"model": "test-model"}), \
             patch.object(MODULE, "create_provider", return_value=client):
            with self.assertRaisesRegex(ValueError, "model_response_not_valid_json"):
                MODULE.extract(task)


if __name__ == "__main__":
    unittest.main()
