// Lightweight startup registry for UI features. This deliberately does not
// pretend that bound modules can be unloaded: only features with a real
// destroy() contract may ever be reported as unloadable.
export function createFeatureRegistry() {
  const entries = new Map();

  function register(name, feature, dependencies = []) {
    if (typeof name !== "string" || !name.trim()) throw new TypeError("Feature name is required");
    if (!feature || typeof feature.bind !== "function") throw new TypeError(`Feature "${name}" must expose bind()`);
    if (entries.has(name)) throw new Error(`Feature "${name}" is already registered`);
    const deps = [...new Set(dependencies)];
    entries.set(name, {
      name, feature, dependencies: deps, status: "registered",
      unloadable: typeof feature.destroy === "function",
      error: null,
    });
    return feature;
  }

  function activate(name) {
    const entry = entries.get(name);
    if (!entry) throw new Error(`Unknown feature "${name}"`);
    if (entry.status === "active") return entry.feature;
    if (entry.status === "failed") throw new Error(`Feature "${name}" previously failed to bind: ${entry.error}`);
    const missing = entry.dependencies.filter(dep => entries.get(dep)?.status !== "active");
    if (missing.length) {
      entry.status = "blocked";
      entry.error = `Dependencies not active: ${missing.join(", ")}`;
      throw new Error(`Feature "${name}" cannot bind. ${entry.error}`);
    }
    entry.status = "binding";
    try {
      entry.feature.bind();
      entry.status = "active";
      return entry.feature;
    } catch (error) {
      entry.status = "failed";
      entry.error = String(error?.message || error);
      throw error;
    }
  }

  function snapshot() {
    return [...entries.values()].map(({name, dependencies, status, unloadable, error}) => ({
      name, dependencies: [...dependencies], status, unloadable, error,
    }));
  }

  return Object.freeze({ register, activate, snapshot });
}
