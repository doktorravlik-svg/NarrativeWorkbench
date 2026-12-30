"""Author-facing wrapper around the existing declared-continuity adapter API.

This is not a POV prompt-context provider. The host must authorize author access
before calling it. The public lint envelope is read-only and advisory.
"""
from __future__ import annotations

from typing import Any

from .module_contracts import AnalysisFinding, AnalysisSnapshot, EvidenceRef, validate_findings


MODULE_ID = "declared_continuity"
RULE_VERSION = "declared_continuity.v1"
SCHEMA_VERSION = "continuity_lint.v1"
SEVERITY_LEVELS = ("info", "warning", "error")
LIMITATIONS = (
    "author_declared_metadata_only",
    "no_natural_language_inference",
    "no_pov_acl_secret_reasoning",
    "no_auto_fix",
    "no_canon_mutation",
)


class StaleAnalysisError(RuntimeError):
    """The branch changed while analysis was running."""


def declared_continuity_protocol() -> dict[str, Any]:
    """Stable public description of the read-only continuity lint protocol."""
    return {
        "module_id": MODULE_ID,
        "schema_version": SCHEMA_VERSION,
        "rule_version": RULE_VERSION,
        "read_only": True,
        "mutates_canon": False,
        "mutates_outbox": False,
        "pov_required": False,
        "natural_language_inference": False,
        "severity_levels": list(SEVERITY_LEVELS),
        "limitations": list(LIMITATIONS),
        "input": {
            "branch_uid": "required",
            "scene_uid": "required",
            "pov_char": "optional (echoed, not used by metadata-only rules)",
            "expected_version": "optional optimistic snapshot pin",
        },
        "finding_fields": [
            "rule_id",
            "code",
            "severity",
            "message",
            "evidence",
            "source_refs",
            "rule_version",
            "confidence_basis",
            "limitations",
        ],
    }


def _normalize_finding(item: dict[str, Any], *, scene_uid: str) -> dict[str, Any]:
    code = str(item.get("code") or "unknown_continuity_finding")
    severity = str(item.get("severity") or "info")
    if severity not in SEVERITY_LEVELS:
        severity = "info"
    source_refs = item.get("source_refs")
    if not isinstance(source_refs, dict):
        source_refs = {"scene_uid": scene_uid}
    evidence = item.get("evidence")
    if not isinstance(evidence, dict):
        evidence = {}
    return {
        "rule_id": code,
        "code": code,
        "severity": severity,
        "message": str(item.get("message") or ""),
        "evidence": evidence,
        "source_refs": source_refs,
        "rule_version": RULE_VERSION,
        "confidence_basis": "deterministic_declared_metadata",
        "limitations": list(LIMITATIONS),
    }


def lint_author_declared_continuity(
    adapter,
    branch_id: str,
    scene_id: str,
    *,
    author_access: bool,
    expected_version: Any = None,
    pov_char: Any = None,
) -> dict[str, Any]:
    """Return a stable read-only lint envelope for one scene.

    The adapter review is the source of truth; this wrapper normalizes it into
    a public JSON contract without mutating Canon/outbox/runtime state.
    """
    if author_access is not True:
        raise PermissionError("Author access is required")
    if not isinstance(branch_id, str) or not branch_id.strip():
        raise ValueError("Branch and scene are required")
    if not isinstance(scene_id, str) or not scene_id.strip():
        raise ValueError("Branch and scene are required")
    if pov_char is not None and not isinstance(pov_char, str):
        raise ValueError("pov_char must be text")
    if expected_version is not None and (isinstance(expected_version, bool) or not isinstance(expected_version, int)):
        raise ValueError("expected_version must be an integer")

    before = adapter.get_state_version(branch_id)
    if expected_version is not None and expected_version != before:
        raise StaleAnalysisError("Branch changed before continuity lint")
    result = adapter.review_declared_continuity(branch_id, scene_id)
    if result.get("scene_uid") != scene_id:
        raise ValueError("Unexpected scene returned by adapter")
    after = adapter.get_state_version(branch_id)
    if after != before:
        raise StaleAnalysisError("Branch changed during continuity analysis")

    findings = [
        _normalize_finding(item, scene_uid=scene_id)
        for item in (result.get("findings") or [])
        if isinstance(item, dict)
    ]
    return {
        "ok": True,
        "protocol": declared_continuity_protocol(),
        "branch_uid": branch_id,
        "scene_uid": scene_id,
        "pov_char": pov_char if isinstance(pov_char, str) and pov_char.strip() else None,
        "state_version": before,
        "scope": str(result.get("scope") or "author_declared_metadata_only"),
        "natural_language_inference": bool(result.get("natural_language_inference", False)),
        "earlier_scene_count": int(result.get("earlier_scene_count") or 0),
        "declared_presence_after_scene": result.get("declared_presence_after_scene") or {},
        "limitations": list(LIMITATIONS),
        "findings": findings,
    }


def review_author_declared_continuity(adapter, branch_id, scene_id, *, author_access):
    if author_access is not True:
        raise PermissionError("Author access is required")
    if not branch_id or not scene_id:
        raise ValueError("Branch and scene are required")
    before = adapter.get_state_version(branch_id)
    result = adapter.review_declared_continuity(branch_id, scene_id)
    if result.get("scene_uid") != scene_id:
        raise ValueError("Unexpected scene returned by adapter")
    if adapter.get_state_version(branch_id) != before:
        raise StaleAnalysisError("Branch changed during continuity analysis")
    # Branch version is a snapshot fence, not an individual scene revision.
    # Do not expose other scene IDs or raw source_refs from the legacy review.
    evidence = EvidenceRef(scene_id, f"branch-state:{before}")
    snapshot = AnalysisSnapshot(branch_id, before, (evidence,))
    findings = tuple(
        AnalysisFinding(
            rule_id=item["code"],
            severity=item["severity"],
            message=item["message"],
            evidence=(evidence,),
        )
        for item in result["findings"]
    )
    return validate_findings(snapshot, findings)
