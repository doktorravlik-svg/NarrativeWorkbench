# Memory Architecture Review — 2026-12-22

## Decision

Adopt selected patterns from Cairn Memory, Summaryception, Memory Graph and DeepLore as design references, not as a wholesale port. Preserve the NovelForge contract:

- Novel writing is primary; roleplay is secondary.
- The model writes prose; Core defines narrative rules; Adapter owns context, memory, validation and canonical SQLite persistence.
- Draft is not Accepted Canon. Canon changes remain proposal-first.
- One canonical SQLite database; no parallel memory database.
- All memory projections remain branch-scoped, provenance-aware and rebuildable where possible.
- Background memory work must never block the user's next generation or turn.

## Existing implementation found in the active branch

- `messages` stores message identity, branch, current revision and current swipe.
- `message_revisions` stores each (message, swipe, revision), source state version, content hash, parsed payload and lifecycle state.
- Events, Ledger, INIT cards, summaries and scene state already store source message/swipe/revision provenance.
- Lifecycle handlers already deactivate/invalidate/tombstone projections on swipe, edit and delete; this is the foundation for idempotent background work.
- Context Builder already has L1 Scene State, L2 Events, L3 Canon/INIT, L4 Knowledge/Secret/Clue, L5 summaries and L6 SillyTavern World Info.
- The current `summaries` table is chapter/arc/global, keyed by event spans; it is not a per-message dual-summary or recursive layer store.
- Context serialization already sorts static canon/lore before dynamic/current-scene blocks for a stable prefix.
- World Info keyword/constant/secondary-key matching exists. The current Context Builder explicitly does not interpret World Info sticky, probability, cooldown, delay or recursion semantics.

## Pattern-by-pattern assessment

| Pattern | Decision | Rationale / target design |
|---|---|---|
| One-line + detailed summary | Adopt selectively | Useful for two retrieval budgets, but do not overload current chapter/arc/global `summaries`. A future message-level summary projection should carry source message/swipe/revision, content hash, summary prompt/model version and explicit status. One-line is for distant recall; detailed is for local context. |
| Critical story canon always visible | Already covered in principle | L3/L4 priorities and pinned critical facts already exist. Do not create a second `story_canon` table. Audit whether critical facts have explicit persistent-injection metadata and token-budget protection; preserve POV ACL. |
| Sticky Lorebook | Valuable, not implemented | World Info entries are matched, but sticky/cooldown/delay/probability/recursion are explicitly unsupported. Implement only after the ST bridge supplies a reliable branch-local accepted-turn ordinal and entry identity. Persist activation/expiry by branch + source book + entry UID; fork/snapshot and lifecycle behavior must be specified. Never use event sequence as turn count: one turn may emit multiple events or none. |
| Recursive/pyramidal summaries | High-value future feature | Current summaries do not retain a source-child tree. Additive design should use explicit levels and a many-to-many lineage table (parent summary -> source summaries or message revisions), preserving source hashes and regeneration. Do not destructively overwrite lower layers. Start with bounded batches and a small max depth; retain source material. |
| Tag filter before extraction | Adopt as an extraction-only view | Strip only recognized, configured service markup (e.g. reasoning/status wrappers) before extraction. Keep the raw source and hash unchanged; record filter profile/version and removed ranges. Do not blanket-remove text that could be literal story content. Never use this to sanitize model output before the strict raw-output validator. |
| Async/self-healing extraction queue | High priority, future implementation | Add a durable SQLite outbox/job queue in the canonical DB. Key jobs by branch, message, swipe, revision, task type and prompt/model version. Use leases, retry/backoff, idempotency keys, bounded attempts and explicit failed/dead-letter states. Before committing results, re-check that the source revision is still active; stale work becomes cancelled/stale, not canon. UI/generation must not wait. |
| Model-triggered / Agentic Recall | Optional, tightly gated | Do not expose SQL or arbitrary database access to the model. If added, expose a read-only, typed Adapter recall tool with strict branch scope, POV ACL, result/token limits, provenance and audit. Default writing context remains deterministic; optional recall can be enabled for RP or explicit author request. |
| Prompt caching split | Adopt existing strategy; refine later | Current deterministic ordering already places static canon/lore before dynamic scene state. Keep stable blocks separate from turn-varying state. Do not promise provider cache hits; caching is provider/runtime dependent. Place L1/current scene near the newest user input only if the prompt adapter supports explicit slots without destabilizing the static prefix. |

## Proposed implementation order

### P0 — Verify existing invariants (no schema change)
1. Add tests proving stale extraction results cannot become active after swipe/edit/delete/branch fork.
2. Test World Info unsupported semantics explicitly so UI/docs do not imply full SillyTavern parity.
3. Test prompt block ordering and POV ACL after optional recall.
4. Test extraction filter fixtures containing fake <think> blocks, literal story text, status bars and malformed tags.

### P1 — Durable background work (new migration only after contract review)
1. Define job lifecycle and schema; include source identity and prompt/model/filter version.
2. Insert job/outbox row in the same transaction that accepts the message revision.
3. Worker claims jobs with a bounded lease; no long-held SQLite transaction during model calls.
4. Validate structured result, then re-check active source revision and branch state before committing projections.
5. Retry transient errors; quarantine invalid structured output; never block primary generation.
6. Keep manual retry/cancel and diagnostics without storing prompts, completions or credentials in telemetry.

### P2 — Summary hierarchy
1. Add message-level one-line and detailed summaries as separate projections.
2. Add summary lineage/coverage mapping before enabling recursive promotion.
3. Regeneration must rebuild descendants from original source revisions; retain raw messages and lower layers.
4. Use explicit budgets and deterministic injection ordering; no assumed cache-hit percentages.

### P3 — Sticky World Info / controlled recall
1. Extend ST adapter events with stable World Info source identity and accepted-turn ordinal.
2. Implement branch-local activation windows and expiry; define behavior for swipe, edit, delete, fork and entry edits.
3. Add a read-only typed recall API; enforce POV ACL and audit every retrieved source.
4. Keep all features opt-in until behavioral parity and isolation tests pass.

## Non-goals / rejected shortcuts

- No separate `story_canon` store duplicating Ledger/INIT.
- No `ON DELETE CASCADE` assumption as the only stale-job strategy: NovelForge uses lifecycle states and immutable provenance; stale work should be explicitly cancelled/retained for diagnostics.
- No model-issued SQL, unbounded agent loop, or mandatory second model for ordinary novel writing.
- No event sequence used as a proxy for user turn count.
- No lossy summary overwrite or deletion of source messages.
- No claims of prompt-cache hit rate without provider-specific measurements.

## External references reviewed

- Cairn Memory: https://github.com/ember-and-ink/cairn-memory
- Summaryception: https://github.com/Lodactio/Extension-Summaryception
- Memory Graph: https://luker.cups.moe/features/memory-graph
- DeepLore: https://github.com/pixelnull/sillytavern-DeepLore

These projects are inspiration and evidence of design patterns, not dependencies. NovelForge remains compatible with KoboldCPP standalone, SillyTavern integration and other providers.
