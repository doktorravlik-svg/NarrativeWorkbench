"""Maintenance/safety HTTP handlers (R4m).

Covers lifecycle/permanent-delete, summary-taint, ledger purge/records,
source-policy, and event-actor-resolution GET/POST endpoints.
Route semantics are preserved; handlers take explicit dependencies.
"""
from __future__ import annotations

from novelforge_adapter.common import (
    LedgerPurgeBlocked,
    NotFoundError,
    SceneDeleteBlocked,
)
import time
import uuid


def handle_event_actor_resolutions_get(handler, adapter, query) -> None:
    # Explicit author decisions for ambiguous Event actor refs.
    # Author mode (no pov_char) shows every stored decision with
    # its live staleness; POV mode omits decisions bound to
    # Events invisible to that POV (generic omission).
    branch_uid = (query.get("branch_uid") or [""])[0]
    event_uid = (query.get("event_uid") or [""])[0].strip() or None
    pov_char = (query.get("pov_char") or [""])[0].strip() or None
    raw_participants = (query.get("participants") or [""])[0].strip()
    participants = []
    if raw_participants:
        participants = [item.strip() for item in raw_participants.split(",")]
        if any(not item for item in participants):
            raise ValueError(
                "participants must be non-empty comma-separated identifiers")
    if not branch_uid:
        raise ValueError("branch_uid is required")
    if participants and not pov_char:
        raise ValueError("participants requires pov_char")
    resolutions = adapter.list_event_actor_resolutions(
        branch_uid, event_uid, pov_char=pov_char, participants=participants)
    handler._send(200, {"ok": True, "resolutions": resolutions})

def handle_writing_permanent_delete_preview_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    scene_uid = (query.get("scene_uid") or [""])[0]
    if not branch_uid or not scene_uid:
        raise ValueError("branch_uid and scene_uid are required")
    handler._send(200, {"ok": True, "preview":
                     adapter.preview_scene_permanent_delete(branch_uid, scene_uid)})

def handle_writing_lifecycle_preview_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    target_type = (query.get("target_type") or [""])[0]
    target_uid = (query.get("target_uid") or [""])[0]
    action = (query.get("action") or ["archive"])[0]
    if not branch_uid or not target_uid or target_type not in ("scene", "chapter", "book"):
        raise ValueError("branch_uid, target_type (scene/chapter/book) and target_uid are required")
    if action not in ("archive", "restore"):
        raise ValueError("action must be archive or restore")
    handler._send(200, {"ok": True, "preview": adapter.preview_writing_lifecycle(
        branch_uid, target_type, target_uid, action)})

def handle_source_policy_get(handler, adapter, query) -> None:
    # Explicit Source Policy inspection: revision and digest
    # only (never source text). Mutations go through POST with
    # compare-and-swap (expected_revision + expected_source_hash).
    branch_uid = (query.get("branch_uid") or [""])[0]
    source_kind = (query.get("source_kind") or [""])[0]
    source_uid = (query.get("source_uid") or [""])[0]
    if not branch_uid or not source_kind or not source_uid:
        raise ValueError("branch_uid, source_kind and source_uid are required")
    policy = adapter.inspect_source_policy(branch_uid, source_kind, source_uid)
    if policy is None:
        raise NotFoundError("source policy target not found")
    handler._send(200, {"ok": True, "policy": policy})

def handle_summary_taint_get(handler, adapter, query) -> None:
    # Read-only branch Summary taint state: generation, purge
    # audit sources (UIDs/hashes/reasons only, never author-only
    # content), tainted-set counts and trusted-rebuild readiness.
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True,
                     "taint": adapter.get_summary_taint_status(branch_uid)})

def handle_summary_taint_manifest_get(handler, adapter, query) -> None:
    # Signed (generation + source hashes) manifest of accepted
    # sources the author must revalidate before clear.
    branch_uid = (query.get("branch_uid") or [""])[0]
    raw_version = (query.get("expected_version") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    if not raw_version:
        raise ValueError("expected_version is required")
    try:
        expected_version = int(raw_version)
    except (TypeError, ValueError):
        raise ValueError("expected_version must be a non-negative integer") from None
    if expected_version < 0:
        raise ValueError("expected_version must be a non-negative integer")
    manifest = adapter.build_summary_rebuild_manifest(branch_uid, expected_version)
    handler._send(200, {"ok": True, "manifest": manifest["manifest"],
                     "manifest_hash": manifest["manifest_hash"]})

def handle_ledger_records_get(handler, adapter, query) -> None:
    # Read-only Ledger record list for policy inspection/editing.
    # Returns active rows with policy fields and enough metadata to
    # build a policy-change Canon Proposal (never mutates Ledger).
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    lifecycle_state = (query.get("lifecycle_state") or ["active"])[0]
    if lifecycle_state not in ("active", "tombstoned", "superseded", "retracted"):
        raise ValueError("lifecycle_state must be active, tombstoned, superseded or retracted")
    limit = handler._query_int(query, "limit", 200, 1, 1000)
    rows = adapter.list_ledger_records(branch_uid, lifecycle_state=lifecycle_state, limit=limit)
    handler._send(200, {"ok": True, "records": rows})

def handle_ledger_purge_preview_get(handler, adapter, query) -> None:
    # Read-only purge eligibility with structured blockers; no
    # author-only content is returned.
    branch_uid = (query.get("branch_uid") or [""])[0]
    record_uid = (query.get("record_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    if not record_uid:
        raise ValueError("record_uid is required")
    handler._send(200, {"ok": True, "preview": adapter.preview_author_only_ledger_purge(
        branch_uid, record_uid)})

def handle_writing_lifecycle_post(handler, adapter, data) -> None:
    branch_uid = data.get("branch_uid")
    target_type = data.get("target_type")
    target_uid = data.get("target_uid")
    action = data.get("action")
    expected = data.get("expected_version")
    digest = data.get("preview_digest")
    reason = data.get("reason")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if target_type not in ("scene", "chapter", "book"):
        raise ValueError("target_type must be scene, chapter or book")
    if not isinstance(target_uid, str) or not target_uid.strip():
        raise ValueError("target_uid is required")
    if action not in ("archive", "restore"):
        raise ValueError("action must be archive or restore")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise ValueError("expected_version must be an integer")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("preview_digest must be a SHA-256 digest")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason is required")
    result = adapter.set_writing_lifecycle(
        branch_uid, target_type, target_uid, action, expected, digest, reason)
    handler._send(200, {"ok": True, "result": result})

def handle_writing_permanent_delete_post(handler, adapter, data) -> None:
    branch_uid = data.get("branch_uid")
    scene_uid = data.get("scene_uid")
    expected = data.get("expected_version")
    digest = data.get("preview_digest")
    idempotency_key = data.get("idempotency_key")
    explicit = data.get("explicit_confirmation")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(scene_uid, str) or not scene_uid.strip():
        raise ValueError("scene_uid is required")
    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
        raise ValueError("expected_version must be a non-negative integer")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("preview_digest must be a SHA-256 digest")
    if (not isinstance(idempotency_key, str) or not idempotency_key.strip()
            or len(idempotency_key) > 128):
        raise ValueError("idempotency_key must be 1-128 characters")
    if explicit is not True:
        raise ValueError("explicit_confirmation must be true")
    reason = data.get("reason", "explicit scene permanent delete")
    actor = data.get("actor", "author")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
        raise ValueError("reason must be 1-2000 characters")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("actor must be non-empty text")
    try:
        result = adapter.delete_scene_permanently(
            branch_uid, scene_uid, expected, digest, idempotency_key,
            explicit_confirmation=True, actor=actor, reason=reason)
    except SceneDeleteBlocked as exc:
        handler._send(409, {"ok": False,
                         "error": {"type": "SceneDeleteBlocked", "message": str(exc)},
                         "blockers": exc.blockers})
    else:
        handler._send(200, {"ok": True, "result": result})

def handle_summary_taint_clear_post(handler, adapter, data) -> None:
    # Trusted rebuild gate: clear requires the signed manifest
    # of accepted sources, a clean branch (no remaining
    # author-only Ledger rows, no ready/tombstoned summaries,
    # no active summary tasks) and compare-and-swap on
    # expected_version; otherwise fail closed.
    branch_uid = data.get("branch_uid")
    expected = data.get("expected_version")
    manifest_hash = data.get("expected_manifest_hash")
    actor = data.get("actor")
    reason = data.get("reason")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
        raise ValueError("expected_version must be a non-negative integer")
    if not isinstance(manifest_hash, str) or len(manifest_hash) != 64:
        raise ValueError("expected_manifest_hash must be a SHA-256 digest")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("actor is required")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason is required")
    result = adapter.clear_summary_taint_after_rebuild(
        branch_uid, expected, manifest_hash, actor, reason)
    handler._send(200, {"ok": True, "result": result,
                     "state_version": adapter.get_state_version(branch_uid)})

def handle_ledger_purge_author_only_post(handler, adapter, data) -> None:
    # Author-trusted physical purge of one author-only Ledger
    # row with atomic Summary taint. Dependency history blocks
    # the purge with structured blockers (HTTP 409); there is
    # no silent dependency cascade.
    branch_uid = data.get("branch_uid")
    record_uid = data.get("record_uid")
    expected = data.get("expected_version")
    expected_record_version = data.get("expected_record_version")
    actor = data.get("actor")
    reason = data.get("reason")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(record_uid, str) or not record_uid.strip():
        raise ValueError("record_uid is required")
    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
        raise ValueError("expected_version must be a non-negative integer")
    if (isinstance(expected_record_version, bool)
            or not isinstance(expected_record_version, int)
            or expected_record_version < 1):
        raise ValueError("expected_record_version must be a positive integer")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("actor is required")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason is required")
    try:
        result = adapter.purge_author_only_ledger_record(
            branch_uid, record_uid, expected, expected_record_version,
            actor, reason)
    except LedgerPurgeBlocked as exc:
        handler._send(409, {"ok": False,
                         "error": {"type": "LedgerPurgeBlocked", "message": str(exc)},
                         "blockers": exc.blockers})
    else:
        handler._send(200, {"ok": True, "result": result})

def handle_source_policy_post(handler, adapter, data) -> None:
    # Explicit author classification with compare-and-swap.
    # The core method records append-only audit history
    # (changed_by = actor, reason = author-supplied rationale).
    branch_uid = data.get("branch_uid")
    source_kind = data.get("source_kind")
    source_uid = data.get("source_uid")
    actor = data.get("actor")
    reason = data.get("reason")
    expected_revision = data.get("expected_revision")
    expected_source_hash = data.get("expected_source_hash")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(source_kind, str) or not source_kind.strip():
        raise ValueError("source_kind is required")
    if not isinstance(source_uid, str) or not source_uid.strip():
        raise ValueError("source_uid is required")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("actor is required")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason is required")
    if (isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0):
        raise ValueError("expected_revision must be a non-negative integer")
    if not isinstance(expected_source_hash, str) or len(expected_source_hash) != 64:
        raise ValueError("expected_source_hash must be a SHA-256 digest")
    result = adapter.set_source_policy(
        branch_uid, source_kind, source_uid,
        visibility=data.get("visibility"),
        epistemic_role=data.get("epistemic_role"),
        known_by=data.get("known_by", []),
        actor=actor,
        reason=reason,
        expected_revision=expected_revision,
        expected_source_hash=expected_source_hash)
    handler._send(200, {"ok": True, "policy": result})

def handle_event_actor_resolutions_post(handler, adapter, data) -> None:
    # Explicit, CAS-fenced author resolution for one ambiguous
    # Event actor ref; bound to the Event digest and recorded
    # in append-only event_actor_resolution_audit.
    branch_uid = data.get("branch_uid")
    event_uid = data.get("event_uid")
    actor_ref = data.get("actor_ref")
    entity_uid = data.get("entity_uid")
    reason = data.get("reason")
    actor = data.get("actor")
    expected = data.get("expected_version")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    for key, value in (("event_uid", event_uid), ("actor_ref", actor_ref),
                       ("entity_uid", entity_uid), ("reason", reason),
                       ("actor", actor)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(key + " is required")
    if len(reason) > 2000:
        raise ValueError("reason exceeds 2000 characters")
    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
        raise ValueError("expected_version must be a non-negative integer")
    result = adapter.set_event_actor_resolution(
        branch_uid, event_uid, actor_ref, entity_uid,
        reason=reason, actor=actor, expected_version=expected)
    handler._send(200, {"ok": True, "resolution": result,
                     "state_version": adapter.get_state_version(branch_uid)})

# ---- Memory queue runner / chapter synopsis dispatch (Stage 6.2) ----

def handle_memory_queue_status_get(handler, adapter, query) -> None:
    """Read-only memory queue status by task type and status."""
    branch_uid = (query.get("branch_uid") or [""])[0]
    task_type = (query.get("task_type") or [""])[0].strip() or None
    status_filter = (query.get("status") or [""])[0].strip() or None
    limit = handler._query_int(query, "limit", 50, 1, 500)
    if not branch_uid:
        raise ValueError("branch_uid is required")
    sql = "SELECT task_uid, task_type, target_type, target_uid, status, attempts, max_attempts, last_error, quarantine_reason, created_at, updated_at FROM memory_outbox WHERE branch_uid=?"
    params = [branch_uid]
    if task_type:
        sql += " AND task_type=?"
        params.append(task_type)
    if status_filter:
        sql += " AND status=?"
        params.append(status_filter)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    rows = adapter.db.query(sql, tuple(params))
    handler._send(200, {"ok": True, "tasks": rows})

def handle_memory_queue_runner_get(handler, adapter, query) -> None:
    """Get memory queue runner status (counts by task type/status)."""
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    # Count by task_type and status
    rows = adapter.db.query(
        "SELECT task_type, status, COUNT(*) as count FROM memory_outbox WHERE branch_uid=? GROUP BY task_type, status",
        (branch_uid,))
    counts = {}
    for row in rows:
        key = row["task_type"] + ":" + row["status"]
        counts[key] = row["count"]
    # Also get chapter synopsis dispatch settings
    dispatch = adapter.get_chapter_synopsis_dispatch()
    handler._send(200, {"ok": True, "counts": counts, "dispatch": dispatch,
                     "dispatch_available": False,
                     "worker_state": "not_connected"})

def handle_memory_queue_run_post(handler, adapter, data) -> None:
    """Reject the legacy fake-dispatch route until a real worker is connected.

    A lease is an ownership token, not a dispatch receipt. Creating a random
    lease here without invoking the claimed-task worker strands work until
    expiry and falsely reports success. Keep this endpoint non-mutating until
    the production dispatcher can claim, execute and finalize through the
    canonical Adapter worker protocol.
    """
    branch_uid = data.get("branch_uid")
    task_type = data.get("task_type", "generate_summary")
    batch = data.get("batch", 10)
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(task_type, str) or not task_type.strip():
        raise ValueError("task_type is required")
    if isinstance(batch, bool) or not isinstance(batch, int) or batch < 1 or batch > 100:
        raise ValueError("batch must be 1..100")
    handler._send(503, {
        "ok": False,
        "dispatch_available": False,
        "dispatched": 0,
        "task_type": task_type,
        "error": "No production worker is connected; queue state was not changed.",
    })

def handle_memory_queue_replay_post(handler, adapter, data) -> None:
    """Create a new replay generation through the canonical Adapter protocol."""
    branch_uid = data.get("branch_uid")
    task_uid = data.get("task_uid")
    reason = data.get("reason", "")
    actor = data.get("actor", "ui-replay")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(task_uid, str) or not task_uid.strip():
        raise ValueError("task_uid is required")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason is required")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("actor is required")
    # Never mutate a quarantined row directly here. The Adapter validates the
    # immutable input hash, current source snapshot and provider pin, preserves
    # the original terminal row, and creates a linked task generation.
    replay = adapter.replay_quarantined_memory_task(
        task_uid, actor=actor.strip())
    handler._send(201, {
        "ok": True,
        "task_uid": replay["task_uid"],
        "replay_of_task_uid": replay["replay_of_task_uid"],
        "status": replay["status"],
        "reason_recorded": False,
        "reason_note": "Replay reason is not yet persisted; schema audit field is pending.",
    })

def handle_memory_queue_cancel_post(handler, adapter, data) -> None:
    """Cancel a pending/leased/retry task."""
    branch_uid = data.get("branch_uid")
    task_uid = data.get("task_uid")
    reason = data.get("reason", "Cancelled via UI")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(task_uid, str) or not task_uid.strip():
        raise ValueError("task_uid is required")
    cur = adapter.db.exec(
        "UPDATE memory_outbox SET status='cancelled', lease_token=NULL, lease_expires_at=NULL, hard_deadline_at=NULL, heartbeat_at=NULL, last_error=?, cancelled_at=?, updated_at=? WHERE task_uid=? AND branch_uid=? AND status IN ('pending','retry_wait','leased')",
        (reason, int(time.time()), int(time.time()), task_uid, branch_uid))
    if cur.rowcount != 1:
        raise NotFoundError("cancellable task not found or branch mismatch")
    handler._send(200, {"ok": True, "task_uid": task_uid, "status": "cancelled"})
