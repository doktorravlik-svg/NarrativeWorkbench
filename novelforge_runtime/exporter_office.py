"""DOCX/PDF export builders for NovelForge manuscript export (R3 split)."""
from __future__ import annotations

import io
import os
import re
import tempfile
from html import escape as _html_escape

import mistune

from .exporter_common import _missing_marker, _scene_blocks, build_markdown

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

    markdown = _xml10_safe_text(build_markdown(model))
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


def _xml10_safe_text(value):
    """Remove code points forbidden by XML 1.0 before ReportLab markup parsing."""
    text = str(value or "")
    return "".join(
        char for char in text
        if (ord(char) in (0x09, 0x0A, 0x0D)
            or 0x20 <= ord(char) <= 0xD7FF
            or 0xE000 <= ord(char) <= 0xFFFD
            or 0x10000 <= ord(char) <= 0x10FFFF)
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

    title = _xml10_safe_text(model.get("title") or "Untitled manuscript")
    author = _xml10_safe_text(model.get("author") or "NovelForge")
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

