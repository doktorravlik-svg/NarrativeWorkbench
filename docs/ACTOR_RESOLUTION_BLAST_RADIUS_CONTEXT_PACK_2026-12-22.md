# Actor Resolution, Blast Radius and Impact Context Pack

Date: 2026-12-22

## Actor resolution contract (planned; not yet runtime-enabled)

Actor disambiguation must never rewrite `events.actors`. The canonical event payload remains immutable. Store decisions in an append-only `event_actor_resolutions` projection with at least:

- `resolution_uid` primary key;
- `branch_uid`, `event_uid`, `actor_position`;
- `raw_value` (exact source value) and `target_entity_uid`;
- `action` (resolve/revoke/supersede), `expected_version`, `created_at`, and author/source provenance.

Required lookup index: `(branch_uid,event_uid,actor_position)`. The user-facing history may show only the latest effective resolution, but the audit table must retain every decision. Updates/deletes are prohibited by triggers. A new decision supersedes an old one; it does not mutate it.

Fork policy: capture the effective resolution rows in the immutable parent snapshot, remap event/entity UIDs through the same maps used for the event and entity fork, and materialize them with the child `branch_uid`. Parent and child subsequently evolve independently. A resolution is valid only when both the event and target entity belong to that branch and the target entity is active. Writes require an atomic branch `expected_version` compare-and-swap. No fuzzy match may auto-accept a candidate.

## Explainable Blast Radius

Base severity must use deterministic SQL-derived facts and expose them, not an opaque score:

- affected active Ledger records and Canon INIT cards;
- maximum dependency depth and whether traversal was truncated;
- cross-domain edges traversed;
- ambiguous/unresolved actor references;
- branch-local conflict indicators.

Suggested initial labels: Low (small bounded impact, no conflict), Medium (moderate breadth/depth or unresolved references), High (large/truncated impact or explicit conflict). Thresholds must be constants documented and tested; the response must include the exact counters and reasons that caused the label.

NetworkX is optional: install with `pip install 'novelforge[graph]'`. SQLite remains canonical. Use NetworkX only after SQL has selected a branch-scoped, lifecycle-filtered, bounded subgraph. Do not use all-simple-path enumeration on unbounded user graphs; it can grow exponentially. Basic severity must work without NetworkX.

## Impact Context Pack

`build_impact_context_pack()` should reuse the existing Context Builder's policy logic and output conventions. It is a filtered view, not a second context engine or database.

Before adding each candidate block, enforce:
- selected POV and participant visibility;
- ACL mode and `known_by` membership;
- explicit knowledge/reveal conditions for Secret, Knowledge and Clue;
- branch ownership and lifecycle-active state;
- accepted Canon only (never Draft or pending Proposal);
- token budget and deterministic priority ordering.

Fail closed on malformed ACL/knowledge metadata. Return included and dropped source IDs with machine-readable reasons, branch `state_version`, estimated token count, truncation details and source map. Tests must prove that a secret unavailable to the selected POV is absent from both serialized context and prompt text, including indirect graph paths.

## Verification gate

These are approved contracts, not claims of completed implementation. Runtime migration, APIs, UI, fork remapping and adversarial POV/ACL tests remain open until implemented and verified on the same HEAD. Do not mark this block complete based on documentation or schema presence alone.
