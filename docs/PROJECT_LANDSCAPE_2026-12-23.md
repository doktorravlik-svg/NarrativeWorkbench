# External Project & Runtime Landscape — 2026-12-23

This is a research snapshot, not a dependency or integration approval. The goal is to identify reusable ideas for NovelForge while preserving its architecture:

- Novel Writing first; RP second.
- SQLite remains the only canonical store.
- The model writes prose; Core defines narrative rules; Adapter owns state, validation, provenance and persistence.
- Drafts/Candidates are not Accepted Canon.
- No agent-heavy mandatory pipeline and no second canonical database.

## Executive decisions

| Area | Decision | Priority |
|---|---|---:|
| Similar writing systems | Study Novel Studio and Quillgon for context budgeting, obligations/payoff tracking, impact/ripple review and style QA | P1 |
| SillyTavern memory | Study Nexus and VectFox as test references, not dependencies; do not install beside production data | P1 |
| Runtime updates | Add compatibility matrix for SillyTavern 1.20.1, KoboldCpp 1.127 and LM Studio 0.4.31 | P0/P1 |
| Search | Prototype SQLite FTS5 trigram as an optional lexical substring index; retain current FTS and ACL path | P2 |
| JSON performance | Keep orjson/msgspec optional; benchmark before adopting either in hot paths | P2 |
| Validation | Keep JSON Schema as the public contract; do not add Pydantic solely for validation duplication | P2 |
| Stemming | Do not add SnowballStemmer to default search: language coverage and quality need explicit RU/UK/EN evaluation | P3 |
| External graph/vector DB | Do not add Neo4j/Qdrant as canonical or required storage | Rejected for core |

## Runtime versions observed on 2026-12-23

### KoboldCpp 1.127

Official release notes show 1.127 published on 2026-12-21. Notable changes include Qwen4 and other model support, improved tool parsing, and optional model-shard/engram loading through `--ple` (alias `--shard`). This matters to NovelForge's provider contract: a task pinned only to a friendly model name may not fully identify the inference artifact if external shard files affect behavior.

**Required follow-up:** inspect the current KoboldCpp provider configuration and pin/record model artifact identity plus any auxiliary shard identity (resolved path and preferably SHA-256) in durable task provenance. Do not hash or store secrets. Add a retry-after-hot-swap regression proving a task cannot silently run against a different model/shard set. Do not change provider transport until tested against the actual 1.127 API.

Sources: [KoboldCpp releases](https://github.com/LostRuins/koboldcpp/releases), [release notes index](https://koboldcpp.dev/releases/).

### LM Studio 0.4.31

The official changelog lists 0.4.31 on 2026-12-19. Relevant changes include improved default GPU offload for GGUF models with lazy-read tables (including Qwen4 35B-A3B), correction of model-defined reasoning settings being overridden by engine defaults, and a scroll-area animation-frame leak fix.

**Required follow-up:** add a manual compatibility checklist for model discovery, reasoning mode/budget, structured output, cancellation, streaming and long prompts. The changelog does not prove NovelForge's current LM Studio integration works with every model or API route.

Source: [LM Studio changelog](https://lmstudio.ai/changelog/lmstudio).

### SillyTavern 1.20.1

SillyTavern 1.20.0 was released on 2026-12-20 and 1.20.1 followed the same day as a patch for an update/symlink permission issue. The 1.20.0 notes mention provider APIs as extensions, persona filters for World Info, fixes for lost chats/replies, and security fixes. The user's earlier integration baseline was 1.19.1, so this is a real compatibility target change, not an assumed drop-in upgrade.

**Required follow-up:** run the extension + server plugin contract suite against both 1.19.1 and 1.20.1, including swipe/edit/delete lifecycle hooks, World Info activation, provider selection, message IDs, startup/shutdown, route auth and backup/restore. Upgrade only after backing up the SillyTavern user data and confirming third-party extension compatibility.

Source: [SillyTavern releases](https://github.com/SillyTavern/SillyTavern/releases).

## Similar projects and what to learn

### 1. Novel Studio — closest architectural reference for long-form writing

Repository: [bbaz123/novel-studio](https://github.com/bbaz123/novel-studio)

The project describes a local-first manuscript application built around Node.js and SQLite, with optional AI, an 18-layer budget-aware context assembler, story bible, character-state milestones, foreshadowing ledger, deterministic continuity pre-checks, review findings, bounded repair scopes, author approval, and a populated demo novel. Its README explicitly warns that the newer autopilot path has not yet been fully retested end-to-end.

**Borrow as design/evaluation ideas:**
- a populated reference novel and first-run walkthrough that exercise real workflows;
- context assembly as named layers with per-layer budgets and retrieval hints;
- deterministic preflight checks before expensive model calls;
- review findings with evidence, partial acceptance and bounded repair scopes;
- explicit pause/resume/cancel/recovery and budget limits for any future automation.

**Do not copy:** a second application/server or its data model wholesale. NovelForge already has a richer branch-aware Adapter and Core contract. Compare its layer ordering and gates against NovelForge's Context Builder instead.

### 2. Quillgon — strongest reference for narrative impact and obligations

Repository: [JeremySNR/quillgon](https://github.com/JeremySNR/quillgon)

Quillgon models a story graph as source of truth and prose as editable output. Its README documents per-scene ripple/blast-radius analysis, character knowledge by scene, an obligations ledger for clues/promises/payoffs, per-scene diffs and rollback, style-sheet rules checked in code, and reader/predictability evaluations. The repository is MIT-licensed, but its README also marks some live-model accuracy and very-long-book validation as incomplete.

**Borrow as design/evaluation ideas:**
- an explicit setup → plant → payoff → resolve obligation lifecycle, including overdue/dangling and out-of-order payoff checks;
- impact preview that explains which downstream scenes, knowledge facts and plot threads become stale;
- author-reviewed per-item diffs and a single reversible change set;
- deterministic style rules separated from subjective model critique;
- blind/two-order comparison for model judges to reduce position bias.

**Adapt to NovelForge:** implement these over existing `record_deps`, Events, INIT, scene/chapter metadata and branch snapshots. Do not make a Git repository or an external graph the canonical store. Existing SQLite transaction/audit boundaries remain authoritative.

### 3. NovelCraft — useful temporal-graph and retrieval research, not a storage target

Repository: [saigauthamr/NovelCraft](https://github.com/saigauthamr/NovelCraft)

NovelCraft (previously named Novelforge; unrelated to this repository) describes a self-hosted workflow with accepted scenes stored in Neo4j/DozerDB, typed temporal graph facts, point-in-time character knowledge, vector and full-text retrieval, human review and two-tier knowledge-base approval. The public repository currently presents a very small commit history, so treat its feature claims as a design lead rather than mature validation.

**Borrow:** point-in-time questions ("what did this character know by this scene?"), temporal facts, and a clear distinction between accepted scene text and approved knowledge-base mutations.

**Do not add Neo4j or mandatory embeddings:** implement point-in-time queries against the existing SQLite state/version/branch model first. Compare query correctness and latency before considering optional indexes.

### 4. Nexus 0.7.5 — relevant SillyTavern lifecycle/context architecture, experimental

Repository: [Bermieee/Nexus](https://github.com/Bermieee/Nexus)

Nexus describes scene scanning, Change Gate decisions, bounded tree-based lore retrieval, Summary and Memory Banks, Smart Context/vector paging, proposal review, mutation ownership, dual Sidecar scheduling and diagnostics. It is explicitly an experimental alpha. The README says LAN HTTP is not a fully supported environment because some coordination depends on secure-origin browser capabilities. GitHub detects an AGPL-3.0 LICENSE file, but the README text says no open-source license has been granted; this is an internal documentation contradiction. Treat the source as AGPL-3.0 unless the project owner clarifies otherwise, and obtain a license review before incorporating or redistributing code.

**Borrow only as test/reference concepts:** lifecycle gates, bounded lore selection, explicit mutation ownership, diagnostics export and secure-origin compatibility checks.

**Do not copy code into NovelForge without an explicit license review:** the checked-in LICENSE is AGPL-3.0, while the README contradicts it by claiming no license has been granted. This requires owner clarification and a copyleft compatibility review. Do not install into the primary SillyTavern data directory; if evaluating, use a disposable profile and backup first. NovelForge should keep its own ACL and Proposal Manager authoritative.

### 5. VectFox 4.0 — event-focused memory retrieval for very long RP histories

Project discussion: [VectFox 4.0 announcement](https://www.reddit.com/r/SillyTavernAI/comments/1ycr1sh/vectfox_v40_memory_extension_for_sillytavern/)

The author positions it for very long SillyTavern stories (roughly 300–5,000+ messages), uses an Eventbase that extracts consequential events rather than embedding every conversational turn, and uses sparse+dense retrieval for multilingual stories. Advanced functionality depends on Qdrant.

**Borrow:** measure retrieval precision after filtering conversational noise; compare event-centric retrieval against raw-message vector search; use multilingual RU/UK/EN fixtures.

**Do not adopt Qdrant as a requirement:** it conflicts with the single-SQLite architecture. First evaluate FTS5 + current event/ledger retrieval and only consider an optional external retrieval adapter if a measured quality gap remains.

### 6. Foliantica — useful product/UI inspiration

Repository: [DonMischo/foliantica](https://github.com/DonMischo/foliantica)

The project presents a local/offline writing environment with codex, relations graph, configurable timeline, corkboard, analytics and exports. It is a product-level reference for discoverability and integrated authoring, not evidence that NovelForge needs another runtime subsystem.

**Borrow:** clearer navigation between codex, timeline, relationship views and manuscript; use as a UX review checklist, not as a dependency.

## SillyTavern extension ecosystem

The official extension catalog includes World Info Function Call, Memory Books, World Info Info, Character Locks, World Info Locks, Lorebook Ordering and Model Injection. For NovelForge, these are integration surfaces and potential conflict sources, not replacements for L4 ACL.

- [Official extension catalog](https://github.com/SillyTavern/SillyTavern-Content/blob/main/extensions.json)
- [World Info documentation](https://docs.sillytavern.app/usage/core-concepts/worldinfo/)
- [Lorebook Ordering](https://github.com/aikohanasaki/SillyTavern-LorebookOrdering)
- [Lorebook Atlas](https://github.com/l1kiru/SillyTavern-LorebookAtlas)

**Security invariant:** World Info is prompt injection/context assembly owned by SillyTavern. It must never become an alternate authorization path for NovelForge secrets. Any content exported to World Info must be ACL-filtered before export; an integration test must prove a hidden L4 record cannot be recovered through World Info, recursive activation, function-call activation, or stale cached entries.

## Libraries and optimization decisions

### SQLite FTS5 trigram tokenizer

SQLite documents a built-in `trigram` tokenizer for substring matching, distinct from word-token search. It can complement (not replace) the current FTS index for partial names, fragments and typo-adjacent discovery. It is not semantic search and does not solve access control.

**Prototype only after checking the actual Python SQLite build:** verify `sqlite_compileoption_used('ENABLE_FTS5')` and create a disposable FTS5 trigram table. Add RU/UK/EN fixtures, short-query fallback (queries shorter than three characters), update/delete synchronization, branch scoping, ACL filtering before pagination, deterministic tie-breaks, integrity-check and rebuild tests. Measure database size and query latency before enabling by default.

Source: [SQLite FTS5 documentation — trigram tokenizer](https://www.sqlite.org/fts5.html#the_trigram_tokenizer).

### orjson and msgspec

The repository already has an optional `performance` extra for `orjson` and `msgspec`, plus a serializer benchmark. Keep them optional. Adoption requires representative benchmark wins on actual context-pack, queue and API payloads, identical Unicode/number/error semantics, and full contract tests. Never change canonical JSON serialization/hashes casually: content hashes and idempotency keys are compatibility boundaries.

### Pydantic

Do not add Pydantic just to validate data that is already governed by the JSON Schema contract and Adapter validator. It may be useful later for internal provider/config DTOs if it removes duplicated validation and produces better errors; evaluate only one boundary at a time and keep the public JSON Schema authoritative.

### Snowball stemming

Do not add stemming globally. It can improve recall for some inflected languages but may create false positives for names, identifiers and lore keys, and language support is not uniform (especially for Ukrainian). If needed, make it a per-language optional retrieval expansion with exact-match ranking first, never a canonical identity transform. Evaluate RU/UK/EN precision/recall fixtures before adoption.

### NetworkX

The repository already treats graph tooling as optional. For simple dependency closure, SQLite recursive CTEs and indexed edges are likely cheaper and preserve transactional consistency. Use NetworkX only for offline analysis/visualization or algorithms that cannot be expressed cleanly in SQL; do not load it in the request hot path without a benchmark.

## Concrete NovelForge follow-up backlog

### P0 — compatibility and safety

1. Re-run Adapter and Visual E2E on exact branch HEAD after updating stale schema-version assertions. No release gate is closed until the full run is green.
2. Add SillyTavern 1.19.1 / 1.20.1 compatibility matrix; run live local Windows checks before changing the user's installation.
3. Pin durable inference identity across retries: provider, endpoint/config fingerprint, model ID, model artifact identity, auxiliary shard/engram identity, relevant generation contract. Hot-swapping a model must not change a leased/retried task's meaning.
4. Complete L4 ACL tests through every World Info path, including recursive/function-call activation and stale cache invalidation.
5. Test runner HTTP exposure/auth/local-only guarantees; test shutdown, lease loss and stale result fencing.

### P1 — writing quality and continuity

1. Add an Obligations Ledger projection over existing story records: setup, required plant, payoff, resolution, due-by scene/chapter, status, provenance and dependencies. No new canonical table if existing Ledger/record_deps can represent it safely; otherwise propose schema only after contract review.
2. Add impact preview for scene edits and accepted draft replacement: downstream scenes, character knowledge, INIT, summaries and plot threads; produce per-item diffs and stale reasons.
3. Add point-in-time knowledge queries and scene-by-scene character knowledge matrix, derived from accepted events/INIT and existing ACL.
4. Expand the Estaran reference project with deliberate dangling setup, early payoff, knowledge leak, branch divergence and stale-summary fixtures.
5. Keep Summary projections as derived, source-hash-validated artifacts. Add generation/rebuild only as durable, pinned jobs; never mutate Canon automatically.

### P2 — retrieval and quality

1. Benchmark FTS5 trigram as an optional side index; compare against current FTS and existing lexical/semantic retrieval.
2. Add a retrieval evaluation corpus with RU/UK/EN queries, relevant record labels, ACL-denied decoys, top-k precision/recall and latency.
3. Add style-sheet checks as deterministic, explainable checks; reserve subjective style critique for an explicit optional review action.
4. Benchmark orjson/msgspec with real payload distributions; keep standard-library baseline and stable hash format.
5. Evaluate reader/predictability judges only with blind paired comparisons and false-positive tracking; do not turn model scores into Canon facts.

## Acceptance rules for adopting external ideas

- No code copied from projects without a compatible explicit license.
- No new mandatory server, vector DB, graph DB, cloud service or model provider.
- Every derived index/projection can be rebuilt from canonical SQLite records and is never authoritative.
- Every model-generated state change remains a proposal until explicit author approval and apply.
- Measure accuracy, recall, latency, storage and operational complexity against fixtures before enabling a feature.
- Update Core contract, Adapter schema, registry, tests and help together whenever a real contract change is justified.
