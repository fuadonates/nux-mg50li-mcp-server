import { test } from "node:test";
import assert from "node:assert/strict";
import { followPedal } from "./live.mjs";

test("los latidos no bloquean la recuperación y un flujo viejo no reactiva el control", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const streams = [];
  class Stream {
    constructor() { streams.push(this); }
    close() { this.closed = true; }
    emit(data) { this.onmessage({ data: JSON.stringify({ online: true, ...data }) }); }
  }
  const elements = {};
  const root = {
    dataset: { live: "true" },
    querySelector: (id) => elements[id] ??= { dataset: {}, replaceChildren() {} },
  };
  const received = [];
  const patch = { slot: "01A", name: "Demo", scenes: Array.from({ length: 3 }, () => ({ a: [], b: [] })) };
  const frame = { patch, activeScene: 1, control: true };
  const original = Object.getOwnPropertyDescriptor(globalThis, "EventSource");
  const win = Object.getOwnPropertyDescriptor(globalThis, "window");
  t.after(() => {
    for (const [key, descriptor] of [["window", win], ["EventSource", original]]) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else delete globalThis[key];
    }
  });
  globalThis.window = new EventTarget();
  globalThis.EventSource = Stream;
  const stop = followPedal(root, (connected) => received.push(connected), () => {});
  const first = streams[0];
  first.emit(frame);
  first.emit({ ...frame, patch: { ...patch, slot: null } });
  assert.equal(elements["#usbLive"].dataset.ready, "false");
  for (let i = 0; i < 6; i++) {
    t.mock.timers.tick(500);
    first.emit({ reads: i });
  }
  assert.equal(streams.length, 1);
  t.mock.timers.tick(500);
  assert.equal(first.closed, true);
  assert.equal(streams.length, 2);
  first.emit(frame);
  assert.equal(elements["#usbLive"].dataset.ready, "false");
  streams[1].emit(frame);
  assert.equal(elements["#usbLive"].dataset.ready, "true");
  elements["#follow"].onclick();
  streams[1].emit(frame);
  t.mock.timers.tick(4000);
  assert.equal(streams.length, 2);
  assert.deepEqual(received, [false, true, false, false, true, null]);
  stop();
});

test("un cuadro online false no dispara reconexion del lector sano", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const streams = [];
  class Stream {
    constructor() { streams.push(this); }
    close() { this.closed = true; }
    emit(data) { this.onmessage({ data: JSON.stringify(data) }); }
  }
  const elements = {};
  const root = {
    dataset: { live: "true" },
    querySelector: (id) => elements[id] ??= { dataset: {}, replaceChildren() {} },
  };
  const original = Object.getOwnPropertyDescriptor(globalThis, "EventSource");
  const win = Object.getOwnPropertyDescriptor(globalThis, "window");
  t.after(() => {
    for (const [key, descriptor] of [["window", win], ["EventSource", original]]) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else delete globalThis[key];
    }
  });
  globalThis.window = new EventTarget();
  globalThis.EventSource = Stream;
  const stop = followPedal(root, () => {}, () => {});
  streams[0].emit({ online: false, reason: "Sin respuesta MIDI" });
  assert.equal(elements["#usbLive"].dataset.ready, "false");
  assert.equal(elements["#reading"].textContent, "Sin respuesta MIDI");
  t.mock.timers.tick(4000);
  assert.equal(streams.length, 1);
  assert.ok(!streams[0].closed);
  stop();
});
