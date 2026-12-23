# Memory Lifecycle, Queue and Recall Roadmap — 2026-12-22

Status: architecture and implementation gates. This document does not claim the features below are implemented.

## Baseline and exact-HEAD verification

Working branch: `work/novelforge-output-contract-e1-e8`; PR #3 remains open and unmerged; base is `main`. HEAD `6e75890d81fde643947de516282d1f5e173ea223` passed:
- Adapter push run [51160164698](https://github.com/doktorravlik-svg/NarrativeWorkbench/actions/runs/51160164698): Adapter job and Windows cross-process storage job SUCCESS; full regression suite, compatibility checker and contract smoke SUCCESS.
- Adapter PR run [51160178132](https://github.com/doktorravlik-svg/NarrativeWorkbench/actions/runs/51160178132): Adapter and Windows jobs SUCCESS.
- Visual E2E run [51160177954](https://github.com/doktorravlik-svg/NarrativeWorkbench/actions/runs/51160177954): responsive UI and provider catalog/VRAM E2E SUCCESS.

These runs verify the current HEAD only. They do not close the new World Info P0 gaps or any of the lifecycle/queue/summary/sticky/recall features below.

## Shared invariants (apply to every phase)

1. SQLite Adapter remains the only canonical durable store. Do not add a second canon DB, IndexedDB authority, or an independent lore truth table.
2. Every derived/background result carries `branch_uid`, source message UID, swipe UID, revision, source content hash, captured branch state version, task kind/schema version and deterministic idempotency key.
3. Before applying any result, re-read and validate all source identities and current lifecycle state in the same `BEGIN IMMEDIATE` transaction as the write. Reject stale swipe/revision/hash, tombstoned or invalidated sources, wrong branch, and conflicting state version. A worker's successful model response is not permission to mutate Canon.
4. Preserve Draft ≠ Accepted Canon. Extraction writes validated proposals/quarantine records; only the existing explicit Proposal → Approve → Apply flow mutates Canon/INIT/Ledger.
5. Enforce POV/knowledge ACL independently at enqueue, retrieval, graph traversal and final context injection. A lore scope or a state condition must never grant character knowledge.
6. Branch fork copies only explicitly selected durable state and remaps branch-owned identities; jobs, leases, sticky activations and cache entries must never cross branches.
7. No network, provider, LLM, or expensive computation inside SQLite write transactions. Use short claims/commits and revalidate before final application.
8. All queues and caches are derived/rebuildable. No background worker may silently restore stale state after swipe/edit/delete.

## A. Memory lifecycle and background extraction

### P0 — stale-result rejection (test-first)

Add deterministic race tests for a worker that starts on source revision R/swipe S, then:
- message is swiped to S2 before worker completion;
- message is edited to revision R+1;
- source message or swipe is deleted/tombstoned;
- branch is forked or switched;
- a newer extraction for the same source wins.

In every case, completion must be rejected or quarantined and must not reactivate old Ledger/INIT/SUMMARY/scene state or overwrite a newer proposal. Assert both durable rows and `build_context()` output. Include same-branch and cross-branch collisions. Test the race by separating claim/compute/complete phases with barriers; do not use sleeps as the correctness mechanism.

Existing `on_swipe`, `on_swipe_delete`, and `on_edit` already invalidate branch-scoped projections. This is not proof that an asynchronous completion path is fenced: no durable queue contract has yet been established. P0 is therefore open until the tests exercise the eventual worker completion API.

### P1 — durable SQLite outbox

Use a single branch-scoped outbox table, not a separate queue database. Proposed fields:
- `task_uid` primary key; `idempotency_key` unique;
- `task_type`, `schema_version`, `status` (`pending`, `leased`, `retry_wait`, `completed`, `cancelled`, `quarantined`);
- source branch/message/swipe/revision/hash/state_version and optional target identity;
- bounded JSON payload and result envelope, provider/model metadata, attempts/max_attempts;
- `available_at`, lease owner/token/expiry, created/updated/completed timestamps, last error code (sanitized).

Claim atomically in a short `BEGIN IMMEDIATE`: select due pending/retry task or expired lease, set fresh lease token and expiry, increment attempts only on actual claim. Complete with compare-and-set on task UID + lease token + status. A worker with an expired/replaced lease cannot complete. Use deterministic idempotency key over task type + branch + source identity/revision/swipe/hash + extraction profile/version; duplicate enqueue returns existing task. Retry only classified transient errors with bounded exponential backoff/jitter and max attempts; permanent schema/validation/ACL errors go to quarantine. Cancel stale tasks in lifecycle transactions where possible, but completion-time source revalidation remains mandatory. Keep provider calls outside transactions. Add crash/restart, lease-expiry, duplicate-enqueue, two-worker, retry, cancellation, quarantine and stale-source tests on Linux and Windows.

Do not implement the table until task identity, payload schema, retention and migration/version policy are agreed. No arbitrary serialized executable payloads.

## B. Summary layers

### P2 — One-line + Detailed

Keep summary as derived, versioned projections over accepted text/events, not canon. Model two granularities: `one_line` (short navigation/recall cue) and `detailed` (bounded narrative continuity summary). Each summary records branch, target/span, source accepted draft UID and content hash, source event range/version, generator/profile/schema version, provenance and freshness state.

Hierarchy: scene → chapter → book → project. Parent summaries may consume only fresh child summaries and their accepted-source references. A stale/missing child marks ancestors stale; it must not be silently treated as current. Editing/swiping/deleting invalidates only affected source spans and descendants. Fork copies summaries only when their source references are valid in the fork snapshot; otherwise rebuild lazily. Recovery is deterministic from accepted drafts + active events; summary text is never used as authority to overwrite Canon. UI should expose stale/queued/ready/failed and provide explicit regenerate.

### P2 implementation contract review — 2026-12-23

The 0.1.25 baseline now has `memory_summaries` + `memory_summary_lineage`, validated read/write APIs, and Novel Writing Context Builder injection. Exact-HEAD CI verified the read path; automatic generation is still not implemented.

The existing `memory_outbox` is deliberately narrower than a general work queue: its schema CHECK currently permits only `extract_proposals_from_candidate`; `source_message_uid`, swipe/revision/hash are mandatory; the task target includes `freeform`; completion always validates an extraction result and creates Canon Proposals; and `memory_inference.py` only dispatches Candidate extraction. Simply enqueueing a Summary task through these APIs would either violate the schema or incorrectly route summary text into Proposal creation. Do not work around this by writing summaries directly from the model process.

**Required next implementation slice (one canonical SQLite outbox, no second queue):**

1. Add migration 0.1.26 that safely rebuilds/extends `memory_outbox` to support two explicit task kinds: existing `extract_proposals_from_candidate` and `generate_summary_projection`. Preserve all existing rows, indexes, triggers, leases, replay lineage and immutable task identity. Existing extraction rows must retain their current semantics and remain readable/claimable after migration.
2. Define a Summary task identity around branch + target type/UID + accepted draft UID + accepted content hash + summary kind + prompt/profile version + pinned provider identity. The source is the current accepted scene/chapter draft, not necessarily a SillyTavern message. Message/swipe/revision provenance is optional for this task kind and must be validated when present; accepted-draft pointer/status/hash and branch state version are always mandatory.
3. Enqueue in a short transaction after validating the current accepted pointer. Enqueue `one_line` and `detailed` as distinct idempotent tasks; duplicate calls return the existing task. No model/provider call inside the transaction.
4. Generalize the worker envelope and inference dispatcher by task type. Keep the current Candidate extraction result contract unchanged. Summary inference returns a strict object with exactly `summary_kind`, `summary_text`, `source_draft_uid`, and `source_content_hash`; validate UTF-8 byte/character bounds, expected kind, source identity and provider pin before persistence.
5. Add a separate atomic completion branch for Summary tasks. Under `BEGIN IMMEDIATE`, compare task UID + lease token + status, re-read current accepted draft pointer/status/hash, verify branch/source version and task payload hash, then call the same validated projection persistence path and mark the task completed in that transaction. A stale or mismatched result is cancelled/quarantined and never written as ready.
6. Lifecycle transitions must cancel affected pending/retry/leased Summary tasks in the same transaction where feasible; completion-time revalidation remains authoritative. A branch version change may conservatively cancel work; do not let a task from a prior accepted draft become current after edit/swipe/delete/fork.
7. Keep recursive chapter promotion separate: first ship scene/chapter projections over their own accepted drafts. Only after stable child-source lineage and invalidation tests should chapter summaries be generated from child scene projections. A chapter summary must record exact child summary IDs/hashes and become stale when any consumed child changes.
8. UI status is derived from the outbox/projection rows (pending/leased/retry_wait/ready/stale/failed/quarantined); generation remains non-blocking. Add explicit regenerate/cancel/retry controls only after worker lifecycle is stable.

**Mandatory tests before calling P2 complete:** migration preservation from 0.1.25; mixed extraction + summary task claims; same-key idempotency; two workers/lease rotation; provider pin mismatch; malformed/oversized summary quarantine; accepted pointer replaced during inference; swipe/edit/delete and branch fork races; atomic summary+task completion; retry/replay/retention; lineage invalidation; limited-POV L4 summary suppression; Linux and Windows CI. Existing extraction proposal tests must remain green without semantic changes.

No new implementation is claimed by this contract note. It intentionally prevents coupling summary projections to the Candidate→Proposal extraction path or introducing a parallel queue/database.

## C. World Info and lore activation

### P0 — finish existing World Info tests

Current L6 resolver supports disable, constant, primary keyword match, scanDepth, selective secondary-key logic and order sorting during candidate iteration. Unsupported probability/sticky/cooldown/delay/recursion are round-tripped but not executed. Complete tests for:
- branch-specific project metadata (same UID/content collision across branches);
- POV/secret isolation (World Info cannot bypass Ledger ACL or make hidden summaries visible);
- final emitted order (not just candidate iteration order);
- scanDepth 0, 1, global fallback, per-entry override, malformed/bool/negative/oversized values;
- resolver exception and invalid/missing resolver fail-closed behavior;
- token budget / global context budget, including deterministic dropping and no NEVER_DROP/ACL regression.

Audit note: `tokenBudget` is preserved by the mapper but current `build_context()` uses the global context budget; a separate World Info token-budget contract is not yet proven. The final `kept.sort()` must also be tested for preserving authored `order`, since sorting candidates alone does not establish final prompt order. Do not claim full SillyTavern runtime parity.

### P1 — state condition evaluator and dry-run (no DB migration)

Implement as a pure module first. Versioned JSON AST only; allowlisted typed paths resolved from one immutable branch-scoped state snapshot. Operators: `eq`, `ne`, `in`, `not_in`, numeric `gt/gte/lt/lte`, and bounded `and/or/not`. Reject unknown path/operator, excessive depth/node count, invalid type coercion and malformed input; no Python eval, JS, SQL fragments, arbitrary functions or model-authored code. Missing path is an explicit false/unknown result (never implicit truth). Conditions are activation filters only and never change ACL.

Dry-run calls the same pure resolver path as Context Builder, but performs no writes, no queue enqueue and no activation mutation. Report matched/skipped entries with deterministic reason codes, unsupported ST flags, invalid conditions, branch/POV filtering, graph expansion cap and estimated token cost. Add property/boundary tests and compare dry-run output with actual context selection.

### P3 — sticky lorebook

Implement only after lifecycle identity is stable. Store branch-scoped activation records as derived state keyed by branch + lorebook revision + entry UID + activating turn/message identity. Remaining K is decremented only by a defined accepted turn transition, not by retries, preview, generation failure or arbitrary event sequence. Swipe/edit/delete invalidates activations derived from the affected turn; branch fork follows an explicit copy/reset policy. Recheck entry revision and POV ACL on every injection. Define K=0, duplicate activation, reactivation and turn identity before schema work. Existing ST `sticky` metadata is preserved but currently not executed.

## D. Controlled Recall

### P4 / optional typed lookup and bounded graph recall

Start with existing FTS5 `fts_narrative` and current Adapter search/ACL, not a second index. Define read-only typed APIs (`list_lore`, `lookup_lore`) with allowlisted IDs, labels, tags and short summaries; full content is fetched only after branch + POV ACL recheck. Add source refs, deterministic ranking, hard result/fanout/depth/token budgets and audit reason codes. Graph recall should reuse `ledger.links` only after confirming its direction/type/provenance/branch semantics; otherwise add a projection, never a second truth source. Default graph depth 1, hard maximum 2, bounded fanout, ACL at every hop, cycle detection and deterministic provider fallback when tool calling is unavailable. No model SQL or unbounded traversal.

## Implementation order and exit gates

1. Finish World Info P0 tests and add lifecycle stale-worker P0 tests before any new queue schema.
2. Specify source/turn identity and task envelope; implement outbox only after race tests define the acceptance boundary.
3. Prototype pure State Condition Evaluator + dry-run without migration.
4. Integrate extraction proposals with the outbox and existing Canon Proposal review.
5. Add One-line/Detailed summary projections and invalidation/rebuild tests.
6. Add Sticky Lorebook after accepted-turn identity and branch/swipe semantics are proven.
7. Add typed lookup and graph recall last, reusing FTS5, Ledger links and ACL.

Do not bundle all phases into one migration. Each phase requires focused unit/integration tests, migration tests where applicable, full regression, compatibility checker and exact-HEAD Adapter + Visual E2E evidence.

## World Info P0 implementation status update — 2026-12-22

Implemented a narrow runtime slice in `novelforge_adapter/context.py`:
- final Context Pack sorting now retains authored World Info `order` within L6 (previously candidate iteration order could be lost by final stable sorting);
- book-level `tokenBudget` now independently caps cumulative World Info injection, while the global context budget remains an additional outer cap;
- cap rejections are reported with reason `world_info_budget_dropped`.

Added tests in `tests/test_phase6_worldinfo.py` for branch-scoped project metadata, final emitted order, scanDepth=0 with per-entry override, resolver exception fail-closed behavior, independent book token budget, and malformed/bool/negative/oversized per-entry scanDepth boundaries. The earlier runtime/test HEAD `e0ba662c8683be30d846e6467f9ee4fa1eeefbb1` passed Adapter Push run `51163660195` (Linux full regression + Windows cross-process storage), Adapter PR run `51163672442`, and Visual E2E run `51163672391`. A further edge-case test was added at HEAD `7c79fd63dd5bea109172675477f87bb60d22df1d`; its exact-HEAD CI has not yet appeared, so that newest test is pending verification. No schema migration. Remaining P0 includes a direct POV/secret isolation regression, missing/invalid resolver variants, and global-budget interaction with NEVER_DROP/ACL.
## State Condition Evaluator prototype status — 2026-12-22

Added `novelforge_adapter/state_conditions.py` and `tests/test_state_conditions.py`. The pure v1 evaluator supports allowlisted exact paths, typed `eq/ne/in/not_in/gt/gte/lt/lte`, bounded `and/or/not`, strict type behavior, and explicit validation errors for unknown paths/operators, malformed ASTs and depth/node-limit violations. Missing paths evaluate false, including under negative operators. The evaluator has no DB/provider/runtime side effects and is not yet wired into World Info. ACL remains a separate mandatory caller responsibility. No schema migration. Exact-HEAD CI is pending.

## World Info P0 follow-up — ACL, resolver and budget tests

At branch HEAD `fa9594333ae8d0cdac458e8ff1e64512b167da07`:
- Resolver output is validated before activation. Missing resolver, thrown resolver, non-object return, missing/non-list entries and non-dict entry items fail closed or are ignored.
- A direct L4 ACL regression places a keyword only in a secret whose `known_by` contains Bob; building Alice's context neither injects that secret nor activates the matching World Info entry.
- A mixed-budget regression verifies `NEVER_DROP` promise/secret facts for Alice survive a tiny global budget, Bob-only secret remains ACL-filtered, and low-priority World Info is budget-dropped.
- These changes are committed; exact-HEAD CI is not yet available. No pass is claimed.

The remaining dry-run design gate is to extract a pure activation/selection function from `ContextMixin.build_context()` and call that same function from dry-run. The State Condition Evaluator remains isolated and must not be connected directly to World Info in this step. No schema migration.

Lifecycle P0 remains test-first. Existing swipe/edit/delete lifecycle handlers invalidate old projections, but there is no durable worker completion/apply API yet. Do not claim stale asynchronous output is fenced until a completion path exists and revalidates branch, message, swipe, revision, hash, lifecycle and captured state version inside the same write transaction.

## 2026-12-22 — Shared World Info activation / dry-run and stale completion regressions

- Implemented pure `novelforge_adapter/world_info.py`: `evaluate_world_info_activation` owns matching, selective logic, scanDepth and deterministic order; `select_world_info_entries` is the production selection API; `dry_run_world_info` reports the same decisions. No DB, provider, network or state-condition dependency.
- `ContextMixin.build_context()` now uses the shared selector. Scan text is assembled only from the current scene and already POV-filtered events. This keeps ACL enforcement outside the activation evaluator and before scan text is supplied.
- Tests cover selector/dry-run parity, ordering, constant/keyword/disabled/no-match reasons, malformed book input, immutability and Context Builder parity.
- Added delayed completion tests for swipe/edit/delete. They capture the pre-change branch version, execute the lifecycle transition, then attempt a late `orchestrate()` write with the old version. The transaction rejects it with `VersionConflict`; prior projections stay inactive, invalidated or tombstoned.
- **Boundary:** the delayed-result tests prove the existing transactional version gate, not a persistent background queue. Before a durable outbox exists, the queue worker's final apply contract must revalidate branch UID, message UID, current swipe UID, revision, content hash, lifecycle state and branch state version in the same write transaction. A worker's prior read or lease is not authorization to apply.
- No schema migration. `state_conditions.py` remains isolated. Dry-run is currently an internal pure Python API, not an HTTP/UI endpoint; any later endpoint must enforce caller/POV authorization and accept only authorized scan inputs.
- Exact-HEAD Adapter Linux/Windows and Visual E2E CI pending.

ACL regression was strengthened to include an off-screen Bob-only Event containing the Lorebook keyword plus the Bob-only L4 secret. The Event must be removed by POV filtering before World Info scan text is built; the shared selector must not activate Alice's lore entry.

### Exact-HEAD validation status — d85b703b1d27f92fba96ebe5f8a5d196b334cda7

- Adapter Push run `51175152037`: in progress at documentation close-out.
- Adapter PR run `51175162234`: in progress.
- Visual E2E run `51175162231`: in progress.
- These runs include the shared World Info selector/dry-run and the swipe/edit/delete delayed-result regression tests. Do not mark them passed until all three exact-HEAD workflows conclude successfully.
- PR #3 remains open/unmerged; `main` untouched.


## 2026-12-22 — P0 transactional source-identity fence follow-up

- `orchestrate()` now reads `branch_uid`, `current_revision` and `current_swipe_uid` after acquiring its write transaction. It rejects replay of a previously persisted swipe when another swipe is current, a non-active existing source revision, and a tombstoned current revision when the message has been deleted. A first-seen swipe is still accepted as a new candidate, preserving the existing multi-swipe ingestion contract. This closes the case where a caller could otherwise supply a fresh branch version and reactivate an old swipe or deleted source.
- Added regressions that deliberately obtain a fresh branch version after swipe/delete and then attempt to apply the old source identity. Both must raise `VersionConflict` and leave the previous event projection and message lifecycle unchanged.
- Earlier stale captured-version tests after swipe/edit/delete remain in place.
- Commits: `0d9588f057d8f0c7aa2e26c7a9a9c5d6aced08d3` and `84a20ab6a3c21996757c7f95e31f27a64ce021df`.
- Exact-HEAD CI for the new commit is pending; do not mark this pass verified until Adapter Linux/full regression, Windows storage and Visual E2E conclude.
- This is a guard on the current synchronous `orchestrate()` apply path. There is still no durable outbox or independent worker completion API. A future worker must preserve its immutable captured branch/message/swipe/revision/hash/state-version envelope and must not refresh the captured version immediately before apply. Queue lease/idempotency and task-result hash checks remain P1 work.
- No schema migration.


### Compatibility refinement — first-seen swipe candidates

A follow-up review found that rejecting every incoming swipe that differs from `messages.current_swipe_uid` would break the existing multi-swipe ingestion contract: a new, previously unseen swipe can be persisted as a candidate before the host's explicit selection transition. The guard was narrowed to reject only replay of a **previously persisted** swipe when another swipe is current; first-seen candidates remain ingestible. The existing `test_identical_fact_across_swipes_survives_switch` covers this compatibility path. Commit: `5b91d6d1087161e8d4cef15c449f38294d4d7e44`. Exact-HEAD CI is pending.


### P0 lifecycle transaction revalidation — edit revision race

- `on_edit()` now re-reads `current_revision` after `BEGIN IMMEDIATE` and enforces monotonicity while holding the write transaction. A late edit cannot move revision 3 back to revision 2 after a competing connection commits first.
- `on_swipe_delete()` now reads the current revision inside its write transaction before selecting the replacement swipe's content hash; it no longer relies on a pre-lock revision snapshot.
- Added a deterministic independent-connection regression: an interleaved competing edit advances the message to revision 3 after the first connection's preflight read; the delayed revision-2 edit must raise `VersionConflict` and leave revision 3/state version intact.
- Commits: `817a20f0432813c174e4ec7d3a0f17b1d0afa5e3`, `d925cd86ab6cec54185455034e2e79c3985ece3a`.
- Exact-HEAD CI pending; no pass claimed. No schema migration.


## 2026-12-22 — P0 lifecycle tombstone race follow-up (verified)

- `on_swipe()` now re-reads the message's current revision under the write transaction and rejects the transition if that revision is tombstoned.
- `on_swipe_delete()` performs the same in-transaction tombstone check, rejects identical deleted/active swipe IDs, and retains the existing branch-local projection updates.
- `on_edit()` re-checks current revision under `BEGIN IMMEDIATE`; if a concurrent delete has already tombstoned the current revision, the late edit callback is ignored as a no-op. It does not advance revision/state version or revive projections. This is necessary because the established Branch Manager regression exercises `delete → edit` callback order.
- Added independent-connection interleaving tests for delete racing with swipe, swipe-delete and edit; retained the monotonic edit revision race and delayed worker-result tests. The first CI run caught the host callback compatibility case; the no-op refinement fixed it.
- Exact code/test HEAD `4f8ec5562eabe6cd29ca902a02c8556961d20b83` passed:
  - Adapter Push `51180467530` — SUCCESS (including source provenance, branch snapshot isolation, full regression, compatibility checker, contract smoke).
  - Adapter PR `51180475375` — SUCCESS (same gates).
  - Visual E2E `51180475389` — SUCCESS (responsive UI visual regression and provider catalog/VRAM E2E).
  - Windows cross-process storage passed in both Adapter workflows.
- Commits: `3c01020b701077a94f76eac348d13cccac05f2a1`, `7d95f0eea59d14f5ba32b7bf8a655f95e823b550`, `deaf7de004bf363e6565edf2a1948b32634e0b32`, `4f8ec5562eabe6cd29ca902a02c8556961d20b83`.
- No DB migration. This closes the current synchronous P0 lifecycle fence slice, not the future async queue. P1 still needs durable outbox, immutable task envelope, leases, retries, cancellation, idempotency and quarantine. PR #3 remains open/unmerged; `main` untouched.


## P1 Durable Memory Queue contract proposal (design only)

Added `docs/DURABLE_MEMORY_QUEUE_CONTRACT_PROPOSAL_2026-12-22.md` as the pre-migration contract. It specifies:
- immutable branch/message/swipe/revision/hash/captured-state-version identity and deterministic idempotency;
- one SQLite outbox table, versioned bounded JSON payloads and no second durable store;
- pending/leased/retry_wait/completed/cancelled/quarantined state machine;
- short claim/complete transactions, lease-token CAS, expired-lease rejection and no provider work under write locks;
- completion-time source revalidation, lifecycle cancellation and branch-fork isolation;
- Proposal-only output, retry/quarantine policy, retention candidates, additive 0.1.23 migration plan and acceptance test matrix.

This is documentation only. Schema remains 0.1.22; no table, migration or worker is implemented. Product decisions remain open for task types, input/result caps, retention, lease/heartbeat/timeouts, Proposal creation transaction boundary, source-message FK/delete behavior and manual replay UX. The suggested retry and retention values are unapproved defaults. Do not begin migration until these decisions are confirmed.


## 2026-12-23 — P1 queue implementation-readiness findings

The pre-migration audit confirmed that message deletion is a lifecycle tombstone, not a physical row deletion; current message/revision references do not cascade. No branch-delete API was found in Branch Manager. The outbox should therefore use explicit RESTRICT references and retain its audit rows. Existing Canon Proposal creation requires an immutable Candidate draft and owns a transaction/version bump, so the first extraction task should be Candidate-scoped. Atomic Proposal creation plus task completion needs a transaction-aware Proposal helper; otherwise a result-ready/promotion state is required. Recommended limits, lease/retry/retention defaults and the Proposal boundary are recorded in the queue contract proposal, but remain unapproved. Schema stays 0.1.22; no migration or worker is implemented pending owner approval.

## 2026-12-23 — P1 queue runtime slice

The additive 0.1.23 outbox now has a provider-neutral service: immutable Candidate snapshot enqueue, deterministic idempotency, source/version revalidation, transactional claim, bounded lease/heartbeat with a non-extendable 15-minute deadline, deterministic retries, quarantine, stale-source cancellation, and retention. Completion atomically creates pending Canon Proposals and marks the task completed. It never writes accepted Canon directly and performs no provider/network work while holding SQLite transactions. The service does not start a worker or scheduler. Exact-HEAD CI remains the gate; host worker integration and eager lifecycle cancellation are separate next steps.

Quarantine replay now creates a new linked task generation with a new idempotency key and actor provenance; it refuses stale sources and does not reset the original quarantine row. Retention preserves replay lineage.


Swipe switch, swipe delete, edit and delete now eagerly cancel matching pending/retry/leased queue tasks in the same lifecycle transaction that advances the branch version. Worker heartbeat and completion still revalidate source identity independently.

Terminal queue rows are now immutable under UPDATE, lease and terminal-state fields are checked by SQLite, and replay parent/actor lineage is constrained. Retention deletes eligible terminal rows only.


## 2026-12-23 — P1 queue 0.1.23 exact-HEAD validation

At `d2241019363f6d4bcc7d46a3cff9cb60ef140fd1`, Adapter Push `51188618205`, Adapter PR `51188626612` and Visual E2E `51188626672` all passed. Full regression, compatibility, contract smoke and Windows cross-process tests passed. P1 durable outbox schema and queue service are verified. Provider worker/scheduler integration remains intentionally separate; no provider call is made by Adapter queue transactions.


The local SillyTavern JSONL worker now exposes queue enqueue/claim/heartbeat/retry/quarantine/complete/cancel/replay operations, with an integration regression. This is only the control bridge; no provider polling loop or scheduler is enabled.


## 2026-12-23 — P1 SillyTavern Memory Queue Runner (first host integration)

The previous “design only / no worker” paragraphs above are historical checkpoints and are superseded by the 0.1.23 outbox, queue service, JSONL bridge and runner implementation.

- The ST server plugin now starts a serial background poller (`memory-runner.mjs`) that claims work through the existing persistent JSONL Adapter worker.
- Provider inference runs in a separate Python subprocess using the shared NovelForge provider factory/client. It does not open SQLite; the Adapter worker remains free to service 30-second lease heartbeats and lifecycle operations.
- The runner sends completion, retry or quarantine through the existing queue API. Lease loss kills the child and discards its output. SIGTERM/SIGINT is forwarded to the shared client cancellation API; KoboldCPP's client performs its request-scoped `/api/extra/abort` attempt.
- Model output is bounded, parsed as a JSON record array and then validated again by the Adapter. Successful completion atomically creates pending Canon Proposals; it never applies accepted Canon.
- Provider-neutral behavior is implemented via the existing provider factory (KoboldCPP or configured OpenAI-compatible provider). The provider config path is `NOVELFORGE_PROVIDERS_PATH`; copied plugin installations must set `NOVELFORGE_REPO_ROOT`.
- Exact code/test HEAD `e642ddeb43163e0a066ea3a8230898067aa1c04e`: Adapter Push `51192106662` SUCCESS; Adapter PR `51192116195` SUCCESS (including Windows cross-process storage); Visual E2E `51192116157` SUCCESS. New Python fake-provider and Node runner lifecycle tests both passed.
- Remaining gates: pin provider/model/config fingerprint to each task so retries cannot silently switch models; operator enable/disable/status controls; live Windows + SillyTavern 1.19.1 + KoboldCPP 1.126 / LM Studio testing. The runner is serial and should not yet be described as production-verified.
- PR #3 remains open/unmerged; `main` untouched.
