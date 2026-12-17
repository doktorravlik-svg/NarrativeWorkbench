// Prompt preset system (§6.2): built-in catalog + user presets in
// data/presets/, module toggles with pick_one radios and requires
// auto-resolution, prompt_order reordering, Genre Mixer, sampling quick
// profiles, delta/full saving, SillyTavern exchange, and dry-run/diff
// previews. The baseline NovelForge_v2.2.4.json is never mutated: edits
// only ever become NEW user presets through /api/presets/save.
// All untrusted text (preset names, module names, prompt contents) renders
// through textContent/DOM builders only — zero raw HTML sinks here.
const MAX_PRESET_FILE_BYTES = 2 * 1024 * 1024;
const SAMPLING_PROFILES = {
  stable: { temperature: 0.75, top_p: 0.9 },
  balanced: { temperature: 0.95, top_p: 0.92 },
  creative: { temperature: 1.05, top_p: 0.95 },
};
const PREFIX_GROUPS = ["output_language", "pick_one", "core_", "engine_", "memory_", "tracker_"];

export function createPresetsFeature(deps) {
  const { $, api, state, status, notify, withButtonBusy, askConfirm,
    captureNavigationContext, isNavigationContextCurrent, loadHierarchy } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };
  const moduleHint = (identifier) => {
    const key = "presets.modules." + identifier;
    const v = window.NF_I18N?.t(key);
    return typeof v === "string" && v && v !== key ? v : "";
  };

  let catalog = [];
  let mixer = null;
  let boundUid = null;
  let working = null;
  let workingUid = "";
  let providerCatalog = [];
  let catalogActiveProvider = "";
  let catalogActiveModel = "";
  let searchDebounce = null;
  let fetchSeq = 0;

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function fillProviderSelects() {
    // Populate provider/model/runtimeProfile selects from the loaded preset's metadata
    // or from the current provider catalog if metadata is not available
    const providerSel = $("presetProvider");
    const modelSel = $("presetModel");
    const runtimeSel = $("presetRuntimeProfile");
    if (!providerSel || !modelSel || !runtimeSel) return;

    const meta = working?.novelforge_meta || {};

    // Fill provider from the preset binding, else from the catalog ACTIVE
    // provider (refreshed from GET /api/providers on every dialog open) —
    // never from a stale local copy.
    let defaultProvider = meta.provider_id || catalogActiveProvider || "";
    if (!defaultProvider && providerCatalog.length) {
      defaultProvider = providerCatalog[0].id || "";
    }
    providerSel.replaceChildren();
    if (providerCatalog.length) {
      for (const entry of providerCatalog) {
        const opt = document.createElement("option");
        opt.value = entry.id || "";
        opt.textContent = entry.id || "";
        providerSel.appendChild(opt);
      }
    }
    providerSel.value = defaultProvider || "";

    // Fill model from the preset binding, else the ACTIVE provider's model
    // from the same GET /api/providers response.
    let defaultModel = meta.model || "";
    if (!defaultModel && defaultProvider === catalogActiveProvider && catalogActiveModel) {
      defaultModel = catalogActiveModel;
    } else if (!defaultModel && defaultProvider) {
      const providerEntry = providerCatalog.find(e => e.id === defaultProvider);
      if (providerEntry && providerEntry.model) {
        defaultModel = providerEntry.model;
      }
    }
    modelSel.replaceChildren();
    const providerEntry = providerCatalog.find(e => e.id === providerSel.value || e.id === defaultProvider);
    const models = (providerEntry?.models || []).filter(isChatModel);
    if (models.length) {
      for (const model of models) {
        const opt = document.createElement("option");
        opt.value = model;
        opt.textContent = model;
        if (model === defaultModel) opt.selected = true;
        modelSel.appendChild(opt);
      }
    } else if (defaultModel) {
      const opt = document.createElement("option");
      opt.value = defaultModel;
      opt.textContent = defaultModel + " " + t("settings.providerModel.configured", "(configured)");
      modelSel.appendChild(opt);
    }
    modelSel.value = defaultModel || "";

    // Chat-only model filter (excludes embed/rerank/whisper/tts/embedding/reranker/cross-encoder),
    // mirrored from modules/settings.js so presets never offer non-generative model ids.
    function isChatModel(m) {
      const id = String(m || "").toLowerCase();
      return !/(embed|rerank|whisper|tts|embedding|reranker|cross-encoder)/i.test(id);
    }

    // Fill runtime profile from metadata
    let defaultRuntime = meta.runtime_profile || "";
    if (!defaultRuntime && providerCatalog.length) {
      defaultRuntime = providerCatalog[0]?.runtime_profile || "";
    }
    runtimeSel.replaceChildren();
    if (defaultRuntime) {
      const opt = document.createElement("option");
      opt.value = defaultRuntime;
      opt.textContent = defaultRuntime;
      runtimeSel.appendChild(opt);
    } else {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = t("navigator.presets.runtimeNone", "No runtime profile");
      runtimeSel.appendChild(opt);
    }
    runtimeSel.value = defaultRuntime || "";
  }

  function normalizePickOne(meta) {
    const out = {};
    const raw = meta?.pick_one;
    if (raw && typeof raw === "object" && !Array.isArray(raw)) {
      for (const [group, members] of Object.entries(raw)) {
        if (Array.isArray(members)) out[group] = members.filter(x => typeof x === "string");
      }
      return out;
    }
    if (Array.isArray(raw)) {
      const groups = meta?.groups && typeof meta.groups === "object" ? meta.groups : {};
      for (const group of raw) {
        if (typeof group !== "string") continue;
        const members = Object.entries(groups).filter(([, g]) => g === group).map(([m]) => m);
        if (members.length) out[group] = members;
      }
    }
    return out;
  }

  function orderOf(preset) {
    const raw = preset?.prompt_order;
    if (!Array.isArray(raw)) return [];
    const flat = raw.length && raw[0] && typeof raw[0] === "object" && "order" in raw[0]
      ? (raw.find(x => x && x.character_id === 100000) || raw[0]).order : raw;
    return (Array.isArray(flat) ? flat : []).filter(x => x && typeof x.identifier === "string")
      .map(x => ({ identifier: x.identifier, enabled: x.enabled !== false }));
  }

  function promptsById(preset) {
    const map = new Map();
    for (const p of preset?.prompts || []) {
      if (p && typeof p.identifier === "string") map.set(p.identifier, p);
    }
    return map;
  }

  function groupOf(identifier, pickOne, metaGroups) {
    if (metaGroups && typeof metaGroups[identifier] === "string") return metaGroups[identifier];
    for (const [group, members] of Object.entries(pickOne || {})) {
      if (members.includes(identifier)) return group;
    }
    return null;
  }

  function estimateTokens(preset) {
    const byId = promptsById(preset);
    let chars = 0;
    for (const item of orderOf(preset)) {
      if (!item.enabled) continue;
      const p = byId.get(item.identifier);
      if (p && typeof p.content === "string") chars += p.content.length + item.identifier.length + 6;
    }
    return chars ? Math.max(1, Math.round(chars / 3.6)) : 0;
  }

  function budgetLevel(tokens) {
    return tokens < 4500 ? "green" : tokens <= 7000 ? "yellow" : "red";
  }

  function renderBudget() {
    const host = $("presetBudget");
    if (!host || !working) return;
    const tokens = estimateTokens(working);
    const level = budgetLevel(tokens);
    host.textContent = t("navigator.presets.budget",
      "System prompt ≈ {tokens} tokens ({level})", { tokens, level });
    host.dataset.level = level;
  }



  // pick_one exclusivity + requires auto-resolution, mirrored from the
  // server (presets.apply_toggles) so the UI never shows an invalid state.
  function applyToggleRules(preset, identifier, value) {
    const order = orderOf(preset);
    const stateMap = new Map(order.map(x => [x.identifier, x.enabled]));
    if (!stateMap.has(identifier)) return [];
    stateMap.set(identifier, value);
    const meta = preset.novelforge_meta || {};
    const pickOne = normalizePickOne(meta);
    if (value) {
      const group = groupOf(identifier, pickOne, meta.groups);
      if (group) {
        for (const member of pickOne[group] || []) {
          if (member !== identifier && stateMap.has(member)) stateMap.set(member, false);
        }
      }
    }
    const activated = [];
    const requires = meta.requires && typeof meta.requires === "object" ? meta.requires : {};
    let changed = true;
    while (changed) {
      changed = false;
      for (const [ident, on] of stateMap) {
        if (!on) continue;
        const deps = Array.isArray(requires[ident]) ? requires[ident] : [];
        for (const dep of deps) {
          if (stateMap.has(dep) && !stateMap.get(dep)) {
            stateMap.set(dep, true);
            changed = true;
            if (!activated.includes(dep)) activated.push(dep);
          }
        }
      }
    }
    preset.prompt_order = order.map(x => ({ identifier: x.identifier, enabled: !!stateMap.get(x.identifier) }));
    const byId = promptsById(preset);
    for (const item of preset.prompt_order) {
      const p = byId.get(item.identifier);
      if (p) p.enabled = item.enabled;
    }
    return activated;
  }

  function moduleRow(item, pickOne, metaGroups, byId) {
    const identifier = item.identifier;
    const prompt = byId.get(identifier) || {};
    const hint = moduleHint(identifier);
    const row = el("div", "preset-module-row");
    row.dataset.module = identifier;
    const group = groupOf(identifier, pickOne, metaGroups);
    const isPickOne = !!(group && (pickOne[group] || []).length > 1);
    const control = document.createElement("input");
    control.type = isPickOne ? "radio" : "checkbox";
    if (isPickOne) control.name = "preset-pick-" + group;
    control.checked = !!item.enabled;
    control.setAttribute("aria-label", identifier);
    control.addEventListener("change", () => {
      if (!working) return;
      const activated = applyToggleRules(working, identifier, isPickOne ? true : control.checked);
      if (activated.length) {
        notify(t("navigator.presets.requiresActivated",
          "Enabled dependencies: {deps}", { deps: activated.join(", ") }));
      }
      renderModules();
      renderBudget();
    });
    const label = el("label", "preset-module-label");
    label.appendChild(control);
    label.appendChild(document.createTextNode(" "));
    label.appendChild(el("span", "preset-module-name", prompt.name || identifier));
    row.appendChild(label);
    if (hint) row.appendChild(el("div", "muted preset-module-hint", hint));
    const moveUp = el("button", "secondary icon-btn", "↑");
    moveUp.type = "button";
    moveUp.title = t("navigator.presets.moveUp", "Move up");
    moveUp.setAttribute("aria-label", t("navigator.presets.moveUp", "Move up") + " " + identifier);
    moveUp.addEventListener("click", () => moveModule(identifier, -1));
    const moveDown = el("button", "secondary icon-btn", "↓");
    moveDown.type = "button";
    moveDown.title = t("navigator.presets.moveDown", "Move down");
    moveDown.setAttribute("aria-label", t("navigator.presets.moveDown", "Move down") + " " + identifier);
    moveDown.addEventListener("click", () => moveModule(identifier, 1));
    row.appendChild(moveUp);
    row.appendChild(moveDown);
    return row;
  }

  function moveModule(identifier, delta) {
    if (!working) return;
    const order = orderOf(working);
    const idx = order.findIndex(x => x.identifier === identifier);
    const target = idx + delta;
    if (idx < 0 || target < 0 || target >= order.length) return;
    const [moved] = order.splice(idx, 1);
    order.splice(target, 0, moved);
    working.prompt_order = order;
    renderModules();
    renderBudget();
  }

  function renderModules() {
    const host = $("presetModules");
    if (!host) return;
    host.replaceChildren();
    if (!working) {
      host.appendChild(el("div", "empty", t("navigator.presets.noPresetLoaded", "Load a preset to edit its modules.")));
      return;
    }
    const query = ($("presetSearch")?.value || "").trim().toLowerCase();
    const meta = working.novelforge_meta || {};
    const pickOne = normalizePickOne(meta);
    const byId = promptsById(working);
    const buckets = new Map();
    for (const item of orderOf(working)) {
      const identifier = item.identifier;
      const prompt = byId.get(identifier) || {};
      const haystack = (identifier + " " + (prompt.name || "") + " " + moduleHint(identifier)).toLowerCase();
      if (query && !haystack.includes(query)) continue;
      let bucket = "other";
      if (identifier.startsWith("lang_") || (pickOne.output_language || []).includes(identifier)) bucket = "output_language";
      else if (groupOf(identifier, pickOne, meta.groups)) bucket = "pick_one";
      else if (identifier.startsWith("core_")) bucket = "core_";
      else if (identifier.startsWith("engine_")) bucket = "engine_";
      else if (identifier.startsWith("memory_")) bucket = "memory_";
      else if (identifier.startsWith("tracker_")) bucket = "tracker_";
      if (!buckets.has(bucket)) buckets.set(bucket, []);
      buckets.get(bucket).push(item);
    }
    const bucketLabels = {
      output_language: t("navigator.presets.groups.outputLanguage", "Output language"),
      pick_one: t("navigator.presets.groups.pickOne", "Mode picks"),
      core_: t("navigator.presets.groups.core", "Core"),
      engine_: t("navigator.presets.groups.engine", "Engines"),
      memory_: t("navigator.presets.groups.memory", "Memory"),
      tracker_: t("navigator.presets.groups.tracker", "Trackers"),
      other: t("navigator.presets.groups.other", "Other modules"),
    };
    for (const bucket of PREFIX_GROUPS.concat(["other"])) {
      const items = buckets.get(bucket);
      if (!items || !items.length) continue;
      const details = document.createElement("details");
      details.name = "preset-modules";
      details.className = "preset-group";
      const summary = document.createElement("summary");
      summary.textContent = bucketLabels[bucket] || bucket;
      summary.appendChild(document.createTextNode(" "));
      summary.appendChild(el("span", "pill", String(items.length)));
      details.appendChild(summary);
      for (const item of items) details.appendChild(moduleRow(item, pickOne, meta.groups, byId));
      host.appendChild(details);
    }
    if (!host.children.length) {
      host.appendChild(el("div", "empty", t("navigator.presets.noModulesMatch", "No modules match the filter.")));
    }
  }

  function selectedUid() {
    return $("presetSelect")?.value || "";
  }


  function presetLabel(entry) {
    if (entry.builtin && entry.i18n_key) {
      const v = window.NF_I18N?.t(entry.i18n_key);
      if (typeof v === "string" && v && v !== entry.i18n_key) return v;
    }
    return entry.name || entry.uid;
  }

  function fillPresetSelects(list) {
    const presetSel = $("presetSelect");
    const genSel = $("generatePreset");
    const current = presetSel?.value || "";
    if (presetSel) presetSel.replaceChildren();
    if (genSel) {
      genSel.replaceChildren();
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = t("editor.generate.presetDefault", "Project default");
      genSel.appendChild(opt);
    }
    for (const entry of list || []) {
      if (presetSel) {
        const opt = document.createElement("option");
        opt.value = entry.uid;
        opt.textContent = presetLabel(entry);
        presetSel.appendChild(opt);
      }
      if (genSel) {
        const opt = document.createElement("option");
        opt.value = entry.uid;
        opt.textContent = presetLabel(entry);
        genSel.appendChild(opt);
      }
    }
    if (presetSel && current && [...presetSel.options].some(o => o.value === current)) {
      presetSel.value = current;
    }
    const catSel = $("presetCategory");
    if (catSel) {
      const cats = [...new Set((list || []).map(x => x.category || "custom"))].sort();
      const prev = catSel.value || "all";
      catSel.replaceChildren();
      const all = document.createElement("option");
      all.value = "all";
      all.textContent = t("navigator.presets.catAll", "All categories");
      catSel.appendChild(all);
      for (const cat of cats) {
        const opt = document.createElement("option");
        opt.value = cat;
        opt.textContent = cat;
        catSel.appendChild(opt);
      }
      catSel.value = cats.includes(prev) || prev === "all" ? prev : "all";
    }
  }

  function fillMixer() {
    const primarySel = $("mixPrimary");
    const flavorsHost = $("mixFlavors");
    if (!primarySel || !flavorsHost || !mixer) return;
    primarySel.replaceChildren();
    for (const style of mixer.primary_styles || []) {
      const opt = document.createElement("option");
      opt.value = style;
      opt.textContent = style;
      primarySel.appendChild(opt);
    }
    flavorsHost.replaceChildren();
    for (const flavor of mixer.secondary_flavors || []) {
      const row = el("label", "check-row");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = flavor.id;
      box.className = "mix-flavor";
      row.appendChild(box);
      row.appendChild(document.createTextNode(" "));
      const labelText = flavor.i18n_key && window.NF_I18N?.t(flavor.i18n_key) !== flavor.i18n_key
        ? window.NF_I18N.t(flavor.i18n_key) : flavor.id;
      row.appendChild(el("span", null, labelText));
      flavorsHost.appendChild(row);
    }
  }

  async function loadCatalog() {
    const seq = ++fetchSeq;
    const branch = state.branch || "";
    const result = await api("/api/presets" + (branch ? "?branch_uid=" + encodeURIComponent(branch) : ""));
    if (seq !== fetchSeq) return;
    catalog = result.presets || [];
    mixer = result.genre_mixer || null;
    boundUid = result.bound_preset_uid || null;
    fillPresetSelects(catalog);
    fillMixer();
    await loadProviderCatalog();
    if (seq !== fetchSeq) return;
    const preferred = boundUid || catalog[0]?.uid || "";
    if (preferred && $("presetSelect")) $("presetSelect").value = preferred;
    await loadSelected();
  }

  async function loadProviderCatalog() {
    const seq = ++fetchSeq;
    const result = await api("/api/providers");
    if (seq !== fetchSeq) return;
    providerCatalog = result.providers || [];
    catalogActiveProvider = result.active_provider || "";
    catalogActiveModel = result.active_model || "";
    fillProviderSelects();
  }

  async function loadSelected() {
    const seq = ++fetchSeq;
    const uid = selectedUid();
    if (!uid) return;
    const result = await api("/api/presets/get?uid=" + encodeURIComponent(uid));
    if (seq !== fetchSeq) return;
    working = result.preset || null;
    workingUid = uid;
    if (working) injectProviderMeta(working);
    const nameInput = $("presetName");
    if (nameInput && working) nameInput.value = working.name || "";
    renderModules();
    renderBudget();
    fillProviderSelects();
  }

  function injectProviderMeta(preset) {
    if (!preset || !preset.novelforge_meta) {
      if (preset) preset.novelforge_meta = {};
    }
    return preset.novelforge_meta || {};
  }


  function renderPreview(preview) {
    const out = $("presetPreviewOutput");
    if (!out) return;
    out.replaceChildren();
    out.appendChild(el("div", "muted", t("navigator.presets.previewSummary",
      "≈ {tokens} tokens · {level} · {count} active modules", {
        tokens: Number(preview?.estimated_tokens || 0),
        level: preview?.budget_level || "",
        count: (preview?.active_modules || []).length,
      })));
    const pre = document.createElement("pre");
    pre.className = "draft";
    pre.tabIndex = 0;
    pre.textContent = preview?.compiled_prompt || "";
    out.appendChild(pre);
  }

  async function runPreview() {
    if (!working) {
      notify(t("navigator.presets.loadFirst", "Load a preset first"), true);
      return;
    }
    const result = await api("/api/presets/preview", { preset: working });
    renderPreview(result.preview);
  }

  async function runDiff() {
    if (!working) {
      notify(t("navigator.presets.loadFirst", "Load a preset first"), true);
      return;
    }
    const out = $("presetPreviewOutput");
    if (!out) return;
    out.replaceChildren();
    const diffApi = window.NovelForgeDiff;
    if (!diffApi?.diffLines) {
      out.appendChild(el("div", "empty", t("navigator.presets.diffUnavailable", "Diff module unavailable.")));
      return;
    }
    const baseResult = await api("/api/presets/get?uid=builtin_default");
    const basePreview = await api("/api/presets/preview", { preset: baseResult.preset });
    const workPreview = await api("/api/presets/preview", { preset: working });
    const edits = diffApi.diffLines(basePreview.preview.compiled_prompt || "", workPreview.preview.compiled_prompt || "");
    const pre = document.createElement("pre");
    pre.className = "draft preset-diff";
    pre.tabIndex = 0;
    pre.textContent = edits.map(e => (e.type === "insert" ? "+ " : e.type === "delete" ? "- " : "  ") + e.value).join("\n");
    out.appendChild(pre);
    status("presetStatus", t("navigator.presets.diffDone", "Diff vs baseline rendered"));
  }

  async function runSave() {
    if (!working) {
      notify(t("navigator.presets.loadFirst", "Load a preset first"), true);
      return;
    }
    const name = ($("presetName")?.value || "").trim() || working.name || "";
    if (!name) {
      notify(t("navigator.presets.nameRequired", "Enter a name for the preset"), true);
      return;
    }
    const payloadPreset = JSON.parse(JSON.stringify(working));
    payloadPreset.novelforge_meta = {
      ...(working.novelforge_meta || {}),
      provider_id: $("presetProvider")?.value || "",
      model: $("presetModel")?.value || "",
      runtime_profile: $("presetRuntimeProfile")?.value || "",
    };
    const sampling = $("presetSampling")?.value || "";
    if (sampling && SAMPLING_PROFILES[sampling]) {
      payloadPreset.settings_reference = {
        ...(payloadPreset.settings_reference || {}),
        ...SAMPLING_PROFILES[sampling],
      };
    }
    const entry = catalog.find(x => x.uid === workingUid);
    const isUser = !!(workingUid && entry && !entry.builtin);
    const result = await api("/api/presets/save", {
      name,
      preset: payloadPreset,
      uid: isUser ? workingUid : null,
      storage_format: $("presetFull")?.checked ? "full" : "delta",
    });
    const warnings = result.result?.warnings || [];
    if (warnings.length) {
      notify(t("navigator.presets.saveWarnings", "Saved with warnings: {warnings}",
        { warnings: warnings.join("; ") }), true);
    }
    status("presetStatus", t("navigator.presets.saved", "Saved {name}", { name: result.result?.name || name }));
    await loadCatalog();
    if (result.result?.uid && $("presetSelect")) $("presetSelect").value = result.result.uid;
    await loadSelected();
  }

  async function runDelete() {
    const uid = selectedUid();
    const entry = catalog.find(x => x.uid === uid);
    if (!uid || !entry || entry.builtin) {
      notify(t("navigator.presets.deleteBuiltin", "Built-in presets cannot be deleted"), true);
      return;
    }
    const confirmed = await askConfirm({
      title: t("navigator.presets.deleteTitle", "Delete user preset?"),
      message: t("navigator.presets.deleteMessage", "Delete {name}? This removes only your local user preset file.", { name: entry.name }),
      confirmText: t("navigator.presets.delete", "Delete user preset"),
    });
    if (!confirmed) return;
    await api("/api/presets/delete", { uid });
    status("presetStatus", t("navigator.presets.deleted", "Deleted {name}", { name: entry.name }));
    await loadCatalog();
  }


  async function runMix() {
    const primary = $("mixPrimary")?.value || "";
    if (!primary) {
      notify(t("navigator.presets.mixer.primaryRequired", "Choose a primary style first"), true);
      return;
    }
    const flavors = [...document.querySelectorAll(".mix-flavor:checked")].map(x => x.value);
    const name = ($("presetName")?.value || "").trim()
      || t("navigator.presets.mixer.defaultName", "Genre Mix");
    const result = await api("/api/presets/mix", {
      name,
      primary_style: primary,
      secondary_flavors: flavors,
      weirdness: $("mixWeirdness")?.value || "medium",
      model_profile: $("mixModel")?.value || "local_12b_32b",
      output_lang_module: "lang_en",
      storage_format: $("presetFull")?.checked ? "full" : "delta",
      save: true,
    });
    const warnings = result.result?.warnings || [];
    if (warnings.length) notify(warnings.join("; "), true);
    status("mixStatus", t("navigator.presets.saved", "Saved {name}", { name: result.result?.name || name }));
    await loadCatalog();
    if (result.result?.uid && $("presetSelect")) $("presetSelect").value = result.result.uid;
    await loadSelected();
  }

  async function readPresetFile() {
    const file = $("presetFile")?.files?.[0] || null;
    if (!file) throw new Error(t("navigator.presets.exchange.selectFileFirst", "Select an ST preset .json file first"));
    if (file.size > MAX_PRESET_FILE_BYTES) {
      throw new Error(t("navigator.presets.exchange.fileTooLarge", "File exceeds the 2 MiB preset limit"));
    }
    const text = await file.text();
    if (!text.trim()) throw new Error(t("navigator.presets.exchange.fileEmpty", "The selected file is empty"));
    try {
      return JSON.parse(text);
    } catch {
      throw new Error(t("navigator.presets.exchange.fileNotJson", "The selected file is not valid JSON"));
    }
  }

  async function runStImport() {
    const preset = await readPresetFile();
    const result = await api("/api/presets/import", {
      preset,
      name: ($("presetName")?.value || "").trim() || undefined,
      storage_format: $("presetFull")?.checked ? "full" : "delta",
    });
    status("presetExchangeStatus", t("navigator.presets.saved", "Saved {name}", { name: result.result?.name || "" }));
    await loadCatalog();
    if (result.result?.uid && $("presetSelect")) $("presetSelect").value = result.result.uid;
    await loadSelected();
  }

  async function runStExport() {
    const uid = selectedUid();
    if (!uid) {
      notify(t("navigator.presets.loadFirst", "Load a preset first"), true);
      return;
    }
    const response = await fetch("/api/presets/export?uid=" + encodeURIComponent(uid), {
      headers: { Accept: "application/json" },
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
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "novelforge-" + uid + "-st.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status("presetExchangeStatus", t("navigator.presets.exchange.exportDone", "SillyTavern preset exported"));
  }


  function projectMetadata() {
    const metadata = state.hierarchyCache?.project?.metadata;
    let parsed = {};
    try {
      parsed = typeof metadata === "string" ? JSON.parse(metadata || "{}") : (metadata || {});
    } catch { parsed = {}; }
    return parsed && typeof parsed === "object" ? parsed : {};
  }

  async function bindPreset(clear) {
    if (!state.branch) {
      notify(t("navigator.presets.binding.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const uid = selectedUid();
    if (!clear && !uid) {
      notify(t("navigator.presets.loadFirst", "Load a preset first"), true);
      return;
    }
    const context = captureNavigationContext(state);
    const current = await api("/api/hierarchy?branch_uid=" + encodeURIComponent(state.branch));
    if (!isNavigationContextCurrent(state, context)) return;
    const version = current?.hierarchy?.state_version ?? current?.state_version;
    if (!Number.isInteger(version)) {
      notify(t("navigator.presets.binding.versionUnavailable", "Branch state version unavailable"), true);
      return;
    }
    const role = $("presetRole")?.value || "";
    const metadata = projectMetadata();
    const fields = {};
    if (role) {
      const byRole = { ...(metadata.preset_by_role || {}) };
      if (clear) delete byRole[role];
      else byRole[role] = uid;
      fields.preset_by_role = Object.keys(byRole).length ? byRole : null;
    } else {
      fields.preset_uid = clear ? null : uid;
    }
    await api("/api/project/metadata", {
      branch_uid: state.branch, expected_version: version, fields,
    });
    if (!isNavigationContextCurrent(state, context)) return;
    boundUid = clear ? null : uid;
    if (typeof loadHierarchy === "function") await loadHierarchy();
    if (!isNavigationContextCurrent(state, context)) return;
    status("presetBindingStatus", t("navigator.presets.binding.done", "Preset binding updated"));
  }

  async function refresh() {
    try { await loadCatalog(); } catch (e) { status("presetStatus", e.message, true); }
  }

  function getSelectedUid() {
    return $("generatePreset")?.value?.trim() || null;
  }

  function bind() {
    const wire = (id, fn) => {
      const btn = $(id);
      if (!btn) return;
      btn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy(id, fn);
        else fn();
      });
    };
    const guard = (statusId, fn) => async () => {
      try { await fn(); } catch (e) { status(statusId, e.message, true); notify(e.message, true); }
    };
    wire("presetPreviewBtn", guard("presetStatus", runPreview));
    wire("presetDiffBtn", guard("presetStatus", runDiff));
    wire("presetSave", guard("presetStatus", runSave));
    wire("presetDelete", guard("presetStatus", runDelete));
    wire("mixApply", guard("mixStatus", runMix));
    wire("presetStImport", guard("presetExchangeStatus", runStImport));
    wire("presetStExport", guard("presetExchangeStatus", runStExport));
    wire("presetBind", guard("presetBindingStatus", () => bindPreset(false)));
    wire("presetUnbind", guard("presetBindingStatus", () => bindPreset(true)));
    const sel = $("presetSelect");
    if (sel) sel.addEventListener("change", () => {
      loadSelected().catch(e => { status("presetStatus", e.message, true); notify(e.message, true); });
    });
    const cat = $("presetCategory");
    if (cat) cat.addEventListener("change", () => {
      const wanted = cat.value;
      const first = wanted === "all"
        ? catalog[0]
        : catalog.find(x => (x.category || "custom") === wanted);
      if (first && $("presetSelect")) {
        $("presetSelect").value = first.uid;
        loadSelected().catch(e => { status("presetStatus", e.message, true); notify(e.message, true); });
      }
    });
    const search = $("presetSearch");
    if (search) {
      search.addEventListener("input", () => {
        if (searchDebounce) clearTimeout(searchDebounce);
        searchDebounce = setTimeout(() => renderModules(), 100);
      });
    }
    const providerSel = $("presetProvider");
    if (providerSel) {
      providerSel.addEventListener("change", () => {
        fillProviderSelects();
      });
    }
    refresh();
  }

  return { bind, refresh, loadCatalog, loadSelected, getSelectedUid, applyToggleRules };
}

