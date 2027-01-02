# PLAN3 backend retrieval ledger bridge

Status: experimental, ledger-only, not connected to generation.

## Scope

`resolve_ledger_ref` and `materialize_ledger` use the actual Adapter database, not the benchmark corpus. Both open `adapter.db.read_snapshot()`. The scope version is compared against `branches.state_version`; each ledger identity is compared against `record_version`, active lifecycle and active assertion. The existing ACL must approve both injection and narration. Text is read only from canonical `now_value` and only if it is a string.

Both public bridge entry points validate the `RetrievalScope` type before opening a snapshot or reading any scope fields. Invalid values raise `TypeError` rather than leaking an incidental `AttributeError`.

The materialization batch is all-or-empty for a stale branch scope; individual stale, hidden or inactive records are dropped. The bridge is read-only and does not create embeddings, projections, queues or schema changes.

## Additional integration coverage

A deterministic WAL snapshot test now opens a read snapshot, establishes its read view, commits both a Ledger revision change and branch state-version change through a second Adapter connection, and verifies that the in-flight snapshot continues to return its internally consistent pre-write value. After the snapshot closes, the same scope/reference pair is rejected. This documents the intended point-in-time contract rather than claiming that a snapshot sees commits made after it began.

A swipe lifecycle test deactivates the source swipe, verifies that neither reference resolution nor materialization exposes the inactive projection, then selects the original swipe again and verifies that a fresh scope can resolve and materialize it. This is the supported restoration path for swipe-owned Ledger projections; it is not a general-purpose restore of deleted messages or archived writing objects.

The Adapter regression suite now exercises a second independent Adapter connection against the same WAL database. A source revision changed by that connection invalidates the previously resolved candidate; a branch state-version change invalidates the whole previously scoped batch.

The fork regression resolves the child Ledger row under the child's branch scope, proves that the parent identity cannot be materialized in the child, then tombstones the parent message. The parent projection becomes unavailable while the independently materialized child projection remains readable. This is fork isolation, not a general branch archive/restore API.

The bridge snapshot is a point-in-time SQLite read transaction. A write committed by another connection after that snapshot has begun does not retroactively change the snapshot; callers must retain the returned scope/revision provenance and refresh before a later generation if the branch has advanced.

## Deferred

- Scene, draft, note, summary and World Info sources need separate canonical lifecycle and visibility contracts.
- No production Context Builder wiring until source-specific integration and concurrent mutation tests pass.
- No model inference, no network download, no UI.
- Existing SearchMixin and ContextMixin remain the production path.

## CI policy for this phase

The Adapter workflow runs backend and strict-contract checks automatically. Explicit browser/UI checks are temporarily gated behind manual `workflow_dispatch` with `run_ui=true`. This is a PLAN3 sequencing decision, not a removal of UI coverage. Restore/execute the deferred UI gate when the UI section is reached. The complete suite remains enabled; its documented scope is Adapter infrastructure, integration and compatibility.

## Required verification

1. Real Adapter ledger bridge tests.
2. Existing boundary and SQLite fence tests.
3. Exact final commit CI.
4. Before activation: general writing-object archive/restore lifecycle, deletion recovery policy, and source-specific scene/draft/summary integration against the canonical host.
