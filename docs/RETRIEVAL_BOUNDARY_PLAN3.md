# Retrieval boundary and migration matrix

Status: experimental contract, not wired to Adapter.build_context or generation.

## Existing host

Adapter ContextMixin builds L1–L6 with branch predicates, POV ACL and conservative summary suppression. SearchMixin has branch-scoped FTS and paginates past ACL-denied ledger hits; it currently evaluates ledger ACL after reading ranked rows. Do not replace either path with the isolated benchmark or claim that a model index authorizes data.

## New boundary

- RetrievalScope carries branch, POV and host revision.
- SourceRef carries branch and exact source revision.
- Authorization callback returns an explicit matching AuthorizedSource, never a truthy boolean.
- Foreign branch, unauthorized and conflicting revisions cannot enter fusion.
- Before returning text, authorization is checked again and host read_current must enforce branch, POV, lifecycle and exact revision atomically with its canonical read.
- Exceptions propagate. Stale candidates are dropped; there is no unvalidated refill.
- Channel names are provenance only; not authorization or proof of truth.
- For mutable participant/knowledge ACL, scope revision must cover those changes or the host must compare them in read_current. A callback that ignores them violates the contract.

## Migration decision matrix

| Operation | Existing schema now | Future persistent vector projection |
|---|---|---|
| Create/fork | No DDL; isolate by branch | Rebuild/clone only with explicit source identity |
| Archive/restore | Recheck active state on canonical read | Invalidate or tombstone derived entry |
| Edit/accept | Exact revision fence | Replace only matching source revision |
| Cherry-pick/move | No implicit cross-branch reuse | Rebuild under destination identity |
| Permanent delete | Canonical read fails closed | Remove derived entry, reconcile orphans |
| Model change | No DDL | Version model/revision/dimension; rebuild |
| Crash/restart | No persistent experimental index | Transactional outbox or rebuild, separately designed |

No DDL is approved by this package. Persistent vectors require measured benefit, exact existing schema audit, migration/rollback and reconciliation tests first.

## Verification limits

The SQLite fence regression uses a small synthetic table, not Adapter integration. The actual adapter lifecycle/ACL and concurrent snapshot integration remain open. Benchmark model inference remains blocked until weights can be downloaded and verified. Run full CI on the final commit before marking this slice green.
