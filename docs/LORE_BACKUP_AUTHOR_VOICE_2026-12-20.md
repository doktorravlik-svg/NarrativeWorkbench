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
