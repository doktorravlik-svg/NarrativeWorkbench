# Graph backend research — PLAN3 (2026-12-26)

Status: evaluation only. Production authority remains SQLite Ledger and record_deps.
No native graph dependency, schema migration or GraphRAG activation is approved here.

## Verified source corrections

- Kuzu's own documentation says the official extension server is no longer provided;
  v0.11.3 preloads several extensions. The SQLite extension is documented as scanning
  attached SQLite tables, not as automatic incremental graph synchronization.
  Sources: https://kuzudb.github.io/docs/extensions/
  https://kuzudb.github.io/docs/extensions/attach/sqlite/
- LadybugDB maintainers explicitly describe Kuzu's October 2025 archival and their fork.
  Ladybug documents SQLite attachment; this is not evidence of cross-engine ACID.
  https://blog.ladybugdb.com/post/ladybug-spreading-its-wings/
  https://docs.ladybugdb.com/extensions/attach/sqlite/
- GraphQLite documents SQLite storage, Cypher and graph algorithms. Its Python wrapper
  and extension support must be evaluated separately; one SQLite file does not by
  itself establish atomicity across independent connections or wrappers.
  https://github.com/colliery-io/graphqlite
  https://colliery-io.github.io/graphqlite/how-to/installation/
- HelixDB official product documentation describes embedded Rust/TS/Python, but Go
  connects over HTTP only; application supplies embeddings and combines retrieval.
  https://www.helix-db.com/database
- ArcadeDB has native and JVM embedded Python packages; select and verify one build.
  https://docs.arcadedb.com/arcadedb-python/which-package
- SurrealDB has embedded Python support with an optional native package; storage and
  versioning depend on engine/backend. https://surrealdb.com/docs/reference/python/concepts/embedded-databases
- Icebug format documentation describes CSR and ingestion-free graph analytics;
  the Ladybug Memory blog separately announces an analytics project named Icebug.
  Do not equate either with a transactional authoring store.
  https://docs.ladybugdb.com/import/icebug/
  https://blog.ladybugmem.ai/post/ladybug-memory/

Apple acquisition, universal latency, graph size, algorithm count, and multi-model
transaction claims in the supplied note were not independently established here.
No recommendation relies on those claims.

## Current implementation

LedgerMixin.preview_record_dependency_impact already uses two recursive CTEs over
record_deps, active same-branch endpoint filtering at every hop, UNION on record_uid
for cycle termination, stable UID ordering, limit+1 truncation, and state-version
fencing. This is a dependency graph, not a complete temporal relationship graph.
Existing cross-domain impact is a separate read-only projection.

New regression cases exercise diamond deduplication, cycles, stable limits and
foreign/inactive bridges in deliberately corrupt legacy data. No public API or DDL
change is needed for these cases.

## Decision

1. Keep pure SQLite as default and source of truth. No external dependency in Core.
2. Treat a native graph engine only as an optional read projection, never Canon.
3. If evaluated, use a disposable export with branch, source revision, visibility and
   deterministic edge identity. Rebuild after restore or source mismatch.
4. Never feed raw graph results into prompt construction without existing branch,
   lifecycle and POV/ACL checks. Graph traversal must not bypass authorization.
5. Separate narrative order, story time, valid-time and revision provenance. Current
   dependency edges do not carry these fields; do not infer them from record UID.
6. GraphQLite/Ladybug evaluation requires pinned version, wheel/platform checks,
   license review, extension loading policy, transaction and restore tests, and
   measured advantage against existing CTE. Do not load untrusted native extensions.
7. Result limits bound returned rows, not necessarily traversal work. Profile large
   cyclic graphs before promising latency. Do not add a depth cap to existing impact
   preview without defining changed semantics and truncation diagnostics.

## Acceptance gate for optional prototype

- Identical authorized node set on Estaran Extended and synthetic graphs.
- Branch/POV isolation before ranking and result limit.
- Cycle, diamond, self-edge, disconnected, inactive bridge, foreign bridge.
- Snapshot/version fence, rollback, rebuild and restore invalidation.
- Cold/warm timing, peak memory, database size, export/rebuild time.
- Python 3.14, Linux/Windows availability and no required runtime dependency.
- Measurable benefit for a named query at representative workload, not just feature count.

## Open work

Temporal relationship schema, explicit ACL semantics for graph edges, performance
benchmark and optional projection contract remain open. No benchmark or native
extension was executed in this checkpoint.
