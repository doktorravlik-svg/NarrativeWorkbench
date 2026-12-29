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


## Additional World Info plugin review — 2026-12-22

This section corrects and extends the initial plugin idea matrix after checking the repositories' actual READMEs and the current Adapter implementation. Plugin descriptions in the proposal are not all accurate as written.

### Source verification and corrections

| Source | What the repository actually documents | NovelForge decision |
|---|---|---|
| [StatefulLore](https://github.com/cgstever/StatefulLore) | A programmable JavaScript lore engine. Lore modules own state and build authoritative prompt snapshots each turn; state persistence is via IndexedDB. This is more than a JSON requires_state field or a simple conditional Lorebook. | Adopt the separation of deterministic world-state authority from prose generation. Do not adopt its IndexedDB store or full replacement architecture. NovelForge's SQLite Ledger/INIT/scene state remains canonical. Add a constrained, declarative condition evaluator only after the state contract is explicit. |
| [Extension-DynamicLore](https://github.com/AugieIsHere/Extension-DynamicLore) | Scans conversations and uses an LLM to suggest new or improved World Info entries; its README explicitly says suggestions are reviewed by the user before application. | Adopt proposal-first updates. Do not let a background model directly overwrite base content or mutate Canon. Route changes through existing draft/proposal/change-gate and accepted state updates, with source revision provenance. |
| [DeepLore](https://github.com/pixelnull/sillytavern-DeepLore) | Combines keyword/BM25-style prefiltering with AI selection over summaries and gating; its documented source of lore is an Obsidian vault, not a SQLite-native lore graph. | Adopt bounded two-stage retrieval as an optional recall strategy. Keep SQLite as the sole canonical store. Do not require a separate Obsidian vault or an AI pass for every ordinary writing turn. |
| World Info Function Call | The supplied description is an architectural pattern, not a verified repository reference. Tool calling depends on provider/runtime support and is not universally available in KoboldCPP-compatible paths. | Design a provider-neutral, read-only typed lookup_lore capability, but do not expose raw SQL or assume native function calling. Provide deterministic pre-injection fallback and explicit token/result limits. The lookup must enforce branch, POV and provenance ACL before returning content. |
| [disable-global-lore](https://github.com/Hibanan/disable-global-lore) | Adds a per-character toggle that excludes global lorebooks from prompt context. It is not itself a general epistemic/visibility-scope engine. | Adopt per-character/per-scene exclusion controls as a useful UI/adapter concept. Model visibility as explicit scope + POV knowledge ACL; do not treat a toggle as sufficient secrecy enforcement. |
| [SLAYlorebooks](https://github.com/wewwaistyping/SLAYlorebooks) | A two-pane editor with folders, search/filter/sort, token counts, readable keys, relationship/recurse visibility and a tester/checks. README does not substantiate the stronger claim of a complete cycle detector or exact runtime dry-run simulator. | Adopt editor usability, token accounting and a deterministic tester/linter. Treat recursion/cycle detection and runtime-equivalent token simulation as features to verify independently, not as proven plugin capabilities. |

### Current implementation audit

- novelforge_adapter/context.py already has L6 SillyTavern World Info resolution. It implements disable, constant, primary-key substring matching, scan depth and selective secondary-key logic. It sorts entries by order and gives L6 low priority (120), below summaries and canon.
- The same code explicitly preserves but does not execute probability, sticky, cooldown, delay or recursion. This is an intentional compatibility boundary, not full ST runtime parity.
- novelforge_adapter/search.py already uses the existing FTS5 fts_narrative index with branch isolation and POV ACL. The index is a narrative-search projection, not yet a World Info entry index or state-condition engine. FTS5 morphology cannot replace ST entry ordering, secondary-key logic or state gates.
- novelforge_adapter/schema.py and novelforge_adapter.sql already maintain FTS5 through lifecycle-aware triggers for accepted drafts, notes and Ledger facts. Do not add a duplicate FTS table or lore_links graph until a concrete missing query is demonstrated. First inspect/reuse the existing Ledger links representation and typed entity IDs.
- The current L3/L4 Ledger and INIT context already provide branch-scoped canon/state and POV/knowledge filtering. A separate lore_entries table with copied canon fields or a mutable dynamic_state tail would create competing truth sources.

### Refined target design

1. **State-gated lore:** represent conditions as a versioned, validated JSON AST over an allowlisted set of typed state paths/operators (equality, membership, numeric comparisons, boolean composition). Reject unknown paths/operators and malformed values. Evaluate in Python against a single branch-scoped state snapshot; never execute user/model-authored SQL or arbitrary code. Start with diagnostics/dry-run only. A condition must not itself grant knowledge to a POV.
2. **Dynamic lore:** immutable authored description remains distinct from mutable canon state, but state changes belong in the existing Ledger/INIT/event proposal lifecycle—not an overwritten text tail. Model-extracted changes are proposals with source message/swipe/revision, confidence/evidence and conflict report. Only accepted changes update canonical state. Reconstruct branch state from branch-scoped accepted records; do not invent a turn counter from event sequence.
3. **Graph recall:** reuse canonical typed IDs and existing ledger.links where semantics fit. Add a dedicated edge projection only if current links cannot represent direction, relation type, branch/lifecycle and provenance. Bound traversal depth (default 1, maximum 2), fan-out, token budget and ACL checks at every hop; never allow a public node to pull a hidden neighbor into context.
4. **Function/tool lookup:** expose list_lore/lookup_lore as typed read-only Adapter capabilities. Return only entity IDs, safe labels/tags/summaries in the index; fetch full content after a request and re-run branch + POV ACL. If the provider cannot call tools, use deterministic retrieval. Do not make the model responsible for deciding whether it may see a secret.
5. **Visibility scope:** use explicit scopes (world, faction, character/POV, scene, branch) in combination with existing known_by/ACL. Scope is a filter, not a replacement for epistemic knowledge. Default deny for unknown scope and ambiguous identity; test amnesia/outsider POV cases.
6. **Lore lint/dry-run:** build a deterministic no-write evaluator over the exact Context Builder path. Report invalid IDs/references, unsupported ST flags, duplicate/ambiguous keys, inaccessible entries, state-condition failures, graph cycles/expansion caps and estimated token cost. Label estimates as tokenizer-dependent; use the configured tokenizer when available and a documented fallback otherwise. The dry-run must not mutate Canon or activation state.
7. **Prompt layout:** preserve stable authored/static lore in a deterministic prefix; keep state-derived and turn-activated entries in a separate dynamic tail. Do not sort away author-defined ST order semantics. Cache behavior is provider-specific and must be measured, not promised.

### Priority and gates

- **P0 (no schema change):** add tests for the currently supported World Info semantics and explicitly unsupported flags; test order, disable, constant, scanDepth, selective logic, empty/invalid entries, branch resolver failure, POV/secret isolation and token-budget dropping. Add a dry-run report over the existing resolver before adding new condition fields.
- **P1 (design + prototype):** define state-condition AST, scope vocabulary and graph traversal contract; reuse existing Ledger/INIT/links and FTS5. Prototype evaluation as pure functions with fixtures; no migration yet.
- **P2 (accepted state updates):** connect DynamicLore-like suggestions to proposal-first Canon workflow and existing async extraction/outbox design. Stale message revisions/swipes must be rejected before commit.
- **P3 (optional recall):** typed lookup capability and bounded graph expansion, with deterministic fallback for providers without tool calling.

### Non-goals

- No replacement of SQLite with IndexedDB or an external Obsidian vault.
- No independent lore_entries copy of Ledger/INIT canon.
- No direct LLM writes to canonical lore or state.
- No arbitrary executable conditions, SQL tools, unbounded graph traversal or mandatory agentic retrieval.
- No claim that SLAYlorebooks currently provides cycle-proof, exact runtime token simulation without separate verification.

### Verified source repositories

- https://github.com/cgstever/StatefulLore
- https://github.com/AugieIsHere/Extension-DynamicLore
- https://github.com/pixelnull/sillytavern-DeepLore
- https://github.com/Hibanan/disable-global-lore
- https://github.com/wewwaistyping/SLAYlorebooks
