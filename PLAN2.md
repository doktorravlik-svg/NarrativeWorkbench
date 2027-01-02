## P0/P1/P2 continuation — obsolete active retry

- [x] P0: retry validates durable input and source freshness under the writer transaction; obsolete leased task is cancelled rather than rescheduled.
- [x] Cancellation clears lease fields, records cancellation timestamp, preserves null result and rejects old-token retry.
- [x] Regression uses real SQLite lease with injected obsolete source predicate; not locally executed.
- [ ] Exact CI for this batch pending; no production dispatcher, WAL matrix, graph ACL, profiling or packaging claim. No migration, physical deletion or main merge.

## P0/P1/P2 continuation — active retry integrity

- [x] Exact 7df40dcf06aee72aaf088c2bade227a65f1dfe95: Adapter push 51683663716 PASS; Adapter PR 51683670317 PASS; Visual E2E 51683670278 PASS.
- [x] P0/P1: retry revalidates durable input under writer transaction and quarantines damaged active generation instead of scheduling retry. Exact lease-token fence retained.
- [x] Extended real SQLite active-lease regression to retry; simulated validator failure must clear lease and reject old token. Test authored, not locally executed.
- [ ] Current exact CI pending. P2 unchanged; production dispatcher, WAL kill matrix, graph ACL, packaging and profiling remain open. Permanent deletion remains contract-gated; no migration or main merge.

## P0/P1/P2 continuation — active lease integrity

- [x] Exact cc2a002e65ea33381e853ed40a1e584fe73ea35b: Adapter push PASS, Adapter PR PASS, Visual E2E PASS.
- [x] Heartbeat revalidates durable input under the writer transaction before source freshness or lease renewal.
- [x] Generic completion and chapter synopsis completion revalidate durable input before publishing projections/results.
- [x] Invalid input transitions the exact leased generation to quarantine, clears lease fields and prevents publication. Stale/replaced lease cannot be quarantined by this helper.
- [x] Real SQLite regression obtains a valid lease then injects validator failure; heartbeat/completion must quarantine, preserve null result and reject old-token renewal.
- [ ] New exact CI pending. Local tests were not run; test injection simulates post-claim corruption because immutable outbox triggers protect persisted identity.
- [ ] Remaining P0/P1/P2: permanent delete contract authorization/migration, dispatcher production integration, WAL process-kill matrix, cross-branch placement, graph ACL, profiling and packaging.
- No schema migration, physical deletion or main merge.

## P0/P1/P2 continuation — queue integrity and replay

- [x] Exact bd20f164: Visual E2E and Windows cross-process storage PASS; Adapter push/PR FAIL at lifecycle swipe lease fixture. Old synthetic input hash did not match payload.
- [x] Correct fixture SHA-256 without weakening durable input validation.
- [x] Quarantined task replay now validates original bounded JSON and digest before source lookup or child creation. Corrupt input fails closed; transaction rolls back and original quarantine is preserved.
- [x] Regression covers failed replay, unchanged row count and preserved quarantine.
- [ ] Exact new CI pending. No local execution in this batch; additional failures must be investigated rather than inferred away.
- [ ] Remaining P0/P1/P2: permanent delete contract authorization/migration, dispatcher production integration, WAL process-kill matrix, cross-branch placement, graph ACL, profiling and packaging.
- No schema migration, physical deletion or main merge.

## Contract agreement — Scene Permanent Delete v1 (branch draft)

- [x] Scope: one branch-local scene lifecycle; physical story-shared row deletion is not authorized by this contract.
- [x] Archive/restore: reversible, version-fenced; accepted drafts and immutable audit history remain intact.
- [x] Permanent delete: requires a fresh preview digest and expected branch version, explicit destructive confirmation and complete dependency inventory under writer lock.
- [x] Block when shared placement, another branch, accepted draft, canon, lineage, audit or unresolved queue dependency cannot be safely retained.
- [x] Pending/retry/leased scene tasks must be cancelled atomically; stale lease completion cannot recreate deleted state.
- [x] Idempotent replay returns the original operation result; changed preview/version fails closed.
- [x] Rollback must restore lifecycle and queue changes if any validation or rollup scheduling fails.
- [ ] Proposed contract, not user-approved irreversible deletion authorization. Existing API remains preview-only.
- [ ] Branch-local placement migration, physical purge, graph ACL, dispatcher and exhaustive WAL matrix remain open.
- [x] CI regression at 196b52e: NameError hmac; explicit import fixed in this batch.

## P0/P1/P2 — durable queue integrity batch

- [~] P0: bounded JSON object, SHA-256 and depth validation before source lookup for ready and expired tasks; corrupt expired leases quarantined with token fencing.
- [~] P1: corrupt durable input cannot be dispatched or misclassified as stale source.
- [~] P2: bounded input processing; no benchmark claim.
- [ ] Exact CI pending; full P0/P1/P2 remains open. No migration, main merge or physical deletion.

## P0/P1/P2 continuation — queue poison isolation

- [x] d0fa6278 PR Adapter and Visual E2E PASS.
- [~] Ready tasks with malformed/non-object input are quarantined atomically and do not block later valid tasks. Deadline ordering handles one missing deadline.
- [ ] Exact CI pending; full P0/P1/P2 remains open.

## P0/P1/P2 continuation — 2026-12-25

- [x] Exact c11d9d: Adapter push, Adapter PR and Visual E2E all PASS.
- [~] Expired lease recovery has deterministic deadline/creation/UID ordering; historical future manifests are canonicalized before being skipped. Added regression tests.
- [ ] New exact CI pending; full P0/P1/P2 remains open (production dispatcher, crash matrix, graph ACL, profiling and packaging).


- [x] Exact 9c304bb: Adapter push 51676910863, Adapter PR 51676916095 and Visual E2E 51676916108 all PASS.
- [~] P1 queue source validation now fails closed for unknown target types rather than raising KeyError and blocking dispatch. Added regression.
- [~] P2 deterministic backoff bounds/repeat regression; no performance claim or production optimization.
- [ ] Exact CI pending; P0 crash matrix, production dispatcher, P1 graph/ACL and P2 profiling/packaging/export remain open. No migration or main merge.

## Unified P0 queue expiry and P1 move contract — 2026-12-25

- [~] Expired leases now revalidate source under writer lock; obsolete tasks become cancelled, not retry_wait. Added SQLite regression for lease cleanup.
- [~] Move rejects boolean, null, negative and string expected_version before mutation; added rollback/no-mutation regression.
- [ ] Exact batch CI pending. Full concurrent claim/completion matrix, dispatcher, WAL kill matrix, graph ACL and permanent delete contract remain open.
- No schema migration, physical deletion or main merge.

## P0/P1 real-source regression — 2026-12-25

- [x] Exact predecessor 1ad06d5ddbc1c35dac6fdd697af9c99d59a383db: Adapter push 51675485240, Adapter PR 51675494041, Visual E2E 51675494068 all PASS.
- [~] Commit 7adcf44459322d3a034d0fc75a7d0005b41a6ef6 adds real three-scene Summary source readiness, deterministic ordering/repeat, stale version and changed draft regression; P1 foreign-story preview and lifecycle retry/idempotency regression.
- [ ] Exact new CI pending. Deterministic source assembly is not production provider fallback or dispatcher.
- [ ] Remaining P0/P1: physical delete contract, branch-local placement, exhaustive WAL kill matrix, dispatcher/Safe Runner, graph/HTTP/Feature Registry/Windows gates. No migration or main merge.

## P0 lifecycle snapshot and terminal queue gates — 2026-12-25

- [x] Exact predecessor eebb59f54c68ab1fc965179a022e400960cd23dc: Adapter push 51674689933 PASS, Adapter PR 51674698657 PASS, Visual E2E 51674698679 PASS.
- [~] Scene archive membership now revalidated inside the writer transaction, eliminating the membership/branch-story time-of-check gap. Added terminal queue preservation and independent SQLite read snapshot/writer regression. Exact CI pending.
- [ ] Physical delete remains disabled: shared hierarchy and immutable canon/lineage/audit references require a reviewed contract. No irreversible shortcut.
- [ ] Remaining P0: exhaustive cross-branch reorder and process-kill WAL matrices, real multi-scene fallback, production dispatcher/Safe Runner and browser/API proof. No migration or main merge.

## P0 consolidated hierarchy / delete preview — 2026-12-25

- Predecessor 6285c63e103e08e9e1290b7ebe810a9049cbbdee: Adapter PR 51673573317 and Visual E2E 51673573368 passed; push run 51673566947 pending verification.
- Added read-only permanent-delete preview HTTP endpoint. Actual deletion remains disabled.
- Added locked revalidation for story-shared scene/chapter movement and cross-parent rollback regression.
- Exact batch CI pending; Navigator UI, full WAL matrix, dispatcher/Safe Runner and physical delete remain open.

## P0 consolidated completion / archive fencing — 2026-12-24

- Verified predecessor `74dd3e15fc661a9f4ced54347b7301c1fe888a16`: Adapter push 51671879152, Adapter PR 51671886980 and Visual E2E 51671886940 all PASS.
- [~] Added real two-connection Summary completion/archive interleaving regressions in both orders and completion-side rollup failure rollback. Deterministic ordering, not simultaneous scheduling.
- [~] Historical rollup reuse rejects negative/non-integer provenance and skips future versions; focused regression added.
- [ ] Exact batch CI pending. Physical delete, Navigator wiring, cross-branch move/reorder rollback, WAL process-kill matrix, multi-scene fallback and production Synopsis Dispatcher/Safe Runner remain open.
- No migration, main merge or physical delete.

## P0 preview and historical rollup integrity — 2026-12-24

- Deletion preview uses a read-only SQLite snapshot; regression verifies exception cleanup followed by a successful write.
- Historical rollup reuse rejects future provenance versions and missing verified rows. Exact HEAD CI pending; no migration or physical deletion.
- Previous exact commit `408fe38ef1fb36ee17eb3a82a995abb69b4ea83a`: Adapter push 51669941522, PR 51669946818, Visual E2E 51669946806 all passed.

## P0 real lease lifecycle regression — 2026-12-24

- Added real claim → archive → stale heartbeat and injected rollup failure → lease rollback integration tests; direct test runner restored. Exact new commit CI required; not yet verified. Concurrent completion and remaining P0 gates remain open.
- Prior exact commit `0e2bf24d9ea370168b62047f5132ff01bd6961b3`: Adapter push 51669453967, Adapter PR 51669461182 and Visual E2E 51669461180 all passed.

## Consolidated snapshot and cancellation implementation

- [~] Permanent-delete preview now uses one Adapter transaction and always rolls back, including errors. Snapshot consistency depends on existing Adapter transaction semantics; no physical delete enabled.
- [~] Extracted scene Summary cancellation helper; lifecycle uses the same branch-scoped SQL. Added real SQLite active-status cancellation regression.
- [ ] Exact HEAD CI pending. Full concurrent claim/completion race, chapter Synopsis task cancellation, cross-branch move matrix, WAL process-kill matrix, real multi-scene fallback and production dispatcher remain open.
- [ ] No schema migration or main merge.

## Consolidated lifecycle regression block

- [~] Preview reports parent chapter lifecycle and scene queue references; explicitly incomplete for canon/lineage/audit. Physical delete remains disabled.
- [~] Added SQLite regressions for archive/restore idempotency, stale version, accepted draft preservation, branch isolation and preview repeatability.
- [ ] Exact CI pending. Preview remains multi-query read-only, not a transactionally consistent snapshot.
- [ ] No schema migration, physical delete, cross-branch placement, dispatcher or production Safe Runner.

## 2026-12-24 — Consolidated implementation batch (CI pending)

- [~] Permanent scene deletion: added read-only reference inventory and deterministic preview digest (fd4026b). Counts drafts, branch states, notes and beats; physical deletion remains disabled.
- [~] Added SQLite fixture regression for repeatability, no version mutation, changed digest after draft acceptance and cross-branch visibility (eb3a77d).
- [ ] Inventory is not exhaustive: outbox, canon, lineage, audit and foreign-key references still require explicit coverage. Do not expose as complete Impact Preview.
- [ ] Navigator integration, queue cancellation race matrix, cross-branch placement contract, WAL process-kill matrix, real multi-scene fallback, automatic dispatcher and production Safe Runner remain open.
- [ ] Run full CI once after consolidated changes; no new PASS claim until exact HEAD workflows finish.
- [ ] Schema 0.1.28 unchanged; main untouched.

## 2026-12-24 — Unified eight-item verification

- [x] Exact 73de0b6: Adapter push 51666124615 PASS; Adapter PR 51666128027 PASS; Visual E2E 51666128190 PASS.
- [x] Navigator already calls lifecycle-preview and lifecycle API with expected version, preview digest and audit reason; new standalone save actions are not the Navigator path.
- [x] Added real SQLite cross-parent move rollback regression with failure on the second rollup call (ed7c3f6). Exact CI pending; not production completion.
- [ ] Permanent Delete and Impact Preview contract; no destructive operation enabled.
- [ ] Queue cancellation complete status/race matrix.
- [ ] Cross-branch move semantics and rollback matrix; shared physical placement still requires explicit multi-branch contract.
- [ ] WAL process-kill matrix; multi-scene fallback; automatic Synopsis Dispatcher; production Safe Runner.
- [ ] No schema migration or main merge.

## 2026-12-24 — Unified lifecycle follow-up

- [x] Added standalone writing API actions archive_scene and restore_scene, using strict integer version validation and the same transactional Adapter path.
- [x] Added SQLite branch-isolation cancellation regression for scene Summary tasks.
- [x] Kept editorial status independent of reversible lifecycle: temporary status change was reverted; restore must not erase an existing editorial state.
- [ ] Exact CI for API and new queue regression pending. Navigator wiring to these new action names and browser regression remain open.
- [ ] No permanent deletion, schema migration or main-branch merge.
- Correction: prior follow-up entry claiming initial archive status alignment is superseded by this decision; lifecycle_state is the visibility authority.

## 2026-12-24 — Exact CI and unified remaining-work audit

- [x] Exact 5d260e7: Adapter push 51664940335 PASS, Adapter PR 51664943416 PASS, Visual E2E 51664943442 PASS.
- [x] Scene lifecycle implementation and existing SQLite rollback/isolation tests passed as part of those exact workflows.
- [x] Follow-up aligns initial lifecycle row status with archived state and adds branch-scoped scene Summary cancellation regression. CI for this follow-up is pending.
- [ ] Existing historical entries below are snapshots; this entry and the latest verification supersede them. Do not interpret previous Navigator archive implementation as proof of the new transactional Summary integration.
- [ ] Permanent physical deletion remains blocked on impact preview and shared-history safety contract; no destructive delete was enabled.
- [ ] Remaining engineering gates: API/UI integration with new transaction, complete queue status matrix, real multi-scene fallback, WAL process-kill matrix, cross-branch reorder rollback, automatic provider dispatch.
- Schema 0.1.28 unchanged; branch only.

## 2026-12-24 — Reversible scene lifecycle and exact CI follow-up

- [x] Exact f72b101: Adapter push 51664089762 PASS; Visual E2E 51664089744 PASS.
- [x] Added branch-local reversible scene archive/restore, strict version fence, no-op idempotency, transactional scene/chapter Summary cancellation and both deterministic rollup reconciliations (6560b9a).
- [x] Added real SQLite tests for accepted-draft preservation, cross-branch visibility, stale version, foreign story and rollback on second rollup failure (9d7096f).
- [ ] Exact CI for lifecycle implementation/tests pending. API/UI wiring, permanent deletion/impact preview, durable audit events and exhaustive queue-status matrix remain open.
- [ ] Inactive lifecycle is explicitly rejected; physical deletion is intentionally not implemented. Schema remains 0.1.28.

## 2026-12-24 — Atomic deterministic pair continuation (c07b441)

- [x] Exact 06ea0c4c8607e32ab07786479ee510584fdc7d9b: Adapter push 51662776475 PASS; Adapter PR 51662784405 PASS; UI 51662784364 PASS.
- [x] Added explicit atomic one_line/detailed reconciliation under one Adapter transaction (8c454a9); no provider, queue cancellation or branch version bump.
- [x] Added transaction boundary and strict expected-version regression (ded2cd5a); documentation updated (c07b441).
- [ ] Exact CI for this block pending; mock transaction test does not replace real multi-scene integration.
- [ ] Scene Archive/Restore/Delete cancellation matrix, real two-scene fallback, process kill inside SQLite transaction and automatic dispatcher remain open.
- [ ] Schema stays 0.1.28; no migration or main merge.

## 2026-12-24 — Process crash and runtime shutdown (4b6035d)

- [x] Exact 6c4fdbb399fdbd6bfec7184a8ede3fe6c638b082: Adapter push 51662062966 PASS; Adapter PR 51662071966 PASS; UI 51662071994 PASS.
- [x] Added explicit runtime context manager to flush opt-in observer on normal/exceptional exit (3d7acda); body exception takes precedence.
- [x] Added shutdown exception and persistence regression (0abcf2d).
- [x] Added subprocess os._exit(23) after durable two-record staged apply, repeated startup, exact version and integrity checks (4b6035d).
- [ ] Exact CI for this block pending. Process test simulates a durable applied state, not a kill inside SQLite transaction.
- [ ] Scene Archive/Restore/Delete cancellation matrix and real multi-scene observer fallback remain open.
- [ ] No automatic observer activation, scene mutation, schema migration or main merge.

## 2026-12-24 — WAL fence and observer transport telemetry (20d5ea61)

- [x] Exact 6ae257b06c895314635dc01b656442dbe5d10e60: Adapter push 51661191785 PASS; Adapter PR 51661200043 PASS; UI 51661200044 PASS.
- [x] Prepared WAL with nonempty pre-image and missing expected version now fails closed before rollback (74e5ad5); repeated startup regression added (9745052).
- [x] Synopsis worker captures transport errors swallowed by its durable retry handler and reports only flags to optional observer (2bae2ea).
- [x] Added timeout/connection telemetry isolation regression (20d5ea6).
- [ ] Exact CI for this block pending; no local execution available through GitHub connector.
- [ ] Real process-kill multi-record replay, scene lifecycle matrix, runtime shutdown and automatic fallback dispatch remain open.
- [ ] No schema migration, automatic fallback activation or main merge.

## 2026-12-24 — Compile CI correction (35ffc106)

- [x] HEAD 56c0dc3 Adapter push 51653681284 and PR 51653688395 failed at compile, before tests; UI 51653688438 was running at inspection.
- [x] Job 159665661232 identified SyntaxError in test_novelforge_complete.py:646, caused by malformed nested string quoting in subprocess fixture.
- [x] Corrected generated Python source quoting in 35ffc106. Exact new HEAD CI required; prior runtime regressions not yet reverified.
- [ ] Do not close WAL P0 until compile, full regression, compatibility, contract and Windows jobs pass.

## 2026-12-24 — WAL regression closure block (34e6d743)

- [x] Exact d0146fe Adapter push 51652979176 and PR 51652989022 FAILED; Windows storage passed; UI 51652988991 PASS.
- [x] Inspected failing job 159663345362: full regression J and O durable applied recovery failed (22/24 integration); earlier focused checks were insufficient.
- [x] Identified legacy synthetic crash fixtures omitted source_state_version required by current staged verifier; aligned both fixtures to version 0 and explicit pre-image.
- [x] Added real _stage/_apply_staged replay tests for applied/verified, hash mismatch, repeated restart and foreign keys.
- [x] Added fail-closed staged/pre-image key coverage and pre-image branch/idempotency identity checks; added incomplete coverage and cross-branch regression.
- [ ] Exact new HEAD CI pending; no PASS claim for new implementation.
- [ ] Full valid multi-record partial replay, version mismatch, process-kill durable commit and scene lifecycle remain open.
- [ ] Schema remains 0.1.28; no migration or scene API changes in this block.

## 2026-12-24 — Recovery continuation (32358a6)

- [x] Exact fixture-fix commit 3c659299: Adapter push 51651825967 PASS, Adapter PR 51651832349 PASS; UI 51651832197 CANCELLED, not green.
- [x] Source review identified malformed nested staged/pre_image records could raise uncaught KeyError/AttributeError instead of quarantine.
- [x] Added fail-closed nested shape validation (91c607d), regression for null/incomplete staged records and invalid pre-image across repeated startup (32358a6).
- [ ] Exact new HEAD Adapter/Windows/UI CI pending. No claim of runtime verification yet.
- [ ] Nonempty valid staged replay, version mismatch, cross-process recovery and full crash matrix remain open.
- [ ] Scene lifecycle, production Synopsis dispatch and 0.2.0 migration unchanged.

## 2026-12-24 — WAL CI regression triage

- [x] Inspected exact commit 07f089c4b44022f863d80ec55e2cf6e239abdee2: Adapter push 51650788441 and PR 51650794640 failed; UI 51650794711 and Windows storage jobs passed.
- [x] Both new WAL tests failed at fixture initialization (missing self.db_path); no recovery assertion executed.
- [x] Fixed fixture isolation and seeded main branch in 3c659299782edd50b4996d7fa5a2c7e1af865274.
- [ ] Confirm WAL test, full regression, compatibility and contract smoke on fix commit before closing.
- [ ] Do not infer production recovery correctness from fixture fix or prior baseline.

## 2026-12-24 — WAL / Continuity implementation (CI pending)

Code/test HEAD: 0f5bc3b1773e17cd04c97d343612ff8795f46c2a.

- [x] Implemented exact-repeat continuity declaration no-op after optimistic version check: no state-row UPDATE, no updated_at mutation, no branch-version trigger. Commit 3a7c5dd.
- [x] Added continuity regression for repeated save, version, audit/outbox counts, actual change and stale expected version. Commit e248451.
- [x] WAL recovery fail-closed for missing branch and invalid expected_version (bool/text); preserve manual quarantine. Commit b5d1f5a.
- [x] Added restart tests for orphan/invalid WAL and durable applied/verified empty stage, integrity and FK checks. Commit 0f5bc3b.
- [ ] Exact HEAD Adapter, Windows and UI CI pending; do not mark runtime behavior verified yet.
- [ ] Full WAL applied/verified nonempty staged replay, partial source mismatch, commit-before-ack, lock contention and cross-process recovery matrix remain open.
- [ ] Continuity no-op only covers exact persisted declaration equality, not semantic normalization or general recomputation.
- [ ] Production Synopsis dispatch/Safe Runner and scene migration gates unchanged.
- [ ] After green CI, move only tested cases to verified; do not close entire WAL P0.

# PLAN2 — актуальный контроль выполнения

## Контрольная точка 2026-12-24

Этот раздел является текущим реестром. Исторические записи ниже сохраняются для трассировки и не переоткрывают задачи, закрытые здесь. Статусы: [x] реализовано и проверено; [~] реализовано/подготовлено, но отдельный production-критерий открыт; [ ] не завершено.

### Проверенный baseline

- [x] Exact HEAD 5237d69f6abea4306305bf316a90a4ab3d18fdfe: Adapter push 51645150669 PASS, Adapter PR 51645158156 PASS, UI PR 51645158234 PASS.
- [x] Adapter jobs: adapter-tests и Windows cross-process storage tests SUCCESS; UI visual-e2e SUCCESS. Contract smoke: Core 2.2.4 / Adapter 0.1.28.0-rc1 / Schema 0.1.28 aligned.
- [x] Ordering prototype, golden vectors, mixed seeded SQLite BINARY parity, iterative hot-gap tests прошли Adapter CI.
- [x] Synopsis lease expiry, four-worker claim race и stale completion после acceptance прошли Adapter CI.
- [x] MIGRATION_0.2.0_DESIGN.md создан; это проект решения, не выполненная миграция.
- [x] 0.1.28 остаётся production baseline; prototype ordering не подключён к writing_scenes.

### Активный P0 backlog

| Область | Выполнено | Осталось / критерий закрытия |
|---|---|---|
| Ordering | isolated Base62 prototype, golden vectors, BINARY parity, stress/property tests | differential reference test, измерить реальный рост ключей; production integration только после migration gate |
| Summary/Synopsis | deterministic rollup, immutable lineage/archive, source freshness, pinned enqueue, lease fencing, stale completion, durable outbox result | production dispatch, safe runner lifecycle, one-line/detailed summary end-to-end, auto rebuild после scene edits |
| Scene lifecycle | branch-scoped lifecycle_state уже существует; item archive не является scene archive | отдельный контракт scene archive/restore/delete, impact preview, queue cancellation, rollup/continuity invalidation, rollback |
| Move/Reorder | existing shared dense move и chapter invalidation | полная same/cross chapter и cross-branch matrix, rollback, version/audit/queue invariants |
| Recovery | prepared recovery fixes; Windows cross-process CI | applied/verified crash matrix, idempotent restart, rollback и corruption handling |
| Continuity | существующие компоненты не считать доказательством no-op | определить no-op contract; проверить version/audit/outbox/queue unchanged |
| Migration 0.2.0 | design document, verified schema baseline | approve placement/visibility, audit vocabulary, fork/merge, old-client fail-closed, backfill parity, backup/rollback; executable migration не начинать до согласования |
| Documentation/UI | current CI green | синхронизировать README, Help и Plan.md после фактической проверки; UI backlog отдельно |

### Правила закрытия

1. Наличие кода не означает production-ready; для [x] требуется конкретный тест и результат.
2. Новый HEAD проверять отдельно; предыдущий PASS не переносить на будущие изменения.
3. При смене контракта обновлять schema, adapter, tests, docs и compatibility в одном логическом блоке.
4. Не повторять закрытые prototype/lease tests без регрессии или нового acceptance criterion.
5. Не считать MIGRATION_0.2.0_DESIGN.md утверждённой миграцией.
6. Не использовать архив/restore как alias save_draft или move.
7. PR #3 и main не менять без отдельного решения о merge.

---

## 2026-12-24 — Migration gate, ordering properties and lease concurrency (PLAN2)

- [x] Exact HEAD `9460dcc0bb83ac299685b84898630ddbb5918fb6`: push Adapter 51638377656 PASS; PR Adapter 51638388425 PASS; PR UI 51638388427 PASS.
- [x] Verified current schema.py: writing_object_state already has lifecycle_state; writing_scenes has shared physical chapter_uid/order_index; writing_audit has immutable triggers and historical CHECK-rebuild migrations. Do not conflate existing lifecycle_state with proposed branch-local visibility/placement.
- [x] Added deterministic 5000-operation mixed ordering property test (seed 42), SQLite BINARY parity and validation of generated keys; 1000-step hot-gap length/time diagnostic (not a production threshold).
- [x] Added queue regression tests: heartbeat at exact expiry before reclaim; four independent connections racing for one Synopsis claim; scene acceptance while Synopsis lease is active with no stale result persistence.
- [ ] Execute new tests on exact HEAD; inspect actual diagnostic output and concurrent failures.
- [ ] Randomized reference comparison remains open: property tests are not differential tests.
- [ ] Verify storage begin implementation and busy_timeout, and add deterministic lock-contention instrumentation only where real production connection API permits.
- [ ] WAL Recovery applied/verified and Continuity No-op remain open until independently verified.
- [ ] Migration 0.2.0 design gate: archive/restore/delete and branch-local move/reorder require approved data semantics, immutable audit preservation, backup/rollback, fork/merge and old-client behavior. No schema bump in this test-only block.
- [ ] Proposed writing_audit_actions registry and branch-local placement/visibility are candidates, not implemented or approved schema.
- [ ] Do not encode archive as save_draft/move or use metadata as an undocumented substitute.
- [ ] Keep old physical order authoritative until backfill parity and compatibility tests pass; ordering.py remains isolated.
- [ ] Scene Archive/Restore/Delete implementation blocked on migration contract; queue/WAL/continuity work may proceed independently on 0.1.28.

## 2026-12-24 — Reference-vector and CI verification (PLAN2)

- [x] Exact prior HEAD `aafbf8bfa73ffc079e44ad9f503147545a17d0ed`: push Adapter 51637687770 PASS; PR Adapter 51637696908 PASS; PR UI 51637696868 PASS.
- [x] Added public rocicorp/httpie default Base62 single and batch golden vectors as independent fixtures, including SQLite BINARY ordering and duplicate rejection.
- [ ] Execute new golden-vector tests on exact new HEAD; do not assume compatibility beyond tested vectors.
- [ ] Compare randomized valid intervals against reference in test-only environment; document deliberate reversed-bound behavior (NovelForge rejects).
- [ ] Benchmark hot-gap growth and choose rebalance thresholds only from measurements.
- [ ] Verify existing outbox claim, lease fencing, cancellation and stale completion before any queue refactor.
- [ ] Keep production scene ordering, schema 0.1.28, and existing move semantics unchanged until branch-local design is approved.

## 2026-12-24 — Prototype hardening and source triage (PLAN2)

- [x] Previous exact HEAD `b68fb7d95abc39eae73e1f88948ce3cc3da7a378`: Adapter push run 51636666604 PASS, PR Adapter run 51636672825 PASS, PR UI run 51636672855 PASS.
- [x] Removed recursion from fractional midpoint implementation to avoid recursion-limit failure under adversarial repeated insertions.
- [x] Added 6000-iteration lower and upper hot-gap regression tests; execution on new HEAD pending.
- [ ] Differential-test against reference Python implementation using test-only fixtures; no runtime dependency.
- [ ] Measure key length and runtime under hot-gap workloads before defining rebalance thresholds.
- [ ] Integrate ordering only after branch-local hierarchy and migration review; existing shared dense order remains authoritative.
- [ ] Compare SQLite queue prototypes for atomic claim, lease fencing, stale completion rejection, retry and crash recovery; preserve existing outbox contract.
- [ ] Evaluate graphlib for deterministic dependency traversal and cycle detection; do not replace immutable relational lineage.
- [ ] Keep distributed Fugue/CRDT and collision handling research-only until offline multi-writer synchronization is required.
- [ ] Scene archive/restore/delete, cross-branch move matrix, WAL recovery and continuity no-op remain independent P0 gates.

## 2026-12-24 — Dependency-free ordering prototype (PLAN2)

- [x] Added isolated pure-Python Base62 ordering prototype; no schema or runtime dependency change.
- [x] Added unittest coverage for midpoint, integer boundaries, malformed keys, SQLite BINARY collation, balanced batch and seeded random insertion.
- [ ] Exact HEAD CI pending; do not mark tests passed before workflow completion.
- [ ] Integrate only after branch-local hierarchy contract and migration review. Existing move_writing_object uses story-shared dense physical order; prototype is not yet wired to it.
- [ ] Scene archive/restore/delete, cross-branch move matrix, WAL recovery and continuity no-op remain separate open P0 gates.
- [ ] Position-strings/Fugue reserved for distributed replication research; cr-sqlite collision handling and LexoRank balancing are architectural references, not dependencies.

## 2026-12-24 — Synopsis queue Commit B

- [x] Added provider-pinned enqueue, manifest rebuild currentness, existing queue claim/cancellation integration, fenced completion and durable result retrieval.
- [x] Invalid result and identity mismatch quarantine; stale source cancels; completed result stored in immutable outbox row without DDL.
- [ ] Exact HEAD CI and concurrent worker regression remain required before enabling provider dispatch.
- [ ] Dedicated projection table deferred to justified schema migration; current durable result is outbox result_payload.

## 2026-12-24 — Contract separation / dependency / version hygiene (Commit A)

- [x] Deterministic rollup remains outside memory_outbox; no DDL or version bump.
- [x] Reserved SQL task identifier mapped in Python to future chapter_llm_synopsis; worker remains disabled.
- [x] msgspec mandatory (>=0.23,<1), no fallback decoder.
- [x] Added strict immutable ChapterSynopsisResult decoder with bounded payload and hash validation.
- [x] Added contract tests and scoped AST hygiene guard (historical schema.py excluded).
- [ ] Exact HEAD CI pending; Windows Python 3.14 installation and worker integration remain unverified.
- [ ] Commit B: enqueue, source fencing, cancellation, completion, quarantine and atomic synopsis persistence.

## 2026-12-24 — Schema 0.1.28 archive and CI audit (current status)

- [x] Confirmed immutable deterministic rollup archive and ordered source lineage exist in `chapter_rollup_archive.py`; historical 0.1.27-only notes below describe earlier stages, not the current archive implementation.
- [x] Corrected Agent Report migration fixture and both current-version assertions. Exact HEAD CI remains pending.
- [x] Added regression for replacement of a ready Scene Summary under the same summary UID without a branch-version bump: old manifest rejected, historical archive not returned as current, revised archive created. Test execution pending.
- [x] Confirmed move invalidates both chapters inside the structural transaction; note/beat archive is a separate path. Scene-level archive/restore remains unconfirmed; do not conflate it with item archive.
- [ ] Durable aggregate LLM task dispatch, lease fencing and atomic task/projection completion remain open; deterministic archive persistence is not a substitute.
- [ ] ST 1.20.1 fixture compatibility and HUD expansion remain unverified.

## 2026-12-23 — Summary inference prompt framing

- [x] Corrected the accepted-Draft summary prompt wrapper to use actual newline delimiters rather than literal backslash-n text. This keeps the source boundary readable and consistent with the Chapter rollup text framing.
- [x] Added a regression assertion against the exact user-message content passed to the provider.
- [ ] CI for this code/test change is pending; do not mark the regression green before Adapter, Windows and UI workflows finish.
- [ ] This is prompt framing only. It does not implement durable multi-scene Chapter rollup tasks or alter canon lifecycle.

## 2026-12-23 — CI closure for rollup read-snapshot regression

- [x] Adapter workflow run `51400814353`: `adapter-tests` SUCCESS. This includes the Summary Queue 0.1.26 module, full regression suite, compatibility checker and contract smoke.
- [x] The same run's Windows cross-process storage job SUCCESS.
- [ ] UI Visual E2E run `51400814362` was cancelled; it is not a passing result. No UI files changed in the corresponding code/test commit, but UI E2E remains unverified for this block.
- [x] The verified code/test commit is `f16b8320f94efa00c59b7cf1691850cc726043c6`; documentation-only descendant HEAD was `8d3aafee63a49a9390b141989dd7b682b3071631` at the time of this verification.
- [ ] P0 remains unchanged: durable aggregate Chapter Summary task persistence, typed schema, atomic enqueue, dispatch/lease, complete source revalidation and atomic Projection/task completion are not implemented. Keep the rollup helper read-only and do not route it through the single-Draft Summary task.

## 2026-12-23 — Consistent Chapter rollup read snapshots

- [x] Wrapped Chapter scene-summary manifest construction in a single SQLite transaction so hierarchy, accepted-Draft pointers/content hashes and ready Summary Projection rows are read from one consistent database snapshot.
- [x] Added regression coverage for both exception rollback and successful transaction release; after either path, the ordinary accepted-Draft lifecycle can acquire the writer and stale the old Projection as expected.
- [ ] Exact-HEAD CI for code/test commit `f16b8320f94efa00c59b7cf1691850cc726043c6` and subsequent documentation commits is pending. Do not mark the transaction regression verified until Adapter, Windows and UI Visual E2E checks conclude.
- [ ] This does not implement durable multi-scene aggregate tasks. Manifest persistence, typed task schema, atomic enqueue, task-type dispatch, lease handling and full source revalidation + Projection/task completion in one write transaction remain P0.

## 2026-12-23 — Recovery verification after accidental tree deletion

- [x] Restored the full source tree from verified commit `568f613f02d5bdf2a3cb0fa5e95bc88074769631` using ordinary recovery commit `432db0f33986cdc909e0dabc7af50f36205aa888`; preserved the two current documentation files `PLAN2.md` and `docs/UI_UX_AUDIT_2026-12-23.md`.
- [x] Compared restored HEAD with the verified baseline: exactly two documentation files differ; no source, test, workflow, schema, or runtime files are missing.
- [x] Exact recovery-HEAD Adapter push run `51343515410` SUCCESS; Adapter PR run `51343527459` SUCCESS; Windows cross-process storage jobs passed in both runs.
- [x] Exact recovery-HEAD UI Visual E2E PR run `51343527537` SUCCESS.
- [x] PR #3 remains open and unmerged; `main` remains untouched.
- [ ] Next P0: implement Schema 0.1.26 as a transactional rebuild of the existing SQLite `memory_outbox`, preserving extraction rows, provider pins, replay identity, indexes, triggers, lease/status state and foreign-key integrity. Add Summary task contracts and owner checks without inventing Candidate message/swipe provenance.
- [ ] Do not claim automatic Summary generation/rebuild until task-type inference dispatch, accepted-draft source fencing, atomic Summary projection + task completion, lifecycle cancellation and race tests pass on Linux and Windows.

## 2026-12-23 — CI closure and Summary outbox implementation audit

- [x] Closed the exact-HEAD verification for UI/i18n commit `b00a29ea4126c08825de5a6d73a330171bf7a2ec`: Adapter + Windows run `51336765862` completed successfully; the exact current HEAD `568f613f02d5bdf2a3cb0fa5e95bc88074769631` Adapter + Windows run `51336881020` and Visual E2E run `51336881041` both completed successfully. Both jobs in the Adapter run passed.
- [x] PR #3 rechecked: open, mergeable, not merged; head is `568f613f02d5bdf2a3cb0fa5e95bc88074769631`; base remains `main`.
- [x] Audited the actual 0.1.23/0.1.24 outbox DDL, 0.1.25 summary projection DDL, queue claim/heartbeat/retry/quarantine/complete/replay methods, worker dispatch and inference subprocess. Confirmed the current queue is Candidate-only by construction, not merely by Python convention.
- [x] Confirmed the migration 0.1.26 cannot be a simple CHECK alteration: `memory_outbox.task_type` is CHECK-constrained to extraction only; source message/swipe/revision/hash are NOT NULL and the insert trigger requires a matching message and Candidate; task target and source provenance are Candidate-shaped. Summary tasks originate from accepted scene/chapter drafts and must not fabricate message/swipe provenance.
- [ ] P0 — implement a transactional table rebuild for `memory_outbox` preserving all existing extraction rows, replay links, provider pins, lease/status state, indexes and trigger semantics. New Summary task rows need nullable message/swipe/revision provenance, strict accepted-draft identity, task-type-specific schema validation, and source-owner triggers that distinguish Candidate extraction from accepted Summary source. Recreate all triggers/indexes only after data copy; run `foreign_key_check` before commit.
- [ ] P0 — add Summary enqueue/claim/complete path without routing Summary results through `_insert_canon_proposals`. Validate exact accepted pointer, status, content hash, branch state version, task identity and lease token under one `BEGIN IMMEDIATE`; call `put_summary_projection(..., transaction_open=True)` and complete the task in that same transaction.
- [ ] P0 — refactor source-current validation into task-type-specific checks. Current `_memory_task_source_is_current` dereferences Candidate message/swipe/revision fields and cannot safely validate a Summary task with no source message.
- [ ] P0 — inference dispatcher must select a strict extraction or Summary contract by `task_type`; preserve existing extraction prompt/result schema byte-for-byte where possible. Summary result must be a strict object with exactly `summary_kind`, `summary_text`, `source_draft_uid`, `source_content_hash`.
- [ ] P0 — lifecycle cancellation and final completion revalidation must cover accepted-draft replacement, edit, swipe, delete and branch fork; completion revalidation remains authoritative even if cancellation missed a race.
- [ ] P0 — add migration preservation, mixed-task claim, idempotency, lease rotation/two-worker, provider mismatch, malformed/oversized output quarantine, stale accepted-pointer race, atomic projection+task completion, replay/retention and Linux/Windows tests. Existing extraction tests must remain unchanged and pass.
- [ ] P1 — add Summary generation status to UI only after the above API/worker contract and end-to-end tests pass. No cosmetic controls or fake queue state.

## 2026-12-23 — Consolidated remaining-work + UI/UX review

- [x] Rechecked current branch/PR and the exact-HEAD CI for the atomic Summary persistence preparation commit `529edc7a890e269d04a2ba3139148acaee5c59fb`: Adapter, Windows cross-process storage and Visual E2E all passed.
- [x] Reviewed the current UI shell, 50+ modular UI files, responsive/modern CSS layers, Feature Registry, Plot Grid and existing visual/i18n tests. Existing UI already has Navigator/Inspector panes, manuscript editor, Focus/Zen, themes, command palette, search, help/settings, Plot Grid/heatmap, corkboard, timeline, branch comparison/graph, Lore, continuity and diagnostics. Do not add duplicate panels or a framework rewrite.
- [x] Found and fixed hardcoded English in the Plot Grid Character Appearance Heatmap. Empty state, legend, matrix label, row heading, empty-cell accessible name and cell detail are now localized in all eight shipped UI locales (en/ru/uk/de/fr/ja/ko/zh).
- [x] Exact-HEAD CI for `b58c449221e9de5b4140c603a14ae6fa53b2cb39`: Adapter + Windows storage run `51336103060` SUCCESS; Visual E2E run `51336103074` SUCCESS; additional Adapter run `51336096622` SUCCESS. The six-key i18n/semantic-table regression is included in the Adapter suite.
- [x] Follow-up localized the visible POV / Event Links cell-detail text as well; commit `b00a29ea4126c08825de5a6d73a330171bf7a2ec`. Exact-HEAD CI for this additive refinement is queued and pending.
- [x] Added a semantic table caption and explicit accessible names for empty cells; added locale-key/placeholder/accessibility regression coverage. UI fix commit: `b58c449221e9de5b4140c603a14ae6fa53b2cb39`.
- [ ] Exact-HEAD CI for `b58c449...` is queued/running at this entry; do not mark this UI fix verified until Adapter/i18n, Windows and Visual E2E workflows conclude successfully.
- [ ] Next UI audit gate: keyboard-only traversal and focus restoration for every dialog/popover, 200% zoom/reflow, 320px and 390px mobile, Windows 125%/150% DPI, theme-by-theme WCAG 2.2 AA contrast, forced-colors, reduced-motion and screen-reader table/dialog behavior. Existing viewport E2E (1440/1024/768/390) is useful but does not prove these criteria.
- [ ] Preserve no-drag alternatives: Navigator already has explicit Move Up/Down/Move To controls. Verify every other drag/drop surface has equivalent single-pointer and keyboard operations before expanding it.
- [ ] UI feature additions should be workflow-gated: (1) Summary queue state/actions only after migration 0.1.26 and worker lifecycle are stable; (2) World Info dry-run UI only after a permission-aware API returns POV-filtered data; (3) optional compact/comfortable density only after user workflow testing. No speculative graph/canvas or extra dependency is approved.
- [ ] P0 — Durable Summary: implement migration 0.1.26 in the existing SQLite outbox; keep extraction semantics unchanged; add Summary task identity/idempotency, provider pinning, task-type inference dispatch, accepted-draft revalidation and atomic Summary + task completion; cancel/fence stale tasks across edit/swipe/delete/fork. Required race/migration/provider/quarantine/Linux+Windows tests are in the lifecycle roadmap.
- [ ] P0 — lifecycle completion: add durable worker completion tests that prove stale results cannot resurrect data after swipe/edit/delete; existing synchronous `orchestrate()` source fence tests are not a substitute for queue completion.
- [ ] P0 — Summary generation/rebuild: automatic one_line + detailed generation is not implemented; recursive chapter-from-scene lineage and invalidation scheduling remain separate gates. Existing projections/context injection are read-path foundations only.
- [ ] P1 — World Info parity: state-condition evaluator exists as a pure prototype and shared dry-run selector exists, but state conditions are not wired into activation; sticky/cooldown/delay/probability/recursion are preserved metadata, not executed behavior. Keep ACL independent.
- [ ] P1 — Provider/operations: live LM Studio/KoboldCPP + Gemma smoke test; operator-supplied artifact digests are not provider-host file verification; cross-process provider/profile JSON locking, token-usage journal retention and coordinated safe restore ownership remain open.
- [ ] P1 — Authoring lifecycle/UI behavior: Book archive/restore and Book Goal persistence; full Navigator add/move/reorder/branch-switch race matrix; Find & Replace stale-preview/single-flight/Unicode/whole-word/cap cases; global regex search remains fail-closed until candidate enumeration is complete.
- [ ] P2 — Recall and search: typed read-only lore lookup and bounded graph recall over existing FTS5/Ledger links; production CJK trigram index needs benchmarks; snowballstemmer benchmark pending; Pydantic remains deferred until one validation authority is chosen.
- [ ] P2 — Lorebook advanced behavior: sticky activation only after accepted-turn identity and branch/swipe semantics are stable; no second canonical store/index.
- [ ] PR #3 remains open/unmerged; branch only; do not merge or modify `main` without explicit instruction.

Detailed UI/UX comparison and acceptance gates: [docs/UI_UX_AUDIT_2026-12-23.md](docs/UI_UX_AUDIT_2026-12-23.md).

## 2026-12-23 — Durable Summary generation: queue contract audit

- [x] Audited the existing 0.1.25 outbox, worker bridge, host runner, inference subprocess and Summary Projection persistence API before implementation.
- [x] Confirmed the existing outbox is Candidate-extraction-only by schema CHECK and completion semantics; inference currently always returns extraction records and completion always creates Canon Proposals. Reusing that path for Summary text would be incorrect.
- [x] Documented the safe extension contract in `docs/MEMORY_LIFECYCLE_QUEUE_RECALL_ROADMAP_2026-12-22.md`: one SQLite outbox, explicit task-type dispatch, accepted-draft source identity, provider pinning, idempotency, transactional completion, lifecycle cancellation and mandatory race tests.
- [ ] Migration 0.1.26 and generic Summary task implementation are not yet written. No second queue/database and no direct model-to-Summary writes are permitted.

## 2026-12-23 — Summary Context Builder exact-HEAD verification

- [x] Exact code/test HEAD `06cad26154f33e701b22f109fa4372cbb985d2cd`: Adapter workflow run `51326149809` passed; Adapter job and Windows cross-process storage job both succeeded.
- [x] Explicit step 56, Writing Context Builder 0.1.10, passed; step 59, World Info resolver and L4 ACL fail-closed, passed; full regression, Compatibility Checker and Contract Smoke passed.
- [x] Three Summary Context regressions executed: scene + parent chapter injection with detailed preference, stale source rejection, and hidden-L4 summary suppression for limited POV.
- [x] Corrected the test to obtain `summary_uid` from the public `get_summary_projection()` result rather than assuming the context block exposes internal metadata.
- [x] Static route audit covered Runtime generation, `/api/context`, `/api/context/preview`, MCP context proxy, `/api/search`, SillyTavern extension and server plugin. This is a code-path audit, not a complete runtime security proof.
- [ ] Automatic Summary generation/rebuild scheduling remains unimplemented. No automatic LLM generation or recursive rebuild is claimed.
- PR #3 remains open/unmerged; branch head is this code/test commit; `main` unchanged.

## 2026-12-23 — Wire Summary Projections into Novel Writing Context\n\n- [x] `build_writing_context()` now reads the new `memory_summaries` projections through `get_summary_projection()` for the active scene/chapter and prefers `detailed`, falling back to `one_line`.\n- [x] Projection reads remain fail-closed: the getter validates the current accepted Draft pointer, status and SHA-256 before a block can enter the context; stale source projections are not injected.
- [x] Summary text is withheld for limited POV whenever hidden L4 knowledge exists, because summaries have no per-fact `known_by` metadata; legacy summary fallback is gated by the same rule.\n- [x] Legacy `resolve_summary` remains as a compatibility fallback only when no new projection is available; RP mode still exits before manuscript summaries.\n- [x] Added context integration regressions for scene + parent chapter projection injection, detailed-over-one-line preference, and stale accepted-source rejection.\n- [x] Added a regression proving an otherwise current Summary cannot paraphrase L4 knowledge hidden from the active POV.
- [ ] Automatic Summary generation/rebuild scheduling remains separate and is not claimed as implemented; exact-HEAD CI pending.\n\n## 2026-12-23 — Final verification after World Info fixture correction

- [x] Exact code/workflow HEAD `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f`: Adapter push `51316208230` PASS; Adapter PR `51316218384` PASS; Windows cross-process storage PASS in both.
- [x] Explicit World Info resolver and L4 ACL test step passed 30/30, including branch scoping, resolver failure/missing/invalid values, hidden-L4 non-activation, and independent global-budget/ACL behavior.
- [x] Full regression suite, Compatibility Checker 52/52 and Contract Smoke passed in both Adapter runs.
- [x] Visual E2E PR run `51316218444` PASS: 23/23 UI tests and 6/6 Provider Catalog tests; Feature Registry preflight checks all ten declared modules.
- [x] Summary current accepted-pointer + SHA-256 checks, stale scene-to-chapter lineage invalidation, provider artifact pinning, and lifecycle cancellation regressions passed.
- [ ] Context Builder injection / automatic Summary generation and rebuild scheduling remain open.
- [ ] Provider artifact hashes remain operator-supplied; loaded-file verification on the provider host is not implemented.
- [ ] Live LM Studio/KoboldCPP + Gemma smoke test and broader alternate context injection path audit remain open.
- PR #3 remains open/unmerged; base is `main`; `main` was not modified.

## World Info CI fixture correction (2026-12-23)

- [x] Explicit CI step now runs tests/test_phase6_worldinfo.py; first execution ran 30 tests and exposed one stale branch-scope fixture missing its second Writing Project. The other 29 tests passed, including hidden-L4 ACL and resolver fail-closed cases.
- [x] Added the required second-branch Writing Project to the fixture; no production validation was relaxed.
- [x] Exact-HEAD World Info resolver/L4 ACL suite passed 30/30; Adapter push `51316208230` and PR `51316218384` both passed, including full regression, Compatibility Checker 52/52 and Contract Smoke.

## 2026-12-23 — Summary source integrity and Feature Registry preflight (exact code/test HEAD)

- [x] Summary Projection write/read now requires the source draft to be the object's current accepted_draft_uid, as well as accepted status and matching SHA-256 content hash.
- [x] Summary stale-source regression uses the actual accepted pointer and public create_draft()/accept_draft() lifecycle; replacing a scene's accepted draft invalidates the scene projection and its linked chapter projection.
- [x] Added Status Board and Command Palette requiredElements preflight; expanded browser preflight coverage to all ten declared modules.
- [x] Adapter push run `51314939435` and PR run `51314949860` passed on HEAD `f362aeda1d5f7a7a71d24c89ce78c367fa4586ac`, including Quick Idea/Summary lineage, durable provider pinning, full regression, Compatibility Checker 52/52 and Contract Smoke. Windows cross-process storage passed in both runs.
- [x] Visual E2E PR run `51314949859` passed on the same HEAD: 23/23 responsive UI tests and 6/6 Provider Catalog/VRAM tests; the ten-module Feature Registry preflight test passed.
- [x] Added and passed an explicit Adapter CI step for `tests/test_phase6_worldinfo.py`: 30/30 tests, including branch scoping, missing/invalid resolver fail-closed, hidden L4 knowledge non-activation and independent ACL/budget behavior.
- [ ] Context Builder injection/automatic Summary generation and rebuild scheduling remain open; Summary persistence, source validation and lineage are not the same as automatic generation.
- [ ] Provider artifact hashes remain operator-supplied; NovelForge does not independently hash the model files loaded by a remote/local provider host.
- [ ] Local LM Studio/KoboldCPP + Gemma live-provider smoke test remains separate from mock/CI verification.
- PR #3 remains open/unmerged; `main` untouched.

## Summary stale-test parent pointer correction (2026-12-23)

- [x] Stale-source test now reads the real current accepted_draft_uid from writing_object_state and uses it as the replacement Candidate's parent; no synthetic UID assumptions remain.
- [x] Exact-HEAD Summary current-pointer validation and linked chapter invalidation passed on `f362aeda1d5f7a7a71d24c89ce78c367fa4586ac`; Adapter push `51314939435` and PR `51314949860` passed, Visual E2E `51314949859` passed 23/23 UI + 6/6 Provider Catalog.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; main untouched.

## Summary fixture API return-shape correction (2026-12-23)

- [x] Corrected the accepted-source fixture helper to read the returned Draft from accept_draft()['draft']; the API also exposes accepted_draft_uid separately.
- [x] Exact-HEAD Adapter CI confirmed current-pointer validation and stale ancestor propagation on `f362aeda1d5f7a7a71d24c89ce78c367fa4586ac`; Adapter push `51314939435` and PR `51314949860` passed.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; main untouched.

## Summary current-accepted-pointer + Feature Registry preflight batch (2026-12-23)

- [x] Summary persistence and reads now require source_draft_uid to equal the branch/object's current accepted_draft_uid, in addition to accepted status and SHA-256 validation.
- [x] Summary lineage fixture helper now creates and accepts source drafts through the public immutable lifecycle API rather than inserting synthetic accepted rows without an accepted pointer.
- [x] Audited registered module bind paths. Added mandatory preflight for Status Board's unguarded status-render targets and Command Palette's search/results surface; expanded browser preflight coverage to all ten registrations that declare requiredElements.
- [x] Summary freshness and all ten declared Feature Registry preflight selectors passed on `f362aeda1d5f7a7a71d24c89ce78c367fa4586ac`; Visual E2E `51314949859` passed 23/23 UI + 6/6 Provider Catalog.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; main untouched.

## Summary Projection source validation SQL fix (2026-12-23)

- [x] Fixed a production formatting bug in SummaryProjectionMixin.get_summary_projection(): SQL table/column identifiers are formatted separately; branch, target and source-draft values are passed as three bound parameters.
- [x] Scene-summary freshness and ancestor invalidation passed; full regression, Compatibility Checker 52/52 and Contract Smoke passed in Adapter push `51314939435` and PR `51314949860`.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; main untouched.

## Accepted-source freshness regression correction (2026-12-23)

- [x] Corrected the stale Summary lineage test to respect immutable accepted-draft lifecycle: it now creates and accepts a replacement Candidate through create_draft() / accept_draft(), allowing the previous source to become archived through the supported transition.
- [x] Accepted-draft lifecycle fixture correction and all Summary lineage cases passed in Adapter push `51314939435` and PR `51314949860`.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; main untouched.

## Summary lineage test fixture correction (2026-12-23 12:24 +02:00)

- [x] Cross-branch Summary test now creates a branch-b-owned Project → Book → Chapter → Scene fixture, satisfying the Adapter's story ownership trigger before asserting that cross-branch lineage is rejected.
- [x] All Summary lineage cases and explicit provider artifact pinning tests passed in Adapter push `51314939435` and PR `51314949860`.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; `main` untouched.

## CI wiring follow-up (2026-12-23 12:20 +02:00)

- [x] Wire `tests/test_provider_pinning.py` into Adapter CI: compile and execute the dedicated artifact/fingerprint tests explicitly.
- [x] Summary lineage regressions are in the already-executed `tests/test_quick_idea_inbox.py` workflow step.
- [ ] Exact-HEAD run must confirm the new provider pin step and Summary lineage regressions.
- [ ] Context Builder integration / automatic Summary generation and rebuild scheduling remain open.
- [ ] Verify World Info/L4 ACL on exact HEAD and inspect alternate context injection paths.
- PR #3 remains open/unmerged; `main` untouched.

## Additional CI follow-up (2026-12-23 12:15 +02:00)

- [x] Fixed another stale Schema 0.1.23 assertion in `tests/test_quick_idea_inbox.py`; migration now expects 0.1.25.
- [x] Added Summary Projection lineage regressions for cross-branch rejection, chapter/scene ownership, cycle rejection and stale ancestor invalidation.
- [ ] Exact-HEAD CI must confirm these tests; implementation is not considered closed until then.
- [ ] Context Builder integration, automatic Summary generation and rebuild scheduling remain open.
- [x] Direct World Info resolver/L4 ACL fail-closed tests passed 30/30 on `d37eb1e85bb134f05c5dcad6f3aa5f970b0b181f` (Adapter push `51316208230`, PR `51316218384`).
- [ ] Broader alternate context injection path audit remains open.
- PR #3 remains open/unmerged; do not modify `main`.

## Consolidated follow-up batch (2026-12-23 12:07 +02:00)

- [x] Provider artifact identity: optional `model_artifact_sha256` and ordered `auxiliary_artifact_sha256s` are validated and included in provider fingerprints when supplied. Legacy configs omit these fields from fingerprint material, preserving existing durable task pins. Metadata is operator-supplied; no provider-side file discovery/hash claim.
- [x] Lifecycle regressions added for `on_swipe`, `on_swipe_delete`, and `on_delete`: each asserts leased outbox cancellation, cleared lease fields and rejection of stale heartbeat. Existing `on_edit` regression retained.
- [ ] Summary Projection lineage regressions for cross-branch links, incorrect chapter/scene ownership, cycle rejection and stale ancestor propagation remain open.
- [ ] Context Builder integration, automatic Summary generation and rebuild scheduling remain open; persistence does not imply automatic generation or injection.
- [ ] Confirm World Info/L4 ACL tests on an exact consolidated HEAD and inspect alternate context injection paths.
- [ ] Run one exact-HEAD Adapter workflow after current overlapping runs settle; then run Visual E2E separately. No CI success is inferred from a running job.
- PR #3 remains open/unmerged; do not modify `main`.

> Актуальный срез: 2026-12-23 (UTC+2). Рабочая ветка: `work/novelforge-output-contract-e1-e8`; PR #3 открыт, не слит, base `main`. Adapter/Schema: 0.1.25 / 0.1.25.0-rc1. На HEAD `a22eb676` Adapter runs `51280971082` и `51281169038` завершились ошибкой на одном устаревшем schema assertion в `tests/test_adapter_019_writing_drafts.py` (ожидалось 0.1.23 вместо 0.1.25); Windows cross-process storage в обоих runs PASS. Исправление всех устаревших `0.1.23` ожиданий в этом тесте внесено следующим commit; новый exact-HEAD CI ещё не запускался. Visual E2E run `51280971084` был cancelled на checkout из-за перекрывающихся запусков; требуется отдельный повтор после Adapter. Не менять `main`, не сливать PR #3.
> Срез: 2026-12-22 (UTC+2). Рабочая ветка: `work/novelforge-output-contract-e1-e8`; последний code/test HEAD `aa41ab1442358c962e1d3ed7aa7b3524bb6d8323`; docs/plan HEAD после behavioral Find & Replace test: `8cdc0681c9a3cbcaaf6eab1007c94373000b16b0` (документационные commits после code/test HEAD; exact-head CI для этих docs commits ещё не подтверждён). Capability Layer Stage 3 включён; Adapter 0.1.21 / Schema 0.1.21. Exact-head Adapter CI на UI code/test HEAD `becfd56` прошёл полностью: run `50937677829` (61 steps, включая UI syntax/i18n, standalone API, full regression, Compatibility Checker и Contract Smoke). Exact-head Adapter CI на docs/plan HEAD `11366aa1a8edb0dab5b307660219d1274936b385` завершился успешно: run `50937773732` (все 59 шагов PASS). Visual E2E run `50937773409` завершился со статусом `cancelled`; его успешные отдельные шаги не засчитываются как завершённый workflow — требуется новый uncancelled exact-head run. PR #3 открыт, не слит; `main` не изменялся в этом проходе.
> Операционная поправка: при создании `writerblock.js` один вызов создания файла по ошибке не указал рабочую ветку и временно добавил файл в `main`. Файл был немедленно удалён компенсирующим commit `42c5becb9be1e4852f6838fe0cc0bc5f0b910fc1`; содержимое `main` восстановлено, но в истории `main` остались два компенсирующих commit (создание и удаление). Дальнейшие изменения выполнялись только в рабочей ветке.
> Основной журнал изменений остаётся в [Plan.md](Plan.md). Этот документ — сводный реестр незавершённых задач из предыдущих обсуждений.
> На HEAD `0b80d982` прошли Adapter push `50625856328`, Adapter PR `50625861718` и Visual E2E `50625861745`. Schema/Adapter — 0.1.19 / 0.1.19.0-rc1.

## CI batching policy and current follow-up (2026-12-23)

- Group documentation, reference material, examples, compatibility notes and non-runtime refactors into coherent batches; do not trigger a full CI run for each small documentation-only commit.
- Run focused checks only when a change touches executable code or a contract. Run the full Adapter + Visual E2E workflows at stable checkpoints after a related implementation batch, avoiding overlapping runs that cancel Visual E2E at checkout.
- Exact-head Adapter runs `51280971082` (head `dce30c7a`) and `51281169038` (head `a22eb676`) both completed with Adapter job FAILURE at the same stale assertion in `tests/test_adapter_019_writing_drafts.py`: snapshot schema expected `0.1.23` while the current schema is `0.1.25`. Migration, writing hierarchy, writing state, reference-project fixture and Windows cross-process storage steps passed in the captured logs.
- [x] Correct all stale `0.1.23` literals in `tests/test_adapter_019_writing_drafts.py` to the current `0.1.25`, including the fork snapshot assertion and migration idempotency expectations; update its historical docstring.
- [ ] Re-run Adapter CI once on the consolidated code batch; inspect the next first failure before further edits. Re-run Visual E2E separately after Adapter workflow settles to avoid cancellation.
- [ ] Summary lineage tests, provider artifact/shard identity pinning, direct L4 ACL/World Info tests and remaining lifecycle stale-result tests stay in the next code batch; do not mark complete based on adjacent passing tests.

## Provider Pinning / Runner Control / Summary Projections — implementation

- [x] Schema 0.1.24 adds immutable provider pin fields to memory_outbox; enqueue pins provider id/type, exact model and a non-secret configuration fingerprint.
- [x] Inference resolves only the pinned provider and fails closed on mismatch; it never falls back to the currently active provider.
- [x] Legacy pre-pin tasks are explicitly legacy_unpinned and require deliberate replay/re-enqueue.
- [x] Runner exposes enable/disable/status. Disable stops new claims and lets an already leased task finish; plugin shutdown kills the inference child and leaves the lease to expire.
- [x] Local plugin routes expose Runner status, enable and disable.
- [x] Schema 0.1.25 adds branch-scoped one_line/detailed summary projections and lineage. Projection writes require an accepted scene/chapter draft and exact content hash; reads revalidate source freshness.
- [ ] Automatic Summary inference scheduling and recursive ancestor invalidation/rebuild remain follow-up work.
- [ ] Exact-HEAD Adapter CI, Visual E2E and Windows/KoboldCPP smoke tests are required before marking the code verified.

## Summary projection status (Schema 0.1.25)

- [x] Canonical SQLite stores separate `one_line` and `detailed` projections over accepted scene/chapter drafts, with source content hash, branch, generator/profile versions and freshness status.
- [x] Same-branch summary lineage is persisted separately; summary text remains derived context and never Canon.
- [ ] Automated model generation, recursive parent invalidation and rebuild scheduling are not implemented in this slice.

## 0. Правила
- Работать только в указанной рабочей ветке; не менять `main`, не сливать PR #3, без force-push/reset/rebase.
- Перед изменением проверять код, тесты и документацию; не дублировать готовое.
- Статус DONE ставить только после проверки соответствующего HEAD; старые CI результаты не засчитывать.
- Core задаёт нарративные правила, Adapter — контекст/память/валидацию/хранение, модель пишет прозу.
- Novel Writing — основной сценарий, RP — вторичный, Replay/Recovery — дополнительный.
- Поддерживать KoboldCPP Standalone и KoboldCPP + SillyTavern, сохраняя provider-neutral гибкость.
- Не создавать вторую каноническую БД; SQLite Adapter остаётся источником истины.
- Не вводить тяжёлый build pipeline и не ослаблять CSP.

## 1. Уже имеющееся — не реализовывать повторно
- [x] Core 2.2.4, Schema 0.1.21, Adapter 0.1.21.0-rc1 и SQLite.
- [x] Standalone Runtime, KoboldCPP, OpenAI-compatible transport, streaming/cancellation.
- [x] Authoring Desk: Navigator / Writing Surface / Inspector, branches, writing hierarchy, Freeform.
- [x] Candidate workflow, immutable drafts, explicit acceptance; Draft ≠ Accepted Canon.
- [x] Canon Proposal Review, Context Pack Inspector, Continuity/Editorial Review, Integrity Audit, Runtime Diagnostics.
- [x] Provider catalog/direct connection, provider/model hot-swap, presets.
- [x] Lore в Navigator, Entities, Mentions, Highlights, Find & Replace.
- [x] Typewriter Scroll в Companion Lens; OLED theme; Levenshtein warning в Lore — проверить и улучшать, не дублировать.
- [x] Scene/Chapter timeline, Event Linking, Branch Compare, command palette, keyboard shortcuts.
- [x] Relationship Matrix, Tension Curve, Semantic Search, Export Readiness, Chronology, Branch Graph и другие уже подключённые модули.
- [x] Help EN/RU/UK и live-locale E2E добавлены; подтверждать актуальным CI.
- [x] UI locales (8 словарей) и i18n parity tests.
- [x] Static asset allowlist и strict CSP; новые модули должны попадать в allowlist и тесты.

## Block B — prose styles and specialized presets (implemented; CI verified)

- [x] Add five new Core styles: Close Free Indirect Discourse, Camera-Eye / Objective, Epistolary & Archival, Wry & Sardonic, Dynamic Adventure.
- [x] Reuse existing Lyrical Sensory style; do not duplicate its prompt.
- [x] Add all five new style IDs to Core prompts, prompt_order and the existing `style_module` group; default disabled.
- [x] Add five built-in presets: Ultra-Micro Local Writer, De-Slop Surgical Revision, Wry Adventure, Cinematic Objective / Screenplay, Epistolary & Archival Lore.
- [x] Validate every new preset module reference against Core; zero unknown IDs. Keep each preset's enabled style selection mutually exclusive (max one active style module).
- [x] Add catalog labels in EN/RU/UK/DE/FR/JA/KO/ZH.
- [x] Add `tests/test_extended_style_preset_catalog.py` and wire it into Adapter CI.
- [x] Update `docs/PRESET_RUNTIME_STYLES_AND_SPECIALIZED_CATALOG_2026-12-20.md`, `Plan.md` and this backlog.
- [x] Exact code/test HEAD `2412b99`: Adapter CI run `50746123894` passed 55/55.
- [x] Clean Visual E2E run `50745658335` on `6cd3cc4` passed 13 responsive UI + 6 provider catalog tests; superseded by latest run `50746123846` on `2412b990` (14 responsive UI + 6 provider tests, all passed).
- [ ] Run local Windows + KoboldCPP + Gemma 4 26B-A4B generation smoke tests; verify prompt budget and actual output quality. The “Ultra-Micro” preset is a lean module selection, not a verified 900-token guarantee.

## Block C — Lore, Backup and Author Voice utilities (implementation and CI wiring verified; deeper populated-project behavior still pending)

- [x] Add offline Lore name generation in the existing entity dialog: Neutral, Slavic/Eastern, Nordic/Harsh, Melodic/Elvish, Sci-Fi/Modern. Generation is local, editable, and does not create Canon by itself.
- [x] Extend Lore Audit with Dormant Entities / Last Seen. It uses the branch's ordered hierarchy scenes and explicit continuity-index `source_refs`; entities not referenced in the latest five scenes are reported with their last seen scene and scene gap. No semantic inference or Canon mutation.
- [x] Wire both existing backup buttons to the existing verified SQLite backup endpoint. The endpoint already used SQLite online backup plus integrity/foreign-key validation; the UI now downloads the attachment, reports the filename and errors, and prevents duplicate clicks. Restore remains CLI-only.
- [x] Add Author Voice Drift Check. Existing project metadata already stores an author voice sample (max 4,000 chars); the new action prepares a report-only Line Editor review against the selected Candidate and explicitly forbids rewriting or Canon changes.
- [x] Localize new controls and messages in EN/RU/UK/DE/FR/JA/KO/ZH.
- [x] Add `tests/test_block_c_lore_backup_voice.py` and wire it into Adapter CI.
- [x] Add `docs/LORE_BACKUP_AUTHOR_VOICE_2026-12-20.md`.
- [x] Exact code/test HEAD `2412b99`: Adapter CI run `50746123894` passed 55/55.
- [x] Clean Visual E2E on `2412b990` confirms responsive UI, Feature Registry and Block C control-presence/wiring checks pass.
- [x] Behavior-level populated Lore/dormant-window, actual Backup download content/headers and Author Voice report-only/no-mutation checks are covered by passing Playwright tests; Author Voice uses a deterministic mock provider, not a live local model.
- [x] Populated-project Lore test verifies six ordered scenes, last-seen source and five-scene gap; recent entity is excluded from dormant findings.
- [x] Duplicate local-generation status entry consolidated; canonical live test gate remains open above and in the LOCAL-VERIFY section.

Implementation notes: no new database or backup format was introduced. Name generation is offline. Dormant status is an advisory derived from explicit scene provenance only. Author Voice Drift Check creates a report request only; it does not modify Candidate or Canon. Backup endpoint remains read-only GET and creates a validated temporary snapshot before streaming.

## Character Arc — PARTIAL (storage/UI/context implemented; Canon Proposal promotion pending)
- [x] Added additive Adapter migration 0.1.18 and branch-scoped `writing_character_arcs` in the existing SQLite database.
- [x] Persisted Ghost / Lie / Truth / Want / Need with mutable scope, author provenance, per-character version and branch state-version locking.
- [x] Added GET/POST `/api/character-arc`; only the selected POV UID is eligible for Context Builder inclusion.
- [x] Added fork snapshot capture/materialization and row-count verification; stable continuity character UIDs are retained while branch_uid is remapped.
- [x] Added Details inspector fields, explicit save, POV-change reload, and EN/RU/UK/DE/FR/JA/KO/ZH translations.
- [x] Adapter tests cover round-trip validation, optimistic locking, branch fork/isolation, selected-POV Context Builder inclusion and migration; Adapter CI `50607711235` passed on code HEAD `976a002`.
- [~] Added browser-level Playwright coverage for the explicit Arc → Canon Review handoff. POV switching, empty POV, save/reload and branch-switch persistence still need populated-project coverage.
- [x] Safe explicit handoff to the existing Canon Proposal review is implemented and browser-tested (`test_character_arc_canon_review_handoff_is_explicit`). Arc is not auto-converted: only validated Candidate `proposed_state` records can become proposals; automatic Arc field mapping remains intentionally unsupported.
- Guardrails: keep Ghost/Lie/Truth/Want/Need in their own structured fields/table with author provenance; never place Arc content in `cause`, never write directly to INIT/Ledger/Canon, and never bypass explicit Proposal → Approve → Apply.

## 2. Feature Registry — PARTIAL (lifecycle + initial DOM preflight implemented and CI-verified)
Реализованы registry, register/activate, dependency checks, statuses/snapshot и wiring в app.js. Lifecycle API и первые реальные teardown реализованы; Settings → Modules подключён, ожидает CI/runtime проверки.

### Registry и зависимости

Аудит текущего `app.js`: зарегистрировано 34 UI-модуля. Help, Scene HUD и Writer's Block Helper имеют реальные `destroy()`; остальные 31 безопасно отключать live пока нельзя, поэтому Settings использует restart-deferred disable для optional modules, а required/core modules защищены от отключения. Companion и modern-layer загружаются отдельными script-тегами вне Feature Registry; определить их как shared/required services либо добавить настоящий lifecycle отдельно.
- [x] Добавлены `enable()` / `disable()` и `snapshot()` расширен метаданными; отключение без `destroy()` запрещено. Runtime Registry tests и актуальный Adapter CI run `50754367959` прошли.
- [x] Подключено управление enable/disable в Settings → Modules; предпочтения сохраняются в localStorage и восстанавливаются при старте. Проверить CI и повторные циклы enable/disable.
- [~] Registry поддерживает kind/required; в app.js размечены Core и часть Integration/Optional. Остальные модули требуют классификации.
- [x] Required Core modules (Editor, Canon, Continuity, Details, Entities, Mentions, Workspace, Status Board, Settings) защищены от отключения.
- [~] Registry preflight проверяет declared `requiredElements` через `document.querySelector` до bind, переводит feature в `blocked` с точным списком отсутствующих селекторов и повторно проверяет при enable. Объявлены Editor, Workspace, Help, Scene HUD и Writer's Block Helper; остальные модули ещё требуют аудита/деклараций.
- [x] Обнаружение неизвестных зависимостей и циклов до активации реализовано и покрыто runtime tests; актуальный CI ещё ожидается.
- [x] Порядок активации зависимостей проверен (Entities → Mentions → Lore; Editor до зависимых функций); Registry каскадно отключает dependents в обратном порядке. Playwright `test_module_preferences_reconcile_transitive_dependency_graph` и актуальный Visual E2E run `50754367919` прошли.
- [x] Registry блокирует отключение dependency при активных dependents без `cascade: true`; Settings UI требует подтверждение каскада и сохраняет все затронутые preference flags.
- [x] Registry сохраняет идемпотентную активацию; Help и Writer's Block Helper имеют проверенный teardown/rebind. Playwright lifecycle tests прошли в актуальном Visual E2E run `50754367919`; Scene HUD teardown остаётся отдельным частичным пунктом ниже.
- [~] При ошибке bind Registry пытается вызвать реальный `destroy()` и добавляет cleanup failure к диагностике; полноценная UI-диагностика остаётся открытой.
- [~] Добавлено сохранение/восстановление предпочтений optional modules; повреждённое значение сбрасывается к пустым defaults. Нужны тесты повреждённых данных.
- [x] Settings → Modules показывает status, dependencies, описание и причины ошибок/blocked.

### Cleanup
- [~] Help: добавлен `destroy()`, снимающий listeners и отключающий MutationObserver; повторный bind защищён от дублей. Ожидает CI/runtime проверки.
- [~] Scene HUD: добавлен `destroy()`, очищающий listeners (включая document-level event), закрывающий split pane и инвалидирующий устаревшие async callbacks. Навигация Candidate блокирует teardown пока операция не завершена.
- [x] Выполнена source-level инвентаризация всех 46 JS-файлов modules: listeners/timers/observers/AbortController и реальные destroy(); результаты и ограничения записаны в `docs/ADAPTER_MODULE_MAP.md`.
- [x] No-op destroy() не добавлялись; unloadable определяется только наличием реального teardown-контракта.
- [x] Core/required UI features защищены Registry от disable; SQLite/storage и Candidate/Canon data paths не представлены как отключаемые UI-модули.

### Settings и тесты
- [x] Settings → Modules: список, статус, dependencies, описание, enable/disable, причины недоступности и ошибка; cascade требует подтверждения.
- [x] Disabled modules доступны для повторного включения при активных зависимостях.
- [x] Добавлены переводы модуля и статусов в 8 UI locales (EN/RU/UK/DE/FR/JA/KO/ZH); проверить parity CI.
- [x] Node runtime suite для Registry (idempotence, dependency order, reverse cascade, required protection, bind cleanup, DOM preflight/missing selector/retry) прошёл на code HEAD `0b80d982` в Adapter CI `50625856328` и `50625861718`.
- [x] Playwright: Help optional module выключается/включается; UI и обработчики корректно снимаются/восстанавливаются без дублей. Visual E2E `50625861745` PASS; 9 browser tests, включая Writer's Block и populated Inbox/Audit scenarios.
- [x] Проверены ключевые dependency declarations и порядок запуска (Lore после Entities+Mentions; Mentions после Entities; Highlights/Receipts после Mentions+Editor; Details после Continuity).
- [x] Устаревшие assertions прямого bind для Highlights, Settings, Export, Import, World Info, Presets, Receipts и Help заменены на проверки регистрации/активации через Feature Registry; актуальный Adapter CI run `50754367959` прошёл.

## 3. Недостающие писательские функции
Перед реализацией проверить текущий код и расширять существующие модули/Adapter, не плодить дубли.

- [ ] **Ghost Mode** — отдельный режим фокуса, не путать с Paragraph Focus или текущим Zen; восстановление панелей/фокуса, shortcut, preference.
- [x] **Scene / Sequel + Value Shift** — Goal / Conflict / Disaster, Reaction / Dilemma / Decision, начальное/конечное значение, направление и обоснование сохраняются в `writing_object_state.metadata.scene_structure`, branch-scoped, с optimistic locking; структура передаётся в Writing Context Pack. Явный переключатель Scene/Sequel и предупреждение при одинаковых Start/End Value реализованы и проверены Playwright (`test_scene_blueprint_pattern_toggle_and_same_value_warning`). `sceneblueprint.js` отдельно работает с существующими Scene Beats (шаблоны, pace, read-only checklist). Автоматическое преобразование Blueprint в Beats намеренно не выполняется без действия автора.
- [~] **Character Arc → Canon Proposal** — Arc остаётся authoring-only (Ghost/Lie/Truth/Want/Need); добавлен явный переход из панели Arc к существующему Canon Review и предупреждение: не копировать Arc в `cause`. Факты предлагаются только из выбранного Candidate с валидными `proposed_state`, затем проходят Review/Apply. Автоматическое преобразование Arc в Canon запрещено, так как у Arc нет эквивалентной Canon field schema. Нужен Playwright тест handoff.
- [x] **Quick Idea Inbox** — branch-scoped capture/list как immutable Freeform Candidates; поиск, category/status filters, сортировка, локализация 8 языков, явный Promote в Scene Note, audited Archive/Restore (Schema 0.1.19), append-only audit, branch-version locking, Candidate immutability и populated-project Playwright round trip. Архивированные/отклонённые элементы не продвигаются. Chapter/Scene links остаются только navigation hints; без второй БД и без автоматического Canon.
- [x] **Writer’s Block Helper** — пять авторских шагов: препятствие → цель сцены → альтернативное направление → осложнение/ставка → небольшой следующий эксперимент. Детерминированный локальный workflow, без модели, сети, Candidate/Canon writes и автозаписи; worksheet копируется только по действию автора. Настоящий Registry destroy/rebind, 8 локалей и stale branch/target context guard. Populated Playwright проверяет пять карточек, отсутствие POST и lifecycle; Adapter CI `50625861718` и Visual E2E `50625861745` прошли на code HEAD `0b80d982`.
- [x] **Author Notes Audit** — read-only branch-scoped API/UI сканирует Author's Note, активные Scene Notes и immutable Scene/Chapter/Freeform Candidates; multilingual marker taxonomy (TODO/FIXME/XXX/TBD/TBC/PLACEHOLDER/NEEDS_RESEARCH/CHECK/VERIFY и языковые эквиваленты), marker_kind, source UID, Candidate version/status, line/excerpt и Open Source. 8 локалей, multilingual marker tests и populated-project Playwright; не меняет исходники, Candidate или Canon.

## 4. Navigator, progress и статистика
- [x] Navigator status dots для Scene / Chapter / Book по фактическому accepted-text coverage: empty / partial / complete, с текстовой ARIA-меткой и tooltip; цвет только дополнительный. Candidate/Draft не выдаются за Accepted. Отдельная Continuity-warning семантика остаётся открытой до появления авторитетного branch-scoped payload.
- [x] Navigator word counts для Scene / Chapter / Book используют существующий branch-scoped `/api/stats/manuscript` payload; подсчёт не дублируется, учитывается только accepted text.
- [x] **Book Progress**: отдельная цель на книгу с ключом branch UID + book UID; прогресс использует только accepted text из существующего `/api/stats/manuscript`, Candidate/Draft и Companion counters исключены. Добавлены доступный progress bar, очистка цели, 8 локалей и встроенная справка. Populated Playwright проверил accepted-only count и branch/fork isolation; Adapter CI + Visual E2E прошли на exact HEAD `9e876674`.
- [x] **Today Progress**: Companion Pulse уже хранит дневную цель (`P.goal`), дневные добавления (`P.days[dkey()].w`), прогресс/кольцевой индикатор, 7-дневный sparkline и график за выбранный период. Отдельно открыта локальная проверка смены календарного дня, reset/history и восстановления после перезапуска.
- [x] Companion отдельно показывает Added Words (`sess.written`) и Net Words (`sess.net`); Added считает локально вставленные/заменённые токены и не уменьшается при удалении. Daily total использует существующий счётчик; 8 локалей обновлены. Браузерный тест добавления/удаления/замены прошёл Visual E2E `50607470564`.
- [~] Проверить reset day, историю сессий и восстановление после перезагрузки в локальном прогоне; это LOCAL-VERIFY, не блокирует статус реализации Today Progress.

## 5. UI/UX и визуальные проверки
- [x] Writing-toolbar controls перенесены на отдельную ограниченную строку и выровнены вправо; responsive UI visual E2E run `50592863460` passed on code-equivalent HEAD `0afb995f`.
- [x] #editParentLabel переносит длинный текст; responsive UI visual E2E run `50592863460` passed on code-equivalent HEAD `0afb995f`.
- [x] AutumnNote button groups могут переноситься; фон/рамка редактора уже оформлены CSS-переменными; responsive UI visual E2E run `50592863460` passed on code-equivalent HEAD `0afb995f`.
- [x] Scene & Canon: Save details / Save outline / Save target не перекрывают текст; responsive Playwright проверяет длинный `detailsStatus` и отсутствие геометрического пересечения action/status элементов на 1440×900, 1024×768, 768×900 и 390×844 (Visual E2E `50754367919`).
- [ ] Дополнительные Viewports: 1366×768, 1920×1080, 375px preview; Windows scaling 125% и 150%. Текущие CI viewports 1440×900, 1024×768, 768×900 и 390×844 проходят.
- [ ] Modals: sticky actions, max-height, scrolling, focus, close behavior.
- [~] Zen Mode скрывает Navigator/Inspector, но оставляет header; полноценный режим без отвлекающей верхней панели ещё не реализован. OLED (`oled`, Deep Night) и Obsidian (тёмная тема) уже существуют; Typewriter Scroll находится в Companion Lens. Компактная панель генерации и нормализация всех контролов ещё требуют реализации/аудита.
- [~] Centered Book Page, Literata и Sheet Style уже присутствуют; Typewriter Scroll находится в Companion Lens. Проверить фактическую работу и не дублировать.
- [ ] Сохранить отдельные визуальные направления Book Page и Premium Dark Studio, не смешивать без необходимости.
- [ ] Проверить Obsidian/Paper/Sepia/OLED Black, WCAG AA, keyboard focus, reduced motion, high contrast.
- [ ] Help сверить с фактическими функциями; Mermaid single-file fallback остаётся открытым ограничением, пока upstream bundle chunked.

## 6. Impact / Archive / Delete

/api/impact remains a read-only continuity/report impact projection; it does not yet traverse the full Canon `record_deps` graph. Keep this distinction explicit.

- [x] **Scene / Chapter Archive + Restore:** branch-local, reversible lifecycle operations implemented with `writing_object_state`, no second canonical DB and no physical deletion.
- [x] Read-only preview API + SHA-256 digest bound to branch, target, action, current state version, child Scene lifecycle/source state and scoped Agent Report refs. Mutation rechecks preview/version in one transaction; stale previews fail closed.
- [x] Chapter archive tombstones child Scene rows and records each child's previous lifecycle state plus `archived_by_chapter_uid`. Restore only reactivates children archived by that Chapter; independently archived Scenes remain archived.
- [x] Fork snapshots retain lifecycle tombstones. A branch fork created after archive inherits the archived visibility state instead of resurrecting the shared node.
- [x] Accepted text, Candidate history, notes, beats, Agent Reports and physical hierarchy rows are preserved. Other branches are unchanged. No hard-delete API is exposed for shared structure.
- [x] Navigator Archive / Restore controls, impact confirmation, required audit reason, Archived in this branch restore list, Help and 8 locale dictionaries are implemented.
- [x] Regression coverage: Scene archive/restore, Chapter cascade/restore, sibling and post-archive fork isolation, continuity projection filtering, physical-row retention and stale-preview rejection.
- [x] Exact code HEAD `ba0a02b31cc24c156113bbd5807281255c8002fe`: Adapter CI `50771929766` PASS; Visual E2E `50771929834` PASS (19 responsive + 6 provider/VRAM).
- [ ] **Broader dependency impact graph:** traverse `record_deps`, Canon references and indirect dependencies; distinguish direct source, explicit context reference, downstream Candidate source, unknown/stale dependency and not-stale.
- [ ] Extend preview to expose dependency graph details beyond the current bounded scene/history/report counts; do not treat branch-level staleness as proof of direct dependency.
- [ ] Malformed continuity metadata must remain uncertain/incomplete, not be presented as evidence of absence. Current continuity audit reports malformed declarations separately.
- [ ] **Physical purge/delete** remains intentionally unavailable. Revisit only with reference-aware shared-object analysis, verified backup gate, explicit author confirmation and recoverability tests.


## 7. Runtime/API и устойчивость

- [x] Author Notes Audit реализован как read-only branch-scoped API/UI для Author's Note, active Scene Notes и immutable Scene/Chapter/Freeform Candidates. Multilingual marker coverage, 8 locale strings и populated-project Playwright проверены; не считать глобальным аудитом всех веток/Lore/metadata.
- [x] Quick Idea Inbox реализован на существующих Freeform Candidate/SQLite таблицах: branch-scoped capture/list, triage, 8 locale translations, explicit idempotent Promote, audited Archive/Restore через Schema 0.1.19 migration, immutable Candidate, accepted-pointer protection и populated-project Playwright. Scene/Chapter links — только navigation hints.
- [x] Writer’s Block Helper: five-step deterministic author-controlled workflow; local-only, no model/API call, no Candidate/Canon writes, explicit worksheet copy, optional Feature Registry lifecycle and stale-context protection. Current block extends the original three-card version to five steps and adds stakes input across all 8 locales.
- [ ] Agent Role job admission: bounded concurrency/history и graceful shutdown cancellation.
- [ ] Unknown saved Agent Report → HTTP 404, не generic validation error.
- [ ] Валидировать malformed Agent Role requests до старта worker; детерминированные error mappings.
- [ ] Проверить cancellation/retry/SSE и stale async callbacks после module disable.
- [ ] Debug logging/diagnostics export: sanitise; не писать API keys, приватный manuscript text и секреты.
- [ ] Проверить loopback-only server, CSP, static allowlist, backup/restore и integrity checks.
- [ ] Не показывать remote provider как 100% local.
- [ ] MCP write-lite ограничен pending Canon Proposals; review/apply остаётся explicit UI action.

## 8. Windows / KoboldCPP / SillyTavern
- [ ] KoboldCPP Standalone: setup, connect, generate, stream, cancel, retry, Candidate save/readback.
- [ ] KoboldCPP + SillyTavern: hooks, swipes, branches, World Info/Author's Note, Candidate review/accept.
- [ ] Provider-neutral OpenAI-compatible endpoints.
- [ ] Повторить live generation на Windows 11 с KoboldCPP 1.126 и Gemma 4 26B-A4B (или фактической установленной версией).
- [ ] Проверить SQLite Candidate readback, branch isolation, SSE cancellation, Standalone API.
- [ ] Проверить BAT launcher/local test runner и Python 3.14 compatibility.
- [ ] Исторический local report 2026-12-05: 31 passed, 5 failed, 1 skipped; были проблемы vendor integrity, runner self-tests, SSE/cancel, Standalone UI/API, live generation ModuleNotFoundError, Candidate SQLite readback. Это не текущий результат — требуется повторный локальный прогон.

## 9. CI и тестовые критерии
- [x] Исправлены устаревшие прямые bind/activate assertions после перехода на preference-aware Feature Registry. Visual E2E выявил 4 branch-navigation failures; аудит нашёл все три selector-collection вызова, заменил их на `querySelectorAll()` и добавил регрессию. Exact-HEAD Visual E2E теперь PASS (19 UI + 6 provider tests).
- [x] Adapter CI `50607711235` и Visual E2E `50607711156` прошли на code HEAD `976a002`.
- [x] Python compile, Node syntax, UI contract, i18n parity, Standalone API, Adapter regression, migrations, Character Arc, full regression, compat_check и contract smoke check прошли.
- [~] Playwright Registry toggles, модальные окна и новые UI состояния требуют отдельного сценарного покрытия; текущий Visual E2E проверил Companion Added/Net и основные responsive сценарии.
- [ ] Playwright: Help EN/RU/UK, Find & Replace, Registry toggles, viewport overflow, modals, save rows, Zen, Navigator status.
- [ ] Собирать screenshot artifacts, console errors и pageerrors.
- [ ] Отдельно отметить LOCAL-VERIFY: CI не заменяет Windows/KoboldCPP live testing.

## 10. Документация
- [x] README синхронизирован с Adapter 0.1.19.0-rc1 / Schema 0.1.19; status paragraph обновлён по последнему проверенному CI и явно отмечает Visual E2E failure + исправление.
- [ ] PROJECT_HANDOFF: точка продолжения, локальные шаги.
- [x] Frontend Feature Registry lifecycle, optional module unloadability, DOM preflight and dependency rules documented in `docs/ADAPTER_MODULE_MAP.md`.
- [x] В этом блоке API-контракт не менялся; обновление API docs не требовалось.
- [x] Plan.md ведётся как журнал выполненных изменений; PLAN2.md — полный backlog и статусы. Последняя сверка выполнена 2026-12-21.
- [x] Help содержит 9 разделов, live-locale E2E и актуальные пояснения по Character Arc, Companion Added/Net, Feature Registry и ограничениям `/api/impact` во всех 8 locales; i18n test проверяет наличие заметок.

## 11. Единый порядок выполнения
1. Стабилизировать текущий HEAD: исправить устаревший JS test и добиться CI pass.
2. Завершить Registry lifecycle + cleanup Help/Scene HUD и остальных модулей по результатам аудита.
3. Добавить Settings → Modules и Playwright coverage.
4. Завершить Scene Blueprint pattern selector + same-value warning; затем Canon Proposal promotion для Character Arc, Author Notes Audit, Quick Idea Inbox/Writer’s Block и Ghost Mode.
5. Navigator status dots/counts, Today Progress и Book Progress реализованы и CI-verified; следующий отдельный локальный шаг — проверить Companion reset/history.
6. Определить и реализовать Impact-backed Archive/Delete через Adapter/API contract.
7. Исправить все перечисленные UI overflow/overlap/modal/Zen/accessibility issues.
8. Закрыть deferred Runtime/API gaps и compatibility checks.
9. Обновить docs/Help/Plan.md; полный CI на точном итоговом HEAD.
10. Подготовить Windows BAT/local checklist и оставить локальные проверки явно LOCAL-VERIFY.

## 12. Definition of Done
Пункт закрывается только если код находится в рабочей ветке, зависимости/allowlist/i18n/docs обновлены, поведение покрыто тестом, relevant CI прошёл на точном HEAD, нет CSP/security regressions и сохранены Candidate/Canon separation, provenance, branch isolation и единственная SQLite canonical store.

**Ближайший шаг:** расширить Quick Idea Inbox triage без изменения Candidate/Canon (поиск, категория, статус, сортировка); отдельно спроектировать archive/restore migration для append-only Freeform audit, затем покрыть API/UI/Playwright и locale parity. После этого расширить Author Notes marker coverage.

## 2026-12-20 — Character Arc 0.1.18 validation completed

- The exact branch HEAD `527ae7d85d0c7c8a2cc04e8826e728a7046bac96` passed Adapter/Strict Contract CI run `50609016791` and Visual E2E run `50609016799`.
- Adapter job completed successfully, including migration to 0.1.18, Character Arc branch isolation/context inclusion, provenance, Branch Manager snapshots, full regression, compatibility checker and contract smoke.
- Visual E2E job completed successfully, including responsive layout regression.
- Character Arc 0.1.18 is now code- and CI-verified. Browser-specific dedicated POV switch/empty POV/save/reload/branch-switch coverage is still not separately identified; local Windows/KoboldCPP/Gemma live verification remains pending.
- PR #3 remains open and unmerged; `main` was not modified.


## 2026-12-20 — Combined Character Arc / Author Notes Audit / Quick Idea Inbox block

- Character Arc panel now links to Canon Review and explicitly explains the Candidate → Proposal → Review → Apply boundary. Arc fields are never copied into `cause`; no automatic Canon mutation was added.
- Added read-only `audit_author_notes(branch_uid, limit)` and GET `/api/author-notes-audit`. UI scans branch Author's Notes, active Scene Notes and immutable Scene/Chapter/Freeform Candidates and renders marker, source identity, line, status and excerpt. The audit does not modify source text or state.
- Added Quick Idea Inbox on existing Freeform/SQLite storage: capture creates an immutable Candidate, list is branch-scoped, and explicit promotion copies it to a Scene Note while retaining the source Candidate. Duplicate promotion to the same Scene is idempotent.
- Added tests: `tests/test_author_notes_audit.py` and `tests/test_quick_idea_inbox.py`. CI verification is pending on the resulting code HEAD. Outstanding: expanded Inbox triage/archive/target linking, locale coverage, and Playwright UI flows.
- PR #3 remains open and unmerged; `main` remains untouched.

## CI checkpoint — 2026-12-20

- Adapter workflow `50610967161` on code/workflow HEAD `744eafed07311610394135e010f5ce4ede0d8500`: PASS. Explicit Author Notes Audit test, Quick Idea Inbox test, full regression, compatibility checker and contract smoke all passed.
- Final follow-up commits add UI contract assertions and strict expected-version validation. Exact current branch HEAD `207cf416d2d12536fbde37b4d7b044440b7b596e` is under Adapter CI `50611032933` and Visual E2E `50611032930`; these are not yet claimed as PASS.


## 2026-12-20 — Latest verification and Playwright handoff coverage

- Exact HEAD `44aeafb3b0076ba07eeaa998ab18533ee5e41c59`: Adapter PR run `50611175146` PASS (46 named test/verification steps, including Character Arc, Author Notes Audit, Quick Idea Inbox, full regression, compatibility and contract smoke); Visual E2E `50611175153` PASS (responsive layout, screenshots/geometry report and existing browser scenarios).
- Added `test_character_arc_canon_review_handoff_is_explicit` to `tests/test_authoring_ui_visual_e2e.py`. It checks the authoring-only warning and that the handoff opens the existing Canon Review panel. CI for this new test is pending.
- Visual E2E artifact `novelforge-ui-visual-e2e` is available until 2027-01-03; it includes screenshots and `visual-report.json`.
- Quick Idea Inbox expanded triage/archive and populated-project UI flows, Author Notes Audit broader marker/localization coverage, and full Character Arc POV/save/branch browser coverage remain open.

## 2026-12-20 — Quick Idea linking and Playwright correction

- Quick Idea Inbox capture now accepts an optional branch-owned Scene or Chapter navigation hint. The hint is stored in existing Candidate metadata and shown on the Inbox card; capture does not mutate the linked target or Canon.
- Adapter CI run `50612834972` completed PASS on the Quick Idea linking code (workflow checked out PR merge commit `a3c40ae20477fd20dc3b49c66f83204c5f87e986`, containing branch HEAD `519e798bd7889ccf156f1498a30c3b1e77f7f07a)). All 46 named steps passed, including Quick Idea Inbox, full regression, compatibility and contract smoke.
- Visual E2E run `50612835044` FAILED only in the newly added Character Arc handoff test: the Arc panel is intentionally hidden when the fixture has no selected branch/POV, so Playwright could not click its button. Other five browser tests passed.
- Corrected the test fixture on the work branch: it now reveals the Arc panel solely to exercise the real click handler, without fabricating a branch or changing production visibility logic. The test also asserts the authoring-only status message. Commit: `0347862d612758a8a21de38c5ca5829092d944c8`.
- CI for the correction is pending. Do not mark the visual gate complete until the rerun passes.

## Visual E2E rerun note — 2026-12-20

- Adapter PR run `50614264356` PASS; push run `50614260727` PASS. Both include the full Adapter/contract suite on the corrected Character Arc test commit.
- Visual E2E PR run `50614264367` FAILED in the Character Arc handoff test. The panel reveal worked, but the empty fixture keeps the handoff button disabled without an active POV; Playwright correctly refused a user-like click. The other five visual tests passed.
- Updated the test again at commit `c12f772f03548d9221d4d9470e9e07d180eee3e5`: dispatch the real button's click handler programmatically after revealing the panel. This deliberately tests handler behavior only; it does not claim POV/button enablement coverage.
- New Visual E2E rerun is pending. Production UI code is unchanged by this test-only correction.

## Character Arc handoff test refinement — 2026-12-20

- Visual E2E run `50615618248` still failed only in the new handoff test. The handler's status assertion passed, but the Canon Review section was not visible because it is inside an inactive inspector section in the empty fixture. This is a fixture/navigation-state mismatch, not an Adapter regression.
- Updated test at `54e65b8a9d9d058ea59952829389af9b617b3b81`: assert that the destination exists and the explicit authoring-only status is emitted; do not claim the hidden inspector section became visible. Real navigation/POV activation remains a separate UI coverage item.
- Adapter run `50615618242` was still in progress at the time of this note; latest Visual E2E rerun is pending.

## Latest CI checkpoint — 2026-12-20

- Adapter PR run `50615771255`: PASS on code commit `54e65b8a9d9d058ea59952829389af9b617b3b81`; complete Adapter/Strict Contract workflow, including Quick Idea Inbox and Author Notes Audit.
- Visual E2E PR run `50615771298`: PASS on the documented branch state. Six browser tests passed, including the revised Character Arc handoff contract test and responsive layout checks.
- The test verifies the real handoff handler's explicit authoring-only status and existence of the Canon Review destination. It does not assert that an inactive inspector section becomes visible or cover active-POV navigation.
- Latest docs-only commits may have their own workflow runs; they do not change application code. PR #3 remains open and unmerged; `main` remains untouched.


## 2026-12-20 — Current branch checkpoint and next safe slice

- PR #3 head is `34c0c1447c35fa3bf4ecbb1a44a41527597af8c7`; PR remains open, unmerged, base `main`. Work must remain on `work/novelforge-output-contract-e1-e8`.
- Adapter push run `50615954243`: PASS. Adapter PR run `50615958134`: PASS. Visual E2E PR run `50615958130`: PASS. These runs correspond to the current docs-updated branch head.
- Reconciled stale Runtime/API checklist statements: Author Notes Audit and Quick Idea Inbox are implemented; they are no longer described as absent. Their remaining coverage limits are explicitly retained.
- Quick Idea Inbox archive is NOT implemented. `writing_freeform_state.status` and `writing_freeform_drafts.status` already include `archived`, but `writing_freeform_audit.action` has a closed CHECK list that does not include an archive action. Do not add an archive UI that silently updates status without an append-only audit event.
- Safe next implementation slice: add Inbox client-side triage (search/category/status/sort) using the existing list response, without changing Candidate content/status, branch state or Canon. Then implement archive/restore only with a forward SQLite migration that safely widens the audit action CHECK, append-only audit events, expected-version locking, branch isolation, and explicit restore semantics.
- Archive acceptance criteria: original Candidate content/hash/metadata remain immutable; archive/restore is audited and idempotent; accepted pointer cannot point to an archived draft; branch state version is checked atomically; FTS accepted-text index remains consistent; old databases migrate transactionally and pass `foreign_key_check`.
- Do not mark the archive task complete until migration-upgrade tests, audit immutability tests, API validation tests, UI/i18n tests, and exact-HEAD Adapter + Visual E2E CI all pass.
- `main` remains untouched; PR #3 must not be merged.


## 2026-12-20 — Quick Idea Inbox triage implementation

- Added client-side Inbox search across title/content, category filter, status filter, and sorting (newest/oldest/title A–Z). The visible result count reports filtered vs total items.
- Filtering and sorting operate only on the fetched branch-local list; they do not mutate Candidate content/status, branch state, promotion state, Scene Notes, or Canon.
- Rejected and archived statuses are displayed without a Promote action. Existing explicit promotion remains the only write action.
- Added static UI contract assertions for all controls, filter predicates, sort modes, disabled promotion state, and one-time event binding.
- Archive/restore remains intentionally NOT implemented: the Freeform audit action CHECK still lacks archive/restore events. Do not infer completion from the existing status enum.
- Playwright browser coverage and CI for the exact current HEAD are pending. Local Windows/KoboldCPP and populated-project browser checks remain separate gates.


## 2026-12-20 — Quick Idea Inbox triage CI verification

- Verified code/test HEAD `e28926eb55097816c911fe893add86ce2ca5acd0`.
- Adapter/Strict Contract PR run `50616791131`: PASS, including standalone UI/API, Quick Idea Inbox capture/promotion, full regression, compatibility and contract smoke checks. The static triage assertions were included in the standalone Authoring UI test step.
- Visual E2E PR run `50616791087`: PASS, including the existing responsive browser suite. It does not yet include a populated Inbox-specific Playwright scenario.
- The PR is open and unmerged. GitHub now reports `mergeable: true`; no rebase or merge was performed, and `main` was not modified.
- Historical remaining-work snapshot. Superseded by the subsequent entries in this file: Inbox localization, populated Playwright, Schema 0.1.19 Archive/Restore, Author Notes marker/source coverage, and Writer's Block Helper have since been implemented and CI-verified. Local Windows/KoboldCPP/Gemma live verification remains a user-side gate.


## 2026-12-20 — Quick Idea Inbox localization implementation (CI pending)

- Added a dedicated `navigator.quickIdeaInbox` translation section to all eight UI dictionaries: EN/RU/UK/DE/FR/JA/KO/ZH. It covers the Inbox heading/help, capture form, category/status/sort controls, placeholders, empty states, count, linked-target label, promotion action and user-facing action/error messages.
- Wired the static Inbox controls in `index.html` to `data-i18n` / `data-i18n-attr`; category/status option values remain stable machine values.
- Updated `modules/navigator.js` to resolve Inbox card categories/statuses and dynamic messages through the locale dictionary. Search/filter/sort behavior remains client-side and read-only; Candidate content and Canon are unchanged.
- Added static contract checks requiring the Inbox translation keys in all eight locales and checking that dynamic results/actions use i18n.
- Historical snapshot at code HEAD `5afa4a66`: Adapter run was pending and populated Inbox Playwright/Archive/Restore were not yet implemented at that point. Superseded by the Schema 0.1.19 and populated-project test entries below.
- PR #3 remains open/unmerged. `main` was not changed. The branch is 1 commit behind `main`; the only intervening main commit is a standalone `SKILL.md` upload. No rebase, merge or force-push was performed.

## 2026-12-20 — Quick Idea Inbox Archive/Restore completed (Schema 0.1.19)

- Added forward migration _mig_0119: rebuilds writing_freeform_audit with archived / restored actions in its CHECK constraint, preserves all historical rows, restores its index and append-only update/delete triggers, and recreates trg_freeform_draft_status_transition.
- Important migration ordering: drop the draft status trigger before swapping the audit table because that trigger now queries the audit ledger. The migration performs PRAGMA foreign_key_check and fails on violations.
- Bumped Adapter SCHEMA_VERSION to 0.1.19 and release to 0.1.19.0-rc1; updated the historical 0.1.10 compatibility shim and worker/version tests to accept the current release.
- Added Adapter operations archive_quick_idea / restore_quick_idea, with expected branch-version locking, duplicate-safe behavior, append-only events, and immutable Candidate body/hash. Archive is limited to Candidate/Review; restore is allowed only for an Inbox archive event. Accepted pointers cannot be archived.
- Added archive / restore API actions and explicit Inbox buttons; all eight locale dictionaries include their labels and messages.
- Added tests for fresh and upgraded DB migration, history preservation, audit immutability, Candidate immutability, Accepted pointer safety, branch version conflicts, idempotence, and FTS/foreign-key consistency.
- Fixed a real Inbox rendering bug exposed by populated-project Playwright: card action binding used the single-element $ helper with .forEach; it now uses $$ for both Promote and lifecycle action buttons. Static regression checks guard this.
- Verified code HEAD: c6bc874be7ae933bdcfeffc73bbddf877a719bd8.
  - Adapter/Strict Contract PR run 50622307484: PASS, including migration, Quick Idea Inbox tests, full regression, compatibility checker and contract smoke check.
  - Visual E2E PR run 50622307673: PASS, including the populated Quick Idea Inbox Archive → Restore round trip.
- Workflow display names were then updated to Schema/Adapter 0.1.19 in commit d547270668574dab54974ca5b909e9198b10fc2c; that metadata-only workflow update has new CI runs pending. Do not report those new runs as passed until complete.
- PR #3 remains open and unmerged; main is untouched. At the last PR check it was mergeable; no rebase, merge or force-push was performed.

### Next implementation block

1. Expand Author Notes Audit marker/source coverage while keeping it read-only, branch-scoped, provenance-backed and non-mutating.
2. Implement Writer's Block Helper as a small author-controlled workflow: diagnose the immediate writing obstacle, present limited actionable prompts/options, and let the author choose; no autonomous agent chain, no automatic Candidate acceptance or Canon write.
3. Keep local Windows/KoboldCPP/Gemma verification separate from GitHub CI.
## 2026-12-20 — Author Notes Audit coverage and UI expansion

- Expanded marker detection beyond TODO/FIXME/XXX to include TBD/TBC/PLACEHOLDER, NEEDS_RESEARCH, CHECK/VERIFY, English follow-up markers, Russian/Ukrainian follow-up phrases, and German/French/Japanese/Korean/Chinese equivalents.
- Each finding now includes a stable marker_kind classification (todo, fixme, placeholder, research, verify, later) while retaining the original marker text, source identity, target, line, excerpt, Candidate version and status.
- Localized the scan button, progress/no-results messages, source-kind labels, marker-kind labels, line labels, result count and Open Source action in all eight UI locale dictionaries.
- Fixed the Author Notes Audit Open Source action binding: it now uses the multi-element query helper ($$), not the single-element ID helper ($). The populated-project Playwright scenario verifies four findings and visible source links without changing branch state.
- Added multilingual marker taxonomy tests and UI locale/static rendering assertions. Adapter/Strict Contract PR run 50623148936: PASS; Visual E2E PR run 50623148912: PASS.
- The audit remains read-only and branch-scoped. It scans active standing Author Notes, active Scene Notes, and immutable scene/chapter/freeform drafts; archived draft status is still surfaced in findings rather than mutated or silently rewritten.

### 2026-12-20 — Writer's Block Helper five-step refinement

- Expanded the original three-card local worksheet into five explicit stages: identify the blockage, anchor the scene goal, test an alternative direction, add pressure/stakes, and choose one small next experiment.
- Added an optional stakes/complication field; the worksheet includes problem, goal, constraints, stakes, target context and the five prompts.
- Added EN/RU/UK/DE/FR/JA/KO/ZH translations for the new labels, prompts and stale-context warning.
- Added a stale branch/target guard: a worksheet generated for an earlier navigation context cannot be copied after branch/target changes; user must regenerate it.
- Extended static locale/contract checks and the populated Playwright test to require five cards, the stakes field, no POST/model calls, reset behavior and Registry disable/enable lifecycle.
- Fixed a separate Visual E2E failure in the Help Registry test: added the missing `re` import used by the regex locator.
- Verified on code HEAD `2326d851d6d379317eb1b7a23ec20cb8b495fa3c`: Adapter push `50625159524` PASS, Adapter PR `50625164135` PASS, Visual E2E `50625164139` PASS (9 tests).

### Next implementation block

1. Extend Feature Registry DOM preflight declarations to the remaining modules only after auditing each module's actual DOM dependencies; add browser capability checks only where a module truly requires them. Do not invent teardown methods.
2. Implement Navigator status dots and scene/chapter/book word counts using branch-scoped data, explicit accepted-vs-candidate semantics and accessible text labels.
3. Audit remaining Scene & Canon save-row overflow, modal behavior and viewport/zoom scenarios.
4. Keep local Windows/KoboldCPP/Gemma verification separate from GitHub CI.
## 2026-12-20 — Writer's Block Helper implementation (historical three-card baseline; superseded by five-step refinement)

- Added modules/writerblock.js and registered writer-block-helper as an optional Feature Registry module with a real bind/destroy lifecycle. Disabling the feature removes handlers and hides its panel; re-enabling restores it.
- Added a Writer's Block panel in the Scene inspector with 10 obstacle types: start, transition, conflict, motivation, pacing, description, dialogue, ending, continuity and other.
- Initial baseline generated three deterministic author-controlled outputs. This was later expanded to five steps (goal and stakes included); see the final verification entry below.
- The worksheet includes current branch/target context, the author's immediate problem, optional scene goal and constraints. It does not call a model or backend, insert prose, create/accept Candidates, or write Canon.
- Added complete UI translations for EN/RU/UK/DE/FR/JA/KO/ZH. Added static tests for module serving, locale coverage, safety boundary and lifecycle.
- The module must be included in web.py's static allowlist; this was added after Help-dialog E2E exposed the missing static route. The Help dialog E2E now passes.
- Initial Writer's Block browser test covered deterministic output, no POST/API mutation, reset behavior and disable/re-enable. The run had an unrelated missing Python `re` import; fixed and later five-step test passed in Visual E2E `50625164139`.
- Adapter/Strict Contract run 50624925599: PASS, including static UI syntax, locale checks, Author Notes Audit, Quick Idea Inbox, full regression, compatibility checker and contract smoke check.
- Added a further Author Notes Audit Open Source navigation assertion in test run 50624929520, but GitHub cancelled that visual run before execution. A fresh visual run is required to verify that navigation assertion.
- Latest branch PR remains open/unmerged; main was not intentionally changed by project work. No merge/rebase/force-push performed.

### Remaining checks and next work

1. Remaining Feature Registry work is to audit and declare required DOM selectors for the other modules where genuinely needed; do not invent destroy() methods.
2. Implement Navigator status dots and scene/chapter/book word counts with branch-aware, accessible semantics.
3. Audit remaining Scene & Canon save-row overflow, modal behavior and viewport/zoom scenarios.
4. Complete local Windows/KoboldCPP/Gemma verification separately; GitHub CI cannot validate the user's local model runtime.

## CI verification — 2026-12-20 (Writer's Block five-step refinement)

- Code HEAD: `2326d851d6d379317eb1b7a23ec20cb8b495fa3c`.
- Adapter push run `50625159524`: PASS.
- Adapter PR run `50625164135`: PASS.
- Visual E2E PR run `50625164139`: PASS; 9 tests, including populated Quick Idea Archive → Restore, multilingual Author Notes Audit, Feature Registry Help disable/enable, Writer's Block five-step output/non-mutating behavior/disable-enable, and responsive layout.
- Previous Visual E2E failure `50624624247` was a test-only `NameError` from a missing `re` import; import was added and the current run passed.
- PR #3 remains open/unmerged. GitHub reports mergeable=true. Compare reports branch ahead 1772 / behind 3. Correction: an earlier create_file call briefly added a Writer's Block file to main and a compensating delete restored main's content; both commits remain in history. No later main edits, rebase, merge or force-push.

## 2026-12-20 — Writer's Block Helper final verification

- Final helper workflow is a five-part scaffold: identify the blockage, anchor the scene goal, test an alternative direction, add stakes/complication, and choose one small next step. Inputs include problem, goal, constraints and optional stakes.
- Copy is guarded by a captured navigation context. If branch/target changes after generation, the worksheet is invalidated and must be regenerated before copying; stale content is not copied into another scene context.
- Helper is an optional Feature Registry module with a real destroy/rebind lifecycle and an explicit static allowlist entry in web.py. No model/backend calls, no manuscript insertion, no Candidate creation/acceptance, no Canon writes.
- EN/RU/UK/DE/FR/JA/KO/ZH dictionaries contain all five-step prompts, labels and stale-context messages.
- **Verified code HEAD:** 3ab708784844996b01a6bcbf9e26cb579321560c.
  - Adapter/Strict Contract PR run 50625396090: PASS.
  - Visual E2E PR run 50625396068: PASS, including populated Quick Idea Archive → Restore, populated Author Notes Audit → Open Source navigation, and Writer's Block generate/copy/reset/disable-enable behavior.
- PR #3 remains open/unmerged and mergeable; main was not merged or rebased. Local Windows/KoboldCPP/Gemma runtime verification remains pending on the user's machine.

### Next

1. Finish any remaining Plan2 source-coverage and audit-navigation cases, especially chapter and freeform Author Notes Audit targets and archived Candidate visibility.
2. Continue remaining UI/accessibility/responsive checks and documentation reconciliation.
3. Keep local KoboldCPP standalone and SillyTavern integration tests separate; do not claim live model compatibility from GitHub CI alone.
## 2026-12-20 — Author Notes Audit Freeform coverage and final E2E

- Added a backend regression for story-level Freeform Candidates. Findings preserve source_uid, document target_uid, Candidate status and read-only branch state.
- Extended the populated-project Playwright fixture to include a Freeform Candidate and verify that Open Source navigates to the matching Freeform document as well as to the Scene target.
- Visual E2E run 50625861745: PASS, including the Freeform source navigation and Writer's Block Helper lifecycle. Adapter/Strict Contract run 50625861718: PASS, including the new Freeform audit test and full regression.
- The final Author Notes Audit source set is now covered across standing chapter/scene notes, Scene Notes, scene/chapter Candidates and story-level Freeform Candidates. Archived Candidate statuses remain visible as source metadata; the audit does not mutate any source.
- Latest verified code head for these runs: 0b80d98287c1bf934805cf14f20a7ecaefae705b.

## CI verification — 2026-12-20 (Feature Registry DOM preflight + Author Notes source test)

- Verified code HEAD: `0b80d98287c1bf934805cf14f20a7ecaefae705b`.
- Adapter push `50625856328`: PASS.
- Adapter PR `50625861718`: PASS.
- Visual E2E `50625861745`: PASS.
- The first Visual E2E run on the preceding head found an outdated test expectation (Author Notes Audit now returns five findings because the fixture includes a Freeform TODO). The fixture already expected five visible source buttons; corrected the remaining Adapter count assertion from 4 to 5. Current run passes.
- PR #3 remains open/unmerged; GitHub reports mergeable=true at the last PR check. Compare reported branch ahead 1786 / behind 3. The earlier accidental Writer's Block add/delete pair is documented above; main content was restored and no later main edits, rebase, merge or force-push occurred.


## 2026-12-20 — Navigator accepted-text statistics (implementation; CI pending)

- Added a compact manuscript-volume summary directly below the Navigator hierarchy, using the existing read-only `/api/stats/manuscript?branch_uid=...` endpoint.
- Displays branch word/sentence totals, accepted-scene count and compile gaps. It deliberately does not label Draft or Candidate text as accepted and does not modify manuscript, Candidate, or Canon data.
- Async responses are checked against the active branch before rendering, preventing stale totals after a rapid branch switch. The live region is screen-reader announced; gap/complete/unavailable states have distinct border treatments in addition to text.
- Uses the existing localized export-statistics message where available, with a readable fallback. No new database schema or API contract was introduced.
- Added static UI contract assertions. Exact-HEAD CI, populated-branch browser verification, and local Windows/KoboldCPP checks remain pending. Next: extend Navigator tests to assert per-scene state only if the backend exposes an authoritative branch-scoped status map; finish Feature Registry selector/lifecycle audit and Scene & Canon modal viewport checks.


## 2026-12-20 — Feature Registry lifecycle clarification (implementation; CI pending)

- Audited module factories registered in `app.js`: several optional modules do not expose `destroy()`, so they cannot safely detach event listeners and must not be represented as immediately unloadable.
- Updated Settings → Feature Modules: active modules without `destroy()` can now be scheduled for disable on the next application start. The preference is persisted, shown as pending, and can be cancelled before restart. Startup already reads the same preference key and skips binding disabled optional modules.
- If an active dependency chain includes a non-unloadable module, the full active dependent chain is scheduled together rather than attempting a partial live teardown. Modules with a complete `destroy()` chain continue to disable immediately.
- Added localized lifecycle explanations and labels for EN/RU/UK/DE/FR/JA/KO/ZH, plus static UI assertions.
- This does not add `destroy()` implementations to modules that lack them; it makes the actual lifecycle contract explicit and safe. Runtime/browser test of deferred restart behavior and exact-HEAD CI remain pending.


## 2026-12-20 — Feature Registry full registration audit and CI follow-up

- Audited all 34 `featureRegistry.register` entries in `novelforge_runtime/web/app.js` and inspected the corresponding module factories.
- Exactly three registered modules currently expose a real `destroy()` lifecycle: `scene-hud`, `writer-block-helper` and `help`. The other 31 must not be presented as immediately unloadable. Settings' deferred-disable behavior is therefore necessary, not just a fallback for a few modules.
- Confirmed the startup preference key is identical in `app.js` and `settings.js` (`nf_feature_preferences_v1`). Startup skips optional modules with a persisted `false` preference, while required/core modules remain enabled. Re-enable writes `true` and takes effect in the current session when activation succeeds.
- Confirmed `featureRegistry.validateGraph()` is called after registrations, and current dependency edges resolve in registration order. Existing Node tests cover missing dependencies, cycles, activation ordering, cascade teardown preflight, required-module protection, failed bind cleanup and DOM preflight/retry.
- The only registered modules with declared DOM preflight selectors are Editor, Workspace, Scene HUD, Help and Writer's Block Helper. These are the selectors explicitly audited and stable; no speculative selector lists were added to other modules.
- **CI checkpoint on HEAD `1813760153219ae22efe8f9cc3fdf832291fa824`:** Adapter/Strict Contract run `50629765586` PASS; Visual E2E run `50629765583` FAIL. The Actions job metadata identifies the failing step (`Run responsive UI visual regression`), but the available job response does not include the Python assertion traceback or uploaded geometry report. Do not infer the failure cause or mark the UI verified. A fresh Visual E2E run and inspection of its report are still required.
- Local Windows, SillyTavern 1.19.1 and KoboldCPP/Gemma live-runtime checks remain pending; GitHub CI is not a substitute.
- PR #3 remains open and unmerged; `main` was not modified.


## 2026-12-20 — Deferred module disable browser coverage

- Added a populated-browser lifecycle scenario for the non-unloadable `agents` module: request disable → verify the running module remains active and the preference is pending → reload the application → verify the module starts disabled → re-enable and verify it binds again.
- The test also checks the persisted `nf_feature_preferences_v1` value before and after restart. It uses a fresh browser page, so the test does not rely on or leak another scenario's localStorage.
- This is test coverage only; no additional module `destroy()` method or unsafe live teardown was introduced.
- New test commit: `48a2141c3fd07e5cb0364744b1aa577b7ebda24d`. Exact-HEAD Adapter and Visual E2E CI are pending. The earlier Visual E2E failure on `1813760153219ae22efe8f9cc3fdf832291fa824` still needs its actual traceback/report; this new scenario does not claim to diagnose that older failure.


## 2026-12-20 — Visual E2E failure analysis and test corrections

- Downloaded and inspected the Visual E2E artifact for run `50631262923` (HEAD `7d291463cad1ee535d47b2b63a9ae2a7c88cf99e`). The responsive geometry test itself **passed** at 1440, 1024, 768 and 390 px. No browser JS errors, failed requests, HTTP error responses, document horizontal overflow, toolbar overflow, or overlapping Scene save controls were recorded.
- The job failed in three earlier browser scenarios:
  1. Deferred module disable test asserted the old label `Disable`; the implemented UI correctly shows `Disable after restart` for a non-unloadable module. Updated the assertion to the actual contract.
  2. Quick Idea Inbox test waited for a change-triggered API response even when startup had already selected the only branch. Selecting the already-selected option emits no change event. Updated the test to use the event wait only when selection changes, otherwise call the same read-only endpoint directly before continuing UI checks.
  3. Author Notes Audit source-navigation test did not activate the Manuscript Navigator tab / wait for its freeform document card before invoking cross-panel navigation. Updated setup to load the Manuscript panel and verify the card is present, then wait for both active card and breadcrumb after navigation.
- These are test synchronization/expectation corrections; no product behavior was changed in this commit. They must be re-run in Chromium before marking the Visual E2E suite green.
- Corrective test commit: `4c0a9ae7763dd0ad1936113f2e215982d5a8db9d`.
- Adapter CI on the prior HEAD completed successfully. Visual E2E on the prior HEAD failed for the three scenarios above; responsive geometry passed. New exact-HEAD CI is pending.
- Local Windows / SillyTavern / KoboldCPP checks remain pending.


## 2026-12-20 — Explicit branch-transition E2E correction (exact-HEAD CI queued)

- Rechecked the Visual E2E run on HEAD `ff0d0c7bab6536333b89668b01ff2d89c8586851`. Adapter/Strict Contract passed; Visual E2E still failed in Quick Idea Inbox and Author Notes Audit setup because the fixture could start on the target branch and a same-value selection does not fire the branch-change lifecycle. The earlier test adjustment did not fully cover that case.
- Corrected both browser fixtures to create a second branch, explicitly transition away from the target branch, then transition back. Quick Idea Inbox now waits for the branch-scoped API response generated by that real transition; Author Notes Audit waits for the document card loaded by the same lifecycle before testing source navigation.
- Test-only change, no product behavior change. Commit: `053a2a8e6a57042ec6c1664b7a64b6076d34b92d`.
- Exact-HEAD CI runs queued: Adapter/Strict Contract `50632114589`; Visual E2E `50632114592`. Do not mark Visual E2E green until both run conclusions and browser traceback/artifact are inspected.
- Local Windows, SillyTavern 1.19.1 and KoboldCPP/Gemma runtime validation remains pending. PR #3 remains open and unmerged; `main` was not modified.


## 2026-12-20 — Late-2026 prose/reasoning presets and Core synchronization

- Audited `novelforge_runtime/presets_catalog.json` against `NovelForge_v2.2.4.json`: the old `builtin_scene_insert_bridge` toggle referenced nonexistent `memory_context_awareness`; corrected it to `core_context_awareness`.
- Updated `genre_mixer.model_profiles.local_12b_32b`: `repetition_penalty=1.02`, `xtc_threshold=0.1`, `xtc_probability=0.5`. XTC values align with KoboldCpp's documented example; sampler behavior remains model/backend dependent and should be tuned with representative local generations.
- Added Core modules `engine_anti_therapy` and `core_trust_the_gesture` enabled by default, plus optional `core_telegraphic_thinking` disabled in the base Core and enabled by `builtin_lean_core` / `builtin_micro_writer`.
- Added featured catalog presets `builtin_kindling_warm` (warm close-POV character writing, heavy trackers disabled) and `builtin_showrunner_full` (NPC autonomy, factions, timeline, causality, world/plot engines and state trackers).
- The catalog now has 28 presets; Core has 86 prompts. Added regression checks for unique prompt/order IDs, every catalog override resolving to a Core module, sampler values, the corrected bridge toggle, and new preset wiring. Updated the former regression that expected the stale typo to remain.
- File-history check: the default-branch GitHub history showed no `presets_catalog.json` commit in the queried history response; the Core JSON's latest returned default-branch commit was 2026-12-03. No evidence that either file was updated on 2026-12-10. The current working-branch edits are new commits, not a recovered 10 December update.
- KoboldCpp documentation describes XTC as experimental and suggests `xtc_threshold=0.1` with `xtc_probability=0.5`; Qwen3 official model guidance generally uses `repetition_penalty=1.0` and task-specific temperature/top-p, so 1.02 is a conservative project default, not a universal Gemma/Qwen optimum. Local model-specific A/B tests remain required.
- Changes committed on the existing work branch; CI and local Windows/KoboldCpp/SillyTavern validation pending. PR #3 remains open/unmerged; `main` untouched.


### Preset sizing clarification

- `builtin_kindling_warm` disables non-character/world-simulation engines and heavy optional trackers, retaining the baseline writing, memory and output-contract modules. The current prompt-budget estimator places it around 6.7k tokens, not 1.5k. The base Core is around 7.9k using the same rough character-based estimator; a genuine 1.5k profile would require a separately reduced Core baseline or disabling required narrative/contract modules. No misleading token label or output-token cap was added.


- Follow-up test coverage: `tests/test_presets.py` now exercises the actual resolver for Kindling and Showrunner, checks dependency auto-activation, verifies heavy trackers remain off in Kindling, and caps its measured prompt budget below 7.5k. Commit `c8ee62e6beb2474924192c672600210167e3daea`; exact-HEAD CI status must be checked before treating the preset work as verified.


## Preset Runtime Controller + Style Expansion — IMPLEMENTED IN BRANCH / CI PENDING (2026-12-20)

- [x] Added explicit project modes `manual`, `semi_auto`, `auto` to the existing metadata resolver. Explicit Generate preset remains highest priority; Manual suppresses scene/role automation; Semi-auto uses supplied scene tags; Auto evaluates scene tags, role binding, project default, then system fallback.
- [x] Added validated project metadata fields `preset_mode` and `preset_rules` with optimistic state-version writes; no DB migration or second DB.
- [x] Added Generate scene-tag input and Bindings editor for runtime mode + scene-rule JSON.
- [x] Scene rules can select a preset and temporarily toggle optional modules on the resolved in-memory copy for one generation. Manual mode ignores rules; saved preset, project binding, Accepted Manuscript and Canon are not mutated.
- [x] Auto mode supports opt-in `match_any` keyword triggers against the generation instruction; Semi-auto only uses author-supplied scene tags. No opaque LLM classifier is placed in the critical generation path.
- [x] Added Core styles `style_cinematic`, `style_lyrical_sensory`, `style_naturalistic_dialogue`; style group now has 11 mutually exclusive options and Core prompt/prompt_order parity is tested.
- [x] Added seven original specialist presets: Outline Surgical Squad, Full Scene Expansion, Show Don't Tell Revision, Uninhibited Beta Reader, Screenplay & Scene Blocking, Compact Local RP (Outrider-inspired), Grounded Director & Living World. Catalog now has 35 entries.
- [x] Localized runtime controls and generation scene tags in EN/RU/UK/DE/FR/JA/KO/ZH; extended Generation help in all eight languages.
- [x] Added tests for mode precedence, scene-tag rules, HTTP metadata validation, style parity, custom prompt modules and new catalog entries.
- [x] Added `docs/PRESET_RUNTIME_STYLES_AND_SPECIALIZED_CATALOG_2026-12-20.md` with rule schema, safety boundaries, external research and local verification checklist.
- [x] Added `/api/presets/dry-run`: uses the same resolver as generation, previews selected preset, active/inactive modules and sampler settings, and explicitly reports that it did not mutate project state or start generation.
- [x] Added a bounded 100-entry `preset_change_journal` in existing project metadata. Actual automatic preset transitions are recorded with timestamp, old/new UID, reason, mode and scene tags; journaling is advisory and never blocks generation on a metadata conflict.
- [x] Added guarded `/api/presets/undo` and Bindings UI. Undo checks that the latest journaled automatic transition is still current, restores the previous preset UID, appends an undo event and switches runtime mode to Manual so the same rule cannot immediately override the rollback. This behavior is explicit in the UI status.
- [x] Added HTTP regression coverage for read-only dry-run, actual automatic transition journaling, undo, and rejecting a second/stale undo.
- [x] Latest code/test HEAD `cdb5356` passed Adapter CI `50750156575` (55/55) and Visual E2E `50750156598` (18/18 responsive + 6/6 provider). Subsequent commits are documentation-only.
- [ ] Local Windows + KoboldCpp A/B tests for scene tag detection, module transitions, XTC/repetition behavior and actual Gemma 4 output.

External references checked 2026-12-20: KoboldCpp 1.126.2 release; Outrider 1.1 community preset suite; Pura's Director Preset 16.0; Novelcrafter Prompt Cookbook. NovelForge uses original prompts/configuration and does not copy third-party preset text. See the new documentation file.

## 2026-12-20 — Preset Change Journal, Undo and Runtime Dry-run (implementation; exact-HEAD CI pending)

- Added `POST /api/presets/dry-run`, reusing `_resolve_preset_for` so preview and generation share the same Manual/Semi-auto/Auto precedence, keyword matching, scene-tag rules and temporary module overrides. Response includes preset UID/reason, active/inactive module identifiers, sampler overrides and an explicit read-only/no-generation marker.
- Added `preset_change_journal` to existing project metadata. The server appends a bounded record only when an actual automatic resolution changes the preset UID; each record contains timestamp, old/new UID, reason, mode and scene tags. Journal persistence uses the existing optimistic state-version metadata update and is non-blocking for generation if a concurrent edit prevents recording. The journal is server-managed and cannot be forged through the generic metadata HTTP route.
- Added `POST /api/presets/undo`. It only undoes the latest still-current automatic switch, writes an explicit undo record, restores the prior UID, and sets mode to Manual to prevent the same Auto rule from immediately switching back. Stale/repeated undo is rejected rather than overwriting newer state.
- Added Controls in Presets → Bindings for a dry-run prompt/tags, resolved module/sampler preview, journal tail and Undo. Journal display is read-only.
- Added `tests/test_presets_http.py` regression for dry-run read-only guarantees, automatic journal entry, successful undo and repeated-undo rejection. Added both preset test suites to Adapter CI and added a Playwright assertion for the new runtime controls.
- Implementation commits: `3ab042bfe03cef327ffbe3f39e10caf34b221aaf`, `c976d8d6602226858058c430f9ae542982b85631`, `ec9c82bd6206886f4df4079befcf71184acf8b26`, `bd05ec1d20f870500295972fbc4fde64d96ef62d`, `fd0510a815378b6efc70a7d65dfa01db56fe45e0`.
- Adapter run `50641743885` passed on code HEAD `414391257ba46d4ff669aab8d2bad24367fef457`; it included both preset suites, all remaining Adapter steps, full regression, compatibility and contract smoke checks. After strengthening Undo to fingerprint the full preset configuration (`preset_mode`, project preset, role bindings and scene rules) and adding a regression for edits made after an automatic switch, current code HEAD is `50b245118937a78981a97be51610153a7cb1b44b`. Exact-head Adapter run `50642134587` passed, including the new stale-rule Undo regression; Visual E2E run `50642263050` is queued for the latest branch head `3cd1527c204c57d9fc4a0e8818fd30856c937df5` (the intervening change after code verification is documentation only). Local Windows/KoboldCpp tests remain pending.


## 2026-12-20 — Brand, About, Theme and Export Audit

- [x] Kept NovelForge as the working/repository name; no global rename or technical identifier migration. Public-web review found multiple active NovelForge writing products/projects, so the name is crowded. Temporary descriptor: “NovelForge — Structured Fiction Authoring Desk”. A formal public name still requires trademark/domain/package collision checks.
- [x] Added an English About section to Help. Copy describes the local SQLite runtime, provider-neutral inference, explicit Candidate/Accepted/Canon gates, current export formats and remote-provider data-handling caveat. Rendering uses the existing textContent-only Help renderer.
- [x] Added theme-refinement.css for Obsidian, Paper, Sepia and OLED. Reduced accent/status saturation and preserved semantic state colors, text labels and focus outlines. The new file is in the explicit static asset allowlist.
- [x] Contrast spot-check for primary text / muted text / accent against theme surfaces: Obsidian 16.28 / 7.55 / 5.34; Paper 13.85 / 5.82 / 5.63; Sepia 10.95 / 6.22 / 5.26; OLED 18.76 / 9.70 / 6.88. Token-level check only; not a complete WCAG/UI screenshot audit.
- [x] Export inventory confirmed current manuscript formats: Markdown, TXT, standalone HTML and EPUB. Provenance companion ZIP, SQLite project backup and SillyTavern World Info JSON are separate workflows.
- [x] Fixed EPUB package metadata: language is validated from language/output_lang (English fallback), modified timestamp is current UTC, and OPF identifier now matches NCX dtb:uid. Optional author metadata is used when supplied.
- [x] Added tests/test_exporter_metadata.py and wired it into Adapter CI. Added Playwright test for About copy and all four theme token selections.
- [x] DOCX export implemented in the existing read-only compile path. Uses standard python-docx dependency; supports heading hierarchy, paragraphs, emphasis, links, lists, blockquotes, tables, code blocks, scene separators, Unicode and title/author/language metadata. Provenance-enabled DOCX is packaged with provenance-summary.md in ZIP. Added direct exporter tests and UI format option.
- [x] PDF export implemented in the existing read-only compile path: A4 pagination, running title/header, page numbers, chapter page breaks, embedded Unicode TrueType font and explicit missing-glyph failure. Cyrillic, Latin and Greek are supported when covered by the selected font; CJK/RTL shaping is not guaranteed.
- [x] Added `tests/test_pdf_export.py` for page count/chapter breaks, embedded font and ToUnicode map, unsupported glyph handling and provenance ZIP packaging; added PDF to the UI selector and MIME map; ReportLab added to standard and portable runtime dependencies.
- [x] PDF + branch-list lifecycle changes are included in code/test HEAD `cdb5356`; Adapter CI `50750156575` and Visual E2E `50750156598` both passed.
- [ ] Open generated PDFs in Acrobat/Edge/Chrome and verify page numbering, headers, chapter starts, tables, long code blocks and Cyrillic/Greek extraction. Test other scripts only with appropriate fonts/shaping.
- [x] Long DOCX 50k-word stress regression has been added; exact-head CI is pending. [ ] Open 100–300+ page samples in MS Word and LibreOffice on Windows; check repair prompts, page flow, tables, styles and Unicode.
- [x] Exact-head Adapter CI `50649556480` passed, including the EPUB metadata test. [ ] Exact-head Visual E2E with About/theme test remains pending; previous run `50649476263` was cancelled. Manual screenshots and local Windows verification remain pending.
- [ ] EPUB validation in independent readers / EPUBCheck remains pending.

Details: [Brand, About, Theme and Export Audit](docs/BRAND_ABOUT_COLOR_EXPORT_AUDIT_2026-12-20.md).


## 2026-12-20 — DOCX Export and Help Refresh

- [x] Added editable DOCX (.docx) to the existing read-only Compile / Export route and format selector.
- [x] DOCX is built from the same branch compile and Markdown source as other exports; it does not mutate Accepted text, Candidates, Canon or branch state.
- [x] Preserves heading hierarchy, paragraphs, bold/italic/strike, safe external hyperlinks, ordered/unordered lists, blockquotes, tables, code blocks, scene separators and Unicode text. Applies a restrained manuscript template (Georgia 11 pt, 1.25 line spacing, 1-inch side margins).
- [x] Carries title, author and validated language metadata into DOCX core properties.
- [x] Provenance-enabled DOCX is delivered as ZIP containing the .docx and provenance-summary.md. This keeps the manuscript itself free of provenance annotations.
- [x] Moved python-docx from an optional extra into standard runtime dependencies so the visible export option is available in normal installations.
- [x] Updated English About and Help in EN/RU/UK/DE/FR/JA/KO/ZH: current export formats, offline Lore name generator, dormant entity audit, Character Arc → Canon Proposal review, report-only Author Voice Drift Check, current prose styles and specialized preset catalog.
- [x] Added tests/test_docx_export.py for openable DOCX structure, Cyrillic/Japanese Unicode, headings, lists, quote, table, code, metadata and provenance ZIP. Added DOCX option assertion to Playwright UI E2E and wired the test into Adapter CI.
- [x] Adapter CI `50652614590` passed on the latest docs/locale head, including DOCX tests and locale checks. [ ] Visual E2E `50652614548` ran: About/theme/DOCX selector, Block C and Character Arc checks passed, but two existing fixture scenarios still time out waiting for Author Notes Audit Freeform document and Quick Idea Inbox DOM content. Word/LibreOffice Windows validation remains pending; PDF remains the next export format and needs a deliberate paginated layout.

- [x] Expanded Help further in all eight locales with Quick Idea Inbox lifecycle (capture/search/filter/promote/archive/restore), Author Notes Audit marker/source behavior, and verified SQLite backup / offline restore safety.


## 2026-12-20 — Follow-up: branch startup lifecycle and PDF CI wiring

- Rechecked Visual E2E run `50662547607` on HEAD `3800cca664aec9d330dc95bcf71f37f6eed147e4`. Responsive geometry and the other 11 browser scenarios passed; Quick Idea Inbox and Author Notes Audit failed because their UI requests were never issued. The diagnostic trace showed successful `/api/hierarchy` and `/api/canon-proposals` requests, but no `/api/documents` or `/api/quick-ideas` requests. This is a client-side navigation lifecycle stop, not missing fixture data or a failed backend response.
- In `app.js`, isolated the optional Lore panel render from the core branch-selection sequence with a guarded warning. Lore is an auxiliary view over the mention index; its render failure must not prevent Documents, Drafts and Quick Idea Inbox from loading. This is a defensive boundary fix; exact-head Visual E2E is required to confirm the two scenarios now pass.
- Added ReportLab to the Adapter CI dependency install and wired `tests/test_pdf_export.py` into the workflow. Before this change, PDF code and tests existed but CI did not execute the new PDF test file.
- Current branch commits: lifecycle guard `ca58e35ded7d76893b322a6bb3779cdc7fad0dac`; PDF CI wiring `d937ba12ee0dad847af773e19d2e5be4475b1233`.
- Exact-head Adapter CI runs `50664133075` and `50664128579`, and Visual E2E `50664133095`, were in progress at the last status check. Do not mark this block verified until the latest run conclusions are inspected.
- The earlier Adapter CI `50662547632` passed on `3800cca`, but it did not run the PDF regression file; it is not evidence that PDF export passes.
- Remaining gates: inspect the new PDF test results; confirm Quick Idea Inbox and Author Notes Audit browser scenarios; run PDF visual-reader checks; open long DOCX/PDF samples in Windows Word/LibreOffice and PDF readers; perform local KoboldCPP + Gemma generation smoke tests; continue the remaining Feature Registry lifecycle/preflight and populated-project checks.



## 2026-12-20 — Feature Registry and populated Block B/C audit (latest HEAD 8c94669)

### Exact-head CI result
- [x] Adapter CI run `50664341221` completed successfully on HEAD `8c94669396c51fe2ca56e4148eaffd1c561e9471`. It includes Registry loading, SQLite verified backup/restore, Lore/Backup/Author Voice wiring, Character Arc branch isolation, Author Notes Audit, Quick Idea Inbox, full regression, compatibility and contract smoke checks.
- [x] Historical Visual E2E failure `50664341222` (11/13) is superseded: Author Notes Audit and Quick Idea Inbox populated browser scenarios both pass in clean current runs `50745658335` and `50746123846`.
- [x] The remaining 11 browser scenarios passed, including responsive layout, About/theme, Writer Block local/non-mutating/unloadable behavior, and other UI checks.

### Feature Registry audit — current behavior and gaps
- [x] Reviewed `feature-registry.js`, `settings.js`, module registrations and `tests/test_feature_registry.mjs`.
- [x] Registry enforces dependency activation order, rejects unknown dependencies/cycles when `validateGraph()` runs, blocks activation when declared DOM selectors are missing/invalid, retries a blocked feature after DOM repair, and preflights cascade disable before destroying any dependent.
- [x] Live disable is real only for modules implementing `destroy()`; active dependents are destroyed in reverse dependency order. Required/core modules cannot be disabled.
- [x] Settings correctly labels active modules without `destroy()` as “Disable after restart”; preference is persisted and startup skips their activation. This is deferred disable, not live unload, and must remain clearly communicated.
- [x] Writer Block is a verified live-unload example: it exposes `destroy()`; the visual E2E test verifies that its local controls are inactive after disable and can be rebound after enable.
- [x] Source audit confirms Lore, Agents/Author Voice, Workspace, Mentions and Settings still have no complete `destroy()` contract; they remain restart-deferred. No unsafe no-op teardown was added.
- [x] Added mandatory `requiredElements` declarations for `agents`, `canon`, `continuity` and `details`, covering their direct bind targets. Actual DOM resolution and active status are verified by `test_feature_registry_preflights_mandatory_module_bind_targets` on code/test HEAD `9797b0a3`.
- [x] Scope note retained: DOM preflight is opt-in, not whole-app coverage. Remaining bind-path audit is tracked by the canonical requiredElements audit item below.
- [x] Module preferences are reconciled across the active transitive dependency graph; restart-only dependent chains are deferred together, and enabling a leaf activates prerequisites in dependency order. Playwright integration coverage passes on `2412b99`.
- [x] All modules without a tested real `destroy()` are classified as not live-unloadable (restart-deferred where optional); no broad unloadability claim is made. See `docs/ADAPTER_MODULE_MAP.md`.

### Populated Block B/C coverage
- [x] Character Arc adapter regression passes on latest Adapter CI, including branch isolation/context.
- [x] Lore/Backup/Author Voice adapter wiring and locale regression passes on latest Adapter CI. Existing tests verify offline name pools, ordered-scene provenance logic, both backup button bindings, report-only Author Voice prompt/sample wiring, and all eight locale bundles.
- [x] Verified SQLite backup/restore adapter regression passes on latest Adapter CI.
- [x] Duplicate Block C status summary reconciled: populated Lore, Backup and mock-backed Author Voice are complete; live-provider smoke test is tracked by the canonical gate in the Block C test section.
- [x] Populated-project Playwright coverage for Lore entities, source refs, recent-scene/dormant window and Author Voice prompt preparation with a saved sample + selected Candidate is added and passing. The preparation path is local and non-mutating. Backup content-disposition, one-download-per-click, SQLite integrity and foreign-key validity also pass.
- [x] Ran the prepared Author Voice Drift prompt through the real `/api/agent-roles/run` + `AgentRoleRunner` path using a deterministic mock provider. The ephemeral report renders, Save Report is not invoked, and Candidate status/content/hash plus branch state version remain unchanged.
- [ ] CANONICAL GATE — Run a separate live-provider smoke test with LM Studio or KoboldCPP; CI mock-provider success does not validate local model transport.
- [x] Populated Author Notes Audit and Quick Idea Inbox browser tests pass on current code/test HEAD `2412b99`; the earlier branch restore/list-loading failure is no longer reproducible.

### Execution boundary
- No changes to `main`; PR #3 remains open and unmerged.
- No local Windows Word/LibreOffice, PDF-reader, or KoboldCPP + Gemma smoke test is claimed by this audit.


## 2026-12-21 — LM Studio VRAM selection and responsive workspace geometry

### Provider / VRAM model selection
- [x] Native status probes are now provider-specific: LM Studio uses only `/api/v0/models` and `/api/v1/models`; Ollama uses only `/api/ps`. LM Studio v0 accepts only `state == "loaded"` and reads `id`; v1 requires non-empty `loaded_instances` and reads `key` then `id`.
- [x] `health()` exposes `loaded_models`; `fetch_provider_models()` passes that field through to the UI.
- [x] Settings model selection gives the first currently VRAM-loaded model priority over typed/saved disk-model values, updates the visible input and persists the selected model for the active provider. The silent single-model path also respects the loaded model.
- [x] Added regression tests for LM Studio endpoint isolation, Ollama endpoint isolation, provider-name detection on a non-default port, health payload and API propagation of loaded model ids.
- [x] Added a Playwright scenario asserting that a VRAM-loaded model replaces and persists over the stale configured model.
- [x] Exact code/test HEAD `2412b99`: Adapter CI run `50746123894` and Visual E2E run `50746123846` both passed.
- [ ] Local LM Studio smoke test with the actual server and active VRAM model is still required to verify its live response schema and generation model id.

### Responsive geometry
- [x] Constrained actual side-pane elements `#navigatorPane` and `#inspectorPane` (plus requested `#navigator`/`#inspector` selectors) with min-width/max-width and horizontal overflow guards; constrained direct children, inspector controls, tabs, scene-save controls and navigator tree content.
- [x] Inspector tabs and scene-save buttons wrap; navigator header action rows wrap and tree labels clip with ellipsis.
- [x] AutumnNote toolbar is a single horizontal scroll strip at widths <=1024px, 38px high, with hidden scrollbar and no multi-row wrapping.
- [x] Tablet workspace (761–1100px) reserves a `minmax(440px, 1.4fr)` upper writing row before the inspector row.
- [x] Geometry verified at 1440x900, 1024x768, 768x900 and 390x844; all assertions passed in Visual E2E run `50746123846`.

Implementation commits: `35f5f0f`, `8076785`, `f5f2844`, `ab66105`, `2443f75`, `89da32d`, `11b8358`, `df13568`, `9635188`.


### 2026-12-21 verification follow-up
- [x] Updated the Visual E2E assertions to match the requested responsive behavior rather than the previous wrapping-toolbar contract: at <=1024px the AutumnNote toolbar must be nowrap, horizontally scrollable and <=40px; at desktop it retains wrapping.
- [x] Added per-viewport assertions that Navigator and Inspector do not report horizontal scroll overflow, and that the writing editor view is at least 440px high at tablet widths 761–1100px.
- [x] Added Playwright coverage that changes the native loaded-model list at fetch time and verifies the model input and persisted active-provider model switch away from the stale saved value.
- [x] Exact-head Adapter and Visual workflows completed successfully on code/test HEAD `2412b99`; details are recorded below.


### 2026-12-21 — exact-head CI observations
- [x] Adapter CI run `50736041892` passed on HEAD `84b1a5542dff063a429a40b4482e6e0566c196d3`. `tests/test_provider_runtime.py` passed 16/16, including the new LM Studio/Ollama endpoint isolation, loaded-model propagation and health tests. Full Adapter workflow completed successfully.
- [x] The responsive layout test `test_responsive_layout_and_key_controls` passed on the same code HEAD. Thus the new 4-viewport assertions for pane overflow, 38px compact tablet/mobile AutumnNote strip and 440px tablet editor height passed.
- [x] Historical 11/13 Visual E2E issue is resolved on code/test HEAD `2412b99`: Author Notes Audit and Quick Idea Inbox populated browser scenarios both passed.
- [x] Added `tests/test_provider_catalog_e2e.py` to the Visual E2E workflow so the VRAM-preference UI persistence scenario is actually executed by CI, not merely present as an unrun test.
- [x] Provider catalog and VRAM-selection E2E passed 6/6 in Visual runs `50745658335` and `50746123846`.


### 2026-12-21 — VRAM model field follow-up
- [x] Follow-up review of the provider UI E2E exposed a second stale-model path: `fillModelSelect()` could replace a VRAM-loaded model with the first generic `/models` entry when the loaded model was absent from that catalogue. It now preserves the configured model when it is present in cached `loaded_models`.
- [x] Native loaded-model choice is persisted for the provider being probed, including inactive catalog entries; the active-provider callback is still only fired for the active provider.
- [x] Updated provider catalog E2E fixtures/assertions to use the current settings DOM (the old test referred to a removed `settingsProviderEffective` node) and to wait for the actual provider POST response.
- [x] Provider catalog UI stale-contract and `fillModelSelect()` fallback fixes remain verified by clean 6/6 provider suites in runs `50745658335` and `50746123846`.

## 2026-12-21 — Navigator, backup and startup lifecycle follow-up

- [x] Confirmed the Navigator hierarchy node handler uses the plural DOM helper: `$$("[data-node-target]", $("hierarchy")).forEach(...)`. This fix was already present at the start of this follow-up (commit `3b35aecd1680fb00131a510d4b3e23f808b97ef4`).
- [x] Normalized the `/api/branches` response once in `loadBranches()` with `Array.isArray(d?.branches) ? d.branches : []`; rendering, available-branch checks and option-title lookup now use the normalized array. Commit: `aef5ff9041997317f1e3c45be7d30cad6e8ed557`.
- [x] Removed the duplicate Backup click listeners and the obsolete unverified download implementation from `statusboard.js`. The app-level `downloadVerifiedProjectBackup()` handler remains the sole owner of both Backup controls. Commit: `8b6daf1ab295bc3f5fa0a5fba0a08c5b0cea4e35`.
- [x] Startup now tracks whether a saved branch was successfully restored. It skips the extra startup Canon proposal request after successful `selectBranch()` (which already loads proposals), but retains the fallback when no saved branch exists or branch restoration fails. Commit: `48c382e49d4f8f050186722ae48a4b02ed13eb7b`.
- [x] Historical Adapter runs `50743661665` / `50743655233` are superseded by successful exact-code-head Adapter runs `50745658317` and `50746123894` (55/55).
- [x] Historical Visual run `50743661623` is superseded by clean Visual E2E runs `50745658335` and `50746123846`; branch-scoped Author Notes Audit and Quick Idea Inbox rendering passed.
- [x] Static/source regression coverage confirms nullable/missing `branches` normalization, saved-branch startup proposal-load deduplication and a single app-owned Backup handler. Browser-level exact download count/content remains pending.
- [x] The earlier branch-restore E2E failures are resolved in current browser evidence: both populated UI scenarios pass on `2412b99`.

Execution boundary: work remains on `work/novelforge-output-contract-e1-e8`; PR #3 is still open and unmerged. `main` was not changed. Local Windows/provider smoke tests are not represented as completed.

## 2026-12-21 — Backup regression assertion and CI follow-up

- [x] Corrected `tests/test_authoring_ui_js.py`: the verified backup implementation belongs to `app.js`, not `statusboard.js`. The regression now checks the single app-level `downloadVerifiedProjectBackup()` implementation and asserts that `statusboard.js` has no Backup handler references. Commit: `903db61742f715e3eaa7d60c181ee68449ddc5ae`.
- [x] Confirmed current source: `loadBranches()` normalizes nullable/missing `branches`; the hierarchy target collection uses `$$`; `statusboard.js` contains neither `projectMenuBackup` nor `downloadBackup`; the two Backup controls are wired once each in `app.js` to the shared verified-download function.
- [x] Diagnosed earlier Adapter CI failure: the old test still required the backup endpoint and `createObjectURL` in `scripts[18]` (statusboard). That assertion became obsolete after the intentional ownership move to `app.js`; the source implementation was not the failure.
- [x] Latest exact-head Adapter CI run `50744201033` (push) and `50744206613` (PR) completed successfully on HEAD `9710c5d8`.
- [x] Historical run `50744206456` was cancelled, but is superseded by successful clean Visual runs `50745658335` and `50746123846`.
- [x] Obtained uncancelled Visual E2E run `50746123846`: 14/14 responsive UI tests and 6/6 provider catalog tests pass, including populated Author Notes Audit, Quick Idea Inbox and provider hot-swap stale-health regression. Backup control presence is checked; actual download payload/content validation remains open.

## 2026-12-21 — Regression results confirmed

- [x] Adapter CI run `50743989148` completed successfully (55/55 steps). This includes standalone Authoring UI/API, backup wiring, Author Notes Audit, Quick Idea Inbox, full regression suite, compatibility checker and contract smoke check. The corrected Backup ownership assertion passed.
- [x] Visual E2E responsive suite log completed with `OK`; its tests included:
  - `test_author_notes_audit_renders_multilingual_markers_and_source_link` — passed.
  - `test_populated_quick_idea_inbox_archive_restore_round_trip` — passed.
  - `test_responsive_layout_and_key_controls` — passed.
  - Backup control presence, feature enable/disable lifecycle, and related UI checks — passed.
- [x] Provider catalog and VRAM-selection E2E step passed in run `50743995763`.
- [!] Visual workflow run `50743995763` was ultimately marked `cancelled` after the responsive suite had logged `OK`; therefore the complete Visual E2E workflow is not marked green. Obtain a clean uncancelled exact-head run before calling the full visual workflow passed.
- [x] Latest Adapter CI on code/test HEAD `2412b99` passed 55/55 in run `50746123894`.


## 2026-12-21 — Plan2 audit and exact-head CI refresh

- [x] Re-read the complete 679-line PLAN2 backlog on branch `work/novelforge-output-contract-e1-e8`; checked PR #3 metadata. PR remains open, unmerged and mergeable; base is `main`.
- [x] Refreshed the top-level status and Block B/C CI gates to the actual branch HEAD `9710c5d8c8a739be334cb57a800b99007572569f`.
- [x] Exact-head Adapter CI push run `50744201033` and PR run `50744206613` completed successfully. The PR run's Adapter job completed success.
- [!] Visual E2E run `50744206456` is cancelled and returned no jobs. This is not a test failure with actionable browser logs, and it is not a pass. Need a clean run after concurrency is quiet.
- [x] Kept local Windows / KoboldCPP / Gemma 4, Word/LibreOffice and PDF-reader verification explicitly pending; CI cannot perform those user-machine checks.
- [x] Duplicate remaining-priorities summary reconciled; live-provider, DOM preflight, UI/UX and local export/runtime gates remain individually tracked in their dedicated sections.
- [x] Kept broad unloadability and local runtime gates separate from CI; module source inventory does not claim live teardown verification.


## 2026-12-21 — Provider status race guard

- [x] Follow-up source audit found a remaining hot-swap race: the startup `health()` request could finish after a successful provider/model apply and overwrite the fresh badge with the old provider status.
- [x] Added a shared monotonic `providerStatusSeq` guard to `health()` and `refreshProviderStatus()`. Newer provider changes invalidate older in-flight health successes and failures; stale responses no longer update the badge or connection status. Commit: `98e18ddcca7a855337b6d855a91a7580cab2b112`.
- [x] Added a regression assertion in `tests/test_authoring_ui_js.py` requiring the sequence guard. Commit: `f142b5b909390790a72616aca22817ce3d38da8d`.
- [x] Exact code/test HEAD `2412b99` Adapter CI run `50746123894` passed 55/55 and Visual E2E run `50746123846` passed.
- [x] Browser-level deferred-response regression test passed in Visual E2E run `50746123846`; it holds all startup health probes across a successful KoboldCPP/model apply and verifies stale responses cannot replace the new badge.

- [x] Added a real-browser regression scenario in `tests/test_provider_catalog_e2e.py`: hold the startup `/api/health` response, apply a new KoboldCPP model, then release the old response and assert that the fresh provider/model badge is preserved. Commit: `60b40058323c20c71a9fd3b2b9f5d335b2ee118d`.
- [x] Confirmed: provider catalog E2E suite ran 6 tests successfully on exact code/test HEAD `2412b99`, including the deferred startup health-response scenario.


## 2026-12-21 — Clean exact-code-head verification (6cd3cc4)

- [x] Adapter CI run `50745658317` completed successfully: 55/55 steps, no failed steps. This includes full regression, compatibility checker and contract smoke check.
- [x] Visual E2E run `50745658335` completed successfully. Responsive UI suite: 13/13 tests; provider catalog / VRAM selection suite: 6/6 tests.
- [x] Responsive geometry assertions passed at 1440×900, 1024×768, 768×900 and 390×844.
- [x] Populated Author Notes Audit and Quick Idea Inbox scenarios passed; the prior 11/13 branch-restore failure is no longer reproduced.
- [x] Provider/model hot-swap stale-health regression passed with deferred startup health responses; all held startup probes were released after applying the new KoboldCPP model and did not overwrite the new badge.
- [x] Feature Registry visual checks passed for enable/disable/rebind without duplicate handlers and restart-deferred disable for a non-unloadable module. This does not complete the remaining per-module teardown/preflight/dependency-graph audit.
- [x] Visual artifact `novelforge-ui-visual-e2e` was uploaded (artifact ID `17414810551`, 355,645 bytes; 14-day retention).
- [x] Duplicate pending summary reconciled; the canonical live-provider, DOM-preflight, UI/UX and local validation items remain open.
- [x] Runtime/test changes were verified on code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`; subsequent docs commits are documentation-only. PR #3 remains open/unmerged; `main` remains untouched.


## 2026-12-21 — Dependency-aware Feature Registry preferences

- [x] Reworked Settings module preference reconciliation to traverse the complete active transitive dependent chain, not only direct dependents. A restart-only module anywhere in the active dependent chain now defers the whole chain instead of attempting a partial live teardown.
- [x] Re-enabling a restart-deferred module restores preferences for its active dependent chain.
- [x] Enabling a disabled dependent now activates its prerequisite closure in topological order and persists all prerequisite preferences, avoiding a permanently blocked module after a user enables only the leaf.
- [x] Added Playwright integration test `test_module_preferences_reconcile_transitive_dependency_graph`: checks restart-deferred transitive chain, restoration of preferences, live cascade disable of a fully unloadable chain, and dependency-first re-enable.
- [x] Added frontend Feature Registry lifecycle documentation to `docs/ADAPTER_MODULE_MAP.md`, including states, preflight, true destroy contract, cascade preflight, restart-deferred behavior, dependency-aware enable, author-intent-preserving cascade restore and mandatory `agents`/`canon`/`continuity`/`details` preflight coverage.
- [x] Exact code/test HEAD `2412b9904ce3c54a662f5b45a5405df0bdaf191d`: Visual E2E run `50746123846` passed; 14/14 responsive UI tests and 6/6 provider catalog tests. New transitive dependency test passed.
- [x] Code/test HEAD `9797b0a394dac35d1db641174b8b5990f5eacb82`: Visual E2E run `50746904134` passed; 15/15 responsive UI tests and 6/6 provider catalog tests. Mandatory module preflight integration test passed.
- [x] Code/test HEAD `27fa588fadef63521b9c1067f12067ebe46ac3ca`: Visual E2E run `50747362045` passed; 15/15 responsive UI tests and 6/6 provider catalog tests. Cascade restore preserves explicit child disable preference.
- [x] Code/test HEAD `38248467027682a3054245d12ebdd6c94cbe3123`: Visual E2E run `50747903396` passed; 16/16 responsive UI tests and 6/6 provider catalog tests. Real Backup download test passed for both controls.
- [x] Code/test HEAD `a847b56d4e8ae2f1baad150f73ed043f7f697c23`: Visual E2E run `50749258778` passed; 18/18 responsive UI tests and 6/6 provider catalog tests. Populated Lore dormant/source-ref and Author Voice prompt-preparation tests passed.
- [x] Latest code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`: Visual E2E run `50750156598` passed; 18/18 responsive UI tests and 6/6 provider catalog tests. Mock-backed Author Voice report execution passed.
- [x] Exact code/test HEAD `2412b9904ce3c54a662f5b45a5405df0bdaf191d`: Adapter CI run `50746123894` passed 55/55.
- [x] Code/test HEAD `9797b0a394dac35d1db641174b8b5990f5eacb82`: Adapter CI run `50746904106` passed 55/55.
- [x] Code/test HEAD `27fa588fadef63521b9c1067f12067ebe46ac3ca`: Adapter CI run `50747361611` passed 55/55.
- [x] Code/test HEAD `38248467027682a3054245d12ebdd6c94cbe3123`: Adapter CI run `50747903395` passed 55/55.
- [x] Code/test HEAD `a847b56d4e8ae2f1baad150f73ed043f7f697c23`: Adapter CI run `50749259025` passed 55/55.
- [x] Latest code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`: Adapter CI run `50750156575` passed 55/55.
- [ ] Audit remaining optional/core module registrations for mandatory `requiredElements` selectors and add only selectors proven mandatory by their bind paths. The `agents`, `canon`, `continuity` and `details` declarations are now verified; this is not whole-app preflight.
- [x] Completed source-level teardown inventory for all 46 frontend module JS files. Only Help, Scene HUD and Writer's Block expose real `destroy()`; all other modules remain non-live-unloadable pending module-specific implementation and browser regression.
- [x] Added persistent `nf_feature_cascade_restore_v1` metadata so a parent cascade restores only dependents that were not already explicitly scheduled off. Added Playwright coverage proving an explicitly disabled child stays disabled when the parent is re-enabled.


## 2026-12-21 — Mandatory bind-target preflight

- [x] Audited direct event-binding targets in Agent Roles, Canon, Continuity and Details modules. Added exact `requiredElements` declarations to their registrations; the existing editor/workspace preflight remains in place.
- [x] Verified all newly declared selectors against `web/index.html` and through the actual browser DOM; no missing mandatory controls were found.
- [x] Added `test_feature_registry_preflights_mandatory_module_bind_targets`, asserting the four registrations are active and every declared selector resolves before their `bind()` path runs.
- [x] Visual E2E run `50746904134` passed on code/test HEAD `9797b0a394dac35d1db641174b8b5990f5eacb82`: 15/15 responsive UI tests and 6/6 provider catalog tests. Both the new preflight test and transitive dependency reconciliation test passed.
- [x] Adapter CI run `50746904106` passed 55/55 on the same code/test HEAD.
- [x] Updated `docs/ADAPTER_MODULE_MAP.md` with the targeted preflight scope and explicit caveat that this is not whole-application coverage.
- [x] Duplicate DOM-preflight reminder consolidated; the canonical remaining requiredElements audit stays open.


## 2026-12-21 — Preserve explicit module preference intent

- [x] Added `nf_feature_cascade_restore_v1` metadata alongside `nf_feature_preferences_v1`. The restore record remembers only dependents that were not already explicitly scheduled off before a parent cascade.
- [x] Re-enabling a restart-deferred parent restores the previously active/enabled dependent preferences but leaves an explicitly disabled child disabled.
- [x] Re-enabling a previously live-disabled parent restores its recorded dependent closure in dependency order; enabling a child directly still activates its prerequisite closure.
- [x] Extended `test_module_preferences_reconcile_transitive_dependency_graph` to schedule a child off before parent cascade, verify the restore metadata excludes it, and assert that re-enabling the parent does not opt the child back in.
- [x] Updated `docs/ADAPTER_MODULE_MAP.md` to document the additional preference key and author-intent-preserving cascade behavior.
- [x] Exact code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`: Visual E2E `50750156598` passed 18/18 responsive tests + 6/6 provider catalog tests; Adapter CI `50750156575` passed 55/55.
- [x] Teardown inventory is complete; the remaining DOM preflight audit is tracked by the canonical requiredElements item. No no-op destroy methods or broad selector lists were added.


## 2026-12-21 — Verified SQLite backup download

- [x] Added populated-project Playwright test `test_verified_backup_download_is_single_and_contains_valid_sqlite`.
- [x] Exercised both the Project-menu and Diagnostics backup controls. Each click produced exactly one browser download.
- [x] Verified HTTP 200 attachment response, `Content-Disposition` filename, `application/octet-stream` content type and non-empty downloaded file.
- [x] Opened the downloaded file as SQLite and verified `PRAGMA integrity_check` returns `ok`, `PRAGMA foreign_key_check` returns no violations, the expected live branch is present and the schema-version marker is retained.
- [x] Exact code/test HEAD `38248467027682a3054245d12ebdd6c94cbe3123`: Visual E2E `50747903396` passed 16/16 responsive tests + 6/6 provider catalog tests; Adapter CI `50747903395` passed 55/55.
- [x] Updated `docs/LORE_BACKUP_AUTHOR_VOICE_2026-12-20.md` with the browser-level verification and clarified that restore remains an offline CLI workflow.
- [x] Populated Lore source references and dormant-scene window verified by Playwright; Author Voice prompt preparation is read-only and does not mutate Candidate or branch state.
- [x] Mock-backed AgentRoleRunner report execution verified with no Candidate/Canon mutation; only live LM Studio/KoboldCPP provider smoke test remains pending.


## 2026-12-21 — Populated Lore and Author Voice preparation

- [x] Added populated Lore Playwright coverage with six ordered scenes, a dormant entity last referenced in Scene 1 and a recent entity in the latest scene. The audit shows last-seen source and five-scene gap; the recent entity is excluded from the dormant list.
- [x] Verified the Lore registry source-reference count for the dormant entity.
- [x] Added Author Voice Drift prompt-preparation coverage using a saved project voice sample and selected Candidate. The UI prepares the Line Editor prompt locally; no API POST occurs, Candidate status/content/hash remain unchanged, and branch state version remains unchanged.
- [!] This is prompt-preparation verification only. A model-backed Agent Role execution and its final report-only/no-Candidate/no-Canon mutation behavior remain unverified.
- [x] Visual E2E run `50749258778` passed 18/18 responsive UI tests and 6/6 provider catalog tests. Populated Lore and Author Voice prompt-preparation scenarios passed.
- [x] Adapter CI run `50749259025` passed 55/55 on code/test HEAD `a847b56d4e8ae2f1baad150f73ed043f7f697c23`.
- [x] Updated `docs/LORE_BACKUP_AUTHOR_VOICE_2026-12-20.md` with exact test scope and the distinction between prompt preparation and model-backed reporting.


## 2026-12-21 — Mock-backed Author Voice report-only execution

- [x] Upgraded the Author Voice browser scenario from prompt preparation to a real `/api/agent-roles/run` + `AgentRoleRunner` execution with a deterministic mock provider client.
- [x] The report is rendered as an ephemeral report, with Save Report left untouched. The only POST is the explicit Agent Role run request; no report-save POST occurs.
- [x] Verified the selected Candidate's status, content and content hash remain unchanged, and the branch state version does not change. The UI explicitly reports manuscript, Candidate and Canon unchanged.
- [x] Visual E2E run `50750156598` passed 18/18 responsive UI tests + 6/6 provider catalog tests; Author Voice mock-backed report scenario and populated Lore test passed.
- [x] Adapter CI run `50750156575` passed 55/55 on code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`.
- [x] Duplicate live-provider status entry consolidated; actual LM Studio/KoboldCPP transport and model quality remain pending under the canonical live-provider gate.


 
## 2026-12-21 — Writing/Analytics branch isolation and state consistency

- [x] `audit_author_notes()` now excludes scene notes and scene Candidates when their scene is tombstoned in the current branch; underlying note/draft history remains intact.
- [x] `add_scene_note()`, `add_scene_beat()` and `archive_scene_item()` verify an exact +1 state-version delta before commit.
- [x] `search_narrative()` validates branch existence before returning even for an empty query.
- [x] `get_branch_manuscript_stats()` is restricted through Writing Project -> Story -> Branch joins; Plot Grid inherits the same story boundary.
- [x] Markdown export and structured manuscript compilation now order chapters by `order_index, chapter_number, chapter_uid`, matching continuity review.
- [x] `save_continuity_metadata()` uses an atomic guarded compare-and-set without incrementing the version itself; the existing `writing_object_state` trigger remains the sole +1 increment. A literal extra `state_version=state_version+1` CAS was rejected after CI showed it conflicts with that trigger and caused five existing continuity tests to fail.
- [x] Non-POV character INIT cards redact `agenda` and `motive` alongside secret/private/hidden fields.
- [x] `get_knowledge_graph(..., max_seq=None)` supports event-sequence point-in-time filtering, including character nodes and knowledge edges.
- [x] Added regressions for tombstoned scene audit, exact scene-item version increments, non-POV INIT redaction, branch/story stats and Plot Grid isolation, unknown search branch, continuity optimistic locking and Knowledge Graph point-in-time behavior.
- [x] Exact branch HEAD `6c0ee100e22c1bd556eb457147348b8bd7a3ece1`: Adapter CI run `50752934668` passed; all workflow steps succeeded, including continuity, writing-state, context, Author Notes Audit, full regression, Compatibility Checker `52/52` and contract smoke check.


## 2026-12-21 — PLAN2 stale-status reconciliation and full module inventory

- [x] Reconciled stale Block C checkboxes with later browser evidence: populated Lore dormant-window/source references, verified SQLite Backup downloads for both controls, and mock-backed Author Voice report-only/no-Candidate/no-Canon mutation checks are now marked complete.
- [x] Reconciled earlier Feature Registry cleanup items with the later source audit: all 46 frontend module JavaScript files were inventoried for event listeners, timers, observers, AbortController usage and explicit `destroy()` methods.
- [x] Only Help, Scene HUD and Writer's Block currently expose explicit teardown methods. Other modules remain non-live-unloadable; optional modules are restart-deferred and required/core features cannot be disabled. No placeholder destroy methods were added.
- [x] Added the source inventory and limitations to `docs/ADAPTER_MODULE_MAP.md`.
- [x] Duplicate DOM-preflight status summary consolidated; the canonical remaining requiredElements audit stays open, with targeted coverage only for the listed modules.
- [ ] Live LM Studio/KoboldCPP smoke tests, Windows export-reader validation, unresolved UI/UX tasks and remaining feature work are still pending; these cannot be marked complete from repository CI alone.

## 2026-12-21 — Повторная сверка PLAN2 с актуальным PR HEAD

- [x] Повторно прочитан PLAN2 целиком и сопоставлены открытые/частичные пункты с текущими исходниками, тестами и CI на PR HEAD `52a9b4cd16dff3200dcae591bbad113d165f7149`.
- [x] PR #3 проверен: открыт, не слит, base = `main`; рабочая ветка `work/novelforge-output-contract-e1-e8`. Correction: an earlier accidental `writerblock.js` create_file briefly changed `main`; compensating delete restored the file content, but both commits remain in history. No subsequent `main` edits, merge, rebase or force-push.
- [x] Adapter CI run `50754367959`: все workflow steps успешны; Compatibility Checker `52/52`; проверены compile, launchers, API/runtime, SQLite, branch isolation, writing/context, full regression и contract smoke.
- [x] Visual E2E run `50754367919`: 18/18 responsive UI tests и 6/6 provider catalog tests успешны; оба workflow job завершились success.
- [x] Перепроверен Scene & Canon save-row: тест намеренно помещает длинный status feedback и проверяет, что Save details / Save outline / Save target и status не пересекаются на четырёх CI viewport размерах. Пункт закрыт; дополнительные desktop/mobile размеры и Windows DPI остаются отдельной задачей.
- [x] Сверены статусы Feature Registry: реальный teardown есть у Help, Scene HUD и Writer's Block Helper (3 модуля); остальные не объявлены live-unloadable. Исправлена устаревшая сводка о количестве destroy-capable модулей.
- [x] Переведены в DONE только пункты с актуальным тестовым подтверждением: Registry enable/disable API, dependency ordering/cascade, tested lifecycle/rebind и obsolete bind assertions; explicit Arc → Canon handoff.
- [ ] Открыты Ghost Mode, дополнительные modal/Zen/accessibility проверки, расширенный DOM preflight, Agent Role concurrency/cancellation audit, full `record_deps` impact graph, physical purge design (currently intentionally disabled), live local provider tests и independent PDF/EPUB reader checks. Scene/Chapter Archive/Restore completed and CI-verified. Navigator status dots/per-node word counts, Today Progress и Book Progress реализованы; Book Progress прошёл exact CI и populated Playwright.
- [x] Navigator Scene / Chapter / Book accepted-text counts и coverage dots реализованы поверх существующего stats API; добавлены статические regression assertions и документация. Continuity warnings и Candidate/Draft status dots не заявляются завершёнными.


## 2026-12-21 — Navigator per-node accepted-text metrics

- [x] Scene nodes show accepted-text word count and accepted / no-accepted-text state.
- [x] Chapter nodes aggregate accepted words and scene coverage; Book nodes aggregate the same values across their chapters.
- [x] Status dots use complete / partial / empty coverage with accessible labels and tooltips; color is not the only signal.
- [x] Reused the existing branch-scoped `/api/stats/manuscript` response. No duplicate word-count algorithm or database state was introduced.
- [x] Stale responses are ignored after branch changes; metrics remain blank for missing partial stats rather than inventing values.
- [x] Added static UI regression assertions in `tests/test_authoring_ui_js.py` and documented data semantics in `docs/ADAPTER_MODULE_MAP.md`.
- [ ] Full status taxonomy including Continuity warnings and Candidate/Draft lifecycle indicators remains open; current dots intentionally describe accepted-text coverage only.
- [x] Book Progress goal implemented in Navigator: per-book, branch/book-scoped, accepted-text-only; dedicated populated Playwright coverage and exact CI pass. Today Progress remains separately implemented in Companion Pulse.
- [x] Exact-HEAD Adapter CI and Visual E2E passed on `62e663583231736786ed32a0befbbf41cd609d40` (Adapter run `50755626508`; Visual E2E run `50755626689`, including responsive UI and provider catalog / VRAM-selection steps).


## 2026-12-21 — CI verification and Today Progress status correction

- [x] Adapter CI run `50755626508` passed on exact HEAD `62e663583231736786ed32a0befbbf41cd609d40`.
- [x] Visual E2E run `50755626689` passed on the same HEAD: Playwright install, responsive UI visual regression, provider catalog / VRAM-selection E2E, and screenshot/geometry artifact upload.
- [x] Corrected the progress backlog: Today Progress already exists in Companion Pulse with a configurable daily goal, daily Added Words count, goal ring, seven-day sparkline, and selectable-range chart. Only local day-boundary/history/restart verification remains.
- [x] Book Progress is implemented and verified: configurable per-book goal measured against accepted manuscript words, branch/book scoped; no reuse of Companion's local typing counters. Dedicated populated browser test and exact CI pass.
- [x] PR #3 remains open and unmerged; `main` was not modified.


## 2026-12-21 — Book Progress implementation and verification

- [x] Added per-book goal control to Navigator Book nodes.
- [x] Persisted goals locally with branch UID + book UID isolation; no new API, schema, or canonical storage.
- [x] Derived accepted word volume from the existing branch-scoped manuscript statistics response; Candidate/Draft and Companion Pulse typing counters are excluded.
- [x] Added accessible native progress indicator, goal validation, clear-goal action, and eight locale translations.
- [x] Added regression assertions for scope, accepted-only source, accessibility, and locale parity.
- [x] Added populated browser coverage for accepted-only word count and branch/fork goal isolation.
- [x] Exact-HEAD Adapter CI run `50768054910` passed 55/55 and Visual E2E run `50768055000` passed (19 UI tests + 6 provider E2E tests).


## 2026-12-21 — Adapter deep audit and Navigator E2E correction

- [x] Rechecked PR #3 current branch, adapter package inventory, schema/release constants, shim compatibility, migrations and current test wiring.
- [x] Fixed swipe-scoped content deduplication in `ledger.py`: replaced a wildcard-sensitive SQL `LIKE` match with exact prefix + segment-boundary comparison. Added regression for `swipeXa` followed by `swipe_a` with identical message content; both swipe records must survive.
- [x] Fixed branch navigation failure: Navigator `data-add`, `data-book-goal` and per-node metrics now use `querySelectorAll()` before `.forEach()`; regression assertion added. The failing Visual E2E on HEAD `42e1d9a` showed the exact `null.forEach` root cause and four dependent test failures.
- [x] Hardened non-POV INIT privacy filtering recursively, including nested objects and arrays; added a regression fixture that preserves public nested fields while removing private/knowledge/agenda/motive keys.
- [x] Fixed FTS ACL result starvation: search now pages through ranked results until enough POV-visible hits are found; limit capped at 100 and branch/query inputs validated. Expanded regression from 5 to 9 hidden matches with a visible hit after them.
- [x] Tightened point-in-time analytics input validation: branch/entity checks and strict non-negative integer `max_seq` handling, including rejection of bool/string/float/negative values; entity UID lookup now matches the exact case-sensitive idempotency-key segment via `instr()` (no SQL LIKE wildcards/case-folding); tests cover `item_a` vs `itemXa` and `ITEM_A`.
- [x] Pinned Python 3.12+ SQLite connections to `LEGACY_TRANSACTION_CONTROL` while retaining `isolation_level=None` and explicit `BEGIN IMMEDIATE`; added transaction begin/rollback/commit regression. This prevents future Python default changes from silently changing Adapter transaction semantics.
- [x] Corrected contract smoke output to report actual `ADAPTER_RELEASE` / DB `SCHEMA_VERSION`; clarified raw-output parser schema 0.1.9 is independent from SQLite schema 0.1.19.
- [x] Updated Adapter module map, README, Plan journal, PLAN2 and built-in Help instructions for Book Progress in all eight locales.
- [x] Added populated Playwright coverage for Book Progress: accepted words only despite a longer Candidate, and branch-specific goal does not carry into a fork.
- [x] Exact-HEAD Adapter CI `50768054910` and Visual E2E `50768055000` passed on HEAD `9e876674`; includes final FTS tie-break, swipe dedupe, Book Progress and Navigator fixes.
- [x] Checked PR mergeability/base status via GitHub REST after CI: `mergeable=true`; PR #3 remains open and unmerged. No merge/rebase performed; any integration into `main` still requires explicit direction.


## 2026-12-21 — Visual E2E follow-up

- [x] Root cause narrowed to all three invalid single-element selector collections in Navigator, including the stats renderer; replaced with `querySelectorAll()` on the existing hierarchy element.
- [x] Added a populated Playwright test for Book Progress accepted-only counts, Candidate exclusion, and browser-local goal isolation across a fork.
- [x] Added exact entity-ID matching regression for SQL LIKE wildcard characters in point-in-time analytics.
- [x] Re-ran Adapter and Visual E2E on exact current PR HEAD `d7827504a93520880e5ce35025f1253f1f9e3733` after the branch-isolation fixes and documentation refresh: Adapter `50772618021` success; Visual E2E `50772618065` success (19 responsive + 6 provider tests).

## 2026-12-21 — Scene / Chapter Archive & Restore implementation

- [x] Added branch-local Archive / Restore preview and mutation methods using existing `writing_object_state`; no schema migration or second canonical store.
- [x] Added SHA-256 preview digest bound to branch UID, target, action, state version, child-scene lifecycle/source state and scoped Agent Report references. POST rechecks version and digest in the same transaction; stale previews fail closed. Tombstones are copied into branch snapshots so a fork made after archive does not resurrect archived nodes.
- [x] Chapter archive cascades child Scene tombstones with `archived_by_chapter_uid` and prior lifecycle state. Restore reactivates only child Scenes tombstoned by that Chapter; separately archived Scenes remain tombstoned.
- [x] Accepted text, Candidate history, notes, beats, Agent Reports and shared hierarchy rows are retained. Other branches remain unchanged. No physical-delete API exists.
- [x] Added GET `/api/writing/lifecycle-preview` and POST `/api/writing/lifecycle`, including required audit reason and exact branch-version delta verification.
- [x] Navigator now provides Archive actions, an Archived in this branch restore section, impact confirmation, reason capture and refresh after success. Built-in Help and all eight locale dictionaries updated.
- [x] Added regression coverage for scene archive/restore, chapter cascade/restore, fork isolation, physical-row retention and stale-preview rejection.
- [x] Current exact HEAD `ba0a02b31cc24c156113bbd5807281255c8002fe`: Adapter CI `50771929766` PASS (compile, public writing hierarchy API, branch snapshot isolation, full regression, compatibility 52/52, contract smoke OK); Visual E2E `50771929834` PASS (responsive UI 19/19, provider catalog/VRAM 6/6). Python compile, UI JS syntax, i18n parity and Help localization passed within Adapter CI.
- [ ] Physical deletion remains intentionally unavailable while structural nodes are shared across branches; future purge requires a separate reference-aware, backup-gated design.

## 2026-12-21 — Exact PR HEAD verification and Adapter audit continuation

- [x] Verified current branch and PR #3 metadata: `work/novelforge-output-contract-e1-e8` at `d7827504a93520880e5ce35025f1253f1f9e3733`; PR remains open, unmerged, base `main`, mergeable. No merge, rebase, reset or force-push.
- [x] Adapter CI run `50772618021` completed successfully. All listed steps passed, including compile, Windows launcher smoke, provider/runtime, backup/restore, PDF/DOCX/EPUB export checks at the API/unit level, writing hierarchy, Character Arc, Author Notes Audit, Quick Idea Inbox, branch snapshots, full regression, Compatibility Checker `52/52` and Contract Smoke.
- [x] Visual E2E run `50772618065` completed successfully: responsive UI `19/19`, provider catalog/VRAM `6/6`. Populated Quick Idea Inbox archive/restore round-trip and Author Notes Audit rendering passed; Book Progress, Feature Registry and verified backup download scenarios passed.
- [x] Rechecked `canon.js`: `loadCanonProposals()` treats null/missing/non-array `d.proposals` as an empty collection and still rejects stale navigation responses.
- [x] Rechecked `navigator.js`: branch list and hierarchy collections (`series`, `books`, `arcs`, `chapters`, `scenes`, `archived`) are normalized with `Array.isArray`; stale branch-list responses are ignored by request sequence and hierarchy responses by branch snapshot.
- [x] Adapter source review slice: `search.py` validates branch existence before empty-query return, caps result limits, pages ranked FTS results until POV-visible hits are found and rechecks branch-scoped ledger rows through ACL; `canon_proposals.py` scopes proposal reads/review/apply by branch and uses expected-version checks; `branches.py` snapshots only same-branch dependency edges and verifies fork row counts and remapped Event/Entity/accepted-draft references; `lifecycle.py` scopes swipe/delete/edit projections to the owning branch.
- [ ] Continue the Adapter deep audit across schema migrations, WAL recovery/rollback failure paths, branch cherry-pick dependency closure, and recursive `record_deps` invalidation. Do not mark the broader dependency-impact graph complete until transitive dependency semantics and tests are established.
- [ ] Remaining local-only gates stay open: Windows 11 + KoboldCPP/Gemma 4 live generation, LM Studio transport, Word/LibreOffice and independent PDF/EPUB reader validation, Windows DPI scaling and other local UI checks. CI success is not a substitute for these checks.


## 2026-12-21 — Recursive Ledger dependency invalidation

- [x] Confirmed the former `on_delete()` and `on_swipe_delete()` SQL invalidated only one direct `record_deps` edge; transitive descendants could remain active. The old `on_delete()` path also discarded the descendant UPDATE row count, so a cascade-only mutation could fail to increment branch `state_version`.
- [x] Added `LifecycleMixin._invalidate_dependents()`: recursive CTE walks every descendant, joins both endpoints to `ledger`, enforces the owning `branch_uid` on each recursive hop, uses `UNION` to deduplicate diamond paths and terminate cycles, and returns the actual number of changed rows.
- [x] Wired both message deletion and Swipe deletion through the shared helper. Descendant row count now contributes to the existing single branch `state_version` increment inside the same transaction. No schema change or second database.
- [x] Extended `test_novelforge_complete.py` integration coverage with root → child → grandchild dependency chains, a deliberately cross-branch dependency edge, branch-version assertions, and both `on_delete()` and `on_swipe_delete()` paths.
- [x] Updated README lifecycle behavior and `docs/ADAPTER_MODULE_MAP.md` ownership/verification contract.
- [ ] Exact-HEAD Adapter CI run `50774416780` is queued for HEAD `2796bc7ec2516f4b359bb96cfd79fec6057e2df0`; do not mark this code/test slice verified until it completes successfully. Fix any failures and rerun on the resulting HEAD.
- [ ] Remaining deep-audit work: schema migration failure injection and FK/DDL recovery; WAL durability/recovery boundary review; rollback retry/failure quarantine; cherry-pick dependency closure (current implementation is one-hop around the selected record despite its closure wording); broader graph-impact preview and explicit cycle/diamond regression cases.


### Follow-up verification hardening — 2026-12-21

- [x] SQLite CTE update count corrected: Python `sqlite3.Cursor.rowcount` returns `-1` for `WITH ... UPDATE`; helper now reads `SELECT changes()` immediately on the same connection inside the transaction.
- [x] Added a cycle edge to the recursive dependency regression so `UNION` termination is exercised, and forced the message pointer to `NULL` in the delete case so the branch-version assertion depends on source + descendant updates rather than the message pointer.
- [x] Added migration failure-injection coverage: a deliberately failing 0.1.19 step creates probe DDL and raises; the test requires both DDL and migration effects to roll back while the prior `0.1.18` marker remains.
- [x] Exact code/test HEAD `80db38a1b6bb8dded8a8314fa4a3a36986047448` passed Adapter CI run `50774706565`: 55/55 steps successful, including schema migration, full regression, Compatibility Checker and Contract Smoke. Documentation-only commit `08e3de8230259de13d728030b6a0ed883db5dfba` followed.

- [x] Confirmed the new migration failure-injection regression and recursive dependency/cycle/branch-isolation tests were included in that successful exact code/test HEAD run.


### Branch cherry-pick and migration audit findings — 2026-12-21

- [x] **P0 — Repair `cherry_pick_ledger_record()` before treating Ledger cherry-pick as supported.** Implemented in Adapter 0.1.20; details and exact-HEAD CI status are tracked in the Ledger cherry-pick implementation section below. The current implementation checks target-branch `entity_uid` and `ref_event_uid` using the source branch's IDs, but fork materialization deliberately remaps Entity/Event UIDs. It also gathers only edges directly touching the selected record, not the transitive dependency component; `record_uid` is globally unique, so source dependency endpoints cannot simply be assumed to exist in the target under their original IDs. Design explicit source→target Entity mapping by `(entity_type, normalized_name)`, Event mapping by stable identity/content, transitive dependency closure with branch checks, idempotent target-row reuse/conflict rules, and persisted audit reason before implementation. Add positive, missing-reference, duplicate/conflict, cycle/diamond and no-partial-write tests.
- [x] **P1 — Clarify migration foreign-key handling.** Removed ineffective toggles, documented SQLite transaction behavior, and added schema-wide inbound-FK regression; exact-HEAD verification is tracked below. `_migrate()` wraps migration steps in an explicit SQLite transaction, while `_mig_0116()` and `_mig_0117()` issue `PRAGMA foreign_keys=OFF/ON` inside that transaction. SQLite does not change `foreign_keys` while a transaction is active; current table rebuilds pass because the rebuilt audit table has no inbound FK references, but the comments imply enforcement is actually disabled. Verify schema-wide inbound references and either remove the ineffective toggles/update comments or implement a separately tested safe migration boundary. Keep `foreign_key_check` as a mandatory gate.


### Follow-up — migration foreign-key audit — 2026-12-21

- [x] Inspected the schema SQL and all Adapter modules for inbound references to `writing_audit`; no table has an FK pointing to it. Its only declared FK is outbound to `branches`.
- [x] Confirmed `_migrate()` starts an explicit transaction before migration steps. SQLite ignores `PRAGMA foreign_keys=OFF` while that transaction is active, so the comments claiming enforcement is disabled were incorrect.
- [x] Removed the ineffective OFF toggles from `_mig_0116()` / `_mig_0117()` and corrected their migration contracts. Enforcement remains ON; `foreign_key_check` remains mandatory.
- [x] Added a regression that enumerates schema-wide inbound FKs, executes both rebuilds inside a transaction, asserts FK enforcement remains enabled, and checks `foreign_key_check`.
- [ ] Await exact-HEAD Adapter CI before marking this migration correction verified. The independent P0 Ledger cherry-pick repair remains open.

### Ledger cherry-pick implementation — 2026-12-21

- [x] Replaced one-hop dependency handling with recursive undirected connected-component discovery; `UNION` covers cycles and diamond graphs.
- [x] Enforced branch ownership and active lifecycle for every component member; cross-branch dependency edges fail closed.
- [x] Added Entity counterpart mapping by `(entity_type, normalized_name)` and Event mapping by `(seq, content_hash)`, requiring active, unambiguous target references.
- [x] Copied the entire component and all internal dependency edges atomically with remapped global record UIDs and deterministic target idempotency keys. Exact pre-existing target rows are reused only when every non-remapped field and mapped Entity/Event reference matches; conflicting rows fail closed.
- [x] Added schema migration 0.1.20 and append-only `cherry_pick_ledger_audit` with persisted reason, source component fingerprint and source→target UID mapping.
- [x] Added retry verification: the same request reuses the original mapping only while source fingerprint and target records/edges remain intact; it does not bump the branch version again.
- [x] Replaced obsolete one-hop tests with cycle/diamond, branch-crossing, missing Entity/Event, conflict, idempotency, audit immutability and no-partial-write tests.
- [ ] Exact-HEAD Adapter CI pending. Do not treat this block as verified until the new migration and all regression/compatibility tests pass.
- [ ] Follow-on audit remains: WAL durability/recovery boundary, rollback retry/failure quarantine, broad graph-impact preview, and API concurrency around simultaneous cherry-picks.
- [x] Updated migration-version assertions and added a fresh-schema assertion for the append-only Ledger cherry-pick audit table.
- [ ] Exact-HEAD CI for the 0.1.20 implementation is pending. Earlier CI attempts exposed stale version assertions in Agent Reports and the behavioral runner, then the historical SillyTavern worker shim rejected 0.1.20; those contracts were updated. The migration test definition was moved before its direct-runner call. The workflow now runs `test_phase6_cherry_pick.py` explicitly so this P0 path cannot be skipped.


## 2026-12-21 — Ledger cherry-pick CI correction and SQLite recovery hardening

- The exact Adapter CI run for HEAD `5176bef` failed only in `test_matching_target_row_is_reused_but_conflicting_content_is_not`: the fixture called a target row “equivalent” while its `cause` and `content_hash` differed from the source. Production strict comparison correctly rejected it. The fixture now makes the imported row truly equivalent while retaining a distinct technical `record_uid`.
- `SQLiteStore` now quarantines the connection if a failed COMMIT cannot be rolled back, or if explicit ROLLBACK fails. It releases the transaction lock but refuses all subsequent operations on the uncertain connection. A successful rollback after a failed COMMIT still permits reuse.
- `tests/test_sqlite_store_recovery.py` now asserts both lock release and fail-closed quarantine. Schema version remains 0.1.20; this is transaction-safety hardening, not a schema change.
- Documentation updated in README and Adapter Module Map. Exact-head Adapter CI for the follow-up commits is pending; do not mark the block fully verified until it passes.
- Next audit: prove `needs_manual` visibility in Runtime Diagnostics/API, add startup recovery crash-injection coverage, and test simultaneous branch writes / stale-version HTTP conflicts.


- [x] **Ledger recovery visibility:** added read-only `get_recovery_status()` with bounded, payload-free `needs_manual` details; surfaced it in `GET /api/status` as `adapter_recovery`. Regression tests cover manual-state visibility, payload redaction, completed-state exclusion and bounded results.
- [x] **Legacy full-suite migration assertions:** updated the old `test_novelforge_complete.py` migration checks to compare against `SCHEMA_VERSION` rather than stale hard-coded `0.1.19`.
- [ ] **CI revalidation:** exact-head Adapter full regression, Compatibility and Contract Smoke must pass after these corrections; Visual E2E passed on the previous pre-diagnostics HEAD, and must be rechecked on the final head.

- [x] Health endpoint compatibility: /api/health feature-detects optional Ledger recovery diagnostics. Lightweight/legacy adapters return explicit available=false and ok=null rather than HTTP 500 or a false healthy state. Regression coverage added.
- [ ] Exact-HEAD Adapter CI and Visual E2E revalidation after the health compatibility correction.


## 2026-12-21 — Performance dependency audit

- [x] Reviewed current JSON hot spots: canonical SHA-256 in `common.py`, Ledger WAL persistence/recovery, centralized HTTP response serialization, and bounded Runtime JSONL diagnostics.
- [x] Added optional `performance` extra with `orjson` and `msgspec`; neither is a mandatory runtime dependency.
- [x] Added a synthetic-only serializer benchmark covering context-pack, WAL and API-response shapes, round-trip correctness, encode/decode latency and output size.
- [x] Wired direct optional-codec installation and a low-iteration benchmark smoke test into Adapter CI; this validates wheel/runtime compatibility without enforcing timing thresholds.
- [x] Found that editable project installation currently fails setuptools auto-discovery because the flat repository has multiple top-level packages; CI and local benchmark instructions therefore install the optional wheels directly until package discovery is explicitly configured.
- [ ] Fix and test package build/discovery separately (include runtime assets and root modules deliberately) before advertising `pip install -e .[performance]` as a supported install path.
- [x] Documented candidate libraries and safety boundaries in README and Adapter Module Map.
- [ ] Run the benchmark on the actual Windows target (Python 3.14.3) with and without optional codecs; record package versions and results.
- [ ] Profile representative authoring operations with built-in `cProfile`/`tracemalloc` (optionally Pyinstrument) before considering RapidFuzz, caching, or compression packages.
- [ ] Only if a real hot path improves by at least 20%, prototype an isolated serializer adapter for non-canonical API payloads and add parity/compatibility tests. Do not change SHA-256 canonicalization or historical WAL format.
- [ ] Reconcile stale `pyproject.toml` project version/description (currently 0.1.18.0rc1) with Adapter 0.1.20 before release.


## 2026-12-21 — Актуализация статуса и следующий объединённый план

### Проверка текущего HEAD
- [x] Проверен кодовой HEAD `b7e53284603bf11a1a9bed9de7c92c688ab52c32`; после CI добавлен docs-only HEAD `2445222f5770d39057b8b30a2e253760e0437331`.
- [x] Adapter CI run `50800753302` — success.
- [x] Повторный Adapter CI run `50800761622` — success.
- [x] Visual E2E run `50800761738` — success.
- [x] PR #3 остаётся open / unmerged / mergeable; base `main`. Не выполнять merge без отдельного разрешения.
- [x] PLAN2 обновлён в docs-only commit `2445222f5770d39057b8b30a2e253760e0437331`; Adapter CI и Visual E2E относятся к предыдущему кодовому HEAD `b7e53284603bf11a1a9bed9de7c92c688ab52c32`.

### Приоритеты следующего цикла

#### P0 — Надёжность Adapter и SQLite
1. [ ] Провести startup crash-injection для Ledger WAL: падение до/после записи WAL, до/после применения staged mutations, во время commit и при recovery. Для каждого случая проверить restart, итоговое состояние, отсутствие частичного Canon и корректную классификацию unresolved/needs_manual.
2. [ ] Проверить конкурентные записи в одну ветку: два клиента с одинаковым expected state_version, конфликт 409, отсутствие lost update и ровно один успешный commit.
3. [ ] Проверить параллельный cherry-pick в одну target branch: deterministic idempotency, уникальность audit, отсутствие дубликатов/частичных строк и корректный state_version.
4. [ ] Проверить rollback/commit failure matrix для SQLiteStore, включая повторный rollback, закрытие quarantined connection и отсутствие утечки lock.
5. [ ] Сверить все миграции 0.1.0 → 0.1.20 на чистой БД и на реальных промежуточных schema snapshots; после каждой миграции выполнять structural checks и foreign_key_check.

**Критерий P0:** воспроизводимые fault-injection/concurrency tests; никакого частичного принятия Canon; branch isolation; корректная recovery диагностика; полный Adapter CI и Visual E2E на exact HEAD.

#### P1 — Контракт, ветки и граф зависимостей
1. [ ] Провести сквозной аудит всех операций, меняющих записи Ledger/Canon/Candidate/Entity/Event, на branch_uid ACL, expected-version checks и транзакционные границы.
2. [ ] Проверить graph-impact preview и invalidation для chain/diamond/cycle, включая удаление, Swipe, edit, merge/cherry-pick и tombstone; документировать различие между dependency component и directional descendants.
3. [ ] Проверить source→target UID mapping при fork/cherry-pick для Entity/Event/accepted drafts и всех зависимых ссылок; добавить negative tests на неоднозначные соответствия.
4. [ ] Проверить idempotency и audit trail при повторе запросов после сетевого timeout и после частичного ответа клиенту.
5. [ ] Сверить OpenAPI/HTTP contracts, error codes, payload shape и UI handling для 400/404/409/422/500; не маскировать unavailable diagnostics как healthy.

**Критерий P1:** контрактные тесты на каждую публичную операцию, тесты межветочной изоляции и стабильные API/UI error states.

#### P1 — Feature Registry и интерфейс
1. [ ] Завершить классификацию всех зарегистрированных UI-модулей: required/core, integration, optional; зафиксировать зависимости и activation order.
2. [ ] Для каждого optional module проверить реальный teardown: listeners, timers, observers, subscriptions, async callbacks, DOM nodes. Если teardown не доказан — только restart-deferred disable.
3. [ ] Дополнить requiredElements preflight декларациями для модулей, где DOM-зависимости стабильны; проверить отсутствующий элемент и повторную активацию.
4. [ ] Проверить сохранённые module preferences на повреждённые/устаревшие данные, отсутствующие модули и изменившийся dependency graph.
5. [ ] Выполнить UI regression на узких окнах, Windows DPI scaling, keyboard-only и EN/RU/UK locale; устранить перекрытия/обрезание контролов, если они воспроизводятся на актуальном UI.

**Критерий:** ни один модуль не считается live-disableable без проверенного teardown; E2E подтверждает повторное включение без дублированных handlers.

#### P2 — Производительность и установка
1. [ ] На Windows 11 / Python 3.14.3 запустить serializer benchmark без optional codecs и с `orjson`/`msgspec`; записать CPU, версии пакетов, параметры и результаты в отдельный отчёт. CI smoke не является performance proof.
2. [ ] Профилировать реальные операции (Context Builder, context-pack assembly, SQL reads, API serialization, provider round-trip) через cProfile/tracemalloc; отдельно измерить DB/provider latency.
3. [ ] Установить, где реальный bottleneck: SQL/query count, repeated reads, context assembly, JSON, UI или provider. Не вводить cache/RapidFuzz/compression до измерения.
4. [ ] Исправить setuptools package discovery явно: определить packages/modules и включение runtime web assets; проверить wheel build, sdist, clean venv install, editable install и запуск из установленного пакета.
5. [ ] Согласовать `pyproject.toml` version/description с фактическими Core/Schema/Adapter версиями только после проверки release identity; не поднимать версию автоматически.
6. [ ] Только при ≥20% устойчивом улучшении измеренного hot path рассматривать изолированный API serializer. Canonical SHA-256 и существующий Ledger WAL JSON остаются неизменными.

**Критерий:** воспроизводимый Windows benchmark/profile report; корректные wheel/sdist/clean-install tests; никакого изменения hash/WAL compatibility.

#### P2 — Документация, экспорт и локальная интеграция
1. [ ] Провести единый аудит README, Help EN/RU/UK, API reference, module map, migration notes и troubleshooting на устаревшие названия/версии/эндпоинты.
2. [ ] Сверить Export Readiness с фактическими экспортёрами; проверить DOCX, PDF, EPUB/Markdown/HTML (если заявлены), Unicode, metadata, images, chapter ordering и round-trip. Не рекламировать неподдерживаемые форматы.
3. [ ] Проверить backup/restore на копии populated DB: backup integrity, FK, WAL checkpoint/sidecar handling, восстановление в чистую папку и версионная совместимость.
4. [ ] Выполнить локальные Windows smoke tests с KoboldCPP Standalone и KoboldCPP + SillyTavern, включая provider/model hot-swap, streaming/cancel, long context, retry и ошибки подключения.
5. [ ] Выполнить локальный LM Studio transport smoke test; сохранить только sanitized diagnostics без manuscript/prompts/secrets.

**Критерий:** документация соответствует коду; export/backup проверены реальными файлами; локальные интеграции помечены отдельно от CI.

### Рекомендуемый порядок выполнения
- **Pass 1 (следующий):** P0 WAL crash-recovery + SQLite failure matrix + concurrency tests. Сначала тестовые сценарии и наблюдаемые инварианты, затем минимальные исправления.
- **Pass 2:** P1 branch/contract/dependency graph audit, включая cherry-pick и invalidation.
- **Pass 3:** Feature Registry lifecycle + responsive/accessibility regression.
- **Pass 4:** Windows profiling/benchmark + packaging discovery.
- **Pass 5:** экспорт/backup, документация/help и локальные KoboldCPP/LM Studio smoke tests.

### Общие правила приёмки
- Не отмечать пункт DONE по одному unit test, если нужен интеграционный/E2E сценарий.
- Любой новый DB путь тестировать на чистой и мигрированной БД.
- Для branch-sensitive операций проверять минимум две ветки, включая отрицательный cross-branch сценарий.
- Для crash/concurrency сценариев проверять конечное состояние БД после повторного открытия, а не только возвращённый HTTP статус.
- Любое изменение API/UI сопровождается обновлением help/docs и локализаций.
- Каждый объединённый проход завершается полным релевантным CI, Visual E2E и фиксацией exact HEAD; локальные Windows/provider gates остаются явно незакрытыми до реального запуска.


## 2026-12-21 — Pass 1: initial WAL crash and concurrency regressions

- [x] Added child-process crash regression: an uncommitted WAL insert followed by abrupt process exit must leave no partial WAL row after reopen.
- [x] Added durable `prepared` WAL recovery regression: abrupt exit after the prepared record is persisted must be recovered to `rolled_back`; a second reopen must be idempotent.
- [x] Added two-independent-Adapter-connection optimistic branch-version race: both writers use the same expected version; exactly one update may commit and the other must conflict.
- [x] Wired the new test file into Adapter CI.
- [x] Exact-HEAD Adapter CI (push + PR) and Visual E2E completed successfully for `51d17c041d8a2a3c5a40f2df85cbe8842ae96edf`; all three workflow jobs succeeded. Local Windows execution remains a separate environment gate.
- [ ] Extend crash injection to every meaningful boundary in Ledger.commit (prepared/applied/verified/version bump/commit) after confirming which boundaries are independently durable under the current single SQLite transaction.
- [ ] Add a true concurrent Ledger commit and cherry-pick integration test using public Adapter APIs; the current race test validates the underlying cross-connection branch-version CAS, not full domain-level concurrent requests.
- [ ] Test recovery behavior when malformed or incomplete WAL payloads are encountered; require fail-closed diagnostics without silently marking healthy.


### Exact-HEAD verification — 2026-12-21

- [x] Adapter CI push run `50806057962` — success (job `156792045695`).
- [x] Adapter CI pull-request run `50806068242` — success (job `156792074056`).
- [x] Visual E2E pull-request run `50806068430` — success (job `156792074865`).
- [x] All three runs target branch HEAD `51d17c041d8a2a3c5a40f2df85cbe8842ae96edf`; no failed or cancelled job in these runs.
- [ ] Run the same focused crash-recovery test on the target Windows/Python 3.14.3 environment; hosted CI success does not replace this local platform gate.
- [ ] Continue with domain-level concurrent Ledger commit/cherry-pick tests and malformed WAL payload recovery; these remain open and are not covered by the current CAS-only race.


## 2026-12-21 — Malformed Ledger WAL payload handling

- [x] Exact-HEAD Pass 1 CI for the previous HEAD `51d17c041d8a2a3c5a40f2df85cbe8842ae96edf`: Adapter push `50806057962`, Adapter PR `50806068242`, Visual E2E `50806068430` all succeeded.
- [x] Hardened `_tx_payload()`: malformed JSON and non-object JSON payloads now raise a controlled `StorageError` instead of escaping as raw decode/attribute errors.
- [x] Startup recovery detects malformed `staged` / `pre_image` shapes and appends `needs_manual` without attempting an unsafe rollback.
- [x] Recovery diagnostics tolerate malformed/non-object payloads and report a bounded `malformed WAL payload` reason without exposing payload content.
- [x] Added regressions for invalid JSON, JSON arrays, and invalid pre-image type.
- [x] Updated README and Adapter Module Map with the fail-closed behavior.
- [x] The first Adapter CI on `31699b41a9129a0d581baed4df46e8f82931e425` exposed the `invalid-pre-image` fallback case (`rolled_back` instead of `needs_manual`); fixed in `98e2de8f5a3cb96d43a3aa4ed5e0a660d654883b`.
- [ ] Run the malformed-payload test on Windows / Python 3.14.3.
- [x] Exact-code-HEAD Visual E2E run `50809954883` succeeded on `98e2de8f5a3cb96d43a3aa4ed5e0a660d654883b`.


### Pass 1 recovery/concurrency exact-code verification — 2026-12-21

- [x] Adapter CI push run `50809944787` — success, job `156805194992`.
- [x] Adapter CI PR run `50809954897` — success, job `156805229710`.
- [x] Visual E2E PR run `50809954883` — success, job `156805452719`.
- [x] The crash-recovery test step passed in both Adapter jobs, including invalid JSON, JSON-array, malformed pre-image, durable prepared recovery, idempotent reopen, and abrupt process exit cases.
- [x] The public `Adapter.commit()` two-connection race passed: one commit, one `VersionConflict`, one Ledger row, one branch-version increment.
- [x] Full regression suite, compatibility checker and contract smoke passed in both Adapter jobs.
- [x] Responsive UI visual regression and provider catalog / VRAM-selection E2E passed.
- [ ] Windows / Python 3.14.3 local execution remains open; hosted Linux CI is not a Windows compatibility claim.
- [ ] Parallel Ledger cherry-pick concurrency remains open; it is distinct from the public Ledger commit race now covered.


## 2026-12-21 — Pass 1: concurrent Ledger cherry-pick race

- [x] Added a two-connection race test for the public `cherry_pick_ledger_record()` API using the same source and target expected versions.
- [x] Test asserts exactly one successful copy and one `VersionConflict`, one target Ledger row, one append-only audit row, and exactly one target `state_version` increment.
- [ ] Run Adapter CI on the exact code HEAD and inspect failures before marking this concurrency case verified.
- [ ] Run Windows / Python 3.14.3 locally; hosted CI does not validate the user's local platform.

## 2026-12-21 — SQLite failure matrix and Ledger WAL boundary verification

- [x] Added `test_begin_failure_releases_lock_and_can_be_retried`: failed `BEGIN IMMEDIATE` releases the transaction lock and a later transaction succeeds.
- [x] Added `test_explicit_rollback_failure_quarantines_and_releases_lock`: failed explicit rollback quarantines the connection, releases the lock, and rejects later query/begin operations.
- [x] Added `test_closed_store_rejects_all_database_operations_but_close_is_idempotent`: repeated close is safe and every database operation fails explicitly after close.
- [x] Rechecked failed-COMMIT + failed-ROLLBACK coverage: the uncertain connection is quarantined; successful rollback after failed commit remains reusable.
- [x] Added child-process crash injection after each Ledger WAL state (`prepared`, `applied`, `verified`, `committed`). Reopen assertions require no partial Ledger rows, no retained WAL rows, no crash-message side effect, and no branch-version increment.
- [x] Added two-independent-Adapter concurrent Ledger cherry-pick test: one winner, one VersionConflict, exactly one target record, one immutable audit row and one target version increment.
- [x] Adapter CI run `50822821199` on exact PR HEAD `6b69765a9c1254254335be38cb6ec7061686f77b` completed successfully. All workflow steps passed, including SQLite recovery, Ledger WAL crash/concurrency, full regression suite, Compatibility Checker and Contract Smoke.
- [x] Visual E2E run `50822821331` on the same exact HEAD completed successfully: responsive UI visual regression and provider catalog / VRAM-selection E2E both passed.
- [x] PR #3 rechecked at exact HEAD: open, unmerged, mergeable; main unchanged. No merge/rebase/reset/force-push.
- [x] SQLite failure-matrix and WAL-boundary slice is verified by exact-HEAD CI; no schema migration was required.

## Pass 2 — Branch / contract / dependency-graph audit (next implementation block)

- [x] Rechecked LifecycleMixin._invalidate_dependents(): recursive descendant traversal joins both endpoints to ledger, constrains every traversed child to the owning branch, uses UNION (not UNION ALL) to terminate cycles and deduplicate diamond paths, and returns the actual update count via same-connection SELECT changes().
- [x] Rechecked on_delete() and on_swipe_delete(): both route descendant invalidation through the shared helper and include descendant changes in the single branch state_version increment.
- [x] Rechecked Ledger cherry-pick test coverage: transitive undirected component, cycle, diamond, branch-crossing edge rejection, stable Entity/Event remapping, missing-reference fail-closed behavior, exact reuse vs conflict, idempotent retry, append-only audit, atomicity and concurrent version race are covered.
- [x] Defined and implemented the public dependency-edge mutation contract in Adapter 0.1.21: prerequisite/cause → dependent/effect; same-branch, lifecycle-active endpoints; mandatory expected branch version; atomic edge + append-only audit + one state_version increment; exact retry is a no-op. Cycles and self-edges remain permitted; free-text `ledger.links` is not auto-converted. Added schema migration 0.1.21 and regression coverage in `tests/test_record_dependency_ingestion.py`. Hosted/local test execution for this new commit is still pending.
- [ ] Add database-level same-branch/lifecycle INSERT guards and immutable edge UPDATE/DELETE guards only after repository-wide legacy-data scan and migration compatibility checks. Existing migration intentionally preserves legacy edges without rewriting or rejecting them.
- [x] Audited all dependency consumers in the current Adapter package and documented the direction/closure semantics: fork copies active same-branch edges; cherry-pick discovers an undirected connected component and fails closed on cross-branch/inactive records; lifecycle invalidation follows directed parent → child descendants; Analytics counts only direct active/assertion-active same-branch children. Context, Search and Recovery have no direct `record_deps` consumer. This means dependency edges are not currently enforced by those paths; do not claim a context-injection guarantee.
- [ ] Add a read-only dependency-impact preview for destructive lifecycle operations only if derived from the same canonical graph and version-bound; do not add a second graph store or enable physical purge.
- [ ] Audit schema/contract consistency across SCHEMA_VERSION, ADAPTER_RELEASE, pyproject.toml, worker shims, schema JSON, field registry, migration tests and docs. Resolve stale package version/description and package-discovery issue before release packaging.
- [ ] Keep local-only verification open: Windows 11 / Python 3.14.3, live KoboldCPP + Gemma 4 26B-A4B, LM Studio transport, prompt-budget/output quality, Word/LibreOffice and independent PDF/EPUB reader checks. Hosted CI does not satisfy these gates.


## 2026-12-21 — Pass 2: dependency consumer hardening

- [x] Repository-wide Adapter package scan confirms the current `record_deps` consumers are BranchMixin (fork snapshot/materialization/verification and cherry-pick closure/copy), LifecycleMixin (recursive descendant invalidation), and AnalyticsMixin (narrative-thread payoff count). No direct dependency-edge consumer was found in Ledger, Search, Writing, Context, or Canon Proposal modules.
- [x] Confirmed canonical edge columns and constraints from the shipped SQLite fixture: `parent_record_uid` and `child_record_uid` are foreign keys to Ledger records, with a composite primary key preventing duplicate directed edges. The table has no branch column and no database-level same-branch constraint; branch ownership must therefore be enforced by consumers/writers.
- [x] Fork snapshot captures only active Ledger records and only edges whose two endpoints are active and owned by the same source branch; materialization remaps both endpoint UIDs; read-back verifies copied edge count and child-branch ownership.
- [x] Cherry-pick discovers the complete undirected connected component, then fails closed if any endpoint is missing, belongs to another source branch, or is not active. It copies all component edges through the remapped target UIDs and validates idempotent retry mappings.
- [x] Lifecycle invalidation traverses directed parent-to-child descendants, joins both endpoints to Ledger, and constrains traversed children to the owning branch; cycle and diamond termination is provided by recursive `UNION`.
- [x] Fixed AnalyticsMixin payoff counting so only active, assertion-active child records in the same branch count as dependents. This prevents inactive/tombstoned or malformed cross-branch edges from falsely marking a narrative promise/thread/seed as paid off.
- [x] Added a regression covering an inactive same-branch dependent and a malformed cross-branch edge to a forked child record.
- [x] Adapter CI on latest code HEAD `fc679d4494486ac3bc1120e8bc73c5b70931a564` passed (run `50864104127`, 60/60), including current Adapter regression suite. The dependency analytics regression is included in that exact-head run.
- [ ] Add database-level same-branch edge guards in a versioned migration only after reviewing legacy DB compatibility and the migration test matrix. Keep cycles permitted unless the product contract explicitly forbids them; do not invent a self-edge prohibition.
- [~] Current Adapter package scan is complete; whole-repository scan across Runtime, legacy shims, SQL fixtures, tests and generated/import paths remains open. Do not describe this as a repository-wide audit yet.


## 2026-12-21 — Pass 2 verification and packaging metadata alignment

- [x] Adapter CI run `50829005425` completed successfully on exact code HEAD `0e3b01e21bbee70063d55581dcd00109c39e7746`: 59/59 workflow steps successful, including the dependency analytics regression, full regression suite, migration checks, Compatibility Checker 52/52 and Contract Smoke Check.
- [x] Reconciled package metadata with the actual runtime contract: `pyproject.toml` now declares PEP 440 version `0.1.20.0rc1`, matching runtime Adapter release `0.1.20.0-rc1` and SQLite Schema `0.1.20`.
- [x] Added explicit setuptools build backend and package discovery for the two intended Python packages only (`novelforge_adapter`, `novelforge_runtime`), avoiding flat-layout auto-discovery across unrelated repository directories.
- [x] Declared Runtime web assets as package data; editable source install remains the documented supported path for this repository checkout because the Adapter's canonical SQL bootstrap file is still repository-root located.
- [x] README installation/version text and Adapter module map corrected to current 0.1.20 release; preserved the historical 0.1.18 release note rather than overwriting it.
- [ ] Verify editable installation and wheel/sdist contents in CI on the new packaging HEAD. In particular, verify that an installed wheel has access to the canonical root SQL bootstrap and Runtime web assets before claiming standalone wheel support.
- [ ] Review PR mergeability after CI settles; no merge performed and `main` remains untouched.
- [ ] Continue Windows Python 3.14.3 editable-install/benchmark checks and live KoboldCPP/Gemma 4 26B-A4B + LM Studio behavioral checks.


## 2026-12-21 — UI, Canon, writing lifecycle and behavioral-runner regression pass

- [x] Corrected Canon Proposal fallback resolution to match normalized Ledger now_value (not a SHA-256 of the raw proposal dictionary); the lookup remains branch/type/field/event scoped and active-only.
- [x] Markdown export and manuscript compilation now omit chapters tombstoned in the current branch; explicit compilation of a tombstoned chapter is rejected by the branch-scoped ownership lookup.
- [x] Quick Idea capture now holds the SQLite store lock across validation, expected-version check, document creation and Candidate creation, preventing interleaving between its two nested transactions.
- [x] Declared continuity ordering now includes chapter_uid as a deterministic tie-breaker, matching Analytics chapter ordering.
- [x] orchestrate() now writes known-branch parser errors to quarantine only after the transaction begins and expected_version passes; stale calls do not mutate quarantine. Unknown-branch payloads retain their explicit quarantine path.
- [x] save_writing_outline() now verifies the exact expected_version + 1 branch-version delta before commit, relying on the existing writing_object_state version trigger rather than double-incrementing the branch.
- [x] Author Notes Audit excludes tombstoned chapters, their child-scene Author Notes/Scene Notes, and chapter/scene Candidates below those chapters.
- [x] Updated the actual SillyTavern worker path (sillytavern-server-plugin/worker.py) to import the current novelforge_adapter package rather than the removed legacy shim name.
- [x] Behavioral runner now excludes BLOCKED/ERROR/NOT_RUN executions from the prose-run contract gate; stable and balanced Gemma 4 profiles use repetition penalty 1.02.
- [x] Added regression tests for blocked-run verdict aggregation, Gemma profile values, tombstoned chapter export and Author Notes Audit exclusion.
- [x] Added settings dialog centering/backdrop/overflow guards, responsive sampler grid, vertically stacked Inspector warning callouts, and static Lore count badges.
- [x] Added specificity-safe 30px standard controls, 30px square icon controls and 24px compact chips/inline profile actions in both base and modern CSS layers.
- [x] Idle provider health now renders a neutral Offline · koboldcpp state; explicit failed provider probes continue to surface a failure state. An empty response remains neutral rather than being mislabeled as a transport error.
- [x] Full Adapter CI passed twice on current exact HEAD `64d708a9114cfc73fba62073260132dc97d55dd7` (`50845543368`, `50845562848`, 60/60 each); Visual E2E passed on the same HEAD (`50845562838`, 11/11). UI screenshot fixes are CI/E2E-verified for the covered viewports.
- [ ] Recheck sampler layout and exact 3-tier heights at narrow desktop/tablet widths, including settings profile actions and all icon controls.
- [ ] Verify stale-version quarantine regression and Quick Idea concurrent capture under two independent Adapter connections; the in-process store lock serializes operations sharing one SQLiteStore instance but is not a substitute for cross-process CAS coverage.
- [x] Inspected PR #3 after current-head CI: open, unmerged, mergeable=true. No merge or direct `main` write was performed in this pass; do not infer that the remote `main` ref is unchanged without a fresh comparison.

## 2026-12-21 — Runtime startup, provider/preset cache and UI API consistency pass

- [x] Fixed `serve` auto-detect startup ordering: `diagnostics` is initialized from the initial client immediately after `make_client()`, before an alternate provider can be constructed.
- [x] Removed the unused `code_flowable()` helper from PDF export; active code-block rendering remains unchanged.
- [x] Runtime provider hot-swap now resolves providers through `runtime.providers_path`, including custom `--providers` files.
- [x] Preset catalog cache now tracks file mtime and reloads when the catalog is edited or replaced; added a regression test.
- [x] Added a hot-swap regression test asserting the configured custom providers path is passed to the provider loader.
- [x] AutumnNote initial theme now treats `paper` and `sepia` as light, with other themes dark; replaced the identified undefined CSS variables.
- [x] Chronology now reads `timeline.scenes`, populates the chapter selector from `state.hierarchyCache.chapters`, selects the active Chapter target and refreshes options before checks.
- [x] Token usage reads `prompt_tokens` / `completion_tokens` with legacy fallbacks and renders an em dash for null cache-hit rate.
- [x] Canon branch lookups tolerate missing or malformed `branches` arrays; provider badge now receives the actual boolean health result.
- [x] Export readiness reads scene/chapter accepted-draft fields and `stats.totals.gap_scenes` with backward-compatible fallbacks.
- [x] Highlights status includes Style Radar state; DOM text assignment no longer double-escapes cliché terms.
- [x] Lore audit suppresses ordinary sentence-initial single-word candidates while retaining multi-word proper-name phrases; Story Bible Markdown writes raw text instead of HTML entities.
- [x] Relationship matrix and Scene Split/Merge status no longer double-escape text; Semantic Search uses `source_kind`; Genre Mixer supports both `output_lang_*` and legacy `lang_*` IDs.
- [x] Tension Curve points now use native SVG `<title>` children for tooltips.
- [x] Full Adapter CI passed on final HEAD `b17048f0aec7d1c8460e1453fe5f11e83be5bdab` (60/60 steps), including the new custom-provider-path and catalog-mtime regression tests.
- [x] UI visual E2E passed on the same final HEAD (`50845182984`); standalone UI JavaScript syntax and i18n locale checks passed.
- [x] PR #3 remains open and unmerged after current-head CI. No merge performed. Remote `main` SHA comparison is still a separate verification gate.
- [x] Reused existing localized chronology labels for the chapter selector, avoiding new locale keys and preserving cross-locale key parity.
- [x] Updated the existing AutumnNote theme assertion to reflect the corrected dark-theme initialization; the first CI failure was a stale test expectation, not a runtime syntax failure.
- [x] Re-ran locale coverage after removing unnecessary new keys; locale parity passed on final HEAD.

## 2026-12-21 — Atomic Quick Idea, control sizing, behavioral repetition penalty

- [x] Refactored `FreeformMixin.capture_quick_idea()` to one `BEGIN IMMEDIATE` / commit transaction. It checks the expected branch version inside the transaction, inserts document + branch-local state + Candidate + both audit rows atomically, and advances `branches.state_version` once using compare-and-swap. No nested calls to `create_freeform_document()` or `create_freeform_draft()` remain.
- [x] Added/updated the two-independent-Adapter-connection concurrency test. The winning capture must create one Candidate; the stale capture must raise `VersionConflict`; state_version advances by exactly one, not two.
- [x] Moved final 30px form-control sizing to `novelforge_runtime/web/modern-layer.css`: buttons/menu/provider/tab controls remain centered inline-flex; text inputs and selects are block, full-width, 30px controls with 10px horizontal padding; widths become auto in row/toolbar/header/workspace/revision control groups.
- [x] Removed the duplicated final sizing block from `novelforge_runtime/web/style.css`; base component styling and unrelated layout rules remain there.
- [x] Added `repetition_penalty` alongside KoboldCPP's `rep_pen` in `run_behavioral_tests.py::call_kobold()`; added a mocked transport test asserting both keys carry 1.02.
- [x] Adapter CI run `50864104127` completed successfully on exact HEAD `fc679d4494486ac3bc1120e8bc73c5b70931a564` (60/60 steps); includes the atomic Quick Idea concurrency and behavioral transport regression tests.
- [x] UI Visual E2E run `50864104082` completed successfully on the same exact HEAD `fc679d4494486ac3bc1120e8bc73c5b70931a564` (11/11 steps).
- [x] The three-change block is CI/E2E verified. This does not replace local Windows/Python 3.14.3 and live KoboldCPP/Gemma 4 smoke checks.

## 2026-12-21 — KoboldCPP 1.126.2 compatibility and password-auth audit

- [x] Rechecked upstream KoboldCPP releases: latest stable is 1.126.2 (2026-12-06), not 1.126. Noted Qwen4/Ergo model support, autoswap race fix, vision drafting, Ollama `/api/chat` structured outputs/options, OpenAI-compatible `developer` role, 512K launcher context ceiling and Kobold Lite backup/restore updates.
- [x] Confirmed existing Runtime already preserves message roles, supports Chat Completions, SSE streaming, cancellation with per-request `genkey`, native KoboldCPP sampling fields, `/api/extra/version`, `/api/extra/true_max_context_length`, model listing and bounded capability reporting. No new protocol or 1.126-specific endpoint is required for the existing writing workflow.
- [x] Found an auth propagation defect: provider configuration resolved `api_key_env`, but the KoboldCPP factory discarded the key/headers; version/context probes also omitted auth. This breaks KoboldCPP 1.125.1+ `--password` protected endpoints.
- [x] Extended `KoboldCPPClient` to accept API key and extra headers; `create_provider()` now forwards them. Bearer auth/custom headers are applied to generation, abort, version and true-context requests; unauthenticated defaults remain unchanged.
- [x] Added provider-factory, version/context auth and abort auth regression assertions in `tests/test_provider_runtime.py`.
- [x] Updated `docs/MODEL_PROVIDERS.md` with 1.126.2 notes and the password configuration contract.
- [ ] Verify exact-head Adapter CI and UI Visual E2E after these code changes.
- [ ] Run local Windows Python 3.14.3 live smoke with KoboldCPP 1.126.2 + Gemma 4 26B-A4B: authenticated and unauthenticated modes, `/v1/models`, `/api/extra/version`, true context, non-stream and SSE generation, cancellation, hot swap and behavioral gate. CI mocks do not replace this.

### Password-protected behavioral runner follow-up

- [x] `run_behavioral_tests.py::call_kobold()` now reads `KOBOLDCPP_API_KEY` (fallback `NOVELFORGE_API_KEY`) and sends Bearer auth without exposing the token in reports.
- [x] Added a mocked regression for the password-protected behavioral-runner request.
- [x] Updated the live behavioral gate instructions; keep the secret in the shell environment, not command arguments or committed config.
- [ ] Re-run exact-head Adapter CI after this follow-up.


## 2026-12-21 — LM Studio 0.4.32 compatibility audit

- [x] Checked official LM Studio changelog through 2026-12-21: latest stable is 0.4.32 Build 3 (2026-12-19). Relevant updates: model-provided GGUF sampling defaults, DeepSeek V4.1 reasoning/tool-call parsing, NemoChonk template recognition, HF download recovery, LM Link resilience; 0.4.31 fixed model-defined reasoning settings being overridden by engine defaults; 0.4.30 improved Qwen4 GGUF defaults and reasoning-off.
- [x] Confirmed existing LM Studio provider uses the supported OpenAI-compatible Chat Completions endpoint at `/v1/chat/completions`; no migration to stateful `/api/v1/chat` is required. Existing model listing, streaming, cancellation and optional Bearer auth remain applicable.
- [x] Identified a sampling-default conflict: generic NovelForge profiles can override LM Studio 0.4.32 model-provided sampler values and reasoning settings when sent on every request.
- [x] Added opt-in provider setting `sampling_mode`: `profile` (backward-compatible default) or `model_defaults`. In model-default mode, omit sampler/reasoning overrides while preserving `max_tokens`, `stop` and `seed`.
- [x] Set shipped `lmstudio` example provider to `sampling_mode: model_defaults`; documented how to opt back into profile-driven sampling.
- [x] Added tests for model-default payload filtering and invalid mode rejection.
- [ ] Verify exact-head Adapter CI; perform live Windows smoke on LM Studio 0.4.32 with Gemma 4 GGUF and a reasoning/tool-call model.
- [ ] Live check LM Studio Require Authentication with `LMSTUDIO_API_KEY`, loaded-model listing, stream/non-stream, cancellation, context reporting, and Hot Swap between two loaded models.


## 2026-12-21 — Provider sampling precedence hardening

- [x] Confirmed the previous LM Studio `model_defaults` mode suppresses generic profile sampler/reasoning values but had no narrow way to express a deliberate exception; a global switch was too coarse for model-specific tuning.
- [x] Added optional provider-level `sampling_overrides` as the highest-precedence explicit layer. Precedence is: profile values (when `sampling_mode=profile`) → model/server defaults (when `sampling_mode=model_defaults`) → explicit provider overrides. The existing `max_tokens`, `stop` and `seed` profile controls remain available in model-default mode.
- [x] Added strict allowlist/type validation, finite-number checks, supported reasoning-effort validation and native-field gating. Provider-native overrides such as `top_k`/`min_p` require `native_parameters: true`; unknown or incompatible keys fail closed. Explicit `reasoning_effort` is accepted as an intentional OpenAI-compatible override and is emitted only when explicitly configured.
- [x] Wired the override layer through both OpenAI-compatible and KoboldCPP clients without changing legacy defaults.
- [x] Added regression coverage for selective overrides in LM Studio model-default mode, KoboldCPP native override precedence, invalid keys, transport-incompatible native fields, wrong types, non-finite values and unsupported reasoning values.
- [x] Corrected the LM Studio upstream compatibility note's escaped newline formatting in `docs/MODEL_PROVIDERS.md`.
- [ ] Verify Adapter CI on the exact code/test HEAD and inspect any compatibility failures before marking this block complete.
- [ ] Live Windows verification remains required: LM Studio 0.4.32 with GGUF model defaults, explicit per-provider overrides, tool/reasoning model, auth, SSE and cancellation; KoboldCPP 1.126.2 native profile behavior.


## 2026-12-21 — Provider Capability Layer, Stage 1

- [x] Added a versioned, read-only capability snapshot with three separate evidence layers: Runtime client implementation, server/API evidence, and model-specific behavior.
- [x] Standardized feature states as `supported`, `unsupported`, and `unknown`; lack of an optional probe is not treated as a negative capability.
- [x] Added `fetch_provider_capabilities()` and `GET /api/providers/capabilities?provider_id=...`; no generation prompt is sent by the capability probe.
- [x] Added native KoboldCPP evidence mapping for vision, audio, transcription, TTS, embeddings, image generation, web search and MCP; exposed observed context separately from configured limits.
- [x] Added optional boolean provider-config capability declarations with strict allowlist/type validation and explicit `provider_config` provenance. Model-level capability remains unknown unless separately verified.
- [x] Kept provider endpoint URLs, API keys, raw health error text and other secrets out of the capability snapshot.
- [x] Added tests for native evidence, explicit config declarations, unavailable probes, unknown states, invalid declarations and the HTTP endpoint.
- [x] Documented capability semantics and LM Studio's documented tool/structured-output API declarations in the example provider config.
- [x] Adapter CI and Visual E2E passed on exact code/test HEAD `d7ca610668e29afe299d459d838e7b97b6ad9214`: Adapter push run `50903446794` and PR run `50903456464` both completed successfully (60/60 steps); Visual E2E run `50903456520` completed successfully (11/11 steps). An earlier intermediate run failed only because the missing-query HTTP 400 test did not catch `urllib.error.HTTPError`; corrected the test and reran the final exact-head workflows successfully.
- [x] Stage 2: explicit POST /api/providers/capabilities/probe for configured-model tool-call and strict JSON-schema probes. Requires confirm=true; no startup/health generation, no tool execution, bounded non-streaming requests, exact model identity, server version when available and UTC timestamp. Reports are transient plus sanitized diagnostics (no second DB); malformed output is unsupported and transport errors remain unknown. Adapter CI run 50918975468 passed (60/60) and Visual E2E run 50918975378 passed (11/11) on exact Stage 2 HEAD 8f19a53e274789905a18d6d0f8d39f87a72231cb.
- [x] Stage 3 implementation: endpoint fingerprint excludes credentials/query; Runtime accepts reports only for the exact active provider/model/endpoint (including custom KoboldCPP provider ids), checks native server-version drift before generation, and clears stale reports/transport gates on Hot Swap or version change. GET snapshots merge only matching reports. Settings UI displays layered client/server/model evidence, exposes explicit-confirmation probes, refreshes after provider/model changes, labels Direct connections unprobed, and is localized across all eight shipped locales; built-in Help documents the workflow. Tool/function fields and structured-output fields are forwarded only for exact-model verified support; unknown/unsupported are omitted. Added fingerprint, request-filter, LM Studio model-default, Runtime invalidation, API merge and custom-provider tests. Initial implementation passed run `50924485051` (60/60); exact branch-head verification is recorded below.
- [ ] Live Windows verification remains required for LM Studio 0.4.32 and KoboldCPP 1.126.2; hosted tests do not verify local server/model behavior.


## 2026-12-22 — Capability Layer exact-HEAD verification and Plan 2 reconciliation

- [x] Re-read the live PR #3 and branch ref. PR #3 is open, unmerged, targets `main`, and its head is `878700cf50fd21dcef94cbeed58cd98465cd270b`.
- [x] Re-read `main` independently: SHA remains `42c5becb9be1e4852f6838fe0cc0bc5f0b910fc1`. No merge, rebase, reset, force-push or direct main write was performed in this pass.
- [x] Corrected the stale top-of-file snapshot: the prior `7e2ff951...` value was behind the actual PR head.
- [x] Exact-HEAD Adapter CI run `50924928488` succeeded. All 60 steps passed, including editable package installation/release metadata, optional serializer codecs, benchmark smoke, launcher checks, verified SQLite backup/restore, provider-neutral Runtime/KoboldCPP compatibility, real-socket SSE/cancellation, Markdown sanitizer/Playwright, Help localization, all migrations, full regression, Compatibility Checker and Contract Smoke.
- [x] Exact-HEAD Visual E2E run `50924928417` succeeded. All 11 steps passed, including responsive UI visual regression, provider catalog/VRAM-selection E2E and screenshot/geometry artifact upload.
- [x] Capability Layer Stage 3 is therefore CI/E2E verified on the current PR HEAD; the earlier pending statuses for runs `50924693944` / `50924693975` are superseded. The latter Visual E2E run was cancelled; it is not the final verification.
- [x] Verified that the CI workflow includes editable installation and serializer benchmark smoke. This closes the previous basic packaging/CI smoke gap only; it does not prove standalone wheel operation or performance gains on Windows.
- [ ] Pass 2 dependency graph remains partially open: complete whole-repository legacy-data scan; review migration compatibility before adding database-level same-branch/lifecycle edge guards; implement read-only version-bound impact preview. The public edge-ingestion contract is implemented in Adapter 0.1.21. Do not add a second graph store or physical purge.
- [ ] Complete repository-wide dependency scan across Runtime, legacy shims, SQL fixtures, tests and generated/import paths; the existing Adapter package audit is not a whole-repository audit.
- [ ] Finish schema/contract cross-check across SCHEMA_VERSION, ADAPTER_RELEASE, pyproject, worker shims, schema JSON, field registry, migrations and docs; retain the current editable-install contract and do not claim standalone wheel support until root SQL bootstrap packaging is resolved.
- [ ] Finish the remaining P0/P1 tests: stale-version quarantine and two-independent-connection Quick Idea capture; public API/domain-level Ledger commit and cherry-pick races are now covered by the later SQLite/WAL test block, but Windows execution remains separate.
- [ ] Complete UI/Feature Registry lifecycle audit, remaining responsive/DPI/keyboard/modal scenarios and viewport-specific sampler checks.
- [ ] Local-only gates remain open: Windows 11 / Python 3.14.3, KoboldCPP 1.126.2 + Gemma 4 26B-A4B (auth/no-auth, model/context probes, generation, SSE/cancel, hot swap), LM Studio 0.4.32 (model defaults, overrides, auth, tool/reasoning model, SSE/cancel), populated-project output quality/prompt budget, Word/LibreOffice and independent PDF/EPUB reader checks. Hosted CI cannot execute the user's local model environment.
- [ ] Refresh PR mergeability after subsequent branch changes; PR remains unmerged by design.

### Corrected next execution order

1. **Pass 2A:** define and test canonical `record_deps` ingestion semantics, complete whole-repository consumer scan, then decide whether same-branch DB guards can be introduced without breaking legacy snapshots.
2. **Pass 2B:** finish cross-module branch ACL / expected-version / HTTP contract audit (400/404/409/422/500), idempotent retry and impact-preview safety.
3. **Pass 3:** Feature Registry teardown/preflight/preferences and responsive/accessibility UI regression.
4. **Pass 4:** Windows 11 / Python 3.14.3 profiling, serializer benchmark, editable install and package-content validation.
5. **Pass 5:** export/backup reader checks, documentation/help reconciliation and live KoboldCPP / SillyTavern / LM Studio smoke tests.

The exact-HEAD hosted CI gate is green. Local Windows/provider gates and the listed unfinished audit items must remain unchecked until their specific evidence exists.


## 2026-12-22 — Pass 2A: canonical dependency-edge ingestion contract

- [x] Added Adapter 0.1.21 public method `add_record_dependency()`. The directed meaning is prerequisite/cause (parent) → dependent/effect (child); the method does not reinterpret free-text `ledger.links`.
- [x] The writer requires `expected_version`, opens `BEGIN IMMEDIATE`, verifies branch existence/version and both endpoint ownership/lifecycle, then inserts edge + append-only audit row + exact branch version increment in one transaction.
- [x] Exact duplicate retry returns `noop` without another audit row or version increment. Edge mutation is append-only through this public API; no update/delete method was introduced.
- [x] Explicitly retained cycle and self-edge permissiveness. Existing graph traversals use cycle-safe recursive `UNION`; no product-level prohibition was established.
- [x] Added schema 0.1.21 migration and fresh-install SQL for `record_dep_audit`, including immutable audit triggers and branch/time index. The migration preserves existing `record_deps` rows unchanged.
- [x] Aligned Adapter release, schema version, pyproject version, compatibility shim, README and migration-test expectations to 0.1.21. Historical 0.1.20 cherry-pick release notes remain historical.
- [x] Added `tests/test_record_dependency_ingestion.py` for branch isolation, missing/inactive endpoints, stale versions, idempotent retries, audit immutability, cycle/self-edge policy and independent-connection concurrency.
- [ ] Run migration + new dependency tests, full regression, compatibility checker and Visual E2E on the exact implementation HEAD. No hosted run for the implementation HEAD is claimed yet.
- [ ] Add DB-level same-branch/lifecycle edge guards only after the whole-repository legacy-data scan and fail-closed migration matrix are complete.
- [ ] Add a read-only, version-bound dependency-impact preview after the canonical mutation path is verified.


## 2026-12-22 — CI reconciliation after Adapter 0.1.21

- [x] CI release metadata assertion updated from 0.1.20 to 0.1.21 in `.github/workflows/adapter-tests.yml`; the workflow now compiles and executes `tests/test_record_dependency_ingestion.py`.
- [x] Updated the Agent Report migration tests and Behavioral Runner release assertion to expect the current Adapter 0.1.21 release. The prior 0.1.20 expectations caused early CI failures and were corrected; do not count those superseded failures as current code failures.
- [x] Adapter CI has passed release metadata installation, serializer benchmark smoke, module compilation, Agent Report persistence, Canon Proposal, provider-neutral Runtime/KoboldCPP, Agent Roles, provider transport, SSE/cancellation, backup/restore, Runtime profiles, Markdown safety/E2E and Help localization on the latest in-progress run.
- [ ] Exact-HEAD Adapter CI completion, including the new schema migration and dependency-ingestion tests, full regression, Compatibility Checker and Contract Smoke Check, is still pending.
- [ ] Exact-HEAD Visual E2E completion is still pending.

- [x] Дополнительно исправлены четыре устаревших schema-version assertions в SillyTavern worker tests; соответствующий exact-code CI run `50933743759` поставлен в очередь.


## 2026-12-22 — Pass 2B: Runtime dependency-ingestion endpoint

- [x] Added loopback Runtime route `POST /api/ledger/dependencies` over the canonical Adapter `add_record_dependency()` method; no duplicate graph persistence or HTTP-side endpoint validation was introduced.
- [x] Required `branch_uid`, `parent_record_uid`, `child_record_uid` and non-negative integer `expected_version`; optional audit reason defaults to `authoring dependency`, must be non-empty and is capped at 1000 characters.
- [x] Route returns HTTP 201 for a newly committed edge and HTTP 200 for an idempotent no-op, including the current branch state version. Existing centralized error mapping gives malformed payloads 400, stale versions 409 and Adapter domain/storage rejections 422; unexpected faults remain sanitized 500.
- [x] Added HTTP regression tests for commit, no-op, stale version, cross-branch/domain rejection and malformed requests. Adapter-level tests remain responsible for real SQLite transaction, endpoint ownership/lifecycle and concurrency semantics.
- [x] Updated README and `docs/ADAPTER_MODULE_MAP.md` with the HTTP contract.
- [ ] Verify the route and tests on the exact code/test HEAD `20c1545c1cd13217ce15d42b57ddb10a1c3b20a3`; Adapter CI run `50934569812` is still in progress at the time of this update.
- [ ] Add read-only, version-bound dependency impact preview; it must report its source `state_version`, be non-mutating, and require refresh rather than applying stale previews.
- [ ] Finish whole-repository legacy-data/consumer scan before considering DB-level same-branch/lifecycle triggers. Existing `record_deps` rows must remain readable and preserved; do not reinterpret `ledger.links`.
- [ ] Do not mark Pass 2 complete until exact-HEAD migration, dependency ingestion, HTTP route, full regression, compatibility checker and contract smoke all pass.


## 2026-12-22 — Pass 2C: version-bound Dependency Impact Preview and source audit

- [x] Added `Adapter.preview_record_dependency_impact(branch_uid, record_uid, expected_version, limit=100)` as a read-only operation. It returns the active same-branch prerequisite closure and affected-dependent closure; the selected record is excluded from both lists.
- [x] Recursive CTEs use `UNION` over UID only, so cycles and self-edges terminate. Both parent and child endpoints are checked against the requested branch and active lifecycle at every recursive step.
- [x] Added a version fence: verify the supplied version before reading and again after both closures. A concurrent branch mutation causes `VersionConflict`; the method never writes graph rows, audit rows or state versions.
- [x] Added bounded results (1–500 per direction) and explicit truncation flags.
- [x] Added Runtime `GET /api/ledger/dependencies/impact` requiring `branch_uid`, `record_uid` and `expected_version`; validates optional `limit` and returns the read-only preview only. No UI mutation or apply endpoint is attached to the preview.
- [x] Added Adapter regressions for prerequisite/dependent directions, cycle termination, target exclusion, stale version, branch isolation and inactive target; added HTTP regressions for success, stale version and malformed bounds.
- [x] Python/SQL source audit completed across all 155 tracked `.py`/`.sql` files at the audit ref. Direct consumers are confined to Adapter `branches.py` (snapshot/fork/cherry-pick component copy), `lifecycle.py` (recursive descendant invalidation), `analytics.py` (dependency counts), `ledger.py` (canonical writer/preview and separate `links` metadata persistence), `schema.py` and root SQL schema. Other direct references are compatibility/schema checks and tests/fixtures, notably `test_novelforge_complete.py`, `test_adapter_016_branch_manager.py`, `test_analytics.py`, `test_phase6_cherry_pick.py`, and `test_record_dependency_ingestion.py`.
- [x] Confirmed the legacy `record_deps` table has no branch column; ownership is derived by joining both endpoint records to `ledger`. Existing branch snapshot/fork/cherry-pick and lifecycle tests intentionally exercise legacy edge data, including cross-branch malformed fixtures. This supports keeping DB-level same-branch/lifecycle triggers deferred until the full fixture/import matrix is reviewed.
- [x] Confirmed `ledger.links` is still persisted as independent free-text metadata in the Ledger upsert path; it is not used as a substitute for `record_deps` and is not auto-converted.
- [x] Extended the source audit to all 155 tracked Python/SQL files and 111 tracked non-vendored JS/JSON/Markdown files (vendored assets, locale bundles and generated data excluded); no frontend/MCP/SillyTavern module directly queries SQLite or writes `record_deps`. The later `continuity.js` UI uses only the dedicated read-only Runtime endpoint. See `docs/RECORD_DEPENDENCY_GRAPH_AUDIT_2026-12-21.md` for the inventory and exclusions.
- [ ] Verify the latest Adapter method, CTEs, HTTP route and tests on exact code/test HEAD `7fdaadc2596a2c6db6516c47d69e8950cef6d82a`; runs `50935635023` / `50935624554` are pending/in progress at the time of this entry. The earlier CI failure on `7556673` was a test fake import defect, not an Adapter runtime failure.
- [x] Added a localized Ledger Dependency Graph preview to the Checks panel after the Adapter/API gate passed on code/test HEAD `7143f21`. The UI fetches the current branch version, calls the dedicated read-only endpoint, checks navigation context, escapes Ledger text, and labels the result as `record_deps`-only. The existing continuity `/api/impact` panel remains separate.
- [x] Verified the final required-UID localization/i18n assertion, standalone HTTP API tests, full regression, Compatibility Checker and Contract Smoke on exact code/test HEAD `becfd562ac98c2d5b2bf2a2bb92fa7461957c2d3`; Adapter CI run `50937677829` passed all 61 steps.
- [ ] Visual E2E on current docs/plan HEAD `11366aa1a8edb0dab5b307660219d1274936b385` is still running (run `50937773409`); docs-only HEAD Adapter CI `50937773732` is also running.
- [ ] Keep DB-level edge guards deferred until the non-Python source audit and full legacy import/fork/snapshot migration matrix are complete.


### 2026-12-22 source audit reconciliation
- [x] Extended the previous Python/SQL scan to all 111 tracked non-vendored JavaScript/JSON/Markdown files. The only non-Adapter hits are schema/table-name documentation and historical audit/plan text; no frontend or SillyTavern code directly reads or writes the graph.
- [x] Updated `docs/RECORD_DEPENDENCY_GRAPH_AUDIT_2026-12-21.md` with the source inventory, exact reader/writer paths, preview contract and explicit exclusions.
- [x] Added a separate backend `preview_cross_domain_impact()` and `GET /api/impact/cross-domain`, combining the existing `record_deps` closure with explicit Ledger → Entity/Event references, exact Event actor resolution, same-branch INIT card references, and related Ledger records. It reports ambiguous/unresolved actors and cross-branch/inactive/unknown references without guessing. `ledger.links` remains excluded. Localized Checks UI, eight-locale strings and Help copy have now been added; exact-head Adapter/Visual CI is pending.

 
### 2026-12-22 — Checks panel Dependency Preview UI
- [x] Added a separate Ledger Dependency Graph disclosure in the Checks panel. It accepts an active Ledger record UID and previews upstream prerequisites and downstream affected dependents.
- [x] The UI first fetches `/api/state/version`, then passes that exact `expected_version` to the read-only preview endpoint. A race is rejected by the Adapter version fence; stale branch/target navigation responses are discarded.
- [x] All Ledger text is escaped before rendering. Output displays the source state version, both directions, empty states and per-direction truncation notices. No mutation, apply or model call is attached.
- [x] Added translations and built-in Help copy in all eight shipped locales (en, ru, uk, de, fr, ja, ko, zh); README, Adapter Module Map and dependency audit documentation updated.
- [x] Added UI static/i18n contract assertions in `tests/test_authoring_ui_js.py`.
- [ ] Exact-head UI syntax/i18n, standalone API tests, full regression, Compatibility Checker, Contract Smoke and Visual E2E still need to pass on the new UI code/test HEAD.


## 2026-12-22 — Pass 2D: Cross-domain Impact Graph (backend implementation; exact-head CI pending)

- [x] Added `Adapter.preview_cross_domain_impact(branch_uid, record_uid, expected_version, limit=100)` as a read-only projection over the existing SQLite sources; no new table, migration, or second graph store.
- [x] Kept the existing directed `record_deps` prerequisite/dependent closure as a separately labelled layer.
- [x] Added explicit Ledger → Entity (`entity_uid`) and Ledger → Event (`ref_event_uid`) references, same-branch related Ledger records, and matching active INIT cards.
- [x] Added Event actor resolution using exact entity UID or exact normalized name only. Ambiguous, unresolved, invalid and malformed actor payloads are reported; no fuzzy/name-substring inference is used.
- [x] Cross-branch, unknown and inactive Entity/Event references are surfaced as stale/unknown diagnostics and are never traversed into another branch.
- [x] Added an additional indirect path from target Event → uniquely resolved actor Entity → active Ledger records. Direct and indirect records are deduplicated and bounded.
- [x] Added `GET /api/impact/cross-domain` with required branch/record/version, bounded `limit` (1–500), and the same optimistic before/after `state_version` fence. The route is read-only; no apply or mutation path exists.
- [x] Added Adapter regressions for explicit Entity/Event/INIT links, exact actor resolution, ambiguous/unresolved actors, cross-branch reference diagnostics, stale versions and non-mutation.
- [ ] Exact-head Adapter CI `50947427464` and Visual E2E `50947427514` both passed on docs/code head `2e4ef59`; the follow-up target-input/truncation refinement at `6cd6721` is awaiting its own exact-head run; do not mark verified until both complete and failures (if any) are reconciled.
- [x] Added localized Checks UI disclosure, reusing the existing dependency preview input and version-fetch pattern; all server fields are escaped and stale navigation responses are discarded. The panel shows Entity/Event/INIT nodes, direct/indirect records, dependency counts, actor-resolution states and stale/unknown references.
- [x] Added standalone HTTP route tests for success, missing/invalid params, stale version and read-only behavior. [ ] Populated Playwright interaction coverage for the new panel remains open.
- [x] Updated Help copy in all eight locales and `docs/ADAPTER_MODULE_MAP.md` with the cross-domain preview contract.
- [ ] Keep database-level same-branch/lifecycle triggers deferred until legacy fixtures/import/fork/snapshot migration matrix is complete. Keep `ledger.links` as metadata and never infer graph edges from it.


### 2026-12-22 — Pass 2D UI, route tests and Help localization
- [x] Added the cross-domain preview accordion to Checks, reusing the existing Ledger record UID input. The request obtains the current branch version, calls the new read-only endpoint and drops results if branch/target navigation changes.
- [x] Escaped all server-derived Entity, Event, INIT, Ledger, actor and stale-reference values before rendering.
- [x] Added eight-locale UI strings and updated the Checks Help copy in EN/RU/UK/DE/FR/JA/KO/ZH.
- [x] Added static UI contract assertions and standalone HTTP route regressions. The first CI run caught an obsolete exact accordion-count assertion; it was updated from three to four and strengthened to require the new output and route contract.
- [ ] Exact-head Adapter CI and Visual E2E on code/test HEAD `5ff2cfcdeb9f9029bd4c0b9d39d0495488c91a0b` are running; no PASS is claimed until completion.
- [ ] Add a populated Playwright interaction test for the cross-domain panel; current Visual workflow still runs existing responsive/provider scenarios.


### 2026-12-22 — Pass 2D UI refinement
- [x] Gave the cross-domain panel its own Ledger record UID input; users no longer need to open the separate record-dependency accordion to enter a target.
- [x] Displayed prerequisite and affected-dependent record lists, not only counts.
- [x] Added explicit truncation notice for bounded graph results and included actor-resolution truncation in the API response.
- [x] Added localized truncation copy in all eight locales.
- [x] Exact-head Adapter CI `50947427464` and Visual E2E `50947427514` passed on `2e4ef59` before this small UI/API refinement. New exact-head runs on `6cd6721` are pending; do not transfer the earlier PASS to the later HEAD.


### 2026-12-22 — Pass 2D exact-head verification
- [x] Populated cross-domain UI Playwright test passed in Visual E2E run `50948543012` on code HEAD `693eb4e`.
- [x] Adapter CI run `50948542928` passed on the same code HEAD: compile, UI syntax/i18n, standalone HTTP/API route tests, focused Ledger dependency ingestion tests, full regression suite, Compatibility Checker and Contract Smoke all succeeded.
- [x] Visual E2E run `50948543012` passed on the same code HEAD, including responsive geometry, populated cross-domain preview and provider/VRAM UI suite.
- [x] Replaced per-actor Entity/Ledger/INIT SQL lookups with bounded batch queries (chunks of 400) while preserving exact UID/name matching, ambiguous/unresolved reporting, branch scoping and output caps.
- [x] Added a populated 40-actor regression that asserts all actors resolve, all indirect Ledger records are returned and SQL query count remains bounded (threshold 18).
- [ ] Exact-head Adapter CI and Visual E2E for the batched graph-query optimization are pending; mark verified only after both workflows complete successfully.
- [ ] Local Windows + LM Studio/KoboldCPP smoke tests remain a separate environment gate; no local provider test is claimed by GitHub CI.


## 2026-12-22 — Cross-domain graph SQLite audit and hardening

- [x] Audited every SELECT path in `preview_cross_domain_impact()`, including the nested `preview_record_dependency_impact()` CTE reads.
- [x] Added a single read-only SQLite snapshot around the complete preview. `SQLiteStore.begin_read_only()` uses deferred `BEGIN`, enables `PRAGMA query_only`, holds the connection lock until commit/rollback, and reliably restores query mode.
- [x] Kept the optimistic `state_version` fence inside the snapshot. In WAL mode, a concurrent commit after the first SELECT is intentionally invisible to the current consistent snapshot; a later preview sees the newer version.
- [x] Added Adapter schema migration 0.1.22 with composite indexes for branch-scoped Entity name matching, active Ledger-by-Entity/Event, active INIT-by-entity and reverse dependency traversal.
- [x] Replaced hard-coded IN chunk assumptions with sizes derived from the active SQLite host-variable limit, including fixed parameters and doubled actor-name parameters.
- [x] Bounded indirect Ledger results across all actor batches, not separately per batch.
- [x] Added exact index-column-order assertions and tests for query-only enforcement, read-snapshot consistency under a concurrent WAL commit, and query-only cleanup.
- [ ] Exact-head Adapter CI, Visual E2E and migration/compatibility checks for Adapter 0.1.22 are pending.
- [ ] Add an explain-query-plan assertion or benchmark harness against a synthetic large populated graph; keep wall-clock thresholds informational/non-gating.
- [ ] Complete product-level populated-project validation for branch forks, tombstones/archive/restore and ambiguous actor data.

### Planned follow-up UX and graph analytics (not implemented yet)

- [ ] Split graph UI into explicit Upstream / Prerequisites and Downstream / Impact columns or trees, retaining direct/indirect cross-domain references as labelled subgroups.
- [ ] Add audited one-click actor disambiguation. Do not rewrite event actor payloads without a branch-version fence, append-only provenance/audit record, and exact event/actor-slot identity. Unresolved names remain unresolved until explicit user choice.
- [ ] Add transparent Blast Radius / Severity (Low/Medium/High) derived from bounded affected Canon cards, directed dependency depth and cross-branch/stale diagnostics; show the underlying counts and rules, not a mysterious score.
- [ ] Evaluate optional NetworkX integration for graph metrics and bounded path queries. Keep SQLite canonical and make NetworkX an optional analysis dependency, not a required runtime dependency. Prefer BFS for simple unweighted paths when NetworkX would add no value.
- [ ] Add an explicit LLM Subgraph Context Pack builder using only selected branch graph nodes, accepted Canon and active prerequisites; enforce POV/ACL filtering for Secret/Knowledge/Clue, token budgets, provenance and source-version labels. Do not inject raw preview diagnostics as lore.
- [ ] User's numbered item 8 was left blank; clarify before adding another feature to the roadmap.


## Block D — Cross-domain graph hardening and safe context (2026-12-22)

- [x] Adapter 0.1.22 / Schema 0.1.22: branch-leading composite indexes, adaptive SQLite bind-parameter chunking and one read-only SQLite snapshot for the cross-domain impact projection. Exact-head status must be checked after the version expectation fix below.
- [x] Visual E2E for the cross-domain impact UI passed on code HEAD `95e6df71231f114aa94defe3f4b473a66c828485` (run `50990885678`).
- [x] Corrected stale Adapter 0.1.21 expectations across writing hierarchy/state/drafts, writing context, character arc and Quick Idea tests. Exact-head CI is the completion gate; later fixture test feedback is tracked separately.
- [x] Added optional `graph` extra: `pip install 'novelforge[graph]'` installs NetworkX; base runtime remains free of this dependency.
- [x] Documented Actor Resolution, Blast Radius and Impact Context Pack safety contracts in `docs/ACTOR_RESOLUTION_BLAST_RADIUS_CONTEXT_PACK_2026-12-22.md`.
- [ ] Implement append-only `event_actor_resolutions` with branch/event/actor-position index, optimistic branch-version writes, immutable audit triggers and explicit fork snapshot UID remapping. No direct mutation of `events.actors`.
- [ ] Implement explainable SQL-based Blast Radius counters/severity; add bounded optional NetworkX analytics only over the filtered branch subgraph.
- [ ] Implement `build_impact_context_pack()` by reusing Context Builder ACL/POV/known_by rules; first define and implement a formal reveal-condition evaluator (currently stored/validated but NOT evaluated), then fail closed and prove direct + indirect secret non-disclosure in serialized prompt output.
- [ ] Build deterministic populated-project stress fixtures (thousands of entities/events/ledger rows, branch forks, archived/tombstoned rows, ambiguous actors, low SQLite bind limits); assert query bounds and correctness, not fragile wall-clock thresholds.
- [ ] Responsive Upstream / Downstream UI presentation, one-click disambiguation workflow, and severity explanations after backend contracts are implemented.
- [ ] Run local Windows + KoboldCPP/LM Studio smoke tests against populated projects. Keep these separate from CI claims.

The three user-specified design refinements are accepted as mandatory implementation constraints. The actor-resolution table and context-pack APIs are **not yet implemented**; the checkboxes above distinguish verified work from approved design.


## Block E — Deterministic populated reference project (2026-12-22)

- [x] Added fictional Estaran Archipelago reference data with characters, locations, faction lore, three events, four Ledger facts, dependency edges and a POV-sensitive secret.
- [x] Added local loader `tests/load_reference_project.py`; writes only to the explicitly selected SQLite DB, supports `--check-only`, and requires explicit `--reset` before replacing an existing fixture DB.
- [x] Added expected counts and known_by/POV visibility assertions; automated tests cover secret non-disclosure, Maelin's authorized visibility, FK integrity and branch fork isolation. [ ] Reveal-condition evaluation is not covered and is not implemented.
- [x] Published the sample under `examples/estaran_reference_project.json` and documented local use in `docs/ESTARAN_REFERENCE_PROJECT.md`; README links to the sample.
- [x] Added the reference fixture regression test to Adapter CI.
- [x] Added `docs/ESTARAN_REFERENCE_GUIDE_RU.md`: field-by-field instructions for Project, Entities, Lore/INIT, Events, Ledger, Dependencies and Scene; recommended entry order; examples; common mistakes; explicit fixture coverage boundaries. Linked it from README and the technical fixture page.
- [x] Added an in-app Help section for the reference project, with EN/RU/UK/DE/FR/JA/KO/ZH copy; it explains the Entities → Lore → Events → Ledger → Dependencies → Scene mental model and Candidate / Proposal / Canon boundaries.
- [x] Extended Help Playwright coverage for the new section and EN/RU content; extended i18n parity coverage to require the section in every locale. Exact-head CI pending.
- [ ] Add an in-app step-by-step walkthrough that points to the actual Navigator / Lore / Inspector controls (not only the conceptual data model), including screenshots or guided empty-state prompts.
- [ ] Expand the readable sample with relationship/alias examples, more POVs, chapter/scene hierarchy and Candidate → Proposal → Accept lifecycle only after confirming the corresponding runtime APIs and fixture loader support.
- [ ] Add deliberately invalid fixture variants for unresolved/ambiguous IDs, temporal conflicts, stale versions and unauthorized secret reachability; keep them separate from the clean happy-path sample.
- [x] Run the fixture loader and regression test: deterministic Estaran fixture passed in Adapter CI, including counts, FK integrity, POV non-disclosure and branch fork isolation. Initial CI caught an inverted source-secret sentinel assertion; corrected and rerun successfully.
- [ ] Add separate generated large-project fixtures for query scaling and load tests. Keep the readable Estaran reference project small and stable.
- [ ] Extend the fixture after Actor Resolution and Impact Context Pack are implemented: ambiguous actor aliases, branch-local resolution, hidden secret reachability and expected Blast Radius counters.
- [ ] Add local prompt capture/inspection against KoboldCPP and LM Studio, verifying that the exact serialized context matches the expected POV manifest.

- [x] Exact current HEAD `02d0ac42ab2b5f7f353b327c0b066884cd7b608d`: Adapter CI push run `51020933356` PASS; PR Adapter run `51020941050` PASS; Visual E2E run `51020940876` PASS.


## 2026-12-22 — Estaran reference project expansion audit

- [x] Re-audited the existing Estaran fixture, loader, Russian field guide and localized Help section; did not duplicate the existing baseline project.
- [x] Added `docs/ESTARAN_REFERENCE_PROJECT_NEXT_PHASE_2026-12-22.md` with a gated expansion design: UI-grounded walkthrough, versioned richer story fixture, isolated negative fixtures, generated scale fixtures, security/canon invariants and completion criteria.
- [x] Confirmed exact code/test HEAD `02d0ac42ab2b5f7f353b327c0b066884cd7b608d`: Adapter push run `51020933356` PASS; Adapter PR run `51020941050` PASS; Visual E2E run `51020940876` PASS. These runs verify the existing fixture and Help implementation at that code HEAD; they do not verify the newly added documentation commit.
- [x] Implemented and browser-tested the control-by-control Help walkthrough using verified Navigator / Lore / Inspector / Checks controls; all eight locale dictionaries are synchronized. Help E2E, UI JavaScript syntax and i18n parity PASS.
- [ ] Add a separate, versioned extended fixture for aliases/relationships, second POV, Chapter → Scene hierarchy and Candidate → Proposal → explicit acceptance, only after runtime API and loader contracts are verified.
- [ ] Add isolated negative fixture cases for unresolved/ambiguous IDs, cross-branch references, stale versions, temporal conflicts and unauthorized secret reachability, each with an asserted expected diagnostic/quarantine/rejection.
- [ ] Add generated large-project fixtures for query scaling and branch-isolation tests; keep Estaran readable and deterministic.
- [ ] Capture and inspect real serialized prompt/context against LM Studio and KoboldCPP on Windows; GitHub CI is not a substitute for this local provider gate.
- [x] Exact HEAD `b7edcb61e2c00c435fb5a6718374465f23d0bcdb`: Adapter Push `51044506830` PASS; Adapter PR `51044523072` PASS; Visual E2E `51044523173` PASS. Help E2E, JS syntax, i18n parity, Estaran fixture, full regression, compatibility checker and contract smoke all passed.

The reference project remains a small happy-path teaching fixture. Invalid and scale datasets must stay separate and must never be loaded into the default local DB. The detailed expansion contract is in `docs/ESTARAN_REFERENCE_PROJECT_NEXT_PHASE_2026-12-22.md`.
### Walkthrough E2E correction

- [x] First CI run exposed a stale assertion in `tests/test_help_dialog_e2e.py`: it still expected the previous one-paragraph Help copy after the new walkthrough replaced it. The implementation rendered the new copy correctly; the assertion was updated to preserve the fixture-import warning and verify all five action controls.
- [x] Fixed the E2E navigation sequence to respect the native dialog's retained accordion state after close/reopen.
- [ ] Re-run Help Playwright E2E, UI i18n parity and full Adapter CI on the latest exact HEAD before marking the walkthrough complete.
- [x] Second CI pass: Help Playwright E2E and standalone UI JavaScript syntax both PASS.
- [x] i18n parity test exposed the existing Help-content guard requiring the literal UI term `Entities` in every locale. Preserved the domain glossary terms (`Entities`, `Lore`, `Events`, `Ledger`, `Dependencies`, `Scene`) in all eight walkthrough translations instead of weakening/removing the guard.
- [ ] Confirm the latest exact-head Adapter push/PR workflows and Visual E2E; only then close the walkthrough item.


### Extended Estaran Adapter coverage — 2026-12-22

- [x] Added `tests/test_estaran_extended_reference.py`: two POV assignments across a two-Chapter/two-Scene manuscript hierarchy, using the supported Adapter API.
- [x] Added branch-fork assertion proving the child POV edit does not alter the parent branch.
- [x] Added negative-path checks for cross-story hierarchy references, stale branch versions and unsupported metadata keys.
- [ ] Add persisted alias/relationship fixture examples only after a supported contract/API is identified; current direct-SQL fixture loader does not import those domains.
- [ ] Add end-to-end Candidate → Proposal → explicit acceptance fixture coverage.
- [ ] Add isolated negative Ledger fixtures for unresolved/ambiguous actors, temporal conflicts and unauthorized secret reachability.
- [ ] Add generated scale fixture and performance/integrity tests; keep the readable Estaran baseline unchanged.
- [ ] Capture real prompt/context on Windows against LM Studio and KoboldCPP; hosted CI cannot satisfy this local gate.
- [ ] Exact-head CI for the new Adapter tests and documentation is pending; do not mark the new tests green until the workflow completes.


### Estaran Candidate / Canon lifecycle integration — 2026-12-22

- [x] Added Estaran-specific Candidate → Canon Proposal → author approval → explicit Ledger apply test.
- [x] Asserted that proposal creation and approval do not write Canon Ledger state; only explicit apply does.
- [x] Confirmed the broader lifecycle is also covered by `tests/test_canon_proposals.py` and `tests/test_canon_extract.py`.
- [ ] Extend Estaran fixture with aliases and relationships only through supported persistent APIs and schema fields; avoid illustrative JSON that is not actually imported.
- [ ] Add broader negative Ledger fixtures (ambiguous actor resolution, temporal conflicts, secret reachability and branch isolation) where the contract has deterministic expected behavior.
- [ ] Add a deterministic scale-fixture generator with reproducible sizes and integrity/performance baselines.
- [ ] Capture actual prompt/context payloads on Windows against LM Studio and KoboldCPP; hosted CI is not a substitute for local-provider validation.


### Generated scale fixture — 2026-12-22

- [x] Added `tests/test_generated_manuscript_scale.py`, a deterministic generated manuscript fixture separate from the readable Estaran baseline.
- [x] The normal CI test creates 1 Project, 1 Book, 12 Chapters and 120 Scenes using supported Adapter APIs; it checks hierarchy counts, scene membership, and the expected branch state-version progression.
- [x] No wall-clock threshold is used: the test is deterministic and checks integrity rather than making machine-dependent performance claims.
- [ ] Larger thousands-of-rows stress profiles, query-count instrumentation, and low SQLite bind-limit graph tests remain open.
- [ ] Exact-head Adapter CI and Visual E2E for this test commit and the following documentation commit must pass before marking the scale test CI-verified.


### Negative Ledger actor-resolution fixtures — 2026-12-22

- [x] Added `tests/test_ledger_actor_resolution_negative.py` against the real `preview_cross_domain_impact()` contract.
- [x] Covers a same-name actor entity existing only in another branch (reported unresolved), duplicate normalized names in the active branch (reported ambiguous, never guessed), and one unique exact normalized-name match (resolved).
- [x] Uses isolated temporary SQLite databases and supported Ledger commit/impact APIs; test-only entity rows are scoped to fixture branches.
- [ ] Temporal conflict and secret reachability cases remain open: no deterministic public diagnostic/quarantine contract has yet been verified for those paths, so no expected behavior is fabricated.
- [ ] Exact-head Adapter CI and Visual E2E must pass before marking this block CI-verified.


## Audit correction — secret reveal rules and temporal conflicts (2026-12-22)

- [x] Inspected `novelforge_adapter/common.py`, `context.py` and `ledger.py` end-to-end: secret validation requires non-empty `known_by`, `source` and `reveal_condition`; Ledger persists `known_by` and `reveal_condition`; `ContextMixin.build_context()` calls `KnowledgeAccessController.can_inject()` and `can_narrate()`, which evaluate `known_by`/POV only. No reveal-condition evaluator is called on the injection path.
- [x] Corrected Estaran reference guide and next-phase security wording: current tests prove POV/`known_by` filtering only, not reveal-condition enforcement.
- [x] Kept temporal-conflict detection and unauthorized indirect secret reachability explicitly open. No deterministic public diagnostic/enforcement contract was found in the audited paths; no misleading tests or DONE statuses were added.
- [ ] Define a versioned, machine-readable reveal-condition grammar and evaluation context (story time, event/record prerequisites, branch scope, actor identity); reject unknown operators and missing inputs by default.
- [ ] Apply the evaluator consistently to direct context injection, impact-context serialization, search results, summaries and any prompt/export path; add adversarial direct/indirect reachability tests.
- [ ] Define temporal conflict semantics (calendar normalization, precision, uncertainty, branch-locality, precedence) and a stable diagnostic schema before implementation.


## Security and temporal enforcement audit (2026-12-22)

- [x] Audited direct context construction and FTS narrative search: both apply `known_by` through the ACL; neither evaluates `reveal_condition`.
- [x] Confirmed omniscient POV mode explicitly bypasses `known_by`; limited-POV guarantees must not be attributed to omniscient mode.
- [x] Confirmed summaries are suppressed wholesale in limited POV when hidden knowledge is detected, because summary text has no per-fact ACL metadata.
- [x] Distinguished declared location/event timeline projections from a general temporal contradiction detector.
- [x] Added `docs/KNOWLEDGE_ACL_REVEAL_AND_TEMPORAL_AUDIT_2026-12-22.md` with audited paths, current guarantees and implementation contract.
- [ ] Implement versioned reveal-condition grammar/evaluator and enforce it before every direct/indirect serialization path.
- [ ] Add direct + indirect disclosure tests for context, writing context, search, summaries, impact packs and export.
- [ ] Define temporal conflict classes and stable diagnostics before implementing general conflict detection.


## 2026-12-22 — Review follow-up: analytics mentions and morphology

- [x] Mention expansion no longer expands @uid inside email addresses; mention tokens require a non-word boundary. Added a regression test preserving john@example.com while expanding a standalone @char_id.
- [x] Shared suppletive forms in the Russian/Ukrainian morphology map now merge language groups instead of letting the last group overwrite earlier mappings. Added coverage for the shared form люди.
- [x] Short non-stopword tokens are retained in the FTS5 NEAR clause for 2–4-term queries, preventing short names such as Ян from being silently omitted from proximity matching. Added a query-construction regression test.
- [ ] Run the full Adapter/Strict Contract workflow and Visual E2E on the exact resulting HEAD; do not mark these changes CI-verified until both complete successfully.
- [ ] Remaining review items (transaction atomicity, branch/candidate concurrency, restore semantics, ACL/reveal-condition execution, timeline ordering, arcs in export, FTS aliases/CJK, ReDoS, integrity audit and query batching) require separate source-level verification and focused tests; they are not closed by this correction block.


## 2026-12-22 — Search/morphology and validation dependency review

- [x] Reviewed current morphology, FTS5 query construction, schema migration and declared Python dependencies before adding packages.
- [x] Evaluated `snowballstemmer`: current release metadata lists both Russian and Ukrainian and supports Python 3.14. Decision: keep it out of mandatory dependencies; run a project-specific A/B corpus first, then consider an opt-in backend with the current zero-dependency implementation retained as fallback.
- [x] Evaluated Pydantic against existing `jsonschema`, Core Schema and Adapter validation. Decision: do not add a second mandatory validation framework without a concrete DTO/API boundary and schema-parity plan.
- [x] Verified SQLite FTS5 trigram capability locally (SQLite 3.46.1): trigram table creation and 3-character CJK substring MATCH work; 2-character MATCH does not. Official FTS5 docs confirm the minimum three-character MATCH limitation and built-in tokenizer behavior.
- [x] Confirmed `_cjk_bigrams()` is currently not connected to FTS5 query construction; ordinary CJK search still uses whole-token prefix matching in `fts_narrative`.
- [x] Added `docs/SEARCH_MORPHOLOGY_TRIGRAM_AND_VALIDATION_DEPENDENCIES_2026-12-22.md` with dependency decisions, implementation gates, compatibility requirements and source-level findings.
- [x] Confirmed `apply_canon_proposal()` currently spans two committed transactions: Ledger `commit()` completes first, then proposal status/audit finalization commits separately. This is a verified atomicity gap; it requires a transaction-aware internal Ledger primitive or explicit recoverable state machine, not a nested call to the current public `commit()`.
- [ ] Implement a separate trigram derived index only after trigger coverage, backfill/rebuild, branch/ACL filtering, short-query fallback and mixed-SQLite-version tests are specified and passing.
- [ ] Build a multilingual morphology benchmark before deciding whether Snowball improves precision/recall over the existing stemmer.
- [ ] Keep Pydantic deferred unless a bounded DTO/API migration proves schema consolidation rather than parallel validation.
- [ ] Fix Canon Proposal atomicity with failure injection, rollback and independent-connection concurrency tests.
- [ ] Exact-head Adapter/Strict Contract CI and Visual E2E for this documentation/plan update must pass before calling this block CI-verified.


## 2026-12-22 — Canon Proposal transaction atomicity implementation

- [x] Refactored `LedgerMixin.commit()` to accept an internal finalizer executed inside the existing `BEGIN IMMEDIATE` transaction; normal public callers retain the existing behavior.
- [x] Updated `apply_canon_proposal()` so the Ledger write, Ledger branch-version increment, proposal status transition, applied-record reference, proposal audit row and final branch-version increment commit or roll back together.
- [x] The finalizer also runs for an idempotent Ledger `noop`, so an already-present matching Ledger record can still atomically complete an approved proposal.
- [x] Added failure-injection coverage: an error while writing the proposal audit must leave the proposal approved, add no Ledger record and preserve the pre-call branch version.
- [x] Added independent-Adapter-connection concurrency coverage: two attempts using the same expected version must serialize to one apply and one `VersionConflict`, with one Ledger record and one applied audit event.
- [ ] Run focused tests, full Adapter/Strict Contract CI and Visual E2E against the exact resulting HEAD; do not mark this block CI-verified until the workflows complete successfully.
- [ ] Recheck WAL recovery semantics and crash injection around the combined commit; the callback runs before the existing Ledger transaction commits, so SQLite transaction rollback is the atomicity boundary.
- [ ] Trigram CJK index remains a separately gated prototype; no production FTS schema or dependency change is included in this transaction-integrity block.


### Atomic apply CI correction — 2026-12-22

- [x] The first failure-injection run exposed that proposal finalization happened after the Ledger branch-version bump; the injected audit failure test detected an unexpected persisted version change.
- [x] Moved the proposal finalizer before the single optimistic branch-version increment inside the Ledger transaction. The finalizer no longer performs its own version bump.
- [x] The idempotent `noop` path now performs the finalizer and exactly one guarded branch-version increment in the same transaction.
- [x] Simplified the failure-injection test to use the explicit `sqlite3.OperationalError` import.
- [ ] Re-run exact-HEAD Adapter/Strict Contract CI and Visual E2E after the correction; the earlier intermediate failure is not a pass and must remain visible in history.


### Atomic apply — unresolved rollback verification (2026-12-22)

- [x] Added diagnostics to the failure-injection test to capture whether the audit failure occurs inside an open SQLite transaction, the branch version at the failure point, and the uncommitted Ledger row count.
- [ ] **P0 remains open:** CI runs `51058415181` and `51058704498` still report `test_apply_failure_rolls_back_ledger_and_proposal_finalization` failing because the observed branch version is 5 rather than the expected 4 after the injected audit failure. The implementation must not be marked atomic or complete until this is resolved.
- [ ] Diagnostic run `51059010574` is queued for commit `e113d1af7d6cf25cfbfab03c4a8b8ad8a26f8b8c`; inspect its captured in-transaction state/version and ledger count before changing the implementation again.
- [ ] Visual E2E is secondary while this Adapter P0 is failing.


## 2026-12-22 — Review recommendations2.txt: source audit and implementation

- [x] Read the complete 553-line review file and audit claims against the current module layout.
- [x] Implement the confirmed security/correctness fixes listed in `docs/REVIEW_RECOMMENDATIONS2_AUDIT_2026-12-22.md`: MCP loopback target validation, export URL filtering, Unicode-safe filenames, H1/H2 import splitting, stale Canon Extract version fencing and robust JSON-array decoding, rolling-backup token grammar, freeform analysis POV preservation, profile path/cache synchronization, Auto-Repair prose preservation, full-lifecycle hot-swap guard, and stable KV-prefix ordering.
- [x] Remove the stale duplicate `CanonProposalMixin` module/class block that shadowed the atomic-finalizer implementation. The earlier CI stack trace showed the stale definition at the end of `canon_proposals.py` was the actual path used.
- [ ] Exact-HEAD Adapter/Strict Contract CI and Visual E2E remain pending; no pass claim until workflows complete.
- [ ] P1 open: cross-process provider/profile JSON locking and token-usage journal retention.
- [ ] P1 open: safe stale-WAL restore recovery design; never delete sidecars without an exclusive database ownership proof.
- [ ] P2 open: evaluate FTS5 trigram as a separate CJK index with backfill, ACL parity and integrity audit; no production migration yet.
- [ ] P2 open: benchmark snowballstemmer against current morphology; Pydantic remains deferred until a single validation authority is designed.


- [x] Added a non-production SQLite FTS5 `trigram` capability/substring probe to `tests/test_morphology.py`; it skips only when the linked SQLite build lacks the tokenizer. This validates the installed SQLite build without enabling a production table or migration.
- [x] Verified against official SQLite docs: trigram is built into FTS5 (SQLite 3.34.0+ when FTS5 is present); MATCH queries under 3 Unicode characters need a fallback. See `docs/REVIEW_RECOMMENDATIONS2_AUDIT_2026-12-22.md`.


### CI follow-up — targeted review test gate

- [x] Source revision `a9fe61839a39f5b458ddd112a46e75a70d1b5160`: Adapter push CI PASS; Adapter PR CI PASS; Visual E2E PASS. Full regression suite, compatibility checker and contract smoke check all passed on that source revision.
- [x] Added a dedicated workflow step to explicitly execute the review-specific suites: MCP server, export, import, Canon Extract, Auto-Repair, rolling backup and morphology (including the optional SQLite FTS5 trigram probe).
- [x] Source revision `7a1b7fa7c1d43bc5de91951eed2eafdca77353d9`: targeted review regressions PASS; Adapter push CI PASS; Adapter PR CI PASS; full regression suite PASS; compatibility checker PASS; contract smoke check PASS; Visual E2E PASS.


- [x] Targeted regression gate corrections: update stale export test expectations to include already-supported DOCX/PDF; fix the literal-newline import fixture; make the Canon Extract concurrency test mutate branch state_version directly; supply preserved prose in the Auto-Repair diagnostics fixture.

## 2026-12-22 — Review recommendations 3

- [x] Read the complete 1,306-line `ревью и рекомендаций3.txt` and create `docs/REVIEW_RECOMMENDATIONS3_AUDIT_2026-12-22.md` with confirmed fixes separated from hypotheses and deferred work.
- [x] Fix Lore initial-anchor draft UID extraction for both empty-target creation paths (`createdDraft.draft.draft_uid`, with compatibility fallback).
- [x] Guard optional Continuity controls so absent DOM IDs do not abort `continuity.bind()`.
- [x] Replace ASCII-only Scene HUD `\\b` name matching with Unicode letter/mark/number boundaries.
- [x] Fix Highlights block-boundary flattening so inline wrappers do not split phrases; continue synonym search after a false prefix hit inside a longer word.
- [x] Harden the shared prompt dialog against re-entry and stale return values; Enter form submission now marks confirmation and close/submit listeners are cleaned up.
- [x] Rebuild Plot Grid as one row per unique POV across chapters plus a separate no-POV row, retaining scenes in mixed-POV chapters.
- [ ] Add focused browser regressions for each changed UI path and run exact-HEAD Adapter + Visual E2E CI. Do not mark this review pass fully verified until CI completes.
- [ ] Remaining app lifecycle, generation cancellation, stale navigation, CSS cascade, additional modules, SQLite cherry-pick, and performance items remain open as catalogued in the audit document. No broad mechanical rewrite or unsafe database snippet was applied.

- [x] Follow-up app.js fixes: remove double HTML escaping before Context Inspector `textContent`; make an empty Author Voice Sample an explicit clear operation; synchronize the in-memory project metadata cache; guard duplicate saves and navigation races.
- [x] Serialize three-variant generation; enable cancellation and track the exact active per-variant request UID; record the prompt in history and propagate the final variant's truncation state to Continue.
- [ ] Exact-HEAD CI for these additional app.js changes is pending.

- [x] CI verification for the review 3 source fixes: Adapter push run `51071109555` PASS on code commit `fff5d67367a55ff89ace89d7b42d4348031d280d`; Adapter PR run `51071234132` PASS on PR-head `c5488fecf6a931a09faa8bb0ab0cab475975b913`; Visual E2E run `51071234270` PASS. JavaScript syntax, targeted review regressions, full regression, compatibility and contract smoke passed.
- [ ] Behavior-level tests for each new frontend edge case remain a follow-up; current CI confirms existing suite/syntax/E2E, not exhaustive per-feature coverage.


2026-12-22 — **Review 3 follow-up — Find & Replace + Quick Idea Inbox:** Global regex preview now fails closed because the current FTS endpoint cannot guarantee regex-complete results; local regex remains supported. Find & Replace snapshots branch and all relevant controls, invalidates stale previews, warns when the 100-result search cap is reached, and serializes Apply through confirmation and writes. Quick Idea capture/promote/archive/restore now share a single-flight UI mutation guard. Added focused static regression assertions. Exact-HEAD CI is pending; no merge performed.


2026-12-22 — **CI correction:** first Adapter Push/PR attempts for the Find & Replace / Quick Idea follow-up failed at `py_compile tests/test_authoring_ui_js.py` because two appended explanatory comments used JavaScript `//` syntax in Python. Corrected to `#`; this is an intermediate test-file syntax failure, not a passing run. Exact corrected HEAD CI remains pending.


2026-12-22 — **Find & Replace localization gate:** the first syntax-corrected run passed the review follow-up test step but the i18n suite caught three missing Find & Replace status keys. Added all three keys to EN/RU/UK/DE/FR/JA/KO/ZH. Exact-final-HEAD Adapter Push/PR and Visual E2E are pending; earlier failed attempts remain documented and are not counted as passing.


2026-12-22 — **App Lifecycle follow-up:** language changes now preserve in-progress Note/Beat entry fields as well as existing metadata/outline fields, and only the latest language refresh may restore the snapshot in the same navigation context. `details.loadDetails()` now fences overlapping requests with a monotonic sequence so stale responses/errors cannot overwrite the current target UI. Added focused static regression assertions. Previous block exact-HEAD CI passed on `8c219dc7` (Adapter Push `51081584415`, Adapter PR `51081606591`, Visual E2E `51081606522`). Current HEAD verification pending.


2026-12-22 — **Navigator/editor lifecycle hardening:** queued the latest target context when a draft-buffer restore prompt is already open, then retried restoration after the stale prompt closes only if the queued navigation epoch is still active. Added a hierarchy request sequence to prevent out-of-order same-branch responses from repainting the tree, and revalidated Book Goal target existence after the dialog returns. Added focused regression assertions. Rename/Breadcrumb mutation was not implemented because no corresponding rename action exists in the reviewed Navigator path. Exact-HEAD CI pending.


## 2026-12-22 — Behavioral lifecycle verification follow-up (open; do not mark complete)

The source-level checks added for editor buffer restore, Navigator hierarchy sequencing and Book Goal revalidation are not behavioral proof. The following acceptance tests remain open until a real-browser run exercises the actual UI and Adapter-backed state:

- [ ] **Rapid editor-buffer switching:** seed independent saved buffers for Freeform, Chapter and Scene targets; switch rapidly across all three while a restore confirmation is pending; verify only the latest navigation epoch can restore, each buffer remains keyed to its own branch/type/UID, stale prompts cannot write into the new target, and the restored editor remains dirty against the correct baseline.
- [ ] **Book Goal + book lifecycle:** set a goal for a populated book, archive the book, verify the archived node is unavailable and the goal is not applied to another book/branch, restore the book, and verify the same branch/book-scoped goal and accepted-word progress reappear. Also verify a delayed goal dialog cannot save after the book is archived or removed.
- [ ] **Navigator structural lifecycle:** add/move/archive/restore chapters and scenes in a populated book; verify hierarchy, breadcrumbs, active target, Book/Chapter/Scene counts and progress refresh; issue overlapping hierarchy requests and confirm the older response cannot repaint the latest tree. Include branch switch and selected-child archive cases.
- [ ] **Find & Replace partial failures and counts:**
- [x] Added a real-browser behavioral test `test_find_replace_preview_counts_and_partial_apply_are_behavioral` to `tests/test_authoring_ui_visual_e2e.py`: three target types, one preview draft-read failure, exact accepted-text match counts, one successful Candidate creation and one failed Candidate write, including parent UID and generated content assertions. **Execution remains pending**: Adapter CI push run `51102653606` and Adapter PR run `51102672964` succeeded, but the dedicated Visual E2E run `51102672297` was cancelled. The later fixture-correction commit `aa41ab1` has Adapter push run `51102737831` success; no matching Visual E2E success has been identified. Do not treat the browser test as passed.
 exercise multiple target types with one target's draft read failing while other targets succeed; assert per-target failure is visible, successful counts are exact, zero-match and capped-preview states are accurate, stale preview is rejected, Apply is single-flight, and only successful targets create child Candidates. Confirm accepted text is unchanged and partial failures are reported without claiming full success.
- [ ] **Find & Replace application semantics:** verify literal, whole-word, Unicode and replacement-group semantics in local mode; global regex remains explicitly unsupported until the backend can enumerate regex-complete candidates. Verify Candidate content, parent UID, status and branch state-version after successful and failed writes.

Current evidence boundary:
- Existing tests/test_authoring_ui_js.py assertions for buffer queueing, hierarchy sequence, Book Goal revalidation and Find & Replace preview guards are static source assertions, not behavioral tests.
- Existing populated Book Progress browser coverage proves accepted-word counting and branch scoping, but does not cover archive/restore.
- Existing Scene/Chapter archive/restore coverage does not prove Book Goal persistence or rapid Freeform/Chapter/Scene editor-buffer restoration.
- Existing Find & Replace coverage is control-presence/static wiring; the real partial-failure/count/apply cases above remain unverified.
- Do not change these items to DONE based only on the generic Adapter regression workflow. Require exact-HEAD Visual E2E and the focused behavioral test names in the run summary.


## 2026-12-22 — CI status correction for Find & Replace browser test

- Confirmed Adapter push run `51102653606` and Adapter PR run `51102672964` completed successfully for test commit `2cfda7754ae2c8ec7e7663547a2735745f2621dd`.
- The corresponding dedicated Visual E2E run `51102672297` completed with `cancelled`, not success.
- Fixture correction commit `aa41ab1442358c962e1d3ed7aa7b3524bb6d8323` has successful Adapter push run `51102737831`; this workflow does not establish that `tests/test_authoring_ui_visual_e2e.py` ran.
- The browser test and the rapid buffer, Book Goal archive/restore, Navigator lifecycle and Find & Replace semantic acceptance gates remain open until the focused browser test is observed in a successful Visual E2E run.


## 2026-12-22 — Latest-wins editor buffer restore browser regression

- [x] Added `test_editor_buffer_restore_latest_wins_across_freeform_chapter_scene` to the real Chromium Visual E2E suite. It imports the production `createEditor` module and drives its actual `attemptRestoreEditorBuffer()` queue with three independently keyed localStorage buffers.
- [x] Scenario: a Freeform restore confirmation is held open while navigation advances through Chapter to Scene. The stale Freeform confirmation resolves first; only the latest Scene target may then be prompted/restored.
- [x] Assertions cover prompt count, final target/text, preservation of the Scene dirty baseline, dirty-state restoration, and isolation/retention of Freeform, Chapter and Scene buffer keys.
- [ ] First exact-head Visual E2E run `51105339665` executed the test but failed because the test fixture's `NF_I18N` stub omitted `t()`; a corrected stub is in code commit `4a1fc04` and awaits its own exact-head run. No pass is claimed.
- [ ] Book Goal archive/restore remains blocked by a product-surface gap: the current Navigator lifecycle action accepts only `scene` and `chapter`, not `book`. Do not claim book archive/restore persistence coverage until a supported book lifecycle operation exists or the requested operation is identified.


## 2026-12-22 — Navigator chapter archive/restore browser regression

- [x] Added `test_navigator_refreshes_after_chapter_archive_restore` using a real temporary SQLite Adapter, production loopback server, and Chromium UI.
- [x] The scenario creates a populated Book → Chapter → Scene hierarchy and accepted Scene text, archives the Chapter through the actual Navigator control and prompt/reason dialogs, checks the refreshed active/archived hierarchy, restores it through the Archived section, and verifies Chapter + Scene return.
- [x] The test also checks the book Goal control/progress remains present and accepted-text statistics are restored after Chapter restore; SQLite foreign-key integrity is checked.
- [x] Visual E2E run `51105339665` executed this Navigator archive/restore scenario successfully.
- [ ] The same run failed overall because the editor-buffer test's i18n stub and the earlier Find & Replace test's occurrence-translation fixture were incomplete. Both fixture corrections are in code commit `4a1fc04`; exact-head rerun remains pending.
- [ ] This is Chapter lifecycle coverage, not Book archive/restore. Book-level lifecycle remains unsupported by current Navigator lifecycle code (only Scene and Chapter are accepted); keep the Book Goal archive/restore gate open.


## 2026-12-22 — Visual E2E failure triage and fixture corrections

- Visual E2E run `51105339665` executed 23 UI tests. `test_navigator_refreshes_after_chapter_archive_restore` **passed**.
- `test_editor_buffer_restore_latest_navigation_wins_across_freeform_chapter_scene` errored because its test-only `NF_I18N` stub omitted the `t()` method used by production `editor.js`; added a key-returning `t` stub.
- Existing `test_find_replace_preview_counts_and_partial_apply_are_behavioral` failed because its fake locale omitted `findReplace.occurrences`, leaving the fallback `{count}` placeholder literal; added the missing occurrence template.
- Both test-fixture corrections are in commit `4a1fc041c35fc195c854f88e2163c67ec4336390`. Await exact-head Visual E2E before closing either test.


## 2026-12-22 — Authoritative close-out ledger (supersedes earlier pending notes below)

Exact PR HEAD verified: `250d4ce60881473f8177401d053ef390e4dd1b6a` (PR #3 remains OPEN; no merge; `main` untouched).

### Closed — do not reopen without new contradictory evidence or a new regression
- [x] Editor buffer latest-wins behavioral regression: `test_editor_buffer_restore_latest_navigation_wins_across_freeform_chapter_scene` passed in Visual E2E rerun `51105908534` (job `157817471715`). Confirms stale Freeform prompt isolation, latest Scene restoration, dirty baseline and separate Freeform/Chapter/Scene buffers.
- [x] Find & Replace partial-failure/count behavioral regression: `test_find_replace_preview_counts_and_partial_apply_are_behavioral` passed in the same run. Confirms Scene/Chapter/Freeform coverage, one draft-read failure, exact accepted-text occurrence display, one successful Candidate and one failed Candidate write, plus generated content and parent UID assertions. This closes only the behavior exercised by this test, not every Find & Replace semantic edge case.
- [x] Navigator Chapter archive/restore behavioral regression: `test_navigator_refreshes_after_chapter_archive_restore` passed in the same run. Confirms populated Chapter + child Scene archive/restore through real UI, active/archived hierarchy refresh, Book Goal control presence, accepted-word progress and SQLite FK integrity.
- [x] Visual E2E suite: 23 tests passed; additional provider/VRAM E2E group: 6 tests passed; job successful in run `51105908534`.
- [x] Adapter + Strict Contract workflow: run `51105908572` successful on the same exact PR HEAD; all listed workflow steps completed successfully, including full regression, compatibility and contract smoke checks.
- [x] Previous cancellation/fixture failure is resolved: corrected fixtures in `4a1fc041c35fc195c854f88e2163c67ec4336390` were exercised successfully by the exact-HEAD rerun. Earlier cancelled/failed runs remain historical evidence only and must not be used as current status.

### Still open — do not mark complete from the tests above
- [ ] Book-level archive/restore and Book Goal persistence across that lifecycle. Current Navigator lifecycle supports Scene and Chapter only; there is no Book lifecycle operation to test. This is a product-surface gap, not a failed test.
- [ ] Full Navigator structural lifecycle coverage for add/move/reorder and combined Scene/Chapter operations, branch switching, breadcrumbs and active-target/progress refresh under overlapping responses. Chapter archive/restore and the targeted stale-response source guard are not equivalent to this full matrix.
- [ ] Find & Replace edge semantics not covered by the passing behavioral test: stale-preview rejection under changed controls/branch, Apply single-flight under concurrent interaction, zero-match/cap behavior, Unicode/whole-word/replacement-group semantics, and branch state-version/error-detail assertions.
- [ ] Global regex search remains intentionally unsupported/fail-closed until the backend can enumerate a regex-complete candidate set. Do not silently relax this guard.
- [ ] P1: cross-process provider/profile JSON locking; token-usage journal retention; safe stale-WAL restore recovery design.
- [ ] P2: FTS5 trigram production CJK index remains a separately gated prototype (probe only); benchmark snowballstemmer; Pydantic deferred pending a single validation authority.
- [ ] Additional review-3 behavioral cases (dialog re-entry/Enter/Escape, Lore empty-branch anchor, Unicode HUD, inline Highlights, Plot Grid mixed/no-POV) are not individually closed by generic CI unless a named behavioral test is added and observed passing.

### Close-out rule
The three named browser regressions and the two workflows above are CLOSED for this PR HEAD. Do not repeat their implementation or re-investigate their original fixture failures. Reopen only for a new failing run, changed implementation, or a new reproducible defect. For each remaining item, require a named acceptance test and exact-HEAD evidence before checking it off. Update this ledger instead of appending another contradictory pending note.


## 2026-12-22 — Follow-up exact-HEAD CI confirmation

- Verified commit `c8c4dafe0bdfc5d5eed0c50dfc54fa5e992509a5` (docs reconciliation commit) through GitHub Actions: Adapter 0.1.22 + Strict Contract run `51107982885` **SUCCESS**; Visual E2E run `51107983010` **SUCCESS**.
- Adapter job `157820407355` completed all listed steps successfully, including compile, serializer smoke, provider/transport, backup/restore, Runtime profiles, review follow-up regressions, Markdown safety/E2E, UI localization, authoring API, export, continuity/editorial review, branch/ledger concurrency, full regression, compatibility and strict contract checks.
- Visual E2E job `157820411049` completed responsive UI visual regression and provider catalog/VRAM-selection E2E successfully. This confirms the workflow gates at this exact commit; it does not close the separately listed P1/P2 product and design tasks.
- No source behavior was changed by this verification. The next implementation block remains P1: inspect and test cross-process provider/profile JSON locking, token-usage journal retention, and stale-WAL restore recovery. Preserve the safety rule: never remove WAL/SHM sidecars without proving exclusive database ownership.
- PR #3 remains open and unmerged; `main` was not modified.


## 2026-12-22 — Plot Grid character appearance heatmap assessment

- [x] Reviewed the proposed `appearance_heatmap.js` against the current `plotgrid.js`, `AnalyticsMixin.get_plot_grid()`, `relationshipmatrix.js`, and `tests/test_phase8_plotgrid_e2e.py`.
- [x] Decision: **useful as an optional Plot Grid subview**, not as a replacement for the existing POV/arc matrix and not as a new Checks panel. It answers a distinct writing question: which characters appear across which chapters, including non-POV characters, and where are their gaps or concentration points.
- [x] Keep it read-only and client-rendered from the existing `/api/plot-grid` response. Do not add a second fetch, a new endpoint, a database table, or an inference pass.
- [x] Correct the proposed counting model before implementation: count **distinct scenes per character/chapter** as the primary intensity value; track POV-scene count and explicit Event Linking scene count separately in the cell tooltip/secondary marker. A scene that is both POV and event-linked must count once in total presence, not twice. Multiple event declarations for the same character in the same scene must not inflate scene presence.
- [x] Preserve epistemic boundaries: Event Linking is explicit declared association, not proof that a character physically appears in prose. Label the metric as **declared scene presence (POV / Event Links)**, never as inferred actual appearances. Do not count natural-language mentions.
- [x] Existing payload already contains `hierarchy.chapters`, `hierarchy.scenes`, `links`, and `characters`; it is sufficient for a first implementation. `characters` currently contains UIDs only, so a follow-up display-name map may be added to the same payload from the branch continuity index (no extra HTTP request), with UID fallback. Keep current string-array compatibility.
- [ ] Implementation remains **not started**: add a small zero-dependency renderer module, integrate it as a collapsible/secondary Plot Grid section, add an accessible legend/empty state and responsive scroll, and add backend + browser tests for deduplication, POV-only, link-only, both, orphan links, empty data and label fallback. No implementation or CI pass is claimed in this assessment.
- [ ] Do not add the feature to Checks until user testing shows it belongs there; Plot Grid is the natural home because its axes are chapter × character and its existing payload already supplies the data.



## 2026-12-22 — P1 storage source inspection (no code changes)

Inspected current implementations in `novelforge_runtime/providers.py`, `profiles.py`, `token_usage.py`, and `backup.py` plus their focused tests.

- **Provider JSON — confirmed gap:** `save_provider_config()` writes directly with `Path.write_text()`; the read-modify-write helpers (`save_active_provider`, `save_provider_model`, `save_provider_entry`, `delete_provider_entry`) have no cross-process lock and can overwrite another process's update. Atomic replacement is also absent. This is stronger than a generic “locking” concern: both lost updates and truncated JSON after interruption need coverage.
- **Runtime profile JSON — confirmed gap:** `save_profile()` and `delete_profile()` use a same-directory temporary file + `os.replace()`, which protects against partial target-file writes, but they do not serialize the read-modify-write cycle across processes. Two independent writers can still lose one another's changes.
- **Token usage — confirmed gap:** `token_usage.py` has only a module-local `threading.Lock`; there is no retention/rotation/size policy. Separate processes are not coordinated. Any rotation design must preserve valid JSONL records and ensure readers see a consistent active journal.
- **SQLite restore — current safety guard confirmed:** `restore_backup()` refuses to proceed when target `-wal` or `-shm` exists, with an instruction to close all NovelForge processes. It does not delete sidecars. Keep this fail-closed behavior; do not attempt automatic stale-sidecar deletion. The remaining design question is how to distinguish genuinely stale sidecars from a live owner safely, not how to bypass the guard.
- **Test gap:** current focused profile tests are sequential; token usage tests cover same-process behavior but no multiprocess writers/rotation; provider tests do not prove two-process read-modify-write serialization. Add deterministic process-level tests before claiming closure.

Next implementation should introduce one small cross-platform inter-process file-lock primitive (Windows + POSIX, bounded timeout, process-crash release by OS, lock file separate from replaced JSON target), use it around the **entire** provider/profile read-modify-write transaction, and write JSON through same-directory temp + flush/fsync + atomic replace. Token journal should have an explicit configurable bounded retention policy and process-safe rotation; do not reuse JSON config lock semantics blindly for append-only telemetry. Preserve existing no-content/no-secret telemetry contract. SQLite restore remains fail-closed pending a separately reviewed ownership/recovery protocol.

No source changes or new test passes are claimed in this inspection.


## 2026-12-22 — P1 storage implementation (first pass; exact-HEAD CI pending)

- [x] Added `novelforge_runtime/file_lock.py`: standard-library-only cross-platform inter-process locking (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows), bounded 10-second default wait, stable sibling `.lock` file, OS release on process exit, same-thread nested acquisition, and same-directory atomic text replacement with flush/fsync/replace (plus best-effort directory fsync on POSIX).
- [x] Provider config mutations now hold the lock over the complete read-modify-write operation: `save_active_provider`, `save_provider_model`, `save_provider_entry`, `delete_provider_entry`; direct `save_provider_config` is also locked. JSON writes use the atomic writer.
- [x] Runtime profile save/delete now lock the full read-modify-write transaction and use the shared atomic writer. Read-only loads retain atomic old-or-new file semantics.
- [x] Token usage append and summary snapshot now use the same stable inter-process lock. Added configurable bounded retention via `NOVELFORGE_TOKEN_USAGE_MAX_BYTES` (default 5 MiB; minimum 64 KiB); rotation retains newest complete valid JSONL rows and appends the new row while still holding the lock. Existing privacy contract remains unchanged: no prompts, completions or credentials.
- [x] Added `tests/test_file_lock.py` with independent spawned-process races for profile writes, provider writes and JSONL append, plus a retention/valid-JSONL test.
- [ ] Run focused tests and full Adapter/Strict Contract CI on this exact HEAD; do not mark the implementation verified until the new tests execute successfully on supported Windows and POSIX runners.
- [ ] Review Windows lock behavior under actual Windows CI, including timeout and process termination; add an explicit Windows test if runner coverage does not exercise it.
- [ ] SQLite restore recovery remains deliberately unchanged and fail-closed when target WAL/SHM sidecars exist. No sidecar is deleted automatically. A stale-vs-live ownership protocol is still open.
- [ ] Consider RuntimeDiagnostics JSONL separately: it also has process-local coordination and must not be assumed fixed by the token-usage change unless it is deliberately migrated and tested.

Implementation commits currently on this branch: `05ef274` (lock primitive), `53f754a` (provider transactions), `02eb8ce` (profile transactions), `710c2eb` / `79684c0` / `3c02c63` (token journal locking/retention and newline correction), `926e2dc` / `01c7d64` (multiprocess and rotation tests). Exact current branch HEAD and CI status must be fetched before close-out.


### 2026-12-22 — P1 first-pass exact-HEAD CI evidence

Exact PR HEAD: `b28eab28538ac8a23f8a578174643cfa9f4a78d5` (PR #3 open, unmerged; `main` untouched).

- [x] Adapter push run `51135982480`: **SUCCESS**.
- [x] Adapter PR run `51135997921`: **SUCCESS**.
- [x] New `Test cross-process provider/profile/telemetry storage` step passed in both Adapter runs. It executes the spawned-process lost-update tests for provider/profile JSON, 120 concurrent JSONL appends, and bounded valid-record rotation.
- [x] Visual E2E PR run `51135997770`: **SUCCESS** (responsive UI visual regression and provider catalog/VRAM-selection E2E).
- [ ] Cross-platform caveat: both Adapter runs execute on `ubuntu-latest`; Windows `msvcrt.locking` behavior is implemented but not yet exercised by a Windows runner. Keep Windows-specific process/timeout verification open.
- [ ] SQLite WAL/SHM stale-sidecar recovery remains open and fail-closed.
- [ ] RuntimeDiagnostics JSONL remains outside this implementation.
- [ ] Heatmap implementation remains a separate next UI task; the design decision above is unchanged.

This closes the first Linux/POSIX implementation-and-CI pass, not the entire cross-platform P1 storage work.


### 2026-12-22 — Windows verification gate added

- [x] Added a dedicated `windows-storage-tests` job on `windows-latest` / Python 3.13 to compile the storage modules and execute `tests/test_file_lock.py` plus `tests/test_runtime_profiles.py`. This exercises the `msvcrt.locking` backend, concurrent spawned writers, JSONL retention and profile persistence on Windows.
- [x] Increased spawned worker join timeout from 20 to 60 seconds to avoid false timeouts during Windows process startup.
- [ ] This Windows job has not yet run on the current HEAD; do not close cross-platform P1 until its exact-head result is SUCCESS.


### Windows exact-HEAD result

- [x] Windows cross-process storage job on `windows-latest` / Python 3.13 passed: PR workflow run `51136657659`, job `157921212485`, step `Test Windows process locking, atomic profiles and telemetry retention` = **SUCCESS**.
- This is direct evidence that the Windows `msvcrt.locking` path, spawned concurrent provider/profile/JSONL tests, bounded telemetry retention and Runtime Profile regression pass on Windows.
- Adapter Linux job in the same run is still running at the time of this update; its final conclusion must be checked separately.


### 2026-12-22 — Character Appearance Heatmap implementation (exact-HEAD CI pending)

- Added an optional, collapsed-by-default Plot Grid subview rendered from the existing `/api/plot-grid` response; no additional request, endpoint, storage, inference or dependency.
- Backend adds an additive `character_labels` map while preserving the existing `characters` UID array. Missing display names fall back to the UID.
- Heatmap aggregates distinct scenes per character/chapter. POV scenes and explicit Event Link scenes are shown separately; set-based aggregation deduplicates repeated links and overlap in the same scene. Orphan links and links to scenes outside the current hierarchy are ignored.
- Wording explicitly identifies this as declared scene presence, not verified physical appearance in prose. Includes a legend, empty state, keyboard-focusable scrolling and native disclosure control.
- Added browser coverage for POV plus duplicate Event Link deduplication and empty-state rendering, and backend assertions for additive character labels. Exact-head Adapter and Visual E2E runs are required before marking this implementation verified.


**Validation note:** the first CI attempt on the initial heatmap commit exposed a malformed Python return line in the additive `character_labels` payload (Adapter import failed before tests). The return block was corrected in a follow-up commit, and coverage was expanded for link-only characters, duplicate Event Links and orphan links. The failed run is not evidence against the corrected HEAD; exact-HEAD CI remains unverified because no workflow run has yet appeared for the corrected branch head.


## 2026-12-22 — Heatmap exact-HEAD CI close-out

- [x] Corrected Heatmap HEAD `2840cf158b3da7aaa74e685854a03d568d47b8b7` passed Adapter PR run `51147178670` (job `157957848148`) and Visual E2E PR run `51147178657` (job `157958049925`). Adapter push run `51147167022` also succeeded.
- [x] Backend + Strict Contract, Windows cross-process storage job, and Visual E2E all completed SUCCESS on the exact same PR HEAD. This supersedes the earlier “exact-head CI pending” Heatmap notes above.
- PR #3 remains open and unmerged. GitHub currently reports `mergeable=true` / `mergeable_state=clean`; `main` remains untouched.


## 2026-12-22 — RuntimeDiagnostics JSONL process-safety follow-up (CI pending)

- [x] Replaced the process-local `threading.Lock` in `RuntimeDiagnostics` with the shared cross-process lock from `novelforge_runtime/file_lock.py`. Append and size-check/rotation now execute under one stable sibling lock; snapshot reads are coordinated with writers/rotation.
- [x] Kept the existing bounded metadata allowlist and endpoint path redaction. Diagnostics remain best-effort: lock timeout or filesystem errors are swallowed rather than interrupting authoring.
- [x] Added `tests/test_runtime_diagnostics_process.py`: six spawned writers append 150 unique complete JSONL rows; rotation checks active-file bounds, valid JSONL and snapshot behavior.
- [x] Added the focused test to Linux Adapter CI and Windows storage CI, plus compile coverage.
- [ ] Exact-HEAD Linux and Windows CI must pass before this item is closed. SQLite WAL/SHM restore recovery remains intentionally fail-closed and is not changed here.


## 2026-12-22 — RuntimeDiagnostics exact-HEAD CI close-out

- [x] Exact HEAD `4763d45fca2d653867df345fc214e2ae9484bf3e`: Adapter PR run `51149062165` passed; Linux Adapter job `157964419817` and Windows cross-process storage job `157964419129` both SUCCESS.
- [x] Adapter step `Test process-safe RuntimeDiagnostics JSONL` passed on Linux; the Windows job compiled diagnostics and executed the multiprocessing/rotation tests.
- [x] Adapter push run `51149054983` passed; Visual E2E PR run `51149062193` passed (job `157964428591`). This closes RuntimeDiagnostics at that exact HEAD; later commits need their own exact-HEAD CI.

## 2026-12-22 — SQLite restore safety boundary and regression coverage

- SQLite restore remains fail-closed when target `-wal` or `-shm` exists. Never infer stale ownership from age, size or PID file, and never delete sidecars automatically.
- Important limitation: absence of WAL/SHM does NOT prove that no process has the database open (for example, an idle connection in rollback-journal mode). The current sidecar check is conservative, not a complete live-owner detector. A complete protocol requires coordinated maintenance ownership across every Adapter open/close path and cross-platform process tests.
- [x] Added regression coverage for each sidecar variant: restore refuses, preserves database and sidecar bytes, and creates no pre-restore file.
- [ ] Design/implement coordinated maintenance ownership only as a separately reviewed cross-cutting change. Until then require all NovelForge processes closed before restore.


## 2026-12-22 — SQLite lifecycle audit and online-backup regression

- [x] Audited the canonical Adapter lifecycle: Adapter.__init__ creates one SQLiteStore; SQLiteStore enables WAL, sets synchronous=NORMAL, foreign keys and a 5-second busy timeout; Adapter.close() delegates to the store's locked, idempotent close. Schema migration runs during initialization under the store transaction lock.
- [x] Audited standalone CLI paths: backup calls SQLite's online backup API without constructing another Adapter; restore is a separate destructive command gated by --confirm-restore and does not open the target DB through Adapter first.
- [x] Confirmed the restore sidecar check is not a complete live-owner protocol. A file-existence guard cannot prove absence of all live connections. Do not add an exclusive process lock around ordinary Adapter lifetime: that would serialize/block legitimate multi-process authoring. A correct shared-reader/exclusive-maintenance protocol needs a separately designed cross-platform lifecycle primitive and coordinated coverage of every Adapter entry point.
- [x] Added test_online_backup_works_while_adapter_connection_remains_open: create a verified backup while the source Adapter is still open, read the snapshot through a second Adapter, then mutate the source and assert the already-created snapshot remains a consistent point-in-time copy.
- [ ] Exact-HEAD CI for this new online-backup regression is pending. Keep restore documented as requiring all NovelForge processes closed; retain the WAL/SHM refusal and never delete sidecars automatically.


## 2026-12-22 — External memory-pattern review

- [x] Compared Cairn Memory, Summaryception, Memory Graph and DeepLore patterns against the active Adapter schema and Context Builder.
- [x] Confirmed existing foundations: per-message swipe/revision registry and provenance; branch lifecycle invalidation; L1-L6 context; POV-aware knowledge ACL; deterministic prompt ordering; existing chapter/arc/global summaries.
- [x] Identified real gaps: World Info sticky/cooldown/delay/probability/recursion are preserved but not interpreted; current summaries are not per-message dual summaries and do not retain recursive source lineage; no durable background extraction job queue exists.
- [x] Recorded architecture decisions and phased implementation/test plan in `docs/MEMORY_ARCHITECTURE_REVIEW_2026-12-22.md`.
- [x] CI for exact code HEAD `173dcd25327792dbd92fef3559671d13b2bd7409` completed successfully: Adapter + Strict Contract PR run 51154933318; Visual E2E PR run 51154933302; Adapter push run 51154921786. This includes the live-connection online-backup regression.
- [ ] Next code work: P0 stale-extraction lifecycle tests and World Info parity tests; then design durable outbox migration. No memory schema migration was added in this review because job lifecycle, ST turn identity and lineage contracts need to be fixed first.


## World Info plugin audit — 2026-12-22

- [x] Проверены фактические README StatefulLore, DynamicLore, DeepLore, disable-global-lore и SLAYlorebooks; исходная сводка скорректирована там, где она преувеличивала функции источников.
- [x] Сверен текущий L6 World Info path в `novelforge_adapter/context.py`: поддерживаются disable/constant/primary substring/scanDepth/selective secondary logic/order; probability, sticky, cooldown, delay и recursion не исполняются.
- [x] Подтверждено, что FTS5 `fts_narrative` уже существует и синхронизируется lifecycle triggers; это не готовый World Info graph или state-condition engine. Перед отдельной `lore_links` таблицей проверить reuse `ledger.links`.
- [x] Зафиксировано: state conditions — только validated declarative AST; DynamicLore — proposal-first, без прямого overwrite; graph traversal — bounded + ACL на каждом hop; tool lookup — typed read-only с fallback; visibility scope дополняет, но не заменяет POV/knowledge ACL.
- [x] Добавлен P0–P3 порядок без немедленной миграции.
- [x] P0 (частично): добавлены regression tests для всех четырёх ST selectiveLogic режимов и подтверждения, что probability/sticky/cooldown/delay/recursion сохраняются, но пока не исполняются.
- [ ] P0 (остаток): branch/POV isolation, ordering, scanDepth edge cases, invalid resolver behavior and token-budget dropping; затем прогнать exact-HEAD CI.
- [ ] P1: pure-function prototype for state-condition evaluator and dry-run; no schema migration until contract review.
- [ ] P2/P3: proposal integration and optional typed recall only after stale-source and ACL tests.
- Documentation commits: `16651d40a7fc72a8c9d26f9adfe9d7e2f94c245a`, `78d5133c24423292edfbe1be664405efd86843ff`; P0 test commit: `a08875ea5f7ca766624f3a0249335498f1ea9ff5`. Exact-HEAD CI for current HEAD pending; do not mark tests verified until workflow success.

## 2026-12-22 — Unified memory lifecycle / queue / World Info roadmap

Added [MEMORY_LIFECYCLE_QUEUE_RECALL_ROADMAP_2026-12-22.md](docs/MEMORY_LIFECYCLE_QUEUE_RECALL_ROADMAP_2026-12-22.md), consolidating the requested P0–P4 lifecycle/outbox/summary/sticky/recall work with the World Info P0–P3 evaluator/proposal/typed-recall plan. Shared invariants: SQLite remains the only canonical store; all derived tasks carry branch + source message/swipe/revision/hash/state-version provenance; completion revalidates source state transactionally; stale worker output cannot reactivate old canon; ACL is enforced independently of state conditions and on every recall hop. No queue schema, runtime behavior, or DB migration was added in this documentation/design pass.

World Info audit gaps are explicitly open: branch/POV isolation, final emitted order, scanDepth edge cases, resolver failure, and token-budget semantics. `tokenBudget` is preserved by import/export but the existing Context Builder currently enforces the global context budget; authored order is sorted during candidate iteration but final prompt order still needs a regression test. Existing `sticky` is preserved but not executed.

Exact HEAD `6e75890d81fde643947de516282d1f5e173ea223` now has confirmed CI:
- Adapter push `51160164698`: Adapter/full regression, compatibility checker, contract smoke and Windows cross-process storage all SUCCESS.
- Adapter PR `51160178132`: Adapter/full regression and Windows storage SUCCESS.
- Visual E2E `51160177954`: responsive UI and provider catalog/VRAM E2E SUCCESS.
This closes the previous pending-CI note for that HEAD only; new roadmap tasks remain open. PR #3 remains open/unmerged; `main` untouched.

### World Info P0 implementation update — 2026-12-22

- [x] Runtime now preserves authored World Info `order` in the final Context Pack ordering (not only during activation iteration).
- [x] Runtime enforces the book-level `tokenBudget` independently of the global context budget; invalid/missing values retain the existing global-budget-only behavior. Entries rejected by this cap report `world_info_budget_dropped`.
- [x] Added regressions for branch-scoped project metadata, final output order, global scanDepth=0 with per-entry override, resolver exception fail-closed behavior, and independent World Info token budget.
- [x] Exact-HEAD CI for runtime/order/token-budget HEAD `e0ba662c8683be30d846e6467f9ee4fa1eeefbb1`: Adapter Push `51163660195`, Adapter PR `51163672442`, Visual E2E `51163672391` all SUCCESS.
- [x] Added scanDepth malformed/bool/negative/oversized boundary regression in commit `7c79fd63dd5bea109172675477f87bb60d22df1d`; exact-HEAD CI for this newest test commit is pending.
- [ ] Remaining World Info P0: direct POV/secret isolation test proving L6 cannot bypass L4 ACL; missing/invalid resolver variants; global-budget interaction and NEVER_DROP/ACL invariants.
- No schema migration was introduced. Sticky/cooldown/delay/probability/recursion remain preserved but not executed.
### State Condition Evaluator prototype — 2026-12-22

- [x] Added pure module `novelforge_adapter/state_conditions.py` with v1 JSON AST, exact allowlisted paths, strict type behavior, bounded depth/node count, and operators `eq/ne/in/not_in/gt/gte/lt/lte/and/or/not`.
- [x] Missing paths return false (including negative operators); unknown paths/operators, malformed AST and complexity-limit violations raise `ConditionValidationError`.
- [x] Added `tests/test_state_conditions.py` for boolean composition, type strictness, missing paths, malformed inputs and bounds.
- [ ] Not wired into World Info or Context Builder yet; no database migration and no ACL behavior is delegated to this evaluator. Callers must independently enforce branch/POV/knowledge ACL.
- [ ] Exact-HEAD CI pending; no test pass is claimed yet.

## 2026-12-22 — World Info ACL / resolver / budget regressions

- [x] `build_context()` now validates the World Info resolver result as an object containing an entries list; absent, throwing, or malformed resolver results fail closed. Non-object entry items are discarded before sorting/activation.
- [x] Added a direct L4 ACL regression: a secret known only by Bob contains a Lorebook keyword, but Alice's context contains neither the hidden L4 fact nor the World Info entry it could otherwise activate.
- [x] Added missing-resolver and malformed-result cases (non-object result, missing entries list, malformed entry items).
- [x] Added global-budget interaction coverage: allowed `NEVER_DROP` secret/promise facts survive a tiny global budget; a hidden secret remains excluded by ACL; lower-priority World Info is dropped by the global budget.
- [ ] These tests are committed but exact-HEAD CI is not yet available. Do not mark the P0 suite complete until Adapter/Windows and Visual E2E checks pass.
- [ ] Remaining World Info P0 review: ensure ACL coverage for summary redaction and inspect the final reason codes/order under mixed budget pressure.
- [ ] State Condition dry-run remains a separate follow-up: first extract one pure World Info activation/selection function used by both Context Builder and dry-run; do not wire `state_conditions.py` into World Info yet.
- [ ] Lifecycle stale-result P0 remains open. Existing `on_swipe`, `on_swipe_delete`, `on_edit` invalidate projections, but no durable worker completion/apply API exists to prove stale asynchronous output is rejected. Define/test the source identity fence before adding an outbox migration.

## 2026-12-22 — Shared World Info activation and stale-result lifecycle tests

- [x] Extracted the pure activation path to `novelforge_adapter/world_info.py`. `select_world_info_entries()` is now the single selector used by `ContextMixin.build_context()`; `dry_run_world_info()` delegates to the same evaluator and reports UID/order/activated/reason/content without mutation.
- [x] Kept the evaluator separate from `state_conditions.py`; no direct World Info integration, no provider call, no database access and no schema migration.
- [x] Added parity tests covering deterministic order, constant/keyword/disabled/no-match decisions, Context Builder vs dry-run selection, malformed book input and input immutability.
- [x] Added three delayed-result regression tests. Each captures the branch state version and source identity, performs swipe/edit/delete, then attempts the late `orchestrate()` write using the captured version. The stale completion is rejected with `VersionConflict`, and the post-lifecycle projection remains inactive/invalidated/tombstoned.
- [ ] Scope note: these tests exercise the existing transactional `orchestrate()` write gate, not a durable background worker/outbox (none exists yet). Before outbox implementation, completion must also compare message current swipe/revision/hash and branch identity inside the same transaction as apply; do not rely on an earlier read.
- [ ] Exact-HEAD Adapter Linux/Windows and Visual E2E CI required for the new code/tests. No pass is claimed until those workflows complete.
- [ ] Dry-run is currently a pure Python engine API, not an HTTP/UI endpoint. Expose it to UI only after a permission-aware API contract is designed; it must receive only POV-authorized scan text.
- [x] Strengthened the L4 ACL test: the keyword now appears in an off-screen Bob-only Event as well as a Bob-only L4 secret. Context Builder must filter the event before scan-text construction; Alice's World Info selection remains empty for that keyword.

### Exact-HEAD validation status — d85b703b1d27f92fba96ebe5f8a5d196b334cda7

- Adapter Push run `51175152037`: in progress at documentation close-out.
- Adapter PR run `51175162234`: in progress.
- Visual E2E run `51175162231`: in progress.
- These runs include the shared World Info selector/dry-run and the swipe/edit/delete delayed-result regression tests. Do not mark them passed until all three exact-HEAD workflows conclude successfully.
- PR #3 remains open/unmerged; `main` untouched.


## 2026-12-22 — P0 source-identity fence strengthened

- [x] Hardened `orchestrate()` inside its existing `BEGIN IMMEDIATE` transaction: reject a source whose swipe differs from the message's current swipe; reject an existing message revision whose lifecycle is not active; reject a deleted current revision (tombstoned) even if the caller supplies a fresh branch state version.
- [x] Added fresh-version regressions for late completion after swipe and delete. These specifically prove that refreshing `expected_version` cannot authorize an old swipe or resurrect a deleted source.
- [x] The earlier stale-version tests for swipe/edit/delete remain. The edit path also rejects an old revision because it is lower than the message's current revision.
- Commits: orchestration fence `0d9588f057d8f0c7aa2e26c7a9a9c5d6aced08d3`; regression tests `84a20ab6a3c21996757c7f95e31f27a64ce021df`.
- [ ] Exact-HEAD CI for `84a20ab6a3c21996757c7f95e31f27a64ce021df` pending. No pass claimed.
- Boundary: this hardens the synchronous transactional apply API; there is still no durable worker/outbox or independent worker-completion API. A future worker must carry immutable source identity and captured state version, and must call the guarded apply path without replacing its captured version with a fresh one. Existing revision hash/payload collisions are rejected; task-level hash validation and queue idempotency remain part of P1.
- No schema migration. PR #3 remains open/unmerged; `main` untouched.


### Compatibility refinement — first-seen swipe candidates

A follow-up review found that rejecting every incoming swipe that differs from `messages.current_swipe_uid` would break the existing multi-swipe ingestion contract: a new, previously unseen swipe can be persisted as a candidate before the host's explicit selection transition. The guard was narrowed to reject only replay of a **previously persisted** swipe when another swipe is current; first-seen candidates remain ingestible. The existing `test_identical_fact_across_swipes_survives_switch` covers this compatibility path. Commit: `5b91d6d1087161e8d4cef15c449f38294d4d7e44`. Exact-HEAD CI is pending.


### P0 lifecycle transaction revalidation — edit revision race

- `on_edit()` now re-reads `current_revision` after `BEGIN IMMEDIATE` and enforces monotonicity while holding the write transaction. A late edit cannot move revision 3 back to revision 2 after a competing connection commits first.
- `on_swipe_delete()` now reads the current revision inside its write transaction before selecting the replacement swipe's content hash; it no longer relies on a pre-lock revision snapshot.
- Added a deterministic independent-connection regression: an interleaved competing edit advances the message to revision 3 after the first connection's preflight read; the delayed revision-2 edit must raise `VersionConflict` and leave revision 3/state version intact.
- Commits: `817a20f0432813c174e4ec7d3a0f17b1d0afa5e3`, `d925cd86ab6cec54185455034e2e79c3985ece3a`.
- Exact-HEAD CI pending; no pass claimed. No schema migration.


## 2026-12-22 — P0 lifecycle delete/edit/swipe race closure

- [x] Guarded `on_swipe()` and `on_swipe_delete()` after `BEGIN IMMEDIATE`: re-read the current message revision and reject lifecycle transitions if that current revision is tombstoned. A late swipe callback can no longer repopulate `current_swipe_uid` after deletion.
- [x] `on_swipe_delete()` rejects a request whose active and deleted swipe IDs are identical.
- [x] `on_edit()` revalidates revision monotonicity under the write lock. If deletion won the race, a later host edit callback is a no-op: it does not advance the revision/state version or clear tombstones. This preserves the established host callback order where `delete` may be followed by `edit`.
- [x] Added independent-connection interleaving regressions for delete racing with swipe, swipe-delete and edit; added a monotonic revision race regression. Existing source-provenance tests cover stale extraction attempts after swipe/edit/delete, including callers presenting a refreshed branch version.
- [x] Preserved branch snapshot isolation and multi-swipe candidate ingestion. The first full run exposed the valid `delete → edit` callback sequence in `test_parent_lifecycle_does_not_mutate_child_snapshot`; implementation was refined to ignore that late edit rather than reject it.
- Commits: `3c01020b701077a94f76eac348d13cccac05f2a1`, `7d95f0eea59d14f5ba32b7bf8a655f95e823b550`, `deaf7de004bf363e6565edf2a1948b32634e0b32`, `4f8ec5562eabe6cd29ca902a02c8556961d20b83`.
- Exact code/test HEAD `4f8ec5562eabe6cd29ca902a02c8556961d20b83`: Adapter Push `51180467530` SUCCESS; Adapter PR `51180475375` SUCCESS; Visual E2E `51180475389` SUCCESS. Both Adapter runs passed source provenance, Branch Manager snapshots/isolation, full regression suite, compatibility checker and contract smoke check. Windows cross-process tests passed in both.
- P0 synchronous lifecycle fences are covered by the full CI matrix. P1 queue schema/service/JSONL bridge are implemented in Schema 0.1.23; the host runner is now added as a first integration slice, with exact-HEAD CI and live ST/provider verification pending.
- PR #3 remains open/unmerged; `main` untouched.


## P1 design-only deliverable — Durable Memory Queue contract (historical design checkpoint; superseded by implementation below)

- [x] Added `docs/DURABLE_MEMORY_QUEUE_CONTRACT_PROPOSAL_2026-12-22.md`: source identity envelope, idempotency key, one-table outbox shape, state machine, lease/CAS rules, claim/compute/complete boundary, retry/quarantine, lifecycle cancellation, branch isolation, retention proposal, additive 0.1.23 migration policy and acceptance tests.
- [x] Explicitly keeps worker output as a validated Proposal; accepted Canon still requires existing explicit Proposal → Approve → Apply.
- [x] No schema table, migration, worker, provider call or runtime behavior added. Current schema remains 0.1.22.
- [ ] Product decisions required before implementation: initial task types, input/result byte and depth caps, retention periods, lease/heartbeat/timeouts, Proposal creation transaction boundary, message FK/delete semantics and manual replay UX.
- Proposed retry defaults (5 attempts; 5s→15m bounded exponential backoff) and retention candidates (completed 30d, cancelled 7d, quarantined 90d) are proposals only, not approved behavior.


## 2026-12-23 — P1 Durable Memory Queue implementation-readiness audit

- [x] Inspected `LifecycleMixin.on_delete()`: it tombstones projections/revisions and clears the message's active pointer; it does not physically delete the `messages` row.
- [x] Inspected current message/revision FK declarations: no cascade is present. Recommended outbox FKs are explicit `ON DELETE RESTRICT`, including branch ownership; no cascading deletion of queue/audit data.
- [x] Inspected Branch Manager: fork/snapshot/cherry-pick are present; no branch-delete API was found. Treat branch deletion as unsupported until a separately designed archival/purge lifecycle exists.
- [x] Inspected Canon Proposal API: proposal creation requires an immutable Candidate draft, validates records, deduplicates by source draft/hash and owns a transaction/version bump. Therefore the initial queue task should extract from an existing immutable Candidate, not arbitrary host chat.
- [x] Identified transaction integration issue: current Proposal insertion opens its own transaction. Atomic outbox completion + Proposal creation requires a transaction-aware internal helper; otherwise define a durable result-ready/promotion phase with idempotent recovery.
- [ ] Obtain approval for conservative first-slice defaults recorded in `docs/DURABLE_MEMORY_QUEUE_CONTRACT_PROPOSAL_2026-12-22.md` (Candidate-only task; 256 KiB input / 128 KiB result; JSON depth 12; 120s lease / 30s heartbeat / 15m hard timeout; retry 5; 30d completed / 7d cancelled / 30d quarantined; atomic Proposal boundary; explicit admin replay).
- Historical status at this checkpoint: implementation had not started. This line is superseded by the completed Schema 0.1.23 migration, queue service, lifecycle cancellation, JSONL bridge and SillyTavern runner sections below.
- Current schema remains 0.1.22. No code/schema behavior changed in this audit. PR #3 remains open/unmerged; `main` untouched.


## 2026-12-23 — P1 Durable Memory Queue schema 0.1.23

- [x] Owner approved Candidate-only task scope and conservative caps/lease/retry/retention defaults.
- [x] Added additive `memory_outbox` table with RESTRICT FKs, branch/source ownership trigger, immutable task identity, idempotency uniqueness, bounded JSON payloads, state constraints and transition guard.
- [x] Added four indexes and structural-verifier requirements.
- [x] Added `_mig_0123`, schema/release bump to 0.1.23, and matching fresh-install SQL.
- [x] Added dedicated fresh/upgrade/idempotency/branch-isolation/FK/state-machine/payload-bound/migration-rollback tests; advanced migration test version expectations.
- [ ] Verify exact-HEAD Adapter and Visual E2E workflows. No worker/lease API/provider call is enabled yet; next implementation slice is transactional queue service plus Candidate-to-Proposal atomic completion.
- PR #3 remains open/unmerged; `main` untouched.
## 2026-12-23 — P1 queue runtime service

- [x] Added `MemoryQueueMixin`: immutable Candidate snapshot enqueue, deterministic idempotency, bounded payload/depth validation, transactional claim, lease token, 120s heartbeat, 15m hard deadline, five-attempt retry/backoff, quarantine, stale-source cancellation and terminal retention.
- [x] Queue completion validates worker records and atomically creates pending Canon Proposals + marks the outbox task completed; it does not mutate Ledger/accepted Canon.
- [x] Refactored Canon Proposal insertion to optionally join the caller transaction while preserving existing standalone transaction behavior.
- [x] Added queue service tests for idempotency, retry, lease rotation, atomic Proposal completion, stale-version cancellation and two-connection claim serialization.
- [ ] Exact-HEAD Adapter + Windows + Visual E2E CI remains pending. No provider worker or automatic scheduler is enabled; next slice is worker host integration, explicit quarantine replay lineage and lifecycle-triggered eager cancellation.

- [x] Added explicit `replay_quarantined_memory_task()`: new task UID/idempotency generation, source revalidation, `replay_of_task_uid` + `replay_actor` lineage; original quarantine row remains immutable in identity/status.
- [x] Retention respects replay lineage and does not purge a quarantined parent while a child task remains.


- [x] Integrated eager cancellation into on_swipe, on_swipe_delete, on_edit and on_delete inside each existing lifecycle transaction; leased tasks lose their lease token/deadline atomically with cancellation.
- [x] Added regression proving on_edit cancels an already leased task and its worker cannot heartbeat afterward.

- [x] Added terminal row immutability, mandatory lease heartbeat + hard deadline, result/hash pairing, terminal timestamp/reason checks, and replay-parent/actor pair constraints.


## 2026-12-23 — P1 Durable Memory Queue 0.1.23 verified

- [x] Exact tested HEAD: `d2241019363f6d4bcc7d46a3cff9cb60ef140fd1`.
- [x] Adapter Push run `51188618205` — SUCCESS (includes full regression suite, compatibility checker, contract smoke and Windows cross-process storage).
- [x] Adapter PR run `51188626612` — SUCCESS.
- [x] Visual E2E run `51188626672` — SUCCESS.
- [x] Schema migration test and dedicated queue suite pass: fresh install, 0.1.22→0.1.23 upgrade, migration rollback, FK RESTRICT, branch/source provenance, payload limits, idempotency, state machine, hard deadline, retry/backoff, max-attempt quarantine, replay lineage, eager lifecycle cancellation, atomic Proposal completion and concurrent independent-connection claim.
- [x] Rechecked legacy schema-version assertions across the workflow's test files and updated remaining 0.1.22 expectations to 0.1.23.
- Boundary: no provider worker/scheduler is launched. Queue storage/service is ready; host worker/provider integration remains the next slice. Worker output remains pending Canon Proposals only.
- PR #3 remains open/unmerged; `main` untouched.


## 2026-12-23 — P1 SillyTavern JSONL queue bridge

- [x] Exposed Adapter queue operations through `sillytavern-server-plugin/worker.py`: enqueue, claim, heartbeat, retry, quarantine, complete, cancel stale tasks and replay quarantined tasks.
- [x] Added persistent-worker integration regression covering Candidate enqueue, claim, heartbeat, completion, quarantine and replay through JSONL requests.
- [x] Exact code HEAD `c4538326d071b900854763975cc0057f76a7f7cf`: Adapter Push `51189351068` SUCCESS; Adapter PR `51189366689` SUCCESS (including Windows cross-process storage). Visual E2E `51189366819` was still in progress at documentation update.
- Boundary: this is the local control bridge, not an autonomous worker loop. SillyTavern/provider-side polling and model invocation remain disabled; provider work must run outside SQLite transactions.


## 2026-12-23 — P1 SillyTavern Memory Queue Runner (implementation slice; CI pending)

- [x] Added `sillytavern-server-plugin/memory-runner.mjs`: serial claim/poll loop, separate inference child, 30s heartbeat, lease-loss result fencing, retry/quarantine/complete dispatch and shutdown lease expiry.
- [x] Added `memory_inference.py`: shared NovelForge provider factory/client, Candidate-only extraction prompt, bounded JSON-array response and no SQLite access.
- [x] Added queue operations to the server-plugin RPC allowlist; provider config path supports `NOVELFORGE_PROVIDERS_PATH`, with KoboldCPP environment fallback through the existing loader.
- [x] Added Node runner tests (completion, malformed output quarantine, lease-loss fencing) and fake-provider Python tests; wired both into Adapter CI.
- [x] Documented runtime behavior and exact boundaries in the queue contract and SillyTavern plugin README.
- [ ] Exact-HEAD Adapter Push/PR, Windows storage and Visual E2E CI pending.
- [ ] Pin provider/model/config fingerprint in task identity before production use; currently provider resolution occurs when the child starts, so a retry after provider hot-swap can use a different model.
- [ ] Add operator enable/disable/status controls; runner currently starts automatically with the server plugin and runs serially.
- [ ] Verify live SillyTavern 1.19.1 + Windows + KoboldCPP 1.126 cancellation/abort and LM Studio compatibility.
- PR #3 remains open/unmerged; `main` untouched.


### Verified host runner slice — exact code/test HEAD 2026-12-23

- [x] `sillytavern-server-plugin/memory-runner.mjs` serially polls/claims the SQLite outbox via the JSONL worker, renews leases every 30 seconds, fences lease-loss results, and routes completion/retry/quarantine.
- [x] `sillytavern-server-plugin/memory_inference.py` runs provider inference in a separate child through the shared provider factory/client; no SQLite connection or second store is created.
- [x] Added fake-provider Python tests and Node tests for successful completion, malformed-output quarantine and lease-loss cancellation; wired them into Adapter CI.
- [x] Exact code/test HEAD `e642ddeb43163e0a066ea3a8230898067aa1c04e`: Adapter Push `51192106662` SUCCESS, Adapter PR `51192116195` SUCCESS, Visual E2E `51192116157` SUCCESS; Windows cross-process storage PASS.
- [ ] Provider/model fingerprint pinning across retries remains open; current provider config is resolved when the child starts.
- [ ] Runtime enable/disable/status controls and live ST/KoboldCPP/LM Studio verification remain open.


## CI follow-up — 2026-12-23

- [x] Устранено последнее обнаруженное hardcoded ожидание Adapter 0.1.23 в behavioral runner contract test; теперь тест ожидает `0.1.25.0-rc1`.
- [ ] Дождаться exact-HEAD CI после этого исправления; до успешного завершения не считать Adapter release gate закрытым.
- [ ] После CI добавить отдельные тесты для replay legacy-unpinned task (явное безопасное перепривязывание) и сохранения strict pin при replay; проверить source/lineage validation для Summary projections.
- [ ] Проверить локальную сетевую поверхность Runner endpoints и зафиксировать local-only/auth guard, если SillyTavern может быть доступен из LAN.


## CI и дополнительные проверки — 2026-12-23 (обновление)

- [x] Visual E2E run `51262503832` — SUCCESS.
- [x] Windows cross-process storage job в run `51262503969` — SUCCESS.
- [x] Найдена и устранена ещё одна устаревшая версия в `tests/test_sillytavern_worker.py`: ожидания schema/release обновлены с 0.1.23 на 0.1.25 / 0.1.25.0-rc1.
- [x] Усилена Summary Lineage: связь Chapter → Scene теперь требует реального соответствия `writing_scenes.scene_uid` и `writing_scenes.chapter_uid`; одинаковая branch принадлежность больше не считается достаточной.
- [ ] Adapter job run `51262503969` завершился failure только на пяти тестах SillyTavern worker из-за устаревшего version assertion; исправление опубликовано, нужен новый CI на HEAD.
- [ ] Добавить изолированные regression tests для Summary Lineage: правильная пара Chapter/Scene, Scene из другой Chapter (reject), другая branch (reject), cycle (reject).
- [ ] Добавить явные replay tests: legacy_unpinned → явный новый strict pin; strict-pinned replay сохраняет исходный pin.
- [ ] Отдельно проверить World Info → L4 ACL, отсутствующий/некорректный resolver, runner endpoint network exposure и lifecycle stale-result race.
- [ ] Автоматическая генерация Summary, очередь rebuild и инъекция Summary в Context Builder остаются незавершёнными; текущая реализация — persistence/API/validation/lineage foundation.



## 2026-12-23 — External landscape and runtime compatibility review

- [x] Reviewed current public releases on 2026-12-23: KoboldCpp 1.127 (2026-12-21), LM Studio 0.4.31 (2026-12-19), SillyTavern 1.20.1 (2026-12-20).
- [x] Compared Novel Studio, Quillgon, NovelCraft, Nexus 0.7.5, VectFox 4.0 and Foliantica; recorded feature-level lessons, maturity/license caveats and adoption boundaries in `docs/PROJECT_LANDSCAPE_2026-12-23.md`.
- [x] Updated README release header/status to Adapter 0.1.25.0-rc1 / Schema 0.1.25 and linked the landscape report.
- [x] CI failure in run `51267178905` traced to seven stale `0.1.23` assertions in `tests/test_adapter_015_migration.py`; updated all seven to `0.1.25` in commit `3b07e3f626caea70e21cdc1c5d591d7e400e16b2`.
- [ ] Exact-HEAD Adapter runs `51277264956` and `51277253790` must finish green; Visual E2E `51277264902` is queued at documentation time. Do not infer pass from queued/in-progress status.
- [ ] Add compatibility matrix for SillyTavern 1.19.1 and 1.20.1; live Windows tests still required before user runtime upgrade.
- [ ] Add SillyTavern 1.20.2 to the compatibility matrix: verify patch application and runtime smoke on 1.20.2 alongside 1.20.1; live Windows tests still required before user runtime upgrade.
- [ ] Inspect provider pin identity for KoboldCpp 1.127 `--ple/--shard` auxiliary model shards; pin model artifact + shard identity across retries and add hot-swap regression.
- [ ] Add LM Studio 0.4.31 checks for model discovery, reasoning controls, structured output, streaming, cancellation and long-context behavior.
- [ ] P1 design candidates from external review: Obligations Ledger/payoff lifecycle; ripple/impact diff preview; point-in-time character knowledge matrix; deterministic style checks; expanded Estaran fixtures.
- [ ] P2 candidates: optional SQLite FTS5 trigram side-index benchmark; RU/UK/EN retrieval evaluation corpus; serializer benchmarks for optional orjson/msgspec. No new dependency enabled by this review.
- [ ] Pydantic and Snowball stemming are not added: JSON Schema remains the public contract; stemming needs per-language precision/recall evidence, particularly for Ukrainian.
- [ ] External graph/vector stores (Neo4j/Qdrant) remain non-canonical and non-required. No second database is introduced.



## 2026-12-23 — Schema assertion sweep follow-up

- [x] First corrected migration suite now passes in CI: `tests/test_adapter_015_migration.py` reached "All Adapter 0.1.25 migration tests passed" in run `51277264956`.
- [x] The same run exposed the next stale assertion in `tests/test_adapter_017_writing_hierarchy.py` (SCHEMA_VERSION and fresh DB marker still expected 0.1.23); all five 0.1.23 literals in that file were updated to 0.1.25 in commit `50d7eadcea6d3fe22a67fb7d9e68e2e7c2827a59`.
- [x] Repository test directory enumerated; no additional current-branch `0.1.23` matches were returned by GitHub code search, but the full CI remains the authority because search indexing may lag.
- [ ] Exact-HEAD CI after `50d7ead` and documentation updates is still running; verify all migration/hierarchy/branch tests before closing the version assertion cleanup.
- [ ] Keep the CI gate open until Adapter tests, Windows cross-process storage and Visual E2E all complete successfully on one current exact HEAD.

- [x] License cross-check correction: Nexus has a checked-in AGPL-3.0 LICENSE, while its README says no open-source license has been granted. The landscape report records this contradiction and requires license/copyleft review before any code reuse.

- [ ] Confirmed code gap: `provider_config_fingerprint()` currently hashes provider id/type, normalized endpoint, model name, timeouts, sampling and capability settings, but not a loaded model artifact digest or KoboldCpp `--ple/--shard` auxiliary-file identity. The outbox pins that fingerprint and model_id only. Design an additive, backward-compatible artifact/shard identity field (when discoverable/configured), then test retry/hot-swap mismatch fail-closed; do not guess a hash from a model display name.



## 2026-12-23 — Third stale schema assertion and CI follow-up

- [x] Run `51277993783` passed the migration suite and writing hierarchy suite, and Windows cross-process storage succeeded; it then exposed four stale `0.1.23` literals in `tests/test_adapter_018_writing_state.py` (snapshot schema marker, current schema assertions, and report label).
- [x] Updated those four literals to `0.1.25` in commit `c1f2001b817bde18030e0c63e1e2ead06bb58fe0`.
- [ ] Exact-HEAD runs `51280880459` and `51280870963` are running; confirm Adapter and Windows jobs after completion. The Visual E2E run `51280880435` was cancelled by a newer run and needs a non-cancelled green result.
- [x] Re-inspected provider pin implementation: inference rejects changed provider ID/type/model/config fingerprint, and the fingerprint intentionally excludes secrets. It does not include model artifact digests or auxiliary shard/PLE file identity; the gap is confirmed.
- [ ] Artifact identity extension remains design work: support operator-supplied, validated SHA-256 identities for the loaded model and auxiliary files, include them in the non-secret fingerprint, retain compatibility for existing providers, and test missing/changed identity fail-closed where artifact pinning is required. Do not claim runtime auto-discovery of shard hashes.


### CI follow-up — 2026-12-23 (run 51293479312)

- [x] `tests/test_adapter_019_writing_drafts.py` now passes on the latest Adapter run after updating stale 0.1.23 assertions.
- [x] The same run exposed the next stale release assertion in `tests/test_adapter_0110_writing_context.py` (line 239): expected schema/release 0.1.23 / 0.1.23.0-rc1. Updated to schema 0.1.25 / release 0.1.25.0-rc1 in a follow-up test-only commit.
- [x] Visual E2E run `51293479209` completed SUCCESS on the same workflow batch.
- [ ] Consolidated Adapter run after the writing-context assertion fix is pending; no claim of full Adapter success until it completes.
- Confirmed passing in run `51293479312`: Windows cross-process storage; migration and memory queue schema; record dependency ingestion; writing hierarchy; writing state; Estaran reference fixture; writing-draft/acceptance tests; Node memory runner tests. Adapter job then stopped at the stale writing-context version assertion.

## 2026-12-23 — Повторная проверка реализации и CI (HEAD 631958d688be)

- [x] Повторно проверен PR #3: открыт, не объединён; base `main`; HEAD рабочей ветки совпадает с 631958d688be1a3bde8c3738af20f2106344058a.
- [x] Exact-HEAD Adapter run `51344025748`: Adapter tests SUCCESS и Windows cross-process storage SUCCESS.
- [x] Exact-HEAD Visual E2E run `51344025678`: SUCCESS.
- [x] Подтверждено по исходникам: provider pinning уже включает необязательные `model_artifact_sha256` и упорядоченный `auxiliary_artifact_sha256s` в fingerprint; отдельные тесты покрывают digest, изменение порядка, legacy fingerprint и отказ на некорректном digest. Это больше не следует учитывать как отсутствующую реализацию.
- [x] Подтверждено: Summary Projection persistence/read, current accepted-draft pointer + SHA-256 проверки, chapter→scene lineage и Summary Context injection существуют.
- [ ] **P0 остаётся открытым:** автоматическая генерация Summary и rebuild не реализованы. `memory_outbox.task_type` в SQLite ограничен `extract_proposals_from_candidate`; текущие queue completion и inference subprocess работают только с extraction/Canon Proposals.
- [ ] Следующий кодовый пакет: Schema 0.1.26 — транзакционная перестройка outbox с сохранением всех существующих extraction rows, replay lineage, provider pins, lease/status, индексов и триггеров; отдельный Accepted-Draft Summary task envelope без фиктивных message/swipe полей; task-specific source-current checks; strict inference dispatch; атомарная запись Summary Projection + completion под действующим lease; lifecycle cancellation и stale-result fencing.
- [ ] До закрытия P0 обязательны: migration preservation/rollback, mixed-task claim, idempotency, provider pin mismatch, malformed/oversized result quarantine, accepted-pointer replacement race, edit/swipe/delete cancellation, atomic rollback, two-connection lease race и Linux/Windows CI на одном exact HEAD.
- [ ] Provider artifact digests остаются operator-supplied: это fingerprint pinning, а не независимая проверка фактически загруженных файлов на удалённом/provider host.
- [ ] Не добавлять UI-кнопки Summary generation/rebuild до завершения backend contract и end-to-end проверок.
- PR #3 остаётся open/unmerged; `main` не изменён.


## 2026-12-23 — Durable Summary generation 0.1.26 implementation (verification pending)

- [x] Adapter release/schema advanced to 0.1.26; migration 0.1.26 rebuilds the existing outbox transactionally and preserves task/replay/provider/lease/result fields, then recreates indexes and state/source/identity triggers and runs foreign_key_check.
- [x] SQL task identity separates Candidate extraction provenance from Summary accepted-Draft provenance; Summary has NULL message/swipe/revision fields and scene/chapter-only scope.
- [x] Added task-specific Summary source-current validation and bounded/idempotent enqueue with strict provider pinning.
- [x] Added worker JSONL enqueue operation and inference dispatcher for `extract_proposals_from_candidate` and `generate_summary`.
- [x] Added atomic Summary Projection + outbox completion under the active lease; Candidate extraction still creates Canon Proposals through its original completion path.
- [x] Added dedicated Summary queue tests for idempotency, successful completion, stale accepted-pointer cancellation and transaction rollback, plus inference dispatch tests.
- [ ] **Verification pending:** run full Adapter suite, migration tests, Compatibility Checker, Windows cross-process storage, Visual E2E and exact-HEAD CI. Do not mark this package release-ready until all pass.
- [ ] Add a populated 0.1.25 → 0.1.26 migration preservation fixture (including replay links, leased row and provider pin) and concurrent lease/completion race tests if not already covered by the existing suite.
- [ ] Eager accepted-Draft lifecycle cancellation and durable chapter rebuild scheduling remain open. Claim/heartbeat/completion fences are authoritative but do not yet proactively cancel every Summary task on every acceptance transition.
- [ ] UI controls remain gated until backend verification and rebuild scheduling contract are closed.

Implementation contract: [docs/DURABLE_SUMMARY_QUEUE_0.1.26.md](docs/DURABLE_SUMMARY_QUEUE_0.1.26.md).

## 2026-12-23 — 0.1.26 release assertion sweep (current HEAD follow-up)

- [x] Updated the five stale adapter_release expectations in tests/test_sillytavern_worker.py from 0.1.25.0-rc1 to 0.1.26.0-rc1 (commit 7875006f9e7eec5c85329f2688aca1b2898120db). The previous exact-HEAD Adapter run stopped at this setup assertion before Summary Queue, inference and migration suites ran.
- [x] The same previous CI batch passed Visual E2E and Windows cross-process storage; this does not substitute for a green Adapter run.
- [ ] Re-run exact-HEAD Adapter workflow and confirm worker bridge, inference, Summary Queue, migration, full regression, compatibility and contract smoke all execute and pass.
- [ ] Add a populated 0.1.25 → 0.1.26 migration preservation test covering leased/retry rows, replay lineage, provider pin and foreign-key integrity. Existing 0.1.22 migration coverage is not equivalent.
- [ ] Add deterministic independent-connection lease/heartbeat/completion race tests and explicit Summary task eager cancellation/rebuild scheduling tests.
- [ ] Do not mark 0.1.26 release-ready or Summary automation complete until these gates pass. Implementation is present; verification and lifecycle scheduling remain open.
- [ ] Search the complete branch for stale 0.1.25 test expectations and historical documentation. Historical entries remain historical; current-version assertions and current-state docs use 0.1.26. Do not blindly replace migration fixtures or history.

### 2026-12-23 CI follow-up — migration test release assertion

- [x] Fixed `tests/test_adapter_015_migration.py` current-release assertions from 0.1.25 to 0.1.26 (commit `baab303079023f79045bf9d96e0febdecb719691`). The legacy fixture remains at 0.1.4 intentionally; it tests the historical upgrade path and must not be relabelled.
- [ ] Confirm the rerun of Adapter workflow `51352705396` completes. The previous run passed worker, inference, Summary Queue and runner tests, then stopped at the stale 0.1.25 assertion in this migration test.
- [ ] After the full workflow passes, add dedicated populated 0.1.25 outbox migration coverage; the existing legacy 0.1.4 migration test is not a substitute.

## 2026-12-23 — Adapter CI follow-up and Summary completion race

- [x] Completed review of Adapter run `51352705396`: Windows cross-process storage passed; Adapter failed at `tests/test_adapter_017_writing_hierarchy.py` because its current-version assertions still expected 0.1.25. All earlier steps, including Schema 0.1.26 and Summary Queue 0.1.26, passed.
- [x] Updated the hierarchy test's current-release assertions and status text to 0.1.26 (commit `88af28019b5e969f2367171bdc4293663dc4a458`). Historical migration input versions and the 0.1.4 fixture remain unchanged.
- [x] Added a two-connection/two-worker race regression: both workers attempt to complete the same leased Summary task; exactly one may commit, the other must receive a lease conflict, and only one projection may exist (commit `4d7ea2c764c267fd47fb952a8614d551e78926e8`).
- [ ] Exact-HEAD Adapter and Visual E2E CI for the two commits above is not yet confirmed green. Do not mark the release fully verified until all remaining workflow steps, full regression, compatibility checker and contract smoke have run.
- [ ] Remaining P0: create a populated 0.1.25 database migration fixture with a parent/child replay pair, active lease, provider pin, result/status metadata, and verify all fields plus foreign keys after 0.1.26 migration. Current 0.1.26 schema tests prove fresh schema and queue behavior but do not yet prove preservation of populated 0.1.25 rows through the rebuild.
- [ ] Remaining P0: test and wire proactive cancellation of pending/retry/leased Summary tasks when the accepted Draft pointer is replaced or a scene/chapter is edited, moved, archived, split or merged. Completion-time source fencing exists; do not confuse it with eager cancellation.
- [ ] Remaining P1: inspect chapter-summary scheduling. Current Summary Queue supports explicit scene/chapter enqueue and accepted-source fencing; automatic chapter Summary rebuild after scene acceptance/change is not yet demonstrated. Implement only after identifying a safe transactional scheduling hook and preserving the no-stale-result rule.
- [ ] UI follow-up remains gated behind backend correctness: fix the known toolbar overflow, revision-row clipping, AutumnNote toolbar compression and Scene/Canon save-control overlap; then run keyboard, zoom/reflow, mobile, DPI, forced-colors, reduced-motion and contrast checks.

## 2026-12-23 — Eager Summary cancellation on accepted Draft replacement

- [x] Added transactional cancellation of pending, retry-wait and leased `generate_summary` tasks for the same branch/target when `accept_draft()` moves the accepted pointer to a new Draft. Lease fields are cleared and cancellation is committed atomically with acceptance; final completion source validation remains in place as the race-safe authority.
- [x] Updated the accepted-pointer replacement regression to assert immediate cancellation and rejection of the stale worker completion. Added independent-connection concurrent completion coverage in the same 0.1.26 test module.
- [ ] Exact-HEAD CI has not yet confirmed these latest code changes. Do not claim test success until the workflow executes the Summary Queue, migration, hierarchy, full regression and contract gates.
- [ ] This does not yet prove automatic chapter Summary rebuilding after scene edits. Scene acceptance currently cancels obsolete Summary tasks for that scene; chapter-level regeneration needs an explicit, valid source contract and must not fabricate a chapter Draft or summarize stale chapter text.
- [ ] Populated 0.1.25 migration fixture with replay/lease/provider pin remains open; UI fixes remain gated behind backend verification.

## 2026-12-23 — Continued Adapter release-assertion sweep

- [x] Adapter run `51355076599` passed the previously failing Writing hierarchy 0.1.26 step and then exposed another stale current-schema assertion in `tests/test_adapter_018_writing_state.py` (snapshot expected 0.1.25). Updated the snapshot assertion to 0.1.26 (commit `ed0cb1eb632242d8ec7bb0c932877be052d92fea`).
- [x] Proactively inspected the next Writing Draft test and found three more current-release references in `tests/test_adapter_019_writing_drafts.py`; updated those and its release docstring to 0.1.26 (commit `896fc797c0540cb4819ce82f56fe00474fd5914e`). Historical 0.1.8 migration fixture marker remains unchanged.
- [ ] The CI run `51355076599` is for the earlier commit and cannot verify the latest fixes. Exact latest-head CI is still required; expect the sequential suite to expose any further stale assertions before the full regression gate.

## 2026-12-23 — Adapter CI continued: Writing Context and remaining release assertions

- [x] Adapter run `51355563305` confirmed the previous fixes: Writing state 0.1.26 passed, Writing Drafts test passed, then CI exposed a stale assertion in `tests/test_adapter_0110_writing_context.py` requiring both Schema 0.1.25 and Adapter release 0.1.25.0-rc1. Updated both to 0.1.26 / 0.1.26.0-rc1 (commit `37ec07649bd30134df338f81aa058c419a995672`).
- [x] Swept the remaining sequential Adapter test files for current-release references: corrected `tests/test_adapter_018_character_arc.py`, `tests/test_quick_idea_inbox.py`, and stale migration-test status strings in `tests/test_adapter_015_migration.py`. Historical schema values remain where they represent actual migration inputs.
- [x] The 0.1.26 workflow now has a new Adapter run `51356581564` and Visual E2E run `51356581581` for the latest code HEAD `14441e1022a9fba2c66d6a8c19ed6eb4bfa894d4`; Adapter is queued and Visual E2E in progress at this check.
- [ ] Do not mark full regression green until this exact HEAD runs through the remaining Adapter tests, full regression, compatibility checker and contract smoke.
- [ ] Populated 0.1.25 migration preservation test and automatic chapter Summary rebuild remain open. Eager scene/chapter target cancellation and completion-time fences are not equivalent to automatic chapter projection refresh.
- [ ] UI defect remediation remains pending the backend gate.


## 2026-12-23 — Summary Queue 0.1.26 migration verification

- [x] Add populated historical 0.1.25 → 0.1.26 outbox migration regression: replay parent/child lineage, active lease, heartbeat/deadline, strict provider pin preservation, FK check and structure verification.
- [x] Exact HEAD `b2a97455838858f3eb19402ecc8abbe7859190f2`: Adapter Push `51357702785` SUCCESS; Adapter PR `51357718464` SUCCESS; UI visual E2E `51357718453` SUCCESS. Adapter run includes full regression, compatibility checker and contract smoke; Windows cross-process storage passed.
- [ ] Automatic chapter Summary rebuild from current accepted scene aggregate (manifest + hashes + lifecycle + branch fence + atomic scheduling/completion).
- [ ] Eager invalidation of chapter Summary tasks on scene archive/delete/move/split/merge and branch-local lifecycle changes.
- [ ] Revisit known writing UI layout defects with targeted responsive visual assertions; passing general visual E2E does not prove each reported clipping/overlap defect is fixed.

PR #3 remains open/unmerged; `main` untouched.


## 2026-12-23 — Summary Queue lifecycle close-out (exact HEAD)

- [x] Scene Draft acceptance now eagerly cancels pending/retry-wait/leased chapter Summary work for the parent chapter in the same transaction; lease fields are cleared.
- [x] Regression covers a leased chapter task, scene Draft acceptance, immediate cancellation, stale completion rejection and absence of a Summary Projection.
- [x] Exact HEAD `9bb683684305e17d5f012c2c16c9570635176ad3`: Adapter Push `51359435524`, Adapter PR `51359448451`, and UI visual E2E `51359448359` all SUCCESS. Adapter CI includes Windows cross-process tests, full regression, compatibility checker and contract smoke.
- [ ] Automatic chapter Summary rebuild from a deterministic manifest of current accepted scene Drafts; enqueue atomically with the source mutation and revalidate the full manifest at completion.
- [ ] Eager chapter-task invalidation for scene archive/delete/move/split/merge and branch lifecycle transitions.
- [ ] Targeted visual fixes/assertions for the known writing toolbar, revision row, AutumnNote and Scene/Canon save-button defects.
- [ ] Live provider smoke tests on KoboldCPP and other supported endpoints.

The current chapter hook is invalidation only; it does not generate a replacement Summary. See [Durable Summary Queue 0.1.26](docs/DURABLE_SUMMARY_QUEUE_0.1.26.md) and [user guide](docs/SUMMARY_QUEUE_USER_GUIDE_RU.md).


## README language editions — 2026-12-23

- [x] Added a complete English project README at `README.en.md`.
- [x] Added a Ukrainian project README at `README.uk.md`.
- [x] Updated the Russian root `README.md` to Adapter/Schema 0.1.26 and replaced stale current-version statements with historical context.
- [x] Added language navigation links to all README editions and documented the Summary Queue state consistently.
- [ ] Verify the documentation-only commits with exact-HEAD CI; latest branch HEAD is `1d297eecfbae8ec49985d0ec2f36eda8f5ad12b0`, Adapter Push run `51363537768` is queued.


## 2026-12-23 — External project, module-version and UI research refresh

- [x] Rechecked current branch UI source, visual E2E assertions and exact-HEAD CI. Current code has responsive wrapping for the writing toolbar and revision row, a horizontally scrollable AutumnNote toolbar on narrow screens, and explicit Scene save-row overflow/overlap checks. Exact research baseline HEAD `cce815aa107519d6b027f0ba933971a1779ba902`: Adapter CI and UI Visual E2E SUCCESS. This is not a full WCAG conformance claim.
- [x] Compared current workflows with Novelcrafter, Quillgon, Novel Studio and Foliantica. Findings: keep scene summaries as primary context units; chapter-level rollup should be optional, derived and scene-boundary-aware; use obligation/payoff lifecycle and impact/ripple preview ideas over existing SQLite records; keep author review and one canonical SQLite store.
- [x] Reviewed current SillyTavern summary-extension discussions and VectFox 4.0. Community feedback highlights summary fragmentation when fixed message-count windows split scenes and values human-reviewed scene-end summaries / Side Prompts. These are anecdotal observations, not performance proof. Qdrant remains rejected as a required dependency.
- [x] Version check: Marked 18.4.4 (local 18.4.0), DOMPurify 3.5.2 (local 3.5.1), Lucide 1.95.0 (local SVG sprite metadata 1.92.0), SortableJS 1.15.7 (already current). AutumnNote Plus newer version not confirmed. axe-core 4.14.1 is a test-only candidate, not a runtime dependency.
- [ ] P0 — replace exact local Marked 18.4.0 and DOMPurify 3.5.1 vendor artifacts with verified upstream versions 18.4.4 and 3.5.2; recalculate hashes/SRI/manifest, preserve licenses/static allowlist, and run hostile Markdown/XSS, CSP, parser-output, browser and visual E2E tests. Do not merely change version strings.
- [ ] P1 — evaluate axe-core 4.14.1 in the existing Playwright test environment only. It must not ship to end users, violate CSP, or become a production dependency. Retain manual keyboard, focus, zoom/reflow, forced-colors and screen-reader checks.
- [ ] P1 — implement contextual Scene-at-a-glance beside the editor using existing payloads: chapter breadcrumb, POV, accepted word count, summary freshness and real save/generation status. No new top-level tab or duplicate API request unless measured necessary.
- [ ] P1 — before adding Chapter Summary aggregate task type, revise the source policy: default `scene_summary_rollup` over fresh accepted scene projections; optional `scene_prose_synthesis` from accepted scene Drafts only when explicitly requested. Pin scene order, accepted Draft UID/hash, projection UID/hash/source links and branch version. Missing/stale required scene summary must fail closed or queue scene summary first. One-scene chapters should reuse the scene projection rather than pay for redundant synthesis.
- [ ] P2 — inspect Lucide 1.95.0 for only required missing icons; do not replace the current 41-icon static sprite or add runtime JS without measurable need.
- [ ] P2 — add 320px/360px/390px reflow, 200% zoom, theme-by-theme contrast, focus restoration, forced-colors, reduced-motion and screen-reader acceptance gates; existing 1440/1024/768/390 visual E2E is necessary but not sufficient.
- [x] Detailed findings and sources recorded in `docs/EXTERNAL_RESEARCH_REFRESH_2026-12-23.md`; UI source recheck appended to `docs/UI_UX_AUDIT_2026-12-23.md`.
- PR #3 remains open/unmerged; `main` remains untouched.


## 2026-12-23 — AutumnNote Plus review and scene-summary rollup contract

- [x] Verified that the existing vendor manifest already pins autumnnote-plus 4.3.1 and records SHA-256 for the shipped UMD/CSS. No blind vendor update is needed.
- [x] Reviewed documented editor APIs against NovelForge integration: Markdown import/export is already used; mention/bubble toolbar are configured; code highlighting and Font Awesome auto-injection remain disabled. Keep vendor localStorage autosave disabled to avoid a second persistence path.
- [x] Confirmed desktop toolbar wrapping + mobile CSS horizontal scrolling are intentional; retain toolbarOverflow wrap until responsive regression proves a better single configuration.
- [x] Added build_chapter_scene_summary_rollup_manifest: deterministic, bounded rollup over fresh scene Summary Projections, pinning accepted Draft IDs/hashes and projection IDs/hashes. Missing/stale scene summaries fail closed; one-scene chapter reuses the scene projection without inference. It does not enqueue, persist a chapter projection or create Accepted Canon.
- [x] Added tests for deterministic multi-scene rollup, missing/stale projection rejection and one-scene reuse.
- [x] Exact code/test HEAD 52a58118813e48a52b9dd98bab80a254f9251a74: Adapter CI run 51372338437 SUCCESS (Summary Queue test, full regression, compatibility checker and contract smoke); UI Visual E2E run 51372351590 SUCCESS, including 320×720 and 360×800. No local test run is claimed.
- [x] Added transactional lifecycle invalidation for chapter Summary tasks on scene split, merge and scene move (both source and destination chapters); leased tasks have all lease/deadline fields cleared. Chapter moves between books intentionally do not invalidate a scene-derived rollup because the chapter's scene membership and accepted sources are unchanged.
- [x] Added regression tests for split with a leased chapter task and rejected late completion, merge cancellation, and cross-chapter scene move cancellation. Exact-HEAD CI is pending; do not treat this item as verified until it passes.
- [x] Added a leased-merge race regression: branch-local tombstoning cancels the chapter task, clears every lease/deadline field and rejects late completion. Added a boundary test proving that archiving a scene note does not cancel a chapter Summary task because notes are not accepted prose sources.
- [x] Audited structural lifecycle surface: `writing.py` exposes branch-local tombstoning through scene merge and archive of scene notes/beats, but no public structural archive/delete/restore operation for chapters/scenes. Do not invent a hidden lifecycle API or claim those transitions are implemented; if such operations are added, they must call the same transactional invalidation helper for affected chapter(s) and get dedicated restore/delete race tests.
- [ ] Full-source revalidation for any future queued chapter rollup remains open. Do not add a chapter aggregate task until its manifest can be persisted and every accepted Draft/Projection source revalidated atomically without weakening Accepted Canon rules.


## 2026-12-23 — Host runtime compatibility targets

- [x] Rechecked official release notes: SillyTavern 1.20.1, KoboldCpp 1.127 and LM Studio 0.4.32 are the current stable targets found on 23 Dec 2026.
- [ ] P0 — SillyTavern 1.20.1 compatibility: backup/restore World Info test fixture, verify 1.20.0+ World Info character-filter format and 1.19 rollback incompatibility, extension API and server-plugin lifecycle hooks; rerun L4 ACL/hidden-knowledge tests.
- [ ] P1 — KoboldCpp 1.127: smoke test Gemma 4 26B-A4B, OpenAI-compatible endpoint, streaming/cancel, grammar/structured output, context/token accounting and parser behavior. Test the actual NVIDIA/CUDA path; do not infer Vulkan behavior from CUDA results.
- [ ] P1 — LM Studio 0.4.32: read the installed version from the user's host before recommending upgrade; test OpenAI-compatible provider, reasoning separation, sampling defaults/overrides, cancellation and context accounting.
- [ ] Keep the supported minimum and latest-tested runtime versions separate; do not update a user's local runtime or project compatibility claim without a real smoke-test result.


## 2026-12-23 — Narrow viewport visual regression expansion

- [x] Extended the full authoring UI visual E2E viewport matrix to 360×800 and 320×720 in addition to 1440/1024/768/390 widths. The same overflow, toolbar, revision-row and Scene save-action assertions run at each size.
- [ ] Wait for exact-HEAD visual E2E; if 320 px exposes clipping/overlap, fix the responsible component before marking the reflow gate complete.
- [ ] 200% zoom, forced-colors, reduced-motion, keyboard-only, screen-reader and real-device checks remain open.


## 2026-12-23 — Exact-HEAD verification close-out

- [x] Adapter 0.1.26 CI passed on HEAD 52a58118813e48a52b9dd98bab80a254f9251a74: run 51372338437. Summary Queue 0.1.26, full regression, compatibility checker and contract smoke all passed.
- [x] Visual E2E passed on the same HEAD: run 51372351590. Responsive matrix includes 1440×900, 1024×768, 768×900, 390×844, 360×800 and 320×720.
- [x] The earlier run on commit 3c1bef4 exposed two fixture/lifecycle failures; the chapter-state guard was corrected and the later exact-HEAD suite passed. The failed historical run remains visible and is not counted as a pass.
- [ ] Remaining accessibility work: 200% zoom, forced-colors, reduced-motion, keyboard/focus restoration, screen-reader testing and manual real-device checks.
- PR #3 remains open/unmerged; main remains untouched.


## 2026-12-23 — AutumnNote Plus 4.3.2 and Scene-at-a-glance

- [x] Verified upstream CHANGELOG: AutumnNote Plus 4.3.2 was released 2026-12-11 and explicitly states no changes to editor code, options, events, API or published package assets from 4.3.1. Changes are development tooling, dependency/security audit and release automation.
- [x] Updated vendor-manifest provenance for shipped upstream AutumnNote assets to 4.3.2 while preserving exact existing SHA-256 and byte sizes. No binary replacement or invented hash. Community RU/UK translation assets retain their separate 4.3.1 provenance.
- [x] Added a read-only Scene-at-a-glance strip: parent chapter, accepted Draft word count, loaded Candidate count and editor dirty/unsaved state. Uses existing hierarchy cache, loaded Drafts and shared editor state; no extra API request, no Canon mutation, no second persistence path.
- [x] Added static UI contract assertions. Existing visual E2E viewport matrix still covers 320/360/390/768/1024/1440 widths.
- [x] Exact-HEAD code/test HEAD 21daefd6895a20df99375b4fbc43b426175f117a: Adapter CI run 51375729974 SUCCESS (Windows cross-process storage, standalone UI JS, full regression, compatibility checker, contract smoke); UI Visual E2E run 51375729937 SUCCESS, including the new 320/360/390px Scene-at-a-glance geometry regression.
- [ ] Summary Projection freshness is intentionally not shown: current browser details do not expose a reliable freshness contract. Do not guess or issue an unplanned request.


## 2026-12-23 — Scene-at-a-glance exact-HEAD verification

- [x] Adapter CI run 51375729974 passed on 21daefd6895a20df99375b4fbc43b426175f117a. Windows cross-process storage, standalone Authoring UI JavaScript syntax, standalone Authoring UI/API, full regression, compatibility checker and contract smoke all passed.
- [x] UI Visual E2E run 51375729937 passed on the same HEAD. The new test opens the Scene HUD at 320, 360 and 390 CSS px and verifies all four context cells remain inside the HUD with no document horizontal overflow.
- [x] AutumnNote Plus 4.3.2 provenance is recorded; binary assets and hashes remain unchanged per upstream release notes.
- PR #3 remains open/unmerged; main untouched.


## 2026-12-23 — Live Scene HUD refresh and final verification

- [x] Added delegated document input listener so the Scene-at-a-glance dirty/unsaved indicator refreshes while typing, including after AutumnNote recreates its editable root during toolbar-language changes.
- [x] Final code/test HEAD 04efb4d20e77618bd31f518ae4c642f527cf0399: Adapter CI run 51376549611 SUCCESS (Windows cross-process storage, standalone UI JavaScript, standalone UI/API, Summary Queue 0.1.26, full regression, compatibility checker and contract smoke); UI Visual E2E run 51376549598 SUCCESS.
- [x] The Scene HUD layout test verifies no horizontal page overflow and all four context cells stay within the HUD at 320, 360 and 390 CSS px.
- [x] AutumnNote Plus 4.3.2 is recorded in vendor provenance; published assets remain byte-identical as upstream changelog specifies.
- PR #3 remains open/unmerged; main untouched.


## 2026-12-23 — Chapter rollup source revalidation primitive

- [x] Added `validate_chapter_scene_summary_rollup_manifest(snapshot)`: verifies the envelope and manifest hash, rebuilds the rollup from live records, and compares the complete source manifest, source text and mode.
- [x] Added regression coverage for unchanged snapshots, tampered source text, stale scene Projection without a branch-version bump, and scene-order changes.
- [ ] Durable rollup task, atomic manifest persistence, typed outbox schema/migration and worker completion transaction remain unimplemented. The validator is a reusable safety primitive only; it is not a claim that a multi-source worker task exists.

## 2026-12-23 — Exact-HEAD verification and one-scene rollup boundary

- [x] Corrected the rollup tamper regression to expect `VersionConflict` for a source snapshot that no longer matches live sources.
- [x] Exact HEAD `1c2fa6100e4a0eb36e79a8671828d97c7754a35c`: Adapter Push `51394760713`, Adapter PR `51394772235`, and UI Visual E2E `51394772242` passed.
- [ ] Durable aggregate Chapter Summary task remains open: manifest persistence, typed outbox schema/migration, claim/lease handling and completion transaction must be implemented together before worker dispatch is enabled.



## Adapter 0.1.27 — typed Chapter rollup schema

- Added the 0.1.27 migration as a separate forward-only outbox rebuild; historical 0.1.26 DDL remains unchanged.
- The new `generate_chapter_summary_rollup` task has a distinct SQL identity shape: chapter target, NULL single-Draft UID/hash and NULL chat provenance; the immutable manifest hash occupies `source_content_hash`.
- Existing Candidate and single-Draft Summary rows are copied without changing task identity, provider pins, replay lineage, result, retry, lease or terminal-state data.
- The insert trigger checks manifest version/policy/branch/chapter/hash, multi-scene mode and no premature Chapter Projection. Worker dispatch and enqueue/completion are intentionally not enabled in this schema-only block.
- The Summary queue integration test is now named `test_adapter_0127_summary_queue.py` and asserts schema 0.1.27. A dedicated populated 0.1.26-to-0.1.27 regression preserves replay lineage, active lease/deadline fields, strict provider pins and foreign-key integrity. Exact-HEAD CI remains pending.


## 2026-12-23 — CI regression and Chapter Rollup policy reconciliation

- [x] Exact prior HEAD fb8c3cd0: Windows cross-process storage and UI Visual E2E passed; Adapter CI failed at Persistent SillyTavern Worker due to stale hard-coded 0.1.26 health expectations. Later gates were skipped and are not counted as passed.
- [x] Updated persistent worker smoke test to use shared SCHEMA_VERSION and ADAPTER_RELEASE constants, avoiding duplicated release literals.
- [x] Reconciled Chapter Summary Rollup contract with existing read-only implementation: deterministic aggregation is the default design, one-scene reuse has no inference or chapter write, and optional LLM synopsis is separate and explicit.
- [x] Documented source readiness barrier, experimental token budgets, overflow behavior, transaction boundaries, relational lineage and L4 ACL constraints.
- [ ] Exact new HEAD CI verification remains pending; do not mark full regression passed until completed.
- [ ] Structured waiting/overflow API, deterministic aggregate persistence and explicit synopsis worker remain unimplemented. Reserved aggregate outbox type remains disabled; audit compatibility before any future migration.
- PR #3 stays open/unmerged; main untouched.

## 2026-12-24 — Chapter rollup readiness facade and CI repair

- [x] Added read-only structured readiness facade: ready or waiting_for_sources, with no partial snapshot when a scene source is missing.
- [x] Added typed readiness conflict preserving VersionConflict compatibility for existing builder callers.
- [x] Added regression cases for missing child Projection, stale expected version and integrity failure propagation.
- [x] Corrected fresh-schema migration smoke assertion left at 0.1.26; exact new HEAD CI pending.
- [ ] Token-aware overflow, deterministic persisted aggregate, ordered relational lineage, write transaction and explicit synopsis remain open. No worker dispatch or schema migration in this block.


### 2026-12-24 — readiness CI regression correction

Exact HEAD `0ce0045f998c65db1c287869e4640148fb5febd9`: UI Visual E2E PASS; Windows cross-process storage PASS; Adapter CI FAIL (run 51449999694). Fixed two readiness tests to use the actual Draft mapping returned by helpers and bind its draft_uid in SQL. Added explicit assertions that waiting/ready inspection does not create a chapter projection and that integrity failure releases the transaction. New HEAD CI must pass before declaring readiness verified. Persistent aggregate storage, worker dispatch and token-aware overflow remain pending; no schema migration in this correction.


### 2026-12-24 — immutable Draft regression correction

Exact HEAD 302b2a96c3340aa8fae47b5dc2e039ab5528d60a: UI PASS, Windows storage PASS, Adapter CI FAIL (run 51450737092). The readiness test attempted an illegal accepted Draft content-hash update, correctly rejected by the SQLite immutability trigger. Updated test to assert that rejection directly and separately forge a copied manifest to verify hash mismatch rejection; valid snapshot remains valid after both checks. CI of new HEAD pending. No migration, worker activation or production schema change in this correction.

## 2026-12-24 — Rollup: фактический статус на HEAD ba0047c6bc59c2bce26ea2c7a31cbfc4702ae9c9

### Реализовано в коде (CI отдельно)
- [x] Отдельная 0.1.27 migration для reserved outbox task; worker не включён.
- [x] Manifest v2: branch/chapter/state_version/kind, упорядоченные scene/draft/summary UID и hashes.
- [x] Readiness facade: waiting_for_sources без частичного результата; typed VersionConflict.
- [x] Revalidation live sources, содержимого, порядка и статуса Scene Summary.
- [x] Одна сцена: reuse_scene_projection, без inference и Chapter Projection.
- [x] Исправлены устаревшие legacy/hierarchy migration smoke assertions.
- [x] Добавлен real Adapter read-only SQLite regression; результат CI нового HEAD не подтверждён.

### Открыто
- [ ] 0.1.28: chapter_rollup_projections и chapter_rollup_sources, immutable ordered lineage.
- [ ] Atomic persist, exact-current lookup, idempotency, исключение stale/historical aggregate.
- [ ] Real migration, rollback, concurrent writers, lifecycle/source drift tests.
- [ ] Durable enqueue/claim/completion, token-aware overflow, optional synopsis.
- [ ] Exact-HEAD full CI; не считать пропущенные gates пройденными.
- [ ] Accessibility: 200% zoom, forced colors, reduced motion, keyboard-only, screen reader, real devices.

### Следующий порядок
1. Проверить точный CI HEAD и исправить первый реальный failure.
2. Добавить additive 0.1.28 DDL и structural verification, не переписывая 0.1.27.
3. BEGIN IMMEDIATE: пересборка источников, проверка hash/version, атомарная запись aggregate и lineage, rollback на сбое.
4. Read-only exact lookup без stale fallback; single-scene reuse.
5. Real tests на двух соединениях; затем синхронизировать contract, help, CI и release metadata. Worker остаётся выключенным до зелёного exact-HEAD CI.

## 2026-12-24 — 0.1.28 archive integration (code, CI pending)

- [x] Added separate forward migration 0.1.28; 0.1.27 remains unchanged.
- [x] Added chapter_rollup_projections and chapter_rollup_sources with FK, ordered lineage, unique manifest identity and immutable triggers.
- [x] Added BEGIN IMMEDIATE persistence with live source rebuild, idempotent exact-manifest reuse, rollback and read-only exact-current lookup. Single scene reuses existing projection.
- [x] Added real Adapter tests for ordered lineage/idempotence, stale historical exclusion, injected lineage failure rollback and single-scene reuse.
- [ ] Verify migration from populated 0.1.27 and independent concurrent Adapter connections; add crash/lifecycle coverage.
- [ ] Verify exact-HEAD CI and release metadata/workflow compatibility. Do not enable worker or call this production-ready until verified.
- [ ] Strengthen archive structural verification for exact FK/index/trigger definitions, not just object names/columns.


## 2026-12-24 — Chapter rollup read-only transaction repair

- Exact HEAD 2b1626e205364730aa34f8a94dd30ce061c7b640: Adapter run 51458355172 failed one of 29 Summary Queue tests; UI run 51458355141 and Windows cross-process job passed.
- Root cause: manifest builder called write-locking begin() (BEGIN IMMEDIATE), despite read-only contract. Switched to begin_read_only(), preserving query_only enforcement and stable snapshot. Test now asserts the exact read transaction mode.
- Exact new HEAD CI pending. Populated migration, independent concurrent writers and structural archive verification remain open. Worker remains disabled.

## 2026-12-24 — Independent archive writers regression

- Added two-thread/two-Adapter same-file convergence test with barrier, exact manifest pin, one created/one reused, identical projection UID, complete lineage and FK check.
- Added stale expected manifest rollback/no-write/retry test.
- Tests added, execution and exact HEAD CI pending. Populated 0.1.27 upgrade and crash injection remain open.


## 2026-12-24 — Migration fixture repair and archive structural verification

- [x] Populated 0.1.27 → 0.1.28 migration, FK integrity and repeated reopen passed in Adapter CI run 51513118211 on b68034a.
- [x] Summary Queue passed on the same run. Windows cross-process storage passed.
- [x] Corrected remaining physical legacy fixtures in d08677f; exact CI still required.
- [x] Strengthened archive verifier to inspect FK targets/actions, unique index column order, lookup index order and complete immutable trigger definitions.
- [x] Added negative tests for same-named no-op trigger and wrong lookup index order.
- [ ] Confirm exact CI of this new commit; no local execution claimed.
- [ ] Accepted Scene Draft populated upgrade, subprocess crash injection, structural lifecycle/source drift and full worker completion remain open.
- [ ] Accessibility and host compatibility items elsewhere in this plan remain open; do not infer completion from archive tests.


## 2026-12-24 — Consolidated archive safety package (CI pending)

- Exact HEAD 0ea5faf: Windows storage, durable Summary Queue and schema migration gates passed; legacy Writing hierarchy fixture failed because later archive tables were not removed before reconstructing 0.1.6.
- [x] Corrected that fixture without weakening production migration or foreign keys.
- [x] Added populated 0.1.27 → 0.1.28 reopen regression with real Accepted Scene Drafts and Summary Projections; exact row preservation and post-upgrade rollup persist are asserted.
- [x] Added subprocess os._exit crash tests after aggregate insertion and first lineage insertion; reopen must show zero partial rows and allow retry.
- [ ] New exact-HEAD CI must confirm these tests. No local run claimed.
- [ ] Worker enqueue/claim/completion and token-aware overflow remain separate, disabled work; archive persistence alone does not activate them.


## 2026-12-24 — Writing State regression compatibility

- Exact CI a254dcc: UI and Windows storage passed; Adapter stopped at stale 0.1.26 snapshot schema assertion.
- Updated Writing State test to use current schema contract, preserve snapshot format 3 and remove 0.1.28 archive child/parent before reconstructing legacy schema.
- No production changes. Exact new HEAD CI pending; downstream tests remain unverified.


## 2026-12-24 — Writing Draft acceptance regression compatibility

- Exact CI 2999847: UI and Windows storage passed; Writing State and Estaran fixture passed; Writing Draft snapshot stopped on stale 0.1.26 schema assertion.
- Updated current schema assertions, preserving independent snapshot format 3 and historical fixture labels. Legacy reconstruction removes archive child and parent before old draft tables.
- No production behavior changed. New HEAD CI and remaining downstream gates pending.

- Proactively aligned Writing Context Builder release metadata test after verifying common.py and pyproject.toml both specify 0.1.28.0-rc1. Not yet executed.

## 2026-12-24 — Exact HEAD regression sweep

- Exact HEAD `70eaa528`: Visual E2E and Windows cross-process PASS; Adapter reached Character Arc and failed stale 0.1.26 assertion. Writing Context passed.
- Updated Character Arc and Quick Idea legacy migration fixtures to remove archive child then parent before lowering schema marker; current assertions aligned with 0.1.28. Character Arc repeat uses `_ensure_schema` and verifies archive/FKs.
- Production migration unchanged; new HEAD CI pending. Durable aggregate task dispatch remains P0.


## 2026-12-24 — Exact HEAD 684dcdf and transaction boundary

- [x] Adapter CI 51521487489 and UI Visual E2E 51521487492 passed on exact HEAD 684dcdf4e831b0b1bd9340f831e19526395c52e2.
- [x] Extracted caller-owned transaction primitive for deterministic archive persistence; public API retains BEGIN IMMEDIATE/commit/rollback ownership.
- [x] Hardened archived row verification against identity/version/hash metadata mismatch, in addition to manifest JSON, source content and ordered lineage.
- [ ] Exact CI for this change; dedicated metadata tamper regression still required.
- [ ] Durable task enqueue, typed dispatch, lease fencing and atomic task completion remain open; no worker activation or schema change.


## 2026-12-24 — Exact HEAD e4f5a7c and queue contract blocker

- [x] Adapter CI 51522591519 and UI Visual E2E 51522591442 passed on exact HEAD e4f5a7c53e982d85af881940a5134fd435ce1f9b.
- [x] Added caller-owned transaction rollback regression for archive helper (CI pending).
- [!] Reserved outbox trigger requires model_call_required=true for generate_chapter_summary_rollup, while deterministic rollup manifest explicitly requires false. Existing generic source-current dispatch rejects unknown task types. Do not enable enqueue or claim until deterministic archive and optional LLM synopsis contracts are explicitly separated and SQL trigger/runtime/tests aligned. No silent flag flip.
- [ ] Implement separate typed contracts, migration-safe trigger replacement, enqueue, dispatch, lease fencing and atomic completion; exact CI required.

## 2026-12-24 — Chapter LLM Synopsis queue integration

- [x] Real multi-scene enqueue, idempotency and strict result completion tests added.
- [x] Input payload integrity, bounded output and lease-fenced quarantine hardened.
- [x] Added two-connection fencing, stale projection cancellation and stale result visibility regressions.
- [ ] Exact HEAD CI for implementation and documentation revisions.
- [ ] Real provider worker dispatch, subprocess crash injection and production activation remain separate.


## Chapter Rollup — content-equivalent archive reuse
- Live optimistic concurrency remains fenced by the current branch version and optional live manifest hash.
- Historical archive lookup ignores only source_state_version; branch/chapter/kind, ordered scene identities, accepted Draft and Summary hashes remain mandatory.
- Existing archive rows and their original audit version remain immutable; exact historical integrity and relational lineage are still checked before reuse.
- Added regression for unaccepted Candidate changing branch version without changing Accepted Scene sources. Exact-HEAD CI must confirm.


## Chapter Rollup — equivalent lookup regression hardening
- Candidate archive lookup is constrained by branch/chapter/kind and the first ordered relational source before full manifest comparison; all candidate rows still undergo canonical manifest and complete lineage verification.
- Added negative regressions for changed Accepted Draft and reordered sources after unrelated Candidate creation.
- No 0.1.29 migration: existing archive lookup and source primary-key indexes cover this query; no schema change is required for correctness. A dedicated content-identity index remains a possible measured optimization.

### Follow-up: Corkboard provenance and split rollback
- Corkboard treats a stored synopsis with missing source identity or missing accepted pointer as stale; no synopsis remains non-stale.
- Regression covers legacy missing provenance and scene split tail-insert failure, including ordering, drafts, audit, branch version and leased task rollback.
- No schema migration; metadata and existing transaction reused. CI result tracked on implementation commit.

### Follow-up: CI contract correction and late split fault injection
- Correct Corkboard regression to use the public timeline envelope `scenes`.
- Inject cancellation failure at the end of split; compare complete pre/post rows including leased task.
- No migration or production transaction rewrite; CI on exact head is required.


### Public scene reorder and archive identity regression
- Added public `move_writing_object` regression for accepted scene reorder, new ordered archive lineage, immutable original archive and restoration/reuse of the original projection.
- Existing Schema 0.1.28 retained; no migration. Exact-HEAD CI required.


### Corkboard accepted-source lifecycle
- Added public API regression for candidate creation (no stale flag), accepted draft replacement (old synopsis remains visible but stale), rejection of superseded source, and saving a fresh synopsis.
- Accepted archived draft reactivation is not exposed by accept_draft; restoration is not claimed.
- No migration; exact HEAD CI required.


## 2026-12-24 — Canon Proposal concurrent apply CI repair

- Exact prior HEAD `42de9884bfe16813f7909825bc0a0e15dd33e204`: UI Visual E2E and Windows storage PASS; Adapter CI failed in concurrent Canon Proposal apply.
- Prioritize stale branch-version conflict before proposal lifecycle rejection; retain authoritative Ledger transaction version check.
- Exact new HEAD CI pending. Populated 0.1.27 → 0.1.28 migration and crash recovery remain open.


## 2026-12-24 — Archive structural verification follow-up

- [x] Exact HEAD `3927b47380121b0706b01a3dea133e82869e94fc`: Adapter run 51558766314 and UI run 51558766429 PASS.
- Existing populated upgrade, subprocess death, independent writer and rollback regressions retained.
- Added strict SQLite column affinity, nullability and primary-key order verification and reversed-key regression.
- [ ] Exact new HEAD CI pending; expanded populated outbox/replay/provider-pin migration fixture remains open.


### Consolidated migration regression block (schema 0.1.28)
- CI baseline `44466b4`: Adapter and UI passed.
- Expanded populated 0.1.27 upgrade fixture to preserve full writing and memory rows, including a live synopsis lease and separate pending synopsis.
- Verify SQLite integrity and foreign keys after upgrade and repeated reopen; verify lease token and pending status remain unchanged.
- Replay history and provider-pin fixture coverage remain open; do not mark the migration matrix complete until those cases pass.

### Populated migration: strict Replay and provider identity
- Baseline `53b8c7a`: Adapter and UI CI passed.
- Extended populated upgrade fixture with a quarantined Synopsis and explicit replay through the public API.
- Assert original quarantine, replay actor, source linkage, strict provider/model/fingerprint and input identity survive migration and repeated reopen unchanged.
- Legacy provider rebinding, actual expired-lease recovery, and Context Builder query optimization remain open pending dedicated verified cases.

### Queue recovery after restart
- Baseline `547ba2a`: Adapter and UI CI passed.
- Added public-API integration regression for expired Synopsis lease after database reopen, retry backoff, new fencing token, rejection of old completion, and successful new-worker completion.
- Schema remains 0.1.28. Current commit CI must pass before marking this case verified.
- Legacy replay rebinding and Context Builder query audit remain separate open work.

### 2026-12-24 — Documentation and Context Builder audit
- [x] Exact HEAD `1fe64bc`: Adapter 51563442421 and UI 51563442551 PASS, including restart/lease fencing regression.
- [x] Updated RU/UK README status, user guide and technical contract for Schema 0.1.28, Rollup versus Synopsis, strict Replay and recovery.
- [x] Located actual Context Builder in `novelforge_adapter/context.py`; audited projection freshness and POV fallback. No speculative query optimization applied.
- [ ] Legacy provider rebinding test and measured Context Builder query-count optimization remain open.

### Consolidated queue and context regression package
- Baseline 7e494a2d: Adapter 51564914624 and UI 51564914617 passed.
- Added legacy replay explicit-rebind regression: provider failure rolls back, original quarantine remains immutable, new generation receives strict pin.
- Context Builder legacy fallback avoids accepted-draft lookup when no legacy summary exists; ACL and freshness checks unchanged.
- Schema remains 0.1.28. Current CI must pass before marking verified.

### Test-base audit and critical discovery repairs
- Baseline 8a483cc: UI PASS; Adapter failed on two fixture defects. Corrected legacy fixture insertion without bypassing immutable triggers and migration claim ordering.
- Restored ten Quick Idea Inbox functions to unittest discovery; tightened writing validation exceptions; replaced Receipts silent pass and Corkboard tautological wait with observable browser conditions.
- Full 101-file audit remains open; unverified Stage 2–4 refactors are not marked complete. Current CI pending.


### Consolidated CI and test discovery repair
- Exact baseline 80dec0b: UI 51571083957 PASS; Adapter 51571084168 failed on fixture key length and pre-claim replay snapshot.
- Legacy fixture now uses a valid SHA-256 idempotency key; migration snapshot records the actual leased state before upgrade.
- Shared unittest loader preserves existing class tests in mixed modules; version-hygiene regex corrected and self-tested.
- Schema 0.1.28 unchanged; exact new HEAD CI pending. Full procedural-test discovery audit remains open.


### Exact CI fixture follow-up
- HEAD 851e44b: UI 51573136258 PASS; Adapter 51573136310 failed on one remaining pre-lease snapshot.
- Move full replay row snapshot after claim and assert leased state before migration.
- Align production hygiene comparison regex with separately tested pattern.
- Exact new HEAD CI pending; schema unchanged.

### Populated migration fixture ordering
- Baseline 03fb738: UI PASS; Adapter failed with UnboundLocalError in migration fixture.
- Read and validate the full replay row only after the lease claim and row snapshot; preserve strict pin and provenance checks.
- Schema unchanged; exact CI pending.

### Test discovery contract and strategic proposals
- Baseline 7341df29: Adapter 51574401081 PASS; UI 51574401066 PASS.
- Shared procedural loader accepts functions only and rejects unresolved fixture arguments explicitly; regression tests cover late definitions and preservation of existing suites.
- Parallel pytest, span timings, temporal context and retrieval remain separate gated proposals; no schema or provider changes in this block.
- Current exact CI pending.


### Test discovery inventory and fixture cleanup follow-up
- Baseline `9fca7d94`: Adapter 51578596398 PASS; UI 51578596463 PASS.
- Added non-importing AST inventory for procedural test modules, missing hooks, async tests, required fixture arguments and mixed custom loaders.
- Added isolated inventory regressions. Run `python tests/discovery_audit.py` to obtain a JSON report; `--fail-on-risk` is opt-in, not yet a CI gate.
- Inventory is a candidate list, not proof that a module is skipped: custom discovery and runner configuration still require inspection.
- Schema 0.1.28 unchanged; exact new HEAD CI and full inventory review remain open.


### Shared test loader hardening
- Baseline `56761232`: Adapter 51580947847 PASS; UI 51580947838 PASS.
- Procedural discovery validates all functions before mutating the suite; missing fixtures and async functions fail explicitly.
- Repeated invocation on the same suite is idempotent; optional arguments remain supported; existing class tests remain intact.
- Added regression tests for duplicate collection and atomic failure behavior.
- Static inventory remains opt-in until repository-wide results have been reviewed; no blanket claim of complete test coverage.
- Schema 0.1.28 unchanged. Exact new HEAD CI pending.


### Procedural discovery inventory in CI
- Baseline `a3e281c6`: Adapter 51581663005 PASS; UI 51581663019 PASS.
- Adapter workflow now generates and uploads `test-discovery-report.json` with module and risk counts before test execution.
- AST scanner recognizes direct imports, aliased helper imports, module aliases and annotated assignments; unknown loader expressions remain review candidates.
- Added regression tests for aliases and keyword-only arguments.
- Report publication is observational, not a strict gate; full module remediation and exact new CI remain open.
- No Schema migration or runtime behavior change.


### Windows test batch update
- Baseline 1376493f: CI was in progress when this package started.
- Updated existing local_test_runner.bat with interpreter selection, direct argument forwarding and exit-code propagation.
- Added discovery menu option, inventory report and loader/audit regression execution.
- Updated README and static launcher tests.
- Windows cmd execution and exact new CI remain open; no implicit dependency installation or live generation.


### Discovery gate syntax repair
- Exact baseline 1376493f: Adapter 51582652801 failed in the newly enabled AST inventory; UI and Windows storage passed.
- Fixed JavaScript-style equality accidentally present in Python Plot Grid E2E assertions; preserved intended equality semantics.
- Moved Windows launcher regression into the unittest class before the main guard so direct execution and discovery both include it.
- Exact CI of corrected batch + syntax repair pending. No schema change.


### Plan2 — resilient full test inventory
- Baseline cf6a50c: exact Adapter/UI CI pending at implementation start.
- Discovery inventory now scans every candidate even if an earlier module has a SyntaxError; JSON includes file, line, offset and diagnostic.
- Syntax errors always produce nonzero exit after publishing the complete report; ordinary procedural risks remain opt-in.
- Report now distinguishes all scanned modules, procedural modules and syntax-error modules.
- Added regressions for continued scanning, valid JSON and exit status, and class-only clean modules.
- No schema/runtime change. Exact HEAD CI and complete risk remediation remain open.


### Unified test discovery reliability package
- Baseline `7c5bfe05`: Adapter 51583430149 PASS; UI 51583430150 PASS; Windows cross-process storage PASS.
- Static inventory honors Python encoding cookies, continues after unreadable source, and fails after publishing complete diagnostics.
- Mixed-module inventory records classes regardless of naming; dotted helper aliases recognized.
- Added encoding, source-error, mixed-class and alias regressions.
- Ordinary risk gating remains opt-in; no schema change. Exact new HEAD CI pending.


### Conditional discovery and documentation
- Baseline 41e40d60: Adapter 51584538429 PASS; UI 51584538535 PASS.
- Inventory reports conditional module-level test and load_tests definitions for manual review, without traversing class methods or nested function bodies.
- Added regression coverage for conditional-only modules and mixed conditional definitions.
- Static results are review candidates, not proof of runtime collection. Exact new CI pending; schema unchanged.


## 2026-12-24 — Current remaining-work matrix / discovery CI repair

- Exact baseline `73fb14f455c95976619a1c926f9e5c75b277ed32`: Adapter 51586703104 FAIL in conditional AST scanner (`ast.Assert.body`); Windows cross-process storage and UI 51586703096 PASS.
- Fixed traversal to visit only statement-list fields of compound statements, exception handlers and match cases; added leaf, nested, exception and match regressions. Exact new HEAD CI pending.
- Historical pending entries above are not current status. Historical P0 snapshot; see Current verified close-out and remaining work below.
- P1: live LM Studio/KoboldCPP smoke, provider-host artifact verification, World Info activation semantics, Book archive/restore and goals, Find & Replace race/Unicode, accessibility and Windows local runner validation remain open.
- P2: measured Context Builder query optimization, FTS5 trigram/stemming benchmarks, bounded recall and sticky lore activation remain open.
- Existing Schema 0.1.28 unchanged; no migration, no main update. Static inventory is not equivalent to runtime discovery.


### CI inventory reconciliation — 2026-12-24

- Exact HEAD `cccbce588980ca8560233ba2716a24245318a1d0`: Adapter 51587469871 PASS; Windows cross-process storage PASS; UI 51587469857 PASS.
- Downloaded actual CI artifact `test-discovery-report` 17767548627: 105 modules scanned, 17 with procedural tests, zero syntax/source errors, three risk rows.
- `test_adapter_018_character_arc.py`: four procedural tests lacked unittest loader; added shared loader and replaced manual runner.
- `test_author_notes_audit.py`: six procedural tests lacked loader; added shared loader after final test definition.
- `test_authoring_ui_visual_e2e.py`: HUD wrapping regression was nested beneath direct-script guard after `unittest.main`; restored as actual TestCase method and moved main guard to EOF. New UI CI must execute it.
- Direct-script guards excluded from conditional review; real runtime conditionals remain reported. Exact new HEAD CI pending. Schema unchanged.

## 2026-12-24 — Discovery recursion correction

- Removed legacy manual execution blocks left inside the final Character Arc and Author Notes tests. Standard unittest discovery remains the sole runner.
- Baseline 11e46c9279c1aae578847816c9f7afca827879c6: visual PASS (51588352707), Windows storage PASS, adapter FAIL (51588352781) due to recursive test invocation, not a verified migration defect.
- Exact corrected HEAD CI pending. Summary lifecycle automatic rebuild, archive/restore and move atomicity remain separate P0 gates.

### Automatic deterministic rollup — worker completion
- Audited actual acceptance, split, merge, move and summary completion call sites.
- Added transaction-owned readiness reconciliation and explicit public recovery entry point; missing sources wait without partial writes.
- Scene Summary worker completion now attempts deterministic chapter rollup before committing the same transaction. No model dispatch or schema change.
- Added waiting/idempotency/version regression. Manual projection and structural eager scheduling remain separate unverified call paths; exact CI pending.


## Integrity review P0/P1 — 2026-12-24
- Baseline `147d730ec18f`: Adapter run 51600306983 PASS; UI run 51600306887 PASS.
- Implemented whole-scene cherry-pick accepted-pointer archival and candidate normalization; target chapter rollup scheduled in transaction for both kinds.
- Implemented revision-bounded recursive invalidation for edit, preserving tombstone callers and branch isolation.
- Extended schema verification for memory summary tables and six provider pin columns. Exact lineage column contract must match migration DDL; CI pending.
- Remaining: WAL durable finalizer metadata/recovery, continuity no-op, full structural rollup scheduling, source-local queue freshness, fork summary remapping, World Info ACL conditions, regex safety, CJK indexing design and integration regressions.

- Corrected schema verifier to match canonical `_mig_0125` DDL exactly (`source_content_hash`, generator/profile versions, lineage created_at); no migration.

- Added executable SQLite regressions for old-revision transitive invalidation, cycle termination, branch isolation, newer-revision exclusion and backward-compatible tombstone/swipe behavior. Exact HEAD CI pending.

## Structural Chapter Rollup scheduling — 2026-12-24
- Exact baseline `1f8119ae13ff`: Adapter run 51602700505 PASS; UI run 51602700591 PASS.
- Accepted scene draft, split, merge and cross-chapter move now reconcile deterministic one-line and detailed rollups inside their existing write transaction after source and membership updates. Both old/new chapter identities are deduplicated for same-chapter reorder. Missing sources remain waiting; integrity errors abort the mutation.
- Schema unchanged. Exact new HEAD CI pending. Remaining P0: WAL finalizer recovery, continuity, source-local worker freshness, fork summary remapping and integration tests.

- Added integration regression for accepted replacement with missing summaries: historical aggregate/lineage remain intact and both kinds wait without partial publication. CI pending.

## Summary Lifecycle CI follow-up — public scene reorder
- Exact baseline `cf045e235e2849a6b7c8f91c2e14805e15d18c69`: Adapter run 51603479229 FAIL (one reorder assertion); UI run 51603479189 PASS; Windows cross-process PASS.
- Updated public reorder regression for eager transactional publication: current immediately after move, explicit persist reused, new ordered lineage differs, historical rows unchanged and original archive reused after restoring order.
- No schema migration. Exact corrected CI pending.

## Source-local Summary worker freshness — 2026-12-24
- Exact baseline `43366cf97eb678da93a0d120bd812a9d41d628b6`: Adapter 51604510788 PASS; UI 51604510828 PASS.
- Scene/chapter Draft Summary workers now fence accepted Draft identity, lifecycle and content hash rather than unrelated branch audit version changes. Candidate extraction retains the global version fence.
- Chapter LLM Synopsis revalidates its immutable original payload/hash, rebuilds current sources, compares all manifest identity fields except the branch audit counter, and preserves original result provenance. Changed accepted sources, order, projection text or membership still fail closed.
- Added regressions for both worker types surviving unaccepted candidate edits. Exact new CI pending. WAL recovery and fork remapping remain separate P0 work; no schema migration.

## Transactional Summary completion and WAL recovery follow-up
- Exact baseline 8c2f5a4f96ffe3899f212a5cf538a49c130e7ee8: Adapter run 51605247875 FAIL (64/65 Summary Queue tests); UI run 51605248090 PASS; Windows cross-process PASS.
- Corrected worker finalization to use current branch fence after source-local validation under the same transaction; immutable outbox provenance remains unchanged. Added projection-version assertion.
- WAL startup recovery now acquires a write transaction per transaction ID, re-reads latest state under lock, commits all terminal paths, skips needs_manual and refuses prepared rollback on branch-version mismatch. Added idempotence regression.
- Fork Summary remapping remains open. No schema migration. CI for this package pending.

## Fork Draft Summary remapping
- Baseline 98d8299a30e77265f66bc04b2fc5ea5fc9465a2a: Adapter and UI CI PASS.
- Fork snapshot now includes mutable Draft Summary projections and branch-local lineage; child summary IDs and source draft IDs are remapped, text/hash/status preserved, invalid sources fail closed, and read-back verifies counts and source identity.
- Added source remapping/isolation, lineage endpoint remapping and corrupt-source rollback regressions.
- Immutable Chapter Rollup archive and outbox jobs are intentionally not copied in this block; their fork policy remains open. Schema unchanged. Exact CI pending.

## Fork archive and outbox policy
- Previous d734dae: UI and Windows PASS, Adapter failed only new lineage fixture KeyError; corrected in 8fdf9d2.
- Child fork rebuilds ready one-line/detailed Chapter Rollups from child-local Draft Summary sources at baseline version 0 inside the fork transaction. Historical parent archive IDs and manifests are not copied; missing sources leave no aggregate.
- Outbox is not included in fork snapshot: pending, leased, retry, quarantine and completed tasks remain parent-local. Child generation requires explicit enqueue and new provider pin. Parent worker cannot publish to child through a copied lease.
- Added archive source remapping and pending outbox isolation test. Exact CI for this package pending. No schema migration.

## Fork Rollup transaction follow-up
- Baseline 7fc35af298337866f04c3017301da9517f71a7c3: UI and Windows PASS; Adapter 51607741511 failed fork archive publication (0 rows instead of 1).
- ensure_branch now reconciles both deterministic kinds from child-local sources at baseline version 0 before commit; waiting sources remain unpublished and archive errors roll back the fork.
- Added active parent lease isolation, missing-source and injected archive failure regressions. Exact CI pending; schema unchanged.

## Fork chapter discovery correction
- Exact baseline bec56c95521964dd6abaf82dbe6cb01c7b6642ac: Adapter 51609193488 and UI 51609193510 failed with no such column: branch_uid; Windows cross-process passed.
- writing_chapters is global and has no branch_uid. Discover child chapters through active writing_object_state scene membership joined to writing_scenes, deduplicated and ordered.
- Keep archive rebuild inside fork transaction; rerun exact CI before marking lifecycle complete.

## Summary publication and structural lifecycle audit
- Baseline 960d755dc818ba44e70604715a8ff3a0924d4ef3: Adapter 51609601886 PASS, UI 51609601819 PASS.
- Verified existing eager reconciliation for accepted scene drafts, split/merge and move source/destination; Fork regressions retained.
- Direct/manual scene Summary projection publication now reconciles its chapter in the same transaction; worker transaction-owned path retains its existing post-completion scheduling.
- Added regression for changed manual projection producing a new current aggregate and idempotent reconciliation.
- Pending exact CI. Full public archive/restore entry points and cross-branch structural effects remain open; no schema migration.

## Manual Summary publication CI correction
- Exact baseline b081e5a5cbef367e890f843acf1181c3f697dff2: Adapter 51610390076 failed (74 tests: one failure, one error), UI 51610390108 PASS, Windows cross-process PASS.
- Correct tests to assert the documented getter envelope current['projection'] and immediate current/reused behavior after eager manual publication; retain stale manifest rejection and immutable archive identity checks.
- Pending exact CI; archive/restore API remains unverified.

## Manual Summary regression baseline correction
- Exact 98c66b32c78b6dbdc494a75cfbf7ba9196075526: UI 51614035956 PASS; Windows cross-process PASS; Adapter 51614035937 failed one of 74 tests.
- The fixture deliberately suppresses automatic publication, so explicitly reconcile the original archive and assert it exists before replacing the scene Summary. Keep production eager behavior unchanged.
- Pending exact CI; public archive/restore scene lifecycle not yet verified.

- Added direct/manual Summary publication rollback regression: injected aggregate insertion failure must roll back changed scene Summary and preserve the original archive. Pending exact CI.

## Manual Summary lifecycle matrix — exact baseline 9ce6759567df
- Adapter 51615122527 PASS; UI 51615122515 PASS.
- Added public manual publication regression: partial sources publish no aggregate; completing one_line publishes only that kind; detailed remains missing until its own second source; both archives preserve ordered lineage and repeated reads reuse existing identities.
- Exact CI for new regression pending. Public scene archive/restore remains open; no schema change.

## Summary lifecycle contract and CI correction
- Baseline 276a3717bc1832986b40735dc2170fbe62f8c702: Adapter 51619494944 FAIL (one new regression raised ChapterRollupSourcesPending); UI 51619494949 PASS; Windows cross-process PASS.
- Correct the new regression to use reconciliation's explicit waiting_for_sources result; keep the strict getter unchanged and verify zero partial archive rows and independent kinds.
- Exact corrected CI pending. Scene archive/restore API remains open; no schema migration.

## Current verified close-out and remaining work — 2026-12-24

Baseline: exact commit `07ff4963572e5f8282f727894b51498e54ab49ae`. Adapter 51622195370 PASS (including Windows cross-process storage); UI 51622195342 PASS. This supersedes older pending notes, not historical evidence. No implementation or schema change in this close-out.

### P0 — integrity and release gates
- [x] Deterministic Chapter Rollup: worker completion, direct/manual publication, accepted draft replacement, split/merge, move/reorder and fork scheduling are implemented. Exact baseline CI passes existing regressions; full lifecycle matrix remains open.
- [x] Fork Draft Summary source/lineage remapping and child-local archive reconstruction; parent outbox/lease isolation covered by existing regressions.
- [x] Source-local freshness for scene Summary and chapter Synopsis; candidate extraction retains global version fence.
- [ ] Scene archive/restore/delete: locate all public entry points, define lifecycle transition, cancel pending/retry/leased work atomically, reject stale completion, reconcile chapter and preserve historical archives. WritingMixin.archive_scene_item archives notes/beats, not the scene itself. Do not mark complete without API and end-to-end regressions.
- [ ] Cross-chapter move full matrix: source/destination, both kinds, missing sources, active lease, same-chapter reorder, cross-branch impact of story-shared structure, rollback and immutable historical lineage.
- [ ] WAL recovery: durable finalizer metadata, applied/verified crash points, replay/idempotence and concurrent recovery. Prepared-version mismatch guard exists; full protocol remains open.
- [ ] Continuity no-op: verify unchanged input does not mutate state/version/audit or trigger duplicate downstream work; test stale-version and concurrent cases.
- [ ] Chapter LLM Synopsis production activation: worker implementation exists; verify actual dispatch wiring, provider pin/fingerprint drift, concurrent completion/cancellation, safe Runner controls and live provider smoke before enabling by default. Deterministic rollup remains separate and model-free.
- [ ] Full test audit: prior CI inventory scanned 105 modules; resolve remaining discovery risks and verify actual runtime collection/fixtures, not only static AST inventory. No claim that every test file has been manually audited.

### P1 — product and integration
- [ ] Live LM Studio/KoboldCPP smoke (Gemma target), loaded-model discovery, provider artifact verification and safe Runner control.
- [ ] World Info/L4 ACL activation semantics, state-condition dry-run, limited-POV leakage regressions and SillyTavern integration.
- [ ] Book archive/restore/delete, impact preview, goals and progress; distinguish from note/beat archive.
- [ ] Find & Replace: Unicode offsets, concurrent edits, version conflicts and atomic replacement.
- [ ] Targeted UI verification: Freeform/Inbox, settings overflow, language/parent clipping, AutumnNote toolbar, save-row overlap, Ghost Mode, Navigator counts, Book/Today progress, Zen/modals/accessibility.
- [ ] Windows local runner end-to-end and independent PDF/EPUB export verification.
- [ ] PLAN2 documentation/help/reference project synchronization after each completed feature.

### P2 — measured optimization and deferred features
- [ ] Context Builder query-count profiling and optimization with before/after measurements and ACL equivalence.
- [ ] SQLite FTS5 trigram/stemming benchmarks, optional graph dependency evaluation, bounded recall and sticky lore activation.
- [ ] Scene Blueprint, Character Arc Canon Proposal, Author Notes Audit, Feature Registry, Quick Idea Inbox and Appearance Heatmap: reconcile implementation/test status individually before new work; do not duplicate existing features.
- [ ] Preset switching journal/undo, dry-run rules and provider-specific tuning remain gated by current implementation audit and live tests.

### Next implementation package
1. Verify exact baseline and inspect archive/restore callers and branch-local lifecycle representation.
2. Implement only missing scene lifecycle transitions and transactional queue/rollup handling; avoid inventing schema/API without compatibility review.
3. Add combined archive/restore/move/fault-injection regressions and run one consolidated CI package.
4. Continue WAL recovery and continuity no-op after structural integrity gate.


### P0 unified pass — 2026-12-24: WAL and safe Synopsis runner

Baseline exact HEAD 2ba8c49e2c1837ae5c6af15f630e449e837b73e2: Adapter 51623050977 PASS; UI 51623050949 PASS.
- Fixed prepared WAL recovery: commit each terminal recovery record before continue; added multiple prepared transactions, idempotence and subsequent write regression.
- Synopsis runner: verify input snapshot SHA/size and current source before transport; quarantine invalid snapshot, retry transient configuration I/O without raw error; preserve strict pin and completion-time fencing.
- Added tampered-claim and transient configuration regressions. Exact new CI pending.
- Still open: branch-local Scene Archive/Restore/Delete contract and audit semantics, cancellation across lifecycle, full Move/Reorder/cross-branch rollback matrix, applied/verified WAL fault matrix, continuity duplicate no-op matrix, production dispatch integration, full test inventory/CI. Do not mark these complete from this pass.


#### Verified baseline discovery artifact
- Adapter run 51623050977 artifact 17783148423: 106 test modules scanned, 17 procedural modules, zero syntax errors, zero source-read errors, zero discovery risks. This verifies static discovery inventory only, not complete behavioral coverage.
- Added stale Synopsis preflight regression: source replacement after claim must cancel before transport and clear the lease. Exact new HEAD CI pending.
- No claim that Scene Archive/Restore/Delete, full cross-branch move matrix, applied/verified WAL recovery, or production dispatch is complete.


### P0 / Observer and WAL follow-up — 2026-12-24

- [x] Add opt-in deterministic runtime observer facade using existing meta key observer_baseline; versioned JSON, generation fencing against stale writers, bounded repetition heuristic, three-failure/six-success hysteresis, no raw prose persistence, no DDL changes. Integration tests added. Exact CI pending.
- [x] Add WAL prepared-version mismatch regression and two competing recovery-process regression with one terminal transition. Existing nonempty applied/verified replay and mismatch regressions retained. Exact CI pending.
- [ ] Verify full Adapter/UI CI on final HEAD, including Windows process behavior.
- [ ] Integrate observer into actual runtime lifecycle, provider selection, worker completion and synopsis dispatch only after API contract review. The current facade is opt-in and does not alter queue semantics or automatically execute maintenance.
- [ ] Verify deterministic rollup return contract, expected-version fencing, stale task cancellation and authoritative projection behavior before enabling fallback dispatch.
- [ ] No ML observer dependencies were found at baseline; supplied hybrid implementation remains deferred. No blanket exception added to version hygiene.


### Unified WAL / Runtime Observer integration — 2026-12-24

Verified previous exact HEAD f19f5d230c6715792b96ffdfc736d2073edf7caa: Adapter push 51659782413 PASS, Adapter PR 51659789641 PASS, UI 51659789661 PASS.

- [x] Applied/verified WAL recovery: check branch version before replay OR rollback; mismatch/absent fence becomes needs_manual without touching Ledger.
- [x] Add nonempty Ledger regression for both stale applied and verified states; repeated startup preserves data.
- [x] Runtime explicit opt-in observer initialization/close, provider switch notification, claimed Synopsis worker telemetry and explicit deterministic rollup API delegation.
- [x] Isolate observer failures from durable Synopsis result and successful provider switch.
- [x] Add integration tests for disabled/enabled fallback, exact expected-version forwarding, no implicit enqueue, and worker telemetry failure isolation.
- [x] Document deterministic rollup and LLM Synopsis as distinct artifacts; schema remains 0.1.28.
- [ ] Verify exact final HEAD CI and inspect failures; do not mark new tests passed until run completes.
- [ ] Wire explicit close into actual application shutdown after identifying ownership of runtime/adapter lifecycle.
- [ ] Add real Adapter-backed end-to-end fallback test with two scenes, source edits, stale leased Synopsis cancellation and provider recovery.
- [ ] Add concurrent nonempty staged recovery across separate processes; existing competing process test covers empty prepared payload only.
- [ ] Do not activate automatic fallback dispatch or ML observer until above integration tests pass. Explicit fallback does not cancel pending/leased tasks.
