// modules/retrieval.js — 4A retrieval preview (read-only Source Map)
export function createRetrievalFeature(deps) {
  const { $, api, state, status } = deps;
  let lastPreview = null;
  let lastQuery = "";

  function t(key, fallback, params) {
    const text = window.NF_I18N?.t?.(key, params);
    return text && text !== key ? text : fallback;
  }

  function setStatus(msg, bad) {
    const el = $("retrievalStatus");
    if (!el) return;
    el.textContent = msg || "";
    el.classList.toggle("bad", !!bad);
    el.classList.toggle("good", !bad && !!msg);
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }

  function normalizeQueryTokens(query) {
    return String(query || "")
      .split(/\s+/)
      .map(part => part.trim())
      .filter(part => part.length >= 2)
      .slice(0, 8);
  }

  function appendHighlightedText(container, text, tokens) {
    const raw = String(text || "");
    if (!raw) return;
    if (!tokens.length) {
      container.appendChild(document.createTextNode(raw));
      return;
    }
    const lower = raw.toLowerCase();
    const markers = [];
    for (const token of tokens) {
      const needle = token.toLowerCase();
      let pos = 0;
      while (pos < raw.length) {
        const idx = lower.indexOf(needle, pos);
        if (idx === -1) break;
        markers.push([idx, idx + needle.length]);
        pos = idx + needle.length;
      }
    }
    if (!markers.length) {
      container.appendChild(document.createTextNode(raw));
      return;
    }
    markers.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
    const merged = [];
    for (const [start, end] of markers) {
      const last = merged[merged.length - 1];
      if (!last || start > last[1]) merged.push([start, end]);
      else last[1] = Math.max(last[1], end);
    }
    let cursor = 0;
    for (const [start, end] of merged) {
      if (start > cursor) container.appendChild(document.createTextNode(raw.slice(cursor, start)));
      const mark = document.createElement("mark");
      mark.textContent = raw.slice(start, end);
      container.appendChild(mark);
      cursor = end;
    }
    if (cursor < raw.length) container.appendChild(document.createTextNode(raw.slice(cursor)));
  }

  function uniqueSorted(values) {
    return Array.from(new Set(values.filter(Boolean))).sort((a, b) => a.localeCompare(b));
  }

  function fillSelect(select, values, current, allLabel) {
    if (!select) return;
    clear(select);
    const optAll = document.createElement("option");
    optAll.value = "";
    optAll.textContent = allLabel;
    select.appendChild(optAll);
    for (const value of values) {
      const opt = document.createElement("option");
      opt.value = value;
      opt.textContent = value;
      select.appendChild(opt);
    }
    if (current && values.includes(current)) select.value = current;
  }

  function readFilters() {
    return {
      layer: $("retrievalFilterLayer")?.value || "",
      reason: $("retrievalFilterReason")?.value || "",
    };
  }

  function matchesFilter(row, filters) {
    if (filters.layer && String(row?.layer || "") !== filters.layer) return false;
    if (filters.reason && String(row?.reason || "") !== filters.reason) return false;
    return true;
  }

  function renderSummary(box, preview) {
    const head = el("div", "muted");
    const parts = [
      `${t("retrieval.effectiveMode", "Mode")}: ${preview.effective_mode || "—"}`,
      `strict_pov: ${preview.strict_pov === false ? "off" : "on"}`,
      `~${Number(preview.estimated_tokens || 0)} tok`,
    ];
    if (preview.degraded) parts.push(`${t("retrieval.degraded", "degraded")}: ${preview.degraded_reason || ""}`);
    head.textContent = parts.join(" · ");
    box.appendChild(head);

    const notes = Array.isArray(preview.notes) ? preview.notes : [];
    for (const note of notes) {
      box.appendChild(el("div", "muted", note));
    }
  }

  function renderResultsTable(box, rows, tokens) {
    const wrap = el("div", "diff-table-wrap");
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", t("retrieval.resultsTable", "Retrieval results"));
    wrap.tabIndex = 0;
    const table = el("table", "diff-table");
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    for (const key of ["retrieval.colLayer", "retrieval.colSource", "retrieval.colTitle", "retrieval.colChannels", "retrieval.colSnippet"]) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = t(key, key.split(".").pop());
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = document.createElement("tbody");
    for (const r of rows) {
      const tr = document.createElement("tr");
      const tdLayer = document.createElement("td");
      tdLayer.textContent = String(r.layer || retrievalLayerFor(r.source_kind) || "");
      tr.appendChild(tdLayer);
      const tdSource = document.createElement("td");
      tdSource.textContent = `${r.source_kind || "item"}:${r.source_uid || r.uid || ""}`;
      tr.appendChild(tdSource);
      const tdTitle = document.createElement("td");
      tdTitle.textContent = String(r.title || "");
      tr.appendChild(tdTitle);
      const tdCh = document.createElement("td");
      tdCh.textContent = (Array.isArray(r.channels) ? r.channels : []).join(", ");
      tr.appendChild(tdCh);
      const tdSnippet = document.createElement("td");
      appendHighlightedText(tdSnippet, r.snippet || "", tokens);
      tr.appendChild(tdSnippet);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    box.appendChild(wrap);
  }

  function retrievalLayerFor(sourceKind) {
    const k = String(sourceKind || "");
    if (k === "ledger") return "L4";
    if (["scene_draft", "chapter_draft", "freeform_draft", "scene_note"].includes(k)) return "L5";
    return "";
  }

  function renderDroppedTable(box, rows) {
    if (!rows.length) return;
    box.appendChild(el("div", "muted", t("retrieval.droppedTitle", "Dropped / excluded")));
    const wrap = el("div", "diff-table-wrap");
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", t("retrieval.droppedTable", "Dropped retrieval candidates"));
    wrap.tabIndex = 0;
    const table = el("table", "diff-table");
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    for (const key of ["retrieval.colReason", "retrieval.colLayer", "retrieval.colSource", "retrieval.colDetail"]) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = t(key, key.split(".").pop());
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = document.createElement("tbody");
    for (const d of rows) {
      const tr = document.createElement("tr");
      const tdReason = document.createElement("td");
      tdReason.textContent = String(d.reason || "");
      tr.appendChild(tdReason);
      const tdLayer = document.createElement("td");
      tdLayer.textContent = String(d.layer || retrievalLayerFor(d.source_kind) || "");
      tr.appendChild(tdLayer);
      const tdSource = document.createElement("td");
      const source = d.uid || (d.source_kind && d.source_uid ? `${d.source_kind}:${d.source_uid}` : "");
      tdSource.textContent = String(source || "—");
      tr.appendChild(tdSource);
      const tdDetail = document.createElement("td");
      tdDetail.textContent = String(d.detail || d.channel || "");
      tr.appendChild(tdDetail);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    box.appendChild(wrap);
  }

  function render(preview, query) {
    const box = $("retrievalResults");
    if (!box) return;
    clear(box);
    const p = preview || {};
    const results = Array.isArray(p.results) ? p.results : [];
    const dropped = Array.isArray(p.dropped) ? p.dropped : [];

    const layerValues = uniqueSorted([
      ...results.map(r => String(r.layer || retrievalLayerFor(r.source_kind) || "")),
      ...dropped.map(d => String(d.layer || retrievalLayerFor(d.source_kind) || "")),
    ]);
    const reasonValues = uniqueSorted(dropped.map(d => String(d.reason || "")));
    const filters = readFilters();
    fillSelect($("retrievalFilterLayer"), layerValues, filters.layer, t("retrieval.filterAll", "All"));
    fillSelect($("retrievalFilterReason"), reasonValues, filters.reason, t("retrieval.filterAll", "All"));
    const activeFilters = readFilters();

    renderSummary(box, p);

    const filteredResults = results.filter(r => !activeFilters.layer || String(r.layer || retrievalLayerFor(r.source_kind) || "") === activeFilters.layer);
    if (!filteredResults.length) {
      box.appendChild(el("div", "empty", t("retrieval.empty", "No retrieval results.")));
    } else {
      renderResultsTable(box, filteredResults, normalizeQueryTokens(query));
    }

    const filteredDropped = dropped.filter(d => matchesFilter({ ...d, layer: d.layer || retrievalLayerFor(d.source_kind) }, activeFilters));
    renderDroppedTable(box, filteredDropped);
  }

  async function run() {
    const branchUid = state?.branch || null;
    if (!branchUid) {
      setStatus(t("retrieval.selectBranch", "Select a branch first."), true);
      return;
    }
    const query = $("retrievalQuery")?.value || "";
    const mode = $("retrievalMode")?.value || "auto";
    const pov = $("retrievalPov")?.value?.trim() || null;
    const strictPov = !!$("retrievalStrictPov")?.checked;
    const budgetRaw = $("retrievalBudget")?.value ?? "";
    const limitRaw = $("retrievalLimit")?.value ?? "";
    const budgetTokens = budgetRaw === "" ? undefined : Number(budgetRaw);
    const limit = limitRaw === "" ? undefined : Number(limitRaw);
    if (budgetTokens !== undefined && (!Number.isInteger(budgetTokens) || budgetTokens < 0)) {
      setStatus(t("retrieval.badBudget", "Budget must be a non-negative integer."), true);
      return;
    }
    if (limit !== undefined && (!Number.isInteger(limit) || limit < 1 || limit > 100)) {
      setStatus(t("retrieval.badLimit", "Limit must be an integer between 1 and 100."), true);
      return;
    }
    const btn = $("retrievalRun");
    if (btn) btn.disabled = true;
    setStatus(t("retrieval.running", "Running retrieval preview…"));
    try {
      const payload = {
        branch_uid: branchUid,
        query,
        mode,
        pov_char: pov,
        strict_pov: strictPov,
      };
      if (budgetTokens !== undefined) payload.budget_tokens = budgetTokens;
      if (limit !== undefined) payload.limit = limit;
      const data = await api("/api/retrieval/preview", payload);
      lastPreview = data?.preview || null;
      lastQuery = query;
      render(lastPreview, lastQuery);
      setStatus(t("retrieval.ready", "Preview ready"));
    } catch (e) {
      setStatus(e?.message || t("retrieval.error", "Retrieval preview failed."), true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function loadSettings() {
    try {
      const h = state?.hierarchyCache || state?.hierarchy || {};
      let meta = h.project?.metadata;
      if (typeof meta === "string") { try { meta = JSON.parse(meta); } catch { meta = {}; } }
      if (!meta || typeof meta !== "object" || Array.isArray(meta)) meta = {};
      const mode = typeof meta.retrieval_mode === "string" ? meta.retrieval_mode : "off";
      const modeEl = $("retrievalMode");
      if (modeEl && Array.from(modeEl.options).some(o => o.value === mode)) modeEl.value = mode;
      const strictEl = $("retrievalStrictPov");
      if (strictEl) strictEl.checked = meta.retrieval_strict_pov !== false;
      const budgetEl = $("retrievalBudget");
      if (budgetEl && Number.isInteger(meta.retrieval_budget_tokens)) budgetEl.value = meta.retrieval_budget_tokens;
      const limitEl = $("retrievalLimit");
      if (limitEl && Number.isInteger(meta.retrieval_limit)) limitEl.value = meta.retrieval_limit;
    } catch { /* ignore */ }
  }

  async function saveSettings() {
    const branchUid = state?.branch || null;
    if (!branchUid) { setStatus(t("retrieval.selectBranch", "Select a branch first."), true); return; }
    const btn = $("saveRetrievalSettings");
    if (btn) btn.disabled = true;
    try {
      const branches = await api("/api/branches");
      const branch = (branches?.branches || []).find(b => b && b.branch_uid === branchUid);
      if (!branch) throw new Error("branch not found");
      const mode = $("retrievalMode")?.value || "off";
      const strict = !!$("retrievalStrictPov")?.checked;
      const budget = Number($("retrievalBudget")?.value || 1200);
      const limit = Number($("retrievalLimit")?.value || 10);
      await api("/api/project/metadata", {
        branch_uid: branchUid,
        expected_version: branch.state_version,
        fields: {
          retrieval_mode: mode,
          retrieval_strict_pov: strict,
          retrieval_budget_tokens: Number.isInteger(budget) ? budget : 1200,
          retrieval_limit: Number.isInteger(limit) ? limit : 10,
        },
      });
      setStatus(t("retrieval.saved", "Retrieval settings saved"));
    } catch (e) {
      setStatus(e?.message || t("retrieval.saveFailed", "Could not save retrieval settings"), true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function bind() {
    $("retrievalRun")?.addEventListener("click", run);
    $("saveRetrievalSettings")?.addEventListener("click", saveSettings);
    const rerender = () => { if (lastPreview) render(lastPreview, lastQuery); };
    $("retrievalFilterLayer")?.addEventListener("change", rerender);
    $("retrievalFilterReason")?.addEventListener("change", rerender);
    loadSettings();
  }

  return { bind, loadSettings, run };
}
