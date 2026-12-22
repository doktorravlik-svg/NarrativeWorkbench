# Review follow-up — recommendations2.txt (2026-12-22)

## Scope

The uploaded `ревью и рекомендаций2.txt` was read in full (553 lines). Its suggestions were treated as hypotheses and checked against the current source before implementation. The sample patches in that file were not copied wholesale: several need adaptation to the current module layout, branch model, and zero-dependency constraints.

## Implemented in the working branch

1. **MCP API target validation** — `novelforge_runtime/mcp_server.py`: `make_fetch()` now accepts only HTTP(S), rejects URL credentials/query/fragment, and defaults to loopback hosts. Non-loopback targets require explicit `--allow-remote-api`. Added IPv4/IPv6, invalid-scheme, credential, bad-port and explicit-remote tests.
2. **HTML/EPUB Markdown URL safety** — `novelforge_runtime/exporter.py`: custom Mistune renderer removes unsafe links and images; links permit HTTP(S), mailto and fragment references, images permit HTTP(S). Raw HTML escaping remains in place. Added HTML/EPUB regression tests for javascript:, file: and data: URLs.
3. **Export filenames** — Unicode `\w` handling preserves Ukrainian letters and other Unicode letters; Windows reserved device names are prefixed. Added tests for І/Ї/Ґ and CON.
4. **Manuscript import headings** — `novelforge_runtime/importer.py`: only H1/H2 start a new import part; H3–H6 stay within the current part. Added regression coverage.
5. **LLM Canon Extract** — `novelforge_runtime/canon_extract.py`: captures branch `state_version` before the provider call and submits proposals against that original version; a branch changed during generation now conflicts instead of accepting stale extraction. JSON array extraction now uses `JSONDecoder.raw_decode`, correctly handling nested arrays and trailing bracket commentary.
6. **Rolling backup names** — `novelforge_runtime/rolling_backup.py`: trigger tokens are sanitized to the grammar accepted by `_SNAPSHOT_RE`; branch tokens retain their allowed hyphens/dots. Added tests for hyphenated and dotted trigger names.
7. **Freeform analysis POV** — `novelforge_runtime/agent_roles.py`: the writer still drops stale structural POV in freeform, but analysis roles preserve an explicitly supplied POV so the limited-POV ACL can filter knowledge correctly. No implicit omniscient bypass was added.
8. **Profile persistence path and deletion** — `cli.py` passes the configured profile path into runtime; `web.py` uses that path for POST as well as GET. Deleting the active profile reloads the profile cache and returns the runtime to the built-in `stable` profile. Added a route regression test.
9. **Auto-Repair prose preservation** — `candidates.py` now returns the validated prose separately on rejection. `runtime.py` combines that prose with the model's repaired service blocks before revalidation; it does not replace prose with the repair model's output. Already-applied prose regex rules are not run a second time. If no preserved prose is available, repair does not persist a service-block-only Candidate. Added regression tests.
10. **Provider hot-swap race** — `runtime.py` now holds a provider/model generation lease from entry to exit of the complete generation lifecycle, including context construction and Auto-Repair. Hot-swap is rejected during the whole interval, not only while the HTTP chat call is active. Added a context-build concurrency test.
11. **KV-prefix ordering** — `context.py` uses stable content identity (Ledger idempotency key, entity/field identity) as the within-layer tie-breaker rather than a random record UID. Added a stable-key test.
12. **Canon Proposal apply override** — removed a duplicated second module/class definition from `canon_proposals.py`. Python had bound the later `CanonProposalMixin`, which shadowed the first class containing the atomic-finalizer implementation, which explains why the version increment appeared before the audit insert despite the earlier method being ordered correctly. The active definition now routes Ledger mutation and Proposal finalization through the same transaction callback. The failure-injection test also records a stack trace when a pre-audit version mutation occurs.

## Verification status

- The above source and regression-test changes are committed to the working branch. A non-production FTS5 trigram capability probe was also added to the morphology tests; it skips only when the linked SQLite build does not provide the tokenizer.
- Exact-HEAD Adapter/Strict Contract CI and Visual E2E are still required. Do not mark this review block CI-passed until the current HEAD workflows finish successfully.
- The earlier Canon Proposal failure was traced to the duplicate module/class override, not to SQLite's transaction ordering. The current exact-HEAD run is the first one that tests removal of that override.

## Recommendations deliberately not implemented yet

- **Pydantic v2** — deferred. Pydantic can validate Python data models and generate JSON Schema, but it is not a drop-in replacement for the project's existing JSON-Schema-instance validation boundary. Adding it now would create a second validation layer and migration surface; reconsider only if typed request/config models can become the single source of truth and export the same schemas. Reference: https://pydantic.dev/docs/validation/latest/concepts/json_schema/.
- **snowballstemmer** — current PyPI release is 3.2.1 (2026-12-02), supports Python 3.3+ and includes Russian and Ukrainian among 36 language algorithms. It expects normalized/lowercased text; a shared stemmer object is not thread-safe across threads, and the pure-Python implementation is slower than the optional PyStemmer accelerator. It remains deferred pending a NovelForge corpus benchmark (names, mixed-language text, inflections, recall/false positives and throughput). Reference: https://pypi.org/project/snowballstemmer/.
- **SQLite FTS5 trigram** — official SQLite documentation lists `trigram` as a built-in FTS5 tokenizer (available in SQLite 3.34.0+ builds with FTS5). It indexes contiguous 3-character sequences for substring search; `MATCH` queries shorter than 3 Unicode characters do not match. A CI capability/behavior probe was added, but the production schema is not changed. A separate CJK index still needs schema migration, branch-scoped synchronization triggers, backfill/rebuild, integrity audit, ACL parity and a fallback for short queries. It should not replace the existing narrative FTS index. Reference: https://www.sqlite.org/fts5.html#the_trigram_tokenizer.
- **JSONB performance claims** — not adopted. Runtime SQLite capabilities vary with the Python build; benchmark actual project queries and check JSONB support before changing persisted formats. No claim of a universal 2–3x speed-up is accepted.
- **MCP protocol version/annotations/structuredContent** — no protocol bump yet. Confirm the current official specification and client interoperability, then implement version negotiation, annotations, output schemas and cancellation/progress as a separate compatibility change.
- **Backup sidecars** — current restore refuses when `-wal`/`-shm` exist. Automatically deleting them is unsafe without proving exclusive ownership of the target database across supported OSes. Stale sidecars after a crash remain a usability item; do not remove them blindly.
- **Cross-process telemetry** — RuntimeDiagnostics and token usage currently use process-local locks; token usage has no rotation and summary reads the full file. A cross-platform file-lock/retention design is still open.
- **Provider/profile JSON concurrency** — provider config writes directly to its target and profile read-modify-write is not serialized across processes. Atomic replacement plus a shared cross-platform lock is still open.
- **Provider redirect forwarding and TLS polling** — require transport-level tests that prove whether Authorization crosses origins and how TLS timeout exceptions behave on supported Python versions. Do not claim the review's described exploit/error is confirmed solely from the snippet.
- **CSRF/OPTIONS** — Origin-null is not explicitly rejected, but the JSON POST path and unimplemented OPTIONS mean the precise browser exploit described in the review has not been demonstrated. Add a focused browser/preflight test before changing the local-only API contract.
- **PDF missing-glyph fallback** — currently a hard failure is intentional rather than silent tofu. A proper font fallback chain and warning metadata need separate design and fixtures.
- **SQLite transaction context manager, merged-scene restore, token journal retention and provider/profile cross-process locks** — remain separate follow-up tasks; avoid a broad storage refactor in the middle of the transaction fix.
- **FastAPI/Litestar/Granian** — not adopted; the project currently values a zero-dependency local runtime and no measured bottleneck justifies a server-stack migration.

## Next P0/P1

1. Finish exact-HEAD CI for Canon Proposal atomic apply, Auto-Repair, generation hot-swap guard, MCP URL validation, export/import, and context ordering.
2. If Canon Proposal failure remains, use the captured stack to identify the exact overriding call path; do not weaken rollback assertions.
3. Then handle provider/profile file locking and telemetry retention, followed by the guarded restore-backup design.
