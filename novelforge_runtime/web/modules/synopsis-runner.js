// Synopsis / Memory Runner (Stage 6.2) — extracted from settings.js
// Provides Chapter Synopsis settings, runner status, and queue management.

export function createSynopsisRunner({ $, api, state, status, notify, withButtonBusy, askText, askConfirm }) {
  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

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
      await api("/api/settings/chapter-synopsis", payload);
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
      const dispatchAvailable = resp?.dispatch_available === true;
      const runnerStatus = $("settingsRunnerStatus");
      if (runnerStatus) runnerStatus.textContent = dispatchAvailable
        ? t("settings.system.synopsisRunner.workerReady", "Worker connected.")
        : t("settings.system.synopsisRunner.workerUnavailable", "Worker is not connected. Queue tasks are stored safely but cannot run yet.");
      if (runDispatchBtn) runDispatchBtn.disabled = !dispatchAvailable;
      if (synopsisEnabled) synopsisEnabled.checked = !!dispatch.enabled;
      if (synopsisProfile) synopsisProfile.value = dispatch.profile_id || "summary";
      if (synopsisProfileVersion) synopsisProfileVersion.value = dispatch.profile_version || "1";
      const host = $("settingsRunnerCounts");
      if (!host) return;
      const taskTypes = ["generate_summary", "generate_chapter_summary_rollup", "extract_proposals_from_candidate"];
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
      status("settingsQueueStatusMsg", e.message, true);
    }
  }

  async function dispatchBatch() {
    try {
      if (!state?.branch) return;
      const taskType = $("settingsRunTaskType")?.value || "generate_summary";
      const batch = parseInt($("settingsRunBatch")?.value || "10", 10);
      const resp = await api("/api/memory-queue/run", { branch_uid: state.branch, task_type: taskType, batch });
      status("settingsRunStatus", t("settings.system.synopsisRunner.dispatched", "Dispatched {count} tasks.", { count: resp?.dispatched || 0 }));
      await loadRunnerStatus();
      await loadQueue();
    } catch (e) {
      status("settingsRunStatus", e.message, true);
    }
  }

  function bind() {
    const queueList = $("settingsQueueList");
    if (queueList) {
      queueList.addEventListener("click", async (e) => {
        const replayBtn = e.target instanceof Element ? e.target.closest("[data-queue-replay]") : null;
        if (replayBtn) {
          const taskUid = replayBtn.dataset.queueReplay;
          const reason = await askText({
            title: t("settings.system.synopsisRunner.replay", "Replay"),
            message: t("settings.system.synopsisRunner.replayReason", "Reason for replay:"),
            label: t("settings.system.synopsisRunner.replay", "Replay")
          });
          if (!reason) return;
          try {
            await api("/api/memory-queue/replay", { branch_uid: state.branch, task_uid: taskUid, reason });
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
          const ok = await askConfirm({
            title: t("settings.system.synopsisRunner.cancel", "Cancel"),
            message: t("settings.system.synopsisRunner.confirmCancel", "Cancel this task?")
          });
          if (!ok) return;
          try {
            await api("/api/memory-queue/cancel", { branch_uid: state.branch, task_uid: taskUid, reason: "Cancelled via UI" });
            notify(t("settings.system.synopsisRunner.cancelled", "Task cancelled."));
            await loadRunnerStatus();
            await loadQueue();
          } catch (err) {
            notify(err.message, true);
          }
          return;
        }
      });
    }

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

    const systemStatsTab = document.querySelector('[data-tab="systemStats"]');
    if (systemStatsTab) {
      systemStatsTab.addEventListener("click", () => {
        void loadSynopsisSettings();
        void loadRunnerStatus();
      });
    }
  }

  function refresh() {
    void loadSynopsisSettings();
    void loadRunnerStatus();
  }

  return { bind, refresh };
}