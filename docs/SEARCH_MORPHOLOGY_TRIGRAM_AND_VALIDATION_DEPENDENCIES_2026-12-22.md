# Search morphology and validation dependency review — 2026-12-22

## Scope

Reviewed the current implementation before adding dependencies or replacing the existing FTS5 index:

- `novelforge_adapter/morphology.py`
- `novelforge_adapter/search.py`
- `novelforge_adapter/schema.py` (migration `_mig_0114`)
- `pyproject.toml`
- current morphology regression tests

This is an implementation decision record, not a claim that the proposed search enhancements have already shipped.

## 1. snowballstemmer

**Decision: do not add it to mandatory dependencies yet. Evaluate it as an optional morphology backend.**

The current Adapter deliberately has a zero-dependency, query-time morphology layer and retains raw text in the FTS index. The current implementation contains script-based Russian/Ukrainian and Latin-language suffix handling, orthographic variants and explicit suppletive groups.

The current PyPI release metadata for `snowballstemmer` 3.2.1 lists Russian and Ukrainian support (as well as English, German, Polish, Spanish, French and other languages), and Python 3.14 support. This makes it a credible optional candidate, not a drop-in semantic replacement.

Before enabling it, build a project-specific comparison corpus containing:
- inflected Russian and Ukrainian nouns, verbs and adjectives;
- shared/ambiguous forms and suppletive pairs (including `люди` / `людина` / `человек`);
- proper names, invented names, hyphenated names and apostrophes;
- short tokens and mixed-language passages;
- precision/recall and false-positive checks against current search behavior.

Do not change the stored FTS vocabulary or silently make stemming language-dependent based on unreliable language guesses. Preserve the current implementation as a dependency-free fallback. If Snowball wins on measured retrieval quality, expose it as an opt-in backend and keep explicit project-specific exceptions/aliases.

Reference: https://pypi.org/project/snowballstemmer/

## 2. Pydantic

**Decision: do not add Pydantic to runtime dependencies at this stage.**

The project already declares `jsonschema` and has Core/Adapter schema validation and explicit contract checks. Adding Pydantic now would introduce another model/validation system without a demonstrated migration target. That risks duplicated validation rules and divergence between JSON Schema, Core contract and Python models.

Reconsider only if a focused audit identifies a bounded internal DTO/API boundary where typed models materially reduce duplicated code. If adopted later:
- keep JSON Schema as the external/interchange contract unless a deliberate contract migration is approved;
- generate or test schema parity rather than maintaining two independent definitions;
- keep strict validation for identifiers, booleans, versions and enums;
- do not require Pydantic for offline fixture loading or core SQLite recovery.

Reference: https://pydantic.dev/docs/validation/latest/get-started/

## 3. SQLite FTS5 trigram

**Decision: prototype a second, derived trigram index; do not replace `fts_narrative` or remove the current morphology path yet.**

SQLite's built-in FTS5 trigram tokenizer supports general substring matching and is available in SQLite 3.34.0 and later when FTS5 is compiled in. It requires no Python package. The official documentation also states that FTS5 trigram MATCH queries shorter than three Unicode characters do not match rows. A separate two-character fallback is therefore still required.

The current `_cjk_bigrams()` helper is not connected to FTS5 query construction. Current CJK handling emits a whole-token prefix query against `fts_narrative`, which is not equivalent to arbitrary substring search. Trigram indexing is a reasonable way to add this capability without hand-building bigram expansions.

A safe implementation must be more than `CREATE VIRTUAL TABLE`. The prototype must:
1. create a separate derived FTS5 table (for example `fts_narrative_trigram`) with the same branch/source identity columns and trigram-indexed text;
2. mirror every eligible source represented by the canonical `fts_narrative` index, including scene/chapter/freeform drafts, scene notes and active Ledger facts;
3. mirror insert, content update, lifecycle/status transition, delete and branch-local tombstone behavior with transactionally coupled triggers or one centralized, fully tested sync mechanism;
4. rebuild/backfill the derived index for existing databases and provide an integrity/rebuild check;
5. preserve branch filtering and apply the same POV ACL before returning Ledger hits/snippets; the trigram table is not an authorization boundary;
6. escape/quote MATCH expressions safely and bound query length/result count;
7. route only appropriate substring/CJK queries to trigram search, deduplicate by source identity, and retain current FTS5/stemming behavior for ordinary full-token queries;
8. explicitly fall back for one- and two-character queries, and when the runtime SQLite lacks FTS5/trigram support;
9. test multilingual CJK, punctuation, mixed scripts, short queries, updates, archival, branch isolation, ACL, rebuild and rollback.

Local capability probe in this review environment:
- Python sqlite3 reports SQLite **3.46.1**.
- FTS5 `tokenize='trigram'` table creation and CJK substring MATCH worked.
- A two-character MATCH query returned no result, as documented.
This local probe does not prove that every Windows/Python/KoboldCPP distribution bundles the same SQLite build. Runtime capability detection is required.

References:
- https://sqlite.org/fts5.html
- https://sqlite.org/releaselog/3_34_0.html

## 4. Additional verified source finding: Canon Proposal apply boundary

In `novelforge_adapter/canon_proposals.py`, `apply_canon_proposal()` calls the public Ledger `commit()` first. That method commits its own transaction and increments branch state_version. Only afterwards does proposal application open a second transaction to set status=applied and write its audit record.

Therefore Ledger mutation and proposal finalization are not one atomic transaction. A failure between the two commits can leave an approved proposal whose Ledger record has already been committed. The method has retry/idempotency lookup logic, but that does not make the two commits atomic.

Do not attempt to wrap the existing `commit()` naively in another transaction: it owns begin/commit/rollback and its WAL/state-version semantics. A correct fix needs a transaction-aware internal Ledger apply primitive (or a deliberately designed recoverable state machine), with failure-injection and independent-connection concurrency tests. Until then, document this as an open integrity issue, not as fixed.

## Status

- No new Python dependency was added.
- Existing `fts_narrative` remains the canonical full-text derived index.
- Trigram is approved for a guarded prototype, not production activation.
- Snowball is approved for an optional A/B quality evaluation.
- Pydantic is deferred pending a concrete schema/DTO consolidation case.
- Canon Proposal atomicity remains open and is a higher priority than adding search dependencies.


## 5. Canon Proposal atomicity — implementation follow-up (2026-12-22)

The previously documented two-commit gap has now been addressed in the working branch:

- `LedgerMixin.commit(..., _finalize=...)` invokes the internal finalizer before committing the Ledger transaction. It also invokes it on the idempotent `noop` path.
- `apply_canon_proposal()` now performs proposal status/audit finalization and the associated branch-version bump from that callback. The Ledger row and proposal state therefore share one `BEGIN IMMEDIATE` transaction.
- Regression tests inject an audit-write failure and race two independent Adapter connections. Expected outcomes are full rollback on injected failure and exactly one successful apply under concurrency.

This is implemented in source and tests but is **not CI-verified yet**. Exact-HEAD Adapter/Strict Contract CI and Visual E2E remain required. This change does not implement the separate trigram FTS table.


### CI-driven correction

The first failure-injection run on an intermediate commit found a real test failure: the proposal finalizer ran after the Ledger version increment. The implementation was corrected so finalization runs before the single guarded version bump; the idempotent no-op path performs the same finalization plus one version bump. The regression test checks that an injected proposal-audit write failure leaves the branch version unchanged. The corrected code is awaiting exact-HEAD CI; the intermediate failed run is not being hidden or treated as a pass.


### Verification status correction

The failure-injection test is still failing on the current implementation: CI observed branch state_version 5 instead of 4 after an injected Canon Proposal audit write failure. A further diagnostic assertion now records transaction state, branch version and uncommitted Ledger row count at the exact failure point. The atomicity change is **not complete or verified** until that diagnostic identifies the boundary and the test passes.
