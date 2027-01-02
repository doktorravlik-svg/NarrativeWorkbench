"""Shared helpers/constants for the NovelForge web server (R4a split).

Pure/static helpers extracted from web.py so route/handler code can be
decomposed incrementally without changing behavior.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from .narrative_style import NarrativeStylePresetStore
from .presets import PresetStore

_STORE_LOCK_CREATION_GUARD = threading.Lock()

MAX_AGENT_ROLE_JOBS = 100
MAX_CONCURRENT_AGENT_ROLE_JOBS = 8
# Bounded FIFO for generated-but-unsaved Agent Role reports (30 min TTL on use).
MAX_AGENT_REPORT_CACHE = 100

_MAX_BODY = 2 * 1024 * 1024
_WEB_DIR = Path(__file__).resolve().parent / "web"
_UI_FILE = _WEB_DIR / "index.html"
_LOCALES_DIR = _WEB_DIR / "locales"
_LOCALE_CODE_RE = re.compile(r"^[a-z]{2}(?:-[a-zA-Z]{2,4})?$")
_STATIC_FILES = {"/locales/regions.json": ("locales/regions.json", "application/json; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/modules/api.js": ("modules/api.js", "text/javascript; charset=utf-8"), "/modules/feature-registry.js": ("modules/feature-registry.js", "text/javascript; charset=utf-8"), "/modules/dom.js": ("modules/dom.js", "text/javascript; charset=utf-8"), "/modules/state.js": ("modules/state.js", "text/javascript; charset=utf-8"), "/modules/navigator.js": ("modules/navigator.js", "text/javascript; charset=utf-8"), "/modules/editor.js": ("modules/editor.js", "text/javascript; charset=utf-8"), "/modules/agents.js": ("modules/agents.js", "text/javascript; charset=utf-8"), "/modules/entities.js": ("modules/entities.js", "text/javascript; charset=utf-8"), "/modules/mentions.js": ("modules/mentions.js", "text/javascript; charset=utf-8"), "/modules/lore.js": ("modules/lore.js", "text/javascript; charset=utf-8"), "/modules/canon.js": ("modules/canon.js", "text/javascript; charset=utf-8"), "/modules/workspace.js": ("modules/workspace.js", "text/javascript; charset=utf-8"), "/modules/palette.js": ("modules/palette.js", "text/javascript; charset=utf-8"), "/modules/continuity.js": ("modules/continuity.js", "text/javascript; charset=utf-8"), "/modules/export.js": ("modules/export.js", "text/javascript; charset=utf-8"), "/modules/import.js": ("modules/import.js", "text/javascript; charset=utf-8"), "/modules/worldinfo.js": ("modules/worldinfo.js", "text/javascript; charset=utf-8"), "/modules/policy-governance.js": ("modules/policy-governance.js", "text/javascript; charset=utf-8"), "/modules/presets.js": ("modules/presets.js", "text/javascript; charset=utf-8"), "/modules/settings.js": ("modules/settings.js", "text/javascript; charset=utf-8"), "/modules/synopsis-runner.js": ("modules/synopsis-runner.js", "text/javascript; charset=utf-8"), "/modules/details.js": ("modules/details.js", "text/javascript; charset=utf-8"), "/modules/statusboard.js": ("modules/statusboard.js", "text/javascript; charset=utf-8"), "/modules/highlights.js": ("modules/highlights.js", "text/javascript; charset=utf-8"), "/modules/rewrite.js": ("modules/rewrite.js", "text/javascript; charset=utf-8"), "/modules/scenesplitmerge.js": ("modules/scenesplitmerge.js", "text/javascript; charset=utf-8"), "/modules/branchcompare.js": ("modules/branchcompare.js", "text/javascript; charset=utf-8"), "/modules/corkboard.js": ("modules/corkboard.js", "text/javascript; charset=utf-8"), "/modules/plotgrid.js": ("modules/plotgrid.js", "text/javascript; charset=utf-8"), "/modules/receipts.js": ("modules/receipts.js", "text/javascript; charset=utf-8"), "/modules/findreplace.js": ("modules/findreplace.js", "text/javascript; charset=utf-8"), "/modules/selectionmenu.js": ("modules/selectionmenu.js", "text/javascript; charset=utf-8"), "/modules/branchgraph.js": ("modules/branchgraph.js", "text/javascript; charset=utf-8"), "/modules/help.js": ("modules/help.js", "text/javascript; charset=utf-8"), "/modules/sceneblueprint.js": ("modules/sceneblueprint.js", "text/javascript; charset=utf-8"), "/modules/writerblock.js": ("modules/writerblock.js", "text/javascript; charset=utf-8"), "/modules/scenehud.js": ("modules/scenehud.js", "text/javascript; charset=utf-8"), "/modules/relationshipmatrix.js": ("modules/relationshipmatrix.js", "text/javascript; charset=utf-8"), "/modules/tensioncurve.js": ("modules/tensioncurve.js", "text/javascript; charset=utf-8"), "/modules/semanticsearch.js": ("modules/semanticsearch.js", "text/javascript; charset=utf-8"), "/modules/retrieval.js": ("modules/retrieval.js", "text/javascript; charset=utf-8"), "/modules/exportreadiness.js": ("modules/exportreadiness.js", "text/javascript; charset=utf-8"), "/modules/chronology.js": ("modules/chronology.js", "text/javascript; charset=utf-8"), "/modules/regexpost.js": ("modules/regexpost.js", "text/javascript; charset=utf-8"), "/modules/i18n.js": ("modules/i18n.js", "text/javascript; charset=utf-8"), "/modules/markdown.js": ("modules/markdown.js", "text/javascript; charset=utf-8"), "/modules/diagnostics-bootstrap.js": ("modules/diagnostics-bootstrap.js", "text/javascript; charset=utf-8"), "/modules/shortcuts.js": ("modules/shortcuts.js", "text/javascript; charset=utf-8"), "/modules/modern-layer.js": ("modules/modern-layer.js", "text/javascript; charset=utf-8"), "/modern-layer.css": ("modern-layer.css", "text/css; charset=utf-8"), "/modules/style-policy-controls.js": ("modules/style-policy-controls.js", "text/javascript; charset=utf-8"), "/modules/companion.js": ("modules/companion.js", "text/javascript; charset=utf-8"), "/companion.css": ("companion.css", "text/css; charset=utf-8"), "/theme-refinement.css": ("theme-refinement.css", "text/css; charset=utf-8"), "/vendor/marked-18.4.0.umd.js": ("vendor/marked-18.4.0.umd.js", "text/javascript; charset=utf-8"), "/vendor/purify-3.5.1.min.js": ("vendor/purify-3.5.1.min.js", "text/javascript; charset=utf-8"), "/vendor/sortable.min.js": ("vendor/sortable.min.js", "text/javascript; charset=utf-8"), "/vendor/autumnnote.umd.js": ("vendor/autumnnote.umd.js", "text/javascript; charset=utf-8"), "/vendor/autumnnote.css": ("vendor/autumnnote.css", "text/css; charset=utf-8"), "/vendor/i18n/uk.umd.js": ("vendor/i18n/uk.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ru.umd.js": ("vendor/i18n/ru.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/de.umd.js": ("vendor/i18n/de.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/fr.umd.js": ("vendor/i18n/fr.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/es.umd.js": ("vendor/i18n/es.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/id.umd.js": ("vendor/i18n/id.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ja.umd.js": ("vendor/i18n/ja.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/ko.umd.js": ("vendor/i18n/ko.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/vi.umd.js": ("vendor/i18n/vi.umd.js", "text/javascript; charset=utf-8"), "/vendor/i18n/zh.umd.js": ("vendor/i18n/zh.umd.js", "text/javascript; charset=utf-8"), "/vendor/icons.svg": ("vendor/icons.svg", "image/svg+xml; charset=utf-8"), "/vendor/fonts/woff2/Literata-400.woff2": ("vendor/fonts/woff2/Literata-400.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Literata-700.woff2": ("vendor/fonts/woff2/Literata-700.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Inter-400.woff2": ("vendor/fonts/woff2/Inter-400.woff2", "font/woff2; charset=utf-8"), "/vendor/fonts/woff2/Inter-700.woff2": ("vendor/fonts/woff2/Inter-700.woff2", "font/woff2; charset=utf-8"), "/diff.js": ("diff.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"), "/patch-mobile.css": ("patch-mobile.css", "text/css; charset=utf-8")}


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


def _json_default(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _server_store_init_lock(server):
    lock = getattr(server, "_novelforge_store_init_lock", None)
    if lock is None:
        with _STORE_LOCK_CREATION_GUARD:
            lock = getattr(server, "_novelforge_store_init_lock", None)
            if lock is None:
                lock = threading.Lock()
                server._novelforge_store_init_lock = lock
    return lock


def _get_or_create_server_store(handler, attribute, factory):
    store = getattr(handler.server, attribute, None)
    if store is not None:
        return store
    with _server_store_init_lock(handler.server):
        store = getattr(handler.server, attribute, None)
        if store is None:
            store = factory()
            setattr(handler.server, attribute, store)
    return store


def _preset_store_for(handler):
    """Shared PresetStore (bundled baseline + catalog + user data dir)."""
    def create():
        package_dir = Path(__file__).resolve().parent
        repo_root = package_dir.parent
        catalog = package_dir / "presets_catalog.json"
        if (repo_root / "pyproject.toml").is_file():
            return PresetStore(
                str(repo_root / "NovelForge_v2.2.4.json"),
                str(catalog),
                str(repo_root / "data" / "presets"))
        user_data = os.environ.get("NOVELFORGE_DATA_DIR")
        if not user_data:
            user_data = str(Path.home() / ".novelforge" / "presets")
        return PresetStore(str(package_dir / "data" / "NovelForge_v2.2.4.json"),
                           str(catalog), user_data)
    return _get_or_create_server_store(handler, "_preset_store", create)


def _narrative_style_preset_store_for(handler):
    def create():
        package_dir = Path(__file__).resolve().parent
        repo_root = package_dir.parent
        if (repo_root / "pyproject.toml").is_file():
            data_dir = repo_root / "data"
        else:
            user_data = os.environ.get("NOVELFORGE_DATA_DIR")
            data_dir = Path(user_data) if user_data else (Path.home() / ".novelforge")
        return NarrativeStylePresetStore(data_dir / "narrative_style_presets.json")
    return _get_or_create_server_store(handler, "_narrative_style_preset_store", create)


class AgentRoleCapacityError(RuntimeError):
    """Raised when the bounded background Agent Role executor is saturated."""
