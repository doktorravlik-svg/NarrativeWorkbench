"""Server-side manuscript export (Phase 6 Compile/Export).

Renders the structured model from ``AnalyticsMixin.compile_branch()`` into
Markdown, plain text, standalone HTML (mistune, already a core dependency)
and EPUB (stdlib ``zipfile`` — no EbookLib). Raw HTML in manuscript prose is
escaped before mistune so exported files cannot carry script/style payloads;
EPUB chapters are normalized to well-formed XHTML and every document is
parsed with ElementTree before packaging (a malformed EPUB opens nowhere).
Export is read-only: it never mutates manuscript, Canon or branch state.
"""
import io
import os
import re
from datetime import datetime, timezone
import uuid
import zipfile
from html import escape as _html_escape
from xml.etree import ElementTree as ET

import mistune

EXPORT_FORMATS = ("md", "txt", "html", "epub", "docx", "pdf")
EXPORT_PRESETS = {
    "beta_readers": {
        "label": "Для бета-ридеров",
        "description": ("Accepted manuscript in Markdown with draft placeholders "
                        "for missing scenes; no provenance summary."),
        "format": "md",
        "mode": "accepted",
        "include_titles": True,
        "mark_missing": True,
        "expand_mentions": False,
        "scene_separator": "\n\n***\n\n",
        "include_provenance": False,
    },
    "manuscript": {
        "label": "Рукопись",
        "description": ("Clean accepted manuscript in HTML for print/review; "
                        "scene titles only, missing scenes stay silent."),
        "format": "html",
        "mode": "accepted",
        "include_titles": True,
        "mark_missing": False,
        "expand_mentions": False,
        "scene_separator": "\n\n***\n\n",
        "include_provenance": False,
    },
    "epub_reader": {
        "label": "Читалка EPUB",
        "description": ("Accepted manuscript as EPUB 3 for e-readers and reading "
                        "apps, with @mentions expanded to display names."),
        "format": "epub",
        "mode": "accepted",
        "include_titles": True,
        "mark_missing": False,
        "expand_mentions": True,
        "scene_separator": "\n\n***\n\n",
        "include_provenance": False,
    },
    "full_story_bible": {
        "label": "Full Story Bible",
        "description": ("Latest Candidates (accepted included) as Markdown with "
                        "draft placeholders and a companion provenance summary."),
        "format": "md",
        "mode": "latest",
        "include_titles": True,
        "mark_missing": True,
        "expand_mentions": True,
        "scene_separator": "\n\n***\n\n",
        "include_provenance": True,
    },
}

# Explicit profile name required by the Phase 6 plan wording ("Clean
# Manuscript" vs "Full Story Bible"). "manuscript" above is the Clean
# Manuscript profile under its UI-facing preset key.
EXPORT_PRESET_ALIASES = {"clean_manuscript": "manuscript"}

_CONTENT_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "epub": "application/epub+zip",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "zip": "application/zip",
}

_FILENAME_SAFE_RE = re.compile(r"[^\\w-]+", re.UNICODE)
_CODE_FENCE_RE = re.compile(r"(```.*?```)", re.DOTALL)


def list_export_presets():
    """Catalog of one-click export presets."""
    return [
        {"key": key, "label": value["label"],
         "description": value["description"], "format": value["format"],
         "mode": value["mode"], "include_titles": value["include_titles"],
         "mark_missing": value["mark_missing"],
         "expand_mentions": value["expand_mentions"],
         "scene_separator": value["scene_separator"],
         "include_provenance": value["include_provenance"]}
        for key, value in EXPORT_PRESETS.items()
    ]


def resolve_export_preset(preset):
    """Return ``(canonical_key, preset_dict)``; aliases resolve first."""
    if not isinstance(preset, str) or not preset.strip():
        raise ValueError("preset is required")
    key = EXPORT_PRESET_ALIASES.get(preset.strip(), preset.strip())
    if key not in EXPORT_PRESETS:
        raise ValueError("unknown export preset: " + preset.strip())
    return key, dict(EXPORT_PRESETS[key])


def safe_export_filename(title, fmt):
    """Stable, Unicode-safe and Windows-reserved-name-safe download filename."""
    base = _FILENAME_SAFE_RE.sub("-", str(title or "manuscript")).strip("-_. ")
    base = base[:80].strip("-_. ") or "manuscript"
    reserved = {"con", "prn", "aux", "nul"} | {
        prefix + str(index) for prefix in ("com", "lpt") for index in range(1, 10)}
    if base.casefold() in reserved:
        base = "_" + base
    return base + "." + fmt


def _missing_marker(item):
    title = (item.get("title") or "Untitled").strip()
    return ("<!-- NovelForge: no accepted text yet for \"" + title + "\" -->"
            if item.get("target_type") == "scene"
            else "[NovelForge: no text yet for \"" + title + "\"]")


def _scene_blocks(model, chapter):
    """Return ``(kind, heading, content)`` blocks for one chapter."""
    separator = (model.get("scene_separator") or "\n\n***\n\n").strip()
    blocks = []
    if chapter.get("content"):
        return [("chapter", chapter.get("title", ""), chapter["content"])]
    wrote = False
    for scene in chapter.get("scenes", []):
        content = scene.get("content")
        if not content:
            if model.get("mark_missing"):
                blocks.append(("missing", scene.get("title", ""),
                               _missing_marker({
                                   "target_type": "scene",
                                   "title": scene.get("title", "")})))
            continue
        if wrote and separator:
            blocks.append(("separator", "", separator))
        blocks.append(("scene", scene.get("title", ""), content))
        wrote = True
    if not blocks and model.get("mark_missing"):
        blocks.append(("chapter_missing", chapter.get("title", ""),
                       "[NovelForge: no text yet for chapter \""
                       + (chapter.get("title") or "Chapter").strip() + "\"]"))
    return blocks


def _freeform_blocks(model):
    blocks = []
    for document in model.get("documents", []):
        if document.get("content"):
            blocks.append(("document", document.get("title", ""),
                           document["content"]))
        elif model.get("mark_missing"):
            blocks.append(("missing", document.get("title", ""),
                           _missing_marker({
                               "target_type": "document",
                               "title": document.get("title", "")})))
    return blocks


def build_markdown(model):
    """Render the compile model as Markdown (accepted/latest/freeform)."""
    parts = []
    titles = bool(model.get("include_titles", True))
    if model.get("mode") == "freeform":
        if titles and model.get("title"):
            parts.append("# " + model["title"])
        for _kind, heading, content in _freeform_blocks(model):
            if titles and heading:
                parts.append("## " + heading)
            parts.append(content)
        return "\n\n".join(parts) + "\n"
    if titles and model.get("title"):
        parts.append("# " + model["title"])
    for book in model.get("books", []):
        if titles:
            parts.append("## " + (book.get("title") or "Book"))
        for chapter in book.get("chapters", []):
            if titles:
                parts.append("### " + (chapter.get("title") or "Chapter"))
            for kind, heading, content in _scene_blocks(model, chapter):
                if kind == "scene" and titles and heading:
                    parts.append("#### " + heading)
                parts.append(content)
    return "\n\n".join(parts) + "\n"


def _strip_markdown_segment(segment):
    segment = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", segment)
    segment = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", segment)
    segment = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", segment)
    segment = re.sub(r"(?m)^\s*> ?(.*)$", r"\1", segment)
    segment = re.sub(r"(?m)^\s*(?:[-*+]|\d+\.)\s+", "", segment)
    segment = segment.replace("**", "").replace("__", "")
    segment = segment.replace("*", "").replace("_", "").replace("`", "")
    segment = re.sub(r"(?m)^\s*(?:---|\*\*\*|___)\s*$", "", segment)
    segment = re.sub(r"<[^>]+>", "", segment)
    return segment


def markdown_to_plain_text(markdown):
    """Strip Markdown syntax for ``.txt`` export (code fences kept verbatim)."""
    chunks = _CODE_FENCE_RE.split(markdown or "")
    out = []
    for index, chunk in enumerate(chunks):
        if index % 2 == 1:
            body = chunk[3:]
            newline = body.find("\n")
            out.append(body[newline + 1:-3] if newline >= 0 else body[:-3])
        else:
            out.append(_strip_markdown_segment(chunk))
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


_RUBY_PLAIN_TEXT = r"(?:(?!</?(?:ruby|rt|rp)>)[^<])*"
_RUBY_SEQUENCE_RE = re.compile(
    r"<ruby>(?:%s|<rp>%s</rp>|<rt>%s</rt>)*?</ruby>"
    % (_RUBY_PLAIN_TEXT, _RUBY_PLAIN_TEXT, _RUBY_PLAIN_TEXT),
    re.IGNORECASE,
)
_RUBY_UNSAFE_RE = re.compile(
    r"\bon\w+\s*=|\bstyle\s*=|\bhref\s*=|\bsrc\s*=|javascript:", re.IGNORECASE)


def _validated_ruby_sequences(text):
    sequences = []
    for match in _RUBY_SEQUENCE_RE.finditer(text or ""):
        sequence = match.group(0)
        if not re.search(r"<rt>(?:(?!</?(?:ruby|rt|rp)>)[^<])*?</rt>",
                         sequence, re.IGNORECASE):
            continue
        if _RUBY_UNSAFE_RE.search(sequence):
            continue
        sequences.append(sequence)
    return sequences


def _escape_raw_html_outside_code(markdown):
    """Escape raw HTML in prose so mistune cannot emit script/style/embed.

    Fenced code blocks pass through untouched (their content is literal).
    Phase 7 furigana/pinyin: a strict ruby sequence (balanced rt/rp,
    plain-text segments, no attributes/handlers) is the single narrow
    exception — it is restored to real markup after escaping so HTML and
    EPUB exports carry the reading annotation; every other raw tag stays
    escaped text.
    """
    chunks = _CODE_FENCE_RE.split(markdown or "")
    for index in range(0, len(chunks), 2):
        chunk = chunks[index]
        placeholders = []
        for sequence in _validated_ruby_sequences(chunk):
            placeholder = "\uE000NF_RUBY_%d\uE001" % len(placeholders)
            placeholders.append((placeholder, sequence))
            chunk = chunk.replace(sequence, placeholder)
        chunk = _html_escape(chunk, quote=False)
        for placeholder, sequence in placeholders:
            chunk = chunk.replace(placeholder, sequence)
        chunks[index] = chunk
    return "".join(chunks)


class _SafeExportRenderer(mistune.HTMLRenderer):
    """Mistune renderer that strips active and local-file URL schemes."""

    @staticmethod
    def _safe_url(url, image=False):
        if not isinstance(url, str) or not url or any(ord(ch) < 0x20 for ch in url):
            return False
        clean = url.strip()
        if clean.startswith("#"):
            return True
        try:
            from urllib.parse import urlsplit
            parsed = urlsplit(clean)
        except ValueError:
            return False
        scheme = parsed.scheme.lower()
        allowed = ("http", "https") if image else ("http", "https", "mailto")
        return scheme in allowed and bool(parsed.netloc if scheme in ("http", "https") else parsed.path)

    def link(self, text, url, title=None):
        if not self._safe_url(url):
            return text
        return super().link(text, url, title)

    def image(self, text, url, title=None):
        if not self._safe_url(url, image=True):
            return text
        return super().image(text, url, title)


_SAFE_EXPORT_MARKDOWN = mistune.create_markdown(
    renderer=_SafeExportRenderer(escape=False),
    plugins=["table", "strikethrough"],
)


def markdown_to_html_body(markdown):
    """Render safe Markdown; only http(s), mailto and fragment links survive."""
    return _SAFE_EXPORT_MARKDOWN(_escape_raw_html_outside_code(markdown or ""))


_HTML_CSS = """body { font-family: Georgia, serif; line-height: 1.7; max-width: 42em; margin: 2em auto; padding: 0 1em; color: #111; }
h1, h2, h3, h4 { line-height: 1.3; }
pre { overflow-x: auto; white-space: pre-wrap; }
code { font-family: Consolas, monospace; font-size: 0.92em; }
blockquote { border-left: 3px solid #999; margin-left: 0; padding-left: 1em; color: #444; }
table { border-collapse: collapse; }
th, td { border: 1px solid #bbb; padding: 0.3em 0.6em; text-align: left; vertical-align: top; }
"""


def build_html(model):
    """Render the compile model as a standalone printable HTML document."""
    title = _html_escape(model.get("title") or "Untitled manuscript")
    body = markdown_to_html_body(build_markdown(model))
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"utf-8\">\n<title>" + title + "</title>\n"
            "<style>\n" + _HTML_CSS + "</style>\n</head>\n<body>\n"
            + body + "\n</body>\n</html>\n")


def provenance_summary_markdown(model):
    """Companion authorship map (never injected into manuscript text)."""
    lines = ["# Provenance summary", "",
             "Chain-aware origin of every exported draft "
             "(server mirror of the UI provenance badges).", ""]
    provenance = model.get("provenance") or {}
    total = 0
    for target_type in ("scene", "chapter", "freeform"):
        entries = provenance.get(target_type) or {}
        if not entries:
            continue
        lines.append("## " + target_type)
        lines.append("")
        for _uid, entry in sorted(entries.items()):
            total += 1
            heading = entry.get("title") or entry.get("draft_uid") or "?"
            lines.append("- " + heading + " — " + entry.get("tag", "[?]")
                         + " " + entry.get("description", "")
                         + " · source_type: " + (entry.get("source_type") or "—")
                         + " · draft: " + (entry.get("draft_uid") or "?")
                         + " · v" + str(entry.get("version_no") or "?"))
        lines.append("")
    if not total:
        lines.append("No exported drafts recorded.")
        lines.append("")
    counts = {}
    for entries in provenance.values():
        for entry in (entries or {}).values():
            counts[entry.get("kind", "unknown")] = \
                counts.get(entry.get("kind", "unknown"), 0) + 1
    lines.append("## Summary")
    lines.append("")
    for kind in ("mixed", "ai", "import", "human", "unknown"):
        if counts.get(kind):
            lines.append("- " + kind + ": " + str(counts[kind]))
    lines.append("")
    return "\n".join(lines)


_XHTML_DOCTYPE = ('<?xml version="1.0" encoding="utf-8"?>\n'
                  '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
                  '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n')
_VOID_CLOSE_RE = re.compile(
    r"<(br|hr|img|meta|link|input|col|area|base|wbr)\b(?![^>]*\/>)([^>]*)>",
    re.IGNORECASE)
# Bare & in text/attributes that is not already an entity reference.
_BARE_AMP_RE = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)")


def _to_xhtml_fragment(html_fragment):
    """Normalize mistune HTML to well-formed XHTML.

    mistune output is already tag-balanced; the remaining XHTML hazards are
    void elements without self-closing slashes (``<br>``/``<hr>``) and bare
    ampersands. Raw ``<`` in text cannot occur: prose raw HTML is escaped
    before rendering and mistune escapes text nodes itself.
    """
    text = html_fragment or ""
    text = _VOID_CLOSE_RE.sub(r"<\1\2 />", text)
    text = _BARE_AMP_RE.sub("&amp;", text)
    return text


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



def _docx_add_hyperlink(paragraph, text, url):
    """Add a safe external hyperlink run to a python-docx paragraph."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT

    relationship = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "365F91")
    properties.append(color)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    properties.append(underline)
    run.append(properties)
    node = OxmlElement("w:t")
    node.text = text
    run.append(node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _docx_inline(paragraph, nodes, inherited=None):
    """Render supported Markdown inline AST nodes without interpreting raw HTML."""
    from docx.shared import Pt

    inherited = dict(inherited or {})
    for node in nodes or []:
        kind = node.get("type")
        if kind == "text":
            run = paragraph.add_run(node.get("raw", ""))
            run.bold = inherited.get("bold", False)
            run.italic = inherited.get("italic", False)
            run.underline = inherited.get("underline", False)
        elif kind == "codespan":
            run = paragraph.add_run(node.get("raw", ""))
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        elif kind in ("strong", "emphasis", "strikethrough"):
            flags = dict(inherited)
            if kind == "strong":
                flags["bold"] = True
            elif kind == "emphasis":
                flags["italic"] = True
            else:
                flags["strike"] = True
            before = len(paragraph.runs)
            _docx_inline(paragraph, node.get("children"), flags)
            if kind == "strikethrough":
                for run in paragraph.runs[before:]:
                    run.font.strike = True
        elif kind == "link":
            label = "".join(_docx_plain_inline(node.get("children", [])))
            url = str((node.get("attrs") or {}).get("url") or "")
            if url.startswith(("https://", "http://", "mailto:")):
                _docx_add_hyperlink(paragraph, label, url)
            else:
                paragraph.add_run(label)
        elif kind in ("softbreak", "linebreak"):
            paragraph.add_run().add_break()
        elif kind == "image":
            paragraph.add_run("".join(_docx_plain_inline(node.get("children", []))))


def _docx_plain_inline(nodes):
    for node in nodes or []:
        if node.get("type") in ("text", "codespan"):
            yield node.get("raw", "")
        elif node.get("type") in ("strong", "emphasis", "strikethrough", "link", "image"):
            yield from _docx_plain_inline(node.get("children", []))
        elif node.get("type") in ("softbreak", "linebreak"):
            yield "\n"


def _docx_add_blocks(document, nodes, depth=0):
    """Render Markdown block AST: headings, paragraphs, lists, quotes, code, tables."""
    from docx.shared import Pt

    for node in nodes or []:
        kind = node.get("type")
        if kind == "blank_line":
            continue
        if kind == "heading":
            level = max(1, min(4, int((node.get("attrs") or {}).get("level", 1))))
            paragraph = document.add_heading(level=level)
            _docx_inline(paragraph, node.get("children"))
        elif kind in ("paragraph", "block_text"):
            paragraph = document.add_paragraph()
            _docx_inline(paragraph, node.get("children"))
        elif kind == "block_quote":
            _docx_add_blocks(document, node.get("children"), depth + 1)
            if document.paragraphs:
                document.paragraphs[-1].style = "Quote"
        elif kind == "list":
            ordered = bool((node.get("attrs") or {}).get("ordered"))
            style = "List Number" if ordered else "List Bullet"
            for item in node.get("children", []):
                paragraph = document.add_paragraph(style=style)
                paragraph.paragraph_format.left_indent = Pt(18 * (depth + 1))
                for child in item.get("children", []):
                    if child.get("type") in ("block_text", "paragraph"):
                        _docx_inline(paragraph, child.get("children"))
                    elif child.get("type") == "list":
                        _docx_add_blocks(document, [child], depth + 1)
                    else:
                        _docx_add_blocks(document, [child], depth + 1)
        elif kind == "block_code":
            paragraph = document.add_paragraph(style="No Spacing")
            run = paragraph.add_run(node.get("raw", "").rstrip("\n"))
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        elif kind == "thematic_break":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(5)
            paragraph.paragraph_format.space_after = Pt(5)
            run = paragraph.add_run("＊ ＊ ＊")
            run.italic = True
        elif kind == "table":
            children = node.get("children", [])
            rows = [child for child in children if child.get("type") == "table_head"] + [
                child for child in children if child.get("type") == "table_body"
            ]
            matrix = []
            for row_group in rows:
                if row_group.get("type") == "table_head":
                    matrix.append(row_group.get("children", []))
                else:
                    for row in row_group.get("children", []):
                        matrix.append(row.get("children", []))
            if matrix:
                columns = max(len(row) for row in matrix)
                table = document.add_table(rows=len(matrix), cols=columns)
                table.style = "Table Grid"
                for ri, row in enumerate(matrix):
                    for ci, cell_node in enumerate(row):
                        cell = table.cell(ri, ci)
                        cell.text = ""
                        paragraph = cell.paragraphs[0]
                        _docx_inline(paragraph, cell_node.get("children"))
                        if ri == 0:
                            for run in paragraph.runs:
                                run.bold = True


def build_docx(model):
    """Build an editable DOCX manuscript from the same read-only Markdown compile."""
    try:
        from docx import Document
        from docx.shared import Inches, Pt
    except ImportError as exc:
        raise RuntimeError(
            "DOCX export requires python-docx; install NovelForge's standard dependencies."
        ) from exc

    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)

    normal = document.styles["Normal"]
    normal.font.name = "Georgia"
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.25
    for style_name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2",
                       "Heading 3", "Heading 4", "Quote"):
        try:
            style = document.styles[style_name]
            style.font.name = "Georgia"
            style._element.rPr.rFonts.set(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia",
                "Georgia")
        except (KeyError, AttributeError):
            pass

    markdown = build_markdown(model)
    ast = mistune.create_markdown(
        renderer="ast", plugins=["table", "strikethrough", "url"]
    )(markdown)
    _docx_add_blocks(document, ast)

    properties = document.core_properties
    properties.title = str(model.get("title") or "Untitled manuscript")
    properties.author = str(model.get("author") or "NovelForge")
    properties.subject = "Manuscript exported from NovelForge"
    language = model.get("language") or model.get("output_lang") or "en"
    if isinstance(language, str) and re.fullmatch(
            r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language.strip()):
        properties.language = language.strip()
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_font_path():
    """Find an embeddable Unicode TTF; users can override with NOVELFORGE_PDF_FONT."""
    configured = os.environ.get("NOVELFORGE_PDF_FONT", "").strip()
    candidates = [configured] if configured else []
    candidates.extend([
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ])
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    raise RuntimeError(
        "PDF export needs a Unicode TrueType font. Install DejaVu Sans, Noto Sans "
        "or Arial, or set NOVELFORGE_PDF_FONT to a .ttf file."
    )


def _pdf_inline(nodes):
    """Convert the safe Mistune inline AST to ReportLab paragraph markup."""
    out = []
    for node in nodes or []:
        kind = node.get("type")
        if kind == "text":
            out.append(_html_escape(str(node.get("raw", ""))))
        elif kind == "codespan":
            out.append('<font name="NFMono" backColor="#f0f0f0">'
                       + _html_escape(str(node.get("raw", ""))) + "</font>")
        elif kind in ("strong", "emphasis", "strikethrough"):
            tag = {"strong": "b", "emphasis": "i", "strikethrough": "strike"}[kind]
            out.append("<" + tag + ">" + _pdf_inline(node.get("children")) + "</" + tag + ">")
        elif kind == "link":
            label = _pdf_inline(node.get("children"))
            url = str((node.get("attrs") or {}).get("url") or "")
            if url.startswith(("https://", "http://", "mailto:")):
                out.append('<link href="' + _html_escape(url, quote=True) + '">'
                           + label + "</link>")
            else:
                out.append(label)
        elif kind in ("softbreak", "linebreak"):
            out.append("<br/>")
        elif kind == "image":
            out.append(_pdf_inline(node.get("children")))
    return "".join(out)


def build_pdf(model):
    """Build a paginated, Unicode-font-embedded PDF from the canonical Markdown compile."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (
            HRFlowable, ListFlowable, ListItem, PageBreak, Paragraph,
            Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PDF export requires ReportLab; install NovelForge's standard dependencies."
        ) from exc

    markdown = build_markdown(model)
    font_path = _pdf_font_path()
    try:
        font = TTFont("NFBody", font_path)
    except Exception as exc:
        raise RuntimeError("Could not load PDF TrueType font: " + font_path) from exc
    unsupported = sorted({
        char for char in markdown
        if char not in "\n\r\t" and ord(char) not in font.face.charToGlyph
    })
    if unsupported:
        sample = " ".join("U+%04X" % ord(char) for char in unsupported[:12])
        raise RuntimeError(
            "The configured PDF font does not cover all manuscript characters "
            + sample + ". Set NOVELFORGE_PDF_FONT to a suitable Unicode .ttf font."
        )
    if "NFBody" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(font)
        pdfmetrics.registerFontFamily(
            "NFBody", normal="NFBody", bold="NFBody", italic="NFBody", boldItalic="NFBody"
        )
        if "NFMono" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("NFMono", font_path))

    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "NFBodyStyle", parent=styles["BodyText"], fontName="NFBody",
        fontSize=10.5, leading=15, alignment=TA_LEFT, spaceAfter=7,
        allowWidows=0, allowOrphans=0,
    )
    heading_styles = {
        1: ParagraphStyle("NFH1", parent=styles["Title"], fontName="NFBody",
                          fontSize=23, leading=28, spaceAfter=15),
        2: ParagraphStyle("NFH2", parent=styles["Heading1"], fontName="NFBody",
                          fontSize=17, leading=22, spaceBefore=15, spaceAfter=9),
        3: ParagraphStyle("NFH3", parent=styles["Heading2"], fontName="NFBody",
                          fontSize=14, leading=18, spaceBefore=10, spaceAfter=7),
        4: ParagraphStyle("NFH4", parent=styles["Heading3"], fontName="NFBody",
                          fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=5),
    }
    quote_style = ParagraphStyle(
        "NFQuote", parent=body, leftIndent=12, borderColor=colors.HexColor("#a0a0a0"),
        borderWidth=1, borderPadding=6, textColor=colors.HexColor("#444444"),
    )
    code_style = ParagraphStyle(
        "NFCode", parent=body, fontName="NFMono", fontSize=8.5, leading=11,
        leftIndent=8, rightIndent=8, backColor=colors.HexColor("#f3f3f3"),
        borderPadding=6, spaceBefore=4, spaceAfter=8,
    )

    ast = mistune.create_markdown(
        renderer="ast", plugins=["table", "strikethrough", "url"]
    )(markdown)
    story = []
    chapter_seen = False

    def inline_paragraph(nodes, style=body):
        return Paragraph(_pdf_inline(nodes), style)

    for node in ast:
        kind = node.get("type")
        if kind == "blank_line":
            continue
        if kind == "heading":
            level = max(1, min(4, int((node.get("attrs") or {}).get("level", 1))))
            if level == 3 and chapter_seen:
                story.append(PageBreak())
            if level == 3:
                chapter_seen = True
            story.append(Paragraph(_pdf_inline(node.get("children")), heading_styles[level]))
        elif kind in ("paragraph", "block_text"):
            story.append(inline_paragraph(node.get("children")))
        elif kind == "block_quote":
            quoted = []
            for child in node.get("children", []):
                if child.get("type") in ("paragraph", "block_text"):
                    quoted.append(inline_paragraph(child.get("children"), quote_style))
                elif child.get("type") == "block_code":
                    quoted.append(Preformatted(child.get("raw", "").rstrip("\n"), code_style))
            if quoted:
                story.extend(quoted)
        elif kind == "block_code":
            story.append(Preformatted(node.get("raw", "").rstrip("\n"), code_style))
        elif kind == "list":
            items = []
            for item in node.get("children", []):
                item_parts = []
                for child in item.get("children", []):
                    if child.get("type") in ("block_text", "paragraph"):
                        item_parts.append(inline_paragraph(child.get("children")))
                    elif child.get("type") == "block_code":
                        item_parts.append(Preformatted(child.get("raw", "").rstrip("\n"), code_style))
                if item_parts:
                    items.append(ListItem(item_parts, leftIndent=10))
            if items:
                ordered = bool((node.get("attrs") or {}).get("ordered"))
                story.append(ListFlowable(
                    items, bulletType="1" if ordered else "bullet",
                    start="1", leftIndent=20, bulletFontName="NFBody",
                    bulletFontSize=9, spaceAfter=7,
                ))
        elif kind == "thematic_break":
            story.extend([Spacer(1, 4), HRFlowable(width="100%", thickness=0.6,
                                                  color=colors.HexColor("#999999")),
                          Spacer(1, 8)])
        elif kind == "table":
            matrix = []
            for group in node.get("children", []):
                if group.get("type") == "table_head":
                    matrix.append([inline_paragraph(cell.get("children")) for cell in group.get("children", [])])
                elif group.get("type") == "table_body":
                    for row in group.get("children", []):
                        matrix.append([inline_paragraph(cell.get("children")) for cell in row.get("children", [])])
            if matrix:
                table = Table(matrix, repeatRows=1, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("FONTNAME", (0, 0), (-1, -1), "NFBody"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#aab2bc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.extend([table, Spacer(1, 8)])

    title = str(model.get("title") or "Untitled manuscript")
    author = str(model.get("author") or "NovelForge")
    buffer = io.BytesIO()

    def draw_page(canvas, doc):
        canvas.saveState()
        width, height = A4
        canvas.setFont("NFBody", 8)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(18 * mm, height - 12 * mm, title[:100])
        canvas.setStrokeColor(colors.HexColor("#c5c5c5"))
        canvas.setLineWidth(0.4)
        canvas.line(18 * mm, height - 15 * mm, width - 18 * mm, height - 15 * mm)
        canvas.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)
        canvas.drawRightString(width - 18 * mm, 9 * mm, "Page " + str(doc.page))
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=22 * mm, bottomMargin=21 * mm,
        title=title, author=author, subject="Manuscript exported from NovelForge",
    )
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return buffer.getvalue()

def _provenance_counts(model):
    counts = {}
    provenance = model.get("provenance") or {}
    for entries in provenance.values():
        for entry in (entries or {}).values():
            kind = entry.get("kind", "unknown")
            counts[kind] = counts.get(kind, 0) + 1
    return counts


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
