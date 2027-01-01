# Brand, About, Theme and Export Audit — 2026-12-20

## 1. Naming decision

**Decision: keep NovelForge as the working / repository name for now. Do not perform a global rename.**

A quick public-web collision check shows that NovelForge is already used by multiple writing products and projects, including:

- MediaChance's commercial Windows writing suite: https://www.mediachance.com/novelforge/
- A separate product at https://www.novelforge.cc/
- A separate product at https://novelforge.studio/
- Multiple public code/package projects, including https://pypi.org/project/novelforge/

This is enough to say the name is crowded and potentially confusing; it is not a legal trademark clearance. A global rename now would also risk breaking Python imports, package metadata, SQLite/runtime paths, CLI commands, API strings, SillyTavern compatibility references, tests, docs, and user data.

**Temporary product descriptor:** NovelForge — Structured Fiction Authoring Desk.

Use the descriptor in explanatory copy only. Keep stable technical identifiers (novelforge_*, package name, database paths, API routes, schema IDs, compatibility shims) unchanged until a final name is selected and a migration plan is approved. Before choosing a public brand, do a proper trademark/domain/app-store search in target markets and check likely repository/package collisions.

## 2. English About copy

Added to Help → About NovelForge, using the existing safe textContent renderer:

> NovelForge is a local-first authoring workspace for long-form fiction. It brings manuscript structure, branch-aware drafting, candidate review, continuity tools, story planning, and configurable AI-assisted writing into one focused desk.
>
> The model proposes text; the author remains in control. Drafts and Candidates stay separate from the Accepted Manuscript and Canon until the author explicitly reviews and accepts or applies a change.
>
> Project data is managed by the local runtime and stored in SQLite. NovelForge can connect to a local KoboldCpp server or another compatible inference provider. If a remote provider is selected, the prompts and context sent for inference are subject to that provider's data-handling policies.
>
> Current manuscript exports: Markdown, plain text, standalone HTML, and EPUB. Exports that include a provenance summary are packaged as ZIP files. A full project backup is a separate SQLite database file; SillyTavern World Info is handled as a separate JSON import/export.
>
> NovelForge is actively developed. Some integrations and workflows may require additional local verification before production use.

The wording deliberately avoids claiming that all inference is offline or that remote providers never receive prompt context.

## 3. Color-system review

The previous accent/status tokens used very high OKLCH chroma values (for example, accent chroma around 0.39–0.48 and warning around 0.53). Those values can produce unnecessarily vivid highlights across dense authoring and review panels.

Added theme-refinement.css, loaded after the existing base and companion stylesheets and served through the explicit static-asset allowlist. It keeps the existing four theme choices and replaces only semantic color tokens:

- **Obsidian:** graphite surfaces, muted steel-blue accent, restrained sage success.
- **Paper:** neutral off-white surfaces, medium blue accent, quiet green success.
- **Sepia:** warm paper and brown ink, muted blue information, subdued olive/sage success.
- **OLED:** true black surfaces with the same restrained blue/green semantic language.

The intent follows common interface-design practice: color communicates state; it is not decoration or the only carrier of meaning. Text labels, icons, borders and focus outlines remain. The existing layout, typography, editor sheet settings and user theme selection are unchanged.

### Contrast spot-check

Calculated relative luminance contrast for the primary text, muted text and accent against their intended main surfaces:

| Theme | Primary text | Muted text | Accent |
|---|---:|---:|---:|
| Obsidian | 16.28:1 | 7.55:1 | 5.34:1 |
| Paper | 13.85:1 | 5.82:1 | 5.63:1 |
| Sepia | 10.95:1 | 6.22:1 | 5.26:1 |
| OLED | 18.76:1 | 9.70:1 | 6.88:1 |

These are token-level spot checks, not a complete WCAG audit of every control, hover state, third-party editor element, or screenshot. The new Playwright test checks stylesheet delivery, About copy and theme-token switching. Full responsive visual verification is still required.

## 4. Export inventory

### Manuscript export currently implemented

| Format | Purpose / behavior |
|---|---|
| Markdown .md | Best interchange/editable source format; preserves Markdown structure. |
| Plain text .txt | Lightweight text-only copy; Markdown syntax is stripped. |
| Standalone HTML .html | Single styled, printable/readable HTML file. |
| EPUB .epub | EPUB 3 package with chapter documents, navigation and table of contents. |
| DOCX .docx | Editable Word/LibreOffice manuscript with heading hierarchy, paragraphs, lists, quotations, tables, code and Unicode. |
| ZIP (companion) | When provenance is enabled for Markdown/TXT/HTML/DOCX, packages the manuscript plus provenance-summary.md. EPUB remains a single EPUB; provenance kinds are represented in its creator metadata. |

Separate data operations, not manuscript formats:

- Full project backup: verified SQLite .db download.
- SillyTavern World Info: separate JSON import/export.
- Prompt preset PNG and SillyTavern preset interchange are separate preset workflows.

Export compiles from the selected branch and selected mode (Accepted / Latest Candidates / Freeform). It is read-only; it does not accept Candidates or mutate Canon.

### EPUB metadata correction

The audit found three quality issues in EPUB package metadata:
1. Language was always hard-coded to en.
2. dcterms:modified was hard-coded to 2024-01-01.
3. The package identifier and NCX dtb:uid were generated independently.

The implementation now uses a validated language / output_lang model value (English fallback), current UTC modification time, and one shared unique identifier in both OPF and NCX. An optional author value is used as dc:creator, falling back to NovelForge. Regression tests cover these fields and the EPUB mimetype entry.

## 5. Recommended next export formats

Priority order:

1. **DOCX — implemented.** The read-only export route now generates editable Word/LibreOffice files from the same compiled manuscript. The standard dependency is python-docx; headings, paragraphs, emphasis, safe external links, lists, blockquotes, tables, code blocks, scene separators and Unicode are supported. Provenance-enabled DOCX is packaged with provenance-summary.md in ZIP. Regression tests verify openability, metadata and content.
2. **PDF — next.** Useful for fixed-layout reading, printing and review. It needs deliberate page layout, page numbering, headers/footers, chapter page breaks, margins, Unicode/Cyrillic font embedding and long-document tests. Do not implement as a naive text dump or claim print-ready output before those tests pass.
3. **Portable project archive (JSON/ZIP) — separate from manuscript export.** A documented, versioned interchange bundle should include hierarchy, branch snapshots, Candidate/Accepted pointers, Canon records, provenance and relevant project metadata, with validation and import preview. Do not confuse this with the SQLite backup.
4. **ODT / RTF — optional later.** Consider only if there is demonstrated user demand after DOCX; avoid expanding the format matrix before the main hand-off formats are reliable.

Do not add MOBI/AZW3 as a first-party target: EPUB is the appropriate reflowable ebook interchange target and can be converted by reader/publishing tools.

## 6. Verification still required

- [x] Adapter CI `50652614590` passed on the latest docs/locale head, including EPUB metadata, DOCX export and locale checks.
- [ ] Visual E2E `50652614548` ran: About/theme/DOCX selector, Block C and Character Arc checks passed, but two Author Notes Audit and Quick Idea Inbox fixture scenarios timed out waiting for expected DOM content.
- [ ] Manual screenshots at 1440, 1024, 768 and 390 px for all four themes.
- [ ] Open generated EPUB in at least two independent readers/validators (for example, Thorium and EPUBCheck).
- [ ] Windows local smoke test with the normal launcher and installed dependencies.
- [ ] DOCX needs Windows round-trip validation in Microsoft Word and LibreOffice, plus long-manuscript layout checks.
- [ ] PDF remains unimplemented and needs pagination, page numbers, headers/footers, chapter breaks and embedded Cyrillic/Unicode fonts.


## 7. DOCX implementation and Help refresh

DOCX is now exposed in the Compile / Export format selector and accepted by the same /api/export route. The exporter uses python-docx and builds from build_markdown(model), keeping branch selection, Accepted / Latest Candidates / Freeform scope and read-only guarantees consistent with the existing formats.

The document template uses Georgia 11 pt, 1.25 line spacing and one-inch side margins. Markdown headings become Word heading styles; inline emphasis and safe external hyperlinks, lists, blockquotes, tables, code blocks and thematic scene separators are rendered as editable Word content. Title, author and validated language are stored in core properties. The document does not embed source Candidate or Canon changes.

With provenance enabled, DOCX is packaged in a ZIP with provenance-summary.md; the summary remains outside the manuscript body. python-docx is now a standard dependency so the advertised option is available in ordinary installations.

Help was refreshed in EN/RU/UK/DE/FR/JA/KO/ZH. It now describes the offline Lore name generator, Dormant Entities audit, Character Arc → Canon Proposal review, report-only Author Voice Drift Check, style/preset catalog and DOCX behavior. The English About copy also lists DOCX and accurately distinguishes manuscript exports from project backup and SillyTavern World Info JSON workflows.

New regression coverage: tests/test_docx_export.py; the visual E2E checks the DOCX selector option. Word/LibreOffice Windows verification remains pending.
