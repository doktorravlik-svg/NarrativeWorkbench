"""Syntax-check the standalone authoring UI JavaScript asset with Node."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def _node(*args):
    """Run Node if available; return None when Node is not installed."""
    if NODE is None:
        return None
    return subprocess.run([NODE, *args], capture_output=True, text=True)
html = (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8")
css = (ROOT / "novelforge_runtime" / "web" / "style.css").read_text(encoding="utf-8")
companion_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "companion.js").read_text(encoding="utf-8")
style_policy_controls_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "style-policy-controls.js").read_text(encoding="utf-8")
synopsis_runner_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "synopsis-runner.js").read_text(encoding="utf-8")
scripts = [(ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "diff.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "api.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "dom.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "state.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "editor.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "agents.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "markdown.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "diagnostics-bootstrap.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "shortcuts.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "entities.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "mentions.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "canon.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "workspace.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "palette.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "continuity.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "details.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "statusboard.js").read_text(encoding="utf-8"), (ROOT / "novelforge_runtime" / "web" / "modules" / "writerblock.js").read_text(encoding="utf-8")]
assert scripts[0], "authoring UI app.js is empty"
modern_layer_css = (ROOT / "novelforge_runtime" / "web" / "modern-layer.css").read_text(encoding="utf-8")
assert "#inspectorPane .inspector-tabs" in modern_layer_css and "grid-template-columns:repeat(2,minmax(0,1fr))" in modern_layer_css, "Inspector navigation must use a compact two-column switcher while retaining the existing tab controllers"
assert "#navigatorPane #hierarchy" in modern_layer_css and "max-height:clamp(120px,32vh,360px)" in modern_layer_css and "overscroll-behavior:contain" in modern_layer_css, "Long Navigator lists must be bounded and scroll internally"
assert all(selector in modern_layer_css for selector in ("#agentReportsHistory", "#pipelineProgress", "#agentRoleOutput", "#quickIdeaList", "#exportPreviewOutput", "#exportStatsOutput")), "Long dynamic result collections and previews must scroll inside their side panels"
assert "@media(max-width:360px)" in modern_layer_css and "#inspectorPane .inspector-tabs{grid-template-columns:minmax(0,1fr)}" in modern_layer_css, "Compact Inspector navigation must remain usable in narrow panes"
statusboard_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "statusboard.js").read_text(encoding="utf-8")
assert "let healthRequestSeq = 0" in statusboard_js and "const healthSeq = ++healthRequestSeq" in statusboard_js, "Health requests need a lifecycle fence independent from provider refreshes"
health_body = statusboard_js.split("async function health()", 1)[1].split("async function refreshWorkspaceStatus()", 1)[0]
assert "if (healthSeq !== healthRequestSeq) return" in health_body, "Stale health requests must not publish either status"
assert "if (providerSeq === providerStatusSeq) renderConnectionStatus(h)" in health_body and "if (storageSeq === workspaceStatusSeq) renderWorkspaceStatus(h)" in health_body, "Provider refreshes must not suppress an otherwise-current SQLite footer result"
ids = re.findall(r"""\bid=["']([^"']+)["']""", html)
duplicates = sorted({item for item in ids if ids.count(item) > 1})
assert duplicates == [], f"index.html must not contain duplicate IDs: {duplicates}"
presets_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "presets.js").read_text(encoding="utf-8")
details_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "details.js").read_text(encoding="utf-8")
assert 'id="sceneStructurePattern"' in html and "function syncSceneStructurePattern()" in details_js, "Scene Blueprint must expose a persisted Scene/Sequel pattern toggle"
assert 'id="sceneStructureValueWarning"' in html and "function syncSceneStructureValueWarning()" in details_js, "Scene Blueprint must warn when Start and End Values are identical"
assert 'wire("presetPreviewEditorBtn"' in presets_js and 'wire("presetDiffEditorBtn"' in presets_js, "Preset editor Preview and Diff buttons must have unique wired controls"
help_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "help.js").read_text(encoding="utf-8")
assert "renderedLanguage" in help_js and "languageObserver.observe(document.documentElement" in help_js and "if (currentLanguage !== renderedLanguage) renderHelp()" in help_js, "Help dialog must refresh its cached copy when the document language changes"
assert "nf-editor-content-replaced" in companion_js and "baseTokens = wordTokens(editorText())" in companion_js, "Companion must synchronously re-baseline word counting when the editor buffer is replaced"
assert "set('nfCompanionAdded', fmtInt(sess.written))" in companion_js and "set('nfCompanionNet'," in companion_js, "Companion must display Added Words and Net Words as separate session metrics"
assert "const added = tokens.length - prefix - suffix" in companion_js and "const netDelta = tokens.length - previous.length" in companion_js, "Companion must count inserted words independently from net word-count change"
assert "T('sessionAdded')" in companion_js and "T('sessionNet')" in companion_js, "Companion summary must label and report both word metrics"
assert '<script type="module" src="/app.js"></script>' in html, "Authoring UI must load its native ES module entry"
assert '<script src="/modules/diagnostics-bootstrap.js"></script>' in html, "Early diagnostics bootstrap must load before UI/vendor scripts"
assert html.index('<script src="/modules/diagnostics-bootstrap.js"></script>') < html.index('<script src="/vendor/marked-18.4.0.umd.js"></script>'), "Early diagnostics must capture vendor and module load failures"
assert 'window.addEventListener("error", reportAssetFailure, true)' in scripts[9] and '"asset_load_error"' in scripts[9], "Early bootstrap must capture resource load failures without waiting for app modules"
assert html.index('<script src="/vendor/marked-18.4.0.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Marked must load before the native app module"
assert html.index('<script src="/vendor/purify-3.5.1.min.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "DOMPurify must load before the native app module"
assert html.index('<script src="/vendor/i18n/uk.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Ukrainian AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/de.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "German AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/fr.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "French AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/es.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Spanish AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/id.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Indonesian AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/ja.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Japanese AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/ko.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Korean AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/vi.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Vietnamese AutumnNote locale must load before app initialization"
assert html.index('<script src="/vendor/i18n/zh.umd.js"></script>') < html.index('<script type="module" src="/app.js"></script>'), "Chinese AutumnNote locale must load before app initialization"
assert 'id="cfgEditorLang"' in html and '<option value="de">Deutsch</option>' in html and '<option value="fr">Français</option>' in html and '<option value="es">Español</option>' in html and '<option value="id">Bahasa Indonesia</option>' in html and '<option value="ja">日本語</option>' in html and '<option value="ko">한국어</option>' in html and '<option value="vi">Tiếng Việt</option>' in html and '<option value="zh">中文</option>' in html and 'registerLocale("uk", window.AutumnNoteLocale_uk)' in scripts[0] and 'registerLocale("de", window.AutumnNoteLocale_de)' in scripts[0] and 'registerLocale("ru", window.AutumnNoteLocale_ru)' in scripts[0] and 'registerLocale("ja", window.AutumnNoteLocale_ja)' in scripts[0] and 'registerLocale("ko", window.AutumnNoteLocale_ko)' in scripts[0] and 'registerLocale("vi", window.AutumnNoteLocale_vi)' in scripts[0] and 'registerLocale("zh", window.AutumnNoteLocale_zh)' in scripts[0] and 'paragraphStylePlaceholder' in scripts[0] and "readEditorStyleLang() || i18n.getLang()" in scripts[0] and "editorLanguage" not in scripts[0], "Editor must start in the saved sheet-style language or UI language (readEditorStyleLang() || i18n.getLang()), not a hardcoded English variable"
assert 'registerLocale("es", es)' in scripts[0] and 'iconDialog?.color ?? "Color"' in scripts[0] and 'iconDialog?.categories?.popular ?? "Popular"' in scripts[0] and 'registerLocale("id", id)' in scripts[0] and 'iconDialog?.categories?.media ?? "Media"' in scripts[0], "Spanish/Indonesian AutumnNote locales must fill their omitted upstream keys from English at registration"
assert "statusbar: false" in scripts[0], "AutumnNote built-in statusbar must stay off: NovelForge renders its own localized #editorWordCount counter"
assert '--ed-bg' in scripts[6] and '--ed-fg' in scripts[6] and '--ed-bar' in scripts[6], "Editor style presets must write bg/fg/bar CSS variables"
assert '--ed-bg' in css and '--ed-fg' in css and '--ed-bar' in css and '#editor + .an-container .an-toolbar{background:var(--ed-bar' in css and '#editor + .an-container .an-editable{' in css, "Sheet-style colors must be consumed by the sibling .an-container toolbar and editable area (vendor mounts it after #editor, never inside .autumnnote-editor)"
# --- Phase 7 slice 1 (Sheet style): paragraph indent/spacing + named presets ---
assert 'cfgEditorPreset' in html and 'cfgEditorParaIndent' in html and 'cfgEditorParaSpacing' in html and 'editor.sheetStyle.manuscript' in html and 'editor.sheetStyle.bookPage' in html and 'editor.sheetStyle.webNovel' in html, "Sheet style popover must expose the named-preset selector and the paragraph indent/spacing controls (Phase 7 slice 1)"
assert 'const SHEET_PRESETS' in scripts[6] and 'manuscript:' in scripts[6] and 'bookPage:' in scripts[6] and 'webNovel:' in scripts[6] and 'Courier Prime' in scripts[6] and 'paraIndent: "1.5em"' in scripts[6] and 'paraSpacing: "1em"' in scripts[6], "Named sheet presets must be combinations of the existing fields (manuscript/bookPage/webNovel) written into cfg by the preset handler"
assert 'root.setProperty("--nf-paragraph-indent", cfg.paraIndent)' in scripts[6] and 'root.setProperty("--nf-paragraph-spacing", cfg.paraSpacing)' in scripts[6] and '["0em", "1.5em"].includes(cfg.paraIndent)' in scripts[6] and '["0em", "0.5em", "1em"].includes(cfg.paraSpacing)' in scripts[6], "apply() must publish --nf-paragraph-indent/spacing from allowlisted cfg values (legacy nf_editor_style configs fall back to defaults)"
assert 'text-indent:var(--nf-paragraph-indent,0em)' in css and 'margin-top:var(--nf-paragraph-spacing,0em)' in css and '#editor + .an-container .an-editable>div:first-child{margin-top:0}' in css, "Editable paragraphs must consume the paragraph vars, with the first paragraph keeping margin-top 0"
assert 'presetEl.value = ""' in scripts[6] and 'bind("cfgEditorParaIndent", "paraIndent")' in scripts[6] and 'bind("cfgEditorParaSpacing", "paraSpacing")' in scripts[6] and '"cfgEditorParaIndent", "cfgEditorParaSpacing"' in scripts[6], "Manual control edits must clear the preset selection back to custom, and reset must restore the paragraph controls too"
# --- Phase 7 slice 2 (Editor highlights): toggleable CSS Custom Highlight overlays ---
highlights_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "highlights.js").read_text(encoding="utf-8")
assert 'id="toggleHighlightRepeats"' in html and 'id="toggleHighlightEntities"' in html and 'id="highlightsStatus"' in html and 'editor.highlights.title' in html and 'editor.highlights.repeatsToggle' in html and 'editor.highlights.entitiesToggle' in html, "Checks panel must expose the repeated-phrase and Lore-name highlight toggles with a status line (Phase 7 slice 2)"
assert 'import { createHighlightFeature } from "./modules/highlights.js";' in scripts[0] and 'featureRegistry.register("highlights", highlights, ["mentions", "editor"]' in scripts[0] and 'activateFeature("highlights");' in scripts[0] and 'nf-editor-content-replaced' in scripts[0], "App entry must register and activate the highlight feature through Feature Registry and signal editor content replacement for re-painting"
assert 'export function createHighlightFeature' in highlights_js and 'CSS.highlights' in highlights_js and 'nf-repeat-highlight' in highlights_js and 'nf-entity-highlight' in highlights_js and '/api/repeated-phrases' in highlights_js, "Highlight overlays must paint through the CSS Custom Highlight API from the read-only repeated-phrases stems endpoint"
assert '["characters", "locations"]' in highlights_js and 'getItems' in highlights_js and 'MAX_RANGES = 400' in highlights_js and 'DEBOUNCE_MS = 350' in highlights_js, "Entity highlights must come from mentions.getItems() characters/locations only, capped and debounced"
assert 'innerHTML' not in highlights_js and 'createElement' not in highlights_js and 'el.textContent' in highlights_js, "Highlights must never inject markup into the editor DOM or serialize into the saved buffer"
assert 'root.contains(event.target)' in highlights_js and 'getEditorRoot?.()' in highlights_js, "Input re-paint must be delegated from document against the live .an-editable root (AutumnNote recreates it on language switches)"
assert '::highlight(nf-repeat-highlight)' in css and '::highlight(nf-entity-highlight)' in css and 'text-decoration:underline wavy' in css and 'text-decoration:underline dotted' in css and 'color:HighlightText' in css, "Highlight paint must carry meaning by underline style (not color alone) with forced-colors Highlight/HighlightText rules"
# --- Phase 7 slice 3 (quiet draft buffer): localStorage autosave + restore confirm ---
assert 'id="editorBufferStatus"' in html and 'editor.draftBufferStatus.saved' in scripts[6], "Writing toolbar must expose the draft-buffer status line next to the word count (Phase 7 slice 3)"
assert 'const BUFFER_KEY_PREFIX = "nf_draft_buffer"' in scripts[6] and 'draftBufferKeyFor(state.branch, state.targetType, state.targetUid)' in scripts[6] and 'localStorage.setItem(key' in scripts[6] and 'localStorage.getItem(key)' in scripts[6], "Editor must autosave the unsaved buffer to localStorage under a branch/target-scoped key"
assert 'baseVersion' in scripts[6] and 'editorBufferConflict' in scripts[6] and 'saved.baseVersion' in scripts[6] and 'state.editorBufferVersion' in scripts[6], "Buffer must remember its base accepted version and flag a conflict when the server advanced past it (no auto-apply)"
assert 'async function attemptRestoreEditorBuffer' in scripts[6] and 'deps.askConfirm({' in scripts[6] and 'editor.draftBufferStatus.restoreTitle' in scripts[6] and 'state.editorDirty = true' in scripts[6], "Return to a target must offer buffer restore through the boolean askConfirm contract and mark restored text dirty"
assert 'function scheduleBufferSave()' in scripts[6] and 'getEditorContent()' in scripts[6] and 'writeEditorBuffer(getEditorContent(), state.editorBufferVersion, fireKey)' in scripts[6], "Debounce must reschedule on every keystroke and re-read fresh editor content at fire time"
assert 'clearEditorBuffer()' in scripts[6] and 'editorFixedVersion' in scripts[6] and 'discardBufferForTarget' in scripts[6], "Fixing a Candidate or an explicit discard must clear the buffer and record the fixed version in the status line"
assert 'attemptRestoreEditorBuffer' in scripts[5] and 'discardBufferForTarget' in scripts[5] and 'renderTarget()' in scripts[5], "Navigator must attempt buffer restore after loadDrafts on hierarchy/freeform target selection and re-render the target breadcrumb/status"
# --- Phase 7 slice 4 (п. 329 + 331 + 335): Paragraph Focus + inline rewrite (AI Dial) ---
rewrite_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "rewrite.js").read_text(encoding="utf-8")
assert 'id="toggleParagraphFocus"' in html and 'id="paragraphFocusStatus"' in html and 'editor.paragraphFocus.toggle' in html, "Checks panel must expose the Paragraph Focus toggle with a status line (Phase 7 slice 4)"
assert 'function bindParagraphFocus()' in scripts[6] and 'nf_paragraph_focus' in scripts[6] and 'CSS.highlights' in scripts[6] and 'nf-paragraph-focus' in scripts[6] and 'editor.paragraphFocus.unsupported' in scripts[6], "Paragraph Focus must paint through the CSS Custom Highlight API with a persisted pref and an honest unsupported status"
assert '::highlight(nf-paragraph-focus)' in css and 'color-mix(in srgb,var(--text) 18%,transparent)' in css, "Paragraph Focus dim must be a translucent background only (text color untouched, prose contrast preserved)"
assert 'id="rewriteSelectionBtn"' in html and 'id="rewriteDial"' in html and 'editor.rewrite.title' in html and 'editor.rewrite.dialProofread' in html and 'editor.rewrite.dialPolish' in html and 'editor.rewrite.dialCoauthor' in html and 'editor.rewrite.dialExpand' in html, "Inline rewrite panel must expose the AI Dial select (proofread/polish/coauthor/expand) and the run button"
assert 'import { createRewriteFeature } from "./modules/rewrite.js";' in scripts[0] and 'editor.bindParagraphFocus()' in scripts[0] and 'createRewriteFeature({' in scripts[0], "App entry must wire Paragraph Focus and the inline rewrite feature"
assert 'export function createRewriteFeature' in rewrite_js and '"/api/rewrite"' in rewrite_js and 'rewrite/status' in rewrite_js and '"/api/drafts/manual"' in rewrite_js and 'getSelectionAnchor' in rewrite_js and 'caretParagraph' in rewrite_js, "Inline rewrite must run as a polled background job and save the spliced text as a new child Candidate via /api/drafts/manual"
assert 'function getSelectionAnchor()' in scripts[6] and 'occurrenceIndex' in scripts[6] and 'getEditorContent()' in scripts[6], "Editor must expose a selection anchor (fragment + occurrence index + buffer base) for the rewrite splice"
# --- Phase 7 slice 5 (п. 333 tail): Split / Merge Scene ---
sm_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "scenesplitmerge.js").read_text(encoding="utf-8")
pm_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "settings.js").read_text(encoding="utf-8")
assert 'id="settingsDialog"' in html and 'settings.tabs.connection' in html and 'settings.tabs.modelParams' in html and 'settings.tabs.systemStats' in html and 'settings.tabs.modules' in html and 'id="settingsFeatureModules"' in html and 'settings.connection.activeProvider' in html and 'settings.providerModel.activeProvider' in html and 'settings.providerModel.activeModel' in html and 'settings.providerModel.apply' in html and 'settings.directConnection.baseUrl' in html and 'settings.directConnection.model' in html and 'settings.directConnection.apiKeyEnv' in html and 'settings.directConnection.connect' in html and 'settings.directConnection.clear' in html and 'settings.directConnection.reasoning' in html and 'settings.modelParams.samplingProfile' in html and 'settings.modelParams.profileSelect' in html and 'settings.modelParams.saveProfile' in html and 'settings.modelParams.deleteProfile' in html and 'settings.modelParams.basic' in html and 'settings.modelParams.advanced' in html and 'settings.system.tokenUsage' in html and 'settings.system.downloadBackup' in html and 'settings.system.backupHint' in html, "Settings dialog must expose 4 tabs: Connection, Model Parameters, System & Stats, Modules (§6.4 Stage B+)"
assert 'id="settingsDirectBaseUrl"' in html and 'id="settingsDirectModel"' in html and 'id="settingsDirectApiKeyEnv"' in html and 'id="settingsDirectConnect"' in html and 'id="settingsDirectClear"' in html and 'settings.directConnection.title' in html, "Settings dialog must expose direct connection UI (§6.4 Stage B+)"
assert 'import { createSettingsFeature } from "./modules/settings.js";' in scripts[0] and 'createSettingsFeature({' in scripts[0] and 'featureRegistry.register("settings", settingsFeature, [], { required: true, kind: "core"' in scripts[0] and 'featureRegistry.activate("settings")' not in scripts[0] and 'activateFeature("settings")' in scripts[0], "App entry must register and activate the settings feature through Feature Registry"
assert 'export function createSettingsFeature' in pm_js and '/api/providers' in pm_js and '/api/providers/models?provider_id=' in pm_js and '/api/providers/direct' in pm_js and 'encodeURIComponent' in pm_js, "Settings module must load the provider catalog, fetch models, and support direct connection"
assert 'innerHTML' not in pm_js and 'onerror=' not in pm_js and 'onclick=' not in pm_js and 'textContent' in pm_js, "Settings module must render catalog rows via textContent/DOM builders only (no markup sinks or inline handlers)"
assert '.provider-select-row' in css and '.settings-meta' in css and '#settingsProviderEffective' in css, "Provider/model card needs theme-bound styles"

assert 'id="sceneSplitMergePanel"' in html and 'id="splitSceneBtn"' in html and 'id="mergeSceneBtn"' in html and 'id="sceneSplitMergeStatus"' in html and 'sceneSplitMerge.title' in html, "Checks panel must expose the Split/Merge Scene panel with both actions and a live status line (Phase 7 slice 5)"
assert 'import { createSceneSplitMergeFeature } from "./modules/scenesplitmerge.js";' in scripts[0] and 'createSceneSplitMergeFeature({' in scripts[0], "App entry must wire the Split/Merge Scene feature"
assert 'export function createSceneSplitMergeFeature' in sm_js and '"split_scene"' in sm_js and '"merge_scene"' in sm_js and 'expected_version' in sm_js and 'getCaretAnchor' in sm_js and 'state.editorDirty' in sm_js, "Split/Merge must POST writing/save actions with expected_version, resolve the caret against the accepted text, and refuse a dirty buffer"
assert 'function getCaretAnchor()' in scripts[6] and 'getCaretAnchor,' in scripts[6], "Editor must expose a caret anchor (collapsed-selection offset) for the split flow"
assert 'innerHTML' not in sm_js and 'createElement' not in sm_js, "Split/Merge module must not build markup strings (status via textContent helpers only)"

assert 'innerHTML' not in rewrite_js and 'createElement' not in rewrite_js, "Rewrite module must not build markup strings (status via textContent helpers only)"

assert '.pill.unsaved' in css and 'color: var(--accent-fg)' in css, "Unsaved pill needs readable foreground on danger background across themes"
assert 'cfg.lang !== prevLang ? deps.onEditorLangChange?.(cfg.lang) : true' in scripts[6], "Reset must not recreate/report a deferred language switch when the language is unchanged"
assert 'function toolbarLangFor(code)' in scripts[0] and 'toolbarLangFor(rawLang)' in scripts[0] and 'toolbarLangFor(i18n.getLang())' in scripts[0] and 'toolbarLangFor,' in scripts[0] and 'deps.toolbarLangFor' in scripts[6] and 'const offered = el ? [...el.options].map(o => o.value) : EDITOR_LANG_FALLBACK' in scripts[0], "Editor toolbar language must normalize regional en-* UI codes to an offered AutumnNote locale via the single app.js resolver (passed to editor.js through deps)"
assert 'const toolbarLangFor = (code)' not in scripts[6] and '["en", "ru", "uk", "de", "fr", "es", "id", "ja", "ko", "vi", "zh"]' not in scripts[6], "editor.js must not keep a second hardcoded toolbar-language list: the resolver and its fallback list live only in app.js"
assert 'editor.sheetStyle.langDeferred' in scripts[0] and 'uiState.editorDirty' in scripts[0], "A UI-language switch with a dirty editor must defer the toolbar language with the langDeferred hint instead of applying it silently"
assert 'lock("saveRevision"' in scripts[6] and 'saveRevisionInFlight' in scripts[6] and 'draftActionInFlight' in scripts[6] and 'lock(button' in scripts[6], "saveRevision and draft mutations must be serialized (withLock + in-flight guards) so a double-click cannot POST twice"
assert 'function provenanceForDraft(draft)' in scripts[6] and 'provenanceBadgeMarkup(x)' in scripts[6] and 'prov-' in scripts[6] and 'editor.provenance.mixedTag' in scripts[6] and 'editor.provenance.import' in scripts[6] and 'editor.provenance.unknownTag' in scripts[6] and 'const draftOptions = ' in scripts[6] and 'provenanceBadgeLabel(x)' in scripts[6] and '$("agentSourceDraft").innerHTML' in scripts[6] and 'draftOptions' in scripts[6].split('$("agentSourceDraft").innerHTML', 1)[1].split("\n", 1)[0], "Candidate provenance must use one chain-aware resolver ([AI]/[Author]/[AI+Author]/[Import]/[?]) in the card and every source/compare select through one shared draft-options builder"
assert '.pill.provenance.prov-ai' in css and '.pill.provenance.prov-human' in css and '.pill.provenance.prov-mixed' in css and '.pill.provenance.prov-import' in css and '.pill.provenance.prov-unknown' in css, "Provenance badges need a distinct prov-* class per origin kind across themes"
assert 't("agents.reportCopied") || window.NF_I18N?.t("agents.reportCopied")' not in scripts[7] and "cancelForNavigation" not in scripts[7], "Agents module must not duplicate i18n lookups or export dead cancelForNavigation"
assert "await response.text()" in scripts[2], "API client must tolerate empty/204 response bodies"
assert 'import { renderMarkdownFragment } from "./markdown.js";' in scripts[7], "Agent Reports must use the isolated Markdown renderer module"
assert "export function renderMarkdownFragment" in scripts[8] and "RETURN_DOM_FRAGMENT: true" in scripts[8], "Markdown renderer must return a sanitized DOM fragment"
assert "MAX_MARKDOWN_CHARS" in scripts[8] and "isSafeHref" in scripts[8], "Markdown renderer must enforce size and URL constraints"
assert "bindAgentReportPreview" in scripts[7] and "agentReportBodyMarkup" in scripts[7], "Ephemeral and saved Agent Reports must expose explicit preview/plain-text toggling"
assert '"/api/diagnostics/ui"' in scripts[2], "UI errors must be sent to the local diagnostics endpoint"
assert '"unhandledrejection"' in scripts[2] and '"api_network_error"' in scripts[2], "Browser runtime and API failures must be captured"
assert "message:" not in scripts[2] and "stack:" not in scripts[2], "Browser diagnostics must not send error messages or stacks"
assert 'import { state as uiState' in scripts[0] and 'from "./modules/state.js";' in scripts[0], "App entry must import shared UI state"
assert 'import { createNavigator } from "./modules/navigator.js";' in scripts[0], "App entry must import the Navigator feature module"
assert 'import { createEditor } from "./modules/editor.js";' in scripts[0], "App entry must import the Editor feature module"
assert 'import { createAgentFeature } from "./modules/agents.js";' in scripts[0], "App entry must import the Agent feature module"
assert 'import { api } from "./modules/api.js";' in scripts[0] and 'import "./diff.js";' in scripts[0] and 'from "./modules/dom.js";' in scripts[0], "App entry must import local API, DOM and Diff modules"
assert '<link rel="stylesheet" href="/style.css">' in html, "Authoring UI must load external style.css"
assert "<style>" not in html and "<script>" not in html, "HTML must not embed CSS or JavaScript"

# --- 2026-12-18 hybrid compatibility (Срез 1): media-gated mobile patch, legacy
# --- CSS/JS fallbacks, and the modern-layer popover opacity fix. ---
assert '<link rel="stylesheet" href="/patch-mobile.css" media="(pointer: coarse), (max-width: 760px)">' in html, \
    "Mobile patch must be a static media-gated <link> in <head>"
assert html.index('href="/patch-mobile.css"') > html.index('href="/vendor/autumnnote.css"'), \
    "Mobile patch must load after base CSS for correct cascade order"
_patch_css = (ROOT / "novelforge_runtime" / "web" / "patch-mobile.css").read_text(encoding="utf-8")
assert "@media (hover: none)" in _patch_css, "patch-mobile.css must reset sticky :hover"
assert "font-size: 16px" in _patch_css, "patch-mobile.css must guard iOS auto-zoom (16px)"
assert "inset: -6px" in _patch_css, "patch-mobile.css must expand tap hit-areas (::after inset -6px)"
assert "max-width: 640px" in _patch_css, "patch-mobile.css must scroll .an-toolbar on narrow screens"
assert "safe-area-inset" in _patch_css, "patch-mobile.css must respect safe-area-inset-*"
assert "@supports not (color: oklch(0% 0 0))" in css, "style.css must carry the legacy HEX fallback under @supports not"
assert all(tok in css for tok in ("--bg:#111318", "--bg:#f3f5f8", "--bg:#eee5d5")), \
    "style.css legacy block must define HEX tokens for obsidian/paper/sepia"
_ml = (ROOT / "novelforge_runtime" / "web" / "modern-layer.css").read_text(encoding="utf-8")
assert ".editor-style-popover:popover-open{opacity:1;translate:0 0}" in _ml, \
    "modern-layer.css must show .editor-style-popover when open (opacity bug fix)"
_db = (ROOT / "novelforge_runtime" / "web" / "modules" / "diagnostics-bootstrap.js").read_text(encoding="utf-8")
assert "nfPolyfills" in _db, "diagnostics-bootstrap.js must install the feature-gated polyfill IIFE"
for _m in ("toSorted", "toReversed", "Object.groupBy", "Map.groupBy", "Promise.withResolvers"):
    assert _m in _db, f"polyfill for {_m} missing"
_app_js = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
assert "aaPopoverFallback" in _app_js and 'typeof pop.showPopover === "function"' in _app_js, \
    "app.js must feature-gate the Aa popover fallback (no UA sniffing)"
html += "\\n" + "\\n".join(scripts)  # Include imported modules for static behavior assertions
assert 'id="workspace"' in html and 'id="navigatorPane"' in html and 'id="writingPane"' in html and 'id="inspectorPane"' in html, "Authoring Desk must expose the three-pane workspace"
assert all(x in html for x in ('data-inspector-tab="scene"', 'data-inspector-tab="agents"', 'data-inspector-tab="candidates"', 'data-inspector-tab="checks"', 'data-inspector-tab="generate"')), "Inspector must expose all five existing tabs"
_inspector_tabs = re.findall(r'<button\b(?=[^>]*\bdata-inspector-tab="([^"]+)")(?=[^>]*\baria-controls="([^"]+)")[^>]*>', html)
_inspector_panels = re.findall(r'<section\b(?=[^>]*\bdata-inspector-panel="([^"]+)")(?=[^>]*\bid="([^"]+)")(?=[^>]*\baria-labelledby="([^"]+)")[^>]*>', html)
assert len(_inspector_tabs) == 5 and len(_inspector_panels) == 5, "Inspector must retain five one-to-one tab/panel pairs"
_panel_by_id = {panel_id: (name, labelledby) for name, panel_id, labelledby in _inspector_panels}
for _name, _panel_id in _inspector_tabs:
    assert _panel_id in _panel_by_id and _panel_by_id[_panel_id][0] == _name, f"Inspector tab {_name} must control its matching panel"
    assert _panel_by_id[_panel_id][1] == "tab" + _name.title(), f"Inspector panel {_panel_id} must label itself from its tab"
assert all(f'data-inspector-group="{group}"' in html for group in ("scene", "materials", "checks", "more")), "Inspector must expose four semantic top-level groups"
assert 'id="inspectorTabsMaterials"' in html and 'data-inspector-tab="agents"' in html and 'data-inspector-tab="candidates"' in html, "Materials group must retain Agents and Candidates as existing sub-tabs"
assert "INSPECTOR_GROUP_DEFAULT_TAB" in html and "syncInspectorNavigation(name)" in html and '.filter(x => !x.closest("[hidden]"))' in html, "Inspector group selection, persisted-tab restoration and visible-group keyboard navigation must stay synchronized"
assert "function setInspectorTab" in html and "ArrowRight" in html, "Inspector tabs must support keyboard navigation"
assert "writeUIPreferences" in html and "readUIPreferences" in html and "novelforge.ui.v1" in scripts[4], "Workspace preferences must use shared state module"
assert "export function createNavigator" in scripts[5] and "async function loadHierarchy" in scripts[5] and "async function selectDocument" in scripts[5], "Navigator module must own branch tree and document selection"
assert "export function createEditor" in scripts[6] and "async function loadDrafts" in scripts[6] and "function renderCandidateDiff" in scripts[6], "Editor module must own Candidate loading and Diff rendering"
assert "export function createAgentFeature" in scripts[7] and "async function runPipeline" in scripts[7] and "async function runAgentRole" in scripts[7], "Agent module must own Agent Roles and Pipeline orchestration"
assert "let drafts=" not in scripts[0] and "selected=null" not in scripts[0], "Candidate state must be private to the Editor module"
assert "captureNavigationContext" in scripts[0] and "isNavigationContextCurrent" in scripts[0], "Async UI work must guard against stale navigation context"
assert "navigationEpoch" in scripts[4] and "advanceNavigationContext" in scripts[4], "Navigation context must invalidate stale requests even when returning to the same target"
assert "runtimeProfile" in scripts[4] and "input.runtimeProfile" in scripts[4], "Selected Runtime Profile must persist with workspace preferences"
assert 'id="runtimeProfile"' in html and "getRuntimeProfileOverride" in scripts[0] and "profile_override" in scripts[7], "Selected Runtime profile must be available to Writer, Agent Roles and Pipeline"
assert 'id="testProvider"' in html and '/api/provider/test' in scripts[18], "Provider health must include an explicit real inference probe separate from Candidate generation"
assert "advanceNavigationContext" in scripts[0] and "advanceNavigationContext" in scripts[5], "Branch and target navigation must share the same epoch invalidation helper"
assert "p.version_info?.available" in scripts[18] and "KoboldCpp v" in scripts[18], "The detected KoboldCpp backend version must be visible in the connection status"
assert "state.navigationEpoch !== navigationEpoch" in scripts[5] and "uiState.navigationEpoch !== navigationEpoch" in scripts[0], "Latest navigation intent must win when cancellation completes out of order"
assert "isNavigationContextCurrent(uiState,context)" in scripts[0], "Continuity index and Chapter Board responses must be discarded after navigation changes"
assert "if (!isNavigationContextCurrent(state, context)) return" in scripts[17] and "if(!isNavigationContextCurrent(uiState,context)||" in scripts[0], "Branch- and target-scoped responses must not overwrite a newly selected navigation context"
assert "output was discarded" in scripts[7], "Pipeline results must not leak across navigation changes"
assert "uiState.activeRequestUid" in scripts[0] and "uiState.activePipelineRequestUid" in scripts[0], "Generation and Pipeline request IDs must use shared state"
assert all(x in scripts[4] for x in ("branch: null", "targetType: \"freeform\"", "activeRequestUid: null", "activeRoleRequestUid: null", "activePipelineRequestUid: null", "pipelineCancelRequested: false")), "Navigation and request lifecycle state must be centralized"
assert "let branch=" not in scripts[0] and "let activePipelineRequestUid=" not in scripts[0], "Navigation and pipeline request state must not remain as local scalar declarations"
assert 'id="themeSelect"' in html and all(x in html for x in ('value="obsidian"', 'value="paper"', 'value="sepia"', 'value="oled"')), "Four writing themes must be available"
assert 'id="workspaceStatus"' in html and "app.databaseReady" in scripts[18] and "app.databaseUnavailable" in scripts[18] and "app.databaseUnknown" in scripts[18] and "endpoint locality depends on configuration" not in scripts[18], "Footer status bar must report SQLite storage states only; provider locality lives in the header badge"
assert 'id="branchSelector"' in html and "async function loadBranches" in html, "Project Navigator must expose the active branch selector"
assert 'id="editorWordCount"' in html and "updateEditorWordCount" in html, "Writing Surface must show the current editor buffer word count"
assert "editorInstance.getMarkdown()" in scripts[0] and 'editorInstance.setMarkdown(markdown||"")' in scripts[0], "WYSIWYG editor must preserve the Adapter Markdown content contract"
assert "cancelActiveRoleForNavigation" in html and "runBranch" in html, "Branch/target changes must not leak Agent Role output across selections"
assert 'api("/api/generate/cancel", { request_uid: generationUid })' in html, "Navigation must cancel an in-flight generation request"
assert "await selectBranch(body.branch_uid)" in html and "await selectDocument(d.document.document_uid)" in html, "New branch/document creation must use the navigation lifecycle"
assert "Pipeline context changed" in html, "Pipeline output must be discarded after navigation changes"
assert "function clearTargetDetails" in html and "agentSourceDraft" in html, "Branch changes must clear branch-scoped editor, Candidate and Inspector state"
assert "Agent output cleared for the new writing context" in html and "uiState.currentAgentRequestUid = null" in html, "Ephemeral Agent Reports must not leak across branch or target changes"
assert 'id="navResize"' in html and 'id="inspectorResize"' in html and "function wireResize" in html, "Workspace panes must be resizable with keyboard support"
assert "function agentReportMarkdown" in html, "Agent Reports must have a portable Markdown export"
assert "function copyAgentReport" in html, "Agent Reports must support copying"
assert "function downloadAgentReport" in html, "Agent Reports must support Markdown download"
assert "agentReportCompareA" in html and "agentReportCompareB" in html, "Saved reports must have two comparison selectors"
assert "async function compareAgentReports" in html, "Saved reports must support side-by-side comparison"
assert "agentReportActionsMarkup" in html, "Both ephemeral and saved reports must expose export actions"
assert 'id="continuity-requires"' in html and 'id="continuity-arrivals"' in html, "Continuity editor must expose structured declaration groups"
assert "function collectContinuityForm" in html, "Structured continuity declarations must serialize to the existing API payload"
assert "function validateContinuityValue" in html, "Advanced JSON import must reject unsupported or malformed declarations"
assert 'id="agentRoleProgressPreview"' in html and "agent-roles/status" in html, "Agent Roles must expose live progress polling"
assert 'id="locationTimelineOutput"' in html and "/api/continuity/locations" in html, "Character Location Timeline must be available"
assert "t.metadata_issues" in html and "location_state_complete" in html, "Malformed continuity metadata must be visible in timeline views"
assert 'id="eventLinksOutput"' in html and "/api/continuity/events" in html, "Event Linking must be available"
assert 'id="impactOutput"' in html and "/api/impact" in html, "Impact / Stale Analysis must be available"
assert 'data-continuity-add="event_links"' in html, "Event links must be editable as continuity declarations"
assert 'id="applyContinuityJson"' in html, "Advanced JSON must remain available and importable"
assert "function renderCandidateDiff" in html and "diffMode" in html, "Candidate Diff must support two display modes"
assert "function loadContinuityIndex" in html and "/api/continuity/index" in html, "Mention suggestions must use the branch-scoped continuity index"
assert "positionMentionMenu" in html, "Mention menu must anchor to the edited field (was: viewport-centered sheet covering the editor)"
assert "async function runPipelineStep" in html and "async function runPipeline()" in html, "Agent Pipelines must run specialist steps sequentially"
assert "function loadChapterBoard" in html and "writingViewTimeline" in html, "Chapter Board view must use the writing timeline API"
assert 'id="viewEditor"' in html and 'id="viewDiff"' in html and 'id="viewTimeline"' in html, "Writing Surface must expose Editor, Diff and Timeline views"
assert "[hidden]{display:none!important}" in css, "Hidden writing views must not be forced visible by the stack display rule"
assert "button:not(.secondary):not(.danger):not([role=\"tab\"]):not([class*=\"an-\"]){color:var(--btn-fg)}" in css, "Primary buttons must remain legible in light themes without recoloring AutumnNote buttons"
assert "--item-active-bg:oklch(20.9% 0.145 280deg)" in css and "--pre-bg:oklch(7.8% 0.069 281deg)" in css, "Dark theme must define active-item and pre background variables"
assert ':root[data-theme="paper"]{\n  color-scheme:light;\n  --bg:oklch(96.5% 0.017 266deg)' in css and "--item-active-bg:oklch(93.2% 0.077 270deg)" in css and "--pre-bg:oklch(97.5% 0.017 266deg)" in css, "Paper theme must override active-item and pre backgrounds for contrast"
assert ':root[data-theme="sepia"]{\n  color-scheme:light;\n  --bg:oklch(91.2% 0.089 88deg)' in css and "--item-active-bg:oklch(85.3% 0.135 82deg)" in css and "--pre-bg:oklch(91.3% 0.095 87deg)" in css, "Sepia theme must override active-item and pre backgrounds for contrast"
assert ".item.active{border-color:var(--accent);background:var(--item-active-bg);box-shadow:inset 3px 0 0 var(--accent)}" in css, "Active list items must use the theme background variable"
assert ".draft pre{\n  white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;\n  background:var(--pre-bg);padding:.625rem;border-radius:7px;" in css, "Draft previews must use the theme background variable"
assert ".writing-view-tabs button:not([aria-selected=\"true\"]){background:var(--panel2);color:var(--text);border-color:var(--line)}" in css, "Inactive writing view tabs must remain legible in light themes"
assert ".item p,.item b{overflow-wrap:anywhere}" in css, "Long identifiers inside list items must wrap instead of overflowing"
assert ".inspector-panel.active{display:grid;gap:12px;align-content:start;padding-bottom:16px}" in css, "Inspector panels must reserve bottom space so action buttons are not clipped"
assert html.index("Candidate editor") < html.index("Generation instruction"), "Candidate editor must precede compact generation controls"
assert ">Editor</button>" in html and ">Chapter Timeline</button>" in html, "Writing view labels must use one language"
assert "async function openDraft(uid)" in scripts[6] and "return { loadDrafts" in scripts[6], "Editor must expose safe Candidate selection to feature modules"
assert "const candidate = draftUid ? await openDraft(draftUid) : null" in scripts[7], "Writer must open the created Candidate"
assert "Technical details" in scripts[7] and "candidate-result-preview" in scripts[7], "Writer output must default to a compact Candidate card"
assert '</section><div id="inspectorResize"' in html, "Writing Surface views must close the writing pane before Inspector"
assert "function openCommandPalette" in html and "commandSearch" in html, "Command palette must be searchable and keyboard-accessible"
assert "/api/search?branch_uid=" in scripts[15] and "searchResultItem" in scripts[15], "Command palette must search manuscript content via /api/search"
assert "export function createEntityFeature" in scripts[11] and "caretPositionFromPoint" in scripts[11] and "createEntityFeature" in scripts[0], "Entity quick-look must resolve entities under the caret without mutating the editor"
assert 'id="entityPopover"' in html and "entities.refresh" in scripts[12], "Entity quick-look popover must exist and refresh from the continuity index"
assert "handleWorkspaceShortcut" in scripts[0] and "modules/shortcuts.js" in scripts[0], "Workspace shortcuts must use the isolated guarded handler"
assert "isPromptTarget" in scripts[10] and "event.preventDefault()" in scripts[10], "Keyboard shortcuts must prevent browser defaults and scope generation to Writer prompt"
assert "state.navigationEpoch !== navigationEpoch" in scripts[7], "Agent Report list/open/compare responses must be discarded after navigation changes"
shortcut_test = subprocess.run([__import__("sys").executable, str(ROOT / "tests" / "test_workspace_shortcuts.py")], capture_output=True, text=True) if NODE is not None else None
if shortcut_test is not None and shortcut_test.returncode:
    raise AssertionError(shortcut_test.stderr or shortcut_test.stdout or "Workspace shortcut behavioral tests failed")
assert "id=\"saveRevision\"" in html and "id=\"generate\"" in html and "saveCandidate" in scripts[10] and "generateCandidate" in scripts[10], "Editor keyboard shortcuts must map to explicit Candidate save and generation actions"
assert 'id="pipelinePreset"' in html and 'id="cancelPipeline"' in html, "Pipeline UI must expose presets and cancellation"
assert 'bindMentionInput("agentPrompt")' in html and 'bindMentionInput("noteContent")' in html, "@ mentions must work in agent prompts and scene notes"
assert "findingCards" in html and "canonRecordMarkup" in html, "Audit and Canon data must use readable structured rendering"
assert "const saved = uiState.restoredSession" in html and "saved.targetUid" in html, "Workspace must restore the last branch and writing target"
assert "export function createDetailsFeature" in scripts[17] and "async function loadDetails" in scripts[17] and "async function loadChapterBoard" in scripts[17] and "async function loadTimeline" in scripts[17], "Details module must own scene/chapter metadata, chapter board and timeline"
assert "workerUnavailable" in synopsis_runner_js and "resp?.dispatch_available === true" in synopsis_runner_js and "runDispatchBtn.disabled = !dispatchAvailable" in synopsis_runner_js, "Runner UI must show real worker availability and disable dispatch when no worker is connected"
assert "generate_chapter_summary_rollup" in synopsis_runner_js and 'value="generate_chapter_summary_rollup"' in html, "Runner status and queue filters must include chapter synopsis tasks"
assert "export function createStatusBoardFeature" in scripts[18] and "async function refreshWorkspaceStatus" in scripts[18] and "/api/provider/test" in scripts[18], "Status board module must own health, runtime profiles and provider probe"
assert "function loadChapterBoard" not in scripts[0] and "function loadTimeline" not in scripts[0] and "function refreshWorkspaceStatus" not in scripts[0], "App entry must stay a thin bootstrap without feature bodies"
# --- Lore moved to the left Navigator pane (Manuscript | Lore tabs) ---
assert all(html.count('data-inspector-tab="' + name + '"') == 1 for name in ("scene", "agents", "candidates", "checks", "generate")) and 'data-inspector-tab="lore"' not in html and 'data-inspector-panel="lore"' not in html, "Inspector keeps exactly five scene-action tabs; Lore must not be an Inspector tab"
assert 'id="navTabManuscript"' in html and 'id="navTabLore"' in html and 'data-nav-tab="manuscript"' in html and 'data-nav-tab="lore"' in html and 'id="navPanelManuscript"' in html and 'id="navPanelLore"' in html and 'id="loreSearch"' in html and 'id="loreKindFilters"' in html and 'id="loreList"' in html, "Left Navigator must expose Manuscript|Lore tabs with the Lore search/filters/list panel"
assert html.index('data-nav-tab="manuscript"') < html.index('data-i18n="navigator.branches.title"'), "Navigator tabs must sit above Story branches so they stay visible at short viewports instead of falling below the fold"
assert 'createLoreFeature' in scripts[0] and 'loreFeature?.render()' in scripts[0] and 'openInLore' in scripts[0], "App must wire Lore (left pane) and re-render it after continuity-index load and language switches"
assert ".nav-tabs{" in css, "Navigator tabs need their own 2-column tablist styling"
assert ".lore-card{" in css and ".lore-filters button[aria-pressed=\"true\"]" in css, "Lore cards and kind-filter chips must be styled (pressed chip + active card included)"
assert "createDetailsFeature" in scripts[0] and "createStatusBoardFeature" in scripts[0], "App entry must wire Details and Status Board feature modules"
assert all("refresh:" in source for source in (scripts[12], scripts[13], scripts[14], scripts[15], scripts[16], scripts[17], scripts[18])), "Every extracted feature module must expose a standardized refresh() alias"
assert 'const loadLocationTimelineButton = $("loadLocationTimeline")' in scripts[16] and 'const loadEventLinksButton = $("loadEventLinks")' in scripts[16] and 'const runImpactAnalysisButton = $("runImpactAnalysis")' in scripts[16] and 'if (runImpactAnalysisButton)' in scripts[16], "Continuity checks must safely bind present buttons without failing when optional controls are absent"
assert 'addEventListener("click", () => setInspectorTab(el.dataset.inspectorTab))' in scripts[14], "Inspector tabs must switch on mouse click as well as keyboard navigation"
assert "continuity.renderContinuityForm(continuity.collectContinuityForm())" in scripts[0], "Language switch must re-render continuity declarations from the live form, not stale saved metadata"
assert "loadBranches(); // dynamic #branches" in scripts[0], "setLang must re-render the dynamic #branches label/placeholder (no mixed-language branch label after a switch)"
assert "function syncCandidateActions()" in scripts[6] and scripts[6].count("syncCandidateActions()") >= 6, "Editor must gate extractCanon/saveRevision on selected Candidate + non-empty text on every selection/load path"
assert 'id="saveRevision"' in html and 'data-i18n="editor.saveRevision" disabled>' in html and 'id="extractCanon"' in html and 'data-i18n="inspector.scene.canonReview.extractProposals" disabled>' in html, "Candidate actions must start disabled until a Candidate/text exists"
assert "Number(trimmed) === 0" in scripts[17], "Target count 0 must clear the target like a blank field, not error"
assert "renderConnectionStatus" in scripts[18] and "renderWorkspaceStatus" in scripts[18] and "profilesRequestSeq" in scripts[18], "Status board must share one health fetch and ignore stale profile responses"
assert 'id="editorTargetProgress"' in html and 'id="editorTargetHint"' in html and 'role="progressbar"' in html, "Editor toolbar must expose the target progress bar with its hint"
# --- 2026-12-09 UX follow-up 2 (step-based audit list) ---
# Step 1 (style.css): editor width, Zen highlight, Checks accordions, inactive tabs, narrow inspector, header test button.
assert "width:100%;max-width:var(--ed-max-w)" in css, "Editor sheet must size to the full column instead of collapsing to one letter"
assert ".zen-mode #zenToggle{background:var(--accent);color:var(--accent-fg);border-color:var(--accent)}" in css, "Active Zen mode must highlight the toggle button"
assert "#panelChecks details,#navPanelLore details{" in css and "#panelChecks details>summary,#navPanelLore details>summary{" in css and "#panelChecks details[open]>summary,#navPanelLore details[open]>summary{" in css, "Secondary Checks/Lore panels must reuse the continuity accordion styling"
assert ".inspector-tabs button{" in css and "border:1px solid var(--line)" in css, "Inactive Inspector tabs must keep an explicit border so they do not read as disabled (border lives on the base tab rule)"
assert ".draft .topline b{flex:1 1 100%;margin-right:0}" in css and "#panelScene .scene-save-row .field-grow button{flex:1 1 30%}" in css, "Narrow Inspector must let long Candidate headers wrap onto their own row and share Save buttons evenly (save-row group only — the wide .toolbar rule also matched the Canon extract button)"
assert "header #testProvider{background:var(--btn-bg);border-color:var(--btn-border);color:var(--btn-fg)}" in css, "Header Test button must keep a filled button background in every theme"
# Step 2 (index.html): compact refresh icons, synced language list, Checks accordions, scene-details fieldset.
for button_id in ("refreshBoard", "refreshTimeline", "refreshCanon", "refreshAgentReports", "loadDetails"):
    assert 'class="secondary icon-btn' in html.split('id="' + button_id + '"')[0][-40:], "Refresh buttons must be 28px icon buttons: #" + button_id
assert 'id="refreshBoard" aria-label="Refresh"' in html and 'data-i18n-title="app.writingViews.timeline.refresh"' in html, "Compact refresh buttons need localized accessible names instead of text"
lang_options = html.split('<select id="langSelect"', 1)[1].split("</select>", 1)[0]
for code, label in (("ja", "日本語 (EN)"), ("ko", "한국어 (EN)"), ("zh", "中文 (EN)"), ("de", "Deutsch (EN)"), ("fr", "Français (EN)")):
    assert '<option value="' + code + '" data-i18n="app.langSelect.' + code + '">' + label + "</option>" in lang_options, "Static language list must pre-sync with regions.json and mark EN stubs: " + code
checks_panel = html.split('id="panelChecks"', 1)[1].split('id="panelGenerate"', 1)[0]
assert checks_panel.count("<details>") == 5 and "Editorial Review" in checks_panel and "Continuity / integrity check" in checks_panel and "impactOutput" in checks_panel and "dependencyImpactOutput" in checks_panel and "crossDomainImpactOutput" in checks_panel and "contextOutput" in checks_panel and "walOutput" in checks_panel and "locationTimelineOutput" not in checks_panel and "eventLinksOutput" not in checks_panel, "Scene Checks keep continuity impact, Ledger dependency preview, cross-domain impact, Context/WAL/editorial/audit accordions; branch reference timelines live in the left Lore panel"
lore_panel = html.split('id="navPanelLore"', 1)[1].split('id="navResize"', 1)[0]
assert 'id="canonProposals"' in lore_panel and 'id="extractCanon"' in lore_panel and 'id="refreshCanon"' in lore_panel and 'id="locationTimelineOutput"' in lore_panel and 'id="eventLinksOutput"' in lore_panel and 'name="lore-reference"' in lore_panel, "Branch-level Canon Review and continuity timelines must live in the left Lore panel with stable ids (canon.js/continuity.js keep working)"
lore_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "lore.js").read_text(encoding="utf-8")
assert "locationTimelineCharacter" in lore_js and "eventLinkFilter" in lore_js, "Lore card clicks must feed character/event UIDs into the relocated timeline queries"
assert "proposeAuditAliasFromUi" in lore_js and "[data-lore-audit-alias]" in lore_js and 'aliasBtn.dataset.loreAuditAlias = "1"' in lore_js, "Lore audit alias action must be reachable from the audit output toolbar (delegated click), not only exported"
assert "navigator.lore.audit.aliasButton" in lore_js and "navigator.lore.audit.aliasPair" in lore_js, "Audit alias button/confirm must use localized keys in all 8 locales"
editor_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "editor.js").read_text(encoding="utf-8")
assert "Intl.Segmenter" in editor_js and "getSelectionSegments" in editor_js and "segmentText" in editor_js, "Editor segmentation must feature-detect Intl.Segmenter with a getSelectionText fallback (absent in Firefox 115 ESR baseline)"
canon_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "canon.js").read_text(encoding="utf-8")
assert "target_lang: opts.targetLang || null" in canon_js and "canon.llmExtract.langMismatch" in canon_js, "LLM Canon Extract must forward target_lang and surface lang_mismatch without blocking proposals"
fieldset_body = html.split('id="sceneDetailsFieldset"', 1)[1].split("</fieldset>", 1)[0]
assert '<fieldset id="sceneDetailsFieldset" class="stack" disabled>' in html and 'id="metaTime"' in fieldset_body and 'id="saveContinuity"' in fieldset_body, "Scene details must live in one fieldset that can be disabled as an empty state"
# Step 3 (JS logic): sheet-style clamp + popover focus, compare gating, fieldset/board gating, double-click guard.
assert "const safeSize = Math.max(12, Math.min(32, Number(cfg.size) || 16));" in scripts[6] and 'root.setProperty("--ed-size", safeSize + "px")' in scripts[6], "Sheet style font size must be clamped so blank or out-of-range input cannot break the editor CSS"
assert 'stylePopover.addEventListener("keydown"' in scripts[6] and 'event.key === "Escape"' in scripts[6] and "styleBtn.focus()" in scripts[6], "Escape in the Sheet style popover must return focus to the Aa button"
assert "function syncCompareControls()" in scripts[6] and '["compare", "compareA", "compareB"]' in scripts[6] and "syncCompareControls();" in scripts[6], "Diff controls must stay disabled until at least two Candidates exist"
assert 'const fieldset = $("sceneDetailsFieldset");' in scripts[5] and "fieldset.disabled = !structural" in scripts[5] and "board.disabled = !structural" in scripts[5] and "timeline.disabled = !structural" in scripts[5], "Empty target state must disable the details fieldset and board/timeline refresh through renderTarget"
assert "export async function withButtonBusy" in scripts[3] and 'btn.setAttribute("aria-busy", "true")' in scripts[3] and "withButtonBusy," in scripts[0], "Checks runs need a shared busy guard (disabled + aria-busy) against double clicks"
for call in ('withButtonBusy("runImpactAnalysis"', 'withButtonBusy("previewContext"', 'withButtonBusy("runEditorialReview"', 'withButtonBusy("runAudit"', 'withButtonBusy("runWalRecoveryCheck"'):
    assert call in scripts[16] or call in scripts[17], "Every Checks request must run behind the busy guard: " + call
for locale_code, native_label in (("ja", "日本語"), ("ko", "한국어"), ("zh", "中文")):
    locale_text = (ROOT / "novelforge_runtime" / "web" / "locales" / (locale_code + ".json")).read_text(encoding="utf-8")
    assert '"label": "' + native_label + '"' in locale_text, "Locale discovery must label CJK stubs by their native name, not English: " + locale_code
assert 'id="refreshBoard" aria-label="Refresh"' in html and 'data-i18n-attr="aria-label" disabled' in html, "Board/timeline/details refresh must start disabled until a structural target is selected"
assert '</section></div><section id="writingViewDiff"' in html and '</section></section><div id="inspectorResize"' in html, "Diff and Timeline panels must be siblings of #writingViewEditor (and inside #writingPane), not children hidden inside it; #writingPane must close before #inspectorResize"
assert 'aria-controls="writingViewEditor"' in html and 'aria-controls="writingViewDiff"' in html and 'aria-controls="writingViewTimeline"' in html, "Writing view tabs must point at their panels via aria-controls"
assert html.count('role="tabpanel"') >= 3 and 'id="writingViewEditor" role="tabpanel" aria-labelledby="viewEditor"' in html and 'role="tabpanel" aria-labelledby="viewDiff"' in html and 'role="tabpanel" aria-labelledby="viewTimeline"' in html, "Every writing view tab needs a matching tabpanel labelled by the tab"
assert '"Segoe UI"' in css, "Font families with spaces must be quoted in the font shorthand"

assert 'id="metaTargetWords"' in html and 'id="metaTargetChars"' in html and 'id="saveTargetCount"' in html, "Details form must expose target word/char inputs and their save button"
assert "target_word_count" in scripts[17] and "target_char_count" in scripts[17] and "parseTargetCount" in scripts[17], "Details module must serialize targets into the existing metadata keys"
assert 'withLock("saveTargetCount"' in scripts[17], "Target save must be serialized against double-submit like other details actions"
assert 'document.body.classList.toggle("typing", state.editorDirty)' not in scripts[6] and "markTypingActivity()" in scripts[6] and "setTimeout(() => document.body.classList.remove(\"typing\"), 1500)" in scripts[6] and "editorTargetProgress" in scripts[6], "Quiet-status typing must be activity-based with a 1500ms reset, not tied to dirty state"
assert 'if (state.writingView === "diff") compareCandidates();' in scripts[6], "Candidate diff must be lazy: loadDrafts may compare only on the Diff view"
assert "#editor + .an-container .an-editable" in css and "font-family:var(--ed-font)!important" in css and "font-size:var(--ed-size)!important" in css, "Sheet style must target the sibling .an-container AutumnNote mounts after #editor and override its inline font defaults"
assert 'deps.getEditorInstance?.()' in scripts[6] and "updateOptions({ theme: vendorTheme, themeVars:" in scripts[6] and 'el.addEventListener("change"' in scripts[6] and 'langEl.addEventListener("change"' in scripts[6], "Sheet style must apply through AutumnNote themeVars (with vendor theme) and react to select change events"
assert "getEditorInstance:()=>editorInstance" in scripts[0] and "onChange: () => updateEditorWordCount(true)" in scripts[0] and scripts[0].count("editorStyleApply?.()") >= 2, "App must expose the live editor to Sheet style, mark real input, and reapply style after editor recreation"
assert "bindTargetProgressRefresh" in scripts[17] and "bindTargetProgressRefresh(updateEditorWordCount)" in scripts[0], "Details load must refresh editor target progress through the injected callback"
assert '"metaTargetWords", "metaTargetChars"' in scripts[0], "Language switch must preserve unsaved target counts in the details form snapshot"
assert '$("saveTargetCount").disabled' in scripts[5], "Navigator renderTarget must disable the target save button for non-structural targets"
assert "font-variant-numeric:tabular-nums" in css, "Counters and numeric lists must use tabular numbers (Phase 2)"
assert ".target-progress{display:block" in css and "width:min(220px,100%)" in css, "Target progress must render as a visible-width block bar, not a zero-width inline span"
assert 'for="editReason"' in html and '<label for="editReason" data-i18n="editor.revisionReason">' in html, "Revision reason input must be bound to its visible label via for="
assert '<label for="mode" data-i18n="editor.generate.mode">' in html, "Mode select must be bound to its visible label via for="
assert '<label for="revision" data-i18n="editor.generate.revisionSource">' in html, "Revision source select must be bound to its visible label via for="
assert 'id="langSelect" aria-label="Interface language" data-i18n="accessibility.interfaceLanguage" data-i18n-attr="aria-label"' in html, "Language select needs an accessible name beyond title (title alone is not a label)"
assert 'id="navigatorPane" class="pane nav-pane stack" aria-label="Navigator" data-i18n="app.workspaceControls.navigator" data-i18n-attr="aria-label"' in html, "Navigator landmark must carry a unique localized aria-label"
assert 'id="inspectorPane" class="pane inspector-pane stack" aria-label="Inspector" data-i18n="inspector.title" data-i18n-attr="aria-label"' in html, "Inspector landmark must carry a unique localized aria-label"
assert "@media(prefers-reduced-motion:reduce)" in css and "@media(prefers-contrast:more)" in css and "body.typing" in css, "Quiet status bar must respect reduced-motion and high-contrast preferences"
assert "min-height:28px" in css and ":focus-visible" in css, "Interactive targets must be at least 28px with a visible focus indicator"
assert "--muted:oklch(38.0% 0.160 274deg)" in css and "--muted:oklch(31.8% 0.178 84deg)" in css, "Paper and Sepia muted text must meet the Phase 2 contrast targets"
assert "--panel:oklch(99.0% 0.016 97deg)" in css, "Paper panel must not be pure #FFFFFF (Phase 2 visual pass)"
assert "--bg:oklch(5.9% 0.036 277deg)" in css, "Obsidian background must stay off pure black (Phase 2 visual pass)"
assert "@media(prefers-contrast:more)" in css and "body.typing .workspace-status .status-divider,\n  body.typing .workspace-status:hover .status-divider,\n  body.typing .workspace-status:focus-within .status-divider{opacity:1}" in css, "prefers-contrast: more must outrank the typing fade (specificity fix)"
assert "#inspectorPane{container-type:inline-size;scroll-padding-top:" in css and "@container (max-width:460px)" in css and "@container (max-width:340px)" in css, "Inspector tabs must compact by pane width via container queries (Phase 2); the 2-up breakpoint sits at 460px so five tabs stay in one row at the default 310-346px Inspector width"
assert "button:disabled{opacity:.62;cursor:not-allowed}" in css, "Disabled buttons must stay legible at opacity .62"
assert "white-space:nowrap" in css and "text-overflow:ellipsis" in css and "overflow:hidden" in css, "Inspector tab labels must truncate with ellipsis instead of wrapping to two lines"
assert ".icon-btn{width:28px" in css and ".nav-pane .topline h2{font-size:.875rem" in css, "Navigator refresh controls must be compact 28px icons and section titles must fit one line"
assert 'class="secondary icon-btn quiet" id="refresh"' in html and 'data-i18n-title="navigator.branches.refresh"' in html, "Navigator refresh buttons must keep accessible localized names while rendering compact icons"
assert 'id="toggleNavigator" type="button" aria-expanded="true"' in html and 'id="toggleInspector" aria-expanded="true"' in html and 'id="btnEditorStyle" class="secondary icon-btn"' in html, "Pane toggles and Sheet style must be compact icon buttons with accessible names"
assert ".an-mention" in css and "--mention-underline" in css and ".zen-mode .an-mention" in css, "Entity mentions must use a dotted underline hidden in Zen/print (Phase 2)"
assert "h1{font-size:1.25rem;margin:0}" in css and "input,select,textarea,button{\n  font:inherit;" in css and "padding:.5625rem .625rem" in css, "Chrome typography/spacing must use rem units (Phase 2)"
# --- 2026-12-09 UI compaction blocks 1-4 (header/provider badge, pane restore,
#     document cards + copy-ID, candidate editor/Diff states, inspector dimming) ---
# Block 1: compact header + provider badge (hidden #connection/#providerTestStatus kept).
assert 'class="header-compact"' in html and 'id="providerBadge"' in html and 'class="provider-badge provider-unchecked"' in html and 'id="providerBadgeLabel"' in html, "Header must render the compact provider badge starting unchecked"
assert 'id="connection" class="sr-only"' in html and 'id="providerTestStatus"' in html and 'id="diagnosticsOutput"' in html and 'class="header-diagnostics"' in html, "Compact header must keep the hidden connection status, the provider test status and collapsed diagnostics"
assert "function renderProviderBadge(" in scripts[18] and 'window.NF_I18N?.t("app.status.providerBadgeTitle", { label })' in scripts[18] and "provider-unchecked" in scripts[18] and "provider-online" in scripts[18] and "provider-offline" in scripts[18], "Status board must render the provider badge (online/offline/unchecked) with a localized title"
assert scripts[18].count("renderProviderBadge(") >= 4, "Provider badge must sync from health(), health-error and the provider probe, not only from a successful probe"
assert "let providerStatusSeq = 0" in scripts[18] and "if (seq !== providerStatusSeq) return" in scripts[18], "Late health probes must not overwrite a newer provider/model selection or offline state"
assert 'id="testProvider"' in html and 'class="secondary icon-btn" id="testProvider"' in html and 'data-i18n="app.status.testModel"' in html and '<span aria-hidden="true">⚡</span>' in html and 'id="providerTestStatus" class="sr-only"' in html, "Header test button must be a compact ⚡ icon with the provider test status kept sr-only"
# Block 1: pane toggles + edge restore buttons (syncPaneToggleButtons owns glyph/label/hidden).
assert 'id="toggleInspector"' in html and 'id="toggleInspector" aria-expanded="true"' in html, "Inspector pane needs a collapse toggle mirroring the Navigator one"
assert 'id="restoreNavigator"' in html and 'id="restoreInspector"' in html and "hidden" in html.split('id="restoreInspector"', 1)[1].split("</button>", 1)[0], "Collapsed panes must offer hidden restore buttons at the writing-pane edges"
assert 'function syncPaneToggleButtons()' in scripts[0] and 'restoreNavigatorBtn.onclick' in scripts[0] and 'restoreInspectorBtn.onclick' in scripts[0] and 'syncPaneToggleButtons();' in scripts[0], "Restore buttons must be wired and the toggle state must re-sync after UI prefs load"
assert ".pane-restore{\n  position:static" in css and "[hidden]{display:none!important}" in css, "Restore buttons must show only for the matching collapsed pane and never while hidden ([hidden] global guard + static base restore rule)"
# Block 2: document cards with quiet copy-ID and hierarchy add-node hints.
assert "doc-card" in scripts[5] and 'data-copy-doc="' in scripts[5] and "navigator.copyId" in scripts[5] and "navigator.copiedId" in scripts[5] and "navigator.freeformBadge" not in scripts[5] and "ev.stopPropagation()" in scripts[5], "Freeform documents must render as cards with a quiet copy-ID button that does not reselect the document (no per-card Freeform badge — the section heading already says it)"
assert "navigator.addNodeHint" in scripts[5] and "icon-btn" in scripts[5], "Hierarchy add-node controls must be quiet icon buttons with a localized hint"
assert ".doc-card .doc-copy{" in css and ".doc-card .doc-status{" in css, "Document cards must keep the title/status on one quiet line"
# Block 3: candidate editor revision row, clamped previews and explicit Diff states.
assert "function syncEditParentLabel()" in scripts[6] and "function revisionReason()" in scripts[6] and 'id="editParentLabel"' in html and "editor.parentAsHelper" in scripts[6] and "editor.newRoot" in scripts[6], "Revision row must show the parent Candidate (or new root) as a quiet helper label"
assert "editor.revisionReasonPlaceholder" in scripts[6] and 'id="editReason"' in html and 'data-i18n-attr="placeholder"' in html.split('id="editReason"', 1)[1].split(">", 1)[0], "Empty revision reason must fall back to the localized placeholder text instead of a literal English string"
assert '<pre class="preview-clamped">' in scripts[6] and ".draft pre.preview-clamped{" in css, "Candidate previews must clamp to four lines instead of growing the list"
assert "editor.diffIdentical" in scripts[6] and scripts[6].count("editor.diffIdentical") >= 2 and "editor.needTwoVersions" in scripts[6] and "editor.needTwoVersionsInitial" not in scripts[6] and 'id="diffOutput"' in html and "editor.needTwoVersionsInitial" in html, "Diff must show explicit identical/<2-version states instead of a blank panel (the <2 state is written once into #diffOutput; the _Initial key stays only in the static #diffOutput markup)"
# 2026-12-10 six-bug probe round (live Chromium measurements):
# (1) half-cut glyph: preview used max-height+overflow:hidden with mismatched
#     line-height (1.6 prose vs 1.5em cap) — must be true line-clamp now.
assert "-webkit-line-clamp:4" in css and "calc(1.5em * 4" not in css, "Candidate previews must use true multi-line line-clamp, not max-height+hidden (half-cut glyph)"
# (4) theme/lang selects were 5rem wide — 'Obsidian'/'Русский' clipped at the arrow.
assert "width:5rem" not in css and ".workspace-controls .ctrl-select select{padding-left:26px;width:7rem" in css, "Workspace ctrl-selects must fit full option labels (7rem), not clip to 5rem"
# (2) duplicate empty state: #compareHint and #diffOutput .empty both rendered
#     the <2 message — syncCompareControls is the single owner, hint stays empty.
assert 'hint.textContent = "";' in scripts[6] and 'if (hint) hint.textContent = enough ? "" : ' not in scripts[6] and scripts[6].count("editor.needTwoVersions") >= 2, "Diff <2 empty state must render once (in #diffOutput), never also in #compareHint"
# (3) Diff toolbar: mode select stretched to the full row and the Compare
#     button wrapped to two lines, taller than the select.
assert "#diffMode{flex:0 1 auto;width:auto;max-width:240px}" in css and "#compare{flex:0 0 auto;white-space:nowrap}" in css, "Diff mode select must keep intrinsic width (max 240px) and Compare must stay one line"
# (5) Generate actions flow in-document; the Inspector is the single scroll
# container (see chrome round 3 block below — the former sticky row floated
# over the Writing mode / Revision selects and the nested .inspector-panel
# overflow produced a second scrollbar inside the Generation card).
assert "#panelGenerate .toolbar{position:static" in css and "#panelGenerate .toolbar{position:sticky" not in css, "Generate action row must flow in-document, never sticky over the form fields"
# Block 4: inspector hover-help wiring, dimmed report compare, scene save row, check chips.
assert 'id="reportCompareSection"' in html and "inspector.agents.reports.compare.hint" in html and "inspector.agents.reports.compare.needsTwo" in html, "Report comparison needs an honest empty state and hint in the Inspector"
assert '"is-dimmed"' in scripts[7] and '$("reportCompareSection")?.classList.toggle("is-dimmed", dim)' in scripts[7] and ".report-compare-section.is-dimmed{" in css, "Report compare section must dim and disable its controls until two reports exist"
assert 'class="check-status ' in scripts[17] and "check-warn" in scripts[17] and "check-good" in scripts[17] and "check-neutral" in scripts[17], "Chapter-board scene checks must render as status chips, not bare warning/good/neutral classes"
assert 'class="toolbar scene-save-row"' in html and ".scene-save-row{display:grid;grid-template-columns:minmax(0,1fr)" in css, "Scene details save row must use one full-width column so status feedback sits below actions"
assert ".scene-save-row .field-grow{" in css and "display:flex;flex-wrap:wrap" in css and ".scene-save-row #detailsStatus,.scene-save-row .status{" in css, "Scene save actions must wrap and keep long target feedback in its own row"
assert ".revision-row .parent-as-helper{" in css and "white-space:nowrap" in css and "font-size:12px" in css and "#writingViewEditor .revision-row{" in css and "flex-wrap:wrap" in css, "Revision parent helper is nowrap; revision row wraps"
assert "#editor + .an-container .an-toolbar{" in css and "max-height:none" in css and "flex-wrap:wrap" in css, "AutumnNote toolbar must override the more-specific legacy 44px nowrap rule"
assert ".writing-pane{max-height:none;overflow-x:clip}" in css and ".workspace-controls .ctrl-select select{padding-left:26px;width:7rem" in css, "Writing pane must clip horizontal overflow and the language select must fit its shrinkable flex slot (ctrl-select 7rem rule)"
# 2026-12-10 toolbar/Navigator/subtitle regression fixes: vendor SVG icons are
# outline drawings (fill="none" presentation attribute) — a forced
# fill:currentColor in our stylesheet painted them as solid blobs; the
# viewport-relative 32vw cap shrank only the Font select (the one select
# without a narrow/style class) while Size/Line kept their widths; the
# Navigator topline heading had no min-width:0 so flex could not shrink it
# below content at <=1180px; the word counter is an inline span inside a
# min-width:0 flex child of a nowrap toolbar, so its long localized text was
# clipped by overflow-x:clip instead of wrapping.
assert "fill:currentColor" not in css and "#editor + .an-container .an-toolbar svg{color:var(--text);" in css, "AutumnNote outline SVG icons must keep their fill=\"none\" presentation attribute (no forced fill)"
assert "min-width:64px" not in css and "max-width:min(11em,32vw)" not in css, "The viewport-relative AutumnNote select cap must stay removed so Font matches Size/Line widths"
assert ".nav-pane .topline{min-width:0}" in css and ".nav-pane .topline h2{font-size:.875rem" in css and "min-width:0}" in css, "Navigator section headings must shrink with ellipsis inside the 220px column instead of stretching the panel"
assert ".writing-toolbar #editorWordCount{" in css and "display:inline-flex" in css and "min-width:0" in css, "The editor word counter must wrap inside the writing toolbar instead of being clipped (inline-flex pill with min-width:0, superseding the old display:block model)"
# 2026-12-10 five-bug screenshot round: (A) the wide container-query rule
# "#panelScene .toolbar button{flex:1 1 30%}" matched EVERY toolbar button in
# the scene tab — including #extractCanon — stretching it to the panel width
# on two lines; narrowed to the save-row group plus an explicit cap.
assert "#panelScene .toolbar button{flex:1 1 30%}" not in css and "#extractCanon{flex:0 0 auto;width:auto;max-width:100%;white-space:nowrap}" in css, "Canon extract button must keep intrinsic one-line width (no flex stretch, no wrap, no width:100% from the global button rule)"
# (B) live probe: a long freeform card measured 463px inside a 248px panel —
# .doc-status/.topline without min-width:0 in the grid stack stretched the
# card (and pushed the refresh icon past the pane edge).
assert ".doc-card{min-width:0}" in css and "#documents{min-width:0}" in css and ".doc-card .topline{min-width:0}" in css and "min-width:0;white-space:nowrap" in css, "Freeform document cards must truncate inside the Navigator instead of stretching the pane"
# (V) probe: toolbar bar already follows --panel2, but vendor paints selects
# with --an-bg (sheet color) — on Sepia they read as cold white fields.
assert "#editor + .an-container .an-toolbar .an-select{" in css and "background-color:var(--panel2)" in css, "AutumnNote toolbar selects must follow the bar surface in every app theme"
# (G) revision row used align-items:end, pinning the Parent helper to the
# input baseline; center alignment pairs it with the field and the button.
assert '#writingViewEditor .revision-row{\n  flex:none;\n  margin-top:8px;\n  display:flex;\n  flex-wrap:wrap;\n  align-items:center;\n  gap:8px 12px;\n}' in css, "Revision row is a compact center-aligned wrapping grid"
# (D) icon buttons were measured a true 28x28 in the probe (the 'oval' was
# the clipped refresh button from bug B); keep the strict contract asserted.
assert ".icon-btn{\n  width:32px;min-width:32px;height:32px;min-height:32px;padding:0;" in css and "flex:0 0 auto" in css, "Icon buttons must stay strict non-shrinking targets (32px box, multiline token block)"
assert 'id="editReason" placeholder="manual author revision" data-i18n="editor.revisionReasonPlaceholder"' in html, "Revision reason placeholder must be localized (manual author revision) via data-i18n"
# Block 3 (continued): saving must reset the field, not write a literal English reason back.
assert '$("editReason").value = "";' in scripts[6], "After save the reason field must reset to empty so the localized placeholder shows"
# 2026-12-09 audit follow-up: status sr-only preservation, chapter board target,
# hierarchy node clicks, datalist UID pickers, editor fill, quiet refresh, footer.
assert 'el.classList.remove("good", "bad")' in scripts[3], "status() must not overwrite sr-only layout class on #connection"
assert '$("chapterBoard")' in scripts[17] and 'id="chapterBoard"' in html, "loadChapterBoard must render into the central #chapterBoard, not the Inspector #sceneTimeline"
assert 'data-node-target="' in scripts[5] and "hierarchy-node" in scripts[5], "Hierarchy nodes must be clickable/openable as a whole, not only via the Open button"
assert 'uidCharacters' in scripts[12] and 'uidCharacters' in scripts[16] and 'id="uidCharacters"' in html and 'id="uidLocations"' in html and 'id="uidEvents"' in html, "Continuity UID fields must offer name-based datalist pickers fed by the continuity index"
assert "#editor + .an-container .an-editable{\n  flex:1 1 auto" in css and "#prompt,#agentPrompt{min-height:96px" in css, "Editor must fill free height and prompt textareas must stay resizable with a minimum height"
assert "quiet" in html and ".icon-btn.quiet{opacity:.65}" in css, "Secondary refresh buttons must render quietly"
assert all(key in scripts[18] for key in ("app.databaseReady", "app.databaseUnavailable", "app.databaseUnknown")) and all(('"'+key+'"') in (ROOT / "novelforge_runtime" / "web" / "locales" / "en.json").read_text(encoding="utf-8") for key in ("databaseReady", "databaseUnavailable", "databaseUnknown")), "Footer workspace status must expose localized SQLite ready/unavailable/unknown states only"
# 2026-12-09 layout proportion follow-up: popover diagnostics, full-height
# editor chain, proportional clamp() panes, sticky/large pane toggles.
assert ".diagnostics-popover{" in css and "position:absolute" in css and "width:min(520px" in css and "max-height:60vh" in css and ".diagnostics-popover .diagnostics-output{" in css, "Open Runtime diagnostics must render as an anchored popover inside max-height, not grow the header"
assert ".writing-pane{\n  position:relative" in css and "#writingViewEditor>.panel{display:flex" in css and "#editor.autumnnote-editor{\n  flex:1 1 auto" in css and "#editor + .an-container .an-editable{\n  flex:1 1 auto" in css and "min-height:45vh" in css, "Editor chain must stretch: writing pane -> candidate panel -> #editor host -> sibling .an-container -> .an-editable"
assert "clamp(250px,19vw,340px)" in css and "clamp(310px,24vw,440px)" in css, "Side panes must declare clamp() fallbacks so the grid breathes proportionally at zoom-out and wide viewports"
assert ".nav-heading{" in css and "position:sticky" in css and css.count("position:sticky") >= 2, "Navigator collapse header and Inspector heading must stick while their panes scroll"
assert "#toggleNavigator,#toggleInspector{" in css and "width:2rem" in css and "font-size:15px" in css and "font-weight:700" in css, "Both pane-collapse buttons must be 32px targets with a larger glyph"
# 2026-12-09 layout follow-up 2: editor must not paint over the revision
# label, navigator collapse gets its own sticky heading, body owns the
# viewport height, and AutumnNote toolbar icons scale with em.
assert "#writingViewEditor .an-container{" in css and "overflow:hidden" in css and "#editor + .an-container .an-editable{\n  flex:1 1 auto;min-height:45vh;overflow-y:auto;" in css and '#writingViewEditor .revision-row label[for="editReason"]{\n  margin:0;\n  white-space:nowrap;\n}' in css, "Editor container must clip to its flex slot and scroll only inside .an-editable so it never overlaps the Revision reason label"
assert 'class="nav-heading"' in html and html.index('class="nav-heading"') < html.index(">Story branches<"), "Navigator collapse button must live in its own .nav-heading above the Story branches card"
assert ".nav-heading{\n  display:flex" in css and "position:sticky;top:0;z-index:15" in css and "margin-top:-0.75rem" in css and ".nav-pane>.panel:first-child{position:sticky" not in css, "Only .nav-heading sticks in the navigator; the Story branches card scrolls normally"
assert "body{\n  margin:0;" in css and "height:100dvh;" in css and "body>main.workspace-grid{flex:1 1 auto;min-height:0;height:auto}" in css, "Body must own the 100dvh column so the workspace-status footer is never clipped"
assert "#editor + .an-container .an-toolbar svg{color:var(--text);width:1.125em" in css and "width:1.875em" not in css, "AutumnNote toolbar SVG icons scale with em; the removed fixed-em button sizing must not return (vendor sizes win)"
# 2026-12-09 layout follow-up 3: AutumnNote isolation block, Zen/both-
# collapsed full-width cascade fix, restore buttons hidden in Zen.
assert ".an-portal select" in css and ".an-portal button" in css and "--an-font-size:0.875rem" in css, "AutumnNote portal dialogs must be isolated from app-global form rules and scale via --an-font-size"
assert "main.workspace-grid.nav-collapsed.inspector-collapsed,\nmain.workspace-grid.zen-mode{grid-template-columns:minmax(0,1fr)!important;width:100%}" in css and "main.workspace-grid.nav-collapsed.inspector-collapsed #writingPane,\nmain.workspace-grid.zen-mode #writingPane{grid-column:1/-1!important" in css, "Zen and both-collapsed states must stretch the writing pane to the full grid width with full-specificity cascade rules"
assert ".zen-mode .pane-restore{display:none!important}" in css, "Pane-restore arrows must stay hidden in Zen mode (exit via Zen button or Esc)"
# 2026-12-10 narrow-viewport fix (live Chromium probe): at <=1180px with the
# Navigator collapsed, the legacy global .nav-collapsed !important template
# (later in file than the tablet media block) plus
# ".nav-collapsed #inspectorPane{grid-column:5}" (ID+class) outranked the
# tablet placements, squeezing the Inspector into an implicit 5th column
# (26px sliver with clipped tabs, grid computed "1018px 0px 0px 0px 26px").
# The end-of-file full-specificity guard must keep the tablet layout; the
# collapsed panes also carry inert (skills §3) via syncPaneToggleButtons.
assert "main.workspace-grid.nav-collapsed{grid-template-columns:minmax(0,1fr)!important}" in css and "main.workspace-grid.nav-collapsed #inspectorPane{grid-column:1/-1}" in css and "main.workspace-grid.inspector-collapsed{grid-template-columns:220px minmax(0,1fr)!important}" in css, "At <=1180px the end-of-file guard must keep the tablet grid for collapsed panes; the Inspector spans the full width below the editor instead of landing in an implicit column"
assert 'navPane.inert = navCollapsed' in scripts[0] and 'inspPane.inert = insCollapsed' in scripts[0], "Collapsed panes must be inert so Tab focus never lands inside them"
assert 'const zen = w.classList.contains("zen-mode")' in scripts[0], "Zen mode must sync pane inert state with the toggle buttons"
# AutumnNote toolbar second-row clip (live probe): the flex column container
# shrank the toolbar to its 44px min-height and the editable background covered
# the wrapped rows; the bar must keep its natural wrapped height.
assert "#editor + .an-container .an-toolbar{background:var(--ed-bar,var(--panel2));flex:none;flex-wrap:wrap" in css, "AutumnNote toolbar must not shrink as a flex column child; wrapped rows need the bar's natural height"
# 2026-12-09 layout follow-up 4: restore arrows in-flow, compact writing
# toolbar (single row), toolbar selects aligned to the 30px button row.
assert ".pane-restore{\n  position:static" in css and "[hidden]{display:none!important}" in css, "Restore arrows must stay in-flow at the pane edges, not absolutely positioned over the breadcrumb ([hidden] global guard)"
assert ".writing-toolbar{\n  display:flex" in css and ".workspace-controls{" in css and ".writing-toolbar>div:first-child{\n  display:flex" in css and "gap:6px 10px;min-width:0;flex:1 1 17rem" in css and ".workspace-controls .search-trigger{" in css, "Writing toolbar must wrap (title keeps a 17rem floor) instead of squeezing the title block; controls stay on one row whenever the pane is wide enough"
assert "#editor + .an-container .an-toolbar .an-select{\n  flex:none" in css and "#editor + .an-container .an-toolbar .an-select{font-size:.875rem" not in css, "AutumnNote selects keep natural vendor sizing (12px font / 30px height from the final block)"
# 2026-12-10 layout follow-up 5: natural AutumnNote toolbar (vendor sizes,
# wrap within groups when the available width is narrow), accent restore chips overlaying the top row when a
# pane is collapsed, 28px icon workspace controls with mini-icon selects.
assert "#editor + .an-container .an-toolbar .an-btn-group{flex:0 1 auto;flex-wrap:wrap" in css and "#editor + .an-container .an-toolbar .an-select{\n  flex:none;font-size:12px;height:30px" in css, "AutumnNote toolbar must keep natural vendor sizing and wrap by group instead of shrinking controls"
assert "main.workspace-grid.nav-collapsed #writingPane>.pane-restore-left,\nmain.workspace-grid.inspector-collapsed #writingPane>.pane-restore-right{\n  position:absolute" in css and "main.workspace-grid.nav-collapsed .writing-toolbar{margin-left:36px}" in css and "color-mix(in srgb,var(--accent) 16%,var(--panel))" in css, "Collapsed-pane restore chips must overlay the top row in line with the shifted writing toolbar"
assert ".ctrl-select{" in css and ".workspace-controls .icon-btn{width:28px" in css and 'class="ctrl-select-icon"' in html and ">⛶<" in html and "app.workspaceControls.zenTitle" in html and "app.workspaceControls.searchIconTitle" in html, "Zen/Search must be 28px icon buttons and language/theme selects carry left mini-icons"
# 2026-12-10 toolbar cascade cleanup: dead layers removed (never-matching
# .autumnnote-editor descendants, legacy nowrap/44px scroller, fixed-em
# button/select sizing, 42vw select cap); vendor theme class now driven
# explicitly (sheet preset + data-theme) and overflow/bubble options pinned.
assert ".autumnnote-editor .an-toolbar" not in css and ".autumnnote-editor .an-editable" not in css, "Dead .autumnnote-editor descendant rules must stay removed (vendor mounts .an-container as a sibling)"
assert "max-height:44px" not in css and "42vw" not in css and "width:1.875em" not in css, "Legacy 44px scroller, 42vw select cap and fixed-em button sizing must stay removed"
assert "theme: vendorTheme, themeVars:" in scripts[6] and 'cfg.bg === "slate"' in scripts[6] and 'cfg.bg === "oled"' in scripts[6] and '["obsidian", "oled"].includes(document.documentElement.dataset.theme)' in scripts[6], "Sheet style must drive the vendor theme class (dark presets / obsidian app theme) alongside themeVars"
assert 'toolbarOverflow: "wrap"' in scripts[0] and 'bubbleToolbarItems: ["bold", "italic", "underline", "strikethrough", "link", "foreColor", "hiliteColor", "inlineCode", "removeFormat"]' in scripts[0] and 'theme: ["paper", "sepia"].includes(document.documentElement.dataset.theme) ? "light" : "dark"' in scripts[0], "AutumnNote.create must pin toolbarOverflow/bubbleToolbarItems and seed the vendor theme from data-theme"
# 2026-12-09 matryoshka follow-up: frameless candidates wrapper, compact
# draft cards with prose previews (clamp preserved), compact side-pane
# controls that spare tabs/icon-buttons/toggles, compare-section gap.
assert "#panelCandidates>.panel{background:transparent;border:0;padding:0}" in css, "Candidates wrapper must drop its border/padding so cards sit on the Inspector background"
assert ".inspector-panel .draft{padding:8px 10px}" in css and ".inspector-panel .draft pre{\n  font:14px/1.6 var(--ed-font,ui-serif,Georgia,serif);" in css and "max-height:min(420px,55vh)" in css, "Inspector draft cards must be compact with a prose-font, transparent preview box"
assert ".inspector-panel .draft pre.preview-clamped{" in css, "Clamped candidate previews must keep their 4-line cap after the prose preview rule"
assert ".inspector-panel .draft{padding:8px 10px}" in css and "min-height:30px" in css, "Side-pane controls must shrink to 13px/30px while sparing tabs, icon buttons and restore chips (compact draft padding + 30px floor remain)"
assert "#toggleNavigator,#toggleInspector{\n  width:2rem" in css and "padding:0" in css and ".nav-pane .panel,.inspector-pane .panel{padding:0.625rem 0.75rem}" in css, "Pane toggles keep zero padding and side panels lose the 1rem card inset"
assert ".report-compare-section{display:grid;gap:8px}" in css, "Compare saved reports must space its button from the dashed empty state"
# 2026-12-10 layout4 probe round (live Chromium measurements at 1440/1181/1100px
# and saved Inspector widths 280/480px): (1) the writing toolbar kept
# flex-wrap:nowrap with flex:none controls, squeezing the title block to
# ~239px at 1181px (breadcrumb wrapped to two lines, word counter clipped);
# below 980px the toolbar must wrap and the title may not shrink below 17rem.
assert ".writing-toolbar{align-items:flex-start;flex-wrap:wrap}" in css and ".writing-toolbar>div:first-child{min-width:min(100%,17rem)}" in css and ".workspace-controls{flex:1 1 auto;justify-content:flex-start}" in css, "Below 980px the writing toolbar must wrap instead of squeezing the Writing Surface title, and workspace controls must shrink/wrap"
# (2) the ctrl-selects carried min-width:0, so 'Obsidian'/'Русский' truncated
# at the native clear arrow; 5.5rem keeps the full label readable.
assert "min-width:5.5rem" in css and ".workspace-controls .ctrl-select select{padding-left:26px;width:7rem;max-width:7rem;min-width:5.5rem" in css, "Workspace ctrl-selects must not shrink below their longest option label"
# (3) the 36px Candidate-editor topline stacked above the AutumnNote toolbar;
# the Aa Sheet style button now anchors the right end of .writing-view-tabs
# (migrated out of the vendor toolbar, where its auto margin stranded it in
# an empty right strip) and the topline is clipped to a visually-hidden heading.
assert "editor-topline" in html and "#writingViewEditor>.panel>.topline.editor-topline{position:absolute" in css and 'document.querySelector("#editor + .an-container .an-toolbar")' not in scripts[0] and 'styleBtn.classList.add("in-toolbar")' not in scripts[0] and "anToolbar.appendChild(styleBtn)" not in scripts[0] and "#btnEditorStyle{margin-left:auto;flex:none;align-self:center;anchor-name:--editor-style-anchor}" in css and html.index('id="btnEditorStyle"') > html.index('class="writing-view-tabs"'), "Sheet style Aa must sit at the right end of the writing row (never inside the vendor toolbar, where auto-margin strands it in an empty right strip) and the redundant 36px Candidate editor topline must collapse to a hidden heading"
# (4) at center widths 519-598px the revision-row grow field (flex-basis 15rem)
# pushed Save onto its own line with an orphaned gap; grow now starts small so
# field+parent+Save share one line, and Save stays nowrap hugging the edge.
assert ".revision-row>.grow{\n  display:flex;\n  align-items:center;\n  gap:8px;\n  flex:1 1 16rem;\n  min-width:min(100%,14rem);\n}" in css and ".revision-row #saveRevision{\n  flex:0 0 auto;\n  width:auto;\n  padding:5px 12px;\n  font-size:13px;\n  min-height:30px;\n  white-space:nowrap;\n}\n.revision-row #saveRevision{\n  margin-left:auto;\n}" in css, "Save as new Candidate must stay on the Revision reason row; the grow field starts small so field+parent+Save share one line"
# (5) compressed Inspector: the heading had no gap/wrap ('Inspector' +
# 'Selected target' touch), and Generate buttons could stretch/wrap onto two
# lines at saved widths; both rows now wrap with intrinsic button sizing.
assert "gap:8px;flex-wrap:wrap" in css and ".inspector-heading>span{min-width:0;overflow-wrap:anywhere}" in css, "Inspector heading must keep an 8px gap and wrap the Selected target caption instead of touching the title"
assert "#panelGenerate .topline{gap:8px;flex-wrap:wrap}" in css and "#panelGenerate #targetInfo{min-width:0;max-width:100%;overflow-wrap:anywhere" in css and "#panelGenerate .toolbar button{flex:0 1 auto;width:auto;max-width:100%;white-space:nowrap}" in css, "Generate target pill must wrap inside the panel and action buttons must keep intrinsic one-line sizing, never stretched or two-line"
# 2027-01-01 writing UX: auto-load latest Candidate text, one-click quick
# chapter target, separate Save / Save & Accept buttons and Next chapter.
assert "function autoSelectLatestDraftForEditing()" in scripts[6] and 'drafts.find(x => x.status === "accepted") || drafts[drafts.length - 1]' in scripts[6] and "autoSelectLatestDraftForEditing();" in scripts[6], "Editor must auto-select the accepted/latest Candidate when a target loads clean with no selection"
assert 'class="secondary" id="saveRevision" data-i18n="editor.saveRevision" disabled>' in html and 'id="saveAndAcceptRevision"' in html and 'data-i18n="editor.saveAndAccept"' in html and 'class="primary" id="saveAndAcceptRevision"' in html, "Candidate editor must expose secondary Save as new Candidate and primary Save & Accept buttons"
assert "runSaveAndAccept" in scripts[6] and "opts.skipConfirm" in scripts[6] and 'lock("saveAndAcceptRevision"' in scripts[6] and "saveAndAcceptRevision" in scripts[6], "Save & Accept must reuse the accept flow without the card confirmation prompt and stay serialized"
assert "async function ensureQuickChapterTarget(content)" in scripts[0] and "ensureQuickChapterTarget," in scripts[0] and "async function createAndOpenNextChapter()" in scripts[0] and 'id="quickNextChapter"' in html and "quickNextChapterBtn" in scripts[0] and 'data-i18n="editor.nextChapter"' in html, "Saving without a target and Next chapter must create the branch/project/book/chapter chain on demand"
assert ".revision-row #saveAndAcceptRevision," in css and ".writing-toolbar #quickNextChapter{" in css, "New Save & Accept and Next chapter buttons must carry wrapping-safe compact styles"
for locale_code in ("en", "ru"):
    locale_text = (ROOT / "novelforge_runtime" / "web" / "locales" / (locale_code + ".json")).read_text(encoding="utf-8")
    for locale_key in ('"saveAndAccept"', '"nextChapter"', '"defaultProjectTitle"', '"defaultBookTitle"', '"defaultChapterTitle"'):
        assert locale_key in locale_text, "Missing " + locale_key + " in " + locale_code + " locale"
for source in scripts:
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=False) as stream:
        stream.write(source)
        path = stream.name
    try:
        result = _node("--check", path)
        if result is not None and result.returncode:
            raise AssertionError(result.stderr or result.stdout or "Node syntax check failed")
    finally:
        Path(path).unlink(missing_ok=True)

with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as stream:
    stream.write(scripts[1] + "\n" + """
const assert = require("assert");
const cases = [
  ["opening\\nold paragraph\\nclosing", "opening\\nnew paragraph one\\nnew paragraph two\\nclosing"],
  ["a\\nremove this middle paragraph\\nb\\nc", "a\\nb\\nc"],
  ["same\\nsame\\nlast", "same\\ninserted\\nsame\\nlast"]
];
for (const [before, after] of cases) {
  const edits = NovelForgeDiff.diffLines(before, after);
  assert.strictEqual(edits.filter(x => x.type !== "insert").map(x => x.value).join("\\n"), before);
  assert.strictEqual(edits.filter(x => x.type !== "delete").map(x => x.value).join("\\n"), after);
}
// Phase 7 slice 6: token-level diffRich reconstruction + word granularity.
const richCases = [
  ["opening\\nold paragraph\\nclosing", "opening\\nnew paragraph one\\nnew paragraph two\\nclosing"],
  ["The brave knight entered.", "The new knight entered."],
  ["В лесу стояла тихая ночь.", "В лесу стояла громкая ночь."],
  ["", ""],
  ["same\\nsame", "same\\nsame"],
  ["a\\tb, c!", "a\\tb, d?"]
];
for (const [before, after] of richCases) {
  const segs = NovelForgeDiff.diffRich(before, after);
  const fakeA = before === "" ? [] : before.split("\\n");
  const fakeB = after === "" ? [] : after.split("\\n");
  const joinedA = segs.flatMap(s => s.kind === "equal" ? s.lines : s.a);
  const joinedB = segs.flatMap(s => s.kind === "equal" ? s.lines : s.b);
  assert.deepStrictEqual(joinedA, fakeA);
  assert.deepStrictEqual(joinedB, fakeB);
  for (const seg of segs) {
    if (seg.kind !== "change") continue;
    for (const pair of seg.pairs) {
      if (!pair.tokenized) continue;
      assert.strictEqual(pair.aParts.map(p => p.value).join(""), pair.a);
      assert.strictEqual(pair.bParts.map(p => p.value).join(""), pair.b);
    }
  }
}
const brave = NovelForgeDiff.diffTokens("The brave knight", "The new knight");
assert.strictEqual(brave.tokenized, true);
assert.deepStrictEqual(brave.ops.map(o => o.type + ":" + o.value), ["equal:The", "equal: ", "delete:brave", "insert:new", "equal: ", "equal:knight"]);
assert.deepStrictEqual(NovelForgeDiff.tokenize("В лесу!"), ["В", " ", "лесу", "!"]);
const huge = "word ".repeat(1500);
assert.strictEqual(NovelForgeDiff.diffTokens(huge, huge + "extra").tokenized, false);
const cjk = "中".repeat(60);
assert.strictEqual(NovelForgeDiff.diffTokens(cjk, cjk).tokenized, false);
""")
    diff_test_path = stream.name
try:
    result = _node(diff_test_path)
    if result is not None and result.returncode:
        raise AssertionError(result.stderr or result.stdout or "Myers diff reconstruction test failed")
finally:
    Path(diff_test_path).unlink(missing_ok=True)

print("Standalone authoring UI JavaScript syntax passed")


state_source = scripts[4]
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=False) as stream:
    stream.write(state_source + "\n" + """
import assert from "node:assert/strict";
const snapshot = captureNavigationContext(state);
assert.equal(isNavigationContextCurrent(state, snapshot), true);
state.targetUid = "different-target";
assert.equal(isNavigationContextCurrent(state, snapshot), false);
state.targetUid = null;
const defaults = normalizeUIPreferences({});
assert.equal(state.branch, null);
assert.equal(state.targetType, "freeform");
assert.equal(state.activeRequestUid, null);
assert.equal(state.activePipelineRequestUid, null);
assert.equal(state.pipelineCancelRequested, false);
assert.equal(defaults.theme, "obsidian");
assert.equal(normalizeUIPreferences({theme: "oled"}).theme, "oled");
assert.equal(normalizeUIPreferences({theme: "unknown"}).theme, "obsidian");
assert.equal(defaults.tab, "scene");
assert.equal(defaults.writingView, "editor");
assert.equal(defaults.runtimeProfile, "stable");
assert.equal(normalizeUIPreferences({runtimeProfile: "creative"}).runtimeProfile, "creative");
assert.equal(defaults.navWidth, 260);
assert.equal(defaults.inspectorWidth, 360);
assert.equal(defaults.widthsCustomized, false);
assert.equal(normalizeUIPreferences({widthsCustomized: true}).widthsCustomized, true);
assert.equal(normalizeUIPreferences({widthsCustomized: "yes"}).widthsCustomized, false);
const bounded = normalizeUIPreferences({navWidth: 999, inspectorWidth: 1, theme: "bad", tab: "bad", writingView: "bad"});
assert.equal(bounded.navWidth, 400);
assert.equal(bounded.inspectorWidth, 280);
assert.equal(bounded.theme, "obsidian");
assert.equal(bounded.tab, "scene");
assert.equal(bounded.writingView, "editor");
const memory = {value: "{broken", getItem() { return this.value; }, setItem(_key, value) { this.value = value; }};
assert.equal(readUIPreferences(memory).writingView, "editor");
writeUIPreferences(memory, UI_STORAGE_KEY, {theme: "paper", branchUid: "b1", runtimeProfile: "creative", activeRequestUid: "transient"});
const saved = JSON.parse(memory.value);
assert.equal(saved.theme, "paper");
writeUIPreferences(memory, UI_STORAGE_KEY, {theme: "oled"});
assert.equal(JSON.parse(memory.value).theme, "oled");
assert.equal(saved.branchUid, "b1");
assert.equal(saved.runtimeProfile, "creative");
assert.equal("activeRequestUid" in saved, false);
""")
    state_test_path = stream.name
try:
    result = _node(state_test_path)
    if result is not None and result.returncode:
        raise AssertionError(result.stderr or result.stdout or "UI state preference tests failed")
finally:
    Path(state_test_path).unlink(missing_ok=True)


# Behavioral regression tests for workspace shortcuts (no browser required).
shortcut_script = scripts[10] + r'''
import assert from "node:assert/strict";
const calls = [];
let prevented = 0;
const actions = {
  openCommandPalette: () => calls.push("open"),
  closeCommandPalette: () => calls.push("close"),
  isCommandPaletteOpen: () => true,
  saveCandidate: () => calls.push("save"),
  generateCandidate: () => calls.push("generate")
};
function fire(key, targetId = "", extra = {}) {
  return handleWorkspaceShortcut({
    key, ctrlKey: true, metaKey: false, shiftKey: false, altKey: false,
    defaultPrevented: false, isComposing: false, repeat: false,
    target: { id: targetId, closest: () => null },
    preventDefault() { prevented += 1; },
    ...extra
  }, actions);
}
assert.equal(fire("s"), true);
assert.equal(fire("k"), true);
assert.equal(fire("Enter", "prompt"), true);
assert.equal(fire("Enter", "agentPrompt"), false);
assert.equal(fire("Enter", "noteContent"), false);
assert.equal(fire("Enter", "prompt", {isComposing: true}), false);
assert.equal(fire("Enter", "prompt", {repeat: true}), false);
assert.deepEqual(calls, ["save", "open", "generate"]);
assert.equal(prevented, 3);
assert.equal(handleWorkspaceShortcut({key: "Escape", defaultPrevented: false, preventDefault() { prevented += 1; }}, actions), true);
assert.equal(calls.at(-1), "close");
assert.equal(prevented, 4);
'''
with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=False) as stream:
    stream.write(shortcut_script)
    shortcut_test_path = stream.name
try:
    result = _node(shortcut_test_path)
    if result is not None and result.returncode:
        raise AssertionError(result.stderr or result.stdout or "Workspace shortcut behavioral tests failed")
finally:
    Path(shortcut_test_path).unlink(missing_ok=True)

# --- 2026-12-11 defect-pass (critical 1-7 + important subset) ---
dom_js = scripts[3]
i18n_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "i18n.js").read_text(encoding="utf-8")
assert '$("sceneExtras")?.classList.remove("hidden")' not in scripts[17], "#1 sceneExtras visibility must be owned only by renderTarget"
assert 'COUNT_GROUPS' in scripts[16] and 'continuityKnowledgeCount' in scripts[16] and 'continuityPresenceCount' in scripts[16] and 'continuityEventsCount' in scripts[16], "#2 continuity pills must sum rows per group"
assert 'zen-mode' in scripts[10] and 'exitZen' in scripts[10] and 'exitZen: () => {' in scripts[0], "#3 Esc must exit zen mode before popover handling"
assert 'id="appStatus"' in html and 'id="appAlert"' in html and 'role="status"' in html and 'role="alert"' in html and 'export function notify(' in dom_js, "#4 global successes/errors must use footer live regions"
assert 'aria-valuenow", state.widthsCustomized ? String(state.navWidth) : "auto"' not in scripts[14] and 'syncHandleAria' in scripts[14] and 'PANE_LIMITS' in scripts[14] and 'aria-valuetext' in scripts[14], "#5 separator aria-valuenow must be numeric px, palettes centralized"
assert 'new Date(raw).getTime()' not in scripts[6], "#6 draft dates must come from formatDate only (SQLite/Safari-safe)"
assert 'const navigatorFeature=createNavigator' in scripts[0] and 'window.navigator.platform' in scripts[0] and 'window.navigator).userAgentData' in scripts[0] and '<kbd>Ctrl+K</kbd>' not in html, "#7 platform detection must use window.navigator (feature rename); the kbd hint left the 28px Search button (it overflowed into Zen) — the shortcut now lives in the aria-label/title only"
assert 'id="zenToggle"' in html and 'data-i18n-attr="aria-label"' in html.split('id="zenToggle"', 1)[1].split(">", 1)[0] and 'data-i18n-attr="aria-label"' in html.split('id="openSearchPalette"', 1)[1].split(">", 1)[0], "#8 zen/search aria-labels must localize via data-i18n-attr"
assert 'Number(((t[7] || "") + "00").slice(0, 3))' in i18n_js, "#22 fractional milliseconds must pad to 500ms"
assert 'id="promptDialog"' in html and 'export function askText(' in dom_js and 'export function askConfirm(' in dom_js and 'window.prompt(' not in "".join(scripts) and 'window.confirm(' not in "".join(scripts), "#25 native prompt/confirm must be replaced by the shared dialog"
assert 'acceptConfirmTitle' in scripts[6] and 'rejectConfirmTitle' in scripts[6], "#18 accept/reject must confirm through the shared dialog"
assert 'diff-marker' in scripts[6], "#19 inline diff must carry +/- markers, not color alone"
assert 'role="combobox"' in html and 'aria-controls="commandResults"' in html and 'syncComboboxState' in scripts[15] and 'trapPaletteTab' in scripts[15], "#17 palette needs combobox pattern + Tab trap"
assert 'commands.noMatches' in scripts[15], "#17 empty palette state must be localized"
assert 'tabindex="-1"' in scripts[15] and 'el.tabIndex >= 0' in scripts[15] and 'palette.contains(active)' in scripts[15], "#17 palette options must stay out of the Tab order; Tab traps inside the modal palette"
assert 'e.key === " "' in scripts[15] and 'e.isComposing' in scripts[15], "#17 palette IME guard + Enter/Space run from a focused option"
assert 'node-title' in scripts[5] and 'data-node-select' in scripts[5] and 'role="button" tabindex="0" aria-label="' not in scripts[5], "#13 hierarchy nodes: plain container, title is its own button"
assert 'navigator.nodeTypes.' in scripts[5], "#14 node type pill must be localized"
assert 'AbortedError' not in scripts[2] and 'API_TIMEOUT_MS' in scripts[2] and 'AbortController' in scripts[2], "#35 fetch must time out via AbortController"
assert 'STUB_LOCALES' not in i18n_js and 'complete === false' in i18n_js, "#21 stub suffix from server complete flag, no hardcoded list"
assert '.prompt-dialog{' in css, "Shared prompt dialog must be themed by app tokens"

# --- 2026-12-11 Canon UI completion pass ------------------------------------
# canon.js must use only declared deps (askText/askConfirm/notify/
# withButtonBusy), separate approve/reject/apply confirmations, keep
# askText cancel semantics (null) distinct from ok-empty (""), and surface
# VersionConflict without losing the draft (notify + status + reload).
canon_js = scripts[13]
assert "export function createCanonFeature({ $, $$, api, state, esc, status, notify, i18n, editor, loadBranches, canonRecordMarkup, askText, askConfirm, withButtonBusy, loadDrafts, onApply })" in canon_js, "Canon feature must declare notify/askText/askConfirm/withButtonBusy/loadDrafts deps explicitly"
assert "deps.askText" not in canon_js, "Canon must not reference an undeclared deps object"
assert "canon.approveTitle" in canon_js and "canon.rejectTitle" in canon_js and "canon.applyTitle" in canon_js and "canon.applyMessage" in canon_js, "Approve/reject/apply must have separate localized confirmations"
assert "common.applyInCanon" in canon_js and "common.approveProposal" in canon_js and "common.reject" in canon_js, "Canon confirmations must use the localized action labels"
assert 'if (reason === null) return;' in canon_js and 'if (!confirmed) return;' in canon_js, "Cancelling the reason prompt or confirmation must abort the Canon action"
assert 'e.code === "VersionConflict"' in canon_js and "await loadCanonProposals()" in canon_js, "VersionConflict must reload Canon proposals instead of losing the draft"
assert "withButtonBusy(button, run)" in canon_js and "canonAction(b.dataset.canon, b.dataset.id, b)" in canon_js, "Canon actions must pass the clicked button to the busy guard"
assert "canon.applied" in canon_js and "canon.reviewed" in canon_js and "notify(" in canon_js, "Canon success must be announced via localized notify/status"
assert 'const canon=createCanonFeature({' in scripts[0] and "notify,i18n,editor" in scripts[0] and "askText,askConfirm,withButtonBusy" in scripts[0], "app.js must inject notify/askText/askConfirm/withButtonBusy into Canon"
assert "confirmText" in dom_js and "ok.textContent = confirmText || strings.ok" in dom_js, "askText must accept confirmText and fall back to strings.ok"
assert 'id="themeSelect" aria-label="Interface theme" data-i18n="accessibility.theme" data-i18n-attr="aria-label"' in html, "Theme select needs a localized accessible name (aria-label) like the language select"

# --- 2026-12-11 chrome round 2 (live probe at 1440/1181/1100px + Inspector
# 300/280px): (1) Search was a 28px .icon-btn whose .search-trigger content
# (emoji + <kbd>Ctrl+K</kbd>) overflowed both sides and covered the Zen icon —
# it is now a true centered 28px icon button with the kbd hidden at every
# width; (2) the NOVELFORGE WORKSPACE eyebrow duplicated the header title and
# ate ~14px of vertical space — removed; (3) .writing-view-tabs carried its
# own border-bottom on top of the panel border — now borderless;
# (4) inspector tabs at ~300px fell into a 2+2+1 grid (3 rows, ~101px) — the
# container/mobile rules now use 3 columns capped at 2 rows.
assert 'class="eyebrow"' not in html, "The NOVELFORGE WORKSPACE eyebrow must stay removed (duplicates the header title)"
assert ".workspace-controls .search-trigger{" in css and "width:28px;min-width:28px" in css and ".workspace-controls .search-trigger kbd{display:none}" in css, "Search must be a true centered 28px icon button; its kbd hint must never overflow into Zen"
assert ".writing-tabs-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid var(--line);flex:none}" in css and ".writing-view-tabs{" in css and ("border-bottom:0;flex:1 1 auto" in css or "border-bottom:none;flex:1 1 auto;min-width:0" in css), "Writing view tabs must keep their separator line on the .writing-tabs-bar owner (round 6 supersedes the round-2 removal); the tabs themselves stay borderless"
assert ".inspector-tabs{flex-wrap:wrap}" in css and "grid-template-columns:repeat(2,minmax(0,1fr))" not in css, "Inspector tabs must wrap at <=280px container width, one row above it"

# --- 2026-12-11 chrome round 3 (live probes probe_round3_before.py +
# probe_round3_gen.py at 1440/1181px, Inspector 300/480px, stretched
# Generation content): (1) Generate/Cancel floated over the mode/revision
# selects — measured overlaps of 62.5px (#prompt, 1440x520) and 33px
# (#mode, 1181x600) once the sticky row engaged; (2) the scroll actually
# happened inside #panelGenerate (scrollTop 300 there, 0 on the pane) —
# a nested scrollbar inside the Generation card; (3) the Canon button is
# healthy on HEAD (201px, one line, flex:0 0 auto at card widths
# 274/320/454px) and the eyebrow stays absent (DOM count 0), so those two
# sightings point at a stale runtime/cache, not the shipped code.
assert ".inspector-panel{display:none;min-height:0;overflow:visible}" in css, "Inspector panels must not own a nested scrollbar; #inspectorPane is the single scroll container"
assert "#panelGenerate .panel{position:static}" in css and "#panelGenerate .toolbar{position:static" in css, "Generation card and its action row must flow statically (no sticky float over the fields)"
assert "#panelGenerate .toolbar button{flex:0 1 auto;width:auto;max-width:100%;white-space:nowrap}" in css, "Generate/Cancel keep intrinsic one-line width"

# --- 2026-12-11 chrome round 4 (Sepia screenshot ~430px Inspector): sticky
# heading (53px) + two tab rows pushed the Generation card ~155px down.
# Live probe probe_round4_before/after.py: tabs now stay ONE row (repeat(5),
# labels wrap inside the button) down to a 340px container, then 3+2;
# measured hero (>= pane top -> Generation card) 158.5px -> 130.5px at
# 430px, 155px -> 149px at the default 346px, no clipped labels at
# 280-430px in RU/EN. The<=240px single-column rule (5 rows) is removed;
# compact tab padding lands after the rem block so it actually wins.
assert ".inspector-sticky-head{" in css and "position:sticky;top:0;z-index:12" in css and "padding-top:4px;padding-bottom:6px;border-bottom:1px solid var(--line)" in css and "border-bottom:1px solid var(--line);padding:4px 0" in css, "Inspector heading/tab bar must keep compact bottom padding (chatty chrome above the card)"
assert "@container (max-width:280px){\n  .inspector-tabs{flex-wrap:wrap}" in css, "Tabs wrap at <=280px container width, one row above it"
assert "@container (max-width:240px)" not in css and "grid-template-columns:minmax(0,1fr)}\n}" not in css, "The single-column five-row tab stack must stay removed"
# Chrome round 5 (three screenshots): the heading stuck alone while the
# tab bar scrolled underneath it (probe: tab gap -280px after scroll),
# long single-word tab labels spilled out of their buttons, and the
# narrow pane could grow a horizontal scrollbar from wide cards.
assert 'class="inspector-sticky-head"' in html and ".inspector-sticky-head{" in css and "position:sticky;top:0;z-index:12" in css and "margin-top:-0.75rem;padding-top:0.75rem" in css, "Inspector heading and tab bar must stick as one unit while the pane scrolls"
assert ".inspector-tabs button{" in css and "min-width:0" in css and "white-space:nowrap" in css and "text-overflow:ellipsis" in css and "overflow:hidden" in css, "Tab labels must truncate with ellipsis inside the button instead of spilling out"
assert ".inspector-pane{display:flex;flex-direction:column;gap:.625rem;overflow-x:clip}" in css and ".inspector-pane>.inspector-panel,.inspector-pane>.inspector-panel .panel{min-width:0}" in css, "Inspector pane must clip horizontal overflow and block children must shrink below content"
# Chrome round 6 (user audit of three screenshots): normalization pass.
# Heading groups title+caption (no space-between stranding), Aa leaves
# the writing tablist (tablist children must be tabs), the sticky tabbar
# offset derives from --inspector-head-h, tab labels wrap by word with a
# 3+2 fallback at <=400px, and the provider status truncates in the header.
assert 'class="inspector-title"' in html and ".inspector-heading .inspector-title{display:flex" in css and ".inspector-heading #toggleInspector{order:-1" in css, "Inspector heading must group title+caption and push the toggle right"
assert "--inspector-head-h:51px" in css and ".inspector-sticky-head{" in css and "position:sticky;top:0" in css, "Inspector sticky head uses a single wrapper (no hardcoded tab offset) while --inspector-head-h remains for pane scroll-padding"
assert ".header-controls #providerTestStatus{" in css and "text-overflow:ellipsis" in css, "Provider test status must truncate with ellipsis instead of stretching the header"
assert ".inspector-tabs button{" in css and "font-size:12px" in css and "white-space:nowrap" in css and "text-overflow:ellipsis" in css and "@container (max-width:280px)" in css, "Tab labels must truncate with ellipsis (no mid-word breaks) at compact sizes"
assert 'id="btnEditorStyle"' in html and 'style="margin-left:auto"' not in html.split('id="btnEditorStyle"', 1)[1].split(">", 1)[0], "Sheet style Aa must not carry an inline margin (CSS owns its alignment)"

# --- 2026-12-12 wc-num/crumb cleanup + color-mix fallbacks + forced-colors:
# the live editor counter uses .wc-num spans (editor.js) and the navigator
# breadcrumb uses .crumb-project/.crumb-branch/.crumb-target; the parallel
# .nf-num/.nf-crumb-* scheme and dead app.js exports are removed. Legacy
# engines (Chrome 109) ignore color-mix(), so every use needs a solid
# fallback declaration immediately before it; Windows High Contrast needs
# an explicit forced-colors block for active tabs, focus and status cues.
assert "nf-num" not in css and "nf-crumb" not in css and "formatWordCountBadge" not in scripts[0] and "renderBreadcrumbParts" not in scripts[0], "Dead nf-* counter/breadcrumb scheme and app.js exports must stay removed (wc-num/crumb-* are the live classes)"
assert 'span.className = "wc-num"' in scripts[6] and 'el?.classList.toggle("bad", state.editorDirty)' in scripts[6], "Editor counter must render wc-num number spans and mark the dirty (unsaved) state with the bad class"
assert 'makeSpan("crumb-project"' in scripts[5] and 'makeSpan("crumb-branch"' in scripts[5] and 'makeSpan("crumb-target"' in scripts[5], "Navigator breadcrumb must render semantic Project/Branch/Target spans"
assert ".writing-toolbar #editorWordCount .wc-num" in css and ".writing-toolbar #breadcrumb .crumb-sep" in css, "Live wc-num spans (and separator styling) must be styled in the writing toolbar"
assert "background:var(--panel2);\n  background:color-mix(" in css and "background:transparent;background:color-mix(" in css and "background:var(--panel);background:color-mix(" in css, "color-mix() uses must keep an immediate solid fallback for legacy engines"
assert "@media(forced-colors:active)" in css and "background:Highlight" in css, "Active tabs and status cues must stay distinguishable under Windows forced colors"

# --- Phase 4: POV/output-language propagation from the Generate form.
# #generatePov/#generateOutputLang/#generateEffective live in index.html;
# app.js resolves effective values (POV only for scene/chapter, language:
# explicit -> project metadata default) and sends them with every generate;
# agents.js shares the same selection for Agent Roles; details.js includes
# them in the context preview. Freeform never sends a stale scene POV.
assert 'id="generatePov"' in html and 'id="generateOutputLang"' in html and 'id="generateEffective"' in html and 'aria-live="polite"' in html.split('id="generateEffective"', 1)[1].split(">", 1)[0], "Generate form needs POV + prose-language fields and a polite effective-values live region"
assert "function effectiveGenerateValues(targetType)" in scripts[0] and 'targetType==="scene"||targetType==="chapter"' in scripts[0], "effectiveGenerateValues must scope POV to scene/chapter targets only"
assert "pov_char" in scripts[0] and "output_lang" in scripts[0], "Generate payload must forward pov_char and output_lang"
assert "updateGenerateEffectiveHint" in scripts[0], "app.js must render the effective POV/language hint before launch"
assert "effectiveGenerateValues" in scripts[7] and "roleGenerateValues" in scripts[7] and "pov_char" in scripts[7] and "output_lang" in scripts[7], "Agent Roles must share the Generate POV/language selection (freeform forced to null pov)"
assert "pov_char" in scripts[17] and "output_lang" in scripts[17], "Context preview must include pov_char/output_lang"

# --- Stage 6.3: compact Generate panel (localStorage toggle, no inline handlers) ---
assert 'id="generateCompactToggle"' in html, "Generate panel compact toggle missing"
assert 'data-generate-secondary="1"' in html, "Generate panel secondary blocks must be marked for compact mode"
assert 'nf_generate_compact' in scripts[0], "Generate compact mode must persist in localStorage"
assert 'generate-compact' in css, "Generate compact mode CSS hook missing"
assert 'applyGenerateCompact(generateCompactEnabled)' in scripts[0], "Language switch must refresh compact toggle label"

# --- Stage 6.4: prompt history ArrowUp/Down only at boundaries (or Alt) for multiline cursor movement ---
assert "promptHistoryNavigate(-1)" in scripts[0] and "promptHistoryNavigate(1)" in scripts[0]
assert "atStart" in scripts[0] and "atEnd" in scripts[0]
assert "e.altKey || atStart" in scripts[0] and "e.altKey || atEnd" in scripts[0]
assert "e.isComposing || e.keyCode === 229" in scripts[0].split("promptHistoryNavigate(-1)",1)[0][-600:], "Prompt history keydown must guard IME composition"

load_tests = __import__("helpers").make_load_tests()
# --- Phase 6 slice 3: Compile/Export panel + module wiring ---
export_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "export.js").read_text(encoding="utf-8")
assert 'export function createExportFeature' in export_js and '"/api/export"' in export_js and 'renderMarkdownFragment' in export_js, "Export module must call /api/export and render previews through markdown.js"
assert 'id="exportPanel"' in html and 'id="exportPreset"' in html and 'id="exportFormat"' in html and 'id="exportMode"' in html and 'id="exportPreview"' in html and 'id="exportDownload"' in html and 'id="exportPreviewOutput"' in html, "Navigator must expose the Compile/Export panel with preset/format/mode/preview/download controls"
assert 'id="exportIncludeTitles"' in html and 'id="exportMarkMissing"' in html and 'id="exportExpandMentions"' in html and 'id="exportIncludeProvenance"' in html, "Export panel must expose titles/missing/mentions/provenance toggles"
assert 'createExportFeature' in scripts[0] and 'featureRegistry.register("export", exportFeature' in scripts[0] and 'activateFeature("export")' in scripts[0], "App entry must wire the export feature"
assert '"/modules/export.js": ("modules/export.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "Export module must be registered in the static whitelist"
assert 'function refresh()' in export_js, "Export feature must expose a refresh() alias"

# --- Phase 6 slice 4: Import panel + module wiring ---
import_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "import.js").read_text(encoding="utf-8")
assert 'export function createImportFeature' in import_js and '"/api/import"' in import_js and 'askConfirm' in import_js, "Import module must call /api/import behind an explicit confirmation"
assert 'id="importPanel"' in html and 'id="importFile"' in html and 'id="importMode"' in html and 'id="importReason"' in html and 'id="importPreview"' in html and 'id="importConfirm"' in html and 'id="importPreviewOutput"' in html, "Navigator must expose the Import panel with file/mode/reason/preview/confirm controls"
assert 'createImportFeature' in scripts[0] and 'featureRegistry.register("import", importFeature' in scripts[0] and 'activateFeature("import")' in scripts[0], "App entry must wire the import feature"
assert '"/modules/import.js": ("modules/import.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "Import module must be registered in the static whitelist"
assert 'function refresh()' in import_js, "Import feature must expose a refresh() alias"

# --- Phase 6 slice 5: SillyTavern World Info (Lore tab panel) + Author's Note (Details) ---
worldinfo_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "worldinfo.js").read_text(encoding="utf-8")
assert 'export function createWorldInfoFeature' in worldinfo_js and '"/api/world-info"' in worldinfo_js and 'askConfirm' in worldinfo_js, "World Info module must call /api/world-info behind an explicit confirmation"
assert 'id="worldInfoFile"' in html and 'id="worldInfoReason"' in html and 'id="worldInfoPreview"' in html and 'id="worldInfoConfirm"' in html and 'id="worldInfoExport"' in html and 'id="worldInfoPreviewOutput"' in html, "Lore tab must expose the World Info panel with file/reason/preview/confirm/export controls"
assert 'createWorldInfoFeature' in scripts[0] and 'featureRegistry.register("world-info", worldInfoFeature, [], { kind: "integration"' in scripts[0] and 'activateFeature("world-info")' in scripts[0], "App entry must wire the world info feature"
assert '"/modules/worldinfo.js": ("modules/worldinfo.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "World Info module must be registered in the static whitelist"
assert 'function refresh()' in worldinfo_js, "World Info feature must expose a refresh() alias"
assert 'id="worldInfoPolicyDetails"' in html and 'id="worldInfoPolicyList"' in html and 'id="worldInfoPolicyEntry"' in html and 'id="worldInfoPolicyVisibility"' in html and 'id="worldInfoPolicyRole"' in html and 'id="worldInfoPolicyKnownBy"' in html and 'id="worldInfoPolicyReason"' in html and 'id="worldInfoPolicyClassify"' in html and 'id="worldInfoPolicyUnclassify"' in html, "Lore tab must expose World Info classification controls"
assert 'id="worldInfoDryRunScan"' in html and 'id="worldInfoDryRunPov"' in html and 'id="worldInfoDryRunParticipants"' in html and 'id="worldInfoDryRunRun"' in html and 'id="worldInfoDryRunOutput"' in html, "Lore tab must expose World Info dry-run inputs and output"
assert 'id="worldInfoDryRunTurn"' in html and 'id="worldInfoDryRunTurnOrdinal"' in html and 'id="worldInfoDryRunState"' in html and 'id="worldInfoDryRunAdvanced"' in html, "World Info dry-run must expose optional turn/state snapshot controls (4B wiring)"
assert '/api/world-info?branch_uid=' in worldinfo_js and 'action: "dry_run"' in worldinfo_js and 'submitPolicyChange("classify"' in worldinfo_js and 'submitPolicyChange("unclassify"' in worldinfo_js, "World Info module must load stored policy entries, classify/unclassify and dry-run through /api/world-info"
assert 'state_snapshot' in worldinfo_js and 'turnIdentity' in worldinfo_js and 'turnOrdinal' in worldinfo_js, "World Info dry-run must pass turn/state_snapshot for sticky/cooldown/delay/probability/state-condition wiring"
assert 'metaStateCondition' in worldinfo_js and 'metaSticky' in worldinfo_js and 'metaCooldown' in worldinfo_js and 'metaDelay' in worldinfo_js and 'metaProbability' in worldinfo_js and 'Activation: {value}' in worldinfo_js, "World Info policy list must surface activation metadata (sticky/cooldown/delay/probability/recursion/state condition)"
assert 'expected_source_hash' in worldinfo_js and 'expected_revision' in worldinfo_js and 'expected_version' in worldinfo_js, "World Info classification must send CAS fields"
assert 'author_only' in worldinfo_js and 'author_knowledge' in worldinfo_js and 'known_by' in worldinfo_js and 'character_belief' in worldinfo_js and 'rumor' in worldinfo_js, "World Info classification must enforce the author-only/author-knowledge pair and known_by rules"
assert 'VersionConflict' in worldinfo_js and 'preserveForm: true' in worldinfo_js, "World Info classification conflicts must reload and preserve form input"
assert 'innerHTML' not in worldinfo_js and 'eval(' not in worldinfo_js, "World Info policy UI must render via DOM builders only"

# --- §4B: Ledger fact policy (visibility/epistemic_role) via Canon Proposal -----
lore_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "lore.js").read_text(encoding="utf-8")
policy_gov_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "policy-governance.js").read_text(encoding="utf-8")
canon_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "canon.js").read_text(encoding="utf-8")
dom_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "dom.js").read_text(encoding="utf-8")
web_py = (ROOT / "novelforge_runtime" / "web.py").read_text(encoding="utf-8") + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
) + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
)
assert 'id="ledgerPolicyDetails"' in html and 'id="ledgerPolicyRefresh"' in html and 'id="ledgerPolicyRecord"' in html and 'id="ledgerPolicyVisibility"' in html and 'id="ledgerPolicyRole"' in html and 'id="ledgerPolicyKnownBy"' in html and 'id="ledgerPolicyReason"' in html and 'id="ledgerPolicyAuthorCorrection"' in html and 'id="ledgerPolicyPropose"' in html and 'id="ledgerPolicyStatus"' in html and 'id="ledgerPolicyCurrent"' in html and 'id="ledgerPolicyWarning"' in html, "Lore tab must expose Ledger policy proposal controls"
assert ('/api/ledger/records?branch_uid=' in policy_gov_js and 'propose_ledger_policy' in policy_gov_js and 'user_correction: true' in policy_gov_js), "Policy governance module must load Ledger records and create policy proposals via Canon Proposal API"
assert ('author_only' in policy_gov_js and 'author_knowledge' in policy_gov_js and 'known_by' in policy_gov_js and 'character_belief' in policy_gov_js and 'rumor' in policy_gov_js), "Policy governance module must enforce author_only/author_knowledge pair and known_by rules"
assert ('loadLedgerPolicyRecords' in policy_gov_js and 'proposeLedgerPolicyChange' in policy_gov_js and 'bindLedgerPolicy' in policy_gov_js), "Policy governance module must expose Ledger policy helpers"
assert 'visibility' in dom_js and 'epistemic_role' in dom_js and 'known_by' in dom_js and 'dom.visibility' in dom_js and 'dom.epistemicRole' in dom_js and 'dom.knownBy' in dom_js, "Canon record markup must display visibility/epistemic_role/known_by"
assert 'user_correction' in canon_js and 'canon.applyPolicyTitle' in canon_js and 'canon.applyPolicyMessage' in canon_js, "Canon apply flow must confirm explicit author correction for policy proposals"
assert 'propose_ledger_policy' in web_py and 'user_correction' in web_py and '/api/ledger/records' in web_py, "Web API must expose ledger records read endpoint and policy proposal action"

# --- §4B slice 3: Source Policy + Summary taint + author-only purge UI --------
assert 'id="sourcePolicyDetails"' in html and 'id="sourcePolicyKind"' in html and 'id="sourcePolicyUid"' in html and 'id="sourcePolicyLoad"' in html and 'id="sourcePolicySave"' in html and 'id="sourcePolicyVisibility"' in html and 'id="sourcePolicyRole"' in html and 'id="sourcePolicyKnownBy"' in html and 'id="sourcePolicyReason"' in html and 'id="sourcePolicyStatus"' in html and 'id="sourcePolicyCurrent"' in html and 'id="sourcePolicyWarning"' in html, "Lore tab must expose Source Policy controls"
assert 'id="summaryTaintDetails"' in html and 'id="summaryTaintRefresh"' in html and 'id="summaryTaintManifest"' in html and 'id="summaryTaintClear"' in html and 'id="summaryTaintStatus"' in html and 'id="summaryTaintOutput"' in html and 'id="summaryTaintReason"' in html, "Lore tab must expose Summary taint controls"
assert 'id="ledgerPurgeRecord"' in html and 'id="ledgerPurgeReason"' in html and 'id="ledgerPurgeConfirm"' in html and 'id="ledgerPurgePreview"' in html and 'id="ledgerPurgeRun"' in html and 'id="ledgerPurgeOutput"' in html, "Lore tab must expose author-only Ledger purge controls"
assert 'loadSourcePolicy' in policy_gov_js and 'saveSourcePolicy' in policy_gov_js and 'bindSourcePolicy' in policy_gov_js and '/api/source-policy?branch_uid=' in policy_gov_js and 'expected_source_hash' in policy_gov_js and 'expected_revision' in policy_gov_js, "Policy governance module must expose Source Policy load/save with CAS"
assert 'loadSummaryTaintStatus' in policy_gov_js and 'loadSummaryTaintManifest' in policy_gov_js and 'clearSummaryTaint' in policy_gov_js and '/api/summary-taint?branch_uid=' in policy_gov_js and '/api/summary-taint/manifest?branch_uid=' in policy_gov_js and '/api/summary-taint/clear' in policy_gov_js, "Policy governance module must expose Summary taint status/manifest/clear flow"
assert 'previewAuthorOnlyPurge' in policy_gov_js and 'runAuthorOnlyPurge' in policy_gov_js and '/api/ledger/purge-preview?branch_uid=' in policy_gov_js and '/api/ledger/purge-author-only' in policy_gov_js and 'expected_record_version' in policy_gov_js, "Policy governance module must expose author-only purge preview/run flow"
assert 'sourcePolicy.authorOnlyWarning' in html or 'author_only' in html, "Source Policy UI must warn about author_only consequences"
assert 'target_record_uid' in web_py and 'expected_version' in web_py, "Ledger policy proposal API must require target record identity and expected_version"
assert 'id="authorNoteText"' in html and 'id="authorNoteDepth"' in html and 'id="authorNoteRole"' in html and 'id="saveAuthorNote"' in html and 'id="clearAuthorNote"' in html, "Details form must expose Author's Note text/depth/role fields with save/clear controls"

# --- §6.2: Prompt presets panel + module wiring -----
presets_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "presets.js").read_text(encoding="utf-8")
assert 'export function createPresetsFeature' in presets_js and '"/api/presets/save"' in presets_js and '"/api/presets/mix"' in presets_js and '"/api/presets/export' in presets_js, "Presets module must call the §6.2 preset routes"
assert 'id="presetsDialog"' in html and 'id="presetsBtn"' in html and 'id="presetsClose"' in html and 'id="presetSelect"' in html and 'id="presetCategory"' in html and 'id="presetSearch"' in html and 'id="presetModules"' in html and 'id="presetBudget"' in html, "Presets must live in a separate settings dialog (#presetsDialog) opened from the header (#presetsBtn)"
assert 'id="presetSave"' in html and 'id="presetDelete"' in html and 'id="presetFull"' in html and 'id="presetSampling"' in html and 'id="presetPreviewBtn"' in html and 'id="presetDiffBtn"' in html, "Presets dialog must expose save/delete/delta-full/sampling/preview/diff controls"
assert 'id="mixPrimary"' in html and 'id="mixWeirdness"' in html and 'id="mixModel"' in html and 'id="mixFlavors"' in html and 'id="mixApply"' in html, "Genre Mixer must expose primary/weirdness/model/flavors/apply controls"
assert 'id="presetFile"' in html and 'id="presetStExport"' in html and 'id="presetStImport"' in html and 'id="presetRole"' in html and 'id="presetBind"' in html and 'id="presetUnbind"' in html, "SillyTavern exchange and binding controls must be present"
assert 'id="generatePreset"' in html and 'id="presetRoleGenerate"' in html, "Generate form must expose the preset select and binding-role select"
assert 'createPresetsFeature' in scripts[0] and 'featureRegistry.register("presets", presetsFeature' in scripts[0] and 'activateFeature("presets")' in scripts[0], "App entry must wire the presets feature"
assert '"/modules/presets.js": ("modules/presets.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "Presets module must be registered in the static whitelist"
assert 'function refresh()' in presets_js and 'getSelectedUid' in presets_js, "Presets feature must expose refresh() and getSelectedUid()"
assert "preset_uid" in scripts[0] and "generatePreset" in scripts[0], "Generate payload must forward preset_uid from the Generate select"
assert "preset_uid" in scripts[7] and "roleGenerateValues" in scripts[7], "Agent Roles must forward preset_uid through roleGenerateValues"
assert ".innerHTML" not in presets_js and "innerHTML =" not in presets_js, "Presets UI must render through textContent/DOM builders only, never raw HTML sinks"
assert 'saveWriting("author_note"' in scripts[17] and 'meta.author_note' in scripts[17], "Details module must load and save the Author's Note through the existing writing/save action"
assert 'on' + 'click="' not in html and 'on' + 'change="' not in html and 'on' + 'input="' not in html, "No inline event handlers may appear in markup (CSP script-src 'self')"
assert "innerHTML" not in worldinfo_js, "World Info preview must render through textContent/DOM builders only, never innerHTML"
assert 'id="summaryText"' in html and 'id="summaryRole"' in html and 'id="generateSummary"' in html and 'id="saveSummary"' in html and 'id="clearSummary"' in html, "Details form must expose the summary block (text/role/generate/save/clear) next to the Author's Note"
assert 'saveWriting("summary"' in scripts[17] and "scene_summary" in scripts[17] and "chapter_summary" in scripts[17], "Details module must load and save chapter/scene summaries through the writing/save action"
assert '"/api/agent-roles/run"' in scripts[17] and "source_draft_uid" in scripts[17] and '"/api/drafts?' in scripts[17], "Summary generation must run planner/line_editor against the accepted draft as source Candidate"
assert "askConfirm" in scripts[17] and "askText" in scripts[17], "Summary save must require explicit confirmation and an audit reason before writing"
assert 'askText,askConfirm' in scripts[0], "App entry must inject askText/askConfirm into the Details feature"
lore_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "lore.js").read_text(encoding="utf-8")
assert 'id="loreShowMore"' in html and 'id="loreList"' in html, "Lore tab must expose the bounded-render Show more control next to the card list"
assert "PAGE_SIZE = 100" in lore_js and "windowed" in lore_js and "renderLimit" in lore_js, "Lore rendering must cap the DOM window (first 100 cards) while counters keep using the full list"
assert "setTimeout" in lore_js and ", 120" in lore_js, "Lore search input must debounce renders by 120 ms on large indexes"
assert "loreShowMore" in lore_js and "renderLimit += PAGE_SIZE" in lore_js, "Show more must widen the Lore render window in page steps"
assert 'id="downloadBackup"' in html and 'id="backupStatus"' in html, "Header diagnostics must expose the backup download control with a status region"
assert '"/api/backup/download"' in scripts[0] and "createObjectURL" in scripts[0] and "downloadVerifiedProjectBackup" in scripts[0], "App entry must own the single verified .db backup download handler"
assert "projectMenuBackup" not in scripts[18] and "downloadBackup" not in scripts[18], "Status board must not register duplicate Backup download handlers"
assert "app.backup.restoreHint" in html, "Header must carry the CLI-only restore instruction (no live restore from the browser)"

assert 'id="projectMenu"' in html and 'id="projectMenuButton"' in html and 'id="projectMenuExport"' in html and 'id="projectMenuImport"' in html and 'id="projectMenuBackup"' in html and 'id="projectMenuFindReplace"' in html, "Header must expose the Project menu with nav items over the existing panels"
assert 'id="projectMenuFindReplace"' in html and 'disabled' not in html.split('id="projectMenuExport"')[1].split('id="projectMenuFindReplace"')[1][:120], "Find & Replace must be enabled now that the Checks panel is wired"
assert 'projectMenuFindReplace' in scripts[0] and 'workspace.setInspectorTab("checks")' in scripts[0] and '$("findReplaceFind")' in scripts[0], "Project menu Find & Replace must open Checks and focus its search field"
assert "bindProjectMenu" in scripts[18] and '"exportPanel"' in scripts[18] and '"importPanel"' in scripts[18], "Project menu must navigate to the existing Export/Import panels"
assert "header-project-menu" in (ROOT / "novelforge_runtime" / "web" / "style.css").read_text(encoding="utf-8"), "Project menu styles must live in style.css with theme tokens"
assert 'id="loreRegistryBody"' in html and 'class="entity-registry"' in html, "Lore tab must expose the entity registry table over the continuity index"
assert "renderRegistry" in lore_js and "data-lore-registry-id" in lore_js and "openInLore" in lore_js, "Registry rows must open the corresponding Lore card"
assert 'id="exportStats"' in html and 'id="exportStatsOutput"' in html, "Export panel must expose manuscript statistics as a compile-gap preview"
assert '"/api/stats/manuscript' in export_js and "loadStats" in export_js, "Export statistics must load from the read-only stats endpoint"

# --- Phase 7 slice 6 (п. 335): Cross-Branch Compare + word-level diff --------
bc_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "branchcompare.js").read_text(encoding="utf-8")
assert 'id="branchCompareSelect"' in html and 'id="compareBranchesBtn"' in html and 'id="branchCompareStatus"' in html and 'id="branchDiffOutput"' in html and 'id="applyBranchMergeBtn"' in html and 'app.writingViews.diff.branch.title' in html and 'app.writingViews.diff.branch.applyButton' in html, "Diff view must expose the Cross-Branch Compare panel (Phase 7 slice 6)"
assert 'import { createBranchCompareFeature } from "./modules/branchcompare.js";' in scripts[0] and 'createBranchCompareFeature({' in scripts[0], "App entry must wire the Cross-Branch Compare feature"
assert 'export function createBranchCompareFeature' in bc_js and '"/api/drafts/manual"' in bc_js and 'parent_draft_uid' in bc_js and 'diffRich' in bc_js and 'isNavigationContextCurrent' in bc_js, "Cross-Branch Compare must diff accepted texts via diffRich and create ONE child Candidate via /api/drafts/manual under the navigation-context guard"
assert 'innerHTML' not in bc_js, "Cross-Branch Compare must render through DOM builders/textContent only (LLM/manuscript text is untrusted)"
assert 'el("del", "diff-tok-del"' in bc_js and 'el("ins", "diff-tok-ins"' in bc_js and 'aria-pressed' in bc_js, "Word-level parts must render as <del>/<ins> DOM nodes and paragraph picks must be aria-pressed toggles"
assert 'diffTokens' in scripts[1] and 'diffRich' in scripts[1] and 'MAX_TOKEN_STEPS=2000' in scripts[1], "web/diff.js must expose the token-level diffRich built on the shared Myers core"
assert '"/modules/branchcompare.js": ("modules/branchcompare.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "Branch compare module must be registered in the static whitelist"
assert '.branch-compare{' in css and '.diff-change-block{' in css and '.diff-tok-del{' in css and '.diff-tok-ins{' in css and '.diff-hunk-actions button[aria-pressed="true"]{' in css and '.diff-tok-del,.diff-tok-ins{text-decoration:underline wavy HighlightText}' in css, "Cross-Branch diff needs the change-block/toggle styles plus forced-colors rules (never color alone: markers + del/ins semantics)"

# --- Phase 7: Alt+↑/↓ neighbour-scene stepping ---------------------------------
# shortcuts.js gains a narrowly-scoped Alt branch BEFORE the `!mod` guard
# (pure Alt only, never inside the editor/form/palette/dialog); navigator.js
# resolves the neighbour by order_index within the CURRENT chapter only and
# switches through selectHierarchyTarget (which owns the unsaved-confirm).
assert 'key === "arrowup" || key === "arrowdown"' in scripts[10] and 'actions.selectSiblingScene' in scripts[10], "Alt+Arrow scene stepping must live in shortcuts.js behind the pure-Alt branch"
assert 'if (!mod || event.altKey) return false;' in scripts[10], "The Ctrl/Cmd guard must stay intact below the Alt branch (editor caret arrows are never stolen)"
assert 'findSiblingSceneUid' in scripts[5] and 'selectSiblingScene' in scripts[5] and 's.chapter_uid === current.chapter_uid' in scripts[5], "Navigator must resolve the neighbour scene by order_index within the current chapter only"
assert 'siblingSceneBoundary' in scripts[5] and '"first"' in scripts[5] and '"last"' in scripts[5], "Navigator must classify the chapter-boundary case (first/last scene) for the status announcement"
assert 'selectSiblingScene: (delta)' in scripts[0] and 'findSiblingSceneUid(delta)' in scripts[0] and 'siblingSceneBoundary(delta)' in scripts[0] and 'shortcuts.rows.firstScene' in scripts[0] and 'shortcuts.rows.lastScene' in scripts[0], "App entry must wire Alt stepping through the navigator sync lookup and announce the chapter boundary in the status bar"
modern_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "modern-layer.js").read_text(encoding="utf-8")
assert "'Alt + ↑'" in modern_js and "'Alt + ↓'" in modern_js and 'shortcuts.rows.prevScene' in modern_js and 'shortcuts.rows.nextScene' in modern_js, "Shortcuts help must document Alt+↑/↓ scene stepping"

# --- Phase 8 slice 8.1: Navigator chapter/scene move (DnD + move menu) ----------
# navigator.js: movable Chapter/Scene nodes carry data-move-* attributes, the
# tree is role="tree"/treeitem, drag only PROPOSES (drop-allowed/drop-before/
# drop-after/drop-inside marks) and requestMove gates the POST behind
# confirm + required audit reason with a VersionConflict rollback that never
# touches the editor buffer/selection. Alt+↑/↓ stepping above stays navigation.
assert 'data-move-type' in scripts[5] and 'data-move-parent' in scripts[5] and 'data-move-index' in scripts[5] and 'role="treeitem"' in scripts[5] and 'setAttribute("role", "tree")' in scripts[5], "Navigator must render Chapter/Scene nodes as movable ARIA treeitems"
assert 'draggable="true"' in scripts[5] and 'drop-allowed' in scripts[5] and 'drop-before' in scripts[5] and 'drop-after' in scripts[5] and 'drop-inside' in scripts[5] and 'markAllowedZones' in scripts[5] and 'moveDropAllowed' in scripts[5], "DnD must highlight allowed drop zones before the drop (never color-only: zone classes + outline/box-shadow cues)"
assert 'async function requestMove' in scripts[5] and 'action: "move"' in scripts[5] and 'new_parent_uid' in scripts[5] and 'new_index' in scripts[5] and 'navigator.move.reasonRequired' in scripts[5], "Move must POST action=move with the destination parent/index behind a required audit reason"
assert 'e?.code === "VersionConflict"' in scripts[5] and 'navigator.move.conflict' in scripts[5] and 'moveInFlight' in scripts[5], "A VersionConflict reply must roll the preview back (tree reload, buffer untouched) instead of leaving a stale tree"
assert 'data-move-up' in scripts[5] and 'data-move-down' in scripts[5] and 'data-move-to' in scripts[5] and 'openMoveMenu' in scripts[5] and 'attemptRestoreEditorBuffer, discardBufferForTarget, askConfirm, askText' in scripts[5], "Keyboard/menu move alternative (up/down/move-to) must be wired through the injected prompt dialogs"
assert 'id="moveNodeDialog"' in html and 'id="moveNodeParent"' in html and 'id="moveNodePosition"' in html and 'id="moveNodeOk"' in html and 'id="moveNodeCancel"' in html, "Navigator move menu dialog must exist in index.html"
assert '.hierarchy-node.drop-allowed{' in css and '.hierarchy-node.drop-before{' in css and '.hierarchy-node.drop-after{' in css and '.hierarchy-node.drop-inside{' in css and '.node-move-btn{' in css, "Move UI needs drop-zone and move-button styles in style.css"

# --- Phase 8 slice 8.4: contradiction receipts + Pinned Reference -------------
# A finding card button reveals the paragraph mentioning its subject through
# the public editor API (CSS.highlights, editor.revealParagraphContaining)
# and renders the point-in-time state slice from /api/entity-state into the
# static slot next to the output. The Pinned Reference card floats over a
# corner anchored by --pin-x/--pin-y (setProperty only), collapses to its
# header in one click, and auto-collapses when focus/caret enters the editor
# (WCAG 2.2 §2.4.11) — never innerHTML, never <style> injection.
receipts_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "receipts.js").read_text(encoding="utf-8")
editor_js = scripts[6]
assert 'id="receiptSliceAudit"' in html and 'id="receiptSliceEditorial"' in html and 'id="entityPinCard"' in html, "Audit/Editorial need static receipt slots and the pin card shell in index.html"
assert 'export function createReceiptFeature' in receipts_js and '"/api/entity-state?' in receipts_js and 'revealParagraphContaining' in receipts_js and 'selectSceneFromBoard' in receipts_js, "Receipts module must fetch the entity-state slice and reveal the paragraph through the editor API"
assert 'innerHTML' not in receipts_js and 'el.textContent' in receipts_js or 'textContent' in receipts_js, "Receipts must render via textContent/DOM builders only"
assert 'function revealParagraphContaining(needle)' in editor_js and 'nf-receipt-highlight' in editor_js and 'clearReceiptHighlight' in editor_js, "Editor must expose the receipt paragraph reveal via CSS.highlights"
assert 'revealParagraphContaining,' in editor_js and 'clearReceiptHighlight,' in editor_js, "Editor exports must include the receipt reveal/clear pair"
assert 'entity.pin.title' in receipts_js and 'entity.pin.close' in receipts_js and 'entity.pin.references' in receipts_js, "Pinned Reference must be localized (title/close/references)"
assert 'dataset.pinCollapse' in receipts_js and 'dataset.pinClose' in receipts_js and 'maybeCollapseForFocus' in receipts_js and 'selectionchange' in receipts_js, "Pinned card must collapse on one click and auto-collapse when the editor gains focus/caret"
assert 'setProperty("--pin-x"' in receipts_js and 'setProperty("--pin-y"' in receipts_js and 'nf_pinned_reference_v1' in receipts_js, "Pin position must persist via CSS custom properties only"
assert '::highlight(nf-receipt-highlight)' in css and '.entity-pin-card{' in css and '.entity-pin-head{' in css and '.receipt-slice{' in css, "Receipt highlight + slice + pin card styles must live in style.css with theme tokens"
assert '"dom.receiptShow"' in receipts_js and '"dom.receiptTitle"' in receipts_js and '"dom.receiptPainted"' in receipts_js and '"dom.receiptNotFound"' in receipts_js, "Receipt slice must be localized (button/title/painted/not-found)"
entities_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "entities.js").read_text(encoding="utf-8")
assert 'entity.popover.pinReference' in entities_js and 'onPinEntity' in entities_js and 'data-pin-entity' not in entities_js or 'dataset.pinEntity' in entities_js, "Entity popover must offer Pin reference through the injected onPinEntity callback"
assert 'onPinEntity:(entity)=>receipts?.pinEntity?.(entity)' in scripts[0], "App entry must wire the entity popover pin button into the receipt feature (late-bound)"
assert 'createReceiptFeature' in scripts[0] and 'featureRegistry.register("receipts", receipts, ["mentions", "editor"]' in scripts[0] and 'activateFeature("receipts")' in scripts[0] and 'onFindingsRendered:()=>receipts?.decorateFindingsOutput?.()' in scripts[0], "App entry must wire receipts and re-decorate after Audit/Editorial renders"
assert '_lastReceiptData' in scripts[17] and 'card._receiptData = subjects[i]' in scripts[17] and 'card._receiptData' in receipts_js, "Receipt subjects must ride DOM node properties (details.js attaches, receipts.js reads), never markup"
assert 'document.createElement("section")' in receipts_js and 'pinCard.replaceChildren()' in receipts_js, "Pinned card must be built with DOM builders, not markup strings"
assert 'addEventListener("pointerdown"' in receipts_js and 'setPointerCapture' in receipts_js, "Pinned card header must drag with pointer capture"
assert 'getElementById("entityPinCard")' not in receipts_js and '$("entityPinCard")' in receipts_js, "Receipts must reuse the static #entityPinCard shell from index.html"
assert '"entity.pin.title"' in (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8"), "Pinned card shell must be localized in markup"

# --- Built-in help («?» button + #helpDialog) ---------------------------------
# help.js renders the help.* dictionary copy into grouped <details
# name="helpSections"> accordions inside the static #helpDialog shell;
# opening is lazy (first click), Escape/backdrop/close return focus to
# the opener, and the shortcuts section delegates to the existing
# modern-layer hotkeys dialog instead of duplicating its table.
help_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "help.js").read_text(encoding="utf-8")
assert 'id="helpBtn"' in html and 'aria-controls="helpDialog"' in html and 'data-i18n="help.button"' in html, "Header must expose the «?» help button wired to #helpDialog"
assert 'id="helpDialog"' in html and 'id="helpBody"' in html and 'id="helpClose"' in html and 'aria-labelledby="helpTitle"' in html, "Help dialog shell must exist in index.html with an accessible name"
assert 'export function createHelpFeature' in help_js and 'SECTION_IDS' in help_js and 'name = "helpSections"' in help_js, "Help module must render grouped named-details accordions"
assert 'showModal' in help_js and 'closedby' in help_js and 'returnFocus' in help_js, "Help dialog must open modally (closedby light-dismiss) and return focus to the opener"
assert 'nfShortcutsBtn' in help_js and 'help.openShortcuts' in help_js, "Shortcuts section must delegate to the modern-layer hotkeys dialog"
assert 'innerHTML' not in help_js, "Help copy must render through textContent/DOM builders only"
assert 'createHelpFeature' in scripts[0] and 'featureRegistry.register("help", helpFeature' in scripts[0] and 'activateFeature("help")' in scripts[0], "App entry must wire the help feature"
assert '"/modules/help.js": ("modules/help.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "Help module must be registered in the static whitelist"
assert '.help-dialog{' in css and '.help-dialog-inner{' in css and '.help-body{' in css and '.help-section{' in css, "Help dialog styles must live in style.css with theme tokens"

# --- Phase 7 remaining items: Quick Switcher, blueprints, furigana, HUD,
# Split-Screen, Swipe Picker, regex post-processing ------------------------
palette_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "palette.js").read_text(encoding="utf-8")
assert 'id="commandPreview"' in html and 'id="commandPreviewBody"' in html and 'command-palette-split' in html, "Palette must be two-pane with a preview aside"
assert 'function renderCommandPreview' in palette_js and 'commands.previewScene' in palette_js and 'commands.previewEntity' in palette_js and 'getMentionItems' in palette_js, "Preview must render the active item from already-loaded data (search fields + mentionItems)"
assert 'commands.previewOpenHint' in palette_js and 'document.createElement("mark")' in palette_js, "FTS snippet markers must render as text segments, never innerHTML"
assert 'renderCommandPreview(items[commandIndex]' in palette_js, "Arrow/hover navigation must repaint only the preview (no navigation, no new requests)"
blueprint_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "sceneblueprint.js").read_text(encoding="utf-8")
assert 'id="sceneBlueprintPanel"' in html and 'id="sceneBlueprintTemplates"' in html and 'sceneBlueprint.title' in html and 'sceneBlueprint.checklistReader' in html, "Scene details must expose the blueprint panel with templates, pace and checklists"
assert 'export function createSceneBlueprintFeature' in blueprint_js and 'goal_setup' in blueprint_js and 'rising_tension' in blueprint_js and 'aftermath' in blueprint_js, "Blueprint templates must reuse the existing beat types"
assert 'saveWriting("beat"' in blueprint_js and 'presentBeatTypes' in blueprint_js and 'suggestedPace' in blueprint_js, "Template beats add only absent types through the beat save; pace is deterministic"
assert 'READ-ONLY CRITIQUE CHECKLIST' in blueprint_js and '"/api/agent-roles/run"' in blueprint_js and 'source_draft_uid' in blueprint_js, "Checklists must run existing report roles against the accepted Candidate"
assert 'innerHTML' not in blueprint_js, "Blueprint panel must render via DOM builders only"
hud_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "scenehud.js").read_text(encoding="utf-8")
assert 'id="sceneHud"' in html and 'id="sceneHudWho"' in html and 'id="sceneHudLocation"' in html and 'id="sceneHudTime"' in html and 'sceneHud.toggle' in html, "Editor must expose the collapsible Scene HUD plaque"
assert all(f'id="{item}"' in html for item in ("sceneHudChapter","sceneHudAcceptedWords","sceneHudCandidates","sceneHudEditState")), "Scene-at-a-glance must expose chapter, accepted word count, Candidate count and editor dirty state"
assert "function contextValues()" in hud_js and "renderContext();" in hud_js and "acceptedWords" in hud_js and "state.editorDirty" in hud_js, "Scene-at-a-glance must derive read-only context from hierarchy, loaded Drafts and editor state"
assert 'listen(document, "input"' in hud_js and 'closest?.(".an-editable")' in hud_js, "Scene-at-a-glance must refresh the unsaved-edit state from delegated editor input, including recreated AutumnNote roots"

assert ".scene-hud-context" in css and "grid-template-columns:repeat(auto-fit" in css, "Scene-at-a-glance must wrap responsively without fixed-width overflow"

assert 'export function createSceneHudFeature' in hud_js and 'function renderHud' in hud_js and 'state.targetType === "scene"' in hud_js, "HUD must render from state.details for Scene targets only"
assert 'id="swipePrev"' in html and 'id="swipeNext"' in html and 'id="swipeCount"' in html and 'editor.swipe.count' in hud_js and 'editor.openDraft' in hud_js, "Swipe Picker must navigate Candidates through the existing openDraft (unsaved-confirm owner)"
assert 'getDrafts: () => drafts.slice()' in editor_js, "Editor must expose the loaded draft list for the Swipe Picker"
assert 'id="editorSplitPane"' in html and 'id="editorSplitSelect"' in html and 'editor.splitScreen.readOnly' in html and 'editor.splitScreen.title' in html, "Split-Screen pane must be a read-only second entity/scene preview"
assert 's.scene_uid !== state.targetUid' in hud_js and '"/api/drafts?branch_uid="' in hud_js and 'accepted' in hud_js, "Split preview must exclude the current scene and show accepted text read-only"
assert 'innerHTML' not in hud_js and 'createElement("mark")' not in hud_js, "HUD/Swipe/Split must render via textContent/DOM builders only"
assert '.scene-hud{' in css and '.editor-split-wrap.split-open{' in css and '.swipe-picker{' in css and '.command-preview{' in css, "Phase 7 surfaces need theme-token styles in style.css"
regex_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "regexpost.js").read_text(encoding="utf-8")
assert 'id="regexPostPanel"' in html and 'id="regexPostRules"' in html and 'editor.regexPost.title' in html, "Generate panel must expose the regex rules editor"
assert 'export function createRegexPostFeature' in regex_js and 'nf_generation_regex_rules' in regex_js and 'function validateRegexRule' in regex_js, "Regex rules must persist in localStorage with synchronous validation"
assert 'editor.regexPost.errorsTitle' in regex_js and 'getRulesForGenerate' in regex_js and 'new RegExp' in regex_js and 'eval(' not in regex_js and 'Function(' not in regex_js, "Invalid regex must be a visible disabled error; no eval/new Function execution"
assert 'regex_post_rules:regexPostRules' in scripts[0] and 'regex_postprocessing?.applied_rule_indexes' in scripts[0], "Generate must forward rules and surface applied provenance in the status line"
assert 'reader' in blueprint_js and 'line_editor' in blueprint_js and 'Paragraph map' in blueprint_js, "Critique checklists cover reader + line_editor with a deterministic paragraph map"
markdown_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "markdown.js").read_text(encoding="utf-8")
assert '"ruby", "rt", "rp"' in markdown_js and 'validatedRubySequences' in markdown_js and 'restoreRubyMarkup' in markdown_js, "Markdown preview must carry strict ruby annotations through the fail-closed pipeline"
assert '"/modules/sceneblueprint.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8") and '"/modules/scenehud.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8") and '"/modules/regexpost.js"' in (ROOT / "novelforge_runtime" / "web_helpers.py").read_text(encoding="utf-8"), "New Phase 7 modules must be registered in the static whitelist"
# --- Phase 4 backlog: reasoning parser (<think> split into metadata.reasoning) ---
assert "function reasoningForDraft" in editor_js and "function attachReasoningSpoilers" in editor_js and "attachReasoningSpoilers()" in editor_js, "Candidate cards must attach a collapsed reasoning spoiler after loadDrafts"
assert 'meta.reasoning' in editor_js and "details.className = \"reasoning-spoiler\"" in editor_js and "body.textContent = reasoning" in editor_js, "Reasoning must render through textContent/DOM builders only, never innerHTML"
assert ".reasoning-spoiler{" in css and ".reasoning-spoiler .reasoning-body{" in css, "Reasoning spoiler needs theme-token styles in style.css"
for _loc in ("en", "de", "fr", "ja", "ko", "ru", "uk", "zh"):
    _loca = json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / (_loc + ".json")).read_text(encoding="utf-8"))
    assert "reasoning" in _loca["editor"]["draftCard"], f"Missing editor.draftCard.reasoning in {_loc}.json"

# --- Lore audit: conservative confusable character-name warnings. ---
_lore_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "lore.js").read_text(encoding="utf-8")
assert "function editDistanceAtMostTwo" in _lore_js and "editDistanceAtMostTwo(left, right)" in _lore_js, \
    "Lore audit must use a bounded Levenshtein helper for similar names"
assert 'x.kind || x.type || ""' in _lore_js and "n.length >= 4" in _lore_js and "best <= 2" in _lore_js, \
    "Confusable-name warnings must be limited to character entities, names >=4 chars and edit distance <=2"
assert "navigator.lore.audit.similarCharacterNames" in _lore_js and "Canon" in _lore_js, \
    "Similar character names must be reported as review-only warnings, never auto-merged into Canon"

# Static ES-module delivery is intentionally allowlisted in web.py (CSP/local-only).
# Keep app imports and the HTTP asset map in sync so a newly extracted module
# cannot silently work in tests but fail with 404 in the standalone UI.
web_py = (ROOT / "novelforge_runtime" / "web.py").read_text(encoding="utf-8") + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
)
app_js = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
module_imports = re.findall(r'(?:from\s+|import\s*)["\'](\./[^"\']+)["\']', app_js)
assert module_imports, "App entry must expose its relative ES-module imports"
for module_path in module_imports:
    asset_url = "/" + str((Path("novelforge_runtime") / "web" / module_path[2:]).as_posix())
    asset_url = asset_url.removeprefix("/novelforge_runtime/web/")
    assert f'"/{asset_url}"' in web_py, f"Imported UI asset {asset_url} must be present in web.py static allowlist"

# --- UI feature registry: honest startup/dependency diagnostics, no fake unload. ---
_registry_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "feature-registry.js").read_text(encoding="utf-8")
_app_js = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
assert "export function createFeatureRegistry()" in _registry_js, "UI must expose a single lightweight feature registry"
assert 'status: "registered"' in _registry_js and 'entry.status = "binding"' in _registry_js and 'entry.status = "active"' in _registry_js, "Registry must track registration and activation states"
assert 'entry.status = "failed"' in _registry_js and 'entry.status = "blocked"' in _registry_js, "Registry must expose failed and dependency-blocked states"
assert 'entry.dependencies.filter(dep => entries.get(dep)?.status !== "active")' in _registry_js, "Dependencies must be checked before feature binding"
assert "requiredElements" in _registry_js and "document.querySelector" in _registry_js and "Missing required DOM elements:" in _registry_js, "Feature Registry must preflight declared DOM requirements before binding"
assert 'requiredElements: ["#helpBtn", "#helpDialog"]' in _app_js and '"#writerBlockStakes"' in _app_js, "Core/optional UI features must declare required DOM elements for preflight"
assert 'requiredElements: ["#connection", "#diagnosticsOutput", "#workspaceStatus", "#runtimeProfileStatus"]' in _app_js, "Status Board must preflight its unguarded status-render targets"
assert 'requiredElements: ["#commandSearch", "#commandResults", "#commandPalette"]' in _app_js, "Command Palette must preflight its search and results surface"

# 6.1 audit: every declared requiredElements selector must resolve to a real index.html node.
_index_ids = set(re.findall(r'id="([^"]+)"', html))
_index_data_attrs = set(re.findall(r'\b(data-[a-zA-Z0-9_:-]+)(?=[\s=>])', html))
_app_required = []
for _m in re.finditer(r'requiredElements\s*:\s*\[(.*?)\]', _app_js, re.S):
    _app_required.extend([a or b for a, b in re.findall(r'"([^"]+)"|\'([^\']+)\'', _m.group(1))])
assert _app_required, "Feature Registry requiredElements audit: no selectors parsed from app.js"
_missing_req = []
for _sel in _app_required:
    if _sel.startswith('#') and not any(c in _sel for c in ' +>[].,:'):
        if _sel[1:] not in _index_ids:
            _missing_req.append(_sel)
    elif _sel.startswith('[data-') and _sel.endswith(']'):
        _attr = _sel[1:-1].split('=')[0].split(']')[0]
        if _attr not in _index_data_attrs:
            _missing_req.append(_sel)
    else:
        _id_tokens = re.findall(r'#([A-Za-z_][A-Za-z0-9_-]*)', _sel)
        _data_tokens = re.findall(r'(data-[a-zA-Z0-9_:-]+)', _sel)
        if _id_tokens and not all(t in _index_ids for t in _id_tokens):
            _missing_req.append(_sel)
        elif _data_tokens and not all(t in _index_data_attrs for t in _data_tokens):
            _missing_req.append(_sel)
        elif not _id_tokens and not _data_tokens:
            _missing_req.append(_sel + " (unsupported selector shape for static audit)")
assert not _missing_req, f"Feature Registry requiredElements selectors missing from index.html: {_missing_req}"
# Selection menu is intentionally document-level (no static mount element); all other feature registrations declare requiredElements.
_reg_names = re.findall(r'featureRegistry\.register\("([^"]+)"', _app_js)
_missing_required_decl = []
for _name in _reg_names:
    _marker = f'featureRegistry.register("{_name}"'
    _pos = _app_js.find(_marker)
    if _pos < 0:
        _missing_required_decl.append(_name + " (not found)")
        continue
    # registration options end at the next activate/register boundary for this block.
    _window = _app_js[_pos:_pos + 700]
    if "requiredElements:" not in _window and _name != "selection-menu":
        _missing_required_decl.append(_name)
assert not _missing_required_decl, f"Feature registrations missing requiredElements (only selection-menu may omit): {_missing_required_decl}"
assert 'featureRegistry.register("selection-menu", selectionMenuFeature, ["editor"]);' in _app_js, "selection-menu remains document-level; if a static mount is added, declare requiredElements" 

assert 'if (entry.status === "active") return entry.feature' in _registry_js, "Repeated activation must be idempotent"
assert 'unloadable: typeof feature.destroy === "function"' in _registry_js, "Registry must not claim unload support without a real destroy() method"
assert "window.NF_FEATURE_REGISTRY = featureRegistry" in _app_js, "Feature status snapshot must be inspectable by diagnostics"
assert 'featureRegistry.register("editor", editor, [], { required: true, kind: "core"' in _app_js and 'activateFeature("editor")' in _app_js, "Editor startup must be registered as a required core feature"
assert 'featureRegistry.register("details", details, ["continuity"], { required: true, kind: "core"' in _app_js, "Details must declare its continuity dependency and remain required"
assert 'featureRegistry.register("lore", loreFeature, ["mentions", "entities"]' in _app_js, "Lore must declare its entity/mention dependencies"

# UI-3.1: validate the complete static registration graph, not only selected
# hand-picked dependencies. The second argument is a simple feature variable
# in app.js; dependencies are the third argument.
_registration_rows = re.findall(
    r'featureRegistry\.register\("([^"]+)"\s*,\s*[^,]+,\s*\[([^\]]*)\]',
    _app_js,
)
_registration_names = [name for name, _ in _registration_rows]
assert len(_registration_names) == len(set(_registration_names)), (
    "Feature Registry contains duplicate feature names: "
    + str([name for name in _registration_names if _registration_names.count(name) > 1])
)
_registration_set = set(_registration_names)
_unknown_feature_deps = {}
for _feature_name, _raw_deps in _registration_rows:
    _deps = re.findall(r"\"([^\"]+)\"|'([^']+)'", _raw_deps)
    _deps = [a or b for a, b in _deps]
    _unknown = [dep for dep in _deps if dep not in _registration_set]
    if _unknown:
        _unknown_feature_deps[_feature_name] = _unknown
assert not _unknown_feature_deps, (
    "Feature Registry dependencies reference unregistered names: "
    + str(_unknown_feature_deps)
)
_missing_activation = [
    name for name in _registration_names
    if not re.search(r'activateFeature\("' + re.escape(name) + r'"\)', _app_js)
]
assert not _missing_activation, (
    "Registered features have no explicit startup activation path: "
    + str(_missing_activation)
)


# UI-2 Navigator compaction: Freeform documents stays available but collapsed by default.
assert re.search(r'<details class="panel stack nav-collapsible" id="documentsPanel">\s*<summary class="nav-collapsible-summary">', html), "Freeform documents must be a collapsed-by-default disclosure section"
assert all(f'id="{_id}"' in html for _id in ("documents", "refreshDocs", "newDocument", "createDocument")), "Compacting Freeform documents must preserve all controller target IDs"
assert "#navigatorPane .nav-collapsible > summary.nav-collapsible-summary:focus-visible" in modern_layer_css, "Collapsed Navigator sections must retain visible keyboard focus styling"
_workspace_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "workspace.js").read_text(encoding="utf-8")
_state_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "state.js").read_text(encoding="utf-8")
assert 'navSections: Object.fromEntries(' in _workspace_js and 'el.open === true' in _workspace_js, "UIPrefs must persist the open state of stable Navigator disclosures"
assert 'hasOwnProperty.call(p.navSections || {}, el.id)' in _workspace_js and 'navDisclosurePersistenceBound' in _workspace_js, "Workspace must restore only known mounted disclosure IDs and bind toggle persistence once"
assert 'navSections: (() =>' in _state_js and 'typeof open === "boolean"' in _state_js, "Navigator disclosure preferences must be type-validated during normalization"


# --- Feature Registry lifecycle: safe optional-module teardown and rebinding. ---
assert 'function disable(name, options = {})' in _registry_js and 'enable: activate' in _registry_js, "Registry must expose enable/disable lifecycle operations"
assert 'entry.required' in _registry_js and 'cannot be disabled' in _registry_js, "Required/core modules must be protected from user disable"
assert 'options.cascade !== true' in _registry_js and 'dependentNames.sort((a, b) => depth(b) - depth(a))' in _registry_js and 'lack destroy()' in _registry_js, "Dependencies must prevent unsafe disable, preflight teardown and cascade in reverse dependency order"
assert 'function validateGraph()' in _registry_js and 'Feature dependency cycle:' in _registry_js and 'unknown dependencies:' in _registry_js, "Registry must reject dependency cycles and unknown dependencies"
assert 'entry.feature.destroy()' in _registry_js and 'cleanup failed:' in _registry_js, "Bind failure must attempt cleanup and report cleanup errors"
assert 'status: "registered"' in _registry_js and 'entry.status = "disabled"' in _registry_js, "Registry must expose disabled state"
_help_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "help.js").read_text(encoding="utf-8")
assert 'function destroy()' in _help_js and 'languageObserver.disconnect()' in _help_js and 'removeEventListener(type, handler)' in _help_js, "Help teardown must remove listeners and disconnect the language observer"
_scenehud_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "scenehud.js").read_text(encoding="utf-8")
assert 'function destroy()' in _scenehud_js and 'removeEventListener(type, handler)' in _scenehud_js and 'nf-editor-content-replaced' in _scenehud_js, "Scene HUD teardown must remove document and control listeners"
assert 'requestLifecycle !== lifecycle' in _scenehud_js and 'setSplitOpen(false)' in _scenehud_js, "Scene HUD teardown must invalidate stale async work and close the split pane"

# UI-3.2: source-level lifecycle contracts for every feature with a real destroy().
_corkboard_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "corkboard.js").read_text(encoding="utf-8")
_writerblock_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "writerblock.js").read_text(encoding="utf-8")
_selectionmenu_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "selectionmenu.js").read_text(encoding="utf-8")
assert "function destroy()" in _corkboard_js and "boundControlCleanup?.()" in _corkboard_js and "objectMenuSurfaceCleanup?.()" in _corkboard_js and "destroySortables()" in _corkboard_js, "Corkboard destroy must clean controls, delegated object-menu listeners and Sortable instances"
assert "function bindObjectContextMenu(board)" in _corkboard_js and "if (objectMenuSurfaceCleanup) objectMenuSurfaceCleanup()" in _corkboard_js, "Repeated Corkboard bind must replace prior board listeners instead of stacking handlers"
assert "function destroy()" in _writerblock_js and "listeners.splice(0)" in _writerblock_js and "bound = false" in _writerblock_js and "promptContext = null" in _writerblock_js, "Writer Block destroy must remove owned handlers and reset request/context state"
assert "function destroy()" in _selectionmenu_js and 'document.removeEventListener("contextmenu", openMenu, true)' in _selectionmenu_js and "closeMenu({ restoreFocus: false, restoreSelection: false })" in _selectionmenu_js, "Selection menu destroy must unregister the document interceptor and close/clean any active menu"


# Settings → Modules: persisted optional feature lifecycle controls.
assert 'id="tabModules"' in html and 'id="panelFeatureModules"' in html and 'id="settingsFeatureModules"' in html, "Settings must expose a dedicated Modules tab and module list"
assert 'featureRegistry.disable(item.name' in pm_js and 'featureRegistry.enable(item.name)' in pm_js, "Settings must call Feature Registry enable/disable rather than only changing visual state"
assert 'nf_feature_preferences_v1' in pm_js and 'localStorage.setItem(FEATURE_PREFS_KEY' in pm_js, "Module preferences must persist locally"
assert 'featureRegistry' in pm_js and 'renderFeatureModules()' in pm_js, "Settings must render current registry states and dependencies"
assert 'item.status === "failed"' in pm_js and 'item.status === "binding" || item.status === "failed"' in pm_js, "A failed module must not offer a misleading Enable action when the registry cannot safely retry it"
assert 'startupFeaturePreferences[name] === false' in _app_js and 'featureRegistry.disable(name)' in _app_js and 'activateFeature(name)' in _app_js, "Saved disabled module preferences must be restored before activation"
assert "status" in json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / "en.json").read_text(encoding="utf-8"))["settings"]["modules"], "Module lifecycle status strings must be localized under Settings → Modules"
assert '.feature-module-card' in css and '@media(max-width:560px)' in css, "Module list must have responsive styles"


# Responsive writing-surface overflow regressions from PLAN2.
assert '.workspace-controls{display:flex;gap:6px;align-items:center;justify-content:flex-end;flex-wrap:wrap;min-width:0;width:100%;max-width:100%;flex:1 1 100%}' in css, "Writing toolbar controls must wrap to a bounded second row instead of clipping the language selector"
assert 'flex:1 1 12rem;' in css and 'overflow-wrap:anywhere;' in css and '.revision-row .parent-as-helper' in css, "Revision parent label must wrap rather than clip beside the reason and Candidate controls"
assert '#editor + .an-container .an-toolbar .an-btn-group{flex:0 1 auto;flex-wrap:wrap;' in css, "AutumnNote toolbar groups must wrap instead of squeezing controls into a fixed row"
_locale_root = ROOT / "novelforge_runtime" / "web" / "locales"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    assert isinstance(_data["settings"]["tabs"].get("modules"), str) and "status" in _data["settings"]["modules"], f"Settings → Modules translations missing in {_locale}"


# Execute the lifecycle registry contract when Node is available. Use an
# isolated temporary ESM package instead of a Node-version-specific flag:
# Node 18 runners do not recognize --experimental-default-type=module.
if NODE is not None:
    with tempfile.TemporaryDirectory(prefix="nf-feature-registry-") as _tmp:
        _tmp_root = Path(_tmp)
        (_tmp_root / "tests").mkdir()
        (_tmp_root / "novelforge_runtime" / "web" / "modules").mkdir(parents=True)
        shutil.copy2(ROOT / "tests" / "test_feature_registry.mjs", _tmp_root / "tests" / "test_feature_registry.mjs")
        shutil.copy2(ROOT / "novelforge_runtime" / "web" / "modules" / "feature-registry.js",
                     _tmp_root / "novelforge_runtime" / "web" / "modules" / "feature-registry.js")
        (_tmp_root / "package.json").write_text('{"type":"module"}', encoding="utf-8")
        _registry_test = _node("--test", str(_tmp_root / "tests" / "test_feature_registry.mjs"))
        assert _registry_test.returncode == 0, "Feature Registry runtime tests failed:\n" + _registry_test.stdout + _registry_test.stderr


# Scene / Sequel + Value Shift stays branch-scoped planning metadata, not Canon or accepted prose.
_scene_adapter = (ROOT / "novelforge_adapter" / "writing.py").read_text(encoding="utf-8") + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_adapter").glob("writing_*.py"))
)
_schema_py = (ROOT / "novelforge_adapter" / "schema.py").read_text(encoding="utf-8")
_web_py = (ROOT / "novelforge_runtime" / "web.py").read_text(encoding="utf-8") + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
) + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
)
_details_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "details.js").read_text(encoding="utf-8")
assert "def save_scene_structure(" in _scene_adapter and '"scene_structure"' in _scene_adapter, "Scene structure must persist through the existing writing_object_state metadata"
assert 'writing_scene_structure' in (ROOT / "novelforge_adapter" / "context.py").read_text(encoding="utf-8"), "Scene / Sequel planning metadata must be passed to the writing Context Builder"
assert 'action == "scene_structure"' in _web_py and "adapter.save_scene_structure(" in _web_py, "Scene structure save must use the existing writing API route"
assert 'id="sceneSequelPanel"' in html and 'id="saveSceneStructure"' in html, "Scene / Sequel and Value Shift editor must be present"
for _field in ("sceneGoal", "sceneConflict", "sceneDisaster", "sequelReaction", "sequelDilemma", "sequelDecision", "valueShiftFrom", "valueShiftTo", "valueShiftDirection", "valueShiftRationale"):
    assert f'id="{_field}"' in html and f'"{_field}"' in _details_js, f"Scene structure field {_field} must load and save"
assert 'saveWriting("scene_structure"' in _details_js and 'meta.scene_structure' in _details_js, "Scene structure must round-trip through optimistic-locked save/load"
assert "def save_character_arc(" in _scene_adapter and "writing_character_arcs" in _schema_py, "Character Arc must use branch-scoped SQLite storage"
assert 'writing_character_arc' in (ROOT / "novelforge_adapter" / "context.py").read_text(encoding="utf-8"), "Only the selected POV Character Arc must enter writing context"
assert '"/api/character-arc"' in _web_py and "adapter.save_character_arc(" in _web_py, "Character Arc API must use explicit GET/POST routes"
assert 'saveCharacterArc' in _details_js and 'characterArcPanel' in (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8"), "Character Arc must be editable through the Details inspector"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    assert "sceneStructure" in _data and "valueShiftHeading" in _data["sceneStructure"], f"Scene structure translations missing in {_locale}"

# Combined Character Arc handoff, Author Notes Audit and Quick Idea Inbox contract.
assert 'id="characterArcCanonReview"' in html and 'id="canonReviewPanel"' in html, "Character Arc must provide an explicit handoff to Canon Review"
assert 'novelforge:navigate-target' in _details_js and 'novelforge:navigate-target' in (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8"), "Author Notes Audit source links must navigate through the Navigator"
_writing_audit = (ROOT / "novelforge_adapter" / "writing_audit.py").read_text(encoding="utf-8")
assert "def audit_author_notes(" in _writing_audit and '"/api/author-notes-audit"' in _web_py, "Author Notes Audit must have a branch-scoped read-only Adapter/API"
assert 'id="runAuthorNotesAudit"' in html and 'id="authorNotesAuditOutput"' in html and "data-author-audit-open" in _details_js, "Author Notes Audit controls and source links must be present"
_freeform_adapter = (ROOT / "novelforge_adapter" / "freeform.py").read_text(encoding="utf-8")
assert "def capture_quick_idea(" in _freeform_adapter and "def list_quick_ideas(" in _freeform_adapter and "def promote_quick_idea_to_scene_note(" in _freeform_adapter, "Quick Idea Inbox must use Candidate-backed capture/list/explicit promotion"
assert '"/api/quick-ideas"' in _web_py and 'id="captureQuickIdea"' in html and 'id="quickIdeaList"' in html, "Quick Idea Inbox API and UI controls must be present"
assert "Quick Idea Candidate" in _freeform_adapter and "immutable Freeform Candidate" in _freeform_adapter, "Quick Idea Inbox must retain immutable Candidate provenance"

assert 'id="quickIdeaTargetType"' in html and 'id="quickIdeaTargetUid"' in html, "Quick Idea Inbox must expose optional Scene/Chapter target linking"
assert 'target_type: $("quickIdeaTargetType")?.value || null' in (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8"), "Quick Idea capture must pass its optional target type"
assert 'navigator.quickIdeaInbox.linked' in (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8"), "Quick Idea cards must display their linked target through i18n"


# Quick Idea Inbox triage is client-side and read-only: filtering/sorting must
# not mutate Candidate content, branch version, promotion state or Canon.
_inbox_html = (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8")
_inbox_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
for _control in ("quickIdeaSearch", "quickIdeaCategoryFilter", "quickIdeaStatusFilter", "quickIdeaSort", "quickIdeaResultCount"):
    assert f'id="{_control}"' in _inbox_html, f"Quick Idea Inbox triage control {_control} is missing"
assert 'text.includes(search)' in _inbox_js and 'meta.category' in _inbox_js and 'item.status === draftStatus' in _inbox_js, "Inbox filters must search title/content and filter category/status"
assert 'sort === "title"' in _inbox_js and 'sort === "oldest"' in _inbox_js, "Inbox must support title and chronological sorting"
assert 'Not eligible for promotion' in _inbox_js and '["rejected", "archived"]' in _inbox_js, "Rejected/archived ideas must not show a promotion action"
assert 'control.oninput = render' in _inbox_js and 'control.onchange = render' in _inbox_js, "Filter handlers must be rebound to the current branch data on refresh"


# Quick Idea Inbox controls and dynamic states must be localized in every UI locale.
_inbox_locale_keys = (
    "title", "scope", "hint", "cat", "status", "ideaTitle", "ideaTitlePlaceholder", "category",
    "catGeneral", "catPlot", "catCharacter", "catWorld", "catDialogue", "catResearch",
    "idea", "ideaPlaceholder", "linkLabel", "linkNone", "targetScene", "targetChapter",
    "targetUid", "targetUidPlaceholder", "linkHint", "capture", "promoteSceneUid",
    "searchLabel", "searchPlaceholder", "allCategories", "statusLabel", "allStatuses",
    "statusCandidate", "statusReview", "statusAccepted", "statusRejected", "statusArchived",
    "sortLabel", "sortNewest", "sortOldest", "sortTitle", "empty", "count", "emptyFiltered",
    "emptyInbox", "linked", "promote", "notEligible", "enterSceneUid", "branchGone",
    "duplicate", "promoted", "required", "captured", "archive", "restore",
    "archived", "restored", "archiveDuplicate", "restoreDuplicate",
)
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _inbox = _data["navigator"]["quickIdeaInbox"]
    _missing = [key for key in _inbox_locale_keys if not isinstance(_inbox.get(key), str) or not _inbox[key]]
    assert not _missing, f"Quick Idea Inbox translations missing in {_locale}: {_missing}"
for _element_id in ("quickIdeaTitle", "quickIdeaCategory", "quickIdeaContent",
                    "quickIdeaTargetType", "quickIdeaTargetUid", "captureQuickIdea",
                    "quickIdeaSceneUid", "quickIdeaSearch", "quickIdeaCategoryFilter",
                    "quickIdeaStatusFilter", "quickIdeaSort"):
    assert f'id="{_element_id}"' in _inbox_html, f"Quick Idea Inbox control {_element_id} missing"
assert 'data-i18n="navigator.quickIdeaInbox.title"' in _inbox_html, "Quick Idea Inbox heading must use the locale dictionary"
assert 'navigator.quickIdeaInbox.count' in _inbox_js and 'navigator.quickIdeaInbox.promoted' in _inbox_js, "Dynamic Inbox result and action messages must be localized"
assert "def archive_quick_idea(" in _freeform_adapter and "def restore_quick_idea(" in _freeform_adapter, "Quick Idea Archive/Restore must use audited Adapter lifecycle methods"
assert 'action in ("archive", "restore")' in _web_py, "Quick Idea Archive/Restore must be exposed through the explicit API"
assert 'data-quick-idea-lifecycle="archive"' in _inbox_js and 'data-quick-idea-lifecycle="restore"' in _inbox_js, "Inbox cards must expose explicit Archive and Restore controls"
assert '$$("[data-promote-quick-idea]", output)' in _inbox_js and '$$("[data-quick-idea-lifecycle]", output)' in _inbox_js, "Quick Idea action handlers must bind every matching card button"
assert 'last_lifecycle_action' in _freeform_adapter and 'ORDER BY a.created_at DESC,a.audit_uid DESC' in _freeform_adapter, "Restore eligibility must be tied to the latest append-only lifecycle event"
assert "def _migrate(" in _schema_py and "unsupported schema version" in _schema_py, "Schema must fail closed on unsupported schema versions (squashed bootstrap)"


# Author Notes Audit marker coverage and rendering must remain localized and read-only.
_author_audit_keys = (
    "scan", "scanning", "noFindings", "selectBranch", "line", "openSource",
    "truncated", "findings",
)
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _audit = _data["inspector"]["checks"]["authorNotesAudit"]
    _missing = [key for key in _author_audit_keys if not isinstance(_audit.get(key), str) or not _audit[key]]
    assert not _missing, f"Author Notes Audit translations missing in {_locale}: {_missing}"
    for _group, _keys in (("sourceKinds", ("author_note", "scene_note", "candidate")),
                          ("markerKinds", ("todo", "fixme", "placeholder", "research", "verify", "later"))):
        _group_values = _audit.get(_group, {})
        assert all(isinstance(_group_values.get(key), str) and _group_values[key] for key in _keys), (
            f"Author Notes Audit {_group} translations missing in {_locale}"
        )
assert 'data-i18n="inspector.checks.authorNotesAudit.scan"' in html, "Author Notes Audit scan button must use i18n"
assert '$$("[data-author-audit-open]", output)' in details_js, "Author Notes Audit must bind all Open Source buttons with query-all"
assert 'item.marker_kind' in details_js and 'inspector.checks.authorNotesAudit.markerKinds.' in details_js, "Audit UI must expose marker categories"


# Writer's Block Helper is deterministic, optional, localized and non-mutating.
writerblock_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "writerblock.js").read_text(encoding="utf-8")
assert 'createWriterBlockFeature' in (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8"), "Writer's Block Helper must be registered by app.js"
assert 'featureRegistry.register("writer-block-helper"' in (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8"), "Writer's Block Helper must use Feature Registry lifecycle"
assert '"/modules/writerblock.js": ("modules/writerblock.js", "text/javascript; charset=utf-8")' in _web_py, "Writer's Block Helper module must be served by the static allowlist"
assert "destroy()" in writerblock_js and "removeEventListener" in writerblock_js, "Optional Writer's Block Helper must have a real destroy lifecycle"
assert "api(" not in writerblock_js and "fetch(" not in writerblock_js, "Writer's Block Helper must not call a model or backend"
assert writerblock_js.count("appendCard(output,") >= 3, "Writer Block Helper must present multiple actionable steps"
assert "writerBlockStakes" in writerblock_js and "Stakes / complication:" in writerblock_js, "Writer's Block Helper must capture and preserve stakes context"
assert "promptContext" in writerblock_js and "writerBlock.stale" in writerblock_js, "Writer's Block Helper must reject stale worksheet copies after navigation"
for _element_id in ("writerBlockPanel", "writerBlockObstacle", "writerBlockProblem", "writerBlockGoal",
                    "writerBlockConstraints", "writerBlockStakes", "writerBlockGenerate", "writerBlockCopy", "writerBlockReset",
                    "writerBlockOutput", "writerBlockStatus"):
    assert f'id="{_element_id}"' in html, f"Writer's Block Helper control {_element_id} missing"
_writerblock_common = (
    "title", "localOnly", "hint", "obstacleLabel", "problemLabel", "problemPlaceholder",
    "goalLabel", "goalPlaceholder", "constraintsLabel", "constraintsPlaceholder",
    "goalTitle", "goalPrompt", "stakesTitle", "stakesPrompt", "stakesLabel", "stakesPlaceholder", "nextStepTitle",
    "generate", "copy", "resetButton", "generalContext", "questionTitle", "experimentTitle",
    "alternativeTitle", "promptHeading", "notSpecified", "promptBoundary", "ready", "copied",
    "copyFailed", "reset", "stale",
)
_writerblock_types = ("start", "transition", "conflict", "motivation", "pacing", "description",
                      "dialogue", "ending", "continuity", "other")
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _wb = _data["writerBlock"]
    assert all(isinstance(_wb.get(key), str) and _wb[key] for key in _writerblock_common), (
        f"Writer's Block common translations missing in {_locale}"
    )
    for _group in ("obstacles", "questions", "experiments", "alternatives"):
        assert all(isinstance(_wb.get(_group, {}).get(key), str) and _wb[_group][key] for key in _writerblock_types), (
            f"Writer's Block {_group} translations missing in {_locale}"
        )


# Navigator manuscript statistics are branch-scoped and accepted-text only.
_navigator_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
assert 'id="navigatorStats"' in html and 'role="status" aria-live="polite"' in html, "Navigator stats must have an accessible live status region"
assert '/api/stats/manuscript?branch_uid=' in _navigator_js and "state.branch !== branchSnapshot" in _navigator_js, "Navigator stats must use the branch-scoped endpoint and reject stale branch responses"
assert "accepted_scenes" in _navigator_js and "gap_scenes" in _navigator_js, "Navigator must label only accepted text and compile gaps, not imply Candidate/Draft acceptance"
assert 'data-node-metrics-type="' in _navigator_js and 'data-node-metrics-uid="' in _navigator_js, "Navigator Chapter/Scene/Book nodes need stable metric slots"
assert '$("hierarchy").querySelectorAll("[data-add]").forEach' in _navigator_js and '$("hierarchy").querySelectorAll("[data-book-goal]").forEach' in _navigator_js and '$("hierarchy").querySelectorAll(".node-metrics[data-node-metrics-type]").forEach' in _navigator_js, "Navigator must query node action and metric collections before iterating"
assert 'sceneStats' in _navigator_js and 'chapterStats' in _navigator_js and 'bookStats' in _navigator_js, "Per-node metrics must reuse the existing accepted-text stats payload"
assert 'All scenes accepted' in _navigator_js and 'Some scenes accepted' in _navigator_js and 'No accepted scene text' in _navigator_js, "Navigator status dots need explicit accessible state labels"
assert '.node-metrics[data-status="complete"] .node-status-dot' in css and '.node-metrics[data-status="partial"] .node-status-dot' in css, "Navigator node status dots need semantic visual states"
assert '.navigator-stats[data-status="gaps"]' in css, "Navigator compile-gap state must have a visible non-color-only status treatment"


# Optional modules without destroy() can be disabled on next launch without
# pretending that their live event listeners were safely unloaded.
_settings_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "settings.js").read_text(encoding="utf-8")
assert "disableAfterRestart" in _settings_js and "pendingRestart" in _settings_js, "Settings must expose deferred disable state for non-unloadable modules"
assert "featurePreferences[name] = false" in _settings_js and "featurePreferences[item.name] = true" in _settings_js, "Deferred module preferences must persist and be reversible"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _modules = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))["settings"]["modules"]
    assert all(isinstance(_modules.get(key), str) and _modules[key] for key in ("restartRequired", "disableAfterRestart", "pendingRestart")), f"Deferred module lifecycle translations missing in {_locale}"


# Book Progress is per branch + book and derives exclusively from accepted manuscript stats.
_book_progress_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
_book_progress_css = (ROOT / "novelforge_runtime" / "web" / "style.css").read_text(encoding="utf-8")
assert 'nf.book-progress.goal.v1:' in _book_progress_js and 'encodeURIComponent(String(branchUid))' in _book_progress_js and 'encodeURIComponent(String(bookUid))' in _book_progress_js, "Book goals must be isolated by both branch and book UID"
assert 'readBookGoal(branchSnapshot, uid)' in _book_progress_js and 'item.words / goal' in _book_progress_js, "Book Progress must use accepted manuscript words from the existing stats payload"
assert 'stats.chapters' in _book_progress_js and 'scene.has_accepted' in _book_progress_js, "Book totals must aggregate accepted scene statistics, not local typing counters"
assert 'data-book-goal' in _book_progress_js and 'setBookGoal(branchSnapshot' in _book_progress_js, "Each Book node must expose an editable goal action"
assert 'role="group" aria-label="' in _book_progress_js and '<progress max="' in _book_progress_js, "Book Progress must expose an accessible native progress indicator"
assert 'parsed === 0' in _book_progress_js and 'removeItem(key)' in _book_progress_js, "A zero goal must clear only the selected branch/book goal"
assert 'initial: current ? String(current) : "50000"' in _book_progress_js, "Book goal prompt must use the supported askText initial-value option"
assert 'new Map((state.hierarchyCache.books || []).map(book => [String(book.book_uid), { words: 0, scenes: 0, accepted: 0 }]))' in _book_progress_js, "Books without chapters must still render zero-word progress when a goal is set"
assert '.book-progress progress' in _book_progress_css and '.book-goal-btn' in _book_progress_css, "Book Progress controls need responsive styling"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _book_locale = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _book_keys = ("title", "goalButton", "setGoal", "goalTitle", "goalMessage", "goalLabel", "progressLabel", "invalidGoal", "saved", "cleared", "storageError")
    _book_progress = _book_locale["navigator"]["bookProgress"]
    assert all(isinstance(_book_progress.get(k), str) and _book_progress[k] for k in _book_keys), f"Book Progress translations missing in {_locale}"

# Branch-local Scene / Chapter Archive / Restore UI and locale contract.
assert '/api/writing/lifecycle-preview?' in _navigator_js and 'preview.preview_digest' in _navigator_js, "Archive/Restore must require a fresh impact preview"
assert 'api("/api/writing/lifecycle"' in _navigator_js and 'expected_version: preview.expected_version' in _navigator_js, "Archive/Restore mutations must carry optimistic version and preview digest"
assert 'data-lifecycle-action="archive"' in _navigator_js and 'data-lifecycle-action="restore"' in _navigator_js, "Navigator must expose explicit Archive and Restore actions"
assert 'navigator-archived' in _navigator_js and 'confirmDiscardUnsaved()' in _navigator_js, "Archived items need a restore surface and selected dirty targets must be protected"
assert '.navigator-archived-item' in css and '.navigator-archived' in css, "Archived restore list needs responsive layout styling"
assert '!["scene", "chapter", "book"].includes(targetType)' in _navigator_js, "Book lifecycle must be available in Navigator"
assert 'const archivable = type === "book" || type === "chapter" || type === "scene";' in _navigator_js, "Book nodes must expose the Archive action"
assert 'item.object_type === "book" ? item.book_uid' in _navigator_js, "Archived Book entries must render with their own restore action"
assert 'error?.code !== "VersionConflict"' in _navigator_js and 'navigator.lifecycle.conflictRefresh' in _navigator_js, "Lifecycle conflicts must refresh the preview without discarding editor text"
assert 'navigator.lifecycle.chapters' in _navigator_js and 'navigator.lifecycle.unchangedArchived' in _navigator_js, "Book lifecycle preview must disclose chapter scope and unchanged archived items"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _lifecycle_locale = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _lifecycle = _lifecycle_locale["navigator"]["lifecycle"]
    _lifecycle_keys = ("archive", "restore", "archivedSection", "archiveTitle", "restoreTitle",
                       "archiveImpact", "restoreImpact", "scenes", "accepted", "candidates",
                       "notes", "beats", "reports", "safety", "reasonTitle", "reasonLabel",
                       "reasonMessage", "reasonRequired", "archived", "restored",
                       "chapters", "unchangedArchived", "conflictRefresh")
    assert all(isinstance(_lifecycle.get(k), str) and _lifecycle[k] for k in _lifecycle_keys), f"Archive/Restore translations missing in {_locale}"
    assert _lifecycle["help"] in _lifecycle_locale["help"]["sections"]["manuscript"]["body"], f"Built-in Help archive instructions missing in {_locale}"


# Ledger dependency impact preview is a separate, read-only, version-fenced
# view over record_deps; it must not be conflated with continuity /api/impact.
_dependency_impact_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "continuity.js").read_text(encoding="utf-8")
_dependency_impact_keys = (
    "title", "subtitle", "note", "recordUid", "placeholder", "run", "loading",
    "empty", "required", "target", "version", "prerequisites", "dependents", "none",
    "truncated", "ready",
)
for _element_id in ("dependencyImpactRecordUid", "runDependencyImpactPreview",
                    "dependencyImpactStatus", "dependencyImpactOutput"):
    assert f'id="{_element_id}"' in html, f"Ledger dependency impact UI control {_element_id} missing"
assert '"/api/state/version?branch_uid="' in _dependency_impact_js, "Dependency preview must fetch the current branch version before reading"
assert '"/api/ledger/dependencies/impact?branch_uid="' in _dependency_impact_js, "Dependency preview must call the dedicated read-only graph endpoint"
assert "expected_version=" in _dependency_impact_js and "isNavigationContextCurrent(state, context)" in _dependency_impact_js, "Dependency preview must be version-bound and discard stale navigation responses"
assert 'esc(record.record_uid)' in _dependency_impact_js and 'esc(record.cause)' in _dependency_impact_js, "Dependency preview must escape all Ledger record text before rendering"
assert "preview.prerequisites" in _dependency_impact_js and "preview.affected_dependents" in _dependency_impact_js, "Dependency preview must show both upstream and downstream closures"
assert "preview.truncated.prerequisites" in _dependency_impact_js and "preview.truncated.affected_dependents" in _dependency_impact_js, "Dependency preview must disclose capped results in both directions"
assert "runImpactAnalysis" in _dependency_impact_js and "/api/impact?" in _dependency_impact_js, "The existing continuity impact analysis must remain a separate operation"
for _locale in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
    _data = json.loads((_locale_root / f"{_locale}.json").read_text(encoding="utf-8"))
    _impact = _data["inspector"]["checks"]["dependencyImpact"]
    _missing = [key for key in _dependency_impact_keys if not isinstance(_impact.get(key), str) or not _impact[key]]
    assert not _missing, f"Ledger dependency preview translations missing in {_locale}: {_missing}"


# Global Find & Replace must not present an FTS literal query as a complete
# regex search, and Apply must be tied to the exact preview inputs/branch.
_findreplace_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "findreplace.js").read_text(encoding="utf-8")
assert 'Global regex preview is not supported by the FTS search endpoint' in _findreplace_js, "Global regex must fail closed rather than silently narrow regex matches through FTS"
assert 'previewOptions = { ...opts }' in _findreplace_js and 'previewBranch = context.branch' in _findreplace_js, "Find & Replace preview must snapshot all search options and its branch"
assert 'currentFind !== previewFind' in _findreplace_js and 'currentReplace !== previewReplace' in _findreplace_js and 'JSON.stringify(opts) !== JSON.stringify(previewOptions)' in _findreplace_js, "Apply must reject stale previews after Find/Replace/options change"
assert '"findReplaceReplace", "findReplaceWholeWord", "findReplaceRegex", "findReplaceFreeform", "findReplaceMode"' in _findreplace_js, "Every control that changes global preview semantics must invalidate the preview"
assert 'previewTruncated = !!searchData?.truncated || results.length >= SEARCH_LIMIT' in _findreplace_js and 'findReplace.previewTruncated' in _findreplace_js, "Find & Replace must disclose when the FTS result cap may have truncated the preview"
assert 'if (applyInFlight) return' in _findreplace_js and 'btn.disabled = applyInFlight ||' in _findreplace_js, "Global Apply must be single-flight and keep its button disabled throughout confirmation and writes"
assert '(regexMode ? "gu" : "gi")' in _findreplace_js, "Local regex mode must use Unicode-aware matching"


# Quick Idea Inbox mutations are single-flight in the UI so rapid double
# clicks cannot launch duplicate capture/promote/archive/restore requests.
assert "let quickIdeaMutationInFlight = false" in _navigator_js, "Quick Idea Inbox must keep a shared mutation lock"
assert "async function withQuickIdeaMutation(output, action)" in _navigator_js and "if (quickIdeaMutationInFlight) return" in _navigator_js, "Quick Idea Inbox mutations must serialize across all action buttons"
assert 'output.querySelectorAll("[data-promote-quick-idea], [data-quick-idea-lifecycle]")' in _navigator_js and 'controls.forEach(control => { control.disabled = true; })' in _navigator_js, "Quick Idea Inbox must disable visible mutation controls while a write is active"
assert _navigator_js.count("withQuickIdeaMutation(output, async () =>") >= 3, "Capture, promotion, and lifecycle actions must all use the shared mutation lock"


# Language switches must preserve composed Note/Beat entry buffers, while
# overlapping detail refreshes must not let an older response overwrite newer UI.
_app_lifecycle_js = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
_details_lifecycle_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "details.js").read_text(encoding="utf-8")
assert '"noteType", "noteContent", "beatType", "beatContent"' in _app_lifecycle_js, "Language refresh must preserve in-progress Note and Beat entry fields"
assert "let languageRefreshSequence = 0" in _app_lifecycle_js and "languageSequence !== languageRefreshSequence" in _app_lifecycle_js, "Only the newest language refresh may restore its saved form values"
assert "let detailsLoadSequence = 0" in _details_lifecycle_js and "const loadSequence = ++detailsLoadSequence" in _details_lifecycle_js, "Details refreshes must have a monotonic request sequence"
assert "loadSequence !== detailsLoadSequence || !isNavigationContextCurrent(state, context)" in _details_lifecycle_js, "A stale details response must not overwrite the active target"
assert "loadSequence === detailsLoadSequence && (!context || isNavigationContextCurrent(state, context))" in _details_lifecycle_js, "A stale details failure must not replace the current target status"


# Navigator/editor lifecycle: a stale buffer-restore prompt must not suppress
# the latest target's restore, and stale hierarchy responses cannot repaint.
_editor_lifecycle_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "editor.js").read_text(encoding="utf-8")
_navigator_lifecycle_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
assert "let pendingBufferRestoreContext = null" in _editor_lifecycle_js, "Editor must queue the latest buffer-restore target while a previous prompt is open"
assert "pendingBufferRestoreContext = context" in _editor_lifecycle_js and "void attemptRestoreEditorBuffer(pending)" in _editor_lifecycle_js, "After a stale restore prompt closes, retry the current target's buffer restore"
assert "let hierarchyLoadSeq = 0" in _navigator_lifecycle_js and "loadSeq !== hierarchyLoadSeq || state.branch !== branchSnapshot" in _navigator_lifecycle_js, "Older hierarchy responses must not overwrite a newer hierarchy refresh on the same branch"
assert 'book => book.book_uid === bookUid' in _navigator_lifecycle_js, "Book goal must be rejected if its book disappeared while the prompt was open"

# Stage 3A: Narrative Style/Genre panel contract (index.html ↔ app.js).
# Prevents the "JS exists, HTML missing" regression.
_index_html = (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8")
_app_js = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
_narrative_style_py = (ROOT / "novelforge_runtime" / "narrative_style.py").read_text(encoding="utf-8")

for _id in [
    "narrativeStyleControls", "narrativeStyle", "narrativeGenre", "narrativeTone",
    "narrativeIntensity", "narrativeIntensityValue", "narrativeCustom", "narrativeCustomCount",
    "narrativeEnabled", "resetNarrativeStyle", "narrativeStyleStatus",
    "narrativeStyleSource", "narrativeScopeSelect", "saveNarrativeStyleScope",
    "narrativeStylePresetSelect", "narrativeStylePresetName", "saveNarrativeStylePreset",
    "deleteNarrativeStylePreset", "exportNarrativeStylePreset", "importNarrativeStylePreset",
    "previewNarrativeStyle", "narrativeStylePreview",
]:
    assert f'id="{_id}"' in _index_html, f"Narrative style DOM node missing: {_id}"

# Module profile (3C advisory) DOM + contract.
for _id in [
    "modulePolicyControls", "modulePolicyStyle", "modulePolicyStatus",
    "modulePolicyModules", "previewModulePolicy", "previewModuleContext",
    "saveModulePolicyProject", "modulePolicySource", "modulePolicyPreview",
    "modulePolicyContextPreview",
]:
    assert f'id="{_id}"' in _index_html, f"Module policy DOM node missing: {_id}"
assert 'api("/api/module-policy/preview"' in style_policy_controls_js
assert 'api("/api/module-policy/context-preview"' in style_policy_controls_js
assert 'module_style' in style_policy_controls_js
assert 'module_preferences' in style_policy_controls_js
assert 'NF_refreshModulePolicyPanel' in style_policy_controls_js

# Continuity filter (3C user overrides) DOM + contract.
for _id in [
    "continuityFilterControls", "continuityFilterScope", "continuityFilterStatus",
    "continuitySecFacts", "continuitySecEvents", "continuitySecLocations",
    "continuityBlockedUids", "continuityBlockedActors", "continuityPinnedUids",
    "saveContinuityFilter", "resetContinuityFilter", "continuityFilterSource",
]:
    assert f'id="{_id}"' in _index_html, f"Continuity filter DOM node missing: {_id}"
assert 'action: "continuity_filter"' in style_policy_controls_js
assert 'continuity_filter_by_branch' in style_policy_controls_js
assert 'NF_refreshContinuityFilterPanel' in style_policy_controls_js

# All 11 dimension sliders must exist.
for _dim in [
    "pov_distance", "description_density", "dialogue_density", "sentence_rhythm",
    "pacing", "sensory_detail", "internal_thought", "metaphor_density",
    "formality", "emotional_restraint", "show_tell_balance",
]:
    assert f'data-style-dimension="{_dim}"' in _index_html, f"Narrative dimension slider missing: {_dim}"

# Genre options must cover all GENRE_IDS from narrative_style.py.
import re as _re
_genre_ids = set(_re.findall(r'"(\w+)"', _re.search(r'GENRE_IDS\s*=\s*frozenset\(\{(.*?)\}\)', _narrative_style_py, _re.DOTALL).group(1)))
_genre_select_match = _re.search(r'<select id="narrativeGenre">(.*?)</select>', _index_html, _re.DOTALL)
assert _genre_select_match, "narrativeGenre select not found"
_html_genres = set(_re.findall(r'value="([^"]+)"', _genre_select_match.group(1))) - {""}
assert _html_genres == _genre_ids, f"Genre options mismatch: missing={sorted(_genre_ids-_html_genres)} extra={sorted(_html_genres-_genre_ids)}"

# Style options must cover all STYLE_IDS.
_style_ids = set(_re.findall(r'"(\w+)"', _re.search(r'STYLE_IDS\s*=\s*frozenset\(\{(.*?)\}\)', _narrative_style_py, _re.DOTALL).group(1)))
_style_select_match = _re.search(r'<select id="narrativeStyle">(.*?)</select>', _index_html, _re.DOTALL)
assert _style_select_match, "narrativeStyle select not found"
_html_styles = set(_re.findall(r'value="([^"]+)"', _style_select_match.group(1))) - {""}
assert _html_styles == _style_ids, f"Style options mismatch: missing={sorted(_style_ids-_html_styles)} extra={sorted(_html_styles-_style_ids)}"

# Tone options must cover all TONE_IDS.
_tone_ids = set(_re.findall(r'"(\w+)"', _re.search(r'TONE_IDS\s*=\s*frozenset\(\{(.*?)\}\)', _narrative_style_py, _re.DOTALL).group(1)))
_tone_select_match = _re.search(r'<select id="narrativeTone">(.*?)</select>', _index_html, _re.DOTALL)
assert _tone_select_match, "narrativeTone select not found"
_html_tones = set(_re.findall(r'value="([^"]+)"', _tone_select_match.group(1))) - {""}
assert _html_tones == _tone_ids, f"Tone options mismatch: missing={sorted(_tone_ids-_html_tones)} extra={sorted(_html_tones-_tone_ids)}"

# JS must read enabled, save enabled, and send narrative_settings.
assert 'narrativeEnabled' in _app_js, "JS must reference narrativeEnabled checkbox"
assert 'narrative_settings' in _app_js, "JS must send narrative_settings in generate payload"
assert 'getNarrativeStyleSettings()' in _app_js, "JS must define/use getNarrativeStyleSettings()"
# Status strings must go through i18n t() (fallback after || is acceptable).
assert 'editor.generate.narrativeSaved' in style_policy_controls_js
assert 'editor.generate.narrativeReset' in style_policy_controls_js
assert 'editor.generate.narrativeSavedScope' in style_policy_controls_js
assert 'editor.generate.narrativeSaveScopeFailed' in style_policy_controls_js
# enabled must default off (no checked attribute on the checkbox in HTML).
assert 'id="narrativeEnabled" checked' not in _index_html, "narrativeEnabled must default to unchecked"

# --- §4A: Retrieval Source Map / dry-run UI ---------------------------------
_retrieval_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "retrieval.js").read_text(encoding="utf-8")
_web_py = (ROOT / "novelforge_runtime" / "web.py").read_text(encoding="utf-8") + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
) + "\n" + "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "novelforge_runtime").glob("web_*.py"))
)
assert 'id="retrievalPanel"' in _index_html and 'id="retrievalRun"' in _index_html and 'id="retrievalResults"' in _index_html, "Retrieval panel controls must exist"
assert 'id="retrievalFilterLayer"' in _index_html and 'id="retrievalFilterReason"' in _index_html, "Retrieval Source Map must expose layer/reason filters"
assert 'id="retrievalStrictPov"' in _index_html and 'id="retrievalBudget"' in _index_html and 'id="retrievalLimit"' in _index_html, "Retrieval panel must expose strict_pov/budget/limit controls"
assert 'createRetrievalFeature' in _retrieval_js and 'api("/api/retrieval/preview"' in _retrieval_js, "Retrieval module must call /api/retrieval/preview"
assert 'strict_pov' in _retrieval_js and 'budget_tokens' in _retrieval_js and 'limit' in _retrieval_js, "Retrieval dry-run must send strict_pov/budget/limit"
assert 'renderResultsTable' in _retrieval_js and 'renderDroppedTable' in _retrieval_js, "Retrieval UI must render Source Map result/dropped tables"
assert 'appendHighlightedText' in _retrieval_js and 'createElement("mark")' in _retrieval_js, "Retrieval snippet highlighting must be DOM-safe (mark nodes)"
assert 'innerHTML' not in _retrieval_js, "Retrieval module must not use innerHTML"
assert '/modules/retrieval.js' in _web_py and '/api/retrieval/preview' in _web_py, "Web server must whitelist retrieval module and expose preview route"
assert 'strict_pov' in _web_py and 'budget_tokens' in _web_py, "Retrieval preview route must accept strict_pov/budget_tokens"

# --- Author selection context menu (modules/selectionmenu.js) ---
_selectionmenu_js = (ROOT / "novelforge_runtime" / "web" / "modules" / "selectionmenu.js").read_text(encoding="utf-8")
assert 'import { createSelectionMenuFeature } from "./modules/selectionmenu.js";' in scripts[0], "App entry must import the selection context menu module"
assert 'createSelectionMenuFeature({' in scripts[0] and 'featureRegistry.register("selection-menu", selectionMenuFeature, ["editor"]);' in scripts[0] and 'activateFeature("selection-menu");' in scripts[0], "Selection context menu must be wired through the Feature Registry"
assert 'export function createSelectionMenuFeature' in _selectionmenu_js, "Selection context menu must expose createSelectionMenuFeature(deps)"
assert 'document.addEventListener("contextmenu", openMenu, true)' in _selectionmenu_js, "Context menu interceptor must listen in capture phase before AutumnNote"
_no_selection_guard = 'if (!selectionExists && !event.shiftKey) return;'
assert _no_selection_guard in _selectionmenu_js and _selectionmenu_js.index(_no_selection_guard) < _selectionmenu_js.index('event.preventDefault();', _selectionmenu_js.index('function openMenu(event)')), "Plain right-click with no selection must stay untouched"
assert 'event.stopImmediatePropagation()' in _selectionmenu_js and 'event.shiftKey' in _selectionmenu_js, "Custom menu must open on Shift+right-click and suppress vendor context menu only when intercepting"
assert 'const pointerRange = (event.clientX || event.clientY)' in _selectionmenu_js and 'caretRangeFromPoint' in _selectionmenu_js and 'snapshot.pointerRange' in _selectionmenu_js, "Right-click should resolve the caret at the pointer so Split uses the click position"
for _action in ("cut", "copy", "pastePlain", "replaceSynonym", "rewrite", "findAcrossBook", "addToLore", "addSceneNote", "toIdeaBank", "splitHere", "selectAll"):
    assert f'action: "{_action}"' in _selectionmenu_js, f"Selection context menu missing action: {_action}"
for _kind in ("characters", "locations", "items", "events", "facts"):
    assert f'kind: "{_kind}"' in _selectionmenu_js, f"Lore submenu missing category: {_kind}"
assert 'className = "nf-context-menu"' in _selectionmenu_js and 'className = "nf-context-submenu"' in _selectionmenu_js, "Selection context menu must use .nf-context-menu and .nf-context-submenu"
assert 'role", "menu"' in _selectionmenu_js and 'role", "menuitem"' in _selectionmenu_js and 'role", "separator"' in _selectionmenu_js, "Selection menu must expose ARIA menu/menuitem/separator semantics"
assert 'isComposing' in _selectionmenu_js and 'keyCode === 229' in _selectionmenu_js, "Menu keyboard handling must ignore IME composition keys"
for _key in ("Escape", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "Home", "End", "Enter", "Tab"):
    assert f'"{_key}"' in _selectionmenu_js, f"Selection menu keyboard navigation missing {_key}"
assert 'applySynonymReplace' in _selectionmenu_js and 'runRewrite' in _selectionmenu_js and 'runSplit' in _selectionmenu_js, "Menu actions must reuse existing synonym/rewrite/split features"
assert 'openLoreEntityForm' in _selectionmenu_js and 'saveWriting?.("note"' in _selectionmenu_js and '"/api/quick-ideas"' in _selectionmenu_js and 'loadQuickIdeas' in _selectionmenu_js, "Menu actions must reuse Lore, scene note and Quick Idea APIs"
assert '"findReplaceFind"' in _selectionmenu_js and 'setInspectorTab?.("checks")' in _selectionmenu_js, "Find across whole book must prefill the existing Find & Replace panel"
assert 'innerHTML' not in _selectionmenu_js and 'onclick=' not in _selectionmenu_js and '<style' not in _selectionmenu_js and 'eval(' not in _selectionmenu_js and 'new Function' not in _selectionmenu_js, "Selection menu must use safe DOM builders, no raw HTML sinks or CSP violations"
assert '.nf-context-menu,' in css and '.nf-context-submenu{' in css and 'background:var(--panel)' in css and 'border:1px solid var(--line)' in css and 'outline:2px solid var(--accent)' in css, "Context menu styles must live in style.css and use theme tokens"
assert 'max-height:calc(100dvh - 24px)' in css and 'overflow-y:auto' in css and 'overscroll-behavior:contain' in css, "Context menu must stay viewport-safe and scrollable"
assert '@media (forced-colors:active)' in css and 'CanvasText' in css and '@media (prefers-contrast:more)' in css and '@media (prefers-reduced-motion:reduce)' in css, "Context menu needs forced-colors, high-contrast and reduced-motion handling"
assert '/modules/selectionmenu.js' in _web_py, "Web server static whitelist must serve selectionmenu.js"
_selectionmenu_keys = (
    "title", "cut", "copy", "pastePlain", "replaceSynonym", "rewriteSelection",
    "findAcrossBook", "addToLore", "loreCharacters", "loreLocations", "loreItems",
    "loreEvents", "loreFacts", "addToSceneNotes", "toIdeaBank", "splitHere", "selectAll",
    "requiresSelection", "selectionRequired", "noteSceneOnly", "noteAdded", "ideaCaptured",
    "ideaFallbackTitle", "branchRequired", "copyFailed", "cutFailed", "pasteFailed",
    "pasteUnavailable", "synonymReplaced",
)
for _loc in ("de", "en", "fr", "ja", "ko", "ru", "uk", "zh"):
    _loca = json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / (_loc + ".json")).read_text(encoding="utf-8"))
    _sm = _loca.get("selectionMenu", {})
    _missing = [k for k in _selectionmenu_keys if not str(_sm.get(k, "")).strip()]
    assert not _missing, f"{_loc}.json missing selectionMenu keys: {_missing}"
_editor_copy = (ROOT / "novelforge_runtime" / "web" / "modules" / "editor.js").read_text(encoding="utf-8")
assert 'document.querySelector("#editor + .an-container .an-editable")' in _editor_copy.split("function getSelectionText()")[1][:600], "Editor selection text must resolve the live AutumnNote editable sibling"



# --- UI-3 cross-feature navigation contracts (source-level wiring audit) ---
_ui3_app = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
_ui3_palette = (ROOT / "novelforge_runtime" / "web" / "modules" / "palette.js").read_text(encoding="utf-8")
_ui3_nav = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
_ui3_entities = (ROOT / "novelforge_runtime" / "web" / "modules" / "entities.js").read_text(encoding="utf-8")
_ui3_lore = (ROOT / "novelforge_runtime" / "web" / "modules" / "lore.js").read_text(encoding="utf-8")
_ui3_corkboard = (ROOT / "novelforge_runtime" / "web" / "modules" / "corkboard.js").read_text(encoding="utf-8")
_ui3_registry = (ROOT / "novelforge_runtime" / "web" / "modules" / "feature-registry.js").read_text(encoding="utf-8")
assert 'setInspectorTab:workspace.setInspectorTab' in _ui3_app and 'selectHierarchyTarget:(t,u)=>selectHierarchyTarget(t,u)' in _ui3_app and 'selectDocument:(u)=>selectDocument(u)' in _ui3_app, "Command Palette must receive the shared workspace and Navigator selection APIs"
for _tab in ('agents', 'candidates', 'checks'):
    assert f'setInspectorTab("{_tab}")' in _ui3_palette, f"Command Palette must route {_tab} commands through the existing Inspector controller"
assert 'await loadDrafts();' in _ui3_nav and 'await loadDetails();' in _ui3_nav and 'state.navigationEpoch !== navigationEpoch' in _ui3_nav, "Navigator target selection must refresh drafts/details and fence stale navigation results"
assert 'openInLore:(entity)=>loreFeature?.openInLore(entity)' in _ui3_app and 'setNavTab("lore")' in _ui3_lore and 'function openInLore(entity)' in _ui3_lore, "Entity Popover and Lore must use the late-bound open-in-Lore navigation path"
assert "if (openInLore) openInLore(entity)" in _ui3_entities and 'data-lore-open-tab' in _ui3_entities, "Entity Popover action must call the shared Lore navigation callback"
assert 'openScene:(uid)=>selectHierarchyTarget("scene", uid)' in _ui3_app and 'showEditor:()=>setWritingView("editor")' in _ui3_app, "Corkboard must route scene opening through Navigator and then return to the Editor"
assert 'deps.openScene(b.dataset.corkOpen)' in _ui3_corkboard and 'deps.showEditor?.()' in _ui3_corkboard, "Corkboard scene action must await shared scene selection before showing Editor"
assert 'entry.feature.bind();' in _ui3_registry and 'entry.dependencies.filter(dep => entries.get(dep)?.status !== "active")' in _ui3_registry, "Feature Registry must bind only after declared dependencies are active"

for _lang in ("en", "ru", "uk"):
    _ui3_locale = json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / (_lang + ".json")).read_text(encoding="utf-8"))
    _ui3_groups = _ui3_locale.get("inspector", {}).get("groups", {})
    assert all(str(_ui3_groups.get(_key, "")).strip() for _key in ("scene", "materials", "checks", "more")), f"{_lang}.json must localize all four Inspector groups"


# --- UI-2 Navigator long-form section compaction ---
_ui2_html = (ROOT / "novelforge_runtime" / "web" / "index.html").read_text(encoding="utf-8")
_ui2_modern_css = (ROOT / "novelforge_runtime" / "web" / "modern-layer.css").read_text(encoding="utf-8")
assert '<details class="panel stack nav-collapsible" id="quickIdeaInboxPanel">' in _ui2_html, "Quick Idea Inbox must be collapsible to avoid dominating Navigator height"
assert '<summary class="nav-collapsible-summary">' in _ui2_html and 'data-i18n="navigator.quickIdeaInbox.title"' in _ui2_html, "Quick Idea Inbox collapse control must retain its localized title"
for _control_id in ("quickIdeaTitle", "quickIdeaCategory", "quickIdeaContent", "captureQuickIdea", "quickIdeaSceneUid", "quickIdeaSearch", "quickIdeaList"):
    assert f'id="{_control_id}"' in _ui2_html, f"Collapsing Quick Idea Inbox must preserve control #{_control_id}"
assert '#navigatorPane .nav-collapsible > summary.nav-collapsible-summary:focus-visible' in _ui2_modern_css, "Navigator collapsible sections must retain visible keyboard focus"


# --- UI-2 Export / Import Navigator disclosure contract ---
_ui2_export_start = _ui2_html.index('<details class="panel stack nav-collapsible" id="exportPanel">')
_ui2_import_start = _ui2_html.index('<details class="panel stack nav-collapsible" id="importPanel">')
_ui2_lore_start = _ui2_html.index('id="navPanelLore"', _ui2_import_start)
_ui2_export_block = _ui2_html[_ui2_export_start:_ui2_import_start]
_ui2_import_block = _ui2_html[_ui2_import_start:_ui2_lore_start]
assert '<summary class="nav-collapsible-summary">' in _ui2_export_block
assert '<summary class="nav-collapsible-summary">' in _ui2_import_block
for _control_id in ("exportPreset", "exportFormat", "exportMode", "exportStats", "exportPreview", "exportAliasPreview", "exportDownload", "exportPreviewOutput", "exportReadinessRun"):
    assert f'id="{_control_id}"' in _ui2_export_block, f"Export collapse must preserve #{_control_id}"
for _control_id in ("importFile", "importMode", "importReason", "importPreview", "importConfirm", "importPreviewOutput"):
    assert f'id="{_control_id}"' in _ui2_import_block, f"Import collapse must preserve #{_control_id}"
assert "</details>" in _ui2_export_block and "</details>" in _ui2_import_block, "Navigator disclosures must close correctly"


def test_corkboard_reuses_navigator_move_dialog_api():
    navigator = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
    app = (ROOT / "novelforge_runtime" / "web" / "app.js").read_text(encoding="utf-8")
    corkboard = (ROOT / "novelforge_runtime" / "web" / "modules" / "corkboard.js").read_text(encoding="utf-8")
    assert "moveLoc, openMoveMenu };" in navigator
    assert "requestMove,openMoveMenu}=navigatorFeature" in app
    assert "requestMove,openMoveMenu,openScene:" in app
    # The Corkboard receives the existing dialog API; it must not implement a second move dialog.
    assert "function openMoveMenu" not in corkboard, "Corkboard must not implement a duplicate move dialog"


def test_corkboard_scene_context_menu_reuses_guarded_actions():
    source = (ROOT / "novelforge_runtime" / "web" / "modules" / "corkboard.js").read_text(encoding="utf-8")
    assert 'addAction(t("common.openScene", "Open scene"), "open")' in source
    assert 'addAction(t("navigator.move.moveTo", "Move to…"), "move")' in source
    assert 'deps.openMoveMenu("scene", saved.sceneUid)' in source
    assert 'currentSceneContext(saved.sceneUid, saved.chapterUid, saved.navigationContext)' in source
    assert 'event.key === "ContextMenu"' in source and 'event.key === "F10"' in source
    assert 'event.key === "Escape"' in source
    assert 'document.removeEventListener("pointerdown", onPointer, true)' in source

    assert "card.tabIndex = 0;" in source
    assert "objectMenuSurfaceCleanup?.();" in source
    assert "objectMenuSurfaceCleanup = () =>" in source
    assert "window.addEventListener(\"resize\", onResize)" in source
    assert "window.removeEventListener(\"resize\", onResize)" in source
    assert "boundControlCleanup = () =>" in source
    assert "isNavigationContextCurrent(state, navigationContext)" in source
    css = (ROOT / "novelforge_runtime" / "web" / "modern-layer.css").read_text(encoding="utf-8")
    assert ".nf-object-context-menu" in css and "focus-visible" in css


def test_navigator_object_context_menu_reuses_existing_guarded_commands():
    source = (ROOT / "novelforge_runtime" / "web" / "modules" / "navigator.js").read_text(encoding="utf-8")
    assert 'add(mt("navigator.context.open", "Open / select"), "open")' in source
    assert 'add(mt("navigator.lifecycle.archive", "Archive"), "archive")' in source
    assert 'else if (action === "move") void openMoveMenu(saved.objectType, saved.objectUid)' in source
    assert 'else if (action === "archive") void changeWritingLifecycle(saved.objectType, saved.objectUid, "archive")' in source
    assert 'state.navigationEpoch !== saved.navigationEpoch' in source
    assert 'event.key === "ContextMenu"' in source and 'event.key === "F10"' in source
    assert 'document.removeEventListener("pointerdown", onPointer, true)' in source
    assert 'state.branch !== branchSnapshot || state.navigationEpoch !== navigationEpoch' in source


def test_navigator_context_menu_labels_are_localized_in_all_ui_locales():
    english = json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / "en.json").read_text(encoding="utf-8"))
    expected = {
        "objectActions": english.get("navigator", {}).get("objectActions"),
        "open": english.get("navigator", {}).get("context", {}).get("open"),
        "stale": english.get("navigator", {}).get("context", {}).get("stale"),
        "moveStale": english.get("navigator", {}).get("move", {}).get("stale"),
    }
    assert all(str(value or "").strip() for value in expected.values()), "English Navigator context-menu labels must be defined"
    for lang in ("en", "ru", "uk", "de", "fr", "ja", "ko", "zh"):
        locale = json.loads((ROOT / "novelforge_runtime" / "web" / "locales" / (lang + ".json")).read_text(encoding="utf-8"))
        navigator = locale.get("navigator", {})
        actual = {
            "objectActions": navigator.get("objectActions"),
            "open": navigator.get("context", {}).get("open"),
            "stale": navigator.get("context", {}).get("stale"),
            "moveStale": navigator.get("move", {}).get("stale"),
        }
        assert all(str(value or "").strip() for value in actual.values()), f"{lang}.json must define all Navigator context-menu labels"
        if lang != "en":
            assert all(actual[key] != expected[key] for key in expected), f"{lang}.json must translate, not copy, Navigator context-menu labels"
