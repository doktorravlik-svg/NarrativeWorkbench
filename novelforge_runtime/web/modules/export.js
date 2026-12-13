// Compile/Export feature module (Phase 6 slice 3). Read-only server compile:
// the browser only picks preset/format/mode/flags, renders the Markdown
// preview through the fail-closed markdown.js renderer and downloads the
// server-rendered bytes as a Blob. No manuscript/Canon state changes here.
import { renderMarkdownFragment } from "./markdown.js";

const EXPORT_PRESETS = {
  beta_readers: { format: "md", mode: "accepted", include_titles: true, mark_missing: true, expand_mentions: false, include_provenance: false },
  manuscript: { format: "html", mode: "accepted", include_titles: true, mark_missing: false, expand_mentions: false, include_provenance: false },
  epub_reader: { format: "epub", mode: "accepted", include_titles: true, mark_missing: false, expand_mentions: true, include_provenance: false },
  full_story_bible: { format: "md", mode: "latest", include_titles: true, mark_missing: true, expand_mentions: true, include_provenance: true },
};

const EXPORT_MIME = {
  md: "text/markdown; charset=utf-8",
  txt: "text/plain; charset=utf-8",
  html: "text/html; charset=utf-8",
  epub: "application/epub+zip",
  zip: "application/zip",
};

export function createExportFeature(deps) {
  const { $, api, state, status, notify, withButtonBusy,
    captureNavigationContext, isNavigationContextCurrent } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  function collectOptions(action) {
    const preset = $("exportPreset")?.value || "";
    const presetDefaults = EXPORT_PRESETS[preset] || {};
    const mode = $("exportMode")?.value || presetDefaults.mode || "accepted";
    const payload = {
      branch_uid: state.branch,
      action,
      format: $("exportFormat")?.value || presetDefaults.format || "md",
      mode,
      include_titles: $("exportIncludeTitles")?.checked ?? true,
      mark_missing: $("exportMarkMissing")?.checked ?? false,
      expand_mentions: $("exportExpandMentions")?.checked ?? false,
      include_provenance: $("exportIncludeProvenance")?.checked ?? false,
    };
    if (preset) payload.preset = preset;
    // Scope follows the current Navigator target (mode isolation preserved):
    // a selected Chapter narrows manuscript modes; a Freeform document
    // narrows freeform mode. No target = whole branch/story.
    if (mode === "freeform" && state.targetType === "freeform" && state.targetUid) {
      payload.document_uid = state.targetUid;
    } else if (mode !== "freeform" && state.targetType === "chapter" && state.targetUid) {
      payload.chapter_uid = state.targetUid;
    }
    return payload;
  }

  function applyPresetDefaults() {
    const preset = EXPORT_PRESETS[$("exportPreset")?.value || ""];
    if (!preset) return;
    if ($("exportFormat")) $("exportFormat").value = preset.format;
    if ($("exportMode")) $("exportMode").value = preset.mode;
    if ($("exportIncludeTitles")) $("exportIncludeTitles").checked = preset.include_titles;
    if ($("exportMarkMissing")) $("exportMarkMissing").checked = preset.mark_missing;
    if ($("exportExpandMentions")) $("exportExpandMentions").checked = preset.expand_mentions;
    if ($("exportIncludeProvenance")) $("exportIncludeProvenance").checked = preset.include_provenance;
  }

  function renderPreview(markdown) {
    const out = $("exportPreviewOutput");
    if (!out) return;
    out.replaceChildren();
    const source = String(markdown || "");
    if (!source.trim()) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = t("navigator.export.emptyPreview", "Nothing to export yet.");
      out.appendChild(empty);
      return;
    }
    try {
      // Fail-closed: renderMarkdownFragment throws when marked/DOMPurify are
      // unavailable or the text exceeds the preview size guard. The preview
      // degrades to a note; the server download is unaffected.
      out.appendChild(renderMarkdownFragment(source));
    } catch (e) {
      const note = document.createElement("div");
      note.className = "empty";
      note.textContent = t("navigator.export.previewFailed",
        "Markdown preview unavailable (the download still works).");
      out.appendChild(note);
    }
  }

  async function previewExport() {
    if (!state.branch) {
      notify(t("navigator.export.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const context = captureNavigationContext(state);
    const result = await api("/api/export", collectOptions("preview"));
    if (!isNavigationContextCurrent(state, context)) return;
    const preview = result.preview || {};
    renderPreview(preview.markdown ?? preview.text ?? "");
    const missing = Number(result.export?.missing_count || 0);
    status("exportStatus", missing > 0
      ? t("navigator.export.readyMissing", "Compiled · {count} missing target(s)", { count: missing })
      : t("navigator.export.ready", "Compiled"));
  }

  function downloadFilename(disposition, fallback) {
    const encoded = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(disposition || "");
    if (encoded) {
      try { return decodeURIComponent(encoded[1].replace(/^"|"$/g, "")); } catch { /* fall through */ }
    }
    const plain = /filename="([^"]+)"/i.exec(disposition || "");
    return plain ? plain[1] : fallback;
  }

  async function downloadExport() {
    if (!state.branch) {
      notify(t("navigator.export.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const payload = collectOptions("download");
    const response = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": payload.format },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      let message = "HTTP " + response.status;
      try {
        const data = await response.json();
        message = data?.error?.message || data?.error || message;
      } catch { /* keep status text */ }
      throw new Error(message);
    }
    const blob = await response.blob();
    const ext = payload.include_provenance && payload.format !== "epub" ? "zip" : payload.format;
    const filename = downloadFilename(response.headers.get("Content-Disposition"),
      "novelforge-export." + ext);
    const typed = blob.type ? blob : new Blob([blob], { type: EXPORT_MIME[ext] || blob.type });
    const url = URL.createObjectURL(typed);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    const done = t("navigator.export.downloaded", "Downloaded {name}", { name: filename });
    status("exportStatus", done);
    notify(done);
  }

  async function runPreview() {
    try { await previewExport(); } catch (e) { status("exportStatus", e.message, true); notify(e.message, true); }
  }

  async function runDownload() {
    try { await downloadExport(); } catch (e) { status("exportStatus", e.message, true); notify(e.message, true); }
  }

  function bind() {
    const preset = $("exportPreset");
    if (preset) preset.addEventListener("change", applyPresetDefaults);
    const previewBtn = $("exportPreview");
    const downloadBtn = $("exportDownload");
    if (previewBtn) {
      previewBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("exportPreview", runPreview);
        else runPreview();
      });
    }
    if (downloadBtn) {
      downloadBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("exportDownload", runDownload);
        else runDownload();
      });
    }
  }

  function refresh() {
    // Options are read live from the form at click time; nothing is cached.
    // Kept for the standardized feature-module alias contract.
  }

  return { bind, refresh, collectOptions, previewExport, downloadExport };
}
