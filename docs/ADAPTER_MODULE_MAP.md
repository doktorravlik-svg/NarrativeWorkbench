# Modular Adapter — Module Map and Maintenance Rules

The original `novelforge_adapter0.1.4.py` implementation was 3,471 lines. Its implementation is now split into the `novelforge_adapter/` package. The old filename remains as a compatibility facade and must not become a second implementation.

## Module ownership

| Module | Owns | Must not own |
|---|---|---|
| `common.py` | Constants, shared exceptions, parsing primitives, Registry, validation primitives, ACL, SQLite connection wrapper | Adapter workflows, migrations |
| `schema.py` | Schema creation, migrations, structural verification | Business-level orchestration |
| `branches.py` | Branch creation, immutable fork snapshots and materialization | Candidate lifecycle |
| `drafts.py` | Scene/Chapter draft versions, review/reject/accept, audit | Freeform documents |
| `ledger.py` | Event ingestion, Ledger writes, transaction journal and recovery | UI or model API calls |
| `lifecycle.py` | Message/swipe/edit/delete projection lifecycle; INIT/SUMMARY/Scene persistence | Manuscript acceptance |


| `orchestration.py` | Strict validation entry point, parser parity, atomic state orchestration | Model generation or prose rewriting |
| `freeform.py` | Freeform document, draft, review/reject/accept and audit | Chapter/Scene hierarchy |
| `candidates.py` | Raw response → validation → immutable prose Candidate | Direct model transport |
| `memory_queue.py` | Durable SQLite outbox: enqueue, claim/lease, heartbeat, retry, quarantine, cancel stale, replay; strict provider pin metadata | Model inference, provider process management, direct Canon mutation |
| `summary_projection.py` | One-line/detailed derived summaries bound to accepted draft hash and state version; branch-scoped lineage and stale propagation | Canon mutation, summary generation scheduling, automatic Context Builder injection |
| `context.py` | L1-L5 and manuscript-aware Context Builder | Prompt ownership or persistence |
| `canon_proposals.py` | Candidate-proposed state → pending Canon Proposals, explicit approve/reject/apply, audit | Automatic Canon mutation or LLM calls |
| `continuity_review.py` | Author-declared scene prerequisites/establishments for knowledge, events and presence/location transitions | Semantic inference from prose or automatic manuscript edits |
| `editorial_review.py` | Evidence-backed read-only aggregation of integrity and declared-continuity findings | Prose rewriting, model calls, Candidate or Canon mutation |
| `search.py` | Full-text narrative search (FTS5 `fts_narrative`), POV ACL filtering, bm25 ranking + native snippet, story-alias expansion | Index mutation (triggers own that), Canon or manuscript mutation |
| `morphology.py` | Zero-dependency multilingual morphology: Unicode casefold/NFC, Tier-0 `fold_diacritics()` comparison key (NFC + casefold + strip Mn; no transliteration/indexing/display), orthographic variants, script-aware tokenizer, ru/uk/en/de/romance affix stemmer, suppletive groups, CJK/RTL handling, FTS5 query builder | External NLP dependencies, dictionaries, network calls |
| `analytics.py` | Read-only narrative analytics: Markdown export, sentence-level draft diff, pacing/readability metrics, point-in-time entity state, Chekhov's-gun thread audit, adjacent-sentence repetition | State mutation, model calls, schema changes |
| `tests_compat.py` | Legacy `run_infra_tests` and `run_integration_tests` exports | Production runtime logic |
| `__init__.py` | Public Adapter class composed from mixins and exports | New business logic |

## Lifecycle dependency invalidation contract

Deleting a message or swipe recursively invalidates all Ledger descendants in `record_deps`. The recursive CTE joins both dependency endpoints to `ledger` and enforces the owning `branch_uid` at each step; `UNION` deduplicates paths and terminates cycles. The invalidation count is read with SQLite `changes()` because Python's `sqlite3.Cursor.rowcount` is `-1` for a `WITH ... UPDATE` statement; that count contributes to the owning branch's single `state_version` increment. Regression coverage includes a three-level chain, a cycle, a cross-branch edge, and both `on_delete()` and `on_swipe_delete()` entry points.

## Public API and compatibility

- New code should import `Adapter`, `StorageError`, `VersionConflict`, `SCHEMA_VERSION` and `ADAPTER_RELEASE` from `novelforge_adapter`.
- Existing integrations may continue importing through `novelforge_adapter0_1_10`.
- `novelforge_adapter0.1.4.py` is a facade only. Do not add new implementation code there.
- The modular package is an internal refactor; it does not itself change the SQLite schema version or Adapter release.

## Dependency rules

1. Shared primitive types and helpers belong in `common.py`; avoid importing one mixin module from another.
2. Mixin methods call other Adapter methods through `self`, preserving one composed Adapter instance and one SQLite connection.
3. Schema changes must still use ordered migrations and update schema verification/tests.
4. Strict validation remains before persistence. Do not introduce sanitization or partial writes in a mixin.
5. Candidate creation must not implicitly mutate Canon, Events, INIT, summaries or accepted pointers.
6. Context Builder remains read-only.
7. Runtime and SillyTavern integrations use the public Adapter API; neither writes directly to SQLite tables.
8. Any cross-module move must preserve public method names, positional argument compatibility and legacy shim imports.

## Verification checklist for each module change

- `python -m py_compile novelforge_adapter/*.py novelforge_adapter0.1.4.py`
- Direct import: `from novelforge_adapter import Adapter`
- Legacy import through `novelforge_adapter0_1_10`
- Focused tests for the changed subsystem
- Full Adapter regression, compatibility checker and contract smoke check
- Confirm no schema/version change unless explicitly intended


## Runtime package ownership

The Runtime package is separate from Adapter storage and must remain provider-neutral. The SillyTavern Memory Runner is a host-side worker around the Adapter's SQLite outbox; it does not introduce another canonical store.

| Module | Owns | Must not own |
|---|---|---|
| runtime.py | One-call generation orchestration, context assembly, Candidate creation through public Adapter API | Provider-specific transport implementation |
| providers.py | Provider config loading, environment-secret lookup, provider factory and non-secret configuration fingerprint | API secret persistence or durable task queue ownership |
| memory_inference.py | One-task provider inference subprocess; validates strict provider pin, extracts bounded pending-proposal records | SQLite access, lease ownership, Canon approval/apply |
| memory-runner.mjs | Serial queue polling/claim, lease heartbeat, child-process lifecycle, lease-loss fencing and retry/quarantine/complete dispatch | Canon SQL, inference prompt ownership, provider credentials persistence |
| koboldcpp_client.py | KoboldCPP transport and generic OpenAI-compatible Chat Completions transport | Agent role policy or Adapter persistence |
| agent_roles.py | Explicit role registry and execution; Writer delegates to Runtime Candidate workflow; review roles return ephemeral reports | Direct DB writes, Canon mutation, Candidate acceptance, hidden role chains |
| diagnostics.py | Bounded operational JSONL diagnostics with redaction/field allowlist | Prompt, manuscript, model output or secret logging |
| profiles.py | Runtime sampling profiles | Provider credentials |
| backup.py | Verified SQLite backup/restore | Model/provider API calls |
| web.py | Loopback HTTP API and local UI integration | Direct SQL access outside Adapter public API |
| canon_extract.py | Deterministic post-Accept extraction (opt-in, fail-soft) and explicit LLM Canon Extractor job; ISO `target_lang`, `max_tokens<2000` guard, fail-soft script `lang_mismatch`; pending proposals only | Implicit extraction on generation, direct Canon mutation |
| mcp_server.py | Thin MCP stdio adapter over loopback REST (12 tools); write-lite = list proposals + create pending proposals via `extract_records` only | Review/apply Canon, direct DB access |
| providers.py (Phase 6) | Provider config with optional `role_routing` (role → provider_id, fallback to active, keys only via `api_key_env`) and per-provider `system_prompt_lang: en|zh` (default `en`, infrastructure only) | Secrets in JSON, implicit extraction on generation |

Agent Roles contract:
- Roles use the configured Runtime client contract, never import a transport class.
- Writer is the only role that creates a Candidate, by delegating to NovelForgeRuntime.generate().
- Planner, Continuity Editor, Line Editor and Reader are report-only and currently return ephemeral results.
- Role execution is explicit; no automatic sequence or hidden multi-call chain.


## Agent Roles API and UI integration

- `web.py` exposes the role registry and explicit run/cancel endpoints through the existing loopback-only server.
- `web/index.html` contains the Authoring Desk Agent Roles panel.
- Role execution is synchronous per HTTP request but the ThreadingHTTPServer permits a separate cancellation request; provider cancellation is keyed by request UID.
- Reports remain ephemeral and are not persisted by the UI/API.


Agent Report persistence is implemented in novelforge_adapter/agent_reports.py with schema migration 0.1.12. Reports are immutable, branch-scoped auxiliary artifacts; forks do not copy them, and SQLite backup includes them. See docs/AGENT_REPORT_PERSISTENCE_DESIGN.md. Do not store reports in manuscript drafts, Canon, Ledger or branch snapshots.


| agent_reports.py | Immutable Agent Report storage, branch/source provenance, stale detection, idempotent save/read/list; no Canon or manuscript mutation |


## Search, morphology and analytics (introduced in schema 0.1.14 / 0.1.15; current DB schema 0.1.21)

- `fts_narrative` (FTS5, `prefix='2 3 4'`, `unicode61 remove_diacritics 2`) is populated by `AFTER INSERT/UPDATE/DELETE` triggers on accepted drafts, active scene notes and active ledger rows (`_mig_0114`/`_mig_0115`). It is derived state: never hashed, never forked, never counted in integrity checks.
- `SearchMixin.search_narrative(branch_uid, query, pov_char, participants, kinds, limit, lang)` ranks with `bm25(fts_narrative, 0,0,0,0, 2.0, 1.0)` (title 2x body), returns a native `snippet()`, over-fetches `limit*4` before ACL filtering so secrets cannot crowd out visible rows, and expands character short-names to canonical ids via `story_aliases`.
- `build_writing_context(..., search_query=..., search_lang=...)` adds a W5 `writing_retrieval` block (POV-filtered, deduped against L1-L4/W0-W4). `AgentRoleRunner` auto-fills `search_query` for `continuity_editor`/`planner`.
- Author-pinned ledger facts (`pinned_facts` in story-shared project `metadata`, keys `type:id:field`, resolved by `resolve_pinned_facts()`) are never budget-dropped in `build_context`/`build_writing_context` once ACL/POV filtering has passed; pinning never broadens ACL.
- `AnalyticsMixin` methods are read-only and branch-scoped; `export_branch_markdown` is scoped to the branch's `story_uid`; `get_entity_state_at_event`/`audit_narrative_threads` accept `pov_char`/`participants` and apply the ACL to secret/knowledge/clue rows.
- Freeform drafts are at parity with scene/chapter drafts (`_mig_0113`: no-delete, status machine, accepted-pointer validation).


## Frontend Feature Registry — lifecycle and dependency rules

The browser UI has a separate lightweight registry in `novelforge_runtime/web/modules/feature-registry.js`. It is not the Python Adapter registry and does not own persisted narrative data.

- Every feature exposes `bind()`. Registration records its dependencies, required/core status, optional DOM preflight selectors (`requiredElements`) and whether a real `destroy()` contract exists.
- Registry states are `registered`, `binding`, `active`, `blocked`, `failed` and `disabled`. A missing dependency or required DOM node blocks activation before listeners are bound. Invalid CSS selectors are reported as missing/invalid rather than silently ignored.
- Dependencies must be registered and active before a dependent can bind. Call `validateGraph()` to reject unknown dependencies and cycles.
- Live disable is allowed only when the feature has a real `destroy()`. A cascade is preflighted across active transitive dependents before any teardown; destruction proceeds from dependents toward prerequisites. A failed preflight must not partially unload the graph.
- If the requested feature or any active transitive dependent has no `destroy()`, the Settings UI persists a restart-deferred disable for the complete active dependent chain. The current page keeps those modules active; the next startup skips the persisted disabled set.
- A cascade restore record captures only dependents that were not already explicitly scheduled off by the author. Re-enabling the parent restores those prior preferences without silently opting a previously disabled child back in.
- Enabling a disabled dependent activates its prerequisite closure in dependency order and persists the reconciled preferences.
- Core/required features cannot be disabled. Do not add a no-op `destroy()` to make a module appear unloadable: a valid teardown must remove every listener, timer, observer and in-flight callback owned by that module.
- `requiredElements` is an explicit per-feature preflight, not an automatic whole-application DOM audit. Declare only selectors that are truly mandatory for the module's bind path; optional controls should remain guarded in the module.

The persisted UI preference keys are `nf_feature_preferences_v1` (enabled/disabled state) and `nf_feature_cascade_restore_v1` (author-intent-preserving cascade restore metadata). The registry itself is runtime-only; module preference changes do not alter Adapter SQLite state or manuscript Canon.

Verification:
- `node --test tests/test_feature_registry.mjs` — registry dependency, preflight, cascade and failure-state unit tests.
- `python tests/test_authoring_ui_visual_e2e.py` — browser integration tests for Help live unload/rebind, restart-deferred non-unloadable modules and transitive preference reconciliation.

Mandatory bind-target preflight coverage has been added to the `editor`, `workspace`, `help`, `writer-block-helper`, `agents`, `canon`, `continuity`, `details`, `status-board` and `palette` registrations. Their direct event-binding controls and required handler targets are declared in `app.js`; startup verifies those selectors before calling `bind()`. The live browser preflight test asserts that each registration remains active and every declared selector resolves in the actual Authoring Desk DOM. This is targeted coverage, not a claim that every optional feature has complete DOM preflight.


## Frontend module teardown inventory (2026-12-21)

A source-level inventory was run across all 46 JavaScript files under `novelforge_runtime/web/modules`, checking explicit `destroy()` implementations and listener, timer, observer and abort-controller usage. Only three feature modules expose a real teardown method: `help.js`, `scenehud.js` and `writerblock.js`. Their teardown paths are distinct and must remain covered by their respective lifecycle tests. The remaining modules do not expose a teardown contract and must not be treated as live-unloadable; optional modules are restart-deferred by Settings, while required/core modules remain non-disableable.

The inventory found real cleanup obligations in multiple modules, including document/global listeners and debounce timers in Lore, Agents, Mentions, Workspace and Settings; observers and timers in Companion, Modern Layer and Receipts; and event listeners/timers across Navigator, Presets, Editor, Entities, Highlights and other features. A text-level inventory is not a proof that every callback or async request has been released. No placeholder/no-op `destroy()` methods were added. Further live-unload work must be module-specific, retain references to every registered callback, cancel owned timers/observers/requests, and add a browser lifecycle regression before setting the feature unloadable.

The DOM preflight audit remains deliberately separate: `editor`, `workspace`, `help`, `writer-block-helper`, `agents`, `canon`, `continuity`, `details`, `status-board` and `palette` currently declare mandatory selectors. The remaining registered modules were reviewed at their bind paths: guarded optional controls and document-level service modules do not receive speculative required selectors. Guarded optional controls should not be promoted to mandatory selectors. Remaining registrations require individual bind-path review before adding declarations.


## Navigator manuscript metrics and status indicators

The Navigator reuses the existing read-only `GET /api/stats/manuscript?branch_uid=...` response; it does not introduce a second word-count implementation or persist UI-only status. The API's `stats.chapters[]` contains per-chapter totals and nested `scenes[]` entries with accepted-text word counts and `has_accepted`.

- Scene nodes show accepted-text word count and an accepted / no-accepted-text state.
- Chapter and Book nodes aggregate word counts and scene acceptance from the same branch-scoped response.
- Status indicators are semantic: complete (all scenes have accepted text), partial (some accepted), or empty (none accepted). Each indicator has an accessible text label and a tooltip; color is supplemental only.
- Candidate/Draft content is not counted as accepted text. A scene with a Candidate but no accepted pointer remains an unaccepted scene; the UI does not infer Candidate status from a word count.
- Responses are ignored if the selected branch changed while the request was in flight. Missing or partial statistics leave the node metric blank and preserve the existing branch-level unavailable message.

The current dot semantics describe accepted-text coverage only. They do not claim to represent Continuity warnings or every lifecycle state; those require a separate authoritative branch-scoped status payload.


## Companion Pulse — Today Progress

Companion Pulse provides a configurable daily word goal, tracks locally added words by calendar day, displays goal completion and a seven-day sparkline, and renders a selectable-range activity chart. This is a writing-activity metric, not accepted manuscript volume: edits/deletions can make Net Words differ from Added Words, and daily Pulse totals must not be treated as Canon or accepted-text statistics. Per-book progress is a separate Navigator feature and must use the branch-scoped accepted-text statistics API.


## Navigator — Book Progress

Each Book node can store an optional word goal in browser-local preferences. The storage key includes both the active branch UID and the book UID, so goals do not bleed across branches or books. The displayed numerator comes from the existing branch-scoped manuscript statistics response and counts accepted scene text only; Candidate/Draft text and Companion Pulse typing activity are excluded. The native progress element is capped visually at 100% while the numeric accepted-word count remains visible when the target is exceeded. Entering zero clears that one goal. This is a local UI preference, not Canon, manuscript metadata, or a second database.


## Adapter deep audit — 2026-12-21

The modular Adapter was reviewed against its public API, SQLite schema/release constants, branch-scoped storage, lifecycle transitions, Candidate acceptance, Canon proposals, Context Builder, search, analytics and the CI test inventory.

- **Version contract:** `novelforge_adapter.common` is the source of truth for database `SCHEMA_VERSION=0.1.21` and `ADAPTER_RELEASE=0.1.21.0-rc1`. The raw Core output parser's `novelforge_output_contract.SCHEMA_VERSION=0.1.9` is a separate parser-schema version, not the SQLite schema version. The contract smoke check now prints the actual package release/schema rather than historical hard-coded 0.1.4/0.1.6 labels.
- **SQLite transaction ownership:** the Adapter deliberately uses explicit `BEGIN IMMEDIATE` with `isolation_level=None`. On Python 3.12+, it now pins `sqlite3.LEGACY_TRANSACTION_CONTROL` explicitly so a future Python default change cannot silently override the manual transaction strategy. Python 3.11 keeps the compatible `isolation_level=None` path. The transaction wrapper still serializes access with an RLock and thread-local active state.
- **Branch isolation:** branch snapshots/materialization and writing ownership are branch/story scoped; Candidate, accepted-pointer, note/beat, freeform and Agent Report operations check branch ownership. Branch-scoped tombstones hide merged-away scenes without physically deleting their history.
- **Candidate / Canon boundary:** accepting a Candidate verifies its content hash, updates exactly one branch-local accepted pointer under optimistic locking, archives the prior accepted version and records audit provenance. Canon Proposals remain a separate explicit approve/apply workflow; Candidate creation itself does not mutate Canon.
- **Context privacy:** non-POV INIT character cards now recursively remove nested keys indicating knowledge, secrets, private/hidden data, agenda or motive. Public sibling fields remain available. This complements the existing three-axis ledger ACL; it does not turn author pinning into an ACL bypass.
- **Swipe deduplication:** content dedupe now matches the exact swipe-key prefix and segment boundary with `substr()` rather than SQL `LIKE`; swipe UIDs containing `_` or `%` cannot cause an identical fact from a different swipe to be silently skipped. A regression covers `swipeXa` versus `swipe_a`.
- **Search completeness:** FTS5 results remain ranked and branch-filtered, with ledger ACL applied before results are returned. Search now paginates the ranked result set until the requested number of visible hits is reached; the former fixed 4x over-fetch could omit a public hit after a larger run of hidden results. The result limit is capped at 100 and input scope/query types are validated. Point-in-time entity lookup uses case-sensitive `instr()` against the exact `:entity_uid|` idempotency-key segment, avoiding SQL LIKE wildcard and case-folding collisions. FTS pagination uses a stable secondary order (`source_kind`, `source_uid`) for equal BM25 scores, preventing page-boundary duplicates/skips.
- **Analytics input contract:** point-in-time entity state validates branch/entity scope and rejects bool, negative, non-integer or string sequence bounds. Thread audit now applies the same strict optional `max_seq` contract instead of silently ignoring malformed values.
- **Authoring state versions:** scene note/beat creation and archive operations verify exactly one branch `state_version` increment; author-notes audit excludes merged-away/tombstoned scenes and remains read-only.
- **Verification:** focused regressions cover recursive INIT privacy filtering, search pagination beyond 4x hidden results, deterministic BM25 tie ordering, exact entity-ID matching, analytics sequence validation, explicit SQLite transaction mode and swipe UID deduplication. Exact HEAD `9e876674` passed Adapter CI run `50768054910` (55/55 steps) and Visual E2E run `50768055000` (19 responsive UI tests + 6 provider catalog/VRAM E2E tests). The Visual suite includes populated Book Progress accepted-only and fork-isolation coverage. The earlier Navigator `null.forEach` failure was fixed at all three call sites with `querySelectorAll()` and regression assertions.

### Known boundaries

- Agent Reports are immutable branch-scoped auxiliary artifacts and are not copied into forks; they are not Canon or manuscript drafts.
- Search uses a derived FTS5 index; triggers own index maintenance. Rebuild/repair remains a schema/runtime concern, not SearchMixin.
- Context privacy filtering is key-based. It prevents structured nested private fields from being injected but cannot reliably classify arbitrary free-form prose hidden inside a public string field.
- The current schema/release is 0.1.21 / 0.1.21.0-rc1; do not label the parser's independent 0.1.9 version as the database schema.


Python transaction-control reference: [Python 3.14 sqlite3 documentation](https://docs.python.org/3.14/library/sqlite3.html#transaction-control).

## 2026-12-21 — Branch-local manuscript lifecycle

- Added versioned `preview_writing_lifecycle()` / `set_writing_lifecycle()` to the continuity/impact Adapter surface.
- Chapter archive cascades to child Scene lifecycle rows in the selected branch, recording parent UID and each Scene's prior lifecycle state. Restore only reactivates rows marked as archived by that Chapter, preserving independent Scene archives.
- Chapter/Scene content and history remain physical and immutable; no physical-delete route exists. Other branches keep their own lifecycle rows.
- Hierarchy exposes archived restore targets separately; normal Chapter/Scene hierarchy, timeline, continuity projections and editor target reads filter archived state.
- HTTP endpoints: GET `/api/writing/lifecycle-preview` and POST `/api/writing/lifecycle`. POST requires expected version, preview digest and audit reason.
- Preview reports accepted text, Candidate history, notes, beats and scoped Agent Reports. Mutation rechecks digest/version in one SQLite transaction and validates exact trigger-driven version increments.
- Verification is pending against the current PR HEAD; previous Adapter CI does not validate this new block.


### Migration transaction and foreign-key contract

The 0.1.16 / 0.1.17 `writing_audit` CHECK-constraint rebuilds execute inside
`_migrate()`'s explicit SQLite transaction. `PRAGMA foreign_keys=OFF` cannot
disable enforcement once that transaction has started, so the migrations no
longer attempt that ineffective toggle. Schema-wide FK inspection confirms
that no table references `writing_audit`; its rebuild is therefore safe with
foreign-key enforcement left ON. Both rebuilds retain the mandatory
`PRAGMA foreign_key_check` gate. Regression coverage executes both migrations
inside a transaction and checks FK enforcement and referential integrity.

### Ledger dependency-edge ingestion — Adapter 0.1.21

- `Adapter.add_record_dependency(branch_uid, parent_record_uid, child_record_uid, expected_version, reason)` is the canonical normal-authoring edge writer.
- Direction is prerequisite/cause → dependent/effect. Both endpoints must exist, be lifecycle-active and belong to the requested branch.
- The method uses `BEGIN IMMEDIATE`, checks the exact branch `state_version`, and atomically inserts the edge, an append-only `record_dep_audit` row and exactly one branch version increment.
- An exact existing edge is an idempotent no-op: no new audit row and no version bump. The public API does not expose edge update/delete.
- Cycles and self-edges are deliberately permitted; recursive consumers use `UNION` and terminate. Do not add a prohibition without an explicit product decision.
- Standalone Runtime exposes `POST /api/ledger/dependencies`; it requires `branch_uid`, both record UIDs and `expected_version`, accepts an optional non-empty audit `reason`, returns 201 for a new edge and 200 for an idempotent no-op, maps stale versions to 409, malformed requests to 400 and Adapter domain/storage rejections to 422. The HTTP layer does not duplicate endpoint ownership or lifecycle logic.
- `Adapter.preview_record_dependency_impact(branch_uid, record_uid, expected_version, limit=100)` is read-only and version-fenced. It returns the active same-branch prerequisite closure and affected-dependent closure, excludes the target from both result lists, terminates cycles/self-edges with UID-only recursive `UNION`, caps each side at 500 rows and reports truncation. It checks `state_version` before and after the reads and raises `VersionConflict` if the branch changed during the preview.
- Runtime exposes this as `GET /api/ledger/dependencies/impact?branch_uid=...&record_uid=...&expected_version=...&limit=...`; it never applies or persists the preview.
- The Authoring Desk Checks panel contains a separate localized Ledger Dependency Graph preview. `continuity.js` fetches the current branch version, calls the read-only endpoint and discards responses after navigation changes; it renders both closures using escaped text. The existing continuity `/api/impact` report remains a distinct cross-feature analysis and is not relabelled as a complete Canon dependency graph.
- Free-text `ledger.links` remains independent metadata and is not auto-converted into graph edges.
- Migration `_mig_0121` creates the audit table/index and immutable audit triggers while preserving all pre-existing `record_deps` rows. Database-level same-branch/lifecycle edge guards are still deferred pending whole-repository legacy-data and migration-compatibility review.

### Ledger cherry-pick contract — Adapter 0.1.20

- `cherry_pick_ledger_record()` now discovers the full undirected dependency component with a recursive CTE using `UNION`, so cycles terminate and diamond graphs are deduplicated.
- The complete component must belong to the source branch and every record must be active. Cross-branch edges fail closed.
- Entity references map by `(entity_type, normalized_name)`; Event references map by `(seq, content_hash)` and must be active in both branches.
- All records and dependency edges are copied in one transaction. Each new record gets a globally unique UID and deterministic target idempotency key. A pre-existing target row is reused only after an exact non-remapped-field and mapped-reference comparison; conflicting content refuses the operation.
- `cherry_pick_ledger_audit` persists the source-to-target UID map, component fingerprint, timestamp and required reason. Immutable triggers protect the audit trail.
- Repeated requests reuse the recorded mapping only when the source component fingerprint and all target rows/edges still match; no second write or version bump occurs.
- The source branch is never modified. Missing/ambiguous references, foreign branch members, inactive records, key conflicts or incomplete retries abort without partial writes.
- Adapter schema/release: 0.1.20 / 0.1.20.0-rc1.


### SQLiteStore transaction failure and WAL recovery

- `SQLiteStore` serializes an explicit transaction across threads by holding its `RLock` from `begin()` through `commit()` / `rollback()`.
- A failed COMMIT triggers a rollback attempt. Successful rollback preserves store usability; failed rollback marks the store quarantined. Every later `exec`, `query`, `script`, `begin` and non-transaction commit/rollback rejects access with `StorageError`. The lock is released in all transaction-finalization paths; `close()` remains permitted.
- Ledger rollback restoration is retry-safe: absent pre-image rows are deleted idempotently; existing rows are restored by key, with INSERT fallback when absent. A crash during restoration can therefore repeat the operation.
- Startup recovery handles `prepared`, `applied` and `verified` states. `needs_manual` is intentionally terminal for automatic recovery and must remain visible to diagnostics/operator review; it must never be silently auto-committed.
- Durability remains `journal_mode=WAL` + `synchronous=NORMAL`: process-crash consistency is protected, but power loss can lose the latest transaction. Do not claim `FULL` durability or change the setting without a separately tested configuration contract.
- Regression: `tests/test_sqlite_store_recovery.py` verifies successful rollback after COMMIT failure, lock release, and fail-closed quarantine when both COMMIT and ROLLBACK fail.


### Ledger WAL recovery diagnostics

`LedgerMixin.get_recovery_status(limit=20)` is a read-only, payload-free summary of the latest state of each WAL transaction. It reports state counts, unresolved count, and bounded entries for `needs_manual` / other unresolved transactions. Only the small reason string is exposed; `pre_image` and `staged` content is never returned. The Runtime `GET /api/status` response includes this as `adapter_recovery`, so manual recovery conditions are visible to the UI/status consumer rather than silently remaining in SQLite. `needs_manual` remains terminal for automatic recovery. Invalid JSON, a non-object payload, or non-object `staged` / `pre_image` fields are not passed to rollback. Startup appends `needs_manual` with the reason `malformed WAL payload`; the recovery status remains unhealthy and exposes only that reason, never the payload itself. Regression coverage is in `tests/test_ledger_crash_recovery.py`.

### Optional recovery diagnostics in health responses

The standalone GET /api/health endpoint feature-detects get_recovery_status(limit=20). Full Adapter instances expose the bounded WAL summary. Lightweight/legacy adapters without that optional method return adapter_recovery with available=false and ok=null and reason=recovery_diagnostics_unavailable. Unknown is deliberately distinct from healthy and does not turn a health probe into HTTP 500.

### Performance and serialization boundary

The standard library remains the canonical JSON implementation for SHA-256 inputs and persisted Ledger/WAL compatibility. Optional `orjson` and `msgspec` are available only through the `performance` extra for local synthetic benchmarking. The standalone HTTP handler's centralized response serializer is the first isolated production candidate, but no runtime switch is approved until measured gains and contract parity are demonstrated. Runtime diagnostics are small/bounded and are not a priority hotspot. See `docs/PERFORMANCE_DEPENDENCIES_AUDIT_2026-12-21.md`.


### Cross-domain impact preview — Adapter 0.1.21

`LedgerMixin.preview_cross_domain_impact(branch_uid, record_uid, expected_version, limit=100)` is a read-only, version-fenced projection over the existing graph and Canon projections. It keeps the directed `record_deps` closure separate, follows explicit Ledger `entity_uid` / `ref_event_uid` references, resolves Event actors only by exact unique entity UID or normalized name, includes exact-matching active INIT cards, and reports ambiguous/unresolved/stale/cross-branch references without guessing. The Runtime route is `GET /api/impact/cross-domain`; the Checks UI is an HTTP client only and does not access SQLite directly. No schema migration, second graph store, edge writer, or `ledger.links` inference is introduced. Exact-head Adapter/Visual CI is pending; see `docs/CROSS_DOMAIN_IMPACT_GRAPH_2026-12-22.md`.


Cross-domain preview response refinement: the Checks panel has a dedicated target UID field and renders prerequisite/dependent records plus an explicit truncation notice. The API's `truncated.actor_resolution` flag indicates when Event actor entries exceeded the requested cap. These follow-up changes are in `6cd6721` and await exact-head CI; previous complete UI/API/docs HEAD `2e4ef59` passed Adapter and Visual workflows.


Exact-head verification for the cross-domain preview: Adapter CI `50948542928` and Visual E2E `50948543012` passed on code HEAD `693eb4e526b6932791028cae16e2ef92cb9a44a2`. The populated browser scenario uses a temporary real SQLite Adapter and deterministic response fixture; it exercises the Checks disclosure and validates all displayed graph layers. Live Windows/provider smoke testing remains separate.
