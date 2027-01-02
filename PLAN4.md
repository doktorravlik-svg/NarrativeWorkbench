# PLAN4 — verified implementation register and local acceptance

This register separates implementation evidence from verification. It supplements PLAN3/PLAN2 history; it does not replace historical entries. A design or test file alone never makes an item complete.

## Status vocabulary
- DONE / no recheck: code and required checks passed on recorded exact SHA; no operator gate remains.
- DONE / recheck on HEAD: passed on an earlier SHA; rerun after relevant changes.
- PARTIAL: some implementation exists, but production paths or acceptance gates remain.
- NOT DONE: no implementation evidence; design/spec only.
- PROTOTYPE: isolated experiment; production behavior remains unchanged.
- BLOCKED: contract, dependency or approval is unresolved.

Always record source paths, test paths, exact SHA/run, and remaining gate. If a test did not run, say NOT RUN.

## P0 — security, provider and SillyTavern

| Item | Status | Evidence | Remaining gate |
|---|---|---|---|
| ST 1.20.1 + 1.20.2 native loader/provider routes | DONE / recheck on HEAD | 1.20.1 and separate pinned 1.20.2 native-loader/provider-wire smoke jobs PASS in Actions run 53274779890; 1.20.2 source pinned to ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4 | Browser-driven extension with production SQLite ACL, user's daily Windows install and live KoboldCPP remain local-only checks |
| Browser pre-injection authorization | PARTIAL | sillytavern-extension/world-info-preinjection.mjs and unit tests | Real browser + production Adapter/SQLite ACL |
| World Info canonical registry path | DONE / recheck on HEAD | server-plugin/index.mjs, registry path tests and Windows junction/lock suite PASS in run #8747 | User's local ST data-path integration remains a local check |
| Policy lock recovery | DONE / recheck on HEAD | Recovery CLI, owner validation and Windows lock recovery suite PASS in run #8747 | Recovery remains explicit/manual by design; no automatic stale-owner reclamation |
| KoboldCPP local smoke | PARTIAL | tools/test_local_koboldcpp.mjs and loopback fixture | Live local model and Windows CMD |
| Isolated ST runtime smoke | PARTIAL | tools/run_local_st_kobold_smoke.bat | Disposable Windows checkout only |
| Source Policy egress coverage | PARTIAL | typed registry/resolver and selected context/retrieval integrations | Audit prose/export/preview/legacy diff egress |
| Permanent scene delete | DONE / recheck on HEAD | Adapter.delete_scene_permanently, preview digest, complete inventory, blocker list, confirmation, idempotent receipt and route tests in test_book_lifecycle_and_scene_delete.py; contract updated | Browser UI acceptance remains local; shared/immutable rows remain protected |
| Repository deletion guard | DONE / recheck on HEAD | guard and destructive workflow audit PASS in run #8747 | No further CI gate; preserve single-working-branch policy |
| Stage 2B backend (impact graph, blast radius, context pack, HTTP routes, tests) | DONE / recheck on HEAD | `novelforge_adapter/impact_graph.py`, `tests/test_impact_graph.py`; Impact Graph step and full Adapter suite PASS in run #8747 | Stage 2E browser/mobile UI lifecycle acceptance remains open |

## P1 — lifecycle, queue and execution

| Item | Status | Evidence | Remaining gate |
|---|---|---|---|
| Archive/restore | DONE / recheck on HEAD (backend) | Branch-local book/chapter/scene archive/restore, preview digest, independent archive preservation and lifecycle cascade tests pass in run #8747 | Browser Navigator acceptance and local interaction remain open |
| Summary rollup/lineage | DONE / recheck on HEAD | Rollup manifests, source lineage, atomic publication, idempotence and rollback regressions pass in run #8747 | Production dispatcher is tracked separately below |
| Synopsis worker/dispatcher/Safe Runner | PARTIAL | Worker transport, provider pinning, stale-source fencing, retries, quarantine and lease races are covered by tests/test_adapter_0127_summary_queue.py; UI runner and dispatch route exist | Continuous background scheduler/production auto-dispatch acceptance and browser UI remain open |
| Cross-branch placement | PARTIAL | branch visibility and placement foundation | Contract, migration and rollback matrix |
| WAL process-kill recovery | DONE / recheck on HEAD | Process-exit before commit, durable prepared/apply replay, two recovery-process serialization and SQLite snapshot kill/reopen tests pass in run #8747 | No remaining automated gate; user-local acceptance still recommended |
| Impact Preview | DONE / recheck on HEAD (backend) | Complete scene dependency inventory, protected blockers, stale digest/version rejection and permanent-delete route tests pass in run #8747 | Browser/mobile presentation and keyboard acceptance remain open |
| Queue cancellation matrix | DONE / recheck on HEAD (backend) | Pending/retry/leased/cancel/restart, split/merge/move, late completion, expiry and multi-worker races pass in run #8747 | Browser UI cancel/replay interaction acceptance remains open |
| Packaging | DONE / recheck on HEAD for CI; PARTIAL for live Windows | wheel checks in workflow | Disposable Windows install/backup/rollback |


### Narrative Style / Genre status correction — 2027-01-01

The 2026-12-28 Phase 1 note above is historical and is superseded by the current source audit in docs/NARRATIVE_STYLE_CONTROLS_PHASE1.md. Later code added project/branch/chapter/scene scope persistence and inheritance, named custom preset CRUD with revision fencing and import/export, plus deterministic conflict/precedence/token-estimate preview. It is no longer accurate to say all settings are localStorage-only or that custom preset management is absent. Remaining gaps are listed in the table and the refreshed phase document.

## Hybrid Memory — required product track

| Subsystem | Status | Acceptance gate |
|---|---|---|
| Structured memory + FTS5 | PARTIAL | Deterministic retrieval with branch/POV/ACL/lifecycle/revision fences |
| L1-L5 memory map + W5 writing retrieval | PARTIAL | L1 scene state, L2 POV events, L3 INIT/Canon, L4 ACL-filtered knowledge, L5 summaries; supplemental accepted writing retrieval is W5 | Complete provenance/revision map and expanded source-kind tests |
| Semantic/vector retrieval | PARTIAL | Optional local vector channel is called by generation orchestration; sidecar stores hashes/vectors only; final canonical re-read and ACL/POV/revision fence is implemented | Chapter/freeform accepted-pointer and concurrent second-connection tests, local model/quality acceptance and browser acceptance |
| Hybrid ranking/fallback | PARTIAL | RRF across morphology/literal/vector; Auto defaults to lexical; vector unavailability degrades explicitly; final materialization rechecks canonical sources | Full repeated same-corpus model-quality/latency/memory benchmark and expanded race tests |
| Source Map/retrieval inspector | PARTIAL / NOT VERIFIED | Explain inclusion/exclusion without leaking protected content |
| User controls | PARTIAL | UI persists mode, strict POV, budget and limit; read-only dry-run Source Map and exclusion reasons | Thresholds/weights UI, full locale and browser acceptance |
| Generation integration | PARTIAL / SECURITY GATE IMPLEMENTED, VERIFICATION PENDING | Runtime.generate calls opt-in retrieval context builder; project setting defaults off. Latest branch code re-reads selected canonical Ledger/writing sources under one fresh SQLite snapshot, checks captured branch state version, Ledger active/assertion status + ACL, and writing Source Policy/ACL + parent lifecycle/accepted pointer. | Exact-HEAD CI and expanded race tests must verify all source kinds and concurrent branch/source/policy/lifecycle changes; keep opt-in retrieval experimental until passed. |

## Narrative Style and Genre — required product track

| Subsystem | Status | Acceptance gate |
|---|---|---|
| Core style presets | PARTIAL | 15 style IDs and generation composer in narrative_style.py | Recheck catalog-to-runtime consistency and visual acceptance |
| Genre catalog | PARTIAL | 22 genre IDs; advisory style/module mapping in inspect_narrative_style | One genre selector only; no primary/secondary genre or full genre engine activation |
| Narrative style scope + generation | DONE / recheck on HEAD | Project/branch/chapter/scene scope resolver, preview, generation API and runtime composer; see narrative_style_scope and generate_e2e tests | Exact-HEAD full suite and browser scope acceptance |
| Custom author styles | PARTIAL | NarrativeStylePresetStore CRUD, revision/base_revision conflict, import/export; tests/test_narrative_style_presets.py | Dedicated duplicate action and exact-HEAD acceptance |
| Genre/tone composition | PARTIAL | Single genre, 12 tones, intensity and advisory conflict preview | Primary/secondary genre composition and actual genre-engine activation |
| UI selectors/settings | PARTIAL | Device override plus project/branch/chapter/scene scopes; style-policy-controls.js | Exact-HEAD browser/mobile/keyboard and full RU/UK/EN locale acceptance |
| Conflict inspector/token budget | PARTIAL | Deterministic conflict warnings, precedence and approximate token estimate in inspect_narrative_style | Provider-tokenizer/full-prompt budget comparison remains open |
| Literary style dimensions | DONE / recheck on HEAD | 11 validated prose dimensions in composer and Generate UI | Exact-HEAD suite and browser/mobile acceptance |

Style policy must not override Canon/security. Sampling profiles are separate. Distinguish UI Theme, Editor Style, Narrative Style, Genre, Tone, Model Profile and Writing Profile.

## Local acceptance — single source of truth
All operator checks use docs/LOCAL_ACCEPTANCE.md and tools/run_local_acceptance.bat. Outputs go to logs/local-acceptance/<timestamp>/; the Python runner keeps structured report, step logs, sanitized diagnostics and ZIP under data/local_test_runs/.
- Default mode is offline; no model request and no story DB mutation.
- Live KoboldCPP is opt-in and uses a temporary DB.
- ST mode requires an explicitly disposable checkout; unattended mode requires NF_CONFIRM_DISPOSABLE_ST=YES.
- Logs must not contain prompts, prose, credentials, API keys, full endpoint paths or story databases.
- CI launcher tests do not prove Windows CMD, live model, browser or installed ST behavior.

## Evidence ledger
| Date | Branch | SHA | Check | Result | Limitation |
|---|---|---|---|---|---|
| 2026-12-28 | work/novelforge-output-contract-e1-e8 | historical SHAs in PLAN3 | Adapter CI | PASS on those SHAs only | Not proof for later commits |
| 2026-12-28 | same | latest local acceptance harness commit; see branch history | Local Acceptance | NOT RUN in this change | Requires user's Windows environment |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | 997af36c273fb4e10889bb935af6473df8aec66a | Adapter CI run 52406265223 | PASS: adapter-tests (95/95 steps incl. preset HTTP / Markdown nh3 + Chromium E2E), ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for 997af36c only; docs commit recording this row gets its own run |
| 2026-12-29 | same | f906a98c / b96a612b / 997af36c | Local gates (Windows, Python 3.14.11, PYTHONPATH=.) | PASS: test_presets_http 9/9, test_standalone_web 78/78, test_agent_roles 20/20, narrative style 6/6 + 3/3, presets 14/14 + 6/6, lint_gate OK (148 files), complete suite, markdown 9/9 + 6/6 (Chromium), integrity guard OK per commit | Mock provider; live KoboldCPP and installed ST not run locally |
| 2026-12-29 | same | b8a3f58b | Docs-only CI runs 52406841028 (push) / 52406848160 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for 997af36c) |
| 2026-12-29 | same | Stage 1A batch (before commit) | Local gates (Windows, Python 3.14.11, PYTHONPATH=.) | PASS: test_source_policy_http 4/4, test_source_policy_egress 5/5, summary_queue 90/90, standalone_web 78/78, writing_context OK, character_arc 4/4, narrative_knowledge_acl 9/9, cjk_trigram_search 18/18, phase6_export 25/25, record_dependency 18/18, context/retrieval/CJK snapshot 6/6 + 6/6, lint_gate OK (150 files), complete suite PASS, markdown 9/9 + 6/6 | Exact-HEAD CI recorded after push; legacy out-of-CI drift in test_analytics/test_runtime_observer_integration/test_phase7_scenesplitmerge/test_phase7_highlights_e2e noted in Plan.md |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | fd00e26ad986e93bac5211cd836371274b14a8f9 | Adapter CI run 52409773142 (push) / 52409779080 (PR) | PASS: adapter-tests 96/96 steps (incl. new Source Policy HTTP/egress step), ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for fd00e26a only; docs commit recording this row gets its own run |
| 2026-12-29 | same | 38295355cdacffcf8e46b15ba5a41d4dcb147afa | Docs-only CI runs 52410341463 (push) / 52410350111 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for fd00e26a) |
| 2026-12-29 | same | Schema 0.2.9 batch (before commit) | Local gates (Windows, Python 3.14.11, PYTHONPATH=.) | PASS: test_schema_029_event_actor_resolutions 4/4, test_adapter_015_migration OK, source policy foundation/http/egress 9+4+5, summary_taint 6/6, record_dependency 18/18, placements 11/11, cjk_trigram 18/18, summary_queue 90/90, standalone_web 78/78, ledger_crash_recovery 15/15, lint_gate OK (151 files), complete suite PASS | Exact-HEAD CI after push; pre-existing Windows/out-of-CI failures in test_ledger_actor_resolution_negative and test_sqlite_snapshot noted in Plan.md |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | 0887fab28c4d85d918df32b34aad793bb25850d6 | Adapter CI run 52413544487 (push) / 52413554190 (PR) | PASS: adapter-tests 96/96 steps (schema migration incl. test_schema_029_event_actor_resolutions, Source Policy HTTP/egress), ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for 0887fab2 only; docs commit recording this row gets its own run |
| 2026-12-29 | same | 46cd683ef3725a52cda8b2b0409a224102ce8624 | Docs-only CI runs 52414102807 (push) / 52414108700 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for 0887fab2) |
| 2026-12-29 | same | Schema 0.2.10 batch (before commit) | Local gates (Windows, Python 3.14.11, PYTHONPATH=.) | PASS: test_book_lifecycle_and_scene_delete 5/5, schema_029 4/4, migration OK, placements 5+11, source policy 9+4+5, summary_taint 6/6, writing hierarchy/state/drafts/branch/provenance OK, export 25/25, cjk 18/18, record_dependency 18/18, standalone_web 78/78, summary_queue 90/90, lint_gate OK (152 files), complete suite PASS | Exact-HEAD CI after push; phase7_scenesplitmerge keeps the same 8 pre-existing errors |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | d64bbfd6c08f7a12da7224f6ade22a34979de481 | Adapter CI run 52453326122 (push) / 52453330924 (PR) | PASS: adapter-tests 96/96 steps (schema migration incl. test_book_lifecycle_and_scene_delete), ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for d64bbfd6 only; docs commit recording this row gets its own run |
| 2026-12-29 | same | be823c1c981eae4b79454e6acd097a66306bde0d | Docs-only CI runs 52453755905 (push) / 52453762040 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for d64bbfd6) |
| 2026-12-29 | same | Stage 1B batch (before commit) | Local gates (Windows, Python 3.14.11, PYTHONPATH=.) | PASS: test_summary_taint 11/11, test_summary_taint_http 4/4, source_policy foundation/http/egress 9+4+5, memory_queue_schema OK, summary_queue 90/90, schema_029 4/4, book_lifecycle 5/5, sillytavern_worker 7/7, writing_context OK, standalone_web 78/78, lint_gate OK (153 files), complete suite PASS | Exact-HEAD CI after push |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | 9a901d78006465e22fba4b8079031de5f4c34248 | Adapter CI run 52456312545 (push) / 52456319226 (PR) | PASS: adapter-tests incl. new "Test Summary taint and author-only purge HTTP routes" step, ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for 9a901d78 only; docs commit recording this row gets its own run |
| 2026-12-29 | same | 184f3ef38e11f856381ef13beab7d5a6aa9f0c23 | Docs-only CI runs 52456721137 (push) / 52456727604 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for 9a901d78) |
| 2026-12-29 | same | Stage 1D batch (before commit) | Local gates (Windows 11, Node 26.15.0, Python 3.14.11, PYTHONPATH=.) | PASS: live ST 1.20.1 smoke (real authorize + TOCTOU + overlap + abort + wire captures), node world-info suites 46/46, Windows recovery pattern 3/3, test_world_info_policy_lock 8 pass (1 pre-existing Windows-only lock-replace failure, 1 symlink skip), test_sillytavern_worker 7/7, preinjection_patch 3/3, policy_contract 6/6, local_acceptance_launcher OK, real CMD `tools\run_local_acceptance.bat st` exit 0 + `git apply -R` clean | Exact-HEAD CI after push; browser-extension live load and native ST ACL enforcement still not claimed |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | d19777527bd558406e5d5e8360431daff750bd6d | Adapter CI run 52459440639 (push) / 52459445095 (PR) | PASS: adapter-tests, ST 1.20.1 plugin-loader smoke (updated live authorize/TOCTOU/overlap/abort + capture-provider; patch apply/rollback), Windows cross-process incl. recovery-specific Node tests | Exact-HEAD proof for d1977752 only; docs commit recording this row gets its own run |
| 2026-12-29 | same | 0428d4920901899ec8e5e18873e556eb1aca37a0 | Docs-only CI runs 52459787494 (push) / 52459794510 (PR) | PASS | Docs-only commit (Plan.md + PLAN4.md record for d1977752) |
| 2026-12-29 | same | Stage 2B HTTP actor resolutions batch (before commit) | Local gates (Windows 11, Python 3.14.11, PYTHONPATH=.) | PASS: test_event_actor_resolutions_http 2/2, schema_029 4/4, record_dependency_ingestion 18/18, source_policy_http 4/4, summary_taint_http 4/4, book_lifecycle 5/5, standalone_web 78/78, lint_gate OK (154 files), complete suite PASS | Exact-HEAD CI after push |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | 33eec0246bfe07cdf1f16e5dfbaddc48c6d5b919 | Adapter CI run 52461665416 (push) / 52461670958 (PR) | PASS: adapter-tests incl. new "Test Event actor resolution HTTP routes" step, ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for 33eec024 only; docs commit recording this row gets its own run |
| 2026-12-29 | same | Stage 2A Book lifecycle UI/hierarchy batch (before commit) | Local gates (Windows 11, Python 3.14.11, PYTHONPATH=.) | PASS: test_book_lifecycle_and_scene_delete 5/5 (book archive/restore hierarchy, archived Book entry, direct child restore blocked, independent scene), test_authoring_ui_js PASS (book UI/preview/VersionConflict contract), test_ui_i18n 16/16 (incl. added navigator.export.povRequired), test_standalone_web 78/78, test_authoring_lists OK, test_writing_hierarchy_api PASS, Chromium visual E2E navigator book archive/restore + VersionConflict re-preview PASS, lint_gate OK (154 files) | Exact-HEAD CI after push; lifecycle snapshot completeness (Canon/Ledger/outbox/rollup invalidation) still open |
| 2026-12-29 | work/novelforge-output-contract-e1-e8 | 6ca1b70f455b5f53833a28b8ec8c33d7931a6230 | Adapter CI runs 52465658752 (push) / 52465665659 (PR) | PASS: adapter-tests incl. book lifecycle hierarchy + Navigator archive/restore + VersionConflict re-preview, ST 1.20.1 plugin-loader smoke, Windows cross-process | Exact-HEAD proof for 6ca1b70f only; docs commit recording this row gets its own run |

## Change-control rules
1. Work only in work/novelforge-output-contract-e1-e8. No new branch, merge, rebase or main push without explicit request.
2. Keep historical entries; append dated current-state blocks.
3. Batch implementation, docs, tests and launcher; run combined suite after the batch.
4. Every status update names files, tests, SHA and CI run.
5. Mark unrun checks NOT RUN; synthetic fixtures remain labeled synthetic.
6. UI source is not UI acceptance; mock provider is not live KoboldCPP acceptance.


## Narrative Style / Genre runtime phase 1 — 28.12.2026

- [x] Added bounded deterministic prose-guidance composer: novelforge_runtime/narrative_style.py.
- [x] Wired optional narrative_settings through Runtime.generate, HTTP /api/generate validation and candidate generation provenance.
- [x] Added Generate-panel controls for 15 literary styles, 15 genre labels, tone, intensity, 11 adjustable prose dimensions and bounded custom note.
- [x] Added browser local-device persistence, reset, and forwarding for standard, multi-variant and continue generation.
- [x] Added tests/test_narrative_style.py and tests/test_narrative_style_ui_contract.py; wired both into Adapter CI.
- [ ] Tests/CI on exact final SHA: NOT RUN / no run returned yet. Browser visual, mobile, RU/UK localization and live generation acceptance: NOT RUN.
- [ ] PARTIAL: settings are local-device only; project/branch/chapter/scene scopes, custom-profile CRUD/versioning, full genre-preset module activation, conflict inspector and token-budget comparison remain open.

## Hybrid Memory source audit — 28.12.2026

- [x] Confirmed pure RRF and fail-closed retrieval boundary exist: novelforge_runtime/hybrid_retrieval.py, retrieval_boundary.py.
- [x] Confirmed experimental SQLite bridges for ledger and accepted writing/summary sources exist: retrieval_ledger_bridge.py, retrieval_writing_bridge.py, with dedicated real-Adapter tests.
- [x] Confirmed offline FTS5 baseline and optional Blink/Shimmer model ranker/verification/benchmark are isolated experiments.
- [ ] NOT DONE: no production Hybrid Memory retrieval orchestration is connected to Runtime._build_context / final generation. Existing bridges are documented as experimental/read-only. Do not label Hybrid Memory production-complete.
- [ ] Remaining: broaden source kinds and L1-L5 mapping; production-safe retrieval orchestration; strict POV/ACL/lifecycle/revision fences across every source; FTS/semantic fallback state; user settings; Source Map/inspector; end-to-end prompt inclusion tests and benchmark acceptance.


## Current verification checkpoint — 28.12.2026

- Narrative Style / Genre code and focused test wiring are included in commit chain ending at `93b442b4d953587c4abfe0de56564a7085fc7ebc`; Adapter CI run `52390962716` was observed IN_PROGRESS (adapter-tests, pinned ST 1.20.1 smoke and Windows cross-process jobs). Do not mark PASS until all jobs finish.
- Documentation synchronization commits: PLAN3 `29658ec8ae6ec9ec46ff3cb96fc15ddd94651551`, README RU/EN/UK and Plan.md updates through `e7088e39f9fa78f5049ed2cd2d32e72826123d05`.
- Exact final documentation HEAD and any later CI rerun still require checking. Windows local BAT, browser visual, mobile, live KoboldCPP and real disposable ST operator checks are NOT RUN here.


## CI failure triage — 28.12.2026

- Adapter CI run 52390962716 found one focused unit-test assertion mismatch: composer correctly emitted `pacing intensity: 35/100`, while the test expected `pacing: 35/100`.
- Corrected the test expectation in commit 411a6a7109c348e9c61e713ddb3f2525c9916af3; implementation behavior was not weakened or changed.
- Rerun exact-HEAD CI is pending. Earlier run remains FAIL and must not be represented as PASS.

- Corrected-test CI run `52391207409` (run #8402) for `411a6a7109c348e9c61e713ddb3f2525c9916af3` completed: pinned SillyTavern 1.20.1 native plugin-loader smoke PASS; Windows cross-process storage PASS; Adapter job FAIL at `tests/test_local_test_runner.py::test_st_kobold_batch_routes_and_unattended_safety`. The focused style tests and prior Adapter steps passed; later Adapter steps were skipped.
- Root cause: the test used double-escaped regex tokens (`\\s`, `\\bgoto`) in raw Python strings, so it failed to recognize valid batch labels/routes. Corrected only the test regex in commit `f1713fe48faee911fafb356aabd80b9b018128c4`; production BAT behavior was not changed.
- Exact-HEAD CI for `f1713fe48faee911fafb356aabd80b9b018128c4`: NOT RUN / awaiting workflow creation and completion. Do not mark Adapter regression PASS until it finishes.


## Current HEAD re-audit — 2027-01-01

Audit baseline before corrections: `30d5915b32a1e902063f6206fa80cffeea9c7723` on `work/novelforge-output-contract-e1-e8`. Compared with prior checkpoint `858ce2a835823bcc8fc5290d603fcf9987cff258`: 141 commits ahead, 0 behind, 275 changed paths. No branch switch, merge, rebase or main modification.

### Newly present implementation (source existence confirmed; not all runtime acceptance is complete)

- Web/server decomposition R1-R4p: `novelforge_runtime/web.py` delegates to extracted feature modules; exporter split into common/EPUB/Office modules; preset SillyTavern import/export helpers extracted.
- Stage 6.1/6.2: Feature Registry required-element audit, Generate panel compaction and prompt-history guard, author context menu, candidate auto-load/quick chapter target/Save & Accept/next chapter, manuscript accepted-vs-candidate statistics, Impact Preview clarity/responsive accordion work, Entity Registry alias management and pre-compile preview, Synopsis/Memory Runner settings and queue UI.
- Stage 6.4/6.8 latest commit: KV-cache deterministic-prefix regression, Quick Switcher two-pane/ARIA work and Help locale updates. These source changes were present on the audited HEAD; exact-HEAD tests were blocked by earlier workflow failures and are not promoted to PASS.
- Adapter decompositions include analytics, branch cherry-pick, continuity review, impact graph, ledger impact preview/purge, memory queue worker/rollup, and event actor resolution modules. Existing facades remain in place.
- Schema/runtime code reports Adapter schema `0.2.11`; README metadata was updated. `pyproject.toml` and CI had stale `0.2.10` labels, corrected in this audit.

### Exact-HEAD CI evidence before corrections

Run #8680, SHA `30d5915b32a1e902063f6206fa80cffeea9c7723`:
- Windows cross-process storage: PASS, including policy lock recovery and WAL snapshot/FTS identity steps.
- Adapter tests: FAIL at “Verify editable package installation and release metadata”; the assertion hard-coded `SCHEMA_VERSION == '0.2.10'` while runtime exports `0.2.11`. Later Adapter tests were skipped; no full regression result.
- Pinned SillyTavern 1.20.1 native plugin-loader smoke: FAIL at the real `/world-info/authorize` probe. The server started and both native plugins loaded; the Adapter-backed authorization decision was denied.
- These failures are not historical noise and must remain in the evidence ledger until a corrected exact-HEAD run passes.

### Corrections applied after run #8680

- `sillytavern-server-plugin/world-info-host.mjs`: host snapshot entry digest now canonicalizes the complete activation-relevant entry (excluding only `source_policy` and `host_revision`) in the same shape as Python `world_info_source_digest()`, rather than hashing only `[uid, content]`.
- `tests/test_world_info_host_snapshot.mjs`: added a fixed cross-runtime digest vector with activation fields; expected SHA-256 is `1d9f2406d14dc5c302e51afa02447c2a7bc0cb7233ba0ac4bf2d6444165e5a64`.
- `pyproject.toml`: package description now names Schema 0.2.11.
- `.github/workflows/adapter-tests.yml`: editable-install schema assertion now expects 0.2.11.
- Fix commits: `6a1314a0af815ba8f2326b5cdfc2c7938f32e047`, `e459cc6e0c2139c90ed3a48344dfb96e3de9d17c`, `cb0d2a45d6bf6ccf04427bf8d0c4d4c2d0c672f9`, `519c9c2b9ddcc4f7ee11492587291cc742e62822`.
- Tests have not yet run on these corrections. Do not mark either regression fixed/verified until exact-HEAD CI completes.

### Reclassified tracks after source inspection

- Retrieval orchestration is called by `Runtime.generate()`; `auto` resolves to lexical by default, semantic/hybrid are optional local-vector modes, and the default project setting is off. The 2027-01-02 implementation now re-reads canonical selected sources under one final SQLite snapshot and checks branch revision, Ledger lifecycle/ACL, and writing Source Policy/ACL plus active parent lifecycle/accepted pointer. Keep Hybrid Memory PARTIAL / experimental until exact-HEAD CI and source/policy/lifecycle/branch race tests pass.
- Retrieval preview endpoint/UI, mode/budget/strict-POV metadata settings, vector sidecar, model verification and fallback code exist. Their existence does not prove browser acceptance, model quality, or zero-TOCTOU leakage. The retrieval runbook's synthetic benchmark is not production acceptance.
- Module-context generation code is called by `Runtime.generate()` through `build_generation_module_context()`, and generation-injection tests exist. This conflicts with `docs/MODULE_CONTEXT_INJECTION_DESIGN.md`, which records an explicit advisory-only/no-runtime-wiring decision. Treat module-context injection as BLOCKED pending reconciliation of the approved design and current code; do not describe it as merely a preview or silently treat it as approved.
- Narrative Style/Genre controls and generation wiring remain PARTIAL: local-device persistence and generation composition exist, but profile CRUD/versioning, all requested scopes, complete genre engine activation, conflict/token inspector and full locale/browser acceptance are not demonstrated as complete.
- Impact Preview and Synopsis/Memory Runner now have real UI modules and routes. Their end-to-end lifecycle, complete inventory, provider pinning, cancellation/retry races and live acceptance remain open.
- Packaging is PARTIAL until the editable-install assertion and wheel-from-outside-checkout gate both pass on the corrected HEAD. The failed run did not reach the wheel gate.

### Outstanding high-priority verification

1. Re-run the pinned ST 1.20.1 native runtime smoke after digest parity correction; include authorized, denied, replay, host TOCTOU and provider-wire checks.
2. Re-run editable install, wheel isolation and the complete Adapter suite after schema assertion correction.
3. Extend the new final-materialization tests to cover writing-source lifecycle/accepted-pointer and Source Policy revocation, Ledger ACL/lifecycle revocation, stale branch revision and concurrent second-connection writes in one storage snapshot.
4. Resolve the module-context design/implementation conflict against the explicit advisory-only decision.
5. Audit extracted R4 modules for package/wheel inclusion, route registration, duplicate handler behavior and import cycles; static source extraction alone is insufficient.
6. Run current browser/mobile/keyboard/locale checks and the Windows local acceptance BAT on the user's disposable environment; these remain NOT RUN here.


### CI follow-up after the 2027-01-01 corrections

- Run #8692 on `88673e8ed21dd0501ee3c6e25b69e35d467662b5`: Windows cross-process PASS; pinned SillyTavern 1.20.1 native smoke PASS; editable install, wheel isolation and wheel smoke PASS; narrative style composition/UI contract PASS. Adapter then failed at the schema migration step because `tests/test_adapter_0123_memory_queue_schema.py` still called three deleted procedural functions from its `__main__` block. The full regression and subsequent steps were skipped.
- Removed the three stale calls in `d066a877b47751e44f965c8333ae671c0a5ebcbd`. Run #8700 reached the schema migration step successfully and passed it, as well as Source Policy, Summary taint and earlier suites. It then failed at Impact Graph because the workflow invoked `python -m pytest` although the test file uses standard-library unittest and pytest is not an installed dependency. The full regression and later checks were skipped.
- Changed the workflow to invoke `PYTHONPATH=. python tests/test_impact_graph.py` in `fc45b11796d269ef0640769d09f7c090415f579c`; renamed the stale test method label from 0.2.10 to 0.2.11 in `2c67608fccca2520c48094133dfd9abc45b951ea`.
- Run #8707 for `fc45b117...` and run #8709 for `2c67608...` are the next verification gates; at this update both are queued/in progress. Do not mark full Adapter regression PASS yet.
- The old `SKILL.md` deletion is a move, not loss: current tree contains `.agents/skills/novelforge-ui/SKILL.md` and `.agents/skills/novelforge-adapter/SKILL.md`. The other 51 removed paths since the 2026-12-28 checkpoint are historical local-test logs/screenshots, two generated ZIPs, three old local test artifacts/notes and the obsolete 0.1.4 SQL fixture; no production Python/JS module is listed as removed. The old visual-bug notes were generated local artifacts, not a maintained source module; verify any still-relevant UX items through current UI tests and local browser acceptance.
- Current source documentation was refreshed: Narrative Style phase document and RU/EN/UK README now describe scope persistence, custom preset CRUD/revision/import/export, preview conflicts/token estimate and the opt-in-but-not-yet-production-safe Hybrid Memory generation path.

- Run #8707 (`fc45b117...`): Windows cross-process PASS; pinned ST 1.20.1 native smoke PASS; Impact Graph step PASS after switching from undeclared pytest to the file's unittest runner. Adapter then exposed one more stale direct test call in `tests/test_adapter_018_writing_state.py`; its old schema migration function no longer exists. The subsequent run #8724 includes the replacement and all previously identified writing-state/draft/context/provenance entrypoint corrections.
- Run #8724 (`e504add5...`): Windows and ST native smoke PASS; package/wheel and earlier Adapter checks PASS; the run advanced through Writing Context and then failed at Quick Idea Inbox due another removed function call (`test_schema_0119_migrates_existing_freeform_audit_rows`). Replaced it with the still-defined `test_old_schema_version_rejected_fail_closed` in `6906f5262377f5e9fba162651e7ca77cabe02df7`.
- Added a regression guard in `tests/test_local_test_runner.py` that checks the direct procedural test entrypoints against all top-level test functions in the versioned Adapter suites and Quick Idea Inbox; current list is checked for missing and undefined calls. Extended in `37565e0d7188d111110ab92f3c5d60ba6e19cc65`.
- Other procedural runner corrections: `test_adapter_018_writing_state.py` now runs the old-schema fail-closed test; `test_adapter_019_writing_drafts.py` replaces the removed migration call with its current schema guard; `test_adapter_0110_writing_context.py` now invokes all 17 defined tests; `test_adapter_015_provenance.py` now invokes its previously omitted swipe-delete regression. Their exact source commits are recorded in branch history; run #8724 confirmed these files progressed without failing before Quick Idea Inbox.
- Current CI after these corrections is pending on the newer commits. Full regression, compatibility checker and contract smoke remain NOT VERIFIED until the final job completes.

## Final current-code verification — 2027-01-01

- Run #8747 on code HEAD `8929ea611e0bbedab71b7299166908a9df96c728`: **all three jobs PASS**. Adapter job completed all 101 steps, including package/wheel isolation, focused narrative style tests, local-runner/procedural-entrypoint guard, World Info/Source Policy/ACL, durable queue, Impact Graph, branch placement, retrieval boundary tests, Writing hierarchy/state/drafts/context, Quick Idea Inbox, provenance, Branch Manager, Ledger crash recovery, full regression suite, compatibility checker and contract smoke. Pinned SillyTavern 1.20.1 native loader smoke PASS; Windows cross-process storage, World Info lock recovery and WAL snapshot/FTS identity PASS.
- The branch HEAD advanced after that run to `ebd9f298267e4abd3d9090fd1277f0d954827999`. Compare shows only five changed paths: PLAN3.md, PLAN4.md, Plan.md, SCENE_PERMANENT_DELETE_CONTRACT.md and a test module docstring. No executable behavior changed after the passing code SHA; exact latest docs-only rerun may still be queued.
- The run used the default workflow input with Playwright/UI acceptance disabled. Browser visual, mobile, keyboard interaction and full RU/UK locale acceptance remain NOT RUN. User-local Windows BAT, live KoboldCPP model and daily/disposable SillyTavern checks also remain NOT RUN.
- Reclassified P0/P1 backend work based on current source and passing tests: permanent scene delete is implemented; branch-local archive/restore is implemented; process-kill WAL recovery is implemented and tested; queue cancellation/late-result fencing is implemented and tested; Impact Graph backend is implemented. Cross-branch move/rollback and continuous production Synopsis auto-dispatch remain PARTIAL.
- Hybrid Memory remains PARTIAL despite the opt-in generation path: final materialization still uses earlier snippets instead of a fresh canonical source/ACL/lifecycle/revision read. Module-context generation remains BLOCKED by the advisory-only design decision documented in docs/MODULE_CONTEXT_INJECTION_DESIGN.md.



## Hybrid Memory exact-state reconciliation — 2027-01-02

**Status: PARTIAL / experimental; not production-safe yet.** The 2026-12-27 design document is the historical architecture baseline; the later implementation and runbook now supersede its opening “pure RRF prototype only” status.

Implemented evidence:
- [x] Pure deterministic RRF and fail-closed boundary: `novelforge_runtime/hybrid_retrieval.py`, `retrieval_boundary.py`.
- [x] FTS morphology/literal channels and scoped Adapter search with canonical reads and ACL / Source Policy checks.
- [x] Optional local vector channel with verified local model, hash/policy-digest sidecar (no source text), scoped eligible IDs and explicit lexical degradation when unavailable.
- [x] Retrieval orchestrator, preview endpoint/UI, mode/strict-POV/budget/limit settings, Source Map/drop reasons and opt-in generation call path exist.
- [x] L1-L5 retrieval mapping documented in `docs/HYBRID_RETRIEVAL_RUNBOOK.md`; L1-L3 are structural context, L4 ledger facts, L5 accepted writing sources.
- [x] Synthetic retrieval benchmark harness and previous Estaran synthetic smoke/extended reports exist. User-local P2 morphology/short-query report dated 2027-01-02 is now recorded in the runbook.

Still open:
- [x] Implemented the first final-materialization fence: generation now checks the captured branch state version and re-reads selected canonical Ledger/writing source text under one fresh SQLite snapshot; Ledger active/assertion status + ACL and writing Source Policy/ACL + active parent lifecycle/accepted pointer are rechecked before prompt assembly.
- [~] Added generation regressions proving cached preview snippets are ignored, branch revision changes drop all candidates, and ACL revocation after preview prevents injection. Exact-HEAD CI is pending. Still add dedicated writing-source tests for Source Policy revocation, accepted-pointer/parent lifecycle and branch placement, plus concurrent second-connection mutation coverage. Keep Hybrid Memory PARTIAL / experimental until these pass.
- [ ] Validate that L1-L5 layer mapping is complete against every supported source kind and that provenance / revision is preserved in Source Map and generation metadata.
- [ ] Full Hybrid benchmark gate: same-corpus FTS, dense, sparse and RRF comparison on repeated runs, representative RU/UK/EN/JA/ZH queries, hard negatives/no-answer, branch/stale/secret decoys, p50/p95, memory/index size and rebuild cost. Zero leakage required.
- [ ] Browser UI, full locale, settings persistence and Source Map explanation acceptance remain separate from backend implementation tests.
- [ ] Module-context injection remains BLOCKED by the advisory-only design decision in `docs/MODULE_CONTEXT_INJECTION_DESIGN.md`; do not conflate it with Hybrid Memory retrieval or treat the runtime call as approved.

**Benchmark distinction:** `p2_report_20270102_101808.json` is a 32-document synthetic Adapter morphology/short-query run with 13 result records. It tests Lane A morphology and Lane B short/CJK literal fallback; it is not a Hybrid Memory vector/RRF benchmark and does not close any Hybrid Memory production gate. Full measurements and limitations are in `docs/HYBRID_RETRIEVAL_RUNBOOK.md`.

### Hybrid Memory layer correction — 2027-01-02

The source-level audit corrected an actual namespace mismatch: ContextMixin L5 means accepted summaries, not accepted drafts/notes. L3/L4 are differentiated within Ledger by rec_type and epistemic_role. The supplemental retriever now excludes L3 Canon and unclassified Ledger rows, admits only L4 knowledge rows, and labels accepted writing/notes as W5. See the dated correction in remaining-plan-2-3-4-consolidated.md and docs/HYBRID_RETRIEVAL_RUNBOOK.md. New regression tests are committed; exact-HEAD CI for this correction remains pending.

## Module Context policy — advisory-only (2027-01-02)

<badge label="BLOCKED for generation injection" color="warning" /> The recorded decision remains advisory-only. A source audit found and removed an unintended Runtime.generate() call that appended Module Context despite the design-only contract. Runtime no longer imports/calls the builder; preview_module_context and /api/module-policy/context-preview remain inspection-only. Regression: tests/test_standalone_runtime.py verifies no builder call and no [Module Context] prompt block. Exact-HEAD CI pending. Do not re-enable injection or missing_required blocking without a new explicit approval.

### Hybrid final materialization regression expansion — 2027-01-02

- [x] Added chapter accepted-pointer revocation after preview.
- [x] Added freeform accepted-pointer revocation after preview.
- [x] Added a real second SQLite connection that advances the branch revision after preview; generation must drop all candidates as `stale_branch_revision`.
- [ ] Exact-HEAD adapter CI for these tests is pending. Broader multi-connection source-policy and lifecycle stress coverage remains open.


## UI continuation — async Lore rendering and CI contract repair — 2027-01-02

- [x] Fixed the Lore first-load race: branch navigation now renders the empty/loading state immediately and renders again when the shared continuity-index request settles, guarded by the still-active branch UID. This preserves the single continuity-index source and does not add a second fetch or duplicate entity model.
- [x] Updated compact-UI browser tests to open the Quick Idea disclosure and the relevant Inspector group before interacting with nested controls. The UI remains collapsed by default; the tests now exercise the intended interaction path rather than treating hidden controls as visible.
- [x] Corrected the SQLite footer source-contract assertions to check the actual statusboard.js implementation and the localized databaseReady / databaseUnavailable / databaseUnknown keys. No runtime status behavior was changed in this test-only correction.
- [x] Updated Author Voice Drift E2E to allow the read-only /api/narrative-style-presets/list request while still requiring exactly one /api/agent-roles/run request and rejecting other POST paths (no report save or manuscript/Canon mutation).
- [x] Added API-backed fixture assertions and browser diagnostics to the Lore Audit E2E so a future failure distinguishes continuity-index data, hierarchy ordering and UI rendering.
- [x] Added the existing Archive / Restore lifecycle explanation to the built-in Help manuscript section in all eight shipped locales, using each locale's existing translated lifecycle copy.
- [~] Earlier exact-HEAD CI exposed stale UI assertions and the Lore async render race. The latest backend and visual runs after the Lore fixture and Help corrections are pending; do not mark this package CI-green until both complete.
- [x] Pinned SillyTavern 1.20.1 and 1.20.2 native-loader/provider-wire jobs passed on the preceding UI source run; latest exact-HEAD runs are still pending. Local installed SillyTavern + KoboldCPP operator acceptance remains separate.
- [ ] Remaining browser acceptance: Lore Audit dormant-entity output, responsive/focus/contrast, keyboard-only, locale switching and local Windows acceptance.

## Hybrid Memory / WAL Recovery / Safe Runner — continuation audit (2027-01-02)

This checkpoint records a source-level audit of the current work branch. It does not promote partial implementation to production-ready status. The historical consolidated plan path `docs/remaining-plan-2-3-4-consolidated.md` is not present at that path on this branch; the active status register is PLAN4.md, while PLAN3.md and the historical adapter specification remain traceability sources.

### Hybrid Memory

- [x] Confirmed the generation retrieval integration is opt-in and defaults to `off` in `novelforge_runtime/retrieval_orchestrator.py::resolve_retrieval_settings`; no unexpected embedding/model load in Auto (Auto remains lexical).
- [x] Confirmed supplemental retrieval distinguishes deterministic L3 Canon from ACL-filtered L4 knowledge and W5 accepted-writing retrieval. Vector index is not an authorization authority; it stores hashes/vectors and canonical text is re-read.
- [x] Confirmed final generation materialization checks the preview branch state version in a fresh SQLite read snapshot, re-reads Ledger/writing sources, reapplies ACL/Source Policy and lifecycle/accepted-pointer checks, and fails closed on stale or unavailable sources.
- [x] Confirmed RP-like generation forces strict POV in the retrieval builder.
- [x] Follow-up source audit confirmed the main structured builder in `novelforge_adapter/context.py::ContextMixin._collect_base_context_candidates` and `build_context`: L1 active scene_state; L2 active ordered events filtered by POV/participants; L3 active INIT cards and non-knowledge Ledger Canon; L4 Ledger knowledge after ACL/narration/reveal checks; L5 summaries, suppressed when hidden knowledge/author-only taint makes unredacted summaries unsafe. L6 is SillyTavern World Info below Canon. `build_context` runs inside one SQLite read snapshot.
- [~] Main L1–L5 assembly is implemented, but the full provenance/revision acceptance matrix and every source-kind lifecycle/ACL regression are not yet proven. W5 accepted-writing retrieval is supplemental and must not be relabelled as L5.
- [ ] Add explicit missing/inactive/tombstoned, branch/POV, source revision, summary-taint and reveal-rule tests for each layer; verify Source Map reports precise inclusion/exclusion reasons without protected-text leakage.
- [ ] Add second-connection races for branch revision, Ledger lifecycle/assertion/ACL, writing source revision, accepted pointer, parent lifecycle and source-policy changes between preview and final materialization.
- [ ] Add chapter/freeform accepted-pointer and every supported source-kind coverage; inspect Source Map inclusion/exclusion without protected-text leakage.
- [ ] Run repeatable same-corpus local vector quality/latency/memory benchmark and local model acceptance. Keep semantic/vector retrieval opt-in until those gates pass.
- [ ] Keep retrieval generation integration experimental/opt-in until exact-HEAD CI covers the complete matrix. No broad L1–L5 completion claim.

### WAL / startup recovery

- [x] PLAN3 historical evidence records process-exit and SQLite kill/reopen coverage, prepared/apply replay, idempotent recovery and two recovery-process serialization in the exact run #8747 baseline (2027-01-01).
- [~] PLAN4 current status remains DONE / recheck on HEAD for the covered WAL process-kill matrix; this does not automatically cover every staged-record shape, all commit/ack windows, multi-record partial replay, changed source versions or every platform/filesystem.
- [ ] Re-run the focused crash/recovery tests and Windows cross-process storage suite on the current final code SHA after the present branch changes.
- [ ] Preserve fail-closed behavior for malformed/incomplete staged records, missing branch/version, mismatched pre-image, changed source version and ambiguous lock ownership; never convert unknown state into automatic rollback or replay.
- [ ] Verify recovery is idempotent after repeated restart and that integrity_check, foreign_key_check, branch version and subsequent writes remain correct after every injected crash point.
- [x] Preserve the operator-only World Info policy-lock recovery boundary: exact device/inode/nonce, same-host definitely-dead PID and exclusive recovery coordination; no age-only or automatic stale-lock reclamation.
- [ ] Keep interrupted `.recovery` coordination files an explicit operator-resolution case; do not silently reclaim them.

### Synopsis Dispatcher / Safe Runner

- [x] Confirmed `novelforge_adapter/chapter_synopsis_worker.py` processes an already-claimed task only; it validates the exact input snapshot hash/size before transport, heartbeats the lease, and relies on completion-time source/pin fencing. It does not start a scheduler.
- [x] Confirmed `NovelForgeRuntime.run_claimed_chapter_synopsis` is an explicit call-through, not a continuous background dispatcher. Observer telemetry is non-authoritative and must not alter lease/completion semantics.
- [~] Worker transport, provider pinning, stale-source fencing, retry/quarantine and lease-race tests are implemented according to the prior PLAN4 evidence. Continuous production auto-dispatch remains PARTIAL and must stay distinct from deterministic chapter rollup.
- [ ] Trace the actual UI runner and HTTP dispatch route to the worker; verify that the route cannot bypass claim/lease/token/pin validation or call the provider with an unclaimed task.
- [ ] Define and test Safe Runner controls at the process boundary: explicit enablement, allowlisted executable/provider, bounded timeout, bounded input/output, no shell interpolation, isolated working directory, environment/secret redaction, cancellation, process-tree termination and durable result fencing.
- [ ] Add scheduler lifecycle tests: disabled by default, single active dispatcher per database, bounded polling/backoff, graceful shutdown, restart recovery, lease expiry, cancellation, duplicate trigger and concurrent workers.
- [ ] Prove that Safe Runner cannot mutate Canon directly; only validated worker output may enter the existing Proposal/outbox completion transaction. Deterministic rollup remains model-free.
- [ ] Live LM Studio/KoboldCPP provider smoke and user-local Windows acceptance remain separate operator gates. CI mock transport is not evidence of a live model run.

### Exact verification boundary

- Backend Adapter, Windows cross-process storage and pinned SillyTavern 1.20.1/1.20.2 smoke passed in Actions runs 53288599050 and 53288605024 on the preceding code revisions recorded in the continuation. The visual E2E run 53288594714 failed in Lore Audit; therefore no full UI acceptance is claimed.
- [ ] Re-run the full relevant CI matrix on the final SHA after any code changes. Do not reuse older green runs as evidence for newer code.
- [ ] User-local Windows / installed SillyTavern / live KoboldCPP checks remain NOT RUN from this environment.


### Correction — main Context Builder source audit (2027-01-02)

The earlier checkpoint's statement that the main L1–L5 builder had not yet been confirmed is superseded by the source inspection above. The five core layers are present in `ContextMixin`; the remaining work is not to invent another memory manager or replace this builder, but to finish provenance, lifecycle, ACL, revision and Source Map acceptance coverage. W5 remains supplemental accepted-writing retrieval; L6 remains the separate SillyTavern World Info exchange layer.


### Safe Runner fail-closed correction — 2027-01-02

- [x] Source audit traced the UI `settingsRunDispatch` action to `POST /api/memory-queue/run` and found the legacy handler created random leases directly without invoking any worker. This was a false-success/stranded-lease path, not production dispatch.
- [x] Changed `handle_memory_queue_run_post` to return HTTP 503 with `dispatch_available=false` and no queue mutation until a real worker dispatcher is connected.
- [x] Added `test_manual_queue_run_fails_closed_without_stranding_a_fake_lease` to assert pending status, lease fields and attempt count remain unchanged.
- [ ] Exact-HEAD Adapter/Windows/UI CI for this correction is pending. Do not call the production dispatcher complete; the UI should surface the unavailable state until the actual dispatcher is implemented.
- [ ] Next implementation must use canonical Adapter claim → run_chapter_synopsis → heartbeat → completion/quarantine protocol, with bounded scheduler lifecycle and Safe Runner process controls. Never mint lease tokens in the HTTP handler.


### Hybrid Memory cross-connection Source Policy fence — 2027-01-02

- [x] Added `test_generation_retrieval_rechecks_source_policy_revocation_from_second_connection` in `tests/test_retrieval_preview.py`.
- [x] The regression seeds an accepted, POV-classified scene draft, obtains a retrieval preview through one Adapter, then revokes its Source Policy through a second SQLite connection before generation materialization.
- [x] Expected result is no retrieval injection, zero results and `final_materialization=no_current_authorized_sources`; the preview snippet must not survive a concurrent authorization change.
- [ ] Exact-HEAD CI has not returned for this test commit. Do not mark the race test as passing until Adapter CI executes it.
- [ ] This strengthens the W5 policy race matrix; it does not replace live provider/browser acceptance or authorize turning semantic retrieval on by default.


### Queue runner regression-test repair — 2027-01-02

- [x] Moved the manual-run and runner-status integration tests into the SummaryQueueTests fixture that owns a real Adapter/database. They previously sat under a contract-only test class with no setUp, so they could not execute as written.
- [x] Replaced the dead conditional assertion (`... if False else None`) with a real end-to-end fixture: two accepted scenes, two ready scene summaries, enabled enqueue policy, pinned test provider, and a real pending chapter-synopsis outbox row. Runner status must count that exact row while still reporting worker_state=not_connected and dispatch_available=false.
- [x] Preserved the fail-closed manual-run assertion: HTTP 503, zero dispatched tasks, and unchanged pending task/lease/attempt fields.
- [ ] Exact-HEAD CI has not yet returned for commit ea09848a8332481b61ba0a7724219a64e528aacd; no test pass is claimed.
- [ ] This repairs test validity and coverage only. It does not implement or enable a production dispatcher.


### Runner UI truthfulness correction — 2027-01-02

- [x] `GET /api/memory-queue/runner` now explicitly returns `dispatch_available: false` and `worker_state: not_connected` while no production dispatcher is registered. Persisted `dispatch.enabled` is an enqueue policy only; it is not evidence of a running worker.
- [x] Runner UI reads the capability flag, shows a localized unavailable/ready state, and disables the manual dispatch control unless a real worker is advertised. The HTTP POST remains fail-closed (503, zero dispatch, no queue mutation).
- [x] Added `generate_chapter_summary_rollup` to queue inspection/status rows so chapter synopsis tasks are not silently omitted. Queue status is still distinct from deterministic rollup projections.
- [x] RU/UK/EN copy no longer describes the old simulated-lease behavior.
- [x] Added source contract assertions and `test_runner_status_reports_no_worker_and_includes_chapter_synopsis_tasks` to `tests/test_adapter_0127_summary_queue.py`.
- [ ] Exact-HEAD CI and browser visual verification: NOT RUN. This UI correction does not implement the production dispatcher.
- [ ] Production scheduler, process-boundary Safe Runner, bounded lifecycle and live provider acceptance remain open.


### Runtime audit report reconciliation and implementation batch — 2027-01-02

The supplied 59-module audit was checked against the current branch source rather than accepted as an unverified patch list. Several findings were current and are now fixed; some were stale or overstated and are explicitly not treated as defects.

**Implemented in this batch (code and regression coverage added; exact-HEAD execution still pending):**

- [x] core_prompt.py: use nested safe defaults for module-level and prompt-order enabled fields. The previous eager default evaluation could raise KeyError.
- [x] presets_sillytavern.py: pass name_override into build_clean_import; explicit user name now wins for foreign clean imports. Added an assertion to the clean-import test.
- [x] Draft review/reject/accept optimistic concurrency: /api/drafts now returns a stable state_version only when the branch version is unchanged across the listing read; the editor sends that snapshot as required expected_version; the action handler rejects missing/invalid versions and passes the client version to Adapter. Manual-save response returns the post-write version for save-and-accept. Added HTTP regression coverage for missing and stale versions.
- [x] file_lock.py: replace the process-wide lock held across all lock waits/critical sections with per-canonical-path re-entrant locks. Added a concurrency regression proving unrelated paths can proceed independently.
- [x] presets.py: serialize same-preset save/delete operations with the per-path lock and replace direct write_text with atomic_write_text. Added a save-path regression verifying atomic replacement is used.
- [x] retrieval_vector_store.py: collect eligible finite vectors into one NumPy matrix and score with matrix multiplication; preserve deterministic score/UID ordering. Added a regression that verifies one batch stack is used for multiple eligible vectors.
- [x] module_context.py: batch continuity fact, event and event-linked Ledger reads in bounded IN pages; retain per-record POV/ACL checks and fail-closed empty results on query failure. Added a query-shape regression proving the three batched reads replace per-item SELECTs.
- [x] exporter_office.py: strip XML 1.0-forbidden control code points from compiled Markdown and PDF metadata before ReportLab parses the document. Added a PDF regression with NUL and other forbidden controls.
- [x] web_helpers.py: synchronize lazy per-server PresetStore and NarrativeStylePresetStore construction with a per-server initialization lock (guarded lock creation plus double-check). Added an eight-thread singleton regression.
- [x] web_export_backup.py: stream verified backup snapshots in 64 KiB chunks with an exact Content-Length; the complete DB is no longer read into one RAM buffer. Added an integration-source regression.
- [x] runtime.py: extract sampling/reasoning dialect preparation into NovelForgeRuntime.prepare_profile(). generate() uses the shared method; LLM Canon Extract, inline rewrite and provider probe now use it too. Agent Role already routes through runtime.generate() and did not need a duplicate implementation. Added tests for strict API reasoning, template kwargs, slash-think and tag-think.
- [x] Canon Extract and inline rewrite now encode manuscript source text as a JSON string in the user message instead of embedding it inside static XML-like closing tags.
- [x] mention_projection.py: branch changes during the read projection now raise Adapter VersionConflict (HTTP 409 mapping) rather than generic RuntimeError (HTTP 500). Added a race regression.

**Audit findings not accepted as written:**

- [x] Hybrid retrieval source_revision mismatch was not reproduced on this branch. Adapter.search_narrative() does not emit source_revision in inspected result rows; lexical refs therefore fall back to state_version, matching the vector channel's branch-version ref. No speculative change was made to the revision contract. Keep a targeted hybrid duplicate/fusion regression as a guard.
- [x] Agent Role is not one of the raw-profile bypasses: AgentRoleRunner.run() invokes writer_runtime.generate(). The direct bypasses were Canon Extract, inline rewrite and provider probe; those now call the shared preparation method.
- [x] WebJobs.request_cancel_all() already sets each active Canon Extract and rewrite job's cancel_event; their direct provider calls receive that event. Adding runtime.cancel_generation() for those UIDs would not replace this provider cancellation contract.
- [x] MCP IPv6-mapped address handling: default loopback validation now evaluates the mapped IPv4 address, accepting ::ffff:127.0.0.1 as loopback and rejecting mapped non-loopback addresses. Added both regressions. --allow-remote-api still intentionally opts out of the loopback restriction.
- [x] web_reads.py: tension-curve endpoint now batch-loads active scene beats and scene state in bounded IN queries instead of issuing two SELECTs per scene. Added a 220-scene regression expecting two queries and unchanged tension/status output.
- [x] Rechecked runtime auto-repair observer state: validation is marked complete only after an Adapter result exists; repair rejection/failure remains schema-invalid and retains the original rejected result. No code change was warranted.
- [x] Rechecked the historical GENRE_MODULE_SUGGESTIONS symbol: it is absent from current runtime source; the report item is stale and no replacement map was introduced.
- [x] retrieval_orchestrator.py: `_approved_vector_documents()` now batch-loads current Ledger candidates in bounded 400-UID pages, then independently applies L4 classification, lifecycle/assertion checks and per-record ACL/POV authorization. A query failure fails closed for the Ledger vector lane. Added 25-source, 405-source page-bound (400+5) and query-failure regressions in `tests/test_retrieval_preview.py`.
- [~] Remaining vector performance: W5 writing-source policy/canonical validation still uses Adapter per-source checks, and `index.sync()` may encode synchronously during semantic preview/generation. Semantic retrieval remains opt-in and default Auto remains lexical; do not move this to a background worker until stale-index pruning, ACL revocation, cancellation, crash recovery and bounded queue semantics are specified.

**Verification boundary**

- [ ] Run focused regressions (tests.test_presets, tests.test_file_lock, tests.test_standalone_web, tests.test_phase6_backup_ui, tests.test_runtime_profiles, tests.test_mention_projection_contract, tests.test_canon_extract, tests.test_phase7_rewrite, tests.test_mcp_server, tests.test_retrieval_vector_store, tests.test_module_context_preview, tests.test_pdf_export, tests.test_analytics, tests.test_retrieval_preview) on this exact branch head. CI run 53305653532 failed before dependency installation/full tests: `tests/discovery_audit.py` rejected a literal `\\n` accidentally inserted in the retrieval test import. Corrected in code commit 6ee05d3880d6ed411dfc4b305e0d08f1fc009ea5; the subsequent 405-source page-bound test is in 0b28e73e4260296e670b92f54dc6b83081190aa8, so only CI on that later code SHA can validate the complete package.
- [ ] Run the full backend/Adapter/Windows and browser UI CI matrix on the resulting SHA. No local test or CI pass is claimed in this entry. The latest code commit 91e7927539b3b96a94cf88fa62b7256236d196d1 also preserves fail-closed behavior if the batched event-to-Ledger ACL query fails. Latest exact-code run 53303661335 is queued for 7cd46ab2339d176bc580897f7f5a05ba9ef1873f (including the batched tension-curve change and query-count regression); its four jobs are Adapter tests, Windows cross-process storage, and pinned SillyTavern 1.20.1/1.20.2 smoke. No CI result is green yet. Current plan documentation is updated through 5d5ca318440c2c117e0f8be3f94213329527bd1b.
- [ ] After CI, inspect action logs and fix failures in the same grouped batch before marking these items verified. The runtime profile refactor was corrected in commit 3641af2 after source inspection found an intermediate malformed splice; the current file was re-read and the old profile block is now replaced only inside generate().


### CI failure triage — locale JSON repair — 2027-01-02

- [x] Inspected failed Adapter job from workflow run `53305791429`. The Windows cross-process storage job passed, and both pinned SillyTavern native plugin-loader smoke jobs passed (1.20.1 and 1.20.2). Adapter tests reached `tests/test_authoring_ui_js.py` and failed while parsing `novelforge_runtime/web/locales/en.json` (line 2339); this was a real locale-data syntax defect, not a test discovery or dependency failure.
- [x] Repaired malformed `manualRunHint` text in English, and restored the missing commas plus localized queue labels in Ukrainian and Russian. The malformed fragment was a leftover `leased` sentence concatenated after a complete JSON string; Ukrainian and Russian also lacked the comma after `workerReady`.
- [x] Parsed all eight shipped UI locale JSON files (`en, ru, uk, de, fr, ja, ko, zh`) after the repair; all parse successfully. The existing `test_authoring_ui_js.py` locale test remains the CI guard; it was not weakened.
- [ ] Rerun the failed Adapter job on the corrected branch head and inspect the next failure, if any. Locale JSON parsing was checked from fetched source content, but the full Adapter suite is not yet verified.
- [~] W5 vector-source authorization remains intentionally per-source: `_authorized_writing_source()` is the authoritative canonical writing-source validator, so do not replace it with a broad SQL shortcut. Next optimization should be an Adapter-owned batch validator that preserves the exact per-source lifecycle, accepted-pointer, Source Policy and ACL semantics; until that contract exists, keep the current safe path and semantic mode opt-in.


### Locale parity follow-up — synopsis worker status — 2027-01-02

- [x] The first locale repair exposed the next existing CI guard: `tests/test_ui_i18n.py` found three missing English keys in de/fr/ja/ko/zh (`taskSynopsis`, `workerUnavailable`, `workerReady`). Added translations to all five locales without weakening parity checks.
- [x] Removed stale simulated-worker-claim copy from the same five locales. The UI now consistently says manual dispatch is unavailable until a production worker is connected; pending tasks are not leased. This matches the fail-closed `/api/memory-queue/run` behavior and avoids implying that a worker claim occurred.
- [x] Re-parsed all eight locale JSON dictionaries and compared flattened key sets against English: zero missing and zero extra keys for ru/uk/de/fr/ja/ko/zh. Confirmed no locale retains the obsolete `simulates worker claim` hint.
- [ ] CI triggered by the locale follow-up commit is pending; do not mark the i18n suite or full matrix green until the latest run completes.


### W5 batching, bounded vector sync and queue recovery audit — 2027-01-02

**Implemented on the active working branch**

- [x] W5 `writing_source_policies` metadata is prefetched per source kind in bounded batches of 400 (`novelforge_runtime/retrieval_orchestrator.py`). The query fetches metadata only; no body text is loaded from this table. A query failure disables the entire W5 set for that pass.
- [x] Added metadata-only prefilter for policy presence, character visibility, valid epistemic role, well-formed `known_by`, and current POV `can_inject`/`can_narrate`. A denied/malformed policy is rejected before the heavy canonical writing-source read.
- [x] `_authorized_writing_source()` remains the final validator. It accepts an optional prefetched policy row to avoid its duplicate policy SELECT, but still reads the canonical source and checks `source_hash`, role/visibility, `known_by`, and ACL. Existing callers without the optional argument keep the original lookup behavior. Missing/stale policy still fails closed.
- [x] Added W5 regressions for one-query batch loading of 25 policies, ACL prefilter before body reads, and policy-query failure. Existing real Adapter W5 retrieval tests remain in `tests/test_retrieval_vector_store.py`.
- [x] Added bounded interactive vector encoding: `VectorIndex.sync(..., max_encode=16)` encodes at most 16 changed documents per preview/generation request while retaining the full current eligible set for pruning. Remaining changed eligible documents are picked up progressively on later requests; this is a bounded synchronous fallback, not a background worker.
- [x] Enabled WAL mode for the vector sidecar and a 5-second SQLite busy timeout. The sidecar remains derived state containing vectors and hashes only; retrieval still filters by the fresh `eligible` map and exact content/policy hashes.
- [x] Added tests for WAL/busy-timeout, 16-item progressive encoding, deferred count, and pruning of sources outside the current eligible set.
- [x] Recovery audit found that expired leases were retried even when `hard_deadline_at` had expired. Claim recovery now quarantines at the hard deadline (or attempt limit), clears lease fields, and uses a token-fenced update. Added a regression for hard-deadline expiry below the attempt limit.
- [x] Corrected an unrelated existing Core Prompt regression surfaced by CI: module entries without `enabled` no longer raise `KeyError`; `prompt.get("enabled", True)` is used consistently.

**Still partial / not claimed complete**

- [ ] W5 batch work has not yet been run through focused or full CI. The prefilter is only a rejection optimization; it is not an authorization grant. Final generation must continue to re-read canonical sources and revalidate in its fresh snapshot.
- [ ] Background vector indexing is not implemented. The 16-document cap bounds interactive work and subsequent requests progressively fill the index; a real background indexer still needs bounded queueing, single-writer ownership, cancellation, shutdown, crash recovery and rebuild/prune semantics. Keep semantic retrieval opt-in and Auto lexical.
- [ ] Recovery matrix still needs explicit tests for hard-deadline expiry under concurrent claim, process kill during a leased LLM call, user cancellation racing provider completion, and replay after source/policy changes. Existing claim/heartbeat/complete token fences and process/WAL tests cover portions, not the entire matrix.
- [ ] Replay endpoint audit found a mismatch: `handle_memory_queue_replay_post()` directly resets the quarantined row to pending, bypassing `replay_quarantined_memory_task()`'s immutable-input, current-source and provider-pin checks. The Adapter replay method creates a new linked task generation, but durable `replay_reason` is not represented in the current 0.1.28 outbox schema. Do not mark replay audit complete; next schema/contract package must add reason persistence and route through the Adapter replay API.
- [ ] Cancellation endpoint currently changes the durable row directly and does not signal a running synopsis worker/cancel event. This is safe only while no production synopsis dispatcher is active. Before enabling dispatch, cancellation must atomically invalidate the lease and signal the in-process worker/runtime request, with completion still fenced by status + lease token.
- [ ] No production Synopsis Dispatcher or Safe Runner is connected. The HTTP run endpoint intentionally returns 503 without mutating the queue; `run_claimed_chapter_synopsis()` only processes a task already claimed by an explicit host caller. Interactive-generation priority/provider-role routing and scheduler lifecycle remain open.
- [ ] Inspect accepted-draft pointer/parent lifecycle coverage in the W5 canonical source path before treating the proposed batch optimization as the complete authorization contract. The batch change deliberately does not bypass `_authorized_writing_source()` or alter FTS candidate discovery.

**CI evidence**

- Latest code commit at the time of this note: `5705ac3278051f4db0d89ca2b5877bf9b743ec99`.
- Workflow run `53312385163` is the exact-head run currently in progress. Earlier run `53311702475` passed Windows cross-process storage and both SillyTavern 1.20.1/1.20.2 smoke jobs, but Adapter tests failed in `tests/test_presets.py` because `core_prompt.py` still indexed a missing `enabled` key. That regression has now been fixed in this package.
- [ ] Wait for run `53312385163` and inspect all Adapter, Windows, SillyTavern and UI visual results before changing any item to DONE / recheck on HEAD. No local test pass is claimed.


### Exact-head CI result — W5/vector/recovery package — 2027-01-02

- [x] Workflow run `53312385163` completed successfully for code SHA `5705ac3278051f4db0d89ca2b5877bf9b743ec99`: Adapter tests PASS, Windows cross-process storage PASS, SillyTavern 1.20.1 native loader PASS, SillyTavern 1.20.2 native loader PASS. This includes the W5 batch changes, vector `max_encode=16`/WAL changes, hard-deadline recovery fix, their added regressions, and the Core Prompt missing-enabled fix.
- [x] The prior `tests/test_presets.py` failure was reproduced from CI logs and fixed; the exact-head Adapter job now passes.
- [ ] UI visual E2E was not part of run `53312385163`; no browser visual pass is claimed for this package.
- [ ] The remaining dispatcher, replay audit reason/schema, runtime cancellation signal, full crash matrix, and W5 accepted-pointer/parent lifecycle audit remain open as recorded above.


## P0 continuation — replay endpoint canonicalization — 2027-01-02

- [x] Removed the HTTP route's direct `UPDATE memory_outbox ... status='pending'` replay shortcut. The route now delegates to `adapter.replay_quarantined_memory_task()`, which validates immutable queue input, checks source freshness, enforces provider pin/rebind rules, preserves the quarantined source row, and creates a linked new task generation.
- [x] Added a standalone web regression proving the endpoint calls the Adapter replay protocol and returns the new task UID plus replay lineage rather than resetting the original task.
- [~] Replay reason remains required at the HTTP boundary but is not durably stored by schema 0.1.28. Response explicitly reports `reason_recorded: false`; do not claim an audited reason. A future schema version must add a dedicated replay-reason field and migration/backfill policy; do not overload `replay_actor` or `last_error`.
- [ ] Cancellation still needs runtime signalling for an actively executing worker; durable lease-token fencing remains in place.
- [ ] Run exact-HEAD backend and visual CI after the route/test package.
