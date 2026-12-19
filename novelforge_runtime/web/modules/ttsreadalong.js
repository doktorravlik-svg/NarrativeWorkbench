// modules/ttsreadalong.js — Phase 5 TTS read-along highlight.
// Reads the editor buffer sentence by sentence via the Web Speech API and
// highlights the sentence currently being spoken using the Highlight API
// (::highlight(nf-tts-readalong)). Read-only: never mutates the editor or
// manuscript; only speaks and paints a transient overlay.
export function createTtsReadAlongFeature(deps) {
  const { $, api, state, status, esc, editor } = deps;

  function t(key, fallback, params) {
    const text = window.NF_I18N?.t?.(key, params);
    return typeof text === "string" && text && text !== key ? text : fallback;
  }

  const tts = typeof speechSynthesis !== "undefined" ? speechSynthesis : null;
  let container = null;
  let toggle = null;
  let statusEl = null;
  let currentEl = null;

  let speakToken = 0;
  let speaking = false;
  let sentences = [];
  let sentenceIdx = 0;

  function setStatus(msg, bad) {
    if (statusEl) {
      statusEl.textContent = msg || "";
      statusEl.classList.toggle("bad", !!bad);
      statusEl.classList.toggle("good", !bad && !!msg);
    }
  }

  function clearHighlight() {
    if (typeof CSS === "undefined" || !CSS.highlights) return;
    CSS.highlights.delete("nf-tts-readalong");
  }

  // ---- DOM text-node collection (mirrors highlights.js so flat offsets
  // stay consistent with the searched text). -------------------------------
  function collectTextNodes(root) {
    const segments = [];
    let flat = "";
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        return node.nodeValue && node.nodeValue.length
          ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    let node;
    while ((node = walker.nextNode())) {
      const parent = node.parentElement;
      const atBlockStart = parent && parent !== root && parent.firstChild === node;
      if (atBlockStart && flat && !flat.endsWith("\n")) flat += "\n";
      const start = flat.length;
      flat += node.nodeValue;
      segments.push({ node, start, end: flat.length });
    }
    return { flat, segments };
  }

  function rangeFor(segments, start, end) {
    const range = document.createRange();
    let placed = false;
    for (const seg of segments) {
      if (end <= seg.start || start >= seg.end) continue;
      const from = Math.max(start, seg.start) - seg.start;
      const to = Math.min(end, seg.end) - seg.start;
      if (!placed) { range.setStart(seg.node, from); placed = true; }
      range.setEnd(seg.node, to);
    }
    return placed ? range : null;
  }

  function highlightRange(start, end) {
    clearHighlight();
    const root = $("editor");
    if (!root || end <= start) return;
    const { flat, segments } = collectTextNodes(root);
    const clampedStart = Math.max(0, Math.min(start, flat.length));
    const clampedEnd = Math.max(clampedStart, Math.min(end, flat.length));
    const range = rangeFor(segments, clampedStart, clampedEnd);
    if (!range) return;
    if (typeof CSS !== "undefined" && CSS.highlights) {
      CSS.highlights.set("nf-tts-readalong", new Highlight(range));
    }
    // Scroll the sentence into view.
    try { range.startContainer.ownerDocument.defaultView.getSelection()?.removeAllRanges(); } catch {}
    const rect = range.getBoundingClientRect ? range.getBoundingClientRect() : null;
    if (rect && root) {
      const rRoot = root.getBoundingClientRect();
      if (rect.top < rRoot.top || rect.bottom > rRoot.bottom) {
        root.scrollTop += rect.top - rRoot.top - 60;
      }
    }
  }

  function buildSentences() {
    const text = editor && typeof editor.getEditorContent === "function"
      ? String(editor.getEditorContent() || "") : "";
    return text ? editor.segmentText(text, "sentence") : [];
  }

  function speakSentence(idx) {
    if (!tts || !speaking || speakToken === 0 || idx < 0 || idx >= sentences.length) return;
    const sentence = sentences[idx];
    if (!sentence) return;
    currentEl && (currentEl.textContent = sentence);
    // Highlight the sentence in the editor.
    const root = $("editor");
    if (root) {
      const { flat, segments } = collectTextNodes(root);
      // Locate this sentence's occurrence in flat text, scanning forward from
      // the previous index so repeated sentences still highlight in order.
      let searchFrom = 0;
      for (let i = 0; i < idx; i++) {
        const pos = flat.indexOf(sentences[i], searchFrom);
        if (pos >= 0) searchFrom = pos + sentences[i].length;
      }
      const pos = flat.indexOf(sentence, searchFrom);
      if (pos >= 0) highlightRange(pos, pos + sentence.length);
    }
    const u = new SpeechSynthesisUtterance(sentence);
    const my = speakToken;
    u.onend = () => {
      if (my !== speakToken || !speaking) return;
      if (idx + 1 < sentences.length) {
        sentenceIdx = idx + 1;
        speakSentence(sentenceIdx);
      } else {
        speaking = false; sentenceIdx = 0; clearHighlight();
        currentEl && (currentEl.textContent = "");
        setStatus(t("ttsReadAlong.done", "Read-along finished."), false);
        syncButtons();
      }
    };
    u.onerror = () => {
      if (my !== speakToken || !speaking) return;
      if (idx + 1 < sentences.length) {
        sentenceIdx = idx + 1;
        speakSentence(sentenceIdx);
      } else {
        speaking = false; sentenceIdx = 0; clearHighlight();
        setStatus(t("ttsReadAlong.done", "Read-along finished."), false);
        syncButtons();
      }
    };
    try { tts.speak(u); } catch { speaking = false; clearHighlight(); setStatus(t("ttsReadAlong.error", "Speech synthesis failed."), true); syncButtons(); }
  }

  function startReadAlong() {
    if (!tts) { setStatus(t("companion.ttsNone", "Speech synthesis is unavailable in this browser."), true); return; }
    if (!editor || typeof editor.getEditorContent !== "function") { setStatus(t("companion.noEditor", "Editor is not ready yet."), true); return; }
    stopReadAlong();
    sentences = buildSentences();
    if (!sentences.length) { setStatus(t("ttsReadAlong.empty", "No sentences to read."), true); return; }
    speaking = true; sentenceIdx = 0; speakToken++;
    syncButtons();
    setStatus(t("ttsReadAlong.reading", "Reading…"), false);
    speakSentence(0);
  }

  function stopReadAlong() {
    speaking = false; sentenceIdx = 0; speakToken++;
    try { tts && tts.cancel(); } catch {}
    clearHighlight();
    currentEl && (currentEl.textContent = "");
    syncButtons();
    setStatus("");
  }

  function syncButtons() {
    if (toggle) {
      toggle.checked = speaking;
      toggle.setAttribute("aria-pressed", String(speaking));
    }
  }

  function bind() {
    container = $("ttsReadAlongPanel");
    if (!container) return;
    toggle = $("ttsReadAlongToggle");
    statusEl = $("ttsReadAlongStatus");
    currentEl = $("ttsReadAlongCurrent");
    if (toggle) toggle.addEventListener("change", () => {
      if (toggle.checked) startReadAlong();
      else stopReadAlong();
    });
    // Auto-stop when the editor content changes (new draft / navigation).
    document.addEventListener("nf-editor-content-replaced", stopReadAlong);
  }

  return { bind, startReadAlong: () => startReadAlong(), stopReadAlong: () => stopReadAlong(), isSupported: () => !!tts };
}
