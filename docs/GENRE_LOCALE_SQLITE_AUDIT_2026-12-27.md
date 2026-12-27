# Genre, localization and SQLite audit — 2026-12-27

## Verified baseline
58 presets in presets_catalog.json, 15 newly added genre presets. Eight locale files EN/RU/UK/DE/FR/JA/KO/ZH. The genre presets use custom_prompts, not content_overrides. Keep this distinction in validators.

## East Asian expansion queue (not implemented)
- CN: wuxia, xianxia, xuanhuan, palace intrigue, danmei relationship axis.
- JP: isekai, iyashikei, yokai mystery, jidaimono, literary introspection. Light novel is a publishing format, not a single genre.
- KR: regression, tower/dungeon/awakening, murim, romance fantasy, healing modern life.
- Avoid conflating cultural origins with mandatory world settings; let authors select setting and tradition separately. Do not treat danmei as equivalent to all romance, or regression as merely time travel.
- Further South and Southeast Asian categories require source review before release.

## Prompt precedence proposal (not implemented)
Core safety/contract > language output > accepted canon and POV ACL > author constraints > narrative mode > primary style > genre guidance > optional flavor > sampling. Genre guidance must never override contract, POV, accepted canon or author boundaries. One primary style; multiple genre tags; at most one explicit primary genre when prompt conflict resolution requires it. Do not silently drop conflicting instructions: expose source and resolution in preview.

## SQLite decision
No migration is justified by genre labels, translations, static presets or prompt text. Keep these versioned in catalog files. Existing writing_projects.metadata and writing_object_state.metadata are not a substitute for relational author preferences without validating branch scope, concurrency and lifecycle. If durable project-level author style settings are required, first define ownership, branch inheritance, revision, rollback, provenance and migration compatibility. Then consider a normalized table with project_uid, branch_uid if branch-scoped, revision, style_id, genre_ids JSON or child rows, guide version and updated_at. Do not write before migration tests and schema-version review.
Existing relevant storage: writing_projects, writing_object_state, writing_scene_notes, writing_scene_drafts, writing_audit, ledger, scene_state. No new generic graph tables.

## UI localization policy
Use concise visible labels only when unambiguous; full descriptions must be available by keyboard focus and an explicit help/disclosure control on touch. Hover-only is insufficient. Follow WCAG 2.2 SC 1.4.13: dismissible, hoverable, persistent. Use ellipsis for overflow, never truncate silently without accessible full text. Do not use ambiguous abbreviations for critical controls. Validate CJK width and German expansion at narrow viewports. Add shared legend only for stable recurring abbreviations; otherwise use per-field help.

## Verification still required
Run exact CI on final commit. Audit full prompt merge order, custom prompt injection order, tracker dependencies, locale key parity including es, browser geometry and screen-reader semantics. Do not mark implemented from this proposal.
