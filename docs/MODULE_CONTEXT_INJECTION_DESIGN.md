> **Current-state audit — 2027-01-02:** The explicit advisory-only decision is now enforced in code. An unintended Runtime.generate() call to build_generation_module_context() was found and removed; the runtime no longer imports or invokes that builder and cannot append a Module Context block. A regression in tests/test_standalone_runtime.py asserts the builder is not called and no Module Context enters the system prompt. The preview helper and /api/module-policy/context-preview remain available for inspection only. Injection/blocking remains BLOCKED pending a separate user-approved design decision. See PLAN4.md and remaining-plan-2-3-4-consolidated.md.

# Module Context Injection Design (3C, design-only)

Status: **design draft; advisory preview only, no runtime injection**.  
User decision (2026-12-30, recorded in `remaining-plan-2-3-4-consolidated.md`): keep `module_policy` **advisory-only** until module-context injection is designed. Do not wire generation blocking by `missing_required` into `/api/generate`, and do not inject module contexts into generation until this design is accepted.

This document designs how "module profiles" (`novelforge_runtime/module_policy.py`) could become real, budgeted context/prompt inputs. It does **not** authorize implementation beyond the existing advisory preview.

## 1. What exists now

- Pure policy resolver: `novelforge_runtime/module_policy.py` (`STYLE_POLICIES`, `resolve_modules()`, 11 module IDs, 6 module styles).
- Host capability/advisory preview: `novelforge_runtime/module_policy_host.py` (`HOST_MODULE_CAPABILITIES`, `host_available_modules()`, `preview_module_policy()`), HTTP `POST /api/module-policy/preview` (`novelforge_runtime/web.py`).
- Project metadata storage (CAS, no schema migration): `module_style`, `module_preferences` (`novelforge_adapter/writing.py`, `/api/project/metadata` in `novelforge_runtime/web.py`).
- UI: separate "Module profile (advisory)" panel in Generate (`novelforge_runtime/web/index.html`, `novelforge_runtime/web/app.js`), distinct from literary Narrative Style and sampling profiles.
- Generation path (`novelforge_runtime/runtime.py::Runtime.generate`): builds context via `_build_context()` -> adapter `build_context()` (RP) or `build_writing_context()` (manuscript). System prompt is assembled as: Core prompt + optional Narrative Style guidance + optional Author Voice Sample + context text + optional output-language directive; then Author's Note is applied.
- Context builders: `novelforge_adapter/context.py` (`build_context` = L1-L5 ACL-aware RP/base context; `build_writing_context` = manuscript-aware context over scene/chapter/freeform, with notes/beats/local window/search).

## 2. Goals

- Make module selection meaningful: "enabled" means a real, inspectable, token-budgeted context contribution (not just a checkbox/flag).
- Keep the resolver pure; keep host availability factual and host-supplied.
- Preserve NovelForge invariants: Canon/ACL/Output Contract priority, no automatic Canon apply, no RP/POV leakage of author-only continuity, no auto-install, no silent mutation.
- Keep `/api/generate` behavior unchanged until an explicit implementation phase is approved.

## 3. Non-goals (for this phase)

- No generation blocking by `missing_required` (user decision: advisory-only).
- No plugin loading/installation/authorization.
- No new DB tables/migrations.
- No mutation of `NovelForge_v2.2.4.json` / presets baseline.
- No automatic LLM calls for module analysis during normal generate unless explicitly budgeted and user-visible (prefer existing deterministic data).
- No mixing of the three "style" concepts: module profile (`module_policy.py`) vs literary Narrative Style (`narrative_style.py`) vs generation mode/sampling profiles.

## 4. Module capability map (evidence-based)

"Available" means the host has a real data source/capability that can produce a bounded context block. It does **not** mean currently injected.

| Module ID | Current host evidence | Availability (current advisory registry) | Candidate context source | RP/POV safety |
|---|---|---:|---|---|
| `context_inspector` | `build_context()` / `build_writing_context()` already produce the main context pack and are used by generate/X-Ray. | available | Existing context pack; no extra block, this is the baseline capability. | Safe when existing ACL/POV rules are used (already enforced by builders). |
| `continuity` | Continuity/impact/narrative-audit surfaces exist (`audit_narrative_threads`, impact graph APIs, scene continuity metadata/review fields). | available (capability exists), but injection needs mode guard | Deterministic continuity summary block (e.g. unpaid threads / explicit continuity risks) built from existing adapter analytics; never raw author-private notes. | **MUST NOT inject author-only continuity into RP/POV context.** For RP or strict POV-limited generation, only POV-safe/ACL-filtered continuity facts may be considered; default to omit. |
| `timeline` | No dedicated timeline module/context builder wired as module-policy capability. | unavailable | Future: deterministic timeline summary from events/scenes. | Would need ACL/POV filtering. |
| `mentions` | Mention parsing/search/lore surfaces exist. | available | Bounded list of canon/entity mentions relevant to target/scene window (IDs/names + short facts), sourced from existing mention/search/entity APIs. | Must respect ACL/POV and token budget. |
| `plot_threads` | `Adapter.audit_narrative_threads()` exists (deterministic, unpaid promise/thread/seed report). | available | Small "Unpaid narrative threads" block: total + top N unpaid items (id/type/value/seq), deterministic. | Must pass ACL/POV; `audit_narrative_threads()` already accepts `pov_char`/`participants` and applies ACL for secret-classified rows. |
| `character_arcs` | No standalone character-arc analysis module wired. | unavailable | Future: arc summary from canon/knowledge graph/events. | Needs POV/ACL design. |
| `voice` | Author voice sample is already injected from project metadata (`resolve_author_voice_sample()` in runtime). Narrative DNA/voice surfaces are partial. | unavailable as separate module-policy injector | Do **not** double-inject author voice. If ever enabled, define as "voice diagnostics/signals" separate from existing Author Voice Sample block. | Author Voice Sample is author-controlled; keep existing placement/size limit. |
| `pacing` | No standalone pacing analysis module wired. | unavailable | Future: deterministic pacing metrics summary. | No secret leakage risk if computed from visible manuscript text, but keep bounded. |
| `travel` | No standalone travel analysis module wired. | unavailable | Future: movement/location continuity summary. | Must respect ACL/POV. |
| `lexicon` | No standalone lexicon module wired. | unavailable | Future: project lexicon/style-term constraints. | Low leakage risk, but author-controlled. |
| `graph_analysis` | `Adapter.get_knowledge_graph()` exists (read-only, ACL-aware when pov given). | available | Small graph-summary block (counts + selected edges/nodes relevant to participants/target), not full raw graph dump. | Must use POV/participants and fail closed for secrets. |

Notes:
- This table is intentionally conservative. "Exists in codebase" is not enough; a module is "available for injection" only when it has a bounded, deterministic, safe summary shape.
- `HOST_MODULE_CAPABILITIES` in `module_policy_host.py` should remain the single host-side source for preview availability until a richer capability object replaces it.

## 5. Injection contract (proposed)

### 5.1 Decision point

Injection runs only after an explicit future implementation decision. While advisory-only:
- `preview_module_policy()` may be used by UI/diagnostics.
- `generate()` must not read module preferences to change prompt/context.
- `/api/generate` must not block on missing required modules.

### 5.2 Inputs

- `module_style` (project metadata) + author `module_preferences` (project metadata).
- Host capability registry / provider object.
- Generation mode/task/target and POV/participants (for safety).

Proposed runtime input (future, not implemented): `module_policy = {style, preferences}` or resolved `enabled_modules` snapshot from host. The runtime should receive an already-resolved/validated selection, not raw UI strings.

### 5.3 Resolution

Use existing pure resolver:

```py
selection = resolve_modules(style, preferences, available_modules)
```

Advisory-only now. Future enforcement option (separate decision): if `not selection.ready`, reject generation with explicit `missing_required` (409/422), no auto-install.

### 5.4 Where to inject

Inject in `Runtime.generate()` after normal context is built and before output-language directive, as a clearly labeled system section:

1. Core prompt
2. Narrative Style guidance (existing)
3. Author Voice Sample (existing, fixed position)
4. Normal context text (`_context_text(context)`) (existing)
5. **Module context block (future)** — only enabled modules, bounded
6. Output language directive (existing)
7. Author's Note via `apply_author_note()` (existing)

Rationale: module context is auxiliary evidence; it must not displace Core/Narrative/Author Voice/primary context, and must remain subordinate to Canon/ACL/Output Contract.

### 5.5 Block format

One system block with stable labels, e.g.:

```text
[Module Context | advisory]
- policy.style: novel
- policy.enabled: context_inspector, continuity, plot_threads
- policy.missing_required: (none)

[plot_threads]
unpaid_total=2
- promise p123 seq=45: "..."
- thread t9 seq=52: "..."
```

Rules:
- Deterministic ordering (module ID order; inside module by stable sort).
- No raw JSON dumps unless tiny and already safe; prefer compact text lines.
- Every item should carry IDs/seqs where available for auditability.
- Include source metadata in debug preview/X-Ray, not necessarily in prompt text.

### 5.6 Token budget

The module block needs an explicit cap (separate from main `context_budget` or a declared sub-budget).

Proposal:
- `module_context_budget_tokens` default 400 (small), hard max 1200.
- Per-module cap (e.g. 120-300 tokens) and max items (e.g. 5).
- If over budget: drop lowest-priority optional modules first, then trim items inside a module; never trim Core/Canon/ACL/output-contract instructions.
- Record dropped/trimmed module sections in diagnostics/X-Ray (`module_context.dropped`, `module_context.trimmed`).

This aligns with 3B "token budget comparison": future preview can estimate module block cost before/after.

### 5.7 Safety rules

- **Canon/ACL/Output Contract always win.** Module context is advisory evidence.
- **No author-only continuity in RP/POV context.** `continuity` injector must be disabled for `mode == "RP"` and for POV-limited requests unless data is proven POV-safe. Default: omit continuity module block in RP.
- **No secret leakage.** Any module using ledger/graph/thread data must pass `pov_char`/`participants` and respect ACL; fail closed (omit block) on uncertainty.
- **No auto-install / no network / no LLM side effects** for module context assembly.
- **No mutation.** Read-only adapter queries only.
- **No double injection.** `context_inspector` maps to existing context builder; `voice` must not duplicate Author Voice Sample.
- **Deterministic.** Same inputs => same module block (except timestamps not included).

## 6. Proposed module injectors (first safe candidates)

### Phase C1 (safe, deterministic, read-only)

1. `plot_threads` (recommended first)
   - Source: `audit_narrative_threads(branch_uid, pov_char=..., participants=...)`.
   - Output: unpaid total + up to 5 unpaid items.
   - Cost: one DB read query path already used by analytics.
   - Risk: low if ACL/POV passed; omit on error.

2. `graph_analysis` (second)
   - Source: `get_knowledge_graph(branch_uid, pov_char=..., participants=..., max_seq=...)`.
   - Output: only compact summary (node/edge counts, top connected entities relevant to participants). Do not dump full graph.
   - Risk: medium payload size; needs strict cap.

3. `mentions`
   - Source: existing mention/entity search APIs; needs target-specific query.
   - Risk: can be noisy; design query scope first (scene participants / selected entity IDs only).

### Phase C2 (needs design)

- `continuity` — define "author-only continuity" boundary precisely; likely split into "POV-safe continuity signals" vs "author review notes" (author review notes never injected into RP/POV).
- `timeline`, `character_arcs`, `pacing`, `travel`, `lexicon`, `voice(alt)` — no safe bounded injector yet.

## 7. API / UI evolution (future)

- Preview endpoint (`/api/module-policy/preview`) can be extended to include:
  - `would_block_generation` (bool, when enforcement is hypothetically enabled),
  - `injectable_modules` / `non_injectable_modules`,
  - estimated module-context token cost (advisory),
  - per-module reason: `available`, `unavailable`, `available_not_injectable_yet`, `omitted_for_rp_pov_safety`.
- `/api/generate` (future decision) may accept resolved module selection snapshot; server must validate against host registry and resolver.
- UI remains advisory until injection is implemented; labels must stay explicit ("Module profile (advisory)", not "Narrative Style").

## 8. Testing strategy (when implemented)

- Unit: resolver/host preview (already). Add injector-specific tests with fake adapter data.
- Contract: preview reports unavailable/non-injectable modules honestly.
- Safety: RP mode omits continuity/secret-unsafe blocks; POV-limited request does not leak hidden knowledge.
- Budget: module block respects cap and records trimming.
- E2E (Playwright): generate payload contains module selection only when explicitly enabled by implementation phase; no blocking before decision.
- Regression: no change to `/api/generate` payload/behavior while advisory-only.

## 9. Open questions (need user/owner decision)

1. **Availability semantics:** should "available" mean "host can compute it" or "host can inject it safely now"? (Recommendation: split into `available` and `injectable`.)
2. **Blocking:** when enforcement is enabled, block on `missing_required` only, or also on "required but not injectable"? (Recommendation: block only on missing required host capabilities; unavailable optional modules never block.)
3. **Injection location:** system block after context text (recommended) vs inside writing context builder.
4. **Continuity boundary:** exact definition of "author-only continuity" vs POV-safe continuity signals.
5. **Budget ownership:** separate `module_context_budget` vs carved out of existing `context_budget`.
6. **Persistence of resolved selection:** store only preferences (`module_style/module_preferences`) or also last resolved preview snapshot for audit/debug.

## 10. Decomposition constraints (from `разбиение.txt` / `разбиение2.txt`)

When implementation starts, place code so it survives planned splits:
- New runtime injection helper should be a small module (candidate: `novelforge_runtime/module_context.py`) callable from `runtime.generate()`, not more logic inside the already-large method.
- Web endpoint stays isolated (future `routes/module_policy.py` when `web_api.py` is split into package).
- UI should move toward `modules/module-policy.js` when `app.js` is decomposed; keep DOM ids/names stable.
- Do not add heavy dialog markup to `index.html`; current panel is a small `<details>` block inside Generate.

## 11. POV-safe continuity signals design (v1 implemented, conservative slice)

Status: **implemented (conservative slice + ACL-validated facts/events + location)** (`_preview_continuity()` in `novelforge_runtime/module_context.py`, `continuity` marked `injectable=true`). Implemented: allowed-actor character targets from `get_continuity_index` + aggregate category counts; RP-like without POV/participants omitted; ACL-validated ledger-backed fact refs (`can_inject`+`can_narrate`, missing/denied dropped); event refs gated by actors + ACL of any ledger rows referencing the event; current character location(s) via `get_character_location_timeline` for allowed actors (max 3). Author-only notes and names of non-allowed locations/events/facts are never injected.

Goal: allow the `continuity` module to contribute a bounded, deterministic, **POV-safe** signal block without leaking author-only continuity notes, secrets, or future plot knowledge into RP/POV context.

### 11.1 Allowed signal sources (POV-safe candidates)

Only data that is already visible to the POV/participants, or that passes the existing ACL:

1. **Active scene presence:** names of `pov_char` + `participants` and current scene location (already in the main context). Use only labels already present in context; no extra hidden identifiers.
2. **Explicit scene continuity declarations for allowed actors:** entries from scene continuity metadata (`requires_presence`, `establishes_presence`, `arrivals`, `departures`, `requires`/`establishes` character links) only when the referenced character is in `allowed_actors`.
3. **ACL-validated fact/event references:** any ledger-backed fact/knowledge/clue/event ref must pass `acl.can_inject(rec, pov_char, participants)` and `acl.can_narrate(rec, pov_char)`; fail-closed (drop) on any error.
4. **Current location continuity:** current scene location label; character location timeline (`get_character_location_timeline`) only for allowed characters and only if it does not expose future/secret events.

### 11.2 Forbidden sources (never injected into RP/POV)

- Author-only continuity review notes / `continuity_review` author notes / metadata issues (these are author-facing).
- Any fact/event/secret not proven POV-safe by ACL.
- Full continuity index (`get_continuity_index`): currently author-declared and not ACL-filtered; if ever used, it must first be filtered to `allowed_actors` and only character labels (the `mentions` injector already does this limited variant).
- Future chapters/scenes, draft-only notes, candidate text not yet accepted.

### 11.3 Modes

- `mode == "RP"`: allow only presence/location signals restricted to `allowed_actors`; if no `pov_char`/`participants`, omit the whole continuity block (`omitted_for_rp_pov_safety`).
- Novel/Co-writer: same filtering; author-only notes still forbidden.
- Any POV-limited request (`pov_char` given): only `allowed_actors` signals; no omniscient continuity facts.

### 11.4 Proposed algorithm

1. `allowed_actors = {pov_char} ∪ participants` (normalized strings).
2. If `mode` is RP-like and `allowed_actors` is empty -> omit (`omitted_for_rp_pov_safety`).
3. Collect candidate signals from step 11.1; drop any whose actor is not in `allowed_actors`.
4. For each fact/event ref, run ACL checks; drop on fail/exception.
5. Deterministically sort by `(kind, id/label)`.
6. Cap: max 5 items / `planned_budget_tokens` (180), then apply shared module-context budget.
7. Emit compact lines, e.g. `- presence: Hero (allowed)`, `- location: Harbor`.
8. On any capability error: omit module (fail-soft), record reason in diagnostics.

### 11.5 Status / diagnostics

- `continuity` remains `injectable=false` in the host registry until implemented.
- When implemented, `injection_status` becomes `injectable` and diagnostics record `injected_modules` (already added).
- Preview endpoint should report per-item `reason` for omissions (`actor_not_allowed`, `acl_denied`, `author_only_note_forbidden`).

### 11.6 Test matrix (when implemented)

- POV filter: only allowed actors appear; other actors/locations/facts excluded.
- RP without POV/participants: continuity omitted.
- Author-only `continuity_review` notes never appear in prompt/context/preview.
- ACL-denied fact/event dropped (fail-closed).
- Budget trim and deterministic ordering.
- Regression: continuity never becomes required-injectable; `missing_required` still does not block generation.

### 11.7 Open questions

1. Should current location be included for non-allowed locations if they are already in the main context pack? (Recommendation: only if already present in primary context.)
2. How to expose author-only continuity review notes to the author UI without making them injectable? (Keep separate author-facing surface.)
3. Should continuity signals be limited to the current scene window only, or include previous scene? (Recommendation: current scene only for first slice.)
4. Which ACL helper is authoritative for candidate facts: `can_inject` + `can_narrate` (as in `audit_narrative_threads`) — confirm reuse.

### 11.8 User overrides + observability (implemented)

- `ContinuityFilterConfig`: `blocked_uids`, `blocked_actors`, `enabled_sections` (`facts`/`events`/`locations`), `pinned_uids`.
- Storage: branch defaults in project metadata `continuity_filter_by_branch[branch_uid]`; scene override in scene metadata `continuity_filter` (via `Adapter.update_writing_continuity_filter`, CAS by branch version; also `/api/writing/save` action `continuity_filter`).
- Pipeline: RP-guard -> user category/blocklist -> ACL fail-closed -> pinned-first prioritization -> budget cap.
- Metrics: per-call `dropped_links_total` with reasons `not_found`, `inactive`, `acl_denied`, `actor_mismatch`, `user_blocked`; returned in preview/injection meta and emitted via DEBUG aggregate log (`branch_uid`, counts, safe id prefixes only).
- Fact id seam: `_resolve_fact_record_uid(fact_id)` is passthrough today (`fact_id == ledger.record_uid`); future legacy mappings can be added without touching the loop.

### 11.9 All module injectors implemented (bounded, opt-in)

- `timeline`: `get_event_link_timeline` (POV/participants filter by character).
- `character_arcs`: `get_character_arc` for allowed actors only.
- `voice`: project metadata `author_voice_sample` presence/length only (no duplicate content).
- `pacing`: `get_branch_manuscript_stats` deterministic summary.
- `travel`: `get_character_location_timeline` transitions for allowed actors only.
- `lexicon`: World Info keyword terms via `resolve_world_info` (keys only, no entry bodies).
- RP/limited-POV safety: sensitive modules omit when RP without POV/participants; all remain bounded by shared module-context budget.
