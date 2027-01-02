// modules/statusboard.js — connection health, provider probe, runtime profiles, workspace status bar.
export function createStatusBoardFeature({ $, api, state, esc, status, saveUIPrefs }) {

  function getRuntimeProfileOverride() {
    return state.runtimeProfiles?.[state.runtimeProfile] || null;
  }

  function renderRuntimeProfileStatus() {
    const profile = getRuntimeProfileOverride();
    const label = state.runtimeProfile || "unknown";
    if (!profile) {
      $("runtimeProfileStatus").textContent = window.NF_I18N?.t("app.noProfileLoaded") || "No profile loaded; using the Runtime default.";
      return;
    }
    const fields = ["temperature", "top_p", "top_k", "min_p", "max_tokens", "rep_pen"]
      .filter(key => profile[key] !== undefined)
      .map(key => key + " " + profile[key]);
    $("runtimeProfileStatus").textContent = label + " · " + fields.join(" · ");
  }

  function renderProviderBadge(ok, label, chipLabel) {
    const badge = $("providerBadge");
    if (!badge) return;
    badge.className = "provider-badge " + (ok === null ? "provider-unchecked" : ok ? "provider-online" : "provider-offline");
    const el = $("providerBadgeLabel");
    if (el) el.textContent = chipLabel;
    const full = window.NF_I18N?.t("app.status.providerBadgeTitle", { label });
    if (full && full !== "app.status.providerBadgeTitle") badge.title = full;
  }

  function renderConnectionStatus(h) {
    const p = h.provider || h.koboldcpp || { id: "unknown", ok: false };
    const version = p.version_info?.available && p.version_info.version
      ? (window.NF_I18N?.t("app.koboldCppVersion") || " · KoboldCpp v") + p.version_info.version
      : "";
    $("connection").textContent = (window.NF_I18N?.t("status.adapterReady") || "Adapter ready") + " · " + p.id + " " + (p.ok ? (window.NF_I18N?.t("status.connected") || "connected") : (window.NF_I18N?.t("status.offline") || "offline")) + version;
    // #connection is sr-only by design (visible state lives in the badge);
    // toggle tone classes instead of replacing className, which would unhide it.
    $("connection").classList.remove("good", "bad");
    $("connection").classList.add("status", p.ok ? "good" : "bad");
    // An idle, unreachable local endpoint is a neutral Offline state. Reserve the
    // red/error state for an explicit provider test or failed generation.
    const onlineLabel = (window.NF_I18N?.t("app.status.providerOnline") || "Online") + " · " + p.id;
    const offlineLabel = (window.NF_I18N?.t("app.status.providerOffline") || "Offline") + " · " + p.id;
    renderProviderBadge(p.ok ? true : null, p.id, p.ok ? onlineLabel : offlineLabel);
    $("diagnosticsOutput").textContent = (h.diagnostics?.events || []).slice(-100).map(x => JSON.stringify(x)).join("\n") || (window.NF_I18N?.t("status.noRuntimeRequests") || "No Runtime requests recorded yet.");
  }

  function renderWorkspaceStatus(h) {
    // Footer is driven only by the Adapter storage probe. Provider/model state
    // remains in the header badge and can never turn SQLite green or red.
    const t = (key, fallback) => window.NF_I18N?.t(key) || fallback;
    const el = $("workspaceStatus");
    if (!el) return;
    const storage = h?.storage;
    if (storage && storage.kind === "sqlite" && storage.ok === true) {
      el.textContent = "● " + t("app.databaseReady", "SQLite: ready");
      el.className = "workspace-db-status storage-ready";
      el.title = t("app.databaseReadyTitle", "Local SQLite storage is responding to Adapter reads.");
      el.setAttribute("role", "status");
      return;
    }
    if (storage && storage.kind === "sqlite" && storage.ok === false) {
      el.textContent = "● " + t("app.databaseUnavailable", "SQLite: unavailable");
      el.className = "workspace-db-status storage-unavailable";
      el.title = t("app.databaseUnavailableTitle", "Adapter could not read the local SQLite database.");
      el.setAttribute("role", "status");
      return;
    }
    // Legacy payloads may only expose adapter=ready. That value is accepted
    // as a compatibility fallback, but an absent/unknown payload is not green.
    if (h?.adapter === "ready") {
      el.textContent = "● " + t("app.databaseReady", "SQLite: ready");
      el.className = "workspace-db-status storage-ready";
      el.title = t("app.databaseReadyTitle", "Adapter reports ready (legacy health payload).");
      el.setAttribute("role", "status");
      return;
    }
    el.textContent = "○ " + t("app.databaseUnknown", "SQLite: status unknown");
    el.className = "workspace-db-status storage-unknown";
    el.title = t("app.databaseUnknownTitle", "The Runtime health response did not confirm SQLite status.");
    el.setAttribute("role", "status");
  }

  function renderWorkspaceChecking() {
    const el = $("workspaceStatus");
    if (!el) return;
    el.textContent = "◷ " + (window.NF_I18N?.t("app.databaseChecking") || "Checking SQLite…");
    el.className = "workspace-db-status storage-checking";
    el.title = "";
    el.setAttribute("role", "status");
  }

  let workspaceStatusSeq = 0;

  // Health requests have their own lifecycle. Provider refreshes must not
  // invalidate the storage result from an otherwise-current /api/health call.
  let healthRequestSeq = 0;

  // A late health response must never overwrite a newer provider/model
  // selection. This fence applies only to the provider badge.
  let providerStatusSeq = 0;

  // After a provider/model change: re-validate with /api/health and surface
  // "● <provider> · <model>" in the header badge so the header never shows a
  // stale target after Apply / direct connect.
  async function refreshProviderStatus(info) {
    const seq = ++providerStatusSeq;
    // When online is explicitly true (e.g. after auto-save on model change),
    // update the header badge immediately without re-probing: a transient
    // /api/health failure must not turn the badge red right after a successful save.
    if (info?.online === true) {
      const providerId = info?.provider || "unknown";
      const model = info?.model || "";
      renderProviderBadge(true, providerId,
        providerId + (model ? " · " + model : ""));
      return true;
    }
    try {
      const h = await api("/api/health");
      if (seq !== providerStatusSeq) return false;
      renderConnectionStatus(h);
      const p = h.provider || h.koboldcpp || {};
      const providerId = p.id || info?.provider || "unknown";
      const model = info?.model || p.model || "";
      const offlineSuffix = p.ok ? "" : " · " + (window.NF_I18N?.t("app.status.providerOffline") || "Offline");
      renderProviderBadge(Boolean(p.ok), providerId,
        providerId + (model ? " · " + model : "") + offlineSuffix);
      return !!p.ok;
    } catch (e) {
      if (seq !== providerStatusSeq) return false;
      const providerId = info?.provider || "koboldcpp";
      renderProviderBadge(null, providerId,
        (window.NF_I18N?.t("app.status.providerOffline") || "Provider offline") + " · " + providerId);
      return false;
    }
  }

  // Both indicators read the same /api/health payload — fetch it once.
  async function health() {
    const healthSeq = ++healthRequestSeq;
    const providerSeq = ++providerStatusSeq;
    const storageSeq = ++workspaceStatusSeq;
    renderWorkspaceChecking();
    try {
      const h = await api("/api/health");
      if (healthSeq !== healthRequestSeq) return;
      // Provider and storage are independent: a newer provider-only refresh
      // must not leave the footer stuck at "Checking SQLite…".
      if (providerSeq === providerStatusSeq) renderConnectionStatus(h);
      if (storageSeq === workspaceStatusSeq) renderWorkspaceStatus(h);
    } catch (e) {
      if (healthSeq !== healthRequestSeq) return;
      if (providerSeq === providerStatusSeq) {
        $("connection").textContent = e.message;
        $("connection").classList.remove("good");
        $("connection").classList.add("status", "bad");
        renderProviderBadge(null, "koboldcpp", (window.NF_I18N?.t("app.status.providerOffline") || "Offline") + " · koboldcpp");
      }
      if (storageSeq === workspaceStatusSeq) {
        const el = $("workspaceStatus");
        if (el) {
          el.textContent = "○ " + (window.NF_I18N?.t("app.databaseUnknown") || "SQLite: status unknown");
          el.className = "workspace-db-status storage-unknown";
          el.title = window.NF_I18N?.t("app.databaseRuntimeUnavailable") || "Runtime unavailable; SQLite state could not be checked.";
        }
      }
    }
  }

  async function refreshWorkspaceStatus() {
    const seq = ++workspaceStatusSeq;
    renderWorkspaceChecking();
    try {
      const h = await api("/api/health");
      if (seq !== workspaceStatusSeq) return;
      renderWorkspaceStatus(h);
    } catch (e) {
      if (seq !== workspaceStatusSeq) return;
      const el = $("workspaceStatus");
      if (el) {
        el.textContent = "○ " + (window.NF_I18N?.t("app.databaseUnknown") || "SQLite: status unknown");
        el.className = "workspace-db-status storage-unknown";
        el.title = window.NF_I18N?.t("app.databaseRuntimeUnavailable") || "Runtime unavailable; SQLite state could not be checked.";
      }
    }
  }

  let profilesRequestSeq = 0;

  async function loadRuntimeProfiles() {
    const select = $("runtimeProfile");
    const requestedProfile = state.runtimeProfile;
    const seq = ++profilesRequestSeq;
    try {
      const result = await api("/api/profiles");
      // A newer load or a manual profile pick wins over this stale response.
      if (seq !== profilesRequestSeq || state.runtimeProfile !== requestedProfile) return;
      const profiles = result.profiles || {};
      state.runtimeProfiles = profiles;
      const names = Object.keys(profiles).sort();
      if (!names.length) {
        select.innerHTML = '<option value="">Runtime default</option>';
        state.runtimeProfile = "";
        renderRuntimeProfileStatus();
        return;
      }
      const preferred = names.includes(state.runtimeProfile) ? state.runtimeProfile : names.includes(result.active) ? result.active : names[0];
      select.innerHTML = names.map(name => '<option value="' + esc(name) + '">' + esc(name) + "</option>").join("");
      state.runtimeProfile = preferred;
      select.value = preferred;
      renderRuntimeProfileStatus();
      saveUIPrefs();
    } catch (error) {
      // A stale failure must not wipe profiles loaded by a newer request.
      if (seq !== profilesRequestSeq) return;
      select.innerHTML = '<option value="">Runtime default</option>';
      state.runtimeProfiles = {};
      state.runtimeProfile = "";
      $("runtimeProfileStatus").textContent = (window.NF_I18N?.t("app.profilesUnavailable") || "Profiles unavailable: ") + error.message;
    }
  }

  let providerTestSeq = 0;

  async function testProvider() {
    const button = $("testProvider");
    if (button) button.disabled = true;
    const seq = ++providerTestSeq;
    const requestedProfile = state.runtimeProfile;
    status("providerTestStatus", window.NF_I18N?.t("app.sendingTestRequest") || "Sending a minimal test request…");
    try {
      const result = await api("/api/provider/test", {});
      if (seq !== providerTestSeq || state.runtimeProfile !== requestedProfile) return;
      const probe = result.provider_test || {};
      const errorDetail = probe.error_type || "Provider test failed";
      let summary = "";
      const fullTitle = probe.ok
        ? probe.provider + " · " + probe.elapsed_ms + " ms"
        : (errorDetail + " · " + (probe.provider || "unknown")) + (probe.model ? " · " + probe.model : "") + (probe.message ? " · " + probe.message : "");
      if (probe.ok) {
        summary = probe.provider + " · " + probe.elapsed_ms + " ms";
      } else {
        summary = errorDetail + " · " + (probe.provider || "unknown");
        if (probe.model) summary += " · " + probe.model;
        if (probe.message) summary += " · " + probe.message;
      }
      const statusMsg = probe.ok
        ? (window.NF_I18N?.t("status.modelResponded") || "Model responded") + " · " + fullTitle
        : (window.NF_I18N?.t("status.modelDidNotReturn") || "Model did not return text") + " · " + fullTitle;
      status("providerTestStatus", statusMsg, !probe.ok);
      // Mark badge offline only on real transport/HTTP errors, not on EmptyResponse
      const badgeOk = probe.ok ? true : (probe.error_type === "EmptyResponse" ? null : false);
      renderProviderBadge(badgeOk, probe.provider || "unknown", probe.ok ? summary : "○ " + summary);
      const badge = $("providerBadge");
      if (badge) badge.title = fullTitle;
    } catch (error) {
      if (seq !== providerTestSeq || state.runtimeProfile !== requestedProfile) return;
      status("providerTestStatus", (window.NF_I18N?.t("status.providerTestFailed") || "Provider test failed") + " · " + error.message, true);
      renderProviderBadge(false, "unknown", window.NF_I18N?.t("app.status.providerOffline") || "Provider offline");
      const badge = $("providerBadge");
      if (badge) badge.title = error.message;
    } finally {
      if (button) button.disabled = false;
    }
  }

  // Phase 6 slice 12: Project menu — compact header menu over the panels
  // that already exist (Compile/Export, Import in the Navigator
  // Manuscript tab; Backup download in header diagnostics). Items only
  // navigate to those surfaces; Find & Replace stays disabled until its
  // phase lands (menu items never lead nowhere).
  function bindProjectMenu() {
    const menu = $("projectMenu");
    if (!menu) return;
    const closeMenu = () => { menu.removeAttribute("open"); };
    const revealPanel = (panelId) => {
      const workspace = $("workspace");
      if (workspace && !workspace.classList.contains("zen-mode")
          && workspace.classList.contains("nav-collapsed")) {
        workspace.classList.remove("nav-collapsed");
      }
      const panel = $(panelId);
      if (panel) {
        panel.scrollIntoView({ block: "nearest" });
        const target = panel.querySelector("button:not([disabled]), input, select, textarea");
        target?.focus?.();
      }
    };
    $("projectMenuExport")?.addEventListener("click", () => { closeMenu(); revealPanel("exportPanel"); });
    $("projectMenuImport")?.addEventListener("click", () => { closeMenu(); revealPanel("importPanel"); });
  }

  function bind() {
    const testButton = $("testProvider");
    if (testButton) testButton.onclick = () => { testProvider(); };
    bindProjectMenu();
    const profileSelect = $("runtimeProfile");
    if (profileSelect) profileSelect.onchange = () => {
      state.runtimeProfile = profileSelect.value;
      renderRuntimeProfileStatus();
      saveUIPrefs();
    };
  }

  return { bind, health, refreshWorkspaceStatus, loadRuntimeProfiles, testProvider, getRuntimeProfileOverride, renderRuntimeProfileStatus, refreshProviderStatus, refresh: refreshWorkspaceStatus };
}
