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
