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
                self.snapshot, self.allowed | {"scene.missing"})
            self.assertFalse(result["matched"])

    def test_missing_path_cannot_be_inverted_or_double_negated(self):
        missing = {"op": "eq", "path": "scene.day", "value": 4}
        allowed = {"scene.day"}
        for node in ({"op": "not", "arg": missing},
                     {"op": "not", "arg": {"op": "not", "arg": missing}},
                     {"op": "and", "args": [missing, {"op": "not", "arg": missing}]},
                     {"op": "or", "args": [missing, {"op": "not", "arg": missing}]}):
            with self.subTest(node=node):
                self.assertFalse(evaluate_state_condition(node, {}, allowed)["matched"])

    def test_known_true_or_unknown_still_matches(self):
        true = {"op": "eq", "path": "scene.day", "value": 4}
        missing = {"op": "eq", "path": "scene.other", "value": 1}
        result = evaluate_state_condition(
            {"op": "or", "args": [true, missing]},
            {"scene": {"day": 4}}, {"scene.day", "scene.other"})
        self.assertTrue(result["matched"])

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


class WorldInfoConditionIntegrationTests(unittest.TestCase):
    def test_selection_and_dry_run_share_fail_closed_gate(self):
        from novelforge_adapter.world_info import dry_run_world_info, select_world_info_entries
        leaf = {"op": "eq", "path": "scene.day", "value": 4}
        book = {"entries": [
            {"uid": 1, "constant": True, "content": "visible", "state_condition": leaf},
            {"uid": 2, "constant": True, "content": "hidden", "state_condition": None},
            {"uid": 3, "constant": True, "content": "legacy"},
        ]}
        kwargs = {"state_snapshot": {"scene": {"day": 4}}, "allowed_paths": {"scene.day"}}
        decisions = dry_run_world_info(book, [], **kwargs)
        self.assertEqual([x["uid"] for x in select_world_info_entries(book, [], **kwargs)], [1, 3])
        self.assertEqual(decisions[1]["content"], "")
        self.assertEqual([x["uid"] for x in select_world_info_entries(book, [])], [3])

    def test_keyword_and_condition_are_conjunctive(self):
        from novelforge_adapter.world_info import select_world_info_entries
        book = {"entries": [{"uid": 1, "key": ["harbor"], "content": "lore",
                             "state_condition": {"op": "eq", "path": "day", "value": 2}}]}
        self.assertEqual(select_world_info_entries(book, ["harbor"], state_snapshot={"day": 1},
                                                    allowed_paths={"day"}), [])
        self.assertEqual(select_world_info_entries(book, ["other"], state_snapshot={"day": 2},
                                                    allowed_paths={"day"}), [])


if __name__ == "__main__":
    unittest.main()
