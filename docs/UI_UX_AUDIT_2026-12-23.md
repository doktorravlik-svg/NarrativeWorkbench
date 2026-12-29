# NovelForge UI/UX Audit — 2026-12-23

## Scope and decision

This is a source-level product and accessibility review of the current NovelForge standalone Authoring Desk and SillyTavern-facing UI. It is not a claim of WCAG conformance or a replacement for browser, screen-reader and user testing.

**Decision: evolve the current UI, do not redesign it from scratch.** The application already has a substantial authoring surface: Navigator and Inspector panes, manuscript editor, candidate-first workflow, Focus/Zen mode, command palette, search, themes, Help/Settings/Presets, Plot Grid, character appearance heatmap, Corkboard, Timeline/Chronology, Branch Compare/Graph, Lore, continuity checks, diagnostics, export and provider controls. The current implementation is modular vanilla JS/CSS; a new UI framework or a second parallel navigation system would add weight and regressions without solving a demonstrated need.

## Current implementation findings

- `novelforge_runtime/web/index.html` is a single-page shell (946 lines at audit time) with dedicated module files under `novelforge_runtime/web/modules/`.
- Styling is layered: `style.css`, `modern-layer.css`, `companion.css`, `theme-refinement.css`, vendor AutumnNote styling and a media-gated `patch-mobile.css`.
- Existing themes include dark, paper, sepia and OLED. Existing CSS includes visible keyboard focus, reduced-motion handling, forced-colors adjustments, responsive layout rules and safe-area handling.
- The touch stylesheet sets form controls to 16px to avoid iOS focus zoom and expands some compact icon-button hit areas without changing layout geometry.
- Navigator includes non-drag Move Up / Move Down / Move To controls alongside drag reorder, which is the correct pattern to preserve.
- Visual E2E already checks 1440, 1024, 768 and 390 CSS-pixel viewports, page/pane overflow, writing-toolbar fit, AutumnNote toolbar behavior, editor minimum height and Scene save-row overlap. The successful run on code HEAD `529edc7a890e269d04a2ba3139148acaee5c59fb` is evidence for that HEAD only.
- Feature Registry preflight and module-specific UI tests already exist. Continue to extend those contracts rather than adding another UI bootstrap mechanism.

## UI defect fixed in this pass

The Plot Grid Character Appearance Heatmap contained English-only empty-state text, legend, matrix accessible name, character heading and cell labels despite eight shipped UI locales. It now uses the existing i18n dictionary and has localized entries for en, ru, uk, de, fr, ja, ko and zh.

Accessibility improvements:
- Added a semantic `<caption class="sr-only">` to the heatmap table.
- Empty cells now have a programmatic accessible name rather than exposing only a visual em dash.
- Cell detail text uses the locale template with character, chapter, total distinct scenes, POV scenes and Event Link scenes.
- The visible secondary cell detail (`POV n · Event Links n`) also uses a locale template; it is not left in English inside translated tables.
- Added regression coverage for locale completeness, placeholder parity and the accessible table structure.

Implementation commit: `b58c449221e9de5b4140c603a14ae6fa53b2cb39`. Exact-HEAD CI is now complete: Adapter + Windows run `51336881020` and Visual E2E run `51336881041` both passed on HEAD `568f613f02d5bdf2a3cb0fa5e95bc88074769631`.

## Comparable products and what to learn

### Novelcrafter

Its current feature catalogue and Write Interface documentation emphasize:
- a clean manuscript surface with Focus Mode;
- scene summary and scene settings close to the editor;
- story timeline and scene navigation;
- Codex entries with aliases, mentions and progressions;
- scene/character appearance review and planning views;
- split/pinned panels and editor formatting controls.

NovelForge already has counterparts for many of these concepts: Navigator, Lore/mentions, scene summaries/projections, timeline, Plot Grid/heatmap, corkboard, split panes and Focus/Zen. The gap is not a lack of top-level tabs. The useful lesson is *contextual proximity*: put the current scene's summary, status, POV and navigation actions near the writing surface without forcing the author to change views. Summary queue status can join that surface only after the durable queue is implemented.

### Sillytavern

Its UI customization documentation exposes user-controlled themes, display density/style choices, reduced motion and other performance-sensitive visual settings. NovelForge already supports multiple themes and reduced-motion CSS. A later density control may be useful, but it should be a small preference layered over existing tokens, not a new theme engine.

### Standards baseline

Use WCAG 2.2 AA as the acceptance target, not visual fashion:
- text contrast at least 4.5:1 for normal text and 3:1 for large text;
- do not use color as the only state signal;
- minimum pointer target size 24×24 CSS px subject to WCAG exceptions; 44×44 is a useful enhanced target where layout permits;
- keyboard operation, visible focus, focus not obscured, and alternatives to dragging;
- reflow/zoom without loss of content or functionality;
- reduced-motion and forced-colors support.

The existing CSS shows intent in several of these areas, but intent and a few viewport tests do not establish whole-app conformance. A dedicated audit is still required.

## Prioritized UI work

### P0 — reliability and accessibility regression

1. Run a keyboard-only matrix across command palette, Help, Settings, Presets, Confirm dialogs, popovers, menus and split-pane controls:
   - predictable Tab/Shift+Tab order;
   - Escape closes only the topmost dismissible surface;
   - focus returns to the invoking control;
   - no hidden/inert controls remain in the tab order;
   - focus is not hidden behind the sticky workspace footer or overlays.
2. Add Playwright scenarios for 320, 360, 390, 768, 1024 and 1440 CSS px, plus 200% browser zoom/reflow and 125%/150% Windows display scaling where the runner supports it.
3. Exercise EN/RU/UK and all shipped locale key parity, including long translated labels and CJK layout.
4. Keep the current responsive toolbar and pane-overflow assertions; do not weaken tests to make a visual regression pass.

### P1 — measurable WCAG 2.2 AA checks

1. Compute contrast ratios for normal/large text and control boundaries across dark, paper, sepia and OLED themes, including muted/status/disabled/placeholder text.
2. Verify focus indicator visibility and contrast against adjacent backgrounds; test forced-colors in a real browser.
3. Audit touch targets and spacing. The current invisible hit-area expansion must not create overlapping click targets or make neighboring buttons ambiguous.
4. Verify drag alternatives for every sortable/reorderable UI, not only the Navigator.
5. Test screen-reader semantics for tables, tree navigation, tabs, status messages, dialogs and live generation states.

### P2 — focused workflow improvements, only when validated

1. **Scene-at-a-glance strip:** current scene title, chapter breadcrumb, POV, accepted word count, summary freshness and save/generation status beside the editor. Reuse existing payloads and avoid a new request where possible.
2. **Summary lifecycle controls:** show pending/leased/retry/ready/stale/failed only after the 0.1.26 outbox and worker contract are stable. Regenerate/cancel/retry must be real task operations, never cosmetic buttons.
3. **World Info dry-run preview:** expose matched/skipped entries and reason codes only through an ACL-aware API that already filters scan text for the active POV.
4. **Density preference:** optional comfortable/compact spacing after user testing, stored as a UI preference and applied through existing CSS variables.
5. **Settings discoverability:** if the settings surface continues to grow, add grouped sections/search rather than adding more permanent toolbar buttons.

## Explicitly not recommended now

- Do not replace the current shell with React/Vue or a component framework merely to appear modern.
- Do not add a graph/canvas dependency for views already handled by native tables/SVG and simple DOM modules.
- Do not add a second Plot Grid request or duplicate the appearance heatmap in Checks.
- Do not surface sticky-lore controls until the backend has stable accepted-turn identity and invalidation semantics.
- Do not expose summary controls before the durable queue exists.
- Do not claim WCAG AA compliance until automated contrast checks and manual keyboard/screen-reader testing pass.

## Reference sources checked

- Novelcrafter feature overview: https://www.novelcrafter.com/features
- Novelcrafter Write Interface: https://www.novelcrafter.com/help/docs/write/the-write-interface
- Novelcrafter Codex: https://www.novelcrafter.com/features/codex
- SillyTavern UI Customization: https://docs.sillytavern.app/usage/core-concepts/uicustomization/
- W3C WCAG 2.2: https://www.w3.org/TR/WCAG22/


## 2026-12-23 — Recheck after responsive toolbar fixes and external research

The earlier reported layout defects were rechecked against the current branch source and the current Visual E2E assertions:

- Writing toolbar/language selector: CSS permits wrapping and full-row workspace controls; E2E checks the language selector minimum width and containment inside the toolbar.
- Revision parent label: `.revision-row` uses wrapping; helper text allows wrapping anywhere; E2E checks it remains within the row.
- AutumnNote toolbar: desktop retains wrapping; narrow viewports use a single horizontally scrollable strip; E2E checks overflow mode, height and minimum selector width.
- Scene/Canon save controls: E2E checks row overflow and pairwise overlap of action/status elements.

The latest research baseline code HEAD `cce815aa107519d6b027f0ba933971a1779ba902` passed Adapter CI and UI Visual E2E. This verifies the current tested scenarios, not all device/browser combinations or WCAG conformance. No framework rewrite or duplicate navigation/panel is justified.

### New evidence and focused UI direction

Novelcrafter's current Write interface keeps scene summary, POV, word count, scene settings and timeline close to the manuscript. This supports a contextual Scene-at-a-glance strip rather than another permanent tab. The strip should reuse existing payloads and display only real accepted/canonical state: chapter breadcrumb, POV, accepted word count, summary freshness and save/generation status. Do not expose queue controls until real task operations are wired.

Quillgon and Novel Studio reinforce evidence-bearing impact previews, setup/payoff tracking, context budgets and populated reference projects. Apply these ideas to existing SQLite dependencies/Events/Ledger; do not introduce a second graph/database or mandatory agent pipeline.

### Accessibility/tooling additions to evaluate

- axe-core 4.14.1 may be evaluated as a development/test-only Playwright helper. It must not ship to users or be loaded from a CDN. Automated results are partial and do not replace keyboard, screen-reader, zoom/reflow, forced-colors and manual contrast checks.
- Add 320px/360px viewport reflow and 200% zoom checks. Keep the existing 390/768/1024/1440 matrix and do not relax overflow/overlap assertions.
- WCAG 2.2 AA is the target, including 1.4.10 Reflow, 2.4.11 Focus Not Obscured, 2.5.7 Dragging Movements and 2.5.8 Target Size.

### Vendor update candidates (2026-12-23)

- Marked: local 18.4.0; upstream 18.4.4. Update only after verifying the exact UMD artifact, hash and Markdown/XSS regressions.
- DOMPurify: local 3.5.1; upstream 3.5.2. Treat as a security-priority update; verify exact minified asset, license and hostile markup tests.
- Lucide: local sprite metadata 1.92.0; upstream package 1.95.0. Import only needed SVG assets, keep the static sprite and no runtime dependency.
- SortableJS 1.15.7 is current. Keep lazy loading and non-drag/keyboard alternatives.
- AutumnNote Plus 4.3.1: no newer release confirmed in checked public sources; hold.

Exact package artifacts, SHA-256/SRI and license notices must be updated together; never change manifest labels alone. Full research and sources: `docs/EXTERNAL_RESEARCH_REFRESH_2026-12-23.md`.


## Additional narrow viewport coverage — 2026-12-23

The visual E2E matrix now also exercises 360×800 and 320×720. These run the existing workspace overflow, writing toolbar/language selector, revision parent label, AutumnNote toolbar and Scene save-row overlap checks. Passing this matrix is a 320 CSS-pixel reflow signal only; it does not replace 200% zoom, keyboard, forced-colors, reduced-motion or assistive-technology testing.


## Exact-HEAD responsive verification — 2026-12-23

The updated visual regression suite passed on code/test HEAD 52a58118813e48a52b9dd98bab80a254f9251a74 (GitHub Actions run 51372351590). It exercised 1440×900, 1024×768, 768×900, 390×844, 360×800 and 320×720, including the existing checks for workspace overflow, writing toolbar/language selector, revision parent label, AutumnNote toolbar and Scene save-row overlap. This confirms the automated geometry assertions at those viewport sizes; it is not a full WCAG 2.2 AA conformance claim.


## Scene-at-a-glance strip — 2026-12-23

Added a compact, read-only second row to the Scene HUD. It shows the parent chapter, accepted Draft word count, loaded Candidate count and whether the editor has unsaved changes. Values derive from the active hierarchy cache, already-loaded Draft list and shared editor state; there is no new API request and no second save mechanism. The auto-fit grid wraps on narrow widths. Summary freshness is deliberately not shown until the UI has a reliable source/projection freshness field.


## Scene-at-a-glance narrow-screen E2E result — 2026-12-23

The new Playwright regression opens the Scene HUD and checks its four context cells at 320×844, 360×844 and 390×844. It asserts that the document has no horizontal overflow and every context cell remains inside the HUD bounds. Exact-HEAD UI Visual E2E run 51375729937 passed on 21daefd6895a20df99375b4fbc43b426175f117a. This is a focused layout regression, not a full accessibility certification.


The unsaved-edit value is refreshed through a delegated document input listener rather than a direct reference to AutumnNote's generated editable node. This remains valid if the editor rebuilds its editable root after a toolbar language switch. The static UI contract check passed in Adapter CI run 51376549611; visual geometry passed in UI E2E run 51376549598, both on code/test HEAD 04efb4d20e77618bd31f518ae4c642f527cf0399.
