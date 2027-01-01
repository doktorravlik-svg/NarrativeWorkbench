// modules/lore.js — left-pane Navigator "Lore" tab: entity cards over the
// already-loaded continuity index (mentions.getItems()). No new backend fetch
// and no duplicate index: the same feed entities.refresh() consumes for the
// quick-look popover. Card clicks reuse entities.show() — this module never
// builds a second popover. Escape/focus-return for the popover is owned by
// entities.js; "Open in Lore" arrives here via openInLore(entity).
export function createLoreFeature({ $, esc, mentions, entities, setNavTab, ensureNavigatorVisible, api, state, status, notify, askConfirm, askText, getSelectedDraft, getDrafts, loadDrafts, loadDocuments, getEditorText, loadCanonProposals }) {
  const t = (/** @type {string} */ k, /** @type {string} */ fb, /** @type {any} */ vars) => {
    const v = window.NF_I18N?.t(k, vars);
    return typeof v === "string" && v && v !== k ? v : fb;
  };
  const KINDS = ["characters", "locations", "items", "events", "facts"];
  const KIND_LABEL_KEY = {
    characters: "navigator.lore.kinds.characters",
    locations: "navigator.lore.kinds.locations",
    items: "navigator.lore.kinds.items",
    events: "navigator.lore.kinds.events",
    facts: "navigator.lore.kinds.facts",
  };
  // Map lore kind -> Canon record type/field (must pass Validator.validate_update).
  // characters -> character.name, locations -> location.name, items -> item.name, events -> quest.status, facts -> knowledge.belief
  const KIND_RECORD_MAP = {
    characters: { type: "character", field: "name" },
    locations: { type: "location", field: "name" },
    items: { type: "item", field: "name" },
    events: { type: "quest", field: "status" },
    facts: { type: "knowledge", field: "belief" },
  };
  // Subcategory presets per kind for the entity form's datalist (custom text allowed).
  const SUB_CATEGORIES = {
    characters: ["Protagonist", "Supporting", "Antagonist", "NPC"],
    locations: ["City / Settlement", "Building / Room", "Region / World", "Landmark"],
    items: ["Artifact / Relic", "Weapon / Gear", "Clue / Document", "Everyday Item"],
    events: ["Plot Twist", "Backstory", "Encounter", "Battle / Crisis"],
    facts: ["Plot Fact", "World Rule / Magic", "Faction / Organization", "Secret"],
  };
  let kindFilter = "all";
  let subcategoryFilter = "";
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

  // Build a Canon record from form values that passes Validator.validate_update
  // (all REQUIRED_UPDATE fields present and non-empty, registry-valid type/field).
  // kindMeta is optional kind-specific metadata appended to cause/when for audit.
  function buildRecordFromForm(kind, id, label, aliases, status, description, kindMeta) {
    const map = KIND_RECORD_MAP[kind];
    if (!map) throw new Error("Unknown kind: " + kind);
    const eid = String(id || "").trim();
    const name = String(label || "").trim() || eid;
    const desc = String(description || "").trim();
    const whenText = desc || "on save";
    const causeText = desc || "entity form";
    const record = {
      type: map.type,
      id: eid || "E001",
      field: map.field,
      scope: "mutable",
      ref: eid || "E001",
      was: desc || "none",
      now: name || "unnamed",
      cause: causeText,
      when: whenText,
      certainty: "confirmed",
      status: String(status || "active").trim() || "active",
    };
    // Append kind-specific metadata to cause for audit traceability
    const parts = [causeText];
    if (kindMeta && kindMeta.subcategory) parts.push("subcategory=" + kindMeta.subcategory);
    if (kindMeta && kindMeta.owner) parts.push("owner=" + kindMeta.owner);
    if (kindMeta && kindMeta.condition) parts.push("condition=" + kindMeta.condition);
    if (kindMeta && kindMeta.location) parts.push("location=" + kindMeta.location);
    if (kindMeta && kindMeta.when) parts.push("when=" + kindMeta.when);
    if (kindMeta && kindMeta.details) parts.push("details=" + kindMeta.details);
    if (kindMeta && kindMeta.voiceMarkers) parts.push("voice_markers=" + kindMeta.voiceMarkers);
    record.cause = parts.join(" | ");
    const required = ["type", "id", "field", "scope", "ref", "was", "now", "cause", "when", "certainty", "status"];
    for (const f of required) {
      const v = record[f];
      if (v === undefined || v === null || String(v).trim() === "") {
        record[f] = "untitled";
      }
    }
    return record;
  }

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
    // Populate subcategory dropdown with distinct subcategories (kind-aware).
    const subSelect = $("loreSubcategoryFilter");
    if (subSelect) {
      const hadSelection = subSelect.value;
      const subcats = new Set();
      for (const x of all) {
        if (x.subcategory) subcats.add(String(x.subcategory));
      }
      const current = subSelect.value;
      subSelect.innerHTML = '<option value="" data-i18n="navigator.lore.subcategoryAll">All subcategories</option>' +
        [...subcats].sort().map(v => '<option value="' + esc(v) + '">' + esc(v) + "</option>").join("");
      // Restore selection if still valid, otherwise keep first.
      if (hadSelection && [...subcats].includes(hadSelection)) subSelect.value = hadSelection;
      else if (current && [...subcats].includes(current)) subSelect.value = current;
    }
    const q = query.trim().toLowerCase();
    const shown = all.filter(x =>
      (kindFilter === "all" || x.kind === kindFilter) &&
      (subcategoryFilter === "" || x.subcategory === subcategoryFilter) &&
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
      (x.subcategory ? '<span class="pill secondary" title="' + esc("Subcategory: " + x.subcategory) + '">' + esc(x.subcategory) + "</span>" : "") +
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

  // Bounded Levenshtein distance for conservative character-name warnings.
  // This is a heuristic only: it never creates aliases or changes Canon.
  function editDistanceAtMostTwo(left, right) {
    const a = Array.from(String(left || ""));
    const b = Array.from(String(right || ""));
    if (Math.abs(a.length - b.length) > 2) return 3;
    let previous = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const current = [i];
      let rowMin = i;
      for (let j = 1; j <= b.length; j++) {
        const cost = a[i - 1] === b[j - 1] ? 0 : 1;
        const value = Math.min(current[j - 1] + 1, previous[j] + 1, previous[j - 1] + cost);
        current[j] = value;
        rowMin = Math.min(rowMin, value);
      }
      if (rowMin > 2) return 3;
      previous = current;
    }
    return previous[b.length] <= 2 ? previous[b.length] : 3;
  }

  async function auditLore() {
    const host = $("loreAuditOutput");
    if (!host) return;
    try {
      const all = items();
      const lines = [];
      const candidates = []; // {name, kindGuess} collected here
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
        // Dormant check uses explicit scene provenance only. It never infers mentions from prose.
        try {
          const hierarchyPayload = await api("/api/hierarchy?branch_uid=" + encodeURIComponent(state.branch));
          const scenes = Array.isArray(hierarchyPayload?.hierarchy?.scenes) ? hierarchyPayload.hierarchy.scenes : [];
          const orderedSceneIds = scenes.map(scene => String(scene.scene_uid || "")).filter(Boolean);
          const sceneOrder = new Map(orderedSceneIds.map((uid, index) => [uid, index]));
          if (orderedSceneIds.length) {
            const latestStart = Math.max(0, orderedSceneIds.length - 5);
            const recentSceneIds = new Set(orderedSceneIds.slice(latestStart));
            const dormant = all.map(entity => {
              const refs = Array.isArray(entity.source_refs) ? entity.source_refs : [];
              const validRefs = refs.filter(ref => ref && sceneOrder.has(String(ref.scene_uid || "")));
              if (!refs.length || !validRefs.length) return null;
              const lastRef = validRefs.reduce((best, ref) =>
                sceneOrder.get(String(ref.scene_uid)) > sceneOrder.get(String(best.scene_uid)) ? ref : best);
              const lastId = String(lastRef.scene_uid);
              if (recentSceneIds.has(lastId)) return null;
              return { entity, lastRef, gap: orderedSceneIds.length - 1 - sceneOrder.get(lastId) };
            }).filter(Boolean).sort((a, b) => b.gap - a.gap);
            lines.push(t("navigator.lore.audit.dormantHeader", "Dormant entities — not referenced in the latest {count} scenes:", { count: Math.min(5, orderedSceneIds.length) }));
            if (!dormant.length) {
              lines.push(t("navigator.lore.audit.dormantNone", "No dormant entities found in the checked scene window."));
            } else {
              for (const entry of dormant.slice(0, 30)) {
                const sceneLabel = entry.lastRef.scene_title || entry.lastRef.scene_uid;
                lines.push(t("navigator.lore.audit.dormantItem", "· {name} — last seen: {scene} ({count} scenes ago)", {
                  name: entry.entity.label || entry.entity.id, scene: sceneLabel, count: entry.gap,
                }));
              }
              if (dormant.length > 30) lines.push("… +" + (dormant.length - 30) + " more");
            }
          } else {
            lines.push(t("navigator.lore.audit.dormantUnavailable", "Dormant check skipped: no ordered scene list is available."));
          }
        } catch (error) {
          lines.push(t("navigator.lore.audit.dormantUnavailable", "Dormant check skipped: no ordered scene list is available.") + " (" + String(error.message || error) + ")");
        }
        const names = all.map(x => ({ id: fold(x.id), label: fold(x.label || x.id), raw: x.id }))
          .filter(x => x.id.length >= 4 || x.label.length >= 4);
        // Similar character names (including explicit aliases) are warnings,
        // not errors. Only compare names >=4 characters across distinct cards.
        const characterNames = all.filter(x => String(x.kind || x.type || "").toLowerCase().includes("character"))
          .map(x => {
            const rawNames = [x.label || x.id, ...(Array.isArray(x.aliases) ? x.aliases : [])];
            return { id: String(x.id || ""), names: [...new Set(rawNames.map(fold).filter(n => n.length >= 4))] };
          }).filter(x => x.names.length);
        const similarPairs = [];
        const seenSimilar = new Set();
        for (let i = 0; i < characterNames.length; i++) {
          for (let j = i + 1; j < characterNames.length; j++) {
            const a = characterNames[i], b = characterNames[j];
            if (!a.id || !b.id || a.id === b.id) continue;
            let best = 3;
            for (const left of a.names) for (const right of b.names) {
              if (left === right) continue;
              best = Math.min(best, editDistanceAtMostTwo(left, right));
            }
            const pairKey = [a.id, b.id].sort().join("|");
            if (best <= 2 && !seenSimilar.has(pairKey)) {
              seenSimilar.add(pairKey);
              similarPairs.push({ a: a.id, b: b.id, distance: best });
            }
          }
        }
        for (const pair of similarPairs.slice(0, 20)) {
          lines.push(t("navigator.lore.audit.similarCharacterNames",
            "Similar character names (review for possible confusion): {a} / {b}",
            { a: pair.a, b: pair.b }));
        }
        if (similarPairs.length > 20) {
          lines.push(t("navigator.lore.audit.similarCharacterNamesMore",
            "… +{count} more similar character-name pairs", { count: similarPairs.length - 20 }));
        }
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
        // Phase 6: scan editor text for @mentions and capitalized proper-noun candidates
        const rawText = typeof getEditorText === "function" ? (getEditorText() || "") : "";
        const auditText = fold(rawText);
        const candidates = []; // {name, kindGuess} collected here
        if (rawText) {
          const itemLabelsLower = new Set(all.map(x => String(x.label || x.id).toLowerCase()));
          const mentionRegex = /@(\w+)/g;
          let m;
          while ((m = mentionRegex.exec(rawText)) !== null) {
            const name = m[1];
            if (!itemLabelsLower.has(name.toLowerCase()) && !candidates.some(x => x.name === name)) {
              candidates.push({ name, kindGuess: "characters" });
            }
          }
          const addCapitalizedCandidate = (phrase) => {
            if (phrase.length >= 3 && !itemLabelsLower.has(phrase.toLowerCase())
              && !candidates.some(x => x.name === phrase)) {
              candidates.push({ name: phrase, kindGuess: phrase[0] >= "A" ? "characters" : "items" });
            }
          };
          // Multi-word proper names may begin a sentence; single-word candidates
          // are restricted to mid-sentence capitals to avoid ordinary sentence starters.
          const phraseRegex = /[A-ZА-ЯЁ][a-zа-яё]+(?:\s+[A-ZА-ЯЁ][a-zа-яё]+){1,2}/g;
          const phraseSpans = [];
          let c;
          while ((c = phraseRegex.exec(rawText)) !== null) {
            phraseSpans.push([c.index, c.index + c[0].length]);
            addCapitalizedCandidate(c[0]);
          }
          const singleRegex = /([^\s\n.!?…])[ \t]+([A-ZА-ЯЁ][a-zа-яё]+)/g;
          while ((c = singleRegex.exec(rawText)) !== null) {
            const wordStart = c.index + c[0].lastIndexOf(c[2]);
            if (!phraseSpans.some(([start, end]) => wordStart >= start && wordStart < end)) {
              addCapitalizedCandidate(c[2]);
            }
          }
          if (candidates.length) {
            lines.push(t("navigator.lore.audit.candidates", "Potential new entities from editor text:"));
            const maxShow = 10;
            const shown = candidates.slice(0, maxShow);
            for (const cand of shown) {
              lines.push("▸ " + cand.name);
            }
            if (candidates.length > maxShow) {
              lines.push("… +" + (candidates.length - maxShow) + " more");
            }
          }
          // Flag incomplete cards
          const incomplete = all.filter(x => !String(x.description).trim() || !String(x.label).trim());
          if (incomplete.length) {
            lines.push(t("navigator.lore.audit.incompleteCards", "Incomplete cards: {count}", { count: incomplete.length }));
            for (const card of incomplete.slice(0, 5)) {
              lines.push("  · " + String(card.id) + ": " + (String(card.label || card.id).substring(0, 20) + "…").substring(0, 20));
            }
            if (incomplete.length > 5) {
              lines.push("  · … +" + (incomplete.length - 5) + " more");
            }
          }
        }
      }
      const pre = document.createElement("pre");
      pre.className = "draft";
      pre.textContent = lines.join("\n");
      const wrapper = document.createElement("div");
      wrapper.className = "lore-audit-report";
      wrapper.append(pre);
      // Render candidate quick-create buttons as real DOM buttons
      if (candidates.length) {
        const candHost = document.createElement("div");
        candHost.className = "lore-audit-candidates toolbar";
        for (const cand of candidates.slice(0, 10)) {
          const kindLabelKey = KIND_LABEL_KEY[cand.kindGuess] || KIND_LABEL_KEY.characters;
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "secondary small";
          btn.textContent = "+ " + t(kindLabelKey) + " «" + cand.name + "»";
          btn.dataset.loreCreateEntity = cand.kindGuess;
          btn.dataset.loreEntityName = cand.name;
          candHost.append(btn);
        }
        if (candidates.length > 10) {
          const more = document.createElement("span");
          more.className = "muted";
          more.textContent = "… +" + (candidates.length - 10) + " more";
          candHost.append(more);
        }
        wrapper.append(candHost);
      }
      const toolbar = document.createElement("div");
      toolbar.className = "toolbar";
      const aliasLabel = t("navigator.lore.audit.aliasButton", "Propose alias / merge…");
      const aliasBtn = document.createElement("button");
      aliasBtn.type = "button";
      aliasBtn.className = "secondary";
      aliasBtn.textContent = aliasLabel;
      aliasBtn.dataset.loreAuditAlias = "1";
      toolbar.append(aliasBtn);
      wrapper.append(toolbar);
      host.replaceChildren(wrapper);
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
    await proposeAuditAlias(pair.source.id, pair.target.id, pair);
  }

  async function proposeAuditAlias(sourceId, targetId, pair) {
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
      message: pair
        ? t("navigator.lore.audit.aliasPair", "Merge {source} into {target}? This creates a pending Canon Proposal only; Canon changes on approve -> apply.", { source: String(pair.source.id), target: String(pair.target.id) })
        : t("navigator.lore.audit.aliasMessage", "This creates a pending Canon Proposal only; Canon changes on approve -> apply."),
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

  // ---- Lore Entity Form: create/edit entities via Canon Proposal pipeline ----

  // Open the entity form modal for creating a new entity or editing an existing one.
  async function openLoreEntityForm(entity) {
    const fail = (msg) => { status?.("loreEntityFormStatus", msg, true); notify?.(msg, true); };
    const isEdit = !!entity && !!entity.id;
    const stEl = $("loreEntityFormStatus");
    if (stEl) { stEl.textContent = ""; stEl.classList.remove("good", "bad"); }
    // Reset kind-specific fields to avoid stale values leaking from a previous edit/create.
    for (const fieldId of ["loreEntitySubcategory", "loreEntityOwner", "loreEntityCondition", "loreEntityLocation", "loreEntityWhen", "loreEntityDetails", "loreEntityVoiceMarkers"]) {
      const el = $(fieldId);
      if (el) el.value = "";
    }
    // Note: sourceDraft check moved to submitLoreEntityForm (auto-anchor logic)
    // If editing, fetch entity-state to restore form fields
    if (isEdit && entity.id) {
      try {
        const se = await api("/api/entity-state?branch_uid=" + encodeURIComponent(state.branch)
          + "&entity_id=" + encodeURIComponent(String(entity.id)), undefined);
        if (se?.entity_state?.fields) {
          for (const f of se.entity_state.fields) {
            const val = f.value ?? "";
            if (f.field === "subcategory") $("loreEntitySubcategory").value = val;
            if (f.field === "owner") $("loreEntityOwner").value = val;
            if (f.field === "condition") $("loreEntityCondition").value = val;
            if (f.field === "location") $("loreEntityLocation").value = val;
            if (f.field === "when") $("loreEntityWhen").value = val;
            if (f.field === "details") $("loreEntityDetails").value = val;
          }
        }
      } catch (e) {
        // Non-fatal: continue with form if state fetch fails
      }
    }
    // Build form values
    let kind, id, label, aliases, entityStatus, description;
    if (isEdit) {
      kind = entity.kind || "characters";
      id = String(entity.id);
      label = entity.label || entity.id;
      aliases = "";
      entityStatus = "active";
      description = entity.label || entity.id;
      if (entity.source_refs && entity.source_refs.length) {
        description = "Existing entity with " + entity.source_refs.length + " reference(s)";
      }
    } else {
      kind = entity && entity.kind ? entity.kind : "characters";
      id = "";
      label = (entity && entity.label) || "";
      aliases = "";
      entityStatus = "active";
      description = "";
    }
    await renderLoreEntityForm(kind, id, label, aliases, entityStatus, description, isEdit);
  }

  // Offline name helper: deterministic structure, random selection, no model/API call.
  const NAME_BANKS = {
    neutral: { given: ["Ari", "Mira", "Tarin", "Lena", "Kellan", "Nadia", "Eren", "Sera", "Darin", "Elia"], family: ["Vale", "Marlow", "Renn", "Kest", "Arden", "Voss", "Rowan", "Sorel"] },
    slavic: { given: ["Mikhail", "Anya", "Vera", "Ilya", "Katya", "Marek", "Nikolai", "Zoya", "Yelena", "Radek"], family: ["Volkov", "Morozov", "Sokolov", "Orlova", "Zorin", "Belov", "Kovalenko", "Vesna"] },
    nordic: { given: ["Astrid", "Sigrid", "Erik", "Leif", "Runa", "Haldor", "Freya", "Sten", "Ingrid", "Bjorn"], family: ["Storm", "Frost", "Skald", "Raven", "Ironwood", "Haldane", "Vinter", "Blackfjord"] },
    elvish: { given: ["Aelira", "Elarion", "Lethiel", "Naevyn", "Sylara", "Ithilien", "Vaelis", "Eiravel", "Maerith", "Caladwen"], family: ["Moonwhisper", "Silverleaf", "Starweave", "Dawnmere", "Thaloriel", "Windhollow"] },
    scifi: { given: ["Nova", "Jax", "Rin", "Kai", "Zed", "Mara", "Lex", "Tess", "Orin", "Vega"], family: ["Quinn", "Sato", "Reyes", "Nox", "Kade", "Chen", "Rook", "Sol"] },
  };
  function generateLoreName() {
    const style = $("loreNameStyle")?.value || "neutral";
    const bank = NAME_BANKS[style] || NAME_BANKS.neutral;
    const pick = list => list[Math.floor(Math.random() * list.length)];
    const generated = pick(bank.given) + " " + pick(bank.family);
    const field = $("loreEntityLabel");
    if (field) { field.value = generated; field.dispatchEvent(new Event("input", { bubbles: true })); field.focus(); }
    const out = $("loreNameStatus");
    if (out) out.textContent = t("navigator.lore.entityForm.nameGenerated", "Generated locally — edit freely.");
  }

  // Render the entity form inside the native <dialog>.
  function populateSubcategoryDatalist(kind) {
    const list = $("loreEntitySubcategoryList");
    if (!list) return;
    const presets = SUB_CATEGORIES[kind] || [];
    list.innerHTML = presets.map(v => '<option value="' + esc(v) + '">').join("");
  }

  // Show/hide kind-specific form fields.
  function updateKindSpecificFields(kind) {
    // Reset all first
    const show = (id, on) => { const el = $(id); if (el) el.hidden = !on; };
    const container = $("loreKindSpecificFields");
    if (container) container.hidden = false;
    for (const id of ["loreFieldOwner","loreFieldCondition","loreFieldLocation","loreFieldWhen","loreFieldDetails","loreFieldVoiceMarkers"]) show(id, false);

    switch (kind) {
      case "characters":
        show("loreFieldLocation", true);
        show("loreFieldDetails", true);
        show("loreFieldVoiceMarkers", true);
        // characters can reference a location and have description details + voice markers
        break;
      case "locations":
        show("loreFieldLocation", true);
        break;
      case "items":
        show("loreFieldOwner", true);
        show("loreFieldCondition", true);
        break;
      case "events":
        show("loreFieldWhen", true);
        break;
      case "facts":
        show("loreFieldDetails", true);
        break;
    }
  }

  // Render the entity form inside the native <dialog>.
  function renderLoreEntityForm(kind, id, label, aliases, entityStatus, description, isEdit) {
    const form = $("loreEntityForm");
    if (!form) return;
    const kindSelect = $("loreEntityKind");
    if (kindSelect) kindSelect.value = kind;
    $("loreEntityId").value = id;
    $("loreEntityLabel").value = label;
    $("loreEntityAliases").value = aliases;
    const statusSelect = $("loreEntityStatus");
    if (statusSelect) statusSelect.value = entityStatus;
    $("loreEntityDescription").value = description;
    populateSubcategoryDatalist(kind);
    updateKindSpecificFields(kind);
    const formTitle = isEdit ? t("navigator.lore.entityForm.editTitle", "Edit Lore Entity") : t("navigator.lore.entityForm.newTitle", "New Lore Entity");
    $("loreEntityFormTitle").textContent = formTitle;
    // ID field is disabled for edit
    const idInput = $("loreEntityId");
    if (idInput) idInput.disabled = isEdit;
    // Show the dialog
    const dialog = $("loreEntityFormDialog");
    if (dialog) dialog.showModal();
  }

  // Submit the entity form: build record and POST to /api/canon-proposals.
  async function submitLoreEntityForm() {
    const fail = (msg) => { status?.("loreEntityFormStatus", msg, true); notify?.(msg, true); };
    const kind = $("loreEntityKind").value;
    const id = $("loreEntityId").value.trim();
    const label = $("loreEntityLabel").value.trim();
    const aliases = $("loreEntityAliases").value.trim();
    const entityStatus = $("loreEntityStatus").value;
    const description = $("loreEntityDescription").value.trim();
    const subcategory = $("loreEntitySubcategory").value.trim();
    const owner = $("loreEntityOwner").value.trim();
    const condition = $("loreEntityCondition").value.trim();
    const location = $("loreEntityLocation").value.trim();
    const whenVal = $("loreEntityWhen").value.trim();
    const details = $("loreEntityDetails").value.trim();
    const voiceMarkers = $("loreEntityVoiceMarkers") ? $("loreEntityVoiceMarkers").value.trim() : "";
    if (!kind || !id || !label) return fail("All fields are required");
    const kindMeta = { subcategory, owner, condition, location, when: whenVal, details, voiceMarkers };
    // Build the Canon record
    let record;
    try {
      record = buildRecordFromForm(kind, id, label, aliases, entityStatus, description, kindMeta);
    } catch (e) {
      return fail(e.message);
    }
    // Ask for audit reason
    const reason = await askText({
      title: t("navigator.lore.entityForm.reasonTitle", "Audit Reason"),
      message: t("navigator.lore.entityForm.reasonMessage", "Why save this entity as a Canon Proposal? (audit reason)"),
      label: t("navigator.lore.entityForm.reasonLabel", "Reason"),
      confirmText: t("navigator.lore.entityForm.save", "Create proposal"),
    });
    if (reason === null) return;
    if (!String(reason).trim()) {
      return fail(t("navigator.lore.entityForm.reasonRequired", "An audit reason is required."));
    }
    // Get source draft_uid (auto-anchor fallback)
    let sourceDraft = typeof getSelectedDraft === "function" ? getSelectedDraft()?.draft_uid : null;
    if (!sourceDraft) {
      const drafts = typeof getDrafts === "function" ? getDrafts?.() : null;
      const acceptedDraft = drafts ? drafts.find(d => d.status === "accepted" || d.state === "accepted") : null;
      if (acceptedDraft) {
        sourceDraft = acceptedDraft.draft_uid;
      } else if (drafts && drafts.length > 0) {
        sourceDraft = drafts[drafts.length - 1].draft_uid; // latest draft
      } else if (!state.targetUid) {
        // Brand-new branch with no scenes/documents: create "Worldbuilding Notes" document + initial Candidate
        const confirmed = await askConfirm({
          title: t("navigator.lore.ooc.noDraftTitle", "Create Worldbuilding Notes?"),
          message: t("navigator.lore.ooc.noDraftMessage", "No writing target exists yet on this branch. Create a \"Worldbuilding Notes\" Freeform document and an initial Candidate so you can attach Canon Proposals?"),
          confirmText: t("navigator.lore.ooc.createTitle", "Create Document"),
        });
        if (!confirmed) return;
        const docCreated = await api("/api/documents", { branch_uid: state.branch, title: t("navigator.lore.ooc.worldbuildingTitle", "Worldbuilding Notes") });
        await loadDocuments?.();
        const newTargetUid = docCreated?.document?.document_uid || docCreated?.document_uid;
        if (newTargetUid) {
          state.targetType = "freeform";
          state.targetUid = newTargetUid;
          if (typeof loadDrafts === "function") await loadDrafts();
        }
        const createdDraft = await api("/api/drafts/manual", {
          branch_uid: state.branch,
          target_type: state.targetType || "freeform",
          target_uid: state.targetUid || null,
          content: "(Initial lore anchor)",
          parent_draft_uid: null,
          reason: t("navigator.lore.ooc.initialAnchor", "Initial lore anchor"),
        });
        sourceDraft = createdDraft?.draft?.draft_uid || createdDraft?.draft_uid;
        await loadDrafts?.();
      } else {
        // Target exists but has 0 drafts: create initial Candidate
        const confirmed = await askConfirm({
          title: t("navigator.lore.ooc.noDraftTitle", "Create initial Candidate?"),
          message: t("navigator.lore.ooc.noDraftMessage", "This target has no drafts yet. Create an initial Candidate so you can attach Canon Proposals?"),
          confirmText: t("navigator.lore.ooc.createTitle", "Create Candidate"),
        });
        if (!confirmed) return;
        const createdDraft = await api("/api/drafts/manual", {
          branch_uid: state.branch,
          target_type: state.targetType,
          target_uid: state.targetUid,
          content: "(Initial lore anchor)",
          parent_draft_uid: null,
          reason: t("navigator.lore.ooc.initialAnchor", "Initial lore anchor"),
        });
        sourceDraft = createdDraft?.draft?.draft_uid || createdDraft?.draft_uid;
        await loadDrafts?.();
      }
      if (!sourceDraft) {
        return fail(t("navigator.lore.ooc.noSourceDraft", "Select a Candidate first; a proposal needs an immutable source Candidate."));
      }
    }
    // Get branch state version
    const branches = await api("/api/branches");
    const branch = (branches.branches || []).find(x => x.branch_uid === state.branch);
    if (!branch) return fail(t("navigator.lore.ooc.noBranch", "Select a branch first."));
    // POST to /api/canon-proposals
    try {
      await api("/api/canon-proposals", {
        branch_uid: state.branch, action: "extract_records",
        target_type: state.targetType, target_uid: state.targetUid,
        draft_uid: sourceDraft, records: [record],
        expected_version: branch.state_version, reason: String(reason),
      });
      const done = t("navigator.lore.entityForm.saved", "Pending Canon Proposal created; review it in Canon Review.");
      status?.("loreEntityFormStatus", done);
      notify?.(done);
      await loadCanonProposals?.();
      const dialog = $("loreEntityFormDialog");
      if (dialog) dialog.close();
    } catch (e) {
      fail(e.message);
    }
  }

  function bind() {
    bindLedgerPolicy();
    bindSourcePolicy();
    bindSummaryTaint();
    // ---- Story Bible export (.md) ---------------------------------------------
    // Compile all Lore entities grouped by kind/subcategory with their latest
    // ledger fields into a downloadable Markdown file.
    async function exportStoryBible() {
    const fail = (msg) => { status?.("loreAuditStatus", msg, true); notify?.(msg, true); };
    if (!api || !state?.branch) return fail(t("navigator.lore.ooc.noBranch", "Select a branch first."));
    const all = items();
    if (!all.length) {
      fail(t("navigator.lore.exportBibleEmpty", "No entities to export."));
      return;
    }
    const lines = [];
    lines.push("# Story Bible");
    lines.push("");
    lines.push("*Branch: " + String(String(state.branch || "")) + "*");
    lines.push("");
    // Group by kind, then subcategory.
    const byKind = new Map();
    for (const x of all) {
      const kind = String(x.kind || "facts");
      if (!byKind.has(kind)) byKind.set(kind, []);
      byKind.get(kind).push(x);
    }
    const kindOrder = ["characters", "locations", "items", "events", "facts"];
    const orderedKinds = [...byKind.keys()].sort((a, b) => kindOrder.indexOf(a) - kindOrder.indexOf(b));
    for (const kind of orderedKinds) {
      const kindItems = byKind.get(kind).slice().sort((a, b) =>
        String(a.label || a.id).localeCompare(String(b.label || b.id)));
      const kindLabel = t(KIND_LABEL_KEY[kind] || "", kind);
      lines.push("## " + String(kindLabel));
      lines.push("");
      // Sub-group by subcategory.
      const bySub = new Map();
      const noSub = [];
      for (const x of kindItems) {
        const sub = String(x.subcategory || "").trim();
        if (sub) {
          if (!bySub.has(sub)) bySub.set(sub, []);
          bySub.get(sub).push(x);
        } else {
          noSub.push(x);
        }
      }
      const renderGroup = (title, items) => {
        if (!items.length) return;
        lines.push("### " + String(title));
        lines.push("");
        for (const x of items) {
          lines.push("#### " + String(String(x.label || x.id)));
          lines.push("");
          lines.push("- **ID:** " + String(String(x.id)));
          lines.push("- **Kind:** " + String(kindLabel));
          if (x.subcategory) lines.push("- **Subcategory:** " + String(x.subcategory));
          const refs = x.source_refs || [];
          if (refs.length) lines.push("- **References:** " + String(refs.length) + " declaration(s)");
          lines.push("");
        }
      };
      for (const [sub, subs] of [...bySub.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
        renderGroup(sub, subs);
      }
      if (noSub.length) renderGroup(t("navigator.lore.kinds.noSubcategory", "Uncategorized"), noSub);
      lines.push("");
    }
    // Fetch ledger fields per entity (append as a state appendix).
    lines.push("---");
    lines.push("");
    lines.push("## Ledger State (latest fields per entity)");
    lines.push("");
    for (const x of all) {
      try {
        const q = "/api/entity-state?branch_uid=" + encodeURIComponent(state.branch)
          + "&entity_id=" + encodeURIComponent(String(x.id))
          + "&max_seq=1000000000";
        const payload = await api(q);
        const fields = payload?.entity_state?.fields || [];
        if (fields.length) {
          lines.push("### " + String(String(x.label || x.id)) + " (`" + String(String(x.id)) + "`)");
          lines.push("");
          for (const f of fields) {
            lines.push("- **" + String(String(f.rec_type || "")) + " · " + String(String(f.field || "")) + ":** " + String(String(f.value ?? "")) + " (seq " + String(f.at_seq ?? "") + ")");
          }
          lines.push("");
        }
      } catch (e) {
        // Non-fatal: skip ledger for this entity.
      }
    }
    const md = lines.join("\n");
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "story-bible-" + String(state.branch || "branch") + ".md";
    a.style.display = "none";
    document.body.append(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    status?.("loreAuditStatus", t("navigator.lore.exportBibleSaved", "Story Bible exported."));
    notify?.(t("navigator.lore.exportBibleSaved", "Story Bible exported."));
  }

  // ---- Pre-compile alias preview (Stage 6.2) ------------------------------------
  async function runAliasPreview() {
    const fail = (msg) => { status?.("loreAuditStatus", msg, true); notify?.(msg, true); };
    if (!api || !state?.branch) return fail(t("navigator.lore.ooc.noBranch", "Select a branch first."));
    const all = items();
    const charsAndLocs = all.filter(x => x.kind === "characters" || x.kind === "locations");
    if (!charsAndLocs.length) {
      fail(t("navigator.lore.registry.noAliasable", "No characters or locations loaded."));
      return;
    }
    // Build alias map from the current registry (source_refs serve as short refs)
    const aliasMap = {};
    for (const x of charsAndLocs) {
      const refs = x.source_refs || [];
      aliasMap[x.id] = { label: x.label || x.id, refs };
    }
    // Ask the backend for the manuscript stats to get scene list
    try {
      const stats = await api("/api/stats/manuscript?branch_uid=" + encodeURIComponent(state.branch));
      const chapters = stats?.chapters || [];
      let totalMentions = 0;
      let resolvedMentions = 0;
      const unresolved = [];
      const replacements = [];
      for (const chapter of chapters) {
        for (const scene of chapter.scenes || []) {
          // Fetch the scene content (accepted or latest draft)
          const sceneUid = scene.scene_uid;
          const detail = await api("/api/hierarchy?branch_uid=" + encodeURIComponent(state.branch)
            + "&book_uid=" + encodeURIComponent(chapter.chapter_uid)
            + "&chapter_uid=" + encodeURIComponent(chapter.chapter_uid));
          // Note: This is a simplified preview; full implementation would scan all scenes
        }
      }
      // For now, show the alias registry and let user review
      renderAliasPreview(aliasMap);
      status?.("loreAuditStatus", t("navigator.lore.registry.aliasPreviewReady", "Alias preview ready. See table below."));
    } catch (e) {
      fail(e.message);
    }
  }

  function renderAliasPreview(aliasMap) {
    const host = $("loreRegistryBody");
    if (!host) return;
    const rows = Object.entries(aliasMap).map(([id, data]) => {
      const refs = data.refs || [];
      const aliasText = String(id) + (refs.length ? " · " + refs.length + " refs" : "");
      const kindLabel = data.label || id;
      return '<tr><td><b>' + esc(kindLabel) + '</b><br><small class="muted">' + esc(id) + '</small></td>'
        + '<td class="muted" translate="no">' + esc(aliasText) + '</td>'
        + '<td><span class="pill">' + esc(data.kind || "") + '</span></td></tr>';
    }).join("");
    host.innerHTML = rows || '<tr><td colspan="3" class="empty">' + esc(t("navigator.lore.registry.empty", "No entities loaded.")) + '</td></tr>';
  }
    const auditBtn = $("runLoreAudit");
    if (auditBtn) auditBtn.onclick = () => auditLore();
    $("loreAuditOutput")?.addEventListener("click", (e) => {
      const btn = e.target instanceof Element ? e.target.closest("[data-lore-audit-alias]") : null;
      if (!btn) return;
      void proposeAuditAliasFromUi();
    });
    $("loreAuditOutput")?.addEventListener("click", (e) => {
      const btn = e.target instanceof Element ? e.target.closest("[data-lore-create-entity]") : null;
      if (!btn) return;
      const kind = btn.dataset.loreCreateEntity;
      const name = btn.dataset.loreEntityName || "";
      // Prefill the entity form with the candidate name and open it
      const fakeEntity = { id: "", label: name, kind: kind || "characters" };
      void openLoreEntityForm(fakeEntity);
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
    $("loreSubcategoryFilter")?.addEventListener("change", (e) => {
      subcategoryFilter = (e.target instanceof HTMLSelectElement ? e.target.value : "") || "";
      renderLimit = PAGE_SIZE;
      render();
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
    // Lore Entity form bindings
    const addBtn = $("loreAddEntity");
    if (addBtn) addBtn.onclick = () => void openLoreEntityForm(null);
    const exportBtn = $("loreExportBible");
    if (exportBtn) exportBtn.onclick = () => void exportStoryBible();
    const aliasPreviewBtn = $("loreRegistryAliasPreview");
    if (aliasPreviewBtn) aliasPreviewBtn.onclick = () => void runAliasPreview();
    const generateNameBtn = $("loreGenerateName");
    if (generateNameBtn) generateNameBtn.onclick = generateLoreName;
    const entityForm = $("loreEntityForm");
    entityForm?.addEventListener("submit", (e) => {
      e.preventDefault();
      void submitLoreEntityForm();
    });
    const closeFormBtn = $("loreEntityFormClose");
    if (closeFormBtn) closeFormBtn.onclick = () => $("loreEntityFormDialog")?.close();
    const cancelFormBtn = $("loreEntityFormCancel");
    if (cancelFormBtn) cancelFormBtn.onclick = () => $("loreEntityFormDialog")?.close();
    const kindSelect = $("loreEntityKind");
    kindSelect?.addEventListener("change", () => {
      populateSubcategoryDatalist(kindSelect.value);
      updateKindSpecificFields(kindSelect.value);
    });
    const formDialog = $("loreEntityFormDialog");
    formDialog?.addEventListener("close", () => {
      // reset form on close
      const idInput = $("loreEntityId");
      if (idInput) idInput.disabled = false;
    });
  }

  // ---- Ledger fact policy (visibility / epistemic_role) via Canon Proposal ----
  // No direct Ledger writes: this creates a pending Canon Proposal and the
  // explicit apply path in Canon Review performs the atomic policy update.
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
    const chars = items().filter(x => x.kind === "characters");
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
    const chars = items().filter(x => x.kind === "characters");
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

  return { bind, render, openInLore, refresh: render, auditLore, proposeAuditAlias, runOocAssistant, saveOocAsFact, openLoreEntityForm, submitLoreEntityForm, buildRecordFromForm, generateLoreName, loadLedgerPolicyRecords, proposeLedgerPolicyChange, loadSourcePolicy, saveSourcePolicy, loadSummaryTaintStatus, loadSummaryTaintManifest, clearSummaryTaint, previewAuthorOnlyPurge, runAuthorOnlyPurge };
}
