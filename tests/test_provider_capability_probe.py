"""Opt-in behavioral provider capability probe tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from novelforge_runtime.providers import (
    ProviderConfigError, probe_provider_capabilities,
)


class _ProbeClient:
    provider_name = "fixture"

    def __init__(self):
        self.payloads = []

    def probe_chat(self, payload):
        self.payloads.append(payload)
        if "tools" in payload:
            return {"choices": [{"message": {"tool_calls": [{
                "function": {"name": "capability_probe",
                             "arguments": json.dumps({"value": "probe-ok"})}
            }]}}]}
        return {"choices": [{"message": {"content": json.dumps(
            {"probe": "ok", "count": 1})}}]}


class ProviderCapabilityProbeTests(unittest.TestCase):
    def _config(self, root):
        path = Path(root) / "providers.json"
        path.write_text(json.dumps({"version": 1, "active": "fixture",
            "providers": {"fixture": {"type": "openai_compatible",
                "base_url": "http://127.0.0.1:8000/v1", "model": "exact-model"}}}),
            encoding="utf-8")
        return path

    def test_probes_are_opt_in_and_validate_both_response_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._config(tmp)
            client = _ProbeClient()
            with patch("novelforge_runtime.providers.create_provider", return_value=client):
                with self.assertRaises(ProviderConfigError):
                    probe_provider_capabilities("fixture", ["tool_calls"], path=path)
                report = probe_provider_capabilities(
                    "fixture", ["tool_calls", "structured_output"],
                    confirmed=True, path=path, environ={})
        self.assertEqual(report["model"], "exact-model")
        self.assertEqual(report["provider_id"], "fixture")
        self.assertTrue(report["probed_at"])
        self.assertEqual(report["results"]["tool_calls"]["status"], "supported")
        self.assertEqual(report["results"]["structured_output"]["status"], "supported")
        self.assertEqual(len(client.payloads), 2)
        self.assertTrue(all(payload["stream"] is False for payload in client.payloads))
        self.assertTrue(all(payload["model"] == "exact-model" for payload in client.payloads))

    def test_probe_rejects_unknown_or_duplicate_features(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._config(tmp)
            with self.assertRaises(ProviderConfigError):
                probe_provider_capabilities("fixture", ["vision"], confirmed=True,
                                            path=path, environ={})
            with self.assertRaises(ProviderConfigError):
                probe_provider_capabilities("fixture", ["tool_calls", "tool_calls"],
                                            confirmed=True, path=path, environ={})

    def test_malformed_tool_response_is_not_reported_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._config(tmp)
            client = _ProbeClient()
            client.probe_chat = lambda payload: {"choices": [{"message": {
                "tool_calls": [{"function": {"name": "other", "arguments": "{}"}}]}}]}
            with patch("novelforge_runtime.providers.create_provider", return_value=client):
                report = probe_provider_capabilities(
                    "fixture", ["tool_calls"], confirmed=True, path=path, environ={})
        self.assertEqual(report["results"]["tool_calls"]["status"], "unsupported")


if __name__ == "__main__":
    unittest.main()
