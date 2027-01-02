"""Server-side manuscript export (Phase 6 Compile/Export).

Renders the structured model from ``AnalyticsMixin.compile_branch()`` into
Markdown, plain text, standalone HTML (mistune, already a core dependency)
and EPUB (stdlib ``zipfile`` — no EbookLib). Raw HTML in manuscript prose is
escaped before mistune so exported files cannot carry script/style payloads;
EPUB chapters are normalized to well-formed XHTML and every document is
parsed with ElementTree before packaging (a malformed EPUB opens nowhere).
Export is read-only: it never mutates manuscript, Canon or branch state.

R3 split: shared/text helpers live in ``exporter_common.py``, EPUB in
``exporter_epub.py``, DOCX/PDF in ``exporter_office.py``. This module remains
the stable public import surface.
"""
import io
import zipfile

from .exporter_common import (  # noqa: F401
    EXPORT_FORMATS,
    EXPORT_PRESETS,
    _CONTENT_TYPES,
    _SAFE_EXPORT_MARKDOWN,
    _provenance_counts,
    _to_xhtml_fragment,
    build_html,
    build_markdown,
    list_export_presets,
    markdown_to_html_body,
    markdown_to_plain_text,
    provenance_summary_markdown,
    resolve_export_preset,
    safe_export_filename,
)
from .exporter_epub import build_epub  # noqa: F401
from .exporter_office import build_docx, build_pdf  # noqa: F401

def render_export(model, fmt, include_provenance=False):
    """Render ``model`` to ``(payload_bytes, filename, content_type, meta)``.

    ``include_provenance`` (companion ``provenance-summary.md``) is delivered
    as a ZIP package with Markdown, TXT, HTML or DOCX; EPUB remains a single
    file and folds provenance kinds into ``dc:creator`` (see ``build_epub``).
    """
    if fmt not in EXPORT_FORMATS:
        raise ValueError("format must be one of: " + ", ".join(EXPORT_FORMATS))
    title = model.get("title") or "Untitled manuscript"
    meta = {
        "title": title,
        "format": fmt,
        "mode": model.get("mode"),
        "branch_uid": model.get("branch_uid"),
        "story_uid": model.get("story_uid"),
        "missing_count": len(model.get("missing") or []),
        "provenance": _provenance_counts(model) if include_provenance else {},
        "include_provenance": bool(include_provenance),
    }
    if fmt == "epub":
        epub_model = dict(model)
        epub_model["include_provenance"] = bool(include_provenance)
        payload = build_epub(epub_model)
        meta["provenance"] = _provenance_counts(model)
        return payload, safe_export_filename(title, "epub"), \
            _CONTENT_TYPES["epub"], meta
    if fmt == "pdf":
        payload = build_pdf(model)
        filename = safe_export_filename(title, "pdf")
        if not include_provenance:
            return payload, filename, _CONTENT_TYPES["pdf"], meta
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(filename, payload)
            archive.writestr("provenance-summary.md",
                             provenance_summary_markdown(model).encode("utf-8"))
        return buffer.getvalue(), safe_export_filename(title, "zip"), _CONTENT_TYPES["zip"], meta
    if fmt == "docx":
        payload = build_docx(model)
        filename = safe_export_filename(title, "docx")
        if not include_provenance:
            return payload, filename, _CONTENT_TYPES["docx"], meta
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(filename, payload)
            archive.writestr("provenance-summary.md",
                             provenance_summary_markdown(model).encode("utf-8"))
        return buffer.getvalue(), safe_export_filename(title, "zip"), \
            _CONTENT_TYPES["zip"], meta
    if fmt == "md":
        text = build_markdown(model)
    elif fmt == "txt":
        text = markdown_to_plain_text(build_markdown(model))
    else:  # html
        text = build_html(model)
    filename = safe_export_filename(title, fmt)
    payload = text.encode("utf-8")
    if not include_provenance:
        return payload, filename, _CONTENT_TYPES[fmt], meta
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(filename, payload)
        archive.writestr("provenance-summary.md",
                         provenance_summary_markdown(model).encode("utf-8"))
    return buffer.getvalue(), safe_export_filename(title, "zip"), \
        _CONTENT_TYPES["zip"], meta
