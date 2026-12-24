# Scene Permanent Delete Contract v1

Status: proposed branch-local contract. Physical purge remains disabled.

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

No operation may physically delete shared rows or immutable history. No schema migration or purge is authorized by this document alone. A separate migration review and explicit approval are required before enabling the command.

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
