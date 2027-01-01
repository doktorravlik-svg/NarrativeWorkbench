<!-- Generated from Git tree 8b5b19015b6d5d94ac06856199dad5badb6324d1; includes tracked files and directories. -->

```text
NarrativeWorkbench

├── .agents/
│   └── skills/
│       ├── novelforge-adapter/
│       │   └── SKILL.md
│       └── novelforge-ui/
│           ├── references/
│           │   ├── design-tokens.md
│           │   ├── project-structure.md
│           │   └── vendor-contracts.md
│           └── SKILL.md
├── .gitattributes
├── .github/
│   └── workflows/
│       ├── adapter-tests.yml
│       └── ui-visual-e2e.yml
├── .gitignore
├── AGENTS.md
├── behavioral_scenarios.json
├── benchmarks/
│   └── retrieval/
│       ├── estaran_acceptance_v1.json
│       ├── estaran_corpus_smoke.json
│       ├── estaran_extended_v1.json
│       └── estaran_smoke.json
├── budget_measure.py
├── build_portable_runtime.bat
├── compat_check.py
├── contract_smoke_check.py
├── data/
│   └── providers.example.json
├── DETAILED_CORE_AND_ADAPTER.md
├── docs/
│   ├── ACTOR_RESOLUTION_BLAST_RADIUS_CONTEXT_PACK_2026-12-22.md
│   ├── ADAPTER_0.1.5_P0_PROGRESS.md
│   ├── ADAPTER_0.1.5_P0_SPEC.md
│   ├── ADAPTER_0.1.5_P1_BRANCH_MANAGER_DESIGN.md
│   ├── ADAPTER_0.1.7_CHAPTER_SCENE_ENGINE_DESIGN.md
│   ├── ADAPTER_MODULE_MAP.md
│   ├── AGENT_REPORT_PERSISTENCE_DESIGN.md
│   ├── AGENT_ROLES.md
│   ├── APP_JS_MODULE_SPLIT_PLAN.md
│   ├── APPEARANCE_SQLITE_OPENERS.md
│   ├── BRAND_ABOUT_COLOR_EXPORT_AUDIT_2026-12-20.md
│   ├── CANDIDATE_GENERATION_WORKFLOW.md
│   ├── CHAPTER_SUMMARY_ROLLUP_0.1.27_CONTRACT.md
│   ├── chapter_synopsis_contract.md
│   ├── CONTEXT_SEARCH_SNAPSHOT_CONSISTENCY.md
│   ├── CONTINUITY_DECLARATIONS_UI.md
│   ├── CONTINUITY_TIMELINES_AND_IMPACT.md
│   ├── CROSS_DOMAIN_IMPACT_GRAPH_2026-12-22.md
│   ├── DOCX_EXPORT_AND_HELP_REFRESH_2026-12-20.md
│   ├── DURABLE_MEMORY_QUEUE_CONTRACT_PROPOSAL_2026-12-22.md
│   ├── DURABLE_SUMMARY_QUEUE_0.1.26.md
│   ├── E1_RAW_OUTPUT_VALIDATOR_NOTES.md
│   ├── EPISTEMIC_KNOWLEDGE_CONTRACT_0.2.3.md
│   ├── ESTARAN_REFERENCE_GUIDE_RU.md
│   ├── ESTARAN_REFERENCE_PROJECT_NEXT_PHASE_2026-12-22.md
│   ├── ESTARAN_REFERENCE_PROJECT.md
│   ├── EVENT_ACTOR_RESOLUTIONS_0.2.9.md
│   ├── EXTERNAL_RESEARCH_REFRESH_2026-12-23.md
│   ├── FREEFORM_MANUSCRIPT_CANDIDATES.md
│   ├── GENRE_EXPANSION_2026-12-27.md
│   ├── GENRE_LOCALE_SQLITE_AUDIT_2026-12-27.md
│   ├── GRAPH_BACKEND_RESEARCH.md
│   ├── HYBRID_NARRATIVE_MEMORY_2026-12-27.md
│   ├── HYBRID_RETRIEVAL_RUNBOOK.md
│   ├── ISOLATED_DEVELOPMENT_PLAN_E1_E8.md
│   ├── KNOWLEDGE_ACL_REVEAL_AND_TEMPORAL_AUDIT_2026-12-22.md
│   ├── LIGHTWEIGHT_UI_OPTIONS_2026-12-04.md
│   ├── LIVE_KOBOLDCPP_BEHAVIORAL_GATE.md
│   ├── LOCAL_ACCEPTANCE.md
│   ├── LOCAL_ST_KOBOLD_SMOKE.md
│   ├── LOCAL_TESTING_AND_DIAGNOSTICS_2026-12-05.md
│   ├── LORE_BACKUP_AUTHOR_VOICE_2026-12-20.md
│   ├── MARKDOWN_PREVIEW_SECURITY_PLAN_2026-12-04.md
│   ├── MEMORY_ARCHITECTURE_REVIEW_2026-12-22.md
│   ├── MEMORY_LIFECYCLE_QUEUE_RECALL_ROADMAP_2026-12-22.md
│   ├── MODEL_PROVIDERS.md
│   ├── MODULE_CONTEXT_INJECTION_DESIGN.md
│   ├── MODULE_STYLE_POLICY.md
│   ├── NARRATIVE_KNOWLEDGE_ACL_PLAN3.md
│   ├── NARRATIVE_STYLE_CONTROLS_PHASE1.md
│   ├── OPTIONAL_MODULES.md
│   ├── PERFORMANCE_DEPENDENCIES_AUDIT_2026-12-21.md
│   ├── PLAN3_IMPLEMENTATION_PROTOTYPE_UI_AUDIT_2026-12-28.md
│   ├── PRESET_RUNTIME_STYLES_AND_SPECIALIZED_CATALOG_2026-12-20.md
│   ├── PROJECT_HANDOFF_2026-12-04.md
│   ├── PROJECT_HANDOFF_2026-12-05.md
│   ├── PROJECT_LANDSCAPE_2026-12-23.md
│   ├── RECORD_DEPENDENCY_GRAPH_AUDIT_2026-12-21.md
│   ├── REFERENCE_PROJECTS_REVIEW_2026-12-04.md
│   ├── RETRIEVAL_BOUNDARY_PLAN3.md
│   ├── RETRIEVAL_LEDGER_BRIDGE_PLAN3.md
│   ├── RETRIEVAL_WRITING_BRIDGE_PLAN3.md
│   ├── REVIEW_RECOMMENDATIONS2_AUDIT_2026-12-22.md
│   ├── REVIEW_RECOMMENDATIONS3_AUDIT_2026-12-22.md
│   ├── SEARCH_MORPHOLOGY_TRIGRAM_AND_VALIDATION_DEPENDENCIES_2026-12-22.md
│   ├── SILLYTAVERN_1_19_1_INTEGRATION_AUDIT.md
│   ├── SILLYTAVERN_1_20_1_PROVIDER_DISPATCH_AUDIT.md
│   ├── SILLYTAVERN_1_20_1_WORLD_INFO_PREINJECTION_AUDIT.md
│   ├── SQLITE_CONNECTION_INVENTORY.md
│   ├── STAGE2C_CONTRACT_MOVE.md
│   ├── STANDALONE_KOBOLDCPP_QUICKSTART.md
│   ├── STANDALONE_KOBOLDCPP_RUNTIME_PLAN.md
│   ├── SUMMARY_QUEUE_USER_GUIDE_RU.md
│   ├── SUMMARY_TAINT_0.2.7.md
│   ├── UI_LIBRARIES_AND_NOVEL_PROJECTS_AUDIT_2026-12-04.md
│   ├── UI_MODULE_AUDIT_2026-12-05.md
│   ├── UI_STATE_INVENTORY_2026-12-04.md
│   ├── UI_UX_AUDIT_2026-12-23.md
│   ├── UX_UI_2_0_ARCHITECTURE.md
│   ├── WORLD_INFO_SOURCE_POLICY_CONTRACT_0.2.8.md
│   └── WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md
├── examples/
│   └── estaran_reference_project.json
├── exported.json
├── LICENSE
├── local_test_runner.bat
├── MIGRATION_0.2.0_DESIGN.md
├── models/
│   ├── blink-int8/
│   │   ├── config.json
│   │   ├── manifest.json
│   │   ├── model.safetensors
│   │   ├── README.md
│   │   └── tokenizer.json
│   └── shimmer/
│       ├── config_sentence_transformers.json
│       ├── config.json
│       ├── manifest.json
│       ├── model.safetensors
│       ├── modules.json
│       ├── README.md
│       └── tokenizer.json
├── novelforge_adapter/
│   ├── __init__.py
│   ├── agent_reports.py
│   ├── analytics_diff_metrics.py
│   ├── analytics_narrative.py
│   ├── analytics.py
│   ├── branches_cherry_pick.py
│   ├── branches.py
│   ├── candidates.py
│   ├── canon_proposals.py
│   ├── chapter_rollup_archive.py
│   ├── chapter_synopsis_worker.py
│   ├── common.py
│   ├── context.py
│   ├── continuity_review_index.py
│   ├── continuity_review_lifecycle.py
│   ├── continuity_review.py
│   ├── contracts/
│   │   ├── __init__.py
│   │   └── chapter_summary.py
│   ├── drafts.py
│   ├── editorial_review.py
│   ├── event_actor_resolutions.py
│   ├── freeform.py
│   ├── impact_graph_pack.py
│   ├── impact_graph_visibility.py
│   ├── impact_graph.py
│   ├── ledger_impact_preview.py
│   ├── ledger_purge.py
│   ├── ledger.py
│   ├── lifecycle.py
│   ├── literal_search.py
│   ├── memory_queue_rollup.py
│   ├── memory_queue_worker.py
│   ├── memory_queue.py
│   ├── morphology.py
│   ├── orchestration.py
│   ├── ordering.py
│   ├── placement_backfill.py
│   ├── reveal_conditions.py
│   ├── schema.py
│   ├── search.py
│   ├── source_policy.py
│   ├── sql/
│   │   └── novelforge_adapter.sql
│   ├── sqlite_snapshot.py
│   ├── state_conditions.py
│   ├── summary_projection.py
│   ├── synopsis_validation.py
│   ├── tests_compat.py
│   ├── world_info_policy_lock.py
│   ├── world_info.py
│   ├── writing_audit.py
│   ├── writing_project_config.py
│   ├── writing_scene_lifecycle.py
│   ├── writing_scene_mutations.py
│   ├── writing_sidecars.py
│   └── writing.py
├── novelforge_adapter.sql
├── novelforge_adapter0_1_10.py
├── novelforge_adapter0.1.4.py
├── novelforge_contract.schema.json
├── novelforge_fields.registry.json
├── novelforge_maintenance.py
├── novelforge_menu.bat
├── novelforge_output_contract.py
├── novelforge_runtime/
│   ├── __init__.py
│   ├── __main__.py
│   ├── add_locale.bat
│   ├── agent_roles.py
│   ├── backup.py
│   ├── canon_extract.py
│   ├── cli.py
│   ├── core_prompt.py
│   ├── data/
│   │   ├── novelforge_fields.registry.json
│   │   └── NovelForge_v2.2.4.json
│   ├── declared_continuity_module.py
│   ├── diagnostics.py
│   ├── exporter_common.py
│   ├── exporter_epub.py
│   ├── exporter_office.py
│   ├── exporter.py
│   ├── file_lock.py
│   ├── hybrid_retrieval.py
│   ├── importer.py
│   ├── koboldcpp_client.py
│   ├── mcp_server.py
│   ├── mention_projection.py
│   ├── module_context.py
│   ├── module_contracts.py
│   ├── module_policy_host.py
│   ├── module_policy.py
│   ├── narrative_dna.py
│   ├── narrative_style.py
│   ├── observer_facade.py
│   ├── preset_png.py
│   ├── presets_catalog.json
│   ├── presets_sillytavern.py
│   ├── presets.py
│   ├── profiles.py
│   ├── providers.py
│   ├── retrieval_benchmark.py
│   ├── retrieval_boundary.py
│   ├── retrieval_fts_baseline.py
│   ├── retrieval_ledger_bridge.py
│   ├── retrieval_model_ranker.py
│   ├── retrieval_model_verify.py
│   ├── retrieval_orchestrator.py
│   ├── retrieval_vector_store.py
│   ├── retrieval_writing_bridge.py
│   ├── rewrite.py
│   ├── rolling_backup.py
│   ├── runtime_helpers.py
│   ├── runtime.py
│   ├── token_usage.py
│   ├── web/
│   │   ├── app.js
│   │   ├── companion.css
│   │   ├── diff.js
│   │   ├── global.d.ts
│   │   ├── index.html
│   │   ├── jsconfig.json
│   │   ├── locales/
│   │   │   ├── de.json
│   │   │   ├── en.json
│   │   │   ├── fr.json
│   │   │   ├── ja.json
│   │   │   ├── ko.json
│   │   │   ├── regions.json
│   │   │   ├── ru.json
│   │   │   ├── uk.json
│   │   │   └── zh.json
│   │   ├── modern-layer.css
│   │   ├── modules/
│   │   │   ├── agents.js
│   │   │   ├── api.js
│   │   │   ├── branchcompare.js
│   │   │   ├── branchgraph.js
│   │   │   ├── canon.js
│   │   │   ├── chronology.js
│   │   │   ├── companion.js
│   │   │   ├── continuity.js
│   │   │   ├── corkboard.js
│   │   │   ├── details.js
│   │   │   ├── diagnostics-bootstrap.js
│   │   │   ├── dom.js
│   │   │   ├── editor.js
│   │   │   ├── entities.js
│   │   │   ├── export.js
│   │   │   ├── exportreadiness.js
│   │   │   ├── feature-registry.js
│   │   │   ├── findreplace.js
│   │   │   ├── help.js
│   │   │   ├── highlights.js
│   │   │   ├── i18n.js
│   │   │   ├── import.js
│   │   │   ├── lore.js
│   │   │   ├── markdown.js
│   │   │   ├── mentions.js
│   │   │   ├── modern-layer.js
│   │   │   ├── navigator.js
│   │   │   ├── palette.js
│   │   │   ├── plotgrid.js
│   │   │   ├── policy-governance.js
│   │   │   ├── presets.js
│   │   │   ├── receipts.js
│   │   │   ├── regexpost.js
│   │   │   ├── relationshipmatrix.js
│   │   │   ├── retrieval.js
│   │   │   ├── rewrite.js
│   │   │   ├── sceneblueprint.js
│   │   │   ├── scenehud.js
│   │   │   ├── scenesplitmerge.js
│   │   │   ├── selectionmenu.js
│   │   │   ├── semanticsearch.js
│   │   │   ├── settings.js
│   │   │   ├── shortcuts.js
│   │   │   ├── state.js
│   │   │   ├── statusboard.js
│   │   │   ├── style-policy-controls.js
│   │   │   ├── synopsis-runner.js
│   │   │   ├── tensioncurve.js
│   │   │   ├── workspace.js
│   │   │   ├── worldinfo.js
│   │   │   └── writerblock.js
│   │   ├── patch-mobile.css
│   │   ├── style.css
│   │   ├── theme-refinement.css
│   │   └── vendor/
│   │       ├── autumnnote.css
│   │       ├── autumnnote.umd.js
│   │       ├── fonts/
│   │       │   └── woff2/
│   │       │       ├── Inter-400.woff2
│   │       │       ├── Inter-700.woff2
│   │       │       ├── Literata-400.woff2
│   │       │       └── Literata-700.woff2
│   │       ├── i18n/
│   │       │   ├── de.umd.js
│   │       │   ├── es.umd.js
│   │       │   ├── fr.umd.js
│   │       │   ├── id.umd.js
│   │       │   ├── ja.umd.js
│   │       │   ├── ko.umd.js
│   │       │   ├── ru.umd.js
│   │       │   ├── uk.umd.js
│   │       │   ├── vi.umd.js
│   │       │   └── zh.umd.js
│   │       ├── icons.svg
│   │       ├── LICENSE-AutumnNote-MIT.txt
│   │       ├── LICENSE-DOMPurify-Apache-2.0.txt
│   │       ├── LICENSE-DOMPurify-MPL-2.0.txt
│   │       ├── LICENSE-Lucide-ISC.txt
│   │       ├── LICENSE-Marked-MIT.txt
│   │       ├── LICENSE-SortableJS-MIT.txt
│   │       ├── marked-18.4.0.umd.js
│   │       ├── OFL-Inter.txt
│   │       ├── OFL-Literata.txt
│   │       ├── purify-3.5.1.min.js
│   │       ├── sortable.min.js
│   │       ├── THIRD_PARTY_NOTICES.md
│   │       └── vendor-manifest.json
│   ├── web_agent.py
│   ├── web_config.py
│   ├── web_exchange.py
│   ├── web_export_backup.py
│   ├── web_generation.py
│   ├── web_helpers.py
│   ├── web_jobs.py
│   ├── web_maintenance.py
│   ├── web_presets.py
│   ├── web_project_ops.py
│   ├── web_reads.py
│   ├── web_retrieval.py
│   ├── web_review.py
│   ├── web_writing.py
│   ├── web.py
│   └── worldinfo.py
├── NovelForge_v2.2.4.json
├── novelforge-clean.dir-tree.md
├── novelforge.local.bat.example
├── patches/
│   ├── sillytavern-1.20.1/
│   │   ├── 0001-world-info-preinjection.patch
│   │   └── README.md
│   └── sillytavern-1.20.2/
│       ├── 0001-world-info-preinjection.patch
│       └── README.md
├── Plan.md
├── PLAN2.md
├── PLAN3.md
├── PLAN4.md
├── pyproject.toml
├── README.en.md
├── README.md
├── README.uk.md
├── remaining-plan-2-3-4-consolidated.md
├── REPORT_AUDIT_FIXES.md
├── requirements-retrieval.txt
├── run_behavioral_tests.py
├── SCENE_PERMANENT_DELETE_CONTRACT.md
├── scripts/
│   ├── benchmark_p2_morphology_and_short.py
│   ├── benchmark_retrieval_fts.py
│   ├── benchmark_retrieval_models.py
│   ├── download_retrieval_models.py
│   └── evaluate_retrieval.py
├── setup_novelforge.bat
├── sillytavern-extension/
│   ├── index.js
│   ├── manifest.json
│   ├── package.json
│   ├── README.md
│   ├── style.css
│   ├── world-info-context.mjs
│   └── world-info-preinjection.mjs
├── sillytavern-server-plugin/
│   ├── index.mjs
│   ├── memory_inference.py
│   ├── memory-runner.mjs
│   ├── package.json
│   ├── README.md
│   ├── worker-lifecycle.mjs
│   ├── worker-transport.mjs
│   ├── worker.py
│   ├── world-info-authorization-route.mjs
│   ├── world-info-bridge.mjs
│   ├── world-info-dispatch-state.mjs
│   ├── world-info-dispatch.mjs
│   ├── world-info-host.mjs
│   ├── world-info-lock-owner.mjs
│   ├── world-info-policy-registry.mjs
│   └── world-info-provider-guard.mjs
├── st_roundtrip.py
├── test_novelforge_complete.py
├── tests/
│   ├── discovery_audit.py
│   ├── fixtures/
│   │   ├── novelforge_reference_project.json
│   │   └── sillytavern-provider-wire-test/
│   │       └── index.mjs
│   ├── helpers.py
│   ├── load_reference_project.py
│   ├── stage2e_crash_child.py
│   ├── test_adapter_0110_writing_context.py
│   ├── test_adapter_0123_memory_queue_schema.py
│   ├── test_adapter_0127_summary_queue.py
│   ├── test_adapter_015_migration.py
│   ├── test_adapter_015_provenance.py
│   ├── test_adapter_016_branch_manager.py
│   ├── test_adapter_017_writing_hierarchy.py
│   ├── test_adapter_018_character_arc.py
│   ├── test_adapter_018_writing_state.py
│   ├── test_adapter_019_writing_drafts.py
│   ├── test_adapter_020_placements.py
│   ├── test_adapter_version_hygiene.py
│   ├── test_agent_reports.py
│   ├── test_agent_roles.py
│   ├── test_analytics.py
│   ├── test_author_notes_audit.py
│   ├── test_authoring_lists.py
│   ├── test_authoring_ui_js.py
│   ├── test_authoring_ui_visual_e2e.py
│   ├── test_backup_readonly.py
│   ├── test_behavioral_runner_contract.py
│   ├── test_block_c_lore_backup_voice.py
│   ├── test_book_lifecycle_and_scene_delete.py
│   ├── test_canon_extract.py
│   ├── test_canon_proposals.py
│   ├── test_chapter_synopsis_contract.py
│   ├── test_cherry_pick_ledger_chunking.py
│   ├── test_cjk_trigram_search.py
│   ├── test_compile_source_policy_contract.py
│   ├── test_context_search_snapshot_consistency.py
│   ├── test_continuity_lint_endpoint.py
│   ├── test_continuity_lint_rules.py
│   ├── test_declared_continuity_module.py
│   ├── test_declared_continuity.py
│   ├── test_direct_profile_fix.py
│   ├── test_discovery_audit.py
│   ├── test_docx_export.py
│   ├── test_editorial_review.py
│   ├── test_estaran_extended_reference.py
│   ├── test_estaran_lifecycle_e2e.py
│   ├── test_estaran_retrieval_acceptance.py
│   ├── test_event_actor_resolutions_http.py
│   ├── test_exporter_metadata.py
│   ├── test_extended_style_preset_catalog.py
│   ├── test_feature_registry.mjs
│   ├── test_file_lock.py
│   ├── test_font_editor_browser.py
│   ├── test_font_faces_browser.py
│   ├── test_freeform_triggers_and_search.py
│   ├── test_fts_repair.py
│   ├── test_fts_scene_note_type_sync.py
│   ├── test_generated_manuscript_scale.py
│   ├── test_genre_catalog_audit.py
│   ├── test_help_dialog_e2e.py
│   ├── test_hybrid_retrieval.py
│   ├── test_impact_graph.py
│   ├── test_ledger_actor_resolution_negative.py
│   ├── test_ledger_commit_atomicity.py
│   ├── test_ledger_crash_recovery.py
│   ├── test_lifecycle_cascade_edit.py
│   ├── test_literal_search.py
│   ├── test_local_acceptance_launcher.py
│   ├── test_local_koboldcpp_smoke.mjs
│   ├── test_local_test_runner.py
│   ├── test_maintenance_lease.py
│   ├── test_markdown_html_safe.py
│   ├── test_markdown_preview_e2e.py
│   ├── test_markdown_preview_security.cjs
│   ├── test_mcp_server.py
│   ├── test_memory_inference_synopsis.py
│   ├── test_memory_inference.py
│   ├── test_memory_runner.mjs
│   ├── test_mention_projection_contract.py
│   ├── test_module_context_preview.py
│   ├── test_module_contracts.py
│   ├── test_module_policy_host.py
│   ├── test_module_policy.py
│   ├── test_morphology.py
│   ├── test_multilingual_search.py
│   ├── test_narrative_dna.py
│   ├── test_narrative_knowledge_acl.py
│   ├── test_narrative_style_generate_e2e.py
│   ├── test_narrative_style_presets.py
│   ├── test_narrative_style_scope.py
│   ├── test_narrative_style_ui_contract.py
│   ├── test_narrative_style.py
│   ├── test_ordering.py
│   ├── test_output_contract_adapter.py
│   ├── test_output_contract_raw.py
│   ├── test_patch_compat_browser.py
│   ├── test_pdf_export.py
│   ├── test_phase6_autorepair.py
│   ├── test_phase6_backup_ui.py
│   ├── test_phase6_cherry_pick.py
│   ├── test_phase6_export.py
│   ├── test_phase6_import.py
│   ├── test_phase6_preset_png.py
│   ├── test_phase6_registry_stats.py
│   ├── test_phase6_rolling_backup.py
│   ├── test_phase6_routing.py
│   ├── test_phase6_summaries.py
│   ├── test_phase6_token_usage.py
│   ├── test_phase6_worldinfo.py
│   ├── test_phase7_branchcompare_e2e.py
│   ├── test_phase7_branchcompare.py
│   ├── test_phase7_highlights_e2e.py
│   ├── test_phase7_regex_ruby.py
│   ├── test_phase7_remaining_e2e.py
│   ├── test_phase7_rewrite_e2e.py
│   ├── test_phase7_rewrite.py
│   ├── test_phase7_scenesplitmerge_e2e.py
│   ├── test_phase7_scenesplitmerge.py
│   ├── test_phase7_scenestep_e2e.py
│   ├── test_phase7_sheet_style_e2e.py
│   ├── test_phase8_corkboard_e2e.py
│   ├── test_phase8_graphs_findreplace.py
│   ├── test_phase8_nested_tree_dnd.py
│   ├── test_phase8_plotgrid_e2e.py
│   ├── test_phase8_receipts_e2e.py
│   ├── test_placement_backfill.py
│   ├── test_placement_concurrency.py
│   ├── test_placement_integration_surfaces.py
│   ├── test_popovers_positioning_browser.py
│   ├── test_portable_runtime.py
│   ├── test_presets_http.py
│   ├── test_presets.py
│   ├── test_profiles_and_prompt_editor.py
│   ├── test_provider_capability_probe.py
│   ├── test_provider_catalog_e2e.py
│   ├── test_provider_pinning.py
│   ├── test_provider_runtime.py
│   ├── test_provider_streaming.py
│   ├── test_quick_idea_inbox.py
│   ├── test_record_dependency_ingestion.py
│   ├── test_reference_project_fixture.py
│   ├── test_repository_integrity_guard.py
│   ├── test_retrieval_benchmark_input.py
│   ├── test_retrieval_benchmark.py
│   ├── test_retrieval_boundary.py
│   ├── test_retrieval_fts_baseline.py
│   ├── test_retrieval_ledger_bridge.py
│   ├── test_retrieval_model_ranker.py
│   ├── test_retrieval_model_verify.py
│   ├── test_retrieval_preview.py
│   ├── test_retrieval_sqlite_fence.py
│   ├── test_retrieval_vector_store.py
│   ├── test_retrieval_writing_bridge.py
│   ├── test_reveal_condition_gate.py
│   ├── test_runtime_diagnostics_process.py
│   ├── test_runtime_observer_integration.py
│   ├── test_runtime_observer_server_lifecycle.py
│   ├── test_runtime_profiles.py
│   ├── test_scene_steering.py
│   ├── test_schema_029_event_actor_resolutions.py
│   ├── test_sillytavern_preinjection_patch.py
│   ├── test_sillytavern_worker.py
│   ├── test_sillytavern_world_info_context.mjs
│   ├── test_sillytavern_world_info_preinjection.mjs
│   ├── test_source_policy_egress.py
│   ├── test_source_policy_foundation.py
│   ├── test_source_policy_http.py
│   ├── test_source_policy_schema.py
│   ├── test_sqlite_snapshot.py
│   ├── test_sqlite_store_recovery.py
│   ├── test_stage2e_extended_matrix.py
│   ├── test_standalone_backup.py
│   ├── test_standalone_runtime.py
│   ├── test_standalone_web.py
│   ├── test_state_conditions.py
│   ├── test_summary_taint_http.py
│   ├── test_summary_taint.py
│   ├── test_swipe_integrity.py
│   ├── test_temporal_truth_fixtures.py
│   ├── test_tier0_pinned_target_lang.py
│   ├── test_ui_i18n.py
│   ├── test_web_module_import_contract.py
│   ├── test_windows_launcher.py
│   ├── test_worker_lifecycle.mjs
│   ├── test_worker_transport.mjs
│   ├── test_workspace_shortcuts.py
│   ├── test_world_info_activation_runtime.py
│   ├── test_world_info_authorization_route.mjs
│   ├── test_world_info_bridge.mjs
│   ├── test_world_info_host_snapshot.mjs
│   ├── test_world_info_policy_contract.py
│   ├── test_world_info_policy_lock.py
│   ├── test_world_info_provider_guard.mjs
│   ├── test_world_info_registry_dispatch.mjs
│   ├── test_world_info_registry_path.mjs
│   └── test_writing_hierarchy_api.py
└── tools/
    ├── _add_help_locales.py
    ├── _add_i85_locales.py
    ├── _add_phase7_locales.py
    ├── apply_e9_hotfix.py
    ├── benchmark_serializers.py
    ├── guard_repository_integrity.py
    ├── lint_gate.py
    ├── local_test_runner.py
    ├── merge_companion_locales.py
    ├── patch_index_i18n.py
    ├── recover_world_info_policy_lock.mjs
    ├── run_local_acceptance.bat
    ├── run_local_st_kobold_smoke.bat
    ├── st_world_info_live_fixture.py
    ├── test_local_koboldcpp.mjs
    ├── test_sillytavern_runtime.mjs
    └── wheel_gate_test.py
```
