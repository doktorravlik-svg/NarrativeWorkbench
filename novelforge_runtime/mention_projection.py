"""Read-only mention projection contract.

Current projection source is the continuity index (declared scene metadata).
No stored mention table exists: projection is rebuilt deterministically on read
from active branch state, so invalidation is implicit (no stale cache).
"""
from __future__ import annotations

from typing import Any

from novelforge_adapter.common import VersionConflict

SCHEMA_VERSION = "mention_projection.v1"
RULE_VERSION = "mention_projection.v1"
LIMITATIONS = (
    "not_a_source_of_truth",
    "declared_scene_metadata_only",
    "no_natural_language_inference",
    "no_stored_projection_table",
    "rebuild_on_read",
    "free_form_ids_not_alias_resolved",
)


def mention_projection_contract() -> dict[str, Any]:
    return {
        "module_id": "mention_projection",
        "schema_version": SCHEMA_VERSION,
        "rule_version": RULE_VERSION,
        "read_only": True,
        "source_of_truth": False,
        "storage_model": "computed_on_read",
        "stored_table": None,
        "invalidation": {
            "strategy": "rebuild_on_read",
            "state_version_guard": "caller_compares_branch_state_version",
            "content_hash_guard": "not_applicable_no_stored_rows",
        },
        "sources": [
            "writing_scenes.active",
            "writing_object_state.active.scene_metadata.continuity_review",
            "branch_state_version",
        ],
        "limitations": list(LIMITATIONS),
    }


def project_mentions(adapter, branch_uid: str, *, author_access: bool) -> dict[str, Any]:
    """Deterministic read projection of mention targets for one branch.

    Uses get_continuity_index() (author-declared metadata only). No prose scan,
    no NL inference, no stored mutable projection rows.
    """
    if author_access is not True:
        raise PermissionError("Author access is required")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    before = adapter.get_state_version(branch_uid)
    index = adapter.get_continuity_index(branch_uid)
    after = adapter.get_state_version(branch_uid)
    if after != before:
        raise VersionConflict("Branch changed during mention projection")
    return {
        "ok": True,
        "protocol": mention_projection_contract(),
        "branch_uid": branch_uid,
        "state_version": before,
        "scope": index.get("scope"),
        "natural_language_inference": bool(index.get("natural_language_inference", False)),
        "characters": index.get("characters", []),
        "locations": index.get("locations", []),
        "events": index.get("events", []),
        "facts": index.get("facts", []),
        "metadata_issues": index.get("metadata_issues", []),
    }
