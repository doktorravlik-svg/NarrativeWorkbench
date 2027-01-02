// Navigator feature module. Keeps branch/document/tree navigation separate from the app composition root.
import { copyTextSafe } from "./dom.js";
export function createNavigator(deps) {
  async function confirmDiscardUnsaved() {
    if (!state.editorDirty) return true;
    const ok = await deps.askConfirm({
      title: window.NF_I18N?.t("editor.unsavedChangesTitle"),
      message: window.NF_I18N?.t("editor.unsavedChangesWarning") || "You have unsaved changes. Discard them?",
      confirmText: window.NF_I18N?.t("editor.discardChanges"),
    });
    if (ok && typeof discardBufferForTarget === "function") discardBufferForTarget();
    return ok;
  }
  const {
    api, $, $$, esc, status, notify, state,
    selectBranch, saveUIPrefs, clearTargetDetails, clearEditorSelection, updateEditorWordCount,
    cancelActiveRoleForNavigation, loadDrafts, loadDetails, loadTimeline, loadChapterBoard, loadCorkboard, loadPlotGrid, loadBranchGraph,
    advanceNavigationContext, setEditorContent,
    attemptRestoreEditorBuffer, discardBufferForTarget, askConfirm, askText,
  } = deps;
  // Phase 8 slice 8.1 helpers are declared before loadHierarchy: the move
  // renderer (node/moveBtns) runs during the first render, so mt/moveParentType
  // must not sit in a temporal dead zone below it.
  const mt = (key, fb, vars) => {
    const v = window.NF_I18N?.t(key, vars);
    return typeof v === "string" && v && v !== key ? v : fb;
  };
  const moveParentType = (type) => (type === "chapter" ? "book" : "chapter");
  let moveInFlight = false;
  let quickIdeaMutationInFlight = false;
  let moveDrag = null;
  let branchLoadSeq = 0;
  let hierarchyLoadSeq = 0;
  async function loadBranches() {
    const seq = ++branchLoadSeq;
    const d = await api("/api/branches");
    // Ignore an older response: overlapping startup/refresh requests must not
    // replace a newer branch list or reset the user's current selection.
    if (seq !== branchLoadSeq) return;
    const branches = Array.isArray(d?.branches) ? d.branches : [];
    const selectedBranch = $("branchSelector")?.value || "";
    const availableBranches = new Set(branches.map(branch => branch.branch_uid));
    // The application state is authoritative once a branch has been activated.
    // Fall back to the live control only before state restoration/selection.
    const preferredBranch = state.branch && availableBranches.has(state.branch)
      ? state.branch
      : (availableBranches.has(selectedBranch) ? selectedBranch : "");
    // Human label: project/book title when the hierarchy cache knows it,
    // otherwise the branch UID tail. Full UID stays in the option title so
    // diagnostics can still copy it; version is shown separately.
    const bookTitle = (state.hierarchyCache?.books || [])[0]?.title || state.hierarchyCache?.project?.title || "";
    const branchLabel = (b) => {
      const label = bookTitle || b.story_uid || b.branch_uid;
      const tail = String(b.branch_uid || "").replace(/[^A-Za-z0-9]/g, "").slice(-6);
      return bookTitle && tail ? label + " · …" + tail : label;
    };
    $("branches").innerHTML = branches.length
      ? '<label for="branchSelector">' + (window.NF_I18N?.t("navigator.activeBranch") || "Active branch") + '</label><select id="branchSelector"><option value="">' + (window.NF_I18N?.t("navigator.chooseBranch") || "Choose a branch…") + '</option>' + branches.map(b => '<option value="' + esc(b.branch_uid) + '">' + esc(branchLabel(b)) + '</option>').join("") + '</select>'
      : '<div class="empty">' + (window.NF_I18N?.t("navigator.noBranchesYet") || "No branches yet. Create one to begin.") + '</div>';
    const branchSelect = $("branchSelector");
    if (branchSelect) {
      branchSelect.querySelectorAll("option").forEach(o => {
        const b = branches.find(x => x.branch_uid === o.value);
        if (b) o.title = String(b.branch_uid) + " · v" + String(b.state_version);
      });
    }
    if (branchSelect) {
      // Prefer an in-progress user selection, then the canonical app state.
      // Assigning a value absent from the refreshed options would silently
      // reset the native select to the placeholder, so validate first.
      const available = new Set([...branchSelect.options].map(option => option.value));
      const nextValue = state.branch && available.has(state.branch)
        ? state.branch
        : (available.has(preferredBranch) ? preferredBranch : "");
      branchSelect.value = nextValue;
      branchSelect.onchange = async () => {
        const nextBranch = branchSelect.value;
        if (!nextBranch) return;
        if (!(await confirmDiscardUnsaved())) {
          branchSelect.value = state.branch || "";
          return;
        }
        try {
          await selectBranch(nextBranch, { assumeDirtyConfirmed: true });
        } catch (error) {
          branchSelect.value = state.branch || "";
          notify(error?.message || String(error), true);
        }
      };
    }
  }

  async function changeWritingLifecycle(targetType, targetUid, action) {
    if (!state.branch || !["scene", "chapter", "book"].includes(targetType) || !targetUid) return;
    const branchUid = state.branch;
    const selected = state.targetUid === targetUid && state.targetType === targetType;
    const cachedChapters = state.hierarchyCache?.chapters || [];
    const cachedScenes = state.hierarchyCache?.scenes || [];
    const selectedChild = (() => {
      if (targetType === "chapter") {
        return state.targetType === "scene"
          && cachedScenes.some(scene => scene.scene_uid === state.targetUid && scene.chapter_uid === targetUid);
      }
      if (targetType === "book") {
        if (state.targetType === "chapter") {
          return cachedChapters.some(chapter => chapter.chapter_uid === state.targetUid && chapter.book_uid === targetUid);
        }
        if (state.targetType === "scene") {
          return cachedScenes.some(scene => scene.scene_uid === state.targetUid
            && cachedChapters.some(chapter => chapter.chapter_uid === scene.chapter_uid && chapter.book_uid === targetUid));
        }
      }
      return false;
    })();
    if ((selected || selectedChild) && !(await confirmDiscardUnsaved())) return;
    const fetchPreview = async () => {
      const query = new URLSearchParams({ branch_uid: branchUid, target_type: targetType, target_uid: targetUid, action });
      const response = await api("/api/writing/lifecycle-preview?" + query.toString());
      return response?.preview || null;
    };
    try {
      let preview = await fetchPreview();
      for (let attempt = 0; attempt < 2; attempt++) {
        if (!preview?.preview_digest || state.branch !== branchUid) return;
        const archive = action === "archive";
        const title = archive ? mt("navigator.lifecycle.archiveTitle", "Archive manuscript item?") : mt("navigator.lifecycle.restoreTitle", "Restore manuscript item?");
        const unchangedArchived = Math.max(0,
          Number(preview.affected_scene_count || 0) - Number(preview.child_scene_transition_count || 0)
          + (targetType === "book" ? Number(preview.affected_chapter_count || 0) - Number(preview.child_chapter_transition_count || 0) : 0));
        const lines = [
          archive ? mt("navigator.lifecycle.archiveImpact", "This item will be hidden only in the current branch.") : mt("navigator.lifecycle.restoreImpact", "This item will become visible again in the current branch."),
        ];
        if (targetType === "book") {
          lines.push(mt("navigator.lifecycle.chapters", "Chapters affected: {count}", { count: preview.affected_chapter_count ?? 0 }));
        }
        lines.push(
          mt("navigator.lifecycle.scenes", "Scenes affected: {count}", { count: preview.affected_scene_count }),
          mt("navigator.lifecycle.accepted", "Scenes with accepted text: {count}", { count: preview.accepted_scene_count }),
          mt("navigator.lifecycle.candidates", "Candidate history entries preserved: {count}", { count: preview.candidate_history_count }),
          mt("navigator.lifecycle.notes", "Active scene notes: {count}", { count: preview.active_note_count }),
          mt("navigator.lifecycle.beats", "Active scene beats: {count}", { count: preview.active_beat_count }),
          mt("navigator.lifecycle.reports", "Agent Reports referencing this scope: {count}", { count: preview.agent_report_count }),
        );
        if (unchangedArchived > 0) {
          lines.push(mt("navigator.lifecycle.unchangedArchived", "Archived items left unchanged: {count}", { count: unchangedArchived }));
        }
        lines.push(mt("navigator.lifecycle.safety", "Accepted text, Candidates, notes, beats and Agent Reports are retained. No physical deletion occurs."));
        const summary = lines.join("\n");
        if (!(await askConfirm({ title, message: summary, confirmText: archive ? mt("navigator.lifecycle.archive", "Archive") : mt("navigator.lifecycle.restore", "Restore") }))) return;
        const reasonRaw = await askText({ title: mt("navigator.lifecycle.reasonTitle", "Lifecycle audit reason"), label: mt("navigator.lifecycle.reasonLabel", "Reason (required)"), message: mt("navigator.lifecycle.reasonMessage", "Record why this item is being archived or restored."), confirmText: archive ? mt("navigator.lifecycle.archive", "Archive") : mt("navigator.lifecycle.restore", "Restore") });
        if (reasonRaw == null || state.branch !== branchUid) return;
        const reason = String(reasonRaw).trim();
        if (!reason) { notify(mt("navigator.lifecycle.reasonRequired", "An audit reason is required."), true); return; }
        try {
          await api("/api/writing/lifecycle", { branch_uid: branchUid, target_type: targetType, target_uid: targetUid, action, expected_version: preview.expected_version, preview_digest: preview.preview_digest, reason });
        } catch (error) {
          if (error?.code !== "VersionConflict" || attempt >= 1) throw error;
          // Refresh the preview and re-confirm; the editor buffer is untouched.
          notify(mt("navigator.lifecycle.conflictRefresh", "The manuscript changed after the preview. Refreshing the impact preview; your editor text is untouched."), true);
          preview = await fetchPreview();
          continue;
        }
        if (selected || selectedChild) { clearTargetDetails(); clearEditorSelection(); }
        await loadHierarchy(); await loadBranches();
        notify(archive ? mt("navigator.lifecycle.archived", "Archived in this branch. History was preserved.") : mt("navigator.lifecycle.restored", "Restored in this branch."));
        return;
      }
    } catch (error) { notify(error?.message || String(error), true); try { await loadHierarchy(); await loadBranches(); } catch (_) { /* keep the lifecycle error visible */ } }
  }
  let hierarchyMenu = null;
  let hierarchyMenuContext = null;
  let hierarchyMenuReturnFocus = null;
  let hierarchyMenuCleanup = null;
  let hierarchyMenuBound = false;

  function closeHierarchyMenu(restoreFocus = true) {
    hierarchyMenuCleanup?.();
    hierarchyMenuCleanup = null;
    hierarchyMenu?.remove();
    hierarchyMenu = null;
    hierarchyMenuContext = null;
    if (restoreFocus && hierarchyMenuReturnFocus?.isConnected) hierarchyMenuReturnFocus.focus({ preventScroll: true });
    hierarchyMenuReturnFocus = null;
  }

  function hierarchyObjectExists(type, uid) {
    const h = state.hierarchyCache || {};
    const rows = type === "book" ? h.books : type === "chapter" ? h.chapters : type === "scene" ? h.scenes : [];
    const key = type === "book" ? "book_uid" : type === "chapter" ? "chapter_uid" : "scene_uid";
    return Array.isArray(rows) && rows.some(row => row?.[key] === uid);
  }

  function openHierarchyMenu(node, x, y, returnFocus = null) {
    const objectType = node?.dataset?.nodeTarget;
    const objectUid = node?.dataset?.nodeId;
    const branchUid = state.branch;
    if (!branchUid || !["book", "chapter", "scene"].includes(objectType)
      || !objectUid || !hierarchyObjectExists(objectType, objectUid)) return;
    closeHierarchyMenu(false);
    const context = { objectType, objectUid, branchUid, navigationEpoch: state.navigationEpoch };
    const menu = document.createElement("div");
    menu.className = "nf-object-context-menu";
    menu.id = "nfNavigatorContextMenu";
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", mt("navigator.objectActions", "Manuscript item actions"));
    const add = (label, action, value = "") => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "secondary";
      button.textContent = label;
      button.setAttribute("role", "menuitem");
      button.addEventListener("click", () => {
        const saved = hierarchyMenuContext;
        closeHierarchyMenu(false);
        if (!saved || state.branch !== saved.branchUid || state.navigationEpoch !== saved.navigationEpoch
          || !hierarchyObjectExists(saved.objectType, saved.objectUid)) {
          notify(mt("navigator.context.stale", "The branch or item changed. Reopen the menu."), true);
          return;
        }
        if (action === "open") void selectHierarchyTarget(saved.objectType, saved.objectUid);
        else if (action === "add") void addHierarchy(value, saved.objectUid);
        else if (action === "move") void openMoveMenu(saved.objectType, saved.objectUid);
        else if (action === "archive") void changeWritingLifecycle(saved.objectType, saved.objectUid, "archive");
      });
      menu.appendChild(button);
    };
    add(mt("navigator.context.open", "Open / select"), "open");
    if (objectType === "book") {
      add(mt("navigator.nodeTypes.arc", "Arc"), "add", "arc");
      add(mt("navigator.nodeTypes.chapter", "Chapter"), "add", "chapter");
    } else if (objectType === "chapter") {
      add(mt("navigator.nodeTypes.scene", "Scene"), "add", "scene");
    }
    if (objectType === "chapter" || objectType === "scene") add(mt("navigator.move.moveTo", "Move to…"), "move");
    add(mt("navigator.lifecycle.archive", "Archive"), "archive");
    document.body.appendChild(menu);
    hierarchyMenu = menu;
    hierarchyMenuContext = context;
    hierarchyMenuReturnFocus = returnFocus;
    menu.style.position = "fixed";
    menu.style.left = Math.max(8, Math.min(x, window.innerWidth - 220)) + "px";
    menu.style.top = Math.max(8, Math.min(y, window.innerHeight - 180)) + "px";
    const onKey = event => {
      if (event.key === "Escape") { event.preventDefault(); closeHierarchyMenu(); return; }
      if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key) || !hierarchyMenu) return;
      const items = [...hierarchyMenu.querySelectorAll('[role="menuitem"]:not(:disabled)')];
      if (!items.length) return;
      event.preventDefault();
      const current = items.indexOf(document.activeElement);
      const next = event.key === "Home" ? 0 : event.key === "End" ? items.length - 1
        : (current + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items[next].focus();
    };
    const onPointer = event => { if (hierarchyMenu && !hierarchyMenu.contains(event.target)) closeHierarchyMenu(false); };
    const onDismiss = () => closeHierarchyMenu(false);
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onPointer, true);
    document.addEventListener("scroll", onDismiss, true);
    window.addEventListener("blur", onDismiss);
    window.addEventListener("resize", onDismiss);
    hierarchyMenuCleanup = () => {
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("pointerdown", onPointer, true);
      document.removeEventListener("scroll", onDismiss, true);
      window.removeEventListener("blur", onDismiss);
      window.removeEventListener("resize", onDismiss);
    };
    menu.querySelector('[role="menuitem"]')?.focus();
  }

  function bindHierarchyObjectMenu() {
    if (hierarchyMenuBound) return;
    const root = $("hierarchy");
    if (!root) return;
    hierarchyMenuBound = true;
    root.addEventListener("contextmenu", event => {
      const node = event.target.closest?.("[data-node-target][data-node-id]");
      if (!node || !root.contains(node) || !["book", "chapter", "scene"].includes(node.dataset.nodeTarget)) return;
      event.preventDefault();
      event.stopPropagation();
      openHierarchyMenu(node, event.clientX, event.clientY);
    });
    root.addEventListener("keydown", event => {
      if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
      const node = event.target.closest?.("[data-node-target][data-node-id]");
      if (!node || !root.contains(node) || !["book", "chapter", "scene"].includes(node.dataset.nodeTarget)) return;
      event.preventDefault();
      const rect = node.getBoundingClientRect();
      openHierarchyMenu(node, rect.left + Math.min(24, rect.width / 2), rect.top + Math.min(24, rect.height / 2), event.target);
    });
  }

  async function loadHierarchy() {
    const loadSeq = ++hierarchyLoadSeq;
    if (!state.branch) {
      $("hierarchy").innerHTML = "";
      const statsHost = $("navigatorStats");
      if (statsHost) { statsHost.textContent = ""; statsHost.hidden = true; delete statsHost.dataset.status; }
      return;
    }
    const branchSnapshot = state.branch;
    const d = await api("/api/hierarchy?branch_uid=" + encodeURIComponent(branchSnapshot));
    if (loadSeq !== hierarchyLoadSeq || state.branch !== branchSnapshot) return;
    const rawHierarchy = d?.hierarchy && typeof d.hierarchy === "object" ? d.hierarchy : {};
    // API fixtures and older/partial databases may omit collections or return
    // null. Keep the renderer's internal hierarchy shape iterable at all times.
    const h = {
      ...rawHierarchy,
      series: Array.isArray(rawHierarchy.series) ? rawHierarchy.series : [],
      books: Array.isArray(rawHierarchy.books) ? rawHierarchy.books : [],
      arcs: Array.isArray(rawHierarchy.arcs) ? rawHierarchy.arcs : [],
      chapters: Array.isArray(rawHierarchy.chapters) ? rawHierarchy.chapters : [],
      scenes: Array.isArray(rawHierarchy.scenes) ? rawHierarchy.scenes : [],
      archived: Array.isArray(rawHierarchy.archived) ? rawHierarchy.archived : [],
    };
    state.hierarchyCache = h;
    const add = (type, id) => '<button class="secondary icon-btn" data-add="' + type + '" data-parent="' + esc(id) + '" title="' + esc(window.NF_I18N?.t('navigator.addNodeHint', {type: type}) || ('Add a ' + type + ' under this parent')) + '" aria-label="' + esc(window.NF_I18N?.t('navigator.addNodeHint', {type: type}) || ('Add a ' + type + ' under this parent')) + '"><span aria-hidden="true">+</span></button>';
    const nodeTypeLabel = (type) => {
      const key = "navigator.nodeTypes." + type;
      const label = window.NF_I18N?.t(key);
      return label && label !== key ? label : type;
    };
    const unsavedMarker = (type, uid) => (state.targetType === type && state.targetUid === uid && state.editorDirty)
      ? '<span class="pill unsaved" title="' + esc(window.NF_I18N?.t("editor.unsaved") || "Unsaved changes") + '">● ' + esc(window.NF_I18N?.t("editor.unsaved") || "Unsaved") + '</span>' : '';
    // The container is a plain group (no role="button"): being a button while
    // containing real <button> children broke AT semantics — the aria-label
    // replaced the whole subtree, losing type pill, unsaved marker and the
    // nested actions. The title is its own button that selects the node.
    // Phase 8 slice 8.1: only Chapter/Scene nodes are movable. data-move-parent
    // / data-move-index carry the author-visible position within the parent
    // (chapter_number/order_index order from the payload), which is exactly the
    // new_index contract of POST /api/writing/save action="move".
    const treeLevel = { project: 1, series: 2, book: 2, arc: 3, chapter: 3, scene: 4 };
    const chapterIndexByUid = {};
    const sceneIndexByUid = {};
    const chaptersByBook = new Map();
    const scenesByChapter = new Map();
    const groupPush = (map, key, value) => { if (!map.has(key)) map.set(key, []); map.get(key).push(value); };
    for (const c of h.chapters || []) groupPush(chaptersByBook, c.book_uid, c);
    for (const s of h.scenes || []) groupPush(scenesByChapter, s.chapter_uid, s);
    for (const list of chaptersByBook.values()) list.forEach((c, i) => { chapterIndexByUid[c.chapter_uid] = i; });
    for (const list of scenesByChapter.values()) list.forEach((s, i) => { sceneIndexByUid[s.scene_uid] = i; });
    const moveBtns = (type, uid, index, count) => {
      const lbl = (k, fb) => { const v = window.NF_I18N?.t(k); return v && v !== k ? v : fb; };
      return '<button type="button" class="secondary node-move-btn" data-move-up="' + esc(type) + '" data-move-id="' + esc(uid) + '"' + (index == null || index === 0 ? " disabled" : "") + ' aria-label="' + esc(lbl("navigator.move.up", "Move up")) + '" title="' + esc(lbl("navigator.move.up", "Move up")) + '"><span aria-hidden="true">↑</span></button>'
        + '<button type="button" class="secondary node-move-btn" data-move-down="' + esc(type) + '" data-move-id="' + esc(uid) + '"' + (index == null || index >= count - 1 ? " disabled" : "") + ' aria-label="' + esc(lbl("navigator.move.down", "Move down")) + '" title="' + esc(lbl("navigator.move.down", "Move down")) + '"><span aria-hidden="true">↓</span></button>'
        + '<button type="button" class="secondary node-move-btn" data-move-to="' + esc(type) + '" data-move-id="' + esc(uid) + '" aria-label="' + esc(lbl("navigator.move.moveTo", "Move to…")) + '" title="' + esc(lbl("navigator.move.moveTo", "Move to…")) + '"><span aria-hidden="true">⇄</span></button>';
    };
    const node = (type, title, actions, uid, parentUid = "", moveIndex = null) => {
      const movable = type === "chapter" || type === "scene";
      const archivable = type === "book" || type === "chapter" || type === "scene";
      if (archivable) actions += '<button type="button" class="secondary" data-lifecycle-action="archive" data-lifecycle-type="' + esc(type) + '" data-lifecycle-id="' + esc(uid) + '">' + esc(mt("navigator.lifecycle.archive", "Archive")) + '</button>';
      return '<div class="item hierarchy-node' + (state.targetType === type && state.targetUid === uid ? " active" : "")
        + '" role="treeitem" aria-level="' + (treeLevel[type] || 1) + '" aria-selected="' + String(state.targetType === type && state.targetUid === uid) + '"'
        + ' data-node-target="' + esc(type) + '" data-node-id="' + esc(uid) + '"'
        + (movable ? ' draggable="true" data-move-type="' + esc(type) + '" data-move-uid="' + esc(uid) + '" data-move-parent="' + esc(parentUid) + '" data-move-index="' + String(moveIndex ?? "") + '" aria-label="' + esc(mt("navigator.move.dragHint", "Drag to reorder, or use the move buttons") + " · " + title) + '"' : "")
        + '><div class="topline"><button type="button" class="node-title" data-node-select="' + esc(type) + '" data-node-select-id="' + esc(uid) + '">' + esc(title) + '</button><span class="pill">' + esc(nodeTypeLabel(type)) + '</span>' + unsavedMarker(type, uid) + (["book", "chapter", "scene"].includes(type) ? '<span class="node-metrics" data-node-metrics-type="' + esc(type) + '" data-node-metrics-uid="' + esc(uid) + '" aria-live="off"></span>' : '') + '</div><div class="toolbar">' + actions + '</div></div>';
    };
    let out = "";
    if (!h.project) {
      out = '<div class="empty">' + (window.NF_I18N?.t("navigator.noProjectYet") || "No Project yet.") + '</div><button data-add="project" data-parent="">' + (window.NF_I18N?.t("navigator.createProject") || "Create Project") + '</button>';
    } else {
      out += node("project", h.project.title, add("series", h.project.project_uid) + add("book", h.project.project_uid), h.project.project_uid);
      for (const s of h.series) out += node("series", s.title, add("book", s.series_uid), s.series_uid);
      for (const b of h.books) out += node("book", b.title, '<button type="button" class="secondary book-goal-btn" data-book-goal="' + esc(b.book_uid) + '" aria-label="' + esc(mt("navigator.bookProgress.setGoal", "Set book word goal")) + '" title="' + esc(mt("navigator.bookProgress.setGoal", "Set book word goal")) + '">' + esc(mt("navigator.bookProgress.goalButton", "Goal")) + '</button>' + add("arc", b.book_uid) + add("chapter", b.book_uid), b.book_uid);
      for (const a of h.arcs) out += node("arc", a.title, add("chapter", a.arc_uid), a.arc_uid);
      for (const c of h.chapters) out += node("chapter", (window.NF_I18N?.t("navigator.chapterLabel") || "Chapter") + " " + c.chapter_number + " · " + c.title, moveBtns("chapter", c.chapter_uid, chapterIndexByUid[c.chapter_uid], (chaptersByBook.get(c.book_uid) || []).length) + '<button class="secondary" data-target="chapter" data-id="' + esc(c.chapter_uid) + '">' + (window.NF_I18N?.t("navigator.writeInChapter") || "Write in chapter") + '</button>' + add("scene", c.chapter_uid), c.chapter_uid, c.book_uid, chapterIndexByUid[c.chapter_uid]);
      for (const s of h.scenes) out += node("scene", (window.NF_I18N?.t("navigator.sceneLabel") || "Scene") + " " + s.scene_number + " · " + s.title, moveBtns("scene", s.scene_uid, sceneIndexByUid[s.scene_uid], (scenesByChapter.get(s.chapter_uid) || []).length) + '<button class="secondary" data-target="scene" data-id="' + esc(s.scene_uid) + '">' + (window.NF_I18N?.t("navigator.writeInScene") || "Write in scene") + '</button>', s.scene_uid, s.chapter_uid, sceneIndexByUid[s.scene_uid]);
    }
    if (h.archived.length) {
      out += '<section class="navigator-archived" role="group" aria-label="' + esc(mt("navigator.lifecycle.archivedSection", "Archived in this branch")) + '"><strong>' + esc(mt("navigator.lifecycle.archivedSection", "Archived in this branch")) + '</strong>';
      for (const item of h.archived) {
        if (!["book", "chapter", "scene"].includes(item.object_type)) continue;
        const uid = item.object_type === "book" ? item.book_uid : item.object_type === "chapter" ? item.chapter_uid : item.scene_uid;
        if (!uid) continue;
        const label = item.object_type === "book"
          ? mt("navigator.nodeTypes.book", "Book") + " · " + item.title
          : item.object_type === "chapter"
            ? mt("navigator.chapterLabel", "Chapter") + " " + item.chapter_number + " · " + item.title
            : mt("navigator.sceneLabel", "Scene") + " " + item.scene_number + " · " + item.title;
        const level = item.object_type === "book" ? "2" : item.object_type === "chapter" ? "3" : "4";
        out += '<div class="navigator-archived-item" role="treeitem" aria-level="' + level + '"><span>' + esc(label) + '</span><button type="button" class="secondary" data-lifecycle-action="restore" data-lifecycle-type="' + esc(item.object_type) + '" data-lifecycle-id="' + esc(uid) + '">' + esc(mt("navigator.lifecycle.restore", "Restore")) + '</button></div>';
      }
      out += '</section>';
    }
    $("hierarchy").innerHTML = out;
    $("hierarchy").setAttribute("role", "tree");
    $("hierarchy").setAttribute("aria-label", window.NF_I18N?.t("navigator.hierarchy.title") || "Manuscript hierarchy");
    bindHierarchyObjectMenu();
    renderBreadcrumb();
    bindMoveControls($("hierarchy"));
    $("hierarchy").querySelectorAll("[data-add]").forEach(b => b.onclick = () => addHierarchy(b.dataset.add, b.dataset.parent));
    $("hierarchy").querySelectorAll("[data-book-goal]").forEach(b => b.onclick = () => setBookGoal(branchSnapshot, b.dataset.bookGoal));
    $("hierarchy").querySelectorAll("[data-lifecycle-action]").forEach(b => { b.onclick = () => changeWritingLifecycle(b.dataset.lifecycleType, b.dataset.lifecycleId, b.dataset.lifecycleAction); });
    $$("[data-target]", $("hierarchy")).forEach(b => b.onclick = () => selectHierarchyTarget(b.dataset.target, b.dataset.id));
    $$("[data-node-select]", $("hierarchy")).forEach(b => b.onclick = () => selectHierarchyTarget(b.dataset.nodeSelect, b.dataset.nodeSelectId));
    // Mouse convenience: clicking the node body (not a button) also selects
    // it; keyboard users tab to the title button — no fake button role.
    $$("[data-node-target]", $("hierarchy")).forEach(n => {
      n.onclick = (ev) => { if (!ev.target.closest("button")) selectHierarchyTarget(n.dataset.nodeTarget, n.dataset.nodeId); };
    });
    // Branch-scoped manuscript volume is a read-only preview over accepted text.
    // Guard the async response so a rapid branch switch cannot paint stale totals.
    void loadNavigatorStats(branchSnapshot);
  }

  function bookGoalStorageKey(branchUid, bookUid) {
    return "nf.book-progress.goal.v1:" + encodeURIComponent(String(branchUid)) + ":" + encodeURIComponent(String(bookUid));
  }

  function readBookGoal(branchUid, bookUid) {
    try {
      const value = Number(window.localStorage.getItem(bookGoalStorageKey(branchUid, bookUid)));
      return Number.isSafeInteger(value) && value > 0 ? value : 0;
    } catch (_) { return 0; }
  }

  async function setBookGoal(branchUid, bookUid) {
    if (!branchUid || !bookUid || state.branch !== branchUid) return;
    const current = readBookGoal(branchUid, bookUid);
    const answer = await askText({
      title: mt("navigator.bookProgress.goalTitle", "Book word goal"),
      message: mt("navigator.bookProgress.goalMessage", "Set a target number of accepted manuscript words for this book. Enter 0 to clear the goal."),
      label: mt("navigator.bookProgress.goalLabel", "Target words"),
      initial: current ? String(current) : "50000",
    });
    if (answer == null || state.branch !== branchUid) return;
    // A delayed dialog must not write a goal for a book that was removed or
    // became unavailable while the prompt was open.
    if (!(state.hierarchyCache?.books || []).some(book => book.book_uid === bookUid)) {
      notify(mt("navigator.bookProgress.bookUnavailable", "This book is no longer available in the active branch."), true);
      return;
    }
    const raw = String(answer).trim();
    const parsed = Number(raw);
    if (!/^\d+$/.test(raw) || !Number.isSafeInteger(parsed) || parsed < 0 || parsed > 100000000) {
      notify(mt("navigator.bookProgress.invalidGoal", "Enter a whole number from 0 to 100,000,000."), true);
      return;
    }
    try {
      const key = bookGoalStorageKey(branchUid, bookUid);
      if (parsed === 0) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, String(parsed));
      await loadHierarchy();
      notify(parsed === 0 ? mt("navigator.bookProgress.cleared", "Book goal cleared.") : mt("navigator.bookProgress.saved", "Book goal saved."));
    } catch (error) {
      notify(mt("navigator.bookProgress.storageError", "Could not save this book goal in this browser.") + " " + String(error?.message || error), true);
    }
  }

  async function loadNavigatorStats(branchSnapshot) {
    const host = $("navigatorStats");
    if (!host) return;
    if (!branchSnapshot) { host.textContent = ""; host.hidden = true; return; }
    host.hidden = false;
    host.textContent = mt("navigator.export.statsLoading", "Loading accepted-text statistics…");
    try {
      const response = await api("/api/stats/manuscript?branch_uid=" + encodeURIComponent(branchSnapshot));
      if (state.branch !== branchSnapshot || state.hierarchyCache == null) return;
      const stats = response?.stats;
      const totals = stats?.totals;
      if (!totals || !Array.isArray(stats.chapters)) throw new Error("Statistics response is incomplete");
      const chapterStats = new Map(stats.chapters.map(chapter => [String(chapter.chapter_uid), chapter]));
      const sceneStats = new Map();
      const bookStats = new Map((state.hierarchyCache.books || []).map(book => [String(book.book_uid), { words: 0, scenes: 0, accepted: 0 }]));
      for (const chapter of stats.chapters) {
        const bookUid = String(chapter.book_uid || "");
        if (!bookStats.has(bookUid)) bookStats.set(bookUid, { words: 0, scenes: 0, accepted: 0 });
        const book = bookStats.get(bookUid);
        book.words += Number(chapter.words) || 0;
        for (const scene of Array.isArray(chapter.scenes) ? chapter.scenes : []) {
          const item = { words: Number(scene.words) || 0, accepted: !!scene.has_accepted };
          sceneStats.set(String(scene.scene_uid), item);
          book.scenes += 1;
          if (item.accepted) book.accepted += 1;
        }
      }
      const renderNodeMetric = (slot, words, scenes, accepted) => {
        const count = Number(scenes) || 0;
        const done = Number(accepted) || 0;
        const statusKey = count > 0 && done === count ? "complete" : done > 0 ? "partial" : "empty";
        const statusLabel = statusKey === "complete" ? "All scenes accepted" : statusKey === "partial" ? "Some scenes accepted" : "No accepted scene text";
        const wordsLabel = mt("navigator.nodeMetrics.words", "{words} words").replace("{words}", String(Number(words) || 0));
        const label = statusLabel + " · " + wordsLabel + (count ? " · " + done + "/" + count : "");
        slot.dataset.status = statusKey;
        slot.title = label;
        slot.setAttribute("aria-label", label);
        slot.innerHTML = '<span class="node-status-dot" aria-hidden="true"></span><span class="node-metrics-text">' + esc(wordsLabel) + (count > 0 ? ' · ' + done + '/' + count : '') + '</span>';
      };
      $("hierarchy").querySelectorAll(".node-metrics[data-node-metrics-type]").forEach(slot => {
        const type = slot.dataset.nodeMetricsType;
        const uid = slot.dataset.nodeMetricsUid;
        if (type === "scene") {
          const item = sceneStats.get(String(uid));
          if (item) renderNodeMetric(slot, item.words, 1, item.accepted ? 1 : 0);
        } else if (type === "chapter") {
          const item = chapterStats.get(String(uid));
          if (item) renderNodeMetric(slot, item.words, (item.scenes || []).length,
            (item.scenes || []).filter(scene => scene.has_accepted).length);
        } else if (type === "book") {
          const item = bookStats.get(String(uid));
          if (item) {
            renderNodeMetric(slot, item.words, item.scenes, item.accepted);
            const goal = readBookGoal(branchSnapshot, uid);
            if (goal > 0) {
              const percent = Math.min(100, Math.round((item.words / goal) * 100));
              const progressLabel = mt("navigator.bookProgress.progressLabel", "{words} / {goal} accepted words · {percent}%")
                .replace("{words}", String(item.words)).replace("{goal}", String(goal)).replace("{percent}", String(percent));
              slot.insertAdjacentHTML("beforeend", '<div class="book-progress" role="group" aria-label="' + esc(mt("navigator.bookProgress.title", "Book progress")) + '"><div class="book-progress-label">' + esc(progressLabel) + '</div><progress max="' + String(goal) + '" value="' + String(Math.min(item.words, goal)) + '" aria-label="' + esc(progressLabel) + '"></progress></div>');
            }
          }
        }
      });
      const line = mt("navigator.export.statsTotalsLine", "{words} words · {sentences} sentences · {accepted}/{scenes} scenes accepted · {gaps} gaps");
      host.textContent = line.replace(/\{(words|sentences|accepted|scenes|gaps)\}/g, (_, key) => String(Number(totals[key === "accepted" ? "accepted_scenes" : key === "scenes" ? "scenes" : key === "gaps" ? "gap_scenes" : key]) || 0));
      host.title = mt("navigator.export.statsSubtitle", "Accepted text · compile gaps");
      host.dataset.status = Number(totals.gap_scenes) > 0 ? "gaps" : "complete";
    } catch (error) {
      if (state.branch !== branchSnapshot) return;
      host.textContent = mt("navigator.export.statsUnavailable", "Accepted-text statistics unavailable");
      host.title = String(error?.message || error);
      host.dataset.status = "unavailable";
    }
  }

  function moveDropAllowed(drag, target) {
    if (!drag || !target) return null;
    if (drag.objectType !== target.targetType) return null;
    if (drag.objectUid === target.targetUid) return null;
    const targetParent = target.targetType === "chapter" ? (state.hierarchyCache?.chapters || []).find(c => c.chapter_uid === target.targetUid)?.book_uid
      : (state.hierarchyCache?.scenes || []).find(s => s.scene_uid === target.targetUid)?.chapter_uid;
    if (!targetParent) return null;
    let index = target.targetIndex;
    if (target.dropZone === "after") index += 1;
    if (drag.parentUid === targetParent && drag.index < index) index -= 1;
    return { parentUid: targetParent, index: Math.max(0, index) };
  }
  function clearDropMarks(root) {
    root.querySelectorAll(".drop-before,.drop-after,.drop-inside,.drop-allowed").forEach(el => el.classList.remove("drop-before", "drop-after", "drop-inside", "drop-allowed"));
  }
  function markAllowedZones(root, drag) {
    clearDropMarks(root);
    if (!drag) return;
    root.querySelectorAll("[data-move-type]").forEach(el => {
      if (el.dataset.moveType !== drag.objectType || el.dataset.moveUid === drag.objectUid) return;
      el.classList.add("drop-allowed");
    });
  }
  function resolveDropTarget(el, ev) {
    if (!el || !el.dataset.moveUid) return null;
    const rect = el.getBoundingClientRect();
    const y = ev.clientY - rect.top;
    const zone = y < rect.height * 0.3 ? "before" : (y > rect.height * 0.7 ? "after" : "inside");
    return { targetType: el.dataset.moveType, targetUid: el.dataset.moveUid, targetIndex: Number(el.dataset.moveIndex) || 0, dropZone: zone };
  }

  async function openMoveMenu(objectType, objectUid) {
    const branchSnapshot = state.branch;
    const navigationEpoch = state.navigationEpoch;
    const dlg = $("moveNodeDialog");
    if (!dlg || typeof dlg.showModal !== "function") { notify(mt("navigator.move.unavailable", "Move menu unavailable"), true); return; }
    const src = moveLoc(objectType, objectUid);
    if (!src) return;
    const parentSelect = $("moveNodeParent");
    const posSelect = $("moveNodePosition");
    parentSelect.replaceChildren();
    const parents = objectType === "chapter" ? moveParents("book") : moveParents("chapter");
    for (const p of parents) {
      const opt = document.createElement("option");
      opt.value = objectType === "chapter" ? p.book_uid : p.chapter_uid;
      opt.textContent = p.title || opt.value;
      parentSelect.appendChild(opt);
    }
    parentSelect.value = src.parentUid;
    const fillPositions = () => {
      posSelect.replaceChildren();
      const siblings = moveSiblings(objectType, parentSelect.value);
      const sameParent = src.parentUid === parentSelect.value;
      const count = siblings.length + (sameParent ? 0 : 1);
      for (let i = 0; i < count; i++) {
        const opt = document.createElement("option");
        opt.value = String(i);
        opt.textContent = mt("navigator.move.position", "Position {position}", { position: i + 1 });
        posSelect.appendChild(opt);
      }
      posSelect.value = String(sameParent ? src.index : 0);
    };
    fillPositions();
    parentSelect.onchange = fillPositions;
    $("moveNodeTitle").textContent = mt("navigator.move.menuTitle", "Move node");
    $("moveNodeMessage").textContent = mt("navigator.move.menuMessage", "Choose the new parent and position for “{title}”.", { title: src.title });
    $("moveNodeParentLabel").textContent = mt("navigator.move.parent", "Parent");
    $("moveNodePositionLabel").textContent = mt("navigator.move.positionLabel", "Position");
    $("moveNodeOk").textContent = mt("navigator.move.confirm", "Move");
    $("moveNodeCancel").textContent = window.NF_I18N?.t("common.cancel") || "Cancel";
    const form = $("moveNodeForm");
    const onSubmit = async (ev) => {
      ev.preventDefault();
      form.removeEventListener("submit", onSubmit);
      dlg.close("ok");
      if (!branchSnapshot || state.branch !== branchSnapshot || state.navigationEpoch !== navigationEpoch || !moveLoc(objectType, objectUid)) {
        notify(mt("navigator.move.stale", "The branch or item changed. Reopen the Move dialog."), true);
        return;
      }
      await requestMove(objectType, objectUid, parentSelect.value, Number(posSelect.value) || 0);
    };
    const onCancel = () => { form.removeEventListener("submit", onSubmit); };
    $("moveNodeCancel").onclick = () => dlg.close("cancel");
    form.addEventListener("submit", onSubmit);
    dlg.addEventListener("close", onCancel, { once: true });
    dlg.showModal();
    parentSelect.focus();
  }

  function bindMoveControls(root) {
    if (!root) return;
    root.querySelectorAll("[data-move-up]").forEach(b => b.addEventListener("click", ev => {
      ev.stopPropagation();
      const loc = moveLoc(b.dataset.moveUp, b.dataset.moveId);
      if (loc) void requestMove(b.dataset.moveUp, b.dataset.moveId, loc.parentUid, loc.index - 1);
    }));
    root.querySelectorAll("[data-move-down]").forEach(b => b.addEventListener("click", ev => {
      ev.stopPropagation();
      const loc = moveLoc(b.dataset.moveDown, b.dataset.moveId);
      if (loc) void requestMove(b.dataset.moveDown, b.dataset.moveId, loc.parentUid, loc.index + 1);
    }));
    root.querySelectorAll("[data-move-to]").forEach(b => b.addEventListener("click", ev => {
      ev.stopPropagation();
      void openMoveMenu(b.dataset.moveTo, b.dataset.moveId);
    }));
    root.querySelectorAll("[data-move-type]").forEach(el => {
      el.addEventListener("dragstart", ev => {
        if (moveInFlight) { ev.preventDefault(); return; }
        moveDrag = { objectType: el.dataset.moveType, objectUid: el.dataset.moveUid, parentUid: el.dataset.moveParent, index: Number(el.dataset.moveIndex) || 0 };
        try {
          ev.dataTransfer.setData("text/plain", el.dataset.moveUid);
          ev.dataTransfer.effectAllowed = "move";
        } catch { /* in-memory state rules */ }
        el.classList.add("dragging");
        markAllowedZones(root, moveDrag);
      });
      el.addEventListener("dragend", () => {
        el.classList.remove("dragging");
        moveDrag = null;
        clearDropMarks(root);
      });
      el.addEventListener("dragover", ev => {
        if (!moveDrag) return;
        const target = resolveDropTarget(el, ev);
        const allowed = moveDropAllowed(moveDrag, target);
        if (!allowed) { el.classList.remove("drop-before", "drop-after", "drop-inside"); return; }
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "move";
        el.classList.toggle("drop-before", target.dropZone === "before");
        el.classList.toggle("drop-after", target.dropZone === "after");
        el.classList.toggle("drop-inside", target.dropZone === "inside");
      });
      el.addEventListener("dragleave", () => el.classList.remove("drop-before", "drop-after", "drop-inside"));
      el.addEventListener("drop", ev => {
        ev.preventDefault();
        const drag = moveDrag;
        moveDrag = null;
        clearDropMarks(root);
        el.classList.remove("dragging");
        const allowed = drag ? moveDropAllowed(drag, resolveDropTarget(el, ev)) : null;
        if (!allowed) return;
        void requestMove(drag.objectType, drag.objectUid, allowed.parentUid, allowed.index);
      });
    });
  }

  async function addHierarchy(type, parent) {
    try {
      if (!state.branch) throw new Error(window.NF_I18N?.t("navigator.selectBranchFirst") || "Select a branch first");
      const branchSnapshot = state.branch;
      const nodeTypeKey = "navigator.nodeTypes." + type;
      const nodeTypeLabel = window.NF_I18N?.t(nodeTypeKey);
      const typeLabel = nodeTypeLabel && nodeTypeLabel !== nodeTypeKey ? nodeTypeLabel : type;
      const title = await deps.askText({
        title: window.NF_I18N?.t("navigator.addNode"),
        message: (window.NF_I18N?.t("navigator.nameFor") || "Name for") + " " + typeLabel + ":",
        label: window.NF_I18N?.t("navigator.nodeName"),
      });
      if (!title || !title.trim() || state.branch !== branchSnapshot) return;
      await api("/api/hierarchy", { branch_uid: branchSnapshot, object_type: type, parent_uid: parent || null, title: title.trim() });
      if (state.branch === branchSnapshot) await loadHierarchy();
      const createdTypeKey = "navigator.nodeTypes." + type;
      const createdType = window.NF_I18N?.t(createdTypeKey);
      const createdLabel = createdType && createdType !== createdTypeKey ? createdType : type;
      const created = window.NF_I18N?.t("navigator.nodeCreated", {type: createdLabel});
      notify(created && created !== "navigator.nodeCreated" ? created : createdLabel + " created");
    } catch (e) {
      notify(e.message, true);
    }
  }

  async function selectHierarchyTarget(type, uid) {
    const isTargetChanged = type !== state.targetType || uid !== state.targetUid;
    if (isTargetChanged && !(await confirmDiscardUnsaved())) {
      // Revert branch selector if needed
      if ($("branchSelector")) $("branchSelector").value = state.branch || "";
      return;
    }

    let navigationEpoch = state.navigationEpoch;
    if (isTargetChanged) {
      navigationEpoch = advanceNavigationContext(state);
      await cancelActiveRoleForNavigation();
      if (state.navigationEpoch !== navigationEpoch) return;
    }

    state.targetType = type;
    state.targetUid = uid;
    state.documentUid = null;
    state.editorDirty = false;
    state.editorOriginalContent = "";
    saveUIPrefs();
    clearEditorSelection();
    clearTargetDetails();
    setEditorContent("");
    updateEditorWordCount();
    renderTarget();
    // Clear diff output immediately
    if ($("diffOutput")) $("diffOutput").innerHTML = '<div class="empty">' + (window.NF_I18N?.t("editor.selectTwoVersions") || "Select two versions") + '</div>';
    if ($("draftCount")) $("draftCount").textContent = "";

    await loadDrafts();
    if (state.navigationEpoch !== navigationEpoch) return;
    if (typeof attemptRestoreEditorBuffer === "function") {
      await attemptRestoreEditorBuffer({ branch: state.branch, targetType: state.targetType, targetUid: state.targetUid, epoch: navigationEpoch });
      if (state.navigationEpoch !== navigationEpoch) return;
      renderTarget();
    }
    await loadDetails();
    if (state.navigationEpoch !== navigationEpoch) return;
    if (state.writingView === "timeline") await loadChapterBoard();
    if (state.writingView === "corkboard" && typeof loadCorkboard === "function") await loadCorkboard();
if (state.writingView === "plotgrid" && typeof loadPlotGrid === "function") await loadPlotGrid();
    if (state.writingView === "branchgraph" && typeof loadBranchGraph === "function") await loadBranchGraph();
  }

  async function loadDocuments() {
    if (!state.branch) { $("documents").innerHTML = ""; return; }
    const branchSnapshot = state.branch;
    const d = await api("/api/documents?branch_uid=" + encodeURIComponent(branchSnapshot));
    if (state.branch !== branchSnapshot) return;
    // Duplicate titles (several "Untitled manuscript") are told apart by
    // updated date + short UID tail; the section heading already says Freeform.
    const docMeta = (x) => {
      const bits = [];
      const stamp = x.updated_at || x.state_updated_at || x.created_at || "";
      const when = stamp ? (window.NF_I18N?.formatDate?.(stamp) || String(stamp)) : "";
      if (when) bits.push(when);
      const tail = String(x.document_uid || "").replace(/[^A-Za-z0-9]/g, "").slice(-6);
      if (tail) bits.push("…" + tail);
      return bits.join(" · ");
    };
    const docs = Array.isArray(d?.documents) ? d.documents : [];
    $("documents").innerHTML = docs.length
      ? docs.map(x => '<div class="item doc-card' + (state.documentUid === x.document_uid ? " active" : "") + '" data-doc="' + esc(x.document_uid) + '" title="' + esc(x.document_uid) + '"><div class="topline"><b title="' + esc(x.document_uid) + '">' + esc(x.title || (window.NF_I18N?.t("app.untitledManuscript") || "Untitled manuscript")) + '</b></div><p class="muted doc-status">' + esc([(x.status || "").trim(), docMeta(x)].filter(Boolean).join(" · ")) + '</p><button class="secondary doc-copy" type="button" data-copy-doc="' + esc(x.document_uid) + '">' + esc(window.NF_I18N?.t("navigator.copyId") || "Copy ID") + '</button></div>').join("")
      : '<div class="empty">' + (window.NF_I18N?.t("navigator.noFreeformDocuments") || "No Freeform documents in this branch.") + '</div>';
    $$("[data-doc]", $("documents")).forEach(n => n.onclick = () => selectDocument(n.dataset.doc));
    $$("[data-copy-doc]", $("documents")).forEach(n => n.onclick = async (ev) => {
      ev.stopPropagation();
      const uid = n.dataset.copyDoc;
      try {
        await copyTextSafe(uid);
        notify((window.NF_I18N?.t("navigator.copiedId") || "ID copied") + ": " + uid);
      } catch (e) { notify(e.message, true); }
    });
    if (state.documentUid && !docs.some(x => x.document_uid === state.documentUid)) {
      state.documentUid = null;
      state.targetUid = null;
      state.editorDirty = false;
      state.editorOriginalContent = "";
      clearEditorSelection();
      setEditorContent("");
      updateEditorWordCount();
    }
    renderTarget();
    if (state.documentUid) await loadDrafts();
    else if (!state.targetUid) $("drafts").innerHTML = '<div class="empty">' + (window.NF_I18N?.t("navigator.selectDocument") || "Select a document.") + '</div>';
    await loadQuickIdeas();
  }

  async function withQuickIdeaMutation(output, action) {
    if (quickIdeaMutationInFlight) return;
    quickIdeaMutationInFlight = true;
    const controls = [
      ...Array.from(output.querySelectorAll("[data-promote-quick-idea], [data-quick-idea-lifecycle]")),
      $("captureQuickIdea"),
    ].filter(Boolean);
    controls.forEach(control => { control.disabled = true; });
    try {
      await action();
    } finally {
      quickIdeaMutationInFlight = false;
      // The render after a successful mutation may have replaced these nodes;
      // the shared guard still protects newly rendered controls until here.
      controls.forEach(control => { if (control.isConnected) control.disabled = false; });
    }
  }

  async function loadQuickIdeas() {
    const output = $("quickIdeaList");
    if (!output) return;
    const t = (key, fallback, vars) => {
      const value = window.NF_I18N?.t(key, vars);
      return typeof value === "string" && value && value !== key ? value : fallback;
    };
    if (!state.branch) { output.innerHTML = '<div class="empty">' + esc(t("navigator.quickIdeaInbox.empty", "Select a branch to load ideas.")) + '</div>'; return; }
    const branchSnapshot = state.branch;
    try {
      const data = await api("/api/quick-ideas?branch_uid=" + encodeURIComponent(branchSnapshot));
      if (state.branch !== branchSnapshot) return;
      const ideas = Array.isArray(data?.ideas) ? data.ideas : [];
      const render = () => {
        const search = ($("quickIdeaSearch")?.value || "").trim().toLocaleLowerCase();
        const category = $("quickIdeaCategoryFilter")?.value || "";
        const draftStatus = $("quickIdeaStatusFilter")?.value || "";
        const sort = $("quickIdeaSort")?.value || "newest";
        const visible = ideas.filter(item => {
          const meta = item.draft_metadata || {};
          const text = (String(item.title || "") + " " + String(item.content || "")).toLocaleLowerCase();
          return (!search || text.includes(search))
            && (!category || (meta.category || "general") === category)
            && (!draftStatus || item.status === draftStatus);
        }).sort((a, b) => {
          if (sort === "title") return String(a.title || "").localeCompare(String(b.title || ""));
          const delta = Number(a.created_at || 0) - Number(b.created_at || 0);
          return sort === "oldest" ? delta : -delta;
        });
        const count = $("quickIdeaResultCount");
        if (count) count.textContent = t("navigator.quickIdeaInbox.count", visible.length + " of " + ideas.length + " ideas", { shown: visible.length, total: ideas.length });
        output.innerHTML = visible.length ? visible.map(item => {
          const meta = item.draft_metadata || {};
          const linkedType = meta.linked_target_type || "";
          const linkedUid = meta.linked_target_uid || "";
          const promotable = !["rejected", "archived"].includes(item.status);
          const categoryLabel = t("navigator.quickIdeaInbox.cat" + ({general:"General",plot:"Plot",character:"Character",world:"World",dialogue:"Dialogue",research:"Research"}[meta.category || "general"] || "General"), meta.category || "general");
          const statusLabel = t("navigator.quickIdeaInbox.status" + ({candidate:"Candidate",review:"Review",accepted:"Accepted",rejected:"Rejected",archived:"Archived"}[item.status] || "Candidate"), item.status || "candidate");
          return '<article class="item"><div class="topline"><b>' + esc(item.title) + '</b><span class="pill">' +
            esc(categoryLabel) + '</span></div><p>' + esc(item.content) + '</p><p class="muted">' +
            esc(statusLabel) + ' · v' + esc(item.version_no) + ' · ' + esc(item.draft_uid) +
            '</p>' + (linkedType && linkedUid ? '<p class="muted">' + esc(t("navigator.quickIdeaInbox.linked", "Linked {type}: {uid}", {type: linkedType, uid: linkedUid})) + '</p>' : '') +
            (promotable ? '<button type="button" class="secondary" data-promote-quick-idea="' + esc(item.draft_uid) +
            '">' + esc(t("navigator.quickIdeaInbox.promote", "Promote to Scene Note")) + '</button>' : '') +
            (["candidate", "review"].includes(item.status) ? ' <button type="button" class="secondary" data-quick-idea-lifecycle="archive" data-quick-idea-draft="' + esc(item.draft_uid) +
            '">' + esc(t("navigator.quickIdeaInbox.archive", "Archive")) + '</button>' : '') +
            (item.status === "archived" && item.last_lifecycle_action === "archived" ? ' <button type="button" class="secondary" data-quick-idea-lifecycle="restore" data-quick-idea-draft="' + esc(item.draft_uid) +
            '">' + esc(t("navigator.quickIdeaInbox.restore", "Restore")) + '</button>' : '') +
            (!promotable && item.status !== "archived" ? '<span class="muted">' + esc(t("navigator.quickIdeaInbox.notEligible", "Not eligible for promotion")) + '</span>' : '') +
            '</article>';
        }).join("") : '<div class="empty">' + esc(ideas.length ? t("navigator.quickIdeaInbox.emptyFiltered", "No ideas match these filters.") : t("navigator.quickIdeaInbox.emptyInbox", "Your Quick Idea Inbox is empty.")) + '</div>';
        $$("[data-promote-quick-idea]", output).forEach(button => {
          button.onclick = async () => {
            try {
              await withQuickIdeaMutation(output, async () => {
              const sceneUid = ($("quickIdeaSceneUid")?.value || "").trim();
              if (!sceneUid) throw new Error(t("navigator.quickIdeaInbox.enterSceneUid", "Enter the target Scene UID first."));
              const branches = await api("/api/branches");
              const branch = (branches.branches || []).find(x => x.branch_uid === branchSnapshot);
              if (!branch) throw new Error(t("navigator.quickIdeaInbox.branchGone", "Branch no longer exists."));
              const result = await api("/api/quick-ideas", {
                branch_uid: branchSnapshot, action: "promote",
                draft_uid: button.dataset.promoteQuickIdea, scene_uid: sceneUid,
                expected_version: branch.state_version,
              });
              status("quickIdeaStatus", result.result?.duplicate
                ? t("navigator.quickIdeaInbox.duplicate", "This idea was already promoted to that Scene.")
                : t("navigator.quickIdeaInbox.promoted", "Idea copied to Scene Notes; inbox Candidate retained."));
              });
            } catch (error) { status("quickIdeaStatus", error.message, true); }
          };
        });
        $$("[data-quick-idea-lifecycle]", output).forEach(button => {
          button.onclick = async () => {
            try {
              await withQuickIdeaMutation(output, async () => {
              const branches = await api("/api/branches");
              const branch = (branches.branches || []).find(x => x.branch_uid === branchSnapshot);
              if (!branch) throw new Error(t("navigator.quickIdeaInbox.branchGone", "Branch no longer exists."));
              const action = button.dataset.quickIdeaLifecycle;
              const result = await api("/api/quick-ideas", {
                branch_uid: branchSnapshot, action,
                draft_uid: button.dataset.quickIdeaDraft,
                expected_version: branch.state_version,
              });
              const duplicate = !!result.result?.duplicate;
              status("quickIdeaStatus", action === "archive"
                ? t(duplicate ? "navigator.quickIdeaInbox.archiveDuplicate" : "navigator.quickIdeaInbox.archived",
                    duplicate ? "This idea is already archived." : "Idea archived; its Candidate and audit history are retained.")
                : t(duplicate ? "navigator.quickIdeaInbox.restoreDuplicate" : "navigator.quickIdeaInbox.restored",
                    duplicate ? "This idea is already restored." : "Idea restored as a Candidate."));
              if (state.branch === branchSnapshot) await loadQuickIdeas();
              });
            } catch (error) { status("quickIdeaStatus", error.message, true); }
          };
        });
      };
      ["quickIdeaSearch", "quickIdeaCategoryFilter", "quickIdeaStatusFilter", "quickIdeaSort"].forEach(id => {
        const control = $(id);
        if (control) {
          if (control.tagName === "INPUT") control.oninput = render;
          else control.onchange = render;
        }
      });
      render();
    } catch (error) {
      output.textContent = error.message;
    }
    if ($("captureQuickIdea")) {
      $("captureQuickIdea").onclick = async () => {
        try {
          await withQuickIdeaMutation(output, async () => {
          const title = ($("quickIdeaTitle")?.value || "").trim();
          const idea = ($("quickIdeaContent")?.value || "").trim();
          if (!title || !idea) throw new Error(t("navigator.quickIdeaInbox.required", "Enter both an idea title and its content."));
          await api("/api/quick-ideas", {
            branch_uid: branchSnapshot, action: "capture", title, content: idea,
            category: $("quickIdeaCategory")?.value || "general",
            target_type: $("quickIdeaTargetType")?.value || null,
            target_uid: ($("quickIdeaTargetUid")?.value || "").trim() || null,
          });
          if (state.branch !== branchSnapshot) return;
          $("quickIdeaTitle").value = "";
          $("quickIdeaContent").value = "";
          status("quickIdeaStatus", t("navigator.quickIdeaInbox.captured", "Idea captured as an immutable Candidate."));
          await loadQuickIdeas();
          });
        } catch (error) { status("quickIdeaStatus", error.message, true); }
      };
    }
  }

  async function selectDocument(uid) {
    const isTargetChanged = state.targetType !== "freeform" || uid !== state.targetUid;
    if (isTargetChanged && !(await confirmDiscardUnsaved())) {
      if ($("branchSelector")) $("branchSelector").value = state.branch || "";
      return;
    }

    let navigationEpoch = state.navigationEpoch;
    if (isTargetChanged) {
      navigationEpoch = advanceNavigationContext(state);
      await cancelActiveRoleForNavigation();
      if (state.navigationEpoch !== navigationEpoch) return;
    }

    state.documentUid = uid;
    state.targetType = "freeform";
    state.targetUid = uid;
    state.editorDirty = false;
    state.editorOriginalContent = "";
    saveUIPrefs();
    clearEditorSelection();
    clearTargetDetails();
    setEditorContent("");
    updateEditorWordCount();
    renderTarget();
    // Clear diff output immediately
    if ($("diffOutput")) $("diffOutput").innerHTML = '<div class="empty">' + (window.NF_I18N?.t("editor.selectTwoVersions") || "Select two versions") + '</div>';
    if ($("draftCount")) $("draftCount").textContent = "";

    // Selection only moves the active card + loads drafts (no full document
    // list reload). renderTarget() above already pointed the breadcrumb at
    // the card title; here we just sync the active styling locally.
    $$("[data-doc]", $("documents")).forEach(n => n.classList.toggle("active", n.dataset.doc === uid));
    renderBreadcrumb();
    await loadDrafts();
    if (state.navigationEpoch !== navigationEpoch) return;
    if (typeof attemptRestoreEditorBuffer === "function") {
      await attemptRestoreEditorBuffer({ branch: state.branch, targetType: state.targetType, targetUid: state.targetUid, epoch: navigationEpoch });
      if (state.navigationEpoch !== navigationEpoch) return;
      renderTarget();
    }

    const notApplicable = '<div class="empty">' + esc(window.NF_I18N?.t("navigator.freeformNotApplicable") || "Not applicable for a freeform document") + '</div>';
    if ($("detailsStatus")) $("detailsStatus").textContent = window.NF_I18N?.t("navigator.freeformNotApplicable") || "Freeform target — structural metadata is not applicable";
    if ($("notesList")) $("notesList").innerHTML = notApplicable;
    if ($("beatsList")) $("beatsList").innerHTML = notApplicable;
    // Freeform has no structural scene timeline / continuity outputs — say so
    // explicitly instead of leaving blank panels.
    if ($("sceneTimeline")) $("sceneTimeline").innerHTML = notApplicable;
    if ($("locationTimelineOutput")) $("locationTimelineOutput").innerHTML = notApplicable;
    if ($("eventLinksOutput")) $("eventLinksOutput").innerHTML = notApplicable;
    if ($("impactOutput")) $("impactOutput").innerHTML = notApplicable;
    if ($("chapterBoard")) $("chapterBoard").innerHTML = notApplicable;
    if ($("editorialOutput")) $("editorialOutput").innerHTML = notApplicable;
    if ($("auditOutput")) $("auditOutput").innerHTML = notApplicable;
  }

  function renderTarget() {
    const unsavedText = state.editorDirty ? " · " + (window.NF_I18N?.t("editor.unsaved") || "Unsaved") : "";
    $("targetInfo").textContent = state.targetUid ? (window.NF_I18N?.t("navigator.targetSelected", {type: state.targetType}) || (state.targetType + " selected")) + unsavedText : (window.NF_I18N?.t("navigator.noTargetSelected") || "No target selected");
    // #workTitle heads the Generate tab ("Generation"); rewriting it to
    // "Writing workspace" on every target change made the tab lie about
    // its purpose. Its text comes from the static i18n key only.
    const structural = state.targetType === "scene" || state.targetType === "chapter";
    $("loadDetails").disabled = !structural;
    $("saveMetadata").disabled = !structural;
    $("saveOutline").disabled = !structural;
    $("saveTargetCount").disabled = !structural;
    const fieldset = $("sceneDetailsFieldset");
    if (fieldset) fieldset.disabled = !structural;
    const board = $("refreshBoard");
    if (board) board.disabled = !structural;
    const timeline = $("refreshTimeline");
    if (timeline) timeline.disabled = !structural;
    $("sceneExtras").classList.toggle("hidden", state.targetType !== "scene");
    if (typeof deps.updateGenerateEffectiveHint === "function") deps.updateGenerateEffectiveHint(state.targetType);
    renderBreadcrumb();
  }

  // Breadcrumb: Project → Branch → Target. Project title comes from the
  // hierarchy cache populated by loadHierarchy(); document title is read
  // from the documents list DOM.
  function cachedProjectTitle() {
    return (state.hierarchyCache?.project?.title || "").trim();
  }

   function renderBreadcrumb() {
    const bc = $("breadcrumb");
    if (!bc) return;
    const t = (k, fb) => window.NF_I18N?.t(k) || fb;
    const project = cachedProjectTitle() || t("navigator.noProject", "No project yet");
    const projectText = t("navigator.projectLabel", "Project") + ": " + project;
    const branchName = (() => {
      const s = $("branchSelector");
      const o = s?.selectedOptions?.[0];
      return o ? o.textContent.split("·")[0].trim() : "";
    })();
    const branchText = t("navigator.branchLabel", "Branch") + ": " + (state.branch ? (branchName || state.branch) : t("navigator.noBranch", "No branch selected"));

    let target = t("navigator.noTarget", "No target selected");
    if (state.targetUid) {
      if (state.targetType === "freeform") {
        const el = $("documents")?.querySelector('[data-doc="' + CSS.escape(state.targetUid) + '"] b');
        target = el ? el.textContent.trim() : state.targetUid;
      } else {
        const h = state.hierarchyCache || {};
        const pool = state.targetType === "scene" ? [...(h.scenes || [])] : [...(h.chapters || [])];
        const found = pool.find(x => (x.scene_uid || x.chapter_uid) === state.targetUid);
        target = found ? (found.title || state.targetUid) : state.targetUid;
      }
    }

    const makeSpan = (cls, text) => {
      const span = document.createElement("span");
      span.className = cls;
      span.textContent = text;
      return span;
    };

    const nodes = [
      makeSpan("crumb-project", projectText),
      makeSpan("crumb-sep", "›"),
      makeSpan("crumb-branch", branchText),
    ];

    if (state.targetUid) {
      nodes.push(makeSpan("crumb-sep", "›"), makeSpan("crumb-target", target));
    }

    bc.replaceChildren(...nodes);
    bc.title = [projectText, branchText, ...(state.targetUid ? [target] : [])].join("  ›  ");
  }


  // Alt+↑/↓ scene stepping (Phase 7): neighbour scene of the CURRENT chapter
  // by order_index (scene_number then scene_uid break ties deterministically).
  // The hierarchy payload is already branch-scoped and hides tombstoned
  // scenes, so the order here matches the Navigator tree. The actual switch
  // goes through selectHierarchyTarget, which owns the unsaved-buffer
  // confirm, so a declined discard aborts the step with the buffer untouched.
  // Synchronous lookup so the keyboard handler can decide — before any async
  // confirm — whether the keypress is consumed at all, and (at the chapter
  // boundary) announce via "first"/"last" instead of silently scrolling.
  function sortedSiblingScenes() {
    if (state.targetType !== "scene" || !state.targetUid) return null;
    const scenes = state.hierarchyCache?.scenes || [];
    const current = scenes.find(s => s.scene_uid === state.targetUid);
    if (!current) return null;
    const siblings = scenes
      .filter(s => s.chapter_uid === current.chapter_uid)
      .sort((a, b) =>
        (Number(a.order_index) || 0) - (Number(b.order_index) || 0) ||
        (Number(a.scene_number) || 0) - (Number(b.scene_number) || 0) ||
        String(a.scene_uid).localeCompare(String(b.scene_uid)));
    const index = siblings.findIndex(s => s.scene_uid === current.scene_uid);
    return index < 0 ? null : { siblings, index };
  }

  function findSiblingSceneUid(delta) {
    const located = sortedSiblingScenes();
    if (!located) return null;
    return located.siblings[located.index + delta]?.scene_uid || null;
  }

  // "first" when Alt+↑ is pressed on the first scene of the chapter, "last"
  // when Alt+↓ is pressed on the last one; null elsewhere (neighbour exists,
  // no scene target, or the selected scene is absent from the cache). The
  // caller consumes the keypress at a boundary and notifies the author;
  // there is never a wrap-around into another chapter.
  function siblingSceneBoundary(delta) {
    const located = sortedSiblingScenes();
    if (!located) return null;
    const target = located.index + delta;
    if (target >= 0 && target < located.siblings.length) return null;
    return delta < 0 ? "first" : "last";
  }

  async function selectSiblingScene(delta) {
    const uid = findSiblingSceneUid(delta);
    if (!uid) return false;
    const before = state.targetUid;
    await selectHierarchyTarget("scene", uid);
    return state.targetUid === uid && state.targetUid !== before;
  }

  // --- Phase 8 slice 8.1: chapter/scene move (DnD + keyboard/menu) ----------
  // Drag only PROPOSES a move: allowed drop zones are highlighted before the
  // drop, then confirm + audit reason gate the POST. The editor buffer and the
  // current selection are never touched by a move, so a VersionConflict reply
  // rolls the preview back (highlight classes cleared, tree reloaded) without
  // any risk to unsaved text. Alt+↑/↓ scene stepping above is separate and
  // unchanged — it navigates, it does not reorder. (+mt/moveParentType/state
  // are declared beside the deps destructuring above, before loadHierarchy.)
  function moveSiblings(type, parentUid) {
    const h = state.hierarchyCache || {};
    const rows = (type === "chapter" ? h.chapters || [] : h.scenes || [])
      .filter(r => (type === "chapter" ? r.book_uid : r.chapter_uid) === parentUid);
    return rows;
  }
  function moveLoc(type, uid) {
    const h = state.hierarchyCache || {};
    const row = (type === "chapter" ? h.chapters || [] : h.scenes || []).find(r => (type === "chapter" ? r.chapter_uid : r.scene_uid) === uid);
    if (!row) return null;
    const parentUid = type === "chapter" ? row.book_uid : row.chapter_uid;
    const siblings = moveSiblings(type, parentUid);
    const index = siblings.findIndex(r => (type === "chapter" ? r.chapter_uid : r.scene_uid) === uid);
    return index < 0 ? null : { parentUid, index, count: siblings.length, title: row.title || uid };
  }
  function moveNodeTitle(type, uid) {
    const h = state.hierarchyCache || {};
    const pools = { book: h.books || [], chapter: h.chapters || [] };
    const row = (pools[type] || []).find(r => (type === "book" ? r.book_uid : r.chapter_uid) === uid);
    return row ? (row.title || uid) : uid;
  }
  function moveParents(parentType) {
    const h = state.hierarchyCache || {};
    if (parentType === "book") return h.books || [];
    // Scene parents: every chapter in the payload is visible in this branch
    // (tombstoned scenes are filtered server-side; chapters have no hiding),
    // so the payload list IS the legal destination set.
    return h.chapters || [];
  }
  async function moveExpectedVersion() {
    const d = await api("/api/branches");
    const rec = (d.branches || []).find(b => b.branch_uid === state.branch);
    if (!rec) throw new Error(mt("navigator.move.branchGone", "Branch no longer exists"));
    return rec.state_version;
  }
  async function requestMove(objectType, objectUid, newParentUid, newIndex) {
    if (moveInFlight) return false;
    if (!state.branch) { notify(mt("navigator.selectBranchFirst", "Select a branch first"), true); return false; }
    const branchSnapshot = state.branch;
    const navigationEpoch = state.navigationEpoch;
    const src = moveLoc(objectType, objectUid);
    if (!src) return false;
    newIndex = Math.max(0, Math.min(Number(newIndex) || 0, objectType === "scene" || objectType === "chapter" ? moveSiblings(objectType, newParentUid).length : 0));
    if (src.parentUid === newParentUid && src.index === newIndex) {
      notify(mt("navigator.move.alreadyThere", "Already at this position"));
      return false;
    }
    const ok = await askConfirm({
      title: mt("navigator.move.confirmTitle", "Move node?"),
      message: mt("navigator.move.confirmMessage", "Move “{title}” to position {position} in “{parent}”?", { title: src.title, position: newIndex + 1, parent: moveNodeTitle(moveParentType(objectType), newParentUid) }),
      confirmText: mt("navigator.move.confirm", "Move"),
    });
    if (!ok || state.branch !== branchSnapshot || state.navigationEpoch !== navigationEpoch || !moveLoc(objectType, objectUid)) return false;
    const reasonRaw = await askText({
      title: mt("navigator.move.reasonTitle", "Audit reason"),
      label: mt("navigator.move.reasonLabel", "Reason (required)"),
      message: mt("navigator.move.reasonLabel", "Reason (required)"),
      confirmText: mt("navigator.move.confirm", "Move"),
    });
    if (reasonRaw == null || state.branch !== branchSnapshot || state.navigationEpoch !== navigationEpoch || !moveLoc(objectType, objectUid)) return false;
    const reason = String(reasonRaw).trim();
    if (!reason) { notify(mt("navigator.move.reasonRequired", "An audit reason is required."), true); return false; }
    moveInFlight = true;
    try {
      const expected = await moveExpectedVersion();
      if (state.branch !== branchSnapshot || state.navigationEpoch !== navigationEpoch || !moveLoc(objectType, objectUid)) return false;
      const res = await api("/api/writing/save", {
        branch_uid: branchSnapshot, target_type: objectType, target_uid: objectUid,
        expected_version: expected, action: "move",
        new_parent_uid: newParentUid, new_index: newIndex, reason,
      });
      await loadHierarchy();
      await loadBranches();
      if (res?.result && res.result.moved === false) notify(mt("navigator.move.alreadyThere", "Already at this position"));
      else notify(mt("navigator.move.done", "Node moved"));
      return true;
    } catch (e) {
      // Rollback: the drop preview was only CSS highlight classes (cleared by
      // the drop/dragend handlers); reload the authoritative tree. The editor
      // buffer/selection were never touched, so nothing unsaved can be lost.
      if (e?.code === "VersionConflict") {
        notify(mt("navigator.move.conflict", "The manuscript changed elsewhere — the move was rolled back. Your editor text is untouched."), true);
        try { await loadHierarchy(); await loadBranches(); } catch { /* keep the error visible */ }
      } else {
        notify(e.message, true);
      }
      return false;
    } finally {
      moveInFlight = false;
    }
  }

  // Cross-panel navigation used by read-only audits and source receipts.
  if (!window.__nfAuditNavigationBound) {
    window.__nfAuditNavigationBound = true;
    window.addEventListener("novelforge:navigate-target", async (event) => {
      const target = event?.detail || {};
      if (!target.targetUid || !["scene", "chapter", "freeform"].includes(target.targetType)) return;
      if (target.targetType === "freeform") await selectDocument(target.targetUid);
      else await selectHierarchyTarget(target.targetType, target.targetUid);
    });
  }

  return { loadBranches, loadHierarchy, addHierarchy, selectHierarchyTarget, selectSiblingScene, findSiblingSceneUid, siblingSceneBoundary, loadDocuments, loadQuickIdeas, selectDocument, renderTarget, renderBreadcrumb, requestMove, moveLoc, openMoveMenu };
}
