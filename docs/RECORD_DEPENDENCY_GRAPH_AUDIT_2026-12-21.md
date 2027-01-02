# Ledger dependency graph audit — 2026-12-21

## Scope and result

The original 2026-12-21 audit covered `novelforge_adapter/*.py`. The 2026-12-22 follow-up expanded the source scan to all 155 tracked Python/SQL files and 111 tracked non-vendored JavaScript/JSON/Markdown files (excluding vendored assets, locale bundles and generated data). Direct graph references remain confined to Adapter persistence/reader paths, SQL/schema validation, compatibility checks and regression fixtures/tests; no direct `record_deps` consumer was found in Runtime, SillyTavern integration or Authoring UI JavaScript modules. This is a source-level audit; generated/external user databases and untracked local data are outside its scope.

The canonical graph is the SQLite `record_deps(parent_record_uid, child_record_uid)` table. Both endpoints have foreign keys to `ledger(record_uid)`; the composite primary key prevents duplicate directed edges. The table has no `branch_uid` column and no database-level same-branch constraint. There is no CHECK forbidding self-edges, and no product contract currently justifies adding one.

## Writers and mutation paths

- `BranchMixin._materialize_branch_snapshot()` inserts remapped edges while materializing a fork. The snapshot query includes only edges whose parent and child are active and belong to the source branch; both endpoints are remapped into the child branch. Read-back checks the resulting child edge count.
- `BranchMixin.cherry_pick_ledger_record()` inserts the remapped connected component's edges inside the same transaction as Ledger copies and the append-only cherry-pick audit. It validates the component's branch ownership and active lifecycle before copying, and the optimistic target-version bump is in that transaction.
- The regular Ledger `commit()` / `_apply_staged()` path still does not infer edges from the free-text `ledger.links` field.
- Adapter 0.1.21 adds `add_record_dependency(branch_uid, parent_record_uid, child_record_uid, expected_version, reason)`. Direction is prerequisite/cause → dependent/effect. It accepts only two lifecycle-active records in the same branch, requires an exact branch state version, inserts the edge and append-only `record_dep_audit` row atomically, and increments branch `state_version` exactly once.
- Exact retries of an existing edge are no-ops and do not add another audit row or increment the version. Edges are append-only through this public method; no edge deletion/update API is exposed.
- Cycles and self-edges remain permitted by contract because existing traversals are cycle-safe and no product-level prohibition was established. Free-text `ledger.links` remains separate metadata and is never auto-converted.
- Fork snapshots and cherry-pick retain their existing snapshot/cherry-pick audit contracts; they do not create `record_dep_audit` rows because they are not normal authoring edge insertions.

**Remaining safety gap:** database-level same-branch/lifecycle INSERT guards and immutable edge triggers are deliberately not installed yet. The migration does not rewrite or reject legacy edge rows. Complete the repository-wide legacy-data scan and migration compatibility matrix first; then add guards with a fail-closed policy.

## Reader contract

- **Branch fork:** copies active same-branch edges only; endpoint IDs are remapped; dangling endpoints fail closed; read-back verifies edge count and child ownership.
- **Ledger cherry-pick:** discovers the connected component as an undirected graph (either endpoint can be traversed), using recursive `UNION` to terminate cycles and deduplicate diamonds. It then requires every component record to be active and owned by the source branch, resolves Entity/Event counterparts, remaps all endpoints, and persists audit/idempotency data atomically.
- **Lifecycle invalidation:** follows directed parent → child descendants from tombstoned source records. Both initial endpoints are constrained to the owning branch; recursive children are also branch-constrained. `UNION` terminates cycles and deduplicates diamonds. Descendant records in active/inactive states are invalidated.
- **Narrative-thread analytics:** counts direct child edges only when the child belongs to the parent's branch and is both lifecycle-active and assertion-active. This prevents inactive/tombstoned and malformed cross-branch children from being treated as payoffs.
- **Context, Search, Recovery:** no direct `record_deps` consumer exists in the current Adapter package. This is not evidence that dependencies are automatically enforced in prose context; it means they currently do not participate in those paths.

## Guardrails and remaining work

1. Do not interpret free-text `ledger.links` as directed causal dependencies.
2. Add database-level same-branch/lifecycle INSERT guards and immutable edge UPDATE/DELETE guards only after repository-wide legacy-data and migration compatibility checks.
3. Keep cycles and self-edges permitted unless a product-level decision changes this explicit contract.
4. Keep edge creation append-only, audited and branch-version-bound; if a future removal/reversal operation is required, define a separate audited action and concurrency contract rather than deleting rows silently.
5. [x] Add a read-only, version-bound dependency-impact preview derived from the same graph; do not introduce a second graph store. Adapter `preview_record_dependency_impact()` and Runtime `GET /api/ledger/dependencies/impact` return prerequisites/dependents, use cycle-safe UID-only `UNION`, enforce same-branch active endpoints, cap results and reject a changed `state_version`.
6. Continue repository-wide scanning outside `novelforge_adapter/*.py` (runtime, legacy shims, SQL fixtures, tests, generated/import paths) before calling the entire repository audited.

## Evidence

Inspected source paths:
- `novelforge_adapter/ledger.py`
- `novelforge_adapter/branches.py`
- `novelforge_adapter/lifecycle.py`
- `novelforge_adapter/analytics.py`
- `novelforge_adapter/schema.py`

The current Adapter package scan found all `record_deps` references in those five files. Tests for branch fork, cherry-pick, lifecycle invalidation and analytics are the relevant existing regression suites; no new mutation API was added by this audit.


## 2026-12-22 follow-up — expanded source scan and impact preview

### Additional consumers and fixtures
- `novelforge_adapter/branches.py`: fork snapshot materialization, branch read-back verification and undirected connected-component cherry-pick/copy.
- `novelforge_adapter/lifecycle.py`: directed recursive descendant invalidation for tombstoned records.
- `novelforge_adapter/analytics.py`: branch-aware active child/dependency counts for narrative-thread analytics.
- `novelforge_adapter/ledger.py`: normal-authoring append-only edge writer, read-only impact preview and independent `links` metadata persistence.
- `novelforge_adapter/schema.py` and `novelforge_adapter.sql`: migration, schema verification and fresh-install schema.
- Compatibility and test coverage: `compat_check.py`, `test_novelforge_complete.py`, `tests/test_adapter_016_branch_manager.py`, `tests/test_analytics.py`, `tests/test_phase6_cherry_pick.py`, `tests/test_record_dependency_ingestion.py`, and the legacy SQL fixture. The UI i18n test has a literal schema/table-name check only; it is not a graph consumer.
- The source scan found no direct `record_deps` SQL/table access in non-vendored frontend JavaScript, MCP or SillyTavern extension/server-plugin code. The later `continuity.js` UI feature is an HTTP client of the dedicated read-only Runtime endpoint only; it does not query SQLite or duplicate graph traversal. Documentation references are explanatory only.

### Impact Preview contract
- `preview_record_dependency_impact(branch_uid, record_uid, expected_version, limit=100)` is read-only. It returns the target row, all active same-branch prerequisite ancestors, and all active same-branch affected-dependent descendants.
- The target is excluded from both closures. Cycles/self-edges terminate because recursive CTE identity is UID-only and uses `UNION`; diamonds are deduplicated.
- The limit is independently applied to each direction (1–500), with explicit truncation flags.
- The method checks branch version before reading and after both closures. A mutation during the read produces `VersionConflict`; the preview does not mutate graph/audit/version state.
- Runtime endpoint: `GET /api/ledger/dependencies/impact?branch_uid=...&record_uid=...&expected_version=...&limit=...`. There is no apply or mutation action associated with this GET route.
- The Authoring Desk Checks panel now provides a localized read-only UI for this endpoint. It fetches the current branch version before requesting the preview, discards results if the user navigates to another branch/target, escapes all Ledger fields before rendering, and clearly labels the output as `record_deps`-only. The existing `/api/impact` Continuity / Stale Analysis remains a separate feature.

### Deliberate boundaries
- The existing `/api/impact` continuity projection is not the same feature as the Ledger dependency preview. The new preview covers only `record_deps`; it does not yet traverse Canon references, Entity/Event relationships or indirect non-Ledger dependencies. Keep the broader cross-domain impact graph open in PLAN2.
- DB-level same-branch/lifecycle and edge immutability triggers remain deferred. The legacy table has no branch column; existing malformed cross-branch fixture edges are used to prove that lifecycle/cherry-pick readers fail closed. A DB trigger must be introduced only with an explicit migration policy for those legacy rows.
- `ledger.links` remains a free-text/JSON metadata field, not a directed causal graph.


## 2026-12-22 follow-up — Cross-domain impact backend

The broader graph is now implemented as a separate read-only projection (code HEAD `13cbfb8`; exact-head CI pending), while the existing record-dependency preview remains unchanged.

- Adapter method: `preview_cross_domain_impact(branch_uid, record_uid, expected_version, limit=100)`.
- Runtime route: `GET /api/impact/cross-domain` with `branch_uid`, `record_uid`, `expected_version`, optional `limit`.
- Included explicit sources: directed `record_deps` closures; Ledger `entity_uid` and `ref_event_uid`; other active same-branch Ledger records sharing those explicit references; Event `actors` resolved only by exact entity UID or exact normalized name; matching active INIT cards; and one-hop indirect Event → actor Entity → Ledger records.
- Actor matches that are ambiguous/unresolved, malformed actor payloads, and unknown/cross-branch/inactive referenced Entity/Event rows are returned as diagnostics rather than guessed or traversed.
- The response is bounded, read-only, and version-fenced before and after all reads. It does not create edges, audit rows, proposals or mutations and does not change `state_version`.
- `ledger.links` remains uninterpreted metadata. Canon proposals are not treated as accepted Canon; only persisted Ledger/INIT/Event projections are read.
- No new schema, migration, table, or canonical database was added.

**Not yet complete:** localized Checks UI, HTTP route regression tests, populated browser E2E, Help translations and final exact-head CI. The current backend implementation is not yet a user-facing completion of the broader feature.


### UI and Runtime integration follow-up — 2026-12-22

- The Runtime exposes `GET /api/impact/cross-domain`; route tests cover success, required/malformed parameters, stale-version conflict and read-only behavior.
- Checks now contains a localized Cross-domain Impact Graph disclosure. It uses the existing Ledger record UID field, obtains the current branch version before the request, and discards a response after branch/target navigation changes.
- All server-derived values are HTML-escaped before rendering: target, Entity/Event nodes, INIT cards, direct/indirect Ledger records, actor resolution and stale/unknown diagnostics.
- Added the new control strings and Help explanation in all eight locales (EN/RU/UK/DE/FR/JA/KO/ZH).
- Static UI contract and route tests are wired into Adapter CI. A populated Playwright interaction test is still pending; exact-head CI is running on code HEAD `5ff2cfc` at the time of this update.


### Cross-domain panel refinement

The Checks panel has its own target UID input (independent of the record_deps accordion), renders the actual prerequisite and affected-dependent records, and displays a localized truncation notice. The API now reports when the Event actor-resolution list itself was capped. These refinements are in code HEAD `6cd6721`; exact-head CI is pending. The preceding full UI/API/docs head `2e4ef59` passed Adapter CI `50947427464` and Visual E2E `50947427514`.


### Exact-head verification — 2026-12-22

- Populated UI scenario added in `tests/test_authoring_ui_visual_e2e.py`: it creates a temporary SQLite Adapter/branch, injects a deterministic read-only graph fixture, restores that branch in the browser, opens the Cross-domain Impact Graph disclosure, submits a target UID and checks rendered Entity/Event/INIT, direct/indirect Ledger records, dependency ancestors, actor resolution and stale-reference diagnostics.
- Exact-head Adapter CI `50948542928` PASS and Visual E2E `50948543012` PASS on code HEAD `693eb4e526b6932791028cae16e2ef92cb9a44a2`.
- The earlier Visual E2E failure on `b8a24fd` was caused by the test attempting to fill an input inside a collapsed `<details>` disclosure; the test now opens the correct summary before interacting. The corrected populated test passes.
- Local Windows + live LM Studio/KoboldCPP smoke tests remain open.
