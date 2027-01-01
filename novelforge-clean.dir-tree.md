
```
novelforge-clean
├── benchmarks
│   └── retrieval
│       │── estaran_acceptance_v1.json
│       │── estaran_corpus_smoke.json
│       │── estaran_extended_v1.json
│       └── estaran_smoke.json
├── build
│   ├── bdist.win-amd64
│   └── lib
│       ├── novelforge_adapter
│       │   ├── sql
│       │   │   └── novelforge_adapter.sql
│       │   │── __init__.py
│       │   │── agent_reports.py
│       │   │── analytics.py
│       │   │── branches.py
│       │   │── candidates.py
│       │   │── canon_proposals.py
│       │   │── chapter_rollup_archive.py
│       │   │── chapter_synopsis_worker.py
│       │   │── common.py
│       │   │── context.py
│       │   │── continuity_review.py
│       │   │── drafts.py
│       │   │── editorial_review.py
│       │   │── event_actor_resolutions.py
│       │   │── freeform.py
│       │   │── impact_graph.py
│       │   │── ledger.py
│       │   │── lifecycle.py
│       │   │── literal_search.py
│       │   │── memory_queue.py
│       │   │── morphology.py
│       │   │── orchestration.py
│       │   │── ordering.py
│       │   │── placement_backfill.py
│       │   │── schema.py
│       │   │── search.py
│       │   │── source_policy.py
│       │   │── sqlite_snapshot.py
│       │   │── state_conditions.py
│       │   │── summary_projection.py
│       │   │── synopsis_validation.py
│       │   │── tests_compat.py
│       │   │── world_info_policy_lock.py
│       │   │── world_info.py
│       │   └── writing.py
│       ├── novelforge_runtime
│       │   ├── data
│       │   │   │── novelforge_fields.registry.json
│       │   │   └── NovelForge_v2.2.4.json
│       │   ├── web
│       │   │   ├── locales
│       │   │   │   │── de.json
│       │   │   │   │── en.json
│       │   │   │   │── fr.json
│       │   │   │   │── ja.json
│       │   │   │   │── ko.json
│       │   │   │   │── regions.json
│       │   │   │   │── ru.json
│       │   │   │   │── uk.json
│       │   │   │   └── zh.json
│       │   │   ├── modules
│       │   │   │   │── agents.js
│       │   │   │   │── api.js
│       │   │   │   │── branchcompare.js
│       │   │   │   │── branchgraph.js
│       │   │   │   │── canon.js
│       │   │   │   │── chronology.js
│       │   │   │   │── companion.js
│       │   │   │   │── continuity.js
│       │   │   │   │── corkboard.js
│       │   │   │   │── details.js
│       │   │   │   │── diagnostics-bootstrap.js
│       │   │   │   │── dom.js
│       │   │   │   │── editor.js
│       │   │   │   │── entities.js
│       │   │   │   │── export.js
│       │   │   │   │── exportreadiness.js
│       │   │   │   │── feature-registry.js
│       │   │   │   │── findreplace.js
│       │   │   │   │── help.js
│       │   │   │   │── highlights.js
│       │   │   │   │── i18n.js
│       │   │   │   │── import.js
│       │   │   │   │── lore.js
│       │   │   │   │── markdown.js
│       │   │   │   │── mentions.js
│       │   │   │   │── modern-layer.js
│       │   │   │   │── navigator.js
│       │   │   │   │── palette.js
│       │   │   │   │── plotgrid.js
│       │   │   │   │── presets.js
│       │   │   │   │── receipts.js
│       │   │   │   │── regexpost.js
│       │   │   │   │── relationshipmatrix.js
│       │   │   │   │── rewrite.js
│       │   │   │   │── sceneblueprint.js
│       │   │   │   │── scenehud.js
│       │   │   │   │── scenesplitmerge.js
│       │   │   │   │── semanticsearch.js
│       │   │   │   │── settings.js
│       │   │   │   │── shortcuts.js
│       │   │   │   │── state.js
│       │   │   │   │── statusboard.js
│       │   │   │   │── tensioncurve.js
│       │   │   │   │── workspace.js
│       │   │   │   │── worldinfo.js
│       │   │   │   └── writerblock.js
│       │   │   ├── vendor
│       │   │   │   ├── fonts
│       │   │   │   │   └── woff2
│       │   │   │   │       │── Inter-400.woff2
│       │   │   │   │       │── Inter-700.woff2
│       │   │   │   │       │── Literata-400.woff2
│       │   │   │   │       └── Literata-700.woff2
│       │   │   │   ├── i18n
│       │   │   │   │   │── de.umd.js
│       │   │   │   │   │── es.umd.js
│       │   │   │   │   │── fr.umd.js
│       │   │   │   │   │── id.umd.js
│       │   │   │   │   │── ja.umd.js
│       │   │   │   │   │── ko.umd.js
│       │   │   │   │   │── ru.umd.js
│       │   │   │   │   │── uk.umd.js
│       │   │   │   │   │── vi.umd.js
│       │   │   │   │   └── zh.umd.js
│       │   │   │   │── autumnnote.css
│       │   │   │   │── autumnnote.umd.js
│       │   │   │   │── icons.svg
│       │   │   │   │── LICENSE-AutumnNote-MIT.txt
│       │   │   │   │── LICENSE-DOMPurify-Apache-2.0.txt
│       │   │   │   │── LICENSE-DOMPurify-MPL-2.0.txt
│       │   │   │   │── LICENSE-Lucide-ISC.txt
│       │   │   │   │── LICENSE-Marked-MIT.txt
│       │   │   │   │── LICENSE-SortableJS-MIT.txt
│       │   │   │   │── marked-18.4.0.umd.js
│       │   │   │   │── OFL-Inter.txt
│       │   │   │   │── OFL-Literata.txt
│       │   │   │   │── purify-3.5.1.min.js
│       │   │   │   │── sortable.min.js
│       │   │   │   │── THIRD_PARTY_NOTICES.md
│       │   │   │   └── vendor-manifest.json
│       │   │   │── app.js
│       │   │   │── companion.css
│       │   │   │── diff.js
│       │   │   │── global.d.ts
│       │   │   │── index.html
│       │   │   │── jsconfig.json
│       │   │   │── modern-layer.css
│       │   │   │── patch-mobile.css
│       │   │   │── style.css
│       │   │   └── theme-refinement.css
│       │   │── __init__.py
│       │   │── __main__.py
│       │   │── agent_roles.py
│       │   │── backup.py
│       │   │── canon_extract.py
│       │   │── cli.py
│       │   │── core_prompt.py
│       │   │── declared_continuity_module.py
│       │   │── diagnostics.py
│       │   │── exporter.py
│       │   │── file_lock.py
│       │   │── hybrid_retrieval.py
│       │   │── importer.py
│       │   │── koboldcpp_client.py
│       │   │── mcp_server.py
│       │   │── module_contracts.py
│       │   │── module_policy.py
│       │   │── narrative_dna.py
│       │   │── narrative_style.py
│       │   │── observer_facade.py
│       │   │── preset_png.py
│       │   │── presets_catalog.json
│       │   │── presets.py
│       │   │── profiles.py
│       │   │── providers.py
│       │   │── retrieval_benchmark.py
│       │   │── retrieval_boundary.py
│       │   │── retrieval_fts_baseline.py
│       │   │── retrieval_ledger_bridge.py
│       │   │── retrieval_model_ranker.py
│       │   │── retrieval_model_verify.py
│       │   │── retrieval_writing_bridge.py
│       │   │── rewrite.py
│       │   │── rolling_backup.py
│       │   │── runtime.py
│       │   │── token_usage.py
│       │   │── web.py
│       │   └── worldinfo.py
│       │── novelforge_maintenance.py
│       └── novelforge_output_contract.py
├── data
│   │── narrative_style_presets.json.lock.lock
│   │── novelforge.db.maintenance.lock
│   │── providers.example.json
│   └── runtime_diagnostics.jsonl.lock
├── docs
│   │── ACTOR_RESOLUTION_BLAST_RADIUS_CONTEXT_PACK_2026-12-22.md
│   │── ADAPTER_0.1.5_P0_PROGRESS.md
│   │── ADAPTER_0.1.5_P0_SPEC.md
│   │── ADAPTER_0.1.5_P1_BRANCH_MANAGER_DESIGN.md
│   │── ADAPTER_0.1.7_CHAPTER_SCENE_ENGINE_DESIGN.md
│   │── ADAPTER_MODULE_MAP.md
│   │── AGENT_REPORT_PERSISTENCE_DESIGN.md
│   │── AGENT_ROLES.md
│   │── APP_JS_MODULE_SPLIT_PLAN.md
│   │── APPEARANCE_SQLITE_OPENERS.md
│   │── BRAND_ABOUT_COLOR_EXPORT_AUDIT_2026-12-20.md
│   │── CANDIDATE_GENERATION_WORKFLOW.md
│   │── CHAPTER_SUMMARY_ROLLUP_0.1.27_CONTRACT.md
│   │── chapter_synopsis_contract.md
│   │── CONTEXT_SEARCH_SNAPSHOT_CONSISTENCY.md
│   │── CONTINUITY_DECLARATIONS_UI.md
│   │── CONTINUITY_TIMELINES_AND_IMPACT.md
│   │── CROSS_DOMAIN_IMPACT_GRAPH_2026-12-22.md
│   │── DOCX_EXPORT_AND_HELP_REFRESH_2026-12-20.md
│   │── DURABLE_MEMORY_QUEUE_CONTRACT_PROPOSAL_2026-12-22.md
│   │── DURABLE_SUMMARY_QUEUE_0.1.26.md
│   │── E1_RAW_OUTPUT_VALIDATOR_NOTES.md
│   │── EPISTEMIC_KNOWLEDGE_CONTRACT_0.2.3.md
│   │── ESTARAN_REFERENCE_GUIDE_RU.md
│   │── ESTARAN_REFERENCE_PROJECT_NEXT_PHASE_2026-12-22.md
│   │── ESTARAN_REFERENCE_PROJECT.md
│   │── EVENT_ACTOR_RESOLUTIONS_0.2.9.md
│   │── EXTERNAL_RESEARCH_REFRESH_2026-12-23.md
│   │── FREEFORM_MANUSCRIPT_CANDIDATES.md
│   │── GENRE_EXPANSION_2026-12-27.md
│   │── GENRE_LOCALE_SQLITE_AUDIT_2026-12-27.md
│   │── GRAPH_BACKEND_RESEARCH.md
│   │── HYBRID_NARRATIVE_MEMORY_2026-12-27.md
│   │── HYBRID_RETRIEVAL_RUNBOOK.md
│   │── ISOLATED_DEVELOPMENT_PLAN_E1_E8.md
│   │── KNOWLEDGE_ACL_REVEAL_AND_TEMPORAL_AUDIT_2026-12-22.md
│   │── LIGHTWEIGHT_UI_OPTIONS_2026-12-04.md
│   │── LIVE_KOBOLDCPP_BEHAVIORAL_GATE.md
│   │── LOCAL_ACCEPTANCE.md
│   │── LOCAL_ST_KOBOLD_SMOKE.md
│   │── LOCAL_TESTING_AND_DIAGNOSTICS_2026-12-05.md
│   │── LORE_BACKUP_AUTHOR_VOICE_2026-12-20.md
│   │── MARKDOWN_PREVIEW_SECURITY_PLAN_2026-12-04.md
│   │── MEMORY_ARCHITECTURE_REVIEW_2026-12-22.md
│   │── MEMORY_LIFECYCLE_QUEUE_RECALL_ROADMAP_2026-12-22.md
│   │── MODEL_PROVIDERS.md
│   │── MODULE_CONTEXT_INJECTION_DESIGN.md
│   │── MODULE_STYLE_POLICY.md
│   │── NARRATIVE_KNOWLEDGE_ACL_PLAN3.md
│   │── NARRATIVE_STYLE_CONTROLS_PHASE1.md
│   │── OPTIONAL_MODULES.md
│   │── PERFORMANCE_DEPENDENCIES_AUDIT_2026-12-21.md
│   │── PLAN3_IMPLEMENTATION_PROTOTYPE_UI_AUDIT_2026-12-28.md
│   │── PRESET_RUNTIME_STYLES_AND_SPECIALIZED_CATALOG_2026-12-20.md
│   │── PROJECT_HANDOFF_2026-12-04.md
│   │── PROJECT_HANDOFF_2026-12-05.md
│   │── PROJECT_LANDSCAPE_2026-12-23.md
│   │── RECORD_DEPENDENCY_GRAPH_AUDIT_2026-12-21.md
│   │── REFERENCE_PROJECTS_REVIEW_2026-12-04.md
│   │── RETRIEVAL_BOUNDARY_PLAN3.md
│   │── RETRIEVAL_LEDGER_BRIDGE_PLAN3.md
│   │── RETRIEVAL_WRITING_BRIDGE_PLAN3.md
│   │── REVIEW_RECOMMENDATIONS2_AUDIT_2026-12-22.md
│   │── REVIEW_RECOMMENDATIONS3_AUDIT_2026-12-22.md
│   │── SEARCH_MORPHOLOGY_TRIGRAM_AND_VALIDATION_DEPENDENCIES_2026-12-22.md
│   │── SILLYTAVERN_1_19_1_INTEGRATION_AUDIT.md
│   │── SILLYTAVERN_1_20_1_PROVIDER_DISPATCH_AUDIT.md
│   │── SILLYTAVERN_1_20_1_WORLD_INFO_PREINJECTION_AUDIT.md
│   │── SQLITE_CONNECTION_INVENTORY.md
│   │── STAGE2C_CONTRACT_MOVE.md
│   │── STANDALONE_KOBOLDCPP_QUICKSTART.md
│   │── STANDALONE_KOBOLDCPP_RUNTIME_PLAN.md
│   │── SUMMARY_QUEUE_USER_GUIDE_RU.md
│   │── SUMMARY_TAINT_0.2.7.md
│   │── UI_LIBRARIES_AND_NOVEL_PROJECTS_AUDIT_2026-12-04.md
│   │── UI_MODULE_AUDIT_2026-12-05.md
│   │── UI_STATE_INVENTORY_2026-12-04.md
│   │── UI_UX_AUDIT_2026-12-23.md
│   │── UX_UI_2_0_ARCHITECTURE.md
│   │── WORLD_INFO_SOURCE_POLICY_CONTRACT_0.2.8.md
│   └── WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md
├── examples
│   └── estaran_reference_project.json
├── novelforge_adapter                  # Connects fiction writing workflows to storage and tools
│   ├── contracts                       # Defines shared data contracts
│   │   │── __init__.py                 # Exposes shared contract types
│   │   └── chapter_summary.py          # Defines the structure of chapter summaries
│   ├── sql                             # Holds database setup scripts
│   │   └── novelforge_adapter.sql      # Defines database tables and indexes
│   │── __init__.py                     # Exposes the adapter package interface
│   │── agent_reports.py                # Organizes reports from writing agents
│   │── analytics_diff_metrics.py       # Measures changes between narrative revisions
│   │── analytics_narrative.py          # Analyzes story structure and development
│   │── analytics.py                    # Provides access to narrative analytics
│   │── branches_cherry_pick.py         # Applies selected changes across story branches
│   │── branches.py                     # Manages alternate story branches
│   │── candidates.py                   # Tracks candidate changes for consideration
│   │── canon_proposals.py              # Manages proposed additions and changes to canon
│   │── chapter_rollup_archive.py       # Archives consolidated chapter summaries
│   │── chapter_synopsis_worker.py      # Processes chapter synopsis jobs
│   │── common.py                       # Provides utilities shared across the adapter
│   │── context.py                      # Assembles story context for writing tasks
│   │── continuity_review_index.py      # Indexes continuity findings for lookup
│   │── continuity_review_lifecycle.py  # Manages continuity reviews through their stages
│   │── continuity_review.py            # Coordinates reviews for story consistency
│   │── drafts.py                       # Manages work in progress manuscripts
│   │── editorial_review.py             # Records editorial feedback on drafts
│   │── event_actor_resolutions.py      # Resolves references to participants in story events
│   │── freeform.py                     # Handles unstructured writing content
│   │── impact_graph_pack.py            # Bundles related changes for impact analysis
│   │── impact_graph_visibility.py      # Filters which impact graph elements are visible
│   │── impact_graph.py                 # Maps dependencies and downstream effects of changes
│   │── ledger_impact_preview.py        # Previews downstream effects of ledger changes
│   │── ledger_purge.py                 # Removes ledger records and related data
│   │── ledger.py                       # Records and retrieves story ledger entries
│   │── lifecycle.py                    # Coordinates state transitions across adapter workflows
│   │── literal_search.py               # Finds exact text matches
│   │── memory_queue_rollup.py          # Consolidates queued story memory updates
│   │── memory_queue_worker.py          # Processes pending story memory jobs
│   │── memory_queue.py                 # Queues story memory updates for processing
│   │── morphology.py                   # Handles word forms and inflections
│   │── orchestration.py                # Coordinates multistep writing workflows
│   │── ordering.py                     # Determines the sequence of story items
│   │── placement_backfill.py           # Fills missing placement data for existing records
│   │── reveal_conditions.py            # Determines when story information can be revealed
│   │── schema.py                       # Defines and manages the database structure
│   │── search.py                       # Finds relevant content across stored story material
│   │── source_policy.py                # Determines which sources may inform story data
│   │── sqlite_snapshot.py              # Captures point in time copies of SQLite data
│   │── state_conditions.py             # Evaluates conditions against current story state
│   │── summary_projection.py           # Derives summary views from underlying story records
│   │── synopsis_validation.py          # Checks synopses against content and format requirements
│   │── tests_compat.py                 # Supports tests across adapter interface versions
│   │── world_info_policy_lock.py       # Prevents changes to locked world information policies
│   │── world_info.py                   # Manages story world reference material
│   │── writing_audit.py                # Records an audit trail for writing changes
│   │── writing_project_config.py       # Manages settings for writing projects
│   │── writing_scene_lifecycle.py      # Manages scenes through workflow stages
│   │── writing_scene_mutations.py      # Applies edits to scene records
│   │── writing_sidecars.py             # Manages supplemental data alongside writing content
│   └── writing.py                      # Provides operations for writing projects and scenes
├── novelforge_runtime                  # Runs the writing workspace and serves its interface
│   ├── data                            # Bundled configuration and field definitions
│   │   │── novelforge_fields.registry.json  # Defines recognized fields for writing projects
│   │   └── NovelForge_v2.2.4.json      # Provides a versioned NovelForge configuration
│   ├── web                             # Browser interface and static assets
│   │   ├── locales                     # Application translations and locale metadata
│   │   │   │── de.json                 # German application translations
│   │   │   │── en.json                 # English application translations
│   │   │   │── fr.json                 # French application translations
│   │   │   │── ja.json                 # Japanese application translations
│   │   │   │── ko.json                 # Korean application translations
│   │   │   │── regions.json            # Maps locales to regional metadata
│   │   │   │── ru.json                 # Russian application translations
│   │   │   │── uk.json                 # Ukrainian application translations
│   │   │   └── zh.json                 # Chinese application translations
│   │   ├── modules                     # Client features and shared browser utilities
│   │   │   │── agents.js               # Manages writing assistant roles and controls
│   │   │   │── api.js                  # Sends browser requests to the backend
│   │   │   │── branchcompare.js        # Compares differences between story branches
│   │   │   │── branchgraph.js          # Visualizes relationships between story branches
│   │   │   │── canon.js                # Displays and manages established story facts
│   │   │   │── chronology.js           # Displays story events in chronological order
│   │   │   │── companion.js            # Controls the writing companion interface
│   │   │   │── continuity.js           # Shows continuity checks and story inconsistencies
│   │   │   │── corkboard.js            # Arranges story cards on a visual board
│   │   │   │── details.js              # Displays details for the current selection
│   │   │   │── diagnostics-bootstrap.js  # Starts browser diagnostics during app initialization
│   │   │   │── dom.js                  # Shares helpers for working with page elements
│   │   │   │── editor.js               # Handles manuscript editing in the browser
│   │   │   │── entities.js             # Manages story entities in the interface
│   │   │   │── export.js               # Lets users export writing projects
│   │   │   │── exportreadiness.js      # Shows whether the manuscript is ready to export
│   │   │   │── feature-registry.js     # Tracks available browser features
│   │   │   │── findreplace.js          # Finds and replaces text in the manuscript
│   │   │   │── help.js                 # Provides in-app help and guidance
│   │   │   │── highlights.js           # Manages highlighted passages in the editor
│   │   │   │── i18n.js                 # Loads translations and switches interface languages
│   │   │   │── import.js               # Lets users import manuscript and project data
│   │   │   │── lore.js                 # Provides an interface for story lore
│   │   │   │── markdown.js             # Renders Markdown for browser display
│   │   │   │── mentions.js             # Handles entity mentions in the writing interface
│   │   │   │── modern-layer.js         # Applies the modern interface layer
│   │   │   │── navigator.js            # Navigates the manuscript and project structure
│   │   │   │── palette.js              # Finds and launches commands from a palette
│   │   │   │── plotgrid.js             # Organizes plot points in a grid
│   │   │   │── presets.js              # Lets users browse and apply presets
│   │   │   │── receipts.js             # Displays records of writing operations
│   │   │   │── regexpost.js            # Applies regex rules to generated text
│   │   │   │── relationshipmatrix.js   # Maps relationships between story entities
│   │   │   │── retrieval.js            # Controls how story context is retrieved
│   │   │   │── rewrite.js              # Runs rewrite actions from the editor
│   │   │   │── sceneblueprint.js       # Plans scenes with structured outlines
│   │   │   │── scenehud.js             # Displays scene context alongside the editor
│   │   │   │── scenesplitmerge.js      # Splits and combines manuscript scenes
│   │   │   │── semanticsearch.js       # Finds story material by meaning
│   │   │   │── settings.js             # Displays and updates application preferences
│   │   │   │── shortcuts.js            # Handles keyboard shortcuts
│   │   │   │── state.js                # Maintains shared browser application state
│   │   │   │── statusboard.js          # Summarizes project status at a glance
│   │   │   │── tensioncurve.js         # Charts tension across the manuscript
│   │   │   │── workspace.js            # Manages the active writing workspace
│   │   │   │── worldinfo.js            # Manages setting details and world entries
│   │   │   └── writerblock.js          # Offers prompts to help overcome writing blocks
│   │   ├── vendor                      # Bundled third-party libraries and assets
│   │   │   ├── fonts                   # Bundled typefaces for the browser interface
│   │   │   │   └── woff2               # Compressed font files for browser delivery
│   │   │   │       │── Inter-400.woff2  # Regular sans-serif for interface text
│   │   │   │       │── Inter-700.woff2  # Bold sans-serif for interface emphasis
│   │   │   │       │── Literata-400.woff2  # Regular serif for manuscript text
│   │   │   │       └── Literata-700.woff2  # Bold serif for manuscript emphasis
│   │   │   ├── i18n                    # Bundled translations for the rich-text editor
│   │   │   │   │── de.umd.js           # German rich-text editor translations
│   │   │   │   │── es.umd.js           # Spanish rich-text editor translations
│   │   │   │   │── fr.umd.js           # French rich-text editor translations
│   │   │   │   │── id.umd.js           # Indonesian rich-text editor translations
│   │   │   │   │── ja.umd.js           # Japanese rich-text editor translations
│   │   │   │   │── ko.umd.js           # Korean rich-text editor translations
│   │   │   │   │── ru.umd.js           # Russian rich-text editor translations
│   │   │   │   │── uk.umd.js           # Ukrainian rich-text editor translations
│   │   │   │   │── vi.umd.js           # Vietnamese rich-text editor translations
│   │   │   │   └── zh.umd.js           # Chinese rich-text editor translations
│   │   │   │── autumnnote.css          # Styles the rich-text editor and its controls
│   │   │   │── autumnnote.umd.js       # Provides rich-text editing in the browser
│   │   │   │── icons.svg               # Provides reusable vector interface icons
│   │   │   │── LICENSE-AutumnNote-MIT.txt  # Records MIT terms for the rich-text editor
│   │   │   │── LICENSE-DOMPurify-Apache-2.0.txt  # Records Apache terms for the HTML sanitizer
│   │   │   │── LICENSE-DOMPurify-MPL-2.0.txt  # Records Mozilla terms for the HTML sanitizer
│   │   │   │── LICENSE-Lucide-ISC.txt  # Records ISC terms for the icon set
│   │   │   │── LICENSE-Marked-MIT.txt  # Records MIT terms for the Markdown parser
│   │   │   │── LICENSE-SortableJS-MIT.txt  # Records MIT terms for drag-and-drop support
│   │   │   │── marked-18.4.0.umd.js    # Converts Markdown to HTML
│   │   │   │── OFL-Inter.txt           # Records Open Font License terms for Inter
│   │   │   │── OFL-Literata.txt        # Records Open Font License terms for Literata
│   │   │   │── purify-3.5.1.min.js     # Sanitizes HTML before browser rendering
│   │   │   │── sortable.min.js         # Enables drag-and-drop reordering
│   │   │   │── THIRD_PARTY_NOTICES.md  # Collects acknowledgments for bundled dependencies
│   │   │   └── vendor-manifest.json    # Inventories bundled dependencies and assets
│   │   │── app.js                      # Initializes the browser app and connects features
│   │   │── companion.css               # Styles the writing companion interface
│   │   │── diff.js                     # Computes differences between versions of text
│   │   │── global.d.ts                 # Declares types for shared browser globals
│   │   │── index.html                  # Defines the browser app shell
│   │   │── jsconfig.json               # Configures JavaScript tooling for the frontend
│   │   │── modern-layer.css            # Styles the modern interface layer
│   │   │── patch-mobile.css            # Adapts the interface to mobile screens
│   │   │── style.css                   # Defines base layout and visual styles
│   │   └── theme-refinement.css        # Refines existing themes with visual overrides
│   │── __init__.py                     # Initializes the Python runtime package
│   │── __main__.py                     # Launches the runtime as a Python module
│   │── add_locale.bat                  # Automates locale setup on Windows
│   │── agent_roles.py                  # Defines roles for writing assistants
│   │── backup.py                       # Creates backups of writing project data
│   │── canon_extract.py                # Extracts story facts from manuscript text
│   │── cli.py                          # Parses and dispatches command-line actions
│   │── core_prompt.py                  # Builds the base prompt for writing requests
│   │── declared_continuity_module.py   # Runs continuity checks against declared story facts
│   │── diagnostics.py                  # Collects runtime health and troubleshooting information
│   │── exporter.py                     # Converts project data into export formats
│   │── file_lock.py                    # Coordinates concurrent access to project files
│   │── hybrid_retrieval.py             # Combines keyword and semantic retrieval
│   │── importer.py                     # Loads external material into writing projects
│   │── koboldcpp_client.py             # Sends generation requests to a KoboldCpp server
│   │── mcp_server.py                   # Exposes runtime tools through Model Context Protocol
│   │── mention_projection.py           # Maps manuscript mentions to story entities
│   │── module_context.py               # Builds execution context for runtime modules
│   │── module_contracts.py             # Defines interfaces and data contracts for modules
│   │── module_policy_host.py           # Applies module policies within the runtime host
│   │── module_policy.py                # Defines rules governing runtime module execution
│   │── narrative_dna.py                # Represents defining traits of a narrative
│   │── narrative_style.py              # Handles narrative voice and style settings
│   │── observer_facade.py              # Provides a unified interface for runtime observers
│   │── preset_png.py                   # Handles preset data embedded in PNG images
│   │── presets_catalog.json            # Lists available built-in presets
│   │── presets_sillytavern.py          # Adapts SillyTavern presets for NovelForge
│   │── presets.py                      # Loads and manages writing presets
│   │── profiles.py                     # Manages reusable runtime configuration profiles
│   │── providers.py                    # Connects the runtime to model providers
│   │── retrieval_benchmark.py          # Measures retrieval quality and performance
│   │── retrieval_boundary.py           # Defines the retrieval subsystem interface
│   │── retrieval_fts_baseline.py       # Provides a full-text search baseline
│   │── retrieval_ledger_bridge.py      # Connects context retrieval to story ledger data
│   │── retrieval_model_ranker.py       # Ranks retrieved candidates with a model
│   │── retrieval_model_verify.py       # Checks retrieved candidates with a model
│   │── retrieval_orchestrator.py       # Coordinates stages of context retrieval
│   │── retrieval_vector_store.py       # Stores embeddings and retrieves similar entries
│   │── retrieval_writing_bridge.py     # Passes retrieved context to writing workflows
│   │── rewrite.py                      # Processes manuscript rewrite requests
│   │── rolling_backup.py               # Rotates project snapshots according to retention rules
│   │── runtime_helpers.py              # Provides shared runtime utilities
│   │── runtime.py                      # Coordinates core project and writing operations
│   │── token_usage.py                  # Tracks model token consumption
│   │── web_jobs.py                     # Manages background jobs for web requests
│   │── web.py                          # Serves the browser interface and backend API
│   └── worldinfo.py                    # Manages world entries for story context
├── novelforge.egg-info
│   │── dependency_links.txt
│   │── PKG-INFO
│   │── requires.txt
│   │── SOURCES.txt
│   └── top_level.txt
├── patches
│   ├── sillytavern-1.20.1
│   │   │── 0001-world-info-preinjection.patch
│   │   └── README.md
│   └── sillytavern-1.20.2
│       │── 0001-world-info-preinjection.patch
│       └── README.md
├── scripts
│   │── benchmark_p2_morphology_and_short.py
│   │── benchmark_retrieval_fts.py
│   │── benchmark_retrieval_models.py
│   │── download_retrieval_models.py
│   └── evaluate_retrieval.py
├── sillytavern-extension               # SillyTavern client extension integration
│   │── index.js                        # Initializes client extension functionality
│   │── manifest.json                   # Declares extension metadata and loading configuration
│   │── package.json                    # Defines package metadata and dependencies
│   │── README.md                       # Documents extension setup and usage
│   │── style.css                       # Styles extension interface elements
│   │── world-info-context.mjs          # Manages world information context
│   └── world-info-preinjection.mjs     # Prepares world information before context injection
├── sillytavern-server-plugin           # SillyTavern backend plugin integration
│   │── index.mjs                       # Initializes backend plugin functionality
│   │── memory_inference.py             # Performs memory inference processing
│   │── memory-runner.mjs               # Coordinates memory processing execution
│   │── package.json                    # Defines package metadata and dependencies
│   │── README.md                       # Documents backend plugin setup and usage
│   │── worker-lifecycle.mjs            # Manages worker startup and shutdown
│   │── worker-transport.mjs            # Handles communication with worker processes
│   │── worker.py                       # Executes background processing tasks
│   │── world-info-authorization-route.mjs  # Handles world information authorization requests
│   │── world-info-bridge.mjs           # Bridges world information between components
│   │── world-info-dispatch-state.mjs   # Tracks world information dispatch state
│   │── world-info-dispatch.mjs         # Dispatches world information processing requests
│   │── world-info-host.mjs             # Hosts world information integration services
│   │── world-info-lock-owner.mjs       # Tracks world information lock ownership
│   │── world-info-policy-registry.mjs  # Registers world information handling policies
│   └── world-info-provider-guard.mjs   # Guards access to world information providers
├── tests
│   ├── fixtures
│   │   ├── sillytavern-provider-wire-test
│   │   │   └── index.mjs
│   │   └── novelforge_reference_project.json
│   │── discovery_audit.py
│   │── helpers.py
│   │── load_reference_project.py
│   │── stage2e_crash_child.py
│   │── test_adapter_0110_writing_context.py
│   │── test_adapter_0123_memory_queue_schema.py
│   │── test_adapter_0127_summary_queue.py
│   │── test_adapter_015_migration.py
│   │── test_adapter_015_provenance.py
│   │── test_adapter_016_branch_manager.py
│   │── test_adapter_017_writing_hierarchy.py
│   │── test_adapter_018_character_arc.py
│   │── test_adapter_018_writing_state.py
│   │── test_adapter_019_writing_drafts.py
│   │── test_adapter_020_placements.py
│   │── test_adapter_version_hygiene.py
│   │── test_agent_reports.py
│   │── test_agent_roles.py
│   │── test_analytics.py
│   │── test_author_notes_audit.py
│   │── test_authoring_lists.py
│   │── test_authoring_ui_js.py
│   │── test_authoring_ui_visual_e2e.py
│   │── test_backup_readonly.py
│   │── test_behavioral_runner_contract.py
│   │── test_block_c_lore_backup_voice.py
│   │── test_book_lifecycle_and_scene_delete.py
│   │── test_canon_extract.py
│   │── test_canon_proposals.py
│   │── test_chapter_synopsis_contract.py
│   │── test_cherry_pick_ledger_chunking.py
│   │── test_cjk_trigram_search.py
│   │── test_compile_source_policy_contract.py
│   │── test_context_search_snapshot_consistency.py
│   │── test_continuity_lint_endpoint.py
│   │── test_continuity_lint_rules.py
│   │── test_declared_continuity_module.py
│   │── test_declared_continuity.py
│   │── test_direct_profile_fix.py
│   │── test_discovery_audit.py
│   │── test_docx_export.py
│   │── test_editorial_review.py
│   │── test_estaran_extended_reference.py
│   │── test_estaran_lifecycle_e2e.py
│   │── test_estaran_retrieval_acceptance.py
│   │── test_event_actor_resolutions_http.py
│   │── test_exporter_metadata.py
│   │── test_extended_style_preset_catalog.py
│   │── test_feature_registry.mjs
│   │── test_file_lock.py
│   │── test_font_editor_browser.py
│   │── test_font_faces_browser.py
│   │── test_freeform_triggers_and_search.py
│   │── test_fts_repair.py
│   │── test_fts_scene_note_type_sync.py
│   │── test_generated_manuscript_scale.py
│   │── test_genre_catalog_audit.py
│   │── test_help_dialog_e2e.py
│   │── test_hybrid_retrieval.py
│   │── test_impact_graph.py
│   │── test_ledger_actor_resolution_negative.py
│   │── test_ledger_commit_atomicity.py
│   │── test_ledger_crash_recovery.py
│   │── test_lifecycle_cascade_edit.py
│   │── test_literal_search.py
│   │── test_local_acceptance_launcher.py
│   │── test_local_koboldcpp_smoke.mjs
│   │── test_local_test_runner.py
│   │── test_maintenance_lease.py
│   │── test_markdown_html_safe.py
│   │── test_markdown_preview_e2e.py
│   │── test_markdown_preview_security.cjs
│   │── test_mcp_server.py
│   │── test_memory_inference_synopsis.py
│   │── test_memory_inference.py
│   │── test_memory_runner.mjs
│   │── test_mention_projection_contract.py
│   │── test_module_context_preview.py
│   │── test_module_contracts.py
│   │── test_module_policy_host.py
│   │── test_module_policy.py
│   │── test_morphology.py
│   │── test_multilingual_search.py
│   │── test_narrative_dna.py
│   │── test_narrative_knowledge_acl.py
│   │── test_narrative_style_generate_e2e.py
│   │── test_narrative_style_presets.py
│   │── test_narrative_style_scope.py
│   │── test_narrative_style_ui_contract.py
│   │── test_narrative_style.py
│   │── test_ordering.py
│   │── test_output_contract_adapter.py
│   │── test_output_contract_raw.py
│   │── test_patch_compat_browser.py
│   │── test_pdf_export.py
│   │── test_phase6_autorepair.py
│   │── test_phase6_backup_ui.py
│   │── test_phase6_cherry_pick.py
│   │── test_phase6_export.py
│   │── test_phase6_import.py
│   │── test_phase6_preset_png.py
│   │── test_phase6_registry_stats.py
│   │── test_phase6_rolling_backup.py
│   │── test_phase6_routing.py
│   │── test_phase6_summaries.py
│   │── test_phase6_token_usage.py
│   │── test_phase6_worldinfo.py
│   │── test_phase7_branchcompare_e2e.py
│   │── test_phase7_branchcompare.py
│   │── test_phase7_highlights_e2e.py
│   │── test_phase7_regex_ruby.py
│   │── test_phase7_remaining_e2e.py
│   │── test_phase7_rewrite_e2e.py
│   │── test_phase7_rewrite.py
│   │── test_phase7_scenesplitmerge_e2e.py
│   │── test_phase7_scenesplitmerge.py
│   │── test_phase7_scenestep_e2e.py
│   │── test_phase7_sheet_style_e2e.py
│   │── test_phase8_corkboard_e2e.py
│   │── test_phase8_graphs_findreplace.py
│   │── test_phase8_nested_tree_dnd.py
│   │── test_phase8_plotgrid_e2e.py
│   │── test_phase8_receipts_e2e.py
│   │── test_placement_backfill.py
│   │── test_placement_concurrency.py
│   │── test_placement_integration_surfaces.py
│   │── test_popovers_positioning_browser.py
│   │── test_portable_runtime.py
│   │── test_presets_http.py
│   │── test_presets.py
│   │── test_profiles_and_prompt_editor.py
│   │── test_provider_capability_probe.py
│   │── test_provider_catalog_e2e.py
│   │── test_provider_pinning.py
│   │── test_provider_runtime.py
│   │── test_provider_streaming.py
│   │── test_quick_idea_inbox.py
│   │── test_record_dependency_ingestion.py
│   │── test_reference_project_fixture.py
│   │── test_repository_integrity_guard.py
│   │── test_retrieval_benchmark_input.py
│   │── test_retrieval_benchmark.py
│   │── test_retrieval_boundary.py
│   │── test_retrieval_fts_baseline.py
│   │── test_retrieval_ledger_bridge.py
│   │── test_retrieval_model_ranker.py
│   │── test_retrieval_model_verify.py
│   │── test_retrieval_preview.py
│   │── test_retrieval_sqlite_fence.py
│   │── test_retrieval_vector_store.py
│   │── test_retrieval_writing_bridge.py
│   │── test_reveal_condition_gate.py
│   │── test_runtime_diagnostics_process.py
│   │── test_runtime_observer_integration.py
│   │── test_runtime_observer_server_lifecycle.py
│   │── test_runtime_profiles.py
│   │── test_scene_steering.py
│   │── test_schema_029_event_actor_resolutions.py
│   │── test_sillytavern_preinjection_patch.py
│   │── test_sillytavern_worker.py
│   │── test_sillytavern_world_info_context.mjs
│   │── test_sillytavern_world_info_preinjection.mjs
│   │── test_source_policy_egress.py
│   │── test_source_policy_foundation.py
│   │── test_source_policy_http.py
│   │── test_source_policy_schema.py
│   │── test_sqlite_snapshot.py
│   │── test_sqlite_store_recovery.py
│   │── test_stage2e_extended_matrix.py
│   │── test_standalone_backup.py
│   │── test_standalone_runtime.py
│   │── test_standalone_web.py
│   │── test_state_conditions.py
│   │── test_summary_taint_http.py
│   │── test_summary_taint.py
│   │── test_swipe_integrity.py
│   │── test_temporal_truth_fixtures.py
│   │── test_tier0_pinned_target_lang.py
│   │── test_ui_i18n.py
│   │── test_windows_launcher.py
│   │── test_worker_lifecycle.mjs
│   │── test_worker_transport.mjs
│   │── test_workspace_shortcuts.py
│   │── test_world_info_activation_runtime.py
│   │── test_world_info_authorization_route.mjs
│   │── test_world_info_bridge.mjs
│   │── test_world_info_host_snapshot.mjs
│   │── test_world_info_policy_contract.py
│   │── test_world_info_policy_lock.py
│   │── test_world_info_provider_guard.mjs
│   │── test_world_info_registry_dispatch.mjs
│   │── test_world_info_registry_path.mjs
│   └── test_writing_hierarchy_api.py
├── tools
│   │── _add_help_locales.py
│   │── _add_i85_locales.py
│   │── _add_phase7_locales.py
│   │── apply_e9_hotfix.py
│   │── benchmark_p2_morphology_and_short.py
│   │── benchmark_serializers.py
│   │── guard_repository_integrity.py
│   │── lint_gate.py
│   │── local_test_runner.py
│   │── merge_companion_locales.py
│   │── patch_index_i18n.py
│   │── recover_world_info_policy_lock.mjs
│   │── run_local_acceptance.bat
│   │── run_local_st_kobold_smoke.bat
│   │── st_world_info_live_fixture.py
│   │── test_local_koboldcpp.mjs
│   │── test_sillytavern_runtime.mjs
│   └── wheel_gate_test.py
│── разбиение.txt
│── разбиение2.txt
│── AGENTS.md
│── batch.prof
│── behavioral_scenarios.json
│── budget_measure.py
│── build_portable_runtime.bat
│── compat_check.py
│── contract_smoke_check.py
│── DETAILED_CORE_AND_ADAPTER.md
│── exported.json
│── LICENSE
│── local_test_runner.bat
│── MIGRATION_0.2.0_DESIGN.md
│── novelforge_adapter.sql
│── novelforge_adapter0_1_10.py
│── novelforge_adapter0.1.4.py
│── novelforge_contract.schema.json
│── novelforge_fields.registry.json
│── novelforge_maintenance.py
│── novelforge_menu.bat
│── novelforge_output_contract.py
│── NovelForge_v2.2.4.json
│── novelforge.local.bat.example
│── Plan.md
│── PLAN2.md
│── PLAN3.md
│── PLAN4.md
│── profile.prof
│── pyproject.toml
│── README.en.md
│── README.md
│── README.uk.md
│── remaining-plan-2-3-4-consolidated.md
│── REPORT_AUDIT_FIXES.md
│── requirements-retrieval.txt
│── run_behavioral_tests.py
│── SCENE_PERMANENT_DELETE_CONTRACT.md
│── setup_novelforge.bat
│── skills-lock.json
│── st_roundtrip.py
└── test_novelforge_complete.py
```

