// Style & Policy Controls — Narrative style, Module profile, Continuity filter
// Extracted from app.js to separate declarative configuration controllers.

export function createStylePolicyControls({ $, api, state, notify, askConfirm, getProjectMetadata, parseMetadata, loadHierarchy }) {
  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  // ============================================================================
  // Narrative Style & Genre (3B)
  // ============================================================================
  const NARRATIVE_STYLE_STORAGE_KEY = "nf_narrative_style_controls_v1";

  function _narrativeStyleText(key, fallback) { return t(key, fallback); }

  function _setNarrativeStyleSource(source) {
    const el = $("narrativeStyleSource");
    if (el) el.textContent = source === "device" ? _narrativeStyleText("editor.generate.narrativeSourceLocal", "Source: local (device)")
      : source === "project" ? _narrativeStyleText("editor.generate.narrativeSourceProject", "Source: project")
      : source === "branch" ? _narrativeStyleText("editor.generate.narrativeSourceBranch", "Source: branch")
      : source === "scene" ? _narrativeStyleText("editor.generate.narrativeSourceScene", "Source: scene override")
      : source === "chapter" ? _narrativeStyleText("editor.generate.narrativeSourceChapter", "Source: chapter override")
      : _narrativeStyleText("editor.generate.narrativeSourceNone", "Source: none");
  }

  function _applyNarrativeStyleSettings(settings) {
    if (!settings) {
      const host = $("narrativeStyleControls");
      if (!host) return;
      const defaults = {
        enabled: false,
        style_id: "",
        genre_id: "",
        tone_id: "",
        custom_instruction: "",
        intensity: 50,
        dimensions: {}
      };
      settings = defaults;
    }
    const { enabled, style_id, genre_id, tone_id, custom_instruction, intensity, dimensions } = settings;
    if ($("narrativeEnabled")) $("narrativeEnabled").checked = !!enabled;
    if (style_id) { const sel = $("narrativeStyle"); if (sel) sel.value = style_id; }
    if (genre_id) { const sel = $("narrativeGenre"); if (sel) sel.value = genre_id; }
    if (tone_id) { const sel = $("narrativeTone"); if (sel) sel.value = tone_id; }
    if ($("narrativeCustom")) $("narrativeCustom").value = custom_instruction || "";
    if ($("narrativeIntensity")) {
      $("narrativeIntensity").value = Number.isFinite(intensity) ? intensity : 50;
      const v = $("narrativeIntensityValue"); if (v) v.textContent = $("narrativeIntensity").value;
    }
    if (dimensions && typeof dimensions === "object") {
      for (const [dim, val] of Object.entries(dimensions)) {
        const node = document.querySelector(`[data-style-dimension="${dim}"]`);
        if (node) node.value = Number(val);
      }
    }
    const host = $("narrativeStyleControls");
    if (host) {
      const counter = $("narrativeCustomCount");
      const el = $("narrativeCustom");
      if (el && counter) counter.textContent = String((el.value || "").length) + " / 1200";
    }
  }

  function refreshNarrativeStylePanel() {
    try {
      const meta = getProjectMetadata(state);
      const branchUid = state?.branch || null;
      const targetType = state?.targetType || null;
      const targetUid = state?.targetUid || null;
      const hierarchy = state?.hierarchyCache || state?.hierarchy || {};

      // Priority: local override > scene > chapter > branch > project
      let applied = null;
      let source = "none";

      // 1) Local device override
      try {
        const raw = localStorage.getItem(NARRATIVE_STYLE_STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && typeof parsed === "object") {
            applied = parsed;
            source = "device";
          }
        }
      } catch {}

      // 2) Scene override
      if (!applied && targetType === "scene" && targetUid) {
        const scene = (hierarchy.scenes || []).find(s => s && s.scene_uid === targetUid);
        let smeta = scene?.metadata;
        if (typeof smeta === "string") { try { smeta = JSON.parse(smeta); } catch { smeta = {}; } }
        if (smeta && typeof smeta === "object" && !Array.isArray(smeta) && smeta.narrative_style) {
          applied = smeta.narrative_style;
          source = "scene";
        }
      }

      // 3) Chapter override
      if (!applied && (targetType === "chapter" || targetType === "scene") && targetUid) {
        let chapterUid = null;
        if (targetType === "chapter") chapterUid = targetUid;
        else {
          const scene = (hierarchy.scenes || []).find(s => s && s.scene_uid === targetUid);
          chapterUid = scene?.chapter_uid || null;
        }
        if (chapterUid) {
          const chapter = (hierarchy.chapters || []).find(c => c && c.chapter_uid === chapterUid);
          let cmeta = chapter?.metadata;
          if (typeof cmeta === "string") { try { cmeta = JSON.parse(cmeta); } catch { cmeta = {}; } }
          if (cmeta && typeof cmeta === "object" && !Array.isArray(cmeta) && cmeta.narrative_style) {
            applied = cmeta.narrative_style;
            source = "chapter";
          }
        }
      }

      // 4) Branch override
      if (!applied && branchUid) {
        const meta2 = getProjectMetadata(state);
        const map = (meta2.narrative_style_by_branch && typeof meta2.narrative_style_by_branch === "object" && !Array.isArray(meta2.narrative_style_by_branch)) ? meta2.narrative_style_by_branch : {};
        if (map[branchUid]) {
          applied = map[branchUid];
          source = "branch";
        }
      }

      // 5) Project default
      if (!applied) {
        const meta2 = getProjectMetadata(state);
        if (meta2.narrative_style && typeof meta2.narrative_style === "object") {
          applied = meta2.narrative_style;
          source = "project";
        }
      }

      _applyNarrativeStyleSettings(applied);
      _setNarrativeStyleSource(source);
    } catch {}
  }

  // Custom named narrative style presets (3B)
  let _nsPresets = [];
  let _nsPresetSelectedUid = "";

  function _nsPresetStatus(msg) { const el = $("narrativeStyleStatus"); if (el) el.textContent = msg; }
  function _nsPresetNameInput() { return $("narrativeStylePresetName"); }

  function _renderNarrativeStylePresetSelect() {
    const sel = $("narrativeStylePresetSelect");
    if (!sel) return;
    const keep = _nsPresetSelectedUid;
    while (sel.options.length > 1) sel.remove(1);
    for (const p of _nsPresets) {
      if (!p || typeof p !== "object") continue;
      const opt = document.createElement("option");
      opt.value = String(p.uid || "");
      opt.textContent = String(p.name || p.uid || "Preset");
      sel.appendChild(opt);
    }
    sel.value = keep && _nsPresets.some(p => p && p.uid === keep) ? keep : "";
    _nsPresetSelectedUid = sel.value;
  }

  async function refreshNarrativeStylePresets(selectUid) {
    try {
      const data = await api("/api/narrative-style-presets/list", {});
      const list = Array.isArray(data?.presets) ? data.presets : (Array.isArray(data?.result) ? data.result : []);
      _nsPresets = list.filter(p => p && typeof p === "object" && typeof p.uid === "string");
      if (typeof selectUid === "string") _nsPresetSelectedUid = selectUid;
      _renderNarrativeStylePresetSelect();
    } catch (e) {
      // no-op: presets are optional
    }
  }

  function _selectedNarrativeStylePreset() {
    const uid = _nsPresetSelectedUid || $("narrativeStylePresetSelect")?.value || "";
    return _nsPresets.find(p => p && p.uid === uid) || null;
  }

  function _renderNarrativeStylePreview(preview) {
    const box = $("narrativeStylePreview");
    if (!box) return;
    box.replaceChildren();
    if (!preview || typeof preview !== "object") return;
    const addLine = (label, value) => {
      const row = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = String(label || "") + ": ";
      row.appendChild(b);
      row.appendChild(document.createTextNode(String(value ?? "")));
      box.appendChild(row);
    };
    const addBlock = (label, value) => {
      if (!value) return;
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
    addLine(_narrativeStyleText("editor.generate.narrativePreviewTokens", "Narrative guidance (approx.)"), `≈${est} tokens (${Number(preview.char_count || 0)} chars)`);
    if (before != null) {
      addLine(_narrativeStyleText("editor.generate.narrativePreviewBudget", "Context budget comparison"), `${_narrativeStyleText("editor.generate.narrativePreviewBefore", "before")}: ${before} / ${_narrativeStyleText("editor.generate.narrativePreviewAfter", "after with guidance")}: ${after} (${_narrativeStyleText("editor.generate.narrativePreviewApprox", "approx., chars/4")})`);
    }
    const badge = $("tokenBudgetBadge");
    if (badge && !badge.hidden && badge.textContent) {
      addLine(_narrativeStyleText("editor.generate.narrativePreviewCurrentContext", "Current context preview"), badge.textContent);
    }

    const prio = Array.isArray(preview.priority_order) ? preview.priority_order : [];
    if (prio.length) {
      addLine(_narrativeStyleText("editor.generate.narrativePreviewPriority", "Priority"), prio.join(" > "));
    }
    if (preview.budget_note) {
      addLine(_narrativeStyleText("editor.generate.narrativePreviewNote", "Note"), String(preview.budget_note));
    }

    const conflicts = Array.isArray(preview.conflicts) ? preview.conflicts : [];
    const conflictsTitle = document.createElement("div");
    const cb = document.createElement("strong");
    cb.textContent = _narrativeStyleText("editor.generate.narrativePreviewConflicts", "Conflicts / warnings") + ": ";
    conflictsTitle.appendChild(cb);
    conflictsTitle.appendChild(document.createTextNode(conflicts.length ? String(conflicts.length) : _narrativeStyleText("editor.generate.narrativePreviewNoConflicts", "none")));
    box.appendChild(conflictsTitle);
    for (const c of conflicts) {
      if (!c || typeof c !== "object") continue;
      const item = document.createElement("div");
      item.textContent = `[${String(c.severity || "info")}] ${String(c.code || "conflict")}: ${String(c.message || "")}`;
      box.appendChild(item);
    }

    const mapping = (preview.mapping && typeof preview.mapping === "object") ? preview.mapping : null;
    if (mapping) {
      const m = document.createElement("div");
      const mb = document.createElement("strong");
      mb.textContent = _narrativeStyleText("editor.generate.narrativePreviewMapping", "Module mapping (advisory, not wired)") + ": ";
      m.appendChild(mb);
      const parts = [];
      if (mapping.genre && typeof mapping.genre === "object") {
        const rec = Array.isArray(mapping.genre.recommended) ? mapping.genre.recommended.join(", ") : "";
        parts.push(`genre -> ${rec}${mapping.genre.note ? ` (${mapping.genre.note})` : ""}`);
      }
      if (mapping.style && typeof mapping.style === "object") {
        const rec = Array.isArray(mapping.style.recommended) ? mapping.style.recommended.join(", ") : "";
        parts.push(`style -> ${rec}${mapping.style.note ? ` (${mapping.style.note})` : ""}`);
      }
      if (!parts.length) parts.push(_narrativeStyleText("editor.generate.narrativePreviewNoMapping", "no genre/style mapping for current selection"));
      if (mapping.note) parts.push(String(mapping.note));
      m.appendChild(document.createTextNode(parts.join(" | ")));
      box.appendChild(m);
    }

    addBlock(_narrativeStyleText("editor.generate.narrativePreviewGuidance", "Guidance preview"), preview.guidance_text || _narrativeStyleText("editor.generate.narrativePreviewEmpty", "(no narrative guidance)"));
  }

  function bindNarrativeStyleControls() {
    const host = $("narrativeStyleControls");
    if (!host) return;
    refreshNarrativeStylePanel();

    const updateCustomCount = () => {
      const el = $("narrativeCustom");
      const counter = $("narrativeCustomCount");
      if (el && counter) counter.textContent = String((el.value || "").length) + " / 1200";
    };
    updateCustomCount();
    $("narrativeCustom")?.addEventListener("input", updateCustomCount);

    const save = () => {
      const value = {
        enabled: $("narrativeEnabled")?.checked ?? false,
        style_id: $("narrativeStyle")?.value || "",
        genre_id: $("narrativeGenre")?.value || "",
        tone_id: $("narrativeTone")?.value || "",
        custom_instruction: $("narrativeCustom")?.value || "",
        intensity: Number($("narrativeIntensity")?.value ?? 50),
        dimensions: Object.fromEntries([...document.querySelectorAll("[data-style-dimension]")]
          .map(node => [node.dataset.styleDimension, Number(node.value)]))
      };
      try { localStorage.setItem(NARRATIVE_STYLE_STORAGE_KEY, JSON.stringify(value)); } catch {}
      _setNarrativeStyleSource("device");
      const statusEl = $("narrativeStyleStatus"); if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeSaved", "Saved on this device");
      updateCustomCount();
    };

    host.querySelectorAll("select,input,textarea").forEach(node => {
      node.addEventListener("change", save);
      if (node.type === "range") node.addEventListener("input", () => {
        if (node.id === "narrativeIntensity") {
          const el = $("narrativeIntensityValue");
          if (el) el.textContent = node.value;
        }
        save();
      });
    });

    $("resetNarrativeStyle")?.addEventListener("click", () => {
      try { localStorage.removeItem(NARRATIVE_STYLE_STORAGE_KEY); } catch {}
      refreshNarrativeStylePanel();
      const statusEl = $("narrativeStyleStatus"); if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeReset", "Reset");
    });

    $("saveNarrativeStyleScope")?.addEventListener("click", async () => {
      const statusEl = $("narrativeStyleStatus");
      const btn = $("saveNarrativeStyleScope");
      const scope = $("narrativeScopeSelect")?.value || "project";
      const branchUid = state?.branch || null;
      const targetType = state?.targetType || null;
      const targetUid = state?.targetUid || null;
      const payloadSettings = getNarrativeStyleSettings();
      if (!branchUid) { if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeSaveScopeFailed", "Could not save to scope"); return; }
      if (scope === "scene" && targetType !== "scene") { if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeSaveScopeFailed", "Could not save to scope"); return; }
      if (scope === "chapter" && !(targetType === "chapter" || targetType === "scene")) { if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeSaveScopeFailed", "Could not save to scope"); return; }
      if (btn) btn.disabled = true;
      try {
        const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
        if (scope === "project") {
          await api("/api/project/metadata", { branch_uid: branchUid, expected_version: version, fields: { narrative_style: payloadSettings } });
        } else if (scope === "branch") {
          const meta = getProjectMetadata(state);
          const byBranch = (meta.narrative_style_by_branch && typeof meta.narrative_style_by_branch === "object" && !Array.isArray(meta.narrative_style_by_branch)) ? { ...meta.narrative_style_by_branch } : {};
          if (payloadSettings === null) delete byBranch[branchUid]; else byBranch[branchUid] = payloadSettings;
          await api("/api/project/metadata", { branch_uid: branchUid, expected_version: version, fields: { narrative_style_by_branch: byBranch } });
        } else if (scope === "scene") {
          await api("/api/writing/save", { branch_uid: branchUid, target_type: "scene", target_uid: targetUid, action: "narrative_style", narrative_style: payloadSettings, expected_version: version });
        } else if (scope === "chapter") {
          let chapterUid = (targetType === "chapter") ? targetUid : null;
          if (targetType === "scene") {
            const h = state?.hierarchyCache || state?.hierarchy || {};
            const scene = (h.scenes || []).find(s => s && s.scene_uid === targetUid) || null;
            chapterUid = scene?.chapter_uid || null;
          }
          if (!chapterUid) throw new Error("No chapter target");
          await api("/api/writing/save", { branch_uid: branchUid, target_type: "chapter", target_uid: chapterUid, action: "narrative_style", narrative_style: payloadSettings, expected_version: version });
        }
        try { await loadHierarchy(); } catch {}
        try { localStorage.removeItem(NARRATIVE_STYLE_STORAGE_KEY); } catch {}
        refreshNarrativeStylePanel();
        const scopeLabel = _narrativeStyleText("editor.generate.narrativeScope" + scope.charAt(0).toUpperCase() + scope.slice(1), scope);
        const msg = _narrativeStyleText("editor.generate.narrativeSavedScope", "Saved to {scope}").replace("{scope}", scopeLabel);
        if (statusEl) statusEl.textContent = msg;
      } catch (e) {
        if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativeSaveScopeFailed", "Could not save to scope") + (e?.message ? ": " + e.message : "");
        notify(e.message, true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    // Preset handlers
    $("narrativeStylePresetSelect")?.addEventListener("change", () => {
      const sel = $("narrativeStylePresetSelect");
      _nsPresetSelectedUid = sel?.value || "";
      const preset = _selectedNarrativeStylePreset();
      if (preset && preset.settings && typeof preset.settings === "object") {
        _applyNarrativeStyleSettings(preset.settings);
        const ni = _nsPresetNameInput();
        if (ni) ni.value = String(preset.name || "");
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetApplied", "Preset applied"));
      } else {
        const ni = _nsPresetNameInput();
        if (ni && !_nsPresetSelectedUid) ni.value = "";
      }
    });

    $("saveNarrativeStylePreset")?.addEventListener("click", async () => {
      const btn = $("saveNarrativeStylePreset");
      const name = (_nsPresetNameInput()?.value || "").trim();
      if (!name) {
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNameRequired", "Preset name is required"));
        return;
      }
      const settings = getNarrativeStyleSettings() || { enabled: false };
      const selected = _selectedNarrativeStylePreset();
      const payload = { name, settings };
      if (selected && selected.uid) {
        payload.uid = selected.uid;
        payload.base_revision = Number(selected.revision || 1);
      }
      if (btn) btn.disabled = true;
      try {
        const data = await api("/api/narrative-style-presets/save", payload);
        const saved = data?.preset || null;
        await refreshNarrativeStylePresets(saved?.uid || "");
        if (saved?.name && _nsPresetNameInput()) _nsPresetNameInput().value = String(saved.name);
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetSaved", "Preset saved"));
      } catch (e) {
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetSaveFailed", "Could not save preset") + (e?.message ? ": " + e.message : ""));
        notify(e.message, true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    $("deleteNarrativeStylePreset")?.addEventListener("click", async () => {
      const selected = _selectedNarrativeStylePreset();
      if (!selected) { _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNoneSelected", "No preset selected")); return; }
      const name = String(selected.name || selected.uid || "preset");
      const ok = await askConfirm({
        title: _narrativeStyleText("editor.generate.narrativePresetDelete", "Delete"),
        message: _narrativeStyleText("editor.generate.narrativePresetDeleteConfirm", "Delete preset?") + "\n" + name,
      });
      if (!ok) return;
      const btn = $("deleteNarrativeStylePreset");
      if (btn) btn.disabled = true;
      try {
        await api("/api/narrative-style-presets/delete", { uid: selected.uid });
        _nsPresetSelectedUid = "";
        if (_nsPresetNameInput()) _nsPresetNameInput().value = "";
        await refreshNarrativeStylePresets("");
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetDeleted", "Preset deleted"));
      } catch (e) {
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetDeleteFailed", "Could not delete preset") + (e?.message ? ": " + e.message : ""));
        notify(e.message, true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    $("exportNarrativeStylePreset")?.addEventListener("click", async () => {
      const selected = _selectedNarrativeStylePreset();
      if (!selected) { _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetNoneSelected", "No preset selected")); return; }
      try {
        const data = await api("/api/narrative-style-presets/export", { uid: selected.uid });
        const payload = data?.export || data;
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        const safeName = String(selected.name || "narrative-style-preset").replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 64) || "narrative-style-preset";
        a.href = URL.createObjectURL(blob);
        a.download = safeName + ".json";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetExported", "Preset exported"));
      } catch (e) {
        _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetExportFailed", "Could not export preset") + (e?.message ? ": " + e.message : ""));
        notify(e.message, true);
      }
    });

    $("importNarrativeStylePreset")?.addEventListener("click", () => {
      const input = document.createElement("input");
      input.type = "file";
      input.accept = "application/json,.json";
      input.addEventListener("change", async () => {
        const file = input.files && input.files[0];
        if (!file) return;
        try {
          const text = await file.text();
          const raw = JSON.parse(text);
          if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("Invalid preset file");
          const allowedTop = new Set(["format", "preset"]);
          const clean = Object.create(null);
          for (const k of Object.keys(raw)) {
            if (allowedTop.has(k)) clean[k] = raw[k];
          }
          const payload = JSON.parse(JSON.stringify(clean));
          let data;
          try {
            data = await api("/api/narrative-style-presets/import", { payload, overwrite: false });
          } catch (err) {
            const msg = String(err?.message || "");
            if (msg.includes("preset uid already exists")) {
              const ok = await askConfirm({
                title: _narrativeStyleText("editor.generate.narrativePresetImport", "Import"),
                message: _narrativeStyleText("editor.generate.narrativePresetOverwriteConfirm", "A preset with this ID already exists. Overwrite it?"),
              });
              if (!ok) throw err;
              data = await api("/api/narrative-style-presets/import", { payload, overwrite: true });
            } else {
              throw err;
            }
          }
          const imported = data?.preset || null;
          await refreshNarrativeStylePresets(imported?.uid || "");
          if (imported?.name && _nsPresetNameInput()) _nsPresetNameInput().value = String(imported.name);
          _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetImported", "Preset imported"));
        } catch (e) {
          _nsPresetStatus(_narrativeStyleText("editor.generate.narrativePresetImportFailed", "Could not import preset") + (e?.message ? ": " + e.message : ""));
          notify(e.message, true);
        }
      }, { once: true });
      input.click();
    });

    $("previewNarrativeStyle")?.addEventListener("click", async () => {
      const btn = $("previewNarrativeStyle");
      const statusEl = $("narrativeStyleStatus");
      if (btn) btn.disabled = true;
      try {
        const settings = getNarrativeStyleSettings();
        const mode = $("mode")?.value || null;
        const pov = $("generatePov")?.value || $("metaPov")?.value || null;
        const data = await api("/api/narrative-style/preview", { settings, mode, pov_char: pov });
        _renderNarrativeStylePreview(data?.preview || null);
        if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativePreviewReady", "Preview updated");
      } catch (e) {
        if (statusEl) statusEl.textContent = _narrativeStyleText("editor.generate.narrativePreviewFailed", "Preview failed") + (e?.message ? ": " + e.message : "");
        notify(e.message, true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    // Initial load
    refreshNarrativeStylePresets().catch(() => {});
  }

  // ============================================================================
  // Module Profile (3C advisory)
  // ============================================================================
  const MODULE_POLICY_IDS = [
    "context_inspector", "continuity", "timeline", "mentions", "plot_threads",
    "character_arcs", "voice", "pacing", "travel", "lexicon", "graph_analysis"
  ];

  function _modulePolicyText(key, fallback) { return t(key, fallback); }

  function _renderModulePolicyCheckboxes() {
    const box = $("modulePolicyModules");
    if (!box) return;
    box.replaceChildren();
    for (const id of MODULE_POLICY_IDS) {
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

  function _readModulePolicyPreferences() {
    const prefs = {};
    for (const node of document.querySelectorAll("[data-module-pref]")) {
      const id = node.dataset.modulePref;
      if (!id) continue;
      if (node.checked) prefs[id] = true;
    }
    return prefs;
  }

  function _applyModulePolicySettings(moduleStyle, preferences) {
    const sel = $("modulePolicyStyle");
    if (sel && moduleStyle && Array.from(sel.options).some(o => o.value === moduleStyle)) sel.value = moduleStyle;
    for (const node of document.querySelectorAll("[data-module-pref]")) {
      const id = node.dataset.modulePref;
      node.checked = !!(preferences && typeof preferences === "object" && preferences[id] === true);
    }
  }

  function _renderModulePolicyPreview(preview) {
    const box = $("modulePolicyPreview");
    if (!box) return;
    box.replaceChildren();
    if (!preview || typeof preview !== "object") return;
    const add = (label, value) => {
      const row = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = String(label) + ": ";
      row.appendChild(b);
      row.appendChild(document.createTextNode(String(value ?? "")));
      box.appendChild(row);
    };
    add(_modulePolicyText("editor.generate.moduleProfileStyle", "Module profile"), preview.style || "");
    add(_modulePolicyText("editor.generate.moduleProfileReady", "Ready"), preview.ready ? _modulePolicyText("editor.generate.moduleProfileYes", "yes") : _modulePolicyText("editor.generate.moduleProfileNo", "no"));
    add(_modulePolicyText("editor.generate.moduleProfileBlocking", "Generation blocking"), _modulePolicyText("editor.generate.moduleProfileNoBlocking", "no (advisory preview only)"));
    add(_modulePolicyText("editor.generate.moduleProfileWouldBlock", "Would block if enforced"), preview.would_block_if_enforced ? _modulePolicyText("editor.generate.moduleProfileYes", "yes") : _modulePolicyText("editor.generate.moduleProfileNo", "no"));
    add(_modulePolicyText("editor.generate.moduleProfileMissing", "Missing required"), (preview.missing_required || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone", "none"));
    add(_modulePolicyText("editor.generate.moduleProfileEnabled", "Enabled"), (preview.enabled || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone", "none"));
    add(_modulePolicyText("editor.generate.moduleProfileRecommended", "Recommended"), (preview.recommended || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone", "none"));
    add(_modulePolicyText("editor.generate.moduleProfileInjectableNow", "Injectable now"), (preview.enabled_injectable || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone", "none"));
    add(_modulePolicyText("editor.generate.moduleProfileAvailableNotInjectable", "Available but not injectable yet"), (preview.enabled_available_not_injectable_yet || []).join(", ") || _modulePolicyText("editor.generate.moduleProfileNone", "none"));
    const budget = preview.budget_estimate;
    if (budget && typeof budget === "object") {
      const total = Number(budget.enabled_available_total_tokens || 0);
      const cap = Number(budget.default_cap_tokens || 0);
      const after = Number(budget.estimated_tokens_after_default_cap || 0);
      add(_modulePolicyText("editor.generate.moduleProfileBudgetEstimate", "Planned module-context budget (advisory)"), `${total} tok planned / cap ${cap} tok / after cap ${after} tok`);
    }
    const mods = Array.isArray(preview.modules) ? preview.modules : [];
    if (mods.length) {
      const head = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = _modulePolicyText("editor.generate.moduleProfileModules", "Modules") + ":";
      head.appendChild(b);
      box.appendChild(head);
      for (const m of mods) {
        if (!m || typeof m !== "object") continue;
        const row = document.createElement("div");
        const flags = [];
        if (m.required) flags.push("required");
        if (m.recommended) flags.push("recommended");
        if (m.enabled) flags.push("enabled");
        if (m.available) flags.push("available"); else flags.push("unavailable");
        if (m.injectable) flags.push("injectable"); else flags.push(m.injection_status || "not_injectable");
        const note = m.injection_note ? ` — ${m.injection_note}` : (m.reason ? ` — ${m.reason}` : "");
        row.textContent = `${m.id} [${flags.join(", ")}]${note}`;
        box.appendChild(row);
      }
    }
    const notes = Array.isArray(preview.notes) ? preview.notes : [];
    for (const n of notes) {
      const row = document.createElement("div");
      row.textContent = String(n);
      box.appendChild(row);
    }
  }

  function _renderModuleContextPreview(preview) {
    const box = $("modulePolicyContextPreview");
    if (!box) return;
    box.replaceChildren();
    if (!preview || typeof preview !== "object") return;
    const title = document.createElement("div");
    const b = document.createElement("strong");
    b.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewTitle", "Module context preview (dry-run, NOT injected)");
    title.appendChild(b);
    box.appendChild(title);
    const meta = document.createElement("div");
    const budget = preview.budget || {};
    meta.textContent = `${_modulePolicyText("editor.generate.moduleProfileBudgetEstimate", "Planned module-context budget (advisory)")}: ${Number(budget.estimated_tokens || 0)} / ${Number(budget.cap_tokens_used || 0)} tok`;
    box.appendChild(meta);
    const pre = document.createElement("pre");
    pre.className = "muted";
    pre.style.whiteSpace = "pre-wrap";
    pre.style.margin = "6px 0 0";
    pre.style.fontSize = "11px";
    pre.textContent = String(preview.text || "");
    box.appendChild(pre);
  }

  async function previewModulePolicyAction() {
    const btn = $("previewModulePolicy");
    const statusEl = $("modulePolicyStatus");
    if (btn) btn.disabled = true;
    try {
      const style = $("modulePolicyStyle")?.value || "novel";
      const preferences = _readModulePolicyPreferences();
      const data = await api("/api/module-policy/preview", { style, preferences });
      _renderModulePolicyPreview(data?.preview || null);
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfilePreviewReady", "Preview updated");
    } catch (e) {
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfilePreviewFailed", "Preview failed") + (e?.message ? ": " + e.message : "");
      notify(e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function previewModuleContextAction() {
    const btn = $("previewModuleContext");
    const statusEl = $("modulePolicyStatus");
    const branchUid = state?.branch || null;
    if (!branchUid) {
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewFailed", "Context preview failed");
      return;
    }
    if (btn) btn.disabled = true;
    try {
      const style = $("modulePolicyStyle")?.value || "novel";
      const preferences = _readModulePolicyPreferences();
      const generation_mode = $("mode")?.value || null;
      const data = await api("/api/module-policy/context-preview", { branch_uid: branchUid, style, preferences, mode: generation_mode });
      _renderModuleContextPreview(data?.preview || null);
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewReady", "Context preview updated");
    } catch (e) {
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileContextPreviewFailed", "Context preview failed") + (e?.message ? ": " + e.message : "");
      notify(e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function saveModulePolicyProject() {
    const btn = $("saveModulePolicyProject");
    const statusEl = $("modulePolicyStatus");
    const branchUid = state?.branch || null;
    if (!branchUid) { if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaveFailed", "Could not save module preferences"); return; }
    if (btn) btn.disabled = true;
    try {
      const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
      const style = $("modulePolicyStyle")?.value || "novel";
      const preferences = _readModulePolicyPreferences();
      await api("/api/project/metadata", { branch_uid: branchUid, expected_version: version, fields: { module_style: style, module_preferences: preferences } });
      try { await loadHierarchy(); } catch {}
      refreshModulePolicyPanel();
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaved", "Saved module preferences");
    } catch (e) {
      if (statusEl) statusEl.textContent = _modulePolicyText("editor.generate.moduleProfileSaveFailed", "Could not save module preferences") + (e?.message ? ": " + e.message : "");
      notify(e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function refreshModulePolicyPanel() {
    try {
      const meta = getProjectMetadata(state);
      const style = typeof meta.module_style === "string" ? meta.module_style : "novel";
      const prefs = (meta.module_preferences && typeof meta.module_preferences === "object" && !Array.isArray(meta.module_preferences)) ? meta.module_preferences : {};
      _applyModulePolicySettings(style, prefs);
      const src = $("modulePolicySource");
      if (src) src.textContent = (meta.module_style || meta.module_preferences) ? _modulePolicyText("editor.generate.moduleProfileSourceProject", "Source: project") : _modulePolicyText("editor.generate.moduleProfileSourceNone", "No saved module preferences");
    } catch {}
  }

  function bindModulePolicyControls() {
    _renderModulePolicyCheckboxes();
    $("previewModulePolicy")?.addEventListener("click", previewModulePolicyAction);
    $("previewModuleContext")?.addEventListener("click", previewModuleContextAction);
    $("saveModulePolicyProject")?.addEventListener("click", saveModulePolicyProject);
    $("modulePolicyStyle")?.addEventListener("change", () => {
      // No auto-save; preview is explicit.
    });
    refreshModulePolicyPanel();
  }

  // ============================================================================
  // Continuity Filter (3C)
  // ============================================================================
  function _continuityFilterText(key, fallback) { return t(key, fallback); }
  function _parseUidList(value) { return String(value || "").split(/[\n,;]+/).map(s => s.trim()).filter(Boolean); }
  function _readContinuityFilterFromUI() {
    const enabled = [];
    if ($("continuitySecFacts")?.checked) enabled.push("facts");
    if ($("continuitySecEvents")?.checked) enabled.push("events");
    if ($("continuitySecLocations")?.checked) enabled.push("locations");
    return {
      blocked_uids: _parseUidList($("continuityBlockedUids")?.value),
      blocked_actors: _parseUidList($("continuityBlockedActors")?.value),
      enabled_sections: enabled,
      pinned_uids: _parseUidList($("continuityPinnedUids")?.value),
    };
  }
  function _continuityConfigIsDefault(cfg) {
    return (cfg.blocked_uids || []).length === 0 && (cfg.blocked_actors || []).length === 0 && (cfg.pinned_uids || []).length === 0
      && (cfg.enabled_sections || []).length === 3;
  }
  function _applyContinuityFilterToUI(cfg) {
    cfg = cfg && typeof cfg === "object" ? cfg : {};
    const sections = Array.isArray(cfg.enabled_sections) ? cfg.enabled_sections : ["facts", "events", "locations"];
    const f = $("continuitySecFacts"), e = $("continuitySecEvents"), l = $("continuitySecLocations");
    if (f) f.checked = sections.includes("facts");
    if (e) e.checked = sections.includes("events");
    if (l) l.checked = sections.includes("locations");
    const join = (arr) => Array.isArray(arr) ? arr.join("\n") : "";
    const bu = $("continuityBlockedUids"); if (bu) bu.value = join(cfg.blocked_uids);
    const ba = $("continuityBlockedActors"); if (ba) ba.value = join(cfg.blocked_actors);
    const pu = $("continuityPinnedUids"); if (pu) pu.value = join(cfg.pinned_uids);
  }
  function _hierarchyProjectMetadata() { return getProjectMetadata(state); }

  function refreshContinuityFilterPanel() {
    try {
      const meta = _hierarchyProjectMetadata();
      const branchUid = state?.branch || null;
      const map = (meta.continuity_filter_by_branch && typeof meta.continuity_filter_by_branch === "object" && !Array.isArray(meta.continuity_filter_by_branch)) ? meta.continuity_filter_by_branch : {};
      const branchCfg = (branchUid && map[branchUid]) ? map[branchUid] : {};
      const scope = $("continuityFilterScope")?.value || "branch";
      let cfg = branchCfg;
      const src = $("continuityFilterSource");
      if (scope === "scene") {
        const targetUid = state?.targetUid || null;
        const h = state?.hierarchyCache || state?.hierarchy || {};
        const scene = (h.scenes || []).find(s => s && s.scene_uid === targetUid) || null;
        let smeta = scene?.metadata;
        if (typeof smeta === "string") { try { smeta = JSON.parse(smeta); } catch { smeta = {}; } }
        if (smeta && typeof smeta === "object" && !Array.isArray(smeta) && smeta.continuity_filter && typeof smeta.continuity_filter === "object") {
          cfg = smeta.continuity_filter;
          if (src) src.textContent = _continuityFilterText("editor.generate.continuityFilterSourceScene", "Source: scene override");
        } else {
          cfg = branchCfg;
          if (src) src.textContent = _continuityFilterText("editor.generate.continuityFilterSourceBranch", "Source: branch default");
        }
      } else if (src) {
        src.textContent = (branchUid && map[branchUid]) ? _continuityFilterText("editor.generate.continuityFilterSourceBranch", "Source: branch default") : _continuityFilterText("editor.generate.continuityFilterSourceNone", "No continuity filter saved");
      }
      _applyContinuityFilterToUI(cfg);
    } catch {}
  }

  async function saveContinuityFilterAction(clear) {
    const btn = $("saveContinuityFilter");
    const statusEl = $("continuityFilterStatus");
    const branchUid = state?.branch || null;
    const scope = $("continuityFilterScope")?.value || "branch";
    if (!branchUid) { if (statusEl) statusEl.textContent = _continuityFilterText("editor.generate.continuityFilterSaveFailed", "Could not save continuity filter"); return; }
    if (btn) btn.disabled = true;
    try {
      const { state_version: version } = await api("/api/state/version?branch_uid=" + encodeURIComponent(branchUid));
      if (scope === "scene") {
        const targetType = state?.targetType || null;
        const targetUid = state?.targetUid || null;
        if (targetType !== "scene" || !targetUid) throw new Error("No scene target");
        const cfg = clear ? null : _readContinuityFilterFromUI();
        await api("/api/writing/save", { branch_uid: branchUid, target_type: "scene", target_uid: targetUid, action: "continuity_filter", continuity_filter: cfg, expected_version: version });
      } else {
        const meta = _hierarchyProjectMetadata();
        const map = (meta.continuity_filter_by_branch && typeof meta.continuity_filter_by_branch === "object" && !Array.isArray(meta.continuity_filter_by_branch)) ? { ...meta.continuity_filter_by_branch } : {};
        if (clear) { delete map[branchUid]; }
        else {
          const cfg = _readContinuityFilterFromUI();
          if (_continuityConfigIsDefault(cfg)) delete map[branchUid]; else map[branchUid] = cfg;
        }
        await api("/api/project/metadata", { branch_uid: branchUid, expected_version: version, fields: { continuity_filter_by_branch: map } });
      }
      try { await loadHierarchy(); } catch {}
      refreshContinuityFilterPanel();
      if (statusEl) statusEl.textContent = clear
        ? _continuityFilterText("editor.generate.continuityFilterCleared", "Cleared")
        : _continuityFilterText("editor.generate.continuityFilterSaved", "Saved continuity filter");
    } catch (e) {
      if (statusEl) statusEl.textContent = _continuityFilterText("editor.generate.continuityFilterSaveFailed", "Could not save continuity filter") + (e?.message ? ": " + e.message : "");
      notify(e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function bindContinuityFilterControls() {
    $("saveContinuityFilter")?.addEventListener("click", () => saveContinuityFilterAction(false));
    $("resetContinuityFilter")?.addEventListener("click", () => saveContinuityFilterAction(true));
    $("continuityFilterScope")?.addEventListener("change", () => refreshContinuityFilterPanel());
    refreshContinuityFilterPanel();
  }

  // ============================================================================
  // Public API
  // ============================================================================
  function bind() {
    bindNarrativeStyleControls();
    bindModulePolicyControls();
    bindContinuityFilterControls();
  }

  function getNarrativeStyleSettings() {
    const style_id = $("narrativeStyle")?.value || null;
    const genre_id = $("narrativeGenre")?.value || null;
    const tone_id = $("narrativeTone")?.value || null;
    const custom_instruction = $("narrativeCustom")?.value?.trim() || null;
    const intensity = Number($("narrativeIntensity")?.value ?? 50);
    const dimensions = {};
    for (const node of document.querySelectorAll("[data-style-dimension]")) {
      const value = Number(node.value);
      if (Number.isInteger(value) && value !== 50) dimensions[node.dataset.styleDimension] = value;
    }
    if (!style_id && !genre_id && !tone_id && !custom_instruction && !Object.keys(dimensions).length) return null;
    return { enabled: $("narrativeEnabled")?.checked ?? false, style_id, genre_id, tone_id, intensity, dimensions, custom_instruction };
  }

  // Expose refresh functions for cross-refresh from app.js
  window.NF_refreshNarrativeStylePanel = refreshNarrativeStylePanel;
  window.NF_refreshModulePolicyPanel = refreshModulePolicyPanel;
  window.NF_refreshContinuityFilterPanel = refreshContinuityFilterPanel;

  return {
    bind,
    getNarrativeStyleSettings,
    refreshNarrativeStylePanel,
    refreshModulePolicyPanel,
    refreshContinuityFilterPanel,
  };
}