"""Tests for the pure, bounded State Condition Evaluator."""
import unittest

from novelforge_adapter.state_conditions import (
    ConditionValidationError, evaluate_state_condition,
)


class StateConditionTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"scene": {"location": "Harbor", "day": 4, "night": False},
                         "character": {"status": "awake"}}
        self.allowed = {"scene.location", "scene.day", "scene.night", "character.status"}

    def test_typed_comparisons_and_boolean_composition(self):
        condition = {"op": "and", "args": [
            {"op": "eq", "path": "scene.location", "value": "Harbor"},
            {"op": "gte", "path": "scene.day", "value": 4},
            {"op": "not", "arg": {
                "op": "eq", "path": "scene.night", "value": True}},
        ]}
        result = evaluate_state_condition(condition, self.snapshot, self.allowed)
        self.assertTrue(result["matched"])
        self.assertEqual(result["version"], 1)

    def test_missing_path_is_false_even_for_negative_operators(self):
        for op in ("eq", "ne", "in", "not_in"):
            value = ["x"] if op in ("in", "not_in") else "x"
            result = evaluate_state_condition(
                {"op": op, "path": "scene.missing", "value": value},
                self.snapshot, self.allowed)
            self.assertFalse(result["matched"])

    def test_unknown_paths_and_operators_are_rejected(self):
        for node in (
            {"op": "eq", "path": "secret.hidden", "value": True},
            {"op": "execute", "path": "scene.day", "value": 4},
        ):
            with self.assertRaises(ConditionValidationError):
                evaluate_state_condition(node, self.snapshot, self.allowed)

    def test_no_boolean_numeric_coercion(self):
        self.assertFalse(evaluate_state_condition(
            {"op": "eq", "path": "scene.night", "value": 0},
            self.snapshot, self.allowed)["matched"])
        self.assertFalse(evaluate_state_condition(
            {"op": "gt", "path": "scene.night", "value": 0},
            self.snapshot, self.allowed)["matched"])

    def test_membership_is_type_strict(self):
        result = evaluate_state_condition(
            {"op": "in", "path": "scene.day", "value": [True, "4"]},
            self.snapshot, self.allowed)
        self.assertFalse(result["matched"])

    def test_depth_and_node_limits(self):
        nested = {"op": "eq", "path": "scene.day", "value": 4}
        for _ in range(4):
            nested = {"op": "not", "arg": nested}
        with self.assertRaises(ConditionValidationError):
            evaluate_state_condition(nested, self.snapshot, self.allowed, max_depth=3)
        with self.assertRaises(ConditionValidationError):
            evaluate_state_condition(
                {"op": "and", "args": [
                    {"op": "eq", "path": "scene.day", "value": 4},
                    {"op": "eq", "path": "scene.day", "value": 4}]},
                self.snapshot, self.allowed, max_nodes=2)

    def test_malformed_nodes_fail_validation(self):
        bad = [
            {"op": "and", "args": []},
            {"op": "not", "arg": {}, "extra": True},
            {"op": "in", "path": "scene.day", "value": "4"},
            {"op": "eq", "path": "scene.day", "value": 4, "extra": "x"},
        ]
        for node in bad:
            with self.subTest(node=node), self.assertRaises(ConditionValidationError):
                evaluate_state_condition(node, self.snapshot, self.allowed)


if __name__ == "__main__":
    unittest.main()
