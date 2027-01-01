// modules/continuity.js — Continuity declarations, validation, timelines, impact.
export function createContinuityFeature({ $, $$, api, state, esc, status, i18n, getDefinitions, setDefinitions, withLock, withButtonBusy, findingCards, captureNavigationContext, isNavigationContextCurrent }) {
  // getDefinitions() returns current continuityDefinitions object
  // setDefinitions(defs) updates it (called on language change)

  function buildContinuityDefinitions() {
    return {
      requires: { label: window.NF_I18N?.t("forms.requiresKnowledge") || "Requires knowledge", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["fact_id", window.NF_I18N?.t("forms.factKnowledgeId") || "Fact / knowledge ID"]] },
      establishes: { label: window.NF_I18N?.t("forms.establishesKnowledge") || "Establishes knowledge", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["fact_id", window.NF_I18N?.t("forms.factKnowledgeId") || "Fact / knowledge ID"]] },
      requires_presence: { label: window.NF_I18N?.t("forms.requiresCharacterAtLocation") || "Requires character at location", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["location_uid", window.NF_I18N?.t("forms.locationUid") || "Location UID"]] },
      establishes_presence: { label: window.NF_I18N?.t("forms.establishesCharacterAtLocation") || "Establishes character at location", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["location_uid", window.NF_I18N?.t("forms.locationUid") || "Location UID"]] },
      arrivals: { label: window.NF_I18N?.t("forms.arrival") || "Arrival", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["location_uid", window.NF_I18N?.t("forms.locationUid") || "Location UID"]] },
      departures: { label: window.NF_I18N?.t("forms.departure") || "Departure", fields: [["character_uid", window.NF_I18N?.t("forms.characterUid") || "Character UID"], ["location_uid", window.NF_I18N?.t("forms.locationUid") || "Location UID"]] },
      requires_events: { label: window.NF_I18N?.t("forms.requiresEvent") || "Requires event", fields: [["event_id", window.NF_I18N?.t("forms.eventUid") || "Event UID"]] },
      establishes_events: { label: window.NF_I18N?.t("forms.establishesEvent") || "Establishes event", fields: [["event_id", window.NF_I18N?.t("forms.eventUid") || "Event UID"]] },
      event_links: { label: window.NF_I18N?.t("forms.eventLink") || "Event link", fields: [["event_id", window.NF_I18N?.t("forms.eventUid") || "Event UID"], ["character_uid", window.NF_I18N?.t("forms.characterUidOptional") || "Character UID (optional)"], ["location_uid", window.NF_I18N?.t("forms.locationUidOptional") || "Location UID (optional)"], ["story_time", window.NF_I18N?.t("forms.storyTimeOptional") || "Story-time (optional)"], ["relationship", window.NF_I18N?.t("forms.relationshipOptional") || "Relationship (optional)"]] },
    };
  }

  // UID fields get a name-based picker (datalist fed by the continuity
  // index in mentions.js); other fields stay free text.
  const UID_LISTS = { character_uid: "uidCharacters", location_uid: "uidLocations", event_id: "uidEvents" };

  let continuityRowSeq = 0;

  function continuityRowMarkup(category, item = {}) {
    const def = getDefinitions()[category];
    if (!def) return "";
    continuityRowSeq += 1;
    const rowNo = continuityRowSeq;
    const removeLabel = window.NF_I18N?.t("forms.removeContinuityRow", { row: rowNo, category: def.label });
    return '<div class="continuity-row split" data-continuity-row="' + category + '">' + def.fields.map(([field, label]) => {
      const list = UID_LISTS[field] ? ' list="' + UID_LISTS[field] + '" autocomplete="off"' : "";
      const inputId = "continuity-" + category + "-" + rowNo + "-" + field;
      return '<div><label for="' + esc(inputId) + '">' + esc(label) + '</label><input id="' + esc(inputId) + '" data-field="' + esc(field) + '"' + list + ' value="' + esc(item[field] || "") + '"></div>';
    }
    ).join("") + '<button type="button" class="secondary danger" data-continuity-remove aria-label="' + esc(removeLabel) + '">' + esc(window.NF_I18N?.t("forms.remove")) + '</button></div>';
  }

  function addContinuityRow(category, item = {}) {
    if (!getDefinitions()[category]) return;
    const list = $("continuity-" + category);
    if (list) list.insertAdjacentHTML("beforeend", continuityRowMarkup(category, item));
  }

  function validateContinuityValue(value) {
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error(window.NF_I18N?.t("forms.continuityJsonMustBeObject") || "Continuity JSON must be an object");
    return value;
  }

  function renderContinuityForm(value = {}) {
    const defs = getDefinitions();
    for (const [category, def] of Object.entries(defs)) {
      const list = $("continuity-" + category);
      if (list) {
        list.innerHTML = "";
        const items = Array.isArray(value[category]) ? value[category] : [];
        for (const item of items) addContinuityRow(category, item);
      }
    }
    updateContinuityCounts();
  }

  // The three pills in index.html (#continuityKnowledgeCount,
  // #continuityPresenceCount, #continuityEventsCount) group the nine
  // declaration categories; counting must sum ROWS per group, not look up
  // per-category ids that do not exist in the markup.
  const COUNT_GROUPS = {
    continuityKnowledgeCount: ["requires", "establishes"],
    continuityPresenceCount: ["requires_presence", "establishes_presence", "arrivals", "departures"],
    continuityEventsCount: ["requires_events", "establishes_events", "event_links"],
  };

  function updateContinuityCounts() {
    for (const [id, categories] of Object.entries(COUNT_GROUPS)) {
      const el = $(id);
      if (!el) continue;
      const total = categories.reduce((n, c) => n + $$('[data-continuity-row="' + c + '"]').length, 0);
      el.textContent = String(total);
    }
  }

  function collectContinuityForm() {
    const result = {};
    const defs = getDefinitions();
    for (const [category, def] of Object.entries(defs)) {
      const rows = $$('[data-continuity-row="' + category + '"]');
      const items = [];
      rows.forEach(row => {
        const item = {};
        $$("[data-field]", row).forEach(input => {
          item[input.dataset.field] = input.value;
        });
        // Skip fully-empty rows (user clicked "+ Add rule" but left it blank).
        if (Object.values(item).some(v => String(v ?? "").trim())) items.push(item);
      });
      if (items.length) result[category] = items;
    }
    return result;
  }

  function bind() {
    // Continuity row add/remove delegation lives in details.bind()
    // ("#continuityEditor" click handler); this bind wires the Checks buttons.
    const loadLocationTimelineButton = $("loadLocationTimeline");
    if (loadLocationTimelineButton) loadLocationTimelineButton.onclick = async () => {
      await withButtonBusy("loadLocationTimeline", async () => {
        try { await loadLocationTimeline(); }
        catch (e) { $("locationTimelineOutput").textContent = e.message; }
      });
    };
    const loadEventLinksButton = $("loadEventLinks");
    if (loadEventLinksButton) loadEventLinksButton.onclick = async () => {
      await withButtonBusy("loadEventLinks", async () => {
        try { await loadEventLinks(); }
        catch (e) { $("eventLinksOutput").textContent = e.message; }
      });
    };
    const runCrossDomainImpactPreviewButton = $("runCrossDomainImpactPreview");
    if (runCrossDomainImpactPreviewButton) runCrossDomainImpactPreviewButton.onclick = async () => {
      await withButtonBusy("runCrossDomainImpactPreview", async () => {
        try { await runCrossDomainImpactPreview(); }
        catch (e) {
          $("crossDomainImpactOutput").textContent = e.message;
          $("crossDomainImpactStatus").textContent = "";
        }
      });
    };
    const runImpactAnalysisButton = $("runImpactAnalysis");
    if (runImpactAnalysisButton) runImpactAnalysisButton.onclick = async () => {
      await withButtonBusy("runImpactAnalysis", async () => {
        try { await runImpactAnalysis(); }
        catch (e) { $("impactOutput").textContent = e.message; }
      });
    };
    const runDependencyImpactPreviewButton = $("runDependencyImpactPreview");
    if (runDependencyImpactPreviewButton) runDependencyImpactPreviewButton.onclick = async () => {
      await withButtonBusy("runDependencyImpactPreview", async () => {
        try { await runDependencyImpactPreview(); }
        catch (e) {
          $("dependencyImpactOutput").textContent = e.message;
          $("dependencyImpactStatus").textContent = "";
        }
      });
    };
  }

  async function loadLocationTimeline() {
    if (!state.branch) throw new Error(window.NF_I18N?.t("app.selectBranchFirst") || "Select a branch first");
    const character = $("locationTimelineCharacter").value.trim();
    if (!character) throw new Error(window.NF_I18N?.t("app.enterCharacterUid") || "Enter a character UID first");
    const context = captureNavigationContext(state);
    const q = "/api/continuity/locations?branch_uid=" + encodeURIComponent(context.branch) + "&character_uid=" + encodeURIComponent(character) + "&book_uid=" + encodeURIComponent($("locationTimelineBook").value.trim());
    const d = await api(q);
    if (!isNavigationContextCurrent(state, context)) return;
    const t = d.timeline;
    const yesNo = (value) => i18n.t(value ? "common.yes" : "common.no");
    const issuesMarkup = (t.metadata_issues || []).map(x =>
      '<article class="item finding-warning"><b>⚠ ' + i18n.t("common.incompleteMetadata") + "</b><p>" + esc(x.message) + '</p><p class="muted">Scene: ' + esc(x.scene_uid) + "</p></article>"
    ).join("");
    const transitionsMarkup = t.timeline.map(x =>
      '<article class="timeline-item"><span class="timeline-dot"></span><b>' + esc(x.scene_title) + '</b><p class="muted">' + esc(x.book_title) + " · " + esc(x.chapter_title) + "</p><p>" + esc(x.story_time_anchor || i18n.t("common.timeNotSet")) + "</p><p>" + esc(x.evidence.map(e => e.action + " · " + e.location_uid).join("; ")) + '</p><p class="muted">' + i18n.t("common.afterScene") + ": " + esc(x.locations_after_scene.join(", ") || i18n.t("common.none")) + " · " + esc(x.scene_uid) + "</p></article>"
    ).join("");
    $("locationTimelineOutput").innerHTML =
      '<div class="item"><b>' + esc(t.timeline.length) + " " + i18n.t("common.transitions") + '</b><p class="muted">'
      + i18n.t("common.currentLocations") + ": " + esc(t.current_locations.join(", ") || i18n.t("common.none"))
      + " · " + i18n.t("common.stateKnown") + ": " + esc(yesNo(t.location_state_known))
      + " · " + i18n.t("common.declarationsComplete") + ": " + esc(yesNo(t.location_state_complete))
      + "</p></div>" + issuesMarkup
      + '<div class="timeline">' + transitionsMarkup + "</div>";
  }

  async function loadEventLinks() {
    if (!state.branch) throw new Error(window.NF_I18N?.t("app.selectBranchFirst") || "Select a branch first");
    const context = captureNavigationContext(state);
    const q = "/api/continuity/events?branch_uid=" + encodeURIComponent(context.branch) + "&event_id=" + encodeURIComponent($("eventLinkFilter").value.trim());
    const d = await api(q);
    if (!isNavigationContextCurrent(state, context)) return;
    const t = d.timeline;
    const issuesMarkup = (t.metadata_issues || []).map(x =>
      '<article class="item finding-warning"><b>⚠ ' + i18n.t("common.incompleteMetadata") + "</b><p>" + esc(x.message) + '</p><p class="muted">Scene: ' + esc(x.scene_uid) + "</p></article>"
    ).join("");
    const linksMarkup = t.links.map(x => {
      const parts = [
        x.character_uid && i18n.t("common.character") + " " + x.character_uid,
        x.location_uid && i18n.t("common.location") + " " + x.location_uid,
        x.story_time && i18n.t("common.time") + " " + x.story_time,
        x.relationship,
      ].filter(Boolean).join(" · ") || i18n.t("common.onlyEventLink");
      return '<article class="timeline-item"><span class="timeline-dot"></span><b>' + esc(x.event_id) + " · " + esc(x.link_type) + "</b><p>" + esc(parts) + '</p><p class="muted">' + esc(x.book_title) + " · " + esc(x.chapter_title) + " · " + esc(x.scene_title) + " · " + esc(x.scene_uid) + "</p></article>";
    }).join("");
    $("eventLinksOutput").innerHTML =
      '<div class="item"><b>' + esc(t.link_count) + " " + i18n.t("common.eventLinks") + '</b><p class="muted">'
      + esc(i18n.t("common.authorDeclarationsOnly"))
      + "</p></div>" + issuesMarkup
      + '<div class="timeline">' + linksMarkup + "</div>";
  }

  async function runDependencyImpactPreview() {
    if (!state.branch) throw new Error(i18n.t("app.selectBranchFirst"));
    const recordUid = $("dependencyImpactRecordUid").value.trim();
    if (!recordUid) throw new Error(i18n.t("inspector.checks.dependencyImpact.required"));
    const context = captureNavigationContext(state);
    $("dependencyImpactStatus").textContent = "";
    $("dependencyImpactOutput").textContent = i18n.t("inspector.checks.dependencyImpact.loading");
    // Fetch the current version first; the Adapter then fences the full
    // prerequisite/dependent read against this exact version.
    const version = await api("/api/state/version?branch_uid=" + encodeURIComponent(context.branch));
    if (!isNavigationContextCurrent(state, context)) return;
    const q = "/api/ledger/dependencies/impact?branch_uid=" + encodeURIComponent(context.branch)
      + "&record_uid=" + encodeURIComponent(recordUid)
      + "&expected_version=" + encodeURIComponent(version.state_version)
      + "&limit=100";
    const response = await api(q);
    if (!isNavigationContextCurrent(state, context)) return;
    const preview = response.preview;
    const renderRecords = (records) => records.length ? records.map(record =>
      '<article class="item"><b>' + esc(record.rec_type) + " · " + esc(record.record_uid) + '</b>'
      + '<p class="muted">' + esc(record.field_path) + " · " + esc(record.scope)
      + " · " + esc(record.certainty) + " · " + esc(record.assertion_status) + '</p>'
      + (record.cause ? '<p>' + esc(record.cause) + '</p>' : "")
      + '</article>'
    ).join("") : '<p class="muted">' + esc(i18n.t("inspector.checks.dependencyImpact.none")) + '</p>';
    const truncation = [];
    if (preview.truncated.prerequisites) truncation.push(i18n.t("inspector.checks.dependencyImpact.truncated", { limit: preview.limit }));
    if (preview.truncated.affected_dependents) truncation.push(i18n.t("inspector.checks.dependencyImpact.truncated", { limit: preview.limit }));
    $("dependencyImpactOutput").innerHTML =
      '<div class="item"><b>' + esc(i18n.t("inspector.checks.dependencyImpact.target")) + ": "
      + esc(preview.target.rec_type) + " · " + esc(preview.target.record_uid) + '</b><p class="muted">'
      + esc(preview.target.field_path) + " · " + esc(preview.target.scope)
      + " · " + esc(i18n.t("inspector.checks.dependencyImpact.version", { version: preview.state_version }))
      + '</p></div>'
      + '<h3>' + esc(i18n.t("inspector.checks.dependencyImpact.prerequisites")) + '</h3>'
      + renderRecords(preview.prerequisites)
      + '<h3>' + esc(i18n.t("inspector.checks.dependencyImpact.dependents")) + '</h3>'
      + renderRecords(preview.affected_dependents)
      + (truncation.length ? '<p class="muted">' + esc(truncation.join(" · ")) + '</p>' : "");
    $("dependencyImpactStatus").textContent = i18n.t("inspector.checks.dependencyImpact.ready");
  }


  async function runCrossDomainImpactPreview() {
    if (!state.branch) throw new Error(i18n.t("app.selectBranchFirst"));
    const recordUid = $("crossDomainImpactRecordUid").value.trim();
    if (!recordUid) throw new Error(i18n.t("inspector.checks.crossDomainImpact.required"));
    const context = captureNavigationContext(state);
    $("crossDomainImpactStatus").textContent = "";
    $("crossDomainImpactOutput").textContent = i18n.t("inspector.checks.crossDomainImpact.loading");
    const version = await api("/api/state/version?branch_uid=" + encodeURIComponent(context.branch));
    if (!isNavigationContextCurrent(state, context)) return;
    const q = "/api/impact/cross-domain?branch_uid=" + encodeURIComponent(context.branch)
      + "&record_uid=" + encodeURIComponent(recordUid)
      + "&expected_version=" + encodeURIComponent(version.state_version)
      + "&limit=100";
    const response = await api(q);
    if (!isNavigationContextCurrent(state, context)) return;
    const p = response.preview;
    const records = (items) => items.length ? items.map(x =>
      '<article class="item"><b>' + esc(x.rec_type || "Ledger") + " · " + esc(x.record_uid) + '</b>'
      + '<p class="muted">' + esc(x.field_path || "") + " · " + esc((x.via || []).join(", ")) + '</p></article>'
    ).join("") : '<p class="muted">' + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + '</p>';
    const entities = (p.nodes.entities || []).map(x =>
      '<li>' + esc(x.entity_type) + " · " + esc(x.normalized_name) + " · " + esc(x.entity_uid) + '</li>'
    ).join("");
    const events = (p.nodes.events || []).map(x =>
      '<li>' + esc(x.event_uid) + " · #" + esc(x.seq) + " · " + esc(x.action || "") + '</li>'
    ).join("");
    const cards = (p.nodes.init_cards || []).map(x =>
      '<li>' + esc(x.card_type) + " · " + esc(x.entity_id) + " · " + esc(x.card_uid) + '</li>'
    ).join("");
    const actors = (p.actor_resolution || []).map(x =>
      '<li>' + esc(String(x.actor ?? "")) + " · " + esc(x.status) + (x.entity_uid ? " · " + esc(x.entity_uid) : "") + '</li>'
    ).join("");
    const stale = (p.stale_or_unknown_references || []).map(x =>
      '<li>' + esc(x.kind) + " · " + esc(x.uid) + " · " + esc(x.status) + '</li>'
    ).join("");
    const deps = p.record_dependencies || {};
    $("crossDomainImpactOutput").innerHTML =
      '<div class="item"><b>' + esc(i18n.t("inspector.checks.crossDomainImpact.target")) + ": "
      + esc(p.target.rec_type) + " · " + esc(p.target.record_uid) + '</b><p class="muted">'
      + esc(i18n.t("inspector.checks.crossDomainImpact.version", {version:p.state_version})) + '</p></div>'
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.entities")) + '</h3><ul>' + (entities || "<li>" + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + "</li>") + '</ul>'
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.events")) + '</h3><ul>' + (events || "<li>" + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + "</li>") + '</ul>'
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.initCards")) + '</h3><ul>' + (cards || "<li>" + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + "</li>") + '</ul>'
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.direct")) + '</h3>' + records(p.direct_cross_domain_records || [])
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.indirect")) + '</h3>' + records(p.indirect_cross_domain_records || [])
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.dependencies")) + '</h3>'
      + '<h4>' + esc(i18n.t("inspector.checks.crossDomainImpact.prerequisites")) + '</h4>' + records(deps.prerequisites || [])
      + '<h4>' + esc(i18n.t("inspector.checks.crossDomainImpact.dependents")) + '</h4>' + records(deps.affected_dependents || [])
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.actorResolution")) + '</h3><ul>' + (actors || "<li>" + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + "</li>") + '</ul>'
      + '<h3>' + esc(i18n.t("inspector.checks.crossDomainImpact.stale")) + '</h3><ul>' + (stale || "<li>" + esc(i18n.t("inspector.checks.crossDomainImpact.none")) + "</li>") + '</ul>'
      + (Object.values(p.truncated || {}).some(Boolean) ? '<p class="muted">' + esc(i18n.t("inspector.checks.crossDomainImpact.truncated")) + '</p>' : "");
    $("crossDomainImpactStatus").textContent = i18n.t("inspector.checks.crossDomainImpact.ready");
  }

  async function runImpactAnalysis() {
    if (!state.branch || !state.targetUid || !["scene", "chapter"].includes(state.targetType)) throw new Error(window.NF_I18N?.t("app.selectTargetFirst") || "Select a target first");
    const context = captureNavigationContext(state);
    const scopeSelect = $("impactScope");
    const scope = scopeSelect ? scopeSelect.value : "scene_forward";
    if (scope !== "scene_forward" && scope !== "chapter" && scope !== "book_graph") throw new Error(i18n.t("inspector.checks.impact.invalidScope") || "Select a scope");
    let povChar = $("impactPovChar");
    povChar = povChar ? povChar.value.trim() : "";
    let q = "/api/impact?branch_uid=" + encodeURIComponent(context.branch) + "&target_type=" + encodeURIComponent(context.targetType) + "&target_uid=" + encodeURIComponent(context.targetUid)
      + "&scope=" + encodeURIComponent(scope);
    if (povChar) q += "&pov_char=" + encodeURIComponent(povChar);
    const d = await api(q);
    if (!isNavigationContextCurrent(state, context)) return;
    const a = d.impact;
    const labels = {
      direct_source: i18n.t("common.directDependency"),
      context_reference: i18n.t("common.contextReference"),
      downstream_source: i18n.t("common.dependentMaterial"),
      branch_scope_unknown: i18n.t("common.branchScopeUnknown"),
      not_stale: i18n.t("common.notStale"),
    };
    const counts = Object.entries(a.report_counts || {}).map(([k, v]) => k + ": " + v).join(" · ");
    const continuityMarkup = a.continuity.map(x =>
      '<article class="item"><b>' + esc(x.scene_title) + '</b><p class="muted">'
      + esc(x.chapter_title) + " · " + esc(x.story_time_anchor || i18n.t("common.timeNotSet"))
      + " · " + esc(x.finding_count) + " " + i18n.t("common.findings")
      + "</p>" + findingCards(x.findings, i18n.t("common.noDeclarationViolations")) + "</article>"
    ).join("");
    const reportsMarkup = a.reports.map(x =>
      '<article class="item"><b>' + esc(x.role_id) + " · " + esc(labels[x.impact] || x.impact)
      + '</b><p class="muted">' + esc(x.report_uid)
      + " · " + esc((x.stale_reasons || []).join(", ") || i18n.t("common.none")) + "</p></article>"
    ).join("");
    // Blast radius section: badge with severity + expandable rule list
    let blastMarkup = "";
    if (a.blast_radius) {
      const br = a.blast_radius;
      const severity = br.severity || "low";
      const badgeClass = severity === "high" ? "blast-high" : (severity === "medium" ? "blast-medium" : "blast-low");
      const rulesHtml = (br.rules || []).map(r =>
        '<li>' + esc(r.rule_id || r.id || "") + ': ' + esc(r.reason || "") + ' (' + esc(String(r.count || 0)) + ')</li>'
      ).join("");
      const rulesList = rulesHtml ? '<details class="blast-rules"><summary>' + esc(i18n.t("inspector.checks.impact.blastRules", "Blast rules ({count})", { count: br.rules.length })) + '</summary><ul>' + rulesHtml + '</ul></details>' : '';
      blastMarkup = '<div class="item"><b>' + esc(i18n.t("inspector.checks.impact.blastRadius")) + '</b>'
        + '<span class="blast-badge ' + badgeClass + '">' + esc(severity.toUpperCase()) + '</span>'
        + '<p class="muted">' + esc((br.reasons || []).join(" · ") || i18n.t("common.none")) + '</p>'
        + rulesList
        + '</div>';
    }
    // Inventory incomplete / Truncated banner
    let inventoryMarkup = "";
    if (a.inventory_complete === false) {
      inventoryMarkup = '<div class="banner warning"><span class="icon">⚠</span> ' + esc(i18n.t("inspector.checks.impact.inventoryIncomplete", "Inventory incomplete — results may be partial")) + '</div>';
    }
    // Truncation / limit flags
    let flagsMarkup = "";
    if (a.truncated && Object.values(a.truncated).some(v => v === true)) {
      flagsMarkup += '<p class="muted">' + esc(i18n.t("inspector.checks.impact.truncated")) + "</p>";
    }
    if (a.limit_reached) {
      flagsMarkup += '<p class="muted">' + esc(i18n.t("inspector.checks.impact.limitReached")) + "</p>";
    }
    let aclMarkup = "";
    if (a.acl_filtered) {
      aclMarkup = '<p class="muted">' + esc(i18n.t("inspector.checks.impact.aclFiltered")) + "</p>";
    }
    // Event actor resolutions UI
    let actorResolutionMarkup = "";
    if (a.actor_resolutions && a.actor_resolutions.length) {
      const actorsHtml = a.actor_resolutions.map(ar => {
        const candidates = ar.candidates || [];
        const candHtml = candidates.map(c =>
          '<option value="' + esc(JSON.stringify(c)) + '">' + esc(c.name || c.actor_uid || "") + ' — ' + esc(c.alias || "") + '</option>'
        ).join("");
        return '<div class="actor-resolution"><b>' + esc(i18n.t("inspector.checks.impact.actorResolutionItem", "Actor: {name}", { name: ar.actor || "" })) + '</b>'
          + '<select class="actor-candidate" data-actor-uid="' + esc(ar.actor_uid || "") + '"><option value="">' + esc(i18n.t("common.select", "Select...")) + '</option>' + candHtml + '</select>'
          + '<input type="text" class="actor-reason" placeholder="' + esc(i18n.t("inspector.checks.impact.actorReason", "Reason for selection")) + '" />'
          + '<button type="button" class="secondary small actor-submit" data-actor-uid="' + esc(ar.actor_uid || "") + '">' + esc(i18n.t("inspector.checks.impact.actorSubmit", "Submit")) + '</button>'
          + '</div>';
      }).join("");
      actorResolutionMarkup = '<h3>' + esc(i18n.t("inspector.checks.impact.actorResolutionTitle", "Event Actor Resolutions")) + '</h3>' + actorsHtml;
    }
    // Context pack display
    let contextPackMarkup = "";
    if (a.context_pack) {
      const cp = a.context_pack;
      const sourceMap = cp.source_map || {};
      const tokenSize = cp.est_tokens || 0;
      contextPackMarkup = '<h3>' + esc(i18n.t("inspector.checks.impact.contextPackTitle", "Prepared Context Pack")) + '</h3>'
        + '<div class="item"><b>' + esc(i18n.t("inspector.checks.impact.contextPackTokens", "Est. tokens: {tokens}", { tokens: tokenSize })) + '</b></div>'
        + '<details class="context-pack-sources"><summary>' + esc(i18n.t("inspector.checks.impact.contextPackSources", "Source map ({count})", { count: Object.keys(sourceMap).length })) + '</summary>'
        + '<pre class="draft">' + esc(JSON.stringify(sourceMap, null, 2)) + '</pre></details>';
    }
    // Stale vs conflict distinction with recalculate button
    let conflictMarkup = "";
    if (a.conflict && (a.conflict.expected_version || a.conflict.preview_digest)) {
      conflictMarkup = '<div class="banner error"><span class="icon">⚠</span> '
        + esc(i18n.t("inspector.checks.impact.conflictDetected", "Conflict detected: {detail}", { detail: a.conflict.detail || "" }))
        + ' <button type="button" class="secondary small" id="recalcImpactPreview">' + esc(i18n.t("inspector.checks.impact.recalculate", "Recalculate preview")) + '</button>'
        + '</div>';
    }
    $("impactOutput").innerHTML =
      inventoryMarkup
      + conflictMarkup
      + '<div class="item"><b>' + esc(a.affected_scene_count) + " " + i18n.t("common.affectedScenes") + '</b><p class="muted">'
      + i18n.t("common.reports") + ": " + esc(counts)
      + " · " + i18n.t("common.modelNotCalled") + "</p></div>"
      + blastMarkup
      + flagsMarkup
      + aclMarkup
      + actorResolutionMarkup
      + contextPackMarkup
      + "<h3>" + i18n.t("common.continuityCheck") + "</h3>" + continuityMarkup
      + "<h3>" + i18n.t("common.savedAgentReports") + "</h3>" + reportsMarkup;
    // Bind recalculate button
    const recalcBtn = $("recalcImpactPreview");
    if (recalcBtn) {
      recalcBtn.addEventListener("click", () => { void runImpactAnalysis(); });
    }
    // Bind actor resolution submit buttons
    document.querySelectorAll(".actor-submit").forEach(btn => {
      btn.addEventListener("click", async () => {
        const actorUid = btn.dataset.actorUid;
        const select = document.querySelector('.actor-candidate[data-actor-uid="' + actorUid + '"]');
        const reasonInput = document.querySelector('.actor-reason[data-actor-uid="' + actorUid + '"]') || btn.parentElement.querySelector(".actor-reason");
        const selected = select?.value ? JSON.parse(select.value) : null;
        const reason = reasonInput?.value?.trim();
        if (!selected || !reason) return;
        try {
          const versionResp = await api("/api/state/version?branch_uid=" + encodeURIComponent(state.branch));
          const expectedVersion = versionResp?.state_version ?? 0;
          await api("/api/event-actor-resolutions", {
            branch_uid: state.branch,
            event_uid: selected.event_uid,
            actor_uid: actorUid,
            resolution: { entity_uid: selected.entity_uid, name: selected.name, alias: selected.alias },
            reason,
            expected_version: expectedVersion,
          });
          notify(i18n.t("inspector.checks.impact.actorSubmitted", "Actor resolution submitted."));
          void runImpactAnalysis();
        } catch (e) {
          notify(String(e?.message || e), true);
        }
      });
    });
  }

  return { bind, buildContinuityDefinitions, continuityRowMarkup, addContinuityRow, validateContinuityValue, renderContinuityForm, updateContinuityCounts, collectContinuityForm, loadLocationTimeline, loadEventLinks, runImpactAnalysis, runDependencyImpactPreview, runCrossDomainImpactPreview, refresh: loadLocationTimeline };
}
