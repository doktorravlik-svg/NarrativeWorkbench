// modules/selectionmenu.js — Author context menu for the writing editor.
// Opens on a plain right-click over an existing editor selection or on
// Shift+right-click anywhere inside the editable sheet. Plain right-clicks
// without a selection are left untouched so the native/vendor behavior stays
// intact. All actions reuse existing feature APIs instead of duplicating them.

import { copyTextSafe } from "./dom.js";

const EDITOR_ROOT_SELECTOR = "#editor + .an-container .an-editable";
const MENU_ID = "nfContextMenu";
const SUBMENU_ID = "nfContextSubmenu";

const LORE_KINDS = [
  { kind: "characters", key: "selectionMenu.loreCharacters", fallback: "👤 Character" },
  { kind: "locations", key: "selectionMenu.loreLocations", fallback: "📍 Location" },
  { kind: "items", key: "selectionMenu.loreItems", fallback: "🗡️ Item" },
  { kind: "events", key: "selectionMenu.loreEvents", fallback: "⚡ Event" },
  { kind: "facts", key: "selectionMenu.loreFacts", fallback: "📜 Fact / Rule" },
];

export function createSelectionMenuFeature(deps) {
  const { $, api, state, status, notify, editor, highlights, rewriteFeature,
    sceneSplitMergeFeature, loreFeature, details, workspace } = deps;

  let bound = false;
  let menuState = null;

  function t(key, fallback, vars) {
    const value = window.NF_I18N?.t?.(key, vars);
    return typeof value === "string" && value && value !== key ? value : fallback;
  }

  function getEditableRoot() {
    try {
      const root = document.querySelector(EDITOR_ROOT_SELECTOR);
      if (root) return root;
    } catch { /* fall through to the editor host check */ }
    const host = $?.("editor");
    if (!host) return null;
    if (host.isContentEditable) return host;
    return host.querySelector?.(".an-editable") || null;
  }

  function liveSelection() {
    const root = getEditableRoot();
    if (!root) return null;
    let sel = null;
    try { sel = window.getSelection?.(); } catch { sel = null; }
    if (!sel || !sel.rangeCount) return null;
    let range = null;
    try { range = sel.getRangeAt(0); } catch { return null; }
    const container = range.commonAncestorContainer;
    const inside = container === root || (container instanceof Node && root.contains(container));
    if (!inside) return null;
    return { root, sel, range, text: sel.isCollapsed ? "" : String(sel.toString() || "") };
  }

  function currentSelectionText() {
    const live = liveSelection();
    if (live && live.text) return live.text;
    try { return String(editor?.getSelectionText?.() || ""); } catch { return ""; }
  }

  function hasEditorSelection() {
    const live = liveSelection();
    if (live && !live.sel.isCollapsed && String(live.sel.toString() || "").length > 0) return true;
    try { return String(editor?.getSelectionText?.() || "").length > 0; } catch { return false; }
  }

  function rangeAtPoint(x, y, root) {
    let range = null;
    try {
      if (typeof document.caretRangeFromPoint === "function") range = document.caretRangeFromPoint(x, y);
    } catch { range = null; }
    if (!range) {
      try {
        if (typeof document.caretPositionFromPoint === "function") {
          const position = document.caretPositionFromPoint(x, y);
          if (position?.offsetNode) {
            range = document.createRange();
            range.setStart(position.offsetNode, position.offset);
            range.collapse(true);
          }
        }
      } catch { range = null; }
    }
    if (!range) return null;
    const container = range.startContainer;
    if (container !== root && !(container instanceof Node && root.contains(container))) return null;
    return range;
  }

  function cloneSavedRange(root) {
    try {
      const sel = window.getSelection?.();
      if (!sel || !sel.rangeCount) return null;
      const range = sel.getRangeAt(0);
      const container = range.commonAncestorContainer;
      if (container !== root && !(container instanceof Node && root.contains(container))) return null;
      return range.cloneRange();
    } catch { return null; }
  }

  function restoreEditorSelection(snapshot) {
    const root = getEditableRoot();
    if (!root) return false;
    try { root.focus({ preventScroll: true }); }
    catch { try { root.focus(); } catch { /* focus unavailable */ } }
    const sel = window.getSelection?.();
    if (!sel) return false;
    const saved = snapshot?.savedRange;
    if (saved) {
      const container = saved.commonAncestorContainer;
      if (container === root || (container instanceof Node && root.contains(container))) {
        try {
          sel.removeAllRanges();
          sel.addRange(saved);
          return true;
        } catch { /* fall through to a fresh caret at the end */ }
      }
    }
    try {
      if (!sel.rangeCount || !root.contains(sel.getRangeAt(0).commonAncestorContainer)) {
        const range = document.createRange();
        range.selectNodeContents(root);
        range.collapse(false);
        sel.removeAllRanges();
        sel.addRange(range);
      }
    } catch { /* keep current selection when possible */ }
    return true;
  }

  function collapseWhitespace(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function ideaTitleFrom(text) {
    const clean = collapseWhitespace(text);
    if (!clean) return t("selectionMenu.ideaFallbackTitle", "Selection from editor");
    return clean.length > 80 ? clean.slice(0, 79).trimEnd() + "…" : clean;
  }

  function makeMenuItem(def) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "nf-context-item";
    btn.setAttribute("role", "menuitem");
    btn.tabIndex = -1;
    btn.dataset.nfAction = def.action;
    if (def.kind) btn.dataset.nfKind = def.kind;
    if (def.submenu) {
      btn.dataset.nfSubmenu = def.submenu;
      btn.setAttribute("aria-haspopup", "menu");
      btn.setAttribute("aria-expanded", "false");
      btn.setAttribute("aria-controls", SUBMENU_ID);
    }
    const label = document.createElement("span");
    label.className = "nf-context-label";
    label.textContent = def.label;
    btn.appendChild(label);
    if (def.shortcut) {
      const shortcut = document.createElement("span");
      shortcut.className = "nf-context-shortcut";
      shortcut.setAttribute("aria-hidden", "true");
      shortcut.textContent = def.shortcut;
      btn.appendChild(shortcut);
    }
    if (def.submenu) {
      const arrow = document.createElement("span");
      arrow.className = "nf-context-arrow";
      arrow.setAttribute("aria-hidden", "true");
      arrow.textContent = "▸";
      btn.appendChild(arrow);
    }
    if (def.disabled) {
      btn.disabled = true;
      btn.classList.add("is-disabled");
      btn.setAttribute("aria-disabled", "true");
      btn.title = t("selectionMenu.requiresSelection", "Select text first");
    }
    return btn;
  }

  function buildMainMenu(hasSelection) {
    const menu = document.createElement("div");
    menu.id = MENU_ID;
    menu.className = "nf-context-menu";
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", t("selectionMenu.title", "Editor actions"));
    menu.tabIndex = -1;

    const groups = [
      [
        { action: "cut", label: t("selectionMenu.cut", "Cut"), shortcut: "Ctrl+X", disabled: !hasSelection },
        { action: "copy", label: t("selectionMenu.copy", "Copy"), shortcut: "Ctrl+C", disabled: !hasSelection },
        { action: "pastePlain", label: t("selectionMenu.pastePlain", "Paste as plain text"), shortcut: "Ctrl+Shift+V" },
      ],
      [
        { action: "replaceSynonym", label: t("selectionMenu.replaceSynonym", "Replace with synonym"), disabled: !hasSelection },
        { action: "rewrite", label: t("selectionMenu.rewriteSelection", "Rewrite selection (AI)"), disabled: !hasSelection },
        { action: "findAcrossBook", label: t("selectionMenu.findAcrossBook", "Find across whole book"), disabled: !hasSelection },
      ],
      [
        { action: "addToLore", label: t("selectionMenu.addToLore", "Add to Lore"), submenu: "lore" },
        { action: "addSceneNote", label: t("selectionMenu.addToSceneNotes", "Add to current scene notes") },
        { action: "toIdeaBank", label: t("selectionMenu.toIdeaBank", "To Idea Bank (Quick Idea Inbox)") },
        { action: "splitHere", label: t("selectionMenu.splitHere", "Split chapter / scene here") },
      ],
      [
        { action: "selectAll", label: t("selectionMenu.selectAll", "Select all"), shortcut: "Ctrl+A" },
      ],
    ];

    groups.forEach((items, index) => {
      if (index > 0) {
        const sep = document.createElement("div");
        sep.className = "nf-context-separator";
        sep.setAttribute("role", "separator");
        menu.appendChild(sep);
      }
      const group = document.createElement("div");
      group.className = "nf-context-group";
      group.setAttribute("role", "group");
      items.forEach(def => group.appendChild(makeMenuItem(def)));
      menu.appendChild(group);
    });
    return menu;
  }

  function buildLoreSubmenu() {
    const submenu = document.createElement("div");
    submenu.id = SUBMENU_ID;
    submenu.className = "nf-context-submenu";
    submenu.setAttribute("role", "menu");
    submenu.setAttribute("aria-label", t("selectionMenu.addToLore", "Add to Lore"));
    submenu.tabIndex = -1;
    submenu.hidden = true;
    LORE_KINDS.forEach(entry => {
      submenu.appendChild(makeMenuItem({
        action: "addLore",
        kind: entry.kind,
        label: t(entry.key, entry.fallback),
      }));
    });
    return submenu;
  }

  function enabledItems(menu) {
    if (!menu) return [];
    return Array.from(menu.querySelectorAll(".nf-context-item")).filter(item => !item.disabled);
  }

  function focusItem(item) {
    if (!item || item.disabled) return;
    try { item.focus({ preventScroll: true }); }
    catch { try { item.focus(); } catch { /* ignore */ } }
  }

  function positionMenu(menu, x, y) {
    const margin = 8;
    const vw = window.innerWidth || document.documentElement?.clientWidth || 1024;
    const vh = window.innerHeight || document.documentElement?.clientHeight || 768;
    menu.style.left = "0px";
    menu.style.top = "0px";
    const rect = menu.getBoundingClientRect();
    const maxLeft = Math.max(margin, vw - rect.width - margin);
    const maxTop = Math.max(margin, vh - rect.height - margin);
    menu.style.left = Math.min(Math.max(margin, x), maxLeft) + "px";
    menu.style.top = Math.min(Math.max(margin, y), maxTop) + "px";
  }

  function positionSubmenu(parentItem, submenu) {
    const margin = 8;
    const vw = window.innerWidth || document.documentElement?.clientWidth || 1024;
    const vh = window.innerHeight || document.documentElement?.clientHeight || 768;
    submenu.style.left = "0px";
    submenu.style.top = "0px";
    const itemRect = parentItem.getBoundingClientRect();
    const subRect = submenu.getBoundingClientRect();
    let left = itemRect.right + 2;
    if (left + subRect.width > vw - margin) left = itemRect.left - subRect.width - 2;
    if (left < margin) left = margin;
    let top = itemRect.top;
    if (top + subRect.height > vh - margin) top = vh - subRect.height - margin;
    if (top < margin) top = margin;
    submenu.style.left = left + "px";
    submenu.style.top = top + "px";
  }

  function closeSubmenu(returnFocus = false) {
    if (!menuState?.submenu) return;
    const submenu = menuState.submenu;
    const parent = menuState.submenuParent;
    submenu.hidden = true;
    if (parent) {
      parent.setAttribute("aria-expanded", "false");
      if (returnFocus) focusItem(parent);
    }
    menuState.submenuParent = null;
  }

  function openSubmenu(parentItem) {
    if (!menuState?.submenu) return;
    if (menuState.submenuParent === parentItem && !menuState.submenu.hidden) {
      positionSubmenu(parentItem, menuState.submenu);
      return;
    }
    closeSubmenu(false);
    menuState.submenuParent = parentItem;
    parentItem.setAttribute("aria-expanded", "true");
    menuState.submenu.hidden = false;
    positionSubmenu(parentItem, menuState.submenu);
  }

  function itemFromEvent(event, container) {
    const target = event.target;
    if (!(target instanceof Element)) return null;
    const item = target.closest(".nf-context-item");
    if (!item || !container.contains(item)) return null;
    return item;
  }

  function activateItem(item) {
    if (!item || item.disabled) return;
    if (item.dataset.nfSubmenu === "lore") {
      openSubmenu(item);
      const first = enabledItems(menuState?.submenu)[0];
      focusItem(first || item);
      return;
    }
    const action = item.dataset.nfAction;
    const kind = item.dataset.nfKind;
    void runAction(action, kind);
  }

  function handleMenuClick(event) {
    if (!menuState) return;
    const item = itemFromEvent(event, event.currentTarget);
    if (!item) return;
    event.preventDefault();
    event.stopPropagation();
    if (item.disabled) return;
    activateItem(item);
  }

  function handleMenuOver(event) {
    if (!menuState) return;
    const container = event.currentTarget;
    const item = itemFromEvent(event, container);
    if (!item || item.disabled) return;
    if (menuState.hoveredItem === item) return;
    menuState.hoveredItem = item;
    const inSubmenu = container === menuState.submenu;
    if (inSubmenu) {
      focusItem(item);
      return;
    }
    if (item.dataset.nfSubmenu === "lore") {
      openSubmenu(item);
      focusItem(item);
      return;
    }
    if (menuState.submenuParent) closeSubmenu(false);
    focusItem(item);
  }

  function preventSelectionLoss(event) {
    event.preventDefault();
  }

  function moveFocus(menu, direction) {
    const items = enabledItems(menu);
    if (!items.length) return;
    const currentIndex = items.indexOf(document.activeElement);
    let nextIndex;
    if (direction === "home") nextIndex = 0;
    else if (direction === "end") nextIndex = items.length - 1;
    else if (currentIndex < 0) nextIndex = direction > 0 ? 0 : items.length - 1;
    else nextIndex = (currentIndex + direction + items.length) % items.length;
    const next = items[nextIndex];
    if (menu === menuState.menu && next.dataset.nfSubmenu !== "lore") closeSubmenu(false);
    focusItem(next);
  }

  function onDocumentKeyDown(event) {
    if (!menuState) return;
    if (event.isComposing || event.keyCode === 229) return;
    const key = event.key;
    const active = document.activeElement;
    const inSubmenu = !!(active && menuState.submenu && menuState.submenu.contains(active));
    const currentMenu = inSubmenu ? menuState.submenu : menuState.menu;

    if (key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (inSubmenu) closeSubmenu(true);
      else closeMenu({ restoreFocus: true, restoreSelection: true });
      return;
    }
    if (key === "Tab") {
      event.preventDefault();
      closeMenu({ restoreFocus: true, restoreSelection: true });
      return;
    }
    if (key === "ArrowDown" || key === "ArrowUp") {
      event.preventDefault();
      event.stopPropagation();
      moveFocus(currentMenu, key === "ArrowDown" ? 1 : -1);
      return;
    }
    if (key === "Home" || key === "End") {
      event.preventDefault();
      event.stopPropagation();
      moveFocus(currentMenu, key === "Home" ? "home" : "end");
      return;
    }
    if (key === "ArrowRight") {
      if (!inSubmenu) {
        const item = active instanceof Element ? active.closest(".nf-context-item") : null;
        if (item && item.dataset.nfSubmenu === "lore") {
          event.preventDefault();
          event.stopPropagation();
          openSubmenu(item);
          const first = enabledItems(menuState.submenu)[0];
          focusItem(first || item);
        }
      }
      return;
    }
    if (key === "ArrowLeft") {
      if (inSubmenu) {
        event.preventDefault();
        event.stopPropagation();
        closeSubmenu(true);
      }
      return;
    }
    if (key === "Enter" || key === " ") {
      const item = active instanceof Element ? active.closest(".nf-context-item") : null;
      if (item && !item.disabled) {
        event.preventDefault();
        event.stopPropagation();
        activateItem(item);
      }
    }
  }

  function onDocumentPointerDown(event) {
    if (!menuState) return;
    const target = event.target;
    if (!(target instanceof Node)) return;
    if (menuState.menu?.contains(target) || menuState.submenu?.contains(target)) return;
    closeMenu({ restoreFocus: false, restoreSelection: false });
  }

  function onDocumentScroll(event) {
    if (!menuState) return;
    const target = event.target;
    if (target instanceof Node && (menuState.menu?.contains(target) || menuState.submenu?.contains(target))) return;
    closeMenu({ restoreFocus: false, restoreSelection: false });
  }

  function closeMenu({ restoreFocus = false, restoreSelection = false } = {}) {
    if (!menuState) return;
    const snapshot = {
      savedRange: menuState.savedRange,
      pointerRange: menuState.pointerRange,
      previousFocus: menuState.previousFocus,
      menu: menuState.menu,
      submenu: menuState.submenu,
    };
    document.removeEventListener("keydown", onDocumentKeyDown, true);
    document.removeEventListener("pointerdown", onDocumentPointerDown, true);
    document.removeEventListener("scroll", onDocumentScroll, true);
    window.removeEventListener("blur", onWindowBlur);
    window.removeEventListener("resize", onWindowResize);
    snapshot.menu?.remove();
    snapshot.submenu?.remove();
    menuState = null;
    if (!restoreFocus) return;
    if (restoreSelection) restoreEditorSelection(snapshot);
    const previous = snapshot.previousFocus;
    if (previous && previous !== document.body && typeof previous.focus === "function" && previous.isConnected) {
      try { previous.focus({ preventScroll: true }); }
      catch { try { previous.focus(); } catch { /* ignore */ } }
    }
  }

  function onWindowBlur() {
    closeMenu({ restoreFocus: false, restoreSelection: false });
  }

  function onWindowResize() {
    closeMenu({ restoreFocus: false, restoreSelection: false });
  }

  function readClipboardPlainText() {
    if (!navigator.clipboard?.readText) {
      throw new Error(t("selectionMenu.pasteUnavailable", "Clipboard paste is unavailable in this browser."));
    }
    return navigator.clipboard.readText();
  }

  function insertPlainText(text) {
    const root = getEditableRoot();
    if (!root) return false;
    try {
      if (document.execCommand("insertText", false, text)) return true;
    } catch { /* fall through to a public DOM Range insertion */ }
    const sel = window.getSelection?.();
    if (!sel || !sel.rangeCount) return false;
    const range = sel.getRangeAt(0);
    const container = range.commonAncestorContainer;
    if (container !== root && !(container instanceof Node && root.contains(container))) return false;
    range.deleteContents();
    const node = document.createTextNode(text);
    range.insertNode(node);
    range.setStartAfter(node);
    range.collapse(true);
    sel.removeAllRanges();
    sel.addRange(range);
    try {
      root.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    } catch {
      root.dispatchEvent(new Event("input", { bubbles: true }));
    }
    return true;
  }

  async function copySelection(snapshot) {
    if (!snapshot.selectedTextRaw) {
      notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
      return;
    }
    restoreEditorSelection(snapshot);
    try { await copyTextSafe(snapshot.selectedTextRaw); }
    catch { throw new Error(t("selectionMenu.copyFailed", "Could not copy the selection.")); }
    restoreEditorSelection(snapshot);
    notify?.(t("common.copied", "Copied"));
  }

  async function cutSelection(snapshot) {
    if (!snapshot.selectedTextRaw) {
      notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
      return;
    }
    restoreEditorSelection(snapshot);
    let cut = false;
    try { cut = document.execCommand("cut"); } catch { cut = false; }
    if (cut) return;
    await copyTextSafe(snapshot.selectedTextRaw);
    let deleted = false;
    try { deleted = document.execCommand("delete"); } catch { deleted = false; }
    if (!deleted) {
      const sel = window.getSelection?.();
      if (!sel || !sel.rangeCount) throw new Error(t("selectionMenu.cutFailed", "Could not cut the selection."));
      const range = sel.getRangeAt(0);
      if (range.collapsed) throw new Error(t("selectionMenu.cutFailed", "Could not cut the selection."));
      range.deleteContents();
      try {
        range.startContainer.parentElement?.dispatchEvent?.(new InputEvent("input", { bubbles: true, inputType: "deleteByCut" }));
      } catch { /* the editor will resync on the next input */ }
    }
  }

  async function pastePlain(snapshot) {
    let text;
    try { text = await readClipboardPlainText(); }
    catch (error) {
      notify?.(error?.message || t("selectionMenu.pasteFailed", "Could not paste from the clipboard."), true);
      return;
    }
    if (!text) return;
    if (!restoreEditorSelection(snapshot)) {
      notify?.(t("selectionMenu.pasteFailed", "Could not paste from the clipboard."), true);
      return;
    }
    if (!insertPlainText(text)) {
      notify?.(t("selectionMenu.pasteFailed", "Could not paste from the clipboard."), true);
    }
  }

  async function runAction(action, kind) {
    if (!menuState) return;
    const snapshot = {
      savedRange: menuState.savedRange,
      pointerRange: menuState.pointerRange,
      previousFocus: menuState.previousFocus,
      selectedTextRaw: menuState.selectedTextRaw,
      selectedText: menuState.selectedText,
    };
    closeMenu({ restoreFocus: false, restoreSelection: false });
    try {
      switch (action) {
        case "cut":
          await cutSelection(snapshot);
          break;
        case "copy":
          await copySelection(snapshot);
          break;
        case "pastePlain":
          await pastePlain(snapshot);
          break;
        case "replaceSynonym": {
          if (!snapshot.selectedText.trim()) {
            notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
            break;
          }
          const replaced = highlights?.applySynonymReplace?.();
          if (replaced) notify?.(t("selectionMenu.synonymReplaced", "Replaced a word with a synonym."));
          else notify?.(t("editor.styleRadar.noSynonym", "No synonym available for a repeated word."), true);
          const root = getEditableRoot();
          try { root?.focus({ preventScroll: true }); } catch { /* ignore */ }
          break;
        }
        case "rewrite": {
          if (!snapshot.selectedText.trim()) {
            notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
            break;
          }
          restoreEditorSelection(snapshot);
          const pending = rewriteFeature?.runRewrite?.();
          if (pending && typeof pending.catch === "function") {
            pending.catch(error => notify?.(error?.message || t("editor.rewrite.failed", "Rewrite failed"), true));
          }
          break;
        }
        case "findAcrossBook": {
          if (!snapshot.selectedText.trim()) {
            notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
            break;
          }
          workspace?.setInspectorTab?.("checks");
          const field = $?.("findReplaceFind");
          if (field) {
            field.value = collapseWhitespace(snapshot.selectedText);
            field.dispatchEvent(new Event("input", { bubbles: true }));
            field.focus();
            try { field.select?.(); } catch { /* ignore */ }
          }
          break;
        }
        case "addLore": {
          const label = collapseWhitespace(snapshot.selectedText).slice(0, 160);
          const pending = loreFeature?.openLoreEntityForm?.({ kind: kind || "characters", label });
          if (pending && typeof pending.catch === "function") {
            pending.catch(error => notify?.(error?.message || String(error), true));
          }
          break;
        }
        case "addSceneNote": {
          if (!snapshot.selectedText.trim()) {
            notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
            break;
          }
          if (!state.branch || !state.targetUid) {
            notify?.(t("selectionMenu.branchRequired", "Select a branch and target first."), true);
            break;
          }
          if (state.targetType !== "scene") {
            notify?.(t("selectionMenu.noteSceneOnly", "Scene notes can only be added to a Scene."), true);
            break;
          }
          const noteType = $?.("noteType")?.value || "general";
          const result = await details?.saveWriting?.("note", { note_type: noteType, content: snapshot.selectedTextRaw.trim() });
          if (result !== null && result !== undefined) notify?.(t("selectionMenu.noteAdded", "Note added"));
          break;
        }
        case "toIdeaBank": {
          if (!snapshot.selectedText.trim()) {
            notify?.(t("selectionMenu.selectionRequired", "Select text first."), true);
            break;
          }
          if (!state.branch) {
            notify?.(t("selectionMenu.branchRequired", "Select a branch and target first."), true);
            break;
          }
          const branchSnapshot = state.branch;
          const content = snapshot.selectedTextRaw.trim();
          await api("/api/quick-ideas", {
            branch_uid: branchSnapshot,
            action: "capture",
            title: ideaTitleFrom(content),
            content,
            category: "general",
            target_type: state.targetType || null,
            target_uid: state.targetUid || null,
          });
          if (state.branch !== branchSnapshot) break;
          const message = t("selectionMenu.ideaCaptured", "Idea saved to Idea Bank.");
          status?.("quickIdeaStatus", message);
          notify?.(message);
          await deps.loadQuickIdeas?.();
          break;
        }
        case "splitHere": {
          const root = getEditableRoot();
          const pointer = snapshot.pointerRange;
          const pointerContainer = pointer?.startContainer;
          const pointerUsable = !!(root && pointer && (pointerContainer === root
            || (pointerContainer instanceof Node && root.contains(pointerContainer))));
          if (pointerUsable) {
            try { root.focus({ preventScroll: true }); } catch { /* ignore */ }
            const sel = window.getSelection?.();
            if (sel) {
              sel.removeAllRanges();
              sel.addRange(pointer);
            } else {
              restoreEditorSelection(snapshot);
            }
          } else {
            restoreEditorSelection(snapshot);
          }
          const pending = sceneSplitMergeFeature?.runSplit?.();
          if (pending && typeof pending.catch === "function") {
            pending.catch(error => notify?.(error?.message || String(error), true));
          }
          break;
        }
        case "selectAll": {
          const root = getEditableRoot();
          if (!root) break;
          try { root.focus({ preventScroll: true }); } catch { /* ignore */ }
          const sel = window.getSelection?.();
          if (!sel) break;
          const range = document.createRange();
          range.selectNodeContents(root);
          sel.removeAllRanges();
          sel.addRange(range);
          break;
        }
        default:
          break;
      }
    } catch (error) {
      notify?.(error?.message || String(error), true);
    }
  }

  function openMenu(event) {
    const root = getEditableRoot();
    if (!root) return;
    const target = event.target;
    if (!(target instanceof Node)) return;
    if (target !== root && !root.contains(target)) return;

    const selectionExists = hasEditorSelection();
    if (!selectionExists && !event.shiftKey) return;

    event.preventDefault();
    event.stopPropagation();
    if (typeof event.stopImmediatePropagation === "function") event.stopImmediatePropagation();

    const pointerRange = (event.clientX || event.clientY)
      ? rangeAtPoint(event.clientX, event.clientY, root)
      : null;
    if (!selectionExists && pointerRange) {
      try {
        const sel = window.getSelection?.();
        if (sel) {
          sel.removeAllRanges();
          sel.addRange(pointerRange);
        }
      } catch { /* keep the existing caret */ }
    }

    closeMenu({ restoreFocus: false, restoreSelection: false });

    const selectedTextRaw = currentSelectionText();
    const selectedText = selectedTextRaw.trim();
    const hasSelection = selectedText.length > 0;
    const previousFocus = document.activeElement;
    const savedRange = cloneSavedRange(root);

    const menu = buildMainMenu(hasSelection);
    const submenu = buildLoreSubmenu();
    document.body.append(menu, submenu);

    menu.addEventListener("click", handleMenuClick);
    menu.addEventListener("mouseover", handleMenuOver);
    menu.addEventListener("pointerdown", preventSelectionLoss);
    menu.addEventListener("mousedown", preventSelectionLoss);
    menu.addEventListener("contextmenu", event => event.preventDefault());
    submenu.addEventListener("click", handleMenuClick);
    submenu.addEventListener("mouseover", handleMenuOver);
    submenu.addEventListener("pointerdown", preventSelectionLoss);
    submenu.addEventListener("mousedown", preventSelectionLoss);
    submenu.addEventListener("contextmenu", event => event.preventDefault());

    menuState = {
      menu,
      submenu,
      submenuParent: null,
      hoveredItem: null,
      previousFocus,
      savedRange,
      pointerRange,
      selectedTextRaw,
      selectedText,
    };

    positionMenu(menu, event.clientX || 8, event.clientY || 8);

    document.addEventListener("keydown", onDocumentKeyDown, true);
    document.addEventListener("pointerdown", onDocumentPointerDown, true);
    document.addEventListener("scroll", onDocumentScroll, true);
    window.addEventListener("blur", onWindowBlur);
    window.addEventListener("resize", onWindowResize);

    const first = enabledItems(menu)[0];
    if (first) focusItem(first);
  }

  function bind() {
    if (bound) return;
    bound = true;
    document.addEventListener("contextmenu", openMenu, true);
  }

  function destroy() {
    if (!bound) return;
    bound = false;
    document.removeEventListener("contextmenu", openMenu, true);
    closeMenu({ restoreFocus: false, restoreSelection: false });
  }

  return {
    bind,
    destroy,
    _test: {
      getEditableRoot,
      isOpen: () => !!menuState,
      currentSelectionText,
      collapseWhitespace,
      ideaTitleFrom,
      loreKinds: LORE_KINDS.map(item => item.kind),
    },
  };
}
