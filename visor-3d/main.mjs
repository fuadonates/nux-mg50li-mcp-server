import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { workshop } from "./workshop.mjs";
import { chassis, hardware, dials, switches, disposeGlow } from "./panel.mjs";
import { comparisonPanel } from "./drift.mjs";
import { presetPicker } from "./picker.mjs";
import { slidingPill } from "./pill.mjs";
import { rearPanel } from "./rear.mjs";
import { expression } from "./expression.mjs";
import { screen, colors as fxColors } from "./lcd.mjs";
import { mountRig } from "./connections.mjs";
import { followPedal, volumeLabel } from "./live.mjs";
import { pedalControls } from "./control.mjs";
import { createPanel } from "./settings.mjs";
import { editor, paramLabel, unverified, withPower } from "./editor.mjs";
import { cellTarget, chainLayout } from "./editor-display.mjs";
const library = document.getElementById("backup-data");
// Solo los presets de ejemplo: el respaldo ya trae la etapa de potencia leída de la pedalera.
const presets = library
  ? JSON.parse(library.textContent)
  : PRESET_DATA.map((p) => ({
      ...p,
      scenes: p.scenes.map((s) => ({ ...s, a: s.a.map(withPower), b: s.b.map(withPower) })),
    }));
const root = document.getElementById("mg50"),
  $ = (s) => root.querySelector(s),
  all = (s) => [...root.querySelectorAll(s)];
// Tema Noche de la página (no cambia el color del chasis). El <head> ya lo aplicó al cargar;
// aquí se refleja en el botón y se guarda en este navegador. Funciona aunque falte WebGL.
const themeButton = $("#theme");
function setTheme(night) {
  if (night) document.documentElement.dataset.theme = "noche";
  else delete document.documentElement.dataset.theme;
  themeButton.setAttribute("aria-pressed", String(night));
  try {
    localStorage.setItem("mg50li-tema", night ? "noche" : "claro");
  } catch {}
}
themeButton.setAttribute("aria-pressed", String(document.documentElement.dataset.theme === "noche"));
themeButton.onclick = () => setTheme(document.documentElement.dataset.theme !== "noche");
// Menú Apariencia: se cierra con Escape o con un clic afuera.
const look = $(".look");
look.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !look.open) return;
  look.open = false;
  look.querySelector("summary").focus();
});
document.addEventListener("pointerdown", (e) => {
  if (look.open && !look.contains(e.target)) look.open = false;
});
const stage = $("#stage"),
  msg = $("#msg"),
  tip = $("#tip");
function error(message) {
  msg.hidden = false;
  msg.textContent = message;
  msg.setAttribute("role", "alert");
}
try {
  start();
} catch (e) {
  console.error(e);
  error("Para mostrar la pedalera, abrí el visor en un navegador con WebGL 2.");
}
function start() {
  const renderer = new T.WebGLRenderer({
    alpha: true,
    antialias: true,
    powerPreference: "high-performance",
  });
  const canvas = renderer.domElement;
  canvas.setAttribute(
    "aria-label",
    "Pedalera 3D. Usá también los controles de cámara y preset que están debajo.",
  );
  canvas.setAttribute("role", "img");
  stage.appendChild(canvas);
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = T.NeutralToneMapping;
  renderer.toneMappingExposure = 0.94;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(28, 1, 0.012, 3);
  const pm = new T.PMREMGenerator(renderer),
    room = new RoomEnvironment(),
    env = pm.fromScene(room, 0.022);
  scene.environment = env.texture;
  scene.environmentIntensity = 0.82;
  pm.dispose();
  room.dispose();
  // Selector de preset con búsqueda y mini cadena. En vivo por USB no hay cadena de cada slot.
  const picker = presetPicker($("#preset"), (value) => {
    if (following || value === "") return null;
    const sc1 = presets[+value]?.scenes[0];
    return sc1 ? [...sc1.a, ...sc1.b].filter((f) => f.on).map((f) => fxColors[f.block] ?? "#888") : null;
  });
  for (const group of all(".views, .choice")) slidingPill(group);
  const board = new T.Group();
  scene.add(board);
  board.scale.setScalar(0.001);
  const sun = new T.DirectionalLight(0xffdbab, 1.38);
  sun.position.set(-0.41, 0.56, -0.27);
  scene.add(sun);
  sun.castShadow = true;
  Object.assign(sun.shadow.camera, {
    left: -0.254,
    right: 0.254,
    top: 0.254,
    bottom: -0.254,
    near: 0.1,
    far: 1.4,
  });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.radius = 3.4;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  sun.shadow.bias = -0.00019;
  sun.shadow.normalBias = 0.00034;
  const rim = new T.DirectionalLight(0xe2f0ff, 0.65);
  rim.position.set(0.35, 0.12, 0.48);
  scene.add(rim);
  const fill = new T.DirectionalLight(0xffcb96, 0.82);
  fill.position.set(0.9, 0.085, -0.26);
  scene.add(fill);
  const w = workshop(renderer, board);
  const top = w.group(board, -196.5, 0, -101);
  const print = chassis(w, board);
  const { rear, rocker } = rearPanel(w, board);
  const { knobs, buttons, switches3d, setLED, cap } = hardware(w, top);
  const { deck: foot, hinge } = expression(w, top);
  const lcd = screen(w, top);
  // Sombra de contacto: un halo difuso bajo el chasis y el piso que recibe la sombra del sol.
  // Ambos miran hacia arriba, así que desde abajo no se ven.
  const footprint = new T.Box3().setFromObject(board),
    size = footprint.getSize(new T.Vector3()),
    center = footprint.getCenter(new T.Vector3());
  const halo = document.createElement("canvas");
  halo.width = halo.height = 128;
  const hc = halo.getContext("2d"),
    glow = hc.createRadialGradient(64, 64, 0, 64, 64, 64);
  glow.addColorStop(0, "#000000a6");
  glow.addColorStop(0.55, "#00000040");
  glow.addColorStop(1, "#00000000");
  hc.fillStyle = glow;
  hc.fillRect(0, 0, 128, 128);
  const haloMap = new T.CanvasTexture(halo);
  const contact = new T.Mesh(
    new T.PlaneGeometry(size.x * 1.25, size.z * 1.45),
    new T.MeshBasicMaterial({ map: haloMap, transparent: true, depthWrite: false, toneMapped: false }),
  );
  contact.rotation.x = -Math.PI / 2;
  contact.position.set(center.x, footprint.min.y - 0.0004, center.z);
  contact.renderOrder = -1;
  scene.add(contact);
  const floor = new T.Mesh(
    new T.PlaneGeometry(size.x * 2.2, size.z * 2.6),
    new T.ShadowMaterial({ opacity: 0.14, depthWrite: false }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(center.x, footprint.min.y - 0.0003, center.z);
  floor.receiveShadow = true;
  scene.add(floor);
  const hits = [];
  const target = w.basic(0, { visible: false });
  function tag(o, name, fn, drag) {
    o.userData.hit = { name, fn, drag };
    hits.push(o);
  }
  if (library) $("#compareLink")?.remove();
  const comparison = comparisonPanel(root, selectEffect, update);
  let idx = presets.findIndex((p) => p.slot === (comparison ? "95B" : "98A")),
    homeScreen = !comparison,
    sc = 1,
    exp = 50,
    view = comparison || location.hash === "#lcd" ? 6 : 0,
    master = 2,
    volume = 0,
    notice = "",
    timer,
    selected = null,
    power = "on",
    dark = false,
    cableCount = 0;
  if (comparison && !presets[idx]?.versions)
    idx = presets.findIndex((p) => p.versions?.length);
  let observed = null,
    following = false,
    lastEXP = null,
    observedChange = "";
  const saved = new Map(),
    working = new Map();
  // Borrador de cadena en modo USB: se edita en el visor y se guarda en la pedalera con
  // confirmación. Los bloques que ya están en la pedalera siguen sus valores en vivo.
  let draft = null;
  const active = () => (draft?.view ?? observed) || working.get(idx) || presets[idx];
  // Páginas propias del visor que no son controles del catálogo. "level" solo lo es en el AMP.
  const NOT_PARAMS = ["sub d."],
    NOT_AMP_PARAMS = ["power amp", "bias", "level", "sub d."];
  // El servidor no escribe en slots vacíos: se crean con las herramientas de presets.
  const EMPTY_NAME = "USER'S EMPTY";
  // El bloque de la pedalera que corresponde a uno del borrador, si sigue igual.
  function liveMatch(f, n = sc - 1) {
    if (!observed || f.pos == null) return null;
    const live = observed.scenes[n];
    return (
      [...live.a, ...live.b].find((o) => o.pos === f.pos && o.block === f.block && o.model === f.model) ??
      null
    );
  }
  const isLive = (f) => !draft || !!liveMatch(f);
  const shapeOf = (scenes, own) =>
    JSON.stringify(
      scenes.map((s, n) =>
        ["a", "b"].map((row) =>
          s[row].map((f) =>
            !own || liveMatch(f, n) ? [f.pos, f.block, f.model] : [null, f.block, f.model, f.on, f.params],
          ),
        ),
      ),
    );
  const unsaved = () => !!draft && observed && shapeOf(draft.scenes, true) !== shapeOf(observed.scenes, false);
  function syncDraft(wasDirty = false) {
    if (!remote.active || !observed?.scenes?.every((s) => [...s.a, ...s.b].every((f) => f.pos))) {
      if (draft && wasDirty) flash("CADENA DEL VISOR DESCARTADA");
      draft = null;
      return;
    }
    const other = draft && (draft.slot !== observed.slot || draft.name !== observed.name);
    if (!draft || other || !unsaved()) {
      if (other && wasDirty) flash("CADENA DEL VISOR DESCARTADA");
      draft = { slot: observed.slot, name: observed.name, scenes: structuredClone(observed.scenes) };
    } else
      draft.scenes.forEach((s, n) => {
        const { a, b } = s;
        Object.assign(s, structuredClone(observed.scenes[n]), { a, b });
        for (const f of [...a, ...b]) {
          const o = liveMatch(f, n);
          if (o) Object.assign(f, { on: o.on, params: { ...o.params } });
        }
      });
    draft.view = { ...observed, scenes: draft.scenes };
  }
  function saveCommand() {
    const entry = (n) => (f) =>
      liveMatch(f, n)
        ? { pos: f.pos, block: f.block, model: f.model, on: f.on }
        : {
            pos: null,
            block: f.block,
            model: f.model,
            on: f.on,
            params: Object.fromEntries(
              Object.entries(f.params).filter(
                ([k, v]) => !(f.block === "AMP" ? NOT_AMP_PARAMS : NOT_PARAMS).includes(k) && Number.isInteger(v),
              ),
            ),
          };
    return {
      op: "save",
      value: draft.slot,
      name: draft.name,
      scenes: draft.scenes.map((s, n) => ({ a: s.a.map(entry(n)), b: s.b.map(entry(n)) })),
    };
  }
  const saveDialog = root.querySelector("#savePedal");
  function askSave() {
    if (!unsaved()) return flash("SIN CAMBIOS DE CADENA");
    const writable = draft.name !== EMPTY_NAME;
    saveDialog.querySelector("p").textContent = writable
      ? "Se respalda " +
        draft.slot +
        " y se escribe en " +
        draft.slot +
        " · " +
        draft.name +
        " la cadena del visor, junto con los cambios de perillas, CTRL y volumen que suenan ahora. Después la pedalera vuelve a cargar el preset."
      : "El slot está vacío. Un preset nuevo se crea con las herramientas de presets; podés descartar la cadena del visor.";
    saveDialog.querySelector('button[value="save"]').hidden = !writable;
    saveDialog.querySelector('button[value="save"]').textContent = "Guardar en " + draft.slot;
    saveDialog.showModal();
  }
  saveDialog.addEventListener("close", () => {
    const choice = saveDialog.returnValue;
    saveDialog.returnValue = "";
    if (choice === "save" && unsaved()) remote.send(saveCommand());
    else if (choice === "discard" && draft) {
      draft = null;
      syncDraft();
      selected = null;
      edit.reset();
      update();
    }
  });
  $("#pedalSave").addEventListener("click", askSave);
  root.addEventListener("pedalsaved", () => {
    draft = null;
    selected = null;
    edit.reset();
    syncDraft();
    update();
  });
  const indicator = () =>
    power !== "on" ? -1 : observed ? "ABC".indexOf(observed.slot.at(-1)) : idx % 3;
  const route = () => active().scenes[sc - 1];
  const blocks = () => [...route().a, ...route().b];
  // Casillero "+" vacío elegido con la perilla: { row: "a" | "b", i }.
  let freeFocus = null;
  // Modo MOVE: la perilla de edición lleva el bloque elegido por la cadena.
  let moving = false;
  // Último bloque elegido: la vista cadena lo marca y MOVE o COPY actúan sobre él.
  let lastBlock = null;
  const onlySim = (what) => flash(what + " · SOLO SIMULADOR");
  // Dónde queda el bloque elegido si se suelta en el casillero (row, i). Se ancla al bloque
  // que ocupa ese casillero: al avanzar en la misma fila queda después de él y si no, antes.
  // Un "+" lleva al final de su fila. null si el bloque no cambiaría de lugar.
  function planMove(row, i) {
    const r = route(),
      fx = edit.current();
    if (!fx) return null;
    const { list, at } = cellTarget(r.a, r.b, row, i),
      target = r[list][at],
      from = r.a.includes(fx) ? "a" : "b",
      origin = r[from].indexOf(fx);
    if (target === fx) return null;
    const rest = r[list].filter((f) => f !== fx);
    const to = !target
      ? rest.length
      : rest.indexOf(target) + (from === list && origin < at ? 1 : 0);
    return from === list && to === origin ? null : { list, at: to };
  }
  function moveSelected(row, i) {
    if (!canShape()) {
      onlySim("MOVER");
      return false;
    }
    const plan = planMove(row, i);
    if (!plan || !edit.moveTo(plan.list, plan.at)) return false;
    flash("MOVIDO · " + selected);
    update();
    return true;
  }
  // Un paso de la perilla en modo MOVE: al casillero siguiente o anterior, "+" incluidos.
  function stepMove(delta) {
    const net = chainLayout(route().a, route().b),
      cells = [
        ...net.top.map((item, i) => ({ item, row: "a", i })),
        ...net.bottom.map((item, i) => ({ item, row: "b", i })),
      ];
    const fx = edit.current(),
      at = cells.findIndex(({ item }) => item && item === fx);
    if (at < 0) return;
    if (!canShape()) return onlySim("MOVER");
    // Pasa de largo los casilleros donde el bloque quedaría igual (por ejemplo el "+" que sigue
    // al último bloque de la fila).
    for (let to = at + Math.sign(delta); cells[to]; to += Math.sign(delta))
      if (planMove(cells[to].row, cells[to].i)) return moveSelected(cells[to].row, cells[to].i);
  }
  const targetName = () => active().expression ?? route().target ?? active().target;
  const control = () =>
    following
      ? (route().ctrl ?? "----")
      : (active().control ?? route().ctrl ?? active().ctrl ?? "SCENE");
  const stmp = (i) =>
    active()["stomp" + i] ?? blocks().filter((f) => !["DIV", "MIX"].includes(f.block))[i]?.id ?? "OFF";
  let mode = "PRESET",
    tempo = 0,
    lastTap = 0,
    pending = "",
    lastManual = 90;
  const canEdit = () => !following && power === "on";
  // Cambiar la cadena: en el simulador, o en USB sobre el borrador.
  const canShape = () => power === "on" && (!following || (remote.active && !!draft));
  const remote = pedalControls(root);
  let lightsReady = false;
  let instrument = null;
  let levels = null;
  let mutes = null;
  const outputs = ["phones", "output", "xlr"];
  const usbSlots = Array.from(
    { length: 297 },
    (_, i) => String(1 + Math.floor(i / 3)).padStart(2, "0") + "ABC"[i % 3],
  );
  let catalog = null;
  let listedPreset = null;
  function updateUsbOptions(p) {
    const select = $("#preset");
    if (select.options.length !== usbSlots.length || select.options[0].value !== usbSlots[0]) {
      select.replaceChildren(...usbSlots.map((slot) => new Option(slot, slot)));
      listedPreset = null;
    }
    if (listedPreset?.slot !== p.slot || listedPreset.name !== p.name) {
      usbSlots.forEach((slot, i) => {
        const name = slot === p.slot ? p.name : catalog?.names[slot];
        const backup = catalog?.backup[slot];
        const label =
          name != null
            ? name || "Sin nombre"
            : backup != null
              ? (backup || "Sin nombre") + " · respaldo"
              : catalog?.pending === 0
                ? "Sin lectura"
                : "Leyendo…";
        const option = select.options[i];
        const text = slot + " / " + label;
        if (option.text !== text) option.text = text;
      });
      listedPreset = p;
    }
    if (select.value !== p.slot) select.value = p.slot;
    select.disabled = false;
  }
  function receiveCatalog(next) {
    catalog = next;
    listedPreset = null;
    if (remote.active && observed) updateUsbOptions(observed);
  }
  function usbPreset(i) {
    if (!remote.active) return;
    if (unsaved()) {
      askSave();
      return;
    }
    remote.preset(usbSlots[T.MathUtils.euclideanModulo(i, usbSlots.length)]);
    $("#preset").value = observed.slot;
    picker.sync();
  }
  function toggleBlock(f) {
    if (!f) return;
    if (remote.active && isLive(f)) {
      const cmd = { op: "block", block: f.id };
      remote.send({ ...cmd, value: !remote.last(cmd, f.on) });
    } else if (canShape()) {
      f.on = !f.on;
      refresh();
    }
  }
  const panel = createPanel({
    live: () => following,
    panelControl: () => remote.active,
    assignments: () => route().assignments,
    assignCtrl(value) {
      if (remote.active && value !== control()) remote.send({ op: "ctrl", value });
    },
    lightsReady: () => lightsReady,
    levels: () => levels,
    mutes: () => mutes,
    mute(index, value) {
      if (remote.active && levels && mutes && outputs[index] && value !== mutes[index])
        remote.send({ op: "mute", key: outputs[index], value });
    },
    level(index, n) {
      if (!remote.active || !levels || index < 0 || index > 2) return;
      const cmd = { op: "level", key: outputs[index] };
      const current = remote.last(cmd, levels[index]);
      const value = T.MathUtils.clamp(current + n, 0, 100);
      if (current !== value) remote.send({ ...cmd, value });
    },
    instrument: () => instrument,
    selectInstrument(value) {
      if (
        !remote.active ||
        instrument === null ||
        value === remote.last({ op: "instrument" }, instrument)
      )
        return;
      remote.send({ op: "instrument", value });
    },
    light(key, n, max, absolute) {
      if (!lightsReady || !remote.active) return;
      const cmd = { op: "brightness", key };
      const value = absolute ?? T.MathUtils.clamp(remote.last(cmd, panel.state[key]) + n, 0, max);
      if (value === remote.last(cmd, panel.state[key])) return;
      remote.send({ ...cmd, value });
    },
    patch: () => (following ? { ...active() } : active()),
    blocks,
    position: () => exp,
    jacks: () => cableCount,
    control,
    stomp: stmp,
    target: targetName,
    detection: () => (following ? "USB" : $("#power").disabled ? "STOP" : "START"),
    detect: () => {
      if (root.dataset.live === "true") $("#follow").click();
      else $("#detect").click();
    },
    rear: () => snap(2),
    ports: () => {
      if ($("#rig").hidden) $("#rigToggle").click();
      else snap(2);
    },
    message: (s) => {
      pending = s;
    },
    mode: () => mode,
    setMode: (m) => {
      mode = m;
      homeScreen = true;
      pending = m;
    },
    save: () => {
      if (canEdit()) saved.set(idx, structuredClone(active()));
    },
    saved: () => saved.has(idx),
    restore: (original) => {
      if (canEdit()) {
        working.set(idx, structuredClone(original ? presets[idx] : saved.get(idx)));
        selected = null;
        homeScreen = true;
        edit.reset();
      }
    },
    compare: () => $("#compare")?.scrollIntoView({ block: "center" }),
  });
  const edit = editor(
    {
      blocks,
      route,
      selection: () => selected,
      canEdit: canShape,
      follow: () => panel.state.follow,
      select: selectEffect,
      message: (s) => {
        pending = s;
      },
    },
    FX_CATALOG,
  );
  function refresh() {
    if (!following && !panel.state.s3 && sc === 3) sc = 1;
    update();
    if (pending) {
      const s = pending;
      pending = "";
      flash(s);
    }
  }
  function open(id) {
    if (power !== "on") return;
    if (following && id === "save") {
      if (remote.active && draft) askSave();
      else flash("GUARDÁ EN LA MG-50Li");
      return;
    }
    panel.show(id);
    edit.close();
    if (view !== 3 && view !== 6) snap(3);
    refresh();
  }
  const shortcut = (i) => open(["modes", "ctrl", "image", "trim", "console"][i]);
  function back() {
    freeFocus = null;
    moving = false;
    if (panel.page) panel.back();
    else if (edit.picker) edit.close();
    else if (selected) {
      selected = null;
      edit.reset();
    } else homeScreen = true;
    refresh();
  }
  function browse(add = false, row = null) {
    freeFocus = null;
    if (!canShape() && (add || !observed)) {
      // En vivo no hay orden USB verificada para agregar ni cambiar bloques.
      flash(add ? "AGREGAR · SIMULADOR" : "MODELOS · SIMULADOR");
      return;
    }
    if (!add && !selected) selected = blocks().find((f) => f.id === "AMP")?.id || blocks()[0]?.id;
    homeScreen = false;
    edit.browse(add, row);
    refresh();
  }
  function apply(name) {
    if (following && !canShape()) {
      if (name) edit.preview(name);
      pending = "VISTA PREVIA";
      refresh();
      return;
    }
    edit.apply(name);
    refresh();
  }
  function adjust(i, n) {
    if (remote.active && isLive(edit.current() ?? {})) {
      const fx = edit.current(),
        key = edit.params(fx)[edit.page * 4 + i];
      if (!key || !Number.isFinite(fx.params[key])) return;
      if (unverified(fx, key)) {
        flash("SOLO LECTURA · " + key.toUpperCase());
        return;
      }
      const cmd = { op: "param", block: fx.id, key };
      const v = remote.last(cmd, fx.params[key]);
      const rule = FX_CATALOG[fx.block]?.[fx.model]?.[key];
      const min = rule?.min ?? 0,
        max = Array.isArray(rule) ? rule.length - 1 : rule?.type === "boolean" ? 1 : (rule?.max ?? 100);
      const value =
        min === 0 && max === 1
          ? T.MathUtils.euclideanModulo(v + n, 2)
          : T.MathUtils.clamp(v + n, min, max);
      remote.send({ ...cmd, value });
      return;
    }
    edit.adjust(i, n);
    refresh();
  }
  function fxButton(i, fx) {
    if (i === 0) {
      if (canEdit()) open("modes");
      return;
    }
    freeFocus = null;
    selected = fx.id;
    if (i <= 2) browse(false);
    else if (i === 3 ? !canShape() : !canEdit()) {
      homeScreen = false;
      update();
      onlySim(i === 3 ? "MOVER" : "COPY");
    } else if (i === 3 && ["DIV", "MIX"].includes(fx.block)) {
      homeScreen = false;
      update();
      flash(fx.block + " · NO SE MUEVE");
    } else if (i === 3) {
      // Como en la pedalera: MOVE activa el modo, la perilla mueve y al presionarla se confirma.
      moving = !moving;
      homeScreen = false;
      update();
      flash(moving ? "MOVER · GIRÁ LA PERILLA" : "MOVER · LISTO");
    } else {
      edit.copy();
      refresh();
    }
  }
  function key(i, long = false) {
    if (power !== "on") return;
    if (i === 0 && long) {
      panel.show("");
      browse();
      return;
    }
    if (i === 1) {
      if (long) {
        panel.show("");
        homeScreen = true;
        selected = null;
        edit.reset();
        update();
      } else back();
      return;
    }
    if (i === 2) {
      if (panel.ready) {
        panel.activate();
        refresh();
      } else open("save");
      return;
    }
    if (i === 3) {
      if (panel.page) {
        panel.show("");
        update();
      } else open("grid");
      return;
    }
    if (panel.page) {
      panel.activate();
      refresh();
    } else if (edit.picker) apply();
    else if (selected) browse();
    else selectEffect(blocks().find((f) => f.id === "AMP")?.id || blocks()[0]?.id || null);
  }
  for (const [i, id] of ["editKey", "backKey", "saveKey", "globalMenu"].entries()) {
    const el = $("#" + id);
    if (!el) continue;
    if (i !== 0) {
      el.onclick = () => key(i);
      continue;
    }
    let timer,
      held = false;
    el.title = "Mantené presionado para ver módulos y modelos";
    el.onpointerdown = (e) => {
      if (!e.isPrimary || e.button !== 0) return;
      held = false;
      timer = setTimeout(() => {
        held = true;
        key(0, true);
      }, 650);
    };
    el.onpointerup = el.onpointercancel = el.onpointerleave = () => clearTimeout(timer);
    el.oncontextmenu = (e) => e.preventDefault();
    el.onclick = (e) => {
      if (!held || e.detail === 0) key(0);
      held = false;
    };
  }
  canvas.tabIndex = 0;
  canvas.addEventListener("keydown", (e) => {
    // Ctrl, Alt y Cmd quedan para el navegador (Ctrl+C, Ctrl+E, Ctrl+S).
    if (power !== "on" || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === "g") key(3);
    else if (k === "c") open("ctrl");
    else if (k === "escape") back();
    else if (k === "m" && selected && edit.current() && !edit.picker && !panel.page && !homeScreen)
      fxButton(3, edit.current());
    else if (
      (k === "delete" || k === "backspace") &&
      selected &&
      edit.current() &&
      !edit.picker &&
      !panel.page &&
      !homeScreen
    ) {
      if (!canShape()) onlySim("BORRAR");
      else if (edit.remove()) {
        if (lastBlock === selected) lastBlock = null;
        selected = null;
        moving = false;
        update();
      }
    }
    else if (k === "enter") {
      if (!e.repeat) key(0);
    } else if (k === "s") key(2);
    else if (k === "arrowup" || k === "arrowdown") turn(5, k === "arrowdown" ? 1 : -1, true);
    // E presiona la perilla de edición; mantenerla apretada no repite.
    else if (k === "e") {
      if (!e.repeat) turn(5, 1, false);
    }
    else if (k === "arrowleft" || k === "arrowright")
      turn(following && panel.page === "console" ? panel.cursor : 1, k === "arrowright" ? 1 : -1, true);
    else return;
    e.preventDefault();
  });
  function drawLCD() {
    $("#lcdMode").disabled = power !== "on";
    $("#ctrlKey").disabled = power !== "on";
    $("#ctrlKey").setAttribute("aria-pressed", String(panel.page === "ctrl"));
    const photo = active().slot === "98A" && power === "on" && !$("#power").disabled;
    $("#lcdMode span").textContent =
      panel.page || edit.picker || selected ? "Ver inicio" : homeScreen ? "Ver cadena" : "Ver inicio";
    root.dataset.screen =
      power !== "on"
        ? power
        : following && !observed
          ? "sync"
          : panel.page || (edit.picker ? "models" : homeScreen ? "home" : selected ? "effect" : "chain");
    // Estado legible para las pruebas y la accesibilidad: selector, bloque y página.
    root.dataset.picker = edit.picker ? edit.category + "/" + edit.model : "";
    root.dataset.selected = selected ?? "";
    root.dataset.page = String(edit.page);
    const global = $("#globalMenu");
    if (global) global.setAttribute("aria-pressed", String(!!panel.page));
    $("#status").textContent = following
      ? observed
        ? remote.active
          ? "Control USB ↔ · Cambios en vivo sin guardar"
          : "Solo lectura · EXP estimado por destino"
        : "Esperando datos por USB"
      : photo
        ? "Indicadores de referencia · Sin telemetría"
        : "Simulación visual · Sin audio ni escritura MIDI";
    if (panel.page) $("#status").textContent = "Menú local · " + panel.description;
    if (following && panel.page === "grid") $("#status").textContent = panel.description;
    if (following && panel.page === "console")
      $("#status").textContent =
        (panel.cursor < 3 ? panel.consoleMode : "LOCAL") + " · " + panel.description;
    if (following && panel.page === "ctrl")
      $("#status").textContent =
        "CTRL · S" +
        sc +
        " · " +
        control() +
        (panel.ctrlEditable ? " · USB ↔ · TAP o SCENE sin guardar" : " · Solo lectura USB");
    if (following && panel.page === "trim")
      $("#status").textContent =
        panel.trimMode +
        " · INPUT TRIM · " +
        (instrument === null
          ? "Sin lectura"
          : "INST " + (instrument + 1) + " activo · Selección de instrumento");
    if (following && edit.picker && !panel.page)
      $("#status").textContent = "Vista previa · El modelo de la pedalera se conserva";
    if (following && panel.page === "brightness")
      $("#status").textContent =
        (!lightsReady
          ? "Brillo sin lectura USB"
          : remote.active
            ? "Control USB ↔"
            : "Solo lectura USB") +
        " · " +
        panel.description;
    // Precarga: conectado al lector pero sin la primera lectura completa, la pantalla no
    // muestra el preset de la biblioteca como si fuera el de la pedalera.
    const shownPower = power === "on" && following && !observed ? "sync" : power;
    // Las lecturas viven fuera del simulador y del borrador de la cadena.
    const db = following ? observed?.scenes[sc - 1].volume : route().volume ?? volume;
    if (homeScreen && !panel.page && !edit.picker && !selected) {
      const buses = following ? levels : panel.state.levels;
      knobs[1].rotation.y = Number.isInteger(db) && Math.abs(db) <= 12 ? -db * (2.6 / 12) : 0;
      knobs[3].rotation.y = buses ? (50 - buses[2]) * 0.052 : 0;
      knobs[4].rotation.y = buses ? (50 - buses[0]) * 0.052 : 0;
    }
    lcd.draw(active(), sc, selected, notice, shownPower, homeScreen, photo, {
      panel,
      edit,
      live: following,
      marks: comparison?.show(presets[idx], active(), sc, selected, following),
      reading: $("#reading")?.textContent,
      mode,
      tempo: following ? (active().tempo ?? 0) : tempo || active().tempo || 0,
      target: targetName(),
      volume: db,
      volumeText: volumeLabel(db),
      levels,
      mutes,
      homeShown: following ? null : homeShown,
      back,
      apply,
      browse,
      adjust,
      open,
      refresh,
      shortcut,
      scene: changeScene,
      fxButton,
      free: freeFocus,
      moving,
      last: lastBlock,
      select: (id) => selectEffect(id === selected ? null : id),
    });
  }
  function toggleLCD() {
    homeScreen = panel.page || edit.picker || selected ? true : !homeScreen;
    panel.show("");
    edit.reset();
    selected = null;
    update();
  }
  $("#lcdMode").onclick = toggleLCD;
  $("#ctrlKey").onclick = () => (panel.page === "ctrl" ? back() : open("ctrl"));
  // Por qué un control no responde, para decirlo en vez de dejarlo gris.
  // Corto para el LCD; con long, la explicación para el título del control.
  function blockedReason(long = false) {
    if (!following) return "";
    if (!observed) return long ? "Esperando la primera lectura por USB" : "ESPERANDO USB";
    if (!remote.active)
      return long ? "Solo lectura: abrí el visor sin -SoloLectura para controlar la pedalera" : "SOLO LECTURA";
    return "";
  }
  function flash(t) {
    notice = t;
    drawLCD();
    dirty();
    clearTimeout(timer);
    timer = setTimeout(() => {
      notice = "";
      drawLCD();
      dirty();
    }, 1550);
  }

  function selectEffect(id) {
    freeFocus = null;
    if (id) lastBlock = id;
    panel.show("");
    edit.reset();
    homeScreen = false;
    selected = id;
    update();
  }
  // Como en la pedalera, la perilla recorre la cadena entera, casilleros "+" vacíos incluidos.
  function nextBlock(delta) {
    const net = chainLayout(route().a, route().b),
      cells = [
        ...net.top.map((item, i) => ({ item, row: "a", i })),
        ...net.bottom.map((item, i) => ({ item, row: "b", i })),
      ].filter(({ item }) => !item || !["DIV", "MIX"].includes(item.block));
    if (!cells.length) return;
    const at = cells.findIndex(({ item, row, i }) =>
      freeFocus ? !item && row === freeFocus.row && i === freeFocus.i : item?.id === selected,
    );
    const from = at < 0 ? (delta > 0 ? -1 : 0) : at;
    const next = cells[T.MathUtils.euclideanModulo(from + delta, cells.length)];
    if (next.item) return selectEffect(next.item.id);
    panel.show("");
    edit.reset();
    selected = null;
    homeScreen = false;
    freeFocus = { row: next.row, i: next.i };
    update();
  }
  tag(
    lcd.display,
    (hit) => {
      const action = lcd.touch(hit.uv);
      if (action) return action.name;
      const fx = lcd.at(hit.uv);
      return fx ? fx.id + " · " + fx.model : homeScreen ? "Ver cadena" : "Ver inicio";
    },
    (hit) => {
      const action = lcd.touch(hit.uv);
      if (action) {
        action.run(hit.uv.x * 1056, (1 - hit.uv.y) * 594);
        refresh();
        return;
      }
      if (panel.page || edit.picker) return;
      const fx = lcd.at(hit.uv);
      if (fx) selectEffect(fx.id === selected ? null : fx.id);
      else toggleLCD();
    },
  );
  buttons.forEach((o, i) => {
    const p = o.position;
    tag(
      w.box(20, 5, 10, target, p.x, p.y, p.z, top),
      [
        "EDIT · Mantené para ver módulos y modelos",
        "Atrás · Mantené para inicio",
        "SAVE · Sesión local",
        "GLOBAL SETTING",
      ][i],
      (_, hold) => key(i, hold),
    );
    if (i === 0) hits.at(-1).userData.holdEdit = true;
  });
  const names = [
    "SEL · Modos / arrastrá para cambiar preset",
    "CTRL / EXP · Volumen",
    "IMAGE",
    "INPUT TRIM · Girar: nivel XLR",
    "OUTPUT CONSOLE · Girar: auriculares",
    "EDIT · Bloques",
    "Volumen master",
  ];
  // Nivel que muestra un acceso de la pantalla de inicio mientras se gira su perilla.
  let homeShown = null,
    homeShownTimer = 0;
  function homeLevel(bus, steps, tile) {
    let value;
    if (following) {
      if (!remote.active || !levels) return flash(blockedReason() || "SIN LECTURA DE NIVELES");
      const cmd = { op: "level", key: outputs[bus] };
      const current = remote.last(cmd, levels[bus]);
      value = T.MathUtils.clamp(current + steps, 0, 100);
      if (value !== current) remote.send({ ...cmd, value });
      // La posición se actualiza con la confirmación USB, nunca con la propuesta.
      return;
    } else {
      value = T.MathUtils.clamp(panel.state.levels[bus] + steps, 0, 100);
      panel.state.levels[bus] = value;
    }
    homeShown = { tile, value };
    clearTimeout(homeShownTimer);
    homeShownTimer = setTimeout(() => {
      homeShown = null;
      drawLCD();
      dirty();
    }, 1500);
    refresh();
  }
  function turn(i, steps, dragging) {
    if (panel.page && i < 6) {
      if (following && panel.page === "save") return;
      panel.turn(i, steps, !dragging);
      refresh();
      return;
    }
    // Presionar la perilla sobre un "+" abre Agregar en esa fila.
    if (i === 5 && !dragging && freeFocus && !selected && !homeScreen && !edit.picker && !panel.page) {
      const { row } = freeFocus;
      freeFocus = null;
      browse(true, row);
      return;
    }
    if (edit.picker && i < 6) {
      if (dragging) {
        edit.moveList(i, steps);
        refresh();
      } else apply();
      return;
    }
    if (following && !remote.active && i !== 5) return flash(blockedReason());
    if (following && i === 6) return flash("MASTER · CONTROL FÍSICO");
    if (i === 6) {
      master = dragging
        ? T.MathUtils.clamp(master + steps * 2, 0, 100)
        : master === 100
          ? 0
          : Math.min(100, master + 10);
      knobs[i].rotation.y = (50 - master) * 0.052;
      flash("MASTER   " + master + " %");
      return;
    }
    if (dragging && homeScreen && !selected && i >= 1 && i <= 4) {
      if (i === 2) return;
      if (following && i === 1) return flash("VOL · CONTROL FÍSICO");
      if (following) return homeLevel(i === 3 ? 2 : 0, steps, i);
    }
    knobs[i].rotation.y -= steps * 0.37;
    if (moving && selected && i === 5) {
      if (dragging) stepMove(steps);
      else {
        moving = false;
        flash("MOVER · LISTO");
      }
      return;
    }
    if (selected && i !== 6) {
      if (i === 5 && dragging) nextBlock(steps);
      else if (i === 5) {
        toggleBlock(edit.current());
      } else if (i === 0) {
        edit.next();
        refresh();
      } else adjust(i - 1, steps);
      return;
    }
    if (!homeScreen && i > 0 && i < 5 && blocks().length) {
      // Con foco en un "+", MODULE y MODEL abren Agregar en esa fila.
      if (freeFocus && (i === 1 || i === 2)) return browse(true, freeFocus.row);
      const fx =
        blocks().find((f) => f.id === lastBlock) || blocks().find((f) => f.id === "AMP") || blocks()[0];
      fxButton(i, fx);
      return;
    }
    if (!dragging && i < 5) {
      shortcut(i);
      return;
    }
    if (i === 0 && remote.active) usbPreset(usbSlots.indexOf(observed.slot) + steps);
    else if (i === 0) choose(idx + steps * (panel.state.rolling ? -1 : 1));
    // Como en la pedalera: la 3 regula la salida XLR y la 4 la de auriculares (CONSOLE).
    // Las escenas se cambian con los pedales, no con estas perillas.
    else if ((i === 3 || i === 4) && homeScreen) homeLevel(i === 3 ? 2 : 0, steps, i);
    else if (i === 3 || i === 4) return;
    else if (i === 5) nextBlock(steps);
    else if (i === 2) return;
    else if (!following) {
      volume = T.MathUtils.clamp((route().volume ?? volume) + steps, -12, 12);
      route().volume = volume;
      flash("PRESET VOL   " + volume + " dB");
    }
  }
  for (const [i, x] of dials.entries()) {
    const big = i > 4;
    tag(
      w.cyl(big ? 10 : 7.3, big ? 15.2 : 12, target, x, big ? 50.5 : 49, big ? 46 : 106, top),
      () =>
        panel.page
          ? panel.description
          : selected && i > 0 && i < 5
            ? edit.params(edit.current())[edit.page * 4 + i - 1] || "Sin parámetro"
            : names[i],
      () => turn(i, 1, false),
      { knob: i },
    );
  }
  knobs[6].rotation.y = (50 - master) * 0.052;
  const presses = new Map();
  for (const [i, [x, z]] of switches.entries()) {
    tag(
      w.cyl(i >= 4 ? 14.4 : 11.8, i >= 4 ? 26 : 14.5, target, x, i >= 4 ? 55 : 49.5, z, top),
      () =>
        following && !remote.active
          ? "Solo lectura · Usá la pedalera física"
          : i < 3
            ? mode === "SCENE"
              ? "Escena " + (i + 1)
              : mode === "STOMP"
                ? stmp(i)
                : "Preset " +
                  (remote.active
                    ? observed.slot.slice(0, 2) + "ABC"[i]
                    : presets[Math.floor(idx / 3) * 3 + i].slot)
            : ["CTRL · " + control() + " / mantener para afinador", "Banco anterior", "Banco siguiente"][
                i - 3
              ],
      (_, hold) => {
        if (following && !remote.active) return;
        if (panel.page) {
          panel.foot(i);
          refresh();
        } else if (hold && i === 3) open("tuner");
        else if (hold && i >= 4) open("looper");
        else if (i < 3 && mode === "SCENE") changeScene(i + 1);
        else if (i < 3 && mode === "STOMP") {
          const f = blocks().find((f) => f.id === stmp(i));
          if (f) {
            toggleBlock(f);
            selectEffect(f.id);
          }
        } else if (remote.active && i !== 3) {
          const pos = usbSlots.indexOf(observed.slot);
          usbPreset(i < 3 ? pos - (pos % 3) + i : pos + (i === 4 ? -3 : 3));
        } else if (i < 3) choose(Math.floor(idx / 3) * 3 + i);
        else if (i === 3 && control() === "TAP") {
          if (following) return flash("TAP · CONTROL FÍSICO");
          const now = performance.now(),
            dt = now - lastTap;
          if (lastTap && dt >= 250 && dt <= 2000) tempo = Math.round(60000 / dt);
          lastTap = now;
          flash(tempo ? tempo + " BPM" : "TAP");
        } else if (i === 3 && control() === "SCENE")
          changeScene((sc % (following || panel.state.s3 ? 3 : 2)) + 1);
        else if (i === 3) {
          const f = blocks().find((f) => f.id === control());
          if (f) {
            toggleBlock(f);
            selectEffect(f.id);
          }
        } else choose(idx + (i === 4 ? -3 : 3));
        if (!reduced.matches) presses.set(switches3d[i], performance.now());
        dirty();
      },
    );
  }
  function pedalPosition(hit) {
    if (following && !remote.active) return;
    const pt = foot.worldToLocal(hit.point.clone());
    changeExp(Math.round(50 - pt.z / 1.78), true);
  }
  const tread = w.box(73, 12, 181, target, 0, 2, 0, foot);
  tag(tread, "EXP · Arrastrá de punta a talón", pedalPosition, { pedal: true });
  w.pack(board);
  const orbit = new OrbitControls(camera, canvas);
  orbit.enablePan = true;
  orbit.enableDamping = false;
  orbit.minDistance = 0.117;
  orbit.maxDistance = 1.7;
  orbit.minPolarAngle = 0.0001;
  orbit.maxPolarAngle = 1.535;
  orbit.rotateSpeed = 0.68;
  orbit.zoomSpeed = 0.8;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0,
    visible = false,
    fovDistance,
    animation = null;
  const angles = [
    [0.205, 0.66],
    [0, 0.0005],
    [Math.PI, 1.465],
    [0.045, 0.23],
    [1.61, 1.495],
    [-0.065, 1.318],
    [0.034, 0.19],
  ];
  function dirty() {
    if (visible && !frame) frame = requestAnimationFrame(loop);
  }
  function loop(now) {
    for (const [lever, start] of presses) {
      const t = T.MathUtils.clamp((now - start) / 210, 0, 1);
      // Ataque corto y retorno más lento por resorte.
      lever.position.y =
        47.5 -
        2.85 *
          (t < 0.26
            ? Math.sin(((t / 0.26) * Math.PI) / 2)
            : 0.5 + 0.5 * Math.cos((Math.PI * (t - 0.26)) / 0.74));
      if (t >= 1) presses.delete(lever);
      renderer.shadowMap.needsUpdate = true;
    }
    if (animation) {
      const a = animation,
        t = T.MathUtils.clamp((now - a.start) / 440, 0, 1),
        e = t * t * (3 - 2 * t);
      orbit.target.lerpVectors(a.startTarget, a.endTarget, e);
      camera.position
        .setFromSphericalCoords(
          a.lerp.radius + (a.d - a.lerp.radius) * e,
          a.lerp.phi + (a.phi - a.lerp.phi) * e,
          a.lerp.theta + (a.theta - a.lerp.theta) * e,
        )
        .add(orbit.target);
      if (t === 1) animation = null;
      orbit.update();
    }
    renderer.render(scene, camera);
    frame = 0;
    if (animation || presses.size) dirty();
  }
  orbit.addEventListener("change", dirty);
  // Con la cámara movida a mano, un cambio de tamaño del escenario no la devuelve a la vista.
  let userOrbit = false;
  orbit.addEventListener("start", () => {
    animation = null;
    userOrbit = true;
    all("[data-view]").forEach((b) => b.setAttribute("aria-pressed", false));
  });
  function snap(n, animate = true) {
    view = n;
    userOrbit = false;
    const [az, phi] = n === 2 && cableCount ? [Math.PI, 1.12] : angles[n],
      start = new T.Spherical().setFromVector3(camera.position.clone().sub(orbit.target));
    const theta = start.theta + Math.atan2(Math.sin(az - start.theta), Math.cos(az - start.theta));
    const d = fovDistance[n] + (n === 2 && cableCount ? 0.073 : 0);
    const endTarget =
      n === 6
        ? lcd.display.getWorldPosition(new T.Vector3())
        : n === 5
          ? new T.Vector3(0, 0.039, 0.041)
          : n === 4
            ? new T.Vector3(0.155, 0.041, 0)
            : n === 3
              ? new T.Vector3(-0.085, 0.044, -0.032)
              : new T.Vector3(
                  0,
                  n === 2 ? 0.026 : n === 0 ? 0.015 : 0.033,
                  n === 2 && cableCount ? -0.068 : 0,
                );
    if (!animate || reduced.matches) {
      animation = null;
      orbit.target.copy(endTarget);
      camera.position.setFromSphericalCoords(d, phi, theta).add(orbit.target);
      orbit.update();
    } else
      animation = {
        startTarget: orbit.target.clone(),
        endTarget,
        lerp: start,
        phi,
        theta,
        d,
        start: performance.now(),
      };
    all("[data-view]").forEach((b) => b.setAttribute("aria-pressed", +b.dataset.view === n));
    dirty();
  }
  function resize() {
    const w = stage.clientWidth,
      h = stage.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    const f = 1 / Math.tan((camera.fov * Math.PI) / 360);
    fovDistance = [
      // Perspectiva más cerrada: la pedalera llena mejor el escenario.
      Math.max((0.222 * f) / camera.aspect + 0.046, 0.124 * f + 0.078),
      Math.max((0.22 * f) / camera.aspect + 0.04, 0.119 * f + 0.038),
      Math.max((0.216 * f) / camera.aspect + 0.125, 0.068 * f + 0.125),
      Math.max((0.119 * f) / camera.aspect + 0.017, 0.059 * f + 0.022),
      Math.max((0.113 * f) / camera.aspect + 0.05, 0.043 * f + 0.04),
      Math.max((0.185 * f) / camera.aspect + 0.046, 0.07 * f + 0.025),
      Math.max((0.061 * f) / camera.aspect, 0.036 * f) + 0.006,
    ];
    if (userOrbit) dirty();
    else snap(view, false);
  }
  const resizeObs = new ResizeObserver(resize);
  resizeObs.observe(stage);
  resize();
  window.addEventListener("hashchange", () => snap(location.hash === "#lcd" ? 6 : 0));
  const visibleObs = new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    cancelAnimationFrame(frame);
    frame = 0;
    if (visible) dirty();
  });
  visibleObs.observe(stage);
  function setColor(n) {
    dark = !!n;
    const { shell, edge, brushed } = w.paints;
    shell.color.set(dark ? 0x414953 : 0xdcd7ce);
    shell.metalness = dark ? 0.68 : 0.32;
    edge.color.set(dark ? 0x21262b : 0xbdbec0);
    brushed.color.set(dark ? 0x424347 : 0xbdbcb9);
    cap.color.set(dark ? 0x515357 : 0xc9bda9);
    all("[data-color]").forEach((b) => b.setAttribute("aria-pressed", +b.dataset.color === n));
    print(dark, power === "on");
    dirty();
  }
  // Pinta cada bloque (NG, AMP, DLY2…) con su color de categoría. El texto no cambia.
  const fxPattern = new RegExp(
    "(?<![\\w/])(" +
      Object.keys(fxColors)
        .map((k) => k.replace("/", "\\/"))
        .join("|") +
      ")2?(?![\\w/])",
    "g",
  );
  function paintChain(el) {
    const text = el.textContent,
      parts = [];
    let last = 0;
    for (const m of text.matchAll(fxPattern)) {
      parts.push(text.slice(last, m.index));
      const chip = document.createElement("span");
      chip.className = "fx";
      chip.style.setProperty("--c", fxColors[m[1]]);
      chip.textContent = m[0];
      parts.push(chip);
      last = m.index + m[0].length;
    }
    if (parts.length) el.replaceChildren(...parts, text.slice(last));
  }
  function routeText(a, b) {
    const chain = (row) =>
      row
        .filter((f) => f.on)
        .map((f) => f.id)
        .join(" › ");
    if (!b.length) return chain(a) || "Sin efectos activos";
    const div = a.findIndex((f) => f.block === "DIV"),
      mix = a.findIndex((f) => f.block === "MIX");
    if (div < 0 || mix <= div) return chain([...a, ...b]) || "Sin efectos activos";
    return (
      chain(a.slice(0, div + 1)) +
      " › [" +
      chain(a.slice(div + 1, mix)) +
      " | " +
      chain(b) +
      "] › " +
      chain(a.slice(mix))
    );
  }
  function update() {
    const p = active(),
      { a, b } = route(),
      chosen = blocks().find((f) => f.id === selected);
    if (!chosen) selected = null;
    if (!selected || !canShape()) moving = false;
    $("#pedalSave").hidden = !unsaved();
    // El foco en un "+" vale solo en la vista cadena y mientras ese casillero siga libre.
    if (
      freeFocus &&
      (homeScreen ||
        selected ||
        panel.page ||
        edit.picker ||
        chainLayout(a, b)[freeFocus.row === "a" ? "top" : "bottom"][freeFocus.i] !== null)
    )
      freeFocus = null;
    if (remote.active) {
      updateUsbOptions(p);
    } else if (following) {
      $("#preset").replaceChildren(new Option(observed ? p.slot + " / " + p.name : "Sin confirmar", ""));
      $("#preset").disabled = true;
    } else if (!$("#preset").querySelector('option[value="' + idx + '"]')) {
      $("#search").value = "";
      filterPresets("");
    }
    if (!following) $("#preset").value = idx;
    $("#block").replaceChildren(
      new Option("Cadena", ""),
      ...blocks().map((f) => new Option(f.id + " · " + f.model, f.id)),
    );
    $("#block").value = selected || "";
    const bypass = $("#bypassKey");
    bypass.hidden = !chosen || (following && !remote.active);
    bypass.textContent = chosen?.on ? "Bypass" : "Activar";
    $("#amp").textContent =
      blocks()
        .filter((f) => f.block === "AMP")
        .map((f) => f.model)
        .join(" + ") || "Sin AMP";
    $("#target").textContent = "EXP · " + targetName();
    const waiting = following && !observed;
    $("#block").disabled = waiting;
    if (waiting) {
      $("#amp").textContent = "";
      $("#target").textContent = "EXP";
      $("#block").replaceChildren(new Option("Sin lectura", ""));
    }
    const summary = chosen
      ? [
          chosen.id,
          chosen.model,
          chosen.on ? "" : "BYPASS",
          ...Object.entries(chosen.params).map(([k, v]) =>
            k === "power amp" ? paramLabel(chosen, k) : k + " " + v,
          ),
          chosen.warning ? "Identificación probable" : "",
        ]
          .filter(Boolean)
          .join(" · ")
      : routeText(a, b) +
        (blocks().some((f) => f.warning)
          ? " · Identificación probable en " +
            blocks()
              .filter((f) => f.warning)
              .map((f) => f.id)
              .join(", ")
          : "");
    $("#info").textContent =
      following && !observed
        ? "Sin lectura actual"
        : p.slot + " · S" + sc + "    /    " + summary + (observedChange ? " · " + observedChange : "");
    paintChain($("#info"));
    all("[data-scene]").forEach((b) => {
      b.setAttribute("aria-pressed", +b.dataset.scene === sc);
      b.disabled = waiting || (!following && !panel.state.s3 && +b.dataset.scene === 3);
    });
    const why = blockedReason(true);
    for (const el of [$("#preset"), $("#exp"), $("#block"), ...all("[data-scene]")])
      el.title = el.disabled ? why : "";
    picker.sync();
    notice = "";
    clearTimeout(timer);
    drawLCD();
    setLED(indicator(), panel.state.led);
    dirty();
  }
  function changeExp(v, user = false) {
    if (user && following) {
      if (remote.active) remote.send({ op: "exp", value: T.MathUtils.clamp(Math.round(v), 0, 100) });
      $("#exp").value = exp;
      $("#exp").style.setProperty("--v", exp);
      return;
    }
    exp = T.MathUtils.clamp(v, 0, 100);
    $("#exp").value = exp;
    $("#exp").style.setProperty("--v", exp);
    $("#val").textContent = exp + " %";
    // Mantener ambos topes por encima del chasis en los dos extremos.
    hinge.rotation.x = 0.205 - exp * 0.00293;
    if (!following) lastManual = exp;
    if (user && canEdit() && !panel.page) {
      const t = targetName();
      const f = blocks().find((f) => t.startsWith(f.id + " "));
      const param = f && Object.keys(f.params).find((k) => t.endsWith(" " + k) && !unverified(f, k));
      const { minExp, maxExp } = panel.state;
      const normalized = T.MathUtils.clamp(
        Math.round((100 * (exp - minExp)) / (maxExp - minExp)),
        0,
        100,
      );
      if (param) {
        f.params[param] = normalized;
        if (selected === f.id || comparison) update();
      } else if (t === "VOLUME") {
        master = normalized;
        knobs[6].rotation.y = (50 - master) * 0.052;
      }
    }
    if (panel.page === "test" || panel.page === "calibrate") drawLCD();
    renderer.shadowMap.needsUpdate = true;
    dirty();
  }
  function changeScene(n) {
    if (remote.active) {
      remote.send({ op: "scene", value: n });
      return;
    }
    if (!following && !panel.state.s3 && n === 3) return;
    edit.reset();
    moving = false;
    sc = n;
    update();
  }
  function choose(i) {
    if (following) return;
    idx = T.MathUtils.euclideanModulo(i, presets.length);
    lastBlock = null;
    moving = false;
    if (!working.has(idx)) working.set(idx, structuredClone(presets[idx]));
    if (!panel.state.tap) tempo = lastTap = 0;
    panel.show("");
    edit.reset();
    sc = 1;
    volume = 0;
    selected = null;
    update();
  }
  function filterPresets(input) {
    const query = input.trim().toUpperCase();
    const results = presets.flatMap((p, i) =>
      (p.slot + " " + p.name).toUpperCase().includes(query)
        ? [new Option(p.slot + "   /   " + p.name, i)]
        : [],
    );
    const select = $("#preset");
    select.disabled = results.length === 0;
    select.replaceChildren(...(results.length ? results : [new Option("Sin coincidencias", "")]));
    if (results.some((o) => +o.value === idx)) select.value = idx;
    else if (results.length) choose(+results[0].value);
  }
  if (library) {
    $(".eyebrow").textContent = "Respaldo · " + presets.length + " presets";
    $("#search").hidden = false;
    $("#search").oninput = (e) => filterPresets(e.target.value);
  }
  filterPresets("");
  $("#block").onchange = (e) => selectEffect(e.target.value || null);
  $("#bypassKey").onclick = () => toggleBlock(edit.current());
  $("#preset").onchange = (e) =>
    remote.active ? usbPreset(usbSlots.indexOf(e.target.value)) : choose(+e.target.value);
  $("#exp").oninput = (e) => changeExp(+e.target.value, true);
  for (let b of all("[data-view]")) b.onclick = () => snap(+b.dataset.view);
  for (let b of all("[data-color]")) b.onclick = () => setColor(+b.dataset.color);
  for (let b of all("[data-scene]")) b.onclick = () => changeScene(+b.dataset.scene);
  // Atajos de página: 1, 2 y 3 eligen escena; Re Pág/Av Pág cambian de preset.
  // El lienzo 3D conserva sus propias flechas para las perillas.
  window.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || power !== "on") return;
    const el = e.target;
    if (el === canvas || /^(INPUT|SELECT|TEXTAREA)$/.test(el?.tagName ?? "") || el?.isContentEditable)
      return;
    // Con una confirmación abierta (por ejemplo, descartar cambios) la página de atrás no recibe teclas.
    if (el?.closest?.("dialog") || document.querySelector("dialog[open]")) return;
    if (["1", "2", "3"].includes(e.key)) {
      const b = $('[data-scene="' + e.key + '"]');
      if (b.disabled) flash(blockedReason() || "S" + e.key + " NO DISPONIBLE");
      else b.click();
    } else if (["PageUp", "PageDown"].includes(e.key)) {
      // Solo Av Pág / Re Pág, sin repetición: un toque accidental de flecha no cambia de preset.
      const select = $("#preset");
      if (e.repeat) {
        // nada
      } else if (select.disabled) {
        flash(blockedReason() || "PRESET BLOQUEADO");
      } else {
        const step = e.key === "PageDown" ? 1 : -1,
          i = select.selectedIndex + step;
        if (i >= 0 && i < select.options.length) {
          select.selectedIndex = i;
          select.dispatchEvent(new Event("change"));
        }
      }
    } else return;
    e.preventDefault();
  });
  for (let [name, ratio] of [
    ["in", 0.82],
    ["out", 1.22],
  ])
    $("#" + name).onclick = () => {
      animation = null;
      userOrbit = true;
      camera.position.sub(orbit.target).multiplyScalar(ratio).add(orbit.target);
      orbit.update();
      dirty();
    };
  $("#home").onclick = () => snap(0);
  const ray = new T.Raycaster(),
    uv = new T.Vector2();
  let down = null;
  function pick(e) {
    let r = canvas.getBoundingClientRect();
    uv.set(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2);
    ray.setFromCamera(uv, camera);
    const fromRear = camera.position.z < -0.101;
    return ray
      .intersectObjects(hits, false)
      .find(({ object }) =>
        object.userData.rear ? fromRear : power === "on" && camera.position.y > 0.042,
      );
  }
  canvas.addEventListener(
    "pointerdown",
    (e) => {
      tip.hidden = true;
      if (!e.isPrimary || e.button !== 0) {
        // Un segundo dedo mientras se arrastra una lista no debe girar la cámara.
        if (down?.drag?.lcd && /^(list|bar)\d$/.test(down.drag.lcd.drag)) {
          e.stopImmediatePropagation();
          return;
        }
        if (!down?.drag) down = null;
        return;
      }
      const hit = pick(e);
      down = {
        start: performance.now(),
        x: e.clientX,
        y: e.clientY,
        id: e.pointerId,
        hit,
        drag: hit?.object.userData.hit.drag,
        steps: 0,
      };
      if (hit?.object === lcd.display) {
        const a = lcd.touch(hit.uv);
        if (a?.drag) down.drag = { lcd: a };
      }
      if (hit?.object.userData.holdEdit) {
        const press = down;
        setTimeout(() => {
          if (press !== down || press.moved) return;
          press.held = true;
          key(0, true);
        }, 650);
      }
      if (!down.drag) return;
      animation = null;
      e.stopImmediatePropagation();
      canvas.setPointerCapture(e.pointerId);
      canvas.style.cursor = "ns-resize";
    },
    true,
  );
  // La rueda recorre las listas del selector de modelos en lugar de acercar la cámara.
  // La rueda recorre las listas del selector y mueve la perilla bajo el puntero (las del LCD
  // y las del chasis), de a un paso por golpe; el trackpad acumula sus deltas chicos.
  let wheel = 0,
    wheelTarget = null,
    wheelAt = 0;
  canvas.addEventListener(
    "wheel",
    (e) => {
      if (e.ctrlKey || power !== "on") return;
      const h = pick(e);
      let kind = null,
        a = null;
      if (h?.object === lcd.display) {
        a = lcd.touch(h.uv);
        if (panel.page) return;
        if (edit.picker && /^(list|bar)\d$/.test(a?.drag)) kind = "list";
        else if (!edit.picker && a?.drag === true) kind = "param";
      } else if (Number.isInteger(h?.object.userData.hit.drag?.knob)) {
        // Solo perillas que cambian un valor: parámetros, menús, bloque, master y preset del
        // simulador. Las atajos de la vista cadena y el preset en vivo dejan pasar el zoom.
        const i = h.object.userData.hit.drag.knob;
        if (
          (panel.page && i < 6) ||
          (selected && i >= 1 && i <= 4 && (!following || remote.active)) ||
          i === 5 ||
          ((i === 0 || i === 6) && !following) ||
          (homeScreen && !selected && [1, 3, 4].includes(i))
        )
          kind = "knob";
      }
      if (!kind) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      // La lista se movió bajo el puntero: el nombre del tooltip ya no corresponde.
      tip.hidden = true;
      const target =
        kind === "knob"
          ? "knob" + h.object.userData.hit.drag.knob
          : kind === "list"
            ? a.drag
            : a.name.split(" · ")[0];
      if (target !== wheelTarget || e.timeStamp - wheelAt > 250) wheel = 0;
      wheelTarget = target;
      wheelAt = e.timeStamp;
      let steps;
      if (e.deltaMode || Math.abs(e.deltaY) >= 50) {
        steps = Math.sign(e.deltaY);
        wheel = 0;
      } else {
        wheel += e.deltaY;
        steps = Math.trunc(wheel / 50);
        wheel -= steps * 50;
      }
      if (!steps) return;
      if (kind === "list") {
        edit.moveList(+a.drag.slice(-1), steps);
        refresh();
      } else if (kind === "param") {
        // Rueda hacia arriba sube el valor, como arrastrar hacia arriba.
        const offset = edit.params(edit.current()).indexOf(a.name.split(" · ")[0]) - edit.page * 4;
        if (offset >= 0 && offset < 4) adjust(offset, -steps);
      } else turn(h.object.userData.hit.drag.knob, -steps, true);
    },
    { capture: true, passive: false },
  );
  canvas.addEventListener("pointermove", (e) => {
    if (
      down?.id === e.pointerId &&
      down.hit?.object.userData.holdEdit &&
      Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5
    )
      down.moved = true;
    if (down?.drag && down.id === e.pointerId) {
      const dy = down.y - e.clientY;
      // En las listas un temblor del dedo no anula el toque: se mueve recién con 10 px.
      const list = down.drag.lcd && /^(list|bar)\d$/.test(down.drag.lcd.drag);
      if (!down.moved && (list ? Math.abs(dy) < 10 : Math.hypot(dy, e.clientX - down.x) < 4)) return;
      down.moved = true;
      if (down.drag.lcd) {
        if (down.drag.lcd.drag === "level") {
          if (panel.page !== "console" || !following) return;
          const steps = Math.round(dy / 4);
          if (steps !== down.steps) {
            down.drag.lcd.run(0, 0, steps - down.steps);
            down.steps = steps;
            refresh();
          }
        } else if (panel.page) {
          const h = pick(e);
          if (h?.object === lcd.display) {
            down.drag.lcd.run(h.uv.x * 1056, (1 - h.uv.y) * 594);
            refresh();
          }
        } else if (down.drag.lcd.drag?.row) {
          // Arrastre de un bloque de la cadena: se suelta en otro casillero.
          if (down.drag.lcd.drag.move) {
            tip.hidden = false;
            tip.textContent = "Soltá para mover " + down.drag.lcd.drag.move;
            tip.style.left = Math.max(3, e.offsetX + 12) + "px";
            tip.style.top = Math.max(2, e.offsetY - 44) + "px";
          }
        } else if (/^(list|bar)\d$/.test(down.drag.lcd.drag)) {
          // Listas del selector de modelos: la barra baja con el puntero y la lista sube.
          const steps = Math.round(dy / 16);
          if (steps !== down.steps) {
            const sign = down.drag.lcd.drag.startsWith("bar") ? -1 : 1;
            edit.moveList(+down.drag.lcd.drag.slice(-1), sign * (steps - down.steps));
            down.steps = steps;
            refresh();
          }
        } else {
          const steps = Math.round(dy / 4);
          if (steps !== down.steps) {
            const offset =
              edit.params(edit.current()).indexOf(down.drag.lcd.name.split(" · ")[0]) - edit.page * 4;
            if (offset >= 0 && offset < 4) adjust(offset, steps - down.steps);
            down.steps = steps;
          }
        }
      } else if (down.drag.pedal) {
        const hit = pick(e);
        if (hit?.object === tread) pedalPosition(hit);
      } else {
        const steps = Math.round(dy / 7);
        if (steps !== down.steps) turn(down.drag.knob, steps - down.steps, true);
        down.steps = steps;
      }
      return;
    }
    if (e.buttons || e.pointerType === "touch") {
      tip.hidden = true;
      return;
    }
    let h = pick(e);
    tip.hidden = !h;
    canvas.style.cursor = h?.object.userData.hit.drag ? "ns-resize" : h ? "pointer" : "grab";
    if (h) {
      const nm = h.object.userData.hit.name;
      tip.textContent = typeof nm === "function" ? nm(h) : nm;
      tip.style.left =
        Math.max(3, Math.min(e.offsetX + 12, canvas.clientWidth - tip.offsetWidth - 4)) + "px";
      tip.style.top = Math.max(2, e.offsetY - 44) + "px";
    }
  });
  canvas.addEventListener("pointerleave", () => {
    tip.hidden = true;
  });

  canvas.addEventListener("pointercancel", () => {
    down = null;
  });
  canvas.addEventListener("lostpointercapture", (e) => {
    if (down?.id === e.pointerId) down = null;
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!down || e.pointerId !== down.id) return;
    const pressed = down;
    down = null;
    tip.hidden = true;
    canvas.style.cursor = "grab";
    const moved = pressed.drag?.lcd?.drag?.move;
    // Soltar sobre el mismo bloque, o tras un movimiento corto, es un toque.
    const far = Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 10;
    if (moved && pressed.moved && far) {
      const h = pick(e),
        drop = h?.object === lcd.display ? lcd.touch(h.uv)?.drag : null;
      if (drop?.row && drop.move !== moved) {
        if (!canShape()) onlySim("MOVER");
        else {
          // Arrastrado desde la cadena, se queda en la cadena para seguir ordenando.
          const fromChain = !selected;
          selectEffect(moved);
          moveSelected(drop.row, drop.i);
          if (fromChain) {
            selected = null;
            update();
          }
        }
      }
      return;
    }
    if (moved && pressed.moved) pressed.moved = false;
    const tap = pressed.drag?.lcd && /^(list|bar)\d$/.test(pressed.drag.lcd.drag);
    if (
      pressed.held ||
      pressed.moved ||
      (!tap && !moved && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 5)
    )
      return;
    const hit = pick(e);
    if (hit && hit.object === pressed.hit?.object) {
      all("[data-view]").forEach((b) => b.setAttribute("aria-pressed", +b.dataset.view === view));
      hit.object.userData.hit.fn(hit, performance.now() - pressed.start >= 650);
    }
  });
  setColor(0);
  choose(idx);
  changeExp(90);
  const rig = mountRig({
    root,
    w,
    rear,
    rocker,
    tag,
    showRear: () => snap(2),
    redraw(p, count) {
      if (p !== power) {
        power = p;
        panel.show("");
        edit.reset();
        selected = null;
        homeScreen = !panel.state.boot;
        print(dark, p === "on");
        setLED(indicator(), panel.state.led);
      }
      drawLCD();
      if (
        view === 2 &&
        !!count !== !!cableCount &&
        $('[data-view="2"]').getAttribute("aria-pressed") === "true"
      ) {
        cableCount = count;
        snap(2);
      } else cableCount = count;
      renderer.shadowMap.needsUpdate = true;
      dirty();
    },
  });
  function receivePedal(connected, frame) {
    clearTimeout(homeShownTimer);
    homeShown = null;
    remote.update(frame);
    if (!connected) receiveCatalog(null);
    const next = frame?.patch ?? null,
      change = frame?.change;
    const fresh = !observed || next?.name !== observed.name || next?.slot !== observed.slot;
    if (fresh) {
      edit.reset();
      panel.show("");
      sc = 1;
      selected = null;
      lastBlock = null;
      moving = false;
      homeScreen = true;
      lastEXP = null;
    }
    const wasDirty = unsaved();
    observed = next;
    following = connected !== null;
    syncDraft(wasDirty);
    lightsReady = !!frame?.brightness;
    const readings = outputs.map((key) => frame?.levels?.[key]);
    levels = readings.every((v) => Number.isInteger(v) && v >= 0 && v <= 100) ? readings : null;
    const flags = outputs.map((key) => frame?.mutes?.[key]);
    mutes = flags.every((v) => typeof v === "boolean") ? flags : null;
    instrument =
      Number.isInteger(frame?.instrument) && frame.instrument >= 0 && frame.instrument <= 5
        ? frame.instrument
        : null;
    if (lightsReady) {
      panel.state.lcd = frame.brightness.lcd;
      panel.state.led = frame.brightness.led;
    }
    if (fresh) rig.setBridge(connected);
    $("#exp").disabled = following && !remote.active;
    if (frame?.activeScene) {
      if (sc !== frame.activeScene) {
        edit.reset();
        lastEXP = null;
      }
      sc = frame.activeScene;
    }
    observedChange = "";
    if (!following) {
      filterPresets("");
      changeExp(lastManual);
    } else if (change?.scene && (!frame.activeScene || frame.activeScene === change.scene)) {
      sc = change.scene;
      if (change.block) {
        panel.show("");
        edit.reset();
        freeFocus = null;
        selected = change.block;
        homeScreen = false;
        if (change.param) {
          edit.focus(change.param);
          const effect = edit.current();
          const i = edit.params(effect).indexOf(change.param);
          if (i >= 0) knobs[1 + (i % 4)].rotation.y = (50 - Number(effect.params[change.param])) * 0.052;
        }
      }
      if (change.exp != null) {
        lastEXP = change.exp;
        changeExp(lastEXP);
      }
      observedChange = change.label;
    }
    // Sin movimiento observado, el valor actual del destino en el buffer sirve de estimación.
    const estimate = frame?.exp_values?.[sc - 1];
    if (following && lastEXP === null && Number.isInteger(estimate) && estimate >= 0 && estimate <= 100)
      changeExp(estimate);
    if (following)
      $("#val").textContent =
        lastEXP !== null
          ? "≈ " + lastEXP + " %"
          : Number.isInteger(estimate)
            ? "≈ " + estimate + " %"
            : "Sin dato";
    update();
  }
  const stopLive = followPedal(root, receivePedal, receiveCatalog);
  renderer.render(scene, camera);
  msg.hidden = true;
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    cancelAnimationFrame(frame);
    error("Se perdió el contexto gráfico. Recargá la página para volver a verlo.");
  });
  window.addEventListener("pagehide", (e) => {
    if (e.persisted) return;
    cancelAnimationFrame(frame);
    clearTimeout(timer);
    visibleObs.disconnect();
    resizeObs.disconnect();
    orbit.dispose();
    stopLive();
    rig.dispose();
    scene.traverse((o) => {
      o.geometry?.dispose();
      o.material?.dispose();
    });
    w.dispose();
    haloMap.dispose();
    disposeGlow();
    sun.shadow.dispose();
    env.dispose();
    renderer.dispose();
  });
}
