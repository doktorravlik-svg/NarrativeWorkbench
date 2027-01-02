# Durable Memory Queue — Contract Proposal (2026-12-22)

Status: implemented contract; see the implementation and verification notes appended below. The original proposal sections are retained as the design rationale; their statements that no implementation exists are historical, not current status.

## 1. Scope and non-goals

The first queue slice is a durable SQLite outbox for asynchronous extraction that produces **Canon Proposals**, not accepted Canon. It must use the existing Adapter database as its only durable store and the existing Proposal Manager / Change Gate for approval and application.

In scope:
- crash-safe enqueue, claim, retry and completion;
- branch/source identity fencing and lifecycle cancellation;
- lease fencing across multiple workers/processes;
- deterministic idempotency;
- strict, versioned JSON input/result envelopes;
- quarantine for permanent invalid results and unsupported schemas;
- bounded retention and recovery diagnostics.

Out of scope for the first slice:
- a second queue database, IndexedDB authority, independent Lorebook store;
- direct writes to accepted Events, Ledger, INIT, scene state or summaries from a worker;
- provider/LLM calls inside SQLite write transactions;
- arbitrary executable payloads, model-authored code, unbounded graph jobs;
- summary refresh, Sticky Lorebook, graph recall and generalized workflow orchestration.

## 2. Source identity envelope

Every task must persist this immutable source envelope:

| Field | Meaning |
|---|---|
| branch_uid | Owning branch; never inferred from a worker's current selection |
| source_message_uid | Originating host message |
| source_swipe_uid | Exact source swipe; normalize host null to the established __default__ sentinel |
| source_revision | Positive source revision |
| source_content_hash | SHA-256 of the exact immutable input snapshot used for extraction |
| source_state_version | Branch version captured when enqueued; never refreshed by the worker |
| task_type | Allowlisted operation, initially extract_proposals |
| task_schema_version | Version of the persisted task/input envelope |
| result_schema_version | Expected output schema version |
| profile_id, profile_version | Extraction profile identity and immutable version |

The task also stores a bounded input snapshot sufficient to resume after process restart. The snapshot is not Canon and is not a second source of truth; it is a derived, TTL-bounded work input. It contains only the source text/data required by the task and the versioned extraction configuration, not unrelated chat history. Enqueue must reject inputs over the configured byte limit rather than silently truncate them.

The worker must never replace the captured source_state_version, source hash or source identities with values read later. A fresh read is used only to compare against the captured envelope during completion.

## 3. Idempotency and task identity

- task_uid: random opaque UUID generated once at enqueue.
- idempotency_key: SHA-256 over canonical JSON containing task_type, branch_uid, source_message_uid, source_swipe_uid, source_revision, source_content_hash, profile_id, profile_version, task_schema_version and result_schema_version.
- source_state_version is stored and validated, but excluded from the idempotency key. An unrelated branch write must not create duplicate extraction work for the same immutable source.
- A unique constraint on idempotency_key makes duplicate enqueue return the existing task. It must not reset attempts, lease, terminal status or result.
- A profile/schema change creates a different key. A manual replay of a quarantined task creates a new task with an explicit retry_generation and retry_of_task_uid; the original quarantined row remains immutable/auditable.

## 4. Proposed single-table shape

One table, tentatively memory_outbox, plus narrow indexes. No attempt-history table in v1; the row retains current status, attempt count, last sanitized error and final result envelope.

Required columns:
- identity: task_uid PK, idempotency_key UNIQUE, task_type, task_schema_version, result_schema_version;
- provenance: all source envelope fields in §2;
- profile: profile_id, profile_version;
- payloads: bounded input_payload_json, nullable validated result_payload_json;
- state: status, attempts, max_attempts, available_at;
- lease: nullable lease_owner, lease_token, lease_expires_at;
- diagnostics: nullable last_error_code, nullable bounded last_error_detail;
- audit times: created_at, updated_at, nullable completed_at, nullable cancelled_at, nullable purge_after;
- optional retry provenance: nullable retry_of_task_uid, retry_generation.

Constraints:
- status is one of pending, leased, retry_wait, completed, cancelled, quarantined;
- attempts are non-negative; max attempts is positive; schema versions and source revision are positive;
- a leased row must have owner, token and expiry; non-leased rows must have those fields cleared;
- completed rows require a validated result and completed_at;
- cancelled rows require cancelled_at;
- result payload and input payload are bounded by application-level byte limits before SQL writes;
- foreign keys bind the task to its owning branch and source message where compatible with existing delete semantics. Do not use cascading deletes: source deletion must cancel/tombstone work explicitly and retain audit state until retention expiry.

Indexes:
- (status, available_at, created_at) for due work;
- (status, lease_expires_at) for expired leases;
- (branch_uid, source_message_uid, source_swipe_uid, source_revision) for lifecycle cancellation/source checks;
- unique idempotency_key.

Exact DDL and FK actions are a migration-stage deliverable after this proposal is accepted and checked against existing branch/message deletion semantics.

## 5. State machine

Allowed transitions:

| From | To | Trigger |
|---|---|---|
| pending | leased | successful atomic claim |
| retry_wait | leased | due retry claim |
| leased | leased | expired lease reclaimed with a new token |
| leased | completed | valid result + current source identity revalidated |
| leased | retry_wait | classified transient failure and attempts remain |
| leased | quarantined | permanent failure, invalid schema, ACL violation, unsupported result |
| pending / retry_wait / leased | cancelled | lifecycle source invalidated, deleted or superseded |
| quarantined | — | terminal; explicit replay creates a new linked task |
| completed / cancelled | — | terminal |

A worker may complete only when all compare-and-set predicates still hold: task_uid, status='leased', exact lease_token, and lease_expires_at > now. An expired worker is rejected even if no other worker has reclaimed the row yet. Reclaiming a lease rotates the token; the old worker can never complete.

## 6. Claim, compute, complete

### Claim (short write transaction)
1. BEGIN IMMEDIATE.
2. Select one due pending / retry_wait task or one expired leased task, in deterministic order (available_at, created_at, task_uid).
3. Generate a cryptographically random lease token; set owner, token, expiry, status leased, increment attempts.
4. Commit and return the immutable envelope plus lease token.

No provider/network/model call occurs inside this transaction.

### Compute (outside transaction)
- Validate task schema and supported profile version before calling the provider.
- Use only the bounded task input snapshot.
- Validate output against the declared result schema, ACL constraints and size/depth limits before completion.
- Do not write accepted Canon or alter source lifecycle.

### Complete (short write transaction)
1. BEGIN IMMEDIATE.
2. Compare-and-set the live lease using task UID + lease token + unexpired lease.
3. Re-read branch/message/current swipe/current revision/current source hash/current lifecycle and branch state version.
4. Require exact equality with the immutable captured envelope. A mismatch transitions the task to cancelled (or a typed stale-source quarantine if the row itself is inconsistent); no result is applied.
5. Persist the validated result envelope and transition to completed. If Proposal creation is performed here, it must use the existing Canon Proposal tables and remain a Draft/Proposal; approval and apply stay explicit and separate.
6. Commit.

Any source mismatch, ACL failure or invalid result must leave accepted Canon and derived context unchanged.

## 7. Retry and quarantine policy

- Retry only classified transient failures (network timeout, provider 429/5xx, recoverable worker interruption).
- Proposed initial max_attempts: 5.
- Proposed backoff: exponential from 5 seconds, capped at 15 minutes, with bounded deterministic jitter derived from task_uid.
- Permanent failures (invalid JSON/schema, unsupported task/result schema, malformed identity, ACL violation, oversized output) go directly to quarantined.
- Source lifecycle mismatch is cancelled, not retried.
- Store a stable sanitized error code and bounded safe detail; never store API keys, credentials, full stack traces or raw provider headers.
- Process restart recovery is lease expiry + normal claim; no in-memory queue is authoritative.

The attempt/backoff numbers are proposed defaults, not frozen product behavior.

## 8. Lifecycle integration and branch isolation

Inside the same lifecycle transaction that handles swipe/edit/delete:
- cancel matching pending and retry_wait tasks whose source swipe/revision is no longer current;
- cancel matching leased tasks and clear their lease fields, so completion CAS fails;
- retain the task row and audit metadata until retention expiry.

Completion-time revalidation remains mandatory even if eager cancellation succeeds. A fork never copies tasks, leases, task results or cache rows. A child branch may enqueue its own task only after its own source message identity exists in that branch.

The synchronous lifecycle guards currently verified in lifecycle.py and orchestration.py are the baseline; they do not substitute for the future worker completion fence.

## 9. Retention proposal

Proposed defaults for review:
- completed: retain 30 days;
- cancelled: retain 7 days;
- quarantined: retain 90 days, with manual export/review before purge;
- active pending/leased/retry_wait: never purge automatically;
- purge only bounded task input/result payloads and task rows after purge_after; never purge accepted Canon or Proposal audit records.

Retention must be configurable at project/runtime level with a safe global ceiling. If payload data is purged earlier than task metadata, retain identity hashes, terminal status and error code for idempotency/audit. A later enqueue with the same idempotency key must not silently duplicate work while the tombstone metadata remains.

These retention periods require product-owner confirmation before implementation.

## 10. Migration and compatibility policy

- Current Adapter schema is 0.1.22. If approved, the outbox is an additive migration to 0.1.23: one table and indexes only.
- Add _mig_0123 to the ordered migration chain; update the fresh-install SQL and structural verifier in the same change.
- Migration remains inside the existing all-steps transaction; schema version advances only after successful DDL + _verify_structure().
- No destructive table rewrite, no backfill of historical chat into tasks, no migration-time provider call.
- Test fresh install, 0.1.22 → 0.1.23 upgrade, idempotent re-open, failed-migration rollback, foreign-key integrity, old DB preservation and backup/restore.
- Workers must declare supported task/result schema versions. Unknown versions quarantine safely; do not guess/auto-upgrade payloads.
- Rollback means restore a verified backup made before migration; do not implement destructive downgrade SQL.

## 11. Required acceptance tests before enabling workers

1. duplicate enqueue from two connections returns one task and does not reset terminal/lease state;
2. two workers cannot own the same live lease;
3. expired lease is reclaimable with a rotated token; old worker completion fails;
4. lease expires during provider compute; late completion fails;
5. process crash after claim recovers after expiry;
6. transient retry/backoff/max attempts; permanent failure quarantine;
7. lifecycle swipe/edit/delete cancels matching tasks transactionally;
8. late result after swipe/edit/delete is rejected even with a freshly read branch version;
9. source hash mismatch, revision mismatch, wrong branch, missing source and ACL violation cannot create proposals;
10. proposal creation never mutates accepted Canon; only explicit approval/apply does;
11. branch fork has no copied jobs/leases/results;
12. deterministic behavior across independent SQLite connections on Linux and Windows;
13. input/result size, JSON depth, unknown fields and schema-version boundaries are enforced;
14. retention cleanup never purges active work or canonical/proposal audit data.

## 12. Decision gates still open

Before migration, confirm:
- whether initial worker type is only extract_proposals or includes another operation;
- maximum input/result byte sizes and JSON nesting limits;
- retention periods and whether quarantine payloads may contain novel text for 90 days;
- lease duration, heartbeat policy and maximum compute timeout;
- whether Proposal creation happens in completion transaction or in a separate idempotent promotion step;
- whether the task row's FK to messages is RESTRICT or whether host message deletion leaves a tombstone row (no cascade);
- retry defaults and operator/manual replay UX.

Until these are decided, keep the design at documentation level and do not add schema objects.


## 2026-12-23 — Implementation-readiness audit (no schema change)

The current branch implementation was inspected before choosing the queue foreign-key and proposal boundary:

- `LifecycleMixin.on_delete()` is a logical deletion: it clears `messages.current_swipe_uid` / `content_hash`, tombstones message-owned Events, Ledger, INIT, summaries, Scene State and message revisions, and bumps the owning branch version. It does **not** execute `DELETE FROM messages`.
- The `messages` row has a primary key on `message_uid`; its branch reference has no cascading delete action. `message_revisions` also references the message without cascade. The queue must not introduce a cascade.
- The current Branch Manager module has fork/snapshot/cherry-pick operations but no branch-delete API was found. Existing newer branch-owned/audit tables increasingly use `ON DELETE RESTRICT`. This is not a promise that branch deletion is supported; a future delete API must be designed as an explicit archival/purge workflow.
- Recommended queue FK policy: `branch_uid REFERENCES branches(branch_uid) ON DELETE RESTRICT`; source message reference also `ON DELETE RESTRICT`. Enforce that the source message belongs to the same branch at enqueue and completion; preferably encode the pair with a unique parent index and composite FK if the migration review confirms no compatibility issue. Never cascade-delete queue/audit rows.
- Existing Canon Proposal creation is not a generic direct insert API: `create_canon_proposals_from_records()` requires an immutable Candidate draft, validates each record, deduplicates by branch + source draft + source hash, and owns its own transaction/version bump. Therefore the first worker should be scoped to extracting proposals **from an existing immutable Candidate**, not arbitrary raw chat text. It must carry target type/UID and draft UID/hash in addition to the message provenance envelope.
- The current Proposal insertion helper starts its own transaction. If queue completion must atomically create Proposals and mark the outbox task completed, this helper needs a transaction-aware internal path; do not nest `BEGIN` or bypass Proposal validation/audit. The alternative is an explicit durable `result_ready`/promotion phase with idempotent recovery. This remains a design decision, not implemented.

### Conservative defaults recommended for approval

| Gate | Recommended first-slice default | Rationale |
|---|---|---|
| Task types | Only `extract_proposals_from_candidate` | Matches existing immutable Candidate → Proposal contract |
| Input payload | 256 KiB maximum; JSON depth 12; reject, never truncate | Bounded restart-safe snapshot without arbitrary history |
| Result payload | 128 KiB maximum; JSON depth 12; strict allowlisted result schema | Keeps queue rows bounded and validation deterministic |
| Lease | 120 seconds; heartbeat every 30 seconds; hard task timeout 15 minutes | Allows ordinary local inference while bounding abandoned claims |
| Retry | 5 attempts; exponential 5 seconds to 15 minutes with deterministic jitter | Reuses the proposal values already documented |
| Retention | completed 30 days; cancelled 7 days; quarantined 30 days | Shorter quarantine retention reduces retention of novel text; export before purge |
| Proposal boundary | Prefer atomic Proposal insert + outbox completion in one transaction, after refactoring the existing helper to join the caller transaction | Avoids a completed task with missing Proposals |
| Manual replay | Explicit Adapter/admin operation; create a new linked task generation; no automatic retry of quarantined rows | Auditable and prevents poison-task loops |
| Foreign keys | RESTRICT for branch and message; no cascade; verify branch/message pair | Preserves audit and prevents cross-branch source references |

These are recommendations only, not user-approved product policy. Schema remains 0.1.22; no table, migration, worker or runtime behavior was added. Before 0.1.23 DDL, the owner must approve or change these defaults, especially the Candidate-only task scope and atomic Proposal boundary.
## 2026-12-23 — 0.1.23 schema implementation (approved defaults)

The owner approved the conservative defaults listed above. The first additive migration is now implemented as Adapter schema 0.1.23:

- one `memory_outbox` table, four bounded-claim/source indexes, and three integrity triggers;
- source and branch FKs use `ON DELETE RESTRICT`; a source-owner trigger rejects cross-branch message or Candidate references;
- immutable source/task identity, unique idempotency key, strict task/schema allowlist, JSON validity and UTF-8 byte caps (256 KiB input / 128 KiB result);
- statuses and transition guard for pending, leased, retry_wait, completed, cancelled and quarantined; attempts capped at five; completed/quarantined rows require their corresponding result/reason fields;
- fresh-install SQL and ordered `_mig_0123` migration both create the same table/index/trigger contract; structural verification requires all of them.

The schema layer does not yet expose worker operations and does not call providers. Lease durations, heartbeat, retries/backoff, retention and cancellation are enforced by the forthcoming queue service, not by schema DDL. Completion still must be wired to the transaction-aware Canon Proposal insertion path before a worker is enabled. Migration/schema tests are added in `tests/test_adapter_0123_memory_queue_schema.py`; full exact-HEAD CI is pending.
## 2026-12-23 — Queue service implementation slice

The storage migration is now paired with a provider-neutral queue service in `novelforge_adapter/memory_queue.py`:

- `enqueue_memory_extraction()` captures an immutable Candidate content/metadata snapshot, validates its source message + swipe + revision + content hash and branch state version, enforces the 256 KiB / depth-12 input bounds, and deduplicates by deterministic SHA-256 identity.
- `claim_memory_task()` uses `BEGIN IMMEDIATE`, one lease token, 120-second lease and five-attempt limit. Expired leases enter deterministic bounded backoff or quarantine.
- `heartbeat_memory_task()` can extend only the current live lease and is capped by an immutable 15-minute hard deadline; it cannot keep a task alive forever.
- `retry_memory_task()`, `quarantine_memory_task()`, `cancel_stale_memory_tasks()` and `purge_memory_outbox()` implement retry, quarantine, lifecycle/version cancellation and approved terminal retention.
- `complete_memory_task()` validates a bounded allowlisted result and, in one transaction, inserts Canon Proposals through the existing Proposal validation/audit path and marks the task completed. `CanonProposalMixin._insert_canon_proposals()` now supports joining an outer transaction; it retains its existing standalone transaction behavior for normal callers.
- Completion revalidates lease token/expiry, branch state version, current message revision/swipe/hash/lifecycle and Candidate provenance/hash. Stale results are cancelled; a worker cannot write Ledger/accepted Canon.
- No provider calls, prompt execution, worker thread, automatic scheduler or background task runner is started by Adapter. Host integration remains a separate step; provider work must happen outside SQLite write transactions.

Tests now cover enqueue idempotency, claim/heartbeat/retry, lease-token rotation, atomic Proposal + task completion, stale-source cancellation and independent-connection concurrent claim. Exact-HEAD CI is still required before treating this slice as validated.

### Replay lineage refinement

Quarantined-task replay is explicit and creates a **new** pending task with a new idempotency generation. The new row stores `replay_of_task_uid` (self-FK with `ON DELETE RESTRICT`) and `replay_actor`; the original quarantined row is never reset or overwritten. Replay is rejected if the source envelope is no longer current. Retention does not purge a quarantined parent while a replay child still references it. The operation is an Adapter API for a host-authorized administrative surface; the Adapter does not itself authenticate a UI user.


### Eager lifecycle cancellation

The Adapter lifecycle transaction now calls the queue's transaction-aware cancellation hook after the branch state version and source lifecycle are updated. Swipe switch, swipe delete, message edit and message delete cancel matching pending/retry/leased tasks before their lifecycle transaction commits. Lease fields are cleared in the same transaction. Claim, heartbeat and completion still independently revalidate as defense in depth.


### Final state-integrity guards

The schema now requires a heartbeat and a hard deadline for every leased row, requires lease expiry not to exceed that deadline, pairs result payload/hash, and requires completion/cancellation/quarantine metadata for terminal statuses. Completed, cancelled and quarantined rows are immutable under UPDATE; retention uses DELETE only. Replay parent and actor must be supplied together, and self-replay is rejected.


## Exact-HEAD validation — 2026-12-23

The 0.1.23 schema + queue service implementation passed all required workflows at `d2241019363f6d4bcc7d46a3cff9cb60ef140fd1`:
- Adapter Push `51188618205`: SUCCESS.
- Adapter PR `51188626612`: SUCCESS.
- Visual E2E `51188626672`: SUCCESS.

The queue is storage/service-ready, but it does not start a provider worker or scheduler. A host worker must claim, call its configured extractor outside any SQLite transaction, heartbeat at the documented cadence, then complete/retry/quarantine through the Adapter APIs. Worker integration is intentionally separate from this schema/service milestone.


## SillyTavern local bridge

The persistent JSONL worker now exposes the queue service operations needed by a host: enqueue Candidate extraction, claim, heartbeat, retry, quarantine, complete, cancel stale tasks and replay a quarantined task. The integration test exercises this API end-to-end without invoking a provider. The bridge remains synchronous request/response; no polling loop, scheduler or model call is enabled. A future SillyTavern-side runner must call the provider outside SQLite transactions and use heartbeat at the documented cadence.


## 10. Implemented contract and runtime status (2026-12-23)

The original proposal has been implemented in Schema 0.1.23 and the Adapter queue service. See `novelforge_adapter/memory_queue.py`, `novelforge_adapter/schema.py`, `novelforge_adapter.sql` and `tests/test_adapter_0123_memory_queue_schema.py`.

The SillyTavern bridge now includes an opt-in-style background runner that starts with the server plugin:
- `memory-runner.mjs` polls the existing JSONL Adapter worker, claims one task at a time and sends inference to a separate Python child process.
- The child process calls the shared provider factory/client from `novelforge_runtime.providers` / `koboldcpp_client`; it does not open SQLite.
- The Node runner renews the lease every 30 seconds while inference is active. A failed heartbeat fences the result and terminates the child. On plugin shutdown, the child is stopped and the lease is intentionally left to expire for safe retry.
- Successful model output is passed to `complete_memory_task`; malformed extraction output is quarantined; provider/process failures are retried. The Adapter validates every Canon record and atomically creates pending Proposals only.
- Queue RPC operations are included in the server plugin allowlist.

Current boundaries / remaining gates:
- Provider selection is resolved from the configured NovelForge provider configuration when the inference child starts. Provider/model identity is not yet captured as a first-class immutable field in the outbox row; pinning provider identity across retries is a follow-up before calling the runner production-ready.
- Cancellation is process-fenced and the child forwards SIGTERM/SIGINT to the shared client cancellation API. KoboldCPP native abort behavior still requires live ST/KoboldCPP verification; generic OpenAI-compatible endpoints may only observe connection closure.
- The runner is serial (one inference task at a time) by design. No autonomous parallel agent pool is introduced.
- The queue is started by the server plugin; installations that do not want background extraction should keep the plugin disabled. A dedicated runtime enable/disable setting and operator status surface remain follow-up work.
- CI tests cover runner completion, malformed-output quarantine and lease-loss fencing, plus provider extraction with a fake client. Live Windows/KoboldCPP/LM Studio runs are not replaced by CI.

Retention implemented by Adapter constants: completed 30 days, cancelled 7 days, quarantined 30 days (not the earlier 90-day proposal).
