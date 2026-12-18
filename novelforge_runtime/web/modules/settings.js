// §6.4 Stage B — provider/model settings, moved out of the Generate
// panel into a dedicated settings dialog. Prompt presets stay in
// modules/presets.js (#presetsPanel in Navigator).
//
// Layers stay separate: provider/model (data/providers.json), prompt
// presets (data/presets), runtime sampling profiles (/api/profiles).
// All text renders through textContent/DOM only.

export function createSettingsFeature(deps) {
  const { $, api, status, withButtonBusy, notify, onProviderChanged } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  let catalog = [];
  let activeEntry = null;
  let directEntry = null;
  let catalogSeq = 0;
  let modelsSeq = 0;
  let saveSeq = 0;
  let providerProbeCache = new Map();

  // Profile data
  let profiles = {};
  let activeProfileName = "stable";
  let profilesPath = "data/runtime_profiles.json";

  function extractModelsList(result) {
    const payload = result?.models;
    if (Array.isArray(payload)) return payload;
    if (payload && typeof payload === "object" && Array.isArray(payload.models)) {
      return payload.models;
    }
    return [];
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function metaLine(entry) {
    const parts = [];
    if (entry.type && entry.type !== entry.id) parts.push(String(entry.type));
    if (entry.base_url) {
      parts.push(String(entry.base_url).replace(/^https?:\/\//, ""));
    }
    if (entry.native_parameters) {
      parts.push(t("settings.providerModel.native", "native params"));
    }
    return parts.join(" · ");
  }

  function limitLine(entry) {
    const limit = entry && typeof entry.limit === "object" ? entry.limit : null;
    if (!limit) return "";
    const parts = [];
    if (Number.isFinite(limit.context_tokens)) {
      parts.push(t("settings.providerModel.contextTokens",
        "context {tokens}", { tokens: limit.context_tokens }));
    }
    if (Number.isFinite(limit.max_output_tokens)) {
      parts.push(t("settings.providerModel.outputTokens",
        "output {tokens}", { tokens: limit.max_output_tokens }));
    }
    return parts.join(" · ");
  }

  function updateMeta() {
    const metaEl = $("settingsProviderMeta");
    if (!metaEl) return;
    const sel = $("settingsProviderActive");
    const providerId = (sel?.value || "").trim() || (activeEntry?.id || "");
    const entry = catalog.find(e => e.id === providerId) || activeEntry || null;
    if (!entry) { metaEl.textContent = ""; return; }
    const m = metaLine(entry);
    const l = limitLine(entry);
    metaEl.textContent = [m, l].filter(Boolean).join(" · ");
  }

  function setEffective(entry) {
    const host = $("settingsProviderEffective");
    if (!host) return;
    if (!entry) {
      host.textContent = t("settings.providerModel.unavailable",
        "Provider catalog unavailable");
      return;
    }
    const provider = entry.id || "";
    const model = entry.model || t("settings.providerModel.noModel",
      "no configured model");
    const cached = providerProbeCache.get(provider);
    const online = cached && Array.isArray(cached.models) && cached.models.length > 0;
    host.textContent = (online ? "● " : "○ ") + provider + " · " + model;
  }

  function setDirectEffective(entry) {
    const host = $("settingsDirectEffective");
    if (!host) return;
    if (!entry) {
      host.textContent = t("settings.directConnection.none",
        "No direct connection");
      return;
    }
    const model = entry.model || t("settings.providerModel.noModel",
      "no model");
    host.textContent = t("settings.directConnection.effective",
      "Direct · Model {model}", { model });
  }

  function fillProviderSelect() {
    const sel = $("settingsProviderActive");
    if (!sel) return;
    const current = sel.value || (activeEntry?.id || "");
    sel.replaceChildren();
    for (const entry of catalog) {
      const opt = document.createElement("option");
      opt.value = entry.id || "";
      opt.textContent = entry.id || "";
      sel.appendChild(opt);
    }
    if (current && [...sel.options].some(o => o.value === current)) {
      sel.value = current;
    } else if (activeEntry?.id) {
      sel.value = activeEntry.id;
    }
  }

  function fillModelSelect() {
    const input = $("settingsProviderModel");
    const list = $("settingsProviderModelList");
    const sel = $("settingsProviderModelSelect");
    const providerSel = $("settingsProviderActive");
    const providerId = (providerSel?.value || activeEntry?.id || "").trim();
    const entry = catalog.find(e => e.id === providerId);
    const cachedModels = providerProbeCache.get(providerId)?.models || [];
    const models = cachedModels.length ? cachedModels : (entry?.models || []);
    const isChatModel = (m) => {
      const id = String(m || "").toLowerCase();
      return !/(embed|rerank|whisper|tts|embedding|reranker|cross-encoder)/i.test(id);
    };
    const configured = entry?.model || "";
    if (input && list) {
      list.replaceChildren();
      if (models.length) {
        for (const model of models) {
          if (!isChatModel(model)) continue;
          const opt = document.createElement("option");
          opt.value = model;
          list.appendChild(opt);
        }
      }
      input.value = configured || (models[0] || "");
      input.setAttribute("list", "settingsProviderModelList");
    } else if (input && input.tagName === "SELECT") {
      input.replaceChildren();
      if (models.length) {
        for (const model of models) {
          if (!isChatModel(model)) continue;
          const opt = document.createElement("option");
          opt.value = model;
          opt.textContent = model;
          input.appendChild(opt);
        }
      }
      if (configured && ![...input.options].some(o => o.value === configured)) {
        const opt = document.createElement("option");
        opt.value = configured;
        opt.textContent = configured + " " + t("settings.providerModel.configured", "(configured)");
        input.appendChild(opt);
      }
      input.value = configured || (models[0] || "");
    }
    if (sel) {
      sel.replaceChildren();
      if (models.length) {
        for (const model of models) {
          if (!isChatModel(model)) continue;
          const opt = document.createElement("option");
          opt.value = model;
          opt.textContent = model;
          sel.appendChild(opt);
        }
      }
      if (configured && ![...sel.options].some(o => o.value === configured)) {
        const opt = document.createElement("option");
        opt.value = configured;
        opt.textContent = configured + " " + t("settings.providerModel.configured", "(configured)");
        sel.appendChild(opt);
      }
      if (configured) {
        sel.value = configured;
      } else if (models.length) {
        sel.value = models[0];
      }
    }
  }

  function renderCatalog() {
    const countEl = $("settingsProviderCount");
    if (countEl) countEl.textContent = String(catalog.length);
    const host = $("settingsProviderCatalog");
    if (!host) return;
    host.replaceChildren();
    if (!catalog.length) {
      host.appendChild(el("div", "empty",
        t("settings.providerModel.empty", "No providers configured.")));
      return;
    }
    for (const entry of catalog) {
      const row = el("div", "provider-model-row");
      const label = el("div", "preset-module-label");
      label.appendChild(el("span", "preset-module-name", String(entry.id || "")));
      const meta = metaLine(entry);
      if (meta) {
        label.appendChild(document.createTextNode(" "));
        label.appendChild(el("span", "muted", meta));
      }
      const limits = limitLine(entry);
      if (limits) row.title = limits;
      if (entry.active) {
        label.appendChild(document.createTextNode(" "));
        label.appendChild(el("span", "pill active",
          t("settings.providerModel.active", "active")));
      }
      const badgeId = String(entry.id || "").replace(/[^a-zA-Z0-9_-]/g, "_");
      const badge = el("span", "pill", t("settings.providerModel.uncheckedBadge", "не проверен"));
      badge.setAttribute("data-probe-id", badgeId);
      label.appendChild(document.createTextNode(" "));
      label.appendChild(badge);
      row.appendChild(label);

      row.addEventListener("click", (e) => {
        if (e.target === fetchBtn || e.target.closest("button")) return;
        const sel = $("settingsProviderActive");
        if (sel && sel.value !== entry.id) {
          sel.value = entry.id;
          fillModelSelect();
        }
      });

      const fetchBtn = el("button", "secondary icon-btn", "↻");
      fetchBtn.type = "button";
      fetchBtn.title = t("settings.providerModel.fetchModels", "Fetch models");
      fetchBtn.setAttribute("aria-label",
        t("settings.providerModel.fetchModels", "Fetch models")
          + " " + (entry.id || ""));
      fetchBtn.dataset.providerId = String(entry.id || "");
      fetchBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        fetchModels(entry.id);
      });
      row.appendChild(fetchBtn);
      host.appendChild(row);
    }
  }


  async function loadCatalog() {
    const seq = ++catalogSeq;
    try {
      const result = await api("/api/providers");
      if (seq !== catalogSeq) return;
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      directEntry = result.active_provider === "direct"
        ? { id: "direct", model: result.active_model || "", active: true }
        : null;
      // If active provider is "direct", activeEntry must be directEntry
      // (it won't be in catalog since "direct" isn't stored in providers.json).
      if (directEntry) activeEntry = directEntry;
      providerProbeCache.clear();
      setEffective(activeEntry);
      setDirectEffective(directEntry);
      fillProviderSelect();
      fillModelSelect();
      updateMeta();
      renderCatalog();
      if (activeEntry) {
        void probeProviderModels(activeEntry.id, { silent: true });
      }
      await probeAllCatalogProviders();
      syncProviderOptionLabels();
      renderProfileParams();
      status("settingsProviderStatus", "");
    } catch (e) {
      if (seq !== catalogSeq) return;
      catalog = [];
      activeEntry = null;
      setEffective(null);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      status("settingsProviderStatus",
        (t("settings.providerModel.unavailable", "Provider catalog unavailable"))
        + " · " + e.message, true);
    }
  }

  async function fetchModels(providerId) {
    const id = String(providerId || "").trim();
    if (!id) return;
    const seq = ++modelsSeq;
    status("settingsProviderStatus",
      t("settings.providerModel.fetching", "Fetching models…"));
    try {
      const result = await api("/api/providers/models?provider_id="
        + encodeURIComponent(id));
      if (seq !== modelsSeq) return;
      const freshModels = extractModelsList(result);
      const entry = catalog.find(e => e.id === id);
      if (entry) entry.models = freshModels;
      providerProbeCache.set(id, { models: freshModels, ts: Date.now() });
      fillModelSelect();
      if (activeEntry && activeEntry.id === id) setEffective(activeEntry);
      status("settingsProviderStatus",
        t("settings.providerModel.fetched", "Models fetched"));
    } catch (e) {
      if (seq !== modelsSeq) return;
      status("settingsProviderStatus",
        (t("settings.providerModel.fetchFailed",
          "Could not fetch models for {provider}", { provider: id }))
        + " · " + e.message, true);
    }
  }

  async function probeProviderModels(providerId, { silent = false } = {}) {
    const id = String(providerId || "").trim();
    if (!id) return [];
    const cached = providerProbeCache.get(id);
    if (cached) return cached.models;
    const seq = ++modelsSeq;
    if (!silent) {
      status("settingsProviderStatus",
        t("settings.providerModel.fetching", "Fetching models…"));
    }
    try {
      const result = await api("/api/providers/models?provider_id=" + encodeURIComponent(id));
      if (seq !== modelsSeq) return [];
      const models = extractModelsList(result);
      providerProbeCache.set(id, { models, ts: Date.now() });
      if (models.length === 1 && silent) {
        const modelInput = $("settingsProviderModel");
        const modelSelect = $("settingsProviderModelSelect");
        if (modelInput) modelInput.value = models[0];
        if (modelSelect) modelSelect.value = models[0];
        status("settingsProviderStatus",
          t("settings.providerModel.loadedSingle", "Загружена: {model}", { model: models[0] }));
      } else if (!silent) {
        fillModelSelect();
        status("settings.providerModel.fetched", "Models fetched");
      } else if (models.length > 1) {
        fillModelSelect();
      }

      return models;
    } catch (e) {
      if (!silent) {
        status("settingsProviderStatus",
          (t("settings.providerModel.fetchFailed", "Could not fetch models for {provider}", { provider: id }))
          + " · " + e.message, true);
      }
      return [];
    }
  }

  async function probeAllCatalogProviders() {
    const hosts = catalog.filter(e => {
      const url = String(e.base_url || "");
      const isLocal = url.includes("127.0.0.1") || url.includes("localhost")
        || url.match(/^https?:\/\/(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2[0-9]|3[01])\.\d{1,3}\.\d{1,3})/)
        || url === "";
      const needsKey = e.api_key_env_set === true;
      return (isLocal || !needsKey) && e.id !== (activeEntry?.id || "");
    });
    if (!hosts.length) return;
    await Promise.allSettled(hosts.map(async (entry) => {
      const id = entry.id || "";
      try {
        const result = await api("/api/providers/models?provider_id=" + encodeURIComponent(id), undefined, { silent: true });
        const models = extractModelsList(result);
        providerProbeCache.set(id, { models, ts: Date.now() });
        const badge = document.querySelector(`[data-probe-id="${id.replace(/[^a-zA-Z0-9_-]/g, "_")}"]`);
        if (badge) {
          badge.textContent = t("settings.providerModel.onlineBadge", "● онлайн · {count}", { count: models.length });
          badge.className = "pill check-good";
        }
      } catch {
        const badge = document.querySelector(`[data-probe-id="${id.replace(/[^a-zA-Z0-9_-]/g, "_")}"]`);
        if (badge) {
          badge.textContent = t("settings.providerModel.offlineBadge", "○ офлайн");
          badge.className = "pill check-neutral";
        }
      }
    }));
  }

  function syncProviderOptionLabels() {
    const sel = $("settingsProviderActive");
    if (!sel) return;
    for (const opt of sel.options) {
      const id = opt.value;
      const entry = catalog.find(e => e.id === id);
      if (!entry) continue;
      const cached = providerProbeCache.get(id);
      let label = id;
      if (cached) {
        const count = Array.isArray(cached.models) ? cached.models.length : 0;
        const badge = cached.models.length > 0
          ? t("settings.providerModel.onlineBadge", "● онлайн · {count}", { count })
          : t("settings.providerModel.offlineBadge", "○ офлайн");
        label = id + " (" + badge + ")";
      } else if (entry.active) {
        label = id + " (" + t("settings.providerModel.uncheckedBadge", "не проверен") + ")";
      }
      opt.textContent = label;
    }
    setEffective(activeEntry);
  }

  async function applySettings() {
    const sel = $("settingsProviderActive");
    const providerId = sel?.value?.trim();
    if (!providerId) return;
    const modelInput = $("settingsProviderModel");
    const model = modelInput?.value?.trim() || undefined;
    const seq = ++saveSeq;
    status("settingsProviderStatus",
      t("settings.providerModel.saving", "Saving…"));
    try {
      const result = await api("/api/providers", { active_provider: providerId, model });
      if (seq !== saveSeq) return;
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      // If we switched away from Direct mode, clear the direct entry
      // so the Model Parameters tab re-locks correctly.
      if (activeEntry?.id !== "direct") {
        directEntry = null;
        setDirectEffective(null);
      }
      setEffective(activeEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      syncProviderOptionLabels();
      updateMeta();
      renderProfileParams();
      status("settingsProviderStatus",
        t("settings.providerModel.saved", "Saved"));
      const appliedModel = activeEntry?.model || model || "";
      onProviderChanged?.({ provider: providerId, model: appliedModel });
      const dialog = $("settingsDialog");
      if (dialog && dialog.open) dialog.close?.();
      notify(t("settings.providerModel.effective",
        "Provider {provider} · Model {model}",
        { provider: providerId, model: appliedModel }));
    } catch (e) {
      if (seq !== saveSeq) return;
      status("settingsProviderStatus",
        (t("settings.providerModel.saveFailed", "Could not save active provider"))
        + " · " + e.message, true);
    }
  }

  async function connectDirect() {
    const baseUrl = $("settingsDirectBaseUrl")?.value?.trim();
    const model = $("settingsDirectModel")?.value?.trim();
    const apiKeyEnv = $("settingsDirectApiKeyEnv")?.value?.trim() || undefined;
    const reasoning = $("settingsDirectReasoning")?.checked || false;
    if (!baseUrl || !model) {
      notify(t("settings.directConnection.baseUrlAndModelRequired",
        "Base URL and model are required"), true);
      return;
    }
    const seq = ++saveSeq;
    status("settingsDirectStatus",
      t("settings.directConnection.connecting", "Connecting…"));
    try {
      const result = await api("/api/providers/direct", { base_url: baseUrl, model, api_key_env: apiKeyEnv, reasoning });
      if (seq !== saveSeq) return;
      directEntry = {
        id: result.active_provider || "direct",
        model: result.active_model || model,
        active: true,
      };
      // Sync activeEntry so the Model Parameters tab unlocks immediately
      activeEntry = directEntry;
      setDirectEffective(directEntry);
      setEffective(directEntry);
      renderProfileParams();
      status("settingsDirectStatus",
        t("settings.directConnection.connected", "Connected"));
    } catch (e) {
      if (seq !== saveSeq) return;
      status("settingsDirectStatus",
        (t("settings.directConnection.connectFailed", "Could not connect"))
        + " · " + e.message, true);
    }
  }

  function clearDirect() {
    directEntry = null;
    setDirectEffective(null);
    status("settingsDirectStatus", "");
    const sel = $("settingsProviderActive");
    const fallbackId = sel?.value?.trim() || "";
    activeEntry = catalog.find(e => e.id === fallbackId) || catalog[0] || null;
    setEffective(activeEntry);
    renderProfileParams();
    for (const id of ["settingsDirectBaseUrl", "settingsDirectModel", "settingsDirectApiKeyEnv"]) {
      const input = $(id);
      if (input) input.value = "";
    }
    const reasoningCb = $("settingsDirectReasoning");
    if (reasoningCb) reasoningCb.checked = false;
  }

  function refreshModelDatalist() {
    const input = $("settingsProviderModel");
    const list = $("settingsProviderModelList");
    const providerSel = $("settingsProviderActive");
    const providerId = (providerSel?.value || activeEntry?.id || "").trim();
    const entry = catalog.find(e => e.id === providerId);
    const cached = providerProbeCache.get(providerId)?.models || [];
    const models = cached.length ? cached : (entry?.models || []);
    const isChatModel = (m) =>
      !/(embed|rerank|whisper|tts|embedding|reranker|cross-encoder)/i.test(String(m || "").toLowerCase());
    if (!list) return;
    list.replaceChildren();
    for (const model of models) {
      if (!isChatModel(model)) continue;
      const opt = document.createElement("option");
      opt.value = model;
      list.appendChild(opt);
    }
    if (input) input.value = "";
  }

  // ---- Tab switching ----
  function switchTab(tabName) {
    const tabs = ["connection", "modelParams", "systemStats"];
    const tabButtons = document.querySelectorAll(".settings-tabs button[role=\"tab\"]");
    const tabPanels = document.querySelectorAll(".settings-body section[role=\"tabpanel\"]");
    tabButtons.forEach(btn => {
      const isActive = btn.dataset.tab === tabName;
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
      btn.tabIndex = isActive ? 0 : -1;
    });
    tabPanels.forEach(panel => {
      const isActive = panel.dataset.tabPanel === tabName;
      panel.hidden = !isActive;
    });
  }

  // ---- Profile management ----
  async function loadProfilesData() {
    try {
      const result = await api("/api/profiles");
      profiles = result.profiles || {};
      activeProfileName = result.active || "stable";
      fillProfileSelect();
      renderProfileParams();
    } catch (e) {
      status("settingsProfileStatus", e.message, true);
    }
  }

  function fillProfileSelect() {
    const sel = $("settingsProfileSelect");
    if (!sel) return;
    const current = sel.value || activeProfileName;
    sel.replaceChildren();
    const profileNames = Object.keys(profiles).sort();
    for (const name of profileNames) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name === "stable" ? t("settings.modelParams.profileStable", "Stable") :
                        name === "balanced" ? t("settings.modelParams.profileBalanced", "Balanced") :
                        name === "creative" ? t("settings.modelParams.profileCreative", "Creative") :
                        name === "precise" ? t("settings.modelParams.profilePrecise", "Precise") : name;
      sel.appendChild(opt);
    }
    // If current profile is not in the list (e.g., was deleted), fall back to stable
    if (profileNames.includes(current)) {
      sel.value = current;
    } else {
      sel.value = "stable";
      activeProfileName = "stable";
    }
  }

  // MoE model patterns
  const MOE_PATTERNS = [
    /moe/i,
    /a4b/i, /a3b/i, /a22b/i,
    /8x7b/i, /8x22b/i,
    /deepseek-v[23]/i,
    /qwen3.*a3b/i,
    /mixtral/i,
  ];

  function isMoEModel(modelName) {
    if (!modelName) return false;
    return MOE_PATTERNS.some(p => p.test(modelName));
  }

  // Reasoning model patterns (shared with runtime.py)
  const REASONING_PATTERNS = [
    /\br1\b/i,
    /\bqwq\b/i,
    /\bo1\b/i,
    /\bo3\b/i,
    /reasoner/i,
    /reasoning/i,
  ];

  function isReasoningModel(modelName) {
    if (!modelName) return false;
    return REASONING_PATTERNS.some(p => p.test(modelName));
  }

  function renderProfileParams() {
    const profile = profiles[activeProfileName] || {};
    const basicHost = $("settingsBasicParams");
    const advHost = $("settingsAdvancedParams");
    const panelHost = $("panelModelParams");
    if (basicHost) basicHost.replaceChildren();
    if (advHost) advHost.replaceChildren();

    // Direct-only parameter logic
    const isDirectMode = activeEntry?.id === "direct";
    const directModel = activeEntry?.model || "";
    const isReasoning = isDirectMode && (activeEntry?.is_reasoning === true || isReasoningModel(directModel));
    const isMoE = isDirectMode && isMoEModel(directModel);

    // Show/hide direct-only notice
    let noticeEl = panelHost?.querySelector(".direct-only-notice");
    if (!isDirectMode) {
      if (!noticeEl) {
        noticeEl = el("div", "direct-only-notice muted");
        noticeEl.textContent = t("settings.modelParams.directOnly", "Model parameters are managed by the selected provider and preset. Manual tuning is available only in Direct connection mode.");
        const section = panelHost?.querySelector(".settings-section");
        if (section) section.prepend(noticeEl);
      }
      // Disable all inputs
      for (const input of panelHost?.querySelectorAll("input[type=range], select") || []) {
        input.disabled = true;
      }
      if (basicHost) basicHost.style.opacity = "0.5";
      if (advHost) advHost.style.opacity = "0.5";
    } else {
      if (noticeEl) noticeEl.remove();
      for (const input of panelHost?.querySelectorAll("input[type=range], select") || []) {
        input.disabled = false;
      }
      if (basicHost) basicHost.style.opacity = "1";
      if (advHost) advHost.style.opacity = "1";
    }

    // Show MoE badge if applicable
    let moeBadge = panelHost?.querySelector(".moe-badge");
    if (isMoE) {
      if (!moeBadge) {
        moeBadge = el("span", "pill moe-badge", t("settings.modelParams.moeBadge", "MoE Architecture"));
        moeBadge.title = t("settings.modelParams.moeHint", "Mixture-of-Experts model detected. Recommended: soft rep_pen (1.0–1.05), min_p 0.04–0.05, DRY 0.8");
        const profileSelect = $("settingsProfileSelect");
        if (profileSelect?.parentElement) {
          profileSelect.parentElement.appendChild(moeBadge);
        }
      }
    } else if (moeBadge) {
      moeBadge.remove();
    }

    // Show reasoning badge if applicable
    let reasoningBadge = panelHost?.querySelector(".reasoning-badge");
    if (isReasoning) {
      if (!reasoningBadge) {
        reasoningBadge = el("span", "pill reasoning-badge check-neutral", t("settings.modelParams.reasoningBadge", "Reasoning Model"));
        const profileSelect = $("settingsProfileSelect");
        if (profileSelect?.parentElement) {
          profileSelect.parentElement.appendChild(reasoningBadge);
        }
      }
    } else if (reasoningBadge) {
      reasoningBadge.remove();
    }

    // Reasoning/thinking control selector (only in direct mode with reasoning model)
    let reasoningControl = panelHost?.querySelector(".reasoning-control");
    if (isDirectMode && isReasoningModel(directModel)) {
      if (!reasoningControl) {
        reasoningControl = el("div", "reasoning-control slider-row");
        const label = el("label", "slider-label");
        label.textContent = t("settings.modelParams.reasoningControl", "Thinking / Reasoning");
        const select = document.createElement("select");
        select.id = "settingsReasoningControl";
        select.dataset.param = "reasoning_control";
        const options = [
          { value: "off", label: t("settings.modelParams.reasoningOff", "Off (no thinking)") },
          { value: "low", label: t("settings.modelParams.reasoningLow", "Limited (budget: low)") },
          { value: "medium", label: t("settings.modelParams.reasoningMedium", "Limited (budget: medium)") },
          { value: "high", label: t("settings.modelParams.reasoningHigh", "On (full reasoning)") },
        ];
        for (const opt of options) {
          const o = document.createElement("option");
          o.value = opt.value;
          o.textContent = opt.label;
          select.appendChild(o);
        }
        // Map backend reasoning_effort ("none") -> UI-side reasoning_control ("off")
        const rcFromProfile = profile.reasoning_effort === "none" ? "off" : (profile.reasoning_effort || "medium");
        select.value = rcFromProfile;
        label.appendChild(select);
        reasoningControl.appendChild(label);
        const section = panelHost?.querySelector(".settings-section");
        if (section) section.appendChild(reasoningControl);
      }
    } else if (reasoningControl) {
      reasoningControl.remove();
    }

    const basicParams = [
      { key: "temperature", label: "Temperature", min: 0, max: 2, step: 0.05 },
      { key: "top_p", label: "Top P", min: 0, max: 1, step: 0.01 },
      { key: "min_p", label: "Min P", min: 0, max: 1, step: 0.01 },
      { key: "top_k", label: "Top K", min: 1, max: 200, step: 1 },
      { key: "max_tokens", label: "Max Tokens", min: 128, max: 32768, step: 128 },
    ];
    const advParams = [
      { key: "rep_pen", label: "Repetition Penalty", min: 0, max: 2, step: 0.05 },
      { key: "presence_penalty", label: "Presence Penalty", min: -2, max: 2, step: 0.05 },
      { key: "frequency_penalty", label: "Frequency Penalty", min: -2, max: 2, step: 0.05 },
      { key: "dry_multiplier", label: "DRY Multiplier", min: 0, max: 2, step: 0.05 },
      { key: "dry_base", label: "DRY Base", min: 0.1, max: 3, step: 0.05 },
      { key: "dry_allowed_length", label: "DRY Allowed Length", min: 1, max: 10, step: 1 },
      { key: "dry_penalty_last_n", label: "DRY Penalty Last N", min: 0, max: 16384, step: 128 },
      { key: "xtc_threshold", label: "XTC Threshold", min: 0, max: 1, step: 0.01 },
      { key: "xtc_probability", label: "XTC Probability", min: 0, max: 1, step: 0.01 },
      { key: "seed", label: "Seed (-1 = random)", min: -1, max: 2147483647, step: 1 },
      { key: "stop", label: "Stop sequences (comma-separated)", min: 0, max: 0, step: 0, isText: true },
    ];

    const makeSliderRow = (p, isAdvanced) => {
      const row = el("div", "slider-row");
      const label = el("label", "slider-label");
      const i18nKey = "settings.modelParams." + p.key;
      label.textContent = t(i18nKey, p.label);
      if (p.isText) {
        const input = document.createElement("input");
        input.type = "text";
        input.value = Array.isArray(profile[p.key]) ? profile[p.key].join(", ") : (profile[p.key] || "");
        input.id = "settingsProfile_" + p.key;
        input.dataset.param = p.key;
        input.placeholder = t("settings.modelParams.stopPlaceholder", "e.g. User:, Human:");
        label.appendChild(input);
      } else {
        const input = document.createElement("input");
        input.type = "range";
        input.min = String(p.min);
        input.max = String(p.max);
        input.step = String(p.step);
        input.value = String(profile[p.key] ?? "");
        input.id = "settingsProfile_" + p.key;
        input.dataset.param = p.key;
        const valueSpan = el("span", "slider-value");
        valueSpan.textContent = input.value;
        input.addEventListener("input", () => {
          valueSpan.textContent = input.value;
        });
        label.appendChild(input);
        label.appendChild(valueSpan);
      }
      row.appendChild(label);
      return row;
    };

    for (const p of basicParams) {
      if (basicHost) basicHost.appendChild(makeSliderRow(p, false));
    }
    for (const p of advParams) {
      if (advHost) advHost.appendChild(makeSliderRow(p, true));
    }

    // Toggle advanced params based on reasoning model
    const toggleAdvanced = () => {
      const advSection = document.querySelector("#panelModelParams details.advanced-details");
      if (advSection) {
        // Disable advanced params for reasoning models in direct mode
        const disabled = isDirectMode && isReasoning;
        advSection.style.opacity = disabled ? "0.5" : "1";
        advSection.style.pointerEvents = disabled ? "none" : "auto";
        const summary = advSection.querySelector("summary");
        if (summary) {
          const existingBadge = summary.querySelector(".pill");
          if (disabled) {
            const badge = existingBadge || document.createElement("span");
            badge.className = "pill check-neutral";
            badge.textContent = t("settings.modelParams.reasoningLocked", "Reasoning model — locked");
            if (!existingBadge) summary.appendChild(badge);
          } else if (existingBadge) {
            existingBadge.remove();
          }
        }
      }
    };
    toggleAdvanced();
  }

  async function saveProfile() {
    const name = $("settingsProfileSelect")?.value?.trim();
    if (!name) return;
    const basicHost = $("settingsBasicParams");
    const advHost = $("settingsAdvancedParams");
    const profile = {};
    for (const input of document.querySelectorAll("#settingsBasicParams input[data-param], #settingsAdvancedParams input[data-param], #settingsBasicParams select[data-param], #settingsAdvancedParams select[data-param], #settingsReasoningControl[data-param]")) {
      const key = input.dataset.param;
      if (input.type === "text") {
        // Stop sequences: comma-separated list
        const val = input.value.trim();
        if (val) profile[key] = val.split(",").map(s => s.trim()).filter(Boolean);
      } else if (input.tagName === "SELECT") {
        let val = input.value;
        // Map UI-side reasoning_control -> backend reasoning_effort ("off" -> "none")
        if (key === "reasoning_control") {
          profile["reasoning_effort"] = val === "off" ? "none" : val;
        } else {
          profile[key] = val;
        }
      } else {
        const val = parseFloat(input.value);
        if (!isNaN(val)) profile[key] = val;
      }
    }
    try {
      const result = await api("/api/profiles", { name, profile, action: "save" });
      if (result.profile) profiles[name] = result.profile;
      activeProfileName = name;
      fillProfileSelect();
      renderProfileParams();
      status("settingsProfileStatus", t("settings.modelParams.saved", "Profile saved"));
    } catch (e) {
      status("settingsProfileStatus", e.message, true);
    }
  }

  async function deleteProfile() {
    const name = $("settingsProfileSelect")?.value?.trim();
    if (!name || ["stable", "balanced", "creative", "precise"].includes(name)) {
      notify(t("settings.modelParams.cantDeleteBuiltin", "Built-in profiles cannot be deleted"), true);
      return;
    }
    try {
      await api("/api/profiles", { name, action: "delete" });
      delete profiles[name];
      activeProfileName = "stable";
      fillProfileSelect();
      renderProfileParams();
      status("settingsProfileStatus", t("settings.modelParams.deleted", "Profile deleted"));
    } catch (e) {
      status("settingsProfileStatus", e.message, true);
    }
  }

  // ---- Token usage ----
  async function loadTokenUsage() {
    const host = $("settingsTokenUsageTable");
    if (!host) return;
    host.replaceChildren();
    host.appendChild(el("div", "muted", t("settings.system.loading", "Loading…")));
    try {
      const result = await api("/api/token-usage");
      const usage = result.usage || { providers: [] };
      host.replaceChildren();
      if (!usage.providers?.length) {
        host.appendChild(el("div", "muted", t("settings.system.noUsage", "No token usage data yet.")));
        return;
      }
      const table = document.createElement("table");
      table.className = "usage-table";
      const thead = document.createElement("thead");
      const headerRow = document.createElement("tr");
      const headers = [
        t("settings.system.provider", "Provider"),
        t("settings.system.calls", "Calls"),
        t("settings.system.inputTokens", "Input tokens"),
        t("settings.system.outputTokens", "Output tokens"),
        t("settings.system.cacheHitRate", "Cache hit %"),
      ];
      for (const h of headers) {
        const th = document.createElement("th");
        th.textContent = h;
        headerRow.appendChild(th);
      }
      thead.appendChild(headerRow);
      table.appendChild(thead);
      const tbody = document.createElement("tbody");
      for (const p of usage.providers) {
        const tr = document.createElement("tr");
        const cells = [
          esc(p.provider || ""),
          String(p.calls || 0),
          String(p.input_tokens || 0),
          String(p.output_tokens || 0),
          p.cache_hit_rate !== undefined ? (p.cache_hit_rate * 100).toFixed(1) + "%" : "—",
        ];
        for (const cellText of cells) {
          const td = document.createElement("td");
          td.textContent = cellText;
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      host.appendChild(table);
    } catch (e) {
      host.replaceChildren();
      host.appendChild(el("div", "muted", t("settings.system.loadFailed", "Failed to load: ") + e.message));
    }
  }

  // ---- Backup download ----
  function downloadBackup() {
    // /api/backup/download is a GET endpoint that returns the file directly
    window.location.href = "/api/backup/download";
  }

  // ---- Bind ----
  function bind() {
    // Tab switching
    const tabButtons = document.querySelectorAll(".settings-tabs button[role=\"tab\"]");
    tabButtons.forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
      btn.addEventListener("keydown", e => {
        if (e.isComposing || e.keyCode === 229) return;
        const tabs = [...tabButtons];
        const idx = tabs.indexOf(btn);
        if (e.key === "Home" || e.key === "End") {
          e.preventDefault();
          switchTab(tabs[e.key === "Home" ? 0 : tabs.length - 1].dataset.tab);
          tabs[e.key === "Home" ? 0 : tabs.length - 1].focus();
        } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          const next = (idx + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
          switchTab(tabs[next].dataset.tab);
          tabs[next].focus();
        }
      });
    });

    // Connection tab
    const refreshBtn = $("settingsProviderRefresh");
    if (refreshBtn) {
      if (typeof withButtonBusy === "function") {
        refreshBtn.addEventListener("click", () => withButtonBusy("settingsProviderRefresh", loadCatalog));
      } else {
        refreshBtn.addEventListener("click", () => { void loadCatalog(); });
      }
    }
    const applyBtn = $("settingsProviderApply");
    if (applyBtn) {
      if (typeof withButtonBusy === "function") {
        applyBtn.addEventListener("click", () => withButtonBusy("settingsProviderApply", applySettings));
      } else {
        applyBtn.addEventListener("click", () => { void applySettings(); });
      }
    }
    const providerSel = $("settingsProviderActive");
    if (providerSel) {
      providerSel.addEventListener("change", () => {
        fillModelSelect();
        updateMeta();
        const providerId = providerSel?.value?.trim();
        if (providerId) void probeProviderModels(providerId, { silent: true });
      });
    }
    const connectBtn = $("settingsDirectConnect");
    if (connectBtn) {
      connectBtn.addEventListener("click", () => { void connectDirect(); });
    }
    const clearBtn = $("settingsDirectClear");
    if (clearBtn) {
      clearBtn.addEventListener("click", clearDirect);
    }
    const modelClearBtn = $("settingsProviderModelClear");
    if (modelClearBtn) {
      modelClearBtn.addEventListener("click", () => {
        refreshModelDatalist();
        $("settingsProviderModel")?.focus?.();
      });
    }
    const refreshModelsBtn = $("settingsProviderRefreshModels");
    if (refreshModelsBtn) {
      refreshModelsBtn.addEventListener("click", () => {
        const sel = $("settingsProviderActive");
        const providerId = sel?.value?.trim() || (activeEntry?.id || "");
        if (providerId) void withButtonBusy("settingsProviderRefreshModels", () => fetchModels(providerId));
      });
    }

    // Model Params tab
    const profileSel = $("settingsProfileSelect");
    if (profileSel) {
      profileSel.addEventListener("change", () => {
        activeProfileName = profileSel.value;
        renderProfileParams();
      });
    }
    const profileSaveBtn = $("settingsProfileSave");
    if (profileSaveBtn) {
      profileSaveBtn.addEventListener("click", () => { void saveProfile(); });
    }
    const profileDeleteBtn = $("settingsProfileDelete");
    if (profileDeleteBtn) {
      profileDeleteBtn.addEventListener("click", () => { void deleteProfile(); });
    }

    // System Stats tab
    const tokenRefreshBtn = $("settingsTokenUsageRefresh");
    if (tokenRefreshBtn) {
      tokenRefreshBtn.addEventListener("click", () => { void loadTokenUsage(); });
    }
    const backupBtn = $("settingsBackupDownload");
    if (backupBtn) {
      backupBtn.addEventListener("click", () => { void downloadBackup(); });
    }

    // Initial load
    void loadCatalog();
    void loadProfilesData();
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  return { bind, refresh: loadCatalog };
}