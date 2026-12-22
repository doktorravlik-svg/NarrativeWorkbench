# Cross-domain Impact Graph — 2026-12-22

## Purpose

Provide one read-only impact projection across existing, explicit NarrativeWorkbench relationships without creating a second graph store or changing Canon. The graph is a derived view over the existing SQLite Adapter tables.

## Contract

- Adapter: `preview_cross_domain_impact(branch_uid, record_uid, expected_version, limit=100)`.
- HTTP: `GET /api/impact/cross-domain?branch_uid=...&record_uid=...&expected_version=...&limit=...`.
- The target must be an active Ledger record owned by the requested branch.
- The supplied branch `state_version` is checked before reading and again after all graph reads. A concurrent mutation rejects the preview with `VersionConflict`; callers must refresh.
- `limit` is an integer from 1 through 500. Returned record/node collections are bounded and truncation is explicit.
- The endpoint is read-only. It creates no edges, audit rows, proposals or mutations and does not call a model.

## Included relationship types

1. Directed `record_deps`: existing prerequisite ancestors and affected-dependent descendants. This layer retains the established cycle-safe, same-branch semantics and remains separately labelled.
2. Ledger → Entity: explicit `ledger.entity_uid`.
3. Ledger → Event: explicit `ledger.ref_event_uid`.
4. Shared references: other active same-branch Ledger records with the same explicit Entity or Event reference.
5. Event → Entity: `events.actors` resolves only by exact Entity UID or exact `normalized_name` within the same branch. A unique exact match is resolved; multiple matches are ambiguous; no match is unresolved. No fuzzy matching or substring inference.
6. Entity → INIT Canon: active `init_cards` whose `entity_id` exactly equals the resolved entity UID or normalized name.
7. Indirect records: one-hop Event → uniquely resolved actor Entity → active Ledger records.

## Stale and unknown references

Unknown, cross-branch and inactive Entity/Event references are returned as diagnostics and are not traversed into another branch. Malformed actor JSON, invalid actor entries, ambiguous names and unresolved names are also reported. These diagnostics do not become guessed graph edges.

## Explicit exclusions

- `ledger.links` is free-text/JSON metadata, not a dependency graph.
- Pending/approved Canon Proposals are workflow records, not accepted Canon.
- Character Arc, scene notes and arbitrary prose mentions are not graph edges.
- No DB triggers or schema migration are introduced by this feature. Legacy cross-branch fixtures remain readable and are handled fail-closed by the projection.
- The endpoint does not apply changes, invalidate records, or change Accepted Manuscript / Canon.

## Verification status

Backend implementation and focused Adapter regressions were added at code HEAD `13cbfb8a0d31732c60b39495d555f99e296fc1c4`. Exact-head Adapter CI run `50946695492` and Visual E2E run `50946695430` were running when this document was authored. Local Windows/provider testing is not claimed.

Implemented after the initial backend pass: HTTP route tests, localized Checks UI, eight-locale strings and Help translations. Still required: populated Playwright interaction coverage and completed exact-head CI.

## UI behavior

The Checks panel reuses the Ledger record UID input from the narrower dependency preview. It fetches the current branch version, requests the cross-domain projection, and discards results if navigation context changes while the request is in flight. Server-derived values are escaped before insertion. The UI displays Entity/Event/INIT nodes, direct and indirect records, dependency counts, actor resolution and stale/unknown reference diagnostics. It does not expose mutation actions.


### Follow-up refinement

The Checks disclosure owns a separate target UID input, so it can be used without expanding the record_deps accordion. It renders both prerequisite/dependent records and displays a localized warning whenever any bounded collection (including actor resolution) is truncated. The backend includes `truncated.actor_resolution`. These refinements are in HEAD `6cd6721`; exact-head CI is pending.


## Exact-head verification — 2026-12-22

- Adapter CI: `50948542928` — PASS.
- Visual E2E: `50948543012` — PASS, including the populated Cross-domain Impact Graph browser scenario.
- Verified code HEAD: `693eb4e526b6932791028cae16e2ef92cb9a44a2`.
- The browser scenario uses a temporary real SQLite Adapter and deterministic fixture data, opens the Checks disclosure, runs the preview and asserts rendered Entity/Event/INIT nodes, direct/indirect Ledger records, prerequisite dependencies, actor resolution and stale-reference diagnostics.
- Local Windows and live LM Studio/KoboldCPP provider smoke tests are not covered by these GitHub workflows and remain open.


## Populated-project query scaling refinement

The actor traversal now resolves actor Entity rows in bounded batches and then fetches
matching active Ledger rows and INIT cards in bounded batches (maximum 400 lookup
keys per query). This removes the former three-query-per-actor pattern while retaining
exact UID/normalized-name matching and the existing ambiguous/unresolved behavior.
The regression fixture contains 40 actors and checks complete resolution, indirect
Ledger coverage and a deterministic SQL query-count ceiling. This is a query-count
contract, not a wall-clock benchmark; it avoids flaky timing assertions.

Exact-head Adapter CI and Visual E2E are pending for this refinement. No large
production-project benchmark or Windows/provider smoke test is claimed.


## SQLite consistency and populated-project hardening (Adapter 0.1.22)

- Added migration `0.1.22` with branch-leading composite indexes:
  - `entities(branch_uid, normalized_name, entity_uid)`
  - `ledger(branch_uid, lifecycle_state, entity_uid, record_uid)`
  - `ledger(branch_uid, lifecycle_state, ref_event_uid, record_uid)`
  - `init_cards(branch_uid, lifecycle_state, entity_id, card_uid)`
  - reverse dependency lookup `record_deps(child_record_uid, parent_record_uid)`; the primary key already covers parent-first traversal.
- Every actor `IN` query now derives a safe chunk size from the active SQLite connection's `SQLITE_LIMIT_VARIABLE_NUMBER` (with a conservative 999 fallback), accounting for fixed parameters and the two actor-key lists in the Entity query.
- Indirect actor Ledger results are capped across all batches, not independently per batch. The API reports truncation when the aggregate bound is reached.
- The public preview now runs all graph SELECTs, including the nested prerequisite/dependent CTEs and both state-version checks, inside one `BEGIN` read snapshot. `PRAGMA query_only=ON` prevents accidental writes for the duration; the store's transaction lock prevents same-connection interleaving. WAL readers retain a stable snapshot while other connections commit.
- This is intentionally a deferred read transaction, not `BEGIN IMMEDIATE`: the preview must not reserve the single SQLite writer slot. The snapshot begins at the first SELECT; a concurrent commit after that point remains invisible to this preview, which is consistent and labelled with its snapshot version. A later request will observe the new version.
- Migration tests assert the exact composite index column order. Adapter tests cover query-only enforcement, cleanup after rollback, and a concurrent WAL writer committing after the read snapshot is established.

The read-only snapshot and index migration are implemented; exact-head CI is pending. This hardening does not yet claim a wall-clock benchmark against a user's populated production project.
