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
