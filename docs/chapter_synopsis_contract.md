# Chapter Summary contract — 0.1.28

Deterministic scene-summary rollup remains outside memory_outbox. Its immutable manifest and ordered source lineage are archived separately.

The existing SQL task type generate_chapter_summary_rollup is reserved for the future asynchronous chapter_llm_synopsis operation. No second task type or schema migration is introduced. Provider dispatch remains disabled pending exact-HEAD integration verification of source-currentness, lease fencing, idempotency, quarantine and atomic result persistence.

The strict internal ChapterSynopsisResult uses mandatory msgspec. External Core/Adapter JSON Schema remains authoritative; semantic validation (branch, accepted source, ACL, manifest hash and lifecycle) is independent of structural decoding. No optional fallback decoder is supported.

Current decoder validates bounded bytes, required fields, unknown fields, strict types, nonempty text, SHA-256 manifest hash and generator/profile identity. It is wired to fenced completion, but not to provider dispatch. Existing deterministic archive contracts remain unchanged.

Historical SQL identifier may be renamed only during a justified future migration after checking persisted rows and compatibility.

## Commit B

Explicit enqueue and completion APIs exist; provider dispatch is not enabled by this change. Durable synopsis is the completed immutable outbox result, retrieved through get_current_chapter_llm_synopsis only while the manifest remains current. No dedicated projection table is introduced under schema freeze. Existing queue cancellation and lease APIs apply. Invalid result or mismatched model/profile/hash is quarantined; stale sources are cancelled. CI and concurrency verification are required before production activation.

## Commit C — integration and fencing hardening

The completion boundary verifies the stored input payload hash and bounded snapshot before rebuilding live sources. Invalid typed output and mismatched result identity are quarantined; expired or replaced leases raise VersionConflict. Successful completion stores canonical JSON and SHA-256 together in the fenced transaction. Completed historical results remain durable but are not returned as current when the source manifest changes.

Regression coverage exercises real two-scene enqueue, idempotency, single-scene rejection and rollback, strict decoding and identity mismatch, stale source cancellation, two SQLite connections, duplicate completion, and stale completed-result visibility. CI must pass on the exact revision before provider dispatch is enabled. No local execution is claimed.


## Observer opt-in integration (0.1.28)

Runtime exposes explicit observer lifecycle and claimed-task execution hooks. The observer is disabled by default and does not start a worker. Successful provider hot-swaps notify the observer without modifying already claimed task pins. Worker telemetry is non-authoritative: observer errors must not alter completion, retry, quarantine or lease fencing.

An active deterministic fallback can explicitly call persist_observer_fallback_rollup(branch_uid, chapter_uid, expected_version, summary_kind). This delegates to the existing Adapter transaction and returns its native created/reused/reused_scene result. It does not enqueue or cancel Synopsis work, nor does it convert the deterministic archive into an LLM synopsis. Existing pending or leased work must be reconciled through authoritative queue APIs separately. Do not enable automatic dispatcher switching until cancellation and concurrent source-edit integration are tested.

Observer persistence uses existing meta key observer_baseline; no DDL migration or external ML dependency. Raw model output is used only transiently for bounded repetition detection and is not stored by the observer. Explicit shutdown must call close_runtime_observer while the database remains accessible.

### Atomic deterministic pair reconciliation

`reconcile_chapter_scene_summary_rollups(branch_uid, chapter_uid, expected_version)` explicitly reconciles `one_line` and `detailed` in one Adapter write transaction. It returns native per-kind results; missing source material is a waiting result, while integrity/version errors roll back both. It does not call a provider, cancel leased work, dispatch tasks, or increment branch version. This API is separate from the Observer gate and must not be interpreted as automatic fallback.
