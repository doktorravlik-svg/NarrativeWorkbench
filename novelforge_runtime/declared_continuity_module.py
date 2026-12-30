"""Author-facing wrapper around the existing declared-continuity adapter API.

This is not a POV prompt-context provider. The host must authorize author access
before calling it. The public lint envelope is read-only and advisory.
"""
from __future__ import annotations

import json
import re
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

BRANCH_LINT_LIMITATIONS = (
    "deterministic_ledger_rules_only",
    "no_natural_language_inference",
    "no_pov_acl_secret_reasoning",
    "no_auto_fix",
    "no_canon_mutation",
    "no_prose_excerpt",
)


class StaleAnalysisError(RuntimeError):
    """The branch changed while analysis was running."""


def declared_continuity_protocol(*, scope: str = "scene") -> dict[str, Any]:
    """Stable public description of the read-only continuity lint protocol."""
    scope_name = scope if scope in ("scene", "branch") else "scene"
    if scope_name == "branch":
        limitations = list(BRANCH_LINT_LIMITATIONS)
        input_spec = {
            "branch_uid": "required",
            "scope": "branch",
            "pov_char": "optional (echoed, not used by deterministic ledger rules)",
            "expected_version": "optional optimistic snapshot pin",
        }
    else:
        limitations = list(LIMITATIONS) + ["pov_acl_conflict_only_on_exact_uid_match"]
        input_spec = {
            "branch_uid": "required",
            "scene_uid": "required (scope=scene)",
            "scope": "scene",
            "pov_char": "optional (echoed, not used by metadata-only rules)",
            "expected_version": "optional optimistic snapshot pin",
        }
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
        "limitations": limitations,
        "input": input_spec,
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


def _normalize_branch_finding(*, code: str, severity: str, message: str,
                              source_refs: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    sev = severity if severity in SEVERITY_LEVELS else "info"
    return {
        "rule_id": code,
        "code": code,
        "severity": sev,
        "message": message,
        "evidence": evidence,
        "source_refs": source_refs,
        "rule_version": RULE_VERSION,
        "confidence_basis": "deterministic_ledger_rule",
        "limitations": list(BRANCH_LINT_LIMITATIONS),
    }


def _ledger_entity_id(idempotency_key: Any) -> str:
    key = str(idempotency_key or "")
    parts = key.split("|")
    if len(parts) >= 2 and ":" in parts[1]:
        return parts[1].split(":", 1)[1]
    return ""



def _parse_recognized_event_ref(value: Any) -> dict[str, Any] | None:
    """Return normalized recognizable event ref descriptor, or None for free-form."""
    if not isinstance(value, str):
        return None
    ref = value.strip()
    if not ref:
        return None
    m = re.fullmatch(r"[Ee](\d+)", ref)
    if m:
        return {"kind": "seq", "seq": int(m.group(1)), "raw": ref}
    if ref.lower().startswith("evt-"):
        return {"kind": "event_uid", "event_uid": ref, "raw": ref}
    return None


def _iter_declared_event_refs(block: dict[str, Any]):
    # yields (ref_value, field_name, item_index)
    for field_name in ("requires_events", "establishes_events"):
        items = block.get(field_name)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if isinstance(item, dict):
                val = item.get("event_id")
            else:
                val = item
            if isinstance(val, str) and val.strip():
                yield val.strip(), field_name, idx
    links = block.get("event_links")
    if isinstance(links, list):
        for idx, item in enumerate(links):
            if not isinstance(item, dict):
                continue
            val = item.get("event_id")
            if isinstance(val, str) and val.strip():
                yield val.strip(), "event_links", idx


def _branch_event_ref_findings(adapter, branch_id: str) -> list[dict[str, Any]]:
    """Formal existence checks for recognizable event refs in continuity metadata.

    Only E<seq> and evt-* refs are checked against active branch events.
    Free-form refs are not flagged (limitation: free_form_ids_not_alias_resolved).
    """
    db = getattr(adapter, "db", None)
    if db is None or not hasattr(db, "read_snapshot") or not hasattr(db, "query"):
        return []
    with db.read_snapshot():
        event_rows = [dict(r) for r in db.query(
            "SELECT event_uid, seq FROM events WHERE branch_uid=? AND lifecycle_state='active'",
            (branch_id,))]
        active_uids = {str(r["event_uid"]) for r in event_rows if r.get("event_uid")}
        active_seqs = {int(r["seq"]) for r in event_rows if isinstance(r.get("seq"), int) and not isinstance(r.get("seq"), bool)}
        # Scan active scene continuity metadata in branch.
        scene_rows = [dict(r) for r in db.query(
            "SELECT s.scene_uid, st.metadata "
            "FROM writing_scene_placements p "
            "JOIN writing_scenes s ON s.scene_uid=p.scene_uid "
            "JOIN writing_object_state st ON st.object_type='scene' AND st.object_uid=s.scene_uid AND st.branch_uid=p.branch_uid "
            "WHERE p.branch_uid=? AND st.lifecycle_state='active' "
            "ORDER BY s.scene_uid",
            (branch_id,))]
    findings: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for row in scene_rows:
        scene_id = str(row.get("scene_uid") or "")
        meta_raw = row.get("metadata")
        try:
            meta = json.loads(meta_raw or "{}")
        except Exception:
            continue
        if not isinstance(meta, dict):
            continue
        block = meta.get("continuity_review")
        if not isinstance(block, dict):
            continue
        for ref_value, field_name, idx in _iter_declared_event_refs(block):
            parsed = _parse_recognized_event_ref(ref_value)
            if parsed is None:
                continue
            if parsed["kind"] == "seq":
                exists = parsed["seq"] in active_seqs
            else:
                exists = parsed["event_uid"] in active_uids
            if exists:
                continue
            key = (scene_id, field_name, idx, ref_value)
            if key in seen:
                continue
            seen.add(key)
            findings.append(_normalize_branch_finding(
                code="declared_event_ref_missing_in_active_events",
                severity="warning",
                message="Continuity metadata references a recognizable event ref that does not exist as an active event in this branch.",
                source_refs={
                    "branch_uid": branch_id,
                    "scene_uid": scene_id,
                    "field": field_name,
                    "item_index": idx,
                    "event_ref": ref_value,
                },
                evidence={
                    "ref_kind": parsed["kind"],
                    "recognized_format": True,
                    "active_event_match": False,
                },
            ))
    return findings

def _scene_pov_acl_conflict_findings(adapter, branch_id: str, scene_id: str) -> list[dict[str, Any]]:
    """Narrow, formally-deducible POV/ACL/reveal conflict checks (advisory).

    Only fires on exact UID/id matches:
    - scene POV character (writing_scenes.pov_uid) requires a fact_id in declared
      continuity, and an active ledger secret/knowledge/clue row exists with same
      entity_id and either (a) known_by is an explicit allowlist that excludes POV,
      or (b) a reveal_rule exists for that record and evaluates to False (369 gate).
    No alias/NL inference; no excerpt; no canon mutation.
    """
    db = getattr(adapter, "db", None)
    if db is None or not hasattr(db, "read_snapshot") or not hasattr(db, "query"):
        return []
    with db.read_snapshot():
        scene_rows = db.query(
            "SELECT s.scene_uid,s.pov_uid,st.metadata "
            "FROM writing_scenes s "
            "JOIN writing_object_state st ON st.object_type='scene' "
            "AND st.object_uid=s.scene_uid AND st.branch_uid=? AND st.lifecycle_state='active' "
            "WHERE s.scene_uid=? LIMIT 1",
            (branch_id, scene_id))
        if not scene_rows:
            return []
        scene = dict(scene_rows[0])
        pov_uid = scene.get("pov_uid")
        if not isinstance(pov_uid, str) or not pov_uid.strip():
            return []
        meta_raw = scene.get("metadata")
        try:
            meta = json.loads(meta_raw or "{}")
        except Exception:
            return []
        if not isinstance(meta, dict):
            return []
        block = meta.get("continuity_review")
        if not isinstance(block, dict):
            return []
        required_fact_ids: set[str] = set()
        for item in block.get("requires") or []:
            if not isinstance(item, dict):
                continue
            if item.get("character_uid") != pov_uid:
                continue
            fact_id = item.get("fact_id")
            if isinstance(fact_id, str) and fact_id.strip():
                required_fact_ids.add(fact_id.strip())
        if not required_fact_ids:
            return []
        rows = db.query(
            "SELECT record_uid,idempotency_key,rec_type,field_path,visibility,epistemic_role,known_by,assertion_status,lifecycle_state "
            "FROM ledger WHERE branch_uid=? AND lifecycle_state='active' AND rec_type IN ('secret','knowledge','clue')",
            (branch_id,))
        rows = [dict(r) for r in rows]
        reveal_rules = {}
        reveal_event_rows = []
        reveal_fact_rows = None
        get_rules = getattr(adapter, "_reveal_rules_for_branch", None)
        get_events = getattr(adapter, "_active_reveal_event_rows", None)
        if callable(get_rules):
            try:
                reveal_rules = get_rules(branch_id) or {}
            except Exception:
                reveal_rules = {}
        if reveal_rules and callable(get_events):
            try:
                reveal_event_rows = get_events(branch_id) or []
            except Exception:
                reveal_event_rows = []
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        entity_id = _ledger_entity_id(row.get("idempotency_key"))
        if entity_id not in required_fact_ids:
            continue
        known_raw = row.get("known_by")
        known = []
        if isinstance(known_raw, str) and known_raw.strip():
            try:
                parsed = json.loads(known_raw)
                if isinstance(parsed, list):
                    known = [str(x) for x in parsed if isinstance(x, str)]
            except Exception:
                known = [part.strip() for part in known_raw.split(",") if part.strip()]
        elif isinstance(known_raw, list):
            known = [str(x) for x in known_raw if isinstance(x, str)]
        known_by_blocks = bool(known) and pov_uid not in known

        reveal_blocked = False
        rule = reveal_rules.get(str(row.get("record_uid") or ""))
        if isinstance(rule, dict):
            if reveal_fact_rows is None:
                reveal_fact_rows = [
                    r for r in rows
                    if str(r.get("lifecycle_state")) == "active" and str(r.get("assertion_status")) == "active"
                ]
            allows = getattr(adapter, "_reveal_rule_allows", None)
            try:
                reveal_blocked = not (callable(allows) and allows(rule, str(row.get("record_uid") or ""), reveal_fact_rows, reveal_event_rows))
            except Exception:
                reveal_blocked = True

        if not known_by_blocks and not reveal_blocked:
            continue
        key = (str(row.get("record_uid") or ""), pov_uid)
        if key in seen:
            continue
        seen.add(key)
        reasons = []
        if known_by_blocks:
            reasons.append("known_by_excludes_pov")
        if reveal_blocked:
            reasons.append("reveal_rule_blocks")
        findings.append(_normalize_branch_finding(
            code="declared_pov_knowledge_acl_conflict",
            severity="error",
            message="Scene POV requires a fact_id matching an active secret/knowledge/clue record blocked for that POV by known_by allowlist or reveal rule (exact UID match only).",
            source_refs={
                "branch_uid": branch_id,
                "scene_uid": scene_id,
                "pov_uid": pov_uid,
                "record_uid": str(row.get("record_uid") or ""),
                "fact_id": entity_id,
                "rec_type": str(row.get("rec_type") or ""),
            },
            evidence={
                "field_path": row.get("field_path"),
                "visibility": row.get("visibility"),
                "epistemic_role": row.get("epistemic_role"),
                "assertion_status": row.get("assertion_status"),
                "lifecycle_state": row.get("lifecycle_state"),
                "match": "exact_uid_and_entity_id",
                "conflict_reasons": reasons,
                "reveal_rule_present": isinstance(rule, dict),
            },
        ))
    return findings


def lint_branch_ledger(
    adapter,
    branch_id: str,
    *,
    author_access: bool,
    expected_version: Any = None,
    pov_char: Any = None,
) -> dict[str, Any]:
    """Deterministic read-only ledger lint for one branch (advisory only)."""
    if author_access is not True:
        raise PermissionError("Author access is required")
    if not isinstance(branch_id, str) or not branch_id.strip():
        raise ValueError("branch_uid is required")
    if pov_char is not None and not isinstance(pov_char, str):
        raise ValueError("pov_char must be text")
    if expected_version is not None and (isinstance(expected_version, bool) or not isinstance(expected_version, int)):
        raise ValueError("expected_version must be an integer")

    before = adapter.get_state_version(branch_id)
    if expected_version is not None and expected_version != before:
        raise StaleAnalysisError("Branch changed before continuity lint")

    with adapter.db.read_snapshot():
        rows = [dict(r) for r in adapter.db.query(
            "SELECT l.record_uid,l.idempotency_key,l.rec_type,l.field_path,l.scope,"
            "l.ref_event_uid,l.entity_uid,l.certainty,l.assertion_status,l.lifecycle_state,"
            "l.visibility,l.epistemic_role,l.record_version "
            "FROM ledger l WHERE l.branch_uid=? "
            "ORDER BY l.rec_type,l.field_path,l.record_uid",
            (branch_id,))]

    after = adapter.get_state_version(branch_id)
    if after != before:
        raise StaleAnalysisError("Branch changed during continuity analysis")

    findings: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()

    def add(code: str, severity: str, message: str, source_refs: dict[str, Any], evidence: dict[str, Any]) -> None:
        key = (code, tuple(sorted((k, str(v)) for k, v in source_refs.items())))
        if key in seen:
            return
        seen.add(key)
        findings.append(_normalize_branch_finding(code=code, severity=severity, message=message,
                                                 source_refs=source_refs, evidence=evidence))

    # Deterministic per-row checks.
    confirmed_active: dict[tuple[str, str, str], dict[str, Any]] = {}
    disproved_active: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        rec_type = str(row.get("rec_type") or "")
        entity_id = _ledger_entity_id(row.get("idempotency_key")) or str(row.get("entity_uid") or "")
        field_path = str(row.get("field_path") or "")
        lifecycle = str(row.get("lifecycle_state") or "")
        assertion = str(row.get("assertion_status") or "")
        certainty = str(row.get("certainty") or "")
        record_uid = str(row.get("record_uid") or "")
        source_refs = {
            "branch_uid": branch_id,
            "record_uid": record_uid,
            "rec_type": rec_type,
            "entity_id": entity_id,
            "field_path": field_path,
        }
        evidence = {
            "lifecycle_state": lifecycle,
            "assertion_status": assertion,
            "certainty": certainty,
            "visibility": row.get("visibility"),
            "epistemic_role": row.get("epistemic_role"),
        }

        if lifecycle == "active" and assertion in ("superseded", "retracted"):
            add(
                "ledger_active_assertion_retracted_or_superseded",
                "warning",
                "Ledger row is lifecycle-active but assertion_status is superseded/retracted.",
                source_refs,
                evidence,
            )
        if assertion == "active" and lifecycle in ("superseded", "retracted"):
            add(
                "ledger_assertion_active_but_lifecycle_not_active",
                "warning",
                "Ledger row is assertion-active but lifecycle_state is superseded/retracted.",
                source_refs,
                evidence,
            )

        epistemic_role = row.get("epistemic_role")
        visibility = row.get("visibility")
        if epistemic_role == "author_knowledge" and visibility != "author_only":
            add(
                "ledger_author_knowledge_visibility_mismatch",
                "warning",
                "Ledger row is marked author_knowledge but visibility is not author_only.",
                source_refs,
                evidence,
            )

        fact_key = (rec_type, entity_id, field_path)
        if lifecycle == "active" and assertion == "active" and entity_id and field_path:
            if certainty == "confirmed":
                confirmed_active.setdefault(fact_key, source_refs)
            if certainty == "disproved":
                disproved_active.setdefault(fact_key, source_refs)

    for fact_key, confirmed_ref in confirmed_active.items():
        disproved_ref = disproved_active.get(fact_key)
        if not disproved_ref:
            continue
        add(
            "ledger_disproved_confirmed_conflict",
            "warning",
            "Same branch has active confirmed and active disproved ledger rows for the same (type,id,field).",
            {
                "branch_uid": branch_id,
                "rec_type": fact_key[0],
                "entity_id": fact_key[1],
                "field_path": fact_key[2],
            },
            {
                "confirmed_record_uid": confirmed_ref.get("record_uid"),
                "disproved_record_uid": disproved_ref.get("record_uid"),
            },
        )

    # Recognizable event-ref existence checks (E<seq>, evt-*) from continuity metadata.
    for f in _branch_event_ref_findings(adapter, branch_id):
        key = (f.get("code"), tuple(sorted((k, str(v)) for k, v in (f.get("source_refs") or {}).items())))
        if key in seen:
            continue
        seen.add(key)
        findings.append(f)

    return {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "protocol": declared_continuity_protocol(scope="branch"),
        "branch_uid": branch_id,
        "scope": "branch_ledger_deterministic",
        "pov_char": pov_char if isinstance(pov_char, str) and pov_char.strip() else None,
        "state_version": before,
        "natural_language_inference": False,
        "limitations": list(BRANCH_LINT_LIMITATIONS),
        "findings": findings,
        "summary": {
            "checked_records": len(rows),
            "finding_count": len(findings),
        },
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
    # Narrow formal POV/ACL conflicts (exact UID match only; advisory).
    findings.extend(_scene_pov_acl_conflict_findings(adapter, branch_id, scene_id))
    final_version = adapter.get_state_version(branch_id)
    if final_version != before:
        raise StaleAnalysisError("Branch changed during continuity analysis")
    return {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "protocol": declared_continuity_protocol(scope="scene"),
        "branch_uid": branch_id,
        "scene_uid": scene_id,
        "pov_char": pov_char if isinstance(pov_char, str) and pov_char.strip() else None,
        "state_version": before,
        "scope": str(result.get("scope") or "author_declared_metadata_only"),
        "natural_language_inference": bool(result.get("natural_language_inference", False)),
        "earlier_scene_count": int(result.get("earlier_scene_count") or 0),
        "declared_presence_after_scene": result.get("declared_presence_after_scene") or {},
        "limitations": list(LIMITATIONS) + ["pov_acl_conflict_only_on_exact_uid_match"],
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
