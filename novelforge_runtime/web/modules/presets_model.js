// §6.4 Stage A+B — provider/model catalog + hot-swap in the Generate panel.
//
// Three layers stay separate: prompt presets (#generatePreset, §6.2),
// runtime sampling profiles (#runtimeProfile, /api/profiles) and the
// provider/model endpoint (data/providers.json). Stage B adds hot-swap
// controls to change the active provider and model, persisted to
// data/providers.json. Catalog rows and fetched model ids are untrusted
// text and render through textContent/DOM only.
const MODEL_ID_MAX = 256;

export function createPresetsModelFeature(deps) {
  const { $, api, status, withButtonBusy } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  let catalog = [];
  let activeEntry = null;
  let fetchSeq = 0;
  let saveSeq = 0;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function metaLine(entry) {
    const parts = [];
    if (entry.type) parts.push(String(entry.type));
    if (entry.base_url) parts.push(String(entry.base_url));
    if (entry.native_parameters) {
      parts.push(t("editor.generate.providerModel.native", "native params"));
    }
    return parts.join(" · ");
  }

  function limitLine(entry) {
    const limit = entry && typeof entry.limit === "object" ? entry.limit : null;
    if (!limit) return "";
    const parts = [];
    if (Number.isFinite(limit.context_tokens)) {
      parts.push(t("editor.generate.providerModel.contextTokens",
        "context {tokens}", { tokens: limit.context_tokens }));
    }
    if (Number.isFinite(limit.max_output_tokens)) {
      parts.push(t("editor.generate.providerModel.outputTokens",
        "output {tokens}", { tokens: limit.max_output_tokens }));
    }
    return parts.join(" · ");
  }

  function setEffective(entry) {
    const host = $("providerModelEffective");
    if (!host) return;
    if (!entry) {
      host.textContent = t("editor.generate.providerModel.unavailable",
        "Provider catalog unavailable");
      return;
    }
    const provider = entry.id || "";
    const model = entry.model || t("editor.generate.providerModel.noModel",
      "no configured model");
    host.textContent = t("editor.generate.providerModel.effective",
      "Provider {provider} · Model {model}", { provider, model });
  }

  function fillProviderSelect() {
    const sel = $("providerModelActive");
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
    const sel = $("providerModelModel");
    if (!sel) return;
    const providerSel = $("providerModelActive");
    const providerId = providerSel?.value || activeEntry?.id || "";
    const entry = catalog.find(e => e.id === providerId);
    const models = entry?.models || [];
    const configured = entry?.model || "";
    sel.replaceChildren();
    if (models.length) {
      for (const model of models) {
        const opt = document.createElement("option");
        opt.value = model;
        opt.textContent = model;
        sel.appendChild(opt);
      }
    }
    if (configured && ![...sel.options].some(o => o.value === configured)) {
      const opt = document.createElement("option");
      opt.value = configured;
      opt.textContent = configured + " " + t("editor.generate.providerModel.configured", "(configured)");
      sel.appendChild(opt);
    }
    if (configured) {
      sel.value = configured;
    } else if (models.length) {
      sel.value = models[0];
    }
  }

  function renderCatalog() {
    const host = $("providerModelCatalog");
    if (!host) return;
    host.replaceChildren();
    if (!catalog.length) {
      host.appendChild(el("div", "empty",
        t("editor.generate.providerModel.empty", "No providers configured.")));
      return;
    }
    for (const entry of catalog) {
      const row = el("div", "preset-module-row provider-model-row");
      const label = el("div", "preset-module-label");
      label.appendChild(el("span", "preset-module-name", String(entry.id || "")));
      const meta = metaLine(entry);
      if (meta) {
        label.appendChild(document.createTextNode(" "));
        label.appendChild(el("span", "muted", meta));
      }
      const limits = limitLine(entry);
      if (limits) {
        label.appendChild(document.createElement("br"));
        label.appendChild(el("span", "muted", limits));
      }
      if (entry.reasoning === true) {
        label.appendChild(document.createTextNode(" "));
        label.appendChild(el("span", "muted",
          t("editor.generate.providerModel.reasoning", "reasoning")));
      }
      row.appendChild(label);
      const fetchBtn = el("button", "secondary icon-btn", "↻");
      fetchBtn.type = "button";
      fetchBtn.title = t("editor.generate.providerModel.fetchModels", "Fetch models");
      fetchBtn.setAttribute("aria-label",
        t("editor.generate.providerModel.fetchModels", "Fetch models")
          + " " + (entry.id || ""));
      fetchBtn.dataset.providerId = String(entry.id || "");
      fetchBtn.addEventListener("click", () => fetchModels(entry.id));
      row.appendChild(fetchBtn);
      host.appendChild(row);
    }
  }

  function renderFetchedModels(providerId, payload) {
    const host = $("providerModelFetched");
    if (!host) return;
    host.replaceChildren();
    const fetched = payload && typeof payload === "object" ? payload : {};
    const models = Array.isArray(fetched.models) ? fetched.models : [];
    host.appendChild(el("div", "muted",
      t("editor.generate.providerModel.fetchedHeading",
        "Models from {provider} ({count})", {
          provider: String(providerId || ""),
          count: models.length,
        })));
    if (fetched.truncated) {
      host.appendChild(el("div", "muted",
        t("editor.generate.providerModel.truncated", "List truncated.")));
    }
    if (!models.length) {
      host.appendChild(el("div", "empty",
        t("editor.generate.providerModel.noFetched",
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
          t("editor.generate.providerModel.configured", "configured")));
      }
      list.appendChild(item);
    }
    host.appendChild(list);
    host.appendChild(el("div", "muted",
      t("editor.generate.providerModel.manualHint",
        "Manual model id (edit data/providers.json): {model}",
        { model: configured })));
  }

  async function fetchModels(providerId) {
    const id = String(providerId || "").trim();
    if (!id) return;
    const seq = ++fetchSeq;
    status("providerModelStatus",
      t("editor.generate.providerModel.fetching", "Fetching models…"));
    try {
      const result = await api("/api/providers/models?provider_id="
        + encodeURIComponent(id));
      if (seq !== fetchSeq) return;
      renderFetchedModels(id, result.models);
      // Update model select with fetched models
      fillModelSelect();
      status("providerModelStatus",
        t("editor.generate.providerModel.fetched", "Models fetched"));
    } catch (e) {
      if (seq !== fetchSeq) return;
      const host = $("providerModelFetched");
      if (host) {
        host.replaceChildren();
        host.appendChild(el("div", "muted",
          t("editor.generate.providerModel.fetchFailed",
            "Could not fetch models for {provider}", { provider: id })));
      }
      status("providerModelStatus",
        (t("editor.generate.providerModel.fetchFailed",
          "Could not fetch models for {provider}", { provider: id }))
          + " · " + e.message, true);
    }
  }

  async function saveActiveProvider() {
    const sel = $("providerModelActive");
    const providerId = sel?.value?.trim();
    if (!providerId) return;
    const seq = ++saveSeq;
    status("providerModelStatus",
      t("editor.generate.providerModel.saving", "Saving…"));
    try {
      const result = await api("/api/providers", {
        method: "POST",
        body: JSON.stringify({ active_provider: providerId })
      });
      if (seq !== saveSeq) return;
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      setEffective(activeEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      status("providerModelStatus",
        t("editor.generate.providerModel.saved", "Saved"));
    } catch (e) {
      if (seq !== saveSeq) return;
      status("providerModelStatus",
        (t("editor.generate.providerModel.saveFailed",
          "Could not save active provider")) + " · " + e.message, true);
    }
  }

  async function saveModel() {
    const providerSel = $("providerModelActive");
    const modelSel = $("providerModelModel");
    const providerId = providerSel?.value?.trim();
    const model = modelSel?.value?.trim();
    if (!providerId || !model) return;
    const seq = ++saveSeq;
    status("providerModelStatus",
      t("editor.generate.providerModel.saving", "Saving…"));
    try {
      const result = await api("/api/providers/models", {
        method: "POST",
        body: JSON.stringify({ provider_id: providerId, model })
      });
      if (seq !== saveSeq) return;
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      setEffective(activeEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      status("providerModelStatus",
        t("editor.generate.providerModel.saved", "Saved"));
    } catch (e) {
      if (seq !== saveSeq) return;
      status("providerModelStatus",
        (t("editor.generate.providerModel.saveFailed",
          "Could not save model")) + " · " + e.message, true);
    }
  }

  async function refresh() {
    try {
      const result = await api("/api/providers");
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      setEffective(activeEntry);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      status("providerModelStatus", "");
    } catch (e) {
      catalog = [];
      activeEntry = null;
      setEffective(null);
      fillProviderSelect();
      fillModelSelect();
      renderCatalog();
      status("providerModelStatus",
        (t("editor.generate.providerModel.unavailable",
          "Provider catalog unavailable")) + " · " + e.message, true);
    }
  }

  function bind() {
    const refreshBtn = $("providerModelRefresh");
    if (refreshBtn) {
      if (typeof withButtonBusy === "function") {
        refreshBtn.addEventListener("click", () => withButtonBusy("providerModelRefresh", refresh));
      } else {
        refreshBtn.addEventListener("click", () => { void refresh(); });
      }
    }
    const saveActiveBtn = $("providerModelSaveActive");
    if (saveActiveBtn) {
      if (typeof withButtonBusy === "function") {
        saveActiveBtn.addEventListener("click", () => withButtonBusy("providerModelSaveActive", saveActiveProvider));
      } else {
        saveActiveBtn.addEventListener("click", () => { void saveActiveProvider(); });
      }
    }
    const saveModelBtn = $("providerModelSaveModel");
    if (saveModelBtn) {
      if (typeof withButtonBusy === "function") {
        saveModelBtn.addEventListener("click", () => withButtonBusy("providerModelSaveModel", saveModel));
      } else {
        saveModelBtn.addEventListener("click", () => { void saveModel(); });
      }
    }
    const providerSel = $("providerModelActive");
    if (providerSel) {
      providerSel.addEventListener("change", () => {
        fillModelSelect();
      });
    }
    void refresh();
  }

  return { bind, refresh, fetchModels, getCatalog: () => catalog };
}