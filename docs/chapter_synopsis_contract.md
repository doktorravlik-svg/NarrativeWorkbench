# Chapter Summary contract — 0.1.28

Deterministic scene-summary rollup remains outside memory_outbox. Its immutable manifest and ordered source lineage are archived separately.

The existing SQL task type generate_chapter_summary_rollup is reserved for the future asynchronous chapter_llm_synopsis operation. No second task type or schema migration is introduced. The worker remains disabled until source-currentness, lease fencing, idempotency, quarantine and atomic result persistence are implemented and tested.

The strict internal ChapterSynopsisResult uses mandatory msgspec. External Core/Adapter JSON Schema remains authoritative; semantic validation (branch, accepted source, ACL, manifest hash and lifecycle) is independent of structural decoding. No optional fallback decoder is supported.

Current decoder validates bounded bytes, required fields, unknown fields, strict types, nonempty text, SHA-256 manifest hash and generator/profile identity. It is not wired to completion or provider calls. Existing deterministic archive contracts remain unchanged.

Historical SQL identifier may be renamed only during a justified future migration after checking persisted rows and compatibility.
