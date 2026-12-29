# Review recommendations 3 — audit and implementation log (2026-12-22)

Source: user-provided `ревью и рекомендаций3.txt` (1,306 lines). This is an implementation ledger, not an assertion that every claim in the source is correct. Each remaining item must be checked against the current branch and reproduced before code changes.

## Confirmed and implemented in this pass

| Area | Verified defect | Change |
|---|---|---|
| `lore.js` | `POST /api/drafts/manual` is wrapped as `{ok: true, draft: ...}`; both initial-anchor paths read the UID from the wrong level. | Read `createdDraft.draft.draft_uid`, retaining the direct-field fallback for compatibility. |
| `continuity.js` | `bind()` dereferenced five optional buttons unconditionally and could abort module binding when an optional control was absent. | Guard each control before assigning its handler. |
| `scenehud.js` | JavaScript `\\b` is ASCII-centric and fails to detect many Cyrillic/Ukrainian names. | Use Unicode letter/mark/number boundaries without lookbehind. |
| `highlights.js` | Text flattening inserted separators at inline wrappers, splitting phrases; synonym search stopped after a prefix match inside a longer word. | Add separators only when the nearest block ancestor changes; continue scanning until a whole-word occurrence is found. |
| `dom.js` | Shared prompt dialog could be opened twice; Enter/Escape could reuse stale `returnValue`; form submission by Enter did not reliably mark confirmation. | Guard re-entry, clear `returnValue`, set it on form submit, and remove close/submit listeners on completion. |
| `plotgrid.js` | Matrix emitted a new row per character per chapter and omitted no-POV scenes in chapters that also contained POV scenes. | Render one row per unique POV across all chapters plus a dedicated no-POV row. Keep scene/event/hanging-thread badges in their chapter cells. |
| `app.js` | Context Inspector passed HTML-escaped strings into `textContent`, showing entities literally; Author Voice Sample could not be cleared and left hierarchy metadata stale. | Use raw strings with `textContent`; save empty voice sample as an explicit clear, update the in-memory project metadata cache, and guard concurrent saves. |
| `app.js` | Three-variant generation used a base cancellation UID instead of the active per-variant UID and allowed repeated clicks. | Lock the button, enable cancellation, track each actual request UID, record prompt history, and propagate final truncation metadata to Continue. |

## Still open — must be verified before implementation

### App state, generation and navigation
- `app.js`: double escaping in Context Inspector text nodes; Author Voice Sample clear/save/cache/version behavior; 3-variant generation lock and per-variant cancellation UID; prompt history and truncated continuation metadata; language-switch preservation of unsaved note/beat/continuity fields; navigation epoch fencing for async reloads; editor language application after dirty-buffer resolution; reset of Context Inspector mutes on branch/target change; planner-vector timeout and cancellation.
- `editor.js`: restored-buffer race against initial draft loading; caret/selection offsets across inline markup and block boundaries; split-anchor behavior; paragraph handling for soft breaks.
- `navigator.js`: book-goal validation; quick-idea mutation locks; unsaved-buffer confirmation before branch/target changes; drag/drop inside-vs-before semantics; target types unsupported by draft listing; breadcrumbs after rename; restored UI target normalization.
- `workspace.js`: resize pointer-cancel cleanup, animation-frame batching, saved-vs-temporary pane widths and absent-handle guards.

### Lore, Canon, writing and checks
- `lore.js`: event-reference validation (entity UID must not be used as event ref); stable round-trip of structured entity metadata instead of concatenating opaque `cause` strings; async polling bounds/navigation fencing; submit lock and branch snapshot fencing.
- `canon.js`, `agents.js`, `sceneblueprint.js`: bounded polling with cancellation; pipeline report retention by role; safe report-save lifecycle; surrogate-safe prompt truncation; busy guards for candidate/template actions; large reports rendered in a proper report panel rather than a status line.
- `details.js`: blank summary reason validation; lock metadata/continuity/outline writes; avoid redundant timeline fetches; use the already-loaded state version when valid.
- `findreplace.js`: regex preview must not be silently narrowed by literal FTS search; expose truncated result counts; invalidate previews when all relevant controls change; guard apply before opening confirmation; report per-target failures; Unicode regex flag and replacement-group semantics.
- `rewrite.js`: caret occurrence/Markdown offset mapping; ensure parent draft and base text still match after LLM response; add cancellation only if the existing backend contract is confirmed.
- `receipts.js` / `entities.js`: sequence-fence overlapping opens, await navigation completion rather than polling a stale target, add lifecycle cleanup, and close popovers on outside clicks without stealing focus.
- `branchcompare.js`: preserve choices when switching display mode; distinguish absent rows from intentionally blank rows.
- `relationshipmatrix.js`, `tensioncurve.js`, `semanticsearch.js`, `branchgraph.js`, `exportreadiness.js`: branch/target lifecycle refresh and stale-result clearing.
- `corkboard.js`: cross-chapter drag/drop only after defining Sortable group and backend parent-change invariants.
- `worldinfo.js`: branch-bound preview state and single parse of imported JSON.
- `statusboard.js` / `settings.js`: preserve model identity and test-failure state; avoid probing every provider on unrelated settings visits; verified backup download error handling; avoid destructive overwrite of an existing custom profile.
- `api.js`: explicit same-origin credentials and bounded diagnostics requests; preserve useful server messages for 4xx/429 errors.
- `import.js`, `markdown.js`, `export.js`, `dom.js`: import-mode preview invalidation, Ruby restoration in code blocks, Unicode filename path, and dialog tests beyond the fixes above.

### CSS and accessibility
- Audit duplicated UI consistency rules across `style.css` and `modern-layer.css`; remove only after comparing selector intent and visual snapshots.
- Reconcile `theme-refinement.css` overrides with OKLCH/fallback tokens; do not delete fallback palettes without checking supported browsers and contrast.
- Test sticky inspector headings with `overflow:auto` and container queries on Chromium/Safari; prefer a non-negative sticky offset if reproducible.
- Fix mobile AutumnNote toolbar height/safe-area interaction only after checking actual cascade and device emulation. Safe-area padding belongs at the viewport edge, not automatically on a top toolbar.
- Review `content-visibility:auto` on long report accordions for find-in-page, focus and scroll stability.

### Runtime, SQLite and performance
- Verify the proposed `BranchMixin.cherry_pick_scene` accepted-draft archival against current trigger, state-pointer, branch-isolation and transaction contracts before adoption. The supplied snippet is not yet accepted as a safe patch.
- Benchmark AnalyticsMixin N+1 paths and AgentReport stale checks with query-count tests before batching.
- Consider `PRAGMA optimize` / quarantine retention only with lifecycle, concurrency and recovery tests; do not add unbounded cleanup at `close()`.
- Keep the existing deterministic context ordering work; measure actual prompt/KV stability before further reordering.
- Use event delegation and requestAnimationFrame only where profiling or listener-count tests show a benefit; do not mechanically rewrite stable modules.

## Important cautions about the source recommendations

- The source mixes reproducible-looking code observations with hypotheses (browser jitter, mobile safe-area behavior, memory leaks, stale responses, and some security claims). These are not confirmed solely by the text.
- The proposed Plot Grid replacement was adapted to the current module API rather than copied verbatim.
- The proposed dialog replacement was adapted to the existing `dom.js` helper contract; no new `dialog_safe.js` file was introduced.
- The supplied cherry-pick SQL is not applied: accepted-draft status and `writing_object_state.accepted_draft_uid` are coupled to database triggers and must be handled atomically under the current storage contract.
- No dependency, server framework, schema migration, or second canonical store was introduced.

## Verification status

- The source fixes above are committed to the working PR branch.
- Adapter push workflow for source commit `fff5d67367a55ff89ace89d7b42d4348031d280d` **PASS** (run `51071109555`).
- Adapter PR workflow for PR-head `c5488fecf6a931a09faa8bb0ab0cab475975b913` **PASS** (run `51071234132`): targeted review regressions, JavaScript syntax, full regression suite, compatibility checker and contract smoke all passed.
- Visual E2E for the same PR-head **PASS** (run `51071234270`).
- An earlier run (`51070229537`) failed only because a static test asserted the old direct Continuity binding syntax. The test was updated to assert the new guarded binding contract; the later Adapter push and PR runs passed.
- No merge was performed.
- Next priority: add focused behavior-level browser regressions for dialog Enter/Escape/re-entry, Lore empty-branch anchor creation, Unicode Scene HUD matching, inline-wrapped highlight phrases, and Plot Grid mixed/no-POV rows; then address remaining stale-navigation and editor lifecycle findings.


## Follow-up implementation — Find & Replace and Quick Idea lifecycle (2026-12-22)

| Area | Confirmed issue | Change |
|---|---|---|
| `findreplace.js` | Global regex syntax was sent to the FTS literal search endpoint, which cannot guarantee regex-complete results. | Global regex preview now fails closed with an explicit explanation; local-buffer regex remains available and uses Unicode-aware matching. |
| `findreplace.js` | Apply could use preview rows after Find, Replace, whole-word, regex, freeform scope, or branch had changed. | Snapshot preview options and branch; reject Apply unless current Find/Replace/options/branch still match the preview. All relevant control changes invalidate the preview and advance the preview sequence. |
| `findreplace.js` | Search results could hit the fixed 100-result cap without warning; Apply could be clicked repeatedly while confirmation/writes were in flight. | Disclose a capped result set, use a single-flight Apply lock from confirmation through writes, and keep Apply disabled while active. |

Quick Idea Inbox capture, promotion, archive, and restore now share a client-side single-flight guard. Visible action controls are disabled while a mutation is active; the shared guard also protects newly rendered controls during a refresh. This is a UI duplicate-submit guard, not a replacement for the Adapter's SQLite concurrency/version checks.

The following findings remain open rather than being claimed fixed: regex-complete global search requires a backend search contract capable of enumerating candidates without an FTS-literal prefilter; Find & Replace per-target error details and exact result-count semantics need a behavioral test; Navigator book-goal validation, drag/drop semantics, restored target normalization and rename breadcrumb refresh still require separate reproduction and tests.


### CI correction note

The first workflow attempt caught a Python syntax error in the newly appended regression test comments (JavaScript-style `//` in a Python file), not in the application modules. The comments were corrected to Python `#` syntax. The failed run is retained as a real intermediate failure; the corrected exact-HEAD workflow must pass before this block is marked verified.


### Localization and exact-head verification gate

The first corrected code run reached the UI i18n tests and found three new Find & Replace status keys missing from locale dictionaries. Added `globalRegexUnsupported`, `previewStale`, and `previewTruncated` to EN/RU/UK/DE/FR/JA/KO/ZH. The branch is not marked verified until the full Adapter Push + PR and Visual E2E workflows pass on the final branch HEAD.


## App Lifecycle follow-up — language/details refresh (2026-12-22)

| Area | Confirmed risk | Change |
|---|---|---|
| `app.js:setLang()` | A language-triggered `loadDetails()` refresh rebuilds Notes/Beats lists and could erase text currently being composed in the Note/Beat entry controls. | Include `noteType`, `noteContent`, `beatType`, and `beatContent` in the form snapshot/restore set. Restore only untouched fields and only for the latest language refresh in the same navigation context. |
| `details.js:loadDetails()` | Two details refreshes for the same branch/target could resolve out of order; navigation-context checks alone do not distinguish them. | Add a monotonically increasing request sequence and discard stale success/failure paths. Recheck after the awaited Character Arc load before writing the remaining detail UI. |

The latest previous block's CI completed successfully on HEAD `8c219dc7`: Adapter Push `51081584415`, Adapter PR `51081606591`, Visual E2E `51081606522` (all success). The current App Lifecycle changes are in a new commit and require their own exact-HEAD CI.


## Navigator/editor lifecycle follow-up — stale restore and hierarchy responses (2026-12-22)

| Area | Risk | Change |
|---|---|---|
| `editor.js:attemptRestoreEditorBuffer()` | A restore confirmation for target A could remain open while navigation moved to target B. The global in-flight guard caused B's restore attempt to return immediately; after A closed, B's saved buffer was never offered. | Retain the latest pending navigation context while a prompt is active. After the old prompt closes, retry restoration only when the pending context still matches the active navigation epoch. The old prompt still cannot apply content to a stale target. |
| `navigator.js:loadHierarchy()` | Two refreshes for the same branch could resolve out of order and let the older response replace the newer tree. | Add a monotonic hierarchy-load sequence in addition to the branch snapshot check. |
| `navigator.js:setBookGoal()` | A delayed goal dialog could write a localStorage entry for a book removed while the dialog was open. | Revalidate the book against the active hierarchy cache after the dialog returns and before writing. |

Added static regression assertions for these cases. No server schema or dependency changes. Rename/Breadcrumb editing is not present in the reviewed Navigator UI path, so no speculative rename behavior was added. Full exact-HEAD CI is required before marking this block verified.


## Follow-up behavioral acceptance gates — 2026-12-22

The recent source-level lifecycle assertions are useful guards but are not substitutes for behavior-level evidence. Keep these items open:

1. Rapid Freeform → Chapter → Scene buffer switching while a restore dialog is pending, including latest-navigation-wins, independent storage keys, stale-dialog isolation and dirty-baseline preservation.
2. Book Goal persistence after Book archive/restore, including branch/book scope and a delayed goal dialog racing with archive.
3. Navigator refresh after add/move/archive/restore of chapters and scenes, including active target/breadcrumb/progress refresh and out-of-order hierarchy responses.
4. Find & Replace with mixed successful/failed target reads and writes, exact per-target/aggregate counts, result-cap disclosure, stale-preview rejection, single-flight Apply, and verification that successful writes create Candidates while accepted text remains unchanged.
5. Local replacement semantics for Unicode and replacement groups; global regex remains fail-closed because the current FTS search contract cannot promise complete regex candidate enumeration.

Evidence currently available is partial:
- Static assertions exist in tests/test_authoring_ui_js.py for queued buffer restoration, hierarchy request sequencing, Book Goal target revalidation, preview invalidation and Apply locking.
- Populated Book Progress Playwright coverage checks accepted-only counts and branch isolation, but not book archive/restore.
- Existing lifecycle and Find & Replace wiring checks do not exercise the combined race/partial-failure scenarios above.
- No exact-head Visual E2E result has yet been identified for these new behavioral acceptance gates. Do not claim them as passed.


## 2026-12-22 — Find & Replace behavioral test implementation

Added a real-browser test, `test_find_replace_preview_counts_and_partial_apply_are_behavioral`, which drives the exported production `createFindReplaceFeature` in Chromium with a controlled API boundary. The fixture includes Scene, Chapter and Freeform targets; one draft-read failure; exact accepted-text occurrence assertions; a successful Candidate write and a failed Candidate write; and checks the created Candidate's replacement content and accepted parent UID. The Freeform checkbox is explicitly enabled in the fixture. Adapter push/PR workflows did run and passed for the initial behavioral-test commit, but its dedicated Visual E2E run was cancelled; the later fixture-correction commit has Adapter push success only. The test has not been confirmed in a successful Visual E2E run and remains pending verification. This does not close the other lifecycle acceptance gates.


## 2026-12-22 — Find & Replace CI status correction

The earlier note that GitHub Actions returned no run was too broad. The behavioral-test commit `2cfda7754ae2c8ec7e7663547a2735745f2621dd` did receive successful Adapter push (`51102653606`) and Adapter PR (`51102672964`) runs, but its dedicated Visual E2E run (`51102672297`) was cancelled. The fixture correction commit `aa41ab1442358c962e1d3ed7aa7b3524bb6d8323` received successful Adapter push run `51102737831`; this does not establish that the browser test executed. Therefore the test remains pending, and no lifecycle acceptance gate is closed by these Adapter-only results.


## 2026-12-22 — Latest-wins editor buffer restore regression

Added `test_editor_buffer_restore_latest_wins_across_freeform_chapter_scene` to the real Chromium Visual E2E suite. The test imports production `createEditor` and exercises `attemptRestoreEditorBuffer()` with a held Freeform confirmation while the active target changes through Chapter to Scene. It asserts that the stale confirmation cannot apply Freeform content to Scene, that only the latest pending target is prompted, that Scene's pre-restore baseline remains intact, and that all three target-specific localStorage buffers remain isolated. This test is added but not yet executed successfully in exact-head Visual E2E.

The Book Goal archive/restore request has a prerequisite gap: current Navigator `changeWritingLifecycle()` explicitly accepts only `scene` and `chapter`; it does not expose book-level archive/restore. Existing book goal storage is branch/book scoped, but that is not evidence of persistence across a book lifecycle that the UI/API currently does not support. Keep this acceptance gate open rather than simulating a nonexistent operation.


## 2026-12-22 — Navigator chapter archive/restore browser regression

Added `test_navigator_refreshes_after_chapter_archive_restore`. This test uses a real temporary SQLite Adapter, the production loopback server, and Chromium. It builds a Book → Chapter → Scene hierarchy with accepted Scene text; drives the actual Navigator Archive and Restore controls and required reason dialogs; checks the chapter/scene disappear from and return to the active hierarchy; checks the Archived section; verifies the Book Goal control/progress remains available; and confirms accepted-text totals and SQLite foreign-key integrity after restore. The test is added but awaits exact-final-HEAD Visual E2E.

Scope clarification: this test exercises Chapter archive/restore only. Current `changeWritingLifecycle()` and Navigator action controls accept Scene and Chapter, not Book. Book Goal persistence across Book archive/restore remains an open feature gap, not a verified scenario.


## 2026-12-22 — Visual E2E fixture triage

Visual E2E run `51105339665` executed 23 UI tests. The Adapter-backed Navigator chapter archive/restore test passed. The editor-buffer test errored due to a test-only `NF_I18N` stub missing the `t()` function expected by production editor code. The Find & Replace behavioral test failed because the fixture locale did not define `findReplace.occurrences`, so the production fallback retained the literal `{count}` placeholder. Added the missing `t` stub and occurrence translation in commit `4a1fc041c35fc195c854f88e2163c67ec4336390`. These are fixture corrections only; both tests await successful exact-head rerun.


## 2026-12-22 — Exact-HEAD verification correction and closure

The prior sections above contain historical pending notes written before the fixture-corrected Visual E2E rerun. They are superseded by this section for current status.

- Exact PR HEAD: `250d4ce60881473f8177401d053ef390e4dd1b6a`.
- Visual E2E run `51105908534`, job `157817471715`: **SUCCESS**. Log confirms `Ran 23 tests ... OK` and a second provider/VRAM group `Ran 6 tests ... OK`.
- Confirmed passing named tests: `test_editor_buffer_restore_latest_navigation_wins_across_freeform_chapter_scene`, `test_find_replace_preview_counts_and_partial_apply_are_behavioral`, and `test_navigator_refreshes_after_chapter_archive_restore`.
- Adapter + Strict Contract run `51105908572`: **SUCCESS**; all workflow steps completed successfully, including full regression, compatibility checker and contract smoke check.
- The earlier Visual E2E run `51105339665` had fixture failures; both were corrected in commit `4a1fc041c35fc195c854f88e2163c67ec4336390`. The exact-HEAD rerun now executes both affected tests successfully. Do not revisit those fixture failures unless a new run reproduces them.

### Closed for this PR HEAD
1. Latest-wins Freeform/Chapter/Scene editor-buffer restoration browser scenario, including stale prompt isolation, target-specific storage, latest Scene restoration and dirty-baseline preservation.
2. Find & Replace behavioral scenario across Scene/Chapter/Freeform with partial read/write failures, exact accepted-text match display, successful Candidate creation, failed write reporting, Candidate content and parent UID.
3. Navigator populated Chapter + child Scene archive/restore via real UI with hierarchy refresh, Book Goal control presence, accepted-word progress restoration and SQLite FK integrity.
4. Exact-HEAD Adapter/Strict Contract and Visual E2E workflow gates.

### Remaining work (not covered by these passes)
- Book archive/restore and Book Goal persistence through that lifecycle: unsupported because Navigator lifecycle accepts only Scene and Chapter. Treat as a product feature gap.
- Broader Navigator add/move/reorder and mixed Scene/Chapter structural lifecycle behavior, branch-switch/breadcrumb/active-target/progress refresh, and full stale-response race matrix.
- Find & Replace stale-preview, single-flight concurrency, zero-match/capped result behavior, Unicode/whole-word/replacement-group semantics and branch-version/error detail assertions. Global regex remains fail-closed until backend enumeration is complete.
- P1 cross-process provider/profile JSON locking, token-usage journal retention, safe stale-WAL restore design.
- P2 production FTS5 trigram index/backfill/ACL/integrity work; snowballstemmer corpus benchmark; Pydantic remains deferred.
- Individually named behavior-level browser tests for dialog, Lore, Unicode HUD, Highlights and Plot Grid edge cases.

No PR merge was performed and `main` was not changed. The authoritative task ledger is maintained in `PLAN2.md`; do not append contradictory pending status for the three closed browser tests.


## 2026-12-22 — Later CI confirmation

The subsequent exact commit `c8c4dafe0bdfc5d5eed0c50dfc54fa5e992509a5` also has successful Adapter 0.1.22 + Strict Contract run `51107982885` (job `157820407355`) and Visual E2E run `51107983010` (job `157820411049`). The Adapter job's listed regression, compatibility and contract steps all succeeded; the Visual E2E job's responsive UI and provider/VRAM suites succeeded. This later run confirms CI only and does not close the remaining feature/edge-case backlog. See the latest ledger in `PLAN2.md`.


## 2026-12-22 — Proposed character appearance heatmap review

The suggested `appearance_heatmap.js` is a good optional Plot Grid extension, but the supplied implementation should not be copied verbatim. The current Plot Grid aggregate already exposes chapter/scene hierarchy, explicit Event Linking rows and the branch character UID list, so a client-side view can reuse the existing response without another request. The proposed loop double-counts a character when the same scene is both POV and event-linked, and it counts multiple event links as multiple appearances. The correct primary metric is distinct scenes per character/chapter, with POV and Event Link scene counts shown separately. Event Links are declared associations and must not be described as verified physical appearances or inferred prose mentions. Display names can be included as an additive label map in the same payload with UID fallback; keep the existing `characters` string list compatible.

Decision: implement later as a read-only, collapsible Plot Grid subview with a legend, accessible empty state, responsive scrolling and browser tests for deduplication, POV-only, link-only, both, orphan links, empty data and label fallback. No new endpoint, database table, model inference or Checks panel is warranted. This is a design assessment only; implementation and CI are not claimed. See the authoritative task criteria in `PLAN2.md`.


## 2026-12-22 — P1 storage concurrency follow-up (implementation pending CI)

Implemented a first cross-process storage hardening pass:
- Added shared stdlib lock/atomic-write utility in `novelforge_runtime/file_lock.py` (POSIX `flock`, Windows `msvcrt.locking`, bounded wait and stable sibling lock file).
- Provider JSON save and all read-modify-write mutators now serialize under the same lock and use atomic replacement.
- Runtime Profile save/delete now serialize the complete read-modify-write operation and use atomic replacement.
- Token-usage append and summary snapshot now share a process lock. Added a configurable bounded JSONL retention policy (`NOVELFORGE_TOKEN_USAGE_MAX_BYTES`, default 5 MiB, minimum 64 KiB) that keeps complete valid recent records.
- Added spawned-process regression coverage in `tests/test_file_lock.py` for provider/profile lost-update races, telemetry append integrity and retention.

This is implementation evidence only. Exact-head test execution is pending. Windows-specific lock behavior still requires CI evidence. SQLite restore remains fail-closed on WAL/SHM sidecars; no stale-sidecar deletion was introduced. RuntimeDiagnostics journal is not covered by this change. The authoritative checklist is in `PLAN2.md`.


### Exact-HEAD verification update

The first POSIX implementation pass is verified at PR HEAD `b28eab28538ac8a23f8a578174643cfa9f4a78d5`:
- Adapter push `51135982480`: **SUCCESS**.
- Adapter PR `51135997921`: **SUCCESS**.
- The new cross-process provider/profile/telemetry test step passed in both runs.
- Visual E2E `51135997770`: **SUCCESS**.

Windows locking is not yet verified because the Adapter jobs run on Ubuntu. SQLite sidecar recovery remains open; RuntimeDiagnostics is not covered. Refer to PLAN2.md for the authoritative remaining gates.


### Windows verification gate

Added a dedicated Windows CI job (`windows-latest`, Python 3.13) for the cross-process storage tests and Runtime Profile tests. This is intended to exercise the `msvcrt.locking` implementation; its exact-HEAD result is pending. Cross-platform closure is not claimed until that job passes.


### Windows backend verified

The dedicated Windows job `157921212485` in PR workflow `51136657659` completed **SUCCESS** on `windows-latest` / Python 3.13. The process-lock, concurrent provider/profile/telemetry, retention and profile tests passed, providing direct coverage for `msvcrt.locking`. The Linux Adapter job from that workflow was still in progress when this note was added; its final status is tracked separately in PLAN2.md.


### 2026-12-22 — Character Appearance Heatmap implementation (exact-HEAD CI pending)

- Added an optional, collapsed-by-default Plot Grid subview rendered from the existing `/api/plot-grid` response; no additional request, endpoint, storage, inference or dependency.
- Backend adds an additive `character_labels` map while preserving the existing `characters` UID array. Missing display names fall back to the UID.
- Heatmap aggregates distinct scenes per character/chapter. POV scenes and explicit Event Link scenes are shown separately; set-based aggregation deduplicates repeated links and overlap in the same scene. Orphan links and links to scenes outside the current hierarchy are ignored.
- Wording explicitly identifies this as declared scene presence, not verified physical appearance in prose. Includes a legend, empty state, keyboard-focusable scrolling and native disclosure control.
- Added browser coverage for POV plus duplicate Event Link deduplication and empty-state rendering, and backend assertions for additive character labels. Exact-head Adapter and Visual E2E runs are required before marking this implementation verified.


**Validation note:** the first CI attempt on the initial heatmap commit exposed a malformed Python return line in the additive `character_labels` payload (Adapter import failed before tests). The return block was corrected in a follow-up commit, and coverage was expanded for link-only characters, duplicate Event Links and orphan links. The failed run is not evidence against the corrected HEAD; exact-HEAD CI remains unverified because no workflow run has yet appeared for the corrected branch head.


## 2026-12-22 — Heatmap exact-HEAD CI close-out

Corrected Heatmap HEAD `2840cf158b3da7aaa74e685854a03d568d47b8b7` passed Adapter PR run `51147178670` (job `157957848148`), Visual E2E PR run `51147178657` (job `157958049925`) and Adapter push run `51147167022`. The Windows cross-process storage job, Adapter/Strict Contract and Visual E2E all completed successfully on that exact HEAD. This supersedes earlier pending-CI statements in this file.

## 2026-12-22 — RuntimeDiagnostics JSONL process-safety implementation (CI pending)

- Replaced process-local lock with the shared inter-process file lock around append, rotation and snapshot reads.
- Preserved the allowlist and endpoint-path redaction; lock/filesystem failures remain best-effort and must not interrupt authoring.
- Added six-process / 150-row append test and bounded valid-JSONL rotation test; wired Linux Adapter and Windows CI.
- Exact-HEAD CI is pending. SQLite WAL/SHM restore remains fail-closed; no sidecar deletion or automatic recovery was introduced.


## 2026-12-22 — RuntimeDiagnostics exact-HEAD CI close-out

Exact HEAD `4763d45fca2d653867df345fc214e2ae9484bf3e` passed Adapter PR run `51149062165` (Linux Adapter job `157964419817` and Windows storage job `157964419129`), Adapter push `51149054983`, and Visual E2E PR run `51149062193`. The Linux process-safe RuntimeDiagnostics step succeeded; Windows executed the diagnostics multiprocessing/rotation tests. Later commits need their own exact-HEAD verification.

## 2026-12-22 — SQLite restore safety boundary

Restore refuses if target `-wal` or `-shm` exists; neither may be deleted automatically. This is not a complete live-owner detector: an idle open SQLite connection may have no sidecars. Until every Adapter database lifecycle path participates in a reviewed maintenance-ownership protocol, restore must be performed only after all NovelForge processes are closed. Regression tests now assert both sidecar variants remain untouched and the target DB is not replaced.


## 2026-12-22 — SQLite lifecycle audit and online-backup test

The canonical open/close path was traced through Adapter.__init__, SQLiteStore, SchemaMixin migrations and Adapter.close(). The store owns one connection, enables WAL and uses its per-connection re-entrant lock for transactions and close. The standalone CLI backup path uses SQLite's online backup API directly; restore is a separate explicitly confirmed command.

Added test_online_backup_works_while_adapter_connection_remains_open to cover the online-backup promise while a live Adapter connection exists, including isolation from subsequent source writes. Exact-HEAD CI is pending.

No unsafe restore protocol was introduced. The WAL/SHM existence check remains a conservative guard, not proof that no live process owns the DB. A process-wide exclusive lock held by every Adapter would break legitimate concurrent authoring; a correct shared-reader/exclusive-maintenance protocol requires a dedicated cross-platform design covering all open/close entry points. Until then, require all NovelForge processes to be closed before restore and never remove sidecars automatically.

## External memory architecture review

Compared Cairn Memory, Summaryception, Memory Graph and DeepLore with the existing SQLite schema and Context Builder. The main reusable ideas are source-aware hierarchical summaries, non-blocking background extraction with stale-result rejection, extraction-only filtering of service markup, and branch-local sticky Lorebook activation. Existing NovelForge already has message/swipe/revision provenance, branch lifecycle invalidation, L1-L6 context, POV ACL and deterministic prompt ordering. The current World Info path does not implement sticky/cooldown/delay/probability/recursion; current summaries are chapter/arc/global, not per-message recursive layers; no durable extraction queue exists. No schema change was made: exact turn identity, queue lifecycle, summary lineage and ST entry identity must be specified first. Detailed decisions and P0-P3 implementation order: `docs/MEMORY_ARCHITECTURE_REVIEW_2026-12-22.md`.

The online-backup regression added on code HEAD `173dcd25327792dbd92fef3559671d13b2bd7409` passed exact-HEAD CI: Adapter + Strict Contract PR run 51154933318, Visual E2E PR run 51154933302 and Adapter push run 51154921786. Subsequent commits in this documentation-only review still require their own CI run.
