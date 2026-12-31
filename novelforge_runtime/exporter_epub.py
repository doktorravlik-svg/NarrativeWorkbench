"""EPUB export builder for NovelForge manuscript export (R3 split)."""
from __future__ import annotations

import io
import re
import uuid
import zipfile
from datetime import datetime, timezone
from html import escape as _html_escape
from xml.etree import ElementTree as ET

from .exporter_common import (
    _XHTML_DOCTYPE,
    _missing_marker,
    _scene_blocks,
    _to_xhtml_fragment,
    build_markdown,
    markdown_to_html_body,
)

def _xhtml_document(title_text, body_html):
    return (_XHTML_DOCTYPE
            + '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>'
            + _html_escape(title_text or "") + "</title>"
            + '<link rel="stylesheet" type="text/css" href="style.css" />'
            + "</head><body>" + body_html + "</body></html>\n")


_EPUB_CSS = """body { font-family: Georgia, serif; line-height: 1.7; }
h1, h2, h3, h4 { line-height: 1.3; }
pre { white-space: pre-wrap; }
code { font-family: monospace; font-size: 0.92em; }
blockquote { border-left: 3px solid #999; margin-left: 0; padding-left: 1em; }
table { border-collapse: collapse; }
th, td { border: 1px solid #bbb; padding: 0.3em 0.6em; text-align: left; vertical-align: top; }
"""


def _epub_chapters(model, include_titles):
    """Split the model into per-chapter XHTML-body documents for EPUB."""
    chapters = []
    counter = [0]

    def _next_id():
        counter[0] += 1
        return "ch" + str(counter[0])

    def _chapter_md(book_title, chapter):
        parts = []
        if include_titles:
            if book_title:
                parts.append("# " + book_title)
            parts.append("## " + (chapter.get("title") or "Chapter"))
        for kind, heading, content in _scene_blocks(model, chapter):
            if kind == "scene" and include_titles and heading:
                parts.append("### " + heading)
            parts.append(content)
        return "\n\n".join(parts)

    if model.get("mode") == "freeform":
        for document in model.get("documents", []):
            if not document.get("content") and not model.get("mark_missing"):
                continue
            parts = []
            if include_titles:
                parts.append("# " + (document.get("title") or "Document"))
            if document.get("content"):
                parts.append(document["content"])
            elif model.get("mark_missing"):
                parts.append(_missing_marker({
                    "target_type": "document",
                    "title": document.get("title", "")}))
            chapters.append({
                "id": _next_id(),
                "title": document.get("title") or "Document",
                "body": _to_xhtml_fragment(
                    markdown_to_html_body("\n\n".join(parts))),
            })
    else:
        for book in model.get("books", []):
            for chapter in book.get("chapters", []):
                if not _scene_blocks(model, chapter):
                    continue
                chapters.append({
                    "id": _next_id(),
                    "title": chapter.get("title") or "Chapter",
                    "body": _to_xhtml_fragment(markdown_to_html_body(
                        _chapter_md(book.get("title"), chapter))),
                })
    if not chapters:
        # A reader needs at least one content document; export the marker
        # (or an empty-state note) instead of a broken empty package.
        chapters.append({
            "id": _next_id(),
            "title": model.get("title") or "Untitled manuscript",
            "body": _to_xhtml_fragment(
                markdown_to_html_body(build_markdown(model))),
        })
    return chapters


def _epub_meta(model, chapters):
    title = model.get("title") or "Untitled manuscript"
    identifier = "urn:novelforge:export:" + uuid.uuid4().hex
    language = model.get("language") or model.get("output_lang") or "en"
    if not isinstance(language, str) or not re.fullmatch(
            r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language.strip()):
        language = "en"
    else:
        language = language.strip()
    modified = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    creator = str(model.get("author") or "NovelForge").strip() or "NovelForge"
    if model.get("include_provenance"):
        provenance = model.get("provenance") or {}
        kinds = sorted({entry.get("kind", "unknown")
                        for entries in provenance.values()
                        for entry in (entries or {}).values()})
        if kinds:
            creator = "NovelForge authorship: " + ", ".join(kinds)
    manifest = [
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
    ]
    spine = []
    nav_entries = []
    ncx_entries = []
    for chapter in chapters:
        href = chapter["id"] + ".xhtml"
        manifest.append(
            '<item id="' + chapter["id"] + '" href="' + href
            + '" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="' + chapter["id"] + '"/>')
        nav_entries.append(
            '<li><a href="' + href + '">' + _html_escape(chapter["title"])
            + "</a></li>")
        ncx_entries.append(
            '<navPoint id="' + chapter["id"] + '" playOrder="'
            + str(len(ncx_entries) + 1) + '"><navLabel><text>'
            + _html_escape(chapter["title"]) + "</text></navLabel>"
            + '<content src="' + href + '"/></navPoint>')
    opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookID" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:identifier id="BookID">' + _html_escape(identifier) + "</dc:identifier>"
        '<dc:title>' + _html_escape(title) + "</dc:title>"
        '<dc:creator>' + _html_escape(creator) + "</dc:creator>"
        '<dc:language>' + _html_escape(language) + '</dc:language>'
        "<meta property=\"dcterms:modified\">" + modified + "</meta>"
        "</metadata>"
        "<manifest>" + "".join(manifest) + "</manifest>"
        "<spine toc=\"ncx\">" + "".join(spine) + "</spine>"
        '<guide><reference type="toc" title="Table of Contents" href="nav.xhtml"/></guide>'
        "</package>\n"
    )
    nav_doc = (
        _XHTML_DOCTYPE
        + '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Table of Contents</title></head><body><nav epub:type="toc"><ol>'
        + "".join(nav_entries) + "</ol></nav></body></html>\n"
    )
    ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        "<head>"
        '<meta name="dtb:uid" content="' + _html_escape(identifier) + '"/>'
        '<meta name="dtb:depth" content="1"/>'
        '<meta name="dtb:totalPageCount" content="0"/>'
        '<meta name="dtb:maxPageNumber" content="0"/>'
        "</head>"
        "<docTitle><text>" + _html_escape(title) + "</text></docTitle>"
        "<navMap>" + "".join(ncx_entries) + "</navMap>"
        "</ncx>\n"
    )
    return opf, nav_doc, ncx


def build_epub(model):
    """Build a minimal valid EPUB 3 package (mimetype, OPF, nav, NCX).

    The ``mimetype`` entry is stored uncompressed and first, per the EPUB
    spec. Every XHTML/OPF/nav/NCX document is parsed with ElementTree
    before packaging; a parse failure raises ``ValueError`` (fail closed)
    instead of emitting an unreadable book.
    """
    include_titles = bool(model.get("include_titles", True))
    chapters = _epub_chapters(model, include_titles)
    documents = {}
    for chapter in chapters:
        documents["OEBPS/" + chapter["id"] + ".xhtml"] = _xhtml_document(
            chapter["title"], chapter["body"])
    opf, nav_doc, ncx = _epub_meta(model, chapters)
    documents["OEBPS/content.opf"] = opf
    documents["OEBPS/nav.xhtml"] = nav_doc
    documents["OEBPS/toc.ncx"] = ncx
    documents["OEBPS/style.css"] = _EPUB_CSS
    documents["META-INF/container.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        "<rootfiles>"
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles></container>\n"
    )
    for arcname, payload in documents.items():
        if arcname.endswith((".xhtml", ".opf", ".ncx", ".xml")):
            try:
                ET.fromstring(payload)
            except ET.ParseError as exc:
                raise ValueError(
                    "EPUB document is not well-formed XHTML: " + arcname
                    + " (" + str(exc) + ")") from exc
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip",
                         compress_type=zipfile.ZIP_STORED)
        for arcname in sorted(documents):
            archive.writestr(arcname, documents[arcname],
                             compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()



