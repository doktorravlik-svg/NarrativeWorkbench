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

from .agent_roles import AgentRoleRunner
from .canon_extract import (CANON_EXTRACT_LANGS, extract_after_accept,
                            run_llm_canon_extract)
from .exporter import (EXPORT_FORMATS, build_markdown, list_export_presets,
                       render_export, resolve_export_preset)
from .importer import (IMPORT_MODES, MAX_IMPORT_CHARS, MAX_IMPORT_PARTS,
                       parse_manuscript, preview_manuscript)
from .preset_png import (export_preset_png, import_preset_png,
                         preview_preset_png)
from .rewrite import (REWRITE_DIALS, run_inline_rewrite,
                      validate_rewrite_request)
from .backup import create_backup as _create_db_backup
from .presets import (PresetError, PresetNotFoundError, PresetReadOnlyError, PresetStore,
                      UID_RE, resolve_bound_preset_uid)
from .providers import (ProviderConfigError, ProviderError, create_direct_provider,
    fetch_provider_models, fetch_provider_capabilities, probe_provider_capabilities, load_provider_catalog, load_provider_config,
    save_active_provider, save_provider_model,
    save_provider_entry, delete_provider_entry)
from .profiles import (ProfileError, load_profiles, save_profile, delete_profile)
from .runtime import (GenerationInProgress, resolve_output_lang, output_language_directive,
                       resolve_author_voice_sample, resolve_author_note_for_generation,
                       apply_author_note)
from .core_prompt import build_core_prompt
from .narrative_style import compose_narrative_guidance, NarrativeStylePresetStore, inspect_narrative_style
from .module_policy import MODULE_IDS, STYLE_POLICIES
from .module_policy_host import preview_module_policy
from .module_context import preview_module_context, module_policy_readiness
from .retrieval_orchestrator import preview_retrieval
from .declared_continuity_module import (
    StaleAnalysisError as DeclaredContinuityStaleError,
    declared_continuity_protocol,
    lint_author_declared_continuity,
    lint_branch_ledger,
)
from .token_usage import load_usage_summary, usage_path as _token_usage_path
from .worldinfo import (MAX_WORLD_INFO_ENTRIES, build_world_info_export,
                        normalize_world_info, preview_world_info)
from novelforge_adapter.candidates import apply_regex_postprocessing
from novelforge_adapter.common import (LedgerPurgeBlocked, NotFoundError,
                                       SceneDeleteBlocked)


def _sync_runtime_profile_after_save(runtime, name, saved):
    """Keep the runtime's active profile in sync after a profile save.

    In Direct mode the just-saved profile becomes the active runtime profile:
    the UI may have saved under a new/custom name (or redirected a built-in to
    ``direct_custom``) while the runtime still pointed at the previous builtin,
    so generation would otherwise keep using the stale profile. Outside Direct
    mode only the currently active profile is refreshed.
    """
    if (name == getattr(runtime, "profile_name", None)
            or getattr(getattr(runtime, "client", None), "provider_name", "") == "direct"):
        runtime.profile_name = name
        runtime.profile = dict(saved)


_MAX_BODY = 2 * 1024 * 1024
_WEB_DIR = Path(__file__).resolve().parent / "web"
_UI_FILE = _WEB_DIR / "index.html"
_LOCALES_DIR = _WEB_DIR / "locales"
_LOCALE_CODE_RE = re.compile(r"^[a-z]{2}(?:-[a-zA-Z]{2,4})?$")
_STATIC_FILES = {"/locales/regions.json": ("locales/regions.json", "application/json; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/modules/api.js": ("modules/api.js", "text/javascript; charset=utf-8"), "/modules/feature-registry.js": ("modules/feature-registry.js", "text/javascript; charset=utf-8"), "/modules/dom.js": ("modules/dom.js", "text/javascript; charset=utf-8"), "/modules/state.js": ("modules/state.js", "text/javascript; charset=utf-8"), "/modules/navigator.js": ("modules/navigator.js", "text/javascript; charset=utf-8"), "/modules/editor.js": ("modules/editor.js", "text/javascript; charset=utf-8"), "/modules/agents.js": ("modules/agents.js", "text/javascript; charset=utf-8"), "/modules/entities.js": ("modules/entities.js", "text/javascript; charset=utf-8"), "/modules/mentions.js": ("modules/mentions.js", "text/javascript; charset=utf-8"), "/modules/lore.js": ("modules/lore.js", "text/javascript; charset=utf-8"), "/modules/canon.js": ("modules/canon.js", "text/javascript; charset=utf-8"), "/modules/workspace.js": ("modules/workspace.js", "text/javascript; charset=utf-8"), "/modules/palette.js": ("modules/palette.js", "text/javascript; charset=utf-8"), "/modules/continuity.js": ("modules/continuity.js", "text/javascript; charset=utf-8"), "/modules/export.js": ("modules/export.js", "text/javascript; charset=utf-8"), "/modules/import.js": ("modules/import.js", "text/javascript; charset=utf-8"), "/modules/worldinfo.js": ("modules/worldinfo.js", "text/javascript; charset=utf-8"), "/modules/presets.js": ("modules/presets.js", "text/javascript; charset=utf-8"), "/modules/settings.js": ("modules/settings.js", "text/javascript; charset=utf-8"), "/modules/details.js": ("modules/details.js", "text/javascript; charset=utf-8"), "/modules/statusboard.js": ("modules/statusboard.js", "text/javascript; charset=utf-8"), "/modules/highlights.js": ("modules/highlights.js", "text/javascript; charset=utf-8"), "/modules/rewrite.js": ("modules/rewrite.js", "text/javascript; charset=utf-8"), "/modules/scenesplitmerge.js": ("modules/scenesplitmerge.js", "text/javascript; charset=utf-8"), "/modules/branchcompare.js": ("modules/branchcompare.js", "text/javascript; charset=utf-8"), "/modules/corkboard.js": ("modules/corkboard.js", "text/javascript; charset=utf-8"), "/modules/plotgrid.js": ("modules/plotgrid.js", "text/javascript; charset=utf-8"), "/modules/receipts.js": ("modules/receipts.js", "text/javascript; charset=utf-8"), "/modules/findreplace.js": ("modules/findreplace.js", "text/javascript; charset=utf-8"), "/modules/branchgraph.js": ("modules/branchgraph.js", "text/javascript; charset=utf-8"), "/modules/help.js": ("modules/help.js", "text/javascript; charset=utf-8"), "/modules/sceneblueprint.js": ("modules/sceneblueprint.js", "text/javascript; charset=utf-8"), "/modules/writerblock.js": ("modules/writerblock.js", "text/javascript; charset=utf-8"), "/modules/scenehud.js": ("modules/scenehud.js", "text/javascript; charset=utf-8"), "/modules/relationshipmatrix.js": ("modules/relationshipmatrix.js", "text/javascript; charset=utf-8"), "/modules/tensioncurve.js": ("modules/tensioncurve.js", "text/javascript; charset=utf-8"), "/modules/semanticsearch.js": ("modules/semanticsearch.js", "text/javascript; charset=utf-8"), "/modules/retrieval.js": ("modules/retrieval.js", "text/javascript; charset=utf-8"), "/modules/exportreadiness.js": ("modules/exportreadiness.js", "text/javascript; charset=utf-8"), "/modules/chronology.js": ("modules/chronology.js", "text/javascript; charset=utf-8"), "/modules/regexpost.js": ("modules/regexpost.js", "text/javascript; charset=utf-8"), "/modules/i18n.js": ("modules/i18n.js", "text/javascript; charset=utf-8"), "/modules/markdown.js": ("modules/markdown.js", "text/javascript; charset=utf-8"), "/modules/diagnostics-bootstrap.js": ("modules/diagnostics-bootstrap.js", "text/javascript; charset=utf-8"), "/modules/shortcuts.js": ("modules/shortcuts.js", "text/javascript; charset=utf-8"), "/modules/modern-layer.js": ("modules/modern-layer.js", "text/javascript; charset=utf-8"), "/modern-layer.css": ("modern-layer.css", "text/css; charset=utf-8"), "/modules/companion.js": ("modules/companion.js", "text/javascript; charset=utf-8"), "/companion.css": ("companion.css", "text/css; charset=utf-8"), "/theme-refinement.css": ("theme-refinement.css", "text/css; charset=utf-8"), "/vendor/marked-18.4.0.umd.js": ("vendor/marked-18.4.0.umd.js", "text/javascript; charset=utf-8"), "/vendor/purify-3.5.1.min.js": ("vendor/purify-3.5.1.min.js", "text/javascript; charset=utf-8"), "/vendor/sortable.min.js": ("vendor/sortable.min.js", "text/javascript; charset=utf-8"), "/vendor/autumnnote.umd.js": ("vendor/autumnnote.umd.js", "text/javascript; charset=utf-8"), "/vendor/autumnnote.css": ("vendor/autumnnote.css", "text/css; charset=utf-8"), "/vendor/i18n/uk.umd.js": ("vendor/i18n/uk.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ru.umd.js": ("vendor/i18n/ru.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/de.umd.js": ("vendor/i18n/de.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/fr.umd.js": ("vendor/i18n/fr.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/es.umd.js": ("vendor/i18n/es.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/id.umd.js": ("vendor/i18n/id.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ja.umd.js": ("vendor/i18n/ja.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ko.umd.js": ("vendor/i18n/ko.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/vi.umd.js": ("vendor/i18n/vi.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/zh.umd.js": ("vendor/i18n/zh.umd.js", "text/javascript; charset=utf-8"), "/vendor/icons.svg": ("vendor/icons.svg", "image/svg+xml; charset=utf-8"), "/vendor/fonts/woff2/Literata-400.woff2": ("vendor/fonts/woff2/Literata-400.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Literata-700.woff2": ("vendor/fonts/woff2/Literata-700.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Inter-400.woff2": ("vendor/fonts/woff2/Inter-400.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Inter-700.woff2": ("vendor/fonts/woff2/Inter-700.woff2", "font/woff2; charset=utf-8"), "/diff.js": ("diff.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"), "/patch-mobile.css": ("patch-mobile.css", "text/css; charset=utf-8")}

def _discover_locales():
    items = []
    if not _LOCALES_DIR.is_dir():
        return items
    # "complete" marks a fully translated dictionary; stub locales are
    # byte-wise en copies and must not pose as translated (the UI renders
    # an "(EN)" suffix from this flag instead of a client-side list).
    en_path = _LOCALES_DIR / "en.json"
    en_bytes = en_path.read_bytes() if en_path.is_file() else b""
    for path in sorted(_LOCALES_DIR.glob("*.json")):
        code = path.stem
        if not _LOCALE_CODE_RE.match(code):
            continue
        label = code.upper()
        complete = True
        try:
            raw = path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("_meta"), dict):
                label = str(data["_meta"].get("label") or label)[:40]
                if isinstance(data["_meta"].get("complete"), bool):
                    complete = data["_meta"]["complete"]
                elif raw == en_bytes and code != "en":
                    complete = False
        except Exception:
            pass
        items.append({"code": code, "label": label, "complete": complete})
    return items

MAX_AGENT_ROLE_JOBS = 100
MAX_CONCURRENT_AGENT_ROLE_JOBS = 8
# Bounded FIFO for generated-but-unsaved Agent Role reports (30 min TTL on use).
MAX_AGENT_REPORT_CACHE = 100


def _json_default(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _preset_store_for(handler):
    """Shared PresetStore (bundled baseline + catalog + user data dir).

    Development checkout: repo-root ``NovelForge_v2.2.4.json`` + package
    ``presets_catalog.json`` + repo ``data/presets`` for user presets.

    Installed wheel: baseline from ``novelforge_runtime/data/`` (bundled),
    catalog from the package, user presets in ``NOVELFORGE_DATA_DIR`` or the
    per-user ``~/.novelforge/presets`` directory — never site-packages.
    """
    store = getattr(handler.server, "_preset_store", None)
    if store is None:
        package_dir = Path(__file__).resolve().parent
        repo_root = package_dir.parent
        catalog = package_dir / "presets_catalog.json"
        if (repo_root / "pyproject.toml").is_file():
            # Development checkout: repo-root baseline + repo data/presets.
            store = PresetStore(
                str(repo_root / "NovelForge_v2.2.4.json"),
                str(catalog),
                str(repo_root / "data" / "presets"))
        else:
            # Wheel install: bundled baseline, writable per-user data dir.
            user_data = os.environ.get("NOVELFORGE_DATA_DIR")
            if not user_data:
                user_data = str(Path.home() / ".novelforge" / "presets")
            store = PresetStore(
                str(package_dir / "data" / "NovelForge_v2.2.4.json"),
                str(catalog),
                user_data)
        handler.server._preset_store = store
    return store


def _narrative_style_preset_store_for(handler):
    store = getattr(handler.server, "_narrative_style_preset_store", None)
    if store is None:
        package_dir = Path(__file__).resolve().parent
        repo_root = package_dir.parent
        if (repo_root / "pyproject.toml").is_file():
            data_dir = repo_root / "data"
        else:
            user_data = os.environ.get("NOVELFORGE_DATA_DIR")
            data_dir = Path(user_data) if user_data else (Path.home() / ".novelforge")
        store = NarrativeStylePresetStore(data_dir / "narrative_style_presets.json")
        handler.server._narrative_style_preset_store = store
    return store


class AgentRoleCapacityError(RuntimeError):
    """Raised when the bounded background Agent Role executor is saturated."""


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

    agent_report_cache = {}
    agent_report_cache_lock = threading.Lock()
    agent_role_jobs = {}
    agent_role_threads = {}
    agent_role_jobs_lock = threading.Lock()
    canon_extract_jobs = {}
    canon_extract_threads = {}
    canon_extract_jobs_lock = threading.Lock()
    MAX_CANON_EXTRACT_JOBS = 20
    rewrite_jobs = {}
    rewrite_threads = {}
    rewrite_jobs_lock = threading.Lock()
    MAX_REWRITE_JOBS = 20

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
            status = (404 if isinstance(exc, NotFoundError) else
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

        def _handle_preset_mix(self, data, store):
            """§6.2 Genre Mixer: compose (and optionally persist) a mix."""
            name = data.get("name") or "Genre Mix"
            primary = data.get("primary_style")
            flavors = data.get("secondary_flavors") or []
            weirdness = data.get("weirdness") or "medium"
            model_profile = data.get("model_profile") or "local_12b_32b"
            lang_module = data.get("output_lang_module") or "lang_en"
            base_mode = data.get("base_mode") or "mode_novel_pure"
            save = data.get("save", True)
            for field, value in (("primary_style", primary),
                                 ("weirdness", weirdness),
                                 ("model_profile", model_profile),
                                 ("output_lang_module", lang_module)):
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(field + " is required")
            if not isinstance(name, str):
                raise ValueError("name must be text")
            if not isinstance(flavors, list) or any(
                    not isinstance(x, str) for x in flavors):
                raise ValueError("secondary_flavors must be an array of strings")
            if not isinstance(save, bool):
                raise ValueError("save must be a boolean")
            mixed = store.compose_genre_mix(
                name=name, primary_style=primary,
                secondary_flavors=flavors, weirdness=weirdness,
                model_profile=model_profile,
                output_lang_module=lang_module,
                base_mode=base_mode)
            if save:
                fmt = data.get("storage_format") or "delta"
                if fmt not in ("delta", "full"):
                    raise ValueError("storage_format must be delta or full")
                saved = store.save_user_preset(
                    name=mixed["name"], preset_data=mixed, storage_format=fmt)
                self._send(201, {"ok": True, "result": saved, "preset": mixed})
            else:
                self._send(200, {"ok": True, "preset": mixed})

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

        def _record_preset_change(self, branch_uid, preset_uid, reason, scene_tags=None):
            """Persist only actual automatic preset transitions in project metadata.

            The journal is bounded and uses the existing project metadata row;
            no second database or schema migration is introduced. A concurrent
            project edit may skip this advisory entry but never blocks writing.
            """
            if not isinstance(branch_uid, str) or not branch_uid.strip() or not preset_uid:
                return False
            try:
                hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
                project = hierarchy.get("project") or {}
                metadata = project.get("metadata") if isinstance(project, dict) else {}
                if isinstance(metadata, str):
                    metadata = json.loads(metadata or "{}")
                if not isinstance(metadata, dict):
                    metadata = {}
                mode = metadata.get("preset_mode", "semi_auto")
                if (mode == "manual" or reason == "manual_override"
                        or not str(reason or "").startswith(("auto_tag:", "semi_auto_tag:", "auto_role:"))):
                    return False
                journal = metadata.get("preset_change_journal")
                journal = list(journal) if isinstance(journal, list) else []
                previous_uid = journal[-1].get("new_uid") if journal and isinstance(journal[-1], dict) else metadata.get("preset_uid")
                if previous_uid == preset_uid:
                    return False
                config_snapshot = {key: metadata.get(key) for key in
                                   ("preset_mode", "preset_uid", "preset_by_role", "preset_rules")}
                config_hash = hashlib.sha256(json.dumps(
                    config_snapshot, sort_keys=True, ensure_ascii=False,
                    separators=(",", ":")).encode("utf-8")).hexdigest()
                version = adapter.get_state_version(branch_uid)
                entry = {
                    "event_id": "preset-" + uuid.uuid4().hex,
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "old_uid": previous_uid if isinstance(previous_uid, str) else "builtin_default",
                    "new_uid": str(preset_uid)[:80],
                    "project_default_uid": str(metadata.get("preset_uid") or "")[:80],
                    "project_config_hash": config_hash,
                    "reason": str(reason or "automatic")[:120],
                    "mode": str(mode)[:20],
                    "scene_tags": [str(tag)[:80] for tag in (scene_tags or [])[:20]
                                   if isinstance(tag, str) and tag.strip()],
                    "action": "auto_switch",
                }
                journal.append(entry)
                fields = {"preset_change_journal": journal[-100:]}
                adapter.update_project_metadata(branch_uid, fields, version)
                return True
            except Exception:
                # Journal is observability, not a prerequisite for generation.
                return False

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
                try:
                    self._send(200, {"ok": True,
                                     "settings": adapter.get_chapter_synopsis_dispatch()})
                except Exception as exc:
                    self._error(exc)
                return

            # Locale list endpoint
            if parsed.path == "/api/locales":
                self._send(200, {"ok": True, "locales": _discover_locales()})
                return

            # §6.2 prompt-preset catalog: list + resolved view + binding.
            if parsed.path == "/api/presets":
                branch_uid = (parse_qs(parsed.query).get("branch_uid") or [""])[0]
                query = parse_qs(parsed.query)
                try:
                    store = _preset_store_for(self)
                    catalog = store.load_catalog()
                    bound_uid = None
                    bound_reason = None
                    if branch_uid:
                        try:
                            hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
                            project = hierarchy.get("project") or {}
                            metadata = project.get("metadata") if isinstance(project, dict) else None
                        except Exception:
                            metadata = None
                        bound_uid, bound_reason = store.resolve_active_preset(metadata)
                    self._send(200, {"ok": True, "presets": store.list_presets(),
                                     "genre_mixer": catalog.get("genre_mixer") or {},
                                     "bound_preset_uid": bound_uid,
                                     "bound_preset_reason": bound_reason})
                except Exception as exc:
                    self._error(exc)
                return

            if parsed.path == "/api/presets/get":
                uid = (parse_qs(parsed.query).get("uid") or [""])[0]
                if not uid.strip():
                    self._send(400, {"ok": False, "error": "uid is required"})
                    return
                try:
                    store = _preset_store_for(self)
                    self._send(200, {"ok": True, "preset": store.get_resolved_preset(uid)})
                except Exception as exc:
                    self._error(exc)
                return

            if parsed.path == "/api/presets/export":
                uid = (parse_qs(parsed.query).get("uid") or [""])[0]
                if not uid.strip():
                    self._send(400, {"ok": False, "error": "uid is required"})
                    return
                if not UID_RE.match(uid.strip()):
                    self._send(400, {"ok": False, "error": "invalid uid"})
                    return
                try:
                    store = _preset_store_for(self)
                    exported = store.export_sillytavern(uid)
                    payload = json.dumps(exported, ensure_ascii=False, indent=2).encode("utf-8")
                    ascii_name = "novelforge-%s-st.json" % uid.strip()
                    disposition = ("attachment; filename=\"" + ascii_name +
                                   "\"; filename*=UTF-8''" + quote(ascii_name))
                    self._send(200, payload, "application/json; charset=utf-8",
                               headers={"Content-Disposition": disposition})
                except Exception as exc:
                    self._error(exc)
                return

            # Export preset catalog (Phase 6 Compile/Export).
            if parsed.path == "/api/export/presets":
                self._send(200, {"ok": True, "presets": list_export_presets(),
                                 "formats": list(EXPORT_FORMATS)})
                return

            # Stored World Info lorebook (Phase 6 slice 5): read-only view of
            # the normalized form kept in project metadata (None = no import).
            if parsed.path == "/api/world-info":
                branch_uid = (parse_qs(parsed.query).get("branch_uid") or [""])[0]
                if not branch_uid:
                    self._send(400, {"ok": False, "error": "branch_uid is required"})
                    return
                try:
                    stored = adapter.resolve_world_info(branch_uid)
                except Exception as exc:
                    self._error(exc)
                    return
                from novelforge_adapter.world_info import (
                    validate_world_info_policy_envelope,
                    world_info_source_digest,
                )
                policy_entries = []
                for entry in (stored or {}).get("entries") or []:
                    if not isinstance(entry, dict):
                        continue
                    policy = entry.get("source_policy")
                    policy = dict(policy) if isinstance(policy, dict) else None
                    host_revision = entry.get("host_revision")
                    if type(host_revision) is not int or host_revision < 0:
                        host_revision = 0
                    policy_revision = (policy.get("policy_revision")
                                       if isinstance(policy, dict) else 0)
                    if type(policy_revision) is not int or policy_revision < 0:
                        policy_revision = 0
                    raw_keys = entry.get("key")
                    keys = ([k for k in raw_keys if isinstance(k, str)]
                            if isinstance(raw_keys, list) else [])
                    secondary = entry.get("keysecondary")
                    secondary_keys = ([k for k in secondary if isinstance(k, str)]
                                      if isinstance(secondary, list) else [])
                    char_filter = entry.get("characterFilter")
                    char_filter_count = len(char_filter) if isinstance(char_filter, list) else 0
                    policy_entries.append({
                        "uid": entry.get("uid"),
                        "comment": entry.get("comment")
                        if isinstance(entry.get("comment"), str) else "",
                        "keys": keys,
                        "keysecondary": secondary_keys,
                        "constant": bool(entry.get("constant")),
                        "disable": bool(entry.get("disable")),
                        "host_revision": host_revision,
                        "policy_revision": policy_revision,
                        "source_hash": world_info_source_digest(entry),
                        "policy_valid": validate_world_info_policy_envelope(entry),
                        "source_policy": policy,
                        "selective": bool(entry.get("selective")),
                        "selectiveLogic": entry.get("selectiveLogic") if isinstance(entry.get("selectiveLogic"), int) else 0,
                        "order": entry.get("order") if isinstance(entry.get("order"), int) else 100,
                        "probability": entry.get("probability") if isinstance(entry.get("probability"), int) else 100,
                        "useProbability": bool(entry.get("useProbability")),
                        "sticky": entry.get("sticky") if isinstance(entry.get("sticky"), int) else 0,
                        "cooldown": entry.get("cooldown") if isinstance(entry.get("cooldown"), int) else 0,
                        "delay": entry.get("delay") if isinstance(entry.get("delay"), int) else 0,
                        "scanDepth": entry.get("scanDepth") if isinstance(entry.get("scanDepth"), int) else None,
                        "caseSensitive": bool(entry.get("caseSensitive")),
                        "matchWholeWords": bool(entry.get("matchWholeWords")),
                        "excludeRecursion": bool(entry.get("excludeRecursion")),
                        "preventRecursion": bool(entry.get("preventRecursion")),
                        "delayUntilRecursion": bool(entry.get("delayUntilRecursion")),
                        "depth": entry.get("depth") if isinstance(entry.get("depth"), int) else 4,
                        "group": entry.get("group") if isinstance(entry.get("group"), str) else "",
                        "characterFilterCount": char_filter_count,
                        "has_state_condition": isinstance(entry.get("state_condition"), dict),
                        "state_condition": entry.get("state_condition") if isinstance(entry.get("state_condition"), dict) else None,
                    })
                try:
                    state_version = adapter.get_state_version(branch_uid)
                except Exception:
                    state_version = None
                self._send(200, {"ok": True, "world_info": stored,
                                 "state_version": state_version,
                                 "policy_entries": policy_entries})
                return

            query = parse_qs(parsed.query)
            try:
                if parsed.path == "/api/health":
                    try:
                        provider_health = runtime.client.health()
                        provider_status = {"ok": bool(provider_health.get("ok")), "details": provider_health}
                    except Exception as exc:
                        provider_status = {"ok": False, "error": str(exc)}
                    provider_name = getattr(runtime.client, "provider_name", "custom")
                    if provider_name == "koboldcpp" and hasattr(runtime.client, "version_info"):
                        try:
                            version_info = runtime.client.version_info()
                        except Exception as exc:
                            version_info = {"available": False, "error_type": type(exc).__name__}
                        provider_status["version_info"] = version_info
                    else:
                        version_info = {}
                    diagnostics = getattr(runtime.client, "diagnostics", None)
                    if diagnostics is not None and version_info.get("available"):
                        capabilities = version_info.get("capabilities") or {}
                        enabled = sorted(key for key, value in capabilities.items() if value is True)
                        diagnostics.record("provider_version_detected", provider=provider_name,
                                            provider_version=version_info.get("version"),
                                            provider_capabilities=",".join(enabled))
                    diagnostic_state = diagnostics.snapshot(12) if diagnostics else {"events": []}
                    recovery_reader = getattr(adapter, "get_recovery_status", None)
                    if callable(recovery_reader):
                        recovery_status = recovery_reader(limit=20)
                    else:
                        # Lightweight/legacy adapters may not expose Ledger WAL diagnostics.
                        # Health must remain available; absence is explicit, never reported as clean.
                        recovery_status = {"available": False, "ok": None,
                                           "reason": "recovery_diagnostics_unavailable"}
                    payload = {"ok": True, "adapter": "ready", "branches": len(adapter.list_branches()),
                        "provider": {"id": provider_name, **provider_status}, "model": runtime.model,
                        "profile": getattr(runtime, "profile_name", "custom"), "diagnostics": diagnostic_state,
                        "adapter_recovery": recovery_status}
                    # Phase 6: surface routing/language without secrets.
                    payload["provider"]["system_prompt_lang"] = getattr(
                        runtime, "system_prompt_lang", "en")
                    if getattr(runtime, "role_provider_factory", None) is not None:
                        payload["provider"]["role_routing"] = "configured"
                    if provider_name == "koboldcpp": payload["koboldcpp"] = provider_status
                    self._send(200, payload)
                elif parsed.path == "/api/providers":
                    # §6.4 Stage A+B: provider/model catalog + hot-swap.
                    # GET = read-only catalog; POST handled in do_POST.
                    try:
                        entries, active_id, source_name, file_present = \
                            load_provider_catalog(path=providers_path)
                        active_entry = next(
                            (entry for entry in entries
                             if entry.get("id") == active_id), {})
                        active_provider = active_id
                        active_model = active_entry.get("model", "")
                        if getattr(runtime.client, "provider_name", "") == "direct":
                            active_provider = "direct"
                            active_model = runtime.model
                        self._send(200, {"ok": True, "providers": entries,
                                         "active_provider": active_provider,
                                         "active_model": active_model,
                                         "source_name": source_name,
                                         "file_present": file_present})
                    except Exception as exc:
                        self._error(exc)
                elif parsed.path == "/api/providers/capabilities":
                    # Read-only, evidence-labelled provider capability snapshot.
                    provider_id = (query.get("provider_id") or [""])[0].strip()
                    if not provider_id:
                        raise ValueError("provider_id is required")
                    try:
                        diagnostics = getattr(runtime.client, "diagnostics", None)
                        capabilities = fetch_provider_capabilities(
                            provider_id, path=providers_path, diagnostics=diagnostics)
                        report_reader = getattr(runtime, "current_model_capability_report", None)
                        report = report_reader() if callable(report_reader) else None
                        if (report and report.get("provider_id") == provider_id
                                and report.get("model") == capabilities.get("model")
                                and report.get("provider_version") == capabilities.get("provider_version")
                                and report.get("server_fingerprint") == capabilities.get("server_fingerprint")):
                            for feature, result in (report.get("results") or {}).items():
                                if feature in capabilities.get("capabilities", {}) and isinstance(result, dict):
                                    capabilities["capabilities"][feature]["model"] = result.get("status", "unknown")
                                    evidence = capabilities["capabilities"][feature].setdefault("evidence", [])
                                    if result.get("evidence") and result["evidence"] not in evidence:
                                        evidence.append(result["evidence"])
                            capabilities["model_probe"] = {
                                "probed_at": report.get("probed_at"),
                                "provider_version": report.get("provider_version"),
                                "server_fingerprint": report.get("server_fingerprint"),
                                "results": report.get("results", {})}
                        self._send(200, {"ok": True, "capabilities": capabilities})
                    except ProviderConfigError as exc:
                        self._error(exc)
                    except ProviderError as exc:
                        self._send(200, {"ok": True, "available": False,
                                         "error_type": type(exc).__name__})
                    except Exception as exc:
                        self._send(502, {"ok": False, "error": {
                            "type": type(exc).__name__, "message": str(exc)}})
                elif parsed.path == "/api/providers/models":
                    # §6.4 Stage A: fetch configured model list for one provider.
                    # POST handled in do_POST.
                    provider_id = (query.get("provider_id") or [""])[0]
                    if not provider_id.strip():
                        raise ValueError("provider_id is required")
                    known_ids = []
                    try:
                        entries, _active, _src, _present = load_provider_catalog(path=providers_path)
                        known_ids = [entry.get("id") for entry in entries]
                    except Exception:
                        known_ids = []
                    if provider_id.strip() not in known_ids:
                        self._send(404, {"ok": False, "error": {
                            "type": "ProviderNotFound",
                            "message": "unknown provider id"}})
                    else:
                        try:
                            diagnostics = getattr(runtime.client, "diagnostics", None)
                            fetched = fetch_provider_models(
                                provider_id.strip(),
                                path=providers_path,
                                diagnostics=diagnostics)
                            self._send(200, {"ok": True, "models": fetched})
                        except ProviderConfigError as exc:
                            self._error(exc)
                        except ProviderError as exc:
                            # Unreachable provider endpoint (local server not
                            # running): report silently so background catalog
                            # probing does not flood the console with 502s.
                            self._send(200, {"ok": True, "available": False,
                                             "models": [], "error": str(exc)})
                        except URLError as exc:
                            self._send(200, {"ok": True, "available": False,
                                             "models": [], "error": str(exc)})
                        except Exception as exc:
                            self._send(502, {"ok": False, "error": {
                                "type": type(exc).__name__,
                                "message": str(exc)}})
                elif parsed.path == "/api/profiles":
                    profiles = getattr(runtime, "profiles", {})
                    self._send(200, {"ok": True, "active": getattr(runtime, "profile_name", "custom"),
                                     "profiles": profiles})
                elif parsed.path == "/api/agent-roles":
                    self._send(200, {"ok": True, "roles": AgentRoleRunner.list_roles()})
                elif parsed.path == "/api/agent-reports":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    role_id = (query.get("role_id") or [None])[0]
                    limit = self._query_int(query, "limit", 50, 1, 500)
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "reports": adapter.list_agent_reports(
                        branch_uid, role_id=role_id, limit=limit)})
                elif parsed.path.startswith("/api/agent-reports/"):
                    report_uid = parsed.path.rsplit("/", 1)[-1]
                    if not report_uid:
                        raise ValueError("report_uid is required")
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "report": adapter.get_agent_report(branch_uid, report_uid)})
                elif parsed.path == "/api/token-usage":
                    # Phase 6 slice 9: local token-usage aggregates (read-only).
                    # The journal lives next to the database; no network calls.
                    try:
                        db_file = ""
                        conn = getattr(getattr(adapter, "db", None), "conn", None)
                        if conn is not None:
                            for row in conn.execute("PRAGMA database_list"):
                                if row[1] == "main" and row[2]:
                                    db_file = row[2]
                                    break
                    except Exception:
                        db_file = ""
                    journal = _token_usage_path(db_file) if db_file else None
                    summary = (load_usage_summary(journal) if journal is not None
                               else {"path": "", "entries": 0, "providers": []})
                    self._send(200, {"ok": True, "usage": summary})
                elif parsed.path == "/api/backup/download":
                    # Phase 6 slice 11: download a verified project backup
                    # (.db). Thin wrapper over create_backup: the snapshot
                    # is written to a temp file beside the live database,
                    # streamed as an attachment, then removed. Restore is
                    # deliberately NOT offered here — it stays a CLI-only
                    # operation on a closed application (restore_backup
                    # refuses to run under -wal/-shm sidecars).
                    import os as _os
                    import tempfile as _tempfile
                    from datetime import datetime as _datetime
                    db_file = ""
                    try:
                        conn = getattr(getattr(adapter, "db", None), "conn", None)
                        if conn is not None:
                            for row in conn.execute("PRAGMA database_list"):
                                if row[1] == "main" and row[2]:
                                    db_file = row[2]
                                    break
                    except Exception:
                        db_file = ""
                    if not db_file:
                        raise ValueError("database path is unavailable")
                    stamp = _datetime.now().strftime("%Y%m%d-%H%M%S")
                    filename = "novelforge-backup-%s.db" % stamp
                    fd, tmp_path = _tempfile.mkstemp(
                        prefix=".novelforge-backup-", suffix=".tmp",
                        dir=str(Path(db_file).parent))
                    _os.close(fd)
                    try:
                        _create_db_backup(db_file, tmp_path)
                        with open(tmp_path, "rb") as stream:
                            payload = stream.read()
                    finally:
                        try:
                            _os.unlink(tmp_path)
                        except OSError:
                            pass
                    disposition = ("attachment; filename=\"" + filename + "\"; "
                                   "filename*=UTF-8''" + quote(filename))
                    self._send(200, payload, "application/octet-stream",
                               headers={"Content-Disposition": disposition})
                elif parsed.path == "/api/plot-grid":
                    # Phase 8.3: branch Plot Grid aggregate (read-only).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True,
                                     "grid": adapter.get_plot_grid(branch_uid)})
                elif parsed.path == "/api/knowledge-graph":
                    # Phase 8.5: Ledger + known_by character knowledge graph
                    # (read-only; the three-axis ACL is applied inside the
                    # adapter when pov_char is given, mirroring /api/search).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    self._send(200, {"ok": True,
                                     "graph": adapter.get_knowledge_graph(
                                         branch_uid, pov_char=pov_char)})
                elif parsed.path == "/api/stats/manuscript":
                    # p. 304 tail: branch volume + compile gaps (read-only).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True,
                                     "stats": adapter.get_branch_manuscript_stats(branch_uid)})
                elif parsed.path == "/api/branches":
                    self._send(200, {"ok": True, "branches": adapter.list_branches()})
                elif parsed.path == "/api/hierarchy":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "hierarchy": adapter.get_writing_hierarchy(branch_uid)})
                elif parsed.path == "/api/ledger/dependencies/impact":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    record_uid = (query.get("record_uid") or [""])[0]
                    raw_version = (query.get("expected_version") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not record_uid:
                        raise ValueError("record_uid is required")
                    if not raw_version:
                        raise ValueError("expected_version is required")
                    try:
                        expected_version = int(raw_version)
                    except (TypeError, ValueError):
                        raise ValueError("expected_version must be a non-negative integer") from None
                    if expected_version < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    raw_limit = (query.get("limit") or ["100"])[0]
                    try:
                        limit = int(raw_limit)
                    except (TypeError, ValueError):
                        raise ValueError("limit must be an integer between 1 and 500") from None
                    if not 1 <= limit <= 500:
                        raise ValueError("limit must be an integer between 1 and 500")
                    preview = adapter.preview_record_dependency_impact(
                        branch_uid, record_uid, expected_version, limit=limit)
                    self._send(200, {"ok": True, "preview": preview})

                elif parsed.path == "/api/impact/cross-domain":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    record_uid = (query.get("record_uid") or [""])[0]
                    raw_version = (query.get("expected_version") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not record_uid:
                        raise ValueError("record_uid is required")
                    if not raw_version:
                        raise ValueError("expected_version is required")
                    try:
                        expected_version = int(raw_version)
                    except (TypeError, ValueError):
                        raise ValueError("expected_version must be a non-negative integer") from None
                    if expected_version < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    raw_limit = (query.get("limit") or ["100"])[0]
                    try:
                        limit = int(raw_limit)
                    except (TypeError, ValueError):
                        raise ValueError("limit must be an integer between 1 and 500") from None
                    if not 1 <= limit <= 500:
                        raise ValueError("limit must be an integer between 1 and 500")
                    preview = adapter.preview_cross_domain_impact(
                        branch_uid, record_uid, expected_version, limit=limit)
                    self._send(200, {"ok": True, "preview": preview})
                elif parsed.path == "/api/event-actor-resolutions":
                    # Explicit author decisions for ambiguous Event actor refs.
                    # Author mode (no pov_char) shows every stored decision with
                    # its live staleness; POV mode omits decisions bound to
                    # Events invisible to that POV (generic omission).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    event_uid = (query.get("event_uid") or [""])[0].strip() or None
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    raw_participants = (query.get("participants") or [""])[0].strip()
                    participants = []
                    if raw_participants:
                        participants = [item.strip() for item in raw_participants.split(",")]
                        if any(not item for item in participants):
                            raise ValueError(
                                "participants must be non-empty comma-separated identifiers")
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if participants and not pov_char:
                        raise ValueError("participants requires pov_char")
                    resolutions = adapter.list_event_actor_resolutions(
                        branch_uid, event_uid, pov_char=pov_char, participants=participants)
                    self._send(200, {"ok": True, "resolutions": resolutions})
                elif parsed.path == "/api/state/version":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "state_version": adapter.get_state_version(branch_uid)})
                elif parsed.path == "/api/documents":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "documents": adapter.list_freeform_documents(branch_uid)})
                elif parsed.path == "/api/drafts":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    target_type = (query.get("target_type") or ["freeform"])[0]
                    target_uid = (query.get("target_uid") or query.get("document_uid") or [""])[0]
                    # Strict: UI always sends freeform/scene/chapter; anything else
                    # must not fall through to list_drafts (adapter raises StorageError,
                    # which _error maps to 422) — fail fast with 400 at the boundary.
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    if not branch_uid or not target_uid:
                        raise ValueError("branch_uid and target_uid are required")
                    drafts = (adapter.list_freeform_drafts(branch_uid, target_uid) if target_type == "freeform"
                              else adapter.list_drafts(branch_uid, target_type, target_uid))
                    self._send(200, {"ok": True, "drafts": drafts})
                elif parsed.path == "/api/agent-roles/status":
                    request_uid = (query.get("request_uid") or [""])[0]
                    if not request_uid:
                        raise ValueError("request_uid is required")
                    with agent_role_jobs_lock:
                        job = agent_role_jobs.get(request_uid)
                        if job is None:
                            self._send(404, {"ok": False, "error": "unknown Agent Role request"})
                            return
                        snapshot = {key: value for key, value in job.items()
                                    if key not in ("cancel_event", "result")}
                        if job.get("state") == "completed":
                            snapshot["agent_role"] = job.get("result")
                    self._send(200, {"ok": True, "job": snapshot})
                elif parsed.path == "/api/continuity/index":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "index": adapter.get_continuity_index(branch_uid)})
                elif parsed.path == "/api/continuity/locations":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    character_uid = (query.get("character_uid") or [""])[0]
                    book_uid = (query.get("book_uid") or [""])[0] or None
                    if not branch_uid or not character_uid:
                        raise ValueError("branch_uid and character_uid are required")
                    self._send(200, {"ok": True, "timeline": adapter.get_character_location_timeline(
                        branch_uid, character_uid, book_uid=book_uid)})
                elif parsed.path == "/api/continuity/events":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    event_id = (query.get("event_id") or [""])[0] or None
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "timeline": adapter.get_event_link_timeline(
                        branch_uid, event_id=event_id)})
                elif parsed.path == "/api/impact":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    target_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    if not branch_uid or not target_uid or target_type not in ("scene", "chapter"):
                        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                    # Optional Stage 2B parameters: the legacy three-argument
                    # call is preserved whenever none of them is supplied.
                    options = {}
                    scope = (query.get("scope") or [""])[0]
                    if scope:
                        if scope not in ("scene_forward", "chapter", "book_graph"):
                            raise ValueError("scope must be scene_forward, chapter or book_graph")
                        options["scope"] = scope
                    pov_char = (query.get("pov_char") or [""])[0]
                    if pov_char:
                        options["pov_char"] = pov_char
                    if "participants" in query:
                        if not pov_char:
                            raise ValueError("participants requires pov_char")
                        participants = []
                        for raw_participant in query.get("participants") or []:
                            for participant in raw_participant.split(","):
                                participant = participant.strip()
                                if not participant:
                                    raise ValueError("participants entries must be non-empty")
                                if participant not in participants:
                                    participants.append(participant)
                        if not participants:
                            raise ValueError("participants entries must be non-empty")
                        options["participants"] = participants
                    compare_branch_uid = (query.get("compare_branch_uid") or [""])[0]
                    if compare_branch_uid:
                        options["compare_branch_uid"] = compare_branch_uid
                    for name, low, high in (("limit", 1, 500), ("max_depth", 1, 64)):
                        if name in query:
                            raw_value = (query.get(name) or [""])[0]
                            try:
                                value = int(raw_value)
                            except (TypeError, ValueError):
                                raise ValueError(name + " must be an integer") from None
                            if not low <= value <= high:
                                raise ValueError(
                                    name + " must be between %d and %d" % (low, high))
                            options[name] = value
                    if options:
                        impact = adapter.analyze_writing_impact(
                            branch_uid, target_type, target_uid, **options)
                    else:
                        impact = adapter.analyze_writing_impact(
                            branch_uid, target_type, target_uid)
                    self._send(200, {"ok": True, "impact": impact})
                elif parsed.path == "/api/writing/permanent-delete-preview":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    scene_uid = (query.get("scene_uid") or [""])[0]
                    if not branch_uid or not scene_uid:
                        raise ValueError("branch_uid and scene_uid are required")
                    self._send(200, {"ok": True, "preview":
                                     adapter.preview_scene_permanent_delete(branch_uid, scene_uid)})
                elif parsed.path == "/api/writing/lifecycle-preview":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    target_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    action = (query.get("action") or ["archive"])[0]
                    if not branch_uid or not target_uid or target_type not in ("scene", "chapter", "book"):
                        raise ValueError("branch_uid, target_type (scene/chapter/book) and target_uid are required")
                    if action not in ("archive", "restore"):
                        raise ValueError("action must be archive or restore")
                    self._send(200, {"ok": True, "preview": adapter.preview_writing_lifecycle(
                        branch_uid, target_type, target_uid, action)})
                elif parsed.path == "/api/writing/timeline":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    chapter_uid = (query.get("chapter_uid") or [""])[0]
                    if not branch_uid or not chapter_uid:
                        raise ValueError("branch_uid and chapter_uid are required")
                    self._send(200, {"ok": True, "timeline": adapter.get_scene_timeline(branch_uid, chapter_uid)})
                elif parsed.path == "/api/quick-ideas":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    limit = self._query_int(query, "limit", 200, 1, 1000)
                    self._send(200, {"ok": True, "ideas": adapter.list_quick_ideas(branch_uid, limit)})
                elif parsed.path == "/api/author-notes-audit":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    limit = self._query_int(query, "limit", 1000, 1, 5000)
                    self._send(200, {"ok": True, "audit": adapter.audit_author_notes(branch_uid, limit)})
                elif parsed.path == "/api/character-arc":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    character_uid = (query.get("character_uid") or [""])[0]
                    if not branch_uid or not character_uid:
                        raise ValueError("branch_uid and character_uid are required")
                    self._send(200, {"ok": True, "character_arc": adapter.get_character_arc(
                        branch_uid, character_uid)})
                elif parsed.path == "/api/writing/details":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    # Mirror /api/impact and /api/editorial-review: fail fast with
                    # 400 here instead of letting the adapter raise StorageError
                    # (which _error maps to 422).
                    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
                        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                    self._send(200, {"ok": True, "details": adapter.get_writing_target(
                        branch_uid, object_type, target_uid)})
                elif parsed.path == "/api/canon-extract/status":
                    request_uid = (query.get("request_uid") or [""])[0]
                    if not request_uid:
                        raise ValueError("request_uid is required")
                    with canon_extract_jobs_lock:
                        job = canon_extract_jobs.get(request_uid)
                        if job is None:
                            self._send(404, {"ok": False, "error": "unknown Canon Extract request"})
                            return
                        snapshot = {key: value for key, value in job.items()
                                    if key not in ("cancel_event",)}
                    self._send(200, {"ok": True, "job": snapshot})
                elif parsed.path == "/api/rewrite/status":
                    request_uid = (query.get("request_uid") or [""])[0]
                    if not request_uid:
                        raise ValueError("request_uid is required")
                    with rewrite_jobs_lock:
                        job = rewrite_jobs.get(request_uid)
                        if job is None:
                            self._send(404, {"ok": False, "error": "unknown Rewrite request"})
                            return
                        snapshot = {key: value for key, value in job.items()
                                    if key not in ("cancel_event",)}
                    self._send(200, {"ok": True, "job": snapshot})
                elif parsed.path == "/api/canon-proposals":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    status = (query.get("status") or [None])[0]
                    target_type = (query.get("target_type") or [None])[0]
                    target_uid = (query.get("target_uid") or [None])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True, "proposals": adapter.list_canon_proposals(
                        branch_uid, status=status, target_type=target_type, target_uid=target_uid)})
                elif parsed.path == "/api/editorial-review":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
                        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                    self._send(200, {"ok": True, "review": adapter.review_writing_target(
                        branch_uid, object_type, target_uid)})
                elif parsed.path == "/api/audit":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
                        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                    self._send(200, {"ok": True, "audit": adapter.audit_writing_target(
                        branch_uid, object_type, target_uid)})
                elif parsed.path == "/api/entity-state":
                    # Phase 8.4: point-in-time entity state slice for a
                    # contradiction receipt (read-only, ACL inside the adapter).
                    # Fail fast with 400 at the HTTP boundary, like /api/audit;
                    # max_seq is clamped, never untrusted SQL.
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    entity_id = (query.get("entity_id") or [""])[0]
                    if not branch_uid or not entity_id:
                        raise ValueError("branch_uid and entity_id are required")
                    max_seq = self._query_int(query, "max_seq", 0, 0, 1000000000)
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    self._send(200, {"ok": True,
                                     "entity_state": adapter.get_entity_state_at_event(
                                         branch_uid, entity_id, max_seq,
                                         pov_char=pov_char)})
                elif parsed.path == "/api/repeated-phrases":
                    # Phase 7 slice 2: adjacent-sentence tautology stems for the
                    # editor highlight overlay. Read-only over AnalyticsMixin;
                    # the stems ride a plain payload (no markdown/HTML/text is
                    # ever produced from them). Fail fast with 400 at the HTTP
                    # boundary, like /api/audit.
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
                        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                    min_stem_len = self._query_int(query, "min_stem_len", 4, 1, 32)
                    # Default editor audience is the author's own highlight
                    # overlay; narrative audience requires an explicit POV and
                    # passes the Source Policy/POV gate with a generic denial.
                    audience = (query.get("audience") or ["editor"])[0]
                    if audience not in ("editor", "narrative"):
                        raise ValueError("audience must be editor or narrative")
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    if audience == "narrative" and not pov_char:
                        raise ValueError("pov_char is required for narrative audience")
                    self._send(200, {"ok": True, "repeats": adapter.find_repeated_phrases(
                        branch_uid, object_type, target_uid, min_stem_len=min_stem_len,
                        audience=audience, pov_char=pov_char)})
                elif parsed.path == "/api/source-policy":
                    # Explicit Source Policy inspection: revision and digest
                    # only (never source text). Mutations go through POST with
                    # compare-and-swap (expected_revision + expected_source_hash).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    source_kind = (query.get("source_kind") or [""])[0]
                    source_uid = (query.get("source_uid") or [""])[0]
                    if not branch_uid or not source_kind or not source_uid:
                        raise ValueError("branch_uid, source_kind and source_uid are required")
                    policy = adapter.inspect_source_policy(branch_uid, source_kind, source_uid)
                    if policy is None:
                        raise NotFoundError("source policy target not found")
                    self._send(200, {"ok": True, "policy": policy})
                elif parsed.path == "/api/summary-taint":
                    # Read-only branch Summary taint state: generation, purge
                    # audit sources (UIDs/hashes/reasons only, never author-only
                    # content), tainted-set counts and trusted-rebuild readiness.
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    self._send(200, {"ok": True,
                                     "taint": adapter.get_summary_taint_status(branch_uid)})
                elif parsed.path == "/api/summary-taint/manifest":
                    # Signed (generation + source hashes) manifest of accepted
                    # sources the author must revalidate before clear.
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    raw_version = (query.get("expected_version") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not raw_version:
                        raise ValueError("expected_version is required")
                    try:
                        expected_version = int(raw_version)
                    except (TypeError, ValueError):
                        raise ValueError("expected_version must be a non-negative integer") from None
                    if expected_version < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    manifest = adapter.build_summary_rebuild_manifest(branch_uid, expected_version)
                    self._send(200, {"ok": True, "manifest": manifest["manifest"],
                                     "manifest_hash": manifest["manifest_hash"]})
                elif parsed.path == "/api/ledger/records":
                    # Read-only Ledger record list for policy inspection/editing.
                    # Returns active rows with policy fields and enough metadata to
                    # build a policy-change Canon Proposal (never mutates Ledger).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    lifecycle_state = (query.get("lifecycle_state") or ["active"])[0]
                    if lifecycle_state not in ("active", "tombstoned", "superseded", "retracted"):
                        raise ValueError("lifecycle_state must be active, tombstoned, superseded or retracted")
                    limit = self._query_int(query, "limit", 200, 1, 1000)
                    rows = adapter.list_ledger_records(branch_uid, lifecycle_state=lifecycle_state, limit=limit)
                    self._send(200, {"ok": True, "records": rows})
                elif parsed.path == "/api/ledger/purge-preview":
                    # Read-only purge eligibility with structured blockers; no
                    # author-only content is returned.
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    record_uid = (query.get("record_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not record_uid:
                        raise ValueError("record_uid is required")
                    self._send(200, {"ok": True, "preview": adapter.preview_author_only_ledger_purge(
                        branch_uid, record_uid)})
                elif parsed.path == "/api/context":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    # Empty/unknown target_type must not silently fall through to the
                    # RP (L1-L5) context inside _build_context; "" alone is the
                    # documented RP preview (no target selected).
                    if object_type and object_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    mode = (query.get("mode") or ["Universal"])[0]
                    mode = {"novel": "Novel", "co_writer": "Co-writer",
                            "universal": "Universal", "rp": "RP"}.get(mode.lower(), mode)
                    if mode not in ("Novel", "Co-writer", "Universal", "RP"):
                        raise ValueError("mode must be Novel, Co-writer, Universal or RP")
                    budget = self._query_int(query, "budget", 6000, 1, 100000)
                    include_notes = (query.get("include_notes") or ["1"])[0] == "1"
                    include_beats = (query.get("include_beats") or ["0"])[0] == "1"
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    if object_type == "freeform":
                        pov_char = None
                    output_lang_explicit = (query.get("output_lang") or [""])[0].strip() or None
                    output_lang_preview = resolve_output_lang(adapter, branch_uid, output_lang_explicit)
                    context = runtime._build_context(branch_uid, mode, "context_preview",
                        object_type, target_uid, pov_char, [], budget, None, include_notes,
                        include_beats, 1)
                    if context.get("fail_closed"):
                        raise ValueError(context.get("reason", "context preview failed"))
                    safe_blocks = [{k: v for k, v in block.items() if not k.startswith("_")}
                                   for block in context.get("blocks", [])]
                    self._send(200, {"ok": True, "context": {
                        "mode": mode, "budget": budget, "pov_char": pov_char,
                        "output_lang": output_lang_preview,
                        "estimated_tokens": context.get("est_tokens", 0),
                        "blocks": safe_blocks, "sources": context.get("source_map", context.get("sources", [])),
                        "dropped": context.get("dropped", []), "layers": context.get("layers", {})}})
                elif parsed.path == "/api/context/preview":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    object_type = (query.get("target_type") or [""])[0]
                    target_uid = (query.get("target_uid") or [""])[0]
                    if object_type and object_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    mode = (query.get("mode") or ["Universal"])[0]
                    mode = {"novel": "Novel", "co_writer": "Co-writer",
                            "universal": "Universal"}.get(mode, mode)
                    budget = self._query_int(query, "budget", 6000, 1, 100000)
                    include_notes = (query.get("include_notes") or ["1"])[0] == "1"
                    include_beats = (query.get("include_beats") or ["0"])[0] == "1"
                    pov_char = (query.get("pov_char") or [""])[0].strip() or None
                    if object_type == "freeform":
                        pov_char = None
                    output_lang_explicit = (query.get("output_lang") or [""])[0].strip() or None
                    output_lang = resolve_output_lang(adapter, branch_uid, output_lang_explicit)
                    muted_raw = (query.get("muted") or [""])[0]
                    muted = set(x.strip() for x in muted_raw.split(",") if x.strip()) if muted_raw else set()
                    context = runtime._build_context(branch_uid, mode, "context_preview",
                        object_type, target_uid, pov_char, [], budget, None, include_notes,
                        include_beats, 1)
                    if context.get("fail_closed"):
                        raise ValueError(context.get("reason", "context preview failed"))
                    kept = [b for b in context.get("blocks", [])
                            if not (b.get("_source_id") or b.get("record_uid") or b.get("field_path")) in muted]
                    # Assemble system-message parts exactly as runtime.generate() does.
                    core_source = getattr(runtime, "core_source", None)
                    system_parts = [build_core_prompt(core_source, mode=mode)]
                    author_voice_sample = None
                    try:
                        author_voice_sample = resolve_author_voice_sample(adapter, branch_uid)
                    except ValueError:
                        author_voice_sample = None
                    if author_voice_sample:
                        system_parts.append("[Author Voice Sample]\n" + author_voice_sample)
                    def ctx_text(blocks):
                        if not blocks:
                            return ""
                        compact = [{"layer": b.get("_layer"), "type": b.get("rec_type"),
                                    "field": b.get("field_path"), "value": b.get("now_value")}
                                   for b in blocks]
                        return "NovelForge context records (use as continuity facts; do not quote this wrapper):\n" + json.dumps(
                            compact, ensure_ascii=False, separators=(",", ":"))
                    context_text = ctx_text(kept)
                    if context_text:
                        system_parts.append(context_text)
                    if output_lang:
                        system_parts.append(output_language_directive(output_lang))
                    # Use the same note resolver and role placement as live generation.
                    author_note = resolve_author_note_for_generation(
                        adapter, branch_uid, object_type, target_uid, mode)
                    preview_messages = [
                        {"role": "system", "content": "\n\n".join(system_parts)},
                        {"role": "user", "content": "[Generation prompt preview]"},
                    ]
                    apply_author_note(preview_messages, author_note)
                    full = preview_messages[0]["content"]
                    safe_blocks = [{k: v for k, v in b.items() if not k.startswith("_")}
                                   for b in kept]
                    parts = [{"name": "Core System Prompt", "content": system_parts[0] if system_parts else ""}]
                    if author_voice_sample:
                        parts.append({"name": "Author Voice Sample", "content": "[Author Voice Sample]\n" + author_voice_sample})
                    if context_text:
                        parts.append({"name": "Context Records", "content": context_text})
                    if output_lang:
                        parts.append({"name": "Output Language Directive", "content": output_language_directive(output_lang)})
                    if author_note and author_note.get("text"):
                        note_content = ("[Author's Note]\n" + author_note["text"]
                                        if author_note["role"] == "system" else author_note["text"])
                        parts.append({"name": "Author's Note (" + author_note["role"] + ")",
                                      "content": note_content})
                    self._send(200, {"ok": True, "preview": {
                        "mode": mode, "budget": budget, "pov_char": pov_char,
                        "output_lang": output_lang,
                        "estimated_tokens": context.get("est_tokens", 0),
                        "messages": preview_messages,
                        "muted_count": len(muted),
                        "parts": parts,
                        "full": full,
                        "blocks": safe_blocks,
                        "sources": context.get("source_map", context.get("sources", [])),
                        "dropped": context.get("dropped", []), "layers": context.get("layers", {})}})
                elif parsed.path == "/api/search":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    needle = (query.get("q") or [""])[0].strip()
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not needle:
                        self._send(200, {"ok": True, "results": []})
                        return
                    limit = self._query_int(query, "limit", 20, 1, 100)
                    kinds = [k.strip() for k in (query.get("kinds") or [""])[0].split(",") if k.strip()]
                    # Whitelist the FTS source_kind values the triggers in
                    # schema.py (_mig_0114/_mig_0115) can produce; the adapter
                    # itself does not validate kinds, so an unknown value must
                    # fail fast with 400 instead of a silent empty result set.
                    _allowed_kinds = ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "ledger")
                    if any(k not in _allowed_kinds for k in kinds):
                        raise ValueError("kinds must be a comma-separated subset of: " + ", ".join(_allowed_kinds))
                    pov_char = (query.get("pov_char") or [""])[0] or None
                    mode = (query.get("mode") or ["morphology"])[0].strip() or "morphology"
                    if mode not in ("morphology", "literal"):
                        raise ValueError("mode must be morphology or literal")
                    results = adapter.search_narrative(
                        branch_uid, needle, pov_char=pov_char, kinds=kinds or None, limit=limit, mode=mode)
                    self._send(200, {"ok": True, "results": results})
                elif parsed.path == "/api/search/fts-inspect":
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    sample_limit = self._query_int(query, "sample_limit", 20, 1, 200)
                    result = adapter.inspect_fts_index(branch_uid, sample_limit=sample_limit)
                    self._send(200, {"ok": True, "inspect": result})
                elif parsed.path == "/api/relationships/matrix":
                    # Phase 4: character co-occurrence matrix + declared links (read-only).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    index = adapter.get_continuity_index(branch_uid) or {}
                    characters = index.get("characters", []) or []
                    char_scenes = {}
                    for ch in characters:
                        uid = ch.get("id")
                        scenes = set()
                        for ref in (ch.get("source_refs") or []):
                            su = ref.get("scene_uid")
                            if su:
                                scenes.add(su)
                        char_scenes[uid] = scenes
                    ids = [c.get("id") for c in characters if c.get("id")]
                    labels = {c.get("id"): c.get("label") or c.get("id") for c in characters}
                    matrix = []
                    for i in range(len(ids)):
                        for j in range(i + 1, len(ids)):
                            a, b = ids[i], ids[j]
                            co = len(char_scenes.get(a, set()) & char_scenes.get(b, set()))
                            if co <= 0:
                                continue
                            matrix.append({"a": a, "b": b, "coOccur": co,
                                           "labelA": labels.get(a, a), "labelB": labels.get(b, b)})
                    matrix.sort(key=lambda m: m["coOccur"], reverse=True)
                    self._send(200, {"ok": True, "characters": characters, "matrix": matrix})
                elif parsed.path == "/api/tension/curve":
                    # Phase 4: per-scene tension curve (read-only).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    book_uid = (query.get("book_uid") or [""])[0] or None
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
                    scenes = hierarchy.get("scenes", []) or []
                    if book_uid:
                        # Scene rows are joined to chapters, and chapters carry
                        # book_uid — scenes themselves have no book_uid field.
                        book_chapters = {c.get("chapter_uid") for c in (hierarchy.get("chapters") or []) if c.get("book_uid") == book_uid}
                        scenes = [s for s in scenes if s.get("chapter_uid") in book_chapters]
                    curve = []
                    for s in scenes:
                        scene_uid = s.get("scene_uid")
                        beats = adapter.db.query(
                            "SELECT * FROM writing_scene_beats WHERE branch_uid=? AND scene_uid=? "
                            "AND lifecycle_state='active' ORDER BY beat_order, beat_uid",
                            (branch_uid, scene_uid))
                        state = adapter.db.query(
                            "SELECT * FROM writing_object_state WHERE branch_uid=? AND object_type='scene' "
                            "AND object_uid=? AND lifecycle_state='active'",
                            (branch_uid, scene_uid))
                        tension = 0
                        for beat in beats:
                            bt = (beat.get("beat_type") or "").lower()
                            if bt in ("rising_tension", "climax", "conflict", "turn"):
                                tension += 1
                            if beat.get("status") == "completed":
                                tension += 1
                        st = state[0] if state else None
                        curve.append({
                            "scene_uid": scene_uid, "chapter_uid": s.get("chapter_uid"),
                            "scene_number": s.get("scene_number"), "title": s.get("title") or "",
                            "story_time": s.get("story_time_anchor"),
                            "tension": tension, "status": (st.get("status") if st else None),
                            "beat_count": len(beats),
                        })
                    self._send(200, {"ok": True, "curve": curve})
                elif parsed.path == "/api/search/semantic":
                    # Phase 4: alias-boosted semantic-ish search over FTS5 (read-only).
                    branch_uid = (query.get("branch_uid") or [""])[0]
                    needle = (query.get("q") or [""])[0].strip()
                    if not branch_uid:
                        raise ValueError("branch_uid is required")
                    if not needle:
                        self._send(200, {"ok": True, "results": []})
                        return
                    limit = self._query_int(query, "limit", 20, 1, 100)
                    pov_char = (query.get("pov_char") or [""])[0] or None
                    aliases = adapter.story_aliases(branch_uid, needle)
                    expanded = needle + " " + " ".join(aliases) if aliases else needle
                    results = adapter.search_narrative(branch_uid, expanded, pov_char=pov_char, limit=limit)
                    for r in results:
                        r["matchedViaAlias"] = bool(aliases) and any(
                            a.lower() in str(r.get("title", "") + " " + r.get("body", "")).lower()
                            for a in aliases)
                    self._send(200, {"ok": True, "results": results, "aliases": aliases})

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
                    if "enabled" not in data:
                        raise ValueError("enabled is required")
                    settings = adapter.set_chapter_synopsis_dispatch(
                        data.get("enabled"), data.get("profile_id", "summary"),
                        data.get("profile_version", "1"))
                    self._send(200, {"ok": True, "settings": settings})
                elif self.path == "/api/diagnostics/ui":
                    event_type = data.get("event_type")
                    if event_type not in ("window_error", "unhandled_rejection", "api_error", "api_network_error", "asset_load_error"):
                        raise ValueError("unsupported UI diagnostic event")
                    allowed_errors = {"Error", "TypeError", "ReferenceError", "SyntaxError",
                                      "RangeError", "URIError", "EvalError", "NetworkError",
                                      "HttpError", "AssetLoadError", "UnknownError"}
                    error_type = data.get("error_type", "UnknownError")
                    if error_type not in allowed_errors:
                        error_type = "UnknownError"
                    source = data.get("source", "")
                    if not isinstance(source, str):
                        source = ""
                    source = source.replace(chr(92), "/").rsplit("/", 1)[-1][:80]
                    diagnostics = getattr(runtime.client, "diagnostics", None)
                    if diagnostics is not None:
                        diagnostics.record("ui_error", stage="browser", route=source,
                            error_type=error_type, http_status=data.get("http_status"),
                            line=data.get("line"), column=data.get("column"))
                    self._send(202, {"ok": True, "recorded": diagnostics is not None})
                elif self.path == "/api/branches":
                    for key in ("branch_uid", "story_uid", "chat_uid"):
                        if not isinstance(data.get(key), str) or not data[key].strip():
                            raise ValueError(key + " is required")
                    adapter.ensure_branch(data["branch_uid"], data["story_uid"], data["chat_uid"])
                    self._send(201, {"ok": True, "branch_uid": data["branch_uid"]})
                elif self.path == "/api/impact/context-pack":
                    # Stage 2B: read-only, policy-filtered Impact Context Pack.
                    # Optional stale fences (expected_version / expected_preview_digest)
                    # are validated inside the adapter and surface as HTTP 409.
                    branch_uid = data.get("branch_uid")
                    target_type = data.get("target_type")
                    target_uid = data.get("target_uid")
                    for key, value in (("branch_uid", branch_uid),
                                       ("target_uid", target_uid)):
                        if not isinstance(value, str) or not value.strip():
                            raise ValueError(key + " is required")
                    if target_type not in ("scene", "chapter"):
                        raise ValueError("target_type must be scene or chapter")
                    options = {}
                    if data.get("scope") is not None:
                        if data["scope"] not in ("scene_forward", "chapter", "book_graph"):
                            raise ValueError("scope must be scene_forward, chapter or book_graph")
                        options["scope"] = data["scope"]
                    if data.get("pov_char") is not None:
                        if not isinstance(data["pov_char"], str) or not data["pov_char"].strip():
                            raise ValueError("pov_char must be non-empty text when provided")
                        options["pov_char"] = data["pov_char"].strip()
                    if data.get("participants") is not None:
                        if "pov_char" not in options:
                            raise ValueError("participants requires pov_char")
                        raw_participants = data["participants"]
                        if not isinstance(raw_participants, list):
                            raise ValueError("participants must be a list of non-empty strings")
                        participants = []
                        for participant in raw_participants:
                            if not isinstance(participant, str) or not participant.strip():
                                raise ValueError("participants entries must be non-empty strings")
                            participant = participant.strip()
                            if participant not in participants:
                                participants.append(participant)
                        options["participants"] = participants
                    if data.get("compare_branch_uid") is not None:
                        if (not isinstance(data["compare_branch_uid"], str)
                                or not data["compare_branch_uid"].strip()):
                            raise ValueError("compare_branch_uid must be non-empty text when provided")
                        options["compare_branch_uid"] = data["compare_branch_uid"].strip()
                    for name, low, high in (("limit", 1, 500), ("max_depth", 1, 64),
                                            ("budget", 1, 1000000)):
                        if data.get(name) is not None:
                            value = data[name]
                            if isinstance(value, bool) or not isinstance(value, int):
                                raise ValueError(name + " must be an integer")
                            if not low <= value <= high:
                                raise ValueError(
                                    name + " must be between %d and %d" % (low, high))
                            options[name] = value
                    if data.get("expected_version") is not None:
                        value = data["expected_version"]
                        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                            raise ValueError("expected_version must be a non-negative integer")
                        options["expected_version"] = value
                    if data.get("expected_preview_digest") is not None:
                        digest = data["expected_preview_digest"]
                        if (not isinstance(digest, str) or len(digest) != 64
                                or any(char not in "0123456789abcdef" for char in digest)):
                            raise ValueError(
                                "expected_preview_digest must be a lowercase SHA-256 digest")
                        options["expected_preview_digest"] = digest
                    if options:
                        pack = adapter.build_impact_context_pack(
                            branch_uid, target_type, target_uid, **options)
                    else:
                        pack = adapter.build_impact_context_pack(
                            branch_uid, target_type, target_uid)
                    self._send(200, {"ok": True, "pack": pack})
                elif self.path == "/api/impact/wal-status":
                    # Stage 2E: read-only SQLite WAL crash-recovery diagnostics.
                    wal_status = adapter.get_recovery_status(limit=20)
                    self._send(200, {"ok": True, "wal": wal_status})
                elif self.path == "/api/ledger/dependencies":
                    # Pass 2B: append one canonical prerequisite -> dependent edge.
                    # The Adapter performs branch ownership/lifecycle checks and
                    # optimistic locking inside its BEGIN IMMEDIATE transaction.
                    branch_uid = data.get("branch_uid")
                    parent_uid = data.get("parent_record_uid")
                    child_uid = data.get("child_record_uid")
                    expected = data.get("expected_version")
                    reason = data.get("reason", "authoring dependency")
                    for key, value in (("branch_uid", branch_uid),
                                       ("parent_record_uid", parent_uid),
                                       ("child_record_uid", child_uid)):
                        if not isinstance(value, str) or not value.strip():
                            raise ValueError(key + " is required")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    if len(reason) > 1000:
                        raise ValueError("reason exceeds 1000 characters")
                    outcome = adapter.add_record_dependency(
                        branch_uid, parent_uid, child_uid, expected, reason=reason)
                    state_version = adapter.get_state_version(branch_uid)
                    status = 201 if outcome == "committed" else 200
                    self._send(status, {"ok": True, "result": outcome,
                                        "branch_uid": branch_uid,
                                        "state_version": state_version})
                elif self.path == "/api/branches/cherry-pick":
                    # Phase 6 slice 14: move one accepted draft / scene chain /
                    # ledger record between branches in one transaction.
                    # Both expected_versions and an audit reason are mandatory;
                    # validation happens before any adapter mutation.
                    source_uid = data.get("source_branch_uid")
                    target_uid = data.get("target_branch_uid")
                    kind = data.get("kind")
                    source_version = data.get("source_version")
                    target_version = data.get("target_version")
                    reason = data.get("reason", "")
                    for key, value in (("source_branch_uid", source_uid),
                                       ("target_branch_uid", target_uid),
                                       ("kind", kind)):
                        if not isinstance(value, str) or not value.strip():
                            raise ValueError(key + " is required")
                    for key, value in (("source_version", source_version),
                                       ("target_version", target_version)):
                        if isinstance(value, bool) or not isinstance(value, int):
                            raise ValueError(key + " must be an integer")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    if kind not in ("accepted_draft", "scene", "ledger_record"):
                        raise ValueError("kind must be accepted_draft, scene or ledger_record")
                    # Rolling-backup gate (slice 7): a snapshot must exist
                    # before this destructive move; refusal is explicit.
                    try:
                        from .rolling_backup import (
                            RollingBackupUnavailable, ensure_rolling_backup_for)
                        from .token_usage import usage_path as _usage_path_for_db
                        _conn = getattr(getattr(adapter, "db", None), "conn", None)
                        _db_file = ""
                        if _conn is not None:
                            for _row in _conn.execute("PRAGMA database_list"):
                                if _row[1] == "main" and _row[2]:
                                    _db_file = _row[2]
                                    break
                        if _db_file:
                            ensure_rolling_backup_for(
                                _db_file, "cherry_pick", branch_uid=target_uid)
                    except RollingBackupUnavailable:
                        raise PermissionError(
                            "rolling backup failed; cherry-pick refused without a snapshot")
                    if kind == "accepted_draft":
                        for key in ("object_type", "object_uid", "draft_uid"):
                            if not isinstance(data.get(key), str) or not data[key].strip():
                                raise ValueError(key + " is required")
                        result = adapter.cherry_pick_accepted_draft(
                            source_uid, target_uid, data["object_type"],
                            data["object_uid"], data["draft_uid"],
                            source_version, target_version, reason=reason)
                    elif kind == "scene":
                        if not isinstance(data.get("scene_uid"), str) or not data["scene_uid"].strip():
                            raise ValueError("scene_uid is required")
                        result = adapter.cherry_pick_scene(
                            source_uid, target_uid, data["scene_uid"],
                            source_version, target_version, reason=reason)
                    else:
                        if not isinstance(data.get("record_uid"), str) or not data["record_uid"].strip():
                            raise ValueError("record_uid is required")
                        result = adapter.cherry_pick_ledger_record(
                            source_uid, target_uid, data["record_uid"],
                            source_version, target_version, reason=reason)
                    self._send(200, {"ok": True, "result": result,
                                     "source_version": adapter.get_state_version(source_uid),
                                     "target_version": adapter.get_state_version(target_uid)})
                elif self.path == "/api/writing/lifecycle":
                    branch_uid = data.get("branch_uid")
                    target_type = data.get("target_type")
                    target_uid = data.get("target_uid")
                    action = data.get("action")
                    expected = data.get("expected_version")
                    digest = data.get("preview_digest")
                    reason = data.get("reason")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if target_type not in ("scene", "chapter", "book"):
                        raise ValueError("target_type must be scene, chapter or book")
                    if not isinstance(target_uid, str) or not target_uid.strip():
                        raise ValueError("target_uid is required")
                    if action not in ("archive", "restore"):
                        raise ValueError("action must be archive or restore")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    if not isinstance(digest, str) or len(digest) != 64:
                        raise ValueError("preview_digest must be a SHA-256 digest")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    result = adapter.set_writing_lifecycle(
                        branch_uid, target_type, target_uid, action, expected, digest, reason)
                    self._send(200, {"ok": True, "result": result})
                elif self.path == "/api/writing/permanent-delete":
                    branch_uid = data.get("branch_uid")
                    scene_uid = data.get("scene_uid")
                    expected = data.get("expected_version")
                    digest = data.get("preview_digest")
                    idempotency_key = data.get("idempotency_key")
                    explicit = data.get("explicit_confirmation")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(scene_uid, str) or not scene_uid.strip():
                        raise ValueError("scene_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    if not isinstance(digest, str) or len(digest) != 64:
                        raise ValueError("preview_digest must be a SHA-256 digest")
                    if (not isinstance(idempotency_key, str) or not idempotency_key.strip()
                            or len(idempotency_key) > 128):
                        raise ValueError("idempotency_key must be 1-128 characters")
                    if explicit is not True:
                        raise ValueError("explicit_confirmation must be true")
                    reason = data.get("reason", "explicit scene permanent delete")
                    actor = data.get("actor", "author")
                    if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
                        raise ValueError("reason must be 1-2000 characters")
                    if not isinstance(actor, str) or not actor.strip():
                        raise ValueError("actor must be non-empty text")
                    try:
                        result = adapter.delete_scene_permanently(
                            branch_uid, scene_uid, expected, digest, idempotency_key,
                            explicit_confirmation=True, actor=actor, reason=reason)
                    except SceneDeleteBlocked as exc:
                        self._send(409, {"ok": False,
                                         "error": {"type": "SceneDeleteBlocked", "message": str(exc)},
                                         "blockers": exc.blockers})
                    else:
                        self._send(200, {"ok": True, "result": result})
                elif self.path == "/api/summary-taint/clear":
                    # Trusted rebuild gate: clear requires the signed manifest
                    # of accepted sources, a clean branch (no remaining
                    # author-only Ledger rows, no ready/tombstoned summaries,
                    # no active summary tasks) and compare-and-swap on
                    # expected_version; otherwise fail closed.
                    branch_uid = data.get("branch_uid")
                    expected = data.get("expected_version")
                    manifest_hash = data.get("expected_manifest_hash")
                    actor = data.get("actor")
                    reason = data.get("reason")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    if not isinstance(manifest_hash, str) or len(manifest_hash) != 64:
                        raise ValueError("expected_manifest_hash must be a SHA-256 digest")
                    if not isinstance(actor, str) or not actor.strip():
                        raise ValueError("actor is required")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    result = adapter.clear_summary_taint_after_rebuild(
                        branch_uid, expected, manifest_hash, actor, reason)
                    self._send(200, {"ok": True, "result": result,
                                     "state_version": adapter.get_state_version(branch_uid)})
                elif self.path == "/api/ledger/purge-author-only":
                    # Author-trusted physical purge of one author-only Ledger
                    # row with atomic Summary taint. Dependency history blocks
                    # the purge with structured blockers (HTTP 409); there is
                    # no silent dependency cascade.
                    branch_uid = data.get("branch_uid")
                    record_uid = data.get("record_uid")
                    expected = data.get("expected_version")
                    expected_record_version = data.get("expected_record_version")
                    actor = data.get("actor")
                    reason = data.get("reason")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(record_uid, str) or not record_uid.strip():
                        raise ValueError("record_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    if (isinstance(expected_record_version, bool)
                            or not isinstance(expected_record_version, int)
                            or expected_record_version < 1):
                        raise ValueError("expected_record_version must be a positive integer")
                    if not isinstance(actor, str) or not actor.strip():
                        raise ValueError("actor is required")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    try:
                        result = adapter.purge_author_only_ledger_record(
                            branch_uid, record_uid, expected, expected_record_version,
                            actor, reason)
                    except LedgerPurgeBlocked as exc:
                        self._send(409, {"ok": False,
                                         "error": {"type": "LedgerPurgeBlocked", "message": str(exc)},
                                         "blockers": exc.blockers})
                    else:
                        self._send(200, {"ok": True, "result": result})
                elif self.path == "/api/source-policy":
                    # Explicit author classification with compare-and-swap.
                    # The core method records append-only audit history
                    # (changed_by = actor, reason = author-supplied rationale).
                    branch_uid = data.get("branch_uid")
                    source_kind = data.get("source_kind")
                    source_uid = data.get("source_uid")
                    actor = data.get("actor")
                    reason = data.get("reason")
                    expected_revision = data.get("expected_revision")
                    expected_source_hash = data.get("expected_source_hash")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(source_kind, str) or not source_kind.strip():
                        raise ValueError("source_kind is required")
                    if not isinstance(source_uid, str) or not source_uid.strip():
                        raise ValueError("source_uid is required")
                    if not isinstance(actor, str) or not actor.strip():
                        raise ValueError("actor is required")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    if (isinstance(expected_revision, bool)
                            or not isinstance(expected_revision, int)
                            or expected_revision < 0):
                        raise ValueError("expected_revision must be a non-negative integer")
                    if not isinstance(expected_source_hash, str) or len(expected_source_hash) != 64:
                        raise ValueError("expected_source_hash must be a SHA-256 digest")
                    result = adapter.set_source_policy(
                        branch_uid, source_kind, source_uid,
                        visibility=data.get("visibility"),
                        epistemic_role=data.get("epistemic_role"),
                        known_by=data.get("known_by", []),
                        actor=actor,
                        reason=reason,
                        expected_revision=expected_revision,
                        expected_source_hash=expected_source_hash)
                    self._send(200, {"ok": True, "policy": result})
                elif self.path == "/api/event-actor-resolutions":
                    # Explicit, CAS-fenced author resolution for one ambiguous
                    # Event actor ref; bound to the Event digest and recorded
                    # in append-only event_actor_resolution_audit.
                    branch_uid = data.get("branch_uid")
                    event_uid = data.get("event_uid")
                    actor_ref = data.get("actor_ref")
                    entity_uid = data.get("entity_uid")
                    reason = data.get("reason")
                    actor = data.get("actor")
                    expected = data.get("expected_version")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    for key, value in (("event_uid", event_uid), ("actor_ref", actor_ref),
                                       ("entity_uid", entity_uid), ("reason", reason),
                                       ("actor", actor)):
                        if not isinstance(value, str) or not value.strip():
                            raise ValueError(key + " is required")
                    if len(reason) > 2000:
                        raise ValueError("reason exceeds 2000 characters")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    result = adapter.set_event_actor_resolution(
                        branch_uid, event_uid, actor_ref, entity_uid,
                        reason=reason, actor=actor, expected_version=expected)
                    self._send(200, {"ok": True, "resolution": result,
                                     "state_version": adapter.get_state_version(branch_uid)})
                elif self.path == "/api/canon-proposals":
                    branch_uid = data.get("branch_uid")
                    action = data.get("action")
                    expected = data.get("expected_version")
                    if not isinstance(branch_uid, str) or not branch_uid:
                        raise ValueError("branch_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    proposal_uid = data.get("proposal_uid")
                    reason = data.get("reason", "")
                    if not isinstance(reason, str):
                        raise ValueError("reason must be text")
                    user_correction = data.get("user_correction", False)
                    if not isinstance(user_correction, bool):
                        raise ValueError("user_correction must be a boolean")
                    if action == "extract":
                        for key in ("target_type", "target_uid", "draft_uid"):
                            if not isinstance(data.get(key), str) or not data[key].strip():
                                raise ValueError(key + " is required")
                        if data["target_type"] not in ("freeform", "scene", "chapter"):
                            raise ValueError("target_type must be freeform, scene or chapter")
                        result = adapter.create_canon_proposals_from_candidate(
                            branch_uid, data["target_type"], data["target_uid"],
                            data["draft_uid"], expected, actor="standalone_ui",
                            user_correction=user_correction)
                    elif action == "extract_records":
                        for key in ("target_type", "target_uid", "draft_uid"):
                            if not isinstance(data.get(key), str) or not data[key].strip():
                                raise ValueError(key + " is required")
                        if data["target_type"] not in ("freeform", "scene", "chapter"):
                            raise ValueError("target_type must be freeform, scene or chapter")
                        records = data.get("records")
                        if not isinstance(records, list) or len(records) > 100:
                            raise ValueError("records must be an array of at most 100 items")
                        if not reason.strip():
                            raise ValueError("reason is required to save a fact as Canon Proposal")
                        result = adapter.create_canon_proposals_from_records(
                            branch_uid, data["target_type"], data["target_uid"],
                            data["draft_uid"], records, expected,
                            actor="standalone_ui", rationale=reason,
                            user_correction=user_correction)
                    elif action == "propose_ledger_policy":
                        for key in ("target_type", "target_uid", "draft_uid", "target_record_uid", "visibility", "epistemic_role"):
                            if not isinstance(data.get(key), str) or not data[key].strip():
                                raise ValueError(key + " is required")
                        if data["target_type"] not in ("freeform", "scene", "chapter"):
                            raise ValueError("target_type must be freeform, scene or chapter")
                        known_by = data.get("known_by", [])
                        if not isinstance(known_by, list) or not all(isinstance(x, str) and x.strip() for x in known_by):
                            raise ValueError("known_by must be an array of non-empty strings")
                        if not reason.strip():
                            raise ValueError("reason is required to propose a Ledger policy change")
                        result = adapter.create_ledger_policy_proposal(
                            branch_uid, data["target_type"], data["target_uid"],
                            data["draft_uid"], data["target_record_uid"],
                            data["visibility"], data["epistemic_role"],
                            expected, known_by=known_by, actor="standalone_ui",
                            rationale=reason, user_correction=user_correction)
                    elif action == "review":
                        if not isinstance(proposal_uid, str) or not proposal_uid.strip():
                            raise ValueError("proposal_uid is required")
                        decision = data.get("decision")
                        if decision not in ("approved", "rejected"):
                            raise ValueError("decision must be approved or rejected")
                        result = adapter.review_canon_proposal(
                            branch_uid, proposal_uid, decision, expected,
                            reason=reason, actor="standalone_ui")
                    elif action == "apply":
                        if not isinstance(proposal_uid, str) or not proposal_uid.strip():
                            raise ValueError("proposal_uid is required")
                        result = adapter.apply_canon_proposal(
                            branch_uid, proposal_uid, expected,
                            reason=reason, actor="standalone_ui",
                            user_correction=user_correction)
                    else:
                        raise ValueError("action must be extract, extract_records, propose_ledger_policy, review or apply")
                    self._send(200, {"ok": True, "result": result})
                elif self.path == "/api/canon-extract":
                    branch_uid = data.get("branch_uid")
                    target_type = data.get("target_type", "freeform")
                    target_uid = data.get("target_uid")
                    draft_uid = data.get("draft_uid")
                    prompt = data.get("prompt") or ""
                    extract_target_lang = data.get("target_lang")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    if not all(isinstance(x, str) and x.strip() for x in (target_uid, draft_uid)):
                        raise ValueError("target_uid and draft_uid are required")
                    if not isinstance(prompt, str) or len(prompt) > 20000:
                        raise ValueError("prompt must be text of at most 20000 characters")
                    if extract_target_lang is not None and (
                            not isinstance(extract_target_lang, str)
                            or len(extract_target_lang) > 16
                            or (extract_target_lang.strip()
                                and extract_target_lang.strip().lower()
                                not in CANON_EXTRACT_LANGS)):
                        raise ValueError("target_lang must be an ISO 639-1 code")
                    request_uid = data.get("request_uid") or ("nfcanon-" + uuid.uuid4().hex)
                    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
                        raise ValueError("request_uid must be 1-128 characters")
                    job = {
                        "request_uid": request_uid, "branch_uid": branch_uid,
                        "target_type": target_type, "target_uid": target_uid,
                        "draft_uid": draft_uid, "state": "queued", "phase": "queued",
                        "created_at": time.time(), "cancel_requested": False,
                        "cancel_event": threading.Event(), "result": None, "error": None,
                    }
                    with canon_extract_jobs_lock:
                        for old_uid in list(canon_extract_jobs):
                            if len(canon_extract_jobs) < MAX_CANON_EXTRACT_JOBS:
                                break
                            old_job = canon_extract_jobs[old_uid]
                            if old_job.get("state") in ("completed", "failed", "cancelled"):
                                canon_extract_jobs.pop(old_uid, None)
                        if request_uid in canon_extract_jobs:
                            raise ValueError("request_uid is already in use")
                        if len(canon_extract_jobs) >= MAX_CANON_EXTRACT_JOBS:
                            raise AgentRoleCapacityError("Canon Extract job history is full")
                        canon_extract_jobs[request_uid] = job

                    def run_canon_extract_job():
                        with canon_extract_jobs_lock:
                            current = canon_extract_jobs.get(request_uid)
                            if current is not None:
                                current["state"] = "running"
                                current["phase"] = "extracting"
                        try:
                            result = run_llm_canon_extract(
                                runtime, adapter, branch_uid, target_type,
                                target_uid, draft_uid, prompt=prompt,
                                cancel_event=job["cancel_event"],
                                target_lang=extract_target_lang)
                        except Exception as exc:
                            with canon_extract_jobs_lock:
                                current = canon_extract_jobs.get(request_uid)
                                if current is not None:
                                    current["state"] = ("cancelled" if job["cancel_event"].is_set()
                                                        else "failed")
                                    current["phase"] = current["state"]
                                    current["error"] = {"type": type(exc).__name__,
                                                        "message": str(exc)}
                            return
                        finally:
                            with canon_extract_jobs_lock:
                                canon_extract_threads.pop(request_uid, None)
                        with canon_extract_jobs_lock:
                            current = canon_extract_jobs.get(request_uid)
                            if current is None:
                                return
                            if job["cancel_event"].is_set():
                                current["state"] = "cancelled"
                                current["phase"] = "cancelled"
                                return
                            current["state"] = "completed"
                            current["phase"] = "completed"
                            current["result"] = result

                    worker = threading.Thread(target=run_canon_extract_job,
                                                name="NovelForgeCanon-" + request_uid[:24],
                                                daemon=True)
                    with canon_extract_jobs_lock:
                        canon_extract_threads[request_uid] = worker
                    worker.start()
                    self._send(202, {"ok": True, "request_uid": request_uid,
                                     "job": {"state": "queued", "phase": "queued"}})
                elif self.path == "/api/rewrite":
                    # Phase 7 slice 4: local inline rewrite as a background
                    # job (mirror of /api/canon-extract). Validation happens
                    # BEFORE any provider call; the job only returns a
                    # replacement — the client saves the spliced text as a
                    # new child Candidate via /api/drafts/manual.
                    fragment, instruction, dial = validate_rewrite_request(
                        data.get("fragment"), data.get("instruction"),
                        data.get("dial"))
                    request_uid = data.get("request_uid") or ("nfrewrite-" + uuid.uuid4().hex)
                    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
                        raise ValueError("request_uid must be 1-128 characters")
                    job = {
                        "request_uid": request_uid, "dial": dial,
                        "state": "queued", "phase": "queued",
                        "created_at": time.time(), "cancel_requested": False,
                        "cancel_event": threading.Event(), "result": None, "error": None,
                    }
                    with rewrite_jobs_lock:
                        for old_uid in list(rewrite_jobs):
                            if len(rewrite_jobs) < MAX_REWRITE_JOBS:
                                break
                            old_job = rewrite_jobs[old_uid]
                            if old_job.get("state") in ("completed", "failed", "cancelled"):
                                rewrite_jobs.pop(old_uid, None)
                        if request_uid in rewrite_jobs:
                            raise ValueError("request_uid is already in use")
                        if len(rewrite_jobs) >= MAX_REWRITE_JOBS:
                            raise AgentRoleCapacityError("Rewrite job history is full")
                        rewrite_jobs[request_uid] = job

                    def run_rewrite_job():
                        with rewrite_jobs_lock:
                            current = rewrite_jobs.get(request_uid)
                            if current is not None:
                                current["state"] = "running"
                                current["phase"] = "rewriting"
                        try:
                            result = run_inline_rewrite(
                                runtime, fragment, instruction=instruction,
                                dial=dial, cancel_event=job["cancel_event"])
                        except Exception as exc:
                            with rewrite_jobs_lock:
                                current = rewrite_jobs.get(request_uid)
                                if current is not None:
                                    current["state"] = ("cancelled" if job["cancel_event"].is_set()
                                                        else "failed")
                                    current["phase"] = current["state"]
                                    current["error"] = {"type": type(exc).__name__,
                                                        "message": str(exc)}
                            return
                        finally:
                            with rewrite_jobs_lock:
                                rewrite_threads.pop(request_uid, None)
                        with rewrite_jobs_lock:
                            current = rewrite_jobs.get(request_uid)
                            if current is None:
                                return
                            if job["cancel_event"].is_set():
                                current["state"] = "cancelled"
                                current["phase"] = "cancelled"
                                return
                            current["state"] = "completed"
                            current["phase"] = "completed"
                            current["result"] = result

                    worker = threading.Thread(target=run_rewrite_job,
                                                name="NovelForgeRewrite-" + request_uid[:24],
                                                daemon=True)
                    with rewrite_jobs_lock:
                        rewrite_threads[request_uid] = worker
                    worker.start()
                    self._send(202, {"ok": True, "request_uid": request_uid,
                                     "job": {"state": "queued", "phase": "queued"}})
                elif self.path == "/api/presets/undo":
                    branch_uid = data.get("branch_uid")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
                    project = hierarchy.get("project") or {}
                    metadata = project.get("metadata") if isinstance(project, dict) else {}
                    if isinstance(metadata, str):
                        metadata = json.loads(metadata or "{}")
                    if not isinstance(metadata, dict):
                        metadata = {}
                    journal = metadata.get("preset_change_journal")
                    journal = list(journal) if isinstance(journal, list) else []
                    latest = journal[-1] if journal and isinstance(journal[-1], dict) else None
                    if latest is None or latest.get("action") != "auto_switch":
                        raise ValueError("There is no automatic preset switch to undo")
                    expected_current = latest.get("new_uid")
                    current_config = {key: metadata.get(key) for key in
                                      ("preset_mode", "preset_uid", "preset_by_role", "preset_rules")}
                    current_hash = hashlib.sha256(json.dumps(
                        current_config, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")).encode("utf-8")).hexdigest()
                    if current_hash != latest.get("project_config_hash"):
                        raise ValueError("Project preset settings changed after this journal entry; refresh before undo")
                    previous_uid = latest.get("old_uid") or "builtin_default"
                    version = adapter.get_state_version(branch_uid)
                    restored_config = dict(current_config)
                    restored_config["preset_mode"] = "manual"
                    restored_config["preset_uid"] = previous_uid
                    restored_hash = hashlib.sha256(json.dumps(
                        restored_config, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")).encode("utf-8")).hexdigest()
                    undo_entry = {
                        "event_id": "preset-" + uuid.uuid4().hex,
                        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "old_uid": expected_current,
                        "new_uid": previous_uid,
                        "project_default_uid": str(metadata.get("preset_uid") or "")[:80],
                        "project_config_hash": restored_hash,
                        "reason": "Undo automatic preset switch",
                        "mode": "manual",
                        "scene_tags": list(latest.get("scene_tags") or [])[:20],
                        "action": "undo",
                    }
                    journal.append(undo_entry)
                    result = adapter.update_project_metadata(branch_uid, {
                        "preset_uid": previous_uid,
                        "preset_mode": "manual",
                        "preset_change_journal": journal[-100:],
                    }, version)
                    self._send(200, {"ok": True, "preset_uid": previous_uid,
                                     "preset_mode": "manual", "undo": undo_entry,
                                     "hierarchy": result,
                                     "state_version": adapter.get_state_version(branch_uid)})
                elif self.path == "/api/presets/dry-run":
                    store = _preset_store_for(self)
                    branch_uid = data.get("branch_uid")
                    prompt = data.get("prompt", "")
                    scene_tags = data.get("scene_tags", [])
                    role_id = data.get("role_id")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(prompt, str) or len(prompt) > 20000:
                        raise ValueError("prompt must be text of at most 20000 characters")
                    if (not isinstance(scene_tags, list) or len(scene_tags) > 20
                            or any(not isinstance(tag, str) or not tag.strip() for tag in scene_tags)):
                        raise ValueError("scene_tags must be an array of at most 20 non-empty strings")
                    if role_id is not None and (not isinstance(role_id, str) or len(role_id) > 80):
                        raise ValueError("role_id must be text of at most 80 characters")
                    auto_match_tags = data.get("auto_match_tags", False)
                    if not isinstance(auto_match_tags, bool):
                        raise ValueError("auto_match_tags must be a boolean")
                    payload = {"branch_uid": branch_uid, "prompt": prompt}
                    if data.get("preset_uid") is not None:
                        payload["preset_uid"] = data.get("preset_uid")
                    uid, reason, resolved, sampling = self._resolve_preset_for(
                        payload, role_id=role_id, scene_tags=scene_tags,
                        auto_match_tags=auto_match_tags)
                    if not uid or resolved is None:
                        raise PresetNotFoundError("Resolved preset is unavailable: " + str(uid))
                    order = PresetStore._extract_flat_order(resolved.get("prompt_order", []))
                    active = [item["identifier"] for item in order if item.get("enabled")]
                    inactive = [item["identifier"] for item in order if not item.get("enabled")]
                    metadata = (adapter.get_writing_hierarchy(branch_uid) or {}).get("project", {}).get("metadata", {})
                    if isinstance(metadata, str):
                        metadata = json.loads(metadata or "{}")
                    self._send(200, {"ok": True, "dry_run": {
                        "preset_uid": uid, "reason": reason,
                        "mode": (metadata or {}).get("preset_mode", "semi_auto") if isinstance(metadata, dict) else "semi_auto",
                        "scene_tags": scene_tags, "active_modules": active,
                        "inactive_modules": inactive, "sampling": sampling or {},
                        "estimated_tokens": store.render_system_preview(resolved).get("estimated_tokens")
                            if hasattr(store, "render_system_preview") else None,
                        "journal_entries": len((metadata or {}).get("preset_change_journal", []))
                            if isinstance(metadata, dict) else 0,
                        "mutated_project": False, "generation_started": False,
                    }})
                elif self.path == "/api/project/metadata":
                    branch_uid = data.get("branch_uid")
                    expected = data.get("expected_version")
                    fields = data.get("fields")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    if not isinstance(fields, dict) or not fields:
                        raise ValueError("fields must be a non-empty object")
                    _allowed = ("output_lang", "author_voice_sample",
                                "canon_extract_after_accept", "canon_extract_ask_on_accept",
                                "pinned_facts", "world_info", "preset_uid",
                                "preset_by_role", "preset_mode", "preset_rules",
                                "narrative_style", "narrative_style_by_branch",
                                "module_style", "module_preferences",
                                "continuity_filter_by_branch",
                                "agent_report_retention_days", "agent_report_retention_max",
                                "reveal_rules_by_branch")
                    if set(fields) - set(_allowed):
                        raise ValueError("fields contains unsupported keys")
                    for key in _allowed:
                        if key not in fields:
                            continue
                        value = fields[key]
                        if key in ("canon_extract_after_accept", "canon_extract_ask_on_accept"):
                            if not isinstance(value, bool):
                                raise ValueError(key + " must be a boolean")
                        elif key == "pinned_facts":
                            if value is not None and (
                                    not isinstance(value, list)
                                    or len(value) > 1000
                                    or any(not isinstance(x, str) or not x.strip()
                                           for x in value)):
                                raise ValueError(
                                    "pinned_facts must be a list of non-empty strings")
                        elif key == "preset_uid":
                            if value is not None and (not isinstance(value, str) or len(value) > 80):
                                raise ValueError("preset_uid must be text of at most 80 characters")
                        elif key == "preset_by_role":
                            if value is not None and (
                                    not isinstance(value, dict)
                                    or len(value) > 32
                                    or any(not isinstance(k, str) or not k.strip()
                                           or not isinstance(v, str) or len(v) > 80
                                           for k, v in value.items())):
                                raise ValueError(
                                    "preset_by_role must map role ids to preset uids")
                        elif key == "preset_mode":
                            if value not in ("manual", "semi_auto", "auto"):
                                raise ValueError("preset_mode must be manual, semi_auto or auto")
                        elif key == "preset_rules":
                            if value is not None and (
                                    not isinstance(value, dict) or len(value) > 100
                                    or any(not isinstance(k, str) or not k.strip()
                                           or not isinstance(v, (str, dict))
                                           or (isinstance(v, str) and len(v) > 80)
                                           or (isinstance(v, dict) and (
                                               set(v) - {"preset_uid", "enabled_overrides", "match_any"}
                                               or (v.get("preset_uid") is not None and
                                                   (not isinstance(v.get("preset_uid"), str)
                                                    or len(v.get("preset_uid", "")) > 80))
                                               or not isinstance(v.get("enabled_overrides", {}), dict)
                                               or not (v.get("preset_uid") or v.get("enabled_overrides") or v.get("match_any"))
                                               or len(v.get("enabled_overrides", {})) > 120
                                               or not isinstance(v.get("match_any", []), list)
                                               or len(v.get("match_any", [])) > 20
                                               or any(not isinstance(term, str) or not term.strip() or len(term) > 120
                                                      for term in v.get("match_any", []))
                                               or any(not isinstance(mid, str) or not isinstance(flag, bool)
                                                      for mid, flag in v.get("enabled_overrides", {}).items())))
                                           for k, v in value.items())):
                                raise ValueError("preset_rules must map scene tags to preset uids or safe module override rules")
                        elif key == "world_info":
                            if value is not None:
                                fields[key] = normalize_world_info(value)
                        elif key == "narrative_style":
                            if value is not None and not isinstance(value, dict):
                                raise ValueError(key + " must be an object or null")
                            if isinstance(value, dict):
                                allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                                if set(value) - allowed_ns:
                                    raise ValueError(key + " contains unsupported keys")
                                # Authoritative value validation (same as /api/generate).
                                compose_narrative_guidance(**value)
                        elif key == "narrative_style_by_branch":
                            if value is not None and not isinstance(value, dict):
                                raise ValueError(key + " must be an object or null")
                            if isinstance(value, dict):
                                if len(value) > 200:
                                    raise ValueError(key + " has too many entries")
                                for bk, bv in value.items():
                                    if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                        raise ValueError(key + " keys must be branch ids")
                                    if bv is not None and not isinstance(bv, dict):
                                        raise ValueError(key + " values must be objects or null")
                                    if isinstance(bv, dict):
                                        allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                                        if set(bv) - allowed_ns:
                                            raise ValueError(key + " entry contains unsupported keys")
                                        compose_narrative_guidance(**bv)
                        elif key in ("agent_report_retention_days", "agent_report_retention_max"):
                            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                                raise ValueError(key + " must be an integer or null")
                            if isinstance(value, int):
                                upper = 3650 if key.endswith("_days") else 10000
                                if value < 0 or value > upper:
                                    raise ValueError(key + " is out of range")
                        elif key == "continuity_filter_by_branch":
                            if value is not None and not isinstance(value, dict):
                                raise ValueError(key + " must be an object or null")
                            if isinstance(value, dict):
                                if len(value) > 200:
                                    raise ValueError(key + " has too many entries")
                                for bk, bv in value.items():
                                    if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                        raise ValueError(key + " keys must be branch ids")
                                    if bv is not None and not isinstance(bv, dict):
                                        raise ValueError(key + " values must be objects or null")
                                    if isinstance(bv, dict):
                                        allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
                                        if set(bv) - allowed_cf:
                                            raise ValueError(key + " entry contains unsupported keys")
                                        for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                                            lv = bv.get(list_key)
                                            if lv is not None and (not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv)):
                                                raise ValueError(key + " entry." + list_key + " must be a list of strings")
                                        es = bv.get("enabled_sections")
                                        if es is not None and (not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es)):
                                            raise ValueError(key + " entry.enabled_sections has invalid values")
                        elif key == "module_style":
                            if value is not None and (not isinstance(value, str) or value not in STYLE_POLICIES):
                                raise ValueError("module_style must be a known module style or null")
                        elif key == "module_preferences":
                            if value is not None and not isinstance(value, dict):
                                raise ValueError("module_preferences must be an object or null")
                            if isinstance(value, dict):
                                if set(value) - set(MODULE_IDS):
                                    raise ValueError("module_preferences contains unknown module ids")
                                if any(type(v) is not bool for v in value.values()):
                                    raise ValueError("module_preferences values must be booleans")
                        elif key == "reveal_rules_by_branch":
                            if value is not None and not isinstance(value, dict):
                                raise ValueError(key + " must be an object or null")
                            if isinstance(value, dict):
                                if len(value) > 200:
                                    raise ValueError(key + " has too many branches")
                                from novelforge_adapter.reveal_conditions import validate_reveal_rule, RevealConditionValidationError
                                for bk, bv in value.items():
                                    if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                        raise ValueError(key + " keys must be branch ids")
                                    if bv is None:
                                        continue
                                    if not isinstance(bv, dict):
                                        raise ValueError(key + " values must be objects or null")
                                    if len(bv) > 1000:
                                        raise ValueError(key + " has too many rules for one branch")
                                    for rid, rule in bv.items():
                                        if not isinstance(rid, str) or not rid.strip() or len(rid) > 200:
                                            raise ValueError(key + " record ids must be non-empty strings")
                                        if rule is None:
                                            continue
                                        try:
                                            validate_reveal_rule(rule)
                                        except RevealConditionValidationError as exc:
                                            raise ValueError(f"{key} rule for {rid} is invalid: {exc}") from exc
                        elif value is not None and (not isinstance(value, str) or len(value) > 20000):
                            raise ValueError(key + " must be text of at most 20000 characters")
                    result = adapter.update_project_metadata(branch_uid, fields, expected)
                    self._send(200, {"ok": True, "hierarchy": result,
                                     "state_version": adapter.get_state_version(branch_uid)})
                elif self.path == "/api/hierarchy":
                    branch_uid = data.get("branch_uid")
                    object_type = data.get("object_type")
                    title = data.get("title")
                    if not all(isinstance(x, str) and x.strip() for x in (branch_uid, object_type, title)):
                        raise ValueError("branch_uid, object_type and title are required")
                    result = adapter.create_writing_object(branch_uid, object_type, title,
                        parent_uid=data.get("parent_uid") or None)
                    self._send(201, {"ok": True, "object": result})
                elif self.path == "/api/quick-ideas":
                    branch_uid = data.get("branch_uid")
                    action = data.get("action", "capture")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    expected = data.get("expected_version")
                    if expected is not None and (isinstance(expected, bool) or not isinstance(expected, int)):
                        raise ValueError("expected_version must be an integer")
                    if action == "capture":
                        result = adapter.capture_quick_idea(
                            branch_uid, data.get("title"), data.get("content"),
                            category=data.get("category", "general"),
                            target_type=data.get("target_type"), target_uid=data.get("target_uid"),
                            expected_version=expected)
                        self._send(201, {"ok": True, "idea": result})
                    elif action == "promote":
                        draft_uid, scene_uid = data.get("draft_uid"), data.get("scene_uid")
                        if not isinstance(draft_uid, str) or not draft_uid.strip():
                            raise ValueError("draft_uid is required")
                        if not isinstance(scene_uid, str) or not scene_uid.strip():
                            raise ValueError("scene_uid is required")
                        if isinstance(expected, bool) or not isinstance(expected, int):
                            raise ValueError("expected_version is required")
                        result = adapter.promote_quick_idea_to_scene_note(
                            branch_uid, draft_uid, scene_uid, expected)
                        self._send(200, {"ok": True, "result": result})
                    elif action in ("archive", "restore"):
                        draft_uid = data.get("draft_uid")
                        if not isinstance(draft_uid, str) or not draft_uid.strip():
                            raise ValueError("draft_uid is required")
                        if isinstance(expected, bool) or not isinstance(expected, int):
                            raise ValueError("expected_version is required")
                        method = adapter.archive_quick_idea if action == "archive" else adapter.restore_quick_idea
                        result = method(branch_uid, draft_uid, expected,
                                        reason=data.get("reason") or ("Quick Idea Inbox " + action),
                                        actor="standalone_ui")
                        self._send(200, {"ok": True, "result": result})
                    else:
                        raise ValueError("action must be capture, promote, archive or restore")
                elif self.path == "/api/documents":
                    branch_uid = data.get("branch_uid")
                    title = data.get("title") or ""
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(title, str):
                        raise ValueError("title must be text")
                    result = adapter.create_freeform_document(
                        branch_uid, title=title, actor="standalone_ui")
                    self._send(201, {"ok": True, "document": result})
                elif self.path == "/api/character-arc":
                    branch_uid = data.get("branch_uid")
                    character_uid = data.get("character_uid")
                    expected = data.get("expected_version")
                    arc = data.get("character_arc")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(character_uid, str) or not character_uid.strip():
                        raise ValueError("character_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    result = adapter.save_character_arc(branch_uid, character_uid, arc, expected)
                    self._send(200, {"ok": True, "character_arc": result})
                elif self.path == "/api/writing/save":
                    branch_uid = data.get("branch_uid")
                    target_type = data.get("target_type")
                    target_uid = data.get("target_uid")
                    expected = data.get("expected_version")
                    action = data.get("action")
                    if not all(isinstance(x, str) and x for x in (branch_uid, target_type, target_uid, action)):
                        raise ValueError("branch_uid, target_type, target_uid and action are required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    if action == "outline":
                        result = adapter.save_writing_outline(branch_uid, target_type, target_uid,
                            data.get("outline_text", ""), expected)
                    elif action == "metadata":
                        result = adapter.update_writing_metadata(branch_uid, target_type, target_uid,
                            data.get("fields", {}), expected)
                    elif action == "narrative_style":
                        ns = data.get("narrative_style")
                        if ns is not None and not isinstance(ns, dict):
                            raise ValueError("narrative_style must be an object or null")
                        if isinstance(ns, dict):
                            allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                            if set(ns) - allowed_ns:
                                raise ValueError("narrative_style contains unsupported keys")
                            # Authoritative value validation (same as /api/generate).
                            compose_narrative_guidance(**ns)
                        result = adapter.update_writing_narrative_style(branch_uid, target_type, target_uid, ns, expected)
                    elif action == "target_count" and target_type in ("chapter", "scene"):
                        target_counts = data.get("target_counts")
                        if not isinstance(target_counts, dict):
                            raise ValueError("target_counts must be an object")
                        result = adapter.save_writing_target_count(branch_uid, target_type, target_uid,
                            target_counts, expected)
                    elif action == "continuity_filter":
                        cf = data.get("continuity_filter")
                        if cf is not None and not isinstance(cf, dict):
                            raise ValueError("continuity_filter must be an object or null")
                        if isinstance(cf, dict):
                            allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
                            if set(cf) - allowed_cf:
                                raise ValueError("continuity_filter contains unsupported keys")
                            for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                                lv = cf.get(list_key)
                                if lv is not None and (not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv)):
                                    raise ValueError("continuity_filter." + list_key + " must be a list of strings")
                            es = cf.get("enabled_sections")
                            if es is not None and (not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es)):
                                raise ValueError("continuity_filter.enabled_sections has invalid values")
                        result = adapter.update_writing_continuity_filter(branch_uid, target_type, target_uid, cf, expected)
                    elif action == "continuity" and target_type == "scene":
                        result = adapter.save_continuity_metadata(branch_uid, target_uid,
                            data.get("continuity", {}), expected)
                    elif action == "note" and target_type == "scene":
                        note_type, content = data.get("note_type", "general"), data.get("content", "")
                        if not isinstance(note_type, str):
                            raise ValueError("note_type must be text")
                        if not isinstance(content, str) or not content.strip():
                            raise ValueError("content is required")
                        result = adapter.add_scene_note(branch_uid, target_uid, note_type,
                            content, expected)
                    elif action == "beat" and target_type == "scene":
                        beat_type, content = data.get("beat_type", "custom"), data.get("content", "")
                        is_optional = data.get("is_optional", True)
                        if not isinstance(beat_type, str):
                            raise ValueError("beat_type must be text")
                        if not isinstance(content, str) or not content.strip():
                            raise ValueError("content is required")
                        if not isinstance(is_optional, bool):
                            raise ValueError("is_optional must be a boolean")
                        result = adapter.add_scene_beat(branch_uid, target_uid, beat_type,
                            content, expected, is_optional)
                    elif action == "scene_structure" and target_type == "scene":
                        result = adapter.save_scene_structure(
                            branch_uid, target_uid, data.get("scene_structure"), expected)
                    elif action == "author_note" and target_type in ("scene", "chapter"):
                        note = data.get("author_note")
                        if note is not None:
                            if not isinstance(note, dict):
                                raise ValueError("author_note must be an object or null")
                            if set(note) - {"text", "depth", "role"}:
                                raise ValueError("author_note contains unsupported keys")
                            text = note.get("text")
                            if not isinstance(text, str) or not text.strip():
                                raise ValueError("author_note.text must not be empty")
                            if len(text) > 4000:
                                raise ValueError("author_note.text exceeds 4000 characters")
                            depth = note.get("depth", 4)
                            if (isinstance(depth, bool) or not isinstance(depth, int)
                                    or not 0 <= depth <= 4):
                                raise ValueError(
                                    "author_note.depth must be an integer from 0 to 4")
                            role = note.get("role", "system")
                            if role not in ("system", "user"):
                                raise ValueError("author_note.role must be system or user")
                        result = adapter.save_author_note(branch_uid, target_type,
                                                          target_uid, note, expected)
                    elif action == "summary" and target_type in ("scene", "chapter"):
                        summary = data.get("summary")
                        reason = data.get("reason", "")
                        if not isinstance(reason, str) or not reason.strip():
                            raise ValueError("summary save requires a reason")
                        if summary is not None:
                            if not isinstance(summary, dict):
                                raise ValueError("summary must be an object or null")
                            if set(summary) - {"text", "draft_uid", "role"}:
                                raise ValueError("summary contains unsupported keys")
                            text = summary.get("text")
                            if not isinstance(text, str) or not text.strip():
                                raise ValueError("summary.text must not be empty")
                            if len(text) > 12000:
                                raise ValueError("summary.text exceeds 12000 characters")
                            draft_uid = summary.get("draft_uid")
                            if not isinstance(draft_uid, str) or not draft_uid.strip():
                                raise ValueError("summary.draft_uid is required")
                            role = summary.get("role", "planner")
                            if role not in ("planner", "line_editor"):
                                raise ValueError("summary.role must be planner or line_editor")
                        result = adapter.save_summary(branch_uid, target_type,
                                                      target_uid, summary, expected,
                                                      reason=reason)
                    elif action in ("archive_scene", "restore_scene") and target_type == "scene":
                        if type(expected) is not int or expected < 0:
                            raise ValueError("expected_version must be a non-negative integer")
                        result = adapter.set_scene_archived(
                            branch_uid, target_uid, action == "archive_scene", expected)
                    elif action in ("split_scene", "merge_scene") and target_type == "scene":
                        # Phase 7 slice 5: Split/Merge Scene — atomic accepted-text
                        # surgery with optimistic locking + audit reason, through
                        # the existing write route. Validation BEFORE adapter.
                        reason = data.get("reason", "")
                        if not isinstance(reason, str) or not reason.strip():
                            raise ValueError(action + " requires a reason")
                        if len(reason) > 1000:
                            raise ValueError("reason exceeds 1000 characters")
                        if action == "split_scene":
                            offset = data.get("split_offset")
                            if isinstance(offset, bool) or not isinstance(offset, int) or offset < 1:
                                raise ValueError("split_offset must be a positive integer")
                            title = data.get("title")
                            if title is not None and (not isinstance(title, str)
                                                      or not title.strip()
                                                      or len(title) > 200):
                                raise ValueError("title must be text of 1-200 characters")
                            result = adapter.split_scene_at(
                                branch_uid, target_uid, offset, expected,
                                reason=reason, actor="standalone_ui", title=title)
                        else:
                            result = adapter.merge_scene_with_previous(
                                branch_uid, target_uid, expected,
                                reason=reason, actor="standalone_ui")
                    elif action == "move" and target_type in ("chapter", "scene"):
                        # Phase 8 slice 8.1: Nested Tree DnD — structural move of
                        # a chapter/scene. Validation BEFORE adapter; the server
                        # re-checks parentage/story, expected_version (409) and
                        # audit reason inside the adapter transaction.
                        reason = data.get("reason", "")
                        if not isinstance(reason, str) or not reason.strip():
                            raise ValueError("move requires a reason")
                        if len(reason) > 1000:
                            raise ValueError("reason exceeds 1000 characters")
                        new_parent_type = "book" if target_type == "chapter" else "chapter"
                        new_parent_uid = data.get("new_parent_uid")
                        if not isinstance(new_parent_uid, str) or not new_parent_uid.strip():
                            raise ValueError("new_parent_uid is required")
                        new_index = data.get("new_index", 0)
                        if isinstance(new_index, bool) or not isinstance(new_index, int) or new_index < 0:
                            raise ValueError("new_index must be a non-negative integer")
                        result = adapter.move_writing_object(
                            branch_uid, target_type, target_uid,
                            new_parent_type, new_parent_uid, new_index, expected,
                            reason=reason, actor="standalone_ui")
                    elif action in ("archive_note", "archive_beat") and target_type == "scene":
                        item_uid = data.get("item_uid", "")
                        if not isinstance(item_uid, str) or not item_uid.strip():
                            raise ValueError("item_uid is required")
                        result = adapter.archive_scene_item(branch_uid, target_uid,
                            "note" if action == "archive_note" else "beat", item_uid, expected)
                    else:
                        raise ValueError("unsupported writing save action")
                    self._send(200, {"ok": True, "result": result, "state_version": adapter.get_state_version(branch_uid)})

                elif self.path == "/api/export":
                    # Phase 6 Compile/Export: read-only compile of one branch.
                    # preview -> JSON (markdown for md/txt downloads of the same
                    # options is rendered client-side-free: the same payload
                    # returns rendered bytes for download and markdown text for
                    # preview). Validation happens BEFORE any adapter access.
                    branch_uid = data.get("branch_uid")
                    preset_key = None
                    preset = {}
                    if data.get("preset") is not None:
                        preset_key, preset = resolve_export_preset(data.get("preset"))
                    export_format = data.get("format") or preset.get("format") or "md"
                    mode = data.get("mode") or preset.get("mode") or "accepted"
                    action = data.get("action") or "download"
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if export_format not in EXPORT_FORMATS:
                        raise ValueError("format must be one of: "
                                         + ", ".join(EXPORT_FORMATS))
                    if mode not in ("accepted", "latest", "freeform"):
                        raise ValueError("mode must be accepted, latest or freeform")
                    if action not in ("preview", "download"):
                        raise ValueError("action must be preview or download")
                    chapter_uid = data.get("chapter_uid") or None
                    document_uid = data.get("document_uid") or None
                    for name, value in (("chapter_uid", chapter_uid),
                                        ("document_uid", document_uid)):
                        if value is not None and (not isinstance(value, str)
                                                  or not value.strip()):
                            raise ValueError(name + " must be a non-empty string or null")
                    if chapter_uid and document_uid:
                        raise ValueError("chapter_uid and document_uid cannot be combined")
                    if document_uid and mode != "freeform":
                        raise ValueError("document_uid requires freeform mode")
                    if chapter_uid and mode == "freeform":
                        raise ValueError("chapter_uid requires a manuscript mode")
                    bool_fields = {}
                    for name, default in (("include_titles", True),
                                          ("mark_missing", False),
                                          ("expand_mentions", False),
                                          ("include_provenance", False)):
                        raw = data.get(name)
                        fallback = preset.get(name) if name != "include_provenance" \
                            else preset.get("include_provenance")
                        value = raw if raw is not None else (
                            fallback if fallback is not None else default)
                        if not isinstance(value, bool):
                            raise ValueError(name + " must be a boolean")
                        bool_fields[name] = value
                    separator = data.get("scene_separator")
                    if separator is None:
                        separator = preset.get("scene_separator", "\n\n***\n\n")
                    if not isinstance(separator, str) or len(separator) > 64:
                        raise ValueError(
                            "scene_separator must be text of at most 64 characters")
                    pov_char = data.get("pov_char")
                    if not isinstance(pov_char, str) or not pov_char.strip():
                        raise ValueError("pov_char is required for narrative export")
                    model = adapter.compile_branch(
                        branch_uid, mode=mode, chapter_uid=chapter_uid,
                        document_uid=document_uid,
                        include_titles=bool_fields["include_titles"],
                        mark_missing=bool_fields["mark_missing"],
                        expand_mentions=bool_fields["expand_mentions"],
                        scene_separator=separator, audience="narrative",
                        pov_char=pov_char)
                    payload, filename, content_type, meta = render_export(
                        model, export_format,
                        include_provenance=bool_fields["include_provenance"])
                    meta["preset"] = preset_key
                    meta["action"] = action
                    if action == "preview":
                        preview = {}
                        if bool_fields["include_provenance"] \
                                and export_format != "epub":
                            # ZIP package: preview the manuscript markdown
                            # (the rendered bytes are binary, not text).
                            preview["markdown"] = build_markdown(model)
                        elif export_format in ("md", "txt"):
                            preview["text"] = payload.decode("utf-8")
                        else:
                            preview["markdown"] = build_markdown(model)
                        self._send(200, {"ok": True, "export": meta,
                                         "preview": preview,
                                         "model": model})
                    else:
                        ascii_name = filename.encode("ascii", "replace").decode("ascii")
                        disposition = ("attachment; filename=\"" + ascii_name
                                       + "\"; filename*=UTF-8''"
                                       + quote(filename))
                        self._send(200, payload, content_type,
                                   headers={"Content-Disposition": disposition,
                                            "X-Export-Format": export_format})
                elif self.path == "/api/presets/png":
                    # Phase 6 slice 8: preset PNG cards (transport only).
                    # export -> PNG download of a stored USER preset;
                    # preview -> structure-only JSON (no prompt content);
                    # import -> new user preset via PresetStore (the .json
                    # file stays the source of truth). Baselines are never
                    # exported or written.
                    import base64 as _b64
                    action = data.get("action")
                    if action not in ("export", "preview", "import"):
                        raise ValueError("action must be export, preview or import")
                    store = _preset_store_for(self)

                    def _decode_png():
                        encoded = data.get("png_base64")
                        if not isinstance(encoded, str) or not encoded.strip():
                            raise ValueError("png_base64 is required")
                        try:
                            raw_png = _b64.b64decode(encoded, validate=True)
                        except Exception as exc:
                            raise ValueError("png_base64 is not valid base64") from exc
                        if len(raw_png) > 2 * 1024 * 1024:
                            raise ValueError("PNG card exceeds 2 MB limit")
                        return raw_png

                    if action == "export":
                        uid = data.get("uid")
                        if not isinstance(uid, str) or not uid.strip():
                            raise ValueError("uid is required")
                        if not UID_RE.match(uid.strip()):
                            raise ValueError("invalid uid")
                        png_bytes = export_preset_png(store, uid)
                        filename = "novelforge-%s.png" % uid.strip()
                        ascii_name = filename.encode("ascii", "replace").decode("ascii")
                        disposition = ("attachment; filename=\"" + ascii_name
                                       + "\"; filename*=UTF-8''" + quote(filename))
                        self._send(200, png_bytes, "image/png",
                                   headers={"Content-Disposition": disposition,
                                            "X-Preset-Uid": uid.strip()})
                    elif action == "preview":
                        self._send(200, {"ok": True,
                                         "preview": preview_preset_png(_decode_png())})
                    else:
                        name_override = data.get("name")
                        if name_override is not None and not isinstance(name_override, str):
                            raise ValueError("name must be text")
                        fmt = data.get("storage_format")
                        if fmt is not None and fmt not in ("delta", "full"):
                            raise ValueError("storage_format must be delta or full")
                        result = import_preset_png(store, _decode_png(),
                                                   name_override=name_override,
                                                   storage_format=fmt)
                        self._send(200, {"ok": True, "result": result})
                elif self.path == "/api/narrative-style/preview":
                    settings = data.get("settings")
                    if settings is not None and not isinstance(settings, dict):
                        raise ValueError("settings must be an object or null")
                    mode = data.get("mode")
                    if mode is not None and (not isinstance(mode, str) or not mode.strip()):
                        raise ValueError("mode must be text")
                    pov_char = data.get("pov_char")
                    if pov_char is not None and not isinstance(pov_char, str):
                        raise ValueError("pov_char must be text")
                    result = inspect_narrative_style(settings or {}, generation_mode=mode, pov_char=pov_char)
                    self._send(200, {"ok": True, "preview": result})
                elif self.path == "/api/continuity/lint":
                    branch_uid = data.get("branch_uid")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    scope = data.get("scope", "scene")
                    if not isinstance(scope, str) or scope.strip() not in ("scene", "branch"):
                        raise ValueError("scope must be 'scene' or 'branch'")
                    scope = scope.strip()
                    pov_char = data.get("pov_char")
                    if pov_char is not None and not isinstance(pov_char, str):
                        raise ValueError("pov_char must be text")
                    expected_version = data.get("expected_version")
                    if expected_version is not None and (isinstance(expected_version, bool) or not isinstance(expected_version, int)):
                        raise ValueError("expected_version must be an integer")
                    if scope == "branch":
                        result = lint_branch_ledger(
                            adapter,
                            branch_uid.strip(),
                            author_access=True,
                            expected_version=expected_version,
                            pov_char=pov_char,
                        )
                    else:
                        scene_uid = data.get("scene_uid")
                        if not isinstance(scene_uid, str) or not scene_uid.strip():
                            raise ValueError("scene_uid is required")
                        result = lint_author_declared_continuity(
                            adapter,
                            branch_uid.strip(),
                            scene_uid.strip(),
                            author_access=True,
                            expected_version=expected_version,
                            pov_char=pov_char,
                        )
                    self._send(200, result)
                elif self.path == "/api/retrieval/preview":
                    branch_uid = data.get("branch_uid")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    query = data.get("query") or data.get("q") or ""
                    if not isinstance(query, str):
                        raise ValueError("query must be text")
                    mode = data.get("mode", "auto")
                    if not isinstance(mode, str):
                        raise ValueError("mode must be text")
                    pov_char = data.get("pov_char")
                    if pov_char is not None and not isinstance(pov_char, str):
                        raise ValueError("pov_char must be text")
                    participants = data.get("participants")
                    if participants is not None and (not isinstance(participants, list) or any(not isinstance(x, str) for x in participants)):
                        raise ValueError("participants must be a list of strings")
                    limit = data.get("limit", 10)
                    if isinstance(limit, bool) or not isinstance(limit, int):
                        raise ValueError("limit must be an integer")
                    budget_tokens = data.get("budget_tokens")
                    if budget_tokens is not None and (isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int)):
                        raise ValueError("budget_tokens must be an integer")
                    strict_pov = data.get("strict_pov", True)
                    if not isinstance(strict_pov, bool):
                        raise ValueError("strict_pov must be a boolean")
                    result = preview_retrieval(
                        adapter, branch_uid=branch_uid.strip(), query=query, mode=mode,
                        pov_char=pov_char, participants=participants,
                        limit=limit, budget_tokens=budget_tokens, strict_pov=strict_pov)
                    self._send(200, {"ok": True, "preview": result})
                elif self.path == "/api/search/fts-repair":
                    branch_uid = data.get("branch_uid")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    expected = data.get("expected_version")
                    if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    reason = data.get("reason")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required")
                    result = adapter.repair_fts_index(branch_uid.strip(), expected, reason)
                    self._send(200, {"ok": True, "repair": result})
                elif self.path == "/api/module-policy/preview":
                    style = data.get("style")
                    preferences = data.get("preferences")
                    if not isinstance(style, str) or not style.strip():
                        raise ValueError("style is required")
                    if preferences is not None and not isinstance(preferences, dict):
                        raise ValueError("preferences must be an object or null")
                    result = preview_module_policy(style=style.strip(), preferences=preferences or {})
                    self._send(200, {"ok": True, "preview": result})
                elif self.path == "/api/module-policy/context-preview":
                    branch_uid = data.get("branch_uid")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    style = data.get("style")
                    preferences = data.get("preferences")
                    generation_mode = data.get("mode")
                    pov_char = data.get("pov_char")
                    participants = data.get("participants")
                    max_seq = data.get("max_seq")
                    budget_tokens = data.get("budget_tokens")
                    scene_uid = data.get("scene_uid")
                    if not isinstance(style, str) or not style.strip():
                        raise ValueError("style is required")
                    if preferences is not None and not isinstance(preferences, dict):
                        raise ValueError("preferences must be an object or null")
                    if generation_mode is not None and not isinstance(generation_mode, str):
                        raise ValueError("mode must be text")
                    if pov_char is not None and not isinstance(pov_char, str):
                        raise ValueError("pov_char must be text")
                    if participants is not None and (not isinstance(participants, list) or any(not isinstance(x, str) for x in participants)):
                        raise ValueError("participants must be a list of strings")
                    if max_seq is not None and (isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0):
                        raise ValueError("max_seq must be a non-negative integer")
                    if budget_tokens is not None and (isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int)):
                        raise ValueError("budget_tokens must be an integer")
                    if scene_uid is not None and not isinstance(scene_uid, str):
                        raise ValueError("scene_uid must be text")
                    result = preview_module_context(
                        adapter,
                        branch_uid=branch_uid.strip(),
                        style=style.strip(),
                        preferences=preferences or {},
                        generation_mode=generation_mode,
                        pov_char=pov_char,
                        participants=participants,
                        max_seq=max_seq,
                        budget_tokens=budget_tokens,
                        scene_uid=scene_uid,
                    )
                    self._send(200, {"ok": True, "preview": result})
                elif self.path in ("/api/narrative-style-presets/list", "/api/narrative-style-presets/save",
                                   "/api/narrative-style-presets/delete", "/api/narrative-style-presets/export",
                                   "/api/narrative-style-presets/import"):
                    store = _narrative_style_preset_store_for(self)
                    if self.path == "/api/narrative-style-presets/list":
                        self._send(200, {"ok": True, "presets": store.list_presets()})
                    elif self.path == "/api/narrative-style-presets/save":
                        name = data.get("name")
                        settings = data.get("settings")
                        uid = data.get("uid")
                        base_revision = data.get("base_revision")
                        result = store.save_preset(uid=uid, name=name, settings=settings, base_revision=base_revision)
                        self._send(200, {"ok": True, "preset": result})
                    elif self.path == "/api/narrative-style-presets/delete":
                        uid = data.get("uid")
                        result = store.delete_preset(uid)
                        self._send(200, {"ok": True, **result})
                    elif self.path == "/api/narrative-style-presets/export":
                        uid = data.get("uid")
                        result = store.export_preset(uid)
                        self._send(200, {"ok": True, "export": result})
                    elif self.path == "/api/narrative-style-presets/import":
                        payload = data.get("payload")
                        overwrite = bool(data.get("overwrite", False))
                        if not isinstance(payload, dict):
                            raise ValueError("payload must be an object")
                        result = store.import_preset(payload, overwrite=overwrite)
                        self._send(200, {"ok": True, "preset": result})
                elif self.path in ("/api/presets/save", "/api/presets/delete",
                                   "/api/presets/mix", "/api/presets/preview",
                                   "/api/presets/import"):
                    # §6.2 prompt presets CRUD. Validation happens BEFORE any
                    # filesystem write; builtin uids are read-only (403 via
                    # PresetReadOnlyError); unknown uids surface as explicit 404.
                    store = _preset_store_for(self)
                    if self.path == "/api/presets/save":
                        name = data.get("name")
                        preset_data = data.get("preset")
                        uid = data.get("uid")
                        fmt = data.get("storage_format") or "delta"
                        if not isinstance(name, str) or not name.strip():
                            raise ValueError("name is required")
                        if not isinstance(preset_data, dict):
                            raise ValueError("preset must be an object")
                        if uid is not None and not isinstance(uid, str):
                            raise ValueError("uid must be text")
                        if fmt not in ("delta", "full"):
                            raise ValueError("storage_format must be delta or full")
                        result = store.save_user_preset(
                            name=name, preset_data=preset_data,
                            uid=(uid.strip() or None) if isinstance(uid, str) else None,
                            storage_format=fmt)
                        self._send(201, {"ok": True, "result": result})
                    elif self.path == "/api/presets/delete":
                        uid = data.get("uid")
                        if not isinstance(uid, str) or not uid.strip():
                            raise ValueError("uid is required")
                        try:
                            store.delete_user_preset(uid.strip())
                        except PresetNotFoundError as exc:
                            self._send(404, {"ok": False, "error": {"type": "PresetNotFoundError",
                                                                     "message": str(exc)}})
                            return
                        self._send(200, {"ok": True, "deleted": uid.strip()})
                    elif self.path == "/api/presets/preview":
                        preset_data = data.get("preset")
                        uid = data.get("uid")
                        if isinstance(preset_data, dict):
                            preview = store.render_system_preview(preset_data)
                        elif isinstance(uid, str) and uid.strip():
                            try:
                                resolved = store.get_resolved_preset(uid.strip())
                            except PresetNotFoundError as exc:
                                self._send(404, {"ok": False, "error": {"type": "PresetNotFoundError",
                                                                         "message": str(exc)}})
                                return
                            preview = store.render_system_preview(resolved)
                        else:
                            raise ValueError("preset object or uid is required")
                        self._send(200, {"ok": True, "preview": preview})
                    elif self.path == "/api/presets/import":
                        raw = data.get("preset")
                        if raw is None:
                            raise ValueError("preset is required")
                        if isinstance(raw, str):
                            raw_bytes = raw.encode("utf-8")
                        elif isinstance(raw, dict):
                            raw_bytes = json.dumps(raw, ensure_ascii=False).encode("utf-8")
                        else:
                            raise ValueError("preset must be an object or JSON text")
                        name_override = data.get("name")
                        if name_override is not None and not isinstance(name_override, str):
                            raise ValueError("name must be text")
                        fmt = data.get("storage_format") or "delta"
                        if fmt not in ("delta", "full"):
                            raise ValueError("storage_format must be delta or full")
                        clean_import = data.get("clean_import")
                        if clean_import is not None and not isinstance(clean_import, bool):
                            raise ValueError("clean_import must be a boolean")
                        result = store.import_sillytavern(
                            raw_bytes, name_override=name_override,
                            storage_format=fmt, clean_import=clean_import)
                        self._send(201, {"ok": True, "result": result})
                    else:
                        self._handle_preset_mix(data, store)
                elif self.path == "/api/import":
                    # Phase 6 Import: preview (read-only structure) or confirm
                    # (atomic write). Validation happens BEFORE any adapter
                    # access; confirm requires expected_version + reason.
                    branch_uid = data.get("branch_uid")
                    action = data.get("action") or "preview"
                    mode = data.get("mode") or "headings"
                    text = data.get("text")
                    source_name = data.get("source_name") or ""
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if action not in ("preview", "confirm"):
                        raise ValueError("action must be preview or confirm")
                    if mode not in IMPORT_MODES:
                        raise ValueError("mode must be whole or headings")
                    if not isinstance(text, str) or not text.strip():
                        raise ValueError("text is required")
                    if len(text) > MAX_IMPORT_CHARS:
                        raise ValueError("text exceeds the import size limit")
                    if not isinstance(source_name, str) or len(source_name) > 255:
                        raise ValueError("source_name must be text of at most 255 characters")
                    fallback_title = source_name.strip() or "Imported manuscript"
                    parts = parse_manuscript(text, mode=mode,
                                             fallback_title=fallback_title)
                    if not parts:
                        raise ValueError("text contains no importable content")
                    if len(parts) > MAX_IMPORT_PARTS:
                        raise ValueError("text splits into too many parts")
                    if action == "preview":
                        self._send(200, {"ok": True,
                                          "preview": preview_manuscript(
                                              text, mode=mode,
                                              fallback_title=fallback_title),
                                          "state_version": adapter.get_state_version(branch_uid)})
                    else:
                        expected = data.get("expected_version")
                        reason = data.get("reason", "")
                        if isinstance(expected, bool) or not isinstance(expected, int):
                            raise ValueError("expected_version must be an integer")
                        if not isinstance(reason, str) or not reason.strip():
                            raise ValueError("reason is required to confirm an import")
                        result = adapter.import_freeform_manuscript(
                            branch_uid, parts, expected, reason=reason,
                            actor="standalone_ui", source_name=source_name)
                        self._send(201, {"ok": True, "import": result,
                                          "state_version": result["state_version"]})
                elif self.path == "/api/world-info":
                    # Phase 6 slice 5: SillyTavern World Info exchange.
                    # preview -> structure-only report, nothing written;
                    # confirm -> normalized lorebook stored in project
                    # metadata (expected_version + reason, exactly one version
                    # bump); export -> ST JSON rebuilt from the stored form.
                    # All validation happens BEFORE any adapter access except
                    # the version-gated write itself.
                    branch_uid = data.get("branch_uid")
                    action = data.get("action") or "preview"
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if action not in ("preview", "confirm", "export", "classify", "unclassify", "dry_run"):
                        raise ValueError("action must be preview, confirm, export, classify, unclassify or dry_run")
                    if action == "dry_run":
                        from novelforge_adapter.world_info import (
                            authorize_world_info_entry,
                            dry_run_world_info,
                            validate_world_info_policy_envelope,
                        )
                        stored = adapter.resolve_world_info(branch_uid)
                        if stored is None:
                            raise NotFoundError("no world info stored for this branch")
                        scan_texts = data.get("scan_texts", [])
                        if (not isinstance(scan_texts, list) or len(scan_texts) > 200
                                or any(not isinstance(x, str) or len(x) > 20000 for x in scan_texts)):
                            raise ValueError("scan_texts must be a list of up to 200 strings")
                        pov_char = data.get("pov_char")
                        if pov_char is not None and (not isinstance(pov_char, str) or len(pov_char) > 500):
                            raise ValueError("pov_char must be text")
                        participants = data.get("participants")
                        if participants is not None and (not isinstance(participants, list)
                                                         or any(not isinstance(x, str) for x in participants)):
                            raise ValueError("participants must be a list of strings")
                        state_snapshot = data.get("state_snapshot")
                        if state_snapshot is None:
                            state_snapshot = {}
                        if not isinstance(state_snapshot, dict):
                            raise ValueError("state_snapshot must be an object")
                        turn = data.get("turn")
                        if turn is not None:
                            if not isinstance(turn, dict):
                                raise ValueError("turn must be an object")
                            state_snapshot = {**state_snapshot, "turn": turn}
                        elif "turn" not in state_snapshot:
                            derived = adapter.world_info_turn_snapshot(branch_uid)
                            if derived is not None:
                                state_snapshot = {**state_snapshot, "turn": derived}
                        allowed_paths = data.get("allowed_paths")
                        if allowed_paths is None:
                            allowed_paths = frozenset([
                                "scene.location", "scene.region", "scene.when_day",
                                "knowledge.secret", "knowledge.knowledge", "knowledge.clue",
                                "canon.appearance", "canon.atmosphere",
                            ])
                        else:
                            if (not isinstance(allowed_paths, list) or len(allowed_paths) > 200
                                    or any(not isinstance(x, str) or not x for x in allowed_paths)):
                                raise ValueError("allowed_paths must be a list of strings")
                            allowed_paths = frozenset(allowed_paths)
                        decisions = dry_run_world_info(
                            stored, scan_texts, state_snapshot=state_snapshot,
                            allowed_paths=allowed_paths)
                        by_uid = {}
                        for entry in stored.get("entries") or []:
                            if isinstance(entry, dict):
                                by_uid[(type(entry.get("uid")), entry.get("uid"))] = entry
                        out = []
                        for decision in decisions:
                            entry = by_uid.get((type(decision.get("uid")), decision.get("uid")))
                            authorized = bool(
                                entry is not None and isinstance(pov_char, str)
                                and pov_char.strip()
                                and authorize_world_info_entry(
                                    entry, adapter.acl, pov_char, participants))
                            if not authorized:
                                out.append({
                                    "uid": decision["uid"], "order": decision["order"],
                                    "activated": False,
                                    "reason": ("pov_filtered" if entry is not None
                                               and validate_world_info_policy_envelope(entry)
                                               else "source_policy_denied"),
                                    "content": "", "authorized": False,
                                })
                            else:
                                out.append({**decision, "authorized": True})
                        self._send(200, {"ok": True, "dry_run": {
                            "branch_uid": branch_uid, "entries": out}})
                        return
                    if action == "export":
                        stored = adapter.resolve_world_info(branch_uid)
                        if stored is None:
                            raise NotFoundError("no world info stored for this branch")
                        exported = build_world_info_export(stored)
                        payload = json.dumps(exported, ensure_ascii=False,
                                             indent=2).encode("utf-8")
                        ascii_name = "novelforge-lorebook.json"
                        disposition = ("attachment; filename=\"" + ascii_name + "\"")
                        self._send(200, payload, "application/json; charset=utf-8",
                                   headers={"Content-Disposition": disposition})
                    elif action in ("classify", "unclassify"):
                        expected = data.get("expected_version")
                        expected_revision = data.get("expected_revision")
                        uid = data.get("uid")
                        source_hash = data.get("expected_source_hash")
                        if isinstance(expected, bool) or not isinstance(expected, int):
                            raise ValueError("expected_version must be an integer")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                            raise ValueError("expected_revision must be an integer")
                        if isinstance(uid, bool) or not isinstance(uid, (str, int)):
                            raise ValueError("uid must be a string or integer")
                        if not isinstance(source_hash, str):
                            raise ValueError("expected_source_hash is required")
                        reason = data.get("reason", "")
                        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
                            raise ValueError("reason is required (maximum 1000 characters)")
                        if action == "classify":
                            result = adapter.set_world_info_entry_policy(
                                branch_uid, uid, visibility=data.get("visibility"),
                                epistemic_role=data.get("epistemic_role"),
                                known_by=data.get("known_by", []),
                                expected_version=expected,
                                expected_revision=expected_revision,
                                expected_source_hash=source_hash, reason=reason)
                        else:
                            result = adapter.set_world_info_entry_policy(
                                branch_uid, uid, visibility=None, epistemic_role=None,
                                known_by=[], expected_version=expected,
                                expected_revision=expected_revision,
                                expected_source_hash=source_hash, reason=reason)
                        self._send(200, {"ok": True, **result})
                        return
                    else:
                        lorebook = data.get("lorebook")
                        if lorebook is None or (isinstance(lorebook, str)
                                                 and not lorebook.strip()):
                            raise ValueError("lorebook is required")
                        source_name = data.get("source_name") or ""
                        if not isinstance(source_name, str) or len(source_name) > 255:
                            raise ValueError(
                                "source_name must be text of at most 255 characters")
                        normalized = normalize_world_info(
                            lorebook, source_name=source_name)
                        if len(normalized.get("entries") or []) > MAX_WORLD_INFO_ENTRIES:
                            raise ValueError("lorebook exceeds the entry limit")
                        if action == "preview":
                            self._send(200, {"ok": True,
                                              "preview": preview_world_info(
                                                  lorebook, source_name=source_name),
                                              "state_version": adapter.get_state_version(
                                                  branch_uid)})
                        else:
                            expected = data.get("expected_version")
                            reason = data.get("reason", "")
                            if isinstance(expected, bool) or not isinstance(expected, int):
                                raise ValueError("expected_version must be an integer")
                            if not isinstance(reason, str) or not reason.strip():
                                raise ValueError(
                                    "reason is required to confirm a world info import")
                            result = adapter.update_project_metadata(
                                branch_uid, {"world_info": normalized}, expected)
                            self._send(200, {"ok": True, "world_info": normalized,
                                             "hierarchy": result,
                                             "state_version": adapter.get_state_version(
                                                 branch_uid)})
                elif self.path == "/api/agent-reports/save":
                    request_uid = data.get("request_uid")
                    if not isinstance(request_uid, str) or not request_uid.strip():
                        raise ValueError("request_uid is required")
                    with agent_report_cache_lock:
                        cached = agent_report_cache.get(request_uid)
                        if cached is not None and time.monotonic() - cached[0] > 1800:
                            agent_report_cache.pop(request_uid, None)
                            cached = None
                        if cached is None:
                            raise ValueError("no unexpired server-generated report for request_uid")
                        if cached[1].get("persisted"):
                            raise ValueError("report already saved")
                        if len(cached) > 2 and cached[2]:
                            raise ValueError("report save already in progress")
                        # Claim the save under the lock so a double-click or a
                        # concurrent retry cannot persist twice. The entry is
                        # only evicted after a successful adapter save below:
                        # a transient DB failure keeps the generated report
                        # cached and retryable instead of losing it.
                        agent_report_cache[request_uid] = (cached[0], cached[1], True)
                        report_to_save = cached[1]
                    try:
                        saved = adapter.save_agent_report(report_to_save)
                    except Exception:
                        with agent_report_cache_lock:
                            current = agent_report_cache.get(request_uid)
                            if current is not None and len(current) > 2 and current[2]:
                                agent_report_cache[request_uid] = (current[0], current[1], False)
                        raise
                    with agent_report_cache_lock:
                        agent_report_cache.pop(request_uid, None)
                    self._send(201, {"ok": True, "report": saved})
                elif self.path == "/api/agent-roles/cancel":
                    request_uid = data.get("request_uid")
                    if not isinstance(request_uid, str) or not request_uid.strip():
                        raise ValueError("request_uid is required")
                    requested = False
                    with agent_role_jobs_lock:
                        job = agent_role_jobs.get(request_uid)
                        if job is not None and job.get("state") not in ("completed", "failed", "cancelled"):
                            job["cancel_event"].set()
                            job["cancel_requested"] = True
                            requested = True
                    cancelled = runtime.cancel_generation(request_uid)
                    self._send(200, {"ok": True, "request_uid": request_uid,
                                     "cancelled": bool(cancelled or requested)})
                elif self.path == "/api/agent-roles/run":
                    role_id = data.get("role_id")
                    branch_uid = data.get("branch_uid")
                    prompt = data.get("prompt")
                    if not isinstance(role_id, str) or not role_id:
                        raise ValueError("role_id is required")
                    if role_id not in {item["role_id"] for item in AgentRoleRunner.list_roles()}:
                        raise ValueError("unknown role_id")
                    if not isinstance(branch_uid, str) or not branch_uid.strip():
                        raise ValueError("branch_uid is required")
                    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20000:
                        raise ValueError("prompt must contain 1-20000 characters")
                    target_type = data.get("target_type", "freeform")
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    scene_tags = data.get("scene_tags")
                    if scene_tags is not None and (
                        not isinstance(scene_tags, list) or any(
                            not isinstance(item, str) or not item.strip() for item in scene_tags
                        )
                    ):
                        raise ValueError("scene_tags must be an array of non-empty strings")
                    auto_match_tags = data.get("auto_match_tags")
                    if auto_match_tags is not None and not isinstance(auto_match_tags, bool):
                        raise ValueError("auto_match_tags must be a boolean")
                    request_uid = data.get("request_uid") or ("nfrole-" + uuid.uuid4().hex)
                    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
                        raise ValueError("request_uid must be 1-128 characters")
                    participants = data.get("participants", [])
                    if not isinstance(participants, list) or any(
                        not isinstance(item, str) or not item.strip() for item in participants
                    ):
                        raise ValueError("participants must be an array of non-empty strings")
                    target_uid = data.get("target_uid")
                    source_draft_uid = data.get("source_draft_uid")
                    if target_uid is not None and (not isinstance(target_uid, str) or not target_uid.strip()):
                        raise ValueError("target_uid must be non-empty text when supplied")
                    if source_draft_uid is not None and (
                        not isinstance(source_draft_uid, str) or not source_draft_uid.strip()
                    ):
                        raise ValueError("source_draft_uid must be non-empty text when supplied")
                    if source_draft_uid and not target_uid:
                        raise ValueError("source_draft_uid requires target_uid")
                    mode = data.get("mode", "Novel")
                    mode = {"novel": "Novel", "co_writer": "Co-writer",
                            "universal": "Universal"}.get(mode, mode)
                    if mode not in ("Novel", "Co-writer", "Universal"):
                        raise ValueError("mode must be Novel, Co-writer or Universal")
                    context_budget = data.get("context_budget")
                    if context_budget is not None and (
                        isinstance(context_budget, bool) or not isinstance(context_budget, int)
                        or not 1 <= context_budget <= 100000
                    ):
                        raise ValueError("context_budget must be an integer between 1 and 100000")
                    scene_window = data.get("scene_window", 1)
                    if isinstance(scene_window, bool) or not isinstance(scene_window, int) or not 1 <= scene_window <= 8:
                        raise ValueError("scene_window must be an integer between 1 and 8")
                    for flag in ("stream", "include_notes", "include_beats"):
                        if flag in data and not isinstance(data[flag], bool):
                            raise ValueError(flag + " must be a boolean")
                    # Freeform has no structural POV; ignore any stale scene value.
                    pov_char = data.get("pov_char")
                    if target_type == "freeform":
                        pov_char = None
                    data["pov_char"] = pov_char
                    output_lang = data.get("output_lang")
                    if output_lang is not None and (not isinstance(output_lang, str)
                                                    or not output_lang.strip()
                                                    or len(output_lang.strip()) > 100):
                        raise ValueError("output_lang must be text of 1-100 characters")
                    for field in ("title", "task", "pov_char", "output_lang"):
                        value = data.get(field)
                        if value is not None and not isinstance(value, str):
                            raise ValueError(field + " must be text")
                    profile_override = data.get("profile_override")
                    if profile_override is not None and not isinstance(profile_override, dict):
                        raise ValueError("profile_override must be an object")
                    allowed_profile_keys = {
                        "temperature", "top_p", "top_k", "min_p", "top_nsigma",
                        "adaptive_target", "max_tokens", "rep_pen", "rep_pen_range",
                        "dry_multiplier", "dry_base", "dry_allowed_length",
                        "dry_penalty_last_n", "xtc_threshold", "xtc_probability",
                        "dynatemp_range", "dynatemp_exponent", "reasoning_effort",
                        "reasoning_control", "reasoning_trigger", "thinking_budget",
                        "cache_prompt", "presence_penalty", "frequency_penalty", "stop", "seed",
                    }
                    if profile_override is not None and set(profile_override) - allowed_profile_keys:
                        raise ValueError("profile_override contains unsupported keys")
                    # §6.2 preset binding for the writer role (explicit ->
                    # preset_by_role[role] -> preset_uid); report roles ignore it.
                    _preset_uid, _preset_reason, _preset_core, _preset_profile = self._resolve_preset_for(data, role_id=role_id, scene_tags=scene_tags, auto_match_tags=auto_match_tags)
                    runner = AgentRoleRunner(runtime)
                    job = {
                        "request_uid": request_uid, "role_id": role_id, "branch_uid": branch_uid,
                        "state": "queued", "phase": "queued", "progress_chars": 0,
                        "preview": "", "created_at": time.time(), "cancel_requested": False,
                        "cancel_event": threading.Event(), "result": None, "error": None,
                    }
                    with agent_role_jobs_lock:
                        # Prune terminal jobs (oldest first) until there is room
                        # for the new one. The previous loop removed at most one
                        # entry per run, so up to MAX-1 finished jobs — each
                        # holding a full generated result — lingered in memory.
                        for old_uid in list(agent_role_jobs):
                            if len(agent_role_jobs) < MAX_AGENT_ROLE_JOBS:
                                break
                            old_job = agent_role_jobs[old_uid]
                            if old_job.get("state") in ("completed", "failed", "cancelled"):
                                agent_role_jobs.pop(old_uid, None)
                        active_count = sum(1 for item in agent_role_jobs.values()
                                           if item.get("state") not in ("completed", "failed", "cancelled"))
                        if active_count >= MAX_CONCURRENT_AGENT_ROLE_JOBS:
                            raise AgentRoleCapacityError("maximum concurrent Agent Role jobs reached")
                        if request_uid in agent_role_jobs:
                            raise ValueError("request_uid is already in use")
                        with agent_report_cache_lock:
                            cached = agent_report_cache.get(request_uid)
                            if cached is not None and time.monotonic() - cached[0] > 1800:
                                agent_report_cache.pop(request_uid, None)
                                cached = None
                            if cached is not None:
                                raise ValueError("request_uid is already in use")
                        if len(agent_role_jobs) >= MAX_AGENT_ROLE_JOBS:
                            raise AgentRoleCapacityError("Agent Role job history is full; retry after terminal jobs are pruned")
                        agent_role_jobs[request_uid] = job

                    def run_role_job():
                        def progress_update(accumulated):
                            value = accumulated if isinstance(accumulated, str) else str(accumulated)
                            with agent_role_jobs_lock:
                                current = agent_role_jobs.get(request_uid)
                                if current is not None:
                                    current["state"] = "running"
                                    current["phase"] = "generating"
                                    current["progress_chars"] = len(value)
                                    current["preview"] = value[-1600:]
                        try:
                            with agent_role_jobs_lock:
                                agent_role_jobs[request_uid]["state"] = "running"
                                agent_role_jobs[request_uid]["phase"] = "preparing_context"
                            result = runner.run(
                                role_id, branch_uid, prompt, target_type=target_type,
                                target_uid=target_uid or None,
                                source_draft_uid=source_draft_uid or None,
                                mode=mode, pov_char=data.get("pov_char") or None,
                                participants=participants, context_budget=context_budget,
                                profile_override=profile_override, request_uid=request_uid,
                                stream=bool(data.get("stream", True)), on_update=progress_update,
                                cancel_event=job["cancel_event"],
                                title=data.get("title", "Untitled NovelForge Draft"),
                                task=data.get("task", "scene_generation"),
                                include_notes=bool(data.get("include_notes", True)),
                                include_beats=bool(data.get("include_beats", False)),
                                scene_window=scene_window,
                                output_lang=(data.get("output_lang") or "").strip() or None,
                                preset_uid=_preset_uid, preset_core=_preset_core,
                                preset_profile=_preset_profile)
                            # Finalize under the same lock used by the cancel endpoint.
                            # This makes completion vs. cancellation a single atomic decision:
                            # either cancellation wins and no report is cached, or completion
                            # wins and later cancel requests see a terminal job.
                            with agent_role_jobs_lock:
                                current = agent_role_jobs.get(request_uid)
                                if current is None:
                                    return
                                if job["cancel_event"].is_set():
                                    current["state"] = "cancelled"
                                    current["phase"] = "cancelled"
                                    current["preview"] = ""
                                    return
                                if result.get("kind") == "report":
                                    with agent_report_cache_lock:
                                        agent_report_cache[request_uid] = (time.monotonic(), result)
                                        # FIFO eviction, but never evict an entry whose
                                        # save is currently claimed (in-flight): its
                                        # handler must still be able to finish the save
                                        # or reset the claim for a retry.
                                        while len(agent_report_cache) > MAX_AGENT_REPORT_CACHE:
                                            # Evict the first non-claimed entry
                                            # (in-flight claims are skipped, not
                                            # used as a reason to stop the whole
                                            # loop) so the cache always drains.
                                            victim = next((k for k in list(agent_report_cache)
                                                           if not (len(agent_report_cache[k]) > 2
                                                                   and agent_report_cache[k][2])), None)
                                            if victim is None:
                                                break
                                            agent_report_cache.pop(victim, None)
                                current["state"] = "completed"
                                current["phase"] = "completed"
                                current["result"] = result
                                current["progress_chars"] = max(current["progress_chars"], len(
                                    result.get("report", "") if result.get("kind") == "report" else ""))
                                current["preview"] = ""
                        except Exception as exc:
                            with agent_role_jobs_lock:
                                current = agent_role_jobs.get(request_uid)
                                if current is not None:
                                    current["state"] = "cancelled" if job["cancel_event"].is_set() else "failed"
                                    current["phase"] = current["state"]
                                    current["error"] = {"type": type(exc).__name__, "message": str(exc)}
                                    current["preview"] = ""
                        finally:
                            with agent_role_jobs_lock:
                                agent_role_threads.pop(request_uid, None)

                    worker = threading.Thread(target=run_role_job, name="NovelForgeRole-" + request_uid[:24],
                                               daemon=True)
                    with agent_role_jobs_lock:
                        agent_role_threads[request_uid] = worker
                    worker.start()
                    self._send(202, {"ok": True, "request_uid": request_uid,
                                     "job": {"state": "queued", "phase": "queued"}})
                elif self.path == "/api/providers":
                    # §6.4 Stage B: hot-swap active provider.
                    # Body: { "active_provider": "provider_id" }
                    try:
                        body = data
                        active_provider = (body.get("active_provider") or "").strip()
                        model = (body.get("model") or "").strip()
                        if not active_provider:
                            raise ValueError("active_provider is required")
                        # Validate the provider exists in catalog
                        entries, _active, _src, _present = load_provider_catalog(path=providers_path)
                        known_ids = [entry.get("id") for entry in entries]
                        if active_provider not in known_ids:
                            self._send(404, {"ok": False, "error": {
                                "type": "ProviderNotFound",
                                "message": "unknown provider id"}})
                            return
                        # Persist the model to disk FIRST, then hot-swap in memory.
                        # This avoids inconsistency if hot_swap_provider succeeds
                        # but save_provider_model fails.
                        if model:
                            save_provider_model(active_provider, model, path=providers_path)
                        try:
                            runtime.hot_swap_provider(active_provider,
                                                      model=model or None,
                                                      model_source="manual" if model else "configured")
                        except GenerationInProgress as exc:
                            self._send(409, {"ok": False, "error": {
                                "type": "GenerationInProgress",
                                "message": str(exc)}})
                            return
                        save_active_provider(active_provider, path=providers_path)
                        # Return updated catalog
                        entries, active_id, source_name, file_present = \
                            load_provider_catalog(path=providers_path)
                        active_entry = next(
                            (entry for entry in entries
                             if entry.get("id") == active_id), {})
                        self._send(200, {"ok": True, "providers": entries,
                                         "active_provider": active_id,
                                         "active_model": active_entry.get("model", ""),
                                         "source_name": source_name,
                                         "file_present": file_present})
                    except (ValueError, ProviderConfigError) as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": type(exc).__name__,
                            "message": str(exc)}})
                    except Exception as exc:
                        self._error(exc)
                elif self.path == "/api/providers/capabilities/probe":
                    provider_id = data.get("provider_id")
                    probes = data.get("probes")
                    confirmed = data.get("confirm") is True
                    try:
                        report = probe_provider_capabilities(
                            provider_id, probes, confirmed=confirmed, path=providers_path,
                            diagnostics=getattr(runtime.client, "diagnostics", None))
                        # Register only after checking the live configured identity.
                        snapshot = fetch_provider_capabilities(
                            provider_id, path=providers_path,
                            diagnostics=getattr(runtime.client, "diagnostics", None))
                        report["applied_to_runtime"] = bool(
                            snapshot.get("model") == report.get("model")
                            and snapshot.get("provider_version") == report.get("provider_version")
                            and snapshot.get("server_fingerprint") == report.get("server_fingerprint")
                            and callable(getattr(runtime, "register_model_capability_report", None))
                            and runtime.register_model_capability_report(report))
                        self._send(200, {"ok": True, "report": report})
                    except ProviderConfigError as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": type(exc).__name__, "message": str(exc)}})
                    except ProviderError as exc:
                        self._send(502, {"ok": False, "error": {
                            "type": type(exc).__name__, "message": "capability probe unavailable"}})
                elif self.path == "/api/providers/models":
                    # §6.4 Stage B: save model for a provider.
                    # Body: { "provider_id": "...", "model": "..." }
                    try:
                        body = data
                        provider_id = (body.get("provider_id") or "").strip()
                        model = (body.get("model") or "").strip()
                        if not provider_id:
                            raise ValueError("provider_id is required")
                        if not model:
                            raise ValueError("model is required")
                        # Validate the provider exists in catalog
                        entries, _active, _src, _present = load_provider_catalog(path=providers_path)
                        known_ids = [entry.get("id") for entry in entries]
                        if provider_id not in known_ids:
                            self._send(404, {"ok": False, "error": {
                                "type": "ProviderNotFound",
                                "message": "unknown provider id"}})
                            return
                        save_provider_model(provider_id, model, path=providers_path)
                        # Return updated catalog
                        entries, active_id, source_name, file_present = \
                            load_provider_catalog(path=providers_path)
                        active_entry = next(
                            (entry for entry in entries
                             if entry.get("id") == active_id), {})
                        # Hot-swap to the new model immediately if this is the
                        # active provider, so generation switches without restart.
                        if provider_id == active_id:
                            try:
                                runtime.hot_swap_provider(
                                    provider_id, model=model,
                                    model_source="manual")
                            except GenerationInProgress as exc:
                                self._send(409, {"ok": False, "error": {
                                    "type": "GenerationInProgress",
                                    "message": str(exc)}})
                                return
                        self._send(200, {"ok": True, "providers": entries,
                                         "active_provider": active_id,
                                         "active_model": active_entry.get("model", ""),
                                         "source_name": source_name,
                                         "file_present": file_present})
                    except (ValueError, ProviderConfigError) as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": type(exc).__name__,
                            "message": str(exc)}})
                    except Exception as exc:
                        self._error(exc)
                elif self.path == "/api/providers/direct":
                    # §6.4 Stage B+: direct connection to an arbitrary
                    # OpenAI-compatible endpoint without a provider entry.
                    # Body: { "base_url": "...", "model": "...",
                    #          "api_key_env": "ENV_VAR_NAME" (optional),
                    #          "reasoning": true/false (optional, auto-detected if omitted) }
                    try:
                        body = data
                        base_url = (body.get("base_url") or "").strip()
                        model = (body.get("model") or "").strip()
                        api_key_env = body.get("api_key_env")
                        if api_key_env is not None:
                            api_key_env = str(api_key_env).strip() or None
                        reasoning = body.get("reasoning")
                        if reasoning is not None and not isinstance(reasoning, bool):
                            raise ValueError("reasoning must be a boolean")
                        if not base_url:
                            raise ValueError("base_url is required")
                        if not model:
                            raise ValueError("model is required")
                        provider_name, effective_model, model_source = \
                            runtime.hot_swap_direct(base_url, model, api_key_env, reasoning)
                        entries, active_id, source_name, file_present = \
                            load_provider_catalog(path=providers_path)
                        self._send(200, {"ok": True, "providers": entries,
                                         "active_provider": provider_name,
                                         "active_model": effective_model,
                                         "model_source": model_source,
                                         "source_name": source_name,
                                         "file_present": file_present})
                    except GenerationInProgress as exc:
                        self._send(409, {"ok": False, "error": {
                            "type": "GenerationInProgress",
                            "message": str(exc)}})
                    except (ValueError, ProviderConfigError) as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": type(exc).__name__,
                            "message": str(exc)}})
                    except Exception as exc:
                        self._error(exc)
                elif self.path == "/api/provider/test":
                    started = time.monotonic()
                    request_uid = "provider-probe-" + uuid.uuid4().hex
                    provider_name = getattr(runtime.client, "provider_name", "custom")
                    diagnostics = getattr(runtime.client, "diagnostics", None)
                    try:
                        profile = dict(getattr(runtime, "profile", {}) or {})
                        # Fast probe: reasoning models need more tokens; standard
                        # chat models should reply with 1-2 tokens in ~150-300ms.
                        model_name = str(getattr(runtime, "model", "") or "")
                        is_reasoning = bool(getattr(runtime, "is_reasoning", False)) or bool(
                            re.search(r"(^|[-/])(r1|o1|o3|qwq|qwen3|gemma[- ]?4|thinking|reasoner)",
                                      model_name, re.IGNORECASE))
                        profile["max_tokens"] = 256 if is_reasoning else 16
                        response = runtime.client.chat(
                            [{"role": "user", "content": "Reply with exactly OK."}],
                            model=runtime.model, profile=profile, stream=False,
                            request_uid=request_uid)
                        responded = isinstance(response, str) and bool(response.strip())
                        elapsed_ms = int((time.monotonic() - started) * 1000)
                        if diagnostics is not None:
                            diagnostics.record("provider_probe_completed", request_uid=request_uid, provider=provider_name,
                                model=runtime.model, elapsed_ms=elapsed_ms,
                                result_kind="non_empty" if responded else "empty")
                        if not responded:
                            self._send(200, {"ok": True, "provider_test": {
                                "ok": False, "provider": provider_name, "model": runtime.model,
                                "elapsed_ms": elapsed_ms,
                                "error_type": "EmptyResponse",
                                "message": "Provider returned empty text (verify model is loaded or supports chat completions)",
                                "candidate_created": False, "manuscript_changed": False}})
                        else:
                            self._send(200, {"ok": True, "provider_test": {
                                "ok": True, "provider": provider_name, "model": runtime.model,
                                "elapsed_ms": elapsed_ms, "response_received": responded,
                                "candidate_created": False, "manuscript_changed": False}})
                    except Exception as exc:
                        elapsed_ms = int((time.monotonic() - started) * 1000)
                        if diagnostics is not None:
                            diagnostics.record("provider_probe_failed", request_uid=request_uid, provider=provider_name,
                                model=runtime.model, elapsed_ms=elapsed_ms,
                                error_type=type(exc).__name__)
                        message = str(exc)[:300]
                        self._send(200, {"ok": True, "provider_test": {
                            "ok": False, "provider": provider_name, "model": runtime.model,
                            "elapsed_ms": elapsed_ms, "error_type": type(exc).__name__,
                            "message": message,
                            "candidate_created": False, "manuscript_changed": False}})
                elif self.path == "/api/generate/cancel":
                    request_uid = data.get("request_uid")
                    if not isinstance(request_uid, str) or not request_uid.strip():
                        raise ValueError("request_uid is required")
                    cancelled = runtime.cancel_generation(request_uid)
                    self._send(200, {"ok": True, "request_uid": request_uid, "cancelled": cancelled})
                elif self.path == "/api/generate":
                    branch_uid = data.get("branch_uid")
                    target_uid = data.get("target_uid") or data.get("document_uid")
                    target_type = data.get("target_type", "freeform")
                    prompt = data.get("prompt")
                    if not all(isinstance(x, str) and x.strip() for x in (branch_uid, target_uid, prompt)):
                        raise ValueError("branch_uid, target_uid and prompt are required")
                    _mp = module_policy_readiness(adapter, branch_uid)
                    if _mp.get("configured") and not _mp.get("ready"):
                        self._send(422, {
                            "ok": False,
                            "error": {
                                "type": "ModulePolicyNotReady",
                                "message": "module policy is not ready: missing required modules: "
                                           + ", ".join(_mp.get("missing_required") or []),
                                "missing_required": _mp.get("missing_required") or [],
                            },
                        })
                        return
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    mode = data.get("mode", "Novel")
                    mode = {"novel": "Novel", "co_writer": "Co-writer",
                            "universal": "Universal"}.get(mode, mode)
                    # Freeform has no structural POV; ignore any stale scene value.
                    pov_char = data.get("pov_char")
                    if pov_char is not None and not isinstance(pov_char, str):
                        raise ValueError("pov_char must be text")
                    if target_type == "freeform":
                        pov_char = None
                    output_lang = data.get("output_lang")
                    if output_lang is not None and (not isinstance(output_lang, str)
                                                    or not output_lang.strip()
                                                    or len(output_lang.strip()) > 100):
                        raise ValueError("output_lang must be text of 1-100 characters")
                    selected = data.get("selected_draft_uid") or None
                    task = "revision" if selected else data.get("task", "scene_generation")
                    request_uid = data.get("request_uid")
                    if request_uid is not None and (not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128):
                        raise ValueError("request_uid must be 1-128 characters")
                    continue_from_draft_uid = data.get("continue_from_draft_uid") or None
                    continue_prefix = data.get("continue_prefix") or None
                    if continue_prefix is not None and not isinstance(continue_prefix, str):
                        raise ValueError("continue_prefix must be text")
                    steering_note = data.get("steering_note")
                    if steering_note is not None and not isinstance(steering_note, str):
                        raise ValueError("steering_note must be text")
                    narrative_settings = data.get("narrative_settings")
                    if narrative_settings is not None:
                        if not isinstance(narrative_settings, dict):
                            raise ValueError("narrative_settings must be an object")
                        allowed_narrative_keys = {
                            "enabled", "style_id", "genre_id", "tone_id", "intensity",
                            "dimensions", "custom_instruction",
                        }
                        if set(narrative_settings) - allowed_narrative_keys:
                            raise ValueError("narrative_settings contains unsupported keys")
                        # Validate before provider work and before any draft mutation.
                        compose_narrative_guidance(**narrative_settings)
                    profile_override = data.get("profile_override")
                    if profile_override is not None and not isinstance(profile_override, dict):
                        raise ValueError("profile_override must be an object")
                    allowed_profile_keys = {
                        "temperature", "top_p", "top_k", "min_p", "top_nsigma",
                        "adaptive_target", "max_tokens", "rep_pen", "rep_pen_range",
                        "dry_multiplier", "dry_base", "dry_allowed_length",
                        "dry_penalty_last_n", "xtc_threshold", "xtc_probability",
                        "dynatemp_range", "dynatemp_exponent", "reasoning_effort",
                        "reasoning_control", "reasoning_trigger", "thinking_budget",
                        "cache_prompt", "presence_penalty", "frequency_penalty", "stop", "seed",
                    }
                    if profile_override is not None and set(profile_override) - allowed_profile_keys:
                        raise ValueError("profile_override contains unsupported keys")
                    # Phase 7: user regex rules are validated at the HTTP
                    # boundary (400 with the offending rule index) before
                    # any generation work; the runtime applies them before
                    # Candidate persistence.
                    regex_post_rules = data.get("regex_post_rules")
                    if regex_post_rules is not None:
                        if not isinstance(regex_post_rules, list):
                            raise ValueError("regex_post_rules must be a list")
                        apply_regex_postprocessing("", regex_post_rules)
                    scene_tags = data.get("scene_tags")
                    if scene_tags is not None and (
                        not isinstance(scene_tags, list) or any(
                            not isinstance(item, str) or not item.strip() for item in scene_tags
                        )
                    ):
                        raise ValueError("scene_tags must be an array of non-empty strings")
                    auto_match_tags = data.get("auto_match_tags")
                    if auto_match_tags is not None and not isinstance(auto_match_tags, bool):
                        raise ValueError("auto_match_tags must be a boolean")
                    # §6.2: preset binding (explicit uid -> role -> project
                    # metadata) resolved BEFORE generation; unknown explicit
                    # uids fail soft to the runtime default core (uid still
                    # recorded in provenance for honesty).
                    _preset_uid, _preset_reason, _preset_core, _preset_profile = self._resolve_preset_for(
                        data, scene_tags=scene_tags, auto_match_tags=auto_match_tags)
                    self._record_preset_change(branch_uid, _preset_uid, _preset_reason, scene_tags)
                    result = runtime.generate(branch_uid, prompt, mode=mode, task=task,
                        target_type=target_type, target_uid=target_uid,
                        title=data.get("title", "Untitled NovelForge Draft"),
                        selected_draft_uid=selected, parent_draft_uid=selected,
                        pov_char=pov_char,
                        output_lang=(output_lang or "").strip() or None,
                        include_notes=bool(data.get("include_notes", True)),
                        include_beats=bool(data.get("include_beats", False)),
                        request_uid=request_uid, profile_override=profile_override,
                        regex_post_rules=regex_post_rules,
                        core_source=_preset_core, preset_uid=_preset_uid,
                        preset_profile=_preset_profile,
                        continue_from_draft_uid=continue_from_draft_uid,
                        continue_prefix=continue_prefix, steering_note=steering_note,
                        narrative_settings=narrative_settings)
                    self._send(200, {"ok": True, "generation": result, "preset_reason": _preset_reason})
                elif self.path == "/api/drafts/manual":
                    branch_uid = data.get("branch_uid")
                    target_uid = data.get("target_uid") or data.get("document_uid")
                    target_type = data.get("target_type", "freeform")
                    content = data.get("content")
                    # Strict: UI always sends freeform/scene/chapter; anything else
                    # must not fall through to create_draft (adapter raises
                    # StorageError -> 422) — fail fast with 400 at the boundary.
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    if not all(isinstance(x, str) and x.strip() for x in (branch_uid, target_uid, content)):
                        raise ValueError("branch_uid, target_uid and non-empty content are required")
                    version = adapter.get_state_version(branch_uid)
                    kwargs = {"source_type": "revision" if data.get("parent_draft_uid") else "manual",
                        "parent_draft_uid": data.get("parent_draft_uid") or None,
                        "reason": data.get("reason", "manual author edit"), "actor": "standalone_ui"}
                    result = (adapter.create_freeform_draft(branch_uid, target_uid, content, version, **kwargs)
                              if target_type == "freeform" else
                              adapter.create_draft(branch_uid, target_type, target_uid, content, version, **kwargs))
                    self._send(201, {"ok": True, "draft": result})
                elif self.path.startswith("/api/drafts/"):
                    parts = self.path.strip("/").split("/")
                    if len(parts) != 4 or parts[0] != "api" or parts[1] != "drafts":
                        self._send(404, {"ok": False, "error": "not found"})
                        return
                    draft_uid, action = parts[2], parts[3]
                    if action not in ("review", "reject", "accept"):
                        self._send(404, {"ok": False, "error": "not found"})
                        return
                    branch_uid = data.get("branch_uid")
                    target_uid = data.get("target_uid") or data.get("document_uid")
                    target_type = data.get("target_type", "freeform")
                    # Strict: UI always sends freeform/scene/chapter; anything else
                    # must not fall through to getattr(adapter, "..._draft") below
                    # (adapter raises StorageError -> 422) — fail fast with 400.
                    if target_type not in ("freeform", "scene", "chapter"):
                        raise ValueError("target_type must be freeform, scene or chapter")
                    if not branch_uid or not target_uid:
                        raise ValueError("branch_uid and target_uid are required")
                    method = (getattr(adapter, action + "_freeform_draft") if target_type == "freeform"
                              else getattr(adapter, action + "_draft"))
                    args = ((branch_uid, target_uid, draft_uid, adapter.get_state_version(branch_uid))
                            if target_type == "freeform" else
                            (branch_uid, target_type, target_uid, draft_uid, adapter.get_state_version(branch_uid)))
                    canon_extract = data.get("canon_extract")
                    if canon_extract is not None and not isinstance(canon_extract, bool):
                        raise ValueError("canon_extract must be a boolean")
                    result = method(*args, reason=data.get("reason", ""), actor="standalone_ui")
                    # Phase 5: deterministic Canon Extract runs only AFTER the
                    # Accept transaction committed; failures never roll it back.
                    canon_extract_status = None
                    if action == "accept":
                        canon_extract_status = extract_after_accept(
                            adapter, branch_uid, target_type, target_uid, draft_uid,
                            adapter.get_state_version(branch_uid),
                            actor="standalone_ui", force=bool(canon_extract))
                    self._send(200, {"ok": True, "draft": result,
                                     "canon_extract": canon_extract_status})
                elif self.path == "/api/profiles":
                    # Phase 6: Save or delete a custom runtime profile.
                    # Body for save: { "name": "...", "profile": { ... } }
                    # Body for delete: { "name": "...", "action": "delete" }
                    try:
                        body = data
                        action = body.get("action", "save")
                        name = (body.get("name") or "").strip()
                        if not name:
                            raise ValueError("profile name is required")
                        profiles_path = str(Path(
                            getattr(runtime, "profiles_path", None)
                            or os.environ.get("NOVELFORGE_PROFILES_PATH", "data/runtime_profiles.json")
                        ).expanduser().resolve())
                        if action == "delete":
                            delete_profile(profiles_path, name)
                            runtime.profiles = load_profiles(profiles_path)
                            if getattr(runtime, "profile_name", None) == name:
                                fallback_name = "stable"
                                runtime.profile_name = fallback_name
                                runtime.profile = dict(runtime.profiles[fallback_name])
                            self._send(200, {"ok": True, "deleted": name})
                        else:
                            profile = body.get("profile")
                            if not isinstance(profile, dict):
                                raise ValueError("profile must be an object")
                            saved = save_profile(profiles_path, name, profile)
                            # Refresh runtime's profile cache
                            runtime.profiles = load_profiles(profiles_path)
                            # Keep the runtime's active profile in sync after a save so
                            # generation uses the updated parameters immediately (in
                            # Direct mode the just-saved profile always becomes active).
                            _sync_runtime_profile_after_save(runtime, name, saved)
                            self._send(200, {"ok": True, "profile": saved})
                    except ProfileError as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": "ProfileError", "message": str(exc)}})
                    except (ValueError, KeyError) as exc:
                        self._send(400, {"ok": False, "error": {
                            "type": type(exc).__name__, "message": str(exc)}})
                    except Exception as exc:
                        self._error(exc)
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
            with agent_role_jobs_lock:
                active = [(uid, job) for uid, job in agent_role_jobs.items()
                          if job.get("state") not in ("completed", "failed", "cancelled")]
                for _uid, job in active:
                    job["cancel_requested"] = True
                    job["cancel_event"].set()
            for uid, _job in active:
                try:
                    runtime.cancel_generation(uid)
                except Exception:
                    pass
            with canon_extract_jobs_lock:
                canon_active = [(uid, job) for uid, job in canon_extract_jobs.items()
                                if job.get("state") not in ("completed", "failed", "cancelled")]
                for _uid, job in canon_active:
                    job["cancel_requested"] = True
                    job["cancel_event"].set()
            with rewrite_jobs_lock:
                rewrite_active = [(uid, job) for uid, job in rewrite_jobs.items()
                                  if job.get("state") not in ("completed", "failed", "cancelled")]
                for _uid, job in rewrite_active:
                    job["cancel_requested"] = True
                    job["cancel_event"].set()
            super().shutdown()
            with rewrite_jobs_lock:
                rewrite_workers = list(rewrite_threads.values())
            for worker in rewrite_workers:
                if worker is not threading.current_thread():
                    worker.join(timeout=2.0)
            with canon_extract_jobs_lock:
                canon_workers = list(canon_extract_threads.values())
            for worker in canon_workers:
                if worker is not threading.current_thread():
                    worker.join(timeout=2.0)
            with agent_role_jobs_lock:
                workers = list(agent_role_threads.values())
            for worker in workers:
                if worker is not threading.current_thread():
                    worker.join(timeout=2.0)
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