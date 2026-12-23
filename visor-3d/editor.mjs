// Edición en una copia de trabajo. Los mensajes USB entrantes nunca pasan por los mutadores.
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const wrap = (v, n) => ((v % n) + n) % n;
export const tagName = (fx) =>
  fx.id.replace(/^NG/, "GATE") + (/\d$/.test(fx.id) || ["MIX", "DIV"].includes(fx.id) ? "" : "1");
// Controles leídos de bytes del preset que la pedalera no expone por USB: se muestran,
// pero en vivo no se envían. SUB D. tampoco se edita en el simulador (rango sin verificar).
export const POWER_KEYS = ["power amp", "bias", "level"];
export const POWER_TUBES = ["EL84", "EL34", "6V6", "6L6", "SOLID ST."];
// Válvula más usada por cada modelo en el respaldo completo (0 EL84, 1 EL34, 2 6V6, 3 6L6,
// 4 estado sólido). El simulador la toma al elegir un amplificador nuevo.
const POWER_DEFAULT = {
  "Jazz Clean": 4, "Deluxe Rvb": 2, "Bassmate": 3, "Tweedy": 3, "Twin Rvb": 3, "Hiwire": 3,
  "Cali Crunch": 3, "Class A15": 0, "Class A30": 0, "Plexi 100W": 1, "Plexi 45": 1,
  "Brit 800": 1, "1987 X 50W": 3, "SLO 100": 3, "Fireman HBE": 3, "Dual Rect": 3,
  "Die VH4": 3, "Vib King": 3, "Budda": 0, "Mr.Z38": 0, "Princetone": 3, "Brit Blues": 1,
  "Match D30": 0, "Brit 2000": 1, "Uber Higain": 3, "Vivo": 3, "Lionstar": 2, "Stageman": 4,
};
// Los presets de ejemplo nombran solo el preamp; en la pedalera todo AMP tiene etapa de potencia.
export const withPower = (fx) =>
  fx.block !== "AMP" || "power amp" in fx.params || fx.model.startsWith("IMG ")
    ? fx
    : { ...fx, params: { ...fx.params, "power amp": POWER_DEFAULT[fx.model] ?? 0, bias: 50, level: 50 } };
export const unverified = (fx, key) =>
  (fx?.block === "AMP" && POWER_KEYS.includes(key)) || key === "sub d.";
export const paramLabel = (fx, key) => {
  if (key === "power amp") return POWER_TUBES[clamp(Number(fx.params[key]) || 0, 0, 4)];
  return key === "bias" && fx.params["power amp"] === 0 ? "CUT" : key.toUpperCase();
};
export const displayModel = (s) => s.toUpperCase().replace(/\s+(?=\d)/g, "");
export function editor(api, catalog) {
  let picker = false,
    category = "",
    model = "",
    page = 0,
    clip = null,
    adding = false,
    addRow = null;
  const remembered = new Map(),
    types = Object.keys(catalog),
    current = () => api.blocks().find((f) => f.id === api.selection());
  const names = () => Object.keys(catalog[category] ?? {});
  const params = (fx) => {
    if (!fx) return [];
    // INPUTS del Class A30 va siempre primero, aunque el valor se agregue al tocarlo.
    const a30 = fx.block === "AMP" && fx.model === "Class A30";
    const keys = Object.keys(fx.params).filter((k) => !(a30 && k === "inputs"));
    if (a30) keys.unshift("inputs");
    // Estado sólido no tiene BIAS: solo LEVEL, como en la pedalera.
    const power = keys.filter(
      (k) => fx.block === "AMP" && POWER_KEYS.includes(k) && !(k === "bias" && fx.params["power amp"] === 4),
    );
    if (!power.length) return keys;
    // Como en la pedalera, la etapa de potencia abre su propia página tras el preamp.
    const pre = keys.filter((k) => !POWER_KEYS.includes(k));
    while (pre.length % 4) pre.push("");
    return [...pre, ...POWER_KEYS.filter((k) => power.includes(k))];
  };
  function browse(add = false, row = null) {
    const f = current();
    if (!add && !f) return;
    picker = true;
    adding = add;
    addRow = add ? row : null;
    category = add ? "EFX" : types.includes(f.block) ? f.block : "AMP";
    model = !add && names().includes(f.model) ? f.model : names()[0];
  }
  function pickCategory(t) {
    category = t;
    model = names()[0];
  }
  function moveList(i, n) {
    if (i === 1) pickCategory(types[wrap(types.indexOf(category) + n, types.length)]);
    else model = names()[wrap(names().indexOf(model) + n, names().length)];
  }
  function apply(name = model) {
    if (!api.canEdit()) return;
    const old = current(),
      row = api.route();
    if (!adding && !old) return;
    const key = category + "/" + name;
    if (!adding && category === old.block && name === old.model) {
      picker = false;
      return;
    }
    const list = api.blocks().filter((f) => adding || f !== old);
    let id = category,
      i = 1;
    while (list.some((f) => f.id === id)) id = category + ++i;
    if (old && !adding && old.block === category) id = old.id;
    if (old && !adding) remembered.set(old.block + "/" + old.model, { ...old.params });
    const desc = catalog[category][name];
    const values = Object.fromEntries(
      Object.entries(desc).map(([k, d]) => [
        k,
        k === "power amp" ? (POWER_DEFAULT[name] ?? 0) : Array.isArray(d) ? 0 : d?.type === "boolean" ? 0 : 50,
      ]),
    );
    const fx = {
      id,
      block: category,
      model: name,
      on: true,
      params: api.follow() && remembered.has(key) ? { ...remembered.get(key) } : values,
    };
    if (category === "WAH" || category === "PL") fx.warning = true;
    if (adding) {
      if (list.filter((f) => !["DIV", "MIX"].includes(f.block)).length >= 14) {
        api.message("14 BLOCKS");
        return;
      }
      // El + tocado decide la fila: el de arriba agrega a A y el de abajo a B.
      const into = addRow === "a" ? row.a : addRow === "b" ? row.b : row.a.length < 7 ? row.a : row.b;
      into.push(fx);
    } else Object.assign(old, { ...fx, warning: !!fx.warning });
    picker = false;
    page = 0;
    api.select(id);
  }
  function moveBlock(steps) {
    if (!api.canEdit()) return;
    const fx = current(),
      { a, b } = api.route();
    const row = a.includes(fx) ? a : b;
    if (!fx || !row.length || ["DIV", "MIX"].includes(fx.block)) return;
    const at = row.indexOf(fx),
      to = clamp(at + steps, 0, row.length - 1);
    if (row.slice(Math.min(at, to), Math.max(at, to) + 1).some((f) => ["DIV", "MIX"].includes(f.block)))
      return;
    row.splice(to, 0, ...row.splice(at, 1));
  }
  // Lleva el bloque elegido a la fila y posición indicadas (la del casillero donde se suelta).
  function moveTo(list, at) {
    const fx = current(),
      r = api.route();
    if (!fx || !api.canEdit() || ["DIV", "MIX"].includes(fx.block)) return false;
    const from = r.a.includes(fx) ? r.a : r.b,
      to = r[list];
    if (!to) return false;
    from.splice(from.indexOf(fx), 1);
    to.splice(clamp(at, 0, to.length), 0, fx);
    return true;
  }
  function remove() {
    const fx = current(),
      r = api.route();
    if (!fx || !api.canEdit() || ["DIV", "MIX"].includes(fx.block)) return false;
    const row = r.a.includes(fx) ? r.a : r.b;
    row.splice(row.indexOf(fx), 1);
    api.message("BORRADO · " + fx.id);
    return true;
  }
  function copy() {
    const fx = current();
    if (!fx || !api.canEdit()) return;
    if (!clip || clip.block !== fx.block) {
      clip = structuredClone(fx);
      api.message("COPY · " + fx.id);
    } else {
      Object.assign(fx, { ...clip, id: fx.id });
      clip = null;
      api.message("PASTE · " + fx.id);
    }
  }
  function adjust(index, n) {
    const f = current(),
      key = params(f)[page * 4 + index];
    if (!key || key === "sub d." || !api.canEdit()) return;
    const d = catalog[f.block]?.[f.model]?.[key],
      range =
        key === "power amp"
          ? POWER_TUBES.length - 1
          : Array.isArray(d)
            ? d.length - 1
            : d?.type === "boolean"
              ? 1
              : 100;
    const v = Number(f.params[key] ?? 1);
    if (!Number.isFinite(v)) return;
    f.params[key] = range === 1 ? wrap(v + n, 2) : clamp(v + n, 0, Math.max(range, v));
  }
  return {
    current,
    preview(name) {
      if (picker && names().includes(name)) model = name;
    },
    browse,
    apply,
    adjust,
    moveList,
    moveBlock,
    moveTo,
    remove,
    copy,
    pickCategory,
    params,
    reset() {
      picker = false;
      page = 0;
    },
    close() {
      picker = false;
    },
    next() {
      page = wrap(page + 1, Math.max(1, Math.ceil(params(current()).length / 4)));
    },
    focus(key) {
      page = Math.max(0, Math.floor(params(current()).indexOf(key) / 4));
    },
    get page() {
      return page;
    },
    get picker() {
      return picker;
    },
    get category() {
      return category;
    },
    get model() {
      return model;
    },
    get names() {
      return names();
    },
    get types() {
      return types;
    },
  };
}
