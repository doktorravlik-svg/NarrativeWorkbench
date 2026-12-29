# Estaran Reference Project — next expansion phase

Date: 2026-12-22

## Purpose

Keep the small, deterministic Estaran fixture as the canonical happy-path example. Expand its value as a teaching/reference project without turning it into a large, noisy load-test database. Every new example must be readable by an author, traceable to the actual Adapter/UI contract, and independently testable.

## Project layers

1. **Readable reference (stable):** the existing six entities, five Lore/INIT cards, three events, four Ledger records, three dependencies and one POV-sensitive scene remain the minimal baseline. Existing IDs and expected counts are stable unless a versioned fixture migration explicitly changes them.
2. **Teaching walkthrough (UI-grounded):** guide the user through actual controls, in this order: select/create a branch in Navigator; create or inspect Entities; open Lore and explain INIT card fields; add an Event and actor references; add Ledger facts with scope, source, certainty, known_by and reveal condition; connect prerequisites/dependencies; select a Scene and set POV; inspect Checks/Continuity; create a Candidate; review a Canon Proposal; explicitly accept/apply. Every step must name the visible UI area/control and explain what is persisted, what is only a draft, and what must not be inferred.
3. **Extended story sample (separate fixture version):** add aliases and relationships only after confirming the live entity/relationship APIs and field registry; add a second POV and a small Chapter → Scene hierarchy only after confirming the manuscript hierarchy APIs and branch snapshot behavior. Include at least one accepted-canon path and one Candidate → Proposal → explicit acceptance path. Do not fake unsupported UI import semantics by treating repository JSON as a general import format.
4. **Negative fixtures (separate files):** invalid IDs, ambiguous actor names, cross-branch references, stale expected_version, temporal contradictions and unauthorized secret reachability. Each case declares its expected rejection/quarantine/diagnostic; never load these into the clean reference DB.
5. **Scale fixtures (generated separately):** thousands of entities/events/ledger/dependency rows, configurable actor counts and branch forks. Keep the human-readable Estaran fixture small. Assert query bounds, deterministic output, correct isolation and integrity; wall-clock timings are informational, not brittle CI gates.

## Security and canon invariants

- Draft is not Accepted Canon; pending Proposal is not Accepted Canon.
- Never mutate events.actors to resolve a name. Any future disambiguation is an explicit, audited, branch-versioned append-only decision.
- Secret/Knowledge/Clue context injection is currently gated by selected POV and `known_by`; `reveal_condition` is validated/stored but is not evaluated by Context Builder. Do not claim reveal-condition enforcement. Formal evaluator and fail-closed behavior remain open.
- Indirect dependency traversal must not leak a hidden record into serialized context or prompt text.
- Branch fork tests must prove parent immutability and remap all child-owned references.
- Fixture loaders write only to an explicitly selected disposable DB; --reset remains explicit and must never target the user's production DB by default.

## Documentation requirements

- Keep docs/ESTARAN_REFERENCE_GUIDE_RU.md as the field-by-field reference.
- The in-app Help walkthrough must link concepts to actual Navigator / Lore / Inspector / Checks controls, not merely repeat the data model.
- Include a compact field glossary: purpose, required/optional, allowed values, example, visibility/scope behavior, common mistake and validation result.
- Mark which examples are guaranteed by automated tests and which are illustrative only.
- Keep EN/RU/UK/DE/FR/JA/KO/ZH locale parity for any new Help keys.
- Document the boundary between repository fixture JSON and supported user-facing import/export formats.

## Completion gates

A sub-item is DONE only when the exact working-branch HEAD contains implementation, focused automated tests, documentation and a passing exact-head CI run. Local Windows + LM Studio/KoboldCPP model prompt capture is a separate manual gate and must not be claimed from GitHub CI.

## Current audit result

The existing baseline fixture, loader, Russian field guide and localized conceptual Help section are present. The 2026-12-22 exact-head push Adapter run 51020933356 and PR Adapter run 51020941050 passed; Visual E2E run 51020940876 passed. The following are still open: control-by-control in-app walkthrough, validated extended sample, isolated negative fixtures, generated scale fixtures, and local prompt capture against LM Studio/KoboldCPP. This document records a plan, not completion of those runtime items.

## Implementation progress — 2026-12-22

- [x] Added a control-by-control walkthrough to the Russian reference guide, based on the actual Navigator/Lore/Scene details/continuity/Candidate/Canon Review UI.
- [x] Expanded the existing Help reference-project section in all eight shipped locale dictionaries (EN/RU/UK/DE/FR/JA/KO/ZH).
- [x] Added five real Help shortcuts: Manuscript hierarchy, Lore, New Entity form, Lore audit, and Canon Review. Actions use existing element IDs, restore a collapsed Navigator when needed, and do not apply proposals or run destructive operations.
- [x] Extended the Help Playwright test to verify the manuscript tab and New Entity dialog navigation.
- [x] Exact-head CI verification passed on `b7edcb61e2c00c435fb5a6718374465f23d0bcdb`: Adapter Push `51044506830` PASS; Adapter PR `51044523072` PASS; Visual E2E `51044523173` PASS. Help E2E, UI JavaScript syntax, i18n parity, Estaran fixture, full regression, compatibility checker and contract smoke all passed.
- [ ] The extended fixture, isolated negative fixtures, scale generator and local LM Studio/KoboldCPP prompt capture remain open.


## Extended hierarchy and negative-path tests — 2026-12-22

- Added `tests/test_estaran_extended_reference.py` as a separate Adapter-level extension. It builds an Estaran Book with two Chapters and two Scenes, assigns Lyra and Maelin as distinct scene POVs through the supported writing metadata API, and verifies the hierarchy read-back.
- The test forks the story branch and changes the second Scene POV in the child; the parent remains Maelin while the child becomes Lyra. This verifies branch-local metadata isolation without mutating the canonical baseline JSON or its stable row counts.
- Added negative checks for cross-story parent references, stale branch state versions and unsupported metadata keys. These are executable Adapter rejection tests, not claims that every invalid Ledger/actor/secret fixture has been implemented.
- Scope deliberately excludes aliases/relationship persistence and Candidate → Proposal → acceptance because the current fixture loader is a direct deterministic SQL loader and does not import those domains; no unsupported JSON keys or pseudo-import behavior were introduced.
- Exact-head CI is required before this block can be marked verified. Local LM Studio/KoboldCPP prompt capture and generated scale tests remain open.


## Estaran Candidate → Canon acceptance integration — 2026-12-22

- Added a fixture-specific integration test to `tests/test_estaran_extended_reference.py`. It creates an immutable Freeform Candidate carrying a proposed item-ownership record, extracts a Canon Proposal, verifies that neither proposal creation nor approval writes to the Ledger, and then verifies that explicit author application writes exactly one Ledger record and marks the proposal applied.
- This complements the existing general lifecycle suite in `tests/test_canon_proposals.py` and `tests/test_canon_extract.py`; the Estaran test proves that the workflow is exercised with Estaran branch/story context, not that the UI exposes a universal Ledger editor.
- The earlier open PLAN2 item for Candidate → Proposal → explicit acceptance is now covered at both generic workflow and Estaran fixture levels. UI-level authoring affordances and broader entity/relationship examples remain separate work.


## Generated manuscript scale fixture — 2026-12-22

- Added `tests/test_generated_manuscript_scale.py` as a separate generated dataset; it does not modify or enlarge the human-readable Estaran JSON or loader.
- The default CI profile creates a project/book hierarchy with 12 Chapters and 120 Scenes through the public Adapter writing APIs. Assertions cover exact hierarchy counts, scene-to-chapter membership and the deterministic state-version delta.
- The test intentionally avoids elapsed-time thresholds. It is a reproducible structural/integrity baseline, not a benchmark claim.
- Larger profiles (thousands of rows), SQL query-count ceilings, branch-fork stress and low-bind-limit graph traversal remain future work. Local provider prompt capture remains a Windows-only validation gate.


## Negative Ledger actor-resolution fixtures — 2026-12-22

- Added `tests/test_ledger_actor_resolution_negative.py` to exercise the implemented cross-domain impact actor resolver, not a proposed future API.
- Three cases assert the existing contract: a name present only in a different branch is unresolved in the requested branch; duplicate normalized names in the requested branch are ambiguous; a unique exact normalized-name match resolves to its entity UID.
- The resolver is not allowed to guess between ambiguous candidates. Each case uses a temporary database and leaves the Estaran baseline fixture untouched.
- Audit correction (2026-12-22): `known_by` POV filtering is implemented and covered by Estaran, but `reveal_condition` is not evaluated. Temporal conflict detection and unauthorized indirect secret reachability remain unimplemented/unverified; do not infer them from stored metadata or graph traversal alone.


## CI cadence and scope discipline — 2026-12-23

- Documentation, glossary, sample walkthroughs, compatibility matrices and research notes are grouped into a documentation batch. They do not trigger an immediate full Adapter + Visual E2E cycle unless the workflow itself validates documentation links or localization assets.
- Executable changes are grouped by contract boundary (for example: Summary lineage; provider identity pinning; L4 ACL/World Info; lifecycle cancellation). Run focused tests for the changed boundary during development, then one consolidated Adapter workflow at the end of the batch.
- Run Visual E2E only after Adapter settles, not concurrently with multiple Adapter runs; overlapping workflow triggers previously cancelled Visual E2E during checkout.
- Current latest failure is a stale schema assertion in the writing-draft snapshot test, not a reference-fixture failure. The baseline Estaran fixture and its expected counts are unchanged. The stale 0.1.23 expectations in tests/test_adapter_019_writing_drafts.py have been updated to 0.1.25; exact-head confirmation is pending.
- Do not use the passing reference-fixture test as evidence that World Info cannot bypass L4 ACL. That direct integration test remains a separate security gate.
