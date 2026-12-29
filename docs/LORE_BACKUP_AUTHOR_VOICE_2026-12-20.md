# Lore, Backup and Author Voice Utilities — 2026-12-20

## Lore name generator

Added a local/offline name generator to the existing Lore Entity dialog. It does not call an LLM or an external service and does not save anything to Canon by itself. The author chooses one of five pools: Neutral, Slavic/Eastern, Nordic/Harsh, Melodic/Elvish, or Sci-Fi/Modern. The generated value is placed in the editable Name / Label field; the existing explicit Canon Proposal flow remains unchanged.

## Dormant Entities / Last Seen

Lore Audit now fetches the selected branch's ordered writing hierarchy and compares its latest five scenes with each entity's explicit `source_refs` from the continuity index. Entities with provenance but no reference in that recent scene window are listed with their last referenced scene and the distance in scenes. This is a provenance-based audit only: no semantic inference from prose is performed. If the hierarchy or scene order is unavailable, the dormant check is skipped and the audit explains why. The feature is advisory and does not alter entity status or Canon.

## One-click verified backup

The existing backend endpoint `GET /api/backup/download` already created a consistent SQLite online backup and validated SQLite integrity and foreign keys before streaming it. The UI controls existed but were not wired in `app.js`. Both Project → Download backup and Runtime Diagnostics → Download project backup now call the endpoint, download the verified `.db` attachment, display the filename, prevent duplicate clicks while active, and surface errors. Restore remains CLI-only and is not exposed in the live UI.

## Author Voice Drift Check

The project already stored an author voice sample in project metadata (up to 4,000 characters). Added a button to prepare a report-only Line Editor review against the selected Candidate. The prompt asks for evidence-based assessment of diction, rhythm, narrative distance, imagery, dialogue, emotional register and pacing, plus targeted revision directions. It does not rewrite the Candidate, change Canon, or auto-accept anything. The sample is supplied only as a style reference and is not treated as Canon.

## Localization and regression coverage

New labels and messages are localized in EN/RU/UK/DE/FR/JA/KO/ZH. Regression test `tests/test_block_c_lore_backup_voice.py` checks the UI wiring, offline generator pools, hierarchy-based dormant audit, backup route integration, voice-review safeguards and locale coverage. It is included in Adapter CI.

## Verification boundaries

The changes are committed to the existing work branch. They are not release-verified until exact-HEAD Adapter CI and Visual E2E complete. A live browser test should also verify backup download headers/filename and the populated branch dormant-scene window. No local Windows/KoboldCPP/Gemma generation test is implied by this feature block.


## Follow-up audit — populated project and Feature Registry

Latest exact-head Adapter CI (`50664341221`, HEAD `8c94669396c51fe2ca56e4148eaffd1c561e9471`) passed the existing Block C wiring/locale tests and verified SQLite backup/restore regression. This confirms the tested adapter contracts, not the complete populated UI workflows.

The current Block C regression test is primarily a source-level wiring guard. Additional browser coverage is still required for:
- a populated Lore registry with entity source references and a real recent-scene/dormant-entity result;
- downloading the backup from the UI and checking response filename/content, SQLite integrity and foreign keys;
- running Author Voice Drift Check with a saved project voice sample and a selected Candidate, then proving the Candidate and Canon remain unchanged.

The latest Visual E2E (`50664341222`) is 11/13. The Author Notes Audit and Quick Idea Inbox populated scenarios still fail before their UI list requests are issued. Both APIs return their fixtures when called directly, while the UI remains in its “Select a branch” empty state. A previous defensive Lore render guard did not fix this. Treat the populated UI validation as blocked until the branch restore/select lifecycle is instrumented and corrected.

Feature Registry finding: Lore and Agents currently have bind-time listeners but no `destroy()`; Workspace and Mentions likewise lack safe live teardown. Settings therefore correctly offers restart-deferred disable for these modules. Writer Block is a live-unload example with a `destroy()` contract and browser coverage. Do not add empty destroy methods: listeners, timers and observers must actually be removed or aborted. The DOM preflight currently checks only selectors explicitly declared by a registration, so required selectors still need broader registration coverage.

No manual Windows restore, Word/LibreOffice, PDF-reader or local KoboldCPP/Gemma test is implied by these CI results.

## Browser verification follow-up — 2026-12-21

The verified SQLite backup download now has a populated-project Playwright test in `tests/test_authoring_ui_visual_e2e.py`. It exercises both the Project-menu and Diagnostics download controls and asserts exactly one browser download per click. The test checks the HTTP attachment response and suggested filename, saves the downloaded file, then verifies `PRAGMA integrity_check = ok`, an empty `PRAGMA foreign_key_check`, the expected branch row and the NovelForge schema marker. This verifies the download path and SQLite snapshot; restore remains a separate offline CLI workflow.

## Populated Lore and Author Voice UI verification — 2026-12-21

- Populated Lore browser coverage seeds six ordered scenes with one entity referenced only in the first scene and another referenced in the latest scene. The audit verifies the older entity is marked dormant with its last-seen scene and age ("5 scenes ago"), while the recent entity is not reported as dormant. The registry row exposes its source-reference count.
- Author Voice Drift coverage loads a saved project voice sample and a selected Candidate, prepares the Line Editor prompt, then executes the real `/api/agent-roles/run` + `AgentRoleRunner` path with a deterministic mock provider client. It verifies an ephemeral report is rendered, the explicit Save Report action is not invoked, and the only POST is the role-run request. Candidate status/content/hash and branch state version remain unchanged. This validates backend orchestration and the report-only contract with a mock provider; a live LM Studio/KoboldCPP model smoke test remains separate.
- Visual E2E run `50749258778` passed 18/18 responsive UI tests and 6/6 provider catalog tests, including both scenarios. Adapter CI run `50749259025` passed 55/55 on code/test HEAD `a847b56d4e8ae2f1baad150f73ed043f7f697c23`.

- Final mock-backed Author Voice report E2E: Visual E2E `50750156598` passed the Author Voice report scenario; Adapter CI `50750156575` passed 55/55 on code/test HEAD `cdb5356227cde17d28248021bb26fa3dfefb8aeb`.
