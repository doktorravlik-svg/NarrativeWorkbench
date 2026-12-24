# Schema 0.2.0 design gate: branch-local scene lifecycle and ordering

Status: proposed; no executable migration, no version bump, no production behavior change.

## Verified 0.1.28 baseline

- writing_scenes owns shared chapter_uid, order_index and scene_number, with unique chapter/order and chapter/number indexes.
- writing_object_state already has branch-scoped lifecycle_state (active, inactive, tombstoned), status, accepted_draft_uid and metadata. This is not equivalent to branch-local placement or a complete archive/restore/delete contract.
- writing_audit has a closed action CHECK, append-only triggers and owner validation. The latest inspected migration includes candidate_created, patch_created, reviewed, rejected, accepted, fork_baseline, scene_split, scene_merge, chapter_moved and scene_moved.
- Existing migrations rebuild writing_audit transactionally, restore indexes/triggers and run foreign_key_check.
- Physical order and existing move semantics remain authoritative in 0.1.28.

## Decisions required before implementation

1. Archive semantics: distinguish manuscript visibility, object lifecycle, editorial status and retained accepted content. Define whether archived scenes participate in rollup, continuity, search, export, and fork.
2. Restore semantics: original branch-local position versus explicit destination; conflict policy when neighbors have changed; idempotency and expected version.
3. Delete semantics: reversible soft delete versus permanent purge. Permanent purge must have explicit retention/impact policy and must not erase immutable audit or referenced lineage.
4. Branch-local placement: evaluate a dedicated writing_scene_placements table (branch_uid, scene_uid, chapter_uid, sort_key, visibility_state, revision) rather than overloading generic writing_object_state. This is a proposal, not an approved table. Define inherited rows, fork materialization, merge conflict handling, uniqueness and stable tie-breakers.
5. Audit vocabulary: evaluate a seeded writing_audit_actions registry referenced by writing_audit.action, with explicit supported actions and immutable registry policy. Do not silently permit arbitrary action names. Preserve all historical rows and action meaning. Alternatively retain closed CHECK if registry adds no benefit.
6. Old-client behavior: 0.1.28 readers/writers must fail closed or operate only on a compatible read-only view; do not silently write shared order after branch-local cutover.
7. Fractional keys: Base62 ASCII, SQLite BINARY, branch/chapter scope, uniqueness, validation and deterministic tie-breaker. ordering.py is a prototype, not a persistence contract.

## Proposed migration sequence (not executable SQL)

A. Preflight: schema version, integrity_check, foreign_key_check, duplicate order/number, orphan states, malformed metadata, branch/story ownership, existing tombstones and conflicting inherited placement.
B. Backup and record schema/data counts, hashes and audit high-water mark.
C. Create candidate tables/indexes/triggers in one migration transaction. Keep old columns untouched.
D. Backfill deterministic placement for every visible branch/scene according to approved fork inheritance. Preserve original physical order and generate keys in stable (order_index, scene_uid) order.
E. Backfill audit action registry from exact historical CHECK values; verify all audit rows resolve. Rebuild audit only if needed, preserving columns, row count, immutable triggers, owner checks and indexes.
F. Run parity checks: per-branch ordered scene lists, accepted pointers, lifecycle, chapter rollup source order, queue state, audit row counts/hashes, foreign_key_check, integrity_check.
G. Enable read path behind explicit compatibility gate. No dual-write without atomicity and rollback tests.
H. Cutover only after fork, merge, archive, restore, delete, reorder, cross-chapter move and concurrent lease cancellation matrices pass.
I. Rollback before cutover by transaction rollback; after cutover restore tested backup rather than lossy downgrade. Reject old clients that cannot understand 0.2.0.

## Transaction contract for future lifecycle API

Within one BEGIN IMMEDIATE transaction:
- check branch ownership, expected version, current placement/lifecycle and impact preconditions;
- update branch-local placement/visibility;
- append exact audit action with before/after hashes;
- cancel pending/retry_wait/leased chapter Summary and Synopsis work with lease fencing;
- mark affected projections stale or schedule deterministic rebuild according to source contract;
- commit once; provider calls must occur outside transaction.
On any failure rollback all changes, including queue cancellation and audit.

## Required test matrix

- 0.1.28 -> 0.2.0 populated migration, empty DB, repeated open, unsupported downgrade.
- Fault injection at every migration step; exact rollback of data, indexes, triggers and schema version.
- Fork before/after archive, restore and move; parent/child isolation.
- Cross-branch move conflicts, duplicate keys, stale expected version, destination mismatch, rollback.
- Leased Synopsis/Summary cancellation, late heartbeat and completion rejection; no stale projection write.
- Immutable audit update/delete rejection and historical action preservation.
- BINARY ordering parity, duplicate rejection, hot-gap diagnostics and rebalance policy (if later justified).
- WAL recovery and continuity no-op are independent 0.1.28 gates and must not be claimed complete by this design.

## Current status

Design only. No schema 0.2.0 migration has been applied. Scene Archive/Restore/Delete remains blocked pending explicit semantics and review. The queue and ordering test work can continue on 0.1.28.
