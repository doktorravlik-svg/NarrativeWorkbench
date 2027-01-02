"""Export/backup HTTP handlers extracted from web.py (R4b).

Functions take explicit dependencies so the main Handler stays thin without
changing route paths, payloads, or status/error semantics.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from .backup import create_backup as _create_db_backup
from .exporter import (
    EXPORT_FORMATS,
    build_markdown,
    list_export_presets,
    render_export,
    resolve_export_preset,
)
from .runtime_helpers import resolve_adapter_db_path


def handle_export_presets_get(handler) -> None:
    handler._send(200, {"ok": True, "presets": list_export_presets(),
                        "formats": list(EXPORT_FORMATS)})


def handle_backup_download_get(handler, adapter) -> None:
    # Phase 6 slice 11: download a verified project backup
    # (.db). Thin wrapper over create_backup: the snapshot
    # is written to a temp file beside the live database,
    # streamed as an attachment, then removed. Restore is
    # deliberately NOT offered here — it stays a CLI-only
    # operation on a closed application (restore_backup
    # refuses to run under -wal/-shm sidecars).
    db_file = resolve_adapter_db_path(adapter)
    if not db_file:
        raise ValueError("database path is unavailable")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = "novelforge-backup-%s.db" % stamp
    fd, tmp_path = tempfile.mkstemp(
        prefix=".novelforge-backup-", suffix=".tmp",
        dir=str(Path(db_file).parent))
    os.close(fd)
    try:
        _create_db_backup(db_file, tmp_path)
        size = os.path.getsize(tmp_path)
        disposition = ("attachment; filename=\"" + filename + "\"; "
                       "filename*=UTF-8''" + quote(filename))
        # Send the verified snapshot in bounded chunks. Do not materialize a
        # potentially multi-gigabyte SQLite database in the HTTP process RAM.
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "application/octet-stream")
            handler.send_header("Content-Length", str(size))
            handler.send_header("Cache-Control", "no-store")
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.send_header("Referrer-Policy", "no-referrer")
            handler.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:")
            handler.send_header("Content-Disposition", disposition)
            handler.end_headers()
            with open(tmp_path, "rb") as stream:
                while True:
                    chunk = stream.read(64 * 1024)
                    if not chunk:
                        break
                    handler.wfile.write(chunk)
        except ConnectionError:
            # A client may close the download; the temporary snapshot is
            # still removed by the finally block below.
            pass
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def handle_export_post(handler, adapter, data) -> None:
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
        handler._send(200, {"ok": True, "export": meta,
                            "preview": preview,
                            "model": model})
    else:
        ascii_name = filename.encode("ascii", "replace").decode("ascii")
        disposition = ("attachment; filename=\"" + ascii_name
                       + "\"; filename*=UTF-8''"
                       + quote(filename))
        handler._send(200, payload, content_type,
                      headers={"Content-Disposition": disposition,
                               "X-Export-Format": export_format})
