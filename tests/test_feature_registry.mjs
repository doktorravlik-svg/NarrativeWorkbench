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
