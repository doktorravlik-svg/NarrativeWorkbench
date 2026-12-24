"""Guard current-version comparisons outside the historical migration implementation."""
import ast
import pathlib
import re
import unittest


class AdapterVersionHygieneTests(unittest.TestCase):
    def test_version_pattern_matches_real_version(self):
        pattern = r"0\.1\.\d+(?:\.\d+)?"
        self.assertIsNotNone(re.fullmatch(pattern, "0.1.28"))
        self.assertIsNone(re.fullmatch(pattern, "0x1x28"))

    def test_no_literal_current_version_comparisons(self):
        root = pathlib.Path(__file__).resolve().parents[1] / "novelforge_adapter"
        offenders = []
        for path in root.rglob("*.py"):
            # schema.py contains historical migration comparisons and SQL.
            if path.name == "schema.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Compare):
                    continue
                operands = [node.left, *node.comparators]
                names = {n.id for operand in operands for n in ast.walk(operand)
                         if isinstance(n, ast.Name)}
                literals = [operand.value for operand in operands
                            if isinstance(operand, ast.Constant)
                            and isinstance(operand.value, str)]
                if names & {"SCHEMA_VERSION", "ADAPTER_RELEASE"} and any(
                    re.fullmatch(r"0\.1\.\d+(?:\.\d+)?", v) for v in literals
                ):
                    offenders.append(f"{path}:{node.lineno}")
        self.assertEqual(offenders, [])

    def test_procedural_loader_preserves_classes_and_late_functions(self):
        from helpers import make_load_tests
        namespace = {}
        exec("from helpers import make_load_tests\nload_tests = make_load_tests()\ndef test_late(): pass", namespace)
        existing = unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])
        suite = namespace["load_tests"](unittest.TestLoader(), existing, None)
        self.assertIs(suite, existing)
        self.assertEqual(suite.countTestCases(), 2)
        self.assertTrue(suite.run(unittest.TestResult()).wasSuccessful())

    def test_procedural_loader_rejects_missing_fixtures(self):
        namespace = {}
        exec("from helpers import make_load_tests\nload_tests = make_load_tests()\ndef test_needs_fixture(value): pass", namespace)
        with self.assertRaisesRegex(TypeError, "test_needs_fixture requires arguments"):
            namespace["load_tests"](unittest.TestLoader(), unittest.TestSuite(), None)
