"""Author-facing wrapper around the existing declared-continuity adapter API.

This is not a POV prompt-context provider. The host must authorize author access
before calling it. No raw metadata, source references or private facts are returned.
"""
from .module_contracts import AnalysisFinding, AnalysisSnapshot, EvidenceRef, validate_findings


class StaleAnalysisError(RuntimeError):
    """The branch changed while analysis was running."""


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
