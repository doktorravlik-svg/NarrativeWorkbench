// modules/palette.js — Command palette (Ctrl+K) and manuscript search.
export function createPaletteFeature({ $, $$, api, state, esc, setWritingView, setInspectorTab, selectHierarchyTarget, selectDocument, loadDetails, loadDrafts, loadCanonProposals, loadTimeline, loadChapterBoard, editor, openDraft }) {
  let commandItems = [];
  let commandIndex = 0;
  let searchResults = [];
  let searchSeq = 0;
  let searchTimer = null;

  const t = (key, fallback = "") => {
    const v = window.NF_I18N?.t?.(key);
    return typeof v === "string" && v && v !== key ? v : fallback;
  };

  function buildCommandItems() {
    commandItems = [
      { label: t("commands.openEditor", "Open Editor"), hint: t("commands.writingSurface", "Writing Surface"), run: () => setWritingView("editor") },
      { label: t("commands.openDiff", "Open Diff"), hint: t("commands.compareCandidates", "Compare Candidates"), run: () => setWritingView("diff") },
      { label: t("commands.openTimeline", "Open Chapter Timeline"), hint: t("commands.sceneBoard", "Scene Board"), run: () => setWritingView("timeline") },
      { label: t("commands.openContinuityChecks", "Open Continuity Checks"), hint: t("commands.deterministicReadonly", "Deterministic · read-only"), run: () => { setInspectorTab("checks"); loadChapterBoard(); } },
      { label: t("commands.openCanonExtraction", "Open Canon Extraction"), hint: t("commands.fromSelectedCandidate", "From selected Candidate"), run: () => { setInspectorTab("scene"); } },
      { label: t("commands.switchTheme", "Switch Theme"), hint: "Obsidian → Paper → Sepia", run: () => { const sel = $("themeSelect"); if (!sel) return; const v = ["obsidian", "paper", "sepia"]; const i = v.indexOf(sel.value); sel.value = v[(i + 1) % v.length]; sel.dispatchEvent(new Event("change")); } },
      { label: t("commands.toggleZen", "Toggle Zen Mode"), hint: t("commands.writingSurface", "Writing Surface"), run: () => $("zenToggle")?.click() },
      { label: t("commands.openAgentsInspector", "Open Agents Inspector"), hint: t("commands.agentRolesPipelines", "Agent Roles and Pipelines"), run: () => setInspectorTab("agents") },
      { label: t("commands.openCandidatesInspector", "Open Candidates Inspector"), hint: t("commands.candidateVersions", "Candidate versions"), run: () => setInspectorTab("candidates") },
      { label: t("commands.openChecksInspector", "Open Checks Inspector"), hint: t("commands.auditContinuity", "Audit and continuity"), run: () => setInspectorTab("checks") },
      { label: t("commands.openShortcuts", "Keyboard shortcuts"), hint: "?", run: () => window.NF_MODERN_LAYER?.openShortcuts?.() },
      { label: t("commands.openPulse", "Writing pulse"), hint: "Ctrl+\\", run: () => window.NF_COMPANION?.toggleTab?.("pulse") },
      { label: t("commands.openLens", "Text lens"), hint: "Alt+L", run: () => window.NF_COMPANION?.toggleTab?.("lens") },
    ];
    $$("#hierarchy [data-target]").forEach(b => {
      const label = b.closest(".item")?.querySelector("b")?.textContent || b.dataset.id;
      commandItems.push({ label: t("commands.open", "Open") + " " + label, hint: t("commands.openSceneChapter", "Scene / Chapter"), run: () => selectHierarchyTarget(b.dataset.target, b.dataset.id) });
    });
  }

  function searchResultItem(hit) {
    const kind = hit.source_kind || "result";
    let hint = kind, run = () => {};
    if (kind === "scene_draft") { hint = t("commands.scene", "Scene") + " · " + kind; run = async () => { if (!hit.parent_uid) return; await selectHierarchyTarget("scene", hit.parent_uid); if (hit.source_uid && typeof openDraft === "function") await openDraft(hit.source_uid); }; }
    else if (kind === "scene_note") { hint = t("commands.scene", "Scene") + " · " + kind; run = () => { if (hit.parent_uid) selectHierarchyTarget("scene", hit.parent_uid); }; }
    else if (kind === "chapter_draft") { hint = t("commands.chapter", "Chapter") + " · " + kind; run = async () => { if (!hit.parent_uid) return; await selectHierarchyTarget("chapter", hit.parent_uid); if (hit.source_uid && typeof openDraft === "function") await openDraft(hit.source_uid); }; }
    else if (kind === "freeform_draft") { hint = t("commands.document", "Document") + " · " + kind; run = async () => { if (!hit.parent_uid) return; await selectDocument(hit.parent_uid); if (hit.source_uid && typeof openDraft === "function") await openDraft(hit.source_uid); }; }
    else { hint = t("commands.canon", "Canon") + " · " + kind; }
    return { label: hit.title || hit.source_uid || kind, hint: hint + (hit.snippet ? " · " + hit.snippet : ""), run: run };
  }

  async function renderCommandResults(doSearch) {
    const q = $("commandSearch").value.trim();
    const ql = q.toLowerCase();
    const seq = ++searchSeq;
    const base = commandItems.filter(x => (x.label + " " + x.hint).toLowerCase().includes(ql));
    searchResults = [];
    if (doSearch !== false && q && state.branch) {
      try {
        const d = await api("/api/search?branch_uid=" + encodeURIComponent(state.branch) + "&q=" + encodeURIComponent(q) + "&limit=8");
        if (seq !== searchSeq) return;
        searchResults = (d.results || []).map(searchResultItem);
      } catch (e) { if (seq === searchSeq) searchResults = []; }
    }
    if (seq !== searchSeq) return;
    const items = [...base, ...searchResults];
    commandIndex = Math.min(commandIndex, Math.max(0, items.length - 1));
    $("commandResults").innerHTML = items.length
      ? items.map((x, i) => '<button type="button" tabindex="-1" role="option" id="command-option-' + i + '" class="command-result' + (i === commandIndex ? " active" : "") + '" aria-selected="' + (i === commandIndex ? "true" : "false") + '" data-command-index="' + i + '"><b>' + esc(x.label) + '</b><span class="muted">' + esc(x.hint) + '</span></button>').join("")
      : '<div class="empty">' + esc(t("commands.noMatches", "No matches")) + '</div>';
    syncComboboxState(items);
    $$("[data-command-index]", $("commandResults")).forEach(b => {
      b.onclick = () => { const item = items[Number(b.dataset.commandIndex)]; closeCommandPalette(); item?.run(); };
      b.onmouseenter = () => {
        commandIndex = Number(b.dataset.commandIndex);
        $$("[data-command-index]", $("commandResults")).forEach((x, i) => {
          x.classList.toggle("active", i === commandIndex);
          x.setAttribute("aria-selected", String(i === commandIndex));
        });
        syncComboboxState(items);
      };
    });
    return items;
  }

  // Combobox pattern: the search input advertises the listbox and tracks
  // the active option via aria-activedescendant (options are buttons, so
  // focus itself stays in the input while arrows move the selection).
  function syncComboboxState(items) {
    const input = $("commandSearch");
    if (!input) return;
    input.setAttribute("aria-expanded", String(Boolean(items?.length)));
    if (items?.length) input.setAttribute("aria-activedescendant", "command-option-" + commandIndex);
    else input.removeAttribute("aria-activedescendant");
  }

  function trapPaletteTab(event) {
    const palette = $("commandPalette");
    if (!palette || palette.hidden) return;
    // Modal dialog: Tab must never leave the palette. Only tabIndex>=0
    // controls participate (options are tabindex="-1" and stay out of the
    // Tab order — selection moves with arrows, APG combobox pattern).
    const focusables = [...palette.querySelectorAll("input, button:not([disabled])")]
      .filter(el => el.tabIndex >= 0 && (el.offsetParent !== null || el === document.activeElement));
    if (!focusables.length) return;
    const first = focusables[0], last = focusables[focusables.length - 1];
    const active = document.activeElement;
    if (!palette.contains(active)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    } else if (event.shiftKey && active === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && active === last) { event.preventDefault(); first.focus(); }
  }

  /** @type {HTMLElement | null} */
  let previousFocus = null;
  function openCommandPalette() {
    const palette = $("commandPalette");
    const search = $("commandSearch");
    if (!palette || !search) return;
    previousFocus = /** @type {HTMLElement | null} */ (document.activeElement);
    buildCommandItems();
    palette.hidden = false;
    search.value = "";
    commandIndex = 0;
    renderCommandResults();
    search.focus();
  }

  function closeCommandPalette() {
    clearTimeout(searchTimer);
    searchTimer = null;
    searchSeq++;
    const palette = $("commandPalette");
    if (palette) palette.hidden = true;
    const back = previousFocus && previousFocus.isConnected && !previousFocus.closest("[hidden]")
      ? previousFocus : $("openSearchPalette");
    try { back?.focus?.({ preventScroll: true }); } catch { back?.focus?.(); }
    previousFocus = null;
  }

  function bind() {
    const searchInput = $("commandSearch");
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        commandIndex = 0;
        renderCommandResults(false);
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => renderCommandResults(true), 130);
      });
      searchInput.addEventListener("keydown", e => {
        if (e.isComposing || e.keyCode === 229) return;
        const options = [...$("commandResults").querySelectorAll("[data-command-index]")];
        if (e.key === "Tab") {
          trapPaletteTab(e);
        } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (!options.length) return;
          commandIndex = (commandIndex + (e.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
          options.forEach((x, i) => {
            x.classList.toggle("active", i === commandIndex);
            x.setAttribute("aria-selected", String(i === commandIndex));
          });
          options[commandIndex]?.scrollIntoView({ block: "nearest" });
          syncComboboxState(options);
        } else if (e.key === "Enter" && options[commandIndex]) {
          e.preventDefault();
          options[commandIndex].click();
        } else if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          closeCommandPalette();
        }
      });
    }

    const palette = $("commandPalette");
    if (palette) {
      palette.addEventListener("click", e => { if (e.target === palette) closeCommandPalette(); });
      // Options keep DOM focus after a mouse click (tabindex=-1): Tab/Enter/
      // Space from an option must trap or run just like from the input.
      palette.addEventListener("keydown", e => {
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === "Tab") { trapPaletteTab(e); return; }
        const opt = e.target?.closest?.("[data-command-index]");
        if (opt && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          const idx = Number(opt.dataset.commandIndex);
          commandIndex = idx;
          $$("[data-command-index]", $("commandResults")).forEach((x, i) => {
            x.classList.toggle("active", i === idx);
            x.setAttribute("aria-selected", String(i === idx));
          });
          syncComboboxState([...$("commandResults").querySelectorAll("[data-command-index]")]);
          opt.click();
        }
      });
    }
    const searchBtn = $("openSearchPalette");
    if (searchBtn) searchBtn.onclick = openCommandPalette;

    // Публичный API: аддитивные слои закрывают палитру только через него,
    // иначе фокус не возвращается и отложенный поиск пишет в скрытый DOM.
    window.NF_PALETTE = {
      open: openCommandPalette,
      close: closeCommandPalette,
      isOpen: () => { const p = $("commandPalette"); return !!p && !p.hidden; },
    };
  }

  return { bind, openCommandPalette, closeCommandPalette, buildCommandItems, renderCommandResults, refresh: buildCommandItems };
}
