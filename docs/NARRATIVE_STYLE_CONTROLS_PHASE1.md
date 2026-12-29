# Narrative Style / Genre controls — phase 1

## What is implemented

The Generate panel now has an author-controlled Narrative style & genre section. It exposes:
- 15 literary presentation styles already represented in the preset catalog;
- 15 genre labels from the current genre expansion;
- tone and guidance intensity;
- 11 prose dimensions (POV distance, description/dialogue density, sentence rhythm, pacing, sensory detail, interiority, metaphor density, formality, emotional restraint, show/tell balance);
- a bounded custom author note (1200 characters);
- reset and local-device persistence.

The browser submits `narrative_settings` with normal generation, multi-variant generation and continue-generation requests. The HTTP boundary validates the allowed key set and the runtime composes a bounded deterministic instruction. The settings are also recorded in generation metadata for provenance. They do not modify sampling parameters.

## Priority and security contract

Narrative controls are presentation guidance only. Canon, established chronology, POV permissions, source ACL, source freshness, output contract and safety constraints take priority. Style/genre must never reveal hidden facts, change character knowledge, authorize a source or rewrite Canon. Invalid values fail before provider work and candidate persistence.

## Deliberate limitations — still open

- Browser localStorage is device-local, not synchronized project metadata. Project/branch/chapter/scene scopes and scene overrides are not yet implemented.
- The genre selector emits a bounded prose-convention hint; it does not silently load or activate the full built-in genre preset's prompt modules, trackers or engines.
- The style selector emits a style label, not a full author-profile CRUD registry. Custom profile create/edit/duplicate/import/export/versioning remains open.
- Conflict inspection, side-by-side token-budget comparison and localized RU/UK/EN labels remain open.
- The UI currently uses explicit visible labels and default English copy; full locale integration is a separate acceptance item.
- No sampling profile is inferred from narrative style.

## Verification

Automated tests:
- `tests/test_narrative_style.py` — deterministic composition, allowlists, range/type validation, priority statement and custom-note bounds.
- `tests/test_narrative_style_ui_contract.py` — UI controls, all dimensions, local persistence, normal/variant/continue payloads and runtime/API wiring.

Run:
```bat
python -m unittest tests.test_narrative_style tests.test_narrative_style_ui_contract
```

The CI job runs these tests. A CI pass validates the software contract, not visual usability on every viewport or persistence synchronization across devices.
