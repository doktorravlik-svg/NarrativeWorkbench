# Summary taint and worker fence — Schema 0.2.7

## Why it exists
A physical purge of an author-only Ledger record removes the evidence that previously caused conservative Summary suppression. The branch must retain durable evidence that unqualified summaries may contain paraphrases of deleted material.

## Atomic purge
`Adapter.purge_author_only_ledger_record` is the only supported physical purge path. It requires the branch state version, Ledger record version, actor and reason. It rejects non-author-only records and records with dependency history. The DELETE, branch version increment, taint generation, append-only audit event, summary invalidation and worker cancellation occur in one SQLite write transaction.

## Suppression and worker fence
While a branch is tainted:
- Base Context marks hidden author-only knowledge even after the Ledger row is physically gone.
- Legacy `summaries` are tombstoned; writing `memory_summaries` are marked stale.
- New Summary enqueue and direct projection publication are rejected.
- Pending/retry/leased Summary and chapter synopsis tasks are cancelled.
- Worker source-current checks reject a task whose source state version predates the taint.
- Chapter rollup creation is blocked; historical rollup archives from before the taint generation cannot be reused after a clear.
- Forks from an actively tainted parent omit legacy/writing summary payloads and summary worker results; the child starts with independent taint state.

## Trusted clear
`build_summary_rebuild_manifest` returns a branch/version/generation-bound manifest of every current accepted scene and chapter Draft and verifies its content hash. `clear_summary_taint_after_rebuild` requires that exact manifest hash, actor and reason. It refuses to clear while author-only Ledger rows remain, while any old Summary is still ready/active, or while summary work remains active. Clearing increments the branch state version; pre-taint worker tasks and chapter archives remain fenced by the taint state version.

This operation is a trusted invalidation/rebuild acknowledgement. It does not silently regenerate summaries or mark stale summaries ready. New summaries must be explicitly enqueued after the taint is cleared.

## Schema
Schema 0.2.7 adds `branch_summary_taint` and append-only `branch_summary_taint_audit`. Existing branches start untainted; existing source content, accepted Drafts and branch identities are not rewritten.

## Addendum 2026-12-29 — HTTP routes and structured blockers (Stage 1B)

The core taint/purge methods are now reachable through the loopback Authoring API; no schema bump was needed (Schema 0.2.10 is current).

- `GET /api/summary-taint?branch_uid=...` returns `taint` from `Adapter.get_summary_taint_status`: branch `state_version`, `generation`, `active`, `taint_state_version`, `tainted_at`/`cleared_at`/`cleared_by`/`clear_reason`, the append-only audit `sources` (generation, action, source record UID, content hash, actor, reason, expected/resulting versions — never author-only content), the `tainted_set` counts (stale Summary projections, tombstoned legacy summaries, taint-cancelled Summary tasks) and the `rebuild` state (required/ready, blockers, author-only rows remaining, ready projections, legacy active summaries, active Summary tasks, and when ready the signed `manifest_hash` + `source_count`).
- `GET /api/summary-taint/manifest?branch_uid=...&expected_version=...` returns `build_summary_rebuild_manifest` (`manifest` + `manifest_hash`, bound to branch state version, taint generation and every accepted scene/chapter Draft content hash). It fails closed (422 `StorageError`) while author-only Ledger rows remain or old summaries/tasks are still active.
- `POST /api/summary-taint/clear` requires `branch_uid`, `expected_version`, `expected_manifest_hash` (SHA-256), `actor` and `reason`; it calls `clear_summary_taint_after_rebuild` and returns `result` plus the new `state_version` (`already_clear` replay is idempotent; stale version/hash is 409 `VersionConflict`).
- `GET /api/ledger/purge-preview?branch_uid=...&record_uid=...` returns `preview_author_only_ledger_purge`: eligibility, `record_version`, visibility/role, content hash, current taint state and structured `blockers` (`not_author_only`, `record_dependencies`, `record_dependency_audit`, each `{code, count}`); unknown branch/record is 404 and no record content is returned.
- `POST /api/ledger/purge-author-only` requires `branch_uid`, `record_uid`, `expected_version`, `expected_record_version`, `actor`, `reason`; stale versions are 409 `VersionConflict`, non-author-only records are 422 `StorageError`, and dependency history fails closed with HTTP 409 `LedgerPurgeBlocked` plus the structured `blockers` list (no silent dependency cascade). Success atomically deletes the Ledger row, increments the branch version, raises taint and returns the new taint generation/version.
- Context boundaries are unchanged and now covered over HTTP: while tainted, `build_context` reports `hidden_author_only`/`hidden_knowledge`, writing context drops summaries with `pov_filtered_summary`, `GET /api/context` (and therefore MCP `get_context`) returns no summary text, and the SillyTavern worker's `enqueue_summary_generation` is refused and `claim_memory_task` yields nothing for taint-cancelled tasks.
- Tests: `tests/test_summary_taint.py` extended to 11 tests (purge rollback atomicity, structured dependency blockers, repeated purge safe rejection, status/sources/rebuild manifest/clear, context hidden flags + summary suppression until clear); new `tests/test_summary_taint_http.py` (4 tests) covers the HTTP routes, MCP `get_context` and the SillyTavern `worker.py` path; added to the CI step "Test Summary taint and author-only purge HTTP routes".
