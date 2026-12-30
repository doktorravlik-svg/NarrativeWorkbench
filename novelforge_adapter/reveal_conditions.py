"""Pure, bounded evaluator for reveal-condition AST rules.

This module is isolated from state_conditions.py (different AST shape).
No database, filesystem, provider, or execution hooks. Reveal rules are an
extra gate only; callers must still enforce ACL/known_by/Pov checks.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

SUPPORTED_VERSION = 1
DEFAULT_MAX_DEPTH = 8
DEFAULT_MAX_NODES = 64


class RevealConditionValidationError(ValueError):
    """Raised when a reveal rule is malformed or exceeds evaluator limits."""


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _normalize_fact_key(fact: Any) -> tuple[str, str, str]:
    if not isinstance(fact, Mapping):
        raise RevealConditionValidationError("fact leaf requires fact object")
    allowed = {"type", "id", "field"}
    if set(fact.keys()) != allowed:
        raise RevealConditionValidationError("fact leaf requires exactly type, id, field")
    rec_type = fact.get("type")
    entity_id = fact.get("id")
    field_path = fact.get("field")
    for name, value in (("type", rec_type), ("id", entity_id), ("field", field_path)):
        if not isinstance(value, str) or not value.strip():
            raise RevealConditionValidationError(f"fact.{name} must be a non-empty string")
    return rec_type.strip(), entity_id.strip(), field_path.strip()


def _normalize_event_key(event: Any) -> tuple[str, str | int]:
    if not isinstance(event, Mapping):
        raise RevealConditionValidationError("event leaf requires event object")
    keys = set(event.keys())
    if keys == {"seq"}:
        seq = event.get("seq")
        if not _is_int(seq) or seq < 1:
            raise RevealConditionValidationError("event.seq must be a positive integer")
        return ("seq", seq)
    if keys == {"event_uid"}:
        uid = event.get("event_uid")
        if not isinstance(uid, str) or not uid.strip():
            raise RevealConditionValidationError("event.event_uid must be a non-empty string")
        return ("event_uid", uid.strip())
    raise RevealConditionValidationError("event leaf requires exactly seq or event_uid")


def _validate_leaf(node: Mapping[str, Any]) -> None:
    if "fact" in node:
        _normalize_fact_key(node.get("fact"))
        ops = [k for k in ("equals", "in", "exists") if k in node]
        if len(ops) != 1 or set(node.keys()) != {"fact", ops[0]}:
            raise RevealConditionValidationError("fact leaf requires exactly one of equals/in/exists")
        op = ops[0]
        value = node.get(op)
        if op == "exists":
            if not _is_bool(value):
                raise RevealConditionValidationError("fact.exists must be a boolean")
        elif op == "equals":
            if _is_bool(value) or not isinstance(value, (str, int, float, type(None))):
                # allow simple scalar JSON values; bool is excluded
                if not isinstance(value, (str, int, float)) and value is not None:
                    raise RevealConditionValidationError("fact.equals must be a scalar value")
        elif op == "in":
            if not isinstance(value, list) or not value:
                raise RevealConditionValidationError("fact.in requires a non-empty list")
            for item in value:
                if _is_bool(item) or not isinstance(item, (str, int, float, type(None))):
                    if not isinstance(item, (str, int, float)) and item is not None:
                        raise RevealConditionValidationError("fact.in values must be scalars")
        return

    if "event" in node:
        _normalize_event_key(node.get("event"))
        if set(node.keys()) != {"event", "exists"} or not _is_bool(node.get("exists")):
            raise RevealConditionValidationError("event leaf requires exists boolean")
        return

    raise RevealConditionValidationError("leaf node must contain fact or event")


def validate_reveal_rule(rule: Any, *, max_depth: int = DEFAULT_MAX_DEPTH, max_nodes: int = DEFAULT_MAX_NODES) -> dict[str, Any]:
    """Validate and return a normalized rule dict (same structure).

    Raises RevealConditionValidationError on malformed/oversized rules.
    """
    if not isinstance(rule, Mapping):
        raise RevealConditionValidationError("reveal rule must be an object")
    if _is_bool(max_depth) or not isinstance(max_depth, int) or max_depth < 1:
        raise RevealConditionValidationError("max_depth must be a positive integer")
    if _is_bool(max_nodes) or not isinstance(max_nodes, int) or max_nodes < 1:
        raise RevealConditionValidationError("max_nodes must be a positive integer")

    seen = 0

    def walk(node: Any, depth: int) -> None:
        nonlocal seen
        seen += 1
        if seen > max_nodes:
            raise RevealConditionValidationError("reveal rule node limit exceeded")
        if depth > max_depth:
            raise RevealConditionValidationError("reveal rule depth limit exceeded")
        if not isinstance(node, Mapping):
            raise RevealConditionValidationError("each reveal rule node must be an object")

        if "all" in node or "any" in node:
            key = "all" if "all" in node else "any"
            if "all" in node and "any" in node:
                raise RevealConditionValidationError("node cannot contain both all and any")
            if set(node.keys()) != {key}:
                raise RevealConditionValidationError(f"{key} node must contain only {key}")
            items = node.get(key)
            if not isinstance(items, list) or not items:
                raise RevealConditionValidationError(f"{key} must be a non-empty list")
            for item in items:
                walk(item, depth + 1)
            return

        if "not" in node:
            if set(node.keys()) != {"not"}:
                raise RevealConditionValidationError("not node must contain only not")
            walk(node.get("not"), depth + 1)
            return

        _validate_leaf(node)

    walk(rule, 1)
    # Return the original mapping; callers can json-serialize it.
    return dict(rule)


def _fact_key(rec_type: str, entity_id: str, field_path: str) -> str:
    return f"{rec_type}:{entity_id}:{field_path}"


def _entity_id_from_row(row: Mapping[str, Any]) -> str:
    entity_id = _row_get(row, "entity_id")
    if isinstance(entity_id, str) and entity_id:
        return entity_id
    key = str(_row_get(row, "idempotency_key") or "")
    parts = key.split("|")
    if len(parts) >= 2 and ":" in parts[1]:
        return parts[1].split(":", 1)[1]
    return 


def _row_get(row: Mapping[str, Any], key: str, default: Any = None) -> Any:
    # sqlite3.Row supports __getitem__/keys() but not .get().
    try:
        if key in row.keys():  # type: ignore[union-attr]
            return row[key]  # type: ignore[index]
    except Exception:
        pass
    getter = getattr(row, "get", None)
    if callable(getter):
        return getter(key, default)
    return default


def _as_mapping(row: Any) -> Mapping[str, Any] | None:
    if isinstance(row, Mapping):
        return row
    # sqlite3.Row supports keys()/__getitem__ but is not a collections.abc.Mapping.
    keys = getattr(row, "keys", None)
    if callable(keys):
        try:
            return {k: row[k] for k in keys()}  # type: ignore[index]
        except Exception:
            return None
    return None


def _is_active_row(row: Mapping[str, Any]) -> bool:
    # Defensive: reveal rules only see active, non-retracted records/events.
    lifecycle = _row_get(row, "lifecycle_state")
    if lifecycle is not None and str(lifecycle) != "active":
        return False
    assertion = _row_get(row, "assertion_status")
    if assertion is not None and str(assertion) != "active":
        return False
    return True


def _latest_fact_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    out: dict[str, Mapping[str, Any]] = {}
    for raw in rows:
        row = _as_mapping(raw)
        if row is None or not _is_active_row(row):
            continue
        rec_type = str(_row_get(row, "rec_type") or _row_get(row, "type") or "")
        entity_id = _entity_id_from_row(row)
        field_path = str(_row_get(row, "field_path") or _row_get(row, "field") or "")
        if not rec_type or not entity_id or not field_path:
            continue
        key = _fact_key(rec_type, entity_id, field_path)
        prev = out.get(key)
        rv = _row_get(row, "record_version")
        rv_int = rv if isinstance(rv, int) and not isinstance(rv, bool) else -1
        prev_rv = _row_get(prev, "record_version") if isinstance(prev, Mapping) else None
        prev_rv_int = prev_rv if isinstance(prev_rv, int) and not isinstance(prev_rv, bool) else -1
        if prev is None or rv_int >= prev_rv_int:
            out[key] = row
    return out


def evaluate_reveal_rule(
    rule: Any,
    *,
    fact_rows: Sequence[Mapping[str, Any]] = (),
    event_rows: Sequence[Mapping[str, Any]] = (),
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_nodes: int = DEFAULT_MAX_NODES,
) -> bool:
    """Evaluate a reveal rule. Returns True only when rule is satisfied.

    Any validation/limit/shape error fails closed (returns False).
    Missing facts/events evaluate as False for positive existence/equality checks.
    """
    try:
        validate_reveal_rule(rule, max_depth=max_depth, max_nodes=max_nodes)
    except RevealConditionValidationError:
        return False

    latest = _latest_fact_rows(fact_rows)
    active_events = []
    for raw in event_rows:
        row = _as_mapping(raw)
        if row is not None and _is_active_row(row):
            active_events.append(row)
    event_uids = {str(_row_get(r, "event_uid")) for r in active_events if isinstance(_row_get(r, "event_uid"), str) and _row_get(r, "event_uid")}
    event_seqs = {_row_get(r, "seq") for r in active_events if isinstance(_row_get(r, "seq"), int) and not isinstance(_row_get(r, "seq"), bool)}

    def walk(node: Mapping[str, Any]) -> bool:
        if "all" in node:
            items = node.get("all")
            return isinstance(items, list) and all(walk(item) for item in items)
        if "any" in node:
            items = node.get("any")
            return isinstance(items, list) and any(walk(item) for item in items)
        if "not" in node:
            child = node.get("not")
            return isinstance(child, Mapping) and (not walk(child))

        if "event" in node:
            kind, key = _normalize_event_key(node.get("event"))
            exists = (key in event_seqs) if kind == "seq" else (str(key) in event_uids)
            want = bool(node.get("exists"))
            return exists is want

        # fact leaf
        rec_type, entity_id, field_path = _normalize_fact_key(node.get("fact"))
        row = latest.get(_fact_key(rec_type, entity_id, field_path))
        if "exists" in node:
            want = bool(node.get("exists"))
            return (row is not None) is want
        if row is None:
            return False
        actual = _row_get(row, "now_value")
        if "equals" in node:
            return actual == node.get("equals")
        if "in" in node:
            expected = node.get("in")
            return isinstance(expected, list) and actual in expected
        return False

    try:
        return bool(walk(rule))  # type: ignore[arg-type]
    except Exception:
        return False


def describe_reveal_rule(rule: Any) -> dict[str, Any]:
    """Safe summary for diagnostics/UI (no evaluation)."""
    try:
        validate_reveal_rule(rule)
        return {"valid": True, "version": SUPPORTED_VERSION}
    except RevealConditionValidationError as e:
        return {"valid": False, "version": SUPPORTED_VERSION, "error": str(e)}
