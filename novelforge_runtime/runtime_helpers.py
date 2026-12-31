"""Small runtime helpers shared by web/runtime/module_context.

Keep this module leaf-only (no novelforge_runtime.web/runtime imports) to avoid
cycles. Helpers are fail-soft by design: callers decide whether missing data is
an error, a skip, or a default.
"""
from __future__ import annotations

import json
from typing import Any


def resolve_adapter_db_path(adapter: Any) -> str:
    """Return the main SQLite file path for an adapter, or '' when unavailable."""
    try:
        conn = getattr(getattr(adapter, "db", None), "conn", None)
        if conn is None:
            return ""
        for row in conn.execute("PRAGMA database_list"):
            if row[1] == "main" and row[2]:
                return str(row[2])
    except Exception:
        return ""
    return ""


def read_project_metadata(adapter: Any, branch_uid: str, *, default: Any = None) -> Any:
    """Fail-soft read of writing project metadata for a branch.

    Returns the parsed metadata dict, or ``default`` when hierarchy/metadata is
    unavailable or invalid. Callers that need the full hierarchy must use
    ``get_writing_hierarchy`` directly.
    """
    getter = getattr(adapter, "get_writing_hierarchy", None)
    if not callable(getter):
        return dict(default) if isinstance(default, dict) else default
    try:
        hierarchy = getter(branch_uid) or {}
    except Exception:
        return dict(default) if isinstance(default, dict) else default
    if not isinstance(hierarchy, dict):
        return dict(default) if isinstance(default, dict) else default
    project = hierarchy.get("project") or {}
    if not isinstance(project, dict):
        return dict(default) if isinstance(default, dict) else default
    raw = project.get("metadata")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except Exception:
            return dict(default) if isinstance(default, dict) else default
    if isinstance(raw, dict):
        return raw
    return dict(default) if isinstance(default, dict) else default
