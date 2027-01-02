## P0/P1/P2 implementation and UI audit correction — 28.12.2026

- [x] Audited partial implementation, prototype promotion gates and UI acceptance boundaries: docs/PLAN3_IMPLEMENTATION_PROTOTYPE_UI_AUDIT_2026-12-28.md.
- [x] Source inspection found previous unattended ST launcher safety checkbox did not match actual batch: noninteractive mode still invoked CHOICE and had no explicit confirmation gate.
- [x] Added NF_CONFIRM_DISPOSABLE_ST=YES requirement for noninteractive ST smoke; interactive CHOICE remains; commit 4321f74.
- [~] Existing static regression in tests/test_local_test_runner.py checks the exact confirmation variable and interactive label. Final CI and real Windows CMD execution remain required.
- [~] UI Navigator lifecycle source exists; real browser lifecycle, responsive inspector and impact-preview acceptance remain open. Manual UI visual workflow is not backend CI.
- [ ] Reconcile stale historical smoke/CI checkboxes below against exact final SHA; no retroactive green claim.
- [ ] Execute P1 dispatcher/Safe Runner, WAL kill matrix, cross-branch placement and P2 benchmark gates separately; prototypes remain isolated.

## P0 implementation/prototype audit — 28.12.2026

- [x] Prior full CI run 52378285105 completed successfully on SHA 5fac040f7a089a455a486ce54b03aed0330dc902.
- [x] Corrected Windows smoke launcher direct registry/kobold routing (previous targets had no labels); commit 48d4852.
- [x] Noninteractive isolated ST smoke requires an explicit disposable checkout path and NF_CONFIRM_DISPOSABLE_ST=YES; interactive confirmation retained.
- [x] Added static regression coverage for goto label resolution and direct mode routing; commit 36341df.
- [ ] Full CI on latest HEAD and actual Windows CMD execution remain unverified.
- [~] KoboldCPP local smoke: implementation plus loopback mock regression fixture; live user's model not verified.
- [~] ST native loader/provider dispatch: pinned runtime and synthetic worker decision verified historically; browser-driven production SQLite ACL remains unverified.
- [~] Canonical shared registry path: implementation and tests exist; cross-process production provisioning and Windows junction acceptance remain open.
- [ ] Windows installation/backup/rollback on disposable real checkout remains open.

## P0 continuation — local smoke regression gate (28.12.2026)

- [x] Added isolated loopback HTTP fixture tests for the opt-in KoboldCPP smoke: success, model endpoint HTTP failure, empty generation, loopback URL restrictions and redacted report.
- [x] Wired fixture tests into Adapter CI; tests do not require or launch a real model.
- [ ] Exact-head CI after workflow change is not yet confirmed; inspect Actions on final head before marking green.
- [ ] Live Windows batch execution, user's KoboldCPP generation and isolated ST runtime remain operator-run acceptance steps; CI fixture does not substitute for these.
- [ ] Real browser/production SQLite ACL/provider acceptance and shared production registry provisioning remain open.

## P0 local smoke tooling — 28.12.2026

- [x] Added opt-in loopback KoboldCPP model-presence and non-streaming generation smoke with timestamped JSON status log (6d655098).
- [x] Documented Windows PowerShell isolated ST harness invocation and console capture plus KoboldCPP command (e195a5f2).
- [ ] Execute both on user's local installation; exact-head CI remains separate.
- [ ] Real browser/SQLite ACL/provider acceptance and production registry provisioning remain open.

## P0 continuation — dispatcher syntax and dangling registry aliases (28.12.2026)

- [x] Corrected literal escaped newlines in dispatcher source; commit 9e3c7907f37df91ece57e00e1bd3cebe7d6c033d.
- [x] Full CI run 52375142688 passed on that exact code SHA.
- [x] Fail closed when ENOENT masks an existing dangling registry symlink/junction; commit 217b459.
- [x] Added dangling directory alias and POSIX leaf symlink regression tests; commit 7e7be82.
- [ ] Exact-head CI after dangling alias changes remains pending. Previous successful run is not evidence for those changes.
- [ ] Production shared registry path provisioning, real browser/SQLite ACL/provider E2E and live Windows install/rollback remain open.

## P0 continuation — canonical World Info registry path (28.12.2026)

- [x] Reject explicitly configured relative, empty or invalid World Info registry paths at plugin startup.
- [x] Canonicalize the nearest existing ancestor using native realpath; support first boot when registry directories/file do not exist.
- [x] Compare canonical identities in trusted dispatcher and use the worker's canonical path for preparation and dispatch fence, avoiding lexical alias lock namespaces.
- [~] Added Node regression tests for relative/missing input, first boot, directory alias and invalid intermediate file (commit 0693da1).
- [x] Wired tests into Adapter CI (commit 6a7ffd3).
- [~] Implementation commit 2c24bf8; test and CI workflow commits 0693da1 / 6a7ffd3. Execution not yet confirmed for this exact revision.
- [ ] Windows junction regression and full CI evidence on final head.
- [ ] Missing environment variable still selects the legacy default; separately launched processes with different absolute paths cannot yet be detected globally. Production shared-path provisioning remains open.
- [ ] Real browser → SQLite ACL → provider acceptance and live Windows install/rollback remain open.

## Current P0 acceptance state — 28.12.2026

This current-state block supersedes older unchecked P0 bullets below when they describe work completed by later sections. Historical plan notes are retained for traceability.

- [x] Pinned SillyTavern 1.20.1 native server-plugin loader and persistent Adapter worker launch verified.
- [x] Actual patched Chat/Text Completion backend routes exercised against a local mock provider; streaming and non-streaming bodies captured; denied sentinels never reached provider; internal authorization envelope stripped. The fixture's worker authorization is synthetic, not production SQLite ACL.
- [x] Browser extension pre-injection listener extracted and unit-tested (13/13 tests); real browser-driven extension load/generation remains open.
- [x] Shared lock owner metadata standardized across Node server plugin, Python Adapter and pinned native ST writer: version, PID, host, random nonce and creation timestamp; owner record is fsynced before the protected operation.
- [x] Read-only lock diagnostics now expose exact device/inode and owner state. Added explicit operator CLI tools/recover_world_info_policy_lock.mjs; it requires the exact device/inode/nonce, same host, definitely absent owner PID and an exclusive .recovery lock. No automatic age/PID reclamation.
- [x] Recovery tests cover dead owner, live/unknown owner, malformed legacy record, wrong nonce, replaced inode and recovery-lock contention. Node registry/dispatch suite passed 45/45; Windows recovery-specific Node tests passed 3/3.
- [x] Full CI run 52369138410 (run 8293) passed on code SHA 966f06ed26508e5ba6100a5e6c1b4336f9c89d47: Adapter + Strict Contract, Windows cross-process storage including lock recovery, and pinned ST runtime/provider-wire jobs all green.
- [ ] Real browser-driven extension generation with production Adapter/SQLite ACL decisions; test fixture currently uses synthetic authorization.
- [ ] Run provider capture against the user's configured Chat Completion provider and actual KoboldCPP instance; CI uses a local mock provider and Text Completion generic route.
- [ ] Verify one identical absolute NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH across every separately launched ST/Adapter process; missing path fails closed for public Adapter POV mutation, but a different absolute path still creates a separate lock namespace.
- [ ] Live Windows install/backup/rollback of the pinned ST host patch. CI validates patch application and reverse application on a disposable checkout.
- [ ] If the recovery CLI itself is interrupted, its .recovery coordination file is deliberately not auto-reclaimed; inspect and resolve it manually after verifying the process is gone. Recovery tooling is intended for local filesystems, not shared network paths.
- [x] Repository safety check: PR #3 remains open and unmerged; main remains at 42c5becb9be1e4852f6838fe0cc0bc5f0b910fc1. GitHub currently reports the work branch 3 commits behind and 4,574 commits ahead of the merge base, with 543 changed files (+150,568 / -4,706). This unusually large PR scope/history must be audited before any merge; no merge, rebase or new branch was performed in this continuation.

## P0 — isolated browser pre-injection authorization logic (28.12.2026)

- [x] Extracted the awaited extension listener into sillytavern-extension/world-info-preinjection.mjs with explicit dependencies for ST context, chat branch, World Info loading, request headers and fetch.
- [x] Extension index registers the extracted listener before asynchronous settings rendering; the World Info activated event remains diagnostics-only.
- [x] Added seven focused tests covering exact envelope fields and allowed-entry mapping, chat switch during branch setup, chat switch during World Info loading, incomplete character identity, non-OK/partial authorization, fetch failure and malformed events.
- [x] Targeted Node test output: 13/13 tests passed (six existing context/decision tests plus seven new handler tests); static patch/extension contract tests passed after updating them to follow the extracted module.
- [x] Full CI run 52366594783 (run 8243) passed on code SHA 829d41ef719c29a5943945e636b3debfe0c2de56: Adapter + Strict Contract, Windows cross-process storage and pinned ST runtime/provider-wire smoke all green.
- [ ] This is unit-level extension logic coverage, not a real browser-driven SillyTavern extension load/generation. Browser integration and a real Adapter/SQLite ACL decision remain open.

## P0 — provider-wire fixture continuation (28.12.2026)

- [x] Added isolated CI-only synthetic authorization fixture plugin; not a production authorization implementation.
- [x] Added real local HTTP mock-provider capture for Chat/Text Completion and streaming/non-streaming allow/deny scenarios in the runtime harness.
- [x] Hardened fixture lorebook provisioning with atomic replacement and added raw-wire JSON/envelope/stream relay assertions.
- [ ] CI run 52366407789 on code SHA f3047732a3c2231c87fbadc0765a64ce429b5a42: queued when recorded; do not mark wire acceptance passed until the runtime job succeeds.
- [ ] Real browser extension → production Python authorization → provider wire remains separate acceptance gate. Synthetic fixture cannot close it.

## P0 — live pinned SillyTavern provider-wire capture (28.12.2026)

- [x] Runtime harness now installs a temporary CI-only plugin fixture alongside NovelForge. The fixture writes a test World Info book under the isolated ST user's worlds directory, uses the production authorization route and provider guard with a synthetic worker decision, and arms one-shot receipts.
- [x] The harness sends requests through the actual patched ST Chat Completion and Text Completion backend routes to a local mock HTTP provider.
- [x] Captured four allowed requests (Chat/Text × streaming/non-streaming); asserted the allowed fact is present, denied sentinel is absent, and internal novelforge_world_info envelope is stripped.
- [x] Sent denied-sentinel requests through all four backend/mode combinations and asserted no provider request was captured.
- [x] Native runtime job passed in Actions run 52365205178 (run 8217) on code SHA bbc75b22c0b2b075d452bfa9a71a798713429211; runtime log confirms actual provider responses and stream completion.
- [x] Full CI matrix subsequently completed green in Actions run 52365205178 (run 8217): Adapter + Strict Contract, Windows cross-process storage and pinned SillyTavern provider-wire runtime jobs all passed. The three commits after tested code SHA bbc75b22c0b2b075d452bfa9a71a798713429211 changed only PLAN3.md, the provider-dispatch audit and the patch README.
- [ ] Browser-driven extension generation and real Adapter/SQLite ACL decision remain open. The wire fixture's worker authorization result is synthetic and explicitly test-only.
- [ ] Run the same capture against the user's configured local Chat Completion provider and actual KoboldCPP server; CI currently uses a deterministic local mock and Text Completion generic route.

## P0 — final provider payload boundary hardening (28.12.2026)

This is an implementation checkpoint, not provider-wire acceptance.

- [x] Chat Completion host patch now fails closed for provider branches that do not share the final common dispatch path; strict mode permits only OPENAI, OPENROUTER and CUSTOM sources.
- [x] Chat Completion validator runs again on the final serialized config.body immediately before the common outbound fetch, after prompt and additional body transformations.
- [x] Text Completion validator remains on the final serialized args.body immediately before outbound fetch, after API-specific body filtering; applies before streaming and non-streaming branches.
- [x] Added regression coverage for a denied sentinel in the serialized final Chat Completion body.
- [x] Exact pinned-host patch application/syntax check and native ST runtime smoke passed in Actions run 52365205178 (run 8217) on code commit bbc75b22c0b2b075d452bfa9a71a798713429211; the full Adapter and Windows jobs were still running at the time of this note.
- [x] Captured actual outbound request bodies at a local mock Chat Completion and Text Completion provider in the running pinned ST server; exercised streaming and non-streaming allow/deny paths.
- [ ] Confirm the browser extension's envelope reaches the backend on both paths in a real browser-driven generation, and replace the synthetic worker authorization result with a real Adapter/SQLite ACL decision.
- The runtime harness proves the provider-wire boundary with a synthetic test authorization decision; it does not prove browser-driven extension propagation or production SQLite ACL authorization.

## P0 — pinned SillyTavern runtime-loader smoke (28.12.2026)

This section supersedes the older top-level P0 checklist where it conflicts with the later exact-head provider-dispatch audit.

- [x] Added `tools/test_sillytavern_runtime.mjs`: creates disposable ST data/config, installs the repository server-plugin directory at the actual `plugins/novelforge` loader location, starts pinned ST, and probes the mounted plugin health and read-only policy-lock routes.
- [x] Added a dedicated CI job that checks out exact upstream `591f1ebe607ef8939317be695b4c6235b98ae4fc`, installs its production npm dependencies, applies the audited host patch, and boots ST through its native `src/plugin-loader.js` on Node 22 with Python 3.14 worker.
- [x] Exact-head runtime-loader job passed in Actions run `52361485144` (run 8195) on code commit `4e569c97e2e45c49893a2537f8ec897335c55de5`: pinned ST 1.20.1 started on Node 22.24.0, the native loader initialized `plugins/novelforge/index.mjs`, one server plugin was registered, the persistent Python worker reported Adapter `0.2.3.0-rc1` / schema `0.2.8`, and the read-only policy-lock route returned the expected operator-only status.
- [x] Full exact-head CI passed in Actions run `52361705759` (run 8199) on HEAD `4fcd6c9e4db3aa6cf711a26cb206804268e8c8dc`: Adapter + Strict Contract, Windows cross-process storage, and pinned SillyTavern runtime-loader jobs all green. The only changes after tested code SHA `4e569c97e2e45c49893a2537f8ec897335c55de5` were `PLAN3.md` and the provider-dispatch audit document.
- [x] Expanded pinned ST runtime smoke captures actual outbound HTTP bodies at a local mock provider for Chat Completion and Text Completion, streaming and non-streaming; four allowed requests reach the provider, denied sentinel requests do not, and the internal envelope is absent from captured bodies. This uses a CI-only synthetic authorization worker result, not the production SQLite ACL decision.
- [ ] Browser extension load, live Windows install/rollback and exact shared absolute registry path across separately launched processes remain open. Verified operator-only stale-lock recovery is implemented in the current-state section above; automatic recovery remains disabled.
- Acceptance scope: native server-plugin discovery/initialization, Python worker health, route mounting and graceful server shutdown only. This is not production readiness or native World Info ACL acceptance.

## P0 consolidated pass — SillyTavern 1.20.1 host boundary audit (28.12.2026)

- [x] Audited upstream source at `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (package 1.20.1), including World Info activation, event emitter, generation prompt assembly, Chat Completion and Text Completion transport call sites.
- [x] Corrected the integration assumption: 1.20.1 has awaited `GENERATE_BEFORE_COMBINE_PROMPTS`, `GENERATE_AFTER_COMBINE_PROMPTS`, and `CHAT_COMPLETION_PROMPT_READY` events. These are useful prompt hooks, but they are not a dedicated pre-injection World Info authorization hook.
- [x] Confirmed `WORLD_INFO_ACTIVATED` fires after `checkWorldInfo()` has assembled the World Info sections; it cannot by itself prevent those sections from entering the prompt.
- [x] Confirmed EventEmitter catches listener exceptions and continues. A listener throwing is not a reliable veto; strict enforcement needs an explicit deny-by-default decision in event data.
- [x] Added `docs/SILLYTAVERN_1_20_1_WORLD_INFO_PREINJECTION_AUDIT.md` with source findings, exact host boundary, patch requirements, local runtime matrix and non-claims.
- [~] Added a version-pinned SillyTavern 1.20.1 host patch artifact at `patches/sillytavern-1.20.1/0001-world-info-preinjection.patch`: awaited pre-injection decision defaults to deny and filters the canonical activated-entry map before all output channels are assembled. The patch is not yet applied or validated against a live ST checkout.
- [~] Added the extension consumer, strict-mode setting (off by default), authenticated server authorization route, server-owned disk snapshot/policy/SQLite mapping revalidation, and fail-closed decision mapping. Group context and missing identity deny all activated entries. Route and helper tests are added; CI execution is tracked below.
- [x] Registers the pre-injection consumer before awaiting asynchronous settings rendering, preventing first-generation initialization races.
- [~] Added host-patch wrappers for native World Info edit/import/delete and publishes the resolved registry path from plugin init so native writes use the same lock as policy/POV writers. Direct Adapter calls made in a process with NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH configured now acquire the same lock inside the public Adapter method; separately launched Adapter processes that omit this environment path still bypass it.
- [ ] Hold authorization serialization through the generation's final provider HTTP request; current fence ends when the authorization route returns, leaving a generation-lifetime race.
- [ ] Verify Chat Completion and Text Completion by capturing the exact outbound HTTP request bodies after authorization; test denial, unavailable Core, malformed response, listener failure and concurrent generations.
- [x] Implemented versioned owner identity, conservative process-liveness inspection, exclusive operator recovery coordination and stale-lock tests. Automatic stale-lock recovery remains disabled; see current-state section.
- [ ] Add route-level tests and execute the consolidated Node suite plus backend regression on the exact final commit. No test is considered passed from source inspection alone.
- [ ] Run isolated SillyTavern 1.20.1 local runtime tests with the actual plugin loader and supported Node version. The user's Windows installation has not been inspected or launched from this environment.

## PLAN3 remaining-work audit — 28.12.2026

The previous mechanical count (382 unchecked entries) is stale and is intentionally withdrawn: checklist totals vary as later sections are appended and include historical checkpoints, repeated CI reminders and future roadmap work. Do not use a whole-file checkbox count as a progress metric. The actionable P0 items are summarized above. The next audit must deduplicate the remaining entries by feature/acceptance contract and separate:
- current P0 security/integrity gates;
- unfinished Schema 0.2.0 / Package 2 activation work;
- retrieval model experiments that require local model downloads and measured benchmarks;
- UI/browser work explicitly deferred to the UI phase;
- stale historical CI reminders that should be reconciled against exact commit/workflow evidence.

No broad checkbox cleanup is authorized until each item is checked against code and the relevant exact-head test evidence. Do not mark a historical item complete merely because a later implementation appears related.

## P0 shared SQLite POV mapping writer fence — 28.12.2026

- [x] Added a Python exclusive lock primitive using the exact `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH + '.lock'` path used by the Node policy writer/dispatch fence; lock acquisition is fail-fast and stale locks are never reclaimed.
- [x] Added a private worker operation for mapping CAS/revocation and exposed it as `updatePovMapping(input)` on the trusted dispatcher returned by `createTrustedWorldInfoDispatcher`; it remains absent from the public HTTP RPC allowlist.
- [x] Dispatcher construction now rejects a policy-registry path different from the worker's `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH`, preventing two components from silently using different lock files.
- [x] Added lock regressions for overlapping writers and unknown pre-existing locks; test execution is pending.
- [x] Node dispatch-fence cleanup now records the opened lock's device/inode and unlinks only the same regular file; a replaced path is left untouched and reported as a cleanup failure.
- [x] Python lock-owner metadata writes now handle partial writes and fail on zero/negative progress.
- [x] Added Node regression that replaces the lock path during the fenced callback and verifies cleanup refuses to unlink the replacement.
- [x] Added Python regression that forces one-byte writes and verifies the complete owner record is persisted.
- [ ] Execute Node and Python lock regressions plus cleanup-failure and overlapping-writer coverage; source changes are not test evidence.
- [~] At this earlier checkpoint only the trusted worker path was fenced. Superseded by the Adapter-owned public mutation lock (when the absolute registry environment path is configured) and the pinned ST host patch for native edit/import/delete. The host patch still requires application/runtime verification; unconfigured external Adapter processes remain outside the lock.
- [ ] Run the new Python lock tests and full backend/Node regression on the exact final commit.

## P0 consolidated pass — follow-up corrections (28.12.2026)
- [x] Corrected the policy-lock route source formatting; route now contains real JavaScript line breaks (479f42b).
- [x] Aggregate cleanup errors retain the primary failure as `cause` and include nested cleanup messages in the aggregate message. This preserves actionable diagnostics and existing message-based assertions (e22cb64).
- [x] Registry reads now preserve the primary read/validation failure when handle close also fails, instead of allowing `finally` to mask it (8ad41c4).
- [ ] Run the consolidated Node test suite and route-level tests. No tests are marked passed until CI or a local execution result is available.
- [ ] This package cannot be declared complete while the SQLite POV-mapping writer is not coordinated with the filesystem policy fence, and while SillyTavern 1.20.1 has no supported awaited pre-injection extension hook. Native ST prompt injection remains outside the plugin's enforcement boundary. The required next implementation must be an upstream ST hook/patch plus a shared cross-store writer protocol; do not emulate either with a browser monkey-patch.
- [ ] Real Chat Completion and Text Completion transport verification and installed-ST runtime regression remain open; source-level compatibility inspection is not runtime proof.

## P0 operator visibility continuation — 28.12.2026
- [x] Exposed authenticated server-plugin GET `/world-info/policy-lock` using the read-only inode/type/race diagnostic; it cannot unlink, replace or reclaim a lock (eb83eb4).
- [x] Documented the route and the operator-only recovery boundary in the server-plugin README (2ee0bf2).
- [ ] Add route-level tests and execute the complete Node backend suite; current new fault/diagnostic tests remain unexecuted in this environment.
- [ ] Process ownership records, process-kill recovery, mapping/native writer coordination, actual ST pre-injection hook, and real Chat/Text Completion provider request verification remain P0 blockers. No stale-lock takeover or native ACL enforcement is claimed.

## P0 lock diagnostics and writer fault coverage — 28.12.2026
- [x] Writer supports injectable filesystem operations for deterministic fault testing; default production filesystem unchanged (fb5b120).
- [~] Added real filesystem writer test preserving CAS primary error, close error and unlink error simultaneously; execution pending (a8ff9ca).
- [x] Added read-only lock inspection: inode/device consistency, safe file type and fail-closed unknown ownership (ced8a29). No stale takeover.
- [~] Added diagnostics regression for absent, legacy/unknown and directory lock states; execution pending (666d1bc).
- [ ] Add ownership records and process-kill tests before any automated recovery; existing empty/legacy locks remain operator-only.
- [ ] Coordinate mapping/native writers under shared authorization fence; real ST pre-scan and both provider HTTP formats remain unverified.
- [ ] Run all backend tests after implementation package; current test additions are not a passing CI result.

## P0 unified continuation — error preservation and recovery boundary (28.12.2026)
- [x] Dispatch fence preserves primary and independent close/unlink failures using AggregateError with primary cause (ab3b1dd).
- [x] Writer preserves primary and independently attempts stage close, temporary file removal, lock close and lock unlink (9ba10ab).
- [ ] Execute fault-injection regressions against AggregateError semantics; add simultaneous primary + cleanup assertions and writer-specific injection.
- [x] Verified operator recovery implemented with exact file identity and owner nonce, same-host dead-PID check and exclusive recovery lock; no automatic unlink of unknown or legacy locks.
- [ ] Synchronize SQLite POV mapping with dispatch authorization; coordinate native World Info writers and final authorization.
- [ ] Implement and verify real SillyTavern pre-scan interception and Chat/Text Completion HTTP requests, including concurrent generation identities.
- [ ] Run unified backend regression on exact final commit. No production readiness or CI success claim until verified.
- Scope: working branch only; no schema bump in this error-handling patch; no main merge.

## Dispatch fence deterministic cleanup faults — 28.12.2026
- [x] Added narrow injectable lock open/unlink operations to dispatch fence (1d5f12d); registry reads remain production filesystem operations.
- [~] Added actual-filesystem close failure regression: close real handle, inject error, verify unlink attempt and reacquisition (7613461). Added unlink failure regression: verify retained lock, fail-closed dispatch and explicit test cleanup. Execution pending.
- [ ] Preserve primary and cleanup errors together; define provider-started cleanup-failure reporting and operator recovery.
- [ ] Process-kill recovery and native host/provider integration remain separate open gates; no production readiness claim.

## World Info fence follow-up — 28.12.2026
- [x] Dispatch fence now attempts lock unlink even when close fails (code 53495aa). This mirrors writer cleanup; it does not recover a crashed process or preserve both cleanup errors.
- [~] Added real-filesystem overlapping generation regression: distinct IDs, second denied while first holds fence, sequential retry allowed, lock absent afterward (code 95ac94c). Execution/CI pending; this tests Adapter dispatch only, not native SillyTavern provider transport.
- [ ] Inject close/unlink failures and process termination; implement safe stale-lock recovery before production.
- [ ] Coordinate SQLite POV and native World Info writers, pin actual SillyTavern integration and verify both provider request formats with concurrent generation IDs.
- No schema bump, no native ACL completion claim, no main merge.

## P0 continuation — writing-source ACL and summary deletion safety (27.12.2026)

- [x] Audited actual source egress paths: search_narrative indexes accepted scene/chapter/Freeform Drafts, Scene Notes and Ledger, but applies POV ACL only to Ledger. Draft/Note snippets are therefore not protected by the Schema 0.2.3 Ledger policy.
- [x] Audited Writing Context source assembly: notes, beats, outlines, scene structure, Character Arc, accepted prose, Freeform and Summary Projections do not share a typed audience/epistemic policy. World Info is host-resolved and has no Adapter per-entry ACL envelope.
- [x] Confirmed that treating all notes as author-only would be an unsupported inference; no broad default reclassification is authorized.
- [x] Specified a branch-scoped source-policy registry, explicit unclassified legacy state, shared search/context/retrieval resolver, World Info envelope and provider-host boundary in [WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md](docs/WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md).
- [x] Audited Summary deletion boundary: current preflight detects retained archived/tombstoned author-only Ledger rows, but physical DELETE removes that evidence; both legacy summaries and writing memory_summaries need suppression after a durable branch taint.
- [~] Search/source-policy integration is partial, not a blanket non-Ledger block: `search_narrative` enforces current policy + canonical FTS parity for `scene_draft`, `chapter_draft`, `freeform_draft`, and `scene_note`; Ledger retains its separate epistemic ACL. Unknown kinds fail closed. This is verified in `novelforge_adapter/search.py` and `source_policy.py`.
- [~] Source-policy registry/API and shared resolver exist, but the registry CHECK and `SOURCES` map cover only those four writing kinds. Context applies it to active Scene Notes and explicitly selected revision drafts; it does NOT yet gate Beats, Outline, Scene Structure metadata, Character Arc, Summary Projections, or every accepted-prose path. The experimental retrieval bridge does not call this resolver. World Info remains a host boundary.
- [x] Implemented Schema 0.2.7 transactional physical purge of author-only Ledger records, branch taint, suppression/invalidation of both legacy `summaries` and `memory_summaries`, cancellation/fencing of Summary workers and chapter rollups, plus trusted branch/version-bound rebuild-manifest acknowledgement. This is Ledger-delete safety, not general source ACL coverage; clear does not regenerate summaries.
- [~] Regression coverage exists for policy CAS/hash/lifecycle, literal + FTS filtering, context note selection, summary invalidation, worker fencing, trusted clear, and tainted fork isolation. The full all-source migration/search-paging/Context-WAL/retrieval/World-Info matrix is NOT complete.
- [ ] UI controls/help localization and browser E2E remain deferred until PLAN3 UI phase.

## Context and FTS search snapshot consistency (27.12.2026)
- [x] Wrapped complete `build_context`, `build_writing_context` and `search_narrative` multi-query reads in one borrowed-or-owned SQLite read snapshot; nested calls do not start/finish a caller-owned transaction.
- [x] Added real two-Adapter/WAL regressions for Ledger mutation during base context assembly, manuscript outline mutation during writing context assembly, and secret `known_by` mutation between FTS ranking and ACL recheck.
- [x] Verified contract: in-flight response remains internally consistent; next request observes the committed state. This does not promise freshness or replace explicit branch-version fencing.
- [x] Unified backend workflow passed on code commit `f9968db25858f279383f6c0a2b6a42dc660a1311` (run `52149558136`; Adapter full regression + contract smoke + Windows storage jobs green). UI workflows remain deferred. This validates the snapshot tests present in that commit, not the still-open source-class ACL work below.
- [ ] Reveal-condition execution, author-only ACL semantics and fact-level summary ACL remain separate contracts; do not infer them from snapshot consistency.

# PLAN3 — План доставки фич и миграции 0.2.0

## Hybrid Narrative Memory — writing source bridge (27.12.2026)
- [x] Added read-only Adapter bridge for accepted scene/chapter drafts and current ready summaries; no schema, embeddings, FTS writes or generation wiring.
- [x] Recheck exact branch version, accepted pointer, content hash, object lifecycle, story ownership and active branch-local scene placement inside one WAL snapshot at both resolve and materialize.
- [x] Added regressions for candidate exclusion, accepted replacement, stale summary source, scene archive/restore, parent/fork reference isolation and concurrent second-connection writes during a snapshot.
- [ ] Run the unified backend + strict-contract workflow on the final package commit; do not activate production Context Builder until all source classes have canonical ACL/lifecycle contracts.

## Hybrid Narrative Memory experiment (27.12.2026)
- [x] Diagnosed failed checkpoint 20be15e: Ubuntu backend bridge test found missing type guard in `materialize_ledger`; Windows cross-process storage job passed. No UI tests were run.
- [x] Added early `RetrievalScope` validation to both bridge entry points, removed duplicate validation and expanded invalid-input regression.
- [x] Corrected backend checkpoint CI #7419 passed on dbff61f. UI visual E2E was still auto-triggered by the old pull_request path filter; changed that workflow to workflow_dispatch only, so visual UI tests remain dormant until the PLAN3 UI phase.
- [x] Previous backend checkpoint CI #7402 passed (18645c7).
- [x] Added ledger-only real Adapter bridge: branch state_version, record_version, lifecycle/assertion and existing ACL checked inside one read snapshot.
- [x] Added real Adapter regression tests and explicit backend CI step. No generation activation, no DDL.
- [x] Deferred explicit UI/browser checks behind manual workflow_dispatch run_ui=true until the PLAN3 UI section; backend and strict-contract checks remain automatic.
- [x] Added second-Adapter-connection source-revision and branch-version fencing tests; added real fork identity isolation and parent tombstone/child preservation test. CI for this exact package pending.
- [x] Added deterministic WAL snapshot semantics test: a second connection commits during an established read snapshot; the in-flight snapshot stays internally consistent and the old scope is rejected after snapshot close.
- [x] Added Ledger swipe deactivation/restoration regression: inactive source projections are hidden; selecting the original swipe reactivates them only under a fresh branch scope.
- [ ] General writing-object archive/restore and delete-recovery remain separate lifecycle work; swipe restoration must not be represented as universal restore.
- [ ] Still required before activation: deterministic mutation during an open read snapshot, full archive/restore lifecycle coverage, and scene/draft/summary resolvers.
- [x] Deferred the separate UI visual E2E workflow to manual dispatch only; no visual UI workflow is intentionally scheduled during backend phases.
- [x] Acceptance fixture checkpoint CI #7393 passed (af845cd).
- [x] Added fail-closed RetrievalScope, SourceRef, explicit authorization and revision-fenced materialization contract; pure regression and real synthetic SQLite fence tests added.
- [x] Documented existing Context/Search host behavior and persistent projection migration matrix; no DDL.
- [ ] Await exact final CI; wire canonical Adapter ACL/lifecycle/revision snapshot only after integration tests. Real model benchmark remains blocked on model download.
- [x] Added synthetic Estaran acceptance v1: 10 documents, 12 queries, RU/UK/EN/JA/ZH, cross-language and branch/POV/revision decoys.
- [x] Added scoped FTS acceptance regression, bounded relevance grades, nearest-rank p50/p95 and early ground-truth validation.
- [ ] Await exact CI; run real model benchmark and production Context Builder ACL integration separately. No migration.
- [x] Previous run #7368 / 52089747754 passed on documentation checkpoint 0304e95; no local model inference established.
- [x] Added separate Blink and Shimmer query timing, zero dense-vector abstention, model revisions and corpus SHA-256 in report.
- [x] Benchmark input rejects unknown authorized IDs, duplicate queries and non-synthetic input before model loading; added regression tests.
- [ ] Await exact final CI and run actual model smoke on network-enabled host; DNS unavailable in current execution environment. No migration or production activation.
- [x] Previous baseline/verifier CI #7356 passed (01023398).
- [x] Added offline scoped Blink/Shimmer adapter, stable tie ordering, finite score checks and synthetic regressions.
- [x] Added four-channel FTS/Blink/Shimmer/RRF benchmark runner; dense/sparse latency is measured jointly, not separately.
- [x] Downloader refuses stale nonempty destinations and verifies checksums after download.
- [ ] Run exact new CI; actual weights/inference blocked by execution environment DNS. Run explicit download and benchmark on network-enabled host; no production integration or migration.
- [x] Benchmark harness package CI #7342 passed (cda641b).
- [x] Added isolated scoped SQLite FTS5 baseline, synthetic corpus runner and regression tests.
- [x] Added offline model artifact inventory/checksum verifier and regression tests.
- [ ] Execute FTS smoke CLI and verify CI for baseline package; record actual measurements, not estimates.
- [ ] Download Blink INT8/Shimmer outside Git, verify manifests and execute local inference; no model quality or activation claim.
- [ ] Implement actual model ranking adapters and compare FTS, Blink, Shimmer and RRF on authorized held-out queries.
- [x] Model preparation package CI #7326 passed (5edee68).
- [x] Added offline Recall@K, MRR@K, nDCG@K and full-return ACL leakage evaluator, synthetic Estaran smoke fixture and CLI; fixed genre audit multiline regex.
- [ ] Verify combined benchmark package CI and execute CLI against synthetic fixture; this is not model-quality evidence.
- [ ] Download optional models outside Git and run actual FTS/Blink/Shimmer rankings on authorized corpus; record revisions and hardware.
- [x] Added dependency-free scoped RRF and regression tests.
- [x] Documented Blink INT8 + Shimmer + FTS5 evaluation and security gates.
- [x] Previous hybrid retrieval push Adapter + Strict Contract run 52081869036 passed.
- [x] Added explicit model downloader with resolved revision and SHA-256 manifest, optional requirements and runbook.
- [ ] Verify final package CI; download models locally and run Estaran benchmark including ACL decoys.
- [ ] Implement scoped channel adapters and host revalidation before generation; no model activation claimed.
- [ ] Audit existing projection schema before any DDL; no runtime integration or model download yet.

## Architecture audit disposition — M0/F1–F9 (26.12.2026)

Status: implementation in progress; no infrastructure freeze or main merge.

### Combined continuation — UI grid and SQLite inventory (26.12.2026)
- [x] Adapter #7232 passed on f628cd2; UI #2305 still failed 390/1280. Split columns shrank but outer Scene/Sequel stacks retained intrinsic 398px tracks.
- [x] Explicit minmax(0,1fr) tracks and bounded grid width for all Scene/Sequel stacks; wrap headings and pills.
- [x] Initial direct SQLite connection inventory documented separately; not exhaustive.
- [ ] Confirm browser CI and complete repository-wide opener audit.
- [ ] Rollup debounce remains open: deterministic reconciliation is synchronous, not a durable worker queue. No debounce behavior claimed.

### Scene/Sequel containment follow-up — 26.12.2026
- [x] CI #7230 Adapter passed; UI #2304 failed 390/1280, passed 768. Browser diagnostics identified #sceneSequelPanel fields at 398px, outside prior #sceneDetailsFieldset selector.
- [x] Constrained actual Scene/Sequel stacks, split grid tracks, labels and form controls; no schema change.
- [ ] Verify final browser geometry at all three widths; do not mark UI green before CI.

### Combined continuation — 26.12.2026 (F1/F2 + UI)
- [x] CI #7220 on 498de78: Adapter + Strict Contract passed; UI #2300 failed only Scene Inspector containment at 390/1280 (25 tests, 2 failures).
- [x] Added explicit zero-min grid tracks and details width containment (a338290); added browser diagnostics for offending elements (356cb57). Browser result pending; previous CSS fix did not pass.
- [x] F1: validated Summary durable input identity against task columns and recomputed source content hash before dispatch/retry/completion (3c0c64d). Existing completion revalidates accepted pointer, branch, hash and lease under write transaction.
- [x] Added rehashed foreign target/draft/content/profile envelope regression (6a5d0c1); execution pending.
- [x] F2 audit: deterministic rollup already reconciles transactionally, stores ordered lineage, reuses equivalent archive and waits for missing sources; synopsis has manifest fencing and durable queue. No new DDL justified by this slice.
- [ ] Verify F1 regression and existing queue/rollup suite on final CI; verify visual containment on all viewport sizes. No green claim before completion.
- [ ] Pending debounce/coalescing policy and direct opener inventory remain open; do not confuse deterministic archive with provider synopsis queue.


### Combined CI recovery — 26.12.2026
- [x] CI #7209 exposed missing novelforge_output_contract in built wheel; added module to setuptools py-modules (3f0f599).
- [x] CI #2296 exposed three stale branch placement fixtures and two inspector overflow cases; added placements and containment CSS (08fb270 plus subsequent fixture/CSS commits).
- [x] Fixed restore self-hardlink rejection: preservation link is allowed only when it still refers to target and link count is exactly two; recheck snapshot sidecars under lease and before publication (52055a7).
- [ ] Confirm final combined CI, wheel install outside checkout, round-trip restore with keep_current and visual E2E. Do not mark green before results.
- [ ] Non-cooperating SQLite openers can race pathname checks; cooperative lease is not a universal filesystem lock. Windows directory fsync is not provided. No schema bump for these code-only fixes.


- [x] Restore rejects snapshot SQLite sidecars and hardlinked publication targets; backup rejects hardlinked existing destination (cc5b146).
- [x] Added restore snapshot sidecar and distinct hardlink regression (39134b0); CI verification pending.
- [ ] Audit migration runner transaction boundaries and cross-process lease; retain BEGIN IMMEDIATE unless actual journal-mode requirements justify EXCLUSIVE. Re-read version under lock.
- [ ] Add fresh/historical schema semantic fingerprint using table_xinfo, index_xinfo, foreign_key_list and required trigger/FTS behavior; compare data and strict positional contracts separately.
- [ ] Inventory all direct SQLite openers; enforce foreign_keys ON before RW transactions and verify setting.
- [ ] Test process-kill migration rollback, concurrent upgrade, stale sidecars, post-publication durability errors and Windows replacement.
- [ ] Verify branch placement collation, unique scope, fork/cherry-pick collisions, scoped rebalance thresholds and rollback.
- [ ] Probe actual FTS trigram creation and MATCH behavior; test ACL/branch filtering before LIMIT.
- [ ] Verify scene/chapter summary publication against expected revision, content hash, branch and complete source lineage; stale results must not overwrite accepted state.
- [ ] Coalesce pending rollup jobs with bounded debounce; preserve leased job fencing and follow-up scheduling.
- [ ] Use same ACL/state evaluator for preview and production; validate L3/L4 knowledge and exact source selection.
- [ ] Token estimator: provider capability, exact count where available, conservative fallback and reserved output budget.
- [ ] Replay: retain immutable input or resolvable versioned source snapshot, provider/model/preset/template and generation parameters; seed alone does not guarantee reproducibility.
- [ ] F6 analytics remains read-only; use projections only when query cost warrants.
- [ ] Run full CI on final combined head, including Linux and Windows storage. No claim of completion before green results.

### Package 4A — maintenance / snapshot source fencing (26.12.2026)

- [x] CI #7190 passed for observer lease fix (82896d2).
- [x] Restore now holds a shared snapshot lease throughout validation/copy and exclusive target lease; nonblocking acquisition prevents reverse-order deadlock.
- [x] Backup and restore fsync the closed staging file before publication; POSIX parent directory fsync follows atomic replace. Windows directory durability is not claimed.
- [x] Added snapshot lease contention and observer connection lifetime regression tests; execution pending on new CI.
- [x] Added wheel installation smoke gate outside checkout; execution pending.
- [ ] Recheck CI for e523e5d; complete direct opener inventory, hardlink alias policy, structured error classification, manifest and impact preview.
- [ ] Package 4A remains open; no schema change, no main merge. Post-publication directory fsync failure may report an error after replacement; do not blindly retry without inspecting target.


Актуально с 25.12.2026. Основной план реализации. PLAN2.md — архив достижений и проверок 0.1.4–0.1.28.

База: Schema 0.1.28 / Adapter 0.1.28.0-rc1 / Core 2.2.4. Цель: Schema 0.2.0 / Adapter 0.2.0.0-rc1. Рабочая ветка work/novelforge-output-contract-e1-e8, PR #3; main не изменяется.

### SQLite read-snapshot cleanup — 25.12.2026
- [x] Исправлен rollback read-only: при ошибке сброса query_only соединение помещается в quarantine, блокировка освобождается в finally.
- [x] При ошибке BEGIN и невозможности сброса query_only соединение также помещается в quarantine; BaseException не оставляет блокировку удержанной.
- [x] Добавлен fault-injection regression с реальным SQLiteStore, прокси соединения и проверкой освобождения RLock другим потоком.
- [ ] Выполнить локальные тесты и дождаться GitHub Actions; результаты не подтверждены.
- [ ] Проверить аналогичную семантику reset failure в commit() и сохранить первичную ошибку при двойном отказе.
- [ ] Проверить production integration snapshot, реальные ACL fixtures и исторические FTS migration fixtures.
- main не изменять до прохождения проверок.

### SQLite commit recovery — 25.12.2026
- [x] COMMIT перехватывает BaseException; при неудаче пытается ROLLBACK до освобождения lock.
- [x] При двойном отказе сохраняются обе диагностики, соединение помещается в quarantine.
- [x] Read-only COMMIT сбрасывает query_only с fail-closed поведением; при дополнительной ошибке сохраняется предшествующая диагностика quarantine.
- [x] Добавлены регрессии двойного отказа и reset failure (не запускались).
- [ ] Проверить локально и в CI; заменить приватную проверку RLock в тестах на межпоточную проверку.
- [ ] Production snapshot, ACL fixtures и исторические FTS fixtures остаются открытыми.

## Правила
1. Подключать state_conditions.py, ordering.py, chapter_synopsis_worker.py, observer_facade.py к рабочему pipeline.
2. Миграция — DDL, код, backfill и тесты одним функциональным пакетом.
3. Пакетная разработка: локальные проверки, затем один финальный полный CI на пакет.
4. Текущие версии в тестах через SCHEMA_VERSION и ADAPTER_RELEASE; исторические migration fixtures могут фиксировать исходную версию.
5. SQLite Adapter — единый источник истины. Candidate ≠ Accepted Manuscript ≠ Canon. Строгий CSP, без frontend build. main не изменять.

## Пакет 1 — State Conditions и хвосты 0.1.28

### Частичный прогресс
- [x] Adapter pure World Info selection и dry-run используют общий fail-closed state-condition gate (9adb4c2).
- [x] Добавлены регрессионные тесты: constant, keyword, null, отсутствие разрешённого snapshot.
- [x] Runtime import/normalization/export AST (c8da4be), минимальный public L1 snapshot (03087e2), интеграционные тесты (f60206c), структурная валидация evaluator (2831fef). CI не проверен.
- [ ] ACL snapshot для L3/L4 и остальные задачи пакета.
- CI и локальные тесты нового среза ещё не проверены; весь пакет не закрыт.
- [x] Runtime worldinfo.py: state_condition в KNOWN_ENTRY_FIELDS; AST validation при импорте и нормализации.
- [ ] Adapter world_info.py: evaluate_state_condition в select/dry-run; ошибки fail-closed.
- [ ] Context Builder: L1 public scalar allowlist и L4 POV-known scalar gate реализованы (859e6d5). L3 allowlist и полноценные ACL regression tests остаются открытыми.
- [x] Cherry-pick accepted draft: атомарно планировать one_line и detailed chapter rollups по фактической версии (9f7f0f8); интеграционные тесты ещё нужны.
- [x] Ledger location resolver: только точное casefold совпадение (8988ff5), regression fixture добавлен (c22c85c, 3fe16c7).
- [x] Schema verification: обязательные индексы idx_memory_summaries_lookup и idx_memory_summary_lineage_child добавлены (509ad10); существующий migration 0.1.25 создаёт их, отдельный DDL не добавлен.
- [ ] Интеграционные тесты ACL, скрытого секрета, rollup и location resolver.
- [ ] Локальные проверки и финальный CI пакета.

## Пакет 2 — Base62 branch-local placement, Schema 0.2.0
- [ ] _mig_020, версии и SQL: writing_scene_placements(branch_uid, scene_uid, chapter_uid, sort_key COLLATE BINARY, visibility_state, updated_at), PK(branch_uid,scene_uid), UNIQUE(branch_uid,chapter_uid,sort_key), RESTRICT FKs.
- [ ] Транзакционный backfill для каждой ветки, порядок (order_index,scene_uid), ключи generate_n_keys_between, видимость из writing_object_state. Проверить принадлежность глав истории ветки и отклонить неоднозначные данные.
- [ ] WritingMixin: move, split, merge, archive/restore в одной транзакции; generate_key_between; локальная перебалансировка главы текущей ветки при длине ключа >32; MAX_SCENE_SORT_KEY_LENGTH = 32; Move + Rebalance + Rollup атомарны, безопасная двухфазная замена UNIQUE ключей.
- [ ] Перевести hierarchy, timeline, scene queries и rollup manifest на branch-local порядок ORDER BY sort_key COLLATE BINARY,scene_uid.
- [ ] BranchMixin: fork snapshot/materialization, cherry-pick и ремаппинг ключей.
- [ ] Migration-тест заполненной 0.1.28 БД, FK check, паритет порядка, rollback, независимость родителя/форка, hot-gap.
- [ ] Локальные проверки и финальный CI.

- [ ] После успешной 0.2.0 перенести _mig_012–_mig_0128 в migrations_legacy.py без изменения поведения; проверять пустую и историческую БД, rollback и повторный upgrade.

## Пакет 3 — LLM Synopsis и RuntimeObserverFacade
- [ ] Worker и memory-runner маршрутизируют generate_chapter_summary_rollup в chapter synopsis worker.
- [ ] После готовности scene summaries автоматически enqueue synopsis при включённой настройке и отсутствии активного fallback.
- [ ] Runtime/server lifecycle: observer startup и shutdown, освобождение ресурсов.
- [ ] Автоматический deterministic rollup fallback при деградации; восстановление штатного режима после успешных ответов.
- [ ] Сквозные тесты двух сцен и provider degradation/recovery.
- [ ] Локальные проверки и финальный CI.

- [ ] Observer: bounded UTF-8 zlib compression (80–8192 bytes, ratio <0.22), hysteresis 3 unhealthy / 6 healthy; проверить multilingual false positives, boundary, fallback/recovery и отсутствие raw output в meta.

## Package 4A — SQLite / FTS5 recovery (2026-12-25, approved design; implementation pending)

Source: SQLite 3.55 review and follow-up discussion, 25.12.2026. This section supersedes conflicting Package 4 FTS wording; existing Package 4 UI/Windows tasks remain open. No item below is completed by this planning update.

### Release gate and inventory
- [ ] Resolve Package 2 / Schema 0.2.0 release dependency first: verify actual branch HEAD, schema version, migration registry, DDL and CI; do not assume 0.2.1 shipped merely from earlier discussion. If 0.2.1 was released, never rewrite it; register forward repair 0.2.2 after 0.2.0/0.2.1. If not released, record evidence and explicitly decide release sequence before editing migration history.
- [ ] Inspect actual FTS table definitions (ordinary/external/contentless), five canonical source queries, trigger SQL and identity mapping; record exact filenames and version gates.
- [ ] Establish baseline on fresh DB, populated historical DB and upgrade fixture; record exact commit, Python, SQLite runtime/source ID and CI status.

### CI runtime alignment (2026-12-25, pending verification)
- [x] Main Linux adapter CI explicitly selects Python 3.14; Windows storage and UI E2E aligned to 3.14.
- [x] setup-python updated to v7; adapter CI reports Python, SQLite version/source ID, compile options, trusted_schema and probes FTS5 trigram.
- [x] Corrected stale release assertions to schema 0.2.2 and added literal/snapshot test invocations.
- [ ] Confirm hosted Linux and Windows logs and actual SQLite versions; verify complete CI.
- [ ] Add Python 3.15 compatibility lane after baseline passes; preserve 3.11 minimum until separately decided.
- Python upgrade does not repair existing SQLite migration/index defects; capability diagnostics must use the actual connection.

### Literal search checkpoint (2026-12-25, unverified)
- [x] Opt-in adapter API mode="literal"; default morphology unchanged. Canonical five-source scan, NFC/casefold, literal punctuation, branch filtering, deterministic source/UID order and ACL before final limit.
- [x] Added pure Unicode and canonical SQLite fixture covering hidden ledger rows before a public hit, branch isolation and lifecycle.
- [ ] Execute existing/new tests in combined CI; verify API callers and add explicit server/UI mode before advertising it.
- [ ] Benchmark large databases, bounded scan policy and snippet highlighting. Literal scan is not ranked and is intentionally not accelerated yet.

### Literal search test discovery repair (2026-12-25)
- [x] Moved empty/unknown kinds and title-only snippet regression methods into LiteralSearchTests before unittest.main(); commit 4cc7251.
- [x] Source review confirmed the previous placement made both methods unreachable under direct execution and absent from unittest class discovery.
- [ ] Verify actual executed test count and results in GitHub Actions; source repair is not a passing test run.

### Literal read consistency checkpoint (2026-12-25, unverified)
- [x] Added SQLiteStore.read_snapshot() using existing reentrant lock and read-only transaction; borrows existing caller transaction without committing or rolling it back (a59c933).
- [x] Literal search holds one snapshot across canonical pages and ACL reads, with branch recheck inside snapshot (48eb508).
- [x] Added disk-backed WAL regression for concurrent writer between pages, caller-owned transaction preservation and exception cleanup (c78d967).
- [ ] Execute regression and verify SQLite runtime/CI. Morphology path and snapshot backup integration unchanged.
- [ ] Review cleanup failure behavior and production latency of long scans; no production release claim.

### Literal search follow-up (2026-12-25, unverified)
- [x] Explicit empty kinds collections now return no results, matching morphology filtering semantics; unknown kinds do not expand the scan.
- [x] Title-only matches return title text as snippet instead of unrelated body content.
- [x] Added regression cases for empty/unknown kinds and title-only snippets.
- [ ] Run targeted literal search tests and full combined CI; verify snapshot consistency and bounded scan before production enablement.
- [ ] Wire explicit API/UI mode and document unranked deterministic ordering.

### Snapshot primitive — implementation checkpoint (2026-12-25, unverified)
- [x] Added `novelforge_adapter/sqlite_snapshot.py`: standard-library online backup, read-only source, quick_check, optional validation callback, temporary file and atomic publication.
- [x] Added `tests/test_sqlite_snapshot.py`: committed WAL rows, snapshot restore read, failed validation cleanup, existing destination preservation and same-path rejection.
- [ ] Run targeted tests on supported Python/SQLite and Windows filesystems; hard-link publication may not work on every filesystem.
- [ ] Integrate only after defining maintenance locking, retention, permissions and restore workflow; no automatic migration backup is enabled yet.
- [ ] Run process-kill and concurrent-writer matrix against production adapter.
- Design reference: SQLite online backup API; no third-party package or copied external code.

### Implementation checkpoint — 2026-12-25 (unverified)
- Branch-only changes; no main merge or release claim. Local tests and CI remain unverified.
- Forward migration 0.2.2 and canonical parity verifier are present in the branch; release history and historical fixtures remain to be verified.
- Migration runner now re-reads the schema version under BEGIN IMMEDIATE, avoiding stale pre-lock decisions. Internal `_migrate(write_version=True, dry_run=True)` executes migrations and structural checks then rolls back; it is not yet a public CLI or automatic backup facility.
- Added regression cases for dry-run rollback and TEMP-trigger failure on version marker write. These are committed but not executed in this checkpoint.
- FTS5 documentation §4.3.4 explicitly says LIKE with ESCAPE is not optimized by trigram. Short MATCH tokens (<3 Unicode characters) do not match; short LIKE/GLOB patterns may scan. Keep literal substring and morphology semantics distinct.
- trusted_schema is per connection; diagnose actual configuration and fail explicitly on incompatible trigger use. Do not silently enable it for untrusted databases.
- NFC + Python casefold is implemented for opt-in literal search; production API/UI exposure and consistency checks remain pending. It does not equate ё and е. Keep wildcard characters literal and ACL filtering before final LIMIT.
- Standalone online backup primitive and WAL snapshot fixture are implemented; production integration, process-kill and restore matrix remain pending. Do not copy only the main DB file. External tools and native extensions remain P2 until independently verified.

### P0 — migration and search correctness
- [ ] Add forward migration when release gate confirms it: replace all applicable INSERT/UPDATE/DELETE triggers using qualified NEW/OLD; preserve existing valid table type.
- [ ] Rebuild from canonical eligible records, not derivative FTS; preserve branch/source-kind/source-ID identity; test collisions and all lifecycle transitions.
- [ ] Integrate with existing migration transaction owner: individual execute, no executescript implicit-commit hazard; atomic version marker, rollback and retry; test existing transaction and competing writer.
- [ ] Probe trigram on actual connection; classify only known unsupported capability as fallback, propagate corruption, I/O and migration errors.
- [ ] Verify FTS integrity and semantic parity against canonical sources; test stale/extra/missing rows and known MATCH results.
- [ ] Route short CJK and literal wildcard queries through canonical fallback where needed; compare parameterized LIKE ESCAPE and instr semantics; do not promise trigram acceleration for ESCAPE.
- [ ] Apply canonical branch, lifecycle and ACL filtering before final LIMIT for every backend; test L4, hidden/archived records and no metadata/snippet leakage.
- [ ] Regression matrix: all five sources; pre-existing CJK before migration; broken 0.2.1 fixture where applicable; collision, update/delete/archive/restore, idempotence, injected rollback, concurrent writer, unsupported tokenizer and corruption.
- [ ] Run focused local tests first, then complete batch regression/CI; record commands, environment, exact HEAD and results. No production release or main merge without separate decision.

### P1 — runtime and operations
- [ ] Runtime report: Python version, SQLite version/source ID, capability probes, backend and fallback reason; distinguish feature support from security baseline and vendor backports.
- [ ] Defensive connection configuration where supported; test compatibility with migrations and maintenance connections.
- [ ] Disk-backed fault injection, snapshot/restore through SQLite backup API, WAL concurrency and process-kill coverage coordinated with existing recovery plan.
- [ ] Inspector/Status Board wiring and Windows Python 3.14 runner; verify real loaded SQLite DLL separately.
- [ ] Update Help, README EN/UK and migration notes after verified implementation; keep pending items unchecked.

### P2 — isolated prototypes, no required runtime dependency
- [ ] Benchmark ordinary/external/contentless-delete FTS, short CJK LIKE vs instr, SQLite builds and index size at 10k/100k/500k; record correctness and p50/p95/p99.
- [ ] Evaluate sqlean-text, Lindera, optional N-gram tokenizer, JSONB diagnostics, diskused/dbstat, CLI tests and Python 3.15 grapheme handling.
- [ ] Vec1 streaming/hybrid retrieval: prototype canonical identity and ACL filtering before considering schema integration; no production L4 vector storage.
- [ ] Record version/license/platform and measured benefit before adopting any native extension.

## Пакет 4 — CJK, UI, Windows
- [ ] FTS5 trigram CJK, триггеры синхронизации и migration 0.2.0/0.2.1.
- [ ] CJK queries длиной >=3, ACL-фильтрация до выдачи.
- [ ] Inspector/Status Board: ready/waiting/deterministic_fallback без лишних запросов.
- [ ] Windows Python 3.14 local_test_runner.bat.
- [ ] Live KoboldCPP/LM Studio: generation, stream cancellation, background worker, model switch.
- [ ] DOCX/PDF/EPUB export в целевых ридерах.
- [ ] Локальные проверки и финальный CI.

- [ ] После проверки изоляции тестов настроить pytest -n auto в CI и local_test_runner.bat; добавить pytest-xdist, проверить shared ports/files и serial exceptions.
- [ ] Runtime generate: context_build_ms, provider_ms, persist_ms в diagnostics.jsonl; монотонный таймер, запись в finally без raw prompts/outputs; тесты успеха и ошибок.
- [ ] Архивировать проверенные устаревшие docs в docs/archive/ с сохранением истории и исправлением ссылок; не удалять активные контракты.

### Последний срез Package 1 — CI и локальные тесты не проверены

Cherry-pick использует post-trigger version и оба rollup в одной транзакции; location exact; schema verifier требует существующие индексы; L4 ограничен POV-known scalar фактами. Fresh SQL сам не содержит memory summary DDL — его создаёт migration 0.1.25. Проверить fresh/historical DB и добавить cherry-pick/ACL integration tests до закрытия пакета.

## Критерий завершения
Код интегрирован, тесты написаны и выполнены, CI подтверждён, документация обновлена. Независимые физические удаления и main merge требуют отдельного решения.

### Compatibility 0.2.0 readiness

Dynamic SQL placement assertion (10c3b47), complete test restart cleanup (8a7e9b9), behavioral header cleanup (45d4675). Parser version 0.1.9 unchanged. CI pending; actual migration/backfill/rollback tests remain mandatory.

### Дополнение: экспериментальный каталог пресетов

- [x] Добавлены Voyage Micro RP, Reasoning Architect, Dialogue & Banter Spark; Slow Burn Tension и Unreliable Narrator; два экспериментальных model profile. Core 2.2.4 и схема не изменяются.
- [x] Добавлены восемь локалей и регрессионные тесты ссылок на Core, уникальности, tracker allowlist и локализации (тесты ещё не выполнены).
- [ ] Подтвердить reasoning_effort через реальный provider capability path и capability-specific тесты; текущий PRESET_SAMPLING_MAP не передаёт этот параметр, поэтому он намеренно не объявлен рабочим.
- [ ] Измерить фактический token budget Voyage Micro RP и сравнить модели/бэкенды; 1.5k не гарантируется. Проверить runtime resolution и полный CI нового коммита.

### Package 1 — CI repair и cherry-pick regression

- [x] Исправлена ошибка NEW_LABELS: set вместо list в extended catalog test (по логу CI 51768708862).
- [x] Добавлены интеграционные тесты двух rollup kinds, post-write version и rollback при отказе второго scheduler. Выполнение тестов ожидается в CI.
- [ ] Проверить новый CI; L3 public allowlist, реальные ACL integration tests и fresh/historical index verification остаются открытыми.

### Package 1 — ACL integration и публичный L3 snapshot

- [x] CI предыдущего среза 57025af: run 51769250457 — success (push).
- [x] L3 World Info conditions: только Core INIT observable scalar appearance/atmosphere; конфликтующие карточки делают путь неизвестным.
- [x] L4 regression: explicit POV known_by, отсутствие POV, participant-only knowledge, конфликт и отрицание неизвестного.
- [x] Keyword scan использует только public scene fields вместо сырого scene payload; исправлен порядок fixture content_hash/payload.
- [ ] Проверить CI нового атомарного среза, fresh/historical index verification и остальные пакеты.

### Package 2 — staged placement backfill primitives

- [x] Добавлен pure fixed-width Base62 key generator и branch-owned backfill helper; требует транзакцию caller.
- [ ] Подключить DDL, migration и verifier в едином Schema 0.2.0 контракте; staged helper пока не вызывается runtime.
- [ ] Проверить исторические orphan scenes и fork snapshots до активации.

- [x] Placement projection preparation helper: constrained DDL, explicit backfill, cardinality/FK checks (not yet wired to automatic schema upgrade).
- [~] Runtime reader/writer and fork inheritance wiring is staged; historical DB migration and final cutover remain open.

### Package 2 — verified projection
- [x] Existing projection is verified against exact legacy ownership, chapter, key, visibility and timestamp; drift fails closed.
- [x] SQLite regression fixtures cover branch visibility, binary order, verified rerun, drift, orphan and foreign owner rollback.
- [ ] CI verification, historical fork snapshot audit, reader/writer cutover and schema version bump remain open.

### Community review
- [x] Optional bounded steering suffix in runtime user prompt; no system-prefix mutation.
- [x] Experimental GLM 5.3 sampling profile; cache behavior and model quality unverified.
- [ ] Inspector UI/API wiring, cache diagnostics, measured token budgets.

### Package 2 — placement corruption guard
- [x] Existing projection is verified even when its row count is zero; an emptied committed projection fails closed.
- [x] Added tests for legitimate empty initialization, corrupted empty projection, and interrupted multi-row backfill rollback/retry.
- [ ] Verify CI for this slice; historical fork audit and full reader/writer cutover remain open. Schema 0.2.0 is not enabled.

### Package 2 — staged branch-local reader
- [x] Explicit branch/chapter isolation, active-only default, visibility opt-in.
- [x] Binary cursor pagination and bounded limit; missing projection fails closed.
- [x] Regression tests for parent/fork/foreign isolation, archive/tombstone and pagination.
- [x] Branch-local reader/writer and fork/rollup paths are staged; schema migration, final cutover and historical migration matrix remain open.

### Package 2 — staged transactional reorder
- [x] Branch/chapter-scoped reorder with expected-order stale-write guard and explicit inclusion of hidden placements.
- [x] Collision-free temporary keys, final order verification, no-op detection and caller-owned rollback.
- [x] Tests for fork isolation, stale requests, duplicate/missing scenes, no-op timestamps, injected mid-write failure and retry.
- [x] CI for the staged helper slice passed; production runtime writer, cross-chapter move, fork inheritance and rollup still required (see unified wiring checkpoint below).
- [ ] Require serialized write transaction at production integration boundary; no implicit commit or legacy dual-write in staged helper.

### Profile contract repair
- [x] GLM 5.3 uses nested settings_overrides and repetition_penalty; i18n key added.
- [x] Catalog regression checks exact resolver input. CI verification pending.


### Package 2 — cross-chapter staging and transition blockers
- [x] Staged branch-local cross-chapter move with stale source/target guards, target ownership validation, visibility preservation and caller-owned rollback.
- [x] SQLite integration fixture covers fork isolation, stale requests and rollback.
- [x] Staged writer wiring and CI verification now exist; Schema 0.2.0 migration and complete historical migration matrix remain open.
- [ ] Review supplied test audit before schema activation: historical version assertions, rollback fixture FK cleanup, rollup order mutation through public API, direct SQL fixtures, and branch-isolation expectations.
- [ ] Resolve fixed-width backfill versus variable fractional ordering contract before connecting ordering.py to placement DDL; do not mix formats silently.


### Объединённый блок: проверка шести замечаний

- [x] Auto-repair: block-only ответ без сохранённой прозы не вызывает второй LLM запрос; регрессия проверяет число вызовов и нулевые попытки.
- [x] GLM 5.3: профиль уже содержит i18n_key и settings_overrides в текущем HEAD; дополнительная правка каталога не требуется.
- [~] Placement staging: единый variable-length Base62 формат ordering.py, backfill, cursor, reorder и move; добавлена пороговая ребалансировка >32. Это НЕ production cutover: миграция, branch creation, writing.py/branches.py, hierarchy/timeline/rollup и dual-write ещё не переключены. Schema остаётся 0.1.28 до полного атомарного перехода.
- [ ] Synopsis/observer production routing и fallback не заявлены завершёнными: необходим отдельный сквозной worker/server/plugin lifecycle с тестами lease/provider/fallback.
- [~] on_edit принимает optional swipe_uid и ограничивает прямые проекции и dependency roots; отсутствие UID сохраняет legacy поведение. Необходимо подключить host callback и проверить интеграцию нескольких свайпов до закрытия пункта.
- [ ] CJK trigram FTS и триггеры синхронизации не реализованы в этом блоке; текущий unicode61 prefix не решает поиск в середине строки.

- Rebalance staging: temporary namespace ниже минимума старых и новых ключей; добавлена регрессия длинного ключа и no-op повторного запуска.


### Package 2 — unified branch-local runtime wiring checkpoint (CI verified)

- [x] Backfill now creates a placement for every story-shared scene in every branch of that story; a missing optional scene-state row no longer silently drops a scene.
- [x] Ownership audit distinguishes scenes with no story branch from optional missing branch-state rows and rejects foreign/unresolved branch owners.
- [x] Placement verifier checks cardinality, branch/story ownership, fractional Base62 encoding, visibility/state parity and foreign keys. It deliberately does not compare moved branch placement against legacy shared order_index/chapter_uid.
- [x] Root branch initialization derives a legacy baseline; forks copy exact parent placement chapter/key/visibility and snapshot read-back includes placement rows.
- [x] New story-shared scenes are inserted into each branch's local chapter after the branch-local split anchor (or appended to the selected physical chapter); sort-key hot gaps trigger chapter-only rebalance above 32.
- [x] Writing hierarchy, archived scene view, scene timeline, target lookup and target audit use branch-local placement coordinates when projection exists.
- [x] Scene create, split, merge, archive/restore, same-chapter reorder and cross-chapter move update branch placements transactionally; legacy writing_scenes order columns are not physically renumbered by branch-local move/split.
- [x] Context scene/neighbor windows, continuity scene traversal and archive preview/apply, Author Notes Audit visibility, Chapter Summary source manifests/lineage, export, compile and manuscript statistics use branch-local placements.
- [x] Branch fork/cherry-pick rollup chapter lookup uses target/child branch placement ownership.
- [x] Integration regression covers parent/fork order isolation, physical legacy row immutability on move, timeline, archive/restore, child fork inheritance, new scene propagation and new root branch baseline.
- [x] CI for HEAD `de6974d9f932b830fd23c4796f7fadb2f14d9af3`: Adapter + Strict Contract run 51792885465 success; Windows cross-process tests success; UI visual E2E run 51792885464 success.
- [ ] Add dedicated integration assertions for post-move Chapter Summary manifest order, Author Notes Audit, export/compile ordering and chapter archive cascade across branches.
- [ ] Implement and register atomic `_mig_020`, canonical DDL structural verification, Schema/Adapter/package version bump, historical 0.1.28 populated DB migration, fresh install, failure rollback, FK check, idempotent upgrade and old fixed-width staging-table conversion.
- [ ] Complete final schema activation only after every reader/writer surface and migration/rollback test is covered. Do not enable schema 0.2.0 or declare Package 2 complete before this.


### Package 2 — Schema 0.2.0 migration groundwork (not activated)

- [x] Added callable `_mig_020` under a savepoint; placement table, branch/story owner guards, immutable identity guard, lifecycle-to-visibility triggers, ordering index and canonical structural verifier.
- [x] Added direct migration tests for branch backfill, fork inheritance, rerun, lifecycle trigger synchronization, foreign-story rejection and savepoint rollback.
- [x] Added conversion of the early fixed-width (10-character) staging table to variable-length fractional Base62; existing branch-local key order is preserved and missing branch/scene pairs are recovered without overwriting existing local order.
- [x] Migration preflight detects legacy `scene_moved` / `scene_split` / `scene_merge` events performed while a sibling branch existed. Those records are ambiguous because the old shared `writing_scenes.order_index` may have mutated both branches; migration now fails closed rather than fabricating historical branch-local intent.
- [x] New placement-aware move/split/merge audit writes keep the established `writing_audit.action` CHECK values and use `actor='branch-local:<actor>'`; legacy audit history remains distinguishable without a table rebuild.
- [x] Placement owner verification and INSERT/UPDATE guards require source scene story, destination chapter story and owning branch story to agree; same-story cross-chapter moves remain valid.
- [ ] Register `_mig_020` in the ordered migration chain and change `SCHEMA_VERSION` / `ADAPTER_RELEASE` / `pyproject.toml` only after the migration and historical fixture matrix pass.
- [ ] Add representative populated Schema 0.1.28 fixture with old global scene moves, fork snapshots, archived/tombstoned scenes and partially populated `writing_object_state`; verify safe upgrade or explicit fail-closed report.
- [ ] Verify conversion/rollback against an already-created early fixed-width staging database with indexes and foreign keys enabled.
- [ ] Add new placement table to `_verify_structure`'s conditional 0.2.0 requirements and fresh-install tests.
- [ ] Add placement tests for split/merge, chapter archive cascade, Author Notes Audit, export/compile, summary manifest, and post-move nested fork before activating 0.2.0.
- [ ] No production Schema 0.2.0 activation yet; databases remain at 0.1.28 until all checks are complete.


### Package 2 — historical migration safety follow-up
- [x] Actual branch HEAD 3559a3f: Adapter/Strict Contract push CI success (51796028480).
- [x] Legacy shared-order audit treats NULL actor as unknown legacy provenance rather than excluding it through SQL three-valued logic. Ambiguous history still fails closed; branch-local marker remains explicit.
- [x] Direct adapter migration regressions: NULL actor rejection, no partial DDL, explicit provenance correction and retry; optional missing fork scene-state row still receives baseline placement; missing immutable-identity trigger is detected and restored on migration rerun.
- [x] Canonical structural verification now checks visibility CHECK constraint and non-null integer updated_at declaration, in addition to existing key/PK/FK/index/trigger/data checks.
- [ ] Ordered migration registration, 0.2.0 version bump and fresh/historical full-chain activation remain gated on integration matrix and CI for this commit.

### Package 2 — ordered migration transaction boundary
- [x] `_ensure_schema()` finalizes `schema_version` inside the ordered migration transaction, after structural and rollup verification; direct `_migrate()` retains the existing marker-ownership behavior.
- [x] Current-version reopen still runs both structural verifiers; migration path reports whether it upgraded so checks are neither skipped nor needlessly run outside the transaction.
- [x] Regression exercises `_ensure_schema()` from a historical marker, injected verifier failure, rollback of DDL/version, successful retry and idempotent reopen. Existing 0.1.23 schema test continues to assert that direct `_migrate()` does not advance the marker.
- [ ] Confirm CI and complete the remaining 0.2.0 activation matrix; `_mig_020` is still deliberately unregistered and version remains 0.1.28.

### CI repair — ordered migration early-return regression
- [x] Fixed migration control flow: successful-upgrade return now occurs only after the transaction commits; the previous misplaced return skipped every migration step.
- [x] Ordered-upgrade test now removes 0.1.28 rollup tables, injects a failure, verifies rollback, retries and asserts the missing tables are actually recreated.
- [ ] Confirm adapter CI and Windows cross-process tests after this repair. Schema 0.2.0 remains unregistered.

### Package 2 — placement migration and cross-surface integration matrix
- [x] CI #51801796720 confirms ordered migration rollback/retry and preserves direct `_migrate()` marker ownership.
- [x] Added fixed-width projection conversion rollback coverage with foreign keys, an explicit ordering index and trigger; verifies original DDL/data survive injected failure and retry converts to fractional keys.
- [x] Added real Adapter cross-surface test: branch-local reorder changes Summary manifest and Compile/Markdown export order in the parent, leaves sibling fork order intact, and is inherited by a nested fork.
- [x] Author Notes Audit regression verifies branch scoping after placement-based reorder and read-only behavior.
- [ ] Run CI for this combined regression slice. Full 0.2.0 migration registration/version activation remains gated by broader historical fixture matrix and schema verifier wiring.

### CI discovery correction — explicit placement test execution
- [x] Confirmed previous adapter workflow did not execute the new placement backfill/schema/cross-surface test modules as standalone jobs; successful general CI was not evidence for these tests.
- [x] Added py_compile coverage and an explicit CI step for `test_placement_backfill.py`, `test_adapter_020_placements.py`, and `test_placement_integration_surfaces.py`.
- [ ] Await this targeted CI result before treating the placement migration and output-surface regression matrix as verified.

### Placement test expectation correction
- [x] CI exposed two stale test assumptions, not implementation defects: `bad` is a valid Base62 fractional key, and the rebalance fixture had moved its scene after its sibling before asserting original order.
- [x] Use an actually invalid cursor key (`bad!`) and a >32-character valid key that remains before the same sibling; rebalance now tests order preservation rather than order inference.
- [ ] Re-run the explicit placement suite, then review the Adapter 0.2.0 schema activation gate.

### Placement migration fixture repairs
- [x] Lifecycle synchronization test now seeds an actual branch-local scene state row before running the placement migration; it validates the existing row's tombstoned/active transitions against the installed trigger.
- [x] NULL actor preflight test now uses an explicit historical nullable audit-table fixture. Current 0.1.28 schema correctly rejects NULL actor at insert time.
- [ ] Re-run explicit placement suite including cross-surface integration; do not activate 0.2.0 until all tests pass.

### Fork/Summary cross-surface investigation
- [ ] Targeted CI exposed that a fork's branch-local Summary manifest reports `scene_not_accepted` after parent Draft acceptance. Added explicit assertions for child state rows, remapped accepted Draft pointers and accepted status to isolate whether the defect is in fork snapshot materialization or in the manifest join. Production behavior not changed pending diagnosis.

### Fork/Summary test fixture correction
- [x] Diagnosed the missing child state: the integration fixture passed `fork-chat` as the third positional `chat_uid` argument and omitted the fourth `parent` argument, so it created a second root branch.
- [x] Corrected the fixture to call `ensure_branch(..., parent="main")`; production snapshot materialization was not changed based on this false alarm.
- [ ] Re-run cross-surface assertions for a genuine child fork and nested fork.


## Package 2 — Schema 0.2.0 activation candidate (25.12.2026)
- [x] Registered _mig_020 after _mig_0128 in the ordered migration chain.
- [x] Bumped SCHEMA_VERSION=0.2.0, ADAPTER_RELEASE=0.2.0.0-rc1 and package metadata to 0.2.0.0rc1.
- [x] _verify_structure requires and fully verifies writing_scene_placements for 0.2.0 and newer; current-version reopen remains fail-closed.
- [x] Added a populated 0.1.28 root/fork upgrade through _ensure_schema(), checking placement cardinality, FK validity, version marker and idempotent reopen.
- [x] Updated current-version tests, version hygiene, release workflow assertions, README languages and migration specification.
- [x] Pre-activation integration baseline run #51804220553 passed Adapter and Windows jobs, including 19 backfill tests, 10 direct migration tests and Summary/Compile/Export/Author Notes/nested-fork integration.
- [ ] Await CI for the activation commit itself before calling Schema 0.2.0 production-verified.
- [ ] Chapter-level archive cascade and permanent-delete retention remain separate lifecycle work; physical purge remains disabled.

### Branch snapshot exactness hardening
- [x] Fork materialization now verifies the complete placement projection values (branch identity, scene, chapter, fractional key, visibility and timestamp), not just row count.
- [x] Added an integration test that verifies an untouched fork snapshot and detects silent placement-row drift even when the row count is unchanged.
- [ ] Await CI after the Compile/Export fixture adaptation and fork snapshot verification change.

### Branch-local parent resolution after cross-chapter movement
- [x] Scene acceptance now resolves its parent chapter through the branch placement row, so queued chapter-summary invalidation/rebuild targets the moved scene's current chapter.
- [x] Scene and Chapter continuity audits now perform sibling numbering/time checks against the same branch-local placement order used by the Navigator and Compile/Export.
- [x] Added a cross-chapter integration case covering moved scene acceptance, rollup dispatch parent, source/destination chapter audit and branch timeline.
- [ ] Await the full Adapter and Windows CI run for this integration slice.

### Branch-aware Permanent Delete impact preview
- [x] Permanent Delete remains disabled, but its impact preview now reports the selected branch's current chapter and every branch's placement identity, so a prior branch-local move is not misreported as the physical legacy parent.
- [x] Integration test confirms parent/fork placements differ and the impact preview reports both without mutating branch state.
- [ ] Await CI confirmation.

### Summary Queue legacy fixture migration for Schema 0.2.0
- [x] Raw-SQL chapter/scene fixtures in `tests/test_adapter_0127_summary_queue.py` now create matching branch-local placement rows; production rollup readers remain fail-closed and do not fall back to legacy order.
- [x] Historical test assertions now distinguish the 0.1.27/0.1.28 queue schema contracts from the current 0.2.0 Adapter release.
- [ ] Re-run Summary Queue, placement migration, cross-surface, full regression and Windows CI.

### Summary manifest legacy-order assertion repair
- [x] Four historical Summary Queue tests now reorder via public `move_writing_object()` and branch-local placement keys instead of mutating `writing_scenes.order_index`, which is no longer an ordering source after Schema 0.2.0.
- [x] Assertions use the resulting branch version and preserve the original intent: old archive is not reused after a real reorder, manifest validation is fenced, and a completed synopsis is hidden when its source placement manifest changes.
- [ ] Await Summary Queue and full targeted placement CI.

### Other historical writing fixtures on Schema 0.2.0
- [x] Adapter 0.1.8, 0.1.9 and 0.1.10 raw-SQL authoring fixtures now explicitly backfill branch placements before exercising Context, Draft and fork APIs.
- [x] Adapter 0.1.16 hierarchy test assertions now identify current Schema 0.2.0 while retaining its original physical hierarchy constraint checks.
- [ ] Confirm these compatibility suites in the current CI after this fixture batch.

### Chapter lifecycle cascade after branch-local move
- [x] Added a genuine fork integration regression: move a scene into a different chapter in the parent branch, independently archive a sibling, archive/restore that chapter, and verify only the chapter-cascaded scene is restored.
- [x] Assertions cover each branch's visible timeline and all four placement visibility rows; the fork retains the original scene location throughout.
- [ ] Await the targeted placement and full CI runs.

### Split/Merge integration after branch-local movement
- [x] Added a forked end-to-end test that moves a scene to a different chapter in one branch, splits it, and merges the new tail back; verifies parent branch order and chapter remain local while the fork retains its original chapter and both scene identities.
- [x] Confirms shared physical hierarchy metadata does not overwrite either branch's placement after split/merge.
- [ ] Await the full targeted CI result for this regression and Package 2.

### Summary Queue rollup expectation correction — automatic publication
- [x] Reordered-source test now asserts that the public move transaction creates a new current rollup and that persistence reuses it, while the immutable old archive remains unchanged.
- [x] Read-time archive drift test separately alters a valid fractional placement key without publishing a new projection, verifying that the old archive is rejected and not silently treated as equivalent.
- [ ] Re-run Summary Queue and targeted placement suites.

### Placement migration fixture trigger ownership
- [x] The pre-0.2.0 migration fixture now removes migration-owned placement sync/owner/identity triggers and the projection index together with the placement table; legacy writes before `_mig_020` no longer hit dangling trigger SQL.
- [x] `_mig_020` remains responsible for recreating and verifying the trigger set atomically.
- [ ] Re-run targeted placement CI and confirm the chapter lifecycle and split/merge integration regressions.

### Historical 0.1.9 test version hygiene
- [x] Removed a stale current-schema literal (`0.1.28`) from the historical Draft migration test; its meaningful assertion already compares the persisted marker to the imported `SCHEMA_VERSION`.
- [ ] Confirm historical Draft/Acceptance tests and full regression in CI.

### Historical Writing Context version hygiene
- [x] Removed the remaining hard-coded Schema 0.1.28 / Adapter 0.1.28.0-rc1 assertion from the 0.1.10 Context suite; release metadata is checked centrally, while the suite keeps its context and ACL assertions.
- [ ] Confirm Context Builder, remaining 0.1.18 and full regression jobs.

### Historical Character Arc fixture on Schema 0.2.0
- [x] Character Arc fixtures now initialize the branch placement projection before building branch scene context.
- [x] Its 0.1.17 migration fixture now removes placement DDL/index/trigger objects alongside later-version tables before replaying migrations, so 0.2.0 backfill is tested from a genuine pre-placement state.
- [ ] Confirm Character Arc suite, then full regression run.

### Author Notes Audit fixture on Schema 0.2.0
- [x] Author Notes Audit fixture backfills its direct-SQL scene before testing visibility/ACL filters, so its source inventory includes canonical branch placements.
- [ ] Confirm read-only audit and tombstone/Chapter cascade coverage in current CI.

### Quick Idea Inbox historical migration fixture on Schema 0.2.0
- [x] Rewind fixture now removes the placement projection plus its five migration-owned sync/owner/identity triggers and ordering index before setting schema marker to 0.1.18.
- [x] Preserves direct SQL scene rows and freeform audit history while exercising a true historical upgrade; current placement table is no longer mistaken for a valid pre-existing projection.
- [ ] Confirm Quick Idea Inbox migration and complete placement integration CI after fixture correction.

### Placement lifecycle trigger test branch scoping
- [x] Lifecycle sync assertions now select the explicit `main` placement. A shared scene UID legitimately has one row in each branch; an unscoped query could read the fork's still-active row and report a false trigger failure.
- [ ] Confirm explicit migration/placement suites and full CI after the fixture corrections.

### Package 2 — post-activation implementation/documentation consistency
- [x] Current working tree is Schema 0.2.0 / Adapter 0.2.0.0-rc1; ordered migration includes _mig_020, package metadata is aligned, and branch-local reader/reorder/move helpers are wired into production hierarchy, Compile, Summary and Writing paths.
- [x] Removed stale "staged/not wired to production" claims from placement helper docstrings; clarified transaction ownership, canonical branch-local reads, and the deliberate retention of legacy scene columns as identity metadata.
- [ ] CI confirmation remains pending for the complete historical + placement + cross-surface suite. Do not mark Package 2 fully verified until the current run succeeds.

### Quick Idea Inbox concurrent Adapter fixture on Schema 0.2.0
- [x] Common Quick Idea Inbox setup now initializes branch-local placement after its direct-SQL scene insert. A second Adapter connection can verify the current schema without bypassing the canonical placement invariant.
- [x] The 0.1.18 rewind regression continues to explicitly remove the 0.2.0 table/triggers/index before replaying the full migration chain.
- [ ] Confirm full CI (the previous run passed all Package 2 placement and migration steps; only this stale direct-SQL fixture failed).

### Quick Idea Inbox lineage fixtures after placement cutover
- [x] The shared accepted-summary helper now initializes branch-local placement for scene fixtures inserted through direct SQL, across all branches in the story and within a single transaction.
- [x] Covers both the separate-story cross-branch lineage test and same-story wrong-chapter lineage test without weakening production fail-closed scene acceptance.
- [ ] Confirm full CI; previous run passed migration, all placement suites, Summary Queue and Windows tests, and failed only on this direct-SQL fixture gap.

### Package 3 — opt-in settings control surface
- [x] Added persistent, schema-free Adapter setting for automatic chapter synopsis dispatch; default is disabled, profile identity is validated and stored in `meta`.
- [x] Exposed GET/POST `/api/settings/chapter-synopsis` in standalone Authoring server and matching JSONL worker operations / SillyTavern bridge allowlist.
- [x] Worker integration test confirms default-off, enable/profile roundtrip, disable/reset and strict boolean validation.
- [ ] Run full CI with the new opt-in auto-enqueue, observer fallback/recovery and settings control surfaces.

### Compatibility Checker 0.2 placement assertion
- [x] Fixed the new 0.2.0 table-presence assertion: the raw regex now uses a true word-boundary token rather than searching for a literal backslash sequence.
- [ ] Confirm `compat_check.py` and the full CI on the current combined branch head.

### Package 3 — inference and runner route regression
- [x] Added direct dispatch tests for the multi-scene chapter synopsis task: strict provider pin, ordered source envelope, validated LLM result, provider-error extractive fallback, and repeated-output loop fallback.
- [x] Added a Node runner regression proving the `generate_chapter_summary_rollup` task type reaches the Python inference subprocess and the explicit deterministic-fallback result is passed unchanged to durable completion.
- [ ] Confirm the new inference/runner tests and combined CI.

### Package 3 — observer byte-bound and UI API verification
- [x] Loop detector now caps the actual UTF-8 byte sample at 8192 (not code points) and uses an 80-byte minimum before compression ratio / diversity checks.
- [x] Added boundary, multilingual-variety, and oversized UTF-8 input tests; existing repeated-output and raw-prose persistence tests remain.
- [x] Added standalone Authoring GET/POST tests for the chapter synopsis opt-in endpoint, including strict boolean rejection.
- [ ] Confirm the complete CI run with auto-dispatch, inference, runner and observer boundary tests.

### Synopsis inference test fixture correction
- [x] Added the missing `json` import used by the synopsis result fixtures.
- [x] Corrected the fallback source fixture to contain actual newline-delimited scene sections, as required by the deterministic parser, rather than literal backslash-n text.
- [ ] Re-run inference/runner, auto-dispatch, observer and full CI checks.

### Package 3 — SillyTavern memory-runner Observer bridge
- [x] Added JSONL operation to persist bounded inference health signals through RuntimeObserverFacade using the existing Adapter database; exact types, finite duration and bounded output input are validated.
- [x] MemoryQueueRunner reports successful model/fallback outcomes and failed/malformed inference to Observer before durable task completion/retry. Telemetry errors are isolated and cannot change queue authority.
- [x] Tests verify provider-error fallback transitions, raw synopsis prose is absent from Observer meta, malformed telemetry flags are rejected, and the Node runner invokes the Observer bridge for an explicit fallback result.
- [ ] Re-run Package 3 inference/runner/observer tests and full CI.

### Compatibility Checker — migration-owned placement DDL
- [x] Replaced the incorrect static-SQL presence check with a source-level migration contract: schema 0.2.0 must register `_mig_020`, call `prepare_placement_table`, and the canonical builder must own the placement CREATE TABLE DDL.
- [x] Keeps `novelforge_adapter.sql` a valid 0.1.28 bootstrap baseline; migration-owned 0.2.0 tables are no longer incorrectly expected in that file.
- [ ] Confirm compatibility checker and the complete current CI.

### Observer hysteresis regression expectation
- [x] Runner bridge test now asserts the documented three-consecutive-unhealthy hysteresis (false for the first two observations, true on the third), rather than expecting fallback after every individual event.
- [ ] Re-run SillyTavern worker, runner and full Package 3 CI.

### Package 4 — Schema 0.2.1 migration and optional trigram storage
- [x] Ordered 0.2.1 migration probes FTS5 trigram support; unsupported SQLite builds persist an explicit unicode61 fallback marker and continue safely.
- [x] Supported builds create a derived trigram FTS index, sync triggers for all five narrative source types, rebuild from canonical FTS rows, and verify schema/trigger/cardinality parity.
- [x] Schema/Adapter/package metadata bumped to 0.2.1; 0.2.0 populated DBs upgrade through the new migration.
- [ ] CJK query routing, substring/update/delete/branch/ACL tests, fallback CI and Windows CI remain pending.

- [x] SearchMixin selects the trigram index for CJK tokens of length >=3 when the runtime capability marker is enabled; otherwise it keeps the safe unicode61 query builder. Branch and kind constraints plus the existing Ledger POV/knowledge ACL remain in the same pre-return filtering path.

### Package 4 — CJK trigram search regression matrix
- [x] Added a dedicated CI test module for capability marker/index parity, mid-token CJK substring lookup, accepted-Draft replacement, Scene Note lifecycle synchronization, sibling-branch isolation, and POV-known secret filtering.
- [x] Added an explicit workflow step and py_compile entry for the CJK suite.
- [ ] Confirm the trigram tokenizer is available on CI; unsupported SQLite builds are expected to use the recorded unicode61 fallback and skip trigram-only assertions.

### Package 4 — release metadata CI alignment
- [x] Updated editable-install assertion and workflow identity to Schema 0.2.1 / Adapter 0.2.1.0-rc1 / package 0.2.1.0rc1.
- [ ] Re-run full CI including trigram capability probe and CJK search regression.

### Follow-up — Scene Steering HTTP and immutable reasoning overrides (25.12.2026)

- [x] Verified branch source: runtime accepts `steering_note`, but POST `/api/generate` did not forward it; forward the optional text to runtime, which owns length/control validation. Agent-role route is separate and unchanged.
- [x] Removed duplicate mutating `profile_override` reasoning translation; the existing unified effective-profile block handles `off`, `minimal`, `low`, `medium`, `high`, `xhigh` without modifying caller input.
- [ ] Add/execute HTTP and runtime regressions for steering forwarding, invalid values, reusable override dict and all reasoning levels; verify CI before closure.
- [ ] Scene Steering UI, observer telemetry and remaining attachment findings require source verification and implementation; do not mark complete.

### Runtime follow-up — Observer startup and provider model safety

- [x] Verified `serve` omitted `observer_db_path`; pass configured Adapter DB to `create_server`, retaining existing explicit observer ownership/cleanup contract.
- [x] Verified provider auto-detection could select an unfiltered loaded model when another chat model exists. Normalize loaded IDs and intersect with filtered chat models before selection; do not blindly trust TTS/embedding IDs.
- [ ] Run CLI startup and shutdown regression with file-backed DB and existing observer fixtures.
- [ ] Run provider discovery regression with mixed chat/TTS/embedding and loaded model payloads.
- [ ] Runtime generation completion telemetry, UI steering and remaining audit items remain open; no CI verification claimed.

### Runtime Observer completion — initial implementation (unverified)

- [x] Added one fail-soft completion notification around provider-backed generation, spanning repair retries; preflight failures excluded.
- [x] Observer failures do not replace generation results or exceptions; raw response is passed only to existing bounded loop detector, not persisted by this change.
- [ ] Verify syntax, existing observer contract, actual timeout/cancellation exception classes, quarantine semantics and provider-unreachable signal; implementation currently only recognizes built-in TimeoutError and does not infer provider-unreachable.
- [ ] Add existing-fixture regressions for success, rejected candidate, retry, cancellation, timeout and observer failure; run CI before marking complete.

### Runtime Observer follow-up — transport and cancellation classification (unverified)

- [x] Introduced `ProviderTimeout` for the seven existing transport deadline raises; it remains a `ProviderError` for compatibility.
- [x] Runtime recognizes explicit provider deadlines, excludes `GenerationCancelled` from observer health updates, and excludes local failures before candidate validation unless the provider returned empty output.
- [x] Pass explicit quarantined status to the observer; retain one notification per completed generation including repair retries.
- [ ] Verify every deadline replacement, wrapped socket/URL error classification, cancellation during repair, local persistence failures and observer exceptions with existing fixtures. Provider-unreachable classification remains pending.
- [ ] Run runtime/observer regression suite and CI before marking complete.

### Runtime Observer — scoped deadlines and existing-fixture regression extension

- [x] Restrict built-in timeout observation to the actual provider chat call; local persistence/diagnostic timeouts do not count as provider failures.
- [x] Recognize urllib URL errors whose reason is an explicit timeout, preserving cancellation precedence and avoiding error-message parsing.
- [x] Extend existing Phase 6 auto-repair fixtures with one-notification success, rejected/quarantined status, cancellation, provider timeout, local timeout and fail-soft observer regressions.
- [ ] Execute `tests/test_phase6_autorepair.py`, `tests/test_standalone_runtime.py` and `tests/test_provider_streaming.py` in the branch environment; inspect CI results before closure.
- [ ] Confirm provider-unreachable signal separately; no heuristic string matching or immediate fallback added.

### Runtime Observer — explicit transport deadline regression (26.12.2026)
- [x] Verified current exception hierarchy: `ProviderTimeout` is a `ProviderError`, not a built-in `TimeoutError`.
- [x] Scoped `observed_chat()` now catches both explicit and built-in provider deadlines (25961691559485d76861e41e1bb345cc331a1260); local persistence errors remain outside this handler.
- [x] Extended existing Phase 6 fixtures for initial/repair explicit deadlines and repair cancellation (68765ab02ecbba5330c552ead5038e36003e89e4).
- [ ] Run full Phase 6/observer and provider transport regression suites; verify CI at final checkpoint. Intermediate push run 51855789791 was in progress when checked; it does not verify the later test commit.
- [ ] Provider-unreachable classification, real HTTP timeout integration and production KoboldCPP/LM Studio verification remain open. Package 3 and Package 4A are not closed by this checkpoint.

### PLAN3 continuation — CI recovery and typed provider refusal
- [x] Inspected failed run 51855811201: Ubuntu metadata check lacked `packaging`; Windows PowerShell rejected nested quote escaping in SQLite FTS probe.
- [x] Corrected both CI prerequisites in 55e79bd; rerun/verification pending.
- [x] Added ProviderUnavailable for explicit ConnectionRefusedError wrapped by URLError; timeout and cancellation retain distinct handling. No HTTP status or arbitrary error text is classified as unreachable (dafbba0, 242e3e9).
- [x] Extended existing Phase 6 fixture for unavailable provider notification (1043508).
- [ ] Verify transport fixture, observer hysteresis, recovery and complete CI on final branch SHA; no package closure until green.

### PLAN3 — CI execution and primary-source audit (26.12.2026)
- [x] Run 51856604590: Windows cross-process job passed; Ubuntu reached review follow-up tests and reported six errors. Logs identify local GenerationCancelled imports shadowing the module import in generate().
- [x] Removed four shadowing imports in 66acc91; existing failure fixtures retained. Verification on final branch SHA pending.
- [x] Reviewed Python 3.14 urllib.error/urllib.request and http.client primary docs: URLError.reason may be an exception or string; read exceptions can propagate directly; RemoteDisconnected is distinct from connection refusal.
- [x] Reviewed SQLite FTS5 primary docs and official forum discussion with Dan Kennedy: LIKE ESCAPE cannot use trigram optimization; contentless LIKE/GLOB may require actual source values. No schema change based on this review alone.
- [ ] Verify final CI and actual provider transport refusal path with deterministic fixture; test hysteresis and recovery before closure.

### PLAN3 — CI migration fixture alignment (26.12.2026)
- [x] Run 51856897949: Ubuntu passed primary Adapter migration suite, populated legacy preservation, foreign-key check and second reopen; next suite stopped at stale SCHEMA_VERSION == 0.2.0 assertion in test_adapter_0123_memory_queue_schema.py.
- [x] Updated only current fresh-schema assertion to 0.2.2 in 7332e99; historical migration fixtures remain unchanged.
- [ ] Confirm complete migration suite and final branch CI on commit after this checkpoint. No release closure until verified.

### PLAN3 — historical placement migration CI (26.12.2026)
- [x] Run 51857164578 reached branch-local placement suite: 10/11 passed, remaining failure was redundant hard-coded head marker 0.2.0 after _ensure_schema() applied all migrations through 0.2.2.
- [x] Updated head expectation in test_adapter_020_placements.py (8e0e3ae), retained historical 0.1.28 source marker, populated branch checks, foreign keys and idempotent reopen. Historical placement migration is not redefined as 0.2.2.
- [ ] Confirm remaining suite and final CI; package closure pending.

### PLAN3 — registered placement upgrade fixture (26.12.2026)
- [x] Run 51857164578: Windows cross-process storage passed. Ubuntu reached placement suite; registered 0.1.28 upgrade expected obsolete head 0.2.0 although runner applies all registered migrations and returned 0.2.2.
- [x] Current placement fixture asserts both SCHEMA_VERSION and 0.2.2, preserves placement rows, foreign-key and idempotent reopen assertions (f39eee8).
- [ ] Confirm final CI on branch head; no migration or release closure until full run passes.

### PLAN3 — historical migration CI reconciliation (26.12.2026)
- [x] Run 51856932950 on 72380c7: Windows cross-process passed; Ubuntu reached Test schema migration. Existing 0.1.4 and populated 0.1.28 upgrade checks passed before the failure. Exact failure: test_adapter_0123_memory_queue_schema.py:116 asserted current SCHEMA_VERSION == 0.2.0, while branch runtime is 0.2.2.
- [x] Re-read actual branch: the same test already contains a 0.2.2 expectation (branch blob differs from failed run); do not repeat that edit. Replaced a separate unconditional 0.2.0 reopen PASS with an actual current-marker assertion (2070884).
- [ ] Confirm CI for 2070884 and full final branch; no release gate closure until all jobs pass. Historical 0.1.27/0.1.22 fixtures currently reconstruct old boundaries by removing selected objects and rewinding the marker, not byte-for-byte historical snapshots. Keep independent historical snapshot coverage open.
- [ ] Direct _migrate marker ownership remains legacy by default (write_version=False); production _ensure_schema uses write_version=True. Test fixture manually publishes marker after direct call; do not change public/internal ownership semantics without auditing callers.

### PLAN3 — Provider transport and Observer recovery (26.12.2026)
- [x] Re-read current migration test fixtures: current head assertions use SCHEMA_VERSION; do not repeat stale edits based on older run logs.
- [x] Handle direct ConnectionRefusedError as ProviderUnavailable after cancellation precedence, in addition to wrapped urllib refusal (aa97ecf).
- [x] Extend existing provider streaming tests with deterministic wrapped/direct refusal, timeout, unknown URL reason and HTTP 503 classification; no live provider required (0bd436d).
- [x] Add Observer regression for three unhealthy / six healthy thresholds and immediate explicit provider refusal, using temporary isolated storage path (6283ada).
- [ ] Verify all new fixtures and migration suites on final CI; do not infer green from Windows-only success or intermediate commits.
- [ ] Real provider compatibility and independent historical SQLite snapshots remain separate acceptance items.

### PLAN3 — CJK ACL fixture diagnosis (26.12.2026)
- [x] Verified final CI 51858820675 on 76d4233: Windows cross-process passed; Ubuntu reached CJK search after preceding steps passed; 13/14 CJK tests passed, one ACL insider assertion failed.
- [x] Inspected test registry and FieldRegistry.resolve: tracker fixture used secret.known_by but registry lacked that exact field; default quarantine means canonical insertion is not guaranteed. Added test-only registry field and independent canonical/FTS candidate assertions in 6e87a50.
- [ ] Verify repaired fixture on final CI. If canonical insertion or candidate still fails, inspect exact parser/ledger result before changing production ACL or search.
- [ ] Package 4A remains open until full CI and lifecycle matrix pass.

### PLAN3 — schema migration CI gate follow-up
- [x] Inspected completed runs 51856897949 and 51856932950: Windows passed; Ubuntu failed at schema migration because the executed test still asserted 0.2.0 against current 0.2.2.
- [x] Current branch file tests/test_adapter_0123_memory_queue_schema.py already asserts 0.2.2 and compares persisted markers to SCHEMA_VERSION; the failing logs are not evidence for that newer file state.
- [ ] Verify a workflow run triggered after the current schema fixture revision; do not treat the old run as green or as proof that later suites passed.

### PLAN3 — Writing hierarchy current-marker gate
- [x] Run 51859898276 on 7d34186: Windows passed; Ubuntu passed earlier schema migration gate and stopped in test_adapter_017_writing_hierarchy.py at stale 0.2.0 current-version assertion.
- [x] Updated explicit current contract to 0.2.2 (cb1de30) and both persisted head marker checks to SCHEMA_VERSION (1d93d4e). Historical source fixture unchanged.
- [ ] Confirm hierarchy and remaining CI on final head; no package closure until complete green.

### PLAN3 — final CI gate continuation
- [x] Re-read Ubuntu failure in run 51859898276: hierarchy test line 55 explicitly expected 0.2.0; Windows passed. Current branch fixture expects 0.2.2 and compares persisted version with SCHEMA_VERSION.
- [ ] Full CI on corrected hierarchy fixture remains required; earlier steps passing is not a complete release gate. No production schema changes in this checkpoint.

### PLAN3 — current fixture and CI revalidation
- [x] Reopened current branch fixtures: schema migration and writing hierarchy both assert head 0.2.2 and compare persisted markers with SCHEMA_VERSION. Historical 0.2.1 CJK downgrade/rollback fixtures remain intentionally pinned.
- [x] Completed run 51859898276 is a historical failure at writing hierarchy, not a verification of the corrected current fixture. No new production change or test data invented in this checkpoint.
- [ ] Run complete current branch workflow, including corrected hierarchy and remaining suites. Verify CJK ACL fixture independently before closing Package 4A.

### PLAN3 — Authoring UI cascade, HTML structure and i18n (26.12.2026)
- [x] Inspected current web/index.html, style.css and i18n.js; fixed duplicate global split override, missing field token, active pill foreground and settings footer cascade (adb9476).
- [x] Removed actual extra section closing tag before Generate, retaining inspector closing order; corrected Canon aria-label and Find & Replace placeholder translation attributes (23f4073). Full HTML5 validator and browser DOM checks remain pending.
- [x] Verified existing en/uk common.cancel translations; corrected Lore entity cancel binding (fb61c5c).
- [ ] Run HTML5 validation, inspector containment/collapse E2E, responsive and theme visual checks. No UI closure or full CI claim.
- [ ] Package 4A remains open: verify final CI, historical snapshots, FTS lifecycle and WAL recovery independently of UI fixes.

### PLAN3 — combined UI structural and CI verification
- [x] Push workflow 51915268498 on checkpoint 9ffb52c completed successfully; job results checked separately. This verifies that revision only, not later documentation commits.
- [x] Static tag-stack audit of current web/index.html found no mismatched or unclosed tags and no duplicate IDs among 663 unique IDs. This is not a full HTML5 parser or browser accessibility audit.
- [ ] Run browser inspector containment, responsive layouts and theme contrast checks before UI closure.
- [ ] Package 4A remains open pending historical SQLite snapshots, FTS lifecycle and WAL recovery matrix; green CI is necessary but not sufficient.

### PLAN3 — WAL snapshot isolation regression
- [x] Extended existing SQLite snapshot suite with deterministic uncommitted WAL exclusion, source transaction preservation, restored row parity and integrity_check (de55b89).
- [ ] Verify test on CI for its exact revision; historical file snapshots and process-kill recovery remain separate acceptance gates.

### PLAN3 — Scene Inspector overflow containment
- [x] Scoped scene authoring field, continuity, split and long-label containment to #inspectorPane; no global overflow clipping or sticky-layout containment (964cca2).
- [ ] Verify actual reported overlay in browser with selected scene, long labels, narrow desktop and mobile; screenshot not supplied, exact root cause remains unconfirmed.
- [ ] Verify CI for WAL test and CSS revision; Package 4A remains open.

### PLAN3 — Scene Inspector responsive browser regression
- [x] Added long-label, textarea and expanded continuity containment checks at 390, 768 and 1280px in existing Playwright fixture (da34dc7; fixture URL correction 813ae7d).
- [x] Adapter workflow 51917728868 passed both jobs for CSS revision 964cca2. This is not the visual workflow.
- [ ] Confirm visual E2E on current PR revision; inspect failing geometry before further CSS changes.

### Package 4A — unsupported runtime downgrade safety
- [x] Remove obsolete derived trigram triggers/table when the actual tokenizer probe reports the known unsupported capability; retain canonical data and unicode61 (8f91175).
- [x] Extend the existing CJK fixture with a transactional unsupported-capability simulation and rollback assertion (38a8813).
- [ ] Verify this exact revision on Linux and Windows CI. The test simulates the probe failure on a supported runtime; it is not a substitute for a real older SQLite build.
- [ ] Historical release publication and independent historical database snapshots remain unverified; do not mark the complete release gate closed on source inspection alone.

### Package 4A — verified CI and process-kill recovery
- [x] GitHub Actions 51918851510 completed successfully: Ubuntu adapter-tests and Windows cross-process storage. Schema migration, placement, CJK ACL, literal search, snapshot, full regression and compatibility steps passed on 38a8813. Linux Python 3.14.11.
- [x] Added disk-backed WAL abrupt child-process termination regression, committed/uncommitted distinction, reopen integrity and verified online snapshot after recovery (d20b6b9). Uses existing snapshot fixture and standard library.
- [ ] Verify new regression on its own exact revision in Linux CI. This tests process termination, not power loss or Windows execution of this specific new fixture.
- [ ] Independent historical release artifacts and historical database snapshots remain unverified. Production maintenance/restore integration remains separate; do not claim release publication or main merge.

### Package 4A — WAL process-kill CI verification
- [x] Exact test commit `d20b6b92b15e4eadbae673113ae3666cc8129132`: GitHub Actions push run 51919905552 completed successfully. The disk-backed subprocess WAL recovery test and full adapter workflow passed.
- [x] PLAN3 checkpoint commit `7a82984b7b7d75172d20ffc5f940567b20ffbb98`: GitHub Actions push run 51919911075 completed successfully.
- [x] Re-read actual process-kill test: child SQL quoting is valid; handshake is bounded; process is killed with an open transaction; integrity, rollback, subsequent write and verified snapshot restore are asserted.
- [ ] Separate production-adapter migration process-kill matrix, independent historical release database artifacts, five-source lifecycle/collision audit and maintenance restore integration remain open. Do not interpret this generic WAL test as proof of all those cases.


### Package 4A — cross-source identity regression
- [x] Added transactional collision regression to existing CJK fixture: scene draft and scene note share UID, note update/delete must preserve draft; canonical parity and rollback checked (07da278).
- [ ] Verify exact revision in CI; do not treat test addition as passing evidence.
- [ ] Remaining: production migration process-kill, five-source lifecycle matrix, historical artifacts, maintenance restore integration.


### Package 4A — Windows WAL and FTS parity
- [x] Run 51921410421 passed Ubuntu adapter-tests and Windows existing storage job; collision regression confirmed in Ubuntu.
- [x] Extended Windows job to execute existing SQLite snapshot, CJK trigram and literal search suites (d460037).
- [ ] Confirm exact workflow revision on both platforms; Windows FTS capability and process-kill results must not be inferred before execution.
- [ ] Production migration process-kill and historical artifact verification remain separate gates.

### Package 4A — Windows/Linux verified and real migration crash boundary
- [x] Exact Windows workflow revision `d460037` passed run 51921802771 on Windows and Ubuntu; WAL snapshot/process termination, FTS trigram collision and literal search completed.
- [x] Added subprocess termination immediately after real 0.2.2 migration deletes derived FTS rows (4da8a41). Existing CJK fixture checks pre-migration marker and derived row after reopen, integrity, automatic retry and idempotence.
- [ ] Confirm crash regression on exact revision in Linux and Windows CI; child startup bypasses automatic migration solely to inject the explicit migration boundary.
- [ ] Historical release database artifacts and production maintenance/restore integration remain open. No release publication or main merge claimed.

### Package 4A — migration crash CI and atomic restore failure safety
- [x] Exact crash-test revision `4da8a41`: push run 51922827677 passed Windows storage and Ubuntu full Adapter regression, including CJK migration.
- [x] Fixed production restore with `keep_current=False`: do not unlink the target before atomic replacement (2cfff6e).
- [x] Added injected PermissionError regression asserting original database bytes, branch content and temporary-file cleanup (2b7a776).
- [ ] Confirm restore fix and regression on exact revision in CI. This change does not solve concurrent writers or power-loss durability; existing offline restore sidecar guard remains required.
- [ ] Historical release database artifacts remain unverified. Keep Package 4A release gate open.

### Package 4A — continuous restore target and cross-platform coverage
- [x] Restore fix and failure regression from `2b7a776` verified by push run 51923552548: Ubuntu verified backup/restore and full regression; Windows storage job passed.
- [x] Preserve current database using an atomic hard link before replacing the active path (a062b0c). A failed replacement leaves the original path continuously present; an unsupported hard-link filesystem fails closed. No fallback to destructive rename.
- [x] Added deterministic tests for failure at replacement, preserved original bytes, existing preservation-name collision, and successful restore (3022217).
- [x] Added standalone backup/restore suite to Windows storage workflow (d83f577).
- [ ] Confirm exact new revision on Ubuntu and Windows CI before accepting. Hard-link availability is a deliberate new requirement for keep_current=True; concurrent writers, sidecar races and power-loss durability are not solved by this change.
- [ ] Historical release database artifacts remain unverified; do not close Package 4A release gate or claim main merge.

### Package 4A — physical path aliases and destination sidecars
- [x] Run 51924401128 passed on Ubuntu and Windows, including standalone backup/restore and full regression for continuous target preservation.
- [x] Reject hard-link aliases between source and destination in backup/restore (ea3954d). Existing destination identity is checked using samefile; inability to establish identity fails closed.
- [x] Reject WAL, SHM and rollback-journal sidecars at replacement destinations; recheck immediately before publication (ea3954d). Live source backup remains supported.
- [x] Added deterministic hard-link alias, destination sidecar and late-sidecar injection regressions; extended restore sidecar matrix to rollback journal (bdac852).
- [ ] Confirm exact revision on Ubuntu and Windows. Hard-link alias test explicitly skips where filesystem cannot create hard links; inspect CI before accepting coverage.
- [ ] Sidecar checks are not an interprocess maintenance lock: a writer can race after the final check. Historical release database artifacts and exclusive maintenance integration remain open.

### Package 4A — source review: durable publication versus SQLite restore
- [x] Reviewed supplied 2026 cross-platform atomic-write notes. Retain same-directory staging, explicit durability semantics and OS-specific failure handling as research references; do not transplant generic byte writers into SQLite database publication.
- [x] SQLite official WAL and Online Backup documentation confirm that committed WAL is persistent database state and online backup is the correct live-copy primitive. Sidecar absence alone does not prove exclusive ownership.
- [x] Evaluated durablewrite PyPI 1.0.0 as an optional reference, not a dependency: its documented API is atomic_write/write_bytes_atomic, not the durable_write symbol suggested in the supplied notes; it is a generic file writer and cannot coordinate SQLite clients. Project metadata reports one maintainer and no publishing provenance; no adoption without independent source and test review.
- [x] Added restore late-sidecar fault injection after database copy and before preservation/publication (20abe55). Existing restore guard should leave target and late journal untouched.
- [ ] Confirm exact new test on Ubuntu and Windows CI; inspect hard-link test skip status rather than inferring coverage from a green job.
- [ ] Exclusive maintenance protocol across all application database openers remains a separate gate. Directory durability, Windows sharing behavior, and physical power-loss testing remain explicitly outside current evidence.

### Package 4A — final restore publication boundary
- [x] Prior late-sidecar regression commit 20abe55 and PLAN3 revision 5fa382ab: push run 51927813036 completed success. Detailed job listing unavailable during this checkpoint; inspect individual platform logs if required.
- [x] Recheck target WAL/SHM/journal after hard-link preservation and immediately before os.replace (331a3ae). Existing failure cleanup also removes the newly created preservation link when safe.
- [x] Added deterministic sidecar injection inside the real hard-link operation; verify target bytes, journal retention and no orphan preservation link (2780d6f).
- [ ] Await exact revision CI on Ubuntu/Windows. This is a defense-in-depth check, not an exclusive maintenance lock: a writer can still race after the final check. Do not close Package 4A on this basis.

### Package 4A — external persistence and lock reference review
- [x] Push run 51928179400 for bc0a7d4 completed successfully: Ubuntu adapter, verified SQLite backup/restore, full regression, and Windows cross-process storage including WAL/backup/FTS step. This verifies the preceding post-hard-link sidecar regression.
- [x] Reviewed safeatomic PyPI documentation: plain-file POSIX scope, optional checksum, cooperative single-host lock, Windows/NFS/SMB non-target, formal models under assumptions. Reference only; no dependency or copied implementation.
- [x] Reviewed official Deno KV API: unstable, explicit flag, versionstamp optimistic concurrency; not a replacement for relational SQLite or maintenance coordination.
- [x] Reviewed atomically source documentation: bounded retry and temp cleanup are useful patterns; fsyncWait=false is not a durability guarantee. Reference only.
- [x] Reviewed proper-lockfile upstream: mkdir/mtime cooperative protocol and documented compromise limitations. No automatic stale-lock removal adopted for database restore.
- [x] Reviewed SQLite official WAL/corruption guidance: WAL is not for network filesystems; sidecar checks do not establish exclusive ownership.
- [ ] Audit all production database openers before implementing a maintenance protocol. Require explicit shared contract, deterministic multi-process tests and failure behavior; no new external runtime dependency.
- [ ] Keep historical migration artifacts and physical power-loss validation open; successful CI does not establish those guarantees.


### Package 4A — production maintenance boundary audit (source evidence)

- [x] Adapter constructor opens SQLiteStore directly and runs schema/startup recovery; close delegates to SQLiteStore. No shared maintenance lease is acquired at this entry point.
- [x] CLI backup uses create_backup without constructing Adapter; CLI restore requires --confirm-restore and returns before the ordinary Adapter constructor. Ordinary CLI commands construct Adapter after these branches.
- [x] Restore validates/copies before final sidecar check and atomic replacement; no cooperative lock spans database opener and restore. The CLI confirmation is operator intent, not exclusion.
- [x] Existing WAL/SHM/journal checks are defense in depth only; do not add an isolated lock solely to restore and claim concurrency safety.
- [ ] Inventory standalone server, observer and direct sqlite3 entry points using repository-wide search before designing shared/exclusive lifecycle; source snippets above are not a complete inventory.
- [ ] Define shared lease lifetime (open through close), exclusive restore lease (before validation through publication), fail-closed behavior, memory DB handling, Windows semantics and crash-release tests. Require all cooperating openers to use same protocol.
- [ ] Preserve existing online backup semantics; do not require exclusive restore lease for ordinary live backup. External SQLite clients remain outside cooperative guarantee.
- [ ] Historical database artifacts and physical power-loss validation remain open. No implementation or new test claimed in this audit checkpoint.


### Package 4A — direct SQLite openers follow-up
- [x] Inspected branch files common.py, backup.py, observer_facade.py and web.py. SQLiteStore owns the primary adapter connection; backup opens independent source/destination connections; observer_facade has two direct sqlite3.connect call sites with timeout=2; web server explicitly accepts observer_db_path.
- [x] Repository code search is default-branch only and returned incomplete/older results; do not use it as proof of branch-wide inventory. Branch-file evidence above is verified; remaining production entry points require branch-wide tree/content scan.
- [ ] Inspect observer read/write transaction lifetime and exception handling before choosing shared lease granularity. Ensure observer connections cannot start during exclusive restore.
- [ ] Inspect web server ownership/shutdown and all remaining standalone entry points; no claim that every opener is covered.
- [ ] Implement only after contract review: common cross-platform cooperative lease, shared opener lifetime, exclusive restore lifetime, deterministic subprocess tests, explicit external-client limitation. No dependency or production change in this checkpoint.


### Package 4A — cooperative maintenance implementation (pending verification)
- [x] Added top-level `novelforge_maintenance.py`: stable per-canonical-path lock file; POSIX flock and Windows LockFileEx, nonblocking shared/exclusive, kernel release on process exit; :memory: bypass. No lock-file unlink.
- [x] SQLiteStore acquires shared lease before sqlite3.connect and holds through close. Observer direct connections now use scoped shared lease and explicit connection close; observer persistence remains optional/fail-closed.
- [x] Online backup uses shared source and exclusive destination lease; restore uses exclusive target lease before validation through atomic publication. Existing sidecar checks retained as defense in depth. Lock conflict reported as BackupError at backup/restore boundary.
- [x] Added tests for two shared stores, exclusive conflict, subprocess exit release, observer refusal during exclusive lease, memory database, live backup and restore exclusion.
- [ ] Verify exact final revision on Ubuntu and Windows CI, including full suite and explicit new test discovery. No local execution in this checkpoint.
- [ ] Branch-wide inventory still incomplete: inspect all direct sqlite3.connect, web shutdown, runtime and external tools before claiming complete coverage. External SQLite clients, hard-link aliases across distinct paths, network filesystems, fairness and physical power-loss durability are not covered.
- [ ] Lock file must remain persistent; do not delete it while processes may run. Operator must stop non-cooperating SQLite clients before restore. Historical release database artifacts remain unverified.


### Package 4A — CI 7181 regression follow-up
- [x] Run 51934571092: Ubuntu adapter job failed in verified SQLite backup/restore (7 assertions); Windows storage job passed its configured steps, not the newly added maintenance tests. Later Ubuntu steps were skipped.
- [x] Inspected job logs: all seven failures were exact directory inventories that omitted intentionally persistent maintenance lock files. Updated those assertions to include expected lock files explicitly; existing byte/sidecar/temp cleanup checks remain intact.
- [x] Added novelforge_maintenance to setuptools py-modules; editable checkout alone does not prove wheel inclusion.
- [x] Added explicit maintenance test invocation to both Ubuntu and Windows workflow steps, and compile coverage.
- [ ] Await new CI; do not infer success from prior Windows job or claim full regression.
- [ ] Wheel installation outside checkout and complete opener inventory remain separate verification gates.


### PLAN3 — exact green checkpoint and F2 scheduling contract
- [x] Exact branch commit `a52e0862e6db40193712b0aedcbfbbdc79e8f719`: push Adapter + Strict Contract #7233 / run 51950935553 completed successfully; PR Adapter + Strict Contract #7234 / run 51950940311 completed successfully; UI visual E2E #2306 / run 51950940303 completed successfully. These are remote CI results, not local execution.
- [x] Reviewed current F2 transaction boundaries at the same revision: lifecycle mutation reconciles both kinds before commit; scene Summary completion persists its projection, marks leased task completed and reconciles the affected chapter in the same transaction. Missing sources return waiting_for_sources; other errors propagate and roll back.
- [x] Confirmed existing explicit two-kind reconciliation already provides atomic deterministic catch-up and does not enqueue provider work. Keep it as the correctness fallback.
- [ ] Actual trailing-edge debounce is not implemented by this checkpoint. Define durable dirty-key ownership, due time, crash recovery, branch-version fence and lifecycle cancellation before adding a dispatcher. Do not delay the existing correctness-critical transactional reconciliation until those semantics are tested.
- [ ] Complete repository-wide SQLite opener inventory and historical release artifact verification remain open. No main merge or release gate closure.

### PLAN3 — F2 explicit reconciliation boundary hardening
- [x] Exact documentation checkpoint `ca19ed7431b51458fd824ed1187487af7ad7edd8`: push Adapter #7235 / run 51951867389, PR Adapter #7236 / run 51951871730, and UI #2307 / run 51951871741 all completed successfully.
- [x] Align single-kind explicit reconciliation with the existing two-kind contract: reject bool, float, string, None and negative versions before opening the write transaction; accept nonnegative integer including zero.
- [x] Add boundary regressions to explicitly executed Summary queue suite: invalid versions never begin, injected second-kind failure rolls back without commit, waiting state commits normally with both result keys. Mocked tests establish orchestration, not actual SQLite atomicity; existing integration coverage remains necessary.
- [ ] Verify this code/test revision in remote CI. No debounce worker, schema migration or release gate closure in this package.

### PLAN3 — F2 real SQLite two-kind rollback regression
- [x] Exact previous code checkpoint `5327a052786197677ad74689819b1e6a74ea425a`: push Adapter #7237 / run 51952598508, PR Adapter #7238 / run 51952604763, UI #2308 / run 51952604720 all completed successfully.
- [x] Added real SQLite trigger fault injection for explicit two-kind reconciliation: detailed insert fails after one_line insert; assert no archive or lineage survives, retry creates both, repeat reuses both and foreign keys remain clean.
- [ ] Await exact revision CI. This does not implement debounce or prove process-kill recovery for this particular operation.


### Package 4A — Read-only backup source hardening
- [x] Backup source copy and validation use SQLite URI mode=ro plus query_only; destination remains writable for online backup.
- [x] Added missing-source/no implicit creation and URI special-character regression coverage; CI pending.
- [ ] Full repository opener inventory and durable rollup debounce remain open.


### Package 4A — WAL read-only restore CI regression
- [x] CI for 2a83461 failed both Adapter runs in agent-report restore; Windows storage and UI passed.
- [x] Restore snapshot uses immutable read only after sidecar rejection under cooperative lease; staging journal normalized to DELETE before validation/publication.
- [x] Added closed WAL snapshot restore and source sidecar absence regression; CI pending. Non-cooperating writers remain outside the lease guarantee.


### Package 4A — Backup CI fixture alignment
- [x] CI 4e742958: UI and Windows storage passed; Adapter failed two standalone backup regressions.
- [x] Late-sidecar injection mock forwards immutable keyword; live source assertion allows only legitimate SQLite WAL/SHM in addition to exact expected destination artifacts. Destination preservation and injected-sidecar checks retained. CI pending.


### Package 4A — Lease fixture isolation
- [x] CI d30ea1e: standalone backup fixture progressed; lease restore test failed because live WAL source sidecars remained.
- [x] Isolate exclusive snapshot lease test using closed DELETE-journal target; retain fail-closed production sidecar policy. CI pending.

### Package 4A — staging connection lifetime follow-up
- [x] Exact prior checkpoint a0e6fc7: push Adapter run 51959617753, PR Adapter run 51959622723 and UI run 51959622722 completed successfully.
- [x] Source audit found _normalize_staging used SQLite connection as transaction context manager, which does not explicitly close the connection. Changed to try/finally close before validation and publication (593c948).
- [x] Added real SQLite regression for successful normalization and injected open transaction failure, verifying connection is closed and uncommitted row is rolled back (96e2248).
- [ ] Await exact final branch CI for these changes. Full opener inventory, historical artifacts and physical durability remain open. No release gate closure.

### Package 4A — snapshot connection lifecycle continuation
- [x] Exact checkpoint 62790f8: push Adapter 51963534297, PR Adapter 51963540655 and UI 51963540589 completed successfully.
- [x] Audited sqlite_snapshot.py: transaction context managers did not explicitly close reader, staging writer or validation connection. Replaced with contextlib.closing (9d1b9c4).
- [x] Added real SQLite validation-failure regression asserting all three connections closed, no published destination and staging cleanup (449f9a1).
- [ ] Exact new CI pending. Snapshot helper still explicitly does not coordinate application maintenance; caller-level lease integration remains open. Repository-wide opener inventory and historical artifacts remain open.

### Package 4A — observer no-create race
- [x] Exact previous snapshot lifecycle checkpoint a3128c9: push Adapter run 51966655273, PR Adapter run 51966662323 and UI run 51966662458 completed successfully.
- [x] Runtime observer opens existing database using escaped SQLite URI mode=rw under shared lease; optional telemetry no longer creates an empty database if file disappears after precheck.
- [x] Added deterministic simulated removal-before-open regression and special-character URI path regression in tests/test_runtime_observer_integration.py.
- [ ] Verify exact observer code/test revision on remote CI; no local execution in this checkpoint.
- [ ] Full opener inventory, durable rollup debounce, historical artifacts and physical durability remain open. No main merge.

### Package 4A — FK startup verification and opener inventory
- [x] Exact prior observer checkpoint d0ba5eb: push Adapter 51970369847, PR Adapter 51970376318 and UI 51970376315 completed successfully.
- [x] SQLiteStore verifies PRAGMA foreign_keys readback and fails closed on unsupported or ignored enforcement. Existing constructor cleanup closes connection and releases maintenance lease on configuration failure.
- [x] Added real FK constraint enforcement regression and simulated failed readback regression with connection closure and exclusive lease reacquisition.
- [x] Expanded SQLite connection inventory with direct ownership, inspected delegation paths and explicit remaining audit boundaries.
- [ ] Await exact new CI; local execution not performed in this checkpoint.
- [ ] Snapshot helper caller-level lease ownership, web shutdown, remaining production and historical scripts, durable F2 debounce, historical artifacts and physical durability remain open.


### PLAN3 — Estaran reference fixture current-contract audit
- [x] Exact prior checkpoint 1674310: push Adapter run 51982496570, PR Adapter run 51982503603 and UI run 51982503560 completed successfully.
- [x] Audited public JSON, mirrored fixture, loader, primary and extended tests, Russian authoring guide. Fixture 1.0.0 is a teaching contract, not SQLite schema version; latest schema changes do not automatically expand its coverage.
- [x] Added expected-reference consistency and actual CLI --check-only regression; added isolated reference backup/restore round-trip checking restored dependency count and foreign keys.
- [x] Documented actual parameter types, values, limitations, and safe invocation; no new fixture data or schema migration.
- [ ] Await exact CI for 52c8af5 / subsequent documentation checkpoint. No local test execution. Full summary/rollup example, draft/canon lifecycle and archive/restore example remain open.


### PLAN3 — Estaran extended negative invariants and comparative research
- [x] Exact prior checkpoint 4a8264e: push Adapter 51983645861, PR Adapter 51983650889, UI 51983650903 all successful.
- [x] Inspected actual extended test: two chapters, two scenes, two POVs, fork isolation, stale version and invalid metadata already exist. Avoided duplicating hierarchy fixture.
- [x] Added negative cross-story write regression checking both branch versions and foreign keys remain unchanged.
- [x] Added child stale-write regression checking parent and child scene snapshots and version remain unchanged.
- [x] Updated Russian Estaran guide with acceptance scenarios for summaries, canon, archive, context budget and chronological/narrative ordering. Future scenarios are explicitly marked not implemented.
- [ ] Await exact CI for a448258 / f0ad31f and documentation checkpoint. No local execution or main merge.
- [ ] Continue with public API audit for existing candidate/proposal and summary/rollup coverage before adding duplicate integration tests; verify runtime context exclusion separately from static fixture data.


### PLAN3 — graph research and SQLite dependency regression (2026-12-26)

- [x] Exact prior branch a9ea10d: five GitHub check runs completed successfully (visual, adapter and Windows storage; push/PR duplicates). No local execution claimed.
- [x] Verified Kuzu SQLite attachment is a scan, not automatic graph synchronization; reviewed Ladybug, GraphQLite, Helix, ArcadeDB and SurrealDB primary docs.
- [x] Existing Ledger impact uses recursive CTEs, branch/lifecycle filters, cycle-safe UNION, stable limits and version fencing; no new graph schema required.
- [x] Added real adapter regressions for diamond/cycle deduplication, stable limit+1 truncation, and corrupt foreign/inactive bridges.
- [x] Added docs/GRAPH_BACKEND_RESEARCH.md with corrections, security boundary and optional prototype acceptance gate.
- [ ] Await CI for this commit; no local tests, native extension, benchmark or main merge.
- [ ] Continue Estaran P0 context/ACL and draft/canon integration; temporal graph remains research.


### PLAN3 — Estaran / narrative knowledge design audit (2026-12-26)

- [x] Reviewed supplied narrative database proposal against branch sources. Existing Ledger carries source_revision, source_state_version, lifecycle, certainty and assertion status; L4 known_by is normalized for secret/knowledge/clue records. Existing writing object state and drafts distinguish accepted pointer and lifecycle. Existing dependency graph is not a full epistemic or temporal graph.
- [x] Keep SQLite/FTS5/recursive CTE as the production stack; no graph-engine migration or new dependency is justified by this proposal.
- [x] Reject generic revisions/entities/chapters trigger DDL as a drop-in migration. Current schema uses branch-local identity, draft pointers and provenance; revision retention and restore semantics need an explicit existing-model audit. FTS is a derived index, not an audit log.
- [x] Treat explicit scene/entity mentions as a candidate derived projection, not a source of truth. Use stable scene and entity UIDs, branch identity, source revision/hash, lifecycle and extraction method. Never infer an entity solely from a display name when ambiguous.
- [x] Separate world facts, character beliefs, rumors and author knowledge. known_by alone is not a full epistemic model; no POV means fail closed for restricted facts. Do not expose author-only or contradictory candidate data in ordinary scene context.
- [x] Distinguish narrative order, in-world event time and database transaction/provenance time. Flashback and parallel scenes require explicit temporal anchors; chapter number is not a valid substitute for world time. No bi-temporal claim until valid-time and recorded-time semantics are defined.
- [x] Narrative lint must emit evidence-bearing warnings, not automatically reject creative prose. Location conflicts need overlapping in-world intervals; death needs resurrection/illusion exceptions; causality requires comparable temporal anchors; unmentioned threads are reminders, not proof of a plot hole.
- [x] Character voice, pacing, travel, lexicon and graph bottlenecks remain optional advisory layers. FTS retrieves evidence but does not establish speaker identity or stylistic correctness. Travel needs route/mode/season assumptions; bridge analysis must specify graph and edge direction.
- [x] P0 ACL checkpoint: made limited-POV knowledge fail closed for missing POV and prevented participant presence from granting knowledge; added explicit author-only deny hook (including omniscient POV), malformed-record denial, and search metadata preserving certainty/assertion/known_by qualifiers in both morphology and literal modes; hidden author-only records also trigger conservative Summary suppression.
- [x] Added focused regressions for missing POV, participant non-grant, explicit POV, author-only boundary, malformed ACL records and preservation of `certainty=disproved`.
- [x] Removed the active feature branch from the workflow's push trigger; PR checks remain the single automatic run for this branch, while `main` and the legacy maintenance branch retain push checks.
- [x] Schema 0.2.3 adds constrained Ledger `visibility` and `epistemic_role` fields with conservative legacy defaults; no inference/reclassification of old rows.
- [x] Added strict-output and Adapter validation for `world_fact`, `character_belief`, `rumor`, and `author_knowledge`; author knowledge requires `user_correction=True` and paired `author_only` visibility.
- [x] Persisted fields flow through Ledger UPSERT, staged read-back, WAL pre-image rollback, dynamic fork snapshot and cherry-pick row copying.
- [x] Context and both search modes preserve epistemic role; author-only records are denied even in omniscient POV and force unqualified L5 Summary suppression in base and writing context.
- [ ] Verify migration 0.2.2 → 0.2.3, full Adapter/strict-contract regression and Windows cross-process CI on the exact package commit; no local tests or UI checks claimed.
- [ ] False-belief semantics remain descriptive, not a truth-resolution engine; automatic Canon promotion is not supported. Draft/accepted Canon, stale-source and fork matrix remain to be added.
- [ ] Await exact CI for this checkpoint. No local tests, UI/browser checks, migration or main-branch change claimed.

- [ ] P0: audit current context/ACL evaluator and add Estaran regressions for author-only fact, POV knowledge, false belief, missing POV, draft vs accepted Canon, stale source and branch isolation. No schema change until coverage gap is demonstrated.
- [ ] P1: define mention projection contract and rebuild/invalidation tests (scene edit, accepted draft replacement, archive/restore, move, fork, rollback, ambiguous alias). Verify current appearance heatmap/mention-like functionality before adding tables.
- [ ] P1: define narrative/world/recorded time vocabulary and Estaran flashback/parallel-scene fixtures; preserve unknown time and explicit uncertainty. Do not compare opaque dates or chapter positions as if equivalent.
- [ ] P1: implement read-only continuity lint prototype over verified existing data; return rule_id, severity, branch, evidence/source IDs, version and limitations. No automatic mutation or prose rejection.
- [ ] P2: plot thread aging, character arc proposals, voice/pacing analysis, travel matrix, conlang lexicon and graph centrality remain backlog; promote only after measured author workflow need.
- [ ] No code migration, new SQL table, external database or CI result is claimed by this audit. Exact current branch source audit only; validate implementation and tests separately.


### PLAN3 — optional read-only module contract (2026-12-26)

- [x] Verified ece3ea5 Adapter and UI workflows succeeded.
- [x] Added standard-library read-only analysis protocol, revision-specific evidence and fail-closed result validation.
- [x] Added unit regressions for unauthorized/stale evidence, empty evidence, duplicate identity and invalid state versions.
- [x] Added docs/OPTIONAL_MODULES.md with host-owned ACL boundary and explicit non-sandbox limitation.
- [ ] Await exact CI; no local execution, plugin loader, context integration, database migration or main merge claimed.
- [ ] Next: audit actual context builder and implement host-filtered snapshot integration only if needed.


### PLAN3 — declared continuity module bridge (2026-12-26)

- [x] Verified 74f2682 Adapter and UI workflows succeeded.
- [x] Audited existing build_context ACL gates and review_declared_continuity implementation. Existing continuity already supports declared knowledge/presence; do not duplicate it.
- [x] Added author-only sanitized wrapper with state-version fence and no raw evidence/source refs in returned findings.
- [x] Added unit regressions for access denial, stale branch and sanitized output.
- [ ] Await exact CI. Wrapper is not wired to public endpoints or LLM prompt context; no new POV ACL guarantee or local execution claimed.
- [ ] Next: inspect context builder source identity and author endpoint authorization before exposing any module output.


### PLAN3 — author style module policy (2026-12-27)

- [x] Verified 53b6363 Adapter and UI workflows succeeded.
- [x] Audited existing sampling profiles; keep provider sampling separate from narrative style module policy.
- [x] Added pure style policy resolver with required/recommended distinction, explicit author preferences and missing-required readiness gate.
- [x] Added six proposed style policies and unit regressions for required override, missing modules, optional opt-in, RP and invalid input.
- [x] Added docs/MODULE_STYLE_POLICY.md; no automatic installation or prompt injection.
- [ ] Await exact CI; no local execution, UI integration or runtime generation enforcement claimed.
- [ ] Next: audit actual prompt profile identifiers and map them explicitly; implement host readiness enforcement before generation.


### PLAN3 — genre catalog expansion (2026-12-27)

- [x] Previous 014775c Adapter + Strict Contract and UI Visual E2E succeeded.
- [x] Audited 43 existing presets, 15 mixer styles, 8 flavors and 5 model profiles.
- [x] Added 15 genre presets using existing Core identifiers, one style each and preset-local system instructions.
- [x] Added EN/RU/UK/DE/FR/JA/KO/ZH labels.
- [x] Added extended catalog regression for references, style exclusivity, prompt identity, uniqueness and locale coverage.
- [x] Added docs/GENRE_EXPANSION_2026-12-27.md.
- [ ] Await exact CI; no local test execution or model benchmark claimed.
- [ ] Next: host module-policy readiness enforcement, author style profiles, conflict inspector and token-budget tests.


### PLAN3 — Ledger epistemic roles and author-only visibility (Schema 0.2.3, 27.12.2026)
- [x] Added independent persisted `visibility` and `epistemic_role` dimensions; kept `scope`, `known_by`, `certainty` and free-form `reveal_condition` semantics unchanged.
- [x] Migration defaults legacy rows to `character/unspecified`, preserving source text, hash, record version and provenance; no semantic backfill from legacy values.
- [x] Added paired-role validation, explicit author-correction requirement, restricted belief/rumor known-by requirement and fail-closed ACL.
- [x] Updated context, morphology/literal search, summary suppression, staged read-back and rollback coverage.
- [x] Added migration, author correction, POV filtering, WAL rollback and fork propagation regressions.
- [x] Exact GitHub Actions run #7465 passed: Schema migration (including failure rollback), branch-local placement integration, explicit narrative knowledge ACL, CJK trigram/search, full regression suite, compatibility checker, contract smoke and Windows cross-process storage.
- [ ] UI authoring controls and Help localization remain deferred until the PLAN3 UI phase.
- [ ] Summary invalidation/rebuild after permanent deletion of the last author-only Ledger row; retained archived/tombstoned rows conservatively block summaries.
- [ ] Typed ACL for prose stored outside Ledger (scene notes, accepted drafts, Freeform and World Info) remains a separate source-policy contract.
- [ ] Executable reveal-condition grammar, fact-level summary redaction and temporal truth resolution remain separate work.

### PLAN3 — CI #7470 source/index contract correction

- [x] Inspected exact failed run 52119066077: morphology and CJK fixtures expected unclassified draft/note egress; literal fixtures conflated canonical matching with POV authorization. Reworked those regressions to independently assert FTS candidate lifecycle and fail-closed public search; moved literal canonical/snapshot coverage to explicitly authorized Ledger fixtures.
- [ ] Await CI for this combined regression correction. Historical run 52119066077 failures remain recorded; do not attribute them to current HEAD without reproduction.
- [ ] Source policy registry, context/World Info ACL and durable Summary taint remain open; Schema 0.2.4 foundation was added separately.

### PLAN3 — Schema 0.2.4 source policy foundation

- [~] Add branch/kind/UID keyed policy storage with explicit visibility, epistemic role, known_by, revision and actor/timestamp. Absence is unclassified; no legacy backfill or automatic public classification.
- [ ] Implement canonical identity validation, revision-fenced policy writes and shared resolver before enabling non-Ledger search. Context, World Info and summary taint remain open.
- [ ] Previous HEAD 0185ce066d23e9c94bcbf24937dceebd459d8823 passed both backend jobs (run 52119908539); this does not validate later commits.


### PLAN3 — Canonical FTS candidate fence and CI metadata (27.12.2026)

- [x] Exact HEAD 5cc9555: Windows cross-process storage passed; Adapter job stopped at editable release metadata because workflow asserted Schema 0.2.3 instead of actual 0.2.4. Remaining adapter tests were skipped.
- [x] Updated workflow schema assertion to 0.2.4; release version remains independently checked against ADAPTER_RELEASE.
- [x] FTS candidate must match canonical Ledger field_path and now_value in the same snapshot before ACL-approved egress. Stale/forged candidate rows fail closed; index text is not returned.
- [x] Regression now rejects forged candidate and verifies exact canonical index content succeeds. Backend CI for this checkpoint is pending.
- [ ] Add stale-index diagnostics/repair and trigger coverage for all indexed canonical fields; mismatch currently causes intentional false negatives until reindex.
- [ ] Add revision-bound source policy API/resolver, non-Ledger context/search egress, summary deletion taint and worker fences. UI remains deferred.


### PLAN3 — Literal/FTS import recovery (27.12.2026)

- [x] Run 52127806129 on 4af192e: adapter import failed at search.py:133 (IndentationError), not a schema-version failure. Windows cross-process also failed with PermissionError and worker/count failures; do not attribute those solely to the syntax error.
- [x] Removed accidentally duplicated FTS-only indexed_body check from literal path; literal canonical matching and ACL remain intact (00ddc6a).
- [x] Added exact canonical indexed title/body check in ranked FTS path only (ab1c179). Nulls are compared without normalization.
- [ ] Await combined CI on corrected HEAD; verify forged-index regression and Windows separately. No backend green claim yet.
- [ ] Review canonical-field FTS trigger coverage and stale-index repair; source-policy API/resolver and summary taint remain open.


### PLAN3 — Schema 0.2.5 canonical Ledger FTS trigger repair

- [x] Run 52129167805 on d78a624: Windows cross-process passed; Adapter failed at tests/test_adapter_0123_memory_queue_schema.py:116, stale hard-coded 0.2.3 assertion. Migration tests before that point passed; later tests did not run.
- [x] Forward migration 0.2.5 replaces unicode61 Ledger update trigger with complete canonical field coverage and OLD branch/UID cleanup, and rebuilds Ledger FTS rows from active canonical records.
- [x] Updated runtime, workflow and historical schema test gate to 0.2.5. Adapter release unchanged.
- [x] Added independent index-only body regression and field_path reindex regression. No local execution or exact package CI result claimed.
- [ ] Verify migration rollback, trigram and unicode61 paths and exact CI; source policy resolver and summary taint remain open. UI deferred.


### PLAN3 — Schema 0.2.6 source policy foundation

- [x] Corrected populated 0.1.28 placement upgrade test current-version expectation after exact CI failure at test_adapter_020_placements.py:211.
- [x] Added canonical-content hash binding and append-only policy audit table. Existing policies without hashes remain unclassified.
- [x] Added explicit source policy inspect/write/read API with branch-scoped canonical identity, CAS revision, content hash fence, explicit role/visibility validation and fail-closed read.
- [ ] API is not yet wired to search, Writing Context, World Info or summary workers; no egress expansion claimed. Add integration and race tests before enabling.
- [ ] Await exact CI; no local execution claimed. UI deferred.

- [x] Fixed migration sequencing: source-policy structural verification runs after 0.2.6 adds source_hash, not prematurely inside 0.2.4.
- [x] Added explicit CI smoke coverage for schema, digest identity, fail-closed missing source and append-only audit. Full canonical source CAS integration remains pending.


### Source policy / CJK CI correction (Schema 0.2.6)
- [x] Repair CJK migration fault-injection and process-exit version expectations to current 0.2.6 without weakening rollback assertions (CI #7484).
- [x] Bind policy digest to canonical source status/lifecycle; accepted drafts and active notes only, inactive sources fail closed.
- [x] Add real scene-note CAS, stale content, branch isolation, restricted POV and archive regression coverage.
- [x] Validate lowercase SHA-256 input and reject nested transaction ownership explicitly.
- [ ] Verify combined backend CI at new HEAD; source-policy search/context egress and summary taint remain open.


### Source Policy search/context egress integration
- [x] Ranked FTS and literal search require current explicit source policy, matching canonical content and branch/POV ACL.
- [x] Writing Context scene notes and explicitly selected revision drafts fail closed without a current policy.
- [x] Add scene-note search regression for unclassified, authorized, unauthorized POV and stale content.
- [x] Correct remaining Schema 0.2.3 assertion in hierarchy test.
- [ ] Verify complete backend CI; summaries, beats, external World Info and summary taint remain separate policy boundaries.
- [x] Correct the legacy Writing Context fixtures to classify scene notes and explicitly selected revision drafts; unclassified sources remain withheld.
- [x] Extend the canonical source-state allowlist to candidate/review drafts for Scene, Chapter and Freeform. Search remains accepted-only; non-accepted drafts enter context only by explicit selection plus current POV policy.
- [x] Audit the full legacy Writing Context fixture file for explicit selected drafts and scene notes; classify every fixture that asserts an authorized source is present.
- [ ] Verify complete backend CI after all context fixtures use the explicit source-policy contract.

- [x] Re-enable push-triggered backend CI for the active implementation branch; include a Writing Context POV regression for scene notes.


### Repository integrity guard (2026-12-27)
- [x] Restored accidental mass-deletion commit by moving only the feature branch ref back to the intact parent; `main` remained unchanged and PR #3 stayed open.
- [x] Add a pre-test CI integrity gate: require critical project files and a minimum repository tree size; reject unexpected mass deletions.
- [x] Add unit tests for deletion-budget thresholds and critical-path/tree-floor detection.
- [x] Fix a latent NameError in the guard's blocked-path diagnostic (`parent` → resolved `base`); add a regression that forces the blocked path and asserts diagnostics are emitted without crashing.
- [ ] Verify the new blocked-path regression and full backend CI on the updated working-branch HEAD.
- [x] Make the guard honor explicit commit/base SHAs: push checks compare the pushed commit with its parent; PR checks compare the complete PR head tree with the PR base tree (not merely the final commit).
- [x] Confirmed the integrity gate and complete backend CI on working-branch commit `f9968db25858f279383f6c0a2b6a42dc660a1311` (run `52149558136`, Adapter + Windows jobs passed). UI/browser tests remain deferred per PLAN3.
- [ ] Enable the existing GitHub repository ruleset for branch deletion and non-fast-forward protection; the ruleset is currently Disabled and the connected GitHub integration is read-only for ruleset enforcement. Owner action required in repository Settings.


### P0 — Summary taint and worker publication fence (Schema 0.2.7)
- [x] Add a branch-scoped monotonic Summary taint generation and append-only audit.
- [x] Physical author-only Ledger purge is an explicit CAS operation; records with dependency history cannot be purged.
- [x] Taint atomically invalidates legacy and writing summaries, cancels pending/retry/leased Summary work, and increments branch state.
- [x] Summary enqueue, direct projection publication, worker completion and chapter rollup creation/reuse are fenced by taint generation/state version.
- [x] Trusted clear requires a branch/version-bound accepted-source manifest, no remaining author-only Ledger rows, no ready/active legacy summaries, and no active Summary workers.
- [x] Fork from a tainted parent excludes summary payloads and completed Summary worker results; child does not inherit parent taint.
- [x] Add schema migration and append-only audit tests; add purge, worker lease cancellation, trusted-clear manifest, and fork isolation regression tests. Include the new suite in backend CI.
- [ ] UI/browser controls remain deferred to PLAN3 UI phase.


### Feature Registry lifecycle hardening (2026-12-27)
- [x] Audit the existing registry and its startup integration; registry and regression suite were already present on the working branch.
- [x] Fix cascade-disable preflight so a required dependent blocks the operation before any dependent is destroyed; preserve the all-or-nothing preflight invariant.
- [x] Add a regression proving required dependents leave the entire active graph untouched.
- [x] Wire the Node-only Feature Registry lifecycle suite into backend CI; this is not a browser/UI E2E test.
- [x] Correct the existing non-unloadable-dependent assertion to preserve its established diagnostic contract; the first Node CI run exposed only this stale expectation.
- [x] Verified complete backend CI on working-branch commit `f9968db25858f279383f6c0a2b6a42dc660a1311` (run `52149558136`; Adapter + Windows jobs passed). The Node-only Feature Registry lifecycle suite passed; UI/browser checks remain deferred to the PLAN3 UI phase.


### P0 — Schema 0.2.8 typed Source Policy registry foundation (27.12.2026)
- [x] Extend the registry CHECK for scene beats, scene/chapter outlines, scene structure and Character Arc; migration copies existing rows and hashes, then checks foreign keys.
- [x] Add canonical identities and hash-bound resolver inputs for the new source kinds; missing/stale policies remain denied and legacy rows are not auto-classified.
- [x] Add migration-preservation and CAS/POV resolver regressions for beats, scene outline and Character Arc.
- [ ] Context egress, Summary Projection taint, Retrieval Bridge ACL and World Info host contract remain open; no protection claim for those paths.
- [ ] Exact backend CI pending; UI/browser E2E remains deferred.


### P0 continuation — enforce Source Policy at text egress (27.12.2026)

- [~] Writing Context now applies the shared hash-bound resolver before inserting Character Arc, target/parent Outline, Scene Structure, and requested Scene Beats. Missing/stale/denied policy omits the block and records a drop reason. Remaining context/source surfaces still require an end-to-end audit.
- [~] Summary Projection public reads now require an explicit POV and a current policy for the accepted source draft. Context passes its resolved POV; internal lineage validation uses the private freshness-only reader. Legacy summary injection also checks the accepted draft policy.
- [~] Retrieval Writing Bridge now requires a current policy for the accepted scene/chapter draft. Summary retrieval inherits the same authorization through its accepted source draft; unclassified/stale sources fail closed.
- [~] Source Policy resolver explicitly denies author-only/author-knowledge material even in omniscient mode and rejects malformed epistemic assignments.
- [~] World Info host boundary implemented as a separate hash-bound per-entry envelope. Host retains identity/storage/activation; Adapter independently checks policy and POV before Context injection. Legacy entries without envelopes are withheld. Host UI/migration support remains deferred.
- [~] Added regression coverage for Context source kinds, retrieval policy absence, World Info stale hash/unknown policy/author-only/known_by, and explicit policy fixtures for summary queue tests.
- [~] Regression matrix now covers branch-local fork policy isolation, WAL snapshot stability plus stale outline hash denial, stale hashes for all five extended source kinds, limited POV mismatch, author-only denial in omniscient mode, and World Info unknown/stale policy. Remaining: direct prose/export/preview egress audit and host-side World Info integration.
- [x] Historical backend CI passed on the earlier P0 code tree (run 7613, commit e21d1973e577fb0bffb1c1f578d170fe660d8bc1). Windows cross-process storage tests also passed. UI/browser E2E remains deferred to the PLAN3 UI phase.

Status note: earlier CI runs exposed stale Schema 0.2.7 expectations and test fixtures that had not yet supplied explicit source policies. Those were corrected. A Summary Projection getter regression was also found: no-POV reads must still perform stale-projection invalidation while withholding text; that fix is included in the passing tree.


### P0 direct compile boundary (pending verification)
- [~] Direct compile defaults to narrative audience with mandatory explicit POV and hash-bound draft policy; unauthorized drafts and their provenance are omitted. Loopback preview/download explicitly use narrative audience. Trusted Python editor callers must explicitly select editor audience.
- [ ] Update authoring export UI and regression fixtures for explicit POV/editor scope; audit legacy export_branch_markdown, draft diff, author-note and voice-sample generation paths before declaring P0 complete.
- [ ] Run full backend CI; UI E2E deferred. No test pass claimed for this checkpoint.

### P0 compile CI correction
- [~] Confirmed CI 52158701504 failed: five compile tests and four HTTP assertions lacked explicit POV. Updated fixture policies and POV; added real SQLite deny/stale/provenance test and UI payload forwarding. State property compatibility remains to verify against UI state wiring.
- [ ] Re-run backend CI; do not mark complete until green. Snapshot consistency and legacy egress remain open.


### P0 direct egress re-audit checkpoint

- [~] Legacy Markdown now delegates to the narrative compile boundary with mandatory POV. Regression coverage checks authorized, wrong and missing POV, stale hash and real Markdown newlines. Full CI for this checkpoint remains pending.
- [~] Placement ordering integration explicitly uses trusted editor compile because it tests structure, not narrative disclosure. Windows cross-process job passed in subsequent CI runs.
- [ ] Draft Diff remains a separate editor/narrative boundary; no policy coverage claimed.
- [x] Author Note and Voice Sample are explicitly treated as trusted author instructions, not narrative-source records; they are not incorrectly subjected to POV source ACL. Live generation and `/api/context/preview` use the same note resolver and role placement; RP excludes Author's Note in both paths. Voice Sample placement and invalid/oversized-value omission are consistent.
- [ ] World Info host activation still needs end-to-end verification. Adapter envelope validation alone does not secure host-side injection.
- [ ] Exact current backend CI must be green before closing P0. UI/browser E2E deferred.

### P0 continuation — Draft Diff snapshot boundary (2026-12-27)
- [~] Public draft diff now defaults to narrative, requires explicit POV, and checks both draft policies inside the same read snapshot before sentence comparison. Trusted Python editor callers must explicitly opt in.
- [~] Added regression coverage for missing policy/POV, one-sided denial, restricted POV, stale policy hash, author-only denial and explicit editor mode.
- [ ] Await exact backend CI; audit all callers and HTTP exposure before marking complete.
- [ ] Author Note/Voice Sample and host-side World Info remain open; no coverage claim for those surfaces.

### P0 continuation — Draft Diff existence oracle (2026-12-27)
- [x] Previous Draft Diff commit fd424af passed backend CI 52169674329 (adapter and Windows cross-process jobs).
- [~] Narrative diff now returns the same generic error for absent, wrong-target or policy-denied drafts; trusted editor retains diagnostic errors. Added equality regression.
- [ ] Await exact CI for this correction; author instruction and host World Info boundaries remain open.

### P0 continuation — World Info production selector (2026-12-27)
- [x] Draft Diff existence-oracle commit 97d6381 passed backend CI 52170209828 (adapter and Windows cross-process jobs).
- [~] Centralized Adapter production World Info selection behind mandatory ACL + explicit POV before activation. Context uses the secure selector; pure dry-run remains a diagnostic primitive, not an egress API.
- [~] Added regression for unauthorized constant entries, stale keyword entries, missing POV and input immutability.
- [ ] Host-side injection and author instruction contract remain open. Await exact CI for this package.


## P0 continuation — World Info envelope round-trip and author-instruction parity (27.12.2026)
- [x] Verified predecessor CI for `baecf3a`: run `52171649205` completed successfully (Adapter + Strict Contract tests).
- [x] Preserve host-supplied World Info `source_policy` as a first-class field across SillyTavern normalize/store/export. No policy is synthesized; legacy entries remain unclassified and fail closed.
- [x] Add round-trip regressions for envelope preservation and legacy envelope absence.
- [x] Centralize Author's Note resolution/messaging semantics for live generation and Context Preview; RP mode excludes the note in both paths, system notes merge into the leading system message, user notes remain a separate trailing user message.
- [x] Preview response exposes role-ordered message structure rather than presenting every Author's Note as system text.
- [x] Unified backend CI passed for code commit `ed700c3c461298e4149ac54ca67ff5158a846714`: push run `52172497404` and PR run `52172501713` both green; World Info resolver/L4 ACL, full regression suite, compatibility checker, contract smoke and Windows cross-process storage all passed. UI/browser E2E stayed deferred (no `run_ui=true`).


## P0 — World Info host policy lifecycle (27.12.2026)
- [x] Closed imported-envelope trust: `source_policy` / `host_revision` from lorebook JSON are quarantined as exchange metadata, not active authorization.
- [x] Closed generic Adapter metadata bypass: every `update_project_metadata(world_info=...)` write quarantines externally supplied policy claims, even when the HTTP mapper is bypassed.
- [x] Added atomic host-owned classify/unclassify operation with branch version CAS, source-content hash CAS, policy revision CAS and monotonic per-entry host revision.
- [x] Production authorization now requires exact equality between envelope `host_revision` and host-owned entry revision; stale/mismatched envelopes fail closed.
- [x] Added regressions for forged import, revision mismatch, classify, stale CAS and unclassify fencing.
- [x] Unified backend CI passed for final code commit `8f6dbef24418398a23505a06462b961cbdb7c88f`: push run `52176004388` and PR run `52176010441` both green. The World Info/L4 ACL step, full regression suite, compatibility checker, contract smoke and Windows cross-process storage jobs passed.
- [x] Project metadata and World Info policy writes increment `state_version` for every branch sharing the story-level `writing_projects.metadata`, preventing sibling branches from retaining stale scopes.
- [ ] UI classification controls, external SillyTavern authoritative revision adapter, localization and browser E2E remain open.


## P0 continuation — Author instruction and final export egress audit (27.12.2026)

- [x] Re-read the exact working-branch implementations of `NovelForgeRuntime.generate()`, `resolve_author_note_for_generation()`, `apply_author_note()`, `resolve_author_voice_sample()`, and `/api/context/preview`.
- [x] Confirmed the trust boundary: Author's Note and Author Voice Sample are author-controlled instructions/style anchors, not story facts or character-knowledge sources. Source Policy POV filtering must not silently suppress them; their storage and target scope remain separate from narrative source policy.
- [x] Confirmed preview/live Author's Note parity: RP mode suppresses the note; Novel/Co-writer/Universal target resolution is shared; system notes merge into the leading system message; user notes are appended as a separate trailing user message. Preview returns the ordered `messages` array and no longer represents every note as system content.
- [x] Confirmed Voice Sample ordering: immediately after Core prompt and before dynamic context in both preview and live generation. Missing, malformed metadata is fail-soft; oversized samples are omitted rather than truncated (live path emits a diagnostic).
- [x] Re-audited narrative export egress: `/api/export` requires explicit non-empty POV and calls `compile_branch(... audience="narrative", pov_char=...)`; the pure `render_export()` renderer receives only the already-authorized model. Legacy Markdown export delegates to the same narrative compile boundary. Draft Diff remains independently guarded by its two-source snapshot authorization.
- [x] Re-audited World Info production selection and host-owned revision fence in the current branch; imported policy envelopes remain quarantined and cannot self-authorize.
- [ ] Remaining P0 boundary work is external SillyTavern authoritative revision integration and end-to-end host activation verification; this repository's local host-owned lifecycle is implemented. UI controls/localization/browser E2E remain deferred to the UI phase.
- [ ] This checkpoint is a code-path audit, not a new code/test run. The latest verified backend CI remains the exact code commit `8f6dbef24418398a23505a06462b961cbdb7c88f` (push `52176004388`, PR `52176010441`); documentation-only changes do not change that code-CI result.


## P0 — SillyTavern authoritative World Info snapshot primitive (27.12.2026)

- [x] Added a server-plugin route that resolves the lorebook only from the authenticated `request.user.directories.worlds`; callers supply a book name, never a path.
- [x] Added path traversal and symlink escape rejection, regular-file and 4 MiB bounds, JSON/entries-map validation, and concurrent-change detection around the read.
- [x] Snapshot returns SHA-256 of exact host file bytes plus per-entry SHA-256 over canonical `[uid, content]`; no browser-provided revision is accepted.
- [x] Added Node regression tests for content/revision changes, stable per-entry hashes, invalid names, missing/malformed books and symlink escape.
- [x] CI green on exact code commit `2cde7da7826f9bbca3a816c649fefd6de12da08c`: push run `52179022157` and PR run `52179026851`; both Adapter and Windows cross-process jobs succeeded. The new authoritative snapshot test, World Info/L4 ACL test, full regression suite, compatibility checker and contract smoke all passed. UI/browser E2E was not run.
- [ ] Snapshot primitive is not yet connected to Adapter policy synchronization/classification. A disk hash alone does not prove the browser's in-memory cache is current.
- [ ] Native SillyTavern prompt injection remains outside Adapter ACL: ST 1.19.1's `WORLD_INFO_ACTIVATED` event is emitted after `checkWorldInfo()` has assembled activated prompt sections. A supported pre-injection veto or upstream hook is still required. Do not mark native host activation secure.
- [ ] Runtime verification inside a live SillyTavern instance remains open.



## P0 — refreshed external-runtime compatibility audit (28.12.2026)

- [x] Rebased the current SillyTavern source audit from the obsolete 1.19.1 target to 1.20.1.
- [x] Inspected 1.20.1 `public/scripts/world-info.js`: `WORLD_INFO_ACTIVATED` is still emitted only after `checkWorldInfo()` has returned assembled prompt sections; it is not a pre-injection veto.
- [x] Updated server-plugin documentation to state 1.20.1 as the current source-audit target and to prohibit a native World Info ACL security claim.
- [x] Hardened authoritative disk snapshot parsing: malformed entries and duplicate UIDs now reject the complete snapshot instead of being silently skipped; regression tests added.
- [x] Recorded current release baselines: KoboldCpp 1.127.1, LM Studio 0.4.32 build 3, Python 3.14.11; Python 3.15.3 remains unvalidated.
- [ ] Exact CI for this code package pending. Do not mark code tests green until push + PR runs pass.
- [ ] Verify installed Windows versions (SillyTavern, Node.js, KoboldCpp, LM Studio, Python) and active model through live diagnostics; release targets are not evidence of local installation.
- [ ] Native SillyTavern pre-injection ACL remains P0 open. Need a supported hook/upstream integration and regression proving denied content never reaches the provider request.
- [ ] Runtime parity for 1.20 World Info filters (one-of/required/excluded, persona/tag/character filters) remains open; snapshot primitive does not evaluate host activation rules.
- UI/browser E2E remains deferred to the UI phase; no branch creation, main modification, or PR merge.


## P0 — repair fail-closed snapshot regression (28.12.2026)

- [x] Root cause recorded: first CI run after strict validation failed because the success-path fixture intentionally contained a malformed entry and still expected the malformed row to be silently skipped.
- [x] Corrected the valid fixture to contain only valid entries; malformed and duplicate UID cases remain explicit negative tests and must reject the complete snapshot.
- [x] Removed stale installation/runtime wording that described 1.19.1 as the active compatibility target.
- [ ] Re-run exact push + PR CI after this correction; do not mark tests green until both runs complete.
- [ ] Native prompt pre-injection ACL remains open; no unsupported extension-only monkeypatch is being represented as a secure hook.


## P0 — SillyTavern 1.20.1 pre-injection hook feasibility and refreshed runtime matrix (28.12.2026)

- [x] Verified current working branch/PR before continuing: `work/novelforge-output-contract-e1-e8`, PR #3 open and unmerged, `main` unchanged at `42c5becb9be1e4852f6838fe0cc0bc5f0b910fc1`.
- [x] Confirmed the strict World Info snapshot repair commit is covered by successful Push CI `52180618140` and PR CI `52180620410` on HEAD `e809a04ee679f52002d34da3dba9caf4492e9e38`.
- [x] Re-inspected exact SillyTavern 1.20.1 source: `getWorldInfoPrompt()` awaits `checkWorldInfo()`, copies assembled before/after strings, then emits `WORLD_INFO_ACTIVATED`; the event cannot veto native prompt text.
- [x] Inspected `extensions.js` manifest hooks: they are lifecycle hooks, not a supported pre-injection transform. No public extension-only hook was found in the inspected 1.20.1 source.
- [x] Recorded required upstream integration contract: awaited hook before prompt serialization; complete coverage of before/after/examples/depth/AN/outlet channels; stable UID/hash; preserve native activation order, recursion and budget; fail closed in strict mode; provider-request sentinel regression.
- [x] Updated extension/server-plugin/audit documentation so 1.19.1 is historical and 1.20.1 is the current source-audit target.
- [x] Corrected compatibility policy: ST 1.20.0 recommends Node.js 26.15.1+; ST package engine floor `>=20` is not a tested compatibility guarantee. KoboldCpp 1.127.1 and LM Studio 0.4.32 build 3 are release baselines. Python 3.15.3 exists but CI remains on 3.14 until validated.
- [ ] Native ST pre-injection ACL remains P0 open. No supported public hook was found; do not use a fragile extension monkey-patch as a security boundary. Requires an upstream hook or equivalent maintained integration plus final provider-request regression.
- [ ] Implement ST 1.20 World Info filter parity (character/tag/persona filter state, serialization, and activation semantics) and fixtures before claiming host/Adapter parity.
- [ ] Verify installed Windows versions and active LM Studio/KoboldCpp model through live diagnostics; published releases are not local installation evidence.
- [ ] Python 3.15 CI matrix evaluation remains open; do not change the main CI interpreter from 3.14 without dependency and Windows test coverage.
- [ ] UI controls/localization/browser E2E remain deferred to the UI phase.

This is a source and release audit plus documentation synchronization. It is not live-runtime verification and does not close the native World Info ACL P0.


## P0 — SillyTavern 1.20 filter semantics (28.12.2026)

- [x] Added Adapter-side evaluator for character/tag/persona filters: excluded vetoes, all required items must match, and oneOf group requires at least one match.
- [x] Malformed non-empty filter data fails closed.
- [x] Activation evaluation removes filtered entry content before returning Adapter decisions.
- [x] Added tests for persona, tags, character, combined states, invalid structures and denied-sentinel suppression at Adapter activation output.
- [ ] Native SillyTavern prompt injection still does not call the Adapter evaluator; this does not close native ACL P0.
- [ ] Runtime must map current ST character filename, tag IDs and persona avatar ID into the Adapter state snapshot before end-to-end parity is claimed.
- [ ] Upstream awaited pre-injection hook and provider-request sentinel test remain open.

- [x] Added strict ST 1.20 characterFilter normalization and round-trip export; invalid type/state/shape is rejected rather than silently dropped.


### P0 continuation — SillyTavern 1.20 filter import compatibility (28.12.2026)

- [x] Compared the implementation with the exact 1.20.1 `world-info-character-filter.js` migration/evaluator: canonical state semantics match (excluded veto, every required item, at least one oneOf item).
- [x] Import now migrates the legacy `{isExclude,names,tags}` object and intermediate boolean-`exclude` array using ST's grouping rules, then exports only the canonical array.
- [x] Added strict validation for malformed legacy payloads and fail-closed handling of malformed active tag state; regression tests cover migration, round-trip and invalid input.
- [ ] Active ST character filename, tag IDs and persona avatar ID are not yet passed into the Adapter production context; filtered entries remain withheld when this state is absent.
- [ ] Native ST prompt injection remains outside Adapter ACL; awaited upstream pre-injection hook and provider-request sentinel remain P0 open.


### P0 — SillyTavern live context extraction (28.12.2026)

- [x] Added a pure ST 1.20.x runtime-context extractor for active character name/avatar, character tag IDs and persona avatar ID.
- [x] Extension observes `WORLD_INFO_ACTIVATED` and retains only activated UIDs plus the extracted context in transient memory; no lore content is persisted.
- [x] Group chats and incomplete/malformed state are explicitly marked incomplete; no active member or tag identity is guessed.
- [x] Added Node regression tests and CI syntax/test steps.
- [ ] Map the ST character avatar/name to an explicit NovelForge POV character UID; do not infer this mapping from display names.
- [ ] Bind authoritative disk snapshot + host policy revision/hash to activated UIDs, then enforce at the final provider request boundary for all text/chat channels.
- [ ] Native recursive World Info scanning can still activate denied entries before the final guard; an upstream pre-scan hook or a verified final-request scrubber is still required.


### P0 — SillyTavern 1.20.1 prompt-event boundary and concurrency audit (28.12.2026)

- [x] Re-checked the exact 1.20.1 source for `CHAT_COMPLETION_PROMPT_READY` and `GENERATE_AFTER_COMBINE_PROMPTS`: both receive mutable event-data objects and are awaited before SillyTavern proceeds with the assembled prompt.
- [x] Confirmed the text-completion event carries `{ prompt, dryRun }` and the chat-completion event carries `{ chat, dryRun }`; these are post-assembly prompt transforms, not pre-World-Info activation hooks.
- [x] Recorded that `WORLD_INFO_ACTIVATED` is still too late to veto native World Info activation or recursive scans.
- [x] Recorded the correlation limitation: prompt-ready events do not expose a stable generation ID shared with the activation event. Parallel/quiet generations can interleave; a process-global “last activation” variable cannot safely bind activated UIDs to a particular outgoing request.
- [ ] Do not implement native ACL enforcement by relying on `lastNativeWorldInfoActivation`, display-name matching, or a fragile extension monkey-patch.
- [ ] Require an upstream-supported pre-scan/pre-injection hook that carries generation identity and exact source provenance, or a maintained host integration that can prove equivalent guarantees.
- [ ] Provider-boundary regression must cover Chat Completion and Text Completion, overlapping/quiet generations, recursive activation, all prompt channels, fail-closed behavior, and denied-sentinel absence in the actual provider request.
- [ ] Until those conditions are met, native SillyTavern World Info ACL remains an explicit P0 blocker. Adapter-side ACL continues to protect only NovelForge-built context.

This is a source-level compatibility and threat-boundary audit, not live-runtime verification and not a claim that native World Info is secured.


### P0 — Native World Info pre-scan authorization reference contract (28.12.2026)

- [x] Implemented a pure reference batch authorizer: explicit branch/avatar → POV UID mapping; no display-name inference; missing or ambiguous mapping fails closed.
- [x] Bound each candidate entry to an exact trusted host snapshot by book name, typed UID and content digest; reject duplicates, missing entries, changed content and partial multi-book snapshots.
- [x] Apply existing host-owned per-entry ACL before returning any entries for activation; denied content never reaches the reference scan input.
- [x] Added regression coverage for denied sentinel, typed UID collision, missing/ambiguous mapping, changed source, atomic multi-book failure and independent generation IDs.
- [ ] No production caller or persisted mapping is added in this package. Host snapshot authenticity and upstream generation correlation remain integration responsibilities.
- [ ] Native ST pre-scan hook, actual provider-request tests and recursive activation integration remain open. Reference-contract tests alone do not secure native ST.

The host snapshot is trusted only when obtained directly by the host integration. A caller-supplied snapshot cannot establish authenticity. No schema migration or UI work was introduced.


### P0 — World Info batch contract hardening (28.12.2026)

- [x] Reference batch requires exact equality of candidate and trusted snapshot book-name sets; extra, omitted and duplicate books fail closed without partial output.
- [x] Python UID validation matches JavaScript safe-integer bounds; ACL envelope UID equality is type-sensitive (boolean cannot alias integer).
- [x] ACL exceptions deny affected entries without leaking exception details or source content; other authorized entries may remain eligible.
- [x] Added regression tests for extra snapshots, duplicate books, unsafe integer UIDs, policy UID type confusion and ACL exceptions.
- [ ] Exact push/PR CI for this package pending. Native pre-scan hook, persistent POV mapping and provider egress remain open.
- No schema migration or production host integration is claimed.



### P0 — Durable branch-local World Info POV mapping (28.12.2026)

- [x] Added Adapter storage methods for explicit avatar-to-POV binding in story project metadata, partitioned by branch.
- [x] CAS on branch state and mapping revision; revocation preserves revision tombstone; rebinding advances revision.
- [x] Mapping mutations append actor/reason/time and old/new POV to metadata audit; no-op does not advance branch state.
- [x] Added storage regression tests for CAS, revocation, rebinding, sibling isolation and audit.
- [ ] Metadata audit is application-maintained, not DB-trigger immutable. Character UID existence, trusted host caller, API integration and provider enforcement remain open.
- [ ] Exact push and PR CI for this package pending.


### P0 — Trusted host-to-worker preparation bridge (28.12.2026)

- [x] Added private worker authorization operation using persisted branch/avatar mapping and limited KnowledgeAccessController; excluded from public RPC allowlist.
- [x] Added server-only bridge factory with authoritative disk snapshot reader and injected server-owned policy registry loader. Caller-provided policy/revision is discarded.
- [x] Two-pass snapshot, policy, mapping and ACL result comparison; failures return no books. Added Node regressions for forged policy, sentinel, source/policy changes and worker failures.
- [ ] No native hook, policy registry implementation, provider dispatch fence or live provider test is added. Bridge is deliberately not exposed as an HTTP authorization endpoint; production integration remains P0 open.
- [ ] Exact push/PR CI pending.


### P0 — Server policy registry and adapter-owned dispatch boundary (28.12.2026)

- [x] Read-only file-backed server registry with strict validation, branch isolation, typed UID uniqueness and SHA-256 whole-file revision. Registry is operator-provisioned; no public policy mutation endpoint.
- [x] Trusted preparer factory now requires registry path rather than arbitrary policy callback. Existing direct bridge helper remains testable.
- [x] Adapter-owned dispatch boundary builds provider request from authorized books only and refuses denied/mismatched generation. Node tests cover registry duplicate/malformed input and provider sentinel.
- [ ] Registry administration/CAS mutation, native ST hook, complete scan-text provenance, atomic revocation-to-provider dispatch fence, real provider capture and runtime enablement remain open. Dispatch helper is not registered as native ST interception.
- [ ] Exact CI pending.


### P0 — World Info policy retirement and ABA protection (28.12.2026)

- [x] Registry v1 remains readable without retired records; first cooperative write adds durable retirement records.
- [x] Full replacement automatically records removed typed identities and their last policy revision; re-creation requires a strictly higher revision.
- [x] Tombstones survive loader/writer recreation, preserve branch/book/typed UID identity, and are never supplied by callers.
- [x] Equal policy revisions compare normalized authorization semantics, independent of property order and known_by ordering.
- [x] Added regression tests for legacy migration, removal/restart/rebinding, stale CAS, typed UID distinction, malformed tombstones and semantic equality.
- [ ] No automatic tombstone compaction, external-writer protection, stale-lock recovery, native interception or real provider capture is claimed. All writers must cooperate; registry replacement/rollback outside the writer can bypass history. Exact CI pending.


### P0 — Cooperative World Info dispatch fence (28.12.2026)

- [x] Added shared exclusive policy fence using the same lock as the cooperative CAS writer.
- [x] Dispatch requires a fence; lock acquisition failure denies before preparation/provider invocation.
- [x] Fence spans preparation, request construction and provider completion; concurrent cooperative writes fail while held.
- [x] Worker authorization requires exact boolean true, generation identity and books array on both reads.
- [x] Added real filesystem concurrency and provider error/cleanup regression tests.
- [ ] CI pending for this commit. Native ST interception, host snapshot write synchronization, external writers, stale lock recovery, mapping synchronization and actual provider integration remain open. Fence is conservative and holds through provider completion; all policy writers must use the same path and protocol. Provider exceptions after invocation remain uncertain and propagate.


### P0 — Dispatch revision vector and final revalidation (28.12.2026)

- [x] Added server-owned dispatch state reader and strict mapping/host snapshot revision vector.
- [x] Dispatch captures mapping and host revisions before authorization and rechecks after request construction, immediately before provider invocation.
- [x] Added private worker mapping resolver; public RPC allowlist remains unchanged.
- [x] Added trusted server-side dispatcher factory wiring policy fence, worker mapping and authoritative host snapshots.
- [x] Added tests for mapping changes, host revision changes, missing mapping, malformed snapshots and final reader failures; provider must remain uncalled.
- [ ] Exact CI pending. This is optimistic revalidation, not atomic synchronization with SQLite mapping writers or SillyTavern world-file writers. External edits may occur after final read. Native ST generation and production provider routing are not enabled by this factory. No schema migration.


### P0 — Persistent worker transport backpressure (28.12.2026)

- [x] Treat Node Writable false return as accepted buffered write, not rejection.
- [x] Preserve pending request until actual worker response or stream failure; no automatic replay of ambiguous writes.
- [x] Apply same transport to startup health and regular RPC.
- [x] Bound pending RPC requests to 256; fail before enqueue when capacity is exhausted.
- [x] Add focused Node tests and explicit backend CI step.
- [x] Prior dispatch revision-vector CI 52276489586 passed.
- [ ] Exact CI for this package pending. Native ST interception, real provider routing, stale policy lock recovery and cross-writer mapping synchronization remain open. No timeout/retry policy or automatic stale-lock takeover added.


### P0 — PLAN3 integrity recovery and worker transport follow-up (28.12.2026)

- [x] Restored historical PLAN3 baseline from c525c683; recovered subsequent P0 entries from commit-specific file revisions, excluding JavaScript contamination.
- [x] Corrected EventEmitter import in transport regression after CI 52286841019 reported a module import failure.
- [ ] Verify exact CI for recovery commit. Native interception, crash recovery and production provider capture remain open.


### P0 — Worker Writable callback/error ordering follow-up (28.12.2026)

- [x] Callback-only Writable-compatible streams are supported; the transport does not assume every accepted stream exposes EventEmitter methods.
- [x] For EventEmitter streams, retain the error listener after a failed write callback until the subsequent `error` or `close` event, preventing Node Writable's deferred error event from becoming uncaught.
- [x] Synchronous write throws clean up listeners; false backpressure remains an accepted write and is never retried.
- [x] A stream closing before its write callback rejects the pending transport promise rather than leaving an RPC indefinitely pending.
- [x] Added regression for callback-only stream doubles and a real Node Writable callback-error/event ordering.
- [ ] Exact CI for this follow-up is running; no pass is claimed yet.
- [ ] Worker process restart policy, request timeout semantics and real SillyTavern lifecycle validation remain separate work.

### P0 — World Info dispatch input snapshot immutability (28.12.2026)

- [x] Dispatch clones and freezes the validated generation before crossing asynchronous boundaries; baseline state is also snapshotted before later reads.
- [x] Added regressions for caller mutation during the first asynchronous state read and for mutable shared baseline state.
- [ ] CI for the immutable-snapshot change must be verified independently; the immediately following worker-transport CI failure was in a separate test and does not establish this change's result.
- [ ] This is defensive in-process snapshotting, not atomic coordination with external SillyTavern file writers or SQLite mapping writers.


### P0 — Worker stdin lifecycle failure containment (28.12.2026)

- [x] Added a process-lifetime stdin error listener so pipe failures occurring between individual writes cannot become unhandled events.
- [x] A broken worker input pipe fails all pending RPCs and terminates only the child worker; new RPC startup is held while the failed child is exiting, then a later request can create a fresh worker.
- [x] Late stdin errors from a retired child are identity-checked and cannot fail or terminate its replacement process.
- [x] No pending request is automatically replayed after an ambiguous write/provider outcome.
- [ ] Verify combined Linux/Windows CI for the transport and lifecycle changes; no pass is claimed yet.
- [ ] Explicit worker startup/shutdown ownership and host reload lifecycle tests remain open.


### P0 — Worker child identity fencing during exit/restart (28.12.2026)

- [x] Bind stdout reader and lifecycle callbacks to the exact spawned child instance.
- [x] Ignore late `error`/ `exit` events from a retired child for current pending RPC state; retired stdout reader is closed without touching replacement resources.
- [x] Clear the shared reader reference only when it still points to the exiting child's reader.
- [x] Fence plugin shutdown before awaiting runner stop; reject new worker startup during teardown and release pending requests when no child remains.
- [x] Recheck shutdown admission after awaiting an in-flight worker startup promise, closing the startup/teardown race.
- [x] Extracted child identity-fenced lifecycle callbacks into `worker-lifecycle.mjs`; tests cover retired-child late error/exit, current-child delivery and invalid input.
- [x] Added lifecycle module syntax check and both transport/lifecycle Node suites to backend CI.
- [ ] Verify exact CI for the combined supervisor/lifecycle package. This code change is not marked fully verified until that coverage passes.


### P0 — Worker spawn-failure and close lifecycle completion (28.12.2026)

- [x] Treat ChildProcess `close` as the terminal fallback when spawn emits `error` but no usable `exit` event follows.
- [x] Deduplicate `exit` and `close`; current child teardown runs exactly once, while a retired child's late events only close its own reader.
- [x] Mark the worker unavailable on process-level errors and fail pending RPCs; the close fallback releases the current worker slot so a later request can start a replacement.
- [x] Plugin shutdown now settles on either `exit` or `close`, preventing an indefinite wait when only the terminal close event is delivered.
- [x] Added regression tests for spawn-error/close without exit, duplicate close, and retired-child close after replacement.
- [x] Previous lifecycle checkpoint `b36789ff2567c5c88e2712d5581641616989ce64`: backend Adapter suite and Windows cross-process storage jobs both passed (push run `52296128701`; PR run `52296138039`). This validates the previous checkpoint, not this new follow-up.
- [ ] Run and verify both backend jobs for the current follow-up commit.
- [ ] Native SillyTavern pre-scan authorization, production provider interception, host file writer synchronization, SQLite mapping-writer synchronization and stale policy-lock recovery remain open P0 items. No native World Info security guarantee is claimed.

## Native SillyTavern World Info enforcement — P0 continuation (28.12.2026)

Status: **OPEN — audit findings only; no production enforcement claim.**

- [x] Re-read the current branch implementation at `110aa2b05eb37f83df352d35b949ee2b13db9075`: policy registry writer and dispatch share a cooperative `.lock` file; dispatch snapshots mapping and World Info before and after request construction.
- [x] Confirmed the policy fence does not serialize SQLite POV-mapping writers. The mapping is resolved through a worker RPC, while the lock protects only the JSON policy registry. Revision re-read detects some intervening changes but is not a writer fence.
- [x] Confirmed World Info host snapshots are read from the authenticated user's worlds directory and revalidated before provider invocation. Native ST file writes do not participate in the registry lock; a final hash check is detection, not atomic coordination with ST's save path.
- [x] Confirmed a process crash while holding the exclusive `.lock` leaves a stale lock. Current behavior is fail-closed (subsequent dispatch/writes fail); automatic stale-lock deletion is intentionally absent because PID/age-based unlinking without a cross-process recovery protocol can delete a live owner's lock.
- [x] Rechecked the SillyTavern 1.20.1 integration audit: `WORLD_INFO_ACTIVATED` is after activation/assembly. `CHAT_COMPLETION_PROMPT_READY` and `GENERATE_AFTER_COMBINE_PROMPTS` are awaited final-prompt events, but occur after native World Info assembly and do not provide a reliable shared generation correlation key for joining activated UIDs to concurrent requests. They are not a pre-scan hook.
- [x] Confirmed current dispatch tests exercise an injected provider callback and a synthetic revision vector. They do not capture actual SillyTavern Chat Completion and Text Completion provider request bodies or concurrent native generations.
- [ ] Add a transaction/lease shared by every POV-mapping writer and the dispatch read boundary; prove lock ordering and crash rollback with two independent worker processes. Do not count optimistic revision rechecks as mutual exclusion.
- [ ] Coordinate World Info save operations with a host-owned generation/lease, or implement and maintain a pinned upstream ST patch. A read-hash-re-read sequence alone cannot close the race with non-cooperating file writers.
- [x] Hardened cooperative registry writer cleanup: staging close/removal failures no longer skip the lock close/unlink attempt; lock unlink is attempted even if lock close fails (`dfd64bedea6be868cc3c1322b114d843a6d21086`). This improves ordinary error-path liveness only, not crash recovery or safe stale-lock takeover. Existing callback-error regression covers normal fence release; staging-cleanup fault injection and process-kill recovery remain open.
- [ ] Define explicit operator recovery for an abandoned policy lock or replace the lock with a crash-releasing OS/SQLite primitive. No unsafe age/PID stale-lock takeover.
- [ ] Implement a genuine pre-activation/pre-recursion ST hook carrying a per-generation identity. Verify activation ordering, recursion, budget, depth, Author's Note and every World Info prompt channel against the exact supported ST revision.
- [ ] Capture final outgoing request bodies for both Chat Completion and Text Completion through the real ST request path; assert forbidden sentinel absence, including overlapping generations and quiet-generation paths. Mock-only dispatcher tests are insufficient.
- [ ] Keep native ST World Info ACL marked **not enforced** until the preceding integration and end-to-end regressions pass on the supported ST runtime.


## P0 native World Info pre-injection implementation — 28.12.2026

- [x] Added an opt-in host patch pinned to SillyTavern 1.20.1 commit `591f1ebe607ef8939317be695b4c6235b98ae4fc`; ordinary ST behavior is unchanged when strict mode is off.
- [x] Hook runs after World Info activation scan and before `allActivatedEntries` is used to build before/after text, examples, depth entries, Author's Note entries, outlets and activation notifications.
- [x] Strict-mode decision starts as `authorized: false`; swallowed listener exceptions, missing consumer and malformed decision leave the map empty (deny).
- [x] Added authenticated `POST /world-info/authorize`; client policy/revision fields are not trusted. The route reads per-user disk snapshots, server policy and SQLite POV mapping, and performs two-pass revalidation under the shared writer fence.
- [x] Added extension consumer that loads the complete ST World Info books, sends active branch/character context to the route, and admits only the returned authorized `world.uid` keys.
- [x] Added shared-fence wrappers in the pinned host patch for native World Info edit/import/delete routes. Plugin init publishes the exact resolved `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` to the ST process.
- [x] Added route tests for success, malformed input, host file change during revalidation, busy lock and missing authenticated user directory; added helper tests for mismatched/malformed authorization.
- [x] Added a structural regression test for the pinned host patch's revision marker, fail-closed hook, native writer wrappers and unified-diff hunk counts.
- [x] Matched every host-patch hunk against the exact upstream source files at `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc`, including shifted line offsets after helper insertion. Source context was manually matched, then the patch was applied and syntax-checked in CI on a disposable checkout of this exact commit.
- [x] Moved shared lock ownership into the public Adapter POV mapping method; the worker no longer wraps it a second time. Configured direct Adapter calls now cooperate when the absolute `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` is present.
- [x] Added Python tests for direct Adapter lock ownership, replaced-lock preservation and rejection of relative registry paths.
- [x] Split the policy lock path from the existing Adapter Field Registry: `NOVELFORGE_REGISTRY_PATH` remains the field schema input; `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` is a separate absolute path shared by Node, Python Adapter and patched ST core.
- [x] Plugin startup creates a missing empty version-1 World Info policy registry without overwriting an existing file; malformed existing registries still fail closed. An empty registry authorizes no entries until explicit branch/book/source policies are provisioned.
- [x] Plugin startup rejects a configuration that resolves the Field Registry and World Info Policy Registry to the same file.
- [x] CI ran `git apply --check --unidiff-zero`, applied the patch, ran `git diff --check`, and syntax-checked all three patched host files on a disposable checkout of exact upstream `591f1ebe607ef8939317be695b4c6235b98ae4fc`.
- [ ] Verify rollback with `git apply -R` and the documented backup/restore procedure on a disposable host checkout.
- [x] CI run `52345032137` passed the authorization route, context/decision, registry dispatch, shared Python lock, structural patch and full adapter/backend regression steps. The run's source commit `e6f3e85566e5d3d91893cbcdee3251b32ace4ac5` contains the functional code; subsequent branch commits only updated documentation/PLAN3.
- [ ] Add a generation-lifetime fence that remains held through the final Chat Completion/Text Completion outbound HTTP request. The current authorization fence ends after the authorization response; a post-response revocation/write race remains.
- [ ] Require the same absolute NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH in every separately launched runtime allowed to mutate World Info POV mappings; a process with no configured path still bypasses the shared lock protocol.
- [ ] Capture exact outbound Chat Completion and Text Completion HTTP bodies and prove no denied sentinel reaches any provider channel.
- [ ] Run isolated SillyTavern 1.20.1 with the patched host, real plugin loader and supported Node runtime; source patch and tests alone are not runtime verification.


- [x] CI review run `52341622186` exposed old injected-filesystem mocks missing lock `stat/lstat`; the mocks were updated.
- [x] CI review run `52342253009` exposed acceptance of an empty authorization book set for a non-empty activated set; the consumer now requires exact book-set equality and rejects duplicate book/entry identities.
- [x] CI review run `52343679157` exposed a positive fixture missing a second active book; the fixture now includes the full active book set while negative tests cover missing/duplicate books and entries.
- [x] CI run `52343934407` rejected the endpoint patch insertion hunk. Re-anchored it to the exact adjacent upstream imports and blank line; all patch hunk contexts now match the full pinned source SHA.
- [x] CI run `52344378061` still rejected the endpoint insertion context; changed the helper insertion to a zero-context hunk at the verified post-import line and manually re-matched all six hunks against the pinned source.
- [x] Latest functional-source CI run `52345032137` completed successfully after enabling Git's explicit `--unidiff-zero` option for the single zero-context insertion hunk.

No native World Info production-security or full P0-complete claim until all unchecked acceptance gates above pass.


## P0 — SillyTavern provider-request generation correlation audit (28.12.2026)

- [x] Audited the exact pinned 1.20.1 generation path: `getWorldInfoPrompt` → generation-local `generate_data` → `sendGenerationRequest` / `sendStreamingRequest` → backend `POST /generate`.
- [x] Confirmed Text Completion can carry an explicit generation envelope in its serialized `generate_data` body, but Chat Completion rebuilds its request body in `sendOpenAIRequest`; context must be explicitly threaded through its options and copied into the final payload.
- [x] Recorded the exact integration contract and source callsites in `docs/SILLYTAVERN_1_20_1_PROVIDER_DISPATCH_AUDIT.md`.
- [x] Confirmed pinned SillyTavern 1.20.1 declares Node.js `>=20`; local runtime verification must use a supported Node version and the actual plugin loader.
- [ ] Implement a generation-local authorization envelope (never a module-global current-generation variable) and propagate it through both Chat Completion and Text Completion streaming/non-streaming request paths.
- [ ] Add final backend middleware for both `POST /generate` routes. Revalidate server-owned policy, complete host snapshots and SQLite POV mapping under the shared fence; compare the exact allowed entry identity set from pre-injection.
- [ ] Hold the fence through Express response `finish` / `close`, with exactly-once cleanup, including stream abort and early route failure.
- [ ] Capture the exact provider-bound Chat Completion and Text Completion bodies and assert denied-sentinel absence across every channel, overlapping and quiet generations, malformed/missing envelopes and source/policy changes.
- [ ] Run exact-head CI and isolated SillyTavern 1.20.1 runtime tests on Node 20+ with the real plugin loader. This audit is source-level only; no provider interception or native World Info production-enforcement claim is made.


## P0 — Generation-local World Info receipt and provider response fence (28.12.2026)

Implementation added on the working branch; exact-head CI and live SillyTavern verification remain separate acceptance gates.

- [x] The pinned host patch now allocates one generation ID in the generation-local Generate() call and threads it through getWorldInfoPrompt() into checkWorldInfo().
- [x] The awaited pre-injection decision returns a non-prompt authorization envelope containing generation ID, branch UID and active character avatar.
- [x] The extension fills branch/character identity only after the authenticated server authorization response succeeds.
- [x] The authorization route creates a one-shot, process-local provider receipt only after an allow decision. Duplicate generation IDs are rejected.
- [x] Added world-info-provider-guard.mjs: final provider dispatch re-runs server-owned host snapshot, policy and SQLite POV authorization under the shared policy lock; browser-supplied allow flags/revisions are not trusted.
- [x] The provider guard holds the exclusive policy fence until Express response finish or close, and releases exactly once on response close, request abort or pre-dispatch failure. It does not perform automatic stale-lock recovery.
- [x] The guard scans the initial provider request and the final serialized Text Completion payload / post-processed Chat Completion body for denied World Info entry content; the internal envelope is removed before provider forwarding.
- [x] The pinned host patch carries the envelope through non-streaming and streaming Text Completion and Chat Completion paths. Unsupported generation APIs abort when an authorized World Info envelope exists rather than bypassing the guard.
- [x] Added provider-guard regressions for response-finish/close lifecycle, one-shot receipt replay, denied sentinel rejection, host snapshot changes and pre-dispatch request abort.
- [x] Extended the CI workflow to syntax-check the patched Chat/Text backend files and run the provider-guard Node tests; extended static patch assertions and the patch README.
- [ ] Run the updated workflow against the exact latest branch HEAD after the final guard/abort-test edits. Earlier run 52352305624 failed at a malformed literal-newline insertion in the authorization route; corrected afterward. Run 52352744571 failed at the same insertion pattern in the extension; corrected afterward. These are recorded as failed CI runs, not passing evidence.
- [ ] Confirm the current queued/in-progress run 52352916292 and then obtain an exact-HEAD run for the final guard/abort-test commits. Do not transfer a pass from an older SHA.
- [ ] Add a real SillyTavern 1.20.1 runtime test with the actual plugin loader and a local Chat Completion and Text Completion provider; source patch application and injected unit tests do not prove live runtime behavior.
- [ ] Test patch rollback (git apply -R) and backup/restore procedure in a disposable exact-version checkout.
- [ ] Require the same absolute NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH in every separately launched Adapter process allowed to mutate POV mapping; unconfigured external processes remain outside the shared lock protocol.
- [ ] Validate that every supported external Adapter mutation path is lock-fenced; current guard only coordinates writers that use the shared filesystem lock.
- Scope: working branch and PR #3 only. No schema migration, no main modification, no merge and no production-security completion claim.


## P0 — World Info generation/provider fence hardening follow-up (28.12.2026)

- [x] Bind the authorization decision to a generation-local SillyTavern chat ID and character-avatar snapshot. The extension rechecks that snapshot after branch setup and after asynchronous book loading; a chat switch or branch change aborts authorization.
- [x] Return and store the server-owned POV UID, POV mapping revision, full policy-registry digest and per-book host revision in the authorization receipt.
- [x] Require the provider receipt's returned book set to exactly match the requested active book set; require every book to carry a valid host revision.
- [x] Revalidate those mapping, policy and host revisions under the final provider lock before dispatch.
- [x] Make the public Adapter POV mapping mutation fail closed when NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH is absent. A separately launched Adapter process can no longer silently use the unfenced public mutation path.
- [x] Harden the Node policy-registry CAS writer: capture the lock file's device/inode identity and refuse to unlink a replacement lock path; add a replacement-lock regression while preserving primary and cleanup errors.
- [x] Add regression coverage for missing Adapter lock configuration, mapping revision changes, policy-registry revision changes and final serialized Text Completion payload scanning.
- [x] Add CI rollback verification: in a disposable checkout of the exact pinned SillyTavern SHA, apply the patch, syntax-check patched files, reverse it with git apply -R, and require a clean git diff. Exact-head run 52355859038 passed this step.
- [x] Exact-head CI run 52355859038 passed on 7e2fb375440607db2ef8de941f3163ebec4a3048: Adapter + Strict Contract tests and Windows cross-process storage tests both succeeded. This run includes the updated Phase 6 fixture, provider-guard regressions, patch apply/rollback and the full backend/adapter suite. Earlier runs 52354961793, 52355172473 and 52355448404 failed while legacy Phase 6 fixtures lacked the now-required shared lock path; the actual fixture was corrected and the final run passed.
- [ ] Live SillyTavern 1.20.1 launch with the actual plugin loader and real local Chat Completion and Text Completion provider remains unverified.
- [ ] Capture actual provider-wire bodies in that live runtime. Current CI verifies the final Text Completion serialized body and post-processed Chat Completion body before forwarding, not a real network capture.
- [ ] Ensure every separate SillyTavern/Adapter process uses the exact same absolute policy-registry path. Missing path now fails closed for public Adapter mutations; a different but valid absolute path would still create a separate lock namespace.
- [ ] Design crash-safe lock recovery with verified ownership and exclusive recovery coordination. Automatic age/PID-only stale-lock reclamation remains prohibited.
- No changes to main, no merge, no schema migration. PR #3 remains the working integration boundary.


## Local acceptance and status-register consolidation — 28.12.2026

- [x] Created PLAN4.md as the active evidence register: separates DONE/recheck, PARTIAL, NOT DONE, PROTOTYPE and BLOCKED; tracks P0, P1, P2, Hybrid Memory, Narrative Style/Genre and local acceptance.
- [x] Added docs/LOCAL_ACCEPTANCE.md with one operator procedure for offline regression, live KoboldCPP and disposable SillyTavern runtime.
- [x] Added tools/run_local_acceptance.bat with timestamped console logs, separate offline/quick/live/ST modes, and configured Python interpreter selection.
- [x] Added tests/test_local_acceptance_launcher.py for mode routing, offline default, opt-in live generation, log paths and ST disposable-checkout safety; wired it into Adapter CI.
- [ ] Static launcher test and exact-HEAD CI are NOT RUN in this commit sequence; Windows CMD execution is NOT RUN.
- [ ] Live KoboldCPP and isolated SillyTavern smoke remain operator-run checks. No claim of live model, browser ACL or ST production acceptance.
- [ ] PLAN4 intentionally classifies Hybrid Memory and Style/Genre as PARTIAL/NOT DONE pending source-level end-to-end verification; docs and preset catalog do not prove runtime/UI wiring.


## Narrative Style / Genre phase 1 and Hybrid Memory source audit — 28.12.2026

- [x] Implemented bounded narrative prose guidance and generation API wiring; see docs/NARRATIVE_STYLE_CONTROLS_PHASE1.md and PLAN4.md.
- [x] Added Generate-panel style/genre/tone/intensity/dimension controls, local-device persistence, reset, and forwarding for standard, variant and continue generation.
- [x] Added focused unit/UI contract tests and CI workflow step. Exact-head CI and Windows/browser visual checks remain NOT RUN.
- [~] Style/Genre remains PARTIAL: no project/branch/scene scope synchronization, custom-profile CRUD/versioning, complete genre preset engine activation, conflict inspector, token comparison or full locale coverage.
- [x] Audited Hybrid Memory source files: RRF, fail-closed boundary, ledger/writing bridges and offline retrieval experiments exist.
- [ ] Hybrid Memory production generation integration remains NOT DONE: Runtime._build_context does not call the experimental retrieval bridges; source map, complete L1-L5 and multi-source ACL/revision gates remain open.

## Current implementation re-audit — 2027-01-01

The active exact-state register is now `PLAN4.md`. Earlier P0/P1/P2 checkboxes in this file are historical and must not override its 2027-01-01 evidence block.

The working branch advanced to `30d5915b32a1e902063f6206fa80cffeea9c7723` (141 commits ahead of the prior 2026-12-28 checkpoint, 0 behind, 275 changed paths). Newer implementation includes R1-R4p web decomposition, exporter/preset extraction, Stage 6.1/6.2 UI work (Impact Preview, Entity Registry, Synopsis/Memory Runner, author selection menu, accepted-vs-candidate statistics), and Stage 6.4/6.8 Quick Switcher/Help/KV-cache work.

Exact-HEAD CI run #8680 was not green: Windows cross-process job PASS; Adapter job FAIL because workflow metadata still asserted schema 0.2.10 while code exports 0.2.11; pinned ST 1.20.1 runtime smoke FAIL because host JS digest and Adapter Python digest used different canonical inputs. Both corrections are now recorded in PLAN4; corrected exact-HEAD CI is pending.

Important reclassification: retrieval orchestration is now invoked by Runtime.generate(), but final source materialization still needs current canonical ACL/revision/lifecycle revalidation. Module-context generation is also called by Runtime.generate(), conflicting with the explicit advisory-only/no-runtime-wiring decision in docs/MODULE_CONTEXT_INJECTION_DESIGN.md. These are not complete security/approval gates.

## P0/P1 implementation correction — 2027-01-01

The current code has moved beyond the earlier proposal-only status: scene permanent delete is implemented and covered by complete-inventory/blocker/stale-preview/idempotency/route tests; branch-local book/scene archive-restore and process-kill WAL recovery have extensive tests. Queue cancellation and late-worker-result fencing are covered across pending/retry/leased/restart scenarios. Exact-HEAD CI run #8747 passed all three jobs and all 101 Adapter steps.

Do not keep these backend tasks marked NOT DONE/BLOCKED. See the corrected evidence/status in PLAN4.md. Remaining P1 gaps are production continuous Synopsis auto-dispatch, complete cross-branch move/rollback matrix, and browser/mobile UI acceptance.

## Final CI checkpoint — 2027-01-01

Run #8747 on code SHA 8929ea611e0bbedab71b7299166908a9df96c728 passed all three jobs, including all 101 Adapter steps, pinned SillyTavern 1.20.1 native smoke and Windows cross-process/WAL/World Info lock tests. Later branch commits through ebd9f298 changed only plan/contract documentation and a test docstring, not executable behavior. The latest docs-only commits have their own push/PR CI runs queued. Playwright UI acceptance was disabled in run #8747; local Windows BAT, live KoboldCPP and user-installed ST checks remain unrun. PLAN4.md contains the complete evidence and remaining gates.

## UI plan synchronization — 2027-01-02

- [~] UI-1 SQLite/Adapter footer status implementation and independent Provider/DB request fencing are recorded in `PLANUI.md`; exact-head CI and local browser acceptance remain pending.
- [~] UI-2 first compact-layout slice committed: `12aa27f4` (two-column Inspector switcher; sticky Navigator tabs; bounded internal scrolling) and `bdd6a54f` (source regression assertions). Existing tab IDs/controllers remain unchanged; semantic grouping and visual acceptance are not complete.
- [ ] UI-3 full component connection audit, UI-4 exact-head automated/visual test gate and UI-5 local Windows/browser/SillyTavern acceptance remain open. `PLANUI.md` is the detailed UI execution ledger; no broader P0/P1/P2 items are closed by this entry.


## UI-2 compact side-panel follow-up — 2027-01-02

- [x] Extended bounded internal scrolling to dynamic Agent Reports, pipeline/role output, Candidates, Quick Idea Inbox and Export preview/statistics containers. CSS commit: `5e383803a120926605660136d682b9bc05a4b1b3`.
- [x] Added source regression assertions for those dynamic collections: `6108a892b9f6fe7f727b83a61defc7459146361b`.
- [x] Updated `PLANUI.md`: `d8560994d6ef7e51910e77054bc5443ed187ea15`.
- [ ] Semantic four-group Inspector navigation, visual/keyboard acceptance and exact-HEAD CI remain open. This CSS slice does not claim the complete UI-2 objective.

- [x] Added a source regression assertion for all five Inspector tab-to-panel and reciprocal ARIA relationships: `c7ae74e9381495b37eca352a2b705ee5109cc7d0`. This supplements the unique-ID assertion; it does not replace browser keyboard/screen-reader acceptance.

## UI-2 semantic Inspector navigation — 2027-01-02

- [x] Replace the flat five-button Inspector ribbon with four semantic groups: Scene, Materials, Checks, More.
- [x] Keep the existing Scene, Agents, Candidates, Checks and Generate tab/controller IDs and panel targets; Agents and Candidates remain selectable under Materials.
- [x] Derive group visibility and pressed state from the existing persisted `inspectorTab`; no second preference store.
- [x] Scope arrow-key tab navigation to the visible sub-tab group.
- [x] Add EN/RU/UK labels and source-level regression assertions.
- [ ] Exact-HEAD test/CI, visual keyboard and accessibility acceptance remain pending; Navigator compacting is still partial.

## UI-3 cross-feature source audit — 2027-01-02

- [x] Add source contracts for Palette → shared Inspector/Navigator selection APIs.
- [x] Verify Navigator target selection refreshes drafts/details and fences stale navigation epochs.
- [x] Verify Entity Popover ↔ Lore late-bound callback and Lore tab activation.
- [x] Verify Corkboard scene action uses shared Navigator selection before returning to Editor.
- [x] Verify Feature Registry checks declared dependencies before binding.
- [ ] Full feature-registration/required-DOM matrix, failure/disable/re-enable E2E, keyboard and visual acceptance remain open.
- Test assertion commit: `449831c9aaecf4828114058be9f7ff35213ecfb2`.

- [x] Corrected double-escaped Inspector tab/panel regex word boundaries; verified matching against representative HTML. Commit: `45437f3c5e1e9873aa6a584512b7247b7d3cdfad`.

- [x] Added source regression for all four Inspector group translations in EN/RU/UK: `be6406946be02231995613b6458c366e5e82627d`.

## UI-2 Navigator long-form section compaction — 2027-01-02

- [x] Quick Idea Inbox changed to native collapsed-by-default `details`; existing inner IDs and handlers remain mounted.
- [x] Added visible keyboard-focus styling and source regression assertions for key controls.
- [ ] Browser visual/keyboard acceptance and remaining Navigator compaction are still open. This is a partial UI slice, not UI-2 completion.

- [x] Expanded generic Feature Registry tests for safe disable/re-enable idempotence and cleanup failure reporting.
- [ ] Per-feature destroy/rebind and real DOM listener duplication audit remains open; generic registry tests do not close UI-3.

## UI-2 Export / Import Navigator compaction — 2027-01-02

- [x] Compile/Export and Import manuscript converted to collapsed-by-default native disclosure sections.
- [x] Preserve existing panel IDs and workflow control IDs; nested Export Readiness remains within Export.
- [x] Add source-level control-preservation assertions.
- [ ] Browser visual/keyboard acceptance remains pending; no claim of runtime UI acceptance.


## UI-6 Context menu expansion audit — 2027-01-02

- [x] Confirmed the current `selection-menu` is editor-only: document-level capture listener, but `openMenu()` exits for targets outside the AutumnNote editable root. Plain right-click without selection remains native; Shift+right-click opens the author menu.
- [x] Inventory of current editor actions recorded in `PLANUI.md`.
- [x] Identified two high-value extension surfaces: Navigator hierarchy nodes and Corkboard scene cards. Both already expose authoritative UI commands that a context menu must delegate to rather than reimplement.
- [x] Recorded Candidate, Lore and Quick Idea Inbox as P2 follow-up surfaces requiring an action/precondition audit before adding menu items.
- [x] Initial audit found no object context menu at that point; subsequent implementation is tracked in UI continuation below. Corkboard menu is now implemented; Navigator menu and browser acceptance remain open.


## UI-3.1 Feature Registry registration graph audit — 2027-01-02

- [x] Added static app.js registration graph assertions for duplicate names, unknown dependencies and missing explicit activation paths (`tests/test_authoring_ui_js.py`).
- [x] Added Node regression for cascade teardown failure, documenting truthful partial states when a dependent destroy() throws (`tests/test_feature_registry.mjs`).
- [x] Audited Navigator/Corkboard context-menu extension points: existing object IDs and command handlers can be reused without parallel mutation logic.
- [ ] Expanded tests and exact-HEAD CI are not yet run. Per-feature destroy/rebind matrix remains open; Corkboard menu implementation is tracked in UI-6.3.


## UI continuation — shared Move-to dialog API (2027-01-02)

- [x] Exported Navigator's existing Move-to dialog as a narrow API and injected it into Corkboard; all move safety checks remain in Navigator's existing implementation.
- [x] Corkboard scene menu now exposes Open scene and Move to… through existing APIs with stale-context validation; see UI-6.3.
- [ ] Exact-HEAD test/CI evidence and local visual acceptance are required before closing UI-6; Navigator menu and P2 action audits remain open.


## UI continuation — Corkboard scene context menu (2027-01-02)

- [x] Added Corkboard context menu actions Open scene and Move to… through existing Navigator/Corkboard APIs.
- [x] Added mouse + ContextMenu / Shift+F10 access and branch/scene revalidation before dispatch.
- [x] Added Escape/outside/scroll/blur dismissal and keyboard focus restoration on Escape.
- [x] Added theme-token CSS, narrow viewport sizing, visible focus styling and keyboard-focusable scene cards.
- [x] Added explicit menu/listener cleanup and keyboard arrow/Home/End navigation; added static assertions for these contracts.
- [x] Context menu now also dismisses on viewport resize; static assertions cover resize cleanup.
- [ ] Responsive/contrast/focus browser acceptance and exact-HEAD CI remain pending.
- [x] Navigator object menu implemented later in UI continuation; P2 Candidate/Lore/Quick Idea action audit completed. Browser acceptance remains pending.


## UI continuation — Corkboard context menu hardening (2027-01-02)

- [x] Corrected listener ownership: delegated contextmenu/keyboard handlers bind once to the board, and toolbar/surface handlers are removed on destroy/rebind.
- [x] Added viewport-resize dismissal and test assertions for listener cleanup.
- [x] Captured navigation epoch with the menu and reject actions if branch/target navigation changed while the menu was open.
- [ ] Navigator object menu, Candidate/Lore/Quick Idea action audit, real-browser responsive/contrast acceptance and exact-HEAD CI remain open.


## UI continuation — P2 action audit (2027-01-02)

- [x] Audited Canon Candidate proposal actions: approve/reject/apply retain confirmation, review reason and branch/version guards; these are not generic card actions.
- [x] Audited Lore entity cards: click opens the existing Entity Popover; Open in Lore uses the existing filter/highlight/focus route.
- [x] Audited Quick Idea Inbox: promote/archive/restore visibility is status-gated; mutation path serializes operations and checks current branch version.
- [x] No new P2 context-menu actions are warranted by current behavior. Details: PLANUI.md UI-6.4.


## UI continuation — Navigator hierarchy context menu (2027-01-02)

- [x] Added Book / Chapter / Scene context actions using existing Navigator commands, including valid Add child, audited Move to and lifecycle Archive.
- [x] Added mouse + ContextMenu / Shift+F10, keyboard navigation, dismissal and focus restoration.
- [x] Added branch/navigation epoch/object existence guards and hardened add/move prompt workflows against context changes.
- [ ] RU/UK/EN verification, browser acceptance and exact-HEAD CI remain open. See PLANUI.md UI-6.5.



## UI exact-HEAD reconciliation — 2027-01-02

- [x] The previous UI-3.1 registration-graph/test-pending note is superseded for its static contracts: current HEAD b759b10afd7a9f23d5b56a3241c497fba8f3dd12, backend CI run 53261886415 PASS across adapter-tests, Windows cross-process storage and pinned SillyTavern 1.20.1 native plugin-loader smoke.
- [x] UI-6.2 shared Move-to API, UI-6.3 Corkboard scene context menu, UI-6.4 Candidate/Lore/Quick Idea action audit and UI-6.5 Navigator hierarchy context menu are implemented and their source/Node regressions are included in the exact-HEAD backend suite.
- [~] UI-1 SQLite footer request fencing and UI-2 compact Inspector/Navigator slices are implemented; overall UI-2 remains partial because full Navigator compaction and operator visual/keyboard acceptance are open.
- [~] UI-3 remains partial: all-registration source checks and generic registry lifecycle tests exist, but the per-feature listener ownership/destroy/rebind matrix and complete UI state/error/empty interaction coverage remain open.
- [ ] Separate Playwright visual E2E workflow on this exact SHA: NOT RUN. Local Windows/browser/SillyTavern acceptance: NOT RUN. Backend CI PASS must not be presented as UI visual or operator acceptance.
- [ ] RU/UK/EN verification of the new Navigator context-menu labels and responsive/high-contrast/touch acceptance remain open.
- Source of detail: PLANUI.md section “UI reconciliation — exact HEAD 2027-01-02”. Historical entries above remain unchanged.



## Navigator context-menu localization — 2027-01-02

- [x] Added objectActions, context.open, context.stale and move.stale strings to all eight UI locales (EN/RU/UK/DE/FR/JA/KO/ZH).
- [x] Added a regression in tests/test_authoring_ui_js.py requiring all keys and non-English translations.
- [ ] Exact-HEAD CI and real browser language-switch/accessibility acceptance are pending; implementation is not yet declared verified.
- Details: PLANUI.md UI-6.6.



## UI-3.2 Feature Registry unloadability inventory — 2027-01-02

- [x] Recounted app.js: 37 feature registrations, not 35 as stated in the older consolidated snapshot.
- [x] 36 registrations declare requiredElements; selection-menu is the intentional document-level exception.
- [x] Five features expose real destroy(): help, scene-hud, writer-block-helper, selection-menu and corkboard. The other 32 remain non-unloadable; registry disable must continue to reject them.
- [~] Per-feature repeated bind/destroy/bind tests remain open for the five unloadable features. The registry's generic lifecycle tests do not establish module-level cleanup.
- Details: PLANUI.md UI-3.2.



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

## Current Hybrid Memory + SillyTavern 1.20.2 reconciliation — 2027-01-02

This block supersedes older statements above that say generation wiring is absent or final materialization still uses cached preview text. Historical entries are retained for traceability.

- [x] Opt-in retrieval orchestration is wired to Runtime.generate(); default remains off and Auto remains lexical, so model loading is never implicit.
- [x] Final materialization now rechecks branch state version and reads canonical selected Ledger/writing text under one fresh SQLite read snapshot. It rechecks Ledger lifecycle/assertion/ACL and writing Source Policy/ACL, parent lifecycle, accepted pointers and scene placement before injection.
- [x] Corrected layer semantics after source audit: L1 working scene, L2 POV-filtered events, L3 INIT/Canon, L4 ACL-approved knowledge/secret/clue/belief/rumor, L5 accepted summaries; supplementary accepted prose/notes are W5, not L5. L3 Canon and unclassified Ledger rows are excluded from the supplemental retriever.
- [x] Added regressions for L3 exclusion, L4 knowledge classification, W5 writing retrieval and sidecar layer relabeling without re-embedding. Scene-writing Source Policy revocation, accepted-pointer change, parent lifecycle and placement regressions are now added; chapter/freeform accepted-pointer and concurrent second-connection race coverage remain open.
- [x] SillyTavern 1.20.2 exact-source patch apply/reverse/syntax checks passed in the Adapter job; separate pinned 1.20.2 native-loader/provider-wire smoke passed in Actions run 53274779890 at upstream ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4. The 1.20.1 native smoke also passed in that run.
- [ ] Real browser extension generation with production Adapter/SQLite ACL and actual local KoboldCPP provider capture remain local acceptance gates.
- [ ] Exact-HEAD CI for the 2027-01-02 layer-classification correction is pending; keep Hybrid Memory PARTIAL / experimental until the new CI and remaining race/benchmark gates pass.
- [ ] Full Hybrid benchmark still requires repeated same-corpus FTS/dense/sparse/RRF runs, representative RU/UK/EN/JA/ZH cases, hard negatives/no-answer, ACL/branch/stale/secret decoys, p50/p95, memory/index/rebuild cost and zero leakage.

Decision rationale and detailed reconciliation: remaining-plan-2-3-4-consolidated.md, docs/HYBRID_RETRIEVAL_RUNBOOK.md and docs/HYBRID_NARRATIVE_MEMORY_2026-12-27.md.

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
