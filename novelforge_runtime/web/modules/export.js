// Compile/Export feature module (Phase 6 slice 3). Read-only server compile:
// the browser only picks preset/format/mode/flags, renders the Markdown
// preview through the fail-closed markdown.js renderer and downloads the
// server-rendered bytes as a Blob. No manuscript/Canon state changes here.
import { renderMarkdownFragment } from "./markdown.js";

// Module-level HTML escaper for safe DOM construction
const escHtml = (value) => String(value ?? "")
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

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
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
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
    // The editor POV input is the existing authoritative user selection.
    // Never fall back to a branch-wide or omniscient audience.
    const pov = $("generatePov")?.value?.trim();
    if (!pov) throw new Error(t("navigator.export.povRequired", "Select a narrative POV before exporting."));
    const payload = {
      branch_uid: state.branch,
      pov_char: pov,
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

  // p. 304 tail: manuscript statistics as a compile-gap preview over the
  // accepted text (server-side aggregates; read-only, no state change).
  async function loadStats() {
    const host = $("exportStatsOutput");
    if (!host) return;
    const context = captureNavigationContext(state);
    if (!context.branch) throw new Error(t("navigator.export.statsNoBranch", "Select a branch first"));
    const d = await api("/api/stats/manuscript?branch_uid=" + encodeURIComponent(context.branch));
    if (!isNavigationContextCurrent(state, context)) return;
    const stats = d.stats || {};
    const totals = stats.totals || {};
    const chapters = stats.chapters || [];
    const parts = [];
    parts.push('<div class="item"><b>' + escHtml(t("navigator.export.statsTotals", "Branch totals")) +
      '</b><p class="muted">' + escHtml(t("navigator.export.statsTotalsLine",
        "{words} words · {sentences} sentences · {accepted}/{scenes} scenes accepted · {gaps} gaps",
        { words: totals.words ?? 0, sentences: totals.sentences ?? 0,
          accepted: totals.accepted_scenes ?? 0, scenes: totals.scenes ?? 0,
          gaps: totals.gap_scenes ?? 0 })) + '</p>'
      + ((totals.draft_scenes ?? 0) > 0
        ? '<p class="muted">' + escHtml(t("navigator.export.statsDraftTotalsLine",
            "{drafts} scenes have drafts · {diverged} differ from accepted",
            { drafts: totals.draft_scenes ?? 0, diverged: totals.draft_diverged_scenes ?? 0 })) + '</p>'
        : '')
      + '</div>');
    for (const chapter of chapters) {
      const gaps = (chapter.scenes || []).filter(s => !s.has_accepted)
        .map(s => escHtml(s.title || s.scene_uid));
      parts.push('<div class="item"><b>' + escHtml(chapter.chapter_title || chapter.chapter_uid) +
        '</b><p class="muted">' + escHtml(chapter.words ?? 0) + " " +
        escHtml(t("navigator.export.statsWords", "words")) + "</p>" +
        (gaps.length
          ? '<p class="muted">' + escHtml(t("navigator.export.statsGaps", "Compile gaps")) +
            ": " + gaps.join(" · ") + "</p>"
          : "") + "</div>");
    }

    const matrixRows = [];
    for (const chapter of chapters) {
      for (const scene of (chapter.scenes || [])) {
        const latest = scene.latest_draft || null;
        const latestStatus = latest ? String(latest.status || "") : "";
        const latestWords = latest ? Number(latest.words || 0) : 0;
        const differs = !!(latest && latest.differs_from_accepted);
        matrixRows.push('<tr>'
          + '<td>' + escHtml(chapter.chapter_title || chapter.chapter_uid) + '</td>'
          + '<td>' + escHtml(scene.title || scene.scene_uid) + '</td>'
          + '<td>' + escHtml(scene.has_accepted ? t("common.yes", "yes") : t("common.no", "no")) + '</td>'
          + '<td>' + escHtml(String(scene.words ?? 0)) + '</td>'
          + '<td>' + escHtml(latestStatus || "—") + '</td>'
          + '<td>' + escHtml(latest ? String(latestWords) : "—") + '</td>'
          + '<td>' + escHtml(differs ? t("common.yes", "yes") : t("common.no", "no")) + '</td>'
          + '</tr>');
      }
    }
    if (matrixRows.length) {
      parts.push('<details class="advanced-details"><summary>' + escHtml(t("navigator.export.statsMatrixTitle", "Accepted vs draft matrix (author view)")) + '</summary>'
        + '<p class="muted">' + escHtml(t("navigator.export.statsMatrixHint", "Authoring view only. Compile/export still uses accepted narrative text and POV/ACL rules.")) + '</p>'
        + '<div class="stats-matrix-wrap"><table class="stats-matrix-table"><thead><tr>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixChapter", "Chapter")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixScene", "Scene")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixAccepted", "Accepted")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixAcceptedWords", "Accepted words")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixLatestStatus", "Latest draft")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixLatestWords", "Latest words")) + '</th>'
        + '<th scope="col">' + escHtml(t("navigator.export.statsMatrixDiffers", "Differs")) + '</th>'
        + '</tr></thead><tbody>' + matrixRows.join("") + '</tbody></table></div></details>');
    }
    host.innerHTML = parts.join("");
  }

  // Stage 6.2: Pre-compile alias preview — scan manuscript for @mentions and show
  // what would be expanded on export. Read-only; no server mutation.
  async function runAliasPreview() {
    try {
      if (!state.branch) throw new Error(t("navigator.export.selectBranchFirst", "Select a branch first."));
      const pov = $("generatePov")?.value?.trim();
      if (!pov) throw new Error(t("navigator.export.povRequired", "Select a narrative POV before exporting."));
      status("exportStatus", t("navigator.export.aliasPreviewLoading", "Scanning manuscript for @mentions…"));
      // Fetch the continuity index for alias resolution
      const idxResp = await api("/api/continuity/index?branch_uid=" + encodeURIComponent(state.branch));
      const idx = idxResp?.index || {};
      const charMap = {};
      for (const item of idx.characters || []) {
        charMap[item.id] = { label: item.label || item.id, refs: item.source_refs || [] };
      }
      for (const item of idx.locations || []) {
        charMap[item.id] = { label: item.label || item.id, refs: item.source_refs || [] };
      }
      // Fetch manuscript stats to get scene list
      const statsResp = await api("/api/stats/manuscript?branch_uid=" + encodeURIComponent(state.branch));
      const chapters = statsResp?.stats?.chapters || [];
      let totalMentions = 0;
      let resolvedMentions = 0;
      const unresolved = [];
      const sceneDetails = [];
      for (const chapter of chapters) {
        for (const scene of chapter.scenes || []) {
          if (!scene.has_accepted) continue;
          const sceneUid = scene.scene_uid;
          const sceneTitle = scene.title || sceneUid;
          const sceneResp = await api("/api/writing/details?branch_uid=" + encodeURIComponent(state.branch)
            + "&target_type=scene&target_uid=" + encodeURIComponent(sceneUid));
          // Get accepted draft content via accepted_draft_uid
          const acceptedDraftUid = sceneResp?.details?.state?.accepted_draft_uid;
          let content = "";
          if (acceptedDraftUid) {
            const draftResp = await api("/api/drafts?branch_uid=" + encodeURIComponent(state.branch)
              + "&target_type=scene&target_uid=" + encodeURIComponent(sceneUid));
            const drafts = draftResp?.drafts || [];
            const acceptedDraft = drafts.find(d => d.draft_uid === acceptedDraftUid && d.status === "accepted");
            content = acceptedDraft?.content || "";
          }
          const mentionMatches = content.match(/@([\w_]+)/g) || [];
          const sceneMentions = [];
          for (const match of mentionMatches) {
            totalMentions++;
            const ref = match.slice(1);
            const entity = charMap[ref];
            if (entity) {
              resolvedMentions++;
              sceneMentions.push({ mention: match, resolved: true, label: entity.label, id: ref });
            } else {
              sceneMentions.push({ mention: match, resolved: false, label: "—", id: ref });
              unresolved.push({ scene: sceneTitle, sceneUid, mention: match });
            }
          }
          if (sceneMentions.length) {
            sceneDetails.push({ sceneUid, sceneTitle, mentions: sceneMentions });
          }
        }
      }
      // Render preview
      const host = $("exportPreviewOutput");
      if (!host) return;
      const parts = [];
      parts.push('<div class="item"><b>' + escHtml(t("navigator.export.aliasPreviewTitle", "Pre-compile alias preview")) + '</b></div>');
      parts.push('<div class="item"><b>' + escHtml(t("navigator.export.aliasPreviewSummary", "Total @mentions: {total} · Resolved: {resolved} · Unresolved: {unresolved}", { total: totalMentions, resolved: resolvedMentions, unresolved: unresolved.length })) + '</b></div>');
      if (unresolved.length) {
        parts.push('<h4>' + escHtml(t("navigator.export.aliasPreviewUnresolved", "Unresolved @mentions")) + '</h4>');
        parts.push('<ul>');
        for (const u of unresolved.slice(0, 50)) {
          parts.push('<li><code>' + escHtml(u.mention) + '</code> — ' + escHtml(u.scene) + ' (' + escHtml(u.sceneUid) + ')</li>');
        }
        if (unresolved.length > 50) parts.push('<li class="muted">' + escHtml(t("navigator.export.aliasPreviewMore", "... and {count} more", { count: unresolved.length - 50 })) + '</li>');
        parts.push('</ul>');
      }
      if (sceneDetails.length) {
        parts.push('<h4>' + escHtml(t("navigator.export.aliasPreviewScenes", "Scenes with @mentions")) + '</h4>');
        for (const sd of sceneDetails.slice(0, 20)) {
          parts.push('<details><summary>' + escHtml(sd.sceneTitle) + ' (' + escHtml(sd.sceneUid) + ')</summary>');
          parts.push('<ul>');
          for (const m of sd.mentions) {
            const cls = m.resolved ? 'ok' : 'err';
            parts.push('<li><code>' + escHtml(m.mention) + '</code> <span class="' + cls + '">' + escHtml(m.resolved ? '→ ' + m.label + ' (' + m.id + ')' : 'UNRESOLVED') + '</span></li>');
          }
          parts.push('</ul></details>');
        }
        if (sceneDetails.length > 20) parts.push('<p class="muted">' + escHtml(t("navigator.export.aliasPreviewMoreScenes", "... and {count} more scenes", { count: sceneDetails.length - 20 })) + '</p>');
      }
      host.innerHTML = parts.join("");
      status("exportStatus", t("navigator.export.aliasPreviewDone", "Alias preview complete. Compile/export unchanged."));
    } catch (e) {
      status("exportStatus", e.message, true);
      notify(e.message, true);
    }
  }

  async function runStats() {
    try { await loadStats(); } catch (e) { status("exportStatus", e.message, true); notify(e.message, true); }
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
    const statsBtn = $("exportStats");
    const aliasPreviewBtn = $("exportAliasPreview");
    if (aliasPreviewBtn) {
      aliasPreviewBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("exportAliasPreview", runAliasPreview);
        else runAliasPreview();
      });
    }
    if (statsBtn) {
      statsBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("exportStats", runStats);
        else runStats();
      });
    }
  }

  function refresh() {
    // Options are read live from the form at click time; nothing is cached.
    // Kept for the standardized feature-module alias contract.
  }

  return { bind, refresh, collectOptions, previewExport, downloadExport };
}
