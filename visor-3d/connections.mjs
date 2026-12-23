import * as T from "three";

// La posición se comparte entre el conector 3D, la zona pulsable y el control accesible.
export const ports = [
  ["input", "INPUT", -174, 25, "jack"],
  ["send1", "SEND 1", -146, 25, "jack"],
  ["return1", "RETURN 1", -146, 10, "jack"],
  ["send2", "SEND 2", -124, 25, "jack"],
  ["return2", "RETURN 2", -124, 10, "jack"],
  ["left", "OUTPUT L / MONO", -102, 25, "jack"],
  ["right", "OUTPUT R", -80, 25, "jack"],
  ["diL", "DI OUT L", -20, 19.6, "xlr"],
  ["diR", "DI OUT R", 7, 19.6, "xlr"],
  ["exp", "EXP", 36, 25, "jack"],
  ["aux", "AUX IN", 58, 25, "mini"],
  ["phones", "PHONES", 58, 13, "mini"],
  ["midiIn", "MIDI IN", 80, 25, "mini"],
  ["midiOut", "MIDI OUT", 80, 13, "mini"],
  ["nbt", "NBT-1", 101, 29.2, "adapter"],
  ["usb", "USB-C", 122, 29.2, "usb"],
  ["dc", "DC IN", 160, 25, "power"],
];

export function looksLikeMG50(access) {
  // En Windows aparecen, por ejemplo, como «NUX MG-50 MIDI IN 0» y «NUX MG-50 MIDI OUT 1».
  return [access.inputs, access.outputs].some((list) =>
    [...list.values()].some(
      (p) => p.state === "connected" && /\bMG[ _-]?50(?:[ _-]?Li)?\b/i.test(p.name || ""),
    ),
  );
}

export function plug(w, rear, [id, , x, y, kind]) {
  const {
    group,
    cyl,
    round,
    tor,
    mesh,
    mat,
    paints: { steel, rubber, ink, black, chrome },
    packMoving,
  } = w;
  const cable = group(rear, x, y, 2.3);
  const body = group(cable);
  body.rotation.x = Math.PI / 2;
  const accent = mat(
    id === "usb"
      ? 0x4da4cc
      : /left|diL|send/.test(id)
        ? 0xf1eee5
        : /right|diR|return/.test(id)
          ? 0xd3583d
          : 0xd6a64f,
    0.2,
    0.39,
  );
  const radius = { jack: 5.65, mini: 3.65, xlr: 9.5, usb: 4.7, power: 4.1, adapter: 6 }[kind];
  const length = { jack: 28, mini: 16, xlr: 37, usb: 16, power: 18, adapter: 19 }[kind];
  if (kind === "adapter" || kind === "usb") {
    round(8.7, 3, 5, 1, steel, 0, 0, 2, cable);
    round(radius * 2, 6, length, 1.65, black, 0, 0, 3 + length / 2, cable);
    round(radius * 1.35, 0.5, 2, 0.2, accent, 0, 3, length - 1, cable);
  } else {
    cyl(radius * 0.86, 4, chrome, 0, 2, 0, body);
    cyl(radius, length - 3, kind === "xlr" ? steel : black, 0, length / 2 + 1.5, 0, body);
    tor(radius - 0.19, 0.42, steel, 0, 4, 0, body);
    cyl(radius + 0.1, 2, accent, 0, length * 0.71, 0, body);
    for (let j = 0; j < 4; j++) tor(radius, 0.27, rubber, 0, length * 0.37 + j, 0, body);
    if (kind === "xlr") round(6, 2.2, 10, 0.7, ink, 0, radius, 11, cable);
  }
  if (kind !== "adapter") {
    const thick = kind === "xlr" ? 3.2 : kind === "jack" ? 2.6 : 1.85;
    cyl(thick * 1.15, 11, rubber, 0, length + 5, 0, body, 20, radius * 0.91);
    for (let i = 0; i < 4; i++)
      tor(radius * 0.72 + ((thick - radius * 0.72) * i) / 4, 0.46, ink, 0, length + 3 + 2 * i, 0, body);
    const side = x < 0 ? -1 : 1,
      offset = y < 16 ? 9 : 0,
      end = length + 10;
    const curve = new T.CatmullRomCurve3([
      new T.Vector3(0, 0, end - 2),
      new T.Vector3(0, 0, end + 8),
      new T.Vector3(side * 3 + offset / 2, -y * 0.5, end + 24),
      new T.Vector3(side * 7 + offset, -y - 3, end + 41),
      new T.Vector3(side * 18 + offset, -y - 3, end + 68),
      new T.Vector3(side * 30 + offset, -y - 3, end + 110),
      new T.Vector3(side * 55 + offset, -y - 3, end + 310),
    ]);
    mesh(new T.TubeGeometry(curve, 64, thick, 12), rubber, 0, 0, 0, cable);
  }
  packMoving(cable);
  return cable;
}

// Los marcadores manuales solo representan esta sesión. Un puerto sin datos no está «libre».
export function mountRig({ root, w, rear, rocker, tag, redraw, showRear }) {
  const $ = (s) => root.querySelector(s);
  const choices = ["Sin confirmar", "Ocupado", "Libre"];
  const state = new Map();
  const controls = new Map(),
    models = new Map();
  let manualPower = "on",
    access = null,
    detected = false,
    waiting = false,
    bridge = null;
  const power = () => (detected ? "on" : access || bridge !== null ? "unknown" : manualPower);
  const value = (id) => (id === "usb" && detected ? 1 : state.get(id) || 0);
  function render() {
    const p = power();
    const status = detected
      ? "Encendida · MIDI detectado"
      : access || bridge !== null
        ? "Sin confirmar · sin señal MIDI"
        : manualPower === "off"
          ? "Apagada · manual"
          : "Encendida · manual";
    $("#powerState").textContent = status;
    $("#power").setAttribute("aria-pressed", String(p === "on"));
    $("#power").disabled = !!access || bridge !== null;
    $("#power").setAttribute(
      "aria-label",
      access || bridge !== null
        ? "Estado de alimentación según MIDI"
        : p === "on"
          ? "Apagar el modelo"
          : "Encender el modelo",
    );
    root.dataset.power = p;
    rocker.rotation.x = p === "on" ? 0.16 : p === "off" ? -0.16 : 0;
    $("#detect").textContent = access
      ? "Detener detección"
      : waiting
        ? "Esperando permiso…"
        : "Detectar por MIDI";
    $("#detect").disabled = waiting || bridge !== null || root.dataset.live === "true";
    let count = 0,
      unknown = 0;
    for (const port of ports) {
      const [id] = port,
        control = controls.get(id),
        v = value(id);
      control.disabled = detected && id === "usb";
      control.dataset.state = v;
      control.querySelector("small").textContent = control.disabled ? "Detectado · MIDI" : choices[v];
      if (v === 1) {
        count++;
        if (!models.has(id)) models.set(id, plug(w, rear, port));
      } else if (v === 0) unknown++;
      if (models.has(id)) models.get(id).visible = v === 1;
    }
    $("#portCount").textContent =
      count + (count === 1 ? " ocupada · " : " ocupadas · ") + unknown + " sin confirmar";
    redraw(p, count);
  }
  function cycle(id) {
    if (id === "usb" && detected) return;
    state.set(id, (value(id) + 1) % 3);
    render();
  }
  function togglePower() {
    if (access || bridge !== null) return;
    manualPower = manualPower === "on" ? "off" : "on";
    render();
  }
  function refresh() {
    if (!access) return;
    detected = looksLikeMG50(access);
    $("#liveNote").textContent = detected
      ? "Puerto MIDI de la MG-50Li presente. El preset y las otras tomas corresponden al visor."
      : "Sin puerto de la MG-50Li. Puede seguir encendida con batería.";
    render();
  }
  function stop() {
    access?.removeEventListener("statechange", refresh);
    access = null;
    detected = false;
  }
  $("#power").onclick = togglePower;
  $("#rigToggle").onclick = () => {
    const open = $("#rig").hidden;
    $("#rig").hidden = !open;
    $("#rigToggle").setAttribute("aria-expanded", String(open));
    if (open) showRear();
  };
  $("#detect").onclick = async () => {
    if (root.dataset.live === "true") return;
    if (access) {
      stop();
      $("#liveNote").textContent = "Detección detenida. Se recuperaron las marcas manuales.";
    } else {
      waiting = true;
      render();
      try {
        if (!navigator.requestMIDIAccess) throw new Error("unsupported");
        access = await navigator.requestMIDIAccess({ sysex: false });
        access.addEventListener("statechange", refresh);
        refresh();
      } catch (e) {
        stop();
        $("#liveNote").textContent =
          e.message === "unsupported"
            ? "Web MIDI no está disponible. Abrí el visor en Edge o Chrome."
            : "Sin permiso o sin acceso MIDI. Podés seguir usando el modo manual.";
      } finally {
        waiting = false;
      }
    }
    render();
  };
  $("#clearPorts").onclick = () => {
    state.clear();
    render();
  };
  $("#rearView").onclick = showRear;
  const target = w.basic(0, { visible: false });
  const clickable = (x, y, width, height, name, fn) => {
    const hit = w.box(width, height, 6, target, x, y, 4, rear);
    hit.userData.rear = true;
    tag(hit, name, fn);
  };
  for (const [id, name, x, y, kind] of ports) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.port = id;
    const title = document.createElement("span");
    title.textContent = name;
    btn.append(title, document.createElement("small"));
    btn.onclick = () => cycle(id);
    controls.set(id, btn);
    $("#ports").append(btn);
    const size = kind === "xlr" ? 21 : kind === "mini" ? 10 : 14;
    clickable(
      x,
      y,
      size,
      size,
      () => name + " · " + (id === "usb" && detected ? "Detectado" : choices[value(id)]),
      () => cycle(id),
    );
  }
  clickable(
    137,
    15.4,
    15,
    20,
    () => (access || bridge !== null ? "POWER · detección activa" : "POWER · cambiar estado manual"),
    togglePower,
  );
  window.addEventListener("pageshow", refresh);
  document.addEventListener("visibilitychange", refresh);
  render();
  return {
    setBridge(connected) {
      bridge = connected;
      detected = connected === true;
      $("#liveNote").textContent = detected
        ? "Lectura USB del preset en edición. Las demás tomas son manuales."
        : bridge === null
          ? "Lector en pausa."
          : "Buscando la MG-50Li. No se puede confirmar la alimentación.";
      render();
    },
    dispose() {
      stop();
      window.removeEventListener("pageshow", refresh);
      document.removeEventListener("visibilitychange", refresh);
    },
  };
}
