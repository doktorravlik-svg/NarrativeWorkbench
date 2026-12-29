"""Offline model integrity regression tests."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from novelforge_runtime.retrieval_model_verify import verify_model


class ModelVerifyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.weight = self.root / "model.safetensors"
        self.weight.write_bytes(b"synthetic")
        self.manifest = self.root / "manifest.json"
        self.data = {"repo": "example/model", "revision": "a" * 40,
                     "sha256": {"model.safetensors": hashlib.sha256(b"synthetic").hexdigest()}}
        self.save()

    def save(self):
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")

    def test_valid_and_tampered(self):
        self.assertEqual(verify_model(self.root, "example/model")["files"], 1)
        self.weight.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify_model(self.root, "example/model")

    def test_unexpected_files_and_repo(self):
        with self.assertRaises(ValueError):
            verify_model(self.root, "other/model")
        (self.root / "extra").write_text("x")
        with self.assertRaises(ValueError):
            verify_model(self.root, "example/model")

    def test_unsafe_path_and_revision(self):
        self.data["sha256"]["../escape"] = "a" * 64
        self.save()
        with self.assertRaises(ValueError):
            verify_model(self.root, "example/model")
        del self.data["sha256"]["../escape"]
        self.data["revision"] = "main"
        self.save()
        with self.assertRaises(ValueError):
            verify_model(self.root, "example/model")


if __name__ == "__main__":
    unittest.main()
