import { api } from "./modules/api.js";
import { createFeatureRegistry } from "./modules/feature-registry.js";
import { state as uiState, UI_STORAGE_KEY, readUIPreferences, writeUIPreferences, captureNavigationContext, isNavigationContextCurrent, advanceNavigationContext, parseMetadata, getProjectMetadata } from "./modules/state.js";
import { createNavigator } from "./modules/navigator.js";
import { createEditor } from "./modules/editor.js";
import { createAgentFeature } from "./modules/agents.js";
import { createEntityFeature } from "./modules/entities.js";
import { createMentionFeature } from "./modules/mentions.js";
import { createLoreFeature } from "./modules/lore.js";
import { createCanonFeature } from "./modules/canon.js";
import { createWorkspaceFeature } from "./modules/workspace.js";
import { copyTextSafe } from "./modules/dom.js";
import { createPaletteFeature } from "./modules/palette.js";
import { createContinuityFeature } from "./modules/continuity.js";
import { createExportFeature } from "./modules/export.js";
import { createImportFeature } from "./modules/import.js";
import { createWorldInfoFeature } from "./modules/worldinfo.js";
import { createPresetsFeature } from "./modules/presets.js";
import { createSettingsFeature } from "./modules/settings.js";
import { createDetailsFeature } from "./modules/details.js";
import { createStatusBoardFeature } from "./modules/statusboard.js";
import { createHighlightFeature } from "./modules/highlights.js";
import { createRewriteFeature } from "./modules/rewrite.js";
import { createSceneSplitMergeFeature } from "./modules/scenesplitmerge.js";
import { createBranchCompareFeature } from "./modules/branchcompare.js";
import { createCorkboardFeature } from "./modules/corkboard.js";
import { createPlotGridFeature } from "./modules/plotgrid.js";
import { createReceiptFeature } from "./modules/receipts.js";
import { createFindReplaceFeature } from "./modules/findreplace.js";
import { createSelectionMenuFeature } from "./modules/selectionmenu.js";
import { createBranchGraphFeature } from "./modules/branchgraph.js";
import { createHelpFeature } from "./modules/help.js";
import { createSceneBlueprintFeature } from "./modules/sceneblueprint.js";
import { createWriterBlockFeature } from "./modules/writerblock.js";
import { createRelationshipMatrixFeature } from "./modules/relationshipmatrix.js";
import { createTensionCurveFeature } from "./modules/tensioncurve.js";
import { createSemanticSearchFeature } from "./modules/semanticsearch.js";
import { createRetrievalFeature } from "./modules/retrieval.js";
import { createExportReadinessFeature } from "./modules/exportreadiness.js";
import { createChronologyFeature } from "./modules/chronology.js";

const AUTHOR_VOICE_SAMPLE_MAX = 4000;
import { createSceneHudFeature } from "./modules/scenehud.js";
import { createRegexPostFeature } from "./modules/regexpost.js";
import { createI18n } from "./modules/i18n.js";
import { handleWorkspaceShortcut } from "./modules/shortcuts.js";
import { $, $$, esc, status, notify, askText, askConfirm, findingTone, findingCards, canonRecordMarkup, withLock, withButtonBusy } from "./modules/dom.js";
import "./diff.js";

/** @type {any} */
let editorInstance=null;
let editorStyleApply;
function getEditorContent(){return editorInstance?editorInstance.getMarkdown():""}
function readEditorStyleLang(){
  try{const cfg=JSON.parse(localStorage.getItem("nf_editor_style")||"{}");return typeof cfg.lang==="string"&&cfg.lang?cfg.lang:null}catch{return null}
}
// Single source of truth for AutumnNote toolbar-language resolution: the
// offered codes come from #cfgEditorLang (the HTML select is the registry),
// regional UI codes (en-GB, ...) normalize to their base, anything else
// falls back to "en" so an unregistered code never reaches AutumnNote.create.
// Adding a 12th toolbar language means adding one <option> in index.html —
// app.js initEditor(), setLang() and modules/editor.js all resolve through
// this helper (editor.js receives it via deps), never via a second copy.
const EDITOR_LANG_FALLBACK = ["en", "ru", "uk", "de", "fr", "es", "id", "ja", "ko", "vi", "zh"];
function toolbarLangFor(code){
  const el = $("cfgEditorLang");
  const offered = el ? [...el.options].map(o => o.value) : EDITOR_LANG_FALLBACK;
  if (offered.includes(code)) return code;
  const base = (code || "").split("-")[0].toLowerCase();
  return offered.includes(base) ? base : "en";
}
window.addEventListener("beforeunload", e => {
  if (!uiState.editorDirty) return;
  e.preventDefault();
  e.returnValue = "";
});
function setEditorContent(markdown){
  // Lazy-retry: a failed/late AutumnNote load must not brick the editor forever.
  if (!editorInstance && window.AutumnNote) initEditor();
  if(editorInstance){
    editorInstance.setMarkdown(markdown||"");
    // Baseline is what the editor actually holds after normalization, so a
    // trailing-newline difference does not flip editorDirty spuriously.
    uiState.editorOriginalContent = getEditorContent();
    uiState.editorDirty = false;
    // Phase 7 slice 2: range highlights point into the pre-replacement text
    // nodes, so listeners re-paint against the fresh DOM right away.
    document.dispatchEvent(new CustomEvent("nf-editor-content-replaced"));
  }
}
function initEditor() {
  if (editorInstance) return;
  try {
    const AutumnNote = window.AutumnNote;
    // initEditor must never pass an unregistered regional code (en-GB, ...)
    // to AutumnNote: normalize to an offered toolbar lang.
    const rawLang = readEditorStyleLang() || i18n.getLang();
    const lang = toolbarLangFor(rawLang);
    if (lang === "uk" && window.AutumnNoteLocale_uk) AutumnNote.registerLocale("uk", window.AutumnNoteLocale_uk);
    if (lang === "ru" && window.AutumnNoteLocale_ru) AutumnNote.registerLocale("ru", window.AutumnNoteLocale_ru);
    if (lang === "de" && window.AutumnNoteLocale_de) AutumnNote.registerLocale("de", window.AutumnNoteLocale_de);
    if (lang === "fr" && window.AutumnNoteLocale_fr) {
      // Upstream fr.umd.js (4.3.1) omits five en keys; fill them from English
      // so no raw key or empty label leaks into the toolbar/icon dialog.
      const fr = { ...window.AutumnNoteLocale_fr };
      fr.toolbar = { ...fr.toolbar, paragraphStylePlaceholder: fr.toolbar?.paragraphStylePlaceholder ?? "Style" };
      fr.iconDialog = { ...fr.iconDialog, style: fr.iconDialog?.style ?? "Style", categories: { ...fr.iconDialog?.categories, interface: fr.iconDialog?.categories?.interface ?? "Interface", communication: fr.iconDialog?.categories?.communication ?? "Communication" } };
      fr.tooltips = { ...fr.tooltips, image: { ...fr.tooltips?.image, label: fr.tooltips?.image?.label ?? "Image" } };
      AutumnNote.registerLocale("fr", fr);
    }
    if (lang === "es" && window.AutumnNoteLocale_es) {
      // Upstream es.umd.js (4.3.1) omits iconDialog.color and
      // iconDialog.categories.popular; fill them from English (see fr above).
      const es = { ...window.AutumnNoteLocale_es };
      es.iconDialog = { ...es.iconDialog, color: es.iconDialog?.color ?? "Color", categories: { ...es.iconDialog?.categories, popular: es.iconDialog?.categories?.popular ?? "Popular" } };
      AutumnNote.registerLocale("es", es);
    }
    if (lang === "id" && window.AutumnNoteLocale_id) {
      // Upstream id.umd.js (4.3.1) omits iconDialog.categories.media.
      const id = { ...window.AutumnNoteLocale_id };
      id.iconDialog = { ...id.iconDialog, categories: { ...id.iconDialog?.categories, media: id.iconDialog?.categories?.media ?? "Media" } };
      AutumnNote.registerLocale("id", id);
    }
    if (lang === "ja" && window.AutumnNoteLocale_ja) AutumnNote.registerLocale("ja", window.AutumnNoteLocale_ja);
    if (lang === "ko" && window.AutumnNoteLocale_ko) AutumnNote.registerLocale("ko", window.AutumnNoteLocale_ko);
    if (lang === "vi" && window.AutumnNoteLocale_vi) AutumnNote.registerLocale("vi", window.AutumnNoteLocale_vi);
    if (lang === "zh" && window.AutumnNoteLocale_zh) AutumnNote.registerLocale("zh", window.AutumnNoteLocale_zh);
    editorInstance = AutumnNote.create("#editor", {
      placeholder: window.NF_I18N?.t("app.editorPlaceholder") || "Select a Candidate to inspect or edit its text...",
      height: 300,
      // NovelForge renders its own localized word/char counter (#editorWordCount,
      // region-aware via regions.json); AutumnNote's built-in statusbar would
      // duplicate it with non-localized figures, so keep it off.
      statusbar: false,
      // Explicit vendor options (bundle defaults are already wrap + this
      // centered bubble set; stating them pins the UX against bundle changes).
      // Vendor theme class is re-derived from the sheet preset in editor.js
      // apply(); here we only seed the initial value from data-theme so the
      // first paint matches before apply() runs.
      theme: ["paper", "sepia"].includes(document.documentElement.dataset.theme) ? "light" : "dark",
      toolbarOverflow: "wrap",
      bubbleToolbarItems: ["bold", "italic", "underline", "strikethrough", "link", "foreColor", "hiliteColor", "inlineCode", "removeFormat"],
      bubbleToolbar: true,
      codeHighlight: false,
      useFontAwesome: false,
      fontAwesomeAutoInject: false,
      lang,
      mention: {
        trigger: "@",
        minChars: 0,
        maxResults: 10,
        debounce: 80,
        onSearch: (query) => {
          const q = query.toLowerCase();
          return mentions.getItems()
            .filter(x => (x.id + " " + x.label).toLowerCase().includes(q))
            .map(x => ({ id: x.id, label: x.label + " (" + x.kind + ")" }));
        },
        onInsert: (item) => "@" + item.id + " ",
      },
      onChange: () => updateEditorWordCount(true),
    });
    // Sheet style (#btnEditorStyle) lives statically at the right end of
    // .writing-view-tabs — never inside the vendor toolbar: the toolbar
    // wraps to two rows, so an auto-margin button got stranded in a
    // near-empty right strip and stole a full row of editor width.
  } catch (e) {
    editorInstance = null;
    // Never clobber the word counter with an error: the failure belongs in
    // the app-wide live region (footer alert), the counter keeps counting.
    notify("Editor unavailable: " + e.message, true);
  }
}
async function cancelActiveRoleForNavigation() {
  const generationUid = uiState.activeRequestUid;
  uiState.activeRequestUid = null;
  if (generationUid) { try { await api("/api/generate/cancel", { request_uid: generationUid }); } catch (e) { } }
  uiState.pipelineCancelRequested = true;
  const pipelineUid = uiState.activePipelineRequestUid;
  if (pipelineUid) { try { await api("/api/agent-roles/cancel", { request_uid: pipelineUid }); } catch (e) { } }
  const uid = uiState.activeRoleRequestUid;
  uiState.activeRoleRequestUid = null;
  if (uid) { try { await api("/api/agent-roles/cancel", { request_uid: uid }); } catch (e) { } }
  $("runAgentRole").disabled = false;
  $("cancelAgentRole").disabled = true;
  $("agentRoleProgress").classList.add("hidden");
  uiState.currentAgentRequestUid = null;
  $("saveAgentReport").hidden = true;
  $("agentRoleOutput").innerHTML = '<div class="empty">Select a branch and target, then run a role.</div>';
  status("agentRoleStatus", window.NF_I18N?.t("app.agentRoleStatus.cleared") || "Agent output cleared for the new writing context");
}
const featureRegistry = createFeatureRegistry();
const FEATURE_PREFS_KEY = "nf_feature_preferences_v1";
function readFeaturePreferences() {
  try { const value = JSON.parse(localStorage.getItem(FEATURE_PREFS_KEY) || "{}"); return value && typeof value === "object" && !Array.isArray(value) ? value : {}; }
  catch { return {}; }
}
const startupFeaturePreferences = readFeaturePreferences();
function activateFeature(name) {
  const meta = featureRegistry.snapshot().find(item => item.name === name);
  if (startupFeaturePreferences[name] === false && !meta?.required) {
    featureRegistry.disable(name);
    return null;
  }
  try { return featureRegistry.activate(name); }
  catch (error) {
    console.warn("[Feature Registry] activation failed:", name, error.message);
    if (meta?.required) throw error;
    return null;
  }
}
const i18n=createI18n({$,state:uiState});
try { await i18n.init(); } catch (e) { console.warn("[i18n] init failed:", e.message); }
window.NF_I18N=i18n;

const editor=createEditor({api,$,$$,esc,status,notify,state:uiState,captureNavigationContext,isNavigationContextCurrent,diff:window.NovelForgeDiff,getEditorContent,setEditorContent,showEditor:()=>setWritingView("editor"),loadTimeline:()=>details.loadTimeline(),toolbarLangFor,ensureQuickChapterTarget,getEditorInstance:()=>editorInstance,withLock,askConfirm,onCandidateAccepted:(action,ce)=>canon.onCandidateAccepted(action,ce),onDraftsLoaded:()=>sceneHudFeature?.renderSwipe?.(),onEditorLangChange:(lang)=>{if(!editorInstance&&window.AutumnNote)initEditor();if(!editorInstance||uiState.editorDirty)return false;const m=$("editor");const c=getEditorContent();try{editorInstance.destroy?.()}catch{/*noop*/}editorInstance=null;if(m)m.innerHTML="";initEditor();editorStyleApply?.();setEditorContent(c);return true;}});
const {loadDrafts,draftAction,renderCandidateDiff,updateEditorWordCount,initEditorStyleCustomizer,attemptRestoreEditorBuffer,discardBufferForTarget}=editor;
editorStyleApply = initEditorStyleCustomizer();
featureRegistry.register("editor", editor, [], { required: true, kind: "core", description: "Main writing surface and Candidate editor", requiredElements: ["#compare", "#diffMode", "#compareA", "#compareB", "#saveRevision"] }); activateFeature("editor");
function clearEditorSelection(){editor.clearSelection()}

const uiKey=UI_STORAGE_KEY;
const workspace=createWorkspaceFeature({$,state:uiState,uiKey,readUIPreferences,writeUIPreferences});
let continuityDefinitions = {};
const continuity=createContinuityFeature({$,$$,api,state:uiState,esc,status,i18n,getDefinitions:()=>continuityDefinitions,setDefinitions:(d)=>{continuityDefinitions=d;},withLock,withButtonBusy,findingCards,captureNavigationContext,isNavigationContextCurrent});
continuityDefinitions = continuity.buildContinuityDefinitions();
const details=createDetailsFeature({$,$$,api,state:uiState,esc,status,i18n,withLock,withButtonBusy,continuity,loadBranches:()=>loadBranches(),captureNavigationContext,isNavigationContextCurrent,findingCards,askText,askConfirm,mentionItems:()=>mentions?.getItems?.()||[],onFindingsRendered:()=>receipts?.decorateFindingsOutput?.(),onDetailsLoaded:()=>{sceneHudFeature?.renderHud?.();sceneBlueprintFeature?.render?.();}});
const {bind:detailsBind,loadDetails,saveWriting,clearTargetDetails}=details;
const statusboard=createStatusBoardFeature({$,api,state:uiState,esc,status,saveUIPrefs:()=>workspace.saveUIPrefs()});
const {getRuntimeProfileOverride}=statusboard;
const palette=createPaletteFeature({$,$$,api,state:uiState,esc,setWritingView,setInspectorTab:workspace.setInspectorTab,selectHierarchyTarget:(t,u)=>selectHierarchyTarget(t,u),selectDocument:(u)=>selectDocument(u),loadDetails,loadDrafts,loadCanonProposals:()=>canon.loadCanonProposals(),loadTimeline:()=>details.loadTimeline(),loadChapterBoard:()=>details.loadChapterBoard(),editor,openDraft:editor.openDraft,getMentionItems:()=>mentions?.getItems?.()||[]});
editor.loadContinuityIndex = () => mentions.loadContinuityIndex();
const canon=createCanonFeature({$,$$,api,state:uiState,esc,status,notify,i18n,editor,loadBranches:()=>loadBranches(),canonRecordMarkup,askText,askConfirm,withButtonBusy,loadDrafts:()=>loadDrafts()});
const navigatorFeature=createNavigator({api,$,$$,esc,status,notify,state:uiState,selectBranch,saveUIPrefs:()=>workspace.saveUIPrefs(),clearTargetDetails,clearEditorSelection,updateEditorWordCount,cancelActiveRoleForNavigation,loadDrafts,loadDetails,loadCanonProposals:()=>canon.loadCanonProposals(),loadTimeline:()=>details.loadTimeline(),loadChapterBoard:()=>details.loadChapterBoard(),loadCorkboard:()=>corkboardFeature.loadCorkboard(),loadPlotGrid:()=>plotGridFeature.loadPlotGrid(),loadBranchGraph:()=>branchGraphFeature.loadBranchGraph(),advanceNavigationContext,setEditorContent,askConfirm,askText,attemptRestoreEditorBuffer,discardBufferForTarget,updateGenerateEffectiveHint:(targetType)=>updateGenerateEffectiveHint(targetType)});
const exportFeature=createExportFeature({$,api,state:uiState,status,notify,withButtonBusy,captureNavigationContext,isNavigationContextCurrent});
const importFeature=createImportFeature({$,api,state:uiState,status,notify,withButtonBusy,captureNavigationContext,isNavigationContextCurrent,askConfirm,loadDocuments:()=>loadDocuments()});
const worldInfoFeature=createWorldInfoFeature({$,api,state:uiState,status,notify,withButtonBusy,captureNavigationContext,isNavigationContextCurrent,askConfirm});
const presetsFeature=createPresetsFeature({$,api,state:uiState,status,notify,withButtonBusy,askConfirm,captureNavigationContext,isNavigationContextCurrent,loadHierarchy:()=>loadHierarchy()});
// §6.4 Stage B: provider/model settings moved out of the Generate panel
// into the settings dialog. Prompt presets live in their own settings
// window (#presetsDialog) via modules/presets.js.
const settingsFeature=createSettingsFeature({$,api,status,withButtonBusy,notify,featureRegistry,onProviderChanged:(info)=>{void statusboard.refreshProviderStatus?.(info);}});
let {loadBranches,loadHierarchy,addHierarchy,selectHierarchyTarget,selectSiblingScene,findSiblingSceneUid,siblingSceneBoundary,loadDocuments,selectDocument,renderTarget,renderBreadcrumb,requestMove}=navigatorFeature;
const _loadHierarchy = loadHierarchy;
loadHierarchy = async (...args) => { const r = await _loadHierarchy(...args); try { window.NF_refreshNarrativeStylePanel?.(); } catch {} try { window.NF_refreshModulePolicyPanel?.(); } catch {} try { window.NF_refreshContinuityFilterPanel?.(); } catch {} return r; };
const _selectHierarchyTarget=selectHierarchyTarget;
const _selectDocument=selectDocument;
selectHierarchyTarget=(t,u)=>{ const r = _selectHierarchyTarget(t,u); plannerVectorsClear(); try { window.NF_refreshNarrativeStylePanel?.(); } catch {} try { window.NF_refreshModulePolicyPanel?.(); } catch {} try { window.NF_refreshContinuityFilterPanel?.(); } catch {} return r; };
selectDocument=(u)=>{ _selectDocument(u); plannerVectorsClear(); };
details.bindBoardNavigation(selectHierarchyTarget);
details.bindTargetProgressRefresh(updateEditorWordCount);
const agents=createAgentFeature({api,$,$$,esc,status,state:uiState,captureNavigationContext,isNavigationContextCurrent,loadDrafts,loadDetails,loadCanonProposals:()=>canon.loadCanonProposals(),openDraft:editor.openDraft,showEditor:()=>setWritingView("editor"),getRuntimeProfileOverride,effectiveGenerateValues,getAuthorVoiceSample:projectAuthorVoiceSample});
const {loadAgentReports}=agents;
featureRegistry.register("agents", agents, [], { kind: "integration", description: "Optional Agent Role workflows", requiredElements: ["#compareAgentReports", "#agentRole", "#runPipeline", "#cancelPipeline", "#runAgentRole", "#saveAgentReport", "#refreshAgentReports", "#cancelAgentRole"] }); activateFeature("agents");

// Lore (left Navigator tab) and the entity popover reference each other:
// lore cards reuse entities.show(), the popover's "Open in Lore" calls back
// lore.openInLore(). Resolve the cycle with a late-bound delegate.
let loreFeature=null;
const entities=createEntityFeature({$,esc,api,state:uiState,selectHierarchyTarget,editor,openInLore:(entity)=>loreFeature?.openInLore(entity),openLoreEntityForm:(entity)=>loreFeature?.openLoreEntityForm(entity),onPinEntity:(entity)=>receipts?.pinEntity?.(entity)});
const mentions=createMentionFeature({$,api,state:uiState,esc,status,entities,captureNavigationContext,isNavigationContextCurrent});
// Phase 7 slice 2: CSS.highlights overlays (repeated phrases + Lore names).
// getEditorRoot resolves the live .an-editable sibling each call — AutumnNote
// recreates it on language switches, so a cached node would go stale.
const highlights=createHighlightFeature({$,api,state:uiState,status,esc,editor,getEditorRoot:()=>document.querySelector("#editor + .an-container .an-editable"),getItems:()=>mentions?.getItems?.()||[],captureNavigationContext,isNavigationContextCurrent});
loreFeature=createLoreFeature({$,esc,mentions,entities,api,state:uiState,status,notify,askConfirm,askText,getSelectedDraft:()=>editor.getSelectedDraft?.()||null,getDrafts:()=>editor.getDrafts?.(),loadDrafts,loadDocuments,getEditorText:()=>getEditorContent(),setNavTab:(name)=>workspace.setNavTab(name),ensureNavigatorVisible:()=>{
  const w=$("workspace");
  if(w && !w.classList.contains("zen-mode") && w.classList.contains("nav-collapsed")){
    w.classList.remove("nav-collapsed");
    syncPaneToggleButtons();
    workspace.saveUIPrefs();
  }
},loadCanonProposals:()=>canon.loadCanonProposals?.()});
canon.setOnApply(async () => { await mentions.loadContinuityIndex(); loreFeature?.render(); });
featureRegistry.register("entities", entities, [], { required: true, kind: "core", description: "Entity and character references used across writing tools", requiredElements: ["#entityPopover"] }); activateFeature("entities");
featureRegistry.register("mentions", mentions, ["entities"], { required: true, kind: "core", description: "Mention index used by Lore and editor integrations", requiredElements: ["#mentionMenu"] }); activateFeature("mentions");
featureRegistry.register("lore", loreFeature, ["mentions", "entities"], { kind: "core", description: "Lore, canon audit, ledger policy and event-link surfaces", requiredElements: ["#loreAuditOutput", "#loreCount"] }); activateFeature("lore");
featureRegistry.register("highlights", highlights, ["mentions", "editor"], { kind: "optional", description: "Cliche highlights and synonym replacement controls", requiredElements: ["#clicheList", "#highlightsStatus"] }); activateFeature("highlights");
editor.bindParagraphFocus();
const rewriteFeature = createRewriteFeature({$,api,state:uiState,status,notify,esc,editor,loadDrafts,captureNavigationContext,isNavigationContextCurrent,withLock});
featureRegistry.register("rewrite", rewriteFeature, ["editor"], { kind: "optional", description: "Inline selection rewrite (AI dial)", requiredElements: ["#rewriteDial", "#rewriteSelectionBtn"] }); activateFeature("rewrite");
const sceneSplitMergeFeature = createSceneSplitMergeFeature({$,api,state:uiState,status,notify,esc,editor,loadDrafts,loadHierarchy,loadDetails,loadBranches,selectSceneFromBoard:selectHierarchyTarget,captureNavigationContext,isNavigationContextCurrent,askConfirm,askText,withLock});
featureRegistry.register("scene-split-merge", sceneSplitMergeFeature, ["editor"], { kind: "optional", description: "Split and merge scene actions", requiredElements: ["#splitSceneBtn", "#mergeSceneBtn"] }); activateFeature("scene-split-merge");
const branchCompareFeature = createBranchCompareFeature({$,api,state:uiState,status,notify,loadDrafts,captureNavigationContext,isNavigationContextCurrent,askConfirm,askText,withLock});
featureRegistry.register("branch-compare", branchCompareFeature, ["editor"], { kind: "optional", description: "Branch diff compare and merge apply", requiredElements: ["#compareBranchesBtn", "#branchDiffOutput"] }); activateFeature("branch-compare");
const corkboardFeature = createCorkboardFeature({$,api,state:uiState,status,notify,captureNavigationContext,isNavigationContextCurrent,requestMove,openScene:(uid)=>selectHierarchyTarget("scene", uid),showEditor:()=>setWritingView("editor")});
const plotGridFeature = createPlotGridFeature({$,api,state:uiState,status,notify,captureNavigationContext,isNavigationContextCurrent,openScene:(uid)=>selectHierarchyTarget("scene", uid),showEditor:()=>setWritingView("editor")});
// Phase 8.4: contradiction receipts + Pinned Reference. `receipts` is
// declared before entities (onPinEntity late-binds), so details.js — created
// earlier — receives the decorate hook through this same late binding.
const receipts = createReceiptFeature({$,api,state:uiState,editor,mentions,selectSceneFromBoard:(uid)=>selectHierarchyTarget("scene", uid),openDraft:(uid)=>editor.openDraft(uid),captureNavigationContext,isNavigationContextCurrent});
featureRegistry.register("receipts", receipts, ["mentions", "editor"], { kind: "optional", description: "Receipt/editorial slices and entity pin card", requiredElements: ["#receiptSliceAudit", "#entityPinCard"] }); activateFeature("receipts");
// Phase 8.5: Global Find & Replace (Checks) + Branch/Knowledge graphs.
// `branchGraphFeature` is referenced by the Navigator deps above through a
// late-bound arrow, so creation order here is safe.
const findReplaceFeature = createFindReplaceFeature({$,api,state:uiState,esc,status,editor,loadDrafts,captureNavigationContext,isNavigationContextCurrent,askConfirm,selectHierarchyTarget,selectDocument,selectSceneFromBoard:(uid)=>selectHierarchyTarget("scene", uid)});
featureRegistry.register("find-replace", findReplaceFeature, ["editor"], { kind: "optional", description: "Find and replace panel", requiredElements: ["#findReplaceFind", "#findReplaceReplace"] }); activateFeature("find-replace");
const selectionMenuFeature = createSelectionMenuFeature({
  $, api, state: uiState, status, notify, editor, highlights, rewriteFeature,
  sceneSplitMergeFeature, loreFeature, details, workspace,
  loadQuickIdeas: () => navigatorFeature?.loadQuickIdeas?.(),
});
featureRegistry.register("selection-menu", selectionMenuFeature, ["editor"]);
activateFeature("selection-menu");
const projectFindReplaceBtn = $("projectMenuFindReplace");
if (projectFindReplaceBtn) {
  projectFindReplaceBtn.addEventListener("click", () => {
    const menu = $("projectMenu");
    if (menu) menu.open = false;
    workspace.setInspectorTab("checks");
    const field = $("findReplaceFind");
    if (field) field.focus();
  });
}
async function downloadVerifiedProjectBackup() {
  const buttons = [$("projectMenuBackup"), $("downloadBackup")].filter(Boolean);
  const statusEl = $("backupStatus");
  if (buttons.some(button => button.disabled)) return;
  buttons.forEach(button => { button.disabled = true; });
  if (statusEl) statusEl.textContent = window.NF_I18N?.t("app.backup.creating") || "Creating and verifying backup…";
  try {
    const response = await fetch("/api/backup/download", { method: "GET", credentials: "same-origin", cache: "no-store" });
    if (!response.ok) {
      let message = "Backup failed (HTTP " + response.status + ")";
      try { const body = await response.json(); message = body?.error?.message || body?.error || message; } catch {}
      throw new Error(String(message));
    }
    const blob = await response.blob();
    if (!blob.size) throw new Error("The backup response was empty.");
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename\*?=(?:UTF-8''|")?([^";]+)/i);
    const filename = match ? decodeURIComponent(match[1].replace(/"/g, "").trim()) : "novelforge-backup-" + new Date().toISOString().replace(/[:.]/g, "-") + ".db";
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = filename; link.style.display = "none";
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    if (statusEl) statusEl.textContent = (window.NF_I18N?.t("app.backup.downloaded") || "Verified backup downloaded") + ": " + filename;
    notify((window.NF_I18N?.t("app.backup.downloaded") || "Verified backup downloaded") + ": " + filename);
  } catch (error) {
    if (statusEl) statusEl.textContent = error.message;
    notify(error.message, true);
  } finally {
    buttons.forEach(button => { button.disabled = false; });
  }
}
$("projectMenuBackup")?.addEventListener("click", () => {
  const menu = $("projectMenu"); if (menu) menu.open = false;
  void downloadVerifiedProjectBackup();
});
$("downloadBackup")?.addEventListener("click", () => void downloadVerifiedProjectBackup());
const branchGraphFeature = createBranchGraphFeature({$,api,state:uiState,status,notify,captureNavigationContext,isNavigationContextCurrent,selectBranch:(uid)=>selectBranch(uid),showEntity:(entity,x,y)=>entities.show(entity,x,y)});
const helpFeature = createHelpFeature({$});
const sceneHudFeature = createSceneHudFeature({
  $, api, state: uiState, status, esc, editor,
  getMentionItems: () => mentions?.getItems?.() || [],
  captureNavigationContext, isNavigationContextCurrent,
});
featureRegistry.register("scene-hud", sceneHudFeature, ["editor"], { kind: "optional", description: "Scene HUD, Candidate swipe picker and read-only split pane", requiredElements: ["#sceneHud", "#swipePrev", "#swipeNext", "#editorSplitToggle", "#editorSplitClose", "#editorSplitSelect"] }); activateFeature("scene-hud");
const sceneBlueprintFeature = createSceneBlueprintFeature({
  $, api, state: uiState, status, saveWriting,
  captureNavigationContext, isNavigationContextCurrent, withLock,
});
featureRegistry.register("scene-blueprint", sceneBlueprintFeature, ["editor"], { kind: "optional", description: "Scene blueprint templates and checklist", requiredElements: ["#sceneBlueprintPanel"] }); activateFeature("scene-blueprint");
const writerBlockFeature = createWriterBlockFeature({
  $, state: uiState, i18n, status, copyTextSafe,
  captureNavigationContext, isNavigationContextCurrent,
});
featureRegistry.register("writer-block-helper", writerBlockFeature, [], {
  kind: "optional", description: "Deterministic author-controlled writing prompts; no model or Canon writes",
  requiredElements: ["#writerBlockPanel", "#writerBlockObstacle", "#writerBlockProblem", "#writerBlockGoal",
    "#writerBlockConstraints", "#writerBlockStakes", "#writerBlockGenerate", "#writerBlockCopy",
    "#writerBlockReset", "#writerBlockOutput", "#writerBlockStatus"],
});
activateFeature("writer-block-helper");
const regexPostFeature = createRegexPostFeature({ $, status });
featureRegistry.register("regex-post", regexPostFeature, [], { kind: "optional", description: "Regex post-processing rules", requiredElements: ["#regexPostRules", "#regexPostAdd"] }); activateFeature("regex-post");
// Phase 4: Relationship Matrix, Tension Curve, Semantic Search (read-only).
const relationshipMatrixFeature = createRelationshipMatrixFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("relationship-matrix", relationshipMatrixFeature, [], { kind: "optional", description: "Relationship matrix panel", requiredElements: ["#relationshipMatrixPanel", "#refreshRelationshipMatrix"] }); activateFeature("relationship-matrix");
const tensionCurveFeature = createTensionCurveFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("tension-curve", tensionCurveFeature, [], { kind: "optional", description: "Tension curve panel", requiredElements: ["#tensionCurvePanel", "#refreshTensionCurve"] }); activateFeature("tension-curve");
const semanticSearchFeature = createSemanticSearchFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("semantic-search", semanticSearchFeature, [], { kind: "optional", description: "Semantic search panel", requiredElements: ["#semanticSearchPanel", "#semanticSearchRun"] }); activateFeature("semantic-search");
const retrievalFeature = createRetrievalFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("retrieval-preview", retrievalFeature, [], { kind: "optional", description: "Retrieval preview panel", requiredElements: ["#retrievalRun", "#retrievalResults"] }); activateFeature("retrieval-preview");
// Phase 5: pre-export readiness checklist (read-only).
const exportReadinessFeature = createExportReadinessFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("export-readiness", exportReadinessFeature, [], { kind: "optional", description: "Export readiness checklist panel", requiredElements: ["#exportReadinessPanel", "#exportReadinessRun"] }); activateFeature("export-readiness");
// Phase 5: chronology jump warning (read-only).
const chronologyFeature = createChronologyFeature({ $, api, state: uiState, status, esc });
featureRegistry.register("chronology", chronologyFeature, [], { kind: "optional", description: "Chronology check panel", requiredElements: ["#chronologyPanel", "#chronologyRun"] }); activateFeature("chronology");
featureRegistry.register("branch-graph", branchGraphFeature, [], { kind: "optional", description: "Branch and knowledge graph canvases", requiredElements: ["#branchGraphCanvas", "#knowledgeGraph"] }); activateFeature("branch-graph");
// Built-in help («?» in the header): static copy from the help.*
// dictionary keys, rendered on first open; no backend involved.
featureRegistry.register("help", helpFeature, [], { kind: "optional", description: "Built-in localized help dialog", requiredElements: ["#helpBtn", "#helpDialog"] }); activateFeature("help");
featureRegistry.register("canon", canon, ["editor"], { required: true, kind: "core", description: "Canon proposal and acceptance workflow", requiredElements: ["#extractCanon", "#refreshCanon"] }); activateFeature("canon");
featureRegistry.register("status-board", statusboard, [], { required: true, kind: "core", description: "Provider status and runtime health indicators", requiredElements: ["#connection", "#diagnosticsOutput", "#workspaceStatus", "#runtimeProfileStatus"] }); activateFeature("status-board");
featureRegistry.register("workspace", workspace, [], { required: true, kind: "core", description: "Three-pane authoring workspace and navigation state", requiredElements: ["#workspace", "#navResize", "#inspectorResize", "[data-inspector-tab]", "[data-nav-tab]"] }); activateFeature("workspace");
featureRegistry.register("corkboard", corkboardFeature, [], { kind: "optional", description: "Corkboard writing view", requiredElements: ["#corkboardBoard", "#refreshCorkboard"] }); activateFeature("corkboard");
featureRegistry.register("plot-grid", plotGridFeature, [], { kind: "optional", description: "Plot grid writing view", requiredElements: ["#plotGridMatrix", "#refreshPlotGrid"] }); activateFeature("plot-grid");
featureRegistry.register("palette", palette, ["editor"], { requiredElements: ["#commandSearch", "#commandResults", "#commandPalette"] }); activateFeature("palette");
featureRegistry.register("continuity", continuity, [], { required: true, kind: "core", description: "Continuity definitions and review state", requiredElements: ["#loadLocationTimeline", "#locationTimelineOutput", "#loadEventLinks", "#eventLinksOutput", "#runImpactAnalysis", "#impactOutput", "#locationTimelineCharacter", "#locationTimelineBook", "#eventLinkFilter"] }); activateFeature("continuity");
featureRegistry.register("details", details, ["continuity"], { required: true, kind: "core", description: "Scene and chapter details", requiredElements: ["#loadDetails", "#saveMetadata", "#metaTitle", "#metaPov", "#metaLocation", "#metaTime", "#continuityEditor", "#applyContinuityJson", "#continuityJson", "#saveContinuity", "#saveOutline", "#outline", "#saveTargetCount", "#metaTargetWords", "#metaTargetChars", "#addNote", "#noteType", "#noteContent", "#addBeat", "#beatType", "#beatContent", "#runEditorialReview", "#editorialOutput", "#runAudit", "#auditOutput", "#previewContext", "#contextMode", "#contextBudget", "#contextOutput"] }); activateFeature("details");
featureRegistry.register("export", exportFeature, [], { kind: "optional", description: "Manuscript export controls", requiredElements: ["#exportDownload", "#exportPreview"] }); activateFeature("export");
featureRegistry.register("import", importFeature, [], { kind: "optional", description: "Manuscript import controls", requiredElements: ["#importConfirm", "#importPreview"] }); activateFeature("import");
featureRegistry.register("world-info", worldInfoFeature, [], { kind: "integration", description: "World Info interoperability", requiredElements: ["#worldInfoFile", "#worldInfoExport"] }); activateFeature("world-info");
featureRegistry.register("presets", presetsFeature, [], { kind: "optional", description: "Preset catalog and generation preset controls", requiredElements: ["#generatePreset", "#presetName"] }); activateFeature("presets");
featureRegistry.register("settings", settingsFeature, [], { required: true, kind: "core", description: "Application and module settings", requiredElements: ["#settingsDialog"] }); activateFeature("settings");
document.addEventListener("keydown", e => { if (e.isComposing || e.keyCode === 229) return; handleWorkspaceShortcut(e, {
  openCommandPalette: () => palette.openCommandPalette(),
  closeCommandPalette: () => palette.closeCommandPalette(),
  isCommandPaletteOpen: () => $("commandPalette") && !$("commandPalette").hidden,
  exitZen: () => {
    const w = $("workspace");
    if (!w?.classList.contains("zen-mode")) return;
    w.classList.remove("zen-mode");
    syncPaneToggleButtons();
    workspace.saveUIPrefs();
    $("zenToggle")?.focus?.();
  },
  saveCandidate: () => editor.saveRevision(),
  generateCandidate: () => $("generate")?.click(),
  // Alt+↑/↓ neighbour-scene step: consumed when a neighbour exists (sync
  // lookup); the switch itself is fire-and-forget through
  // selectHierarchyTarget, which owns the unsaved-buffer confirm. At the
  // chapter boundary the keypress is consumed too and announced in the status
  // bar (first/last scene) instead of scrolling silently — never a wrap-around.
  selectSiblingScene: (delta) => {
    if (findSiblingSceneUid(delta)) {
      void selectSiblingScene(delta);
      return true;
    }
    const boundary = siblingSceneBoundary(delta);
    if (!boundary) return false;
    notify(window.NF_I18N?.t(boundary === "first" ? "shortcuts.rows.firstScene" : "shortcuts.rows.lastScene")
      || (boundary === "first" ? "First scene in chapter" : "Last scene in chapter"));
    return true;
  },
});});
let languageRefreshSequence = 0;
async function setLang(lang) {
  const languageSequence = ++languageRefreshSequence;
  if (!(await i18n.setLang(lang))) {
    $("langSelect").value = i18n.getLang();
    return;
  }
  i18n.refresh();
  document.documentElement.lang = i18n.getLang();
  applyGenerateCompact(generateCompactEnabled);
  continuityDefinitions = continuity.buildContinuityDefinitions();
  if (uiState.details) {
    // Re-render from the live form so unsaved rows survive a language switch.
    continuity.renderContinuityForm(continuity.collectContinuityForm());
  }
  updateEditorWordCount();
  editor.refreshCompareHint();
  renderTarget();
  loadBranches(); // dynamic #branches label/placeholder must follow the new language
  statusboard.health();
  if (uiState.branch) {
    // Localized dynamic chrome (tree, documents, details labels) refreshes now;
    // notes/beats are re-read from server state by loadDetails.
    loadHierarchy();
    loadDocuments();
    loreFeature?.render();
    if (uiState.targetType === "chapter" || uiState.targetType === "scene") {
      // loadDetails() rewrites the form from server state — preserve unsaved
      // metadata/outline text across the language switch.
      // 1. В setLang(): не перезатирать поля, если пользователь начал их править после запуска loadDetails()
      const formIds = [
        "metaTitle", "metaPov", "metaLocation", "metaTime",
        "metaTargetWords", "metaTargetChars", "outline",
        // These are entry buffers, not persisted Notes/Beats. loadDetails()
        // rebuilds the lists but must not erase text the author is composing.
        "noteType", "noteContent", "beatType", "beatContent",
      ];
      const savedForm = Object.fromEntries(formIds.map(id => [id, $(id)?.value ?? ""]));
      const touchedIds = new Set();
      const pendingListeners = [];
      for (const id of formIds) {
        const el = $(id);
        if (el) {
          const handler = () => touchedIds.add(id);
          el.addEventListener("input", handler);
          pendingListeners.push({ el, handler });
        }
      }
      const langContext = captureNavigationContext(uiState);
      loadDetails().finally(() => {
        for (const { el, handler } of pendingListeners) {
          el.removeEventListener("input", handler);
        }
        if (languageSequence !== languageRefreshSequence || !isNavigationContextCurrent(uiState, langContext)) return;
        for (const [id, v] of Object.entries(savedForm)) {
          if ($(id) && !touchedIds.has(id)) $(id).value = v;
        }
      });
    }
    loadDrafts();
    canon.loadCanonProposals();
    loadAgentReports();
    if (uiState.targetType === "chapter" || uiState.targetType === "scene") {
      details.loadTimeline();
      details.loadChapterBoard();
    }
    if (uiState.writingView === "corkboard") corkboardFeature.loadCorkboard();
    if (uiState.writingView === "plotgrid") plotGridFeature.loadPlotGrid();
    if (uiState.writingView === "branchgraph") branchGraphFeature.loadBranchGraph();
  }
  // AutumnNote has no live setLang: recreate a clean editor in the new UI language.
  // A dirty editor is left untouched so unsaved text is never lost on a language switch.
  // A manual #cfgEditorLang choice (cfg.langManual) is the user's own setting and
  // is never overwritten by the UI language — sync only while it is not set.
  const savedStyleCfg = (() => { try { return JSON.parse(localStorage.getItem("nf_editor_style") || "{}"); } catch { return {}; } })();
  if (editorInstance && !savedStyleCfg.langManual) {
    const uiLang = toolbarLangFor(i18n.getLang());
    if (uiState.editorDirty) {
      // Deferred like the manual #cfgEditorLang path in editor.js: tell the user
      // the toolbar language follows once the unsaved text is saved/discarded —
      // but only when the UI language would actually change the toolbar lang,
      // so switching between two UI locales that normalize to the same toolbar
      // language stays silent. nf_editor_style.lang is deliberately NOT updated
      // here: the live editor still uses the old language, and a reload must
      // restore exactly that.
      if (toolbarLangFor(savedStyleCfg.lang || uiLang) !== uiLang) {
        notify(window.NF_I18N?.t("editor.sheetStyle.langDeferred") || "Editor language applies after the unsaved changes are saved or discarded.");
      }
    } else {
      const content = getEditorContent();
      const mount = $("editor"); // initEditor() mounts AutumnNote on #editor itself.
      try { editorInstance.destroy?.(); } catch { /* recreate fallback below */ }
      editorInstance = null;
      if (mount) mount.innerHTML = "";
      // Keep the sheet-style popover select + stored cfg in sync with the UI
      // language (toolbarLangFor only ever returns an offered code, so the
      // select can never be blanked by an unknown value).
      const styleLang = $("cfgEditorLang");
      if (styleLang) styleLang.value = uiLang;
      try {
        const cfg = JSON.parse(localStorage.getItem("nf_editor_style") || "{}");
        cfg.lang = uiLang;
        localStorage.setItem("nf_editor_style", JSON.stringify(cfg));
      } catch { /* style sync is best-effort */ }
      initEditor();
      editorStyleApply?.();
      setEditorContent(content);
    }
  }
  workspace.saveUIPrefs();
}

async function selectBranch(uid, opts = {}) {
  if (uid !== uiState.branch && uiState.editorDirty && !opts.assumeDirtyConfirmed) {
    const confirmed = await askConfirm({
      title: window.NF_I18N?.t("editor.unsavedChangesTitle"),
      message: window.NF_I18N?.t("editor.unsavedChangesWarning") || "You have unsaved changes. Discard them?",
      confirmText: window.NF_I18N?.t("editor.discardChanges"),
    });
    if (!confirmed) {
      const sel = $("branchSelector");
      if (sel) sel.value = uiState.branch || "";
      return;
    }
  }
  if (uid !== uiState.branch || uiState.targetUid !== null || uiState.activeRequestUid || uiState.activeRoleRequestUid || uiState.activePipelineRequestUid) {
    const navigationEpoch = advanceNavigationContext(uiState);
    await cancelActiveRoleForNavigation();
    if (uiState.navigationEpoch !== navigationEpoch) return;
  }
  sceneHudFeature?.setSplitOpen?.(false);
  uiState.branch = uid;
  uiState.documentUid = null;
  uiState.targetType = "freeform";
  uiState.targetUid = null;
  if (!opts.deferPrefsSave) workspace.saveUIPrefs();
  editor.resetForBranch();
  uiState.currentAgentRequestUid = null;
  clearTargetDetails();
  setEditorContent("");
  updateEditorWordCount();
  $("drafts").innerHTML = '<div class="empty">' + esc(window.NF_I18N?.t("inspector.candidates.empty") || "Select a document to view its Candidates.") + "</div>";
  $("draftCount").textContent = window.NF_I18N ? window.NF_I18N.t("inspector.candidates.count", { count: 0 }) : "0 versions";
  $("agentSourceDraft").innerHTML = '<option value="">' + esc(window.NF_I18N?.t("inspector.agents.roles.run.selectSource") || "Select source Candidate...") + "</option>";
  $("revision").innerHTML = '<option value="">' + esc(window.NF_I18N?.t("editor.generate.newGeneration") || "New generation (no revision source)") + "</option>";
  $("compareA").innerHTML = "";
  $("compareB").innerHTML = "";
  $("diffOutput").innerHTML = '<div class="empty">' + esc(window.NF_I18N?.t("app.writingViews.diff.empty") || "Choose two Candidates to compare.") + "</div>";
  $("agentRoleOutput").innerHTML = '<div class="empty">' + esc(window.NF_I18N?.t("inspector.agents.roles.run.empty") || "Select a branch and target, then run a role.") + "</div>";
  $("saveAgentReport").hidden = true;
  renderTarget();
  await loadBranches();
  // Keep the selector synchronized with the branch just committed to app
  // state, even if a concurrent branch-list refresh completed during restore.
  const branchSelector = $("branchSelector");
  if (branchSelector && [...branchSelector.options].some(option => option.value === uid)) {
    branchSelector.value = uid;
  }
  await loadHierarchy();
  // The mention index is an optional editor enhancement. Do not serialize the
  // core branch lists behind it: a slow or unavailable continuity endpoint
  // must not prevent Documents and Quick Idea Inbox from loading.
  void mentions.loadContinuityIndex();
  // Lore is an optional view over the mention index. A rendering failure in
  // that secondary panel must never abort the core branch navigation path.
  try { loreFeature?.render(); }
  catch (e) { console.warn("[lore] background render failed during branch navigation:", e?.message || e); }
  await loadDocuments();
  await canon.loadCanonProposals();
  await loadAgentReports();
  if (uiState.writingView === "corkboard") corkboardFeature.loadCorkboard();
  if (uiState.writingView === "plotgrid") plotGridFeature.loadPlotGrid();
  if (uiState.writingView === "branchgraph") branchGraphFeature.loadBranchGraph();
  plannerVectorsClear();
}

function uiText(key, fallback, vars) {
  const value = window.NF_I18N?.t(key, vars);
  return typeof value === "string" && value && value !== key ? value : fallback;
}

// Quick target creation: a save action with no branch/target must never fail
// with "select a branch first". Pick the first existing branch (or create
// `main`), ensure project -> book -> chapter, open that chapter, and hand the
// typed text back to the editor so saving can proceed exactly as usual.
async function ensureQuickChapterTarget(content) {
  const text = typeof content === "string" ? content : getEditorContent();
  if (!uiState.branch) {
    let branches = [];
    try {
      const listed = await api("/api/branches");
      branches = Array.isArray(listed?.branches) ? listed.branches : [];
    } catch { branches = []; }
    let branchUid = (branches.find(item => item && item.branch_uid) || {}).branch_uid || "";
    if (!branchUid) {
      branchUid = "main";
      await api("/api/branches", { branch_uid: branchUid, story_uid: branchUid, chat_uid: "standalone" });
      await loadBranches();
    }
    await selectBranch(branchUid, { assumeDirtyConfirmed: true });
  }
  if (uiState.targetUid) {
    return { branch: uiState.branch, targetType: uiState.targetType, targetUid: uiState.targetUid, content: text, created: false };
  }
  await loadHierarchy();
  let h = uiState.hierarchyCache || {};
  let project = h.project || null;
  if (!project) {
    const createdProject = await api("/api/hierarchy", {
      branch_uid: uiState.branch,
      object_type: "project",
      parent_uid: null,
      title: uiText("navigator.defaultProjectTitle", "My Novel"),
    });
    project = createdProject?.object || null;
    await loadHierarchy();
    h = uiState.hierarchyCache || {};
    project = h.project || project;
  }
  if (!project) throw new Error(uiText("navigator.noProjectYet", "No Project yet."));
  const books = Array.isArray(h.books) ? h.books : [];
  let book = books[0] || null;
  if (!book) {
    const createdBook = await api("/api/hierarchy", {
      branch_uid: uiState.branch,
      object_type: "book",
      parent_uid: project.project_uid,
      title: uiText("navigator.defaultBookTitle", "Book 1"),
    });
    await loadHierarchy();
    h = uiState.hierarchyCache || {};
    const refreshedBooks = Array.isArray(h.books) ? h.books : [];
    book = refreshedBooks.find(item => item.book_uid === createdBook?.object?.book_uid) || refreshedBooks[0] || createdBook?.object || null;
  }
  if (!book) throw new Error(uiText("navigator.noProjectYet", "No Project yet."));
  const chapters = Array.isArray(h.chapters) ? h.chapters : [];
  const nextNumber = chapters.filter(item => item.book_uid === book.book_uid).length + 1;
  const chapterTitle = uiText("navigator.defaultChapterTitle", "Chapter " + nextNumber, { number: nextNumber });
  const createdChapter = await api("/api/hierarchy", {
    branch_uid: uiState.branch,
    object_type: "chapter",
    parent_uid: book.book_uid,
    title: chapterTitle,
  });
  const chapterUid = createdChapter?.object?.chapter_uid || "";
  if (!chapterUid) throw new Error(uiText("navigator.noTargetSelected", "No target selected"));
  await loadHierarchy();
  // Preserve the typed text through the navigation reset and restore it
  // immediately after; skip the discard prompt for this deliberate flow.
  uiState.editorDirty = false;
  await selectHierarchyTarget("chapter", chapterUid);
  setEditorContent(text);
  updateEditorWordCount();
  return { branch: uiState.branch, targetType: uiState.targetType, targetUid: uiState.targetUid, content: text, created: true, chapterUid };
}

async function createAndOpenNextChapter() {
  const chapterLabel = uiText("navigator.chapterLabel", "Chapter");
  let discardConfirmed = false;
  if (uiState.editorDirty) {
    const ok = await askConfirm({
      title: window.NF_I18N?.t("editor.unsavedChangesTitle"),
      message: window.NF_I18N?.t("editor.unsavedChangesWarning") || "You have unsaved changes. Discard them?",
      confirmText: window.NF_I18N?.t("editor.discardChanges"),
    });
    if (!ok) return false;
    discardConfirmed = true;
  }
  const prepareNavigation = () => {
    if (discardConfirmed) discardBufferForTarget();
    uiState.editorDirty = false;
  };
  const notifyChapterCreated = () => {
    const createdText = window.NF_I18N?.t("navigator.nodeCreated", { type: chapterLabel });
    notify(createdText && createdText !== "navigator.nodeCreated" ? createdText : chapterLabel + " created");
  };
  if (!uiState.branch) {
    prepareNavigation();
    const result = await ensureQuickChapterTarget("");
    if (result?.created) notifyChapterCreated();
    return true;
  }
  await loadHierarchy();
  const h = uiState.hierarchyCache || {};
  const books = Array.isArray(h.books) ? h.books : [];
  if (!h.project || !books.length) {
    prepareNavigation();
    uiState.targetUid = null;
    uiState.targetType = "freeform";
    uiState.documentUid = null;
    const result = await ensureQuickChapterTarget("");
    if (result?.created) notifyChapterCreated();
    return true;
  }
  const chapters = Array.isArray(h.chapters) ? h.chapters : [];
  const scenes = Array.isArray(h.scenes) ? h.scenes : [];
  let activeBook = books[0];
  if (uiState.targetType === "book") {
    activeBook = books.find(book => book.book_uid === uiState.targetUid) || activeBook;
  } else if (uiState.targetType === "chapter") {
    const chapter = chapters.find(item => item.chapter_uid === uiState.targetUid);
    if (chapter) activeBook = books.find(book => book.book_uid === chapter.book_uid) || activeBook;
  } else if (uiState.targetType === "scene") {
    const scene = scenes.find(item => item.scene_uid === uiState.targetUid);
    const chapter = scene && chapters.find(item => item.chapter_uid === scene.chapter_uid);
    if (chapter) activeBook = books.find(book => book.book_uid === chapter.book_uid) || activeBook;
  }
  if (!activeBook?.book_uid) {
    prepareNavigation();
    const result = await ensureQuickChapterTarget("");
    if (result?.created) notifyChapterCreated();
    return true;
  }
  const nextNumber = chapters.filter(item => item.book_uid === activeBook.book_uid).length + 1;
  const defaultTitle = uiText("navigator.defaultChapterTitle", "Chapter " + nextNumber, { number: nextNumber });
  const title = await askText({
    title: uiText("navigator.addNode", "Add node"),
    message: uiText("navigator.nameFor", "Name for") + " " + chapterLabel + ":",
    label: uiText("navigator.nodeName", "Name"),
    initial: defaultTitle,
  });
  if (title == null) return false;
  const trimmedTitle = String(title).trim();
  if (!trimmedTitle) return false;
  const created = await api("/api/hierarchy", {
    branch_uid: uiState.branch,
    object_type: "chapter",
    parent_uid: activeBook.book_uid,
    title: trimmedTitle,
  });
  const chapterUid = created?.object?.chapter_uid || "";
  if (!chapterUid) throw new Error(uiText("navigator.noTargetSelected", "No target selected"));
  prepareNavigation();
  await loadHierarchy();
  await selectHierarchyTarget("chapter", chapterUid);
  notifyChapterCreated();
  return true;
}

const platform = window.navigator.platform || "";
const uaPlatform = (/** @type {any} */ (window.navigator).userAgentData?.platform) || "";
const isMac = /Mac|iPhone|iPad|iPod/.test(platform) || /mac/i.test(uaPlatform);
if (isMac) {
  const kbd = $("openSearchPalette")?.querySelector("kbd");
  if (kbd) kbd.textContent = "⌘K";
}
function setWritingView(name) {
  if (!["editor", "diff", "timeline", "corkboard", "plotgrid", "branchgraph"].includes(name)) return;
  workspace.setWritingView(name);
  if (name === "timeline") details.loadChapterBoard();
  if (name === "corkboard") corkboardFeature.loadCorkboard();
  if (name === "plotgrid") plotGridFeature.loadPlotGrid();
  if (name === "branchgraph") branchGraphFeature.loadBranchGraph();
  if (name === "diff") try { $("compare").click(); } catch (e) { }
}
const viewEditor = $("viewEditor"); if (viewEditor) viewEditor.onclick = () => setWritingView("editor");
const viewDiff = $("viewDiff"); if (viewDiff) viewDiff.onclick = () => setWritingView("diff");
const viewTimeline = $("viewTimeline"); if (viewTimeline) viewTimeline.onclick = () => setWritingView("timeline");
const viewCorkboard = $("viewCorkboard"); if (viewCorkboard) viewCorkboard.onclick = () => setWritingView("corkboard");
const viewPlotGrid = $("viewPlotGrid"); if (viewPlotGrid) viewPlotGrid.onclick = () => setWritingView("plotgrid");
const viewBranchGraph = $("viewBranchGraph"); if (viewBranchGraph) viewBranchGraph.onclick = () => setWritingView("branchgraph");

const refreshBtn = $("refresh"); if (refreshBtn) refreshBtn.onclick = async () => {
  try {
    await loadBranches();
    if (uiState.branch) {
      await loadHierarchy();
      await loadDocuments();
      if (uiState.targetType === "chapter" || uiState.targetType === "scene") await details.loadDetails();
    }
    await statusboard.health();
  } catch (e) { notify(e.message, true); }
};
const refreshDocs = $("refreshDocs"); if (refreshDocs) refreshDocs.onclick = () => loadDocuments().catch(e => notify(e.message, true));
const refreshHierarchy = $("refreshHierarchy"); if (refreshHierarchy) refreshHierarchy.onclick = () => loadHierarchy().catch(e => notify(e.message, true));
const createBranchBtn = $("createBranch"); if (createBranchBtn) createBranchBtn.onclick = () => withLock("createBranch", async () => {
  try {
    const body = { branch_uid: $("newBranch").value.trim(), story_uid: $("newStory").value.trim(), chat_uid: $("newChat").value.trim() || "standalone" };
    await api("/api/branches", body);
    await selectBranch(body.branch_uid);
    notify(window.NF_I18N?.t("forms.branchCreated") || "Branch created");
  } catch (e) { notify(e.message, true); }
});
const quickNextChapterBtn = $("quickNextChapter"); if (quickNextChapterBtn) quickNextChapterBtn.onclick = () => withLock("quickNextChapter", async () => {
  try { await createAndOpenNextChapter(); } catch (e) { notify(e.message, true); }
});
const createDocumentBtn = $("createDocument"); if (createDocumentBtn) createDocumentBtn.onclick = () => withLock("createDocument", async () => {
  try {
    if (!uiState.branch) throw new Error(window.NF_I18N?.t("forms.selectOrCreateBranch") || "Select or create a branch first");
    const d = await api("/api/documents", { branch_uid: uiState.branch, title: $("newDocument").value.trim() || window.NF_I18N?.t("app.untitledManuscript") || "Untitled manuscript" });
    $("newDocument").value = "";
    await selectDocument(d.document.document_uid);
    notify(window.NF_I18N?.t("forms.documentCreated"));
  } catch (e) { notify(e.message, true); }
});
function projectOutputLangDefault(){
  const parsed = getProjectMetadata(uiState);
  return String(parsed.output_lang||"").trim()||null;
}
function projectAuthorVoiceSample(){
  const parsed = getProjectMetadata(uiState);
  return String(parsed.author_voice_sample||"").trim();
}
function authorVoiceSampleCounter(){
  const el=$("authorVoiceSample"); if(!el) return;
  const limit=$("authorVoiceSampleLimit");
  if(limit) limit.textContent=(el.value.length||0)+" / "+AUTHOR_VOICE_SAMPLE_MAX+" symbols";
}
function refreshAuthorVoiceSample(){
  const el=$("authorVoiceSample"); if(!el) return;
  el.value=projectAuthorVoiceSample();
  authorVoiceSampleCounter();
}
let authorVoiceSampleSaveInFlight = false;
async function saveAuthorVoiceSample(){
  if(authorVoiceSampleSaveInFlight) return;
  const branchSnapshot=uiState.branch;
  if(!branchSnapshot){ notify(window.NF_I18N?.t("forms.selectBranch")||"Select a branch first",true); return; }
  const field=$("authorVoiceSample");
  if(!field) return;
  const value=field.value.trim();
  if(value.length>AUTHOR_VOICE_SAMPLE_MAX){ notify(window.NF_I18N?.t("editor.generate.authorVoiceTooLong")||"Voice sample is too long",true); return; }
  // Empty string is an intentional clear operation supported by project metadata.
  const fields={author_voice_sample:value};
  authorVoiceSampleSaveInFlight=true;
  const saveButton=$("saveAuthorVoiceSample");
  if(saveButton) saveButton.disabled=true;
  try{
    const d=await api("/api/state/version?branch_uid="+encodeURIComponent(branchSnapshot));
    if(uiState.branch!==branchSnapshot) return;
    await api("/api/project/metadata",{branch_uid:branchSnapshot,expected_version:d.state_version,fields,reason:"author voice sample updated"});
    if(uiState.branch===branchSnapshot && uiState.hierarchyCache?.project){
      const project=uiState.hierarchyCache.project;
      let metadata={};
      try{ metadata=typeof project.metadata==="string"?JSON.parse(project.metadata||"{}"):({...project.metadata}); }catch{ metadata={}; }
      if(value) metadata.author_voice_sample=value; else delete metadata.author_voice_sample;
      project.metadata=typeof project.metadata==="string"?JSON.stringify(metadata):metadata;
    }
    const st=$("authorVoiceSampleStatus");
    if(st){st.textContent=window.NF_I18N?.t("forms.saved")||"Saved";setTimeout(()=>{st.textContent="";},1500);}
  }catch(e){ notify(e.message,true); }
  finally{ authorVoiceSampleSaveInFlight=false; if(saveButton) saveButton.disabled=false; }
}
const NARRATIVE_STYLE_STORAGE_KEY = "nf_narrative_style_controls_v1";
let _narrativeStyleSource = "none"; // device | project | scene | chapter | branch | none
function _narrativeStyleText(key, fallback){
  return window.NF_I18N?.t(key) || fallback;
}
function _setNarrativeStyleSource(source){
  _narrativeStyleSource = source || "none";
  const el = $("narrativeStyleSource");
  if(!el) return;
  const map = {
    device: ["editor.generate.narrativeSourceDevice", "Source: this device (local override)"],
    project: ["editor.generate.narrativeSourceProject", "Source: project default"],
    scene: ["editor.generate.narrativeSourceScene", "Source: scene"],
    chapter: ["editor.generate.narrativeSourceChapter", "Source: chapter"],
    branch: ["editor.generate.narrativeSourceBranch", "Source: branch"],
    none: ["editor.generate.narrativeSourceNone", "No style override"],
  };
  const m = map[_narrativeStyleSource] || map.none;
  let text = _narrativeStyleText(m[0], m[1]);
  if(_narrativeStyleSource === "device"){
    try {
      const inherited = _resolveNarrativeStyleInherited();
      if(inherited && inherited.value && inherited.source && inherited.source !== "none"){
        text += " — " + _narrativeStyleText("editor.generate.narrativeSourceShadows", "shadows inherited scope");
      }
    } catch {}
  }
  el.textContent = text;
}
function _applyNarrativeStyleSettings(value){
  const v = (value && typeof value === "object" && !Array.isArray(value)) ? value : {};
  const set=(id,val)=>{const node=$(id); if(node) node.value = (typeof val==="string"?val:"");};
  set("narrativeStyle", v.style_id); set("narrativeGenre", v.genre_id);
  set("narrativeTone", v.tone_id); set("narrativeCustom", v.custom_instruction);
  const enNode=$("narrativeEnabled"); if(enNode) enNode.checked = !!v.enabled;
  const intensity = (Number.isInteger(v.intensity) && v.intensity>=0 && v.intensity<=100) ? v.intensity : 50;
  const intEl = $("narrativeIntensity"); if(intEl) intEl.value = String(intensity);
  const intOut = $("narrativeIntensityValue"); if(intOut) intOut.textContent = String(intensity);
  const dims = (v.dimensions && typeof v.dimensions === "object" && !Array.isArray(v.dimensions)) ? v.dimensions : {};
  for(const node of document.querySelectorAll("[data-style-dimension]")){
    const dv = dims[node.dataset.styleDimension];
    node.value = String((Number.isInteger(dv) && dv>=0 && dv<=100) ? dv : 50);
  }
  const counter=$("narrativeCustomCount");
  if(counter) counter.textContent = String((($("narrativeCustom")?.value)||"").length) + " / 1200";
}
function _readNarrativeStyleLocal(){
  try {
    const saved=JSON.parse(localStorage.getItem(NARRATIVE_STYLE_STORAGE_KEY)||"null");
    if(!saved||typeof saved!=="object"||Array.isArray(saved)) return null;
    return saved;
  } catch { return null; }
}
function _resolveNarrativeStyleInherited(){
  // Resolution: scene > chapter > branch > project > none
  try {
    const h = uiState?.hierarchyCache || uiState?.hierarchy || {};
    const targetType = uiState?.targetType || null;
    const targetUid = uiState?.targetUid || null;
    if(targetType === "scene" && targetUid){
      const scene = (h.scenes || []).find(s => s && s.scene_uid === targetUid) || null;
      const sceneNs = parseMetadata(scene?.metadata)?.narrative_style;
      if(sceneNs && typeof sceneNs === "object") return {value: sceneNs, source: "scene"};
      const chapterUid = scene?.chapter_uid || null;
      const chapter = chapterUid ? (h.chapters || []).find(c => c && c.chapter_uid === chapterUid) : null;
      const chNs = parseMetadata(chapter?.metadata)?.narrative_style;
      if(chNs && typeof chNs === "object") return {value: chNs, source: "chapter"};
    }
    if(targetType === "chapter" && targetUid){
      const chapter = (h.chapters || []).find(c => c && c.chapter_uid === targetUid) || null;
      const chNs = parseMetadata(chapter?.metadata)?.narrative_style;
      if(chNs && typeof chNs === "object") return {value: chNs, source: "chapter"};
    }
    // branch scope (stored in project metadata map)
    const projectMeta = parseMetadata(h.project?.metadata) || {};
    const branchUid = uiState?.branch || null;
    const byBranch = projectMeta?.narrative_style_by_branch;
    if(branchUid && byBranch && typeof byBranch === "object" && byBranch[branchUid] && typeof byBranch[branchUid] === "object"){
      return {value: byBranch[branchUid], source: "branch"};
    }
    const projNs = projectMeta?.narrative_style;
    if(projNs && typeof projNs === "object") return {value: projNs, source: "project"};
  } catch {}
  return {value: null, source: "none"};
}
function refreshNarrativeStylePanel(){
  const local = _readNarrativeStyleLocal();
  if(local){
    _applyNarrativeStyleSettings(local);
    _setNarrativeStyleSource("device");
    return;
  }
  const inherited = _resolveNarrativeStyleInherited();
  if(inherited.value){
    _applyNarrativeStyleSettings(inherited.value);
    _setNarrativeStyleSource(inherited.source);
    return;
  }
  _applyNarrativeStyleSettings(null);
  _setNarrativeStyleSource("none");
}
window.NF_refreshNarrativeStylePanel = refreshNarrativeStylePanel;
function readNarrativeStyleControls(){
  // Backward-compatible name: now performs scope-aware refresh.
  refreshNarrativeStylePanel();
}
function getNarrativeStyleSettings(){
  const style_id=$("narrativeStyle")?.value||null;
  const genre_id=$("narrativeGenre")?.value||null;
  const tone_id=$("narrativeTone")?.value||null;
  const custom_instruction=$("narrativeCustom")?.value?.trim()||null;
  const intensity=Number($("narrativeIntensity")?.value??50);
  const dimensions={};
  for(const node of document.querySelectorAll("[data-style-dimension]")){
    const value=Number(node.value);
    if(Number.isInteger(value)&&value!==50)dimensions[node.dataset.styleDimension]=value;
  }
  if(!style_id&&!genre_id&&!tone_id&&!custom_instruction&&!Object.keys(dimensions).length)return null;
  return {enabled:$("narrativeEnabled")?.checked??false,style_id,genre_id,tone_id,intensity,dimensions,custom_instruction};
}
function bindNarrativeStyleControls(){
  const host=$("narrativeStyleControls");if(!host)return;
  refreshNarrativeStylePanel();
  const updateCustomCount=()=>{
    const el=$("narrativeCustom");
    const counter=$("narrativeCustomCount");
    if(el&&counter)counter.textContent=String((el.value||"").length)+" / 1200";
  };
  updateCustomCount();
  $("narrativeCustom")?.addEventListener("input", updateCustomCount);
  const save=()=>{
    const value={
      enabled:$("narrativeEnabled")?.checked??false,
      style_id:$("narrativeStyle")?.value||"",
      genre_id:$("narrativeGenre")?.value||"",
      tone_id:$("narrativeTone")?.value||"",
      custom_instruction:$("narrativeCustom")?.value||"",
      intensity:Number($("narrativeIntensity")?.value??50),
      dimensions:Object.fromEntries([...document.querySelectorAll("[data-style-dimension]")]
        .map(node=>[node.dataset.styleDimension,Number(node.value)]))
    };
    try{localStorage.setItem(NARRATIVE_STYLE_STORAGE_KEY,JSON.stringify(value));}catch{}
    _setNarrativeStyleSource("device");
    const statusEl=$("narrativeStyleStatus");if(statusEl)statusEl.textContent=_narrativeStyleText("editor.generate.narrativeSaved", "Saved on this device");
    updateCustomCount();
  };
  host.querySelectorAll("select,input,textarea").forEach(node=>{
    node.addEventListener("change",save);
    if(node.type==="range")node.addEventListener("input",()=>{
      if(node.id==="narrativeIntensity"){
        const el=$("narrativeIntensityValue");
        if(el)el.textContent=node.value;
      }
      save();
    });
  });
  $("resetNarrativeStyle")?.addEventListener("click",()=>{
    // Reset local override and fall back to inherited scope (project/scene/chapter/branch).
    try{localStorage.removeItem(NARRATIVE_STYLE_STORAGE_KEY);}catch{}
    refreshNarrativeStylePanel();
    const statusEl=$("narrativeStyleStatus");if(statusEl)statusEl.textContent=_narrativeStyleText("editor.generate.narrativeReset", "Reset");
  });
  $("saveNarrativeStyleScope")?.addEventListener("click", async ()=>{
    const statusEl=$("narrativeStyleStatus");
    const btn=$("saveNarrativeStyleScope");
    const scope = $("narrativeScopeSelect")?.value || "project";
    const branchUid = uiState?.branch || null;
    const targetType = uiState?.targetType || null;
    const targetUid = uiState?.targetUid || null;
    const payloadSettings = getNarrativeStyleSettings();
    if(!branchUid){ if(statusEl) statusEl.textContent=_narrativeStyleText("editor.generate.narrativeSaveScopeFailed","Could not save to scope"); return; }
    if(scope === "scene" && targetType !== "scene"){ if(statusEl) statusEl.textContent=_narrativeStyleText("editor.generate.narrativeSaveScopeFailed","Could not save to scope"); return; }
    if(scope === "chapter" && !(targetType === "chapter" || targetType === "scene")){ if(statusEl) statusEl.textContent=_narrativeStyleText("editor.generate.narrativeSaveScopeFailed","Could not save to scope"); return; }
    if(btn) btn.disabled=true;
    try{
      const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
      if(scope === "project"){
        await api("/api/project/metadata", {branch_uid:branchUid, expected_version:version, fields:{narrative_style: payloadSettings}});
      } else if(scope === "branch"){
        const meta = getProjectMetadata(uiState);
        const byBranch = (meta.narrative_style_by_branch && typeof meta.narrative_style_by_branch === "object" && !Array.isArray(meta.narrative_style_by_branch)) ? {...meta.narrative_style_by_branch} : {};
        if(payloadSettings === null) delete byBranch[branchUid]; else byBranch[branchUid] = payloadSettings;
        await api("/api/project/metadata", {branch_uid:branchUid, expected_version:version, fields:{narrative_style_by_branch: byBranch}});
      } else if(scope === "scene"){
        await api("/api/writing/save", {branch_uid:branchUid, target_type:"scene", target_uid:targetUid, action:"narrative_style", narrative_style:payloadSettings, expected_version:version});
      } else if(scope === "chapter"){
        let chapterUid = (targetType === "chapter") ? targetUid : null;
        if(targetType === "scene"){
          const h = uiState?.hierarchyCache || uiState?.hierarchy || {};
          const scene = (h.scenes || []).find(s => s && s.scene_uid === targetUid) || null;
          chapterUid = scene?.chapter_uid || null;
        }
        if(!chapterUid) throw new Error("No chapter target");
        await api("/api/writing/save", {branch_uid:branchUid, target_type:"chapter", target_uid:chapterUid, action:"narrative_style", narrative_style:payloadSettings, expected_version:version});
      }
      try{ await loadHierarchy(); } catch {}
      try{localStorage.removeItem(NARRATIVE_STYLE_STORAGE_KEY);}catch{}
      refreshNarrativeStylePanel();
      const scopeLabel = _narrativeStyleText("editor.generate.narrativeScope" + scope.charAt(0).toUpperCase() + scope.slice(1), scope);
      const msg = _narrativeStyleText("editor.generate.narrativeSavedScope", "Saved to {scope}").replace("{scope}", scopeLabel);
      if(statusEl) statusEl.textContent = msg;
    } catch(e){
      if(statusEl) statusEl.textContent=_narrativeStyleText("editor.generate.narrativeSaveScopeFailed", "Could not save to scope") + (e?.message?": "+e.message:"");
      notify(e.message, true);
    } finally {
      if(btn) btn.disabled=false;
    }
  });

  // --- Custom named narrative style presets (3B) ---
  let _nsPresets = [];
  let _nsPresetSelectedUid = "";

  function _nsPresetStatus(msg){ const el=$("narrativeStyleStatus"); if(el) el.textContent=msg; }
  function _nsPresetNameInput(){ return $("narrativeStylePresetName"); }

  function _renderNarrativeStylePresetSelect(){
    const sel = $("narrativeStylePresetSelect");
    if(!sel) return;
    const keep = _nsPresetSelectedUid;
    while(sel.options.length > 1) sel.remove(1);
    for(const p of _nsPresets){
      if(!p || typeof p !== "object") continue;
      const opt = document.createElement("option");
      opt.value = String(p.uid || "");
      opt.textContent = String(p.name || p.uid || "Preset");
      sel.appendChild(opt);
    }
    sel.value = keep && _nsPresets.some(p => p && p.uid === keep) ? keep : "";
    _nsPresetSelectedUid = sel.value;
  }

  async function refreshNarrativeStylePresets(selectUid){
    try {
      const data = await api("/api/narrative-style-presets/list", {});
      const list = Array.isArray(data?.presets) ? data.presets : (Array.isArray(data?.result) ? data.result : []);
      _nsPresets = list.filter(p => p && typeof p === "object" && typeof p.uid === "string");
      if(typeof selectUid === "string") _nsPresetSelectedUid = selectUid;
      _renderNarrativeStylePresetSelect();
    } catch(e) {
      // no-op: presets are optional
    }
  }

  function _selectedNarrativeStylePreset(){
    const uid = _nsPresetSelectedUid || $("narrativeStylePresetSelect")?.value || "";
    return _nsPresets.find(p => p && p.uid === uid) || null;
  }

  $("narrativeStylePresetSelect")?.addEventListener("change", () => {
    const sel = $("narrativeStylePresetSelect");
    _nsPresetSelectedUid = sel?.value || "";
    const preset = _selectedNarrativeStylePreset();
    if(preset && preset.settings && typeof preset.settings === "object"){
      _applyNarrativeStyleSettings(preset.settings);
      const ni = _nsPresetNameInput();
      if(ni) ni.value = String(preset.name || "");
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetApplied", "Preset applied"));
    } else {
      const ni = _nsPresetNameInput();
      if(ni && !_nsPresetSelectedUid) ni.value = "";
    }
  });

  $("saveNarrativeStylePreset")?.addEventListener("click", async () => {
    const btn = $("saveNarrativeStylePreset");
    const name = (_nsPresetNameInput()?.value || "").trim();
    if(!name){
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNameRequired", "Preset name is required"));
      return;
    }
    const settings = getNarrativeStyleSettings() || {enabled:false};
    const selected = _selectedNarrativeStylePreset();
    const payload = {name, settings};
    if(selected && selected.uid){
      payload.uid = selected.uid;
      payload.base_revision = Number(selected.revision || 1);
    }
    if(btn) btn.disabled = true;
    try {
      const data = await api("/api/narrative-style-presets/save", payload);
      const saved = data?.preset || null;
      await refreshNarrativeStylePresets(saved?.uid || "");
      if(saved?.name && _nsPresetNameInput()) _nsPresetNameInput().value = String(saved.name);
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetSaved", "Preset saved"));
    } catch(e) {
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetSaveFailed", "Could not save preset") + (e?.message?": "+e.message:""));
      notify(e.message, true);
    } finally {
      if(btn) btn.disabled = false;
    }
  });

  $("deleteNarrativeStylePreset")?.addEventListener("click", async () => {
    const selected = _selectedNarrativeStylePreset();
    if(!selected){ _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNoneSelected", "No preset selected")); return; }
    const name = String(selected.name || selected.uid || "preset");
    const ok = await askConfirm({
      title: _narrativeStyleText("editor.generate.narrativePresetDelete", "Delete"),
      message: _narrativeStyleText("editor.generate.narrativePresetDeleteConfirm", "Delete preset?") + "\n" + name,
    });
    if(!ok) return;
    const btn = $("deleteNarrativeStylePreset");
    if(btn) btn.disabled = true;
    try {
      await api("/api/narrative-style-presets/delete", {uid: selected.uid});
      _nsPresetSelectedUid = "";
      if(_nsPresetNameInput()) _nsPresetNameInput().value = "";
      await refreshNarrativeStylePresets("");
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetDeleted", "Preset deleted"));
    } catch(e) {
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetDeleteFailed", "Could not delete preset") + (e?.message?": "+e.message:""));
      notify(e.message, true);
    } finally {
      if(btn) btn.disabled = false;
    }
  });

  $("exportNarrativeStylePreset")?.addEventListener("click", async () => {
    const selected = _selectedNarrativeStylePreset();
    if(!selected){ _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNoneSelected", "No preset selected")); return; }
    try {
      const data = await api("/api/narrative-style-presets/export", {uid: selected.uid});
      const payload = data?.export || data;
      const blob = new Blob([JSON.stringify(payload, null, 2)], {type:"application/json"});
      const a = document.createElement("a");
      const safeName = String(selected.name || "narrative-style-preset").replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 64) || "narrative-style-preset";
      a.href = URL.createObjectURL(blob);
      a.download = safeName + ".json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetExported", "Preset exported"));
    } catch(e) {
      _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetExportFailed", "Could not export preset") + (e?.message?": "+e.message:""));
      notify(e.message, true);
    }
  });

  $("importNarrativeStylePreset")?.addEventListener("click", () => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = "application/json,.json";
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if(!file) return;
      try {
        const text = await file.text();
        const raw = JSON.parse(text);
        if(!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("Invalid preset file");
        // Client-side prototype-pollution guard: only pass allowed top-level keys.
        const allowedTop = new Set(["format","preset"]);
        const clean = Object.create(null);
        for(const k of Object.keys(raw)){
          if(allowedTop.has(k)) clean[k] = raw[k];
        }
        const payload = JSON.parse(JSON.stringify(clean));
        let data;
        try {
          data = await api("/api/narrative-style-presets/import", {payload, overwrite: false});
        } catch(err) {
          const msg = String(err?.message || "");
          if(msg.includes("preset uid already exists")){
            const ok = await askConfirm({
              title: _narrativeStyleText("editor.generate.narrativePresetImport", "Import"),
              message: _narrativeStyleText("editor.generate.narrativePresetOverwriteConfirm", "A preset with this ID already exists. Overwrite it?"),
            });
            if(!ok) throw err;
            data = await api("/api/narrative-style-presets/import", {payload, overwrite: true});
          } else {
            throw err;
          }
        }
        const imported = data?.preset || null;
        await refreshNarrativeStylePresets(imported?.uid || "");
        if(imported?.name && _nsPresetNameInput()) _nsPresetNameInput().value = String(imported.name);
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetImported", "Preset imported"));
      } catch(e) {
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetImportFailed", "Could not import preset") + (e?.message?": "+e.message:""));
        notify(e.message, true);
      }
    }, {once:true});
    input.click();
  });

  function _renderNarrativeStylePreview(preview){
    const box = $("narrativeStylePreview");
    if(!box) return;
    box.replaceChildren();
    if(!preview || typeof preview !== "object") return;
    const addLine = (label, value) => {
      const row = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = String(label || "") + ": ";
      row.appendChild(b);
      row.appendChild(document.createTextNode(String(value ?? "")));
      box.appendChild(row);
    };
    const addBlock = (label, value) => {
      if(!value) return;
      const row = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = String(label || "") + ":";
      row.appendChild(b);
      const pre = document.createElement("div");
      pre.textContent = String(value);
      pre.style.whiteSpace = "pre-wrap";
      pre.style.marginTop = "4px";
      row.appendChild(pre);
      box.appendChild(row);
    };

    const budget = Number($("contextBudget")?.value || 0);
    const est = Number(preview.estimated_tokens_approx || 0);
    const before = Number.isFinite(budget) && budget > 0 ? budget : null;
    const after = before != null ? Math.max(0, before - est) : null;
    addLine(_narrativeStyleText("editor.generate.narrativePreviewTokens", "Narrative guidance (approx.)"), `≈${est} tokens (${Number(preview.char_count||0)} chars)`);
    if(before != null){
      addLine(_narrativeStyleText("editor.generate.narrativePreviewBudget", "Context budget comparison"), `${_narrativeStyleText("editor.generate.narrativePreviewBefore", "before")}: ${before} / ${_narrativeStyleText("editor.generate.narrativePreviewAfter", "after with guidance")}: ${after} (${_narrativeStyleText("editor.generate.narrativePreviewApprox", "approx., chars/4")})`);
    }
    const badge = $("tokenBudgetBadge");
    if(badge && !badge.hidden && badge.textContent){
      addLine(_narrativeStyleText("editor.generate.narrativePreviewCurrentContext", "Current context preview"), badge.textContent);
    }

    const prio = Array.isArray(preview.priority_order) ? preview.priority_order : [];
    if(prio.length){
      addLine(_narrativeStyleText("editor.generate.narrativePreviewPriority", "Priority"), prio.join(" > "));
    }
    if(preview.budget_note){
      addLine(_narrativeStyleText("editor.generate.narrativePreviewNote", "Note"), String(preview.budget_note));
    }

    const conflicts = Array.isArray(preview.conflicts) ? preview.conflicts : [];
    const conflictsTitle = document.createElement("div");
    const cb = document.createElement("strong");
    cb.textContent = _narrativeStyleText("editor.generate.narrativePreviewConflicts", "Conflicts / warnings") + ": ";
    conflictsTitle.appendChild(cb);
    conflictsTitle.appendChild(document.createTextNode(conflicts.length ? String(conflicts.length) : _narrativeStyleText("editor.generate.narrativePreviewNoConflicts", "none")));
    box.appendChild(conflictsTitle);
    for(const c of conflicts){
      if(!c || typeof c !== "object") continue;
      const item = document.createElement("div");
      item.textContent = `[${String(c.severity || "info")}] ${String(c.code || "conflict")}: ${String(c.message || "")}`;
      box.appendChild(item);
    }

    const mapping = (preview.mapping && typeof preview.mapping === "object") ? preview.mapping : null;
    if(mapping){
      const m = document.createElement("div");
      const mb = document.createElement("strong");
      mb.textContent = _narrativeStyleText("editor.generate.narrativePreviewMapping", "Module mapping (advisory, not wired)") + ": ";
      m.appendChild(mb);
      const parts = [];
      if(mapping.genre && typeof mapping.genre === "object"){
        const rec = Array.isArray(mapping.genre.recommended) ? mapping.genre.recommended.join(", ") : "";
        parts.push(`genre -> ${rec}${mapping.genre.note ? ` (${mapping.genre.note})` : ""}`);
      }
      if(mapping.style && typeof mapping.style === "object"){
        const rec = Array.isArray(mapping.style.recommended) ? mapping.style.recommended.join(", ") : "";
        parts.push(`style -> ${rec}${mapping.style.note ? ` (${mapping.style.note})` : ""}`);
      }
      if(!parts.length) parts.push(_narrativeStyleText("editor.generate.narrativePreviewNoMapping", "no genre/style mapping for current selection"));
      if(mapping.note) parts.push(String(mapping.note));
      m.appendChild(document.createTextNode(parts.join(" | ")));
      box.appendChild(m);
    }

    addBlock(_narrativeStyleText("editor.generate.narrativePreviewGuidance", "Guidance preview"), preview.guidance_text || _narrativeStyleText("editor.generate.narrativePreviewEmpty", "(no narrative guidance)"));
  }

  $("previewNarrativeStyle")?.addEventListener("click", async () => {
    const btn = $("previewNarrativeStyle");
    const statusEl = $("narrativeStyleStatus");
    if(btn) btn.disabled = true;
    try {
      const settings = getNarrativeStyleSettings();
      const mode = $("mode")?.value || null;
      const pov = $("generatePov")?.value || $("metaPov")?.value || null;
      const data = await api("/api/narrative-style/preview", {settings, mode, pov_char: pov});
      _renderNarrativeStylePreview(data?.preview || null);
      if(statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativePreviewReady", "Preview updated");
    } catch(e) {
      if(statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativePreviewFailed", "Preview failed") + (e?.message?": "+e.message:"");
      notify(e.message, true);
    } finally {
      if(btn) btn.disabled = false;
    }
  });

  // Initial load (best-effort).
  refreshNarrativeStylePresets().catch(() => {});
}
bindNarrativeStyleControls();

// --- Module profile (3C advisory, no generation blocking) ---
const MODULE_POLICY_IDS = [
  "context_inspector","continuity","timeline","mentions","plot_threads",
  "character_arcs","voice","pacing","travel","lexicon","graph_analysis"
];

function _modulePolicyText(key, fallback){
  return window.NF_I18N?.t(key) || fallback;
}

function _renderModulePolicyCheckboxes(){
  const box = $("modulePolicyModules");
  if(!box) return;
  box.replaceChildren();
  for(const id of MODULE_POLICY_IDS){
    const label = document.createElement("label");
    label.className = "muted";
    label.style.display = "inline-flex";
    label.style.alignItems = "center";
    label.style.gap = "6px";
    label.style.marginRight = "10px";
    label.style.marginBottom = "4px";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.modulePref = id;
    label.appendChild(cb);
    const span = document.createElement("span");
    span.textContent = _modulePolicyText(`editor.generate.moduleProfileMods.${id}`, id);
    label.appendChild(span);
    box.appendChild(label);
  }
}

function _readModulePolicyPreferences(){
  const prefs = {};
  for(const node of document.querySelectorAll("[data-module-pref]")){
    const id = node.dataset.modulePref;
    if(!id) continue;
    if(node.checked) prefs[id] = true;
  }
  return prefs;
}

function _applyModulePolicySettings(moduleStyle, preferences){
  const sel = $("modulePolicyStyle");
  if(sel && moduleStyle && Array.from(sel.options).some(o => o.value === moduleStyle)) sel.value = moduleStyle;
  for(const node of document.querySelectorAll("[data-module-pref]")){
    const id = node.dataset.modulePref;
    node.checked = !!(preferences && typeof preferences === "object" && preferences[id] === true);
  }
}

function _renderModulePolicyPreview(preview){
  const box = $("modulePolicyPreview");
  if(!box) return;
  box.replaceChildren();
  if(!preview || typeof preview !== "object") return;
  const add = (label, value) => {
    const row = document.createElement("div");
    const b = document.createElement("strong");
    b.textContent = String(label) + ": ";
    row.appendChild(b);
    row.appendChild(document.createTextNode(String(value ?? "")));
    box.appendChild(row);
  };
  add(_modulePolicyText("editor.generate.moduleProfileStyle", "Module profile"), preview.style || "");
  add(_modulePolicyText("editor.generate.moduleProfileReady", "Ready"), preview.ready ? _modulePolicyText("editor.generate.moduleProfileYes","yes") : _modulePolicyText("editor.generate.moduleProfileNo","no"));
  add(_modulePolicyText("editor.generate.moduleProfileBlocking", "Generation blocking"), _modulePolicyText("editor.generate.moduleProfileNoBlocking","no (advisory preview only)"));
  add(_modulePolicyText("editor.generate.moduleProfileWouldBlock", "Would block if enforced"), preview.would_block_if_enforced ? _modulePolicyText("editor.generate.moduleProfileYes","yes") : _modulePolicyText("editor.generate.moduleProfileNo","no"));
  add(_modulePolicyText("editor.generate.moduleProfileMissing", "Missing required"), (preview.missing_required || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone","none"));
  add(_modulePolicyText("editor.generate.moduleProfileEnabled", "Enabled"), (preview.enabled || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone","none"));
  add(_modulePolicyText("editor.generate.moduleProfileRecommended", "Recommended"), (preview.recommended || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone","none"));
  add(_modulePolicyText("editor.generate.moduleProfileInjectableNow", "Injectable now"), (preview.enabled_injectable || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone","none"));
  add(_modulePolicyText("editor.generate.moduleProfileAvailableNotInjectable", "Available but not injectable yet"), (preview.enabled_available_not_injectable_yet || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone","none"));
  const budget = preview.budget_estimate;
  if(budget && typeof budget === "object"){
    const total = Number(budget.enabled_available_total_tokens || 0);
    const cap = Number(budget.default_cap_tokens || 0);
    const after = Number(budget.estimated_tokens_after_default_cap || 0);
    add(_modulePolicyText("editor.generate.moduleProfileBudgetEstimate", "Planned module-context budget (advisory)"), `${total} tok planned / cap ${cap} tok / after cap ${after} tok`);
  }
  const mods = Array.isArray(preview.modules) ? preview.modules : [];
  if(mods.length){
    const head = document.createElement("div");
    const b = document.createElement("strong");
    b.textContent = _modulePolicyText("editor.generate.moduleProfileModules", "Modules") + ":";
    head.appendChild(b);
    box.appendChild(head);
    for(const m of mods){
      if(!m || typeof m !== "object") continue;
      const row = document.createElement("div");
      const flags = [];
      if(m.required) flags.push("required");
      if(m.recommended) flags.push("recommended");
      if(m.enabled) flags.push("enabled");
      if(m.available) flags.push("available"); else flags.push("unavailable");
      if(m.injectable) flags.push("injectable"); else flags.push(m.injection_status || "not_injectable");
      const note = m.injection_note ? ` — ${m.injection_note}` : (m.reason ? ` — ${m.reason}` : "");
      row.textContent = `${m.id} [${flags.join(", ")}]${note}`;
      box.appendChild(row);
    }
  }
  const notes = Array.isArray(preview.notes) ? preview.notes : [];
  for(const n of notes){
    const row = document.createElement("div");
    row.textContent = String(n);
    box.appendChild(row);
  }
}

async function previewModulePolicyAction(){
  const btn = $("previewModulePolicy");
  const statusEl = $("modulePolicyStatus");
  if(btn) btn.disabled = true;
  try {
    const style = $("modulePolicyStyle")?.value || "novel";
    const preferences = _readModulePolicyPreferences();
    const data = await api("/api/module-policy/preview", {style, preferences});
    _renderModulePolicyPreview(data?.preview || null);
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfilePreviewReady", "Preview updated");
  } catch(e) {
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfilePreviewFailed", "Preview failed") + (e?.message?": "+e.message:"");
    notify(e.message, true);
  } finally {
    if(btn) btn.disabled = false;
  }
}

function _renderModuleContextPreview(preview){
  const box = $("modulePolicyContextPreview");
  if(!box) return;
  box.replaceChildren();
  if(!preview || typeof preview !== "object") return;
  const title = document.createElement("div");
  const b = document.createElement("strong");
  b.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewTitle", "Module context preview (dry-run, NOT injected)");
  title.appendChild(b);
  box.appendChild(title);
  const meta = document.createElement("div");
  const budget = preview.budget || {};
  meta.textContent = `${_modulePolicyText("editor.generate.moduleProfileBudgetEstimate","Planned module-context budget (advisory)")}: ${Number(budget.estimated_tokens||0)} / ${Number(budget.cap_tokens_used||0)} tok`;
  box.appendChild(meta);
  const pre = document.createElement("pre");
  pre.className = "muted";
  pre.style.whiteSpace = "pre-wrap";
  pre.style.margin = "6px 0 0";
  pre.style.fontSize = "11px";
  pre.textContent = String(preview.text || "");
  box.appendChild(pre);
}

async function previewModuleContextAction(){
  const btn = $("previewModuleContext");
  const statusEl = $("modulePolicyStatus");
  const branchUid = uiState?.branch || null;
  if(!branchUid){
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewFailed", "Context preview failed");
    return;
  }
  if(btn) btn.disabled = true;
  try {
    const style = $("modulePolicyStyle")?.value || "novel";
    const preferences = _readModulePolicyPreferences();
    const generation_mode = $("mode")?.value || null;
    const data = await api("/api/module-policy/context-preview", {branch_uid: branchUid, style, preferences, mode: generation_mode});
    _renderModuleContextPreview(data?.preview || null);
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewReady", "Context preview updated");
  } catch(e) {
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewFailed", "Context preview failed") + (e?.message?": "+e.message:"");
    notify(e.message, true);
  } finally {
    if(btn) btn.disabled = false;
  }
}

async function saveModulePolicyProject(){
  const btn = $("saveModulePolicyProject");
  const statusEl = $("modulePolicyStatus");
  const branchUid = uiState?.branch || null;
  if(!branchUid){ if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaveFailed","Could not save module preferences"); return; }
  if(btn) btn.disabled = true;
  try {
    const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
    const style = $("modulePolicyStyle")?.value || "novel";
    const preferences = _readModulePolicyPreferences();
    await api("/api/project/metadata", {branch_uid:branchUid, expected_version:version, fields:{module_style: style, module_preferences: preferences}});
    try { await loadHierarchy(); } catch {}
    refreshModulePolicyPanel();
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaved", "Saved module preferences");
  } catch(e) {
    if(statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaveFailed", "Could not save module preferences") + (e?.message?": "+e.message:"");
    notify(e.message, true);
  } finally {
    if(btn) btn.disabled = false;
  }
}

function refreshModulePolicyPanel(){
  try {
    const meta = getProjectMetadata(uiState);
    const style = typeof meta.module_style === "string" ? meta.module_style : "novel";
    const prefs = (meta.module_preferences && typeof meta.module_preferences === "object" && !Array.isArray(meta.module_preferences)) ? meta.module_preferences : {};
    _applyModulePolicySettings(style, prefs);
    const src = $("modulePolicySource");
    if(src) src.textContent = (meta.module_style || meta.module_preferences) ? _modulePolicyText("editor.generate.moduleProfileSourceProject","Source: project") : _modulePolicyText("editor.generate.moduleProfileSourceNone","No saved module preferences");
  } catch {}
}
window.NF_refreshModulePolicyPanel = refreshModulePolicyPanel;

function bindModulePolicyControls(){
  _renderModulePolicyCheckboxes();
  $("previewModulePolicy")?.addEventListener("click", previewModulePolicyAction);
  $("previewModuleContext")?.addEventListener("click", previewModuleContextAction);
  $("saveModulePolicyProject")?.addEventListener("click", saveModulePolicyProject);
  $("modulePolicyStyle")?.addEventListener("change", () => {
    // No auto-save; preview is explicit.
  });
  refreshModulePolicyPanel();
}
bindModulePolicyControls();

// --- Continuity filter overrides (3C, POV-safe continuity) ---
function _continuityFilterText(key, fallback){ return window.NF_I18N?.t(key) || fallback; }
function _parseUidList(value){
  return String(value || "").split(/[\n,;]+/).map(s => s.trim()).filter(Boolean);
}
function _readContinuityFilterFromUI(){
  const enabled = [];
  if($("continuitySecFacts")?.checked) enabled.push("facts");
  if($("continuitySecEvents")?.checked) enabled.push("events");
  if($("continuitySecLocations")?.checked) enabled.push("locations");
  return {
    blocked_uids: _parseUidList($("continuityBlockedUids")?.value),
    blocked_actors: _parseUidList($("continuityBlockedActors")?.value),
    enabled_sections: enabled,
    pinned_uids: _parseUidList($("continuityPinnedUids")?.value),
  };
}
function _continuityConfigIsDefault(cfg){
  return (cfg.blocked_uids||[]).length===0 && (cfg.blocked_actors||[]).length===0 && (cfg.pinned_uids||[]).length===0
    && (cfg.enabled_sections||[]).length===3;
}
function _applyContinuityFilterToUI(cfg){
  cfg = cfg && typeof cfg === "object" ? cfg : {};
  const sections = Array.isArray(cfg.enabled_sections) ? cfg.enabled_sections : ["facts","events","locations"];
  const f=$("continuitySecFacts"), e=$("continuitySecEvents"), l=$("continuitySecLocations");
  if(f) f.checked = sections.includes("facts");
  if(e) e.checked = sections.includes("events");
  if(l) l.checked = sections.includes("locations");
  const join = (arr) => Array.isArray(arr) ? arr.join("\n") : "";
  const bu=$("continuityBlockedUids"); if(bu) bu.value = join(cfg.blocked_uids);
  const ba=$("continuityBlockedActors"); if(ba) ba.value = join(cfg.blocked_actors);
  const pu=$("continuityPinnedUids"); if(pu) pu.value = join(cfg.pinned_uids);
}
function _hierarchyProjectMetadata(){
  return getProjectMetadata(uiState);
}
function refreshContinuityFilterPanel(){
  try{
    const meta = _hierarchyProjectMetadata();
    const branchUid = uiState?.branch || null;
    const map = (meta.continuity_filter_by_branch && typeof meta.continuity_filter_by_branch === "object" && !Array.isArray(meta.continuity_filter_by_branch)) ? meta.continuity_filter_by_branch : {};
    const branchCfg = (branchUid && map[branchUid]) ? map[branchUid] : {};
    const scope = $("continuityFilterScope")?.value || "branch";
    let cfg = branchCfg;
    const src = $("continuityFilterSource");
    if(scope === "scene"){
      const targetUid = uiState?.targetUid || null;
      const h = uiState?.hierarchyCache || uiState?.hierarchy || {};
      const scene = (h.scenes || []).find(s => s && s.scene_uid === targetUid) || null;
      let smeta = scene?.metadata;
      if(typeof smeta === "string"){ try { smeta = JSON.parse(smeta); } catch { smeta = {}; } }
      if(smeta && typeof smeta === "object" && !Array.isArray(smeta) && smeta.continuity_filter && typeof smeta.continuity_filter === "object"){
        cfg = smeta.continuity_filter;
        if(src) src.textContent = _continuityFilterText("editor.generate.continuityFilterSourceScene","Source: scene override");
      } else {
        cfg = branchCfg;
        if(src) src.textContent = _continuityFilterText("editor.generate.continuityFilterSourceBranch","Source: branch default");
      }
    } else if(src){
      src.textContent = (branchUid && map[branchUid]) ? _continuityFilterText("editor.generate.continuityFilterSourceBranch","Source: branch default") : _continuityFilterText("editor.generate.continuityFilterSourceNone","No continuity filter saved");
    }
    _applyContinuityFilterToUI(cfg);
  } catch {}
}
async function saveContinuityFilterAction(clear){
  const btn = $("saveContinuityFilter");
  const statusEl = $("continuityFilterStatus");
  const branchUid = uiState?.branch || null;
  const scope = $("continuityFilterScope")?.value || "branch";
  if(!branchUid){ if(statusEl) statusEl.textContent = _continuityFilterText("editor.generate.continuityFilterSaveFailed","Could not save continuity filter"); return; }
  if(btn) btn.disabled = true;
  try{
    const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
    if(scope === "scene"){
      const targetType = uiState?.targetType || null;
      const targetUid = uiState?.targetUid || null;
      if(targetType !== "scene" || !targetUid) throw new Error("No scene target");
      const cfg = clear ? null : _readContinuityFilterFromUI();
      await api("/api/writing/save", {branch_uid:branchUid, target_type:"scene", target_uid:targetUid, action:"continuity_filter", continuity_filter:cfg, expected_version:version});
    } else {
      const meta = _hierarchyProjectMetadata();
      const map = (meta.continuity_filter_by_branch && typeof meta.continuity_filter_by_branch === "object" && !Array.isArray(meta.continuity_filter_by_branch)) ? {...meta.continuity_filter_by_branch} : {};
      if(clear){ delete map[branchUid]; }
      else {
        const cfg = _readContinuityFilterFromUI();
        if(_continuityConfigIsDefault(cfg)) delete map[branchUid]; else map[branchUid] = cfg;
      }
      await api("/api/project/metadata", {branch_uid:branchUid, expected_version:version, fields:{continuity_filter_by_branch: map}});
    }
    try{ await loadHierarchy(); } catch {}
    refreshContinuityFilterPanel();
    if(statusEl) statusEl.textContent = clear
      ? _continuityFilterText("editor.generate.continuityFilterCleared","Cleared")
      : _continuityFilterText("editor.generate.continuityFilterSaved","Saved continuity filter");
  } catch(e){
    if(statusEl) statusEl.textContent = _continuityFilterText("editor.generate.continuityFilterSaveFailed","Could not save continuity filter") + (e?.message?": "+e.message:"");
    notify(e.message, true);
  } finally {
    if(btn) btn.disabled = false;
  }
}
function bindContinuityFilterControls(){
  $("saveContinuityFilter")?.addEventListener("click", () => saveContinuityFilterAction(false));
  $("resetContinuityFilter")?.addEventListener("click", () => saveContinuityFilterAction(true));
  $("continuityFilterScope")?.addEventListener("change", () => refreshContinuityFilterPanel());
  refreshContinuityFilterPanel();
}
window.NF_refreshContinuityFilterPanel = refreshContinuityFilterPanel;
bindContinuityFilterControls();

function effectiveGenerateValues(targetType){
  const pov=(targetType==="scene"||targetType==="chapter")?($("generatePov")?.value.trim()||$("metaPov")?.value.trim()||null):null;
  const outputLang=$("generateOutputLang")?.value.trim()||projectOutputLangDefault()||null;
  const presetUid=$("generatePreset")?.value?.trim()||null;
  const presetRole=$("presetRoleGenerate")?.value?.trim()||null;
  const sceneTags=($("generateSceneTags")?.value||"").split(",").map(x=>x.trim()).filter(Boolean);
  return {pov,outputLang,presetUid,presetRole,sceneTags};
}
function updateGenerateEffectiveHint(targetType,pov,outputLang){
  const el=$("generateEffective"); if(!el) return;
  const values=(pov!==undefined||outputLang!==undefined)?{pov,outputLang}:effectiveGenerateValues(targetType);
  const t=(key,fb,vars)=>window.NF_I18N?.t(key,vars)||fb;
  const povText=values.pov||t("editor.generate.povNone","Omniscient / none");
  const langText=values.outputLang||t("editor.generate.outputLangOutput","Project default");
  el.textContent=t("editor.generate.effective","Effective: POV {pov} · Language {lang}",{pov:povText,lang:langText});
}
$("generatePov")?.addEventListener("input",()=>updateGenerateEffectiveHint(uiState.targetType));
$("generateOutputLang")?.addEventListener("change",()=>updateGenerateEffectiveHint(uiState.targetType));
$("authorVoiceSample")?.addEventListener("input",authorVoiceSampleCounter);
$("saveAuthorVoiceSample")?.addEventListener("click",saveAuthorVoiceSample);
const generateBtn = $("generate"); if (generateBtn) generateBtn.onclick=async()=>{
  let requestUid=null,context=null;
  try{
   if(!uiState.branch||!uiState.targetUid)throw new Error(window.NF_I18N?.t("forms.selectOrCreateBranch") || "Select a branch and a Freeform document, Chapter or Scene first");
   const prompt=$("prompt").value.trim();if(!prompt)throw new Error(window.NF_I18N?.t("forms.enterGenerationInstruction") || "Enter a generation instruction");
   promptHistoryRecord(prompt);
   context=captureNavigationContext(uiState);
   generateBtn.disabled=true;const cancelBtn=$("cancelGenerate");if(cancelBtn)cancelBtn.disabled=false;
   requestUid="ui-"+Date.now()+"-"+Math.random().toString(16).slice(2);uiState.activeRequestUid=requestUid;
   status("genStatus", window.NF_I18N?.t("app.generating") || "Generating...");
   const selectedDraft=$("revision").value;
   const effectivePov=(context.targetType==="scene"||context.targetType==="chapter")?($("generatePov")?.value.trim()||$("metaPov")?.value.trim()||null):null;
   const effectiveOutputLang=$("generateOutputLang")?.value.trim()||projectOutputLangDefault()||null;
   updateGenerateEffectiveHint(context.targetType,effectivePov,effectiveOutputLang);
   const regexPostRules=regexPostFeature.getRulesForGenerate();
    if(regexPostRules===null){generateBtn.disabled=false;const cancelBtn=$("cancelGenerate");if(cancelBtn)cancelBtn.disabled=true;if(requestUid&&uiState.activeRequestUid===requestUid)uiState.activeRequestUid=null;return;}
    const effectiveValues=effectiveGenerateValues(context.targetType);
    const d=await api("/api/generate",{branch_uid:context.branch,target_type:context.targetType,target_uid:context.targetUid,prompt,mode:$("mode").value,pov_char:effectivePov,output_lang:effectiveOutputLang,preset_uid:effectiveValues.presetUid||null,preset_role:effectiveValues.presetRole||null,scene_tags:effectiveValues.sceneTags,selected_draft_uid:selectedDraft||null,request_uid:requestUid,profile_override:getRuntimeProfileOverride(),regex_post_rules:regexPostRules,narrative_settings:getNarrativeStyleSettings()});
   if(!isNavigationContextCurrent(uiState,context)||uiState.activeRequestUid!==requestUid)return;
   const regexApplied=d.generation.result?.regex_postprocessing?.applied_rule_indexes||[];
   status("genStatus",(window.NF_I18N?.t("forms.candidateCreated")||"Candidate created")+" · "+(d.generation.result?.draft_uid || (window.NF_I18N?.t("app.ready") || "ready"))+(regexApplied.length?" · "+(window.NF_I18N?.t("editor.regexPost.applied")||"Regex post-processing applied")+" (#"+regexApplied.map(i=>i+1).join(", #")+")":""));
    await loadDrafts();await details.loadTimeline();
    const gen=d.generation||{};const res=gen.result||{};
    lastGenDraftUid=res.draft_uid||null;lastGenText=gen.raw_response||"";lastGenTruncated=!!gen.truncated;
    showContinueButton(lastGenTruncated && !!lastGenDraftUid);
   }catch(e){
   if(requestUid&&uiState.activeRequestUid===requestUid&&isNavigationContextCurrent(uiState,context)){status("genStatus",e.message,true);notify(e.message,true);}
  }finally{
    if(!requestUid||uiState.activeRequestUid===requestUid){generateBtn.disabled=false;const cancelBtn=$("cancelGenerate");if(cancelBtn)cancelBtn.disabled=true;}
   if(requestUid&&uiState.activeRequestUid===requestUid)uiState.activeRequestUid=null;
  }
};

// ---- Multi-Variant Generation (3 takes) -----------------------------------
// Generates three variant Candidates in one go with different temperature
// overrides so the author can compare and swipe between them via the
// existing swipe picker. Each call creates its own immutable draft.
const TEMPERATURE_VARIANTS = [0.6, 1.0, 1.4];

async function runOneVariant(prompt, context, requestUid, temperature, index) {
  const effectiveValues = effectiveGenerateValues(context.targetType);
  const profileOverride = Object.assign({}, getRuntimeProfileOverride ? getRuntimeProfileOverride() : {}, { temperature });
  const d = await api("/api/generate", {
    branch_uid: context.branch, target_type: context.targetType, target_uid: context.targetUid,
    prompt: prompt + "\n\n[VARIANT " + String(index) + "]", mode: $("mode")?.value || "Novel",
    pov_char: (context.targetType === "scene" || context.targetType === "chapter")
      ? ($("generatePov")?.value.trim() || $("metaPov")?.value.trim() || null) : null,
    output_lang: $("generateOutputLang")?.value.trim() || projectOutputLangDefault() || null,
    preset_uid: effectiveValues.presetUid || null, preset_role: effectiveValues.presetRole || null,
    scene_tags: effectiveValues.sceneTags, selected_draft_uid: null, request_uid: requestUid, profile_override: profileOverride,
    narrative_settings: getNarrativeStyleSettings(),
  });
  return d;
}

const generateVariantsBtn = $("generateVariants");
if (generateVariantsBtn) generateVariantsBtn.onclick = async () => {
  if (generateVariantsBtn.disabled) return;
  let context = null;
  generateVariantsBtn.disabled = true;
  const cancelBtn = $("cancelGenerate");
  if (cancelBtn) cancelBtn.disabled = false;
  try {
    if (!uiState.branch || !uiState.targetUid) throw new Error(window.NF_I18N?.t("forms.selectOrCreateBranch") || "Select a branch and a Freeform document, Chapter or Scene first");
    const prompt = $("prompt")?.value.trim();
    if (!prompt) throw new Error(window.NF_I18N?.t("forms.enterGenerationInstruction") || "Enter a generation instruction");
    promptHistoryRecord(prompt);
    context = captureNavigationContext(uiState);
    const baseUid = "ui-" + Date.now() + "-" + Math.random().toString(16).slice(2);
    uiState.activeRequestUid = baseUid;
    const created = [];
    let lastGeneration = null;
    for (let i = 0; i < TEMPERATURE_VARIANTS.length; i += 1) {
      if (uiState.activeRequestUid == null) break; // cancelled by user or navigation
      const requestUid = baseUid + "-" + String(i);
      uiState.activeRequestUid = requestUid;
      status("genStatus", window.NF_I18N?.t("editor.generate.variantsRunning", { n: i + 1 }) || ("Generating variant " + String(i + 1) + " of 3…"));
      const d = await runOneVariant(prompt, context, requestUid, TEMPERATURE_VARIANTS[i], i + 1);
      if (uiState.activeRequestUid !== requestUid || !isNavigationContextCurrent(uiState, context)) return;
      lastGeneration = d?.generation || null;
      const res = (lastGeneration && lastGeneration.result) || {};
      if (res.draft_uid) created.push(res.draft_uid);
      uiState.activeRequestUid = baseUid; // sentinel between sequential requests
    }
    if (!isNavigationContextCurrent(uiState, context)) return;
    uiState.activeRequestUid = null;
    await loadDrafts(); await details.loadTimeline();
    if (lastGeneration) {
      const result = lastGeneration.result || {};
      lastGenDraftUid = result.draft_uid || null;
      lastGenText = lastGeneration.raw_response || "";
      lastGenTruncated = !!lastGeneration.truncated;
      showContinueButton(lastGenTruncated && !!lastGenDraftUid);
    }
    status("genStatus", (window.NF_I18N?.t("editor.generate.variantsDone", { n: created.length }) || String(created.length) + " variants created — swipe to compare"));
    notify((window.NF_I18N?.t("editor.generate.variantsDone", { n: created.length }) || String(created.length) + " variants created — swipe to compare"), false);
  } catch (e) {
    if (context && uiState.activeRequestUid && isNavigationContextCurrent(uiState, context)) { status("genStatus", e.message, true); notify(e.message, true); }
  } finally {
    uiState.activeRequestUid = null;
    generateVariantsBtn.disabled = false;
    if (cancelBtn) cancelBtn.disabled = true;
  }
};
const cancelGenerateBtn = $("cancelGenerate"); if (cancelGenerateBtn) cancelGenerateBtn.onclick = async () => {
  if (!uiState.activeRequestUid) return;
  try {
    const r = await api("/api/generate/cancel", { request_uid: uiState.activeRequestUid });
    status("genStatus", r.cancelled ? (window.NF_I18N?.t("forms.cancellationRequested") || "Cancellation requested...") : (window.NF_I18N?.t("forms.requestNoLongerActive") || "Request is no longer active"));
  } catch (e) { status("genStatus", e.message, true);    }
};

// Continue-on-truncation state (Phase 4 backlog #6): tracks the last
// generation so Continue can resend the tail as a prefix.
let lastGenDraftUid = null;
let lastGenText = "";
let lastGenTruncated = false;

// Tail of the previous generation sent as prefix on Continue. Takes the last
// N sentences so the provider continues mid-flow without repeating everything.
function generationTail(text, maxSentences = 3){
  if(!text) return "";
  const sentences = (text.match(/[^.!?…]+[.!?…]+|[^.!?…]+$/g) || [text]).map(s => s.trim()).filter(Boolean);
  return sentences.slice(-maxSentences).join(" ").trim();
}

function showContinueButton(show){
  const btn=$("continueGenerate"); if(!btn) return;
  btn.hidden=!show;
  if(show){ btn.textContent=window.NF_I18N?.t("editor.generate.continue")||"Continue (truncated)"; }
}

const continueGenerateBtn = $("continueGenerate"); if (continueGenerateBtn) continueGenerateBtn.onclick = async () => {
  if (!lastGenDraftUid || !lastGenTruncated) return;
  const prompt = $("prompt"); if (!prompt) return;
  const prefix = generationTail(lastGenText);
  if (!prefix) { status("genStatus", window.NF_I18N?.t("forms.cannotContinue") || "Nothing to continue from", true); return; }
  try{
    continueGenerateBtn.disabled=true;const cancelBtn=$("cancelGenerate");if(cancelBtn)cancelBtn.disabled=false;
    status("genStatus", window.NF_I18N?.t("app.continuing") || "Continuing...");
    const requestUid="ui-"+Date.now()+"-"+Math.random().toString(16).slice(2);uiState.activeRequestUid=requestUid;
    const d=await api("/api/generate",{branch_uid:uiState.branch,target_type:uiState.targetType,target_uid:uiState.targetUid,prompt:prompt.value.trim(),mode:$("mode").value,pov_char:$("generatePov")?.value.trim()||null,output_lang:$("generateOutputLang")?.value.trim()||projectOutputLangDefault()||null,preset_uid:effectiveGenerateValues(uiState.targetType).presetUid||null,preset_role:effectiveGenerateValues(uiState.targetType).presetRole||null,scene_tags:effectiveGenerateValues(uiState.targetType).sceneTags,selected_draft_uid:null,request_uid:requestUid,profile_override:getRuntimeProfileOverride(),continue_from_draft_uid:lastGenDraftUid,continue_prefix:prefix,narrative_settings:getNarrativeStyleSettings()});
    if(!isNavigationContextCurrent(uiState,{branch:uiState.branch,targetType:uiState.targetType,targetUid:uiState.targetUid})||uiState.activeRequestUid!==requestUid)return;
    const regexApplied=d.generation.result?.regex_postprocessing?.applied_rule_indexes||[];
    status("genStatus",(window.NF_I18N?.t("forms.candidateCreated")||"Candidate created")+" · "+(d.generation.result?.draft_uid || (window.NF_I18N?.t("app.ready") || "ready"))+(regexApplied.length?" · "+(window.NF_I18N?.t("editor.regexPost.applied")||"Regex post-processing applied")+" (#"+regexApplied.map(i=>i+1).join(", #")+")":""));
    await loadDrafts();await details.loadTimeline();
    lastGenDraftUid=null;lastGenText="";lastGenTruncated=false;showContinueButton(false);
  }catch(e){
    if(uiState.activeRequestUid===requestUid){status("genStatus",e.message,true);notify(e.message,true);}
  }finally{
    if(!requestUid||uiState.activeRequestUid===requestUid){continueGenerateBtn.disabled=false;const cancelBtn=$("cancelGenerate");if(cancelBtn)cancelBtn.disabled=true;uiState.activeRequestUid=null;}
  }
};

// Planner vectors (Phase 4 backlog #6): run the Planner agent role, parse its
// report into up to 4 one-line direction chips, clicking a chip inserts it into
// the generation instruction. Ephemeral — not persisted, resets on target/branch change.
function plannerVectorsClear(){
  const list=$("plannerVectorsList"); if(!list) return;
  list.replaceChildren();
  const panel=$("plannerVectors"); if(panel) panel.hidden=true;
  const st=$("plannerVectorsStatus"); if(st) st.textContent="";
}
function plannerVectorsRender(lines){
  const list=$("plannerVectorsList"); if(!list) return;
  list.replaceChildren();
  const panel=$("plannerVectors"); if(panel) panel.hidden=false;
  const count=Math.min(lines.length,4);
  if(!count){ const st=$("plannerVectorsStatus"); if(st) st.textContent=window.NF_I18N?.t("editor.generate.plannerVectors.empty")||"No directions returned"; return; }
  for(let i=0;i<count;i++){
    const text=String(lines[i]||"").trim(); if(!text) continue;
    const chip=document.createElement("button");
    chip.type="button"; chip.className="secondary planner-vector-chip";
    chip.textContent=text;
    chip.title=window.NF_I18N?.t("editor.generate.plannerVectors.insert")||"Insert into instruction";
    chip.addEventListener("click",()=>{
      const prompt=$("prompt"); if(!prompt) return;
      const val=prompt.value; const pos=prompt.selectionStart??0;
      prompt.value=val.slice(0,pos)+(pos?(" "):"")+text+(pos<val.length?(" "):"")+val.slice(pos);
      prompt.dispatchEvent(new Event("input",{bubbles:true}));
      prompt.focus();
    });
    list.append(chip);
  }
}
async function runPlannerVectors(){
  if(!uiState.branch){ notify(window.NF_I18N?.t("forms.selectBranch")||"Select a branch first",true); return; }
  const btn=$("plannerVectorsRun"); const st=$("plannerVectorsStatus"); const panel=$("plannerVectors");
  if(btn) btn.disabled=true; if(st) st.textContent=window.NF_I18N?.t("editor.generate.plannerVectors.running")||"Building scene directions…";
  plannerVectorsClear();
  const requestUid="planner-"+Date.now()+"-"+Math.random().toString(16).slice(2);
  try{
    const ctx=captureNavigationContext(uiState);
    const genValues=effectiveGenerateValues(ctx.targetType);
    await api("/api/agent-roles/run",{role_id:"planner",branch_uid:ctx.branch,prompt:"Propose 3–4 one-line directions for developing the current scene. Return only short direction lines, no prose, no structural tags.",target_type:ctx.targetType,target_uid:ctx.targetUid||null,source_draft_uid:null,mode:$("mode")?.value||"Universal",pov_char:genValues.pov||null,output_lang:genValues.outputLang||null,preset_uid:null,preset_role:genValues.presetRole||null,request_uid:requestUid,profile_override:getRuntimeProfileOverride(),include_notes:true,include_beats:false,stream:false});
    if(!isNavigationContextCurrent(uiState,ctx))return;
    let completed=false;
    for(let tick=0;tick<60 && !completed;tick++){
      await new Promise(resolve=>setTimeout(resolve,500));
      const d=await api("/api/agent-roles/status?request_uid="+encodeURIComponent(requestUid));
      if(!isNavigationContextCurrent(uiState,ctx))return;
      const job=d.job;
      if(job.state==="completed"){ completed=true; const result=job.agent_role||{}; const report=result.report||result.result?.report||""; const lines=String(report).split(/\r?\n/).map(s=>s.trim()).filter(Boolean); plannerVectorsRender(lines); if(st) st.textContent=lines.length?(""+lines.length+" "+(window.NF_I18N?.t("editor.generate.plannerVectors.insert")||"directions")):window.NF_I18N?.t("editor.generate.plannerVectors.empty")||"No directions returned"; }
      else if(job.state==="failed"||job.state==="cancelled"){ throw new Error(job.error?.message||(job.state==="cancelled"?(window.NF_I18N?.t("agents.roleExecutionCancelled")||"Role execution cancelled"):(window.NF_I18N?.t("agents.roleExecutionFailed")||"Role execution failed"))); }
    }
    if(!completed) throw new Error(window.NF_I18N?.t("editor.generate.plannerVectors.error")||"Planner vectors unavailable");
  }catch(e){ if(st) st.textContent=e.message; if(panel) panel.hidden=false; notify(e.message,true); }finally{ if(btn) btn.disabled=false; }
}
$("plannerVectorsRun")?.addEventListener("click",runPlannerVectors);

// Instruction history + quick directive chips (Phase 4 backlog #3): last up to
// 15 non-empty generation instructions stored in localStorage (dedupe adjacent
// repeats, recorded on launch, cleared per UI action, never persisted to
// server), plus localized quick directive chips inserted at caret.
const PROMPT_HISTORY_KEY = "nf_prompt_history";
const PROMPT_HISTORY_MAX = 15;
let promptHistory = [];
let promptHistoryIndex = -1;

function promptHistoryLoad(){
  try{
    const raw = localStorage.getItem(PROMPT_HISTORY_KEY);
    if(raw){ const parsed = JSON.parse(raw); promptHistory = Array.isArray(parsed) ? parsed : []; }
  }catch{ promptHistory = []; }
  promptHistoryIndex = promptHistory.length - 1;
  promptHistoryRender();
}
function promptHistorySave(){
  try{ localStorage.setItem(PROMPT_HISTORY_KEY, JSON.stringify(promptHistory.slice(0, PROMPT_HISTORY_MAX))); }catch{}
}
function promptHistoryRecord(text){
  if(!text || !text.trim()) return;
  text = text.trim();
  if(promptHistory.length && promptHistory[promptHistory.length - 1] === text) return;
  promptHistory.push(text);
  if(promptHistory.length > PROMPT_HISTORY_MAX) promptHistory = promptHistory.slice(-PROMPT_HISTORY_MAX);
  promptHistoryIndex = promptHistory.length - 1;
  promptHistorySave();
  promptHistoryRender();
}
function promptHistoryRender(){
  const container = $("promptHistory"); if(!container) return;
  container.replaceChildren();
  const row = $("promptHistoryRow"); if(row) row.hidden = !promptHistory.length;
  for(let i = promptHistory.length - 1; i >= 0; i--){
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "secondary prompt-history-chip";
    chip.textContent = promptHistory[i]; chip.title = promptHistory[i];
    chip.addEventListener("click", () => promptChipInsert(promptHistory[i]));
    container.appendChild(chip);
  }
}
function promptHistoryClear(){
  promptHistory = []; promptHistoryIndex = -1;
  promptHistorySave(); promptHistoryRender();
}
function promptChipInsert(text){
  const prompt = $("prompt"); if(!prompt) return;
  const val = prompt.value; const pos = prompt.selectionStart ?? 0;
  const before = val.slice(0, pos); const after = val.slice(pos);
  const sep1 = before.length && !/\s$/.test(before) ? " " : "";
  const sep2 = after.length && !/^\s/.test(after) ? " " : "";
  prompt.value = before + sep1 + text + sep2 + after;
  prompt.dispatchEvent(new Event("input", { bubbles: true }));
  prompt.focus();
}
function promptHistoryNavigate(delta){
  if(!promptHistory.length) return;
  promptHistoryIndex = Math.min(Math.max(promptHistoryIndex + delta, 0), promptHistory.length - 1);
  const prompt = $("prompt"); if(!prompt) return;
  prompt.value = promptHistory[promptHistoryIndex];
  prompt.dispatchEvent(new Event("input", { bubbles: true }));
  prompt.focus();
}

const PROMPT_QUICK = [
  { key: "editor.generate.quick.continue", text: "Continue the scene" },
  { key: "editor.generate.quick.conflict", text: "Strengthen the conflict" },
  { key: "editor.generate.quick.sensory", text: "Add sensory details" },
  { key: "editor.generate.quick.compress", text: "Compress the paragraph" }
];
function promptQuickRender(){
  const container = $("promptQuickChips"); if(!container) return;
  container.replaceChildren();
  for(const item of PROMPT_QUICK){
    const label = window.NF_I18N?.t(item.key, item.text) || item.text;
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "secondary prompt-quick-chip";
    chip.textContent = label; chip.title = label;
    chip.addEventListener("click", () => promptChipInsert(label));
    container.appendChild(chip);
  }
}

// Arrow Up/Down inside #prompt cycles history (does not grab editor shortcuts).
// Guard: only navigate history at text boundaries so normal multiline cursor
// movement keeps working (Stage 6.4). Alt+ArrowUp/Down also navigates.
$("prompt")?.addEventListener("keydown", (e) => {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  const prompt = $("prompt");
  if (!prompt) return;
  const atStart = prompt.selectionStart === 0 && prompt.selectionEnd === 0;
  const atEnd = prompt.selectionStart === prompt.value.length && prompt.selectionEnd === prompt.value.length;
  if (e.key === "ArrowUp" && (e.altKey || atStart)) {
    e.preventDefault();
    promptHistoryNavigate(-1);
  } else if (e.key === "ArrowDown" && (e.altKey || atEnd)) {
    e.preventDefault();
    promptHistoryNavigate(1);
  }
});

$("promptHistoryClear")?.addEventListener("click", promptHistoryClear);

const GENERATE_COMPACT_KEY = "nf_generate_compact";
let generateCompactEnabled = false;
function applyGenerateCompact(enabled) {
  generateCompactEnabled = !!enabled;
  const panel = $("panelGenerate");
  if (panel) panel.classList.toggle("generate-compact", generateCompactEnabled);
  const btn = $("generateCompactToggle");
  if (btn) {
    btn.setAttribute("aria-pressed", generateCompactEnabled ? "true" : "false");
    const t = window.NF_I18N?.t?.bind(window.NF_I18N);
    btn.textContent = generateCompactEnabled
      ? (t?.("editor.generate.compactToggleOn") || "Full panel")
      : (t?.("editor.generate.compactToggle") || "Compact panel");
  }
}
function initGenerateCompact() {
  const btn = $("generateCompactToggle");
  let enabled = false;
  try { enabled = localStorage.getItem(GENERATE_COMPACT_KEY) === "1"; } catch {}
  applyGenerateCompact(enabled);
  btn?.addEventListener("click", () => {
    const next = !generateCompactEnabled;
    try { localStorage.setItem(GENERATE_COMPACT_KEY, next ? "1" : "0"); } catch {}
    applyGenerateCompact(next);
  });
}
initGenerateCompact();

// Context Inspector / Prompt X-Ray (Phase 4 backlog #2): per-launch ephemeral
// mutes of context source blocks, refresh, and a Dry-Run of the assembled
// system prompt. Nothing is persisted; mutes live in memory only.
const contextInspectorMuted = new Set();

function contextInspectorMutedBadge(){
  const el=$("contextInspectorMutedCount"); if(!el) return;
  const n=contextInspectorMuted.size;
  el.textContent=n?(window.NF_I18N?.t("inspector.checks.context.muted")||"{count} muted").replace("{count}",n):"";
}

async function contextInspectorFetch(){
  if(!uiState.branch){ notify(window.NF_I18N?.t("forms.selectBranch")||"Select a branch first",true); return null; }
  const ctx=captureNavigationContext(uiState);
  const qs=new URLSearchParams();
  qs.set("branch_uid",ctx.branch);
  qs.set("target_type",ctx.targetType);
  if(ctx.targetUid)qs.set("target_uid",ctx.targetUid);
  qs.set("mode",$("mode")?.value||"Universal");
  const muted=[...contextInspectorMuted].join(",");
  if(muted)qs.set("muted",muted);
  return api("/api/context/preview?"+qs.toString());
}

function contextInspectorKey(b){
  return String(b._source_id||b.record_uid||b.field_path||"");
}

function contextInspectorRender(d){
  const container=$("contextInspectorBlocks"); if(!container) return;
  container.replaceChildren();
  const blocks=d.blocks||[];
  if(!blocks.length){ const empty=document.createElement("div"); empty.className="muted"; empty.textContent=window.NF_I18N?.t("inspector.checks.context.empty")||"No context blocks returned"; container.append(empty); contextInspectorMutedBadge(); return; }
  for(const b of blocks){
    const row=document.createElement("div"); row.className="context-block-row";
    const key=contextInspectorKey(b); const muted=contextInspectorMuted.has(key);
    const layer=document.createElement("span"); layer.className="context-layer muted"; layer.textContent=String(b._layer||"");
    const source=document.createElement("span"); source.className="context-source muted"; source.textContent=String(b.record_uid||b.field_path||"");
    const value=document.createElement("div"); value.className="context-value"; value.textContent=String(b.now_value||"");
    const btn=document.createElement("button"); btn.type="button"; btn.className="secondary";
    btn.textContent=muted?(window.NF_I18N?.t("inspector.checks.context.unmute")||"Unmute"):(window.NF_I18N?.t("inspector.checks.context.mute")||"Mute this launch");
    btn.addEventListener("click",()=>{
      if(muted)contextInspectorMuted.delete(key); else contextInspectorMuted.add(key);
      contextInspectorMutedBadge(); void contextInspectorOpen();
    });
    row.append(layer,source,value,btn);
    container.append(row);
  }
  contextInspectorMutedBadge();
}

async function contextInspectorOpen(){
  const dlg=$("contextInspector"); if(!dlg) return;
  const blocksBox=$("contextInspectorBlocks"); if(blocksBox) blocksBox.replaceChildren();
  const details=$("contextInspectorDryRunDetails"); if(details) details.hidden=true;
  dlg.showModal?.();
  try{
    const res=await contextInspectorFetch();
    if(!res||!res.ok) return;
    contextInspectorRender(res.preview||res);
  }catch(e){ notify(e.message||window.NF_I18N?.t("inspector.checks.context.error")||"Context inspector unavailable",true); }
}

function contextInspectorDryRunToggle(show){
  const details=$("contextInspectorDryRunDetails"); if(!details) return;
  if(show===undefined)show=!details.hidden;
  details.hidden=!show;
}

async function contextInspectorDryRun(){
  const dlg=$("contextInspector"); if(!dlg||!dlg.open) return;
  try{
    const res=await contextInspectorFetch();
    if(!res||!res.ok) return;
    const out=$("contextInspectorDryRunOutput"); if(out) out.textContent=(res.preview||res).full||"";
    contextInspectorDryRunToggle(true);
  }catch(e){ notify(e.message,true); }
}

async function contextInspectorClearMute(){
  contextInspectorMuted.clear(); contextInspectorMutedBadge(); await contextInspectorOpen();
}

async function contextInspectorCopyPrompt(){
  const out=$("contextInspectorDryRunOutput"); if(!out||!out.textContent) return;
  try{ await copyTextSafe(out.textContent); notify(window.NF_I18N?.t("agents.copied")||"Copied"); }catch(e){ notify(e.message,true); }
}

$("contextInspectorBtn")?.addEventListener("click",contextInspectorOpen);
$("contextInspectorClose")?.addEventListener("click",()=>{ const d=$("contextInspector"); if(d) d.close?.(); });
$("contextInspectorRefresh")?.addEventListener("click",contextInspectorOpen);
$("contextInspectorDryRun")?.addEventListener("click",contextInspectorDryRun);
$("contextInspectorClearMute")?.addEventListener("click",contextInspectorClearMute);
$("contextInspectorCopyPrompt")?.addEventListener("click",contextInspectorCopyPrompt);
const refreshTimelineBtn = $("refreshTimeline"); if (refreshTimelineBtn) refreshTimelineBtn.onclick=()=>details.loadTimeline();

workspace.applyWritingView();
if(uiState.writingView==="timeline")details.loadChapterBoard().catch(e=>{});
if(uiState.writingView==="corkboard")corkboardFeature.loadCorkboard().catch(e=>{});
if(uiState.writingView==="plotgrid")plotGridFeature.loadPlotGrid().catch(e=>{});
if(uiState.writingView==="branchgraph")branchGraphFeature.loadBranchGraph().catch(e=>{});
function syncPaneToggleButtons() {
  const w = $("workspace");
  const zen = w.classList.contains("zen-mode");
  const navCollapsed = zen || w.classList.contains("nav-collapsed");
  const insCollapsed = zen || w.classList.contains("inspector-collapsed");
  // Collapsed panes are display:none; inert additionally keeps Tab focus and
  // AT navigation out of them (skills §3 Inert Collapsed Panes).
  const navPane = $("navigatorPane");
  if (navPane) navPane.inert = navCollapsed;
  const inspPane = $("inspectorPane");
  if (inspPane) inspPane.inert = insCollapsed;
  const syncOne = (toggleId, restoreId, collapsed, shift) => {
    const toggle = $(toggleId);
    if (toggle) {
      toggle.setAttribute("aria-expanded", String(!collapsed));
      const key = collapsed ? (toggleId === "toggleNavigator" ? "app.workspaceControls.expandNavigator" : "app.workspaceControls.expandInspector") : (toggleId === "toggleNavigator" ? "app.workspaceControls.collapseNavigator" : "app.workspaceControls.collapseInspector");
      const label = window.NF_I18N?.t(key);
      if (label && label !== key) { toggle.setAttribute("aria-label", label); toggle.title = label; }
      const glyph = toggle.querySelector("span");
      if (glyph) glyph.textContent = collapsed ? (shift > 0 ? "»" : "«") : (shift > 0 ? "«" : "»");
    }
    const restore = $(restoreId);
    if (restore) {
      restore.hidden = !collapsed;
      restore.setAttribute("aria-expanded", String(!collapsed));
    }
  };
  syncOne("toggleNavigator", "restoreNavigator", navCollapsed, 1);
  syncOne("toggleInspector", "restoreInspector", insCollapsed, -1);
}
const toggleNavigatorBtn = $("toggleNavigator"); if (toggleNavigatorBtn) toggleNavigatorBtn.onclick = () => {
  $("workspace").classList.toggle("nav-collapsed");
  syncPaneToggleButtons();
  workspace.saveUIPrefs();
};
const toggleInspectorBtn = $("toggleInspector"); if (toggleInspectorBtn) toggleInspectorBtn.onclick = () => {
  $("workspace").classList.toggle("inspector-collapsed");
  syncPaneToggleButtons();
  workspace.saveUIPrefs();
};
const restoreNavigatorBtn = $("restoreNavigator"); if (restoreNavigatorBtn) restoreNavigatorBtn.onclick = () => {
  $("workspace").classList.remove("nav-collapsed");
  syncPaneToggleButtons();
  workspace.saveUIPrefs();
};
const restoreInspectorBtn = $("restoreInspector"); if (restoreInspectorBtn) restoreInspectorBtn.onclick = () => {
  $("workspace").classList.remove("inspector-collapsed");
  syncPaneToggleButtons();
  workspace.saveUIPrefs();
};
const zenToggleBtn = $("zenToggle"); if (zenToggleBtn) zenToggleBtn.onclick = () => {
  $("workspace").classList.toggle("zen-mode");
  syncPaneToggleButtons(); // zen hides both panes: inert must follow
  workspace.saveUIPrefs();
};
const themeSelectEl = $("themeSelect"); if (themeSelectEl) themeSelectEl.onchange = () => {
  document.documentElement.dataset.theme = themeSelectEl.value;
  editorStyleApply?.();
  workspace.saveUIPrefs();
};
const langSelectEl = $("langSelect"); if (langSelectEl) langSelectEl.onchange = async () => { await setLang(langSelectEl.value); };
$("settingsBtn")?.addEventListener("click", () => {
  const d = $("settingsDialog");
  if (d) d.showModal?.();
});
$("settingsClose")?.addEventListener("click", () => {
  const d = $("settingsDialog");
  if (d) d.close?.();
});
$("presetsBtn")?.addEventListener("click", async () => {
  const d = $("presetsDialog");
  if (!d || d.open) return;
  const host = $("presetModules");
  if (host) host.querySelectorAll("details.preset-group[open]").forEach(el => el.open = false);
  d.showModal?.();
  await presetsFeature.refresh();
});
$("presetsClose")?.addEventListener("click", () => {
  const d = $("presetsDialog");
  if (d) d.close?.();
});
featureRegistry.validateGraph();
window.NF_FEATURE_REGISTRY = featureRegistry;
workspace.loadUIPrefs();
syncPaneToggleButtons();
(function positionEditorStylePopover() {
  const stylePop = $("editorStylePopover");
  const styleBtn = /** @type {HTMLElement | null} */ (document.querySelector('[popovertarget="editorStylePopover"]'));
  if (!stylePop || !styleBtn) return;
  stylePop.addEventListener("toggle", e => {
    if (/** @type {any} */ (e).newState !== "open") return;
    const r = styleBtn.getBoundingClientRect();
    const w = stylePop.offsetWidth || 270;
    const top = Math.min(r.bottom + 6, window.innerHeight - (stylePop.offsetHeight || 320) - 8);
    stylePop.style.setProperty('--pop-x', Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8)) + "px");
stylePop.style.setProperty('--pop-y', Math.max(8, top) + "px");
  });
})();
// Legacy Aa popover fallback (no Popover API). Without the API the
// popover="auto" panel would render in-flow and never open; gate on the API
// so modern browsers keep the native top-layer/popovertarget behavior.
// Feature-detected, no User-Agent sniffing.
(function aaPopoverFallback() {
  const pop = $("editorStylePopover");
  const btn = document.querySelector('[popovertarget="editorStylePopover"]');
  if (!pop || !btn || typeof pop.showPopover === "function") return;
  let open = false;
  const place = () => {
    const r = btn.getBoundingClientRect();
    const w = pop.offsetWidth || 270;
    const h = pop.offsetHeight || 320;
    const top = Math.min(r.bottom + 6, window.innerHeight - h - 8);
    pop.style.setProperty("--pop-x", Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8)) + "px");
    pop.style.setProperty("--pop-y", Math.max(8, top) + "px");
  };
  const onDoc = (e) => { if (!pop.contains(e.target)) close(); };
  const onKey = (e) => { if (e.key === "Escape") { close(); btn.focus(); } };
  function close() {
    open = false;
    pop.hidden = true;
    pop.style.display = "none";
    btn.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", onDoc, true);
    document.removeEventListener("keydown", onKey, true);
  }
  btn.setAttribute("aria-expanded", "false");
  pop.hidden = true;
  pop.style.display = "none";
  btn.addEventListener("click", (e) => {
    e.preventDefault();
    if (open) { close(); return; }
    open = true;
    pop.hidden = false;
    pop.style.display = "block";
    btn.setAttribute("aria-expanded", "true");
    place();
    document.addEventListener("pointerdown", onDoc, true);
    document.addEventListener("keydown", onKey, true);
  });
  window.addEventListener("resize", () => { if (open) place(); });
})();
(async () => {
  renderBreadcrumb();
  initEditor();
  await statusboard.health();
  await statusboard.loadRuntimeProfiles();
  try {
    await loadBranches();
    refreshAuthorVoiceSample();
    promptHistoryLoad();
    promptQuickRender();
    const saved = uiState.restoredSession || {};
    let branchRestored = false;
    if (saved.branchUid) {
      try {
        // deferPrefsSave: don't clobber the saved target with null during restore
        // (selectHierarchyTarget/selectDocument save prefs again once re-selected).
        await selectBranch(saved.branchUid, { deferPrefsSave: true });
        branchRestored = true;
        if (saved.targetUid) {
          if (saved.targetType === "freeform") await selectDocument(saved.targetUid);
          else await selectHierarchyTarget(saved.targetType, saved.targetUid);
        }
      } catch (e) { console.warn("[restore] session restore failed:", e.message); }
    }
    // selectBranch() already loads branch-scoped Canon proposals. Only load
    // here when no saved branch was successfully restored (including restore
    // failures), avoiding a duplicate request on the normal startup path.
    if (!branchRestored) await canon.loadCanonProposals();
  } catch (e) {
    $("branches").innerHTML = '<div class="empty">' + esc(e.message) + "</div>";
  }
})();
