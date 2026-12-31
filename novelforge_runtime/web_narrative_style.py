"""Narrative-style HTTP handlers extracted from web.py (R4f).

Covers /api/narrative-style/preview and /api/narrative-style-presets/*.
Route semantics are preserved; handlers take explicit dependencies.
"""
from __future__ import annotations

from .narrative_style import inspect_narrative_style
from .web_helpers import _narrative_style_preset_store_for


def handle_narrative_style_preview_post(handler, data) -> None:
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
    handler._send(200, {"ok": True, "preview": result})


def handle_narrative_style_presets_post(handler, data) -> None:
    store = _narrative_style_preset_store_for(handler)
    path = handler.path
    if path == "/api/narrative-style-presets/list":
        handler._send(200, {"ok": True, "presets": store.list_presets()})
    elif path == "/api/narrative-style-presets/save":
        name = data.get("name")
        settings = data.get("settings")
        uid = data.get("uid")
        base_revision = data.get("base_revision")
        result = store.save_preset(uid=uid, name=name, settings=settings, base_revision=base_revision)
        handler._send(200, {"ok": True, "preset": result})
    elif path == "/api/narrative-style-presets/delete":
        uid = data.get("uid")
        result = store.delete_preset(uid)
        handler._send(200, {"ok": True, **result})
    elif path == "/api/narrative-style-presets/export":
        uid = data.get("uid")
        result = store.export_preset(uid)
        handler._send(200, {"ok": True, "export": result})
    elif path == "/api/narrative-style-presets/import":
        payload = data.get("payload")
        overwrite = bool(data.get("overwrite", False))
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        result = store.import_preset(payload, overwrite=overwrite)
        handler._send(200, {"ok": True, "preset": result})
