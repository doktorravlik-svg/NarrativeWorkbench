"""Loopback-only HTTP API and static authoring UI for NovelForge."""
import hashlib
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse, urlsplit
from urllib.error import URLError

from .web_export_backup import (handle_backup_download_get, handle_export_post,
                                handle_export_presets_get)

from .web_exchange import (
    handle_import_post,
    handle_world_info_get,
    handle_world_info_post,
)
from .web_config import (
    handle_profiles_get,
    handle_profiles_post,
    handle_providers_capabilities_get,
    handle_providers_capabilities_probe_post,
    handle_providers_direct_post,
    handle_providers_get,
    handle_providers_models_get,
    handle_providers_models_post,
    handle_providers_post,
    handle_settings_chapter_synopsis_get,
    handle_settings_chapter_synopsis_post,
)

from .web_presets import (
    handle_narrative_style_preview_post,
    handle_presets_dry_run_post,
    handle_presets_export_get,
    handle_presets_family_post,
    handle_presets_get,
    handle_presets_list_get,
    handle_presets_png_post,
    handle_presets_undo_post,
)

from .agent_roles import AgentRoleRunner  # noqa: F401
from .web_agent import (
    handle_agent_report_detail_get,
    handle_agent_report_save_post,
    handle_agent_reports_list_get,
    handle_agent_role_cancel_post,
    handle_agent_role_run_post,
    handle_agent_roles_get,
    handle_agent_roles_status_get,
)

from .web_review import (
    handle_canon_extract_post,
    handle_canon_extract_status_get,
    handle_canon_proposals_get,
    handle_canon_proposals_post,
    handle_continuity_lint_post,
    handle_rewrite_post,
    handle_rewrite_status_get,
)

from .web_generation import (
    handle_draft_action_post,
    handle_drafts_manual_post,
    handle_generate_cancel_post,
    handle_generate_post,
    handle_provider_test_post,
)

from .web_retrieval import (
    handle_context_get,
    handle_context_preview_get,
    handle_module_policy_context_preview_post,
    handle_module_policy_preview_post,
    handle_retrieval_preview_post,
    handle_search_fts_inspect_get,
    handle_search_fts_repair_post,
    handle_search_get,
    handle_search_semantic_get,
)

from .web_writing import (
    handle_character_arc_post,
    handle_documents_post,
    handle_hierarchy_post,
    handle_project_metadata_post,
    handle_quick_ideas_post,
    handle_writing_save_post,
)

from .web_maintenance import (
    handle_event_actor_resolutions_get,
    handle_event_actor_resolutions_post,
    handle_ledger_purge_author_only_post,
    handle_ledger_purge_preview_get,
    handle_ledger_records_get,
    handle_memory_queue_cancel_post,
    handle_memory_queue_replay_post,
    handle_memory_queue_run_post,
    handle_memory_queue_runner_get,
    handle_memory_queue_status_get,
    handle_source_policy_get,
    handle_source_policy_post,
    handle_summary_taint_clear_post,
    handle_summary_taint_get,
    handle_summary_taint_manifest_get,
    handle_writing_lifecycle_post,
    handle_writing_lifecycle_preview_get,
    handle_writing_permanent_delete_post,
    handle_writing_permanent_delete_preview_get,
)

from .web_project_ops import (
    handle_branches_cherry_pick_post,
    handle_branches_get,
    handle_branches_post,
    handle_diagnostics_ui_post,
    handle_impact_context_pack_post,
    handle_impact_cross_domain_get,
    handle_impact_get,
    handle_impact_wal_status_post,
    handle_ledger_dependencies_impact_get,
    handle_ledger_dependencies_post,
)

from .web_reads import (
    handle_audit_get,
    handle_author_notes_audit_get,
    handle_character_arc_get,
    handle_continuity_events_get,
    handle_continuity_index_get,
    handle_continuity_locations_get,
    handle_documents_get,
    handle_drafts_get,
    handle_editorial_review_get,
    handle_entity_state_get,
    handle_health_get,
    handle_hierarchy_get,
    handle_knowledge_graph_get,
    handle_locales_get,
    handle_plot_grid_get,
    handle_quick_ideas_get,
    handle_relationships_matrix_get,
    handle_repeated_phrases_get,
    handle_state_version_get,
    handle_stats_manuscript_get,
    handle_tension_curve_get,
    handle_token_usage_get,
    handle_writing_details_get,
    handle_writing_timeline_get,
)
from .presets import (PresetError, PresetNotFoundError, PresetReadOnlyError, PresetStore,
                      resolve_bound_preset_uid)
from .providers import (ProviderConfigError, ProviderError, create_direct_provider,
    fetch_provider_models, fetch_provider_capabilities, probe_provider_capabilities, load_provider_catalog, load_provider_config,
    save_active_provider, save_provider_model,
    save_provider_entry, delete_provider_entry)
from .profiles import (ProfileError, load_profiles, save_profile, delete_profile)
from .runtime_helpers import read_project_metadata
from .web_jobs import WebJobs
from .module_policy import MODULE_IDS, STYLE_POLICIES
from .declared_continuity_module import declared_continuity_protocol
from .worldinfo import (MAX_WORLD_INFO_ENTRIES, build_world_info_export,
                        normalize_world_info, preview_world_info)
from novelforge_adapter.common import NotFoundError


from .web_helpers import (  # noqa: F401
    AgentRoleCapacityError,
    _LOCALE_CODE_RE,
    _LOCALES_DIR,
    _MAX_BODY,
    _STATIC_FILES,
    _UI_FILE,
    _WEB_DIR,
    _json_default,
    _narrative_style_preset_store_for,
    _preset_store_for,
    _sync_runtime_profile_after_save,
)


def create_server(adapter, runtime, host="127.0.0.1", port=8765, observer_db_path=None):
    """Create a loopback-only authoring server.

    ``observer_db_path`` explicitly opts into RuntimeObserverFacade using an
    existing Adapter SQLite database. The observer never creates its own DB or
    changes Adapter schema. The server closes only an observer it initialized.
    """
    if host != "127.0.0.1":
        raise ValueError("NovelForge UI may only bind to 127.0.0.1")

    observer_owned = False
    if observer_db_path is not None:
        if not isinstance(observer_db_path, (str, os.PathLike)):
            raise ValueError("observer_db_path must identify an existing Adapter SQLite database")
        observer_path = Path(observer_db_path).expanduser()
        if str(observer_path) == ":memory:" or not observer_path.is_file():
            raise ValueError("observer_db_path must be an existing file-backed Adapter database")
        if getattr(runtime, "observer", None) is None:
            runtime.enable_runtime_observer(str(observer_path.resolve()))
            observer_owned = True

    providers_path = getattr(runtime, "providers_path", None)

    jobs = WebJobs()

    class Handler(BaseHTTPRequestHandler):
        server_version = "NovelForgeAuthoring/0.1"
        # Per-connection read timeout (Slowloris / hung-client protection).
        timeout = 30

        def log_message(self, _format, *_args):
            # Avoid logging prompts or manuscript text.
            return

        def _send(self, status, payload, content_type="application/json; charset=utf-8",
                  headers=None):
            if isinstance(payload, (dict, list)):
                body = json.dumps(payload, ensure_ascii=False, default=_json_default).encode("utf-8")
            else:
                body = payload if isinstance(payload, bytes) else str(payload).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:")
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:
                # Client closed the connection (e.g. tab closed mid-generation); not an error.
                pass

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise ValueError("invalid Content-Length")
            if length < 0 or length > _MAX_BODY:
                raise OverflowError("request body exceeds 2 MiB limit")
            raw = self.rfile.read(length)
            try:
                value = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("request body must be valid UTF-8 JSON") from exc
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def _check_local_host(self):
            host_header = self.headers.get("Host", "")
            try:
                parsed_host = urlsplit("//" + host_header)
                host_ok = (parsed_host.hostname in ("127.0.0.1", "localhost", "::1")
                           and parsed_host.username is None and parsed_host.password is None)
            except ValueError:
                host_ok = False
            if not host_ok:
                self._send(403, {"ok": False, "error": "local Host header required"})
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                    self._send(403, {"ok": False, "error": "cross-origin requests are not allowed"})
                    return False
            return True

        def _error(self, exc):
            name = type(exc).__name__
            status = (404 if isinstance(exc, (NotFoundError, PresetNotFoundError)) else
                      409 if name in ("VersionConflict", "StaleAnalysisError") else
                      403 if name == "PresetReadOnlyError" else
                      422 if name in ("StorageError", "ValidationError") else
                      429 if isinstance(exc, AgentRoleCapacityError) else
                      413 if isinstance(exc, OverflowError) else
                      400 if isinstance(exc, (ValueError, KeyError)) else 500)
            diagnostics = getattr(runtime.client, "diagnostics", None)
            if diagnostics is not None:
                diagnostics.record("api_request_failed", stage="web_api", route=urlparse(self.path).path,
                                   error_type=name, http_status=status)
            # 500s are unexpected server faults: never leak internal paths,
            # SQL or trace details to the client. The exception type and
            # route still go to diagnostics. Client-correctable errors
            # (4xx) keep their specific messages.
            message = "internal server error" if status == 500 else str(exc)
            self._send(status, {"ok": False, "error": {"type": name, "message": message}})

        def _resolve_preset_for(self, data, role_id=None, scene_tags=None, auto_match_tags=False):
            """§6.2 binding: unified resolver with 4-level priority waterfall.

            Returns (preset_uid, reason, core_source, preset_profile) — all None
            when unbound, so callers keep the pre-preset runtime behaviour
            byte-for-byte. Unknown uids raise PresetNotFoundError (-> 404 path
            via the explicit handling in callers that need it).
            """
            store = _preset_store_for(self)
            branch_uid = data.get("branch_uid")
            explicit = data.get("preset_uid")
            if explicit is not None and not isinstance(explicit, str):
                raise ValueError("preset_uid must be text")
            metadata = None
            if isinstance(branch_uid, str) and branch_uid.strip():
                try:
                    hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
                    project = hierarchy.get("project") or {}
                    metadata = project.get("metadata") if isinstance(project, dict) else None
                except Exception:
                    metadata = None
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata or "{}")
                except ValueError:
                    metadata = {}
            mode = metadata.get("preset_mode", "semi_auto") if isinstance(metadata, dict) else None
            effective_tags = list(scene_tags or [])
            if mode == "auto" and isinstance(metadata, dict):
                # Conservative keyword triggers are opt-in per rule; no LLM classifier
                # is inserted into the critical generation path.
                prompt_text = str(data.get("prompt") or "").casefold()
                for tag, rule in (metadata.get("preset_rules") or {}).items():
                    if not isinstance(rule, dict):
                        continue
                    terms = rule.get("match_any") or []
                    if isinstance(terms, list) and terms and any(
                            isinstance(term, str) and term.strip()
                            and term.casefold() in prompt_text for term in terms):
                        if tag not in effective_tags:
                            effective_tags.append(tag)
            uid, reason = store.resolve_active_preset(
                metadata,
                manual_uid=explicit,
                role_id=role_id,
                scene_tags=effective_tags,
                auto_match_tags=(auto_match_tags or (mode == "semi_auto" and bool(effective_tags))),
                mode=mode,
            )
            if not uid:
                return None, None, None, None
            try:
                resolved = store.get_resolved_preset(uid)
            except PresetNotFoundError:
                return uid, reason, None, None
            # Scene rules alter only this generation's in-memory copy.
            if mode != "manual" and isinstance(metadata, dict):
                rules = metadata.get("preset_rules") or {}
                if isinstance(rules, dict):
                    # Include keyword-derived tags as well as author-supplied
                    # tags so preset selection and module overrides use the
                    # same effective rule set.
                    for tag in effective_tags:
                        rule = rules.get(tag)
                        overrides = rule.get("enabled_overrides") if isinstance(rule, dict) else None
                        if isinstance(overrides, dict):
                            order = store._extract_flat_order(resolved.get("prompt_order", []))
                            store.apply_toggles(resolved, order, overrides)
                            resolved["prompt_order"] = order
            return uid, reason, resolved, PresetStore.preset_sampling_override(resolved)


        @staticmethod
        def _query_int(query, name, default, minimum, maximum):
            """Parse a bounded integer query parameter with a stable 400 message."""
            raw = (query.get(name) or [str(default)])[0]
            try:
                value = int(raw)
            except (TypeError, ValueError):
                raise ValueError(name + " must be an integer") from None
            return max(minimum, min(value, maximum))

        def do_GET(self):
            if not self._check_local_host():
                return
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                try:
                    self._send(200, _UI_FILE.read_bytes(), "text/html; charset=utf-8")
                except OSError as exc:
                    self._error(exc)
                return
            static_asset = _STATIC_FILES.get(parsed.path)
            if static_asset is not None:
                filename, content_type = static_asset
                try:
                    self._send(200, (_WEB_DIR / filename).read_bytes(), content_type)
                except OSError as exc:
                    self._error(exc)
                return

            # Dynamic locale serving: /locales/<code>.json
            if parsed.path.startswith("/locales/") and parsed.path.endswith(".json"):
                code = parsed.path[len("/locales/"):-len(".json")]
                if _LOCALE_CODE_RE.match(code):
                    target = _LOCALES_DIR / f"{code}.json"
                    if target.is_file():
                        self._send(200, target.read_bytes(), "application/json; charset=utf-8")
                        return
                self._send(404, {"ok": False, "error": "locale not found"})
                return

            if parsed.path == "/api/settings/chapter-synopsis":
                handle_settings_chapter_synopsis_get(self, adapter)
                return

            # Locale list endpoint
            if parsed.path == "/api/locales":
                handle_locales_get(self)
                return

            # §6.2 prompt-preset catalog: list + resolved view + binding.
            if parsed.path == "/api/presets":
                handle_presets_list_get(self, adapter, parsed)
                return

            if parsed.path == "/api/presets/get":
                handle_presets_get(self, parsed)
                return

            if parsed.path == "/api/presets/export":
                handle_presets_export_get(self, parsed)
                return

            # Export preset catalog (Phase 6 Compile/Export).
            if parsed.path == "/api/export/presets":
                handle_export_presets_get(self)
                return

            # Stored World Info lorebook (Phase 6 slice 5): read-only view of
            # the normalized form kept in project metadata (None = no import).
            if parsed.path == "/api/world-info":
                handle_world_info_get(self, adapter, parsed)
                return

            query = parse_qs(parsed.query)
            try:
                if parsed.path == "/api/health":
                    handle_health_get(self, adapter, runtime)
                elif parsed.path == "/api/providers":
                    handle_providers_get(self, runtime, providers_path)
                elif parsed.path == "/api/providers/capabilities":
                    handle_providers_capabilities_get(self, runtime, providers_path, query)
                elif parsed.path == "/api/providers/models":
                    handle_providers_models_get(self, runtime, providers_path, query)
                elif parsed.path == "/api/profiles":
                    handle_profiles_get(self, runtime)
                elif parsed.path == "/api/agent-roles":
                    handle_agent_roles_get(self)
                elif parsed.path == "/api/agent-reports":
                    handle_agent_reports_list_get(self, adapter, query)
                elif parsed.path.startswith("/api/agent-reports/"):
                    handle_agent_report_detail_get(self, adapter, parsed, query)
                elif parsed.path == "/api/token-usage":
                    handle_token_usage_get(self, adapter)
                elif parsed.path == "/api/backup/download":
                    handle_backup_download_get(self, adapter)
                elif parsed.path == "/api/plot-grid":
                    handle_plot_grid_get(self, adapter, query)
                elif parsed.path == "/api/knowledge-graph":
                    handle_knowledge_graph_get(self, adapter, query)
                elif parsed.path == "/api/stats/manuscript":
                    handle_stats_manuscript_get(self, adapter, query)
                elif parsed.path == "/api/branches":
                    handle_branches_get(self, adapter)
                elif parsed.path == "/api/hierarchy":
                    handle_hierarchy_get(self, adapter, query)
                elif parsed.path == "/api/ledger/dependencies/impact":
                    handle_ledger_dependencies_impact_get(self, adapter, query)
                elif parsed.path == "/api/impact/cross-domain":
                    handle_impact_cross_domain_get(self, adapter, query)
                elif parsed.path == "/api/event-actor-resolutions":
                    handle_event_actor_resolutions_get(self, adapter, query)
                elif parsed.path == "/api/state/version":
                    handle_state_version_get(self, adapter, query)
                elif parsed.path == "/api/documents":
                    handle_documents_get(self, adapter, query)
                elif parsed.path == "/api/drafts":
                    handle_drafts_get(self, adapter, query)
                elif parsed.path == "/api/agent-roles/status":
                    handle_agent_roles_status_get(self, jobs, query)
                elif parsed.path == "/api/continuity/index":
                    handle_continuity_index_get(self, adapter, query)
                elif parsed.path == "/api/continuity/locations":
                    handle_continuity_locations_get(self, adapter, query)
                elif parsed.path == "/api/continuity/events":
                    handle_continuity_events_get(self, adapter, query)
                elif parsed.path == "/api/impact":
                    handle_impact_get(self, adapter, query)
                elif parsed.path == "/api/writing/permanent-delete-preview":
                    handle_writing_permanent_delete_preview_get(self, adapter, query)
                elif parsed.path == "/api/writing/lifecycle-preview":
                    handle_writing_lifecycle_preview_get(self, adapter, query)
                elif parsed.path == "/api/writing/timeline":
                    handle_writing_timeline_get(self, adapter, query)
                elif parsed.path == "/api/quick-ideas":
                    handle_quick_ideas_get(self, adapter, query)
                elif parsed.path == "/api/author-notes-audit":
                    handle_author_notes_audit_get(self, adapter, query)
                elif parsed.path == "/api/character-arc":
                    handle_character_arc_get(self, adapter, query)
                elif parsed.path == "/api/writing/details":
                    handle_writing_details_get(self, adapter, query)
                elif parsed.path == "/api/canon-extract/status":
                    handle_canon_extract_status_get(self, jobs, query)
                elif parsed.path == "/api/rewrite/status":
                    handle_rewrite_status_get(self, jobs, query)
                elif parsed.path == "/api/canon-proposals":
                    handle_canon_proposals_get(self, adapter, query)
                elif parsed.path == "/api/editorial-review":
                    handle_editorial_review_get(self, adapter, query)
                elif parsed.path == "/api/audit":
                    handle_audit_get(self, adapter, query)
                elif parsed.path == "/api/entity-state":
                    handle_entity_state_get(self, adapter, query)
                elif parsed.path == "/api/repeated-phrases":
                    handle_repeated_phrases_get(self, adapter, query)
                elif parsed.path == "/api/source-policy":
                    handle_source_policy_get(self, adapter, query)
                elif parsed.path == "/api/summary-taint":
                    handle_summary_taint_get(self, adapter, query)
                elif parsed.path == "/api/summary-taint/manifest":
                    handle_summary_taint_manifest_get(self, adapter, query)
                elif parsed.path == "/api/ledger/records":
                    handle_ledger_records_get(self, adapter, query)
                elif parsed.path == "/api/ledger/purge-preview":
                    handle_ledger_purge_preview_get(self, adapter, query)
                elif parsed.path == "/api/memory-queue/status":
                    handle_memory_queue_status_get(self, adapter, query)
                elif parsed.path == "/api/memory-queue/runner":
                    handle_memory_queue_runner_get(self, adapter, query)
                elif parsed.path == "/api/context":
                    handle_context_get(self, adapter, runtime, query)
                elif parsed.path == "/api/context/preview":
                    handle_context_preview_get(self, adapter, runtime, query)
                elif parsed.path == "/api/search":
                    handle_search_get(self, adapter, query)
                elif parsed.path == "/api/search/fts-inspect":
                    handle_search_fts_inspect_get(self, adapter, query)
                elif parsed.path == "/api/relationships/matrix":
                    handle_relationships_matrix_get(self, adapter, query)
                elif parsed.path == "/api/tension/curve":
                    handle_tension_curve_get(self, adapter, query)
                elif parsed.path == "/api/search/semantic":
                    handle_search_semantic_get(self, adapter, query)
                else:
                    self._send(404, {"ok": False, "error": "not found"})
            except ConnectionError:
                return
            except Exception as exc:
                self._error(exc)

        def do_POST(self):
            if not self._check_local_host():
                return
            # Defense in depth on top of Host/Origin checks: every POST is a
            # JSON API call, so reject form-encoded/plain-text probes early.
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self._send(415, {"ok": False, "error": "Content-Type application/json required"})
                return
            try:
                data = self._read_json()
                if self.path == "/api/settings/chapter-synopsis":
                    handle_settings_chapter_synopsis_post(self, adapter, data)
                elif self.path == "/api/diagnostics/ui":
                    handle_diagnostics_ui_post(self, runtime, data)
                elif self.path == "/api/branches":
                    handle_branches_post(self, adapter, data)
                elif self.path == "/api/impact/context-pack":
                    handle_impact_context_pack_post(self, adapter, data)
                elif self.path == "/api/impact/wal-status":
                    handle_impact_wal_status_post(self, adapter, data)
                elif self.path == "/api/ledger/dependencies":
                    handle_ledger_dependencies_post(self, adapter, data)
                elif self.path == "/api/branches/cherry-pick":
                    handle_branches_cherry_pick_post(self, adapter, data)
                elif self.path == "/api/writing/lifecycle":
                    handle_writing_lifecycle_post(self, adapter, data)
                elif self.path == "/api/writing/permanent-delete":
                    handle_writing_permanent_delete_post(self, adapter, data)
                elif self.path == "/api/summary-taint/clear":
                    handle_summary_taint_clear_post(self, adapter, data)
                elif self.path == "/api/ledger/purge-author-only":
                    handle_ledger_purge_author_only_post(self, adapter, data)
                elif self.path == "/api/source-policy":
                    handle_source_policy_post(self, adapter, data)
                elif self.path == "/api/event-actor-resolutions":
                    handle_event_actor_resolutions_post(self, adapter, data)
                elif self.path == "/api/memory-queue/run":
                    handle_memory_queue_run_post(self, adapter, data)
                elif self.path == "/api/memory-queue/replay":
                    handle_memory_queue_replay_post(self, adapter, data)
                elif self.path == "/api/memory-queue/cancel":
                    handle_memory_queue_cancel_post(self, adapter, data)
                elif self.path == "/api/canon-proposals":
                    handle_canon_proposals_post(self, adapter, data)
                elif self.path == "/api/canon-extract":
                    handle_canon_extract_post(self, runtime, adapter, jobs, data)
                elif self.path == "/api/rewrite":
                    handle_rewrite_post(self, runtime, jobs, data)
                elif self.path == "/api/presets/undo":
                    handle_presets_undo_post(self, adapter, data)
                elif self.path == "/api/presets/dry-run":
                    handle_presets_dry_run_post(self, adapter, data)
                elif self.path == "/api/project/metadata":
                    handle_project_metadata_post(self, adapter, data)
                elif self.path == "/api/hierarchy":
                    handle_hierarchy_post(self, adapter, data)
                elif self.path == "/api/quick-ideas":
                    handle_quick_ideas_post(self, adapter, data)
                elif self.path == "/api/documents":
                    handle_documents_post(self, adapter, data)
                elif self.path == "/api/character-arc":
                    handle_character_arc_post(self, adapter, data)
                elif self.path == "/api/writing/save":
                    handle_writing_save_post(self, adapter, data)
                elif self.path == "/api/export":
                    handle_export_post(self, adapter, data)
                elif self.path == "/api/presets/png":
                    handle_presets_png_post(self, data)
                elif self.path == "/api/narrative-style/preview":
                    handle_narrative_style_preview_post(self, data)
                elif self.path == "/api/continuity/lint":
                    handle_continuity_lint_post(self, adapter, data)
                elif self.path == "/api/retrieval/preview":
                    handle_retrieval_preview_post(self, adapter, data)
                elif self.path == "/api/search/fts-repair":
                    handle_search_fts_repair_post(self, adapter, data)
                elif self.path == "/api/module-policy/preview":
                    handle_module_policy_preview_post(self, data)
                elif self.path == "/api/module-policy/context-preview":
                    handle_module_policy_context_preview_post(self, adapter, data)
                elif handle_presets_family_post(self, data):
                    pass
                elif self.path == "/api/import":
                    handle_import_post(self, adapter, data)
                elif self.path == "/api/world-info":
                    handle_world_info_post(self, adapter, data)
                elif self.path == "/api/agent-reports/save":
                    handle_agent_report_save_post(self, adapter, jobs, data)
                elif self.path == "/api/agent-roles/cancel":
                    handle_agent_role_cancel_post(self, runtime, jobs, data)
                elif self.path == "/api/agent-roles/run":
                    handle_agent_role_run_post(self, adapter, runtime, jobs, data)
                elif self.path == "/api/providers":
                    handle_providers_post(self, runtime, providers_path, data)
                elif self.path == "/api/providers/capabilities/probe":
                    handle_providers_capabilities_probe_post(self, runtime, providers_path, data)
                elif self.path == "/api/providers/models":
                    handle_providers_models_post(self, runtime, providers_path, data)
                elif self.path == "/api/providers/direct":
                    handle_providers_direct_post(self, runtime, providers_path, data)
                elif self.path == "/api/provider/test":
                    handle_provider_test_post(self, runtime, data)
                elif self.path == "/api/generate/cancel":
                    handle_generate_cancel_post(self, runtime, data)
                elif self.path == "/api/generate":
                    handle_generate_post(self, adapter, runtime, data)
                elif self.path == "/api/drafts/manual":
                    handle_drafts_manual_post(self, adapter, data)
                elif self.path.startswith("/api/drafts/"):
                    handle_draft_action_post(self, adapter, data)
                elif self.path == "/api/profiles":
                    handle_profiles_post(self, runtime, data)
                else:
                    self._send(404, {"ok": False, "error": "not found"})
            except OverflowError as exc:
                self._send(413, {"ok": False, "error": str(exc)})
            except ConnectionError:
                return
            except Exception as exc:
                self._error(exc)

    class NovelForgeHTTPServer(ThreadingHTTPServer):
        def _close_owned_runtime_observer(self):
            if observer_owned and not getattr(self, "_runtime_observer_closed", False):
                self._runtime_observer_closed = True
                runtime.close_runtime_observer()

        def server_close(self):
            try:
                super().server_close()
            finally:
                self._close_owned_runtime_observer()

        def shutdown(self):
            jobs.request_cancel_all(runtime)
            super().shutdown()
            jobs.join_workers(timeout=2.0)
            self._close_owned_runtime_observer()

    try:
        server = NovelForgeHTTPServer((host, int(port)), Handler)
    except Exception:
        if observer_owned:
            runtime.close_runtime_observer()
        raise
    server.daemon_threads = True
    server._runtime_observer_owned = observer_owned
    server._runtime_observer_closed = False
    return server