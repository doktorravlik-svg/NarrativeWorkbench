import test from "node:test";
import assert from "node:assert/strict";
import { createFeatureRegistry } from "../novelforge_runtime/web/modules/feature-registry.js";

function feature(log, name, { destroy = true, fail = false } = {}) {
  const value = {
    bind() { log.push(`bind:${name}`); if (fail) throw new Error(`bind ${name} failed`); },
  };
  if (destroy) value.destroy = () => { log.push(`destroy:${name}`); };
  return value;
}

test("activation is idempotent and dependency order is enforced", () => {
  const registry = createFeatureRegistry();
  const log = [];
  registry.register("base", feature(log, "base"));
  registry.register("child", feature(log, "child"), ["base"]);
  assert.throws(() => registry.activate("child"), /Dependencies not active/);
  registry.activate("base");
  registry.activate("child");
  registry.activate("child");
  assert.deepEqual(log, ["bind:base", "bind:child"]);
});

test("disable requires cascade and destroys dependents before dependencies", () => {
  const registry = createFeatureRegistry();
  const log = [];
  registry.register("base", feature(log, "base"));
  registry.register("child", feature(log, "child"), ["base"]);
  registry.register("leaf", feature(log, "leaf"), ["child"]);
  registry.activate("base");
  registry.activate("child");
  registry.activate("leaf");
  assert.throws(() => registry.disable("base"), /active dependents/);
  registry.disable("base", { cascade: true });
  assert.deepEqual(log.slice(3), ["destroy:leaf", "destroy:child", "destroy:base"]);
  assert.deepEqual(registry.snapshot().map(x => x.status), ["disabled", "disabled", "disabled"]);
});

test("cascade is preflighted and does not partially disable modules without destroy", () => {
  const registry = createFeatureRegistry();
  const log = [];
  registry.register("base", feature(log, "base"));
  registry.register("child", feature(log, "child", { destroy: false }), ["base"]);
  registry.activate("base");
  registry.activate("child");
  assert.throws(() => registry.disable("base", { cascade: true }), /lack destroy/);
  assert.deepEqual(registry.snapshot().map(x => x.status), ["active", "active"]);
  assert.deepEqual(log, ["bind:base", "bind:child"]);
});

test("cascade preflight rejects required dependents without partially disabling the graph", () => {
  const registry = createFeatureRegistry();
  const log = [];
  registry.register("base", feature(log, "base"));
  registry.register("required-child", feature(log, "required-child"), ["base"], { required: true });
  registry.register("leaf", feature(log, "leaf"), ["required-child"]);
  registry.activate("base");
  registry.activate("required-child");
  registry.activate("leaf");

  assert.throws(
    () => registry.disable("base", { cascade: true }),
    /required-child \(required\)/
  );
  assert.deepEqual(registry.snapshot().map(item => item.status), ["active", "active", "active"]);
  assert.deepEqual(log, ["bind:base", "bind:required-child", "bind:leaf"]);
});

test("required modules cannot be disabled", () => {
  const registry = createFeatureRegistry();
  registry.register("core", feature([], "core"), [], { required: true, kind: "core" });
  registry.activate("core");
  assert.throws(() => registry.disable("core"), /cannot be disabled/);
});

test("unknown dependencies and cycles are rejected before activation", () => {
  const missing = createFeatureRegistry();
  missing.register("child", feature([], "child"), ["missing"]);
  assert.throws(() => missing.validateGraph(), /unknown dependencies/);
  const cyclic = createFeatureRegistry();
  cyclic.register("a", feature([], "a"), ["b"]);
  cyclic.register("b", feature([], "b"), ["a"]);
  assert.throws(() => cyclic.validateGraph(), /dependency cycle/);
});

test("bind failure attempts destroy and records failure", () => {
  const registry = createFeatureRegistry();
  const log = [];
  registry.register("broken", feature(log, "broken", { fail: true }));
  assert.throws(() => registry.activate("broken"), /bind broken failed/);
  assert.deepEqual(log, ["bind:broken", "destroy:broken"]);
  assert.equal(registry.snapshot()[0].status, "failed");
});


test("required DOM elements are preflighted before bind and can be retried after repair", () => {
  const registry = createFeatureRegistry();
  const log = [];
  const previous = globalThis.document;
  let available = false;
  globalThis.document = {
    querySelector(selector) {
      assert.equal(selector, "#required-panel");
      return available ? {} : null;
    },
  };
  try {
    registry.register("dom-feature", feature(log, "dom-feature"), [], {
      requiredElements: ["#required-panel"],
    });
    assert.throws(() => registry.activate("dom-feature"), /Missing required DOM elements: #required-panel/);
    assert.deepEqual(log, [], "preflight must fail before bind is called");
    assert.equal(registry.snapshot()[0].status, "blocked");
    assert.match(registry.snapshot()[0].error, /#required-panel/);
    assert.deepEqual(registry.snapshot()[0].requiredElements, ["#required-panel"]);
    available = true;
    registry.activate("dom-feature");
    assert.deepEqual(log, ["bind:dom-feature"]);
    assert.equal(registry.snapshot()[0].status, "active");
  } finally {
    if (previous === undefined) delete globalThis.document;
    else globalThis.document = previous;
  }
});

test("required DOM selectors are validated at registration", () => {
  const registry = createFeatureRegistry();
  assert.throws(
    () => registry.register("bad-dom", feature([], "bad-dom"), [], { requiredElements: ["", 7] }),
    /requiredElements must be non-empty CSS selectors/
  );
  assert.throws(
    () => registry.register("bad-dom-type", feature([], "bad-dom-type"), [], { requiredElements: "#required-panel" }),
    /requiredElements must be an array/
  );
});

test("a safely disabled feature can be re-enabled without duplicate bind calls", () => {
  const registry = createFeatureRegistry();
  const log = [];
  let activeHandlers = 0;
  const optional = {
    bind() {
      log.push("bind");
      activeHandlers += 1;
      if (activeHandlers !== 1) throw new Error("duplicate active binding");
    },
    destroy() {
      log.push("destroy");
      activeHandlers -= 1;
    },
  };
  registry.register("optional", optional);
  registry.activate("optional");
  assert.equal(registry.snapshot()[0].status, "active");
  assert.equal(registry.disable("optional"), true);
  assert.equal(registry.snapshot()[0].status, "disabled");
  assert.equal(activeHandlers, 0);
  registry.activate("optional");
  registry.activate("optional");
  assert.deepEqual(log, ["bind", "destroy", "bind"]);
  assert.equal(activeHandlers, 1);
  assert.equal(registry.snapshot()[0].status, "active");
});

test("cascade teardown failure reports the exact partial state without disabling its dependency", () => {
  const registry = createFeatureRegistry();
  const log = [];
  const base = feature(log, "base");
  const child = {
    bind() { log.push("bind:child"); },
    destroy() { log.push("destroy:child"); throw new Error("child cleanup failed"); },
  };
  registry.register("base", base);
  registry.register("child", child, ["base"]);
  registry.register("leaf", feature(log, "leaf"), ["child"]);
  registry.activate("base");
  registry.activate("child");
  registry.activate("leaf");

  assert.throws(
    () => registry.disable("base", { cascade: true }),
    /child cleanup failed/
  );
  const snapshot = registry.snapshot();
  assert.deepEqual(snapshot.map(item => item.status), ["active", "failed", "disabled"]);
  assert.match(snapshot[1].error, /destroy\(\) failed: child cleanup failed/);
  assert.deepEqual(log.slice(3), ["destroy:leaf", "destroy:child"]);
});

test("destroy failure is surfaced and feature is not reported as disabled", () => {
  const registry = createFeatureRegistry();
  const feature = {
    bind() {},
    destroy() { throw new Error("cleanup failed"); },
  };
  registry.register("broken-cleanup", feature);
  registry.activate("broken-cleanup");
  assert.throws(() => registry.disable("broken-cleanup"), /cleanup failed/);
  assert.equal(registry.snapshot()[0].status, "failed");
  assert.match(registry.snapshot()[0].error, /destroy\(\) failed: cleanup failed/);
});
