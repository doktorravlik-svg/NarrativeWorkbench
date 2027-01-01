"""Shared export helpers/presets for NovelForge manuscript export (R3 split).

Contains format presets, filename/content-type helpers, markdown/plain/html
rendering, and provenance utilities used by format-specific builders.
"""
import re
from datetime import datetime, timezone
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

_FILENAME_SAFE_RE = re.compile(r"[^\w-]+", re.UNICODE)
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

def _provenance_counts(model):
    counts = {}
    provenance = model.get("provenance") or {}
    for entries in provenance.values():
        for entry in (entries or {}).values():
            kind = entry.get("kind", "unknown")
            counts[kind] = counts.get(kind, 0) + 1
    return counts
