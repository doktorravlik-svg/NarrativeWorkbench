// modules/help.js — built-in user help («?» button in the header).
//
// A single native <dialog> (#helpDialog in index.html) with grouped
// <details name="helpSections"> accordions. All copy lives in the UI
// dictionaries under `help.*` and is rendered exclusively via
// textContent — no markup from dictionaries is ever parsed as HTML.
// Opening/closing follows the shared dialog rules: showModal(),
// closedby="any" for light-dismiss where supported, Escape, backdrop
// click, and focus return to the opener. The shortcuts section links to
// the modern-layer hotkeys dialog (#nfShortcutsBtn) instead of
// duplicating its table.

const SECTION_IDS = [
  "overview",
  "manuscript",
  "editor",
  "views",
  "checks",
  "lore",
  "generation",
  "project",
  "referenceProject",
  "shortcuts",
];

export function createHelpFeature(deps) {
  const { $ } = deps;

  const t = (key, fallback, params) => {
    const text = window.NF_I18N?.t?.(key, params);
    return text && text !== key ? text : fallback;
  };

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  let returnFocus = null;
  let rendered = false;
  let renderedLanguage = null;
  let languageObserver = null;
  let bound = false;
  const listeners = [];

  // Explicit literal keys (not prefix concatenation): the i18n coverage
  // test extracts t("…") literals from every module, so each section
  // key must appear verbatim to be verified against the dictionaries.
  function sectionCopy(id) {
    switch (id) {
      case "overview":
        return { title: t("help.sections.overview.title", "Overview"), body: t("help.sections.overview.body", "") };
      case "manuscript":
        return { title: t("help.sections.manuscript.title", "Manuscript"), body: t("help.sections.manuscript.body", "") };
      case "editor":
        return { title: t("help.sections.editor.title", "Editor"), body: t("help.sections.editor.body", "") };
      case "views":
        return { title: t("help.sections.views.title", "Views"), body: t("help.sections.views.body", "") };
      case "checks":
        return { title: t("help.sections.checks.title", "Checks"), body: t("help.sections.checks.body", "") };
      case "lore":
        return { title: t("help.sections.lore.title", "Lore"), body: t("help.sections.lore.body", "") };
      case "generation":
        return { title: t("help.sections.generation.title", "Generation"), body: t("help.sections.generation.body", "") };
      case "project":
        return { title: t("help.sections.project.title", "Project"), body: t("help.sections.project.body", "") };
      case "referenceProject":
        return { title: t("help.sections.referenceProject.title", "Reference project"), body: t("help.sections.referenceProject.body", "") };
      case "shortcuts":
        return { title: t("help.sections.shortcuts.title", "Keyboard shortcuts"), body: t("help.sections.shortcuts.body", "") };
      default:
        return { title: id, body: "" };
    }
  }

  function renderHelp() {
    const dialog = $("helpDialog");
    if (!dialog) return;
    const body = $("helpBody");
    if (!body) return;
    body.replaceChildren();
    body.append(el("p", "muted help-intro",
      t("help.intro",
        "NovelForge is a candidate-first writing desk: the model drafts, you accept. Nothing reaches the accepted manuscript or Canon without your explicit action.")));
    for (const id of SECTION_IDS) {
      const details = el("details", "advanced-details help-section");
      details.name = "helpSections";
      details.addEventListener("toggle", () => {
        if (!details.open) return;
        body.querySelectorAll("details.help-section[open]").forEach(el => {
          if (el !== details) el.open = false;
        });
      });
      const copy = sectionCopy(id);
      const summary = el("summary", null, copy.title);
      details.append(summary);
      const text = copy.body;
      for (const para of text.split("\n").map((s) => s.trim()).filter(Boolean)) {
        details.append(el("p", null, para));
      }
      if (id === "referenceProject") {
        const actions = el("div", "toolbar help-reference-actions");
        const actionDefs = [
          ["manuscript", "help.reference.actions.manuscript", "Open manuscript tree"],
          ["lore", "help.reference.actions.lore", "Open Lore"],
          ["entityForm", "help.reference.actions.entityForm", "Open new Entity form"],
          ["loreAudit", "help.reference.actions.loreAudit", "Find Lore audit"],
          ["canonReview", "help.reference.actions.canonReview", "Find Canon Review"],
        ];
        for (const [action, key, fallback] of actionDefs) {
          const button = el("button", "secondary help-reference-action", t(key, fallback));
          button.type = "button";
          button.dataset.helpAction = action;
          button.addEventListener("click", () => openReferenceTarget(action, dialog));
          actions.append(button);
        }
        details.append(actions);
      }
      if (id === "shortcuts") {
        const openBtn = el("button", "secondary help-shortcuts-btn",
          t("help.openShortcuts", "Open the hotkeys reference"));
        openBtn.type = "button";
        openBtn.addEventListener("click", () => {
          dialog.close();
          const shortcutsBtn = $("nfShortcutsBtn");
          if (shortcutsBtn) shortcutsBtn.click();
        });
        details.append(openBtn);
      }
      body.append(details);
    }

    // Product About copy is intentionally authored in English, as requested.
    // Keep it in the same textContent-only help renderer (no HTML from data).
    const about = el("details", "advanced-details help-about");
    about.name = "helpSections";
    about.addEventListener("toggle", () => {
      if (!about.open) return;
      body.querySelectorAll("details.help-section[open]").forEach(item => {
        if (item !== about) item.open = false;
      });
    });
    about.append(el("summary", null, "About NovelForge"));
    about.append(el("p", null,
      "NovelForge is a local-first authoring workspace for long-form fiction. It brings manuscript structure, branch-aware drafting, candidate review, continuity tools, story planning, and configurable AI-assisted writing into one focused desk."));
    about.append(el("p", null,
      "The model proposes text; the author remains in control. Drafts and Candidates stay separate from the Accepted Manuscript and Canon until the author explicitly reviews and accepts or applies a change."));
    about.append(el("p", null,
      "Project data is managed by the local runtime and stored in SQLite. NovelForge can connect to a local KoboldCpp server or another compatible inference provider. If a remote provider is selected, the prompts and context sent for inference are subject to that provider's data-handling policies."));
    about.append(el("p", null,
      "Current manuscript exports: Markdown, plain text, standalone HTML, EPUB, and editable DOCX for Word/LibreOffice. When provenance is enabled, Markdown, text, HTML, and DOCX are packaged with provenance-summary.md in a ZIP; EPUB remains a single EPUB file. A full project backup is a separate verified SQLite database file; SillyTavern World Info is handled as a separate JSON import/export."));
    about.append(el("p", null,
      "NovelForge is actively developed. Some integrations and workflows may require additional local verification before production use."));
    body.append(about);
    rendered = true;
    renderedLanguage = document.documentElement.lang || "en";
  }

  function openReferenceTarget(action, dialog) {
    const targets = {
      manuscript: { tab: "navTabManuscript", target: "hierarchy" },
      lore: { tab: "navTabLore", target: "loreAddEntity" },
      entityForm: { tab: "navTabLore", target: "loreAddEntity", invoke: true },
      loreAudit: { tab: "navTabLore", target: "runLoreAudit" },
      canonReview: { tab: "navTabLore", target: "canonReviewPanel" },
    };
    const route = targets[action];
    if (!route) return;
    const tab = $(route.tab);
    const target = $(route.target);
    if (!target) return;
    dialog.close();
    const restore = $("restoreNavigator");
    if (restore && !restore.hidden) restore.click();
    if (tab) tab.click();
    if (route.invoke) target.click();
    else target.scrollIntoView({ behavior: "smooth", block: "center" });
    if (!route.invoke && typeof target.focus === "function" && target.matches("button, input, select, textarea, [tabindex]")) {
      target.focus({ preventScroll: true });
    }
  }

  function openHelp() {
    const dialog = $("helpDialog");
    if (!dialog) return;
    returnFocus = document.activeElement;
    const currentLanguage = document.documentElement.lang || "en";
    if (!rendered || renderedLanguage !== currentLanguage) renderHelp();
    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
    const first = dialog.querySelector("summary");
    if (first && typeof first.focus === "function") first.focus();
  }

  function listen(target, type, handler) {
    if (!target) return;
    target.addEventListener(type, handler);
    listeners.push([target, type, handler]);
  }

  function bind() {
    if (bound) return;
    bound = true;
    const dialog = $("helpDialog");
    const btn = $("helpBtn");
    if (btn) {
      listen(btn, "click", () => openHelp());
    }
    if (!dialog) return;
    if (!languageObserver && typeof MutationObserver === "function") {
      languageObserver = new MutationObserver(() => {
        if (!rendered) return;
        const currentLanguage = document.documentElement.lang || "en";
        if (currentLanguage !== renderedLanguage) renderHelp();
      });
      languageObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    }
    if (!dialog.hasAttribute("closedby")) {
      try { dialog.setAttribute("closedby", "any"); } catch { /* legacy engine */ }
    }
    listen(dialog, "click", (event) => {
      // Backdrop click: the dialog itself is the click target.
      if (event.target === dialog) dialog.close();
    });
    listen(dialog, "close", () => {
      const back = returnFocus && returnFocus.isConnected
        && !returnFocus.closest?.("[hidden]")
        ? returnFocus
        : btn;
      if (back && typeof back.focus === "function") back.focus();
    });
    const closeBtn = $("helpClose");
    if (closeBtn) listen(closeBtn, "click", () => dialog.close());
  }

  function destroy() {
    if (languageObserver) languageObserver.disconnect();
    languageObserver = null;
    for (const [target, type, handler] of listeners.splice(0)) target.removeEventListener(type, handler);
    const dialog = $("helpDialog");
    if (dialog?.open) dialog.close();
    bound = false;
    rendered = false;
    renderedLanguage = null;
    return true;
  }

  return { bind, destroy, openHelp, renderHelp };
}
