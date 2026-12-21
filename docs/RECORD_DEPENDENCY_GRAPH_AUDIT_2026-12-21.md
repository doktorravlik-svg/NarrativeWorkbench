# Ledger dependency graph audit — 2026-12-21

## Scope and result

This audit covers the current `novelforge_adapter/*.py` package at branch HEAD `fc679d4494486ac3bc1120e8bc73c5b70931a564`. It is a source-level audit, not a claim that every legacy/import/runtime file in the repository has been exhaustively scanned.

The canonical graph is the SQLite `record_deps(parent_record_uid, child_record_uid)` table. Both endpoints have foreign keys to `ledger(record_uid)`; the composite primary key prevents duplicate directed edges. The table has no `branch_uid` column and no database-level same-branch constraint. There is no CHECK forbidding self-edges, and no product contract currently justifies adding one.

## Writers and mutation paths

- `BranchMixin._materialize_branch_snapshot()` inserts remapped edges while materializing a fork. The snapshot query includes only edges whose parent and child are active and belong to the source branch; both endpoints are remapped into the child branch. Read-back checks the resulting child edge count.
- `BranchMixin.cherry_pick_ledger_record()` inserts the remapped connected component's edges inside the same transaction as Ledger copies and the append-only cherry-pick audit. It validates the component's branch ownership and active lifecycle before copying, and the optimistic target-version bump is in that transaction.
- The regular Ledger `commit()` / `_apply_staged()` path does not create or update `record_deps`. It persists the separate `ledger.links` text field.
- No public Adapter method or HTTP endpoint for creating, changing, or deleting a dependency edge was found in the current Adapter package. No automatic `ledger.links` → `record_deps` conversion was found.
- The table has no immutable-edge triggers. Fork and cherry-pick treat the copied component as part of their own transaction/audit contracts, but the schema itself does not make edges append-only.

**Functional gap:** normal authoring/ingestion currently has no supported operation to establish a new dependency edge. Existing edges can be preserved/copied, traversed, and counted, but this audit does not invent an edge-creation policy. A future API needs an explicit direction contract, branch ownership checks, endpoint lifecycle rules, duplicate/idempotency behavior, self-edge policy, audit/version semantics, and tests before it is introduced.

## Reader contract

- **Branch fork:** copies active same-branch edges only; endpoint IDs are remapped; dangling endpoints fail closed; read-back verifies edge count and child ownership.
- **Ledger cherry-pick:** discovers the connected component as an undirected graph (either endpoint can be traversed), using recursive `UNION` to terminate cycles and deduplicate diamonds. It then requires every component record to be active and owned by the source branch, resolves Entity/Event counterparts, remaps all endpoints, and persists audit/idempotency data atomically.
- **Lifecycle invalidation:** follows directed parent → child descendants from tombstoned source records. Both initial endpoints are constrained to the owning branch; recursive children are also branch-constrained. `UNION` terminates cycles and deduplicates diamonds. Descendant records in active/inactive states are invalidated.
- **Narrative-thread analytics:** counts direct child edges only when the child belongs to the parent's branch and is both lifecycle-active and assertion-active. This prevents inactive/tombstoned and malformed cross-branch children from being treated as payoffs.
- **Context, Search, Recovery:** no direct `record_deps` consumer exists in the current Adapter package. This is not evidence that dependencies are automatically enforced in prose context; it means they currently do not participate in those paths.

## Guardrails and remaining work

1. Do not interpret free-text `ledger.links` as directed causal dependencies without a documented schema and migration strategy.
2. Add database-level same-branch INSERT/UPDATE guards in a versioned migration only after checking legacy databases for cross-branch rows and defining a fail-closed migration policy.
3. Do not prohibit cycles or self-edges without a product-level decision. Traversal code already terminates on cycles.
4. Define whether dependency edges are immutable, append-only, or versioned before exposing mutation endpoints. If mutable, audit edge changes and include them in branch state-version concurrency.
5. Add a read-only, version-bound dependency-impact preview only after the mutation contract exists; do not introduce a second graph store.
6. Continue repository-wide scanning outside `novelforge_adapter/*.py` (runtime, legacy shims, SQL fixtures, tests, generated/import paths) before calling the entire repository audited.

## Evidence

Inspected source paths:
- `novelforge_adapter/ledger.py`
- `novelforge_adapter/branches.py`
- `novelforge_adapter/lifecycle.py`
- `novelforge_adapter/analytics.py`
- `novelforge_adapter/schema.py`

The current Adapter package scan found all `record_deps` references in those five files. Tests for branch fork, cherry-pick, lifecycle invalidation and analytics are the relevant existing regression suites; no new mutation API was added by this audit.
