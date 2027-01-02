# Knowledge ACL, Reveal Conditions and Temporal Diagnostics — Audit

Date: 2026-12-22  
Branch: `work/novelforge-output-contract-e1-e8`

## Scope

This is a source-level audit of the current Adapter implementation. It distinguishes persisted metadata from enforced policy. It does not claim runtime validation on every provider/export surface.

## Knowledge visibility: verified behavior

### Direct context construction

`ContextMixin.build_context()` reads active Ledger rows and passes only `rec_type` and `known_by` to `KnowledgeAccessController.can_inject()` and `can_narrate()`. It does not pass `reveal_condition`. In limited POV mode, a Secret/Knowledge/Clue is included only when the selected POV UID is in `known_by`. If hidden knowledge exists, the current summary layer is suppressed wholesale because summaries have no per-fact ACL metadata.

### Narrative search

`SearchMixin.search_narrative()` re-reads Ledger rows for FTS hits and applies `can_inject()` and `can_narrate()`. This enforces the same `known_by`/POV rule for direct Ledger search hits. It does not evaluate `reveal_condition`.

### Omniscient mode

The ACL explicitly allows omniscient mode to bypass the `known_by` test. This is an author-selected mode, not a limited-POV security guarantee. Do not use omniscient mode when the output must be constrained to character knowledge.

### Reveal condition

The Validator requires a non-empty `reveal_condition` for `secret` records. Ledger persists the value. Neither `build_context()` nor `search_narrative()` passes it to an evaluator. Therefore its current meaning is descriptive metadata only; it does not gate disclosure.

## Temporal diagnostics: verified boundary

The continuity subsystem provides read-only projections of author-declared character-location changes and event links, including scene/book/chapter provenance and story-time anchors. These projections do not establish a global chronology across books and do not constitute a general temporal contradiction detector. No stable public diagnostic contract for arbitrary temporal conflicts was confirmed in this audit.

## Required implementation contract before claiming completion

1. Define a versioned, machine-readable reveal-condition grammar. Avoid interpreting free-form natural language as executable policy.
2. Define evaluation inputs and missing-data behavior. Unknown operator, malformed expression, unavailable event/time/state, or ambiguous actor must deny disclosure (fail closed).
3. Evaluate the same policy in direct context, writing context, search, impact-context packs, summaries, exports and any future retrieval path before serialization.
4. Treat omniscient bypass as explicit and visible in diagnostics; never silently downgrade limited mode to omniscient.
5. Define temporal conflict classes and a stable diagnostic schema before implementation: incomparable clocks, explicit ordering contradiction, overlapping intervals, impossible location transition, and unresolved/unknown time must remain distinct.
6. Keep all evaluation branch-local and provenance-bearing. A derived diagnostic must not mutate Canon or Ledger.
7. Add adversarial tests for direct and indirect disclosure, stale branch versions, branch forks, summaries, search snippets, and malformed/missing reveal conditions.

## Current status

- Implemented: limited-POV `known_by` filtering in direct context and narrative search.
- Implemented: validation and persistence of a non-empty Secret `reveal_condition`.
- Not implemented: reveal-condition evaluation.
- Implemented: read-only declared location/event timeline projections.
- Not verified/implemented: general temporal conflict detection and indirect-secret reachability enforcement.
