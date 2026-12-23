# Chapter Summary Rollup — Adapter 0.1.27

Status: **read-only snapshot implemented; deterministic persistence and optional synopsis not implemented**.

## Existing behavior

`build_chapter_scene_summary_rollup_manifest()` reads a consistent SQLite snapshot. Every visible scene must have an active accepted Draft and a ready Summary Projection matching its Draft UID and content hash. The builder records ordered scene identities, Draft and Projection identities/hashes, summary kind and branch state version. It returns bounded source text and a canonical manifest hash. Missing sources fail closed. A one-scene chapter returns `reuse_scene_projection`; it does not enqueue, infer or create a chapter Projection.

`validate_chapter_scene_summary_rollup_manifest()` rebuilds and compares the full snapshot. Its public implementation opens its own transaction. A future atomic writer must call the private snapshot builder inside its existing write transaction rather than nesting the public transaction wrapper.

The existing multi-scene mode name `scene_summary_rollup` is a read-only compatibility label. Both current modes have `model_call_required=false` and `chapter_projection_created=false`.

## Decision: deterministic rollup first

| Execution | Input | Inference | Persistence |
|---|---|---|---|
| reuse_scene_projection | one fresh scene Projection | none | none |
| deterministic_rollup | all fresh scene Projections in order | none | optional cache, not implemented |
| llm_synopsis | immutable rollup manifest and bounded source | explicit only | separate derived projection, not implemented |

Deterministic concatenation is not a replacement for scene boundaries or a license to flatten the entire book into prompt context. Preserve ordered sections, source references and actor-specific access rules. Do not aggregate restricted L4 knowledge into a shared chapter context.

The proposed 2000 preferred and 4000 maximum memory-token values are **experimental**, not validated thresholds or current runtime configuration. Measure with the actual provider tokenizer; do not estimate tokens from characters and do not silently truncate. If over budget, return an explicit overflow status and select relevant scene sections at context assembly. Never invoke an LLM automatically merely because the budget is exceeded.

## Readiness barrier

1. Resolve chapter ownership and lifecycle.
2. Resolve ordered visible scene membership.
3. Verify each accepted Draft pointer, status and content hash.
4. Verify a ready scene Projection matching that exact Draft.
5. If any source is absent/stale, report waiting for sources; do not produce a partial aggregate or infer.
6. Revalidate the full manifest in the same transaction as any future persisted aggregate.
7. Debounce may reduce repeated work but is not a readiness guarantee.

Current public builder raises `VersionConflict` for missing or stale sources rather than returning a structured waiting status. Do not document the latter as shipped API.

## Durable storage design — pending

Do not overload `memory_summaries.source_draft_uid` with a synthetic Draft. Existing scene summaries require a real Draft. A future aggregate representation must distinguish:

- scene projection: non-null accepted Draft UID and content hash;
- chapter rollup: null single Draft UID, immutable manifest hash and ordered relational source links;
- literary synopsis: separate projection kind with provider/profile/generator provenance.

Persist both a canonical manifest for audit and relational source links for integrity. Pin branch, chapter, source position, scene UID, Draft UID/hash, child Projection UID/hash and kind. Use foreign keys where lifecycle retention permits; define deletion/retention semantics explicitly before migration. A manifest hash is an integrity identity, not a substitute for access control.

The reserved `generate_chapter_summary_rollup` outbox type in 0.1.27 is not a working feature. Do not edit the applied migration retroactively. Before implementing a separate `generate_chapter_synopsis` type, audit existing rows, trigger constraints, replay behavior and migration compatibility. No dispatch until enqueue, claim, provider pinning, cancellation, revalidation and atomic completion are implemented together.

## Future atomic persistence

- Build/revalidate under a write transaction; check expected branch version.
- Insert aggregate and ordered lineage in the same transaction.
- A stale source or branch version rolls back all writes.
- No Draft creation, acceptance or Canon promotion.
- One-scene reuse performs no chapter projection write.
- Inference, if explicitly requested, runs outside SQLite; completion revalidates every source and lease before atomic projection/task completion.

## Verification gates

- Existing read-only deterministic snapshot and tamper/staleness/order tests.
- Missing source, foreign branch, inactive chapter and accepted Draft replacement.
- One-scene zero-inference and zero-chapter-write.
- Cross-branch isolation and L4 fail-closed access at context assembly.
- Atomic rollback, duplicate/racing writes and crash recovery before enabling persistence.
- Explicit synopsis only; strict provider pin, stale lease fencing and no implicit inference on overflow.
- Exact-HEAD CI, compatibility and contract smoke must pass before marking any implementation complete.

## Explicit non-goals

No second canonical DB, no mandatory Redis/Celery, no speculative structural archive/delete/restore API, no automatic Canon promotion, and no enabled aggregate worker in this block.

## Readiness facade — implemented

`inspect_chapter_scene_summary_rollup(branch_uid, chapter_uid, expected_version, summary_kind="detailed")` wraps the existing read-only snapshot builder. On success it returns `status=ready` and the unchanged snapshot. On expected missing source material it returns `status=waiting_for_sources`, a machine-readable reason (`scene_not_accepted`, `accepted_draft_not_ready`, `scene_summary_not_ready`, or `no_visible_scenes`), the relevant scene UID when available, and `snapshot=null`. No partial prose or manifest is returned. Stale branch version, invalid chapter, malformed input, hash integrity failures and storage failures are not converted into readiness. The existing builder still raises a VersionConflict subclass for readiness failures. This is a Python facade, not a new HTTP endpoint. Token overflow remains unimplemented until an authoritative tokenizer contract is available.

## Implementation status (2026-12-24)

0.1.27 implements readiness and manifest revalidation only. The reserved outbox task shape is not an enabled worker path. Persistent archive, ordered relational lineage, atomic completion, token-aware overflow and optional synopsis remain open. Exact-current lookup must rebuild live sources and never fall back to historical aggregates. Single-scene chapters reuse the Scene Summary Projection. Release readiness requires exact-HEAD CI.
