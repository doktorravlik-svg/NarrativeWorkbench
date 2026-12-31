"""Preset-management HTTP handlers extracted from web.py (R4d).

Covers preset catalog/get/export (GET) and png/save/delete/preview/import/mix
(POST). Route semantics are preserved; handlers take explicit dependencies.
"""
from __future__ import annotations

import base64
import json
from urllib.parse import parse_qs, quote

from .preset_png import export_preset_png, import_preset_png, preview_preset_png
from .presets import PresetNotFoundError, UID_RE
from .runtime_helpers import read_project_metadata
from .web_helpers import _preset_store_for


def handle_presets_list_get(handler, adapter, parsed) -> None:
    branch_uid = (parse_qs(parsed.query).get("branch_uid") or [""])[0]
    try:
        store = _preset_store_for(handler)
        catalog = store.load_catalog()
        bound_uid = None
        bound_reason = None
        if branch_uid:
            metadata = read_project_metadata(adapter, branch_uid, default=None)
            bound_uid, bound_reason = store.resolve_active_preset(metadata)
        handler._send(200, {"ok": True, "presets": store.list_presets(),
                            "genre_mixer": catalog.get("genre_mixer") or {},
                            "bound_preset_uid": bound_uid,
                            "bound_preset_reason": bound_reason})
    except Exception as exc:
        handler._error(exc)


def handle_presets_get(handler, parsed) -> None:
    uid = (parse_qs(parsed.query).get("uid") or [""])[0]
    if not uid.strip():
        handler._send(400, {"ok": False, "error": "uid is required"})
        return
    try:
        store = _preset_store_for(handler)
        handler._send(200, {"ok": True, "preset": store.get_resolved_preset(uid)})
    except Exception as exc:
        handler._error(exc)


def handle_presets_export_get(handler, parsed) -> None:
    uid = (parse_qs(parsed.query).get("uid") or [""])[0]
    if not uid.strip():
        handler._send(400, {"ok": False, "error": "uid is required"})
        return
    if not UID_RE.match(uid.strip()):
        handler._send(400, {"ok": False, "error": "invalid uid"})
        return
    try:
        store = _preset_store_for(handler)
        exported = store.export_sillytavern(uid)
        payload = json.dumps(exported, ensure_ascii=False, indent=2).encode("utf-8")
        ascii_name = "novelforge-%s-st.json" % uid.strip()
        disposition = ("attachment; filename=\"" + ascii_name +
                       "\"; filename*=UTF-8''" + quote(ascii_name))
        handler._send(200, payload, "application/json; charset=utf-8",
                      headers={"Content-Disposition": disposition})
    except Exception as exc:
        handler._error(exc)


def _handle_preset_mix(handler, data, store) -> None:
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
        handler._send(201, {"ok": True, "result": saved, "preset": mixed})
    else:
        handler._send(200, {"ok": True, "preset": mixed})


def handle_presets_png_post(handler, data) -> None:
    # Phase 6 slice 8: preset PNG cards (transport only).
    # export -> PNG download of a stored USER preset;
    # preview -> structure-only JSON (no prompt content);
    # import -> new user preset via PresetStore (the .json
    # file stays the source of truth). Baselines are never
    # exported or written.
    action = data.get("action")
    if action not in ("export", "preview", "import"):
        raise ValueError("action must be export, preview or import")
    store = _preset_store_for(handler)

    def _decode_png():
        encoded = data.get("png_base64")
        if not isinstance(encoded, str) or not encoded.strip():
            raise ValueError("png_base64 is required")
        try:
            raw_png = base64.b64decode(encoded, validate=True)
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
        handler._send(200, png_bytes, "image/png",
                      headers={"Content-Disposition": disposition,
                               "X-Preset-Uid": uid.strip()})
    elif action == "preview":
        handler._send(200, {"ok": True,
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
        handler._send(200, {"ok": True, "result": result})


def handle_presets_mutation_post(handler, data) -> None:
    # §6.2 prompt presets CRUD. Validation happens BEFORE any
    # filesystem write; builtin uids are read-only (403 via
    # PresetReadOnlyError); unknown uids surface as explicit 404.
    store = _preset_store_for(handler)
    path = handler.path
    if path == "/api/presets/save":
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
        handler._send(201, {"ok": True, "result": result})
    elif path == "/api/presets/delete":
        uid = data.get("uid")
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("uid is required")
        try:
            store.delete_user_preset(uid.strip())
        except PresetNotFoundError as exc:
            handler._send(404, {"ok": False, "error": {"type": "PresetNotFoundError",
                                                        "message": str(exc)}})
            return
        handler._send(200, {"ok": True, "deleted": uid.strip()})
    elif path == "/api/presets/preview":
        preset_data = data.get("preset")
        uid = data.get("uid")
        if isinstance(preset_data, dict):
            preview = store.render_system_preview(preset_data)
        elif isinstance(uid, str) and uid.strip():
            try:
                resolved = store.get_resolved_preset(uid.strip())
            except PresetNotFoundError as exc:
                handler._send(404, {"ok": False, "error": {"type": "PresetNotFoundError",
                                                            "message": str(exc)}})
                return
            preview = store.render_system_preview(resolved)
        else:
            raise ValueError("preset object or uid is required")
        handler._send(200, {"ok": True, "preview": preview})
    elif path == "/api/presets/import":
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
        handler._send(201, {"ok": True, "result": result})
    else:
        _handle_preset_mix(handler, data, store)
