# Schema 0.2.0 — branch-local scene placements

**Status (25.12.2026):** migration is registered in the ordered Adapter schema chain and version metadata is 0.2.0 / 0.2.0.0-rc1 in the working branch. This is a release candidate; the CI run for the activation commit must pass before it is treated as verified. The previous integration baseline is run #51804220553 (Adapter and Windows jobs passed, including the explicit placement migration and cross-surface tests).

## 0.1.28 compatibility boundary

Schema 0.1.28 stores chapter_uid, order_index and scene_number on story-shared writing_scenes. When sibling branches existed, a legacy move/split/merge could mutate the same physical order for more than one branch. The migration does not invent branch-specific historical intent: ambiguous legacy audit provenance fails closed. NULL/unknown actors in historical audit rows are treated as unknown provenance, not ignored.

## 0.2.0 placement contract

writing_scene_placements is branch-local and keyed by (branch_uid, scene_uid). It stores chapter_uid, a variable-length Base62 sort_key using SQLite BINARY ordering, visibility_state and updated_at. Sort keys are validated, length-bounded (2–256), and unique per branch/chapter. Foreign keys use RESTRICT. Owner guards require scene, destination chapter and branch to belong to the same story. Placement identity is immutable.

Lifecycle synchronization triggers mirror scene writing_object_state inserts/updates into placement visibility. Fork snapshots copy the exact parent placement rows when available; pre-0.2.0 branch histories are backfilled deterministically per story branch using legacy order_index, scene_uid. Missing optional state rows use the physical scene baseline; orphan or foreign owners fail closed.

The old 10-character fixed-width staging format is converted transactionally to the variable-length fractional Base62 contract. Existing local order is preserved; missing branch/scene pairs are recovered without silently overwriting previously materialized local order. Interrupted conversion and rollback are covered with FK enforcement, indexes and triggers enabled.

## Ordered migration and verification

The Adapter 0.2.0 step runs after 0.1.28 in the same ordered migration transaction. _ensure_schema() writes the new schema_version marker inside that transaction, after structural and rollup checks. Direct calls to _migrate() retain historical marker ownership and do not write the marker unless called through initialization. Current-version reopen still runs full structural verification.

The verifier checks canonical table layout and DDL, key constraints, foreign keys, unique indexes, owner/identity/lifecycle triggers, exact placement cardinality and branch/story ownership, visibility/state parity and PRAGMA foreign_key_check. Missing or drifted projection data fails closed; migration reruns must be idempotent.

## Runtime contract

Hierarchy, timeline, context/neighbor windows, continuity traversal, archive preview/apply, Summary source manifests, compile/export and manuscript statistics read branch-local coordinates after the projection exists. Scene create/split/merge/archive/restore, same-chapter reorder and cross-chapter move update placements transactionally; legacy shared writing_scenes.order_index is not renumbered to simulate a branch-local move.

Permanent physical deletion remains disabled: preview is read-only and explicitly reports incomplete inventory/blockers. This migration does not claim a permanent-delete retention contract or chapter-level archive cascade; those remain separate lifecycle work. The closed writing_audit.action vocabulary is retained, with explicit actor=branch-local:<actor> provenance markers rather than arbitrary action strings.

## Regression coverage

- Populated 0.1.28 root/fork upgrade and idempotent reopen.
- Fail-closed legacy audit preflight, including NULL actor in a historical nullable audit schema.
- Backfill with optional missing branch state, foreign/orphan owner rejection and exact structural verification.
- Fixed-width conversion rollback/retry with FKs, index and trigger.
- Lifecycle trigger synchronization, immutable identity/owner guards and savepoint rollback.
- Parent/fork order isolation, nested-fork inheritance, Summary manifest order, Author Notes Audit scope and read-only behavior, Compile/Markdown Export ordering.

The exact activation commit still requires its own CI result. Do not treat the 0.2.0 release candidate as verified until both Adapter and Windows cross-process jobs pass.
