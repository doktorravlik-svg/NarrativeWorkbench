// modules/retrieval.js — 4A retrieval preview (read-only Source Map)
export function createRetrievalFeature(deps) {
  const { $, api, state, status } = deps;

  function t(key, fallback, params) {
    const text = window.NF_I18N?.t?.(key, params);
    return text && text !== key ? text : fallback;
  }

  function setStatus(msg, bad) {
    const el = $("retrievalStatus");
    if (!el) return;
    el.textContent = msg || "";
    el.classList.toggle("bad", !!bad);
    el.classList.toggle("good", !bad && !!msg);
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function render(data) {
    const box = $("retrievalResults");
    if (!box) return;
    clear(box);
    const preview = data?.preview || {};
    const head = document.createElement("div");
    head.className = "muted";
    head.textContent = `${t("retrieval.effectiveMode", "Mode")}: ${preview.effective_mode || "—"}`
      + (preview.degraded ? ` · ${t("retrieval.degraded", "degraded")}: ${preview.degraded_reason || ""}` : "")
      + ` · ~${Number(preview.estimated_tokens || 0)} tok`;
    box.appendChild(head);

    const results = Array.isArray(preview.results) ? preview.results : [];
    if (!results.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = t("retrieval.empty", "No retrieval results.");
      box.appendChild(empty);
    } else {
      for (const r of results) {
        const item = document.createElement("div");
        item.className = "search-result-item stack";
        const title = document.createElement("strong");
        title.textContent = `${r.source_kind || "item"} · ${r.title || r.source_uid || r.uid || ""}`;
        item.appendChild(title);
        const channels = document.createElement("div");
        channels.className = "muted";
        channels.textContent = `channels: ${(r.channels || []).join(", ")}`;
        item.appendChild(channels);
        const snippet = document.createElement("div");
        snippet.textContent = String(r.snippet || "");
        item.appendChild(snippet);
        box.appendChild(item);
      }
    }

    const dropped = Array.isArray(preview.dropped) ? preview.dropped : [];
    if (dropped.length) {
      const d = document.createElement("div");
      d.className = "muted";
      d.textContent = `${t("retrieval.dropped", "Dropped")}: ` + dropped.map(x => x.reason || "?").join(", ");
      box.appendChild(d);
    }
  }

  async function run() {
    const branchUid = state?.branch || null;
    if (!branchUid) {
      setStatus(t("retrieval.selectBranch", "Select a branch first."), true);
      return;
    }
    const query = $("retrievalQuery")?.value || "";
    const mode = $("retrievalMode")?.value || "auto";
    const pov = $("retrievalPov")?.value?.trim() || null;
    const btn = $("retrievalRun");
    if (btn) btn.disabled = true;
    setStatus(t("retrieval.running", "Running retrieval preview…"));
    try {
      const data = await api("/api/retrieval/preview", {
        branch_uid: branchUid, query, mode, pov_char: pov,
      });
      render(data);
      setStatus(t("retrieval.ready", "Preview ready"));
    } catch (e) {
      setStatus(e?.message || t("retrieval.error", "Retrieval preview failed."), true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function bind() {
    $("retrievalRun")?.addEventListener("click", run);
  }

  return { bind };
}
