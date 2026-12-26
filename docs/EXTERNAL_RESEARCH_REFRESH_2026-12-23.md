# External Research Refresh & UI Recheck — 2026-12-23

Scope: current NovelForge branch `work/novelforge-output-contract-e1-e8`, analogous writing systems, SillyTavern memory ecosystem, upstream runtime/library versions, user discussions, and the current UI implementation. This is a research and planning record; it does not authorize framework migration or dependency adoption without compatibility tests.

## Executive decisions

1. Keep the current local-first, vanilla ES-module UI and SQLite-only canonical store. Do not add React/Vue, a second server, Qdrant, Neo4j, or an agent-heavy mandatory pipeline.
2. Update the two security/rendering vendor libraries after fetching exact upstream artifacts and verifying integrity: Marked 18.4.0 → 18.4.4; DOMPurify 3.5.1 → 3.5.2. Re-run the strict Markdown allowlist, hostile HTML/XSS, CSP, browser compatibility and preview E2E suites before closing.
3. Lucide upstream is at 1.95.0, while the local sprite is 1.92.0. Do not replace the sprite wholesale; inspect only icons actually needed and preserve the existing static SVG/no-runtime-JS contract.
4. SortableJS remains at 1.15.7 upstream. Keep it lazy-loaded and retain keyboard/non-drag move alternatives.
5. No newer AutumnNote Plus release could be confirmed from the public results checked on this date. Keep 4.3.1 until the exact package/release and changelog are verified.
6. Evaluate axe-core 4.14.1 as a development/test-only accessibility checker. Do not ship it to end users or add a runtime dependency. Automated checks are partial; keyboard, zoom/reflow, forced-colors and screen-reader checks remain required.
7. Reuse contextual scene information in the writing surface; do not add more top-level tabs. The existing three-pane shell, Focus/Zen, Navigator, Inspector, Plot Grid, timeline, corkboard, Lore and continuity views already cover most comparable-product patterns.

## Similar products and community findings

### Novelcrafter — writing workflow and summary semantics
Official feature and help material confirms a manuscript-first Write interface with Focus Mode, word/page/read-time statistics, scene summary and settings near the writing surface, scene POV/word count, chapter summary reference, and a vertical story timeline. Its Plan interface also supports inserting, moving and splitting scenes/chapters without constant view switching.

Important nuance for NovelForge: Novelcrafter's help explains that when a chapter has multiple scenes, the individual scene summaries can collectively serve as the chapter context; one overarching chapter summary is not always useful because chapters can contain POV/time changes. Therefore:
- Keep scene summaries as the primary context units.
- Make chapter-level aggregate summary optional and derived, not a required Canon object.
- Do not generate an aggregate when it adds no value (for example, a one-scene chapter can reuse the scene summary).
- If a multi-scene chapter aggregate is generated, its manifest must record scene order, accepted Draft identities/hashes, scene-summary identities/hashes (where used), branch version and lifecycle.
- Never silently treat a model-generated aggregate as accepted Canon.

References:
- https://www.novelcrafter.com/features
- https://www.novelcrafter.com/help/docs/write/the-write-interface
- https://www.novelcrafter.com/help/faq/plan/where-do-i-put-my-scene-chapter-act-book-summary-what-about-my-beats
- https://www.novelcrafter.com/changelog/september-24th-2026

### Quillgon — narrative obligations and impact preview
Quillgon's public project describes story-graph/prose synchronization, scene-level ripple analysis, character knowledge by scene, setup/payoff obligations, style-sheet rules and reviewed per-scene changes. Its public README also identifies limitations in live-model validation and very-long-book testing.

Borrow as evaluation patterns over existing NovelForge SQLite records:
- obligation lifecycle: setup → plant → payoff → resolve, including dangling/early/out-of-order cases;
- explainable impact preview with affected scene/fact/knowledge lists and per-item diffs;
- a reversible author-approved change set;
- deterministic style rules separated from subjective model critique.

Do not copy its Git-backed file store or add a second graph database. Review its MIT license before any source reuse.

Reference: https://github.com/JeremySNR/quillgon

### Novel Studio — context assembly and safe recovery
Novel Studio is a local-first Node.js + SQLite writing project with a populated demo novel, context layers, character-state tracking, continuity prechecks and author-reviewed changes. Its own README warns that the modified autopilot pipeline has not yet been fully retested end-to-end. This reinforces using a populated reference project and explicit pause/resume/cancel/recovery gates, not adopting its server or storage model.

Reference: https://github.com/bbaz123/novel-studio

### Foliantica — integrated writing workspace
Foliantica is another local/offline authoring product combining manuscript, codex, relations, timeline, corkboard, analytics and export. Treat it as a discoverability checklist, not a reason to duplicate NovelForge's existing panels or add a new UI framework.

Reference: https://github.com/DonMischo/foliantica

### SillyTavern memory ecosystem — forum observations
A recent r/SillyTavernAI discussion (21 Dec 2026) names InlineSummary, MemoryBooks, Summaryception and VectFox as common summary/memory extensions, and PromptInspector as useful for debugging. Users also describe a practical failure mode of fixed message-count summarization: scene/event boundaries can be split, producing confusing fragments. One user prefers a manual scene-end summary that is reviewed/edited before acceptance. Another user values MemoryBooks Side Prompts for tracking NPCs, relationships and changing character boundaries.

A separate VectFox 4.0 announcement describes event-focused retrieval for very long chats and Qdrant-backed advanced functionality. These are useful comparison/test references, not dependencies. NovelForge must preserve its own L4 ACL, branch provenance and accepted-turn lifecycle; no Qdrant requirement is justified.

References:
- https://www.reddit.com/r/SillyTavernAI/comments/1ypzh61/which_sillytavern_extension_for_summaries_do_you/
- https://www.reddit.com/r/SillyTavernAI/comments/1ycr1sh/vectfox_v40_memory_extension_for_sillytavern/

Forum reports are anecdotal, not controlled performance evidence.

## Upstream versions checked — 2026-12-23

| Package/runtime | Repository version | Upstream result | Decision |
|---|---:|---:|---|
| Marked | 18.4.0 | 18.4.4 (published 14 hours before check) | Upgrade candidate; verify exact UMD artifact, hash, parser output and tests |
| DOMPurify | 3.5.1 | 3.5.2 | Security-priority upgrade candidate; verify exact minified artifact and XSS regression suite |
| Lucide | 1.92.0 | 1.95.0 | Review individual required SVGs only; keep static sprite |
| SortableJS | 1.15.7 | 1.15.7 | Already current; keep lazy load |
| AutumnNote Plus | 4.3.1 | No newer release confirmed in checked sources | Hold; do not infer version from unrelated editor packages |
| axe-core | Not present | 4.14.1 | Optional test-only evaluation; no runtime adoption |
| Playwright npm | Python runner already used | 1.66.1 stable; 1.67 alpha observed | Do not switch to alpha; check Python runner/browser compatibility separately |

Sources:
- https://www.npmjs.com/package/marked
- https://www.npmjs.com/package/dompurify
- https://www.npmjs.com/package/lucide
- https://github.com/SortableJS/Sortable/releases
- https://www.npmjs.com/package/axe-core
- https://www.npmjs.com/package/playwright

Do not bump vendor-manifest version strings without replacing the actual files and recalculating SHA-256/SRI/tarball metadata. Preserve license notices and local asset allowlist.

## UI source recheck

The reported defects were checked against current branch source and responsive E2E assertions:

- Writing toolbar: current CSS allows wrapping; workspace controls occupy a full row; E2E checks the language selector width and that it stays inside the toolbar.
- Revision parent label: `.revision-row` wraps; helper text can wrap anywhere; E2E checks it stays inside the row.
- AutumnNote toolbar: desktop wrapping is retained; narrow layouts use a one-line horizontally scrollable toolbar; E2E checks overflow mode, height and minimum selector width.
- Scene/Canon save controls: E2E checks row overflow and pairwise action/status overlap at tested viewport widths.

The latest Summary-manifest branch HEAD `cce815aa107519d6b027f0ba933971a1779ba902` passed Adapter CI and UI Visual E2E. This is a meaningful regression signal, not proof of whole-app WCAG conformance or real-device accessibility.

Decision: do not rewrite the UI or add new top-level panels. Continue focused improvements:
1. Add a contextual Scene-at-a-glance strip near the editor: chapter breadcrumb, POV, accepted word count, summary freshness and save/generation status, reusing current API payloads.
2. Keep summary lifecycle controls hidden until real queue operations and chapter aggregate semantics are complete.
3. Add optional comfortable/compact density only after measuring layout and user workflow; no new theme engine.
4. Run 320px/360px/390px reflow, 200% zoom, keyboard/focus restoration, contrast by theme, forced-colors, reduced-motion and screen-reader checks. Add axe-core only as a test helper if it can be injected into the existing Playwright runner without shipping it or weakening CSP.
5. Check all drag surfaces for a single-pointer non-drag alternative and keyboard operation.

WCAG baseline: https://www.w3.org/TR/WCAG22/

## Chapter Summary design adjustment before next implementation

The current code helper `build_chapter_summary_manifest()` collects accepted scene prose. The external review shows that this should not automatically become the default chapter-summary source:
- scene summaries are often the better-sized and author-reviewed units for cross-scene context;
- chapters may contain multiple POVs/time periods, making a single prose-level summary misleading;
- full scene prose may exceed queue budgets and needlessly repeat material already summarized.

Before adding aggregate queue task type, compare two explicit policies:
- `scene_summary_rollup`: aggregate current accepted scene Summary Projections in deterministic scene order (preferred default for context, when every required scene projection is fresh);
- `scene_prose_synthesis`: summarize accepted scene Drafts only when requested, with explicit purpose/profile and strict size limits.

Manifest must pin each source Draft and each scene Summary Projection used, including content hashes and source links; completion revalidates every source and branch version. If a required scene summary is missing/stale, fail closed or enqueue that scene summary first—never silently omit a scene. One-scene chapters can reuse the scene projection without another model call. No new canonical table is approved; projections/outbox remain derived records in the existing SQLite store.


## AutumnNote Plus direct verification — 2026-12-23

The requested host https://autumnnote.habibiahmada.dev/ did not return a page to the web fetcher, so this is a package/source-contract review rather than a claim that the live demo was exercised. The maintainer's public portfolio links the maintained editor package as autumnnote-plus, an unofficial MIT community fork of Minh Pham's Autumn Note 3.1.0; it is not the upstream author's official release.

- The published package metadata lists 4.3.1 (21 Nov 2026). The repository already vendors autumnnote-plus 4.3.1: autumnnote.umd.js SHA-256 6d35bd93daae472c5f9c11d234da5f8f5374855629e47a94e776fa7741c8eeff, CSS SHA-256 45d32729dd006291ed385627681e3a982cd34ea796be64bba19fea753940a420. No version bump is required.
- The package describes a source/sandbox security audit covering HTML re-parsing, HTML drag-and-drop, Markdown export and pathological regex cases, plus accessibility fixes. These are maintainer/package claims, not an independent security certification. Keep NovelForge's own hostile-input tests and sanitization boundaries.
- Relevant 4.3.1 APIs/features: getMarkdown/setMarkdown, Markdown shortcuts, toolbarOverflow wrap/scroll, configurable toolbar, bubble toolbar, blockIds, document adapters, asynchronous autoSaveAdapter, updateOptions, and plugin API. Current NovelForge integration already uses getMarkdown/setMarkdown, mention search, bubble toolbar and disabled code highlighting / Font Awesome auto-injection.
- The app intentionally pins toolbarOverflow to wrap while its narrow-screen stylesheet provides a horizontally scrollable toolbar. Do not change this globally: desktop wrapping and mobile scroll are intentionally different responsive behaviors. Re-test at 320/360 px before any CSS or vendor option change.
- autoSave / browser localStorage must remain disabled: NovelForge's accepted Draft/candidate lifecycle and SQLite persistence are canonical. Do not enable vendor auto-save as a second persistence path. If later using autoSaveAdapter, it must be a transient editor buffer adapter with explicit lifecycle fencing, never a competing canonical store.
- Do not enable codeview/HTML insertion or arbitrary plugin loading for untrusted manuscript content without a separately reviewed sanitizer/allowlist. Keep codeHighlight false, fontAwesomeAutoInject false, self-hosted assets, local CSP and static vendor manifest.
- Decision: retain current 4.3.1 vendor build; focus on regression tests and responsive toolbar behavior rather than upgrading or replacing the editor. Verify exact npm tarball integrity/provenance and changelog on the next vendor supply-chain audit.

References:
- https://www.habibiahmada.dev/
- https://www.habibiahmada.dev/projects
- https://www.npmjs.com/package/autumnnote-plus
- https://www.jsdelivr.com/package/npm/autumnnote-plus
- https://vueblocks.com/package/autumnnote-plus


## Runtime compatibility refresh — 2026-12-23

Official release pages now confirm the following targets for the next compatibility matrix:

| Component | Verified current stable | Relevant change | NovelForge action |
|---|---:|---|---|
| SillyTavern | 1.20.1 (20 Dec 2026) | 1.20.0 contains security fixes, private-address filtering and World Info character-filter format changes; 1.20.1 fixes an updater symlink-permission failure and otherwise matches 1.20.0 | Add 1.20.1 to compatibility tests. Back up World Info/lorebooks before upgrade; do not assume rollback to 1.19 can read the new filter format. Verify extension APIs and server plugin hooks before recommending upgrade. |
| KoboldCpp | 1.127 (21 Dec 2026) | Model/parser/tool-call fixes, Qwen4/Inkling2 improvements, PLE shard support, and Whisper/TTS/music additions; upstream also notes Vulkan and stable-diffusion refactors | Add 1.127 to backend smoke tests. Test OpenAI-compatible chat, streaming/cancel, structured output/grammar, context reporting, and the target Gemma 4 GGUF path. Do not treat new audio/image features as NovelForge requirements. |
| LM Studio | 0.4.32 (19 Dec 2026) | DeepSeek V4.1 reasoning/tool parsing, model sampling defaults, llama.cpp flash-attention/load-mode selection, NemoChonk templates and download reliability fixes | Add 0.4.32 to optional provider smoke tests; verify OpenAI-compatible endpoints, reasoning separation, sampling overrides and cancellation. User's installed version must be read from their machine before advising an upgrade. |

The SillyTavern 1.20.0 World Info format change is a data-compatibility concern, not merely a UI version bump. Preserve a backup and test NovelForge's Lorebook/World Info ACL boundary with the upgraded host. Keep the minimum supported version and latest tested version distinct in the compatibility matrix.

Official references:
- https://github.com/SillyTavern/SillyTavern/releases
- https://github.com/LostRuins/koboldcpp/releases
- https://lmstudio.ai/changelog/lmstudio


## AutumnNote Plus 4.3.2 follow-up — 2026-12-23

The upstream GitHub CHANGELOG identifies 4.3.2 (2026-12-11) as a maintenance release: no change to editor code, options, events, API or published package assets. It updates development tooling, restores a clean security audit (including ws override ranges, ESLint 10.16, Vitest 5/jsdom 31), and fixes flaky test teardown. NovelForge's vendored 4.3.1 UMD/CSS/official locale assets are byte-identical and safe to retain; vendor-manifest provenance has been advanced to 4.3.2 without changing asset SHA-256 or sizes. No new runtime behavior should be assumed from 4.3.2. Keep AutumnNote autoSave disabled and use NovelForge's explicit Candidate/SQLite lifecycle.


## AutumnNote Plus 4.3.2 — release-note confirmation

Upstream CHANGELOG entry [4.3.2] dated 2026-12-11 explicitly says there is no change to the editor code, options, events, API or published packages. It is a maintenance/dev-tooling release (dependency audit/toolchain and flaky test teardown). This supports retaining the already-vendored 4.3.1-built assets byte-for-byte while updating their vendor-manifest version provenance to 4.3.2; their recorded SHA-256 and sizes are intentionally unchanged. Source: https://github.com/habibiahmada/autumnnote-plus/blob/main/CHANGELOG.md#L175-L188.
