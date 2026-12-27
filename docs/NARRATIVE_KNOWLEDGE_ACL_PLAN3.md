# Narrative knowledge ACL policy — PLAN3 P0 checkpoint

## Implemented in this checkpoint

- Limited POV grants access to secret/knowledge/clue records only when the exact POV UID is present in `known_by`. Scene participants are not an implicit knowledge grant.
- Missing POV fails closed for restricted records. Omniscient mode is an explicit host-selected exception for character knowledge.
- A record explicitly carrying `visibility="author_only"` is denied by injection, narration and action gates even in omniscient character POV. This is a forward-compatible ACL hook, not yet a persisted Ledger feature.
- Malformed ACL records fail closed rather than raising incidental key/type errors.
- Both morphology and literal narrative search return Ledger epistemic qualifiers (`certainty`, `assertion_status`, `known_by`, `rec_type`) alongside the matching snippet. A disproved belief remains marked `disproved`; ACL does not promote it to Canon.
- Hidden author-only records also trigger the conservative L5 Summary suppression path, preventing a summary from bypassing an explicit author-only gate when that metadata is supplied.

## Explicit limitations — do not overclaim

- Schema 0.2.2 Ledger has no persisted visibility/epistemic-role columns. Existing `scope` describes mutability, not audience. Do not encode author-only visibility in `scope`, free-form `source`, or `reveal_condition`. The new author-only gate protects callers that supply the explicit field, but ordinary persisted Ledger rows cannot yet be authored as author-only.
- `certainty="disproved"` is an evidence qualifier, not a complete epistemic model. The current schema cannot distinguish a character's false belief from a disproved world claim with a fully typed relation. Context keeps the certainty field intact; a versioned epistemic-role contract remains required before this is treated as production-grade false-belief modeling.
- Summary projections have no per-fact POV/visibility metadata. Existing conservative suppression when hidden L4 knowledge exists remains the safe fallback; do not redact summaries heuristically.
- Free-form `reveal_condition` remains opaque descriptive text. It is never evaluated as code or treated as an authorization grant.

## Verification scope

The focused policy test covers missing POV, participant non-grant, explicit POV, omniscient boundary, author-only denial, malformed records and preservation of a disproved qualifier. CI runs this test with the existing Adapter suite. No schema migration, runtime activation, UI/browser test, local test run or main-branch change is included.
