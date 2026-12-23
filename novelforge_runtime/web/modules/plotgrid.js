// modules/plotgrid.js — Phase 8.3 Plot Grid writing view: chapters across,
// story arcs / characters down, built server-side by
// AnalyticsMixin.get_plot_grid (Event Linking + audit_narrative_threads +
// deterministic hanging Chekhov guns + accepted volume). The Story Shape
// sparkline is pure SVG via createElementNS (CSS-variable colors only,
// <title> per point, text fallback when the book has no accepted text).
// This view is read-only: cells/list entries only navigate to a scene.
// All user text reaches the DOM via textContent or SVG text nodes.

const SVGNS = "http://www.w3.org/2000/svg";

export function createPlotGridFeature(deps) {
  const { $, api, state, captureNavigationContext, isNavigationContextCurrent } = deps;

  let loadInFlight = false;
  let loadQueued = false;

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

  function svgEl(tag, attrs) {
    const node = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v));
    return node;
  }

  function setStatus(msg, bad = false) {
    const elStatus = $("plotGridStatus");
    if (elStatus) {
      elStatus.textContent = msg;
      elStatus.classList.toggle("bad", bad);
      elStatus.classList.toggle("good", !bad);
    }
  }

  function sceneLabel(scene) {
    const num = scene?.scene_number != null ? String(scene.scene_number) : "";
    const title = scene?.title || scene?.scene_uid || "";
    return num ? `${num}. ${title}` : title;
  }

  // "Story Shape": accepted words + scene count per chapter (book-shaped
  // order) as a compact SVG strip. Chapters without accepted text keep an
  // honest zero point; with no accepted text anywhere this degrades to a
  // text fallback instead of an empty chart.
  function renderSparkline(container, shape) {
    container.replaceChildren();
    const rows = Array.isArray(shape) ? shape : [];
    const totalWords = rows.reduce((sum, r) => sum + (Number(r?.words) || 0), 0);
    if (!rows.length || totalWords <= 0) {
      container.append(el("div", "empty plotgrid-spark-empty",
        t("app.writingViews.plotgrid.noAccepted", "No accepted text yet.")));
      return;
    }
    const W = 720, H = 64, PAD = 6;
    const maxWords = Math.max(...rows.map(r => Number(r?.words) || 0), 1);
    const maxScenes = Math.max(...rows.map(r => Number(r?.scene_count) || 0), 1);
    const step = rows.length > 1 ? (W - PAD * 2) / (rows.length - 1) : 0;
    const svg = svgEl("svg", {
      viewBox: `0 0 ${W} ${H}`, "class": "plotgrid-spark", role: "img",
      "aria-label": t("app.writingViews.plotgrid.sparkLabel", "Story shape by chapter"),
      preserveAspectRatio: "none",
    });
    const title = svgEl("title");
    title.textContent = t("app.writingViews.plotgrid.sparkLabel", "Story shape by chapter");
    svg.append(title);
    const line = rows.map((r, i) => {
      const x = rows.length === 1 ? W / 2 : PAD + i * step;
      const y = H - 8 - ((Number(r?.words) || 0) / maxWords) * (H - 24);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    if (rows.length > 1) {
      svg.append(svgEl("polyline", {
        points: line, fill: "none", "class": "plotgrid-spark-line",
        "stroke-width": "2", "stroke-linejoin": "round",
      }));
    }
    rows.forEach((r, i) => {
      const x = rows.length === 1 ? W / 2 : PAD + i * step;
      const words = Number(r?.words) || 0;
      const y = H - 8 - (words / maxWords) * (H - 24);
      const scenes = Number(r?.scene_count) || 0;
      const label = t("app.writingViews.plotgrid.sparkPoint",
        "Chapter {number}: {title} — {words} words · {scenes} scenes",
        { number: r?.chapter_number ?? (i + 1), title: r?.chapter_title || r?.chapter_uid || "", words, scenes });
      const g = svgEl("g", {});
      const ptTitle = svgEl("title");
      ptTitle.textContent = label;
      g.append(ptTitle);
      g.append(svgEl("circle", {
        cx: x.toFixed(1), cy: y.toFixed(1), r: words > 0 ? "3.5" : "2.5",
        "class": words > 0 ? "plotgrid-spark-dot" : "plotgrid-spark-zero",
      }));
      if (scenes > 0 && maxScenes > 0) {
        const barH = (scenes / maxScenes) * 10;
        g.append(svgEl("rect", {
          x: (x - 3).toFixed(1), y: (H - 2 - barH).toFixed(1),
          width: "6", height: barH.toFixed(1), "class": "plotgrid-spark-bar",
        }));
      }
      svg.append(g);
    });
    container.append(svg);
    const caption = el("div", "muted plotgrid-spark-caption",
      t("app.writingViews.plotgrid.sparkCaption",
        "Accepted words per chapter · bars = scenes"));
    container.append(caption);
  }

  function hangingByScene(grid) {
    const map = new Map();
    for (const g of grid?.hanging_guns || []) {
      if (!g?.scene_uid) continue;
      if (!map.has(g.scene_uid)) map.set(g.scene_uid, []);
      map.get(g.scene_uid).push(g);
    }
    return map;
  }

  function linkBadge(link, hangingIds) {
    const type = link.link_type || "event_links";
    const symbol = type === "establishes_events" ? "●"
      : type === "requires_events" ? "◆" : "○";
    const word = type === "establishes_events"
      ? t("app.writingViews.plotgrid.establishes", "establishes")
      : type === "requires_events"
        ? t("app.writingViews.plotgrid.requires", "requires")
        : t("app.writingViews.plotgrid.linked", "linked");
    const badge = el("span", "pill plotgrid-badge plotgrid-badge-" + type,
      `${symbol} ${word}: ${link.event_id || ""}`);
    badge.title = badge.textContent;
    badge.dataset.plotEvent = link.event_id || "";
    badge.dataset.plotLinkType = type;
    if (hangingIds.has(link.event_id + "@" + link.scene_uid)) {
      badge.classList.add("plotgrid-badge-hanging");
      badge.title = t("app.writingViews.plotgrid.hangingHint",
        "Hanging Chekhov gun — planted but never paid off yet");
    }
    return badge;
  }

  function sceneButton(scene) {
    const btn = el("button", "secondary plotgrid-scene", sceneLabel(scene));
    btn.type = "button";
    btn.dataset.plotOpen = scene.scene_uid;
    return btn;
  }

  function renderMatrix(container, grid) {
    container.replaceChildren();
    const hierarchy = grid?.hierarchy || {};
    const chapters = hierarchy.chapters || [];
    const scenes = hierarchy.scenes || [];
    const arcs = hierarchy.arcs || [];
    const books = hierarchy.books || [];
    if (!chapters.length) {
      container.append(el("div", "empty",
        t("app.writingViews.plotgrid.emptyBook", "This branch has no chapters yet.")));
      return;
    }
    const arcByUid = new Map(arcs.map(a => [a.arc_uid, a]));
    const hanging = hangingByScene(grid);
    const hangingIds = new Set((grid?.hanging_guns || []).map(g => `${g.event_id}@${g.scene_uid}`));
    const scenesByChapter = new Map();
    for (const scene of scenes) {
      if (!scenesByChapter.has(scene.chapter_uid)) scenesByChapter.set(scene.chapter_uid, []);
      scenesByChapter.get(scene.chapter_uid).push(scene);
    }
    const linksByScene = new Map();
    for (const link of grid?.links || []) {
      if (!link?.scene_uid) continue;
      if (!linksByScene.has(link.scene_uid)) linksByScene.set(link.scene_uid, []);
      linksByScene.get(link.scene_uid).push(link);
    }
    const wrap = el("div", "plotgrid-scroll");
    wrap.tabIndex = 0;
    wrap.setAttribute("aria-label", t("app.writingViews.plotgrid.matrixLabel", "Plot Grid matrix"));
    const table = el("table", "plotgrid-table");
    const head = el("thead");
    const headRow = el("tr");
    headRow.append(el("th", "plotgrid-corner sticky-col",
      t("app.writingViews.plotgrid.axis", "Character / Arc")));
    for (const chapter of chapters) {
      const th = el("th", "plotgrid-chapter-head");
      th.scope = "col";
      th.dataset.plotChapter = chapter.chapter_uid;
      const arc = chapter.arc_uid ? arcByUid.get(chapter.arc_uid) : null;
      const book = books.find(item => item.book_uid === chapter.book_uid);
      th.append(el("span", "plotgrid-chapter-title",
        `${chapter.chapter_number != null ? chapter.chapter_number + ". " : ""}${chapter.title || chapter.chapter_uid}`));
      const meta = [book?.title, arc?.title].filter(Boolean).join(" · ");
      if (meta) th.append(el("span", "muted plotgrid-chapter-meta", meta));
      headRow.append(th);
    }
    head.append(headRow);
    table.append(head);
    const body = el("tbody");
    table.append(body);
    const characters = [...new Set(scenes.map(scene => scene.pov_uid).filter(Boolean))].sort();
    const rows = characters.map(uid => ({ uid, label: uid, matches: scene => scene.pov_uid === uid }));
    rows.push({ uid: "__no_pov__", label: t("app.writingViews.plotgrid.noArc", "No POV assigned"), matches: scene => !scene.pov_uid });
    for (const row of rows) {
      const tr = el("tr");
      const th = el("th", "plotgrid-row-head sticky-col");
      th.scope = "row";
      th.append(el("span", "plotgrid-row-label", row.label));
      tr.append(th);
      let hasAnyScene = false;
      for (const chapter of chapters) {
        const td = el("td", "plotgrid-cell");
        const cellScenes = (scenesByChapter.get(chapter.chapter_uid) || []).filter(row.matches);
        if (cellScenes.length) {
          hasAnyScene = true;
          for (const scene of cellScenes) {
            td.append(sceneButton(scene));
            for (const link of linksByScene.get(scene.scene_uid) || []) td.append(linkBadge(link, hangingIds));
            for (const gun of hanging.get(scene.scene_uid) || []) {
              td.append(el("span", "pill plotgrid-gun",
                t("app.writingViews.plotgrid.gunBadge", "⚠ gun: {id}", { id: gun.event_id || "" })));
            }
          }
        } else {
          td.append(el("span", "muted", "—"));
        }
        tr.append(td);
      }
      if (hasAnyScene) body.append(tr);
    }
    wrap.append(table);
    container.append(wrap);
    container.querySelectorAll("[data-plot-open]").forEach(btn => {
      btn.addEventListener("click", () => {
        void Promise.resolve(deps.openScene?.(btn.dataset.plotOpen))
          .then(() => deps.showEditor?.())
          .catch(() => { /* navigation aborted (e.g. unsaved-buffer guard) */ });
      });
    });
  }


  // Declared scene presence only: Set-based aggregation deduplicates repeated
  // Event Links and the overlap between POV and Event Link signals.
  function buildAppearanceHeatmap(grid) {
    const chapters = Array.isArray(grid?.hierarchy?.chapters) ? grid.hierarchy.chapters : [];
    const scenes = Array.isArray(grid?.hierarchy?.scenes) ? grid.hierarchy.scenes : [];
    const sceneByUid = new Map(scenes.filter(s => s?.scene_uid).map(s => [s.scene_uid, s]));
    const chapterIds = new Set(chapters.map(c => c?.chapter_uid).filter(Boolean));
    const labels = grid?.character_labels && typeof grid.character_labels === "object" ? grid.character_labels : {};
    const rows = new Map();
    const cell = (uid, chapterUid) => {
      if (!rows.has(uid)) rows.set(uid, {uid, label: String(labels[uid] || uid), chapters: new Map()});
      const row = rows.get(uid);
      if (!row.chapters.has(chapterUid)) row.chapters.set(chapterUid, {scenes:new Set(), pov:new Set(), event:new Set()});
      return row.chapters.get(chapterUid);
    };
    for (const scene of scenes) {
      if (!scene?.scene_uid || !chapterIds.has(scene.chapter_uid)) continue;
      const uid = typeof scene.pov_uid === "string" ? scene.pov_uid.trim() : "";
      if (uid) { const c=cell(uid,scene.chapter_uid); c.scenes.add(scene.scene_uid); c.pov.add(scene.scene_uid); }
    }
    for (const link of Array.isArray(grid?.links) ? grid.links : []) {
      const uid = typeof link?.character_uid === "string" ? link.character_uid.trim() : "";
      const scene = sceneByUid.get(link?.scene_uid);
      if (!uid || !scene || !chapterIds.has(scene.chapter_uid)) continue;
      const c=cell(uid,scene.chapter_uid); c.scenes.add(scene.scene_uid); c.event.add(scene.scene_uid);
    }
    return [...rows.values()].sort((a,b)=>a.label.localeCompare(b.label)||a.uid.localeCompare(b.uid))
      .map(row=>({...row,chapters:chapters.map(ch=>{
        const c=row.chapters.get(ch.chapter_uid);
        return {chapter_uid:ch.chapter_uid,total:c?.scenes.size||0,pov:c?.pov.size||0,event:c?.event.size||0};
      })}));
  }

  function renderAppearanceHeatmap(container, grid) {
    container.replaceChildren();
    const chapters=grid?.hierarchy?.chapters||[], rows=buildAppearanceHeatmap(grid);
    if (!chapters.length || !rows.length) {
      container.append(el("div","empty plotgrid-heatmap-empty",
        t("app.writingViews.plotgrid.heatmapEmpty", "No declared character scene presence yet. POV and explicit Event Links will appear here.")));
      return;
    }
    container.append(el("p","muted plotgrid-heatmap-legend",
      t("app.writingViews.plotgrid.heatmapLegend", "Cell = distinct scenes · details = POV scenes / Event Link scenes. A scene with both signals counts once.")));
    const wrap=el("div","plotgrid-scroll plotgrid-heatmap-scroll");
    wrap.tabIndex=0; wrap.setAttribute("aria-label",t("app.writingViews.plotgrid.heatmapMatrixLabel","Character declared scene presence by chapter"));
    const table=el("table","plotgrid-table plotgrid-heatmap-table");
    const head=el("thead"), hr=el("tr"), corner=el("th","sticky-col",t("app.writingViews.plotgrid.heatmapCharacter","Character"));
    corner.scope="col"; hr.append(corner);
    for (const ch of chapters) {
      const th=el("th","plotgrid-chapter-head",(ch.chapter_number!=null?ch.chapter_number+". ":"")+(ch.title||ch.chapter_uid));
      th.scope="col"; hr.append(th);
    }
    table.append(el("caption","sr-only",t("app.writingViews.plotgrid.heatmapMatrixLabel","Character declared scene presence by chapter")));
    head.append(hr); table.append(head);
    const body=el("tbody");
    for (const row of rows) {
      const tr=el("tr"), name=el("th","sticky-col plotgrid-heatmap-character",row.label);
      name.scope="row"; name.title=row.uid; tr.append(name);
      for (const value of row.chapters) {
        const td=el("td","plotgrid-heatmap-cell");
        if (!value.total) {
          td.append(el("span","muted","—"));
          td.setAttribute("aria-label",t("app.writingViews.plotgrid.heatmapNoPresence","No declared presence"));
        }
        else {
          td.append(el("strong","plotgrid-heatmap-total",String(value.total)));
          td.append(el("span","muted plotgrid-heatmap-detail",t("app.writingViews.plotgrid.heatmapCellDetail","POV {pov} · Event Links {event}",{pov:value.pov,event:value.event})));
          const chapter=chapters.find(ch=>ch.chapter_uid===value.chapter_uid);
          td.setAttribute("aria-label",t("app.writingViews.plotgrid.heatmapCellLabel",
            "{character}, {chapter}: {total} distinct scenes; {pov} POV scenes; {event} Event Link scenes",
            {character:row.label,chapter:chapter?.title||value.chapter_uid,total:value.total,pov:value.pov,event:value.event}));
        }
        tr.append(td);
      }
      body.append(tr);
    }
    table.append(body); wrap.append(table); container.append(wrap);
  }

  function renderHanging(container, grid) {
    container.replaceChildren();
    const guns = grid?.hanging_guns || [];
    container.append(el("h3", "",
      t("app.writingViews.plotgrid.hangingTitle", "Hanging Chekhov guns")));
    if (!guns.length) {
      container.append(el("div", "empty",
        t("app.writingViews.plotgrid.hangingEmpty", "No hanging guns — every planted thread is paid off.")));
    } else {
      const list = el("ul", "plotgrid-guns plotgrid-gun-list");
      for (const gun of guns) {
        const li = el("li", "plotgrid-gun-item");
        const btn = el("button", "secondary plotgrid-gun-link");
        btn.type = "button";
        btn.dataset.plotOpen = gun.scene_uid || "";
        const kindWord = gun.kind === "tracker"
          ? t("app.writingViews.plotgrid.gunTracker", "tracker {status}", { status: gun.status || "" })
          : t("app.writingViews.plotgrid.gunEvent", "event");
        btn.textContent = t("app.writingViews.plotgrid.gunLine",
          "{id} ({kind}) — {chapter} · {scene}",
          {
            id: gun.event_id || "",
            kind: kindWord,
            chapter: gun.chapter_title || gun.chapter_uid || "",
            scene: gun.scene_title || gun.scene_uid || "",
          });
        if (gun.detail) btn.title = String(gun.detail);
        li.append(btn);
        list.append(li);
      }
      container.append(list);
    }
    const threads = grid?.unpaid_threads || [];
    container.append(el("h3", "",
      t("app.writingViews.plotgrid.threadsTitle", "Unpaid narrative threads")));
    if (!threads.length) {
      container.append(el("div", "empty",
        t("app.writingViews.plotgrid.threadsEmpty", "No unpaid promise/thread/seed records.")));
    } else {
      const list = el("ul", "plotgrid-threads");
      for (const thread of threads) {
        const label = [thread.rec_type, thread.field_path].filter(Boolean).join(" · ");
        const value = thread.now_value ? ` — ${thread.now_value}` : "";
        list.append(el("li", "", `${label}${value}`));
      }
      container.append(list);
    }
    container.querySelectorAll("[data-plot-open]").forEach(btn => {
      btn.addEventListener("click", () => {
        if (!btn.dataset.plotOpen) return;
        void Promise.resolve(deps.openScene?.(btn.dataset.plotOpen))
          .then(() => deps.showEditor?.())
          .catch(() => { /* navigation aborted */ });
      });
    });
  }

  async function loadPlotGrid() {
    if (loadInFlight) { loadQueued = true; return; }
    loadInFlight = true;
    try {
      do { loadQueued = false; await renderGrid(); } while (loadQueued);
    } finally { loadInFlight = false; }
  }

  async function renderGrid() {
    const spark = $("plotGridSpark");
    const matrix = $("plotGridMatrix");
    const guns = $("plotGridGuns");
    const heatmap = $("plotGridHeatmap");
    if (!spark || !matrix || !guns || !heatmap) return;
    const context = captureNavigationContext(state);
    try {
      if (!context.branch) {
        spark.replaceChildren(el("div", "empty",
          t("app.writingViews.plotgrid.empty", "Select a branch to view its Plot Grid.")));
        matrix.replaceChildren();
        guns.replaceChildren();
        heatmap.replaceChildren();
        setStatus("");
        return;
      }
      const data = await api("/api/plot-grid?branch_uid=" + encodeURIComponent(context.branch));
      if (!isNavigationContextCurrent(state, context)) return;
      const grid = data?.grid || {};
      renderSparkline(spark, grid.book_shape || []);
      renderMatrix(matrix, grid);
      renderAppearanceHeatmap(heatmap, grid);
      renderHanging(guns, grid);
      const gunCount = (grid.hanging_guns || []).length;
      const threadCount = grid.unpaid_thread_count ?? (grid.unpaid_threads || []).length;
      setStatus(t("app.writingViews.plotgrid.statusLine",
        "{links} event links · {guns} hanging guns · {threads} unpaid threads",
        { links: grid.link_count ?? (grid.links || []).length, guns: gunCount, threads: threadCount }));
    } catch (e) {
      if (isNavigationContextCurrent(state, context)) {
        spark.replaceChildren(el("div", "empty", e.message));
        matrix.replaceChildren();
        guns.replaceChildren();
        heatmap.replaceChildren();
        setStatus(e.message, true);
      }
    }
  }

  function bind() {
    const refresh = $("refreshPlotGrid");
    if (refresh) refresh.addEventListener("click", () => { void loadPlotGrid(); });
  }

  return { loadPlotGrid, bind };
}
