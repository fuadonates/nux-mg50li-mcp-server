import test from "node:test";
import assert from "node:assert/strict";
import { sceneDiff } from "./drift.mjs";

test("95B: MOD2 en S2 no marca MOD ni otra escena", () => {
  const version = { changes: [{ scene: 2, block: "MOD2", kind: "state" }] };
  const { marks } = sceneDiff(version, 2);
  assert.equal(marks.has("MOD"), false);
  assert.ok(marks.get("MOD2").has("effect"));
  assert.equal(sceneDiff(version, 2, "MOD").rows.length, 0);
  assert.equal(sceneDiff(version, 1).marks.size, 0);
});

test("97C: cambio de modelo en S3 y dos tipos de diferencia en IR", () => {
  const version = { changes: [
    { scene: 3, block: "MOD", kind: "model" },
    { scene: 1, block: "IR", kind: "tuned" },
    { scene: 1, block: "IR", kind: "state" },
    { scene: 0, block: "", kind: "name" },
  ] };
  const s1 = sceneDiff(version, 1);
  assert.deepEqual([...s1.marks.get("IR")], ["level", "effect"]);
  assert.equal(s1.marks.has("MOD"), false);
  assert.equal(sceneDiff(version, 3, "MOD").rows.length, 1);
  assert.equal(sceneDiff(version, 3).rows.length, 2);
  assert.equal(sceneDiff(undefined, 1).marks.size, 0);
});

test("orden: sólo cambian las posiciones desplazadas", () => {
  const version = { changes: [
    { scene: 1, kind: "order", spec: ["NG", "IR", "MOD"], backup: ["IR", "NG", "MOD"] },
  ] };
  assert.deepEqual([...sceneDiff(version, 1).marks.keys()], ["NG", "IR"]);
  assert.equal(sceneDiff(version, 1, "MOD").rows.length, 0);
  assert.equal(sceneDiff(version, 1, "IR").rows.length, 1);
});
