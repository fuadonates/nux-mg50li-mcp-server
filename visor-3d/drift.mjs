// El informe se calcula con los bytes del respaldo y el constructor de Python.
// Los cambios locales del simulador no forman parte de ninguna columna.
export function sceneDiff(version, scene, selected = null) {
  const marks = new Map(), rows = [];
  for (const change of version?.changes ?? []) {
    if (change.scene && change.scene !== scene) continue;
    const ids = change.kind === "order"
      ? change.spec.filter((id, i) => id !== change.backup[i])
      : change.block ? [change.block] : [];
    const type = change.kind === "tuned" || change.kind === "volume" ? "level" : "effect";
    for (const id of ids) {
      // El mismo bloque puede tener, por ejemplo, un cambio de bypass y de nivel.
      if (!marks.has(id)) marks.set(id, new Set());
      marks.get(id).add(type);
    }
    if (!selected || ids.includes(selected)) rows.push({ ...change, type });
  }
  return { marks, rows };
}

const labels = {
  name: "Nombre", exp: "EXP", ctrl: "CTRL", volume: "Volumen (dB)", order: "Orden",
  model: "Modelo", presence: "Presencia", state: "Estado", unmapped: "Datos sin mapa",
};

function value(row, side) {
  const raw = row[side];
  if (row.kind === "unmapped") return side === "spec" ? "Sin mapa" : "Distinto";
  if (raw == null) return row.kind === "presence" ? "Ausente" : "Sin asignar";
  if (typeof raw === "boolean") return raw ? "Activo" : "Bypass";
  return Array.isArray(raw) ? raw.join(" › ") : String(raw);
}

export function comparisonPanel(root, select, refresh) {
  const source = document.getElementById("backup-name");
  if (!source || root.dataset.live === "true") return null;
  const panel = root.querySelector("#comparison");
  const get = (id) => panel.querySelector("#" + id);
  const menu = get("specFile"), body = get("changes"), all = get("allChanges");
  const choices = new Map();
  const stage = root.querySelector("#stage");
  const area = document.createElement("div");
  area.className = "compareArea";
  stage.before(area);
  area.append(stage, panel);
  panel.hidden = false;
  get("backupFile").textContent = JSON.parse(source.textContent);
  root.querySelector("h1 small").textContent = "Comparador";
  let lastSlot, rendered, lastMarks;
  menu.onchange = () => {
    choices.set(lastSlot, menu.value);
    select(null);
  };
  all.onclick = () => {
    select(null);
    get("result").tabIndex = -1;
    get("result").focus({ preventScroll: true });
  };
  const toggle = root.querySelector("#compareToggle");
  toggle.hidden = false;
  toggle.onclick = () => {
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded", String(!panel.hidden));
    if (panel.hidden) refresh();
    else select(null);
  };
  function show(original, current, scene, selected, live) {
    if (live || !original) return null;
    const { slot, versions = [] } = original;
    if (lastSlot !== slot) {
      rendered = null;
      panel.scrollTop = 0;
      lastSlot = slot;
      const hint = versions.length ? "Elegí una especificación" : "Sin especificación";
      menu.replaceChildren(
        ...(versions.length === 1 ? [] : [new Option(hint, "")]),
        ...versions.map((v) => new Option(v.file, v.file)),
      );
      menu.value = versions.length === 1 ? versions[0].file : choices.get(slot) ?? "";
      menu.disabled = versions.length < 2;
      get("warnings").open = false;
    }
    if (panel.hidden) return null;
    const version = versions.find((v) => v.file === menu.value);
    const error = !versions.length ? "No hay un archivo para esta posición."
      : !version ? "Hay varias versiones. Elegí un archivo para comparar."
        : version.error;
    const edited = JSON.stringify(current.scenes[scene - 1]) !== JSON.stringify(original.scenes[scene - 1]);
    const signature = JSON.stringify([slot, scene, selected, menu.value, edited]);
    if (signature === rendered) return lastMarks;
    const { marks, rows } = sceneDiff(version, scene, selected);
    rendered = signature;
    lastMarks = edited || error ? null : marks;
    get("slotScene").textContent = slot + " · S" + scene + (selected ? " · " + selected : "");
    get("result").textContent = error || (rows.length
      ? rows.length + (rows.length === 1 ? " diferencia" : " diferencias")
      : selected ? "Este bloque coincide." : "La escena coincide.");
    get("edited").hidden = !edited || !!error;
    all.hidden = !selected || !!error;
    const warnings = version?.warnings ?? [];
    get("warnings").hidden = !warnings.length;
    get("warningText").textContent = warnings.join("\n");
    body.replaceChildren();
    const active = current.scenes[scene - 1];
    const available = new Set([...active.a, ...active.b].map((fx) => fx.id));
    for (const [type, label] of [["level", "Nivel y puerta de ruido"], ["effect", "Modelo, orden y efectos"]]) {
      const list = rows.filter((row) => row.type === type);
      const section = document.createElement("section");
      const heading = document.createElement("h3");
      heading.className = type;
      heading.textContent = label + " · " + list.length;
      section.append(heading);
      if (list.length) {
        const table = document.createElement("table");
        table.setAttribute("aria-label", label);
        const header = table.createTHead().insertRow();
        for (const title of ["Control", "Spec", "Respaldo"]) {
          const cell = document.createElement("th");
          cell.scope = "col";
          cell.textContent = title;
          header.append(cell);
        }
        const group = table.createTBody();
        for (const row of list) {
          const tr = group.insertRow();
          const name = document.createElement("th");
          name.scope = "row";
          const title = [row.block, labels[row.kind] || row.control].filter(Boolean).join(" · ");
          if (row.block && !selected && available.has(row.block) && !edited) {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = title;
            button.onclick = () => {
              select(row.block);
              all.focus({ preventScroll: true });
            };
            name.append(button);
          } else name.textContent = title;
          tr.append(name);
          tr.insertCell().textContent = value(row, "spec");
          tr.insertCell().textContent = value(row, "backup");
        }
        section.append(table);
      }
      body.append(section);
    }
    body.hidden = !!error;
    return lastMarks;
  }
  return { show };
}
