# Durable Chapter Summary Rollup — 0.1.27 implementation contract

Status: implementation specification; **not a worker feature and not enabled**.

## Why this is a separate task type

Adapter 0.1.26 `generate_summary` is a single accepted-Draft task. Its identity, SQL checks, inference result and completion validator all require one `source_draft_uid` and one `source_draft_hash`. A chapter rollup over multiple scene Summary Projections is a different source contract. It must not be routed through `generate_summary` by filling those fields with a synthetic value or by pretending the chapter has one accepted Draft.

The current ephemeral rollup manifest builder and validator remain read-only primitives. They do not create a task, call a model, or persist a Chapter Projection.

## Task contract

Introduce a distinct task type, tentatively `generate_chapter_summary_rollup`, in schema 0.1.27. The task is valid only for a chapter with at least two visible active scenes, each having:
- a current accepted scene Draft pointer;
- a ready scene Summary Projection of the requested kind;
- a Projection whose source Draft UID and source content hash match that accepted Draft;
- internally consistent persisted and recomputed content hashes.

One-scene chapters must continue to reuse the scene Projection and must not enqueue work, call inference, or create a chapter Projection.

## Immutable input payload

Persist the complete version-2 scene-summary rollup snapshot in `memory_outbox.input_payload` in the same transaction as task insertion. Required fields:
- `manifest`, `manifest_hash`, `source_content`, `mode`;
- `model_call_required=true` only for a multi-scene model-generated chapter summary;
- `chapter_projection_created=false` at enqueue time;
- pinned `summary_kind`, `profile_id`, and `profile_version`.

The manifest must pin branch UID and state version, chapter UID, ordered scene identities, accepted Draft UIDs and hashes, Projection UIDs and hashes, Projection source Draft UIDs and hashes, and summary kind. Canonical JSON hashing uses the existing stable UTF-8 / sorted-key encoding. Enforce the existing input byte and JSON-depth bounds before insert.

Do not duplicate source prose in multiple payload fields. Keep the exact bounded inference source and manifest as the immutable task input; derive identity columns from that validated payload.

## Schema and migration

A new migration is required because 0.1.26 rebuilds `memory_outbox` with a closed `task_type` CHECK and a closed Candidate-vs-Summary source-shape CHECK. Do not edit the 0.1.26 migration in place.

The 0.1.27 migration must:
1. Rebuild `memory_outbox` transactionally, preserving every existing column and row, replay lineage, provider pins, status, attempts, lease timestamps/tokens, result data, and retention timestamps.
2. Add the new task type and its explicit SQL source-shape rule. The new type has NULL message/swipe/revision and NULL single-Draft UID/hash fields; its chapter target and immutable manifest are authoritative.
3. Preserve existing Candidate and single-Draft Summary constraints and status-transition/terminal-immutability triggers.
4. Recreate all indexes and triggers, run `PRAGMA foreign_key_check`, and fail the migration atomically on any violation.
5. Update `SCHEMA_VERSION`, migration dispatch, schema/contract metadata, compatibility checks and package release metadata consistently.

## Enqueue, claim and completion

- Enqueue runs in one `BEGIN IMMEDIATE` transaction: verify expected branch version, chapter ownership/lifecycle, rebuild the complete current manifest, validate exact source set and size, pin provider identity, calculate idempotency from the full manifest identity, and insert the immutable payload.
- Claim validates the task envelope and source manifest against live rows before leasing. A stale task is cancelled and lease fields are cleared; it is never sent to inference.
- Provider inference runs outside SQLite transactions. It receives only the immutable bounded payload and strict provider pin.
- Completion starts a write transaction and verifies task type/schema, current lease token, lease and hard deadline, branch UID/version, chapter lifecycle, complete active scene membership/order, each accepted Draft pointer/status/hash, and every ready Projection UID/hash/source UID/source hash/kind. Recompute hashes from stored text.
- On any mismatch, cancel/fence the task and clear all lease fields without writing a Projection. A late worker cannot complete a cancelled or superseded lease.
- On success, write the Chapter Summary Projection and transition the outbox row to completed in the **same transaction**. Roll back both on any error.
- Generated summary is a projection only. It never creates or accepts a Draft, never promotes Canon, and never modifies scene prose.

## Required regression gates

1. Populated 0.1.26 → 0.1.27 migration preserves Candidate, single-Draft Summary, replay, leased, retry, quarantined and completed rows.
2. Fresh schema and historical migration paths produce identical required constraints/indexes/triggers.
3. Enqueue rejects missing/stale scene Projection, changed scene order/membership, foreign-branch objects, inactive chapter, malformed manifest, oversized input and wrong expected version.
4. Idempotency is stable for the exact same manifest and changes when any source identity/hash/order/kind changes.
5. Claim rejects a stale manifest before provider invocation.
6. Completion rejects stale branch version, accepted Draft replacement, scene reorder/add/remove/tombstone, Projection replacement/status/source change, wrong lease, expired lease and expired hard deadline.
7. Injected Projection insert failure rolls back task completion; injected task completion failure rolls back Projection insertion.
8. Two workers racing one lease yield exactly one completion.
9. A late completion after lifecycle invalidation cannot write a Projection.
10. One-scene reuse has zero inference, zero outbox insertion and zero Chapter Projection writes.
11. Full Adapter regression, compatibility checker, contract smoke, Windows cross-process tests and UI E2E pass on the exact final code HEAD.

## Explicit non-goals

- Do not add speculative standalone archive/delete/restore APIs for structural scenes or chapters.
- Do not enqueue automatic chapter rollups on every scene acceptance until the explicit scheduling policy and duplicate/stale cancellation behavior are implemented and tested.
- Do not enable worker dispatch until schema, enqueue, claim, inference, completion and all regression gates land together.
- Do not create a second canonical database or a parallel queue.
