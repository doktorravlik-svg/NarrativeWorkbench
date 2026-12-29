# Narrative knowledge ACL policy — PLAN3 P0 checkpoint (historical 0.2.2 baseline)

> This note records the pre-migration ACL audit. Its Schema 0.2.2 limitations below are historical and are superseded by [Ledger epistemic and audience contract 0.2.3](EPISTEMIC_KNOWLEDGE_CONTRACT_0.2.3.md).

## Implemented in this checkpoint

- Limited POV grants access to secret/knowledge/clue records only when the exact POV UID is present in `known_by`. Scene participants are not an implicit knowledge grant.
- Missing POV fails closed for restricted records. Omniscient mode is an explicit host-selected exception for character knowledge.
- A record explicitly carrying `visibility="author_only"` is denied by injection, narration and action gates even in omniscient character POV. This is a forward-compatible ACL hook, not yet a persisted Ledger feature.
- Malformed ACL records fail closed rather than raising incidental key/type errors.
- Both morphology and literal narrative search return Ledger epistemic qualifiers (`certainty`, `assertion_status`, `known_by`, `rec_type`) alongside the matching snippet. A disproved belief remains marked `disproved`; ACL does not promote it to Canon.
- Hidden author-only records also trigger the conservative L5 Summary suppression path, preventing a summary from bypassing an explicit author-only gate when that metadata is supplied.

## Historical limitations at Schema 0.2.2 — superseded where noted

- At the 0.2.2 audit baseline, Ledger had no persisted visibility/epistemic-role columns. Schema 0.2.3 now persists them with conservative defaults; `scope` remains mutability, not audience. Do not encode author-only visibility in `scope`, free-form `source`, or `reveal_condition`.
- At the 0.2.2 baseline, `certainty="disproved"` did not distinguish a character's false belief from a disproved world claim. Schema 0.2.3 adds the typed `character_belief` role, but this remains a descriptive epistemic label, not a truth-resolution engine.
- Summary projections have no per-fact POV/visibility metadata. Existing conservative suppression when hidden L4 knowledge exists remains the safe fallback; do not redact summaries heuristically.
- Free-form `reveal_condition` remains opaque descriptive text. It is never evaluated as code or treated as an authorization grant.

## Verification scope for the historical 0.2.2 ACL checkpoint

The focused policy test covers missing POV, participant non-grant, explicit POV, omniscient boundary, author-only denial, malformed records and preservation of a disproved qualifier. CI runs this test with the existing Adapter suite. No schema migration, runtime activation, UI/browser test, local test run or main-branch change is included.


## Current follow-up

Schema 0.2.3 persists `visibility` and `epistemic_role`; see the linked contract for migration, validation and runtime semantics. Exact migration/Adapter/Windows CI for the current 0.2.3 package passed in run #7465. UI authoring controls and executable reveal-condition grammar remain deferred.
