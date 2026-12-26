"""Pure, bounded evaluator for versioned state-condition JSON ASTs.

This module has no database, filesystem, provider, or execution hooks. Conditions
are activation filters only; callers must enforce POV/knowledge ACL separately.
"""
from __future__ import annotations

from typing import Any, Mapping


SUPPORTED_VERSION = 1
DEFAULT_MAX_DEPTH = 8
DEFAULT_MAX_NODES = 128


class ConditionValidationError(ValueError):
    """Raised when a condition is malformed or exceeds evaluator limits."""


def _resolve_path(snapshot: Mapping[str, Any], path: str) -> tuple[bool, Any]:
    current: Any = snapshot
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return False, None
        current = current[part]
    return True, current


def _same_type(left: Any, right: Any) -> bool:
    # bool is a subclass of int in Python; conditions must not coerce it.
    return type(left) is type(right)


def evaluate_state_condition(
    condition: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    allowed_paths: set[str] | frozenset[str],
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_nodes: int = DEFAULT_MAX_NODES,
) -> dict[str, Any]:
    """Evaluate a bounded v1 AST against one immutable caller-supplied snapshot.

    Leaf form: {"op":"eq|ne|in|not_in|gt|gte|lt|lte","path":"a.b","value":...}
    Boolean form: {"op":"and|or","args":[...]} or {"op":"not","arg":...}
    Missing paths propagate unknown through boolean operators and never match; invalid paths/operators
    raise ConditionValidationError. No implicit type conversion is performed.
    """
    if not isinstance(condition, Mapping) or not isinstance(snapshot, Mapping):
        raise ConditionValidationError("condition and snapshot must be objects")
    if not isinstance(allowed_paths, (set, frozenset)):
        raise ConditionValidationError("allowed_paths must be a set")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1:
        raise ConditionValidationError("max_depth must be a positive integer")
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1:
        raise ConditionValidationError("max_nodes must be a positive integer")

    visited = 0

    def walk(node: Any, depth: int) -> bool | None:
        nonlocal visited
        visited += 1
        if visited > max_nodes:
            raise ConditionValidationError("condition node limit exceeded")
        if depth > max_depth:
            raise ConditionValidationError("condition depth limit exceeded")
        if not isinstance(node, Mapping):
            raise ConditionValidationError("each condition node must be an object")
        op = node.get("op")
        if not isinstance(op, str):
            raise ConditionValidationError("condition operator is required")

        if op in ("and", "or"):
            if set(node) != {"op", "args"}:
                raise ConditionValidationError("%s requires exactly op and args" % op)
            args = node.get("args")
            if not isinstance(args, list) or not args:
                raise ConditionValidationError("%s requires a non-empty args list" % op)
            values = [walk(child, depth + 1) for child in args]
            if op == "and":
                return False if False in values else (None if None in values else True)
            return True if True in values else (None if None in values else False)
        if op == "not":
            if set(node) != {"op", "arg"}:
                raise ConditionValidationError("not requires exactly op and arg")
            value = walk(node["arg"], depth + 1)
            return None if value is None else not value

        if op not in ("eq", "ne", "in", "not_in", "gt", "gte", "lt", "lte"):
            raise ConditionValidationError("unsupported condition operator: %s" % op)
        path = node.get("path")
        if not isinstance(path, str) or not path or path not in allowed_paths:
            raise ConditionValidationError("condition path is not allowlisted")
        if set(node) != {"op", "path", "value"}:
            raise ConditionValidationError("leaf requires exactly op, path and value")
        expected = node["value"]
        if op in ("in", "not_in") and not isinstance(expected, list):
            raise ConditionValidationError("%s value must be a list" % op)
        exists, actual = _resolve_path(snapshot, path)
        if not exists:
            return None

        if op in ("eq", "ne"):
            if not _same_type(actual, expected):
                return False
            return actual == expected if op == "eq" else actual != expected
        if op in ("in", "not_in"):
            hit = any(_same_type(actual, item) and actual == item for item in expected)
            return hit if op == "in" else not hit
        if isinstance(actual, bool) or isinstance(expected, bool):
            return False
        if type(actual) not in (int, float) or type(expected) not in (int, float):
            return False
        if op == "gt":
            return actual > expected
        if op == "gte":
            return actual >= expected
        if op == "lt":
            return actual < expected
        return actual <= expected

    matched = walk(condition, 1) is True
    return {"matched": matched, "reason": "matched" if matched else "condition_false",
            "version": SUPPORTED_VERSION, "nodes_evaluated": visited}
