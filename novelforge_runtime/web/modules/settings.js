// §6.4 Stage B — provider/model settings, moved out of the Generate
// panel into a dedicated settings dialog. Prompt presets stay in
// modules/presets.js (#presetsPanel in Navigator).
//
// Layers stay separate: provider/model (data/providers.json), prompt
// presets (data/presets), runtime sampling profiles (/api/profiles).
// All text renders through textContent/DOM only.

export function createSettingsFeature(deps) {
  const { $, api, status, withButtonBusy, notify, onProviderChanged, featureRegistry } = deps;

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
  const FEATURE_PREFS_KEY = "nf_feature_preferences_v1";
  const FEATURE_CASCADE_RESTORE_KEY = "nf_feature_cascade_restore_v1";
  let featurePreferences = readFeaturePreferences();
  let featureCascadeRestore = readFeatureCascadeRestore();

  function readFeaturePreferences() {
    try {
      const value = JSON.parse(localStorage.getItem(FEATURE_PREFS_KEY) || "{}");
      return value && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch { return {}; }
  }

  function readFeatureCascadeRestore() {
    try {
      const value = JSON.parse(localStorage.getItem(FEATURE_CASCADE_RESTORE_KEY) || "{}");
      if (!value || typeof value !== "object" || Array.isArray(value)) return {};
      return Object.fromEntries(Object.entries(value).filter(([name, dependents]) =>
        typeof name === "string" && Array.isArray(dependents)
        && dependents.every(dependent => typeof dependent === "string")));
    } catch { return {}; }
  }

  function forgetCascadeRestoreFor(name) {
    for (const [parent, dependents] of Object.entries(featureCascadeRestore)) {
      if (parent === name || !Array.isArray(dependents)) continue;
      const remaining = dependents.filter(dependent => dependent !== name);
      if (remaining.length) featureCascadeRestore[parent] = remaining;
      else delete featureCascadeRestore[parent];
    }
  }

  function saveFeaturePreferences() {
    try {
      localStorage.setItem(FEATURE_PREFS_KEY, JSON.stringify(featurePreferences));
      localStorage.setItem(FEATURE_CASCADE_RESTORE_KEY, JSON.stringify(featureCascadeRestore));
    } catch (error) {
      status("settingsModulesStatus", t("settings.modules.saveFailed", "Could not save module preferences: ") + error.message, true);
    }
  }

  function renderFeatureModules() {
    const host = $("settingsFeatureModules");
    if (!host || !featureRegistry) return;
    const snapshot = featureRegistry.snapshot();
    const byName = new Map(snapshot.map(item => [item.name, item]));
    const collectActiveDependents = (name, seen = new Set()) => {
      for (const other of snapshot) {
        if (other.status === "active" && other.dependencies.includes(name) && !seen.has(other.name)) {
          seen.add(other.name);
          collectActiveDependents(other.name, seen);
        }
      }
      return [...seen].map(dependentName => byName.get(dependentName)).filter(Boolean);
    };
    const collectDependencies = (name, seen = new Set(), ordered = []) => {
      const item = byName.get(name);
      if (!item) return ordered;
      for (const dependency of item.dependencies) {
        if (seen.has(dependency)) continue;
        seen.add(dependency);
        collectDependencies(dependency, seen, ordered);
        ordered.push(dependency);
      }
      return ordered;
    };
    host.replaceChildren();
    for (const item of snapshot) {
      const card = el("article", "feature-module-card");
      const main = el("div", "feature-module-main");
      const heading = el("div", "feature-module-heading");
      heading.appendChild(el("strong", "", item.name));
      const kindLabel = item.required ? t("settings.modules.core", "Core") : t("settings.modules.optional", "Optional");
      heading.appendChild(el("span", "pill", kindLabel));
      main.appendChild(heading);
      if (item.description) main.appendChild(el("p", "muted", item.description));
      const dependencies = item.dependencies.length
        ? t("settings.modules.dependencies", "Dependencies: ") + item.dependencies.join(", ")
        : t("settings.modules.noDependencies", "No dependencies");
      main.appendChild(el("small", "muted", dependencies));
      const reason = item.error || (item.status === "blocked" ? t("settings.modules.blocked", "Dependencies are unavailable") : "");
      if (reason) main.appendChild(el("p", "feature-module-error", reason));
      const actions = el("div", "feature-module-actions");
      const toggle = el("button", item.status === "active" ? "secondary" : "primary",
        item.status === "active" ? t("settings.modules.disable", "Disable") : t("settings.modules.enable", "Enable"));
      toggle.type = "button";
      const pendingRestart = item.status === "active" && featurePreferences[item.name] === false;
      const deferredUnload = item.status === "active" && !item.unloadable;
      toggle.disabled = item.required || item.status === "binding" || item.status === "failed";
      const actionLabel = pendingRestart
        ? t("settings.modules.enable", "Enable")
        : deferredUnload
          ? t("settings.modules.disableAfterRestart", "Disable after restart")
          : item.status === "active" ? t("settings.modules.disable", "Disable") : t("settings.modules.enable", "Enable");
      toggle.textContent = actionLabel;
      toggle.setAttribute("aria-label", actionLabel + " " + item.name);
      if (deferredUnload && !pendingRestart) {
        main.appendChild(el("small", "feature-module-note", t("settings.modules.restartRequired", "This module cannot be unloaded safely right now. It will be disabled on the next application start.")));
      } else if (pendingRestart) {
        main.appendChild(el("small", "feature-module-note", t("settings.modules.pendingRestart", "Disable scheduled for the next application start.")));
      }
      toggle.addEventListener("click", () => {
        try {
          if (item.status === "active" && featurePreferences[item.name] === false) {
            // Re-enable only dependents that were active and enabled before
            // this cascade. A child the user had already scheduled off stays off.
            const restoreNames = new Set(featureCascadeRestore[item.name] || []);
            forgetCascadeRestoreFor(item.name);
            for (const dependency of collectDependencies(item.name)) {
              featurePreferences[dependency] = true;
            }
            for (const dependent of collectActiveDependents(item.name)) {
              if (restoreNames.has(dependent.name)) featurePreferences[dependent.name] = true;
              forgetCascadeRestoreFor(dependent.name);
            }
            delete featureCascadeRestore[item.name];
            featurePreferences[item.name] = true;
          } else if (item.status === "active") {
            const activeDependents = collectActiveDependents(item.name);
            if (activeDependents.length && !window.confirm(t("settings.modules.cascadeConfirm", "This will also disable dependent modules: ") + activeDependents.map(x => x.name).join(", ") + ". Continue?")) return;
            const deferred = !item.unloadable || activeDependents.some(other => !other.unloadable);
            // Remember only dependents that were not already explicitly
            // disabled by the author before this parent cascade.
            featureCascadeRestore[item.name] = activeDependents
              .filter(other => featurePreferences[other.name] !== false)
              .map(other => other.name);
            forgetCascadeRestoreFor(item.name);
            if (deferred) {
              const pending = new Set([item.name, ...activeDependents.map(other => other.name)]);
              for (const name of pending) featurePreferences[name] = false;
            } else {
              const beforeDisable = new Map(snapshot.map(other => [other.name, other.status]));
              featureRegistry.disable(item.name, { cascade: activeDependents.length > 0 });
              for (const other of featureRegistry.snapshot()) {
                if (other.status === "disabled" && beforeDisable.get(other.name) === "active") featurePreferences[other.name] = false;
              }
              featurePreferences[item.name] = false;
            }
          } else {
            // Dependencies are enabled in topological order before their
            // dependent. A saved preference must never leave an enabled
            // feature permanently blocked by a disabled prerequisite.
            const restoreNames = [...(featureCascadeRestore[item.name] || [])];
            forgetCascadeRestoreFor(item.name);
            for (const dependency of collectDependencies(item.name)) {
              const current = featureRegistry.snapshot().find(other => other.name === dependency);
              if (current?.status !== "active") featureRegistry.enable(dependency);
              featurePreferences[dependency] = true;
            }
            featureRegistry.enable(item.name);
            featurePreferences[item.name] = true;
            // If this module was the parent of a previous live cascade,
            // restore its previously active dependents in dependency order.
            for (const dependentName of restoreNames) {
              for (const dependency of collectDependencies(dependentName)) {
                const current = featureRegistry.snapshot().find(other => other.name === dependency);
                if (current?.status !== "active") featureRegistry.enable(dependency);
                featurePreferences[dependency] = true;
              }
              const current = featureRegistry.snapshot().find(other => other.name === dependentName);
              if (current?.status !== "active") featureRegistry.enable(dependentName);
              featurePreferences[dependentName] = true;
              forgetCascadeRestoreFor(dependentName);
            }
            delete featureCascadeRestore[item.name];
          }
          saveFeaturePreferences();
          status("settingsModulesStatus", t("settings.modules.saved", "Module settings updated"));
          renderFeatureModules();
        } catch (error) {
          status("settingsModulesStatus", error.message, true);
          renderFeatureModules();
        }
      });
      actions.appendChild(toggle);
      const statusKey = ({
        active: "settings.modules.status.active",
        disabled: "settings.modules.status.disabled",
        registered: "settings.modules.status.registered",
        binding: "settings.modules.status.binding",
        blocked: "settings.modules.status.blocked",
        failed: "settings.modules.status.failed",
      })[item.status];
      actions.appendChild(el("span", "feature-module-state",
        statusKey ? t(statusKey, item.status) : item.status));
      card.append(main, actions);
      host.appendChild(card);
    }
  }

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

  // VRAM-resident model ids reported by the provider health probe. The
  // /api/providers/models response nests the fetch_provider_models dict
  // under "models" when it is an object rather than a bare array.
  function extractLoadedModels(result) {
    const payload = result?.models;
    if (payload && typeof payload === "object" && Array.isArray(payload.loaded_models)) {
      return payload.loaded_models;
    }
    return [];
  }

  // Switch entry.model to the first VRAM-resident model when the current
  // model is not resident (LM Studio loaded / Ollama loaded list non-empty).
  // Returns true when a switch happened.
  function switchToLoadedModel(entry, loadedModels, id) {
    if (!entry || !Array.isArray(loadedModels) || loadedModels.length === 0) return false;
    const cur = String(entry.model || "").trim();
    if (cur && loadedModels.includes(cur)) return false;
    const model = String(loadedModels[0] || "").trim();
    if (!model) return false;
    entry.model = model;
    const input = $("settingsProviderModel");
    if (input) input.value = model;
    // Persist the provider's detected VRAM model even when this is an
    // inactive catalog entry. The endpoint updates only that provider's
    // configured model; it does not switch the active provider.
    void api("/api/providers/models", { provider_id: id, model: model })
      .then(() => {
        if (id === activeEntry?.id) void refreshProviderCapabilities(id, model);
      })
      .catch(() => {});
    if (id === activeEntry?.id) {
      onProviderChanged?.({ provider: id, model: model, online: true });
    }
    return true;
  }

  // Chat models only (excludes embedding/rerank/whisper/tts/dall-e/
  // moderation — these are non-chat providers).
  function isChatModel(m) {
    const id = String(m || "").toLowerCase();
    return !/(embed|rerank|whisper|tts|embedding|reranker|cross-encoder|dall-e|moderation)/i.test(id);
  }
  function firstChatModel(models) {
    if (!Array.isArray(models)) return null;
    for (const m of models) { if (isChatModel(m)) return m; }
    return null;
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
    const cachedProbe = providerProbeCache.get(providerId);
    const cachedModels = cachedProbe?.models || [];
    const loadedModels = cachedProbe?.loaded_models || [];
    const models = cachedModels.length ? cachedModels : (entry?.models || []);
    // Chat models only (non-embedding/rerank/whisper/tts/dall-e/moderation).
    const chatModels = models.filter(isChatModel);
    const configured = entry?.model || "";
    const configuredIsLoaded = loadedModels.includes(configured);
    if (input && list) {
      list.replaceChildren();
      const userTyped = input.value || "";
      // Placeholder strings like "local-model" count as empty so a custom
      // override is never triggered by them.
      const isPlaceholder = !userTyped || userTyped === "local-model" || userTyped === "local model";
      const hasCustomOverride = !isPlaceholder && userTyped !== configured && models.length > 0;
      if (chatModels.length) {
        for (const model of chatModels) {
          const opt = document.createElement("option");
          opt.value = model;
          list.appendChild(opt);
        }
      }
      let chosen = configured;
      if (!chosen || (models.length > 0 && !models.includes(chosen) && !configuredIsLoaded)) {
        if (!hasCustomOverride && chatModels.length) chosen = chatModels[0];
      }
      input.value = chosen || (isPlaceholder ? "" : userTyped || "");
      input.setAttribute("list", "settingsProviderModelList");
    } else if (input && input.tagName === "SELECT") {
      input.replaceChildren();
      if (chatModels.length) {
        for (const model of chatModels) {
          const opt = document.createElement("option");
          opt.value = model;
          opt.textContent = model;
          input.appendChild(opt);
        }
      }
      if (configured && chatModels.includes(configured)) {
        input.value = configured;
      } else if (chatModels.length) {
        input.value = chatModels[0];
      } else {
        input.value = configured || "";
      }
    }
    if (sel) {
      sel.replaceChildren();
      if (chatModels.length) {
        for (const model of chatModels) {
          const opt = document.createElement("option");
          opt.value = model;
          opt.textContent = model;
          sel.appendChild(opt);
        }
      }
      if (configured && chatModels.includes(configured)) {
        sel.value = configured;
      } else if (chatModels.length) {
        sel.value = chatModels[0];
      } else {
        sel.value = configured || "";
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
          updateMeta();
          void probeProviderModels(entry.id, { silent: true });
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
    const prevProvider = $("settingsProviderActive")?.value?.trim();
    const prevModel = $("settingsProviderModel")?.value?.trim();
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
      // Preserve a valid typed model across the refresh: a refresh must not
      // revert the input to the stale configured "local-model" placeholder.
      if (prevProvider === activeEntry?.id && prevModel && prevModel !== "local-model") {
        const input = $("settingsProviderModel");
        if (input) input.value = prevModel;
      }
      if (activeEntry) {
        await probeProviderModels(activeEntry.id, { silent: true });
      }
      await probeAllCatalogProviders();
      // Auto-switch fallback: if the current active provider has no live
      // models (e.g. it was configured when offline), switch silently to the
      // first catalog provider that has online models.
      if (!directEntry && activeEntry) {
        const activeModels = providerProbeCache.get(activeEntry.id)?.models || [];
        if (activeModels.length === 0) {
          const fallbackEntry = catalog.find(entry => {
            const entryModels = providerProbeCache.get(entry.id)?.models || [];
            return entryModels.length > 0;
          });
          if (fallbackEntry) {
            const liveModels = providerProbeCache.get(fallbackEntry.id).models;
            const liveLoaded = providerProbeCache.get(fallbackEntry.id)?.loaded_models || [];
            const firstChatModel = liveLoaded.length > 0 ? liveLoaded[0] : (liveModels.find(isChatModel) || liveModels[0]);
            const providerSel = $("settingsProviderActive");
            if (providerSel) {
              providerSel.value = fallbackEntry.id;
              onProviderChanged?.({ provider: fallbackEntry.id, model: firstChatModel, online: true });
            }
            const modelInput = $("settingsProviderModel");
            if (modelInput) modelInput.value = firstChatModel;
            activeEntry = fallbackEntry;
            fillModelSelect();
            updateMeta();
            setEffective(fallbackEntry);
            // Show a non-blocking toast about the auto-connect
            void notify?.(t("settings.providerModel.autoConnect", "Автоподключен провайдер {provider} · {model}", { provider: fallbackEntry.id, model: firstChatModel }));
          }
        }
      }
      // Sync the header badge with the probed state of the active provider:
      // loadCatalog() runs on startup/refresh, so the badge must reflect the
      // auto-detected/kept provider and its online state without waiting for
      // an explicit "Apply".
      if (activeEntry) {
        const probedModels = providerProbeCache.get(activeEntry.id)?.models || [];
        onProviderChanged?.({ provider: activeEntry.id, model: activeEntry.model,
          online: Boolean(probedModels.length) });
      }
      syncProviderOptionLabels();
      renderProfileParams();
      status("settingsProviderStatus", "");
      if (activeEntry && !directEntry) void refreshProviderCapabilities(activeEntry.id, activeEntry.model);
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
      // Keep only chat models, excluding embed/rerank/whisper/tts/dall-e/moderation.
      const chatModels = freshModels.filter(isChatModel);
      const entry = catalog.find(e => e.id === id);
      if (entry) entry.models = chatModels;
      // Read the typed model value first: if it belongs to the freshly
      // fetched list, preserve it. Otherwise, when the configured model
      // is a placeholder or missing from the list (handles "local-model",
      // stale KoboldCPP/Ollama names), fall back to the first chat model.
      const typed = String($("settingsProviderModel")?.value || "").trim();
      if (entry) {
        if (typed && chatModels.includes(typed)) {
          entry.model = typed;
        } else if (chatModels.length > 0) {
          const cur = String(entry.model || "").trim();
          if (!cur || !chatModels.includes(cur) || cur === "local-model") {
            const firstLive = firstChatModel(chatModels) || chatModels[0];
            entry.model = firstLive;
            // Immediately update the model input so "local-model" never sticks.
            const input = $("settingsProviderModel");
            if (input) input.value = firstLive;
            // If this is the active provider, persist the replacement so
            // "local-model" is permanently removed from providers.json.
            if (id === activeEntry?.id) {
              void api("/api/providers/models", { provider_id: id, model: firstLive })
                .then(() => {})
                .catch(() => {});
              // Sync the top header badge (effective provider/model) immediately.
              onProviderChanged?.({ provider: id, model: entry.model, online: true });
            }
          }
        }
        // Prefer the VRAM-resident model: when the provider reports loaded
        // models and the current pick is not among them, switch to the
        // first loaded one and persist.
        switchToLoadedModel(entry, extractLoadedModels(result), id);
      }
      providerProbeCache.set(id, {
        models: chatModels,
        loaded_models: extractLoadedModels(result),
        ts: Date.now(),
      });
      fillModelSelect();
      if (activeEntry && activeEntry.id === id) setEffective(activeEntry);
      status("settingsProviderStatus",
        t("settings.providerModel.fetched", "Models fetched"));
      if (id === activeEntry?.id) void refreshProviderCapabilities(id, entry?.model);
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
      let models = extractModelsList(result);
      // Keep only chat models, excluding embed/rerank/whisper/tts/dall-e/moderation.
      models = models.filter(isChatModel);
      const loadedModels = extractLoadedModels(result);
      const entry = catalog.find(e => e.id === id);
      if (entry && (models.length > 0 || loadedModels.length > 0)) {
        // A VRAM-resident model always outranks the saved/typed model.
        // Only fall back to the catalog when no native loaded model exists.
        if (!loadedModels.length) {
          const cur = String(entry.model || "").trim();
          if (!cur || !models.includes(cur) || cur === "local-model") {
            entry.model = firstChatModel(models) || models[0];
            const input = $("settingsProviderModel");
            if (input) input.value = entry.model;
            if (id === activeEntry?.id) {
              void api("/api/providers/models", { provider_id: id, model: entry.model })
                .then(() => {})
                .catch(() => {});
              onProviderChanged?.({ provider: id, model: entry.model, online: true });
            }
          }
        }
        switchToLoadedModel(entry, loadedModels, id);
      }
      providerProbeCache.set(id, { models, loaded_models: loadedModels, ts: Date.now() });
      // Update the catalog status badge for this provider
      const badgeId = String(id || "").replace(/[^a-zA-Z0-9_-]/g, "_");
      const badge = document.querySelector(`[data-probe-id="${badgeId}"]`);
      if (badge) {
        badge.textContent = models.length > 0
          ? t("settings.providerModel.onlineBadge", "● онлайн · {count}", { count: models.length })
          : t("settings.providerModel.offlineBadge", "○ офлайн");
        badge.className = models.length > 0 ? "pill check-good" : "pill check-neutral";
      }
      // If this is the active provider entry, sync UI state
      if (activeEntry && activeEntry.id === id) {
        setEffective(activeEntry);
        syncProviderOptionLabels();
      }
      if (models.length === 1 && silent) {
        const modelInput = $("settingsProviderModel");
        const modelSelect = $("settingsProviderModelSelect");
        const singleModel = loadedModels.length
          ? loadedModels[0]
          : (isChatModel(models[0]) ? models[0] : (firstChatModel(models) || models[0]));
        if (modelInput) modelInput.value = singleModel;
        if (modelSelect) modelSelect.value = singleModel;
        status("settingsProviderStatus",
          t("settings.providerModel.loadedSingle", "Загружена: {model}", { model: singleModel }));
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
      // Update badge to offline
      const badgeId = String(id || "").replace(/[^a-zA-Z0-9_-]/g, "_");
      const badge = document.querySelector(`[data-probe-id="${badgeId}"]`);
      if (badge) {
        badge.textContent = t("settings.providerModel.offlineBadge", "○ офлайн");
        badge.className = "pill check-neutral";
      }
      if (activeEntry && activeEntry.id === id) {
        setEffective(activeEntry);
        syncProviderOptionLabels();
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
        providerProbeCache.set(id, {
          models,
          loaded_models: extractLoadedModels(result),
          ts: Date.now(),
        });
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

  let capabilityViewSeq = 0;
  let capabilitySnapshot = null;

  function renderCapabilitySnapshot(snapshot, note = "") {
    const host = $("settingsProviderCapabilities");
    const summary = $("settingsProviderCapabilitySummary");
    const list = $("settingsProviderCapabilityList");
    if (!host || !summary || !list) return;
    list.replaceChildren();
    if (!snapshot) {
      summary.textContent = note || t("settings.providerModel.capabilitiesUnknown",
        "Capabilities have not been checked for this model.");
      return;
    }
    const version = snapshot.provider_version || t("settings.providerModel.versionUnknown", "version unknown");
    summary.textContent = (snapshot.provider_id || "") + " · " + (snapshot.model || "")
      + " · server " + version;
    const labels = {
      tool_calls: t("settings.providerModel.capability.toolCalls", "Tool calls"),
      structured_output: t("settings.providerModel.capability.structuredOutput", "Structured output"),
      reasoning: t("settings.providerModel.capability.reasoning", "Reasoning"),
      vision: t("settings.providerModel.capability.vision", "Vision"),
      audio: t("settings.providerModel.capability.audio", "Audio"),
      transcription: t("settings.providerModel.capability.transcription", "Transcription"),
      embeddings: t("settings.providerModel.capability.embeddings", "Embeddings"),
      image_generation: t("settings.providerModel.capability.imageGeneration", "Image generation"),
      websearch: t("settings.providerModel.capability.websearch", "Web search"),
      mcp: t("settings.providerModel.capability.mcp", "MCP")
    };
    for (const [key, label] of Object.entries(labels)) {
      const item = snapshot.capabilities?.[key];
      if (!item) continue;
      const row = el("div", "settings-capability-row");
      row.appendChild(el("span", "settings-capability-name", label));
      const modelState = item.model || "unknown";
      const serverState = item.server || "unknown";
      const clientState = item.client || "unknown";
      let detail = "model " + modelState;
      if (serverState !== "unknown") detail += " · server " + serverState;
      if (clientState !== "unknown") detail += " · client " + clientState;
      const stateClass = modelState === "supported" ? "check-good"
        : modelState === "unsupported" ? "check-neutral" : "check-neutral";
      row.appendChild(el("span", "pill " + stateClass, detail));
      list.appendChild(row);
    }
    if (snapshot.model_probe?.probed_at) {
      list.appendChild(el("small", "muted",
        "Behavioral probe: " + snapshot.model_probe.probed_at
        + (snapshot.model_probe.provider_version ? " · " + snapshot.model_probe.provider_version : "")));
    }
    if (note) list.appendChild(el("small", "muted", note));
  }

  async function refreshProviderCapabilities(providerId, expectedModel) {
    const id = String(providerId || "").trim();
    if (!id || id === "direct") {
      capabilitySnapshot = null;
      renderCapabilitySnapshot(null, t("settings.providerModel.directCapabilities",
        "Direct connection capabilities are not yet probed."));
      return;
    }
    const seq = ++capabilityViewSeq;
    renderCapabilitySnapshot(null, t("settings.providerModel.capabilitiesLoading",
      "Checking provider capability metadata…"));
    try {
      const result = await api("/api/providers/capabilities?provider_id=" + encodeURIComponent(id));
      if (seq !== capabilityViewSeq) return;
      const snapshot = result.capabilities;
      const currentId = $("settingsProviderActive")?.value?.trim();
      const typedModel = $("settingsProviderModel")?.value?.trim();
      if (currentId !== id) return;
      if (expectedModel && typedModel && typedModel !== expectedModel) {
        capabilitySnapshot = null;
        renderCapabilitySnapshot(null, t("settings.providerModel.applyBeforeCapabilities",
          "Apply the selected model before viewing its capability status."));
        return;
      }
      if (!snapshot || (expectedModel && snapshot.model !== expectedModel)) {
        capabilitySnapshot = null;
        renderCapabilitySnapshot(null, t("settings.providerModel.modelMismatch",
          "Capability data belongs to a different model; apply the current selection."));
        return;
      }
      capabilitySnapshot = snapshot;
      renderCapabilitySnapshot(snapshot);
    } catch (error) {
      if (seq !== capabilityViewSeq) return;
      capabilitySnapshot = null;
      renderCapabilitySnapshot(null, t("settings.providerModel.capabilitiesUnavailable",
        "Capability information is unavailable."));
    }
  }

  async function runModelCapabilityProbe() {
    const providerId = $("settingsProviderActive")?.value?.trim();
    const entry = catalog.find(item => item.id === providerId);
    const configuredModel = String(entry?.model || "").trim();
    const typedModel = String($("settingsProviderModel")?.value || "").trim();
    if (!providerId || providerId === "direct") {
      status("settingsProviderCapabilityStatus",
        t("settings.providerModel.probeRequiresCatalog", "Select a configured provider first."), true);
      return;
    }
    if (!configuredModel || (typedModel && typedModel !== configuredModel)) {
      status("settingsProviderCapabilityStatus",
        t("settings.providerModel.applyBeforeProbe", "Apply the selected model before probing."), true);
      return;
    }
    const accepted = window.confirm(t("settings.providerModel.probeConfirm",
      "This sends two short test generations (up to 64 tokens each) to the selected model. The synthetic tool is never executed. Continue?"));
    if (!accepted) return;
    const button = $("settingsProviderCapabilityProbe");
    if (button) button.disabled = true;
    status("settingsProviderCapabilityStatus",
      t("settings.providerModel.probing", "Running model capability probes…"));
    try {
      const result = await api("/api/providers/capabilities/probe", {
        provider_id: providerId,
        probes: ["tool_calls", "structured_output"],
        confirm: true
      });
      if (result.report?.model !== configuredModel) {
        throw new Error("Probe report model identity mismatch");
      }
      await refreshProviderCapabilities(providerId, configuredModel);
      status("settingsProviderCapabilityStatus",
        result.report.applied_to_runtime
          ? t("settings.providerModel.probeApplied", "Probe complete; results applied to the active Runtime model.")
          : t("settings.providerModel.probeSavedNotActive", "Probe complete; this provider/model is not the active Runtime model."));
    } catch (error) {
      status("settingsProviderCapabilityStatus",
        t("settings.providerModel.probeFailed", "Capability probe failed.")
          + " · " + error.message, true);
    } finally {
      if (button) button.disabled = false;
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
      // The submitted value is authoritative for this Apply operation.
      // The API may return a stale catalog snapshot while its persisted model
      // has already been updated, so never let activeEntry.model shadow input.
      const appliedModel = model || activeEntry?.model || "";
      if (activeEntry) activeEntry.model = appliedModel;
      const modelInputAfterSave = $("settingsProviderModel");
      if (modelInputAfterSave) modelInputAfterSave.value = appliedModel;
      void refreshProviderCapabilities(providerId, appliedModel);
      // Applying a model is a successful explicit configuration change. Update
      // the header immediately instead of probing /health, whose cached model
      // may lag behind the just-saved selection.
      onProviderChanged?.({ provider: providerId, model: appliedModel, online: true });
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
      void refreshProviderCapabilities("direct", directEntry.model);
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
    onProviderChanged?.({ provider: activeEntry?.id || "", model: activeEntry?.model || "" });
    if (activeEntry) void refreshProviderCapabilities(activeEntry.id, activeEntry.model);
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
    const tabs = ["connection", "modelParams", "systemStats", "modules"];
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
    if (tabName === "modules") renderFeatureModules();
  }

  // ---- Profile management ----
  // Built-in profiles are read-only on the backend; UI edits are persisted
  // under a custom name (see saveProfile).
  const BUILTIN_PROFILE_NAMES = ["stable", "balanced", "creative", "precise"];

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

// 2026 inference standards: architecture/dialect detection, one-click MoE
  // preset, and reasoning trigger/budget controls (Direct-connection only for
  // manual tuning; provider/preset-managed otherwise).
  const MOE_PATTERNS = [
    /moe/i, /a4b/i, /a3b/i, /a22b/i, /8x7b/i, /8x22b/i,
    /deepseek-v[23]/i, /qwen3.*a3b/i, /mixtral/i,
  ];
  const STRICT_REASONING_PATTERNS = [/\bo1\b/i, /\bo3\b/i, /deepseek-r1/i, /\bqwq\b/i];
  const HYBRID_THINKING_PATTERNS = [
    /qwen3/i, /gemma-?4/i, /thinking/i, /reasoner/i, /reasoning/i,
    /claude-3-7/i, /claude-4/i, /gemini-2\.5/i, /gemini-3/i,
  ];

  function detectModelCapabilities(modelName) {
    const name = String(modelName || "");
    const isStrictReasoning = STRICT_REASONING_PATTERNS.some((p) => p.test(name));
    const isHybridThinking = HYBRID_THINKING_PATTERNS.some((p) => p.test(name));
    const isMoE = MOE_PATTERNS.some((p) => p.test(name));
    let defaultTrigger = "api_effort";
    if (/qwen3/i.test(name)) defaultTrigger = "slash_think";
    else if (/gemma-?4/i.test(name)) defaultTrigger = "template_kwargs";
    else if (/claude|gemini/i.test(name)) defaultTrigger = "budget";
    return { isStrictReasoning, isHybridThinking, isMoE, defaultTrigger };
  }

  function isMoEModel(modelName) { return detectModelCapabilities(modelName).isMoE; }
  function isReasoningModel(modelName) {
    const c = detectModelCapabilities(modelName);
    return c.isStrictReasoning || c.isHybridThinking;
  }

  function applyMoEPresetToSliders() {
    const moeDefaults = {
      temperature: 0.85, top_p: 0.92, min_p: 0.04, top_k: 64, rep_pen: 1.02,
      dry_multiplier: 0.8, dry_base: 1.75, dry_allowed_length: 2,
      xtc_threshold: 0.1, xtc_probability: 0.5,
    };
    for (const [key, val] of Object.entries(moeDefaults)) {
      const input = $("settingsProfile_" + key);
      if (input && input.type === "range") {
        input.value = String(val);
        input.dispatchEvent(new Event("input", { bubbles: true }));
      }
    }
    notify(t("settings.modelParams.moeApplied", "Applied MoE preset (soft rep_pen, DRY & XTC)"));
  }

  function renderProfileParams() {
    const profile = profiles[activeProfileName] || {};
    const basicHost = $("settingsBasicParams");
    const advHost = $("settingsAdvancedParams");
    const panelHost = $("panelModelParams");
    if (basicHost) basicHost.replaceChildren();
    if (advHost) advHost.replaceChildren();

    const isDirectMode = activeEntry?.id === "direct";
    const directModel = activeEntry?.model || "";
    const caps = detectModelCapabilities(directModel);
    const isReasoning = isDirectMode && (activeEntry?.is_reasoning === true || caps.isStrictReasoning || caps.isHybridThinking);
    const isMoE = isDirectMode && caps.isMoE;

    // 1. Direct-only notice + locking outside Direct mode.
    let noticeEl = panelHost?.querySelector(".direct-only-notice");
    if (!isDirectMode) {
      if (!noticeEl) {
        noticeEl = el("div", "direct-only-notice muted");
        noticeEl.textContent = t("settings.modelParams.directOnly",
          "Model parameters are managed by the selected provider and preset. Manual tuning is available only in Direct connection mode.");
        const section = panelHost?.querySelector(".settings-section");
        if (section) section.prepend(noticeEl);
      }
      for (const input of panelHost?.querySelectorAll("input, select, button.moe-preset-btn") || []) {
        if (input.id !== "settingsProfileSelect") input.disabled = true;
      }
      if (basicHost) basicHost.style.opacity = "0.5";
      if (advHost) advHost.style.opacity = "0.5";
    } else {
      if (noticeEl) noticeEl.remove();
      for (const input of panelHost?.querySelectorAll("input, select, button.moe-preset-btn") || []) {
        input.disabled = false;
      }
      if (basicHost) basicHost.style.opacity = "1";
      if (advHost) advHost.style.opacity = "1";
    }

    // 2. MoE badge + one-click preset (Direct only).
    let moeWrap = panelHost?.querySelector(".moe-controls-wrap");
    if (isDirectMode) {
      if (!moeWrap) {
        moeWrap = el("div", "row moe-controls-wrap");
        const profileSelect = $("settingsProfileSelect");
        (profileSelect?.parentElement || panelHost)?.appendChild(moeWrap);
      }
      moeWrap.replaceChildren();
      if (isMoE) {
        const badge = el("span", "pill check-good", t("settings.modelParams.moeBadge", "MoE Architecture"));
        badge.title = t("settings.modelParams.moeHint", "Mixture-of-Experts detected: keep rep_pen <= 1.05 and use DRY/XTC.");
        moeWrap.appendChild(badge);
      }
      const moeBtn = el("button", "secondary moe-preset-btn", t("settings.modelParams.applyMoe", "Apply MoE Preset"));
      moeBtn.type = "button";
      moeBtn.addEventListener("click", applyMoEPresetToSliders);
      moeWrap.appendChild(moeBtn);
    } else if (moeWrap) {
      moeWrap.remove();
    }

    // 3. Reasoning control + trigger + budget (any Direct model).
    let reasoningBox = panelHost?.querySelector(".reasoning-control-box");
    if (isDirectMode) {
      if (!reasoningBox) {
        reasoningBox = el("div", "stack reasoning-control-box");
        const basicSection = basicHost?.closest(".settings-section");
        if (basicSection) basicSection.before(reasoningBox);
        else if (panelHost) panelHost.appendChild(reasoningBox);
      }
      reasoningBox.replaceChildren();

      const rowEffort = el("div", "slider-row");
      const lblEffort = el("label", "slider-label", t("settings.modelParams.reasoningControl", "Thinking / Reasoning"));
      const selEffort = document.createElement("select");
      selEffort.id = "settingsReasoningControl";
      selEffort.dataset.param = "reasoning_control";
      const effortOpts = [
        ["off", t("settings.modelParams.reasoningOff", "Off (disabled)")],
        ["minimal", t("settings.modelParams.reasoningMinimal", "Minimal (fast check)")],
        ["low", t("settings.modelParams.reasoningLow", "Limited: Low")],
        ["medium", t("settings.modelParams.reasoningMedium", "Limited: Medium")],
        ["high", t("settings.modelParams.reasoningHigh", "On: High")],
        ["xhigh", t("settings.modelParams.reasoningXHigh", "On: X-High (deep)")],
      ];
      for (const [val, text] of effortOpts) {
        const o = document.createElement("option");
        o.value = val; o.textContent = text;
        selEffort.appendChild(o);
      }
      const initialEffort = profile.reasoning_effort === "none" ? "off"
        : (profile.reasoning_effort || (isReasoning ? "medium" : "off"));
      selEffort.value = initialEffort;
      lblEffort.appendChild(selEffort);
      rowEffort.appendChild(lblEffort);

      const rowTrigger = el("div", "slider-row");
      const lblTrigger = el("label", "slider-label", t("settings.modelParams.reasoningTrigger", "Thinking Trigger"));
      const selTrigger = document.createElement("select");
      selTrigger.id = "settingsReasoningTrigger";
      selTrigger.dataset.param = "reasoning_trigger";
      const triggerOpts = [
        ["api_effort", "API reasoning_effort (OpenAI / OpenRouter)"],
        ["template_kwargs", "Template Kwargs enable_thinking (LM Studio / vLLM)"],
        ["slash_think", "Prompt Tag /think & /no_think (Qwen 3)"],
        ["tag_think", "XML Prefill <think> (Gemma 4 / DeepSeek / Kobold)"],
        ["budget", "Token Budget thinking_budget (Claude / Gemini)"],
      ];
      for (const [val, text] of triggerOpts) {
        const o = document.createElement("option");
        o.value = val; o.textContent = text;
        selTrigger.appendChild(o);
      }
      selTrigger.value = profile.reasoning_trigger || caps.defaultTrigger;
      lblTrigger.appendChild(selTrigger);
      rowTrigger.appendChild(lblTrigger);

      const rowBudget = el("div", "slider-row");
      const lblBudget = el("label", "slider-label", t("settings.modelParams.thinkingBudget", "Thinking Budget (tokens)"));
      const inpBudget = document.createElement("input");
      inpBudget.type = "range";
      inpBudget.id = "settingsProfile_thinking_budget";
      inpBudget.dataset.param = "thinking_budget";
      inpBudget.min = "0"; inpBudget.max = "65536"; inpBudget.step = "256";
      inpBudget.value = String(profile.thinking_budget ?? 2048);
      const valBudget = el("span", "slider-value", inpBudget.value);
      inpBudget.addEventListener("input", () => { valBudget.textContent = inpBudget.value; });
      lblBudget.append(inpBudget, valBudget);
      rowBudget.appendChild(lblBudget);

      reasoningBox.append(rowEffort, rowTrigger, rowBudget);

      const syncThinkingUi = () => {
        const off = selEffort.value === "off";
        selTrigger.disabled = off;
        inpBudget.disabled = off;
        const lockSampling = caps.isStrictReasoning && selTrigger.value === "api_effort" && !off;
        const advSection = document.querySelector("#panelModelParams details.advanced-details");
        if (advSection) {
          advSection.style.opacity = lockSampling ? "0.5" : "1";
          advSection.style.pointerEvents = lockSampling ? "none" : "auto";
        }
      };
      selEffort.addEventListener("change", syncThinkingUi);
      selTrigger.addEventListener("change", syncThinkingUi);
      syncThinkingUi();
    } else if (reasoningBox) {
      reasoningBox.remove();
    }

    // 4. 2026 basic + advanced params.
    const basicParams = [
      { key: "temperature", label: "Temperature", min: 0, max: 2, step: 0.05 },
      { key: "top_p", label: "Top P", min: 0, max: 1, step: 0.01 },
      { key: "min_p", label: "Min P", min: 0, max: 1, step: 0.01 },
      { key: "top_k", label: "Top K", min: 0, max: 500, step: 1 },
      { key: "max_tokens", label: "Max Tokens", min: 128, max: 32768, step: 128 },
    ];
    const advParams = [
      { key: "top_nsigma", label: "Top-nσ (0 = off)", min: 0, max: 5, step: 0.1 },
      { key: "adaptive_target", label: "Adaptive-P Target (0 = off)", min: 0, max: 1, step: 0.05 },
      { key: "dynatemp_range", label: "Dynamic Temp Range", min: 0, max: 2, step: 0.05 },
      { key: "rep_pen", label: "Repetition Penalty", min: 0.8, max: 2, step: 0.02 },
      { key: "presence_penalty", label: "Presence Penalty", min: -2, max: 2, step: 0.05 },
      { key: "frequency_penalty", label: "Frequency Penalty", min: -2, max: 2, step: 0.05 },
      { key: "dry_multiplier", label: "DRY Multiplier", min: 0, max: 5, step: 0.05 },
      { key: "dry_base", label: "DRY Base", min: 1, max: 4, step: 0.05 },
      { key: "dry_allowed_length", label: "DRY Allowed Length", min: 1, max: 20, step: 1 },
      { key: "dry_penalty_last_n", label: "DRY Penalty Last N", min: 0, max: 32768, step: 128 },
      { key: "xtc_threshold", label: "XTC Threshold", min: 0, max: 1, step: 0.01 },
      { key: "xtc_probability", label: "XTC Probability", min: 0, max: 1, step: 0.01 },
      { key: "seed", label: "Seed (-1 = random)", min: -1, max: 2147483647, step: 1 },
      { key: "cache_prompt", label: "Prompt Caching (KV Cache)", isCheckbox: true },
      { key: "stop", label: "Stop sequences (comma-separated)", isText: true },
    ];
    const PARAM_I18N = "settings.modelParams.";
    const makeRow = (p) => {
      const row = el("div", "slider-row");
      const label = el("label", p.isCheckbox ? "check-row" : "slider-label");
      const labelText = t(PARAM_I18N + p.key, p.label);
      if (p.isCheckbox) {
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.id = "settingsProfile_" + p.key;
        cb.dataset.param = p.key;
        cb.checked = profile[p.key] !== false;
        label.append(cb, document.createTextNode(" " + labelText));
      } else if (p.isText) {
        label.textContent = labelText;
        const input = document.createElement("input");
        input.type = "text";
        input.value = Array.isArray(profile[p.key]) ? profile[p.key].join(", ") : (profile[p.key] || "");
        input.id = "settingsProfile_" + p.key;
        input.dataset.param = p.key;
        input.placeholder = t("settings.modelParams.stopPlaceholder", "e.g. User:, Human:");
        label.appendChild(input);
      } else {
        label.textContent = labelText;
        const input = document.createElement("input");
        input.type = "range";
        input.min = String(p.min);
        input.max = String(p.max);
        input.step = String(p.step);
        const defaultValue = (p.key === "top_nsigma" || p.key === "adaptive_target" || p.key === "dynatemp_range") ? 0 : "";
        input.value = String(profile[p.key] ?? defaultValue);
        input.id = "settingsProfile_" + p.key;
        input.dataset.param = p.key;
        const valueSpan = el("span", "slider-value", input.value);
        input.addEventListener("input", () => { valueSpan.textContent = input.value; });
        label.append(input, valueSpan);
      }
      row.appendChild(label);
      return row;
    };
    for (const p of basicParams) basicHost?.appendChild(makeRow(p));
    for (const p of advParams) advHost?.appendChild(makeRow(p));
  }

  async function saveProfile() {
    let name = $("settingsProfileSelect")?.value?.trim();
    if (!name) return;
    // Built-ins are read-only backend profiles: persist edits under a custom
    // name so "Save profile" always succeeds and the custom profile becomes
    // the active one in the select.
    if (BUILTIN_PROFILE_NAMES.includes(name)) name = "direct_custom";
    const profile = {};
    for (const input of document.querySelectorAll("#panelModelParams [data-param]")) {
      const key = input.dataset.param;
      if (input.type === "checkbox") {
        profile[key] = input.checked;
      } else if (input.type === "text") {
        const val = input.value.trim();
        if (val) profile[key] = val.split(",").map((s) => s.trim()).filter(Boolean);
      } else if (input.tagName === "SELECT") {
        const val = input.value;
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
    if (!name || BUILTIN_PROFILE_NAMES.includes(name)) {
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
          String(p.prompt_tokens ?? p.input_tokens ?? 0),
          String(p.completion_tokens ?? p.output_tokens ?? 0),
          typeof p.cache_hit_rate === "number" ? (p.cache_hit_rate * 100).toFixed(1) + "%" : "—",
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
        const providerId = providerSel?.value?.trim();
        // A typed model value belonging to the previously selected
        // provider is stale for the new provider: clear it unless it
        // belongs to the new provider's model list.
        const modelInput = $("settingsProviderModel");
        if (modelInput && providerId) {
          const typed = String(modelInput.value || "").trim();
          if (typed) {
            const cached = providerProbeCache.get(providerId)?.models || [];
            const entry = catalog.find(e => e.id === providerId);
            const entryModels = entry?.models || [];
            if (!cached.includes(typed) && !entryModels.includes(typed)) modelInput.value = "";
          }
        }
        fillModelSelect();
        updateMeta();
        if (providerId) {
          void probeProviderModels(providerId, { silent: true });
          const selectedEntry = catalog.find(item => item.id === providerId);
          void refreshProviderCapabilities(providerId, selectedEntry?.model);
        }
      });
    }
    const capabilityBtn = $("settingsProviderCapabilityProbe");
    if (capabilityBtn) capabilityBtn.addEventListener("click", () => { void runModelCapabilityProbe(); });
    const modelCapabilityInput = $("settingsProviderModel");
    if (modelCapabilityInput) modelCapabilityInput.addEventListener("change", () => {
      const providerId = $("settingsProviderActive")?.value?.trim();
      const entry = catalog.find(item => item.id === providerId);
      if (entry && modelCapabilityInput.value.trim() !== String(entry.model || "").trim()) {
        capabilitySnapshot = null;
        renderCapabilitySnapshot(null, t("settings.providerModel.applyBeforeCapabilities",
          "Apply the selected model before viewing its capability status."));
      }
    });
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
    // When the model input is focused/clicked, if its value is a
    // placeholder like "local-model" (not present in the datalist),
    // clear it so the <datalist> dropdown shows all available models.
    // If the user typed a real model name, keep it selected so they can
    // type/replace without first erasing it.
    const modelInput = $("settingsProviderModel");
    if (modelInput) {
      const clearPlaceholder = () => {
        const val = modelInput.value || "";
        // Only clear the placeholder, never a real model name the user typed.
        if (val === "local-model" || val === "local model") {
          modelInput.value = "";
        }
      };
      modelInput.addEventListener("focus", () => {
        clearPlaceholder();
        // Select typed text so user can type/replace without first erasing.
        const val = modelInput.value || "";
        if (val && val !== "local-model" && val !== "local model") {
          modelInput.select();
        }
      });
      modelInput.addEventListener("click", () => {
        clearPlaceholder();
      });
      // Auto-persist model whenever the user finishes typing/selecting a
      // non-empty, non-placeholder value.
      modelInput.addEventListener("change", () => {
        const val = (modelInput.value || "").trim();
        if (!val || val === "local-model" || val === "local model") return;
        const providerId = ($("settingsProviderActive")?.value || activeEntry?.id || "").trim();
        const entry = catalog.find(e => e.id === providerId);
        if (!entry) return;
        // Update in-memory entry model and UI immediately.
        entry.model = val;
        setEffective(activeEntry);
        // Silently persist to server if this is the active provider.
        if (providerId && providerId === activeEntry?.id) {
          void api("/api/providers/models", { provider_id: providerId, model: val })
            .then(() => {})
            .catch(() => {});
        }
        onProviderChanged?.({ provider: providerId, model: val, online: true });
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

    // Synopsis / Memory Runner (Stage 6.2)
    const synopsisEnabled = $("settingsSynopsisEnabled");
    const synopsisProfile = $("settingsSynopsisProfile");
    const synopsisProfileVersion = $("settingsSynopsisProfileVersion");
    const synopsisSaveBtn = $("settingsSynopsisSave");
    const runnerRefreshBtn = $("settingsRunnerRefresh");
    const queueLoadBtn = $("settingsQueueLoad");
    const runDispatchBtn = $("settingsRunDispatch");

    // DOM builder helpers for table rendering
    function createTable(headers, rows) {
      const table = document.createElement("table");
      table.className = "stats-matrix-table";
      const thead = document.createElement("thead");
      const headRow = document.createElement("tr");
      for (const h of headers) {
        const th = document.createElement("th");
        th.scope = "col";
        th.textContent = h;
        headRow.appendChild(th);
      }
      thead.appendChild(headRow);
      table.appendChild(thead);
      const tbody = document.createElement("tbody");
      for (const row of rows) {
        const tr = document.createElement("tr");
        for (const cell of row) {
          const td = document.createElement("td");
          if (cell.element) {
            // Use pre-built element (e.g., status span, actions td)
            td.appendChild(cell.element);
          } else if (cell.bold) {
            const b = document.createElement("b");
            b.textContent = cell.text;
            td.appendChild(b);
          } else {
            td.textContent = cell.text;
          }
          if (cell.className) td.className = cell.className;
          if (cell.style) td.style.cssText = cell.style;
          if (cell.title) td.title = cell.title;
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      return table;
    }

    function clearAndAppend(host, node) {
      if (!host) return;
      host.replaceChildren();
      host.appendChild(node);
    }

    async function loadSynopsisSettings() {
      try {
        if (!state?.branch) return;
        const resp = await api("/api/settings/chapter-synopsis?branch_uid=" + encodeURIComponent(state.branch));
        const s = resp?.settings || {};
        if (synopsisEnabled) synopsisEnabled.checked = !!s.enabled;
        if (synopsisProfile) synopsisProfile.value = s.profile_id || "summary";
        if (synopsisProfileVersion) synopsisProfileVersion.value = s.profile_version || "1";
      } catch (e) {
        status("settingsSynopsisStatus", e.message, true);
      }
    }

    async function saveSynopsisSettings() {
      try {
        if (!state?.branch) return;
        const payload = {
          enabled: synopsisEnabled?.checked ?? false,
          profile_id: synopsisProfile?.value?.trim() || "summary",
          profile_version: synopsisProfileVersion?.value?.trim() || "1",
        };
        await api("/api/settings/chapter-synopsis", { method: "POST", body: JSON.stringify(payload), headers: { "Content-Type": "application/json" } });
        await loadSynopsisSettings();
        status("settingsSynopsisStatus", t("settings.system.synopsisRunner.save", "Settings saved."));
      } catch (e) {
        status("settingsSynopsisStatus", e.message, true);
      }
    }

    async function loadRunnerStatus() {
      try {
        if (!state?.branch) return;
        const resp = await api("/api/memory-queue/runner?branch_uid=" + encodeURIComponent(state.branch));
        const counts = resp?.counts || {};
        const dispatch = resp?.dispatch || {};
        // Update dispatch UI
        if (synopsisEnabled) synopsisEnabled.checked = !!dispatch.enabled;
        if (synopsisProfile) synopsisProfile.value = dispatch.profile_id || "summary";
        if (synopsisProfileVersion) synopsisProfileVersion.value = dispatch.profile_version || "1";
        // Render counts using DOM builders
        const host = $("settingsRunnerCounts");
        if (!host) return;
        const taskTypes = ["generate_summary", "extract_proposals_from_candidate"];
        const statuses = ["pending", "retry_wait", "leased", "completed", "cancelled", "quarantined"];
        const headers = [t("settings.system.synopsisRunner.taskType")].concat(statuses.map(st => t("settings.system.synopsisRunner." + st)));
        const rows = [];
        for (const tt of taskTypes) {
          const row = [{ text: tt, bold: true }];
          for (const st of statuses) {
            const key = tt + ":" + st;
            row.push({ text: String(counts[key] ?? 0), className: "muted" });
          }
          rows.push(row);
        }
        clearAndAppend(host, createTable(headers, rows));
      } catch (e) {
        status("settingsRunnerStatus", e.message, true);
      }
    }

    async function loadQueue() {
      try {
        if (!state?.branch) return;
        const taskType = $("settingsQueueTaskType")?.value || "generate_summary";
        const statusFilter = $("settingsQueueStatus")?.value || "";
        const resp = await api("/api/memory-queue/status?branch_uid=" + encodeURIComponent(state.branch)
          + "&task_type=" + encodeURIComponent(taskType)
          + (statusFilter ? "&status=" + encodeURIComponent(statusFilter) : ""));
        const tasks = resp?.tasks || [];
        const host = $("settingsQueueList");
        if (!host) return;
        if (!tasks.length) {
          const p = document.createElement("p");
          p.className = "muted";
          p.textContent = t("settings.system.synopsisRunner.emptyQueue", "No tasks found.");
          host.replaceChildren(p);
          return;
        }
        const headers = [
          "Task UID",
          "Target",
          "Status",
          "Attempts",
          "Error",
          "Quarantine",
          "Created",
          "Actions"
        ];
        const rows = [];
        for (const task of tasks) {
          const taskUid = task.task_uid || "";
          const target = task.target_type + ":" + task.target_uid;
          const statusStr = task.status || "";
          const attempts = task.attempts + "/" + task.max_attempts;
          const error = task.last_error || "";
          const quarantine = task.quarantine_reason || "";
          const created = task.created_at ? new Date(task.created_at * 1000).toISOString().replace("T", " ").slice(0, 19) : "";
          // Create action buttons as DOM elements
          const actionsTd = document.createElement("td");
          if (statusStr === "quarantined") {
            const replayBtn = document.createElement("button");
            replayBtn.type = "button";
            replayBtn.className = "secondary small";
            replayBtn.dataset.queueReplay = taskUid;
            replayBtn.textContent = t("settings.system.synopsisRunner.replay", "Replay");
            actionsTd.appendChild(replayBtn);
          }
          if (["pending", "retry_wait", "leased"].includes(statusStr)) {
            const cancelBtn = document.createElement("button");
            cancelBtn.type = "button";
            cancelBtn.className = "secondary small danger";
            cancelBtn.dataset.queueCancel = taskUid;
            cancelBtn.textContent = t("settings.system.synopsisRunner.cancel", "Cancel");
            actionsTd.appendChild(cancelBtn);
          }
          const statusSpan = document.createElement("span");
          statusSpan.className = "pill";
          statusSpan.textContent = statusStr;
          rows.push([
            { text: taskUid, className: "muted", style: "translate: no" },
            { text: target },
            { text: "", className: "", element: statusSpan },
            { text: attempts, className: "muted" },
            { text: error, className: "muted", style: "max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap", title: error },
            { text: quarantine, className: "muted", style: "max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap", title: quarantine },
            { text: created, className: "muted" },
            { text: "", element: actionsTd }
          ]);
        }
        clearAndAppend(host, createTable(headers, rows));
      } catch (e) {
        status("settingsQueueStatus", e.message, true);
      }
    }

    async function dispatchBatch() {
      try {
        if (!state?.branch) return;
        const taskType = $("settingsRunTaskType")?.value || "generate_summary";
        const batch = parseInt($("settingsRunBatch")?.value || "10", 10);
        const resp = await api("/api/memory-queue/run", { method: "POST", body: JSON.stringify({ branch_uid: state.branch, task_type: taskType, batch }), headers: { "Content-Type": "application/json" } });
        status("settingsRunStatus", t("settings.system.synopsisRunner.dispatched", "Dispatched {count} tasks.", { count: resp?.dispatched || 0 }));
        await loadRunnerStatus();
        await loadQueue();
      } catch (e) {
        status("settingsRunStatus", e.message, true);
      }
    }

    // Event delegation for queue actions
    document.addEventListener("click", async (e) => {
      const replayBtn = e.target instanceof Element ? e.target.closest("[data-queue-replay]") : null;
      if (replayBtn) {
        const taskUid = replayBtn.dataset.queueReplay;
        const reason = prompt(t("settings.system.synopsisRunner.replayReason", "Reason for replay:"));
        if (!reason) return;
        try {
          await api("/api/memory-queue/replay", { method: "POST", body: JSON.stringify({ branch_uid: state.branch, task_uid: taskUid, reason }), headers: { "Content-Type": "application/json" } });
          notify(t("settings.system.synopsisRunner.replayed", "Task replayed."));
          await loadRunnerStatus();
          await loadQueue();
        } catch (err) {
          notify(err.message, true);
        }
        return;
      }
      const cancelBtn = e.target instanceof Element ? e.target.closest("[data-queue-cancel]") : null;
      if (cancelBtn) {
        const taskUid = cancelBtn.dataset.queueCancel;
        if (!confirm(t("settings.system.synopsisRunner.confirmCancel", "Cancel this task?"))) return;
        try {
          await api("/api/memory-queue/cancel", { method: "POST", body: JSON.stringify({ branch_uid: state.branch, task_uid: taskUid, reason: "Cancelled via UI" }), headers: { "Content-Type": "application/json" } });
          notify(t("settings.system.synopsisRunner.cancelled", "Task cancelled."));
          await loadRunnerStatus();
          await loadQueue();
        } catch (err) {
          notify(err.message, true);
        }
        return;
      }
    });

    if (synopsisSaveBtn) {
      if (typeof withButtonBusy === "function") {
        synopsisSaveBtn.addEventListener("click", () => withButtonBusy("settingsSynopsisSave", saveSynopsisSettings));
      } else {
        synopsisSaveBtn.addEventListener("click", () => { void saveSynopsisSettings(); });
      }
    }
    if (runnerRefreshBtn) {
      if (typeof withButtonBusy === "function") {
        runnerRefreshBtn.addEventListener("click", () => withButtonBusy("settingsRunnerRefresh", loadRunnerStatus));
      } else {
        runnerRefreshBtn.addEventListener("click", () => { void loadRunnerStatus(); });
      }
    }
    if (queueLoadBtn) {
      if (typeof withButtonBusy === "function") {
        queueLoadBtn.addEventListener("click", () => withButtonBusy("settingsQueueLoad", loadQueue));
      } else {
        queueLoadBtn.addEventListener("click", () => { void loadQueue(); });
      }
    }
    if (runDispatchBtn) {
      if (typeof withButtonBusy === "function") {
        runDispatchBtn.addEventListener("click", () => withButtonBusy("settingsRunDispatch", dispatchBatch));
      } else {
        runDispatchBtn.addEventListener("click", () => { void dispatchBatch(); });
      }
    }

    // Load synopsis settings on system stats tab show
    const systemStatsTab = document.querySelector('[data-tab="systemStats"]');
    if (systemStatsTab) {
      systemStatsTab.addEventListener("click", () => {
        void loadSynopsisSettings();
        void loadRunnerStatus();
      });
    }

    // Initial load
    void loadCatalog();
    void loadProfilesData();
    renderFeatureModules();
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  return { bind, refresh: loadCatalog };
}