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
                    re.fullmatch(r"0\\.1\\.\\d+(?:\\.\\d+)?", v) for v in literals
                ):
                    offenders.append(f"{path}:{node.lineno}")
        self.assertEqual(offenders, [])
