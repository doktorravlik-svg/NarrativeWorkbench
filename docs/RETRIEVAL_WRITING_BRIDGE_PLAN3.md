# PLAN3 backend retrieval writing bridge

Status: experimental, read-only, not connected to generation.

## Supported sources

The bridge resolves and materializes only:
- accepted current scene drafts;
- accepted current chapter drafts;
- ready scene summaries tied to the current accepted scene draft;
- ready chapter summaries tied to the current accepted chapter draft.

Every lookup runs under one SQLite read snapshot and requires the exact branch state version. Draft content hashes are recomputed before exposure. The branch-local accepted pointer, object lifecycle, story ownership and (for scenes) active branch placement are rechecked both at resolution and materialization. A stale branch scope rejects the whole batch; an individually stale, archived, superseded or non-current source is omitted.

Candidate, review, rejected and historical accepted drafts are not retrieval sources. A summary whose source draft is no longer accepted is not exposed even if its stored status still says ready. Restoring a scene makes its still-current accepted source eligible again only under a fresh branch scope; it does not revive cancelled queue leases.

## Explicit limits

This is not a general retrieval registry, does not expose notes/beats/World Info, and does not implement POV ACL for writing objects. Ledger remains governed by its separate ACL-aware bridge. It does not add schema, FTS rows, embeddings, queues, model dependencies or generation wiring. Production Context Builder integration remains deferred until all source classes have explicit ACL and lifecycle contracts.

## Verification

tests/test_retrieval_writing_bridge.py covers accepted-pointer replacement, summary source fencing, scene archive/restore, parent/fork reference isolation, and a second-connection commit during an established WAL snapshot. Run it with the retrieval boundary, SQLite fence and Ledger bridge suites in the single backend CI workflow.
