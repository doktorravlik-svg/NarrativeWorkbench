// §6.4 Stage A — read-only provider/model catalog in the Generate panel.
//
// Three layers stay separate: prompt presets (#generatePreset, §6.2),
// runtime sampling profiles (#runtimeProfile, /api/profiles) and the
// provider/model endpoint (data/providers.json). Stage A only DISPLAYS
// the effective provider/model and lists the configured catalog; it never
// swaps the endpoint (that is Stage B, later). Catalog rows and fetched
// model ids are untrusted text and render through textContent/DOM only.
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

  async function refresh() {
    try {
      const result = await api("/api/providers");
      catalog = Array.isArray(result.providers) ? result.providers : [];
      activeEntry = catalog.find(x => x && x.id === result.active_provider)
        || catalog[0] || null;
      setEffective(activeEntry);
      renderCatalog();
      status("providerModelStatus", "");
    } catch (e) {
      catalog = [];
      activeEntry = null;
      setEffective(null);
      renderCatalog();
      status("providerModelStatus",
        (t("editor.generate.providerModel.unavailable",
          "Provider catalog unavailable")) + " · " + e.message, true);
    }
  }

  function bind() {
    const btn = $("providerModelRefresh");
    if (btn) {
      if (typeof withButtonBusy === "function") {
        btn.addEventListener("click", () => withButtonBusy("providerModelRefresh", refresh));
      } else {
        btn.addEventListener("click", () => { void refresh(); });
      }
    }
    void refresh();
  }

  return { bind, refresh, fetchModels, getCatalog: () => catalog };
}
