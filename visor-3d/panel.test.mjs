import { test } from "node:test";
import assert from "node:assert/strict";
import { completePatch, volumeLabel } from "./live.mjs";

test("la precarga distingue cero, datos ausentes y escenas incoherentes", () => {
  const patch = { slot: "89C", name: "Test", scenes: Array.from({ length: 3 }, () => ({ a: [], b: [] })) };
  assert.ok(!completePatch({ patch: { ...patch, slot: undefined }, activeScene: 1 }));
  assert.ok(completePatch({ patch, activeScene: 3 }));
  assert.ok(!completePatch({ patch, activeScene: 4 }));
  assert.ok(!completePatch({ patch, control: true }));
  assert.ok(!completePatch({ patch: { scenes: [null, null, null] } }));
  assert.equal(volumeLabel(4), "+4 dB");
  assert.equal(volumeLabel(0), "0 dB");
  assert.equal(volumeLabel(-12), "-12 dB");
  for (const v of [13, null, undefined]) assert.equal(volumeLabel(v), "Sin dato");
});
import { categories, createPanel } from "./settings.mjs";
import { editor, paramLabel, unverified, withPower } from "./editor.mjs";
function mock(overrides = {}) {
  const patch = { slot: "01A" };
  return createPanel({
    patch: () => patch,
    position: () => 50,
    blocks: () => [],
    jacks: () => 0,
    target: () => "VOLUME",
    control: () => "TAP",
    detection: () => "START",
    mode: () => "PRESET",
    saved: () => false,
    detect: () => {},
    ...overrides,
  });
}
test("cada control del menú global funciona en el simulador sin mandar órdenes", () => {
  const actions = [];
  for (const [section] of categories) {
    const panel = mock();
    panel.show(section);
    for (const [i, row] of panel.rows().entries()) {
      const p = mock({ light: () => assert.fail("El simulador intentó enviar un mensaje") });
      p.show(section);
      if (row.adjust) {
        p.activate(i, 1, false);
        if (p.rows()[i].value === row.value) p.activate(i, -1, false);
        assert.notEqual(p.rows()[i].value, row.value, section + " " + row.name);
      }
      if (row.run) p.activate(i);
      assert.ok(p.description);
      actions.push(section + "/" + row.name);
    }
  }
  assert.ok(actions.length >= 50);
});
test("la grilla distingue ajustes locales, lectura y control bidireccional", () => {
  let ready = false,
    writable = false;
  const p = mock({
    live: () => true,
    panelControl: () => writable,
    lightsReady: () => ready,
    levels: () => (ready ? [0, 90, 20] : null),
    instrument: () => (ready ? 0 : null),
  });
  p.show("grid");
  for (const expected of ["SIN LECTURA", "USB · LECTURA", "USB ↔"]) {
    assert.deepEqual(
      p.rows().map((r) => r.value),
      categories.map(([key]) => (["trim", "brightness", "console"].includes(key) ? expected : "LOCAL")),
    );
    writable = ready;
    ready = true;
  }
});
test("brillo USB espera lectura física y permite movimientos absolutos", () => {
  const sent = [];
  const p = mock({
    live: () => true,
    lightsReady: () => true,
    panelControl: () => true,
    light: (...args) => sent.push(args),
  });
  p.show("brightness");
  p.turn(1, -1);
  p.fader(1, 0.5);
  assert.deepEqual(sent, [
    ["lcd", -1, 10],
    ["led", 0, 4, 2],
  ]);
  assert.equal(p.state.lcd, 10);
  assert.equal(p.state.led, 3);
  assert.equal(p.lightMode, "USB ↔");
});
test("INPUT TRIM separa el cursor, el instrumento confirmado y los niveles locales", () => {
  const sent = [];
  let instrument = 0;
  const p = mock({
    live: () => true,
    panelControl: () => true,
    instrument: () => instrument,
    selectInstrument: (i) => sent.push(i),
  });
  p.show("trim");
  assert.equal(p.trimMode, "USB ↔");
  p.turn(1, -1);
  assert.equal(p.cursor, 5);
  assert.deepEqual(sent, []);
  p.activate();
  assert.deepEqual(sent, [5]);
  assert.equal(p.rows()[0].active, true);
  instrument = 5;
  assert.equal(p.rows()[5].active, true);
  assert.ok(p.rows().every((row) => !row.adjust));
  instrument = null;
  assert.ok(p.rows().every((row) => !row.active));
  assert.equal(p.trimMode, "SIN LECTURA");
  assert.deepEqual(sent, [5]);
});
test("CTRL espera la relectura de la escena y protege las asignaciones externas", () => {
  let value = "TAP",
    writable = true;
  const sent = [];
  const p = mock({
    live: () => true,
    panelControl: () => writable,
    control: () => value,
    assignments: () => [["AMP1", "Class A30", "gain"], ["----"], ["----", "DLY2"], [value]],
    assignCtrl: (v) => sent.push(v),
  });
  p.show("ctrl");
  assert.equal(p.cursor, 3);
  assert.equal(p.rows()[0].pieces[1], "Class A30");
  assert.equal(p.rows()[2].pieces[1], "DLY2");
  p.chooseCtrl("TAP");
  p.chooseCtrl("NONE");
  p.activate(1);
  p.foot(3);
  assert.deepEqual(sent, []);
  p.chooseCtrl("SCENE");
  assert.equal(p.rows()[3].value, "TAP");
  value = "SCENE";
  p.turn(4, -1);
  assert.deepEqual(sent, ["SCENE", "TAP"]);
  writable = false;
  p.activate(3);
  writable = true;
  value = "DLY";
  p.chooseCtrl("SCENE");
  p.activate(3);
  assert.deepEqual(sent, ["SCENE", "TAP"]);
});
test("las doce secciones se pueden recorrer y volver a la misma celda", () => {
  const p = mock();
  p.show("grid");
  assert.equal(p.rows().length, 12);
  for (const [i, [id]] of categories.entries()) {
    p.activate(i);
    assert.equal(p.page, id);
    assert.ok(p.rows().length > 0);
    for (let j = 0; j < p.rows().length; j++) {
      assert.ok(p.description);
      p.move(1);
    }
    p.back();
    assert.equal(p.cursor, i);
  }
});
test("MUTE por perilla espera al panel sin confundir la guía con una pulsación", () => {
  let muted = [false, true, false],
    writable = true;
  const sent = [];
  const p = mock({
    live: () => true,
    panelControl: () => writable,
    levels: () => [5, 100, 100],
    mutes: () => muted,
    mute: (...args) => sent.push(args),
    level: () => assert.fail("MUTE no debe variar el nivel"),
  });
  p.show("console");
  for (const i of [0, 1, 2]) {
    p.activate(i, 0, false);
    p.turn(i, 1, true);
    assert.equal(p.rows()[i].muted, muted[i]);
  }
  muted = [true, false, true];
  assert.match(p.description, /XLR · 100 · MUTE/);
  writable = false;
  p.activate(0);
  writable = true;
  muted = null;
  p.activate(0);
  assert.deepEqual(sent, [
    [0, true],
    [1, false],
    [2, true],
  ]);
});
test("consola USB no salta al tocar la guía y exige relectura", () => {
  let levels = [5, 100, 100],
    writable = true;
  const sent = [];
  const p = mock({
    live: () => true,
    panelControl: () => writable,
    levels: () => levels,
    level: (...a) => sent.push(a),
  });
  p.show("console");
  p.fader(0, 1);
  p.turn(0, 1, true);
  p.activate(1);
  assert.deepEqual(sent, []);
  for (const i of [0, 1, 2]) p.turn(i, -1);
  assert.deepEqual(sent, [
    [0, -1],
    [1, -1],
    [2, -1],
  ]);
  assert.deepEqual(
    p
      .rows()
      .slice(0, 3)
      .map((r) => r.value),
    ["5", "100", "100"],
  );
  levels = [4, 99, 99];
  assert.equal(p.rows()[0].value, "4");
  writable = false;
  p.turn(0, 1);
  levels = null;
  writable = true;
  p.turn(1, -1);
  assert.equal(p.rows()[1].fraction, null);
  assert.equal(sent.length, 3);
  assert.ok(p.rows()[3].local);
});
test("los niveles y mutes son independientes, con acceso a la página USB", () => {
  const p = mock();
  p.show("console");
  p.turn(2, 1, true);
  p.turn(1, -31);
  assert.deepEqual(p.state.levels, [0, 69, 100, 0, 0]);
  assert.equal(p.rows()[2].muted, true);
  p.fader(4, 1);
  assert.equal(p.state.levels[4], 12);
  p.turn(5, 1, true);
  assert.equal(p.page, "usb");
  p.activate(0);
  assert.equal(p.state.reamp, 1);
  p.back();
  assert.equal(p.page, "console");
});
test("seis instrumentos, selección de salida y reguladores de brillo", () => {
  const p = mock();
  p.show("trim");
  p.activate(4);
  p.turn(1, 4);
  assert.deepEqual(p.state.trims, [0, 0, 0, 0, 4, 0]);
  p.show("output");
  p.activate(8);
  assert.equal(p.state.out, 8);
  p.show("brightness");
  p.turn(1, -4);
  p.turn(2, -3);
  assert.equal(p.state.lcd, 6);
  assert.equal(p.state.led, 0);
});
test("editar, agregar y proteger valores provenientes de USB", () => {
  let writable = true,
    sel = "AMP";
  const route = {
    a: [
      {
        block: "AMP",
        id: "AMP",
        model: "Class A30",
        params: { gain: 30, bass: 40, treble: 65 },
        on: true,
      },
    ],
    b: [],
  };
  const api = {
    route: () => route,
    blocks: () => [...route.a, ...route.b],
    selection: () => sel,
    select: (id) => {
      sel = id;
    },
    canEdit: () => writable,
    follow: () => true,
    message: () => {},
  };
  const e = editor(api, {
    AMP: { "Class A30": { gain: {} }, "Plexi 100W": { gain: {} } },
    EFX: { Boost: { level: {} } },
  });
  e.adjust(1, 1);
  assert.equal(route.a[0].params.gain, 31);
  e.browse();
  e.apply("Plexi 100W");
  assert.equal(e.current().model, "Plexi 100W");
  e.browse();
  e.apply("Class A30");
  assert.equal(e.current().params.gain, 31);
  e.browse(true);
  e.apply();
  assert.equal(route.a.length, 2);
  // El + de la fila B agrega en B aunque en A quede lugar.
  e.browse(true, "b");
  e.apply();
  assert.equal(route.a.length, 2);
  assert.equal(route.b.length, 1);
  assert.equal(route.b[0].id, "EFX2");
  writable = false;
  e.adjust(0, 5);
  e.browse(true);
  e.apply();
  assert.equal(e.current().params.level, 50);
  assert.equal(route.a.length, 2);
});

test("la vista CHAIN sigue las tres rutas del LCD y completa 14 casilleros", async () => {
  const { chainLayout } = await import("./editor-display.mjs");
  const fx = (block, n = "") => ({ id: block + n, block });
  const seven = ["NG", "CMP", "AMP", "IR", "MOD", "DLY", "RVB"].map((b) => fx(b));
  const regular = (l) => [...l.top, ...l.bottom].filter((f) => !f || !["DIV", "MIX"].includes(f.block));
  let l = chainLayout(seven, []);
  assert.equal(l.mode, "serial");
  assert.equal(l.top.length, 7);
  assert.equal(l.bottom.filter((f) => f === null).length, 7);
  assert.equal(regular(l).length, 14);
  // DIV y MIX en la fila A: la fila B es la rama paralela y deja lugar al retorno.
  l = chainLayout([fx("DIV"), ...seven.slice(0, 5), fx("MIX"), fx("DLY")], [fx("RVB", 2), fx("MOD", 2)]);
  assert.equal(l.mode, "parallel");
  assert.deepEqual([l.div, l.mix], [0, 6]);
  assert.equal(l.bottom.length, 6);
  // DIV sin MIX: A sale por OUT y B por XLR.
  l = chainLayout([fx("DIV"), ...seven], [fx("DLY", 2), fx("MOD", 2), fx("RVB", 2)]);
  assert.equal(l.mode, "split");
  assert.equal(l.bottom.length, 7);
  assert.equal(regular(l).length, 14);
  // Serie con más de 7 bloques en la fila A: el resto pasa a la fila 2.
  l = chainLayout([...seven, fx("EQ"), fx("EFX")], [fx("DLY", 2)]);
  assert.deepEqual(
    l.bottom.slice(0, 3).map((f) => f.id),
    ["EQ", "EFX", "DLY2"],
  );
  assert.ok(l.pitch <= 118);
});

test("la etapa de potencia abre su página y queda fuera del control en vivo", () => {
  const amp = {
    block: "AMP",
    id: "AMP",
    model: "Class A15",
    on: true,
    params: { inputs: 0, gain: 40, "power amp": 0, bias: 50, level: 60 },
  };
  const mod = { block: "MOD", id: "MOD", model: "CE-2", on: true, params: { rate: 20, depth: 30, "sub d.": 6 } };
  const route = { a: [amp, mod], b: [] };
  let sel = "AMP";
  const e = editor(
    {
      route: () => route,
      blocks: () => route.a,
      selection: () => sel,
      select: (id) => (sel = id),
      canEdit: () => true,
      follow: () => false,
      message: () => {},
    },
    { AMP: { "Class A15": { gain: {} } }, MOD: { "CE-2": { rate: {} } } },
  );
  assert.deepEqual(e.params(amp), ["inputs", "gain", "", "", "power amp", "bias", "level"]);
  assert.equal(paramLabel(amp, "bias"), "CUT");
  amp.params["power amp"] = 4;
  assert.deepEqual(e.params(amp).slice(4), ["power amp", "level"]);
  assert.equal(paramLabel(amp, "power amp"), "SOLID ST.");
  amp.params["power amp"] = 57;
  assert.equal(paramLabel(amp, "power amp"), "SOLID ST.");
  amp.params["power amp"] = 4;
  e.next();
  e.adjust(0, 1);
  assert.equal(amp.params["power amp"], 4);
  e.adjust(0, -1);
  assert.equal(amp.params["power amp"], 3);
  sel = "MOD";
  e.reset();
  e.adjust(2, 1);
  assert.equal(mod.params["sub d."], 6);
  assert.ok(unverified(amp, "level") && unverified(mod, "sub d.") && !unverified(mod, "rate"));
});

test("mover y borrar bloques de la cadena en el simulador", async () => {
  const { cellTarget } = await import("./editor-display.mjs");
  const mk = (id, block = id) => ({ id, block, model: "x", on: true, params: {} });
  const route = { a: [mk("NG"), mk("CMP"), mk("AMP"), mk("DLY")], b: [mk("MOD")] };
  let sel = "CMP",
    writable = true;
  const messages = [];
  const e = editor(
    {
      route: () => route,
      blocks: () => [...route.a, ...route.b],
      selection: () => sel,
      select: (id) => (sel = id),
      canEdit: () => writable,
      follow: () => false,
      message: (m) => messages.push(m),
    },
    {},
  );
  // Soltar CMP sobre DLY: ocupa su lugar y DLY se corre.
  assert.ok(e.moveTo(...Object.values(cellTarget(route.a, route.b, "a", 3))));
  assert.deepEqual(route.a.map((f) => f.id), ["NG", "AMP", "DLY", "CMP"]);
  // A la otra fila, en el primer casillero.
  assert.ok(e.moveTo("b", 0));
  assert.deepEqual(route.b.map((f) => f.id), ["CMP", "MOD"]);
  // Un "+" libre de la fila A agrega al final.
  assert.deepEqual(cellTarget(route.a, route.b, "a", 6), { list: "a", at: 3 });
  assert.ok(e.remove());
  assert.deepEqual(route.b.map((f) => f.id), ["MOD"]);
  assert.match(messages.at(-1), /BORRADO · CMP/);
  // En vivo no se toca la cadena.
  writable = false;
  sel = "AMP";
  assert.equal(e.moveTo("b", 0), false);
  assert.equal(e.remove(), false);
  assert.equal(route.a.length, 3);
});

test("en serie con más de 7 bloques la fila de abajo sigue a la de arriba", async () => {
  const { cellTarget } = await import("./editor-display.mjs");
  const a = Array.from({ length: 9 }, (_, i) => ({ id: "F" + i, block: "EFX" }));
  assert.deepEqual(cellTarget(a, [], "b", 1), { list: "a", at: 8 });
  assert.deepEqual(cellTarget(a, [], "b", 3), { list: "b", at: 0 });
});

test("INPUTS del Class A30 queda primero después de tocarlo", () => {
  const amp = { id: "AMP", block: "AMP", model: "Class A30", on: true, params: { gain: 30, bass: 40 } };
  const e = editor({ blocks: () => [amp], selection: () => "AMP" }, {});
  assert.deepEqual(e.params(amp), ["inputs", "gain", "bass"]);
  amp.params.inputs = 0;
  assert.deepEqual(e.params(amp), ["inputs", "gain", "bass"]);
});

test("withPower solo completa AMP de modelado sin etapa de potencia", () => {
  const img = { id: "AMP", block: "AMP", model: "IMG Captura", on: true, params: { gain: 40 } };
  assert.equal(withPower(img), img);
  const amp = withPower({ id: "AMP", block: "AMP", model: "Twin Rvb", on: true, params: { gain: 40 } });
  assert.deepEqual(amp.params, { gain: 40, "power amp": 3, bias: 50, level: 50 });
});
