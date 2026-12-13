// modules/lore.js — left-pane Navigator "Lore" tab: entity cards over the
// already-loaded continuity index (mentions.getItems()). No new backend fetch
// and no duplicate index: the same feed entities.refresh() consumes for the
// quick-look popover. Card clicks reuse entities.show() — this module never
// builds a second popover. Escape/focus-return for the popover is owned by
// entities.js; "Open in Lore" arrives here via openInLore(entity).
export function createLoreFeature({ $, esc, mentions, entities, setNavTab, ensureNavigatorVisible, api, state, status, notify, askConfirm, askText, getSelectedDraft, getEditorText }) {
  const t = (/** @type {string} */ k, /** @type {string} */ fb, /** @type {any} */ vars) => {
    const v = window.NF_I18N?.t(k, vars);
    return typeof v === "string" && v && v !== k ? v : fb;
  };
  const KINDS = ["characters", "locations", "events", "facts"];
  const KIND_LABEL_KEY = {
    characters: "navigator.lore.kinds.characters",
    locations: "navigator.lore.kinds.locations",
    events: "navigator.lore.kinds.events",
    facts: "navigator.lore.kinds.facts",
  };
  let kindFilter = "all";
  let query = "";
  let highlightedId = "";
  // Phase 6 slice 10 (p. 302): bounded card window for large indexes
  // (500+ entities after big ST imports). The full filtered list still
  // drives the kind counters; only the rendered DOM window is capped
  // (first 100 cards + "Show more" steps of 100).
  const PAGE_SIZE = 100;
  let renderLimit = PAGE_SIZE;
  let searchTimer = null;
  let oocInFlight = false;
  let lastOocReport = "";

  function items() {
    return (mentions?.getItems?.() || []).slice().sort((a, b) =>
      String(a.label || a.id).localeCompare(String(b.label || b.id)));
  }

  function cardId(x) { return "lore-card-" + String(x.id).replace(/[^A-Za-z0-9_-]/g, "-"); }

  // p. 304 tail: entity registry over the already-loaded continuity index
  // (no new fetch, no new table). Names/aliases come from label/id +
  // source_refs of the same items the cards render; clicking a row opens
  // the corresponding card via openInLore.
  function renderRegistry(all) {
    const body = $("loreRegistryBody");
    if (!body) return;
    if (!all.length) {
      body.innerHTML = '<tr><td colspan="3" class="empty">' +
        esc(t("navigator.lore.registry.empty", "No entities loaded.")) + "</td></tr>";
      return;
    }
    body.innerHTML = all.map(x => {
      const refs = x.source_refs || [];
      const aliasText = String(x.id) +
        (refs.length ? " · " + refs.length + "×" : "");
      const kindLabel = t(KIND_LABEL_KEY[x.kind] || "", x.kind);
      return '<tr><td><button type="button" class="secondary lore-registry-open" data-lore-registry-id="' +
        esc(x.id) + '">' + esc(x.label || x.id) + "</button></td>" +
        '<td class="muted" translate="no">' + esc(aliasText) + "</td>" +
        '<td><span class="pill">' + esc(kindLabel) + "</span></td></tr>";
    }).join("");
  }

  function render() {
    const host = $("loreList");
    if (!host) return;
    const all = items();
    renderRegistry(all);
    const countEl = $("loreCount");
    if (countEl) countEl.textContent = String(all.length);
    const counts = { all: all.length };
    for (const k of KINDS) counts[k] = all.filter(x => x.kind === k).length;
    const chips = $("loreKindFilters");
    if (chips) {
      chips.querySelectorAll("[data-lore-kind]").forEach(raw => {
        const b = /** @type {HTMLElement} */ (raw);
        b.setAttribute("aria-pressed", String(b.dataset.loreKind === kindFilter));
        const label = b.querySelector("[data-lore-count]");
        if (label) label.textContent = String(counts[b.dataset.loreKind] ?? 0);
      });
    }
    const q = query.trim().toLowerCase();
    const shown = all.filter(x =>
      (kindFilter === "all" || x.kind === kindFilter) &&
      (!q || (String(x.id) + " " + String(x.label || "")).toLowerCase().includes(q)));
    const showMoreBtn = $("loreShowMore");
    if (!all.length) {
      host.innerHTML = '<div class="empty">' + esc(t("navigator.lore.emptyNoBranch", "Select a branch to load the Lore index.")) + "</div>";
      if (showMoreBtn) showMoreBtn.hidden = true;
      return;
    }
    if (!shown.length) {
      host.innerHTML = '<div class="empty">' + esc(t("navigator.lore.emptyNoMatches", "No entities match the current filter.")) + "</div>";
      if (showMoreBtn) showMoreBtn.hidden = true;
      return;
    }
    // openInLore highlight must stay reachable: widen the window to include
    // the highlighted card's position in the filtered list.
    if (highlightedId) {
      const at = shown.findIndex(x => String(x.id) === highlightedId);
      if (at >= renderLimit) renderLimit = at + 1;
    }
    const windowed = shown.slice(0, renderLimit);
    if (showMoreBtn) {
      showMoreBtn.hidden = windowed.length >= shown.length;
      showMoreBtn.textContent = t("navigator.lore.showMore", "Show more") +
        " (" + windowed.length + " / " + shown.length + ")";
    }
    host.innerHTML = windowed.map(x =>
      '<button type="button" role="listitem" id="' + esc(cardId(x)) + '" class="lore-card' + (String(x.id) === highlightedId ? " active" : "") + '" data-lore-id="' + esc(x.id) + '">' +
      '<span class="pill">' + esc(t(KIND_LABEL_KEY[x.kind] || "", x.kind)) + "</span>" +
      '<span class="lore-card-title">' + esc(x.label || x.id) + "</span>" +
      '<span class="muted lore-card-id" translate="no">' + esc(x.id) + "</span>" +
      '<span class="muted">' + esc(t("entity.popover.references", "", { count: (x.source_refs || []).length })) + "</span>" +
      "</button>").join("");
  }

  // Entry from the entity popover ("Open in Lore") and other features: switch
  // the left pane, filter to the entity, highlight its card, focus it.
  function openInLore(entity) {
    if (!entity || !entity.id) return;
    highlightedId = String(entity.id);
    query = String(entity.label || entity.id);
    kindFilter = "all";
    renderLimit = PAGE_SIZE;
    const search = $("loreSearch");
    if (search) search.value = query;
    ensureNavigatorVisible?.();
    setNavTab("lore");
    render();
    const card = /** @type {HTMLElement | null} */ (document.getElementById(cardId(entity)));
    if (card) {
      card.scrollIntoView({ block: "nearest" });
      card.focus();
    } else {
      search?.focus();
    }
  }

  // ---- Phase 5: deterministic Lore audit (Tier-0 fold, report + proposal) --
  // Tier-0 comparison key (mirrors morphology.fold_diacritics): NFC + casefold
  // + strip diacritic marks. Comparison-only — display text is never folded,
  // and cross-script/cross-language names stay distinct keys (an alias needs
  // an explicit author Proposal, never an automatic merge).
  function fold(s) {
    const raw = String(s ?? "").trim();
    try {
      const lowered = raw.normalize("NFC").toLocaleLowerCase();
      return lowered.normalize("NFD").replace(/[\u0300-\u036f]/g, "").normalize("NFC");
    } catch {
      return raw.toLowerCase();
    }
  }

  function auditLore() {
    const host = $("loreAuditOutput");
    if (!host) return;
    try {
      const all = items();
      const lines = [];
      if (!all.length) {
        lines.push(t("navigator.lore.audit.empty", "No Lore entities loaded yet for this branch."));
      } else {
        const byId = new Map(), byLabel = new Map();
        for (const x of all) {
          const idKey = fold(x.id), labelKey = fold(x.label || x.id);
          if (!byId.has(idKey)) byId.set(idKey, []);
          byId.get(idKey).push(x);
          if (labelKey) {
            if (!byLabel.has(labelKey)) byLabel.set(labelKey, []);
            byLabel.get(labelKey).push(x);
          }
        }
        for (const g of [...byId.values()].filter(v => v.length > 1)) {
          lines.push(t("navigator.lore.audit.duplicateId", "Duplicate id: {ids}", { ids: g.map(x => x.id).join(", ") }));
        }
        for (const g of [...byLabel.values()].filter(v => v.length > 1
          && new Set(v.map(x => fold(x.id))).size > 1)) {
          lines.push(t("navigator.lore.audit.duplicateLabel", "Same name under different ids: {ids}", { ids: g.map(x => x.id).join(", ") }));
        }
        for (const x of all) {
          if (!fold(x.label) && !(x.source_refs || []).length) {
            lines.push(t("navigator.lore.audit.emptyCard", "Empty card: {id}", { id: x.id }));
          }
        }
        const names = all.map(x => ({ id: fold(x.id), label: fold(x.label || x.id), raw: x.id }))
          .filter(x => x.id.length >= 4 || x.label.length >= 4);
        const seenOverlap = new Set();
        for (let i = 0; i < names.length; i++) {
          for (let j = 0; j < names.length; j++) {
            if (i === j) continue;
            const a = names[i], b = names[j];
            if ((a.id && b.label.includes(a.id)) || (a.label.length >= 4 && b.label.includes(a.label))) {
              const key = [a.raw, b.raw].sort().join("|");
              if (!seenOverlap.has(key)) {
                seenOverlap.add(key);
                lines.push(t("navigator.lore.audit.overlap", "Overlapping names: {a} / {b}", { a: a.raw, b: b.raw }));
              }
            }
          }
        }
        const text = fold(typeof getEditorText === "function" ? (getEditorText() || "") : "");
        if (text) {
          const hits = all.filter(x => {
            const id = fold(x.id), label = fold(x.label || x.id);
            return (id.length >= 3 && text.includes(id)) || (label.length >= 3 && text.includes(label));
          });
          lines.push(t("navigator.lore.audit.triggerHits", "Keys matching the current editor text: {count}", { count: hits.length }));
          for (const x of hits.slice(0, 20)) lines.push("· " + String(x.id));
        }
        if (!lines.length) {
          lines.push(t("navigator.lore.audit.clean", "No duplicates, empty cards or obvious name overlaps found."));
        }
      }
      const pre = document.createElement("pre");
      pre.className = "draft";
      pre.textContent = lines.join("\n");
      const toolbar = document.createElement("div");
      toolbar.className = "toolbar";
      const aliasLabel = t("navigator.lore.audit.aliasButton", "Propose alias / merge…");
      const aliasBtn = document.createElement("button");
      aliasBtn.type = "button";
      aliasBtn.className = "secondary";
      aliasBtn.textContent = aliasLabel;
      aliasBtn.dataset.loreAuditAlias = "1";
      toolbar.append(aliasBtn);
      host.replaceChildren(pre, toolbar);
    } catch (e) {
      const pre = document.createElement("pre");
      pre.className = "draft";
      pre.textContent = t("navigator.lore.audit.failed", "Lore audit failed: {message}", { message: e.message });
      host.replaceChildren(pre);
    }
  }

  // ---- Phase 5: read-only OOC (about-the-world) assistant -------------------
  async function runOocAssistant() {
    if (oocInFlight) return;
    const question = $("loreOocQuestion")?.value?.trim() || "";
    if (!question) {
      status?.("loreOocStatus", t("navigator.lore.ooc.enterQuestion", "Enter an out-of-character question about the world."), true);
      return;
    }
    if (!api || !state?.branch) {
      status?.("loreOocStatus", t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
      return;
    }
    oocInFlight = true;
    const btn = $("runLoreOoc");
    if (btn) btn.disabled = true;
    const requestUid = "nfrole-" + Date.now() + "-" + Math.random().toString(16).slice(2);
    try {
      status?.("loreOocStatus", t("navigator.lore.ooc.running", "Asking the model (read-only)…"));
      await api("/api/agent-roles/run", {
        role_id: "continuity_editor", branch_uid: state.branch, prompt: question,
        target_type: state.targetType || "freeform", target_uid: state.targetUid || null,
        source_draft_uid: null, mode: "Novel", pov_char: null,
        output_lang: null, request_uid: requestUid, stream: true,
      });
      let job = null;
      while (true) {
        const d = await api("/api/agent-roles/status?request_uid=" + encodeURIComponent(requestUid));
        job = d.job;
        if (job.state === "completed") break;
        if (job.state === "failed" || job.state === "cancelled") {
          throw new Error(job.error?.message || t("navigator.lore.ooc.failed", "OOC assistant failed"));
        }
        await new Promise(resolve => setTimeout(resolve, 800));
      }
      lastOocReport = String(job.agent_role?.report || "");
      const host = $("loreOocOutput");
      if (host) {
        const pre = document.createElement("pre");
        pre.className = "draft";
        pre.textContent = lastOocReport;
        host.replaceChildren(pre);
      }
      const saveBtn = $("saveOocAsFact");
      if (saveBtn) saveBtn.hidden = !lastOocReport;
      status?.("loreOocStatus", t("navigator.lore.ooc.done", "Answer ready (read-only, nothing saved)."));
    } catch (e) {
      status?.("loreOocStatus", e.message, true);
      notify?.(e.message, true);
    } finally {
      oocInFlight = false;
      if (btn) btn.disabled = false;
    }
  }

  // Save an OOC-derived fact as a pending Canon Proposal: the author supplies
  // one explicit record JSON plus an audit reason; approve -> apply still
  // applies. No direct ledger writes from here.
  async function saveOocAsFact() {
    const fail = (msg) => { status?.("loreOocStatus", msg, true); notify?.(msg, true); };
    if (!lastOocReport || !api || !state?.branch || !state?.targetUid
      || typeof askText !== "function" || typeof askConfirm !== "function") {
      fail(t("navigator.lore.ooc.noFact", "Run the OOC assistant first and select a target."));
      return;
    }
    const confirmed = await askConfirm({
      title: t("navigator.lore.ooc.saveTitle", "Save as Canon Proposal?"),
      message: t("navigator.lore.ooc.saveMessage", "This creates a pending Canon Proposal only; Canon changes on approve -> apply."),
      confirmText: t("navigator.lore.ooc.saveConfirm", "Create proposal"),
    });
    if (!confirmed) return;
    const raw = await askText({
      title: t("navigator.lore.ooc.factTitle", "Canon record JSON"),
      message: t("navigator.lore.ooc.factMessage", "Paste one record object (English keys type/id/field/scope/ref/was/now/cause/when/certainty/status)."),
      label: t("navigator.lore.ooc.factLabel", "Record JSON"),
      confirmText: t("navigator.lore.ooc.saveConfirm", "Create proposal"),
    });
    if (raw === null) return;
    let record;
    try { record = JSON.parse(raw); } catch {
      fail(t("navigator.lore.ooc.badJson", "Record JSON is not valid JSON."));
      return;
    }
    if (!record || typeof record !== "object" || Array.isArray(record)) {
      fail(t("navigator.lore.ooc.badRecord", "Record must be a single JSON object."));
      return;
    }
    const reason = await askText({
      title: t("navigator.lore.ooc.reasonTitle", "Reason"),
      message: t("navigator.lore.ooc.reasonMessage", "Why save this fact? (audit reason)"),
      label: t("navigator.lore.ooc.reasonLabel", "Reason"),
      confirmText: t("navigator.lore.ooc.saveConfirm", "Create proposal"),
    });
    if (reason === null || !String(reason).trim()) {
      fail(t("navigator.lore.ooc.reasonRequired", "An audit reason is required."));
      return;
    }
    const sourceDraft = typeof getSelectedDraft === "function" ? getSelectedDraft()?.draft_uid : null;
    if (!sourceDraft) {
      fail(t("navigator.lore.ooc.noSourceDraft", "Select a Candidate first; a proposal needs an immutable source Candidate."));
      return;
    }
    try {
      const branches = await api("/api/branches");
      const branch = (branches.branches || []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      await api("/api/canon-proposals", {
        branch_uid: state.branch, action: "extract_records",
        target_type: state.targetType, target_uid: state.targetUid,
        draft_uid: sourceDraft, records: [record],
        expected_version: branch.state_version, reason: String(reason),
      });
      const done = t("navigator.lore.ooc.saved", "Pending Canon Proposal created; review it in Canon Review.");
      status?.("loreOocStatus", done);
      notify?.(done);
    } catch (e) {
      fail(e.message);
    }
  }

  // Audit actions never mutate Canon directly: a confirmed merge/alias only
  // creates a pending Canon Proposal (approve -> apply stays mandatory),
  // exactly like saveOocAsFact. The record uses a registry-valid mutable name
  // field so Validator.validate_update() accepts it at creation and apply.
  function firstAuditPair() {
    const all = items();
    const byLabel = new Map();
    for (const x of all) {
      const labelKey = fold(x.label || x.id);
      if (!labelKey) continue;
      if (!byLabel.has(labelKey)) byLabel.set(labelKey, []);
      byLabel.get(labelKey).push(x);
    }
    for (const group of byLabel.values()) {
      if (group.length > 1 && new Set(group.map(x => fold(x.id))).size > 1) {
        return { source: group[1], target: group[0] };
      }
    }
    const byId = new Map();
    for (const x of all) {
      const idKey = fold(x.id);
      if (!byId.has(idKey)) byId.set(idKey, []);
      byId.get(idKey).push(x);
    }
    for (const group of byId.values()) {
      if (group.length > 1) return { source: group[1], target: group[0] };
    }
    return null;
  }

  async function proposeAuditAliasFromUi() {
    const fail = (msg) => { status?.("loreAuditStatus", msg, true); notify?.(msg, true); };
    const pair = firstAuditPair();
    if (!pair) {
      fail(t("navigator.lore.audit.noAction", "Select a branch and writing target first."));
      return;
    }
    if (typeof askConfirm !== "function") {
      fail(t("navigator.lore.audit.noAction", "Select a branch and writing target first."));
      return;
    }
    const confirmed = await askConfirm({
      title: t("navigator.lore.audit.aliasTitle", "Propose alias / merge?"),
      message: t("navigator.lore.audit.aliasPair", "Merge {source} into {target}? This creates a pending Canon Proposal only; Canon changes on approve -> apply.", { source: String(pair.source.id), target: String(pair.target.id) }),
      confirmText: t("navigator.lore.audit.aliasConfirm", "Create proposal"),
    });
    if (!confirmed) return;
    await proposeAuditAlias(pair.source.id, pair.target.id);
  }

  async function proposeAuditAlias(sourceId, targetId) {
    const fail = (msg) => { status?.("loreAuditStatus", msg, true); notify?.(msg, true); };
    if (!api || !state?.branch || !state?.targetUid
      || typeof askText !== "function" || typeof askConfirm !== "function") {
      fail(t("navigator.lore.audit.noAction", "Select a branch and writing target first."));
      return;
    }
    const all = items();
    const target = all.find(x => String(x.id) === String(targetId));
    const source = all.find(x => String(x.id) === String(sourceId));
    if (!target || !source) {
      fail(t("navigator.lore.audit.noAction", "Select a branch and writing target first."));
      return;
    }
    const recordType = target.kind === "locations" ? "location" : "character";
    const confirmed = await askConfirm({
      title: t("navigator.lore.audit.aliasTitle", "Propose alias / merge?"),
      message: t("navigator.lore.audit.aliasMessage", "This creates a pending Canon Proposal only; Canon changes on approve -> apply."),
      confirmText: t("navigator.lore.audit.aliasConfirm", "Create proposal"),
    });
    if (!confirmed) return;
    const reason = await askText({
      title: t("navigator.lore.ooc.reasonTitle", "Reason"),
      message: t("navigator.lore.ooc.reasonMessage", "Why save this fact? (audit reason)"),
      label: t("navigator.lore.ooc.reasonLabel", "Reason"),
      confirmText: t("navigator.lore.audit.aliasConfirm", "Create proposal"),
    });
    if (reason === null || !String(reason).trim()) {
      fail(t("navigator.lore.ooc.reasonRequired", "An audit reason is required."));
      return;
    }
    const sourceDraft = typeof getSelectedDraft === "function" ? getSelectedDraft()?.draft_uid : null;
    if (!sourceDraft) {
      fail(t("navigator.lore.ooc.noSourceDraft", "Select a Candidate first; a proposal needs an immutable source Candidate."));
      return;
    }
    const record = {
      type: recordType, id: String(target.id), field: "name", scope: "mutable",
      ref: "E1", was: String(target.label || target.id), now: String(source.label || source.id),
      cause: "Lore audit alias candidate: " + String(source.id),
      when: "Day 1, 00:00", certainty: "inferred", status: "active",
    };
    try {
      const branches = await api("/api/branches");
      const branch = (branches.branches || []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      await api("/api/canon-proposals", {
        branch_uid: state.branch, action: "extract_records",
        target_type: state.targetType, target_uid: state.targetUid,
        draft_uid: sourceDraft, records: [record],
        expected_version: branch.state_version, reason: String(reason),
      });
      const done = t("navigator.lore.audit.aliasSaved", "Pending Canon Proposal created; review it in Canon Review.");
      status?.("loreAuditStatus", done);
      notify?.(done);
    } catch (e) {
      fail(e.message);
    }
  }

  function bind() {
    const auditBtn = $("runLoreAudit");
    if (auditBtn) auditBtn.onclick = () => auditLore();
    $("loreAuditOutput")?.addEventListener("click", (e) => {
      const btn = e.target instanceof Element ? e.target.closest("[data-lore-audit-alias]") : null;
      if (!btn) return;
      void proposeAuditAliasFromUi();
    });
    const oocBtn = $("runLoreOoc");
    if (oocBtn) oocBtn.onclick = () => runOocAssistant();
    const oocSave = $("saveOocAsFact");
    if (oocSave) oocSave.onclick = () => saveOocAsFact();
    const search = $("loreSearch");
    // Debounced 120 ms (p. 302): rapid typing must not re-render a 500+
    // card list on every keystroke.
    search?.addEventListener("input", () => {
      query = search.value;
      renderLimit = PAGE_SIZE;
      if (searchTimer !== null) clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { searchTimer = null; render(); }, 120);
    });
    $("loreShowMore")?.addEventListener("click", () => {
      renderLimit += PAGE_SIZE;
      render();
    });
    $("loreRegistryBody")?.addEventListener("click", e => {
      const btn = e.target instanceof Element ? e.target.closest("[data-lore-registry-id]") : null;
      if (!btn) return;
      const entity = items().find(x => String(x.id) === btn.dataset.loreRegistryId);
      if (entity) openInLore(entity);
    });
    $("loreKindFilters")?.addEventListener("click", e => {
      const b = e.target instanceof Element ? e.target.closest("[data-lore-kind]") : null;
      if (!b) return;
      kindFilter = b.dataset.loreKind || "all";
      renderLimit = PAGE_SIZE;
      render();
    });
    // Card click: inspect via the existing entity popover (entities.show),
    // anchored under the card. No second popover implementation here.
    $("loreList")?.addEventListener("click", e => {
      const card = e.target instanceof Element ? e.target.closest("[data-lore-id]") : null;
      if (!card) return;
      const entity = entities?.resolve?.(card.dataset.loreId);
      if (!entity) return;
      highlightedId = String(entity.id);
      render();
      // Characters/events feed their queries in the Lore-panel timelines.
      if (entity.kind === "characters") {
        const c = $("locationTimelineCharacter");
        if (c) c.value = String(entity.id);
      } else if (entity.kind === "events") {
        const f = $("eventLinkFilter");
        if (f) f.value = String(entity.id);
      }
      const fresh = /** @type {HTMLElement} */ (document.querySelector('[data-lore-id="' + CSS.escape(String(entity.id)) + '"]')) || /** @type {HTMLElement} */ (card);
      const rect = fresh.getBoundingClientRect();
      entities?.show?.(entity, rect.left, rect.bottom + 6);
    });
    $("navTabLore")?.addEventListener("click", render);
  }

  return { bind, render, openInLore, refresh: render, auditLore, proposeAuditAlias, runOocAssistant, saveOocAsFact };
}
