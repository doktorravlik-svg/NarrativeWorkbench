# Ledger epistemic and audience contract — Schema 0.2.3

## Canonical fields

Ledger now stores two independent, typed dimensions:

- `visibility`: `character` or `author_only`.
- `epistemic_role`: `unspecified`, `world_fact`, `character_belief`, `rumor`, or `author_knowledge`.

These are not aliases for existing fields:

- `scope` continues to mean mutability (`immutable`, `mutable`, `transient`).
- `known_by` continues to mean which characters know a restricted item; it is not audience visibility.
- `certainty` qualifies evidence, not the identity of the knower or whether a statement is a world fact.
- `reveal_condition` remains opaque descriptive text. It is never executed or treated as an ACL grant.

## Role semantics

| Role | Meaning | Access rule |
|---|---|---|
| `unspecified` | Legacy-compatible record whose epistemic class is not inferred | Existing rec_type/known_by ACL behavior |
| `world_fact` | A claim asserted about the story world | Visibility and rec_type/known_by ACL still apply |
| `character_belief` | A character's subjective belief, which may be false | Restricted knowledge; requires non-empty `known_by` |
| `rumor` | Information heard/repeated, not established truth | Restricted knowledge; requires non-empty `known_by` |
| `author_knowledge` | Author-only planning truth or withheld information | Requires `visibility=author_only`; never enters character context/search |

A character belief with `certainty=disproved` remains a character belief. The Adapter does not convert it to a world fact or update Canon from it. A rumor remains a rumor even if its text sounds declarative. The `world_fact` role is still a Ledger assertion class, not an Accepted Canon state; the Draft/Accepted Canon gate remains authoritative.

## Validation and write authority

- Omitted fields default to `character` / `unspecified`; this preserves old behavior without guessing the intended role.
- `character_belief` and `rumor` are valid only on `secret`, `knowledge`, or `clue` Ledger records and require non-empty `known_by`.
- `author_only` and `author_knowledge` must be supplied together.
- `author_knowledge` is accepted only through the Adapter's explicit `user_correction=True` path. Model-generated output cannot grant itself author-only write authority.
- Invalid enum values and mismatched pairs fail closed.

## Migration 0.2.3

The migration adds two constrained columns with conservative defaults. Existing rows retain their values, hashes, record versions, source provenance and branch identity. No attempt is made to infer epistemic role from `rec_type`, `certainty`, `known_by`, `source`, or `reveal_condition`.

Fork snapshots and Ledger cherry-picks copy the complete row dynamically, so both new columns travel with the row. WAL rollback restores both columns as part of the full Ledger pre-image. Staged read-back checks both values before commit.

## Context, search and summaries

- Limited POV sees a character belief/rumor only when its exact UID is in `known_by`; participants are not a knowledge grant.
- Omniscient character POV may inspect character knowledge but never `author_only` material.
- Literal and morphology search return `epistemic_role` and `certainty` qualifiers.
- If author-only material exists in the branch, unqualified L5 summaries are suppressed even in omniscient mode because the summary format has no fact-level visibility metadata. Retained archived/tombstoned author-only rows also block summaries: their old content may still be embedded in an earlier projection.
- Existing limited-POV summary suppression remains conservative whenever hidden restricted knowledge exists, including manuscript Writing Context.

## Non-goals

This policy applies only to typed Ledger rows. It does not retroactively classify prose in scene notes, accepted manuscript drafts, Freeform documents, World Info or provider-supplied prompt text; those sources need their own audience/POV contracts. Permanently deleting the last author-only row must be paired with a trusted rebuild/invalidation of affected summaries before unqualified summary injection is re-enabled.

This migration does not define executable reveal conditions, valid-time semantics, a universal fact revision graph, automatic truth resolution, or per-fact summary redaction. It does not change the accepted Draft/Canon boundary or enable UI authoring controls. Those require separate contracts and tests.
