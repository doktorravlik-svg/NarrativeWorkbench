// §6.4 Stage B — provider/model settings, moved out of the Generate
// panel into a dedicated settings dialog. Prompt presets stay in
// modules/presets.js (#presetsPanel in Navigator).
//
// Layers stay separate: provider/model (data/providers.json), prompt
// presets (data/presets), runtime sampling profiles (/api/profiles).
// All text renders through textContent/DOM only.
const MODEL_ID_MAX = 256;

export function createSettingsFeature(deps) {
  const { $, api, status, withButtonBusy, notify, onProviderChanged } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  let catalog = [];
  let activeEntry = null;
  let directEntry = null;
  let fetchSeq = 0;
  let saveSeq = 0;
  let providerProbeCache = new Map();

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
    host.textContent = t("settings.providerModel.effective",
      "Provider {provider} · Model {model}", { provider, model });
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

  function renderFetchedModels(providerId, payload) {
    const host = $("settingsProviderFetched");
    if (!host) return;
    host.replaceChildren();
    const raw = payload && typeof payload === "object" ? payload : {};
    // The /api/providers/models response may nest the metadata under `models`
    // (object) instead of flattening it; unwrap so configured_model/truncated
    // are read from the same object the model list comes from.
    const fetched = raw.models && typeof raw.models === "object" && !Array.isArray(raw.models)
      ? raw.models : raw;
    const models = extractModelsList(fetched);
    host.appendChild(el("div", "muted",
      t("settings.providerModel.fetchedHeading",
        "Models from {provider} ({count})", {
          provider: String(providerId || ""),
          count: models.length,
        })));
    if (fetched.truncated) {
      host.appendChild(el("div", "muted",
        t("settings.providerModel.truncated", "List truncated.")));
    }
    if (!models.length) {
      host.appendChild(el("div", "empty",
        t("settings.providerModel.noFetched",
          "Endpoint returned no models.")));
      return;
    }
    const configured = String(fetched.configured_model || "").slice(0, MODEL_ID_MAX);
    const list = document.createElement("ul");
    list.className = "provider-model-list";
    for (const raw of models) {
      const modelId = String(raw || "").slice(0, MODEL_ID_MAX);
      if (!modelId) continue;
      const item = el("li", null, modelId);
      if (configured && modelId === configured) {
        item.appendChild(document.createTextNode(" "));
        item.appendChild(el("span", "pill",
          t("settings.providerModel.configured", "configured")));
      }
      list.appendChild(item);
    }
    host.appendChild(list);
    host.appendChild(el("div", "muted",
      t("settings.providerModel.manualHint",
        "Manual model id: {model}",
        { model: configured })));
  }

  async function loadCatalog() {
    const seq = ++fetchSeq;
    try {
      const result = await api("/api/providers");
      if (seq !== fetchSeq) return;
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      directEntry = result.active_provider === "direct"
        ? { id: "direct", model: result.active_model || "", active: true }
        : null;
      providerProbeCache.clear();
      setEffective(activeEntry);
      setDirectEffective(directEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      if (activeEntry) {
        void probeProviderModels(activeEntry.id, { silent: true });
      }
      await probeAllCatalogProviders();
      syncProviderOptionLabels();
      status("settingsProviderStatus", "");
    } catch (e) {
      if (seq !== fetchSeq) return;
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
    const seq = ++fetchSeq;
    status("settingsProviderStatus",
      t("settings.providerModel.fetching", "Fetching models…"));
    try {
      const result = await api("/api/providers/models?provider_id="
        + encodeURIComponent(id));
      if (seq !== fetchSeq) return;
      const freshModels = extractModelsList(result);
      const entry = catalog.find(e => e.id === id);
      if (entry) entry.models = freshModels;
      // Cache the fetched models for THIS provider only — clearing the whole
      // cache would drop every other provider's probed results and reset their
      // badges, and the new models must be cached for badge/sync re-use.
      providerProbeCache.set(id, { models: freshModels, ts: Date.now() });
      renderFetchedModels(id, result);
      fillModelSelect();
      status("settingsProviderStatus",
        t("settings.providerModel.fetched", "Models fetched"));
    } catch (e) {
      if (seq !== fetchSeq) return;
      const host = $("settingsProviderFetched");
      if (host) {
        host.replaceChildren();
        host.appendChild(el("div", "muted",
          t("settings.providerModel.fetchFailed",
            "Could not fetch models for {provider}", { provider: id })));
      }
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
    const seq = ++fetchSeq;
    if (!silent) {
      status("settingsProviderStatus",
        t("settings.providerModel.fetching", "Fetching models…"));
    }
    try {
      const result = await api("/api/providers/models?provider_id=" + encodeURIComponent(id));
      if (seq !== fetchSeq) return [];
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
        // silent probe finished with multiple models — refresh the model list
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
      // The catalog exposes `api_key_env_set` (boolean), not `api_key_env`
      // (the env-var name). Probe local servers and any endpoint that does
      // NOT require credentials; skip cloud providers that need an API key
      // (a /models ping without one would just 401).
      const needsKey = e.api_key_env_set === true;
      return isLocal || !needsKey;
    });
    if (!hosts.length) return;
    await Promise.allSettled(hosts.map(async (entry) => {
      const id = entry.id || "";
      try {
        const result = await api("/api/providers/models?provider_id=" + encodeURIComponent(id));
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
      setEffective(activeEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      // Re-apply cached probe badges to the provider options now that the
      // catalog DOM was rebuilt (otherwise they reset to "not checked").
      syncProviderOptionLabels();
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
    if (!baseUrl || !model) {
      notify(t("settings.directConnection.baseUrlAndModelRequired",
        "Base URL and model are required"), true);
      return;
    }
    const seq = ++saveSeq;
    status("settingsDirectStatus",
      t("settings.directConnection.connecting", "Connecting…"));
    try {
      const result = await api("/api/providers/direct", { base_url: baseUrl, model, api_key_env: apiKeyEnv });
      if (seq !== saveSeq) return;
      directEntry = {
        id: result.active_provider || "direct",
        model: result.active_model || model,
        active: true,
      };
      setDirectEffective(directEntry);
      // Keep the entered base URL/model (and env-var name) so the user can
      // switch only the model on the same endpoint instead of retyping it.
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
    for (const id of ["settingsDirectBaseUrl", "settingsDirectModel", "settingsDirectApiKeyEnv"]) {
      const input = $(id);
      if (input) input.value = "";
    }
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

  function bind() {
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
      const clearLabel = t("settings.directConnection.clear", "Clear");
      modelClearBtn.setAttribute("aria-label", clearLabel);
      modelClearBtn.title = clearLabel;
      // Clearing the text also clears the datalist filter: the browser shows
      // the full model list for the active provider once the value is empty
      // and the input is focused again.
      modelClearBtn.addEventListener("click", () => {
        refreshModelDatalist();
        $("settingsProviderModel")?.focus?.();
      });
    }
    void loadCatalog();
  }

  return { bind, refresh: loadCatalog };
}
