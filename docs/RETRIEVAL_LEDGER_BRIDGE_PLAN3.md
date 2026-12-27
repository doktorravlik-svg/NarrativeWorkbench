# PLAN3 backend retrieval ledger bridge

Status: experimental, ledger-only, not connected to generation.

## Scope

`resolve_ledger_ref` and `materialize_ledger` use the actual Adapter database, not the benchmark corpus. Both open `adapter.db.read_snapshot()`. The scope version is compared against `branches.state_version`; each ledger identity is compared against `record_version`, active lifecycle and active assertion. The existing ACL must approve both injection and narration. Text is read only from canonical `now_value` and only if it is a string.

Both public bridge entry points validate the `RetrievalScope` type before opening a snapshot or reading any scope fields. Invalid values raise `TypeError` rather than leaking an incidental `AttributeError`.

The materialization batch is all-or-empty for a stale branch scope; individual stale, hidden or inactive records are dropped. The bridge is read-only and does not create embeddings, projections, queues or schema changes.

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
4. Before activation: multi-connection mutation, fork, archive/restore and stale-source integration against the canonical host.
