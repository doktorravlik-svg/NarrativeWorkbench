# Third-party notices

These files are unmodified browser distributions. Marked and DOMPurify are extracted from
the exact npm package tarballs; AutumnNote Plus assets are taken from the upstream
`autumnnote-plus` npm package (`dist/autumnnote.umd.js`, `dist/autumnnote.css`,
`dist/i18n/de.umd.js`, `dist/i18n/fr.umd.js`, `dist/i18n/es.umd.js`, `dist/i18n/id.umd.js`,
`dist/i18n/ja.umd.js`, `dist/i18n/ko.umd.js`, `dist/i18n/vi.umd.js`, `dist/i18n/zh.umd.js`),
plus the community `ru.umd.js`/`uk.umd.js` translations, which upstream does not ship. For packages published with npm SRI metadata
(marked, dompurify) the tarball's SHA-512 Subresource Integrity value was compared with the
official npm registry metadata before extraction; for autumnnote-plus the npm SRI/tarball
fields are intentionally left empty in `vendor-manifest.json` because no npm SRI value is
published for these assets.
Exact asset SHA-256 hashes and byte sizes are recorded in `vendor-manifest.json`.

## AutumnNote Plus 4.3.1

- Upstream: https://github.com/habibiahmada/autumnnote-plus
- Package assets: `dist/autumnnote.umd.js`, `dist/autumnnote.css`, `dist/i18n/de.umd.js`, `dist/i18n/fr.umd.js`, `dist/i18n/es.umd.js`, `dist/i18n/id.umd.js`, `dist/i18n/ja.umd.js`, `dist/i18n/ko.umd.js`, `dist/i18n/vi.umd.js`, `dist/i18n/zh.umd.js`
- Community locales (not shipped by upstream): `ru.umd.js`, `uk.umd.js`
- License: MIT; see `LICENSE-AutumnNote-MIT.txt`.
- Unofficial fork of Autumn Note 3.1.0 by Minh Pham, maintained by Habibi Ahmad Aziz.
- Security fixes: re-parse XSS, HTML drag-and-drop sanitization, Markdown export, quadratic regexes.
- Russian (`ru.umd.js`) and Ukrainian (`uk.umd.js`) locales are community translations with
  full key parity with the built-in English locale. The upstream French locale omits five
  keys, Spanish (`es.umd.js`) omits two (`iconDialog.color`, `iconDialog.categories.popular`),
  and Indonesian (`id.umd.js`) omits one (`iconDialog.categories.media`); `app.js` fills all
  of them from English at registration time.
- Local layout: upstream locales (`de`, `fr`, `es`, `id`, `ja`, `ko`, `vi`, `zh`) and the
  community `ru`/`uk` translations live in `vendor/i18n/<code>.umd.js`; the editor core stays
  in `vendor/` (`autumnnote.umd.js`, `autumnnote.css`).

## Marked 18.4.0

- Upstream: https://github.com/markedjs/marked
- Package asset: `package/lib/marked.umd.js`
- License: MIT; see `LICENSE-Marked-MIT.txt`.

## DOMPurify 3.5.1

- Upstream: https://github.com/cure53/DOMPurify
- Package asset: `package/dist/purify.min.js`
- Dual license: MPL-2.0 OR Apache-2.0; see both accompanying license files.

## SortableJS 1.15.7

- Upstream: https://github.com/SortableJS/Sortable
- Package asset: `package/Sortable.min.js` (single standalone UMD bundle, zero transitive dependencies)
- License: MIT; see `LICENSE-SortableJS-MIT.txt`.
- The tarball's npm SRI sha512 was verified against the official npm registry metadata
  before extraction. The file is lazy-loaded only when the Corkboard writing view is
  first opened (`modules/corkboard.js`); it is never requested at cold start.

## Lucide 1.92.0 (SVG sprite)

- Upstream: https://github.com/lucide-icons/lucide
- Asset: `vendor/icons.svg` — custom SVG sprite assembled from 41 individual Lucide SVG assets (menu, chevron-left/right/up/down, x, circle-check, circle-x, info, settings, refresh-ccw, save, pencil, plus, minus, copy, download, upload, trash, search, funnel, layout-grid, list, book-open, file-text, users, user, circle-user, eye, eye-off, link, play, circle-stop, zap, sparkles, shield, lock, anchor, star, clock, maximize).
- Source URLs: https://raw.githubusercontent.com/lucide-icons/lucide/main/icons/<name>.svg
- License: ISC; see `LICENSE-Lucide-ISC.txt`.
- Asset SHA-256: 35b282171f4a15a0c0f7d8c26092b11732387cbbc6dc18450ba0eafab3a53ea9 (11897 bytes).
- Single standalone file, zero transitive dependencies, no eval/new Function, no JS-injected CSS. Loaded eagerly (under 50 KB raw budget).

## Web Fonts (CSS font-face declarations in style.css)

### Literata (SIL Open Font License 1.1)
- Upstream: https://github.com/google/fonts/tree/main/ofl/literata
- Font family used for: editor text (`--ed-font`), display headings (`--font-display`), serif stack (`--font-serif`)
- CSS: `@font-face` with `local()` references in `style.css` section "1b. Web Font Faces"
- Downloadable WOFF2 files: not yet served; will be added to `vendor/fonts/` and registered in `vendor-manifest.json` + `_STATIC_FILES` after the accessibility audit
- License: SIL Open Font License 1.1; see https://scripts.sil.org/OFL

### Inter (SIL Open Font License 1.1)
- Upstream: https://github.com/rsms/inter
- Font family used for: UI sans-serif (`--font-sans`)
- CSS: `@font-face` with `local()` references in `style.css` section "1b. Web Font Faces"
- Downloadable WOFF2 files: not yet served; will be added to `vendor/fonts/` and registered in `vendor-manifest.json` + `_STATIC_FILES` after the accessibility audit
- License: SIL Open Font License 1.1; see https://scripts.sil.org/OFL

### Atkinson Hyperlegible Next (SIL Open Font License 1.1)
- Upstream: https://brailleinstitute.org/atkinson-hyperlegible-font/
- Font family used for: accessibility-optimized reading (after accessibility audit)
- CSS: `@font-face` with `local()` references in `style.css` section "1b. Web Font Faces"
- Downloadable WOFF2 files: not yet served; pending accessibility audit before deployment
- License: SIL Open Font License 1.1; see https://scripts.sil.org/OFL
