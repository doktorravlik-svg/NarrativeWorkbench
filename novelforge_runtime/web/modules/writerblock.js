// modules/writerblock.js — deterministic, author-controlled writing unblocker.
// No model calls, network requests, Candidate writes, or Canon mutations.
export function createWriterBlockFeature(deps) {
  const { $, state, i18n, status, copyTextSafe, captureNavigationContext, isNavigationContextCurrent } = deps;
  let bound = false;
  let promptText = "";
  let promptContext = null;
  const listeners = [];

  const STRATEGIES = {
    start: {
      question: "writerBlock.questions.start",
      experiment: "writerBlock.experiments.start",
      alternative: "writerBlock.alternatives.start",
    },
    transition: {
      question: "writerBlock.questions.transition",
      experiment: "writerBlock.experiments.transition",
      alternative: "writerBlock.alternatives.transition",
    },
    conflict: {
      question: "writerBlock.questions.conflict",
      experiment: "writerBlock.experiments.conflict",
      alternative: "writerBlock.alternatives.conflict",
    },
    motivation: {
      question: "writerBlock.questions.motivation",
      experiment: "writerBlock.experiments.motivation",
      alternative: "writerBlock.alternatives.motivation",
    },
    pacing: {
      question: "writerBlock.questions.pacing",
      experiment: "writerBlock.experiments.pacing",
      alternative: "writerBlock.alternatives.pacing",
    },
    description: {
      question: "writerBlock.questions.description",
      experiment: "writerBlock.experiments.description",
      alternative: "writerBlock.alternatives.description",
    },
    dialogue: {
      question: "writerBlock.questions.dialogue",
      experiment: "writerBlock.experiments.dialogue",
      alternative: "writerBlock.alternatives.dialogue",
    },
    ending: {
      question: "writerBlock.questions.ending",
      experiment: "writerBlock.experiments.ending",
      alternative: "writerBlock.alternatives.ending",
    },
    continuity: {
      question: "writerBlock.questions.continuity",
      experiment: "writerBlock.experiments.continuity",
      alternative: "writerBlock.alternatives.continuity",
    },
    other: {
      question: "writerBlock.questions.other",
      experiment: "writerBlock.experiments.other",
      alternative: "writerBlock.alternatives.other",
    },
  };

  function t(key, fallback, vars) {
    const value = i18n?.t?.(key, vars);
    return typeof value === "string" && value && value !== key ? value : fallback;
  }

  function addListener(element, eventName, handler) {
    if (!element) return;
    element.addEventListener(eventName, handler);
    listeners.push([element, eventName, handler]);
  }

  function currentTargetLabel() {
    const targetType = state.targetType || "";
    const targetUid = state.targetUid || "";
    if (!state.branch || !targetUid) return t("writerBlock.generalContext", "General writing · no target selected");
    const title = state.details?.title || $("metaTitle")?.value || targetUid;
    return state.branch + " · " + targetType + ": " + title;
  }

  function appendCard(output, headingText, bodyText) {
    const card = document.createElement("article");
    card.className = "item";
    const heading = document.createElement("b");
    heading.textContent = headingText;
    const body = document.createElement("p");
    body.textContent = bodyText;
    card.append(heading, body);
    output.append(card);
  }

  function generate() {
    const context = captureNavigationContext(state);
    promptContext = context;
    const kind = $("writerBlockObstacle")?.value || "other";
    const strategy = STRATEGIES[kind] || STRATEGIES.other;
    const problem = ($("writerBlockProblem")?.value || "").trim();
    const goal = ($("writerBlockGoal")?.value || $("sceneGoal")?.value || "").trim();
    const constraints = ($("writerBlockConstraints")?.value || "").trim();
    const stakes = ($("writerBlockStakes")?.value || "").trim();
    const contextLabel = currentTargetLabel();
    const question = t(strategy.question, "What is the smallest unanswered question that prevents the next beat?");
    const experiment = t(strategy.experiment, "Write three deliberately imperfect sentences that move the scene one step forward.");
    const alternative = t(strategy.alternative, "Try the same beat from a different choice, pressure, or point of view.");
    const output = $("writerBlockOutput");
    if (!output) return;
    output.replaceChildren();
    const goalPrompt = goal || t("writerBlock.goalPrompt", "Name one visible change the scene should cause before it ends.");
    const stakesPrompt = stakes || t("writerBlock.stakesPrompt", "What can be lost, delayed, exposed, or made harder if the character does not act?");
    appendCard(output, t("writerBlock.questionTitle", "Find the real blockage"), question);
    appendCard(output, t("writerBlock.goalTitle", "Anchor the scene goal"), goalPrompt);
    appendCard(output, t("writerBlock.alternativeTitle", "Test another direction"), alternative);
    appendCard(output, t("writerBlock.stakesTitle", "Add pressure or stakes"), stakesPrompt);
    appendCard(output, t("writerBlock.nextStepTitle", "Choose one small next step"), experiment);
    const obstacleLabel = $("writerBlockObstacle")?.selectedOptions?.[0]?.textContent || kind;
    promptText = [
      t("writerBlock.promptHeading", "WRITER'S BLOCK WORKSHEET — author-controlled suggestions only"),
      "Target: " + contextLabel,
      "Obstacle: " + obstacleLabel,
      "What feels stuck: " + (problem || t("writerBlock.notSpecified", "Not specified")),
      "Scene goal: " + (goal || t("writerBlock.notSpecified", "Not specified")),
      "Must remain true: " + (constraints || t("writerBlock.notSpecified", "Not specified")),
      "Stakes / complication: " + (stakes || t("writerBlock.notSpecified", "Not specified")),
      "",
      t("writerBlock.questionTitle", "Find the real blockage") + ": " + question,
      t("writerBlock.goalTitle", "Anchor the scene goal") + ": " + goalPrompt,
      t("writerBlock.alternativeTitle", "Test another direction") + ": " + alternative,
      t("writerBlock.stakesTitle", "Add pressure or stakes") + ": " + stakesPrompt,
      t("writerBlock.nextStepTitle", "Choose one small next step") + ": " + experiment,
      "",
      t("writerBlock.promptBoundary", "Offer questions and options only. Do not write replacement prose, create a Candidate, accept a draft, or change Canon."),
    ].join("\n");
    const copy = $("writerBlockCopy");
    if (copy) copy.disabled = false;
    const contextEl = $("writerBlockContext");
    if (contextEl) contextEl.textContent = contextLabel;
    status("writerBlockStatus", t("writerBlock.ready", "Suggestions prepared. Nothing was written or saved."));
    // The context is captured for the result; no async request is made.
    return context;
  }

  async function copyPrompt() {
    if (!promptText) return;
    const context = promptContext;
    if (!context || !isNavigationContextCurrent(state, context)) {
      promptText = "";
      promptContext = null;
      if ($("writerBlockCopy")) $("writerBlockCopy").disabled = true;
      status("writerBlockStatus", t("writerBlock.stale", "The selected branch or target changed. Generate a fresh worksheet before copying."), true);
      return;
    }
    try {
      await copyTextSafe(promptText);
      if (!isNavigationContextCurrent(state, context)) return;
      status("writerBlockStatus", t("writerBlock.copied", "Worksheet copied. Your manuscript and Canon are unchanged."));
    } catch (error) {
      if (isNavigationContextCurrent(state, context)) {
        status("writerBlockStatus", error?.message || t("writerBlock.copyFailed", "Could not copy the worksheet."), true);
      }
    }
  }

  function reset() {
    ["writerBlockProblem", "writerBlockGoal", "writerBlockConstraints", "writerBlockStakes"].forEach(id => {
      const input = $(id);
      if (input) input.value = "";
    });
    const output = $("writerBlockOutput");
    if (output) output.replaceChildren();
    const copy = $("writerBlockCopy");
    if (copy) copy.disabled = true;
    const context = $("writerBlockContext");
    if (context) context.textContent = currentTargetLabel();
    promptText = "";
    promptContext = null;
    status("writerBlockStatus", t("writerBlock.reset", "Worksheet cleared. Nothing was changed."));
  }

  function bind() {
    if (bound) return;
    const panel = $("writerBlockPanel");
    if (!panel) return;
    panel.hidden = false;
    bound = true;
    addListener($("writerBlockGenerate"), "click", generate);
    addListener($("writerBlockCopy"), "click", copyPrompt);
    addListener($("writerBlockReset"), "click", reset);
    const context = $("writerBlockContext");
    if (context) context.textContent = currentTargetLabel();
  }

  function destroy() {
    for (const [element, eventName, handler] of listeners.splice(0)) {
      element.removeEventListener(eventName, handler);
    }
    bound = false;
    promptText = "";
    promptContext = null;
    if ($("writerBlockPanel")) $("writerBlockPanel").hidden = true;
    $("writerBlockOutput")?.replaceChildren();
    if ($("writerBlockCopy")) $("writerBlockCopy").disabled = true;
  }

  return { bind, destroy };
}
