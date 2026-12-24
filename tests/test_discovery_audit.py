"""Regression tests for static test discovery inventory."""
import tempfile
import unittest
from pathlib import Path

from discovery_audit import audit, inspect_source


class DiscoveryAuditTests(unittest.TestCase):
    def test_mixed_shared_loader_and_required_arguments(self):
        source = """
class TestExisting: pass
from helpers import make_load_tests
load_tests = make_load_tests()
def test_ok(optional=1): pass
def test_fixture(value, *, other): pass
"""
        result = inspect_source(source)
        self.assertEqual(result["hooks"], ["shared"])
        self.assertEqual(result["classes"], ["TestExisting"])
        self.assertEqual(result["functions"][0]["required_arguments"], 0)
        self.assertEqual(result["functions"][1]["required_arguments"], 2)

    def test_inventory_flags_missing_hook_and_async(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_example.py"
            path.write_text("async def test_async(): pass\ndef test_plain(): pass\n",
                            encoding="utf-8")
            rows = audit([path])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["risks"],
                         ["no_load_tests", "async_procedural_test"])

    def test_custom_loader_is_not_assumed_to_preserve_classes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_example.py"
            path.write_text("class TestExisting: pass\ndef test_plain(): pass\n"
                            "def load_tests(loader, tests, pattern): return tests\n",
                            encoding="utf-8")
            rows = audit([path])
        self.assertEqual(rows[0]["risks"], ["mixed_custom_loader_review"])

    def test_class_only_module_does_not_create_false_procedural_risk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_example.py"
            path.write_text("class TestExisting: pass\n", encoding="utf-8")
            self.assertEqual(audit([path]), [])

    def test_import_alias_and_annotated_assignment(self):
        result = inspect_source(
            "from helpers import make_load_tests as build\n"
            "load_tests: object = build()\ndef test_one(): pass\n")
        self.assertEqual(result["hooks"], ["shared"])

    def test_module_alias_and_unknown_attribute(self):
        shared = inspect_source("import helpers as h\nload_tests = h.make_load_tests()\n")
        unknown = inspect_source("load_tests = other.make_load_tests()\n")
        self.assertEqual(shared["hooks"], ["shared"])
        self.assertEqual(unknown["hooks"], ["other"])

    def test_default_arguments_and_keyword_only_requirements(self):
        result = inspect_source("def test_one(a=1, *, b=2): pass\n"
                                "def test_two(a=1, *, b): pass\n")
        self.assertEqual([x["required_arguments"] for x in result["functions"]], [0, 1])
