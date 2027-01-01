"""Preset/style-management HTTP handlers extracted from web.py (R4d/R4e/R4f).

Covers prompt-preset catalog/get/export/PNG/undo/dry-run/mutations and
narrative-style preview/presets. Route semantics are preserved; handlers take
explicit dependencies.
"""
from __future__ import annotations

import base64
import hashlib
import json
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote

from .narrative_style import inspect_narrative_style
from .preset_png import export_preset_png, import_preset_png, preview_preset_png
from .presets import PresetNotFoundError, PresetStore, UID_RE
from .runtime_helpers import read_project_metadata
from .web_helpers import _narrative_style_preset_store_for, _preset_store_for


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


def handle_presets_undo_post(handler, adapter, data) -> None:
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
    handler._send(200, {"ok": True, "preset_uid": previous_uid,
                        "preset_mode": "manual", "undo": undo_entry,
                        "hierarchy": result,
                        "state_version": adapter.get_state_version(branch_uid)})


def handle_presets_dry_run_post(handler, adapter, data) -> None:
    store = _preset_store_for(handler)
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
    uid, reason, resolved, sampling = handler._resolve_preset_for(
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
    handler._send(200, {"ok": True, "dry_run": {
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

_NARRATIVE_STYLE_PRESET_PATHS = {
    "/api/narrative-style-presets/list",
    "/api/narrative-style-presets/save",
    "/api/narrative-style-presets/delete",
    "/api/narrative-style-presets/export",
    "/api/narrative-style-presets/import",
}
_PRESET_MUTATION_PATHS = {
    "/api/presets/save",
    "/api/presets/delete",
    "/api/presets/mix",
    "/api/presets/preview",
    "/api/presets/import",
}


def handle_presets_family_post(handler, data) -> bool:
    """Dispatch preset/narrative-style preset POST routes.

    Returns True when the path was handled, False so the caller can continue
    dispatching. Path matching is identical to the previous inline web.py chain.
    """
    if handler.path in _NARRATIVE_STYLE_PRESET_PATHS:
        handle_narrative_style_presets_post(handler, data)
        return True
    if handler.path in _PRESET_MUTATION_PATHS:
        handle_presets_mutation_post(handler, data)
        return True
    return False
