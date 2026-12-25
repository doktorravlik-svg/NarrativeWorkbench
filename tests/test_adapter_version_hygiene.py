"""Guard current-version comparisons outside the historical migration implementation."""
import ast
import pathlib
import re
import unittest


class AdapterVersionHygieneTests(unittest.TestCase):
    def test_version_pattern_matches_real_version(self):
        pattern = r"0\.\d+\.\d+(?:\.\d+)?"
        self.assertIsNotNone(re.fullmatch(pattern, "0.2.0"))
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

    def test_loader_repeated_call_is_idempotent_and_accepts_optional_arguments(self):
        from helpers import make_load_tests
        calls = []
        def test_optional(value=7):
            calls.append(value)
        hook = make_load_tests({"test_optional": test_optional})
        suite = unittest.TestSuite()
        self.assertIs(hook(unittest.TestLoader(), suite, None), suite)
        hook(unittest.TestLoader(), suite, None)
        self.assertEqual(suite.countTestCases(), 1)
        self.assertTrue(suite.run(unittest.TestResult()).wasSuccessful())
        self.assertEqual(calls, [7])

    def test_loader_rejects_async_and_does_not_partially_modify_suite(self):
        from helpers import make_load_tests
        async def test_async():
            pass
        def test_valid():
            pass
        hook = make_load_tests({"test_a_valid": test_valid, "test_z_async": test_async})
        suite = unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])
        with self.assertRaisesRegex(TypeError, "IsolatedAsyncioTestCase"):
            hook(unittest.TestLoader(), suite, None)
        self.assertEqual(suite.countTestCases(), 1)

    def test_loader_fixture_failure_does_not_partially_modify_suite(self):
        from helpers import make_load_tests
        def test_valid():
            pass
        def test_fixture(*, missing):
            pass
        hook = make_load_tests({"test_a_valid": test_valid, "test_z_fixture": test_fixture})
        suite = unittest.TestSuite()
        with self.assertRaisesRegex(TypeError, "requires arguments"):
            hook(unittest.TestLoader(), suite, None)
        self.assertEqual(suite.countTestCases(), 0)
