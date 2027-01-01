// SillyTavern World Info (Lorebook) feature module (Phase 6 slice 5 + 4B).
// Import/export is an exchange layer below Canon. Per-entry classification is
// hash- and revision-bound CAS (classify/unclassify) and stays quarantined
// until explicitly classified. Dry-run explains activation and ACL/policy
// filtering without injecting anything into generation.
const MAX_LOREBOOK_FILE_BYTES = 2 * 1024 * 1024;

const VISIBILITY_VALUES = ["character", "author_only"];
const ROLE_VALUES = ["unspecified", "world_fact", "character_belief", "rumor", "author_knowledge"];

const VISIBILITY_KEYS = {
  character: "navigator.worldinfo.policy.visibilityCharacter",
  author_only: "navigator.worldinfo.policy.visibilityAuthorOnly",
};

const ROLE_KEYS = {
  unspecified: "navigator.worldinfo.policy.roleUnspecified",
  world_fact: "navigator.worldinfo.policy.roleWorldFact",
  character_belief: "navigator.worldinfo.policy.roleCharacterBelief",
  rumor: "navigator.worldinfo.policy.roleRumor",
  author_knowledge: "navigator.worldinfo.policy.roleAuthorKnowledge",
};

const DRY_RUN_REASON_KEYS = {
  constant: "navigator.worldinfo.dryRunReason.constant",
  keyword_match: "navigator.worldinfo.dryRunReason.keywordMatch",
  recursion_match: "navigator.worldinfo.dryRunReason.recursionMatch",
  no_match: "navigator.worldinfo.dryRunReason.noMatch",
  disabled: "navigator.worldinfo.dryRunReason.disabled",
  empty_content: "navigator.worldinfo.dryRunReason.emptyContent",
  character_filter_mismatch: "navigator.worldinfo.dryRunReason.characterFilterMismatch",
  state_condition_false_or_invalid: "navigator.worldinfo.dryRunReason.stateCondition",
  delayed: "navigator.worldinfo.dryRunReason.delayed",
  sticky_active: "navigator.worldinfo.dryRunReason.stickyActive",
  cooldown: "navigator.worldinfo.dryRunReason.cooldown",
  probability_roll: "navigator.worldinfo.dryRunReason.probabilityRoll",
  recursion_cap: "navigator.worldinfo.dryRunReason.recursionCap",
  pov_filtered: "navigator.worldinfo.dryRunReason.povFiltered",
  source_policy_denied: "navigator.worldinfo.dryRunReason.sourcePolicyDenied",
};

function uidKey(uid) {
  return typeof uid + ":" + String(uid);
}

function displayUid(uid) {
  return String(uid);
}

export function createWorldInfoFeature(deps) {
  const { $, api, state, status, notify, withButtonBusy,
    captureNavigationContext, isNavigationContextCurrent,
    askConfirm } = deps;

  const t = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  let pending = null; // { lorebookText, sourceName, stateVersion }
  let policyState = {
    branch: null,
    stateVersion: null,
    worldInfo: null,
    entries: [],
    characters: [],
  };
  let loadingPolicy = false;

  async function readSelectedFile() {
    const input = $("worldInfoFile");
    const file = input?.files?.[0] || null;
    if (!file) throw new Error(t("navigator.worldinfo.selectFileFirst", "Select a lorebook .json file first"));
    if (file.size > MAX_LOREBOOK_FILE_BYTES) {
      throw new Error(t("navigator.worldinfo.fileTooLarge", "File exceeds the 2 MiB lorebook limit"));
    }
    const text = await file.text();
    if (!text.trim()) throw new Error(t("navigator.worldinfo.fileEmpty", "The selected file is empty"));
    try {
      JSON.parse(text);
    } catch {
      throw new Error(t("navigator.worldinfo.fileNotJson", "The selected file is not valid JSON"));
    }
    return { lorebookText: text, sourceName: file.name || "" };
  }

  function renderPreview(preview) {
    const out = $("worldInfoPreviewOutput");
    if (!out) return;
    clear(out);
    const entries = Array.isArray(preview?.entries) ? preview.entries : [];
    const heading = el("div", "muted", t("navigator.worldinfo.previewSummary",
      "{name} · {count} entries · {chars} characters", {
        name: preview?.name || "",
        count: Number(preview?.entry_count || entries.length),
        chars: Number(preview?.total_content_chars || 0),
      }));
    out.appendChild(heading);
    for (const entry of entries) {
      const row = el("div", "import-part");
      row.appendChild(el("b", null, entry.comment || ("uid " + entry.uid)));
      const keys = Array.isArray(entry.keys) ? entry.keys.join(", ") : "";
      const meta = el("span", "muted", " · " + Number(entry.content_chars || 0)
        + (keys ? " · " + keys : "")
        + (entry.constant ? " · " + t("navigator.worldinfo.entryConstant", "constant") : "")
        + (entry.disable ? " · " + t("navigator.worldinfo.entryDisabled", "disabled") : ""));
      row.appendChild(meta);
      const notes = [];
      if (Array.isArray(entry.unknown_fields) && entry.unknown_fields.length) {
        notes.push(t("navigator.worldinfo.entryUnknownFields",
          "preserved unknown fields: {fields}", { fields: entry.unknown_fields.join(", ") }));
      }
      if (Array.isArray(entry.ignored_fields) && entry.ignored_fields.length) {
        notes.push(t("navigator.worldinfo.entryIgnoredFields",
          "not interpreted here: {fields}", { fields: entry.ignored_fields.join(", ") }));
      }
      for (const note of notes) {
        row.appendChild(el("div", "muted import-part-first", note));
      }
      out.appendChild(row);
    }
    const warnings = Array.isArray(preview?.warnings) ? preview.warnings : [];
    for (const warning of warnings) {
      out.appendChild(el("div", "muted import-part-first", warning));
    }
    if (Array.isArray(preview?.unknown_top_level_fields) && preview.unknown_top_level_fields.length) {
      out.appendChild(el("div", "muted import-part-first", t("navigator.worldinfo.topLevelUnknownFields",
        "preserved top-level fields: {fields}",
        { fields: preview.unknown_top_level_fields.join(", ") })));
    }
  }

  async function previewWorldInfo() {
    if (!state.branch) {
      notify(t("navigator.worldinfo.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const context = captureNavigationContext(state);
    const { lorebookText, sourceName } = await readSelectedFile();
    let lorebook;
    try {
      lorebook = JSON.parse(lorebookText);
    } catch {
      throw new Error(t("navigator.worldinfo.fileNotJson", "The selected file is not valid JSON"));
    }
    const result = await api("/api/world-info", {
      branch_uid: state.branch, action: "preview",
      lorebook, source_name: sourceName,
    });
    if (!isNavigationContextCurrent(state, context)) return;
    pending = { lorebookText, sourceName, stateVersion: result.state_version };
    renderPreview(result.preview);
    const confirmBtn = $("worldInfoConfirm");
    if (confirmBtn) confirmBtn.disabled = false;
    status("worldInfoStatus", t("navigator.worldinfo.previewReady", "Preview ready — nothing written yet"));
  }

  async function confirmWorldInfo() {
    if (!state.branch) {
      notify(t("navigator.worldinfo.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    if (!pending) {
      notify(t("navigator.worldinfo.previewFirst", "Run a preview before confirming"), true);
      return;
    }
    const context = captureNavigationContext(state);
    const reasonInput = $("worldInfoReason");
    const reason = (reasonInput?.value || "").trim()
      || t("navigator.worldinfo.defaultReason", "World Info import");
    const preview = $("worldInfoPreviewOutput");
    const confirmed = await askConfirm({
      title: t("navigator.worldinfo.confirmTitle", "Import lorebook?"),
      message: t("navigator.worldinfo.confirmMessage",
        "Store the previewed lorebook in project metadata? It sits below Canon and never overrides it."),
      confirmText: t("navigator.worldinfo.confirm", "Import lorebook"),
    });
    if (!confirmed) return;
    if (!isNavigationContextCurrent(state, context)) return;
    let lorebook;
    try {
      lorebook = JSON.parse(pending.lorebookText);
    } catch {
      throw new Error(t("navigator.worldinfo.fileNotJson", "The selected file is not valid JSON"));
    }
    const result = await api("/api/world-info", {
      branch_uid: state.branch, action: "confirm",
      lorebook, source_name: pending.sourceName,
      expected_version: pending.stateVersion, reason,
    });
    if (!isNavigationContextCurrent(state, context)) return;
    pending = null;
    const confirmBtn = $("worldInfoConfirm");
    if (confirmBtn) confirmBtn.disabled = true;
    if (preview) clear(preview);
    const count = Number(result.world_info?.entries?.length || 0);
    const done = t("navigator.worldinfo.done", "Stored lorebook with {count} entries", { count });
    status("worldInfoStatus", done);
    notify(done);
    policyState.branch = null;
    const details = $("worldInfoPolicyDetails");
    if (details && details.open) await loadPolicyEntries({ preserveForm: false, quiet: true });
  }

  async function exportWorldInfo() {
    if (!state.branch) {
      notify(t("navigator.worldinfo.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const context = captureNavigationContext(state);
    const payload = await api("/api/world-info", {
      branch_uid: state.branch, action: "export",
    });
    if (!isNavigationContextCurrent(state, context)) return;
    const blob = new Blob([JSON.stringify(payload.entries ? payload : (payload.world_info || payload), null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "novelforge-lorebook.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status("worldInfoStatus", t("navigator.worldinfo.exportDone", "Lorebook exported"));
  }

  // ---- 4B: World Info policy list / classification / dry-run --------

  function selectedEntry() {
    const select = $("worldInfoPolicyEntry");
    const key = select?.value || "";
    return policyState.entries.find(entry => uidKey(entry.uid) === key) || null;
  }

  function selectedKnownBy() {
    const select = $("worldInfoPolicyKnownBy");
    if (!select) return [];
    return Array.from(select.options).filter(opt => opt.selected).map(opt => opt.value);
  }

  function renderKnownByOptions(selectedValues) {
    const select = $("worldInfoPolicyKnownBy");
    if (!select) return;
    const wanted = new Set((selectedValues || []).map(String));
    const options = [];
    for (const character of policyState.characters) {
      options.push({ value: character.id, label: character.label && character.label !== character.id
        ? character.label + " (" + character.id + ")" : character.id });
    }
    for (const value of wanted) {
      if (!options.some(opt => opt.value === value)) options.push({ value, label: value });
    }
    clear(select);
    for (const option of options) {
      const node = document.createElement("option");
      node.value = option.value;
      node.textContent = option.label;
      node.selected = wanted.has(option.value);
      select.appendChild(node);
    }
  }

  function updatePolicyWarning() {
    const vis = $("worldInfoPolicyVisibility")?.value || "character";
    const role = $("worldInfoPolicyRole")?.value || "unspecified";
    const warning = $("worldInfoPolicyWarning");
    if (warning) warning.hidden = !(vis === "author_only" || role === "author_knowledge");
  }

  function applyEntryToForm(entry, opts = {}) {
    if (!entry) return;
    const policy = entry.source_policy && typeof entry.source_policy === "object" ? entry.source_policy : {};
    const validPolicy = !!entry.policy_valid;
    const visibility = validPolicy && VISIBILITY_VALUES.includes(policy.visibility)
      ? policy.visibility : (VISIBILITY_VALUES.includes(policy.visibility) ? policy.visibility : "character");
    const role = validPolicy && ROLE_VALUES.includes(policy.epistemic_role)
      ? policy.epistemic_role : (ROLE_VALUES.includes(policy.epistemic_role) ? policy.epistemic_role : "unspecified");
    const visSelect = $("worldInfoPolicyVisibility");
    const roleSelect = $("worldInfoPolicyRole");
    if (visSelect) visSelect.value = visibility;
    if (roleSelect) roleSelect.value = role;
    const knownBy = Array.isArray(policy.known_by)
      ? policy.known_by.filter(value => typeof value === "string" && value.trim()) : [];
    renderKnownByOptions(opts.preserveKnownBy ? selectedKnownBy() : knownBy);
    updatePolicyWarning();
  }

  function policySummary(entry) {
    const policy = entry.source_policy && typeof entry.source_policy === "object" ? entry.source_policy : null;
    if (!policy) {
      return t("navigator.worldinfo.policy.statusUnclassified", "Unclassified · quarantined");
    }
    if (!entry.policy_valid) {
      return t("navigator.worldinfo.policy.statusStale", "Stale or invalid policy · quarantined");
    }
    const vis = t(VISIBILITY_KEYS[policy.visibility] || "", String(policy.visibility || ""));
    const role = t(ROLE_KEYS[policy.epistemic_role] || "", String(policy.epistemic_role || ""));
    return vis + " · " + role;
  }

  function renderPolicyList() {
    const host = $("worldInfoPolicyList");
    if (!host) return;
    clear(host);
    if (!policyState.entries.length) {
      const message = policyState.worldInfo
        ? t("navigator.worldinfo.policy.noEntries", "The stored lorebook has no entries.")
        : t("navigator.worldinfo.policy.empty", "No World Info entries loaded. Import a lorebook or click Load stored entries.");
      host.appendChild(el("div", "empty", message));
      return;
    }
    for (const entry of policyState.entries) {
      const key = uidKey(entry.uid);
      const card = el("div", "import-part stack wi-policy-entry");
      card.dataset.wiKey = key;
      const head = el("div", "toolbar");
      const title = el("b", null, "#" + displayUid(entry.uid) + (entry.comment ? " · " + entry.comment : ""));
      head.appendChild(title);
      head.appendChild(el("span", entry.policy_valid ? "pill" : "pill secondary", policySummary(entry)));
      card.appendChild(head);
      const metaParts = [];
      if (entry.keys && entry.keys.length) metaParts.push(entry.keys.join(", "));
      if (entry.constant) metaParts.push(t("navigator.worldinfo.entryConstant", "constant"));
      if (entry.disable) metaParts.push(t("navigator.worldinfo.entryDisabled", "disabled"));
      if (entry.host_revision) metaParts.push("host rev " + entry.host_revision);
      if (entry.policy_revision) metaParts.push("policy rev " + entry.policy_revision);
      if (metaParts.length) card.appendChild(el("div", "muted", metaParts.join(" · ")));
      const activationParts = [];
      if (entry.useProbability && typeof entry.probability === "number" && entry.probability < 100) {
        activationParts.push(t("navigator.worldinfo.policy.metaProbability", "probability {value}%", { value: entry.probability }));
      }
      if (typeof entry.sticky === "number" && entry.sticky > 0) activationParts.push(t("navigator.worldinfo.policy.metaSticky", "sticky {value}", { value: entry.sticky }));
      if (typeof entry.cooldown === "number" && entry.cooldown > 0) activationParts.push(t("navigator.worldinfo.policy.metaCooldown", "cooldown {value}", { value: entry.cooldown }));
      if (typeof entry.delay === "number" && entry.delay > 0) activationParts.push(t("navigator.worldinfo.policy.metaDelay", "delay {value}", { value: entry.delay }));
      if (entry.excludeRecursion) activationParts.push(t("navigator.worldinfo.policy.metaExcludeRecursion", "exclude recursion"));
      if (entry.preventRecursion) activationParts.push(t("navigator.worldinfo.policy.metaPreventRecursion", "prevent recursion"));
      if (entry.delayUntilRecursion) activationParts.push(t("navigator.worldinfo.policy.metaDelayUntilRecursion", "delay until recursion"));
      if (typeof entry.depth === "number" && entry.depth !== 4) activationParts.push(t("navigator.worldinfo.policy.metaDepth", "scan depth {value}", { value: entry.depth }));
      if (entry.has_state_condition) activationParts.push(t("navigator.worldinfo.policy.metaStateCondition", "state condition"));
      if (activationParts.length) card.appendChild(el("div", "muted", t("navigator.worldinfo.policy.activationMeta", "Activation: {value}", { value: activationParts.join(" · ") })));
      if (entry.has_state_condition && entry.state_condition) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = t("navigator.worldinfo.policy.stateCondition", "State condition");
        details.appendChild(summary);
        const pre = el("pre", "draft", JSON.stringify(entry.state_condition, null, 2));
        details.appendChild(pre);
        card.appendChild(details);
      }
      const policy = entry.source_policy && typeof entry.source_policy === "object" ? entry.source_policy : null;
      if (policy) {
        const known = Array.isArray(policy.known_by) && policy.known_by.length
          ? policy.known_by.join(", ") : "—";
        card.appendChild(el("div", "muted", t("navigator.worldinfo.policy.knownByLine",
          "known_by: {known}", { known })));
        if (policy.classification_reason) {
          card.appendChild(el("div", "muted", t("navigator.worldinfo.policy.reasonLine",
            "Reason: {reason}",
            { reason: String(policy.classification_reason) + (policy.classified_by ? " (" + policy.classified_by + ")" : "") })));
        }
      }
      const buttons = el("div", "toolbar");
      const editBtn = el("button", "secondary small", t("navigator.worldinfo.policy.edit", "Edit classification"));
      editBtn.type = "button";
      editBtn.dataset.wiSelect = "1";
      editBtn.dataset.wiKey = key;
      buttons.appendChild(editBtn);
      const clearBtn = el("button", "danger small", t("navigator.worldinfo.policy.unclassify", "Clear classification"));
      clearBtn.type = "button";
      clearBtn.dataset.wiUnclassify = "1";
      clearBtn.dataset.wiKey = key;
      clearBtn.disabled = !entry.source_policy;
      buttons.appendChild(clearBtn);
      card.appendChild(buttons);
      host.appendChild(card);
    }
  }

  function populateEntrySelect(preferredKey, opts = {}) {
    const select = $("worldInfoPolicyEntry");
    if (!select) return null;
    clear(select);
    for (const entry of policyState.entries) {
      const option = document.createElement("option");
      option.value = uidKey(entry.uid);
      option.textContent = "#" + displayUid(entry.uid) + (entry.comment ? " · " + entry.comment : "");
      select.appendChild(option);
    }
    let key = preferredKey || select.value || "";
    if (!policyState.entries.some(entry => uidKey(entry.uid) === key)) {
      if (opts.requirePreferred && preferredKey) {
        select.selectedIndex = -1;
        return null;
      }
      key = policyState.entries.length ? uidKey(policyState.entries[0].uid) : "";
    }
    if (key) select.value = key;
    else select.selectedIndex = -1;
    return select.value || null;
  }

  async function loadPolicyEntries(opts = {}) {
    if (!state.branch) {
      status("worldInfoPolicyStatus", t("navigator.worldinfo.selectBranchFirst", "Select a branch first"), true);
      return false;
    }
    if (loadingPolicy) return false;
    loadingPolicy = true;
    const branch = state.branch;
    const context = captureNavigationContext(state);
    const preserve = !!opts.preserveForm;
    const previousKey = preserve ? (opts.preferredKey || $("worldInfoPolicyEntry")?.value || "") : "";
    const previousKnownBy = preserve ? selectedKnownBy() : null;
    if (!opts.quiet) status("worldInfoPolicyStatus", t("navigator.worldinfo.policy.loading", "Loading stored entries…"));
    try {
      const data = await api("/api/world-info?branch_uid=" + encodeURIComponent(branch));
      if (!isNavigationContextCurrent(state, context)) return false;
      let characters = [];
      try {
        const idx = await api("/api/continuity/index?branch_uid=" + encodeURIComponent(branch));
        if (!isNavigationContextCurrent(state, context)) return false;
        const rawChars = idx?.index?.characters;
        if (Array.isArray(rawChars)) {
          characters = rawChars.filter(item => item && item.id != null)
            .map(item => ({ id: String(item.id), label: String(item.label || item.id) }));
        }
      } catch {
        characters = [];
      }
      policyState = {
        branch,
        stateVersion: typeof data.state_version === "number" ? data.state_version : null,
        worldInfo: data.world_info && typeof data.world_info === "object" ? data.world_info : null,
        entries: Array.isArray(data.policy_entries) ? data.policy_entries.filter(item => item && item.uid !== undefined) : [],
        characters,
      };
      renderPolicyList();
      const key = populateEntrySelect(preserve ? previousKey : null, {
        requirePreferred: preserve && !!previousKey,
      });
      if (preserve) {
        renderKnownByOptions(previousKnownBy || []);
        updatePolicyWarning();
      } else {
        const entry = policyState.entries.find(item => uidKey(item.uid) === key) || null;
        applyEntryToForm(entry);
      }
      if (!opts.quiet) {
        status("worldInfoPolicyStatus", t("navigator.worldinfo.policy.loaded",
          "Loaded {count} entries", { count: policyState.entries.length }));
      }
      if (opts.preferredKey && preserve
          && !policyState.entries.some(entry => uidKey(entry.uid) === opts.preferredKey)) {
        status("worldInfoPolicyStatus", t("navigator.worldinfo.policy.entryMissing",
          "The selected entry is no longer present after reload; your input is kept."), true);
      }
      return true;
    } catch (e) {
      if (isNavigationContextCurrent(state, context)) {
        status("worldInfoPolicyStatus", e.message, true);
      }
      return false;
    } finally {
      loadingPolicy = false;
    }
  }

  function selectEntryByKey(key) {
    const select = $("worldInfoPolicyEntry");
    if (select && Array.from(select.options).some(opt => opt.value === key)) {
      select.value = key;
    }
    const entry = policyState.entries.find(item => uidKey(item.uid) === key) || null;
    if (entry) {
      applyEntryToForm(entry);
      status("worldInfoPolicyStatus", t("navigator.worldinfo.policy.selected",
        "Entry #{uid} selected; adjust classification and enter a reason.", { uid: displayUid(entry.uid) }));
    }
  }

  function syncPolicyPair(changed) {
    const visSelect = $("worldInfoPolicyVisibility");
    const roleSelect = $("worldInfoPolicyRole");
    if (!visSelect || !roleSelect) return;
    if (changed === "visibility") {
      if (visSelect.value === "author_only") roleSelect.value = "author_knowledge";
      else if (roleSelect.value === "author_knowledge") roleSelect.value = "unspecified";
    } else if (changed === "role") {
      if (roleSelect.value === "author_knowledge") visSelect.value = "author_only";
      else if (visSelect.value === "author_only") visSelect.value = "character";
    }
    updatePolicyWarning();
  }

  async function submitPolicyChange(action, entry, button) {
    const fail = msg => {
      status("worldInfoPolicyStatus", msg, true);
      notify(msg, true);
    };
    if (!state.branch) { fail(t("navigator.worldinfo.selectBranchFirst", "Select a branch first")); return; }
    if (!entry) { fail(t("navigator.worldinfo.policy.selectEntryFirst", "Select a stored entry first.")); return; }
    const reasonInput = $("worldInfoPolicyReason");
    const reason = (reasonInput?.value || "").trim();
    if (!reason) {
      reasonInput?.focus();
      fail(t("navigator.worldinfo.policy.reasonRequired", "Enter an audit reason before classifying or clearing."));
      return;
    }
    if (typeof entry.source_hash !== "string" || !/^[0-9a-f]{64}$/.test(entry.source_hash)) {
      fail(t("navigator.worldinfo.policy.reloadNeeded", "Reload stored entries before changing classification."));
      return;
    }
    if (policyState.stateVersion === null || !Number.isInteger(policyState.stateVersion)) {
      fail(t("navigator.worldinfo.policy.reloadNeeded", "Reload stored entries before changing classification."));
      return;
    }
    const payload = {
      branch_uid: state.branch,
      action,
      uid: entry.uid,
      expected_version: policyState.stateVersion,
      expected_revision: Number.isInteger(entry.policy_revision) ? entry.policy_revision : 0,
      expected_source_hash: entry.source_hash,
      reason,
    };
    if (action === "classify") {
      const vis = $("worldInfoPolicyVisibility")?.value || "";
      const role = $("worldInfoPolicyRole")?.value || "";
      const knownBy = selectedKnownBy();
      if (!VISIBILITY_VALUES.includes(vis) || !ROLE_VALUES.includes(role)) {
        fail(t("navigator.worldinfo.policy.invalidPolicy", "Visibility and epistemic role must both be valid."));
        return;
      }
      if ((vis === "author_only") !== (role === "author_knowledge")) {
        fail(t("navigator.worldinfo.policy.pairMismatch", "Author-only visibility requires the author-knowledge role and vice versa."));
        return;
      }
      if ((role === "character_belief" || role === "rumor") && !knownBy.length) {
        fail(t("navigator.worldinfo.policy.knownByRequired", "Character belief and rumor require at least one known-by character."));
        return;
      }
      payload.visibility = vis;
      payload.epistemic_role = role;
      payload.known_by = knownBy;
    } else {
      const confirmed = await askConfirm({
        title: t("navigator.worldinfo.policy.unclassifyTitle", "Clear classification?"),
        message: t("navigator.worldinfo.policy.unclassifyMessage",
          "Clearing classification returns the entry to quarantine; it will not activate until classified again."),
        confirmText: t("navigator.worldinfo.policy.unclassify", "Clear classification"),
      });
      if (!confirmed) return;
    }
    const context = captureNavigationContext(state);
    const key = uidKey(entry.uid);
    try {
      const result = await api("/api/world-info", payload);
      if (!isNavigationContextCurrent(state, context)) return;
      if (result && typeof result.state_version === "number") {
        policyState.stateVersion = result.state_version;
      }
      await loadPolicyEntries({ preserveForm: true, preferredKey: key, quiet: true });
      const done = action === "classify"
        ? t("navigator.worldinfo.policy.classified", "Classification saved for entry #{uid}.", { uid: displayUid(entry.uid) })
        : t("navigator.worldinfo.policy.unclassified", "Classification cleared for entry #{uid}.", { uid: displayUid(entry.uid) });
      status("worldInfoPolicyStatus", done);
      notify(done);
    } catch (e) {
      if (!isNavigationContextCurrent(state, context)) return;
      if (e.code === "VersionConflict") {
        await loadPolicyEntries({ preserveForm: true, preferredKey: key, quiet: true });
        const conflict = t("navigator.worldinfo.policy.conflict",
          "Conflict: stored entries were reloaded. Your form input is kept; review current revision and retry.");
        status("worldInfoPolicyStatus", conflict, true);
        notify(conflict, true);
        return;
      }
      fail(e.message);
    }
  }

  function dryRunReasonLabel(reason) {
    const key = DRY_RUN_REASON_KEYS[reason] || "";
    return key ? t(key, String(reason)) : String(reason || "");
  }

  function renderDryRun(dryRun) {
    const host = $("worldInfoDryRunOutput");
    if (!host) return;
    clear(host);
    const entries = Array.isArray(dryRun?.entries) ? dryRun.entries : [];
    const activeCount = entries.filter(item => item.activated).length;
    host.appendChild(el("div", "muted", t("navigator.worldinfo.dryRun.summary",
      "{active} of {total} entries would activate", { active: activeCount, total: entries.length })));
    if (!entries.length) {
      host.appendChild(el("div", "empty", t("navigator.worldinfo.dryRun.noEntries", "No entries evaluated.")));
      return;
    }
    for (const decision of entries) {
      const card = el("div", "import-part stack");
      const head = el("div", "toolbar");
      head.appendChild(el("b", null, "uid " + displayUid(decision.uid)));
      const activeLabel = decision.activated
        ? t("navigator.worldinfo.dryRun.activated", "activated")
        : t("navigator.worldinfo.dryRun.blocked", "not activated");
      head.appendChild(el("span", decision.activated ? "pill" : "pill secondary", activeLabel));
      const authorizedLabel = decision.authorized
        ? t("navigator.worldinfo.dryRun.authorized", "authorized")
        : t("navigator.worldinfo.dryRun.unauthorized", "blocked by policy/POV");
      head.appendChild(el("span", "pill secondary", authorizedLabel));
      card.appendChild(head);
      card.appendChild(el("div", "muted", t("navigator.worldinfo.dryRun.reason",
        "Reason: {reason}", { reason: dryRunReasonLabel(decision.reason) })));
      const content = typeof decision.content === "string" ? decision.content : "";
      if (decision.authorized && content) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = t("navigator.worldinfo.dryRun.content", "Entry content");
        details.appendChild(summary);
        const pre = el("pre", "draft", content);
        details.appendChild(pre);
        card.appendChild(details);
      }
      host.appendChild(card);
    }
  }

  async function runDryRun() {
    if (!state.branch) {
      status("worldInfoDryRunStatus", t("navigator.worldinfo.selectBranchFirst", "Select a branch first"), true);
      return;
    }
    const scanText = $("worldInfoDryRunScan")?.value || "";
    const scanTexts = scanText.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    const pov = ($("worldInfoDryRunPov")?.value || "").trim();
    const participants = ($("worldInfoDryRunParticipants")?.value || "")
      .split(",").map(item => item.trim()).filter(Boolean);
    const turnIdentity = ($("worldInfoDryRunTurn")?.value || "").trim();
    const turnOrdinalRaw = ($("worldInfoDryRunTurnOrdinal")?.value || "").trim();
    const stateRaw = ($("worldInfoDryRunState")?.value || "").trim();
    let stateSnapshot = {};
    if (stateRaw) {
      try {
        const parsed = JSON.parse(stateRaw);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error(t("navigator.worldinfo.dryRun.stateSnapshotInvalid", "State snapshot must be a JSON object."));
        }
        stateSnapshot = parsed;
      } catch (e) {
        status("worldInfoDryRunStatus", e.message || t("navigator.worldinfo.dryRun.stateSnapshotInvalid", "State snapshot must be a JSON object."), true);
        return;
      }
    }
    const payload = {
      branch_uid: state.branch,
      action: "dry_run",
      scan_texts: scanTexts,
      state_snapshot: stateSnapshot,
    };
    if (pov) payload.pov_char = pov;
    if (participants.length) payload.participants = participants;
    if (turnIdentity) {
      const turn = { identity: turnIdentity, history: {} };
      if (turnOrdinalRaw !== "") {
        const ordinal = Number(turnOrdinalRaw);
        if (!Number.isInteger(ordinal) || ordinal < 0) {
          status("worldInfoDryRunStatus", t("navigator.worldinfo.dryRun.turnOrdinalInvalid", "Turn ordinal must be a non-negative integer."), true);
          return;
        }
        turn.ordinal = ordinal;
      }
      payload.turn = turn;
    }
    status("worldInfoDryRunStatus", t("navigator.worldinfo.dryRun.running", "Running dry-run…"));
    try {
      const result = await api("/api/world-info", payload);
      renderDryRun(result.dry_run);
      status("worldInfoDryRunStatus", t("navigator.worldinfo.dryRun.done", "Dry-run complete; nothing was injected."));
    } catch (e) {
      status("worldInfoDryRunStatus", e.message, true);
      notify(e.message, true);
    }
  }

  async function runPreview() {
    try { await previewWorldInfo(); } catch (e) { status("worldInfoStatus", e.message, true); notify(e.message, true); }
  }
  async function runConfirm() {
    try { await confirmWorldInfo(); } catch (e) { status("worldInfoStatus", e.message, true); notify(e.message, true); }
  }
  async function runExport() {
    try { await exportWorldInfo(); } catch (e) { status("worldInfoStatus", e.message, true); notify(e.message, true); }
  }

  function bind() {
    const previewBtn = $("worldInfoPreview");
    const confirmBtn = $("worldInfoConfirm");
    const exportBtn = $("worldInfoExport");
    if (previewBtn) {
      previewBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoPreview", runPreview);
        else runPreview();
      });
    }
    if (confirmBtn) {
      confirmBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoConfirm", runConfirm);
        else runConfirm();
      });
    }
    if (exportBtn) {
      exportBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoExport", runExport);
        else runExport();
      });
    }
    const fileInput = $("worldInfoFile");
    if (fileInput) {
      fileInput.addEventListener("change", () => {
        pending = null;
        const btn = $("worldInfoConfirm");
        if (btn) btn.disabled = true;
      });
    }

    const policyRefresh = $("worldInfoPolicyRefresh");
    if (policyRefresh) {
      policyRefresh.addEventListener("click", () => {
        void loadPolicyEntries({ preserveForm: false });
      });
    }
    const policyList = $("worldInfoPolicyList");
    if (policyList) {
      policyList.addEventListener("click", event => {
        const target = event.target instanceof Element ? event.target : null;
        const button = target ? target.closest("[data-wi-select],[data-wi-unclassify]") : null;
        if (!button) return;
        const key = button.dataset.wiKey || "";
        if (button.dataset.wiUnclassify) {
          selectEntryByKey(key);
          const entry = policyState.entries.find(item => uidKey(item.uid) === key) || null;
          if (entry) void submitPolicyChange("unclassify", entry, button);
          return;
        }
        selectEntryByKey(key);
      });
    }
    const entrySelect = $("worldInfoPolicyEntry");
    if (entrySelect) {
      entrySelect.addEventListener("change", () => {
        const entry = selectedEntry();
        if (entry) applyEntryToForm(entry);
      });
    }
    const visSelect = $("worldInfoPolicyVisibility");
    if (visSelect) {
      visSelect.addEventListener("change", () => syncPolicyPair("visibility"));
    }
    const roleSelect = $("worldInfoPolicyRole");
    if (roleSelect) {
      roleSelect.addEventListener("change", () => syncPolicyPair("role"));
    }
    const classifyBtn = $("worldInfoPolicyClassify");
    if (classifyBtn) {
      classifyBtn.addEventListener("click", () => {
        const entry = selectedEntry();
        const action = () => submitPolicyChange("classify", entry, classifyBtn);
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoPolicyClassify", action);
        else void action();
      });
    }
    const unclassifyBtn = $("worldInfoPolicyUnclassify");
    if (unclassifyBtn) {
      unclassifyBtn.addEventListener("click", () => {
        const entry = selectedEntry();
        const action = () => submitPolicyChange("unclassify", entry, unclassifyBtn);
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoPolicyUnclassify", action);
        else void action();
      });
    }
    const dryRunBtn = $("worldInfoDryRunRun");
    if (dryRunBtn) {
      dryRunBtn.addEventListener("click", () => {
        if (typeof withButtonBusy === "function") withButtonBusy("worldInfoDryRunRun", runDryRun);
        else void runDryRun();
      });
    }
    const policyDetails = $("worldInfoPolicyDetails");
    if (policyDetails) {
      policyDetails.addEventListener("toggle", () => {
        if (policyDetails.open && state.branch && policyState.branch !== state.branch) {
          void loadPolicyEntries({ preserveForm: false, quiet: true });
        }
      });
    }
  }

  function refresh() {
    if (!state.branch) return;
    const details = $("worldInfoPolicyDetails");
    if (details && details.open) void loadPolicyEntries({ preserveForm: false, quiet: true });
  }

  return { bind, refresh, previewWorldInfo, confirmWorldInfo, exportWorldInfo,
    loadPolicyEntries, submitPolicyChange, runDryRun };
}
