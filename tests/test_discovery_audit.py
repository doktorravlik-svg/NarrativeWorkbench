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

    def test_syntax_error_does_not_hide_later_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "test_a.py"
            good = root / "test_b.py"
            bad.write_text("def test_bad():\n    if True === False: pass\n", encoding="utf-8")
            good.write_text("def test_good(): pass\n", encoding="utf-8")
            rows = audit([good, bad])
        self.assertEqual([row["path"] for row in rows], [str(bad), str(good)])
        self.assertEqual(rows[0]["risks"], ["syntax_error"])
        self.assertEqual(rows[0]["syntax_error"]["line"], 2)
        self.assertEqual(rows[1]["risks"], ["no_load_tests"])

    def test_cli_publishes_complete_report_and_fails_on_syntax(self):
        import contextlib
        import io
        import json
        from discovery_audit import main
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test_bad.py").write_text("x === 1\n", encoding="utf-8")
            (root / "test_good.py").write_text("class TestOnly: pass\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = main([str(root)])
            report = json.loads(output.getvalue())
        self.assertEqual(status, 1)
        self.assertEqual(report["modules_scanned"], 2)
        self.assertEqual(report["modules_with_syntax_errors"], 1)
        self.assertEqual(report["risk_counts"]["syntax_error"], 1)

    def test_non_test_named_class_is_reported_for_mixed_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_mixed.py"
            path.write_text("class Existing(unittest.TestCase): pass\n"
                            "def test_plain(): pass\n"
                            "def load_tests(loader, tests, pattern): return tests\n",
                            encoding="utf-8")
            rows = audit([path])
        self.assertEqual(rows[0]["classes"], ["Existing"])
        self.assertIn("mixed_custom_loader_review", rows[0]["risks"])

    def test_dotted_module_alias(self):
        result = inspect_source("import tests.helpers as h\n"
                                "load_tests = h.make_load_tests()\n")
        self.assertEqual(result["hooks"], ["shared"])

    def test_python_encoding_cookie_is_honored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_encoded.py"
            path.write_bytes(b"# coding: latin-1\n# \xe9\ndef test_one(): pass\n")
            rows = audit([path])
        self.assertEqual(rows[0]["risks"], ["no_load_tests"])

    def test_unreadable_encoding_does_not_hide_later_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "test_a.py"
            good = root / "test_b.py"
            bad.write_bytes(b"# coding: no_such_encoding\ndef test_bad(): pass\n")
            good.write_text("def test_good(): pass\n", encoding="utf-8")
            rows = audit([bad, good])
        self.assertEqual(rows[0]["risks"], ["source_read_error"])
        self.assertEqual(rows[1]["risks"], ["no_load_tests"])

    def test_cli_clean_class_only_inventory_is_successful(self):
        import contextlib
        import io
        import json
        from discovery_audit import main
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test_class.py").write_text("class TestOnly: pass\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = main([str(root), "--fail-on-risk"])
            report = json.loads(output.getvalue())
        self.assertEqual(status, 0)
        self.assertEqual(report["modules_scanned"], 1)
        self.assertEqual(report["modules_with_procedural_tests"], 0)


class ConditionalDiscoveryAuditTests(unittest.TestCase):
    def test_conditional_tests_and_hook_are_reviewed_without_descending_into_classes(self):
        source = ("if enabled:\n    def test_optional(): pass\n"
                  "    load_tests = make_load_tests()\n"
                  "class Existing:\n    def test_method(self): pass\n"
                  "def helper():\n    def test_nested(): pass\n")
        result = inspect_source(source)
        self.assertEqual([x["name"] for x in result["conditional_definitions"]],
                         ["test_optional", "load_tests"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_conditional.py"
            path.write_text(source, encoding="utf-8")
            rows = audit([path])
        self.assertEqual(rows[0]["risks"], ["conditional_definition_review"])

    def test_conditional_only_module_is_not_omitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_conditional.py"
            path.write_text("if enabled:\n    def test_optional(): pass\n", encoding="utf-8")
            rows = audit([path])
        self.assertEqual(len(rows), 1)
        self.assertIn("conditional_definition_review", rows[0]["risks"])


class CompoundDiscoveryAuditTests(unittest.TestCase):
    def test_leaf_statements_do_not_break_conditional_scan(self):
        source = ("if enabled:\n    assert True\n    x = call()\n"
                  "    try:\n        pass\n    except Exception:\n        def test_handler(): pass\n"
                  "    else:\n        def test_else(): pass\n    finally:\n        pass\n")
        result = inspect_source(source)
        self.assertEqual([x["name"] for x in result["conditional_definitions"]],
                         ["test_handler", "test_else"])

    def test_match_cases_are_scanned_without_leaf_recursion(self):
        source = ("match value:\n    case 1:\n        assert True\n"
                  "    case _:\n        load_tests = make_load_tests()\n")
        result = inspect_source(source)
        self.assertEqual([x["name"] for x in result["conditional_definitions"]], ["load_tests"])

    def test_nested_compounds_and_class_scope(self):
        source = ("if outer:\n    while inner:\n        with context():\n"
                  "            def test_nested(): pass\n"
                  "    class Existing:\n        def test_method(self): pass\n")
        result = inspect_source(source)
        self.assertEqual([x["name"] for x in result["conditional_definitions"]], ["test_nested"])


class MainGuardDiscoveryTests(unittest.TestCase):
    def test_direct_script_guard_is_not_runtime_discovery(self):
        source = ("if __name__ == \"__main__\":\n    def test_direct(): pass\n"
                  "if enabled:\n    def test_conditional(): pass\n")
        result = inspect_source(source)
        self.assertEqual([x["name"] for x in result["conditional_definitions"]], ["test_conditional"])
