# World Info source-policy boundary — Adapter 0.2.8

## Ownership
- The host (for example SillyTavern) owns entry identity, storage, activation settings, keyword scanning, ordering, enable/disable state, and host-side revisions.
- The Adapter does not persist or mutate the host lorebook and does not reimplement host activation semantics.
- The Adapter owns the generation-context trust boundary: it validates the host-supplied per-entry policy envelope, verifies the exact entry text hash, and applies POV/epistemic authorization before an activated entry can enter Context.
- Host activation is necessary but not sufficient for injection. Adapter authorization is independently necessary.

## Required entry envelope
Each eligible entry carries `source_policy` with `source_uid` equal to `uid`, `source_hash` equal to SHA-256 of compact UTF-8 JSON `[uid, content]` (Unicode unescaped), positive integer `policy_revision`, non-empty `host_revision`, `visibility` (`character` or `author_only`), `epistemic_role` (`unspecified`, `world_fact`, `character_belief`, `rumor`, or `author_knowledge`), and unique non-empty character UIDs in `known_by`.

The pair `author_only` / `author_knowledge` must match exactly. Character belief and rumor require non-empty `known_by`. Author-only content is never generation context, including omniscient mode.

## Failure behavior
Missing/unknown envelope, stale content hash, invalid host revision, malformed policy, or failed POV authorization means the entry is omitted. The Adapter never infers visibility from keywords, order, category, or legacy host metadata. The host may still display or edit such entries in its own UI; omission applies only to Adapter-built generation context.

## Compatibility and rollout
This contract is additive at the host boundary but intentionally fail-closed for legacy entries without policy metadata. Host UI controls, migration UX, localization, and browser E2E remain deferred to the PLAN3 UI phase. No host activation behavior is changed by this contract.


## Import/export preservation
- The SillyTavern mapper preserves a supplied `source_policy` envelope as a first-class entry field through normalize/store/export round-trips. It does not mint, repair, or upgrade policy values.
- An absent envelope remains absent. Imported legacy lorebook entries therefore remain unclassified and are omitted by the Adapter production selector until an explicit host-side classification supplies a valid current envelope.
- Malformed envelope values are preserved for author-side repair but remain rejected by Adapter authorization. A successful JSON round-trip is not an authorization decision.


## Local host revision lifecycle (P0)
- Imported `source_policy` and `host_revision` are untrusted exchange metadata. The mapper preserves them only under `extensions._untrusted_*`; export can round-trip them, but the Adapter production selector never treats them as active policy.
- Generic `update_project_metadata(world_info=...)` also quarantines top-level policy claims, including callers that bypass the HTTP mapper.
- Only `set_world_info_entry_policy` mints a local production envelope. It requires branch `expected_version`, entry `expected_source_hash`, and `expected_revision`; classification and unclassification each advance the per-entry integer `host_revision`.
- The envelope's string `host_revision` must exactly equal the entry's host-owned integer revision. A stale, copied, or mismatched envelope is denied before activation. Entry identity and content remain hash-bound.
- HTTP actions `classify` and `unclassify` expose the same compare-and-swap contract. They require an explicit reason; imports alone never grant narrative visibility.
- This is local Adapter host authority. A future external SillyTavern connector must map its own authoritative revision into this lifecycle; it must not claim that an arbitrary imported ETag is trusted.

- The local classify/unclassify operation persists the required reason and actor with each issued envelope for review provenance; clearing classification removes the active envelope but advances the host revision.


## SillyTavern authoritative disk snapshot (integration foundation)

The server plugin now exposes `POST /api/plugins/novelforge/world-info/snapshot`
with a lorebook name, not a path. It resolves the file only inside the
authenticated user's `request.user.directories.worlds`, rejects symlink/path
escape, invalid JSON, malformed entry maps, oversized files and a file that
changes while being read. It returns SHA-256 of the exact file bytes plus
per-entry SHA-256 over the same compact JSON `[uid, content]` payload used by
the Adapter's source digest.

This closes the question "what is on disk for this authenticated ST user at
the time of this read?" It does **not** prove that a browser tab's in-memory
World Info cache is current, nor does it filter ST's native prompt injection.
In ST 1.19.1, `WORLD_INFO_ACTIVATED` is emitted from `getWorldInfoPrompt()`
after `checkWorldInfo()` has already constructed the prompt sections; it is
an observation event, not a pre-injection veto. Native ST generation therefore
remains outside the Adapter ACL until a supported pre-injection hook or
equivalent host-core integration is available. No production security claim
is made for that path.
