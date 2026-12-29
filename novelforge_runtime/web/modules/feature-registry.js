// Lightweight feature lifecycle registry for optional and required UI modules.
// A feature is unloadable only when it implements a real destroy() contract.
export function createFeatureRegistry() {
  const entries = new Map();

  function register(name, feature, dependencies = [], options = {}) {
    if (typeof name !== "string" || !name.trim()) throw new TypeError("Feature name is required");
    if (!feature || typeof feature.bind !== "function") throw new TypeError(`Feature "${name}" must expose bind()`);
    if (entries.has(name)) throw new Error(`Feature "${name}" is already registered`);
    const deps = [...new Set(dependencies)];
    const declaredElements = options.requiredElements ?? [];
    if (!Array.isArray(declaredElements)) {
      throw new TypeError(`Feature "${name}" requiredElements must be an array`);
    }
    const requiredElements = [...new Set(declaredElements)];
    if (requiredElements.some(selector => typeof selector !== "string" || !selector.trim())) {
      throw new TypeError(`Feature "${name}" requiredElements must be non-empty CSS selectors`);
    }
    entries.set(name, {
      name, feature, dependencies: deps, status: "registered",
      kind: options.kind || "optional", required: options.required === true,
      requiredElements,
      description: options.description || "", unloadable: typeof feature.destroy === "function",
      error: null,
    });
    return feature;
  }

  function validateGraph() {
    for (const entry of entries.values()) {
      const missing = entry.dependencies.filter(dep => !entries.has(dep));
      if (missing.length) throw new Error(`Feature "${entry.name}" has unknown dependencies: ${missing.join(", ")}`);
    }
    const visiting = new Set();
    const visited = new Set();
    function visit(name, chain) {
      if (visiting.has(name)) throw new Error(`Feature dependency cycle: ${[...chain, name].join(" -> ")}`);
      if (visited.has(name)) return;
      visiting.add(name);
      for (const dep of entries.get(name).dependencies) visit(dep, [...chain, name]);
      visiting.delete(name);
      visited.add(name);
    }
    for (const name of entries.keys()) visit(name, []);
    return true;
  }

  function activate(name) {
    const entry = entries.get(name);
    if (!entry) throw new Error(`Unknown feature "${name}"`);
    if (entry.status === "active") return entry.feature;
    if (entry.status === "failed") throw new Error(`Feature "${name}" previously failed: ${entry.error}`);
    const missing = entry.dependencies.filter(dep => entries.get(dep)?.status !== "active");
    if (missing.length) {
      entry.status = "blocked";
      entry.error = `Dependencies not active: ${missing.join(", ")}`;
      throw new Error(`Feature "${name}" cannot bind. ${entry.error}`);
    }
    if (entry.requiredElements.length) {
      if (typeof document === "undefined" || typeof document.querySelector !== "function") {
        entry.status = "blocked";
        entry.error = "DOM capability unavailable: document.querySelector is required";
        throw new Error(`Feature "${name}" cannot bind. ${entry.error}`);
      }
      const missing = [];
      for (const selector of entry.requiredElements) {
        try { if (!document.querySelector(selector)) missing.push(selector); }
        catch { missing.push(selector + " (invalid selector)"); }
      }
      if (missing.length) {
        entry.status = "blocked";
        entry.error = "Missing required DOM elements: " + missing.join(", ");
        throw new Error(`Feature "${name}" cannot bind. ${entry.error}`);
      }
    }
    entry.status = "binding";
    entry.error = null;
    try {
      entry.feature.bind();
      entry.status = "active";
      return entry.feature;
    } catch (error) {
      let cleanupError = null;
      if (typeof entry.feature.destroy === "function") {
        try { entry.feature.destroy(); } catch (cleanup) { cleanupError = String(cleanup?.message || cleanup); }
      }
      entry.status = "failed";
      entry.error = String(error?.message || error) + (cleanupError ? `; cleanup failed: ${cleanupError}` : "");
      throw error;
    }
  }

  function disable(name, options = {}) {
    const entry = entries.get(name);
    if (!entry) throw new Error(`Unknown feature "${name}"`);
    if (entry.required) throw new Error(`Required feature "${name}" cannot be disabled`);
    if (entry.status === "disabled" || entry.status === "registered") {
      entry.status = "disabled";
      return true;
    }
    if (entry.status !== "active") return false;
    if (typeof entry.feature.destroy !== "function") {
      throw new Error(`Feature "${name}" has no destroy() method and cannot be safely disabled`);
    }
    const collectDependents = (target, seen = new Set()) => {
      for (const other of entries.values()) {
        if (other.status === "active" && other.dependencies.includes(target) && !seen.has(other.name)) {
          seen.add(other.name);
          collectDependents(other.name, seen);
        }
      }
      return seen;
    };
    const dependentNames = [...collectDependents(name)];
    if (dependentNames.length && options.cascade !== true) {
      throw new Error(`Cannot disable "${name}" while active dependents exist: ${dependentNames.join(", ")}`);
    }
    // Preflight the entire cascade before destroying anything; never leave a
    // partially disabled graph because a downstream feature lacks destroy().
    const blocked = dependentNames
      .map(dep => entries.get(dep))
      .filter(dep => dep.required || typeof dep.feature.destroy !== "function");
    if (blocked.length) {
      const reasons = blocked.map(dep => `${dep.name}${dep.required ? " (required)" : " (no destroy())"}`);
      throw new Error(`Cannot cascade-disable "${name}": dependent features lack destroy() or are required: ${reasons.join(", ")}`);
    }
    const depth = target => {
      let max = 0;
      for (const other of entries.values()) {
        if (other.status === "active" && other.dependencies.includes(target)) max = Math.max(max, 1 + depth(other.name));
      }
      return max;
    };
    for (const dependentName of dependentNames.sort((a, b) => depth(b) - depth(a))) {
      disable(dependentName, { cascade: true });
    }
    try {
      entry.feature.destroy();
      entry.status = "disabled";
      entry.error = null;
      return true;
    } catch (error) {
      entry.status = "failed";
      entry.error = `destroy() failed: ${String(error?.message || error)}`;
      throw error;
    }
  }

  function snapshot() {
    return [...entries.values()].map(({name, dependencies, status, kind, required, requiredElements, description, unloadable, error}) => ({
      name, dependencies: [...dependencies], status, kind, required,
      requiredElements: [...requiredElements], description, unloadable, error,
    }));
  }

  return Object.freeze({ register, activate, enable: activate, disable, validateGraph, snapshot });
}
