export function volumeLabel(value) {
  return Number.isInteger(value) && Math.abs(value) <= 12
    ? (value > 0 ? "+" : "") + value + " dB"
    : "Sin dato";
}

// Los latidos y el catálogo no sustituyen la primera lectura de las tres escenas.
export function completePatch(frame) {
  const scenes = frame.patch?.scenes;
  return typeof frame.patch?.slot === "string" && !!frame.patch.slot &&
    typeof frame.patch.name === "string" &&
    Array.isArray(scenes) && scenes.length === 3 &&
    scenes.every((s) => Array.isArray(s?.a) && Array.isArray(s?.b) &&
      [...s.a, ...s.b].every((fx) => fx && typeof fx.id === "string" && fx.params)) &&
    (frame.activeScene == null ? !frame.control && frame.match !== "panel" : [1, 2, 3].includes(frame.activeScene));
}

// Solo refleja lecturas. Abrir, cerrar y limpiar el monitor no envía órdenes.
function panelMonitor(root) {
  const button = root.querySelector("#monitorToggle"),
    pane = root.querySelector("#usbMonitor"),
    list = root.querySelector("#activity"),
    state = root.querySelector("#monitorState"),
    clear = root.querySelector("#clearActivity");
  let session,
    latest = 0,
    cleared = 0;
  button.onclick = () => {
    pane.hidden = !pane.hidden;
    button.setAttribute("aria-expanded", String(!pane.hidden));
  };
  clear.onclick = () => {
    cleared = latest;
    list.replaceChildren();
    clear.disabled = true;
  };
  return (frame) => {
    if (!frame) {
      state.textContent = "Sin lectura USB";
      list.replaceChildren();
      clear.disabled = true;
      return;
    }
    if (frame.patch) {
      const b = frame.brightness;
      state.textContent = [
        frame.patch.slot,
        frame.activeScene && "S" + frame.activeScene,
        Number.isInteger(frame.instrument) ? "INST " + (frame.instrument + 1) : "INST --",
        b ? "LCD " + b.lcd + "/10" : "LCD --",
        b ? "LED " + b.led + "/4" : "LED --",
        frame.activeScene && "VOL " + volumeLabel(frame.patch.scenes[frame.activeScene - 1].volume),
        ...(frame.levels
          ? ["phones", "output", "xlr"].map(
              (key) => key.toUpperCase() + " " + frame.levels[key] + (frame.mutes?.[key] ? " MUTE" : ""),
            )
          : []),
      ]
        .filter(Boolean)
        .join(" · ");
    }
    if (!frame.activity) return;
    const { session: current, rows } = frame.activity;
    if (session !== current) {
      session = current;
      cleared = 0;
    }
    latest = rows[0]?.id ?? 0;
    const visible = rows.filter((row) => row.id > cleared);
    clear.disabled = !visible.length;
    list.replaceChildren(
      ...visible.map((row) => {
        const item = document.createElement("li");
        for (const [tag, text] of [
          ["time", row.time],
          ["strong", row.label],
          ["span", row.value],
        ]) {
          const cell = document.createElement(tag);
          cell.textContent = text;
          item.append(cell);
        }
        return item;
      }),
    );
  };
}

// Un único flujo de estados confirmados desde el lector local.
export function followPedal(root, receive, receiveCatalog) {
  if (root.dataset.live !== "true") return () => {};
  const panel = root.querySelector("#usbLive"),
    toggle = root.querySelector("#follow"),
    summary = root.querySelector("#reading"),
    change = root.querySelector("#lastChange");
  panel.hidden = false;
  const monitor = panelMonitor(root);
  let source = null,
    timer = 0,
    online = false;
  const setOffline = (text) => {
    monitor(null);
    summary.textContent = text;
    change.textContent = "Estado sin confirmar";
    panel.dataset.ready = "false";
    if (online) receive(false);
    online = false;
  };
  function stop() {
    clearTimeout(timer);
    source?.close();
    source = null;
    online = false;
  }
  function connect() {
    const stream = new EventSource("/events");
    source = stream;
    toggle.textContent = "Pausar USB";
    summary.textContent = "Consultando la MG-50Li…";
    change.textContent = "Leyendo preset, escenas y consola";
    panel.dataset.ready = "false";
    monitor(null);
    receive(false);
    // Antes de la primera lectura completa, ningún latido aplaza la reconexión.
    const watch = () => {
      if (source !== stream) return;
      if (root.dataset.saving === "true") {
        timer = setTimeout(watch, 1000);
        return;
      }
      setOffline("Lectura interrumpida");
      stop();
      connect();
    };
    timer = setTimeout(watch, 3500);
    stream.onmessage = (e) => {
      if (source !== stream) return;
      let frame;
      try {
        frame = JSON.parse(e.data);
      } catch {
        return setOffline("Lectura USB inválida");
      }
      if (!frame || typeof frame.online !== "boolean") return setOffline("Lectura USB inválida");
      if (!frame.online) {
        clearTimeout(timer);
        setOffline(frame.reason);
        return;
      }
      if ("patch" in frame && !completePatch(frame)) return setOffline("Lectura USB incompleta");
      if (!online && !frame.patch) return;
      clearTimeout(timer);
      timer = setTimeout(watch, 3500);
      monitor(frame);
      online = true;
      panel.dataset.ready = "true";
      summary.textContent =
        (root.dataset.control === "true" || frame.control ? "USB ↔" : "USB") +
        " · " +
        frame.reads +
        " lecturas · " +
        frame.ms +
        " ms por lectura";
      if (frame.catalog) receiveCatalog(frame.catalog);
      if (!frame.patch) return;
      const c = frame.change;
      const slot =
        frame.match === "panel"
          ? frame.patch.slot
          : frame.match === "match"
            ? frame.patch.slot + " por contenido"
            : frame.match === "name"
              ? frame.patch.slot + " probable"
              : "Posición sin identificar";
      change.textContent = [
        slot,
        frame.activeScene ? "S" + frame.activeScene : c?.scene ? "S" + c.scene : "",
        c?.block,
        c?.label === "Escena" || c?.label === "Escena MIDI"
          ? frame.patch.name
          : c?.label || frame.patch.name,
        c?.exp != null ? "EXP estimado" : "",
      ]
        .filter(Boolean)
        .join(" · ");
      receive(true, frame);
    };
    stream.onerror = () => {
      if (source === stream) setOffline("Reconectando al lector local…");
    };
  }
  toggle.onclick = () => {
    if (source) {
      stop();
      panel.dataset.ready = "false";
      summary.textContent = "Lectura en pausa";
      change.textContent = "Simulador local";
      toggle.textContent = "Reanudar USB";
      monitor(null);
      receive(null);
    } else connect();
  };
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", (e) => {
    if (e.persisted && toggle.textContent === "Pausar USB") connect();
  });
  connect();
  return stop;
}
