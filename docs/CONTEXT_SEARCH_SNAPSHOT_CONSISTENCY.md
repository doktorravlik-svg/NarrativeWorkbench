# Context and narrative search snapshot contract

Date: 2026-12-27
Status: backend consistency hardening; no schema change.

## Contract

build_context, build_writing_context and search_narrative now execute their complete multi-query read paths inside one SQLiteStore.read_snapshot() scope. Nested calls borrow the existing transaction; the public entry point owns the snapshot only when the caller has not already opened a transaction.

For context generation this covers L1-L6 selection, Ledger ACL, hidden-knowledge summary suppression, accepted draft and summary projections, manuscript hierarchy, placements, notes/beats, selected revision source and source-map construction. For FTS search it covers the ranked FTS page, canonical Ledger row lookup and POV ACL check. Literal search's existing snapshot is safely borrowed rather than nested.

A second connection may commit while the read is in progress under WAL. The in-flight response remains a consistent view of the snapshot established by its first read; a later request sees the committed state. This is snapshot consistency, not a freshness guarantee. Callers that require a particular branch version must continue to carry and compare an explicit version fence.

## Security boundary retained

The snapshot does not change known_by policy, grant access to participant-only secrets, interpret free-form reveal_condition, or make summaries fact-level ACL aware. Author-only and narrative-belief semantics still require a separate explicit policy contract. Omniscient mode remains an explicit host setting.

## Verification

tests/test_context_search_snapshot_consistency.py uses a second Adapter connection to commit between the first source read and later canonical/ACL reads. It verifies stable old-view context, full writing-context consistency, FTS/ACL consistency, and visibility of the new state on the next request. UI/browser checks remain deferred.
