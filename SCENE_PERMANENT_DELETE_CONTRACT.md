# Scene Permanent Delete Contract v1

Status: implemented branch-local scene permanent-delete contract (introduced in Schema 0.2.10 and carried forward in 0.2.11).

## Scope

Archive and restore change only branch-local lifecycle. Permanent delete is a distinct, irreversible command and must not be inferred from archive. Story-shared hierarchy, accepted drafts, canon, lineage and immutable audit are not cascade-delete targets.

## Request

- branch_uid, scene_uid
- expected_version: nonnegative integer, never boolean
- preview_digest: digest returned by the latest complete impact preview
- idempotency_key: stable client-generated operation identifier
- explicit_confirmation: true

## Transaction

1. Begin writer transaction; validate branch ownership and scene membership.
2. Recompute complete dependency inventory and canonical preview digest.
3. Compare expected version and digest; reject stale or incomplete inventory.
4. Reject protected/shared dependencies and unresolved references.
5. Cancel eligible scene tasks and invalidate active leases atomically.
6. Apply branch-local deletion only after placement schema supports it.
7. Record immutable operation receipt and increment branch version once.
8. Commit; on any failure roll back all mutations.

## Outcomes

- completed: durable receipt, replayable by idempotency key
- conflict: stale version, digest or changed dependencies
- blocked: protected references, shared hierarchy or incomplete inventory
- invalid: malformed request or missing confirmation

No operation may physically delete shared rows or immutable history. This contract authorizes only the branch-local scene purge described below; author-only Ledger purge is a separate operation with its own preview and blocker contract.

## Acceptance gates

- branch isolation and foreign-story rejection
- stale preview and version rejection
- concurrent archive/restore/move/delete fencing
- pending/retry/leased cancellation; terminal task preservation
- stale heartbeat/completion rejection
- failure injection at every transaction boundary
- idempotent retry after ambiguous response
- complete dependency inventory and audit preservation
- WAL crash/reopen matrix before destructive enablement


## Implemented in Schema 0.2.10 and retained in 0.2.11 — 2026-12-29

The contract is enforced by `Adapter.delete_scene_permanently(...)` and `POST /api/writing/permanent-delete`; the preview (`preview_scene_permanent_delete`, `GET /api/writing/permanent-delete-preview`) returns `inventory_complete: True`, the full reference inventory and deterministic `blockers`:

- `delete_scene_permanently(branch_uid, scene_uid, expected_version, preview_digest, idempotency_key, *, explicit_confirmation=True, actor="author", reason="explicit scene permanent delete")`; HTTP requires `explicit_confirmation: true` and returns 400 for malformed requests.
- Blockers (fail closed with `SceneDeleteBlocked` / HTTP 409 plus the `blockers` list): `immutable_drafts`, `agent_reports`, `canon_proposals`, `writing_audit`, `chapter_rollup_sources`, `shared_scene_branches` (placement/state in another branch), `ledger_references`, `init_card_references`. Protected rows are never deleted.
- Eligible deletion physically removes the scene row and its mutable branch-local artifacts in one write transaction: pending/retry/leased scene tasks are cancelled (terminal tasks preserved), scene `memory_summaries` + lineage, scene outline/structure and note/beat source policies, notes, beats, branch placement, branch object state and the `writing_scenes` row; `PRAGMA foreign_key_check` is re-run before commit.
- Every success writes an append-only `scene_delete_receipts` row (`expected_version`, `resulting_version`, `preview_digest`, `actor`, `reason`, deletion counts) keyed by `(branch_uid, idempotency_key)`; replaying the same key returns the stored receipt with `replayed: true` (HTTP 200) without mutation, reusing the key for another scene is 409 `VersionConflict`.
- Story-shared hierarchy, immutable drafts/audit/canon and cross-branch references remain non-deletable; the WAL crash/reopen matrix for this path is tracked in Plan.md.
