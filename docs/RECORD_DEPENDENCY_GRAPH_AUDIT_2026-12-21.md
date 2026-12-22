# Ledger dependency graph audit — 2026-12-21

## Scope and result

This audit covers the current `novelforge_adapter/*.py` package at the 2026-12-21 audit baseline; the follow-up implementation is tracked separately in PLAN2.md. It is a source-level audit, not a claim that every legacy/import/runtime file in the repository has been exhaustively scanned.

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
5. Add a read-only, version-bound dependency-impact preview derived from the same graph; do not introduce a second graph store.
6. Continue repository-wide scanning outside `novelforge_adapter/*.py` (runtime, legacy shims, SQL fixtures, tests, generated/import paths) before calling the entire repository audited.

## Evidence

Inspected source paths:
- `novelforge_adapter/ledger.py`
- `novelforge_adapter/branches.py`
- `novelforge_adapter/lifecycle.py`
- `novelforge_adapter/analytics.py`
- `novelforge_adapter/schema.py`

The current Adapter package scan found all `record_deps` references in those five files. Tests for branch fork, cherry-pick, lifecycle invalidation and analytics are the relevant existing regression suites; no new mutation API was added by this audit.
