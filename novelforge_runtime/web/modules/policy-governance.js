// Policy Governance — Ledger fact policy, Source Policy, Summary taint & author-only purge
// Extracted from lore.js to share ledgerPolicyRows and character list via closure.

export function createPolicyGovernance({ $, api, state, notify, askConfirm, getSelectedDraft, loadCanonProposals, getCharacters }) {
  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  // ---- Ledger fact policy (visibility / epistemic_role) via Canon Proposal ----
  let ledgerPolicyRows = [];
  const LEDGER_POLICY_VIS = ["character", "author_only"];
  const LEDGER_POLICY_ROLES = ["unspecified", "world_fact", "character_belief", "rumor", "author_knowledge"];

  function ledgerPolicyEls() {
    return {
      details: $("ledgerPolicyDetails"),
      list: $("ledgerPolicyList"),
      record: $("ledgerPolicyRecord"),
      visibility: $("ledgerPolicyVisibility"),
      role: $("ledgerPolicyRole"),
      knownBy: $("ledgerPolicyKnownBy"),
      reason: $("ledgerPolicyReason"),
      authorCorrection: $("ledgerPolicyAuthorCorrection"),
      status: $("ledgerPolicyStatus"),
      current: $("ledgerPolicyCurrent"),
      warning: $("ledgerPolicyWarning"),
      refresh: $("ledgerPolicyRefresh"),
      propose: $("ledgerPolicyPropose"),
    };
  }

  function ledgerPolicySetStatus(msg, isError) {
    const el = $("ledgerPolicyStatus");
    if (el) {
      el.textContent = msg || "";
      el.className = "status" + (isError ? " error" : "");
    }
  }

  function ledgerPolicySelected() {
    const { record } = ledgerPolicyEls();
    const uid = record?.value || "";
    return ledgerPolicyRows.find(x => x.record_uid === uid) || null;
  }

  function ledgerPolicyRenderCurrent(row) {
    const { current, visibility, role, warning, knownBy, authorCorrection } = ledgerPolicyEls();
    if (current) {
      if (!row) {
        current.textContent = "";
      } else {
        const kb = Array.isArray(row.known_by) && row.known_by.length ? row.known_by.join(", ") : "—";
        current.textContent = t("navigator.lore.ledgerPolicy.current", "Current: {visibility} / {role} · known_by: {knownBy} · record {uid} v{version}", {
          visibility: row.visibility || "character",
          role: row.epistemic_role || "unspecified",
          knownBy: kb,
          uid: row.record_uid || "",
          version: row.record_version ?? "",
        });
      }
    }
    if (visibility && row?.visibility && LEDGER_POLICY_VIS.includes(row.visibility)) visibility.value = row.visibility;
    if (role && row?.epistemic_role && LEDGER_POLICY_ROLES.includes(row.epistemic_role)) role.value = row.epistemic_role;
    if (knownBy && row) {
      const kb = new Set(Array.isArray(row.known_by) ? row.known_by : []);
      Array.from(knownBy.options || []).forEach(opt => { opt.selected = kb.has(opt.value); });
    }
    const vis = visibility?.value || row?.visibility || "character";
    const er = role?.value || row?.epistemic_role || "unspecified";
    if (warning) warning.hidden = !(vis === "author_only" || er === "author_knowledge");
    if (authorCorrection && (vis === "author_only" || er === "author_knowledge")) authorCorrection.checked = authorCorrection.checked || false;
  }

  function ledgerPolicyPopulateKnownBy() {
    const { knownBy } = ledgerPolicyEls();
    if (!knownBy) return;
    const previous = new Set(Array.from(knownBy.selectedOptions || []).map(o => o.value));
    const chars = getCharacters();
    knownBy.replaceChildren();
    for (const c of chars) {
      const opt = document.createElement("option");
      opt.value = String(c.id || "");
      opt.textContent = String(c.label || c.id || "");
      if (previous.has(opt.value)) opt.selected = true;
      knownBy.appendChild(opt);
    }
  }

  function ledgerPolicyRenderList() {
    const { list, record } = ledgerPolicyEls();
    if (record) {
      const prev = record.value;
      record.replaceChildren();
      const ph = document.createElement("option");
      ph.value = "";
      ph.textContent = t("navigator.lore.ledgerPolicy.selectRecord", "Select a Ledger record…");
      record.appendChild(ph);
      for (const row of ledgerPolicyRows) {
        const opt = document.createElement("option");
        opt.value = row.record_uid;
        const label = [row.type || row.rec_type, row.id || row.entity_id, row.field || row.field_path].filter(Boolean).join(" · ");
        opt.textContent = label + " [" + (row.visibility || "character") + "/" + (row.epistemic_role || "unspecified") + "]";
        record.appendChild(opt);
      }
      if (prev && ledgerPolicyRows.some(x => x.record_uid === prev)) record.value = prev;
    }
    if (!list) return;
    list.replaceChildren();
    if (!ledgerPolicyRows.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = t("navigator.lore.ledgerPolicy.empty", "No Ledger records loaded.");
      list.appendChild(empty);
      return;
    }
    for (const row of ledgerPolicyRows) {
      const card = document.createElement("div");
      card.className = "entry-card stack";
      const title = document.createElement("div");
      title.className = "entry-title";
      const label = [row.type || row.rec_type, row.id || row.entity_id, row.field || row.field_path].filter(Boolean).join(" · ");
      title.textContent = label || row.record_uid;
      card.appendChild(title);
      const meta = document.createElement("div");
      meta.className = "muted";
      const kb = Array.isArray(row.known_by) && row.known_by.length ? row.known_by.join(", ") : "—";
      meta.textContent = (row.visibility || "character") + " / " + (row.epistemic_role || "unspecified") + " · known_by: " + kb + " · v" + String(row.record_version ?? "");
      card.appendChild(meta);
      const val = document.createElement("div");
      val.className = "muted";
      val.textContent = String(row.now ?? row.now_value ?? "");
      card.appendChild(val);
      list.appendChild(card);
    }
  }

  async function loadLedgerPolicyRecords({ quiet = false } = {}) {
    if (!api || !state?.branch) {
      if (!quiet) ledgerPolicySetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
      return;
    }
    ledgerPolicySetStatus(t("navigator.lore.ledgerPolicy.loading", "Loading Ledger records…"));
    try {
      const d = await api("/api/ledger/records?branch_uid=" + encodeURIComponent(state.branch) + "&lifecycle_state=active&limit=200");
      ledgerPolicyRows = Array.isArray(d?.records) ? d.records : [];
      ledgerPolicyPopulateKnownBy();
      ledgerPolicyRenderList();
      ledgerPolicyRenderCurrent(ledgerPolicySelected());
      populatePurgeRecordSelect();
      ledgerPolicySetStatus(t("navigator.lore.ledgerPolicy.loaded", "Loaded {count} record(s).", { count: ledgerPolicyRows.length }));
    } catch (e) {
      ledgerPolicyRows = [];
      ledgerPolicyRenderList();
      ledgerPolicyRenderCurrent(null);
      ledgerPolicySetStatus(String(e?.message || e), true);
    }
  }

  async function proposeLedgerPolicyChange() {
    const fail = (msg) => { ledgerPolicySetStatus(msg, true); notify?.(msg, true); };
    if (!api || !state?.branch) return fail(t("navigator.lore.ooc.noBranch", "Select a branch first."));
    const row = ledgerPolicySelected();
    if (!row) return fail(t("navigator.lore.ledgerPolicy.selectRecordFirst", "Select a Ledger record first."));
    const { visibility, role, knownBy, reason, authorCorrection } = ledgerPolicyEls();
    const vis = String(visibility?.value || "");
    const ep = String(role?.value || "");
    if (!LEDGER_POLICY_VIS.includes(vis)) return fail(t("navigator.lore.ledgerPolicy.badVisibility", "Select a valid visibility."));
    if (!LEDGER_POLICY_ROLES.includes(ep)) return fail(t("navigator.lore.ledgerPolicy.badRole", "Select a valid epistemic role."));
    if ((vis === "author_only") !== (ep === "author_knowledge")) {
      return fail(t("navigator.worldinfo.policy.pairRule", "author_only visibility and author_knowledge role must be selected together."));
    }
    const kb = Array.from(knownBy?.selectedOptions || []).map(o => o.value).filter(Boolean);
    if ((ep === "character_belief" || ep === "rumor") && !kb.length) {
      return fail(t("navigator.worldinfo.policy.knownByRequired", "Character belief / rumor requires at least one known_by character."));
    }
    const reasonText = String(reason?.value || "").trim();
    if (!reasonText) return fail(t("navigator.lore.ledgerPolicy.reasonRequired", "Reason is required."));
    if (!authorCorrection?.checked) {
      return fail(t("navigator.lore.ledgerPolicy.authorCorrectionRequired", "Confirm the explicit author correction / policy decision before creating the proposal."));
    }
    const sourceDraft = typeof getSelectedDraft === "function" ? getSelectedDraft()?.draft_uid : null;
    if (!sourceDraft) {
      return fail(t("navigator.lore.ooc.noSourceDraft", "Select a Candidate first; a proposal needs an immutable source Candidate."));
    }
    const confirmed = typeof askConfirm === "function" ? await askConfirm({
      title: t("navigator.lore.ledgerPolicy.confirmTitle", "Propose Ledger policy change?"),
      message: t("navigator.lore.ledgerPolicy.confirmMessage", "This creates a pending Canon Proposal only. Canon changes after explicit approve and apply."),
      confirmText: t("navigator.lore.ledgerPolicy.propose", "Propose policy change"),
    }) : true;
    if (!confirmed) return;
    try {
      const branches = await api("/api/branches");
      const branch = (Array.isArray(branches?.branches) ? branches.branches : []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      await api("/api/canon-proposals", {
        branch_uid: state.branch,
        action: "propose_ledger_policy",
        target_type: state.targetType,
        target_uid: state.targetUid,
        draft_uid: sourceDraft,
        target_record_uid: row.record_uid,
        visibility: vis,
        epistemic_role: ep,
        known_by: kb,
        reason: reasonText,
        expected_version: branch.state_version,
        user_correction: true,
      });
      const done = t("navigator.lore.ledgerPolicy.created", "Pending Canon Proposal created; review it in Canon Review.");
      ledgerPolicySetStatus(done);
      notify?.(done);
      if (typeof loadCanonProposals === "function") await loadCanonProposals();
    } catch (e) {
      fail(String(e?.message || e));
    }
  }

  function bindLedgerPolicy() {
    const els = ledgerPolicyEls();
    if (els.refresh) els.refresh.addEventListener("click", () => { void loadLedgerPolicyRecords(); });
    if (els.propose) els.propose.addEventListener("click", () => { void proposeLedgerPolicyChange(); });
    if (els.record) els.record.addEventListener("change", () => ledgerPolicyRenderCurrent(ledgerPolicySelected()));
    if (els.visibility) els.visibility.addEventListener("change", () => ledgerPolicyRenderCurrent(ledgerPolicySelected()));
    if (els.role) els.role.addEventListener("change", () => ledgerPolicyRenderCurrent(ledgerPolicySelected()));
    if (els.details) {
      els.details.addEventListener("toggle", () => {
        if (els.details.open) {
          ledgerPolicyPopulateKnownBy();
          if (state?.branch && !ledgerPolicyRows.length) void loadLedgerPolicyRecords({ quiet: true });
        }
      });
    }
  }

  // ---- Source Policy (inspect/set, CAS, reason required) ----
  let sourcePolicyLoaded = null;

  function sourcePolicyEls() {
    return {
      details: $("sourcePolicyDetails"),
      kind: $("sourcePolicyKind"),
      uid: $("sourcePolicyUid"),
      load: $("sourcePolicyLoad"),
      save: $("sourcePolicySave"),
      useDraft: $("sourcePolicyUseDraft"),
      useTarget: $("sourcePolicyUseTarget"),
      visibility: $("sourcePolicyVisibility"),
      role: $("sourcePolicyRole"),
      knownBy: $("sourcePolicyKnownBy"),
      reason: $("sourcePolicyReason"),
      status: $("sourcePolicyStatus"),
      current: $("sourcePolicyCurrent"),
      warning: $("sourcePolicyWarning"),
    };
  }

  function sourcePolicySetStatus(msg, isError) {
    const el = $("sourcePolicyStatus");
    if (el) { el.textContent = msg || ""; el.className = "status" + (isError ? " error" : ""); }
  }

  function sourcePolicyPopulateKnownBy() {
    const { knownBy } = sourcePolicyEls();
    if (!knownBy) return;
    const previous = new Set(Array.from(knownBy.selectedOptions || []).map(o => o.value));
    const chars = getCharacters();
    knownBy.replaceChildren();
    for (const c of chars) {
      const opt = document.createElement("option");
      opt.value = String(c.id || "");
      opt.textContent = String(c.label || c.id || "");
      if (previous.has(opt.value)) opt.selected = true;
      knownBy.appendChild(opt);
    }
  }

  function sourcePolicyRenderCurrent(policy) {
    const { current, visibility, role, knownBy, warning } = sourcePolicyEls();
    if (!current) return;
    current.replaceChildren();
    if (!policy) {
      current.textContent = t("navigator.lore.sourcePolicy.empty", "No source policy loaded.");
      return;
    }
    const parts = [];
    parts.push(t("navigator.lore.sourcePolicy.rev", "revision {rev}", { rev: policy.policy_revision ?? 0 }));
    parts.push(policy.classified ? t("navigator.lore.sourcePolicy.classified", "classified") : t("navigator.lore.sourcePolicy.unclassified", "unclassified/stale"));
    parts.push(t("navigator.lore.sourcePolicy.digest", "hash {hash}", { hash: String(policy.source_hash || "").slice(0, 12) + "…" }));
    if (policy.visibility) parts.push(String(policy.visibility));
    if (policy.epistemic_role) parts.push(String(policy.epistemic_role));
    const kb = Array.isArray(policy.known_by) && policy.known_by.length ? policy.known_by.join(", ") : "—";
    parts.push("known_by: " + kb);
    current.textContent = parts.join(" · ");
    if (policy.visibility && visibility) visibility.value = policy.visibility;
    if (policy.epistemic_role && role) role.value = policy.epistemic_role;
    if (knownBy && Array.isArray(policy.known_by)) {
      const set = new Set(policy.known_by);
      Array.from(knownBy.options || []).forEach(opt => { opt.selected = set.has(opt.value); });
    }
    const vis = visibility?.value || policy.visibility || "character";
    const ep = role?.value || policy.epistemic_role || "unspecified";
    if (warning) warning.hidden = !(vis === "author_only" || ep === "author_knowledge");
  }

  function sourcePolicyUpdateWarning() {
    const { visibility, role, warning } = sourcePolicyEls();
    const vis = visibility?.value || "character";
    const ep = role?.value || "unspecified";
    if (warning) warning.hidden = !(vis === "author_only" || ep === "author_knowledge");
  }

  async function loadSourcePolicy() {
    if (!api || !state?.branch) return sourcePolicySetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    const { kind, uid } = sourcePolicyEls();
    const sourceKind = String(kind?.value || "").trim();
    const sourceUid = String(uid?.value || "").trim();
    if (!sourceKind || !sourceUid) return sourcePolicySetStatus(t("navigator.lore.sourcePolicy.uidRequired", "Source kind and UID are required."), true);
    sourcePolicySetStatus(t("navigator.lore.sourcePolicy.loading", "Loading source policy…"));
    try {
      const d = await api("/api/source-policy?branch_uid=" + encodeURIComponent(state.branch)
        + "&source_kind=" + encodeURIComponent(sourceKind)
        + "&source_uid=" + encodeURIComponent(sourceUid));
      sourcePolicyLoaded = d?.policy || null;
      sourcePolicyPopulateKnownBy();
      sourcePolicyRenderCurrent(sourcePolicyLoaded);
      sourcePolicySetStatus(t("navigator.lore.sourcePolicy.loaded", "Policy loaded."));
    } catch (e) {
      sourcePolicyLoaded = null;
      sourcePolicyRenderCurrent(null);
      sourcePolicySetStatus(String(e?.message || e), true);
    }
  }

  async function saveSourcePolicy() {
    if (!api || !state?.branch) return sourcePolicySetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    const { kind, uid, visibility, role, knownBy, reason } = sourcePolicyEls();
    const sourceKind = String(kind?.value || "").trim();
    const sourceUid = String(uid?.value || "").trim();
    if (!sourceKind || !sourceUid) return sourcePolicySetStatus(t("navigator.lore.sourcePolicy.uidRequired", "Source kind and UID are required."), true);
    if (!sourcePolicyLoaded) return sourcePolicySetStatus(t("navigator.lore.sourcePolicy.loadFirst", "Load the source policy first (CAS)."), true);
    const vis = String(visibility?.value || "");
    const ep = String(role?.value || "");
    if (!LEDGER_POLICY_VIS.includes(vis)) return sourcePolicySetStatus(t("navigator.lore.ledgerPolicy.badVisibility", "Select a valid visibility."), true);
    if (!LEDGER_POLICY_ROLES.includes(ep)) return sourcePolicySetStatus(t("navigator.lore.ledgerPolicy.badRole", "Select a valid epistemic role."), true);
    if ((vis === "author_only") !== (ep === "author_knowledge")) {
      return sourcePolicySetStatus(t("navigator.worldinfo.policy.pairRule", "author_only visibility and author_knowledge role must be selected together."), true);
    }
    const kb = Array.from(knownBy?.selectedOptions || []).map(o => o.value).filter(Boolean);
    if ((ep === "character_belief" || ep === "rumor") && !kb.length) {
      return sourcePolicySetStatus(t("navigator.worldinfo.policy.knownByRequired", "Character belief / rumor requires at least one known_by character."), true);
    }
    const reasonText = String(reason?.value || "").trim();
    if (!reasonText) return sourcePolicySetStatus(t("navigator.lore.ledgerPolicy.reasonRequired", "Reason is required."), true);
    const confirmed = typeof askConfirm === "function" ? await askConfirm({
      title: t("navigator.lore.sourcePolicy.confirmTitle", "Set source policy?"),
      message: t("navigator.lore.sourcePolicy.confirmMessage", "This changes source access policy (CAS). author_only blocks POV/narrative context, search, compile, and W5 retrieval."),
      confirmText: t("navigator.lore.sourcePolicy.save", "Set source policy"),
    }) : true;
    if (!confirmed) return;
    try {
      const res = await api("/api/source-policy", {
        branch_uid: state.branch,
        source_kind: sourceKind,
        source_uid: sourceUid,
        actor: "standalone_ui",
        reason: reasonText,
        expected_revision: Number(sourcePolicyLoaded.policy_revision || 0),
        expected_source_hash: String(sourcePolicyLoaded.source_hash || ""),
        visibility: vis,
        epistemic_role: ep,
        known_by: kb,
      });
      sourcePolicySetStatus(t("navigator.lore.sourcePolicy.saved", "Source policy saved (revision {rev}).", { rev: res?.policy?.policy_revision ?? "" }));
      notify?.(t("navigator.lore.sourcePolicy.savedNotify", "Source policy saved."));
      await loadSourcePolicy();
    } catch (e) {
      sourcePolicySetStatus(String(e?.message || e), true);
      if (String(e?.message || "").toLowerCase().includes("conflict")) {
        try { await loadSourcePolicy(); } catch (_) { /* keep original error */ }
      }
    }
  }

  function useSelectedDraftForSourcePolicy() {
    const draft = typeof getSelectedDraft === "function" ? getSelectedDraft() : null;
    const uid = draft?.draft_uid;
    const { kind, uid: uidInput } = sourcePolicyEls();
    if (!uid) { sourcePolicySetStatus(t("navigator.lore.sourcePolicy.noDraft", "Select a draft first."), true); return; }
    const targetType = String(state?.targetType || "freeform");
    const map = { scene: "scene_draft", chapter: "chapter_draft", freeform: "freeform_draft" };
    if (kind) kind.value = map[targetType] || "freeform_draft";
    if (uidInput) uidInput.value = String(uid);
    sourcePolicySetStatus(t("navigator.lore.sourcePolicy.draftSelected", "Selected draft filled. Load policy to inspect current CAS state."));
  }

  function useCurrentTargetForSourcePolicy() {
    const { kind, uid: uidInput } = sourcePolicyEls();
    const targetType = String(state?.targetType || "");
    const targetUid = String(state?.targetUid || "");
    if (!targetUid) { sourcePolicySetStatus(t("navigator.lore.sourcePolicy.noTarget", "Select a target first."), true); return; }
    const map = { scene: "scene_outline", chapter: "chapter_outline", freeform: "freeform_draft" };
    if (kind) kind.value = map[targetType] || "scene_outline";
    if (uidInput) uidInput.value = targetUid;
    sourcePolicySetStatus(t("navigator.lore.sourcePolicy.targetSelected", "Current target filled. Load policy to inspect current CAS state."));
  }

  // ---- Summary taint + author-only purge ----
  let summaryTaintLoaded = null;
  let summaryManifestLoaded = null;

  function summaryTaintEls() {
    return {
      details: $("summaryTaintDetails"),
      refresh: $("summaryTaintRefresh"),
      manifest: $("summaryTaintManifest"),
      clear: $("summaryTaintClear"),
      status: $("summaryTaintStatus"),
      output: $("summaryTaintOutput"),
      reason: $("summaryTaintReason"),
      purgeRecord: $("ledgerPurgeRecord"),
      purgeReason: $("ledgerPurgeReason"),
      purgeConfirm: $("ledgerPurgeConfirm"),
      purgePreview: $("ledgerPurgePreview"),
      purgeRun: $("ledgerPurgeRun"),
      purgeOutput: $("ledgerPurgeOutput"),
    };
  }

  function taintSetStatus(msg, isError) {
    const el = $("summaryTaintStatus");
    if (el) { el.textContent = msg || ""; el.className = "status" + (isError ? " error" : ""); }
  }

  function renderKeyValueList(container, rows) {
    if (!container) return;
    container.replaceChildren();
    for (const [k, v] of rows) {
      const line = document.createElement("div");
      line.className = "muted";
      const b = document.createElement("b");
      b.textContent = String(k) + ": ";
      line.appendChild(b);
      line.appendChild(document.createTextNode(String(v ?? "")));
      container.appendChild(line);
    }
  }

  async function loadSummaryTaintStatus() {
    if (!api || !state?.branch) return taintSetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    taintSetStatus(t("navigator.lore.summaryTaint.loading", "Loading taint status…"));
    try {
      const d = await api("/api/summary-taint?branch_uid=" + encodeURIComponent(state.branch));
      summaryTaintLoaded = d?.taint || null;
      summaryManifestLoaded = null;
      renderSummaryTaint();
      taintSetStatus(t("navigator.lore.summaryTaint.loaded", "Taint status loaded."));
    } catch (e) {
      summaryTaintLoaded = null;
      renderSummaryTaint();
      taintSetStatus(String(e?.message || e), true);
    }
  }

  function renderSummaryTaint() {
    const { output } = summaryTaintEls();
    if (!output) return;
    output.replaceChildren();
    const tnt = summaryTaintLoaded;
    if (!tnt) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = t("navigator.lore.summaryTaint.empty", "No taint status loaded.");
      output.appendChild(empty);
      return;
    }
    const rows = [
      [t("navigator.lore.summaryTaint.active", "Active"), tnt.active ? t("common.yes", "yes") : t("common.no", "no")],
      [t("navigator.lore.summaryTaint.generation", "Generation"), tnt.generation ?? 0],
      [t("navigator.lore.summaryTaint.taintVersion", "Taint state version"), tnt.taint_state_version ?? 0],
      [t("navigator.lore.summaryTaint.readyProjections", "Ready summary projections"), tnt.rebuild?.ready_projections ?? "—"],
      [t("navigator.lore.summaryTaint.legacyActive", "Legacy active summaries"), tnt.rebuild?.legacy_active_summaries ?? "—"],
      [t("navigator.lore.summaryTaint.activeTasks", "Active summary tasks"), tnt.rebuild?.active_summary_tasks ?? "—"],
      [t("navigator.lore.summaryTaint.authorOnlyRows", "Author-only Ledger rows remaining"), tnt.rebuild?.author_only_ledger_rows ?? "—"],
      [t("navigator.lore.summaryTaint.rebuildReady", "Rebuild ready"), tnt.rebuild?.ready ? t("common.yes", "yes") : t("common.no", "no")],
    ];
    renderKeyValueList(output, rows);
    const blockers = Array.isArray(tnt.rebuild?.blockers) ? tnt.rebuild.blockers : [];
    if (blockers.length) {
      const b = document.createElement("div");
      b.className = "muted";
      b.textContent = t("navigator.lore.summaryTaint.blockers", "Blockers: {items}", { items: blockers.join(", ") });
      output.appendChild(b);
    }
    const sources = Array.isArray(tnt.sources) ? tnt.sources : [];
    if (sources.length) {
      const head = document.createElement("div");
      head.className = "muted";
      head.textContent = t("navigator.lore.summaryTaint.sources", "Audit sources (no content):");
      output.appendChild(head);
      for (const src of sources.slice(0, 10)) {
        const line = document.createElement("div");
        line.className = "muted";
        line.textContent = [src.action, src.source_record_uid, src.actor, src.reason].filter(Boolean).join(" · ");
        output.appendChild(line);
      }
    }
    if (summaryManifestLoaded?.manifest_hash) {
      const m = document.createElement("div");
      m.className = "muted";
      m.textContent = t("navigator.lore.summaryTaint.manifestHash", "Manifest hash: {hash}", { hash: summaryManifestLoaded.manifest_hash });
      output.appendChild(m);
    }
  }

  async function loadSummaryTaintManifest() {
    if (!api || !state?.branch) return taintSetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    taintSetStatus(t("navigator.lore.summaryTaint.loadingManifest", "Loading rebuild manifest…"));
    try {
      const branches = await api("/api/branches");
      const branch = (Array.isArray(branches?.branches) ? branches.branches : []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      const d = await api("/api/summary-taint/manifest?branch_uid=" + encodeURIComponent(state.branch)
        + "&expected_version=" + encodeURIComponent(String(branch.state_version)));
      summaryManifestLoaded = { manifest_hash: d?.manifest_hash || "", manifest: d?.manifest || null, expected_version: branch.state_version };
      renderSummaryTaint();
      taintSetStatus(t("navigator.lore.summaryTaint.manifestLoaded", "Manifest loaded. Review readiness and clear taint only after trusted rebuild."));
    } catch (e) {
      summaryManifestLoaded = null;
      renderSummaryTaint();
      taintSetStatus(String(e?.message || e), true);
    }
  }

  async function clearSummaryTaint() {
    if (!api || !state?.branch) return taintSetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    if (!summaryManifestLoaded?.manifest_hash) return taintSetStatus(t("navigator.lore.summaryTaint.manifestRequired", "Load manifest/check readiness first."), true);
    const { reason } = summaryTaintEls();
    const reasonText = String(reason?.value || "").trim();
    if (!reasonText) return taintSetStatus(t("navigator.lore.ledgerPolicy.reasonRequired", "Reason is required."), true);
    const confirmed = typeof askConfirm === "function" ? await askConfirm({
      title: t("navigator.lore.summaryTaint.clearConfirmTitle", "Clear Summary taint?"),
      message: t("navigator.lore.summaryTaint.clearConfirmMessage", "Clear taint only after trusted rebuild/invalidation is complete. This is a guarded state change."),
      confirmText: t("navigator.lore.summaryTaint.clear", "Clear taint (trusted rebuild)"),
    }) : true;
    if (!confirmed) return;
    try {
      const branches = await api("/api/branches");
      const branch = (Array.isArray(branches?.branches) ? branches.branches : []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      await api("/api/summary-taint/clear", {
        branch_uid: state.branch,
        expected_version: branch.state_version,
        expected_manifest_hash: summaryManifestLoaded.manifest_hash,
        actor: "standalone_ui",
        reason: reasonText,
      });
      notify?.(t("navigator.lore.summaryTaint.cleared", "Summary taint cleared."));
      taintSetStatus(t("navigator.lore.summaryTaint.cleared", "Summary taint cleared."));
      await loadSummaryTaintStatus();
    } catch (e) {
      taintSetStatus(String(e?.message || e), true);
    }
  }

  function populatePurgeRecordSelect() {
    const { purgeRecord } = summaryTaintEls();
    if (!purgeRecord) return;
    const prev = purgeRecord.value;
    purgeRecord.replaceChildren();
    const ph = document.createElement("option");
    ph.value = "";
    ph.textContent = t("navigator.lore.purge.selectRecord", "Select an author-only Ledger record…");
    purgeRecord.appendChild(ph);
    const rows = ledgerPolicyRows.filter(r => r.visibility === "author_only" || r.epistemic_role === "author_knowledge");
    for (const row of rows) {
      const opt = document.createElement("option");
      opt.value = row.record_uid;
      const label = [row.type || row.rec_type, row.id || row.entity_id, row.field || row.field_path].filter(Boolean).join(" · ");
      opt.textContent = label + " [v" + String(row.record_version ?? "") + "]";
      purgeRecord.appendChild(opt);
    }
    if (prev && rows.some(r => r.record_uid === prev)) purgeRecord.value = prev;
  }

  function renderPurgeOutput(payload) {
    const { purgeOutput } = summaryTaintEls();
    if (!purgeOutput) return;
    purgeOutput.replaceChildren();
    if (!payload) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = t("navigator.lore.purge.empty", "No purge preview yet.");
      purgeOutput.appendChild(empty);
      return;
    }
    const rows = [
      [t("navigator.lore.purge.record", "Author-only record"), payload.record_uid || ""],
      [t("navigator.lore.purge.eligible", "Eligible"), payload.eligible ? t("common.yes", "yes") : t("common.no", "no")],
      [t("navigator.lore.purge.recordVersion", "Record version"), payload.record_version ?? ""],
      [t("navigator.lore.summaryTaint.active", "Active taint"), payload.summary_taint?.active ? t("common.yes", "yes") : t("common.no", "no")],
    ];
    renderKeyValueList(purgeOutput, rows);
    const blockers = Array.isArray(payload.blockers) ? payload.blockers : [];
    if (blockers.length) {
      const head = document.createElement("div");
      head.className = "muted";
      head.textContent = t("navigator.lore.purge.blockers", "Blockers:");
      purgeOutput.appendChild(head);
      for (const b of blockers) {
        const line = document.createElement("div");
        line.className = "muted";
        line.textContent = String(b.code || "blocker") + (b.count != null ? " (" + b.count + ")" : "");
        purgeOutput.appendChild(line);
      }
    }
  }

  async function previewAuthorOnlyPurge() {
    if (!api || !state?.branch) return taintSetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    const { purgeRecord } = summaryTaintEls();
    const recordUid = String(purgeRecord?.value || "").trim();
    if (!recordUid) return taintSetStatus(t("navigator.lore.purge.selectFirst", "Select an author-only Ledger record first."), true);
    taintSetStatus(t("navigator.lore.purge.previewing", "Loading purge preview…"));
    try {
      const d = await api("/api/ledger/purge-preview?branch_uid=" + encodeURIComponent(state.branch)
        + "&record_uid=" + encodeURIComponent(recordUid));
      renderPurgeOutput(d?.preview || null);
      taintSetStatus(t("navigator.lore.purge.previewLoaded", "Purge preview loaded."));
    } catch (e) {
      renderPurgeOutput(null);
      taintSetStatus(String(e?.message || e), true);
    }
  }

  async function runAuthorOnlyPurge() {
    if (!api || !state?.branch) return taintSetStatus(t("navigator.lore.ooc.noBranch", "Select a branch first."), true);
    const { purgeRecord, purgeReason, purgeConfirm } = summaryTaintEls();
    const recordUid = String(purgeRecord?.value || "").trim();
    if (!recordUid) return taintSetStatus(t("navigator.lore.purge.selectFirst", "Select an author-only Ledger record first."), true);
    const reasonText = String(purgeReason?.value || "").trim();
    if (!reasonText) return taintSetStatus(t("navigator.lore.ledgerPolicy.reasonRequired", "Reason is required."), true);
    if (!purgeConfirm?.checked) return taintSetStatus(t("navigator.lore.purge.confirmRequired", "Confirm the irreversible purge before continuing."), true);
    const confirmed = typeof askConfirm === "function" ? await askConfirm({
      title: t("navigator.lore.purge.confirmTitle", "Physically purge author-only record?"),
      message: t("navigator.lore.purge.confirmMessage", "This physically deletes the selected author-only Ledger record and raises Summary taint. This cannot be undone."),
      confirmText: t("navigator.lore.purge.run", "Purge author-only record"),
    }) : true;
    if (!confirmed) return;
    try {
      const branches = await api("/api/branches");
      const branch = (Array.isArray(branches?.branches) ? branches.branches : []).find(x => x.branch_uid === state.branch);
      if (!branch) throw new Error(t("navigator.lore.ooc.noBranch", "Select a branch first."));
      const preview = await api("/api/ledger/purge-preview?branch_uid=" + encodeURIComponent(state.branch)
        + "&record_uid=" + encodeURIComponent(recordUid));
      const recVersion = preview?.preview?.record_version;
      if (!Number.isInteger(recVersion) || recVersion < 1) throw new Error(t("navigator.lore.purge.previewRequired", "Load a valid purge preview first."));
      await api("/api/ledger/purge-author-only", {
        branch_uid: state.branch,
        record_uid: recordUid,
        expected_version: branch.state_version,
        expected_record_version: recVersion,
        actor: "standalone_ui",
        reason: reasonText,
      });
      notify?.(t("navigator.lore.purge.done", "Author-only record purged; Summary taint raised."));
      taintSetStatus(t("navigator.lore.purge.done", "Author-only record purged; Summary taint raised."));
      if (purgeConfirm) purgeConfirm.checked = false;
      await loadSummaryTaintStatus();
      await loadLedgerPolicyRecords({ quiet: true });
      populatePurgeRecordSelect();
      renderPurgeOutput(null);
    } catch (e) {
      taintSetStatus(String(e?.message || e), true);
      if (e?.blockers) renderPurgeOutput({ record_uid: recordUid, eligible: false, blockers: e.blockers });
    }
  }

  function bindSourcePolicy() {
    const els = sourcePolicyEls();
    if (els.load) els.load.addEventListener("click", () => { void loadSourcePolicy(); });
    if (els.save) els.save.addEventListener("click", () => { void saveSourcePolicy(); });
    if (els.useDraft) els.useDraft.addEventListener("click", useSelectedDraftForSourcePolicy);
    if (els.useTarget) els.useTarget.addEventListener("click", useCurrentTargetForSourcePolicy);
    if (els.visibility) els.visibility.addEventListener("change", sourcePolicyUpdateWarning);
    if (els.role) els.role.addEventListener("change", sourcePolicyUpdateWarning);
    if (els.details) {
      els.details.addEventListener("toggle", () => {
        if (els.details.open) sourcePolicyPopulateKnownBy();
      });
    }
  }

  function bindSummaryTaint() {
    const els = summaryTaintEls();
    if (els.refresh) els.refresh.addEventListener("click", () => { void loadSummaryTaintStatus(); });
    if (els.manifest) els.manifest.addEventListener("click", () => { void loadSummaryTaintManifest(); });
    if (els.clear) els.clear.addEventListener("click", () => { void clearSummaryTaint(); });
    if (els.purgePreview) els.purgePreview.addEventListener("click", () => { void previewAuthorOnlyPurge(); });
    if (els.purgeRun) els.purgeRun.addEventListener("click", () => { void runAuthorOnlyPurge(); });
    if (els.details) {
      els.details.addEventListener("toggle", () => {
        if (els.details.open) {
          sourcePolicyPopulateKnownBy();
          populatePurgeRecordSelect();
          if (state?.branch && !summaryTaintLoaded) void loadSummaryTaintStatus();
        }
      });
    }
  }

  function bind() {
    bindLedgerPolicy();
    bindSourcePolicy();
    bindSummaryTaint();
  }

  return {
    bind,
    loadLedgerPolicyRecords,
    proposeLedgerPolicyChange,
    loadSourcePolicy,
    saveSourcePolicy,
    loadSummaryTaintStatus,
    loadSummaryTaintManifest,
    clearSummaryTaint,
    previewAuthorOnlyPurge,
    runAuthorOnlyPurge,
  };
}