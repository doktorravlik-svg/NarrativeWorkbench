# Writing-source access audit and 0.2.4 design gate

Date: 2026-12-27  
Baseline: Schema 0.2.3 / Adapter 0.2.3.0-rc1  
Status (rechecked 2026-12-27 against working branch `work/novelforge-output-contract-e1-e8`): source-policy foundation and partial search/context integration are present in Schema 0.2.6/0.2.7; exact supported kinds and uncovered egress paths are listed below. Summary taint and worker fencing are implemented for physical author-only Ledger purge in Schema 0.2.7; CI run `52149558136` passed on code commit `f9968db25858f279383f6c0a2b6a42dc660a1311`. This does NOT mean full source ACL coverage is complete.

## Executive finding

Schema 0.2.3 closes the typed Ledger visibility gap, but that policy does not cover every text source that can reach a POV-sensitive operation. The current code has a concrete P0 gap in narrative search:

- The FTS index and literal search cover accepted scene/chapter/Freeform Drafts, active Scene Notes and Ledger rows.
- search_narrative() applies KnowledgeAccessController only to source_kind='ledger'.
- For accepted Drafts and Scene Notes, both morphology and literal modes can return a matching snippet without a source-level audience/POV check.
- The FTS index is a derived ranking structure; it is not an authorization boundary.

The manuscript Context Builder also assembles several authoring sources that do not have a shared typed access policy: outlines, Scene Notes, Beats, scene-structure metadata, Character Arc guidance, accepted prose, Freeform prose and Summary Projections. World Info is resolved from an external SillyTavern-compatible source and currently has no per-entry ACL contract in the Adapter. Provider-supplied prompt text is outside the Adapter's canonical source model.

This audit does not conclude that every Scene Note, Draft or Freeform document is author-only. That would be an unsafe inference and would break legitimate authoring workflows.

## Confirmed source inventory

| Source | Current storage / resolver | Current use | Access-policy gap |
|---|---|---|---|
| Ledger facts | ledger.visibility, ledger.epistemic_role, known_by | Base Context, FTS/literal search | Schema 0.2.3 policy exists; retained author-only rows suppress unqualified base summaries |
| Accepted scene/chapter Drafts | writing_scene_drafts, writing_chapter_drafts | Writing Context, FTS/literal search, Summary source | No persisted audience/epistemic policy; search currently does not apply Ledger ACL to them |
| Accepted Freeform Drafts | writing_freeform_drafts | Writing Context, FTS/literal search, retrieval | No persisted audience/epistemic policy |
| Scene Notes | writing_scene_notes | Writing Context, FTS/literal search | No persisted audience/epistemic policy; note type is not an ACL |
| Scene Beats / outlines / scene structure | Beats table and writing_object_state metadata | Optional Writing Context | No common typed policy; metadata keys and free text must not be guessed as public/private |
| Character Arc guidance | Character Arc state | Writing Context for selected POV character | Existing selection is POV-specific, but this is not a general source ACL contract |
| World Info | Host resolve_world_info(branch_uid) result | Base Context L6 | External entry identity/audience/known-by policy is not enforced by the Adapter |
| Legacy L5 summaries | summaries | Base Context | No per-fact visibility/provenance; existing suppression is conservative only while hidden Ledger knowledge is detectable |
| Writing Summary Projections | memory_summaries + memory_summary_lineage | Writing Context | Bound to accepted Draft source identity/hash, but no fact-level audience metadata |
| Provider-supplied prompt text | Runtime/provider boundary | May be included by host integration | Adapter cannot authorize opaque text it did not resolve from a canonical source |

## Rechecked implementation matrix — working branch 2026-12-27

This section supersedes any broad reading of the historical audit statements above.

| Surface | Verified current behavior | Remaining gap |
|---|---|---|
| Literal + morphology search | Current policy, source hash and canonical FTS parity are checked for scene/chapter/Freeform Drafts and active Scene Notes; Ledger uses its own ACL. | Only four non-Ledger source kinds are registered; no Beat/Outline/Arc/Projection search kinds. |
| Writing Context | Active Scene Notes and explicitly selected revision Drafts use the source-policy resolver. Summary taint suppresses both legacy and projection summaries after Ledger purge. | Beats, object outlines, scene-structure metadata and Character Arc are inserted directly without source-policy authorization. Summary taint is not per-fact POV ACL. |
| Retrieval bridge | Read-only branch/revision/lifecycle fencing exists for accepted scene/chapter Drafts and current summaries. | The bridge does not invoke the source-policy resolver; it is experimental and not connected to generation. |
| World Info / provider prompt | External host resolution remains outside canonical Adapter source policy. | Needs a stable per-entry envelope and host/runtime enforcement; not implemented. |
| Physical author-only Ledger purge | Schema 0.2.7 raises branch taint transactionally, invalidates both summary stores, fences workers/rollups and requires trusted manifest clear. | This is specifically Ledger purge protection; it does not solve ACL for every writing source or auto-regenerate summaries. |

## Access-policy contract proposed for the next implementation package

### 1. One branch-scoped source-policy registry

Use a single canonical policy resolver for source kinds rather than adding slightly different visibility columns to every content table. The registry identity must include:

- branch_uid;
- a closed source_kind enum;
- the exact canonical source_uid;
- visibility/audience state;
- epistemic role;
- explicit known_by identifiers;
- policy revision and audit metadata.

The registry must not use title, prose, note type, source message, prompt wording or reveal_condition as an implicit ACL grant. A source UID must resolve to exactly one row of the expected kind in the same branch before its content can be materialized.

### 2. No inferred classification for legacy prose

Legacy sources migrate to an explicit unclassified policy state. Do not silently mark every note as author-only, and do not silently promote all old prose to a world fact.

For POV-sensitive search/retrieval, unclassified must fail closed: it may be ranked internally by FTS, but its body/snippet must not leave the Adapter. Authoring-only workflows may display the source as unclassified with provenance; this is not permission to treat it as character knowledge.

New writes must either supply a policy explicitly or remain unclassified. UI controls and localization are deferred to the PLAN3 UI phase; backend APIs and tests must exist first.

### 3. Shared semantics

- character visibility is not equivalent to author_only; a character-visible source can still be a restricted belief or rumor.
- character_belief and rumor require non-empty explicit known_by; participant lists are not a grant.
- author_only is never made visible by omniscient character POV.
- world_fact is a typed assertion, not Accepted Canon.
- Invalid, missing, cross-branch or mismatched policy references fail closed.
- Source policy is rechecked in the same SQLite read snapshot as canonical content materialization.

### 4. Apply policy at every egress

The implementation must use the same resolver in:
1. morphology and literal search_narrative paths, before returning snippets;
2. Writing Context source selection (including notes, beats, outlines, accepted prose, Freeform and Summary Projections);
3. base Context World Info selection, using stable entry IDs and host-provided policy metadata;
4. the retrieval bridge before returning source text to a caller.

FTS remains a candidate-ranking mechanism only. Filtering after a snippet has already been returned is too late. Search must continue paging through ranked candidates after denied sources are removed so public results are not starved by hidden matches.

### 5. World Info and external prompt boundary

World Info needs stable per-entry identity plus an explicit policy envelope from its host resolver. Missing or malformed policy must not become a visibility grant. SillyTavern activation rules (constant, keyword, selective logic and state conditions) remain separate from authorization.

Opaque provider-supplied prompt text cannot be made safe by an Adapter-side heuristic. The runtime/host must submit structured source envelopes and only append text after source authorization. Raw provider text is untrusted input, not canonical memory and not an ACL authority. This phase must not claim control over third-party prompt assembly that bypasses the Adapter.

## Summary invalidation after physical deletion

The current author-only preflight scans retained Ledger rows, including archived and tombstoned rows. That is conservative while the row remains stored. A physical DELETE removes the evidence that the preflight currently relies on.

A safe implementation therefore needs a durable branch-scoped taint/invalidation signal created transactionally when an author-only Ledger row is physically deleted. Context must check that signal and suppress both legacy summaries and writing memory_summaries, including chapter ancestors reached through memory_summary_lineage. Summary workers must not be able to publish an old in-flight result after the taint is raised.

The taint may only be cleared through an explicit trusted rebuild/invalidation operation that:
- is branch- and version-fenced;
- verifies no author-only Ledger rows remain;
- invalidates or removes every affected summary projection and dependent ancestor;
- cancels pending/retry/leased summary work and rejects stale completion;
- records actor, reason, source state and the rebuild/invalidation result;
- is atomic and idempotent.

Do not clear the marker merely because the last Ledger row is gone. Do not assume that rebuilding a scene summary automatically rebuilds every chapter/legacy summary. If complete dependency coverage cannot be proven, keep the branch tainted and summaries suppressed.

## Required regression matrix before Schema 0.2.4 is accepted

- Legacy migration marks existing prose sources unclassified without changing content hashes, Draft acceptance or branch identity.
- Explicit public source, restricted belief/rumor, author-only and unclassified cases for every supported source kind.
- Limited POV, missing POV, omniscient POV, participant non-grant, malformed policy and cross-branch UID collision.
- Morphology and literal search both suppress denied snippets and continue paging to fill the visible result limit.
- Context assembly and search share one WAL snapshot; second-connection policy/content mutations cannot mix revisions.
- Scene Notes, Beats, outlines, accepted Drafts, Freeform and World Info are checked independently; no source class inherits policy from its parent by accident.
- Physical author-only Ledger DELETE raises durable taint; transaction rollback does not.
- Taint suppresses both summary stores and all dependent chapter ancestors.
- Pending, leased and concurrently completing workers cannot republish stale summaries after taint.
- Trusted invalidation is idempotent, branch-isolated and rejects stale expected versions or incomplete rebuild claims.
- Forks do not inherit parent taint or clear a child's taint through parent operations; policy rows and source UIDs are remapped consistently.

## Release boundary

No schema version bump, source-policy migration, UI control, provider prompt rewrite or production retrieval activation is included in this audit checkpoint. Schema 0.2.3 remains the current verified schema. Implement the registry, shared resolver, deletion taint and summary worker fencing together as one backend package; then run the full Adapter + strict-contract CI. UI/browser E2E remains deferred until the PLAN3 UI section.


## Schema 0.2.8 registry extension — 2026-12-27

The typed registry accepts scene_beat, scene_outline, chapter_outline, scene_structure, and character_arc. Migration 0.2.8 rebuilds only the policy table, copies every existing row including revision and source hash, preserves the branch foreign key, and runs PRAGMA foreign_key_check. Existing records remain unclassified unless an explicit policy row already exists.

The canonical resolver supports hash-bound policy inspection, CAS writes and POV authorization for these source types. Consumer integration is still incomplete: Writing Context insertion, Summary Projection fact-level taint, Retrieval Bridge authorization, and the external World Info host contract remain open. Do not mark those surfaces complete until their call sites and regressions are implemented.


## Schema 0.2.8 implementation follow-up

The host/Adapter World Info contract is specified separately in [WORLD_INFO_SOURCE_POLICY_CONTRACT_0.2.8.md](WORLD_INFO_SOURCE_POLICY_CONTRACT_0.2.8.md). Host activation remains authoritative for whether an entry matches; the Adapter independently validates the hash-bound per-entry policy before generation-context injection. The current Adapter implementation intentionally withholds legacy World Info entries that have no policy envelope.


## HTTP control and remaining egress boundaries - 2026-12-29

Closes the Stage 1A Source Policy items (working branch `work/novelforge-output-contract-e1-e8`; regressions `tests/test_source_policy_http.py` and `tests/test_source_policy_egress.py`, wired into the Adapter CI workflow):

- **Explicit classification over HTTP:** `GET /api/source-policy` returns `inspect_source_policy` output (revision and canonical digest only, never source text; unknown/inactive targets return a generic 404 `source policy target not found`). `POST /api/source-policy` calls `set_source_policy` with compare-and-swap (`expected_revision` + `expected_source_hash`) and `actor` (stored as `changed_by` in the append-only `writing_source_policy_audit`; schema 0.2.8 has no separate `reason` column). Stale revision/digest -> 409 `VersionConflict`; invalid kind/pair/known_by/CAS fields -> 400; unknown canonical source -> 422 `StorageError`. No automatic classification exists.
- **Analytics audience contract:** `analyze_writing_metrics` and `find_repeated_phrases` keep the default `audience="editor"` (trusted author-tooling surface that already displays accepted prose in the editor). `audience="narrative"` requires an explicit `pov_char` and applies `_authorized_writing_source`: missing/stale classification, author-only, restricted knowledge without `known_by`, and non-POV ACL all fail with the single generic `StorageError("accepted draft is unavailable for this audience")`, identical to a missing target (no existence oracle). `GET /api/repeated-phrases` accepts the same optional `audience`/`pov_char` parameters (400 without `pov_char` for narrative). `diff_drafts` remains adapter-only and already policy-gated.
- **Summary / Chapter Synopsis provider egress:** `summary_source_policy_allows_egress` fails closed for `author_only`/`author_knowledge`, restricted `character_belief`/`rumor` without `known_by`, and stale/invalid classifications. A source with no classification row keeps the pre-policy author-triggered behaviour; its projection is still gated at read time by `_authorized_writing_source`. The gate runs in `enqueue_summary_generation`, inside `_build_chapter_scene_summary_rollup_manifest_snapshot` (enqueue/snapshot paths), and in `_memory_task_source_is_current`, so claim, heartbeat, retry, completion, stale-task cancellation and completed-synopsis reads all revalidate a policy change made after enqueue. `run_chapter_synopsis` now preflights with the full `_memory_task_source_is_current` gate (taint + Source Policy + manifest) before any provider call.
- **L1 `scene_state` boundary:** `scene_state` is RP-mode structured runtime scene-tracker state (`region/location/when/weather/present/goal/unfinished/intents/hooks` written by `save_scenes`), not a writing source kind: it is absent from `SUPPORTED_SOURCE_KINDS`, and `_build_context` L1 never joins writing drafts, notes or policies. A regression asserts an author-only writing source never appears in L1.
- **Agent Reports:** saved Agent Reports remain separate immutable artifacts (`agent_reports`, listed via `/api/agent-reports`) and are never injected into `build_writing_context` or `compile_branch`; a regression asserts report text never reaches either output.


## Schema 0.2.9 - 2026-12-29

- `writing_source_policy_audit` gains a `reason` column (existing rows default to `''`; `set_source_policy(..., reason=...)` records the author rationale, and `POST /api/source-policy` now requires a non-empty `reason` at the HTTP boundary). Migration 0.2.9 uses `ALTER TABLE ADD COLUMN`, preserves every existing audit row, and keeps the append-only UPDATE/DELETE triggers.
- `event_actor_resolutions` + append-only `event_actor_resolution_audit` (with no-update/no-delete triggers) store explicit author decisions for ambiguous/unresolved Event actor references. Each decision is bound to a SHA-256 digest of the exact Event row plus the branch `state_version` CAS; a changed/inactive Event marks the decision stale in `list_event_actor_resolutions`, and `preview_cross_domain_impact` reports `author_resolution_stale` without applying it. POV-mode reads omit resolutions bound to Events invisible to that POV; resolution metadata never enters `build_context`. Schema verification (`_verify_event_actor_resolution_schema`) runs on every open via `_verify_structure`.
