# DOCX Export and Help Refresh — 2026-12-20

## DOCX export

Added .docx to the existing Compile / Export selector and the server's EXPORT_FORMATS. The /api/export route remains the single entry point and continues to compile the selected branch/mode/scope read-only.

### Rendering

- Source: same build_markdown(model) compile output used by Markdown, TXT, HTML and EPUB.
- Library: python-docx>=1.1.2, now a standard runtime dependency (not an optional extra), matching the always-visible DOCX selector.
- Template: Georgia 11 pt, 1.25 line spacing, 0.8-inch top/bottom and 1-inch side margins.
- Markdown mapping: H1–H4 to Word heading styles; paragraphs; bold, italic and strikethrough; safe http/https/mailto links; ordered and unordered lists; blockquotes; tables; code blocks; thematic breaks as scene separators.
- Unicode: preserves Cyrillic and Japanese text in the document content; uses Georgia as the requested font family with East Asia font mapping. Actual glyph availability depends on fonts installed on the reader's system.
- Core properties: title, author and validated language (language / output_lang, English fallback).
- Provenance: when selected, DOCX and provenance-summary.md are packaged in ZIP. Provenance is not inserted into the manuscript body.
- Safety: raw HTML is not interpreted as Word markup; links are only emitted for http://, https:// and mailto: targets.
- Canon/branch safety: export uses the existing compile route and does not accept Candidates, modify Canon or write branch state.

### Regression tests

tests/test_docx_export.py checks:
- DOCX can be opened by python-docx;
- heading hierarchy and representative manuscript content;
- Cyrillic and Japanese Unicode;
- lists, blockquote, table, code block and external link content;
- author and language core properties;
- provenance ZIP contains both the DOCX and provenance-summary.md.

The Playwright authoring UI test also checks that the DOCX option exists. Adapter CI installs python-docx and runs the new suite.

## Help and About refresh

Updated Help copy for all eight current locales: EN, RU, UK, DE, FR, JA, KO and ZH.

The updated sections now document:
- Character Arc fields as planning context and the explicit Canon Proposal review path;
- offline Lore name generation and the evidence-backed Dormant Entities / Last Seen audit;
- Author Voice Drift Check as report-only;
- current prose styles and specialized preset catalog;
- DOCX export and how provenance ZIP packaging works.

The English About section now lists Markdown, TXT, standalone HTML, EPUB and DOCX. It distinguishes provenance companion ZIP from the separate SQLite project backup and SillyTavern World Info JSON workflows.

## Remaining verification

- [x] Adapter CI `50652614590` passed on the latest docs/locale head, including the DOCX exporter suite and locale checks.
- [ ] Visual E2E `50652614548`: About/theme/DOCX selector, Block C and Character Arc tests passed; two existing fixture scenarios still time out waiting for Freeform document / Quick Idea Inbox DOM data.
- [ ] Open representative files in Microsoft Word and LibreOffice on Windows.
- [ ] Test a long DOCX for pagination, headings across pages, table width and scene separators.
- [ ] PDF remains the next export format; implement only with deliberate pagination, page numbering, headers/footers and embedded multilingual fonts.

### Additional Help coverage

The Help sections were expanded again in all eight locales to cover:
- Quick Idea Inbox: branch-local immutable Candidate capture, optional target link, search/filter/sort, Scene Note promotion, and archive/restore semantics.
- Author Notes Audit: explicit TODO/TBD/NEEDS_RESEARCH/[CHECK] markers and navigation receipts to the originating Scene or Freeform document; report-only behavior.
- Verified project backup: both buttons use the same integrity/foreign-key-checked SQLite online backup; restore is offline via CLI after closing the server.
