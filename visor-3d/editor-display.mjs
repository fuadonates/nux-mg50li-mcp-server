import { displayModel, paramLabel, tagName } from "./editor.mjs";
import { drawLook } from "./looks.mjs";
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const cyan = "#68f9ff",
  pale = "#e4fbff",
  dark = "#0b1122";
export function editHeader(c, w, p, n, target, photo, live) {
  const { rect, label } = w;
  const strip = c.createLinearGradient(0, 0, 1056, 0);
  strip.addColorStop(0, "#323651");
  strip.addColorStop(0.69, "#111827");
  strip.addColorStop(1, "#294041");
  rect(c, 0, 0, 1056, 101, 0, strip);
  c.save();
  c.shadowColor = "#02eaff";
  c.shadowBlur = 9;
  label(c, p.slot, 24, 56, 78, cyan, 900, "left");
  rect(c, 199, 24, 58, 43, 5, cyan);
  label(c, "S" + n, 228, 47, 24, "#18677a");
  label(c, p.name, 268, 59, Math.min(40, 510 / Math.max(1, p.name.length)), cyan, 750, "left");
  if (photo) {
    label(c, "♩=034", 698, 51, 32, cyan);
    rect(c, 958, 41, 58, 26, 7, "#bbffcd");
    rect(c, 962, 44, 50, 20, 5, "#2ee06b");
    label(c, "ϟ", 942, 51, 26, "#64ff88");
  } else label(c, live ? "USB" : "SIM", 982, 51, 26, cyan);
  label(c, "◢  " + target.split(" ")[0].replace(/^(\D+)$/, (s) => s + "1"), 848, 52, 26, cyan);
  c.restore();
}
function cabinet(c, w, model, x, y, scale, amp, color) {
  const { rect, label } = w;
  c.save();
  c.translate(x, y);
  c.scale(scale, scale);
  // Aspecto del equipo real cuando el modelo lo tiene; si no, el dibujo genérico.
  const look = drawLook(c, w, model, amp);
  if (look) {
    c.restore();
    // El nombre se achica hasta entrar en la franja de esa caja.
    const text = displayModel(model);
    let size = Math.min(19, 318 / (model.length || 1));
    c.font = "700 " + size + "px Arial";
    const fit = (look.band - 8) / Math.max(1, c.measureText(text).width);
    if (fit < 1) size *= fit;
    w.label(c, text, x + 114 * scale, y + (amp ? 24 : 61) * scale, size * scale, look.ink);
    return;
  }
  if (amp) {
    c.shadowColor = "#80ebff";
    c.shadowBlur = 6;
    rect(c, 33, -10, 34, 8, 3, pale);
    rect(c, 163, -10, 34, 8, 3, pale);
    rect(c, 62, -12, 104, 6, 3, "#546473");
    rect(c, 0, 0, 229, 155, 8, pale);
    rect(c, 3, 3, 223, 149, 7, "#191f30");
    rect(c, 6, 43, 217, 106, 2, "#3c4352");
    c.shadowBlur = 0;
    c.lineWidth = 1.1;
    c.strokeStyle = "#c7d4eb";
    c.beginPath();
    c.rect(6, 43, 217, 106);
    c.clip();
    for (let i = -80; i < 310; i += 10) {
      for (const d of [-1, 1]) {
        c.beginPath();
        c.moveTo(i, 43);
        c.lineTo(i + d * 57, 151);
        c.stroke();
      }
    }
  } else {
    // Pedal claro con la franja del nombre en el color de la categoría.
    rect(c, 33, -15, 161, 190, 16, "#8f9aa0");
    rect(c, 36, -12, 155, 184, 14, "#e2e6e8");
    rect(c, 36, 48, 155, 26, 0, color);
    for (let j = 0; j < 3; j++) {
      rect(c, 51 + 48 * j, 7, 28, 28, 14, dark);
      rect(c, 63 + 48 * j, 9, 4, 12, 2, pale);
    }
    rect(c, 50, 88, 128, 64, 5, dark);
    rect(c, 103, 103, 27, 27, 14, "#b4c7ce");
  }
  c.restore();
  w.label(
    c,
    displayModel(model),
    x + 114 * scale,
    y + (amp ? 24 : 61) * scale,
    Math.min(19, 318 / (model.length || 1)) * scale,
    amp ? pale : dark,
  );
}
const joins = ["DIV", "MIX"];
// Topología de la vista CHAIN del LCD: serie (dos filas encadenadas), DIV…MIX en paralelo,
// o DIV sin MIX, que manda la fila A a OUT y la B a XLR. Rellena con casilleros "+" hasta 14.
export function chainLayout(a, b) {
  const div = a.findIndex((f) => f.block === "DIV"),
    mix = a.findIndex((f) => f.block === "MIX");
  const mode = div >= 0 && mix > div ? "parallel" : div >= 0 ? "split" : "serial";
  let top = a,
    bottom = b;
  if (mode === "serial" && a.length > 7) {
    top = a.slice(0, 7);
    bottom = [...a.slice(7), ...b];
  }
  let free = Math.max(0, 14 - [...a, ...b].filter((f) => !joins.includes(f.block)).length);
  if (mode === "serial" && top.length < 7) {
    const n = Math.min(free, 7 - top.length);
    top = [...top, ...Array(n).fill(null)];
    free -= n;
  }
  const room = Math.max(bottom.length, mode === "parallel" ? 6 : 7);
  bottom = [...bottom, ...Array(Math.max(0, Math.min(free, room - bottom.length))).fill(null)];
  const pitch = Math.min(118, 833 / Math.max(1, top.length - 1));
  return { mode, div, mix, top, bottom, pitch };
}
// Fila y posición reales del casillero (row, i) de la vista cadena. En serie con más de 7
// bloques la fila de abajo empieza con el resto de A.
export function cellTarget(a, b, row, i) {
  const net = chainLayout(a, b);
  if (row === "a") return { list: "a", at: Math.min(i, a.length) };
  if (net.mode === "serial" && a.length > 7) {
    const extra = a.length - 7;
    if (i < extra) return { list: "a", at: 7 + i };
    return { list: "b", at: Math.min(i - extra, b.length) };
  }
  return { list: "b", at: Math.min(i, b.length) };
}
function corners(c, rect, x, y, w, h, g = "#57f27c") {
  const
    L = 17,
    t = 5,
    left = x - w / 2 - 7,
    right = x + w / 2 + 7,
    top = y - h / 2 - 7,
    bottom = y + h / 2 + 7;
  c.save();
  c.shadowColor = g;
  c.shadowBlur = 8;
  for (const [cx, sx] of [
    [left, 1],
    [right, -1],
  ])
    for (const [cy, sy] of [
      [top, 1],
      [bottom, -1],
    ]) {
      rect(c, sx > 0 ? cx : cx - L, sy > 0 ? cy : cy - t, L, t, 2, g);
      rect(c, sx > 0 ? cx : cx - t, sy > 0 ? cy : cy - L, t, L, 2, g);
    }
  c.restore();
}
function glyph(c, x, y, path, dots = []) {
  c.save();
  c.translate(x, y);
  c.strokeStyle = c.fillStyle = cyan;
  c.lineWidth = 4;
  c.lineCap = c.lineJoin = "round";
  c.shadowColor = cyan;
  c.shadowBlur = 6;
  c.stroke(new Path2D(path));
  for (const [px, py] of dots) {
    c.beginPath();
    c.arc(px, py, 7, 0, Math.PI * 2);
    c.fill();
  }
  c.restore();
}
function chainIcon(c, mode, x, y) {
  const shapes = {
    serial: ["M-48 -12 H36 V0 H-36 V12 H48", [[-26, -12], [2, -12], [-8, 12], [22, 12]]],
    parallel: ["M-48 -10 H48 M-30 -10 V10 H30 V-10", [[-12, -10], [14, -10], [0, 10]]],
    split: ["M-48 -10 H48 M-30 -10 V10 H48", [[-6, -10], [22, -10], [0, 10], [26, 10]]],
  };
  glyph(c, x, y, ...shapes[mode]);
}
function moveIcon(c, x, y) {
  glyph(
    c,
    x,
    y,
    "M-26 0 H26 M0 -24 V24 M-26 0 l9 -8 M-26 0 l9 8 M26 0 l-9 -8 M26 0 l-9 8" +
      " M0 -24 l-8 9 M0 -24 l8 9 M0 24 l-8 -9 M0 24 l8 -9 M-7 -7 H7 V7 H-7 Z",
  );
}
function pagesIcon(c, rect, x, y) {
  glyph(c, x, y, "M-6 -24 H14 Q20 -24 20 -18 V10");
  rect(c, x - 18, y - 16, 30, 40, 6, dark);
  glyph(c, x, y, "M-12 -16 H6 Q12 -16 12 -10 V18 Q12 24 6 24 H-12 Q-18 24 -18 18 V-10 Q-18 -16 -12 -16 Z");
}
// Canales de un color #rgb o #rrggbb. Cualquier otro formato cuenta como gris medio.
const rgb = (h) => {
  const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(h ?? "");
  if (!m) return [128, 128, 128];
  const s = m[1].length === 3 ? [...m[1]].map((d) => d + d).join("") : m[1];
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16));
};
const tint = (hex, to, t) => {
  const [x, y] = [rgb(hex), rgb(to)];
  return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("");
};
const luminance = (hex) =>
  rgb(hex)
    .map((v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
// Texto oscuro o claro, el que más contraste dé sobre el fondo.
const readable = (bg) => {
  const l = luminance(bg),
    ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  return ratio(l, luminance(dark)) >= ratio(l, luminance(pale)) ? dark : pale;
};
function dial(c, x, y, value) {
  // Perilla de amplificador como en la pantalla: anillo negro numerado del 1 al 10 y tapa blanca.
  const angle = (50 - clamp(Number(value) || 0, 0, 100)) * 0.048;
  c.save();
  c.translate(x, y);
  c.fillStyle = "#16181c";
  c.beginPath();
  c.arc(0, 0, 47, 0, Math.PI * 2);
  c.fill();
  c.fillStyle = "#e9eef0";
  c.font = "700 14px Arial";
  c.textAlign = "center";
  c.textBaseline = "middle";
  for (let n = 1; n <= 10; n++) {
    // Como en la pantalla, el 1 queda abajo a la derecha y la escala sube hacia la izquierda.
    const a = 2.4 - ((n - 1) / 9) * 4.8;
    c.fillText(String(n), Math.sin(a) * 37, -Math.cos(a) * 37);
  }
  c.fillStyle = "#f3f6f6";
  c.beginPath();
  c.arc(0, 0, 26, 0, Math.PI * 2);
  c.fill();
  c.rotate(angle);
  c.fillStyle = "#16181c";
  c.beginPath();
  c.moveTo(-5, -22);
  c.lineTo(5, -22);
  c.lineTo(0, -31);
  c.fill();
  c.restore();
}
function tube(c, x, y) {
  // Válvula de potencia: ampolla de vidrio, placas grises y zócalo negro con patas.
  c.save();
  c.translate(x, y);
  c.fillStyle = "#dfe7ea";
  c.globalAlpha = 0.85;
  c.beginPath();
  c.roundRect(-17, -52, 34, 78, [16, 16, 4, 4]);
  c.fill();
  c.globalAlpha = 1;
  c.fillStyle = "#7c858b";
  c.fillRect(-9, -36, 18, 44);
  c.fillStyle = "#b9c2c7";
  c.fillRect(-5, -32, 10, 36);
  c.fillStyle = "#16181c";
  c.fillRect(-19, 26, 38, 16);
  c.fillStyle = "#c9cfd3";
  for (const dx of [-10, 0, 10]) c.fillRect(dx - 2, 42, 4, 12);
  c.restore();
}
function knob(c, x, y, value, ink) {
  // Perilla del LCD: aro oscuro dentado, tapa blanca, línea indicadora y tres puntos de escala.
  const angle = (clamp(Number(value) || 0, 0, 100) - 50) * 0.048;
  c.save();
  c.translate(x, y);
  c.fillStyle = ink;
  for (const a of [-2.4, 0, 2.4]) {
    c.beginPath();
    c.arc(Math.sin(a) * 58, -Math.cos(a) * 58, 4, 0, Math.PI * 2);
    c.fill();
  }
  c.fillStyle = "#1a1d22";
  c.beginPath();
  for (let i = 0; i <= 48; i++) {
    const a = (i / 48) * Math.PI * 2,
      r = i % 4 < 2 ? 46 : 42;
    c[i ? "lineTo" : "moveTo"](Math.cos(a) * r, Math.sin(a) * r);
  }
  c.fill();
  c.fillStyle = "#3a3f46";
  c.beginPath();
  c.arc(0, 0, 36, 0, Math.PI * 2);
  c.fill();
  c.fillStyle = "#f6f8f8";
  c.beginPath();
  c.arc(0, 0, 27, 0, Math.PI * 2);
  c.fill();
  c.rotate(angle);
  c.strokeStyle = "#f6f8f8";
  c.lineWidth = 5;
  c.lineCap = "round";
  c.beginPath();
  c.moveTo(0, -24);
  c.lineTo(0, -44);
  c.stroke();
  c.restore();
}
export function drawEditor(c, w, ui, scene, selected, colors, symbols, hit) {
  const { edit, select, browse, refresh, fxButton, back, apply, adjust } = ui;
  const { rect, label, line } = w;
  const { a, b } = scene;
  const all = [...a, ...b],
    fx =
      edit.current() || all.find((f) => f.id === ui.last) || all.find((f) => f.id === "AMP") || all[0];
  if (!fx && !edit.picker && !ui.free) return false;
  const drawIcon = (key, x, y, fg, scale = 1) => {
    c.save();
    c.translate(x, y);
    c.scale(scale, scale);
    c.lineWidth = 3.8;
    c.lineCap = c.lineJoin = "round";
    c.strokeStyle = fg;
    c.stroke(new Path2D(symbols[key] || "M-15 0 H15"));
    c.restore();
  };
  if (edit.picker) {
    const ampLabels = {
      "Class A30": "CLASSA30",
      "Plexi 100W": "PLEXI100",
      "Plexi 45": "PLEXI45",
      "Brit 800": "BRIT800",
      "1987 X 50W": "1987X50W",
      "SLO 100": "SLO100",
      "Fireman HBE": "FRIEHBE",
      "Dual Rect": "DUALRECT",
    };
    for (const [i, list, value, x, width, count] of [
      [1, edit.types, edit.category, 16, 213, 6],
      [2, edit.names, edit.model, 282, 268, 8],
    ]) {
      const start = Math.max(0, Math.min(list.indexOf(value) - (i === 1 ? 3 : 0), list.length - count));
      const height = 458 / count;
      // El LCD deja visibles los casilleros vacíos de la lista.
      for (let j = list.length; j < count; j++) rect(c, x, 115 + j * height, width, height - 7, 7, "#141b27");
      list.slice(start, start + count).forEach((name, j) => {
        const top = 115 + j * height,
          on = name === value;
        rect(c, x, top, width, height - 7, 7, on ? (i === 1 ? cyan : "#eefcff") : "#192334");
        if (i === 1) drawIcon(name, x + 48, top + height / 2 - 4, colors[name] || cyan);
        const caption = i === 1 ? name.replace("NG", "GATE") : (ampLabels[name] ?? displayModel(name));
        label(
          c,
          caption,
          x + (i === 1 ? 92 : 12),
          top + height / 2 - 3,
          Math.min(28, (i === 1 ? 176 : 370) / caption.length),
          on ? (i === 1 ? dark : "#139bb6") : pale,
          650,
          "left",
        );
        // Arrastrar la lista la desplaza como en una pantalla táctil; tocar elige.
        hit(
          x,
          top,
          width,
          height,
          name,
          () => {
            if (i === 1) {
              edit.pickCategory(name);
              refresh();
            } else apply(name);
          },
          "list" + i,
        );
      });
      rect(c, x + 12 + width, 120, 10, 444, 5, "#385276");
      rect(
        c,
        x + 10 + width,
        120 + (390 * Math.max(0, list.indexOf(value))) / Math.max(1, list.length - 1),
        14,
        54,
        6,
        cyan,
      );
      // La barra avanza o retrocede al tocarla y se puede arrastrar.
      for (const d of [-1, 1])
        hit(
          x + width,
          105 + (d > 0 ? 233 : 0),
          43,
          233,
          d < 0 ? "Anterior" : "Siguiente",
          () => {
            edit.moveList(i, d);
            refresh();
          },
          "bar" + i,
        );
    }
    const plate = c.createLinearGradient(600, 112, 1046, 580);
    plate.addColorStop(0, "#353c3f");
    plate.addColorStop(1, "#1b2023");
    rect(c, 604, 112, 440, 468, 10, plate);
    cabinet(c, w, edit.model, 673, 261, 1.26, edit.category === "AMP", colors[edit.category]);
    if (ui.live) label(c, "VISTA PREVIA", 817, 533, 23, cyan);
    hit(620, 108, 430, 480, (ui.live ? "Vista previa " : "Aplicar ") + edit.model, () =>
      apply(edit.model),
    );
    hit(0, 0, 1056, 98, "Atrás", back);
    return true;
  }
  const compact = !!selected;
  const y1 = compact ? 478 : 194,
    y2 = compact ? 540 : 329;
  const h = compact ? 42 : 80;
  const net = chainLayout(a, b);
  const x1 = (i) => 117 + i * net.pitch,
    // En paralelo la fila B termina antes para que su retorno a MIX no pise la salida.
    limit = net.mode === "parallel" ? 890 : 950,
    n2 = net.bottom.length,
    // La fila B arranca bajo el bloque que sigue al DIV, pero se corre a la izquierda si no entra.
    start2 = Math.max(
      117,
      Math.min(net.mode === "serial" ? x1(1) : x1(net.div + 1), limit - (n2 - 1) * 106),
    ),
    pitch2 = Math.min(net.pitch, (limit - start2) / Math.max(1, n2 - 1)),
    x2 = (i) => start2 + i * pitch2,
    detour = net.mode !== "serial" && start2 < x1(net.div) + 0.3 * pitch2,
    ym = (y1 + y2) / 2,
    yd = detour ? y1 + (y2 - y1) * 0.33 : ym,
    yr = detour ? y1 + (y2 - y1) * 0.67 : ym;
  const paths = [];
  if (net.mode === "serial") {
    // Como en el LCD: la fila 1 baja, vuelve a la izquierda y la fila 2 sale a OUT y XLR.
    const right = Math.min(x1(net.top.length - 1) + 0.77 * net.pitch, 990),
      left = start2 - 1.05 * pitch2;
    paths.push([
      [0, y1],
      [right, y1],
      [right, ym],
      [left, ym],
      [left, y2],
      [1027, y2],
      [1027, y1],
      [1052, y1],
    ]);
  } else {
    paths.push([
      [5, y1],
      [1052, y1],
    ]);
    const from = x1(net.div),
      end = x2(n2 - 1) + 0.6 * pitch2,
      // Si la fila B empieza a la izquierda del DIV, la rama baja y vuelve hacia la izquierda.
      drop = detour
        ? [
            [from, y1],
            [from, yd],
            [start2 - 0.6 * pitch2, yd],
            [start2 - 0.6 * pitch2, y2],
          ]
        : [
            [from, y1],
            [from, y2],
          ];
    paths.push(
      net.mode === "parallel"
        ? [...drop, [end, y2], [end, yr], [x1(net.mix), yr], [x1(net.mix), y1]]
        : [...drop, [1052, y2]],
    );
  }
  // Con MIX o en serie, OUT y XLR comparten la misma salida. DIV sin MIX separa A en OUT y B en XLR.
  if (net.mode === "parallel")
    paths.push([
      [1027, y1],
      [1027, y2],
      [1052, y2],
    ]);
  if (net.mode === "serial")
    paths.push([
      [1027, y2],
      [1052, y2],
    ]);
  c.save();
  c.shadowBlur = 7;
  c.shadowColor = cyan;
  for (const p of paths) line(c, p, cyan, 3.5);
  c.restore();
  label(c, "IN", 29, y1 - 16, 19, cyan);
  label(c, "OUT", 1019, y1 - 24, 19, pale);
  label(c, "XLR", 1022, y2 + (compact ? 30 : 26), 19, pale);
  const base = compact ? 96 : 80;
  const cells = [
    ...net.top.map((item, i) => [item, x1(i), y1, Math.min(base, net.pitch - 12), "a", i]),
    ...net.bottom.map((item, i) => [item, x2(i), y2, Math.min(base, pitch2 - 12), "b", i]),
  ];
  for (const [item, x, y, width, row, index] of cells) {
    const on = item?.on,
      color = colors[item?.block] || "#9aa6aa",
      fg = on ? dark : color;
    if (item ? item === fx && !ui.free : ui.free?.row === row && ui.free.i === index)
      corners(c, rect, x, y, width, h, item && ui.moving ? "#ffb84d" : undefined);
    if (item) {
      rect(c, x - width / 2, y - h / 2, width, h, 8, color);
      if (!on) rect(c, x - width / 2 + 2, y - h / 2 + 2, width - 4, h - 4, 7, "#172033");
      if (!compact) drawIcon(item.block, x, y - 11, fg, 0.82);
      const tag = tagName(item) + (item.warning ? "?" : "");
      label(c, tag, x, y + (compact ? 1 : 25), Math.min(compact ? 21 : 18, (width * 1.6) / tag.length), fg);
      // Las mismas dos formas del informe, visibles aun con el efecto en bypass.
      const marks = ui.marks?.get(item.id);
      if (marks) {
        c.save();
        c.translate(x + width / 2 - 3, y - h / 2 + 2);
        c.strokeStyle = "#071521";
        c.lineWidth = 3;
        if (marks.has("effect")) {
          c.save();
          c.rotate(Math.PI / 4);
          c.fillStyle = "#ffb84d";
          c.fillRect(-9, -9, 18, 18);
          c.strokeRect(-9, -9, 18, 18);
          c.restore();
          c.translate(-24, 0);
        }
        if (marks.has("level")) {
          c.beginPath();
          c.arc(0, 0, 11, 0, Math.PI * 2);
          c.fillStyle = "#49e3eb";
          c.fill();
          c.stroke();
        }
        c.restore();
      }
      // Arrastrar el bloque lo lleva al casillero donde se suelta.
      hit(
        x - width / 2 - 6,
        y - h / 2 - 4,
        width + 12,
        h + 8,
        item.id + " · " + item.model,
        () => select(item.id),
        joins.includes(item.block) ? { row, i: index } : { move: item.id, row, i: index },
      );
    } else {
      // Casillero libre: gris con borde fino, como el "+" del LCD.
      rect(c, x - width / 2, y - h / 2, width, h, 7, "#8d9a9c");
      rect(c, x - width / 2 + 2, y - h / 2 + 2, width - 4, h - 4, 6, "#1d2326");
      label(c, "+", x, y + 1, compact ? 27 : 43, pale, 400);
      hit(x - width / 2 - 6, y - h / 2 - 4, width + 12, h + 8, "Agregar bloque", () => browse(true, row), {
        row,
        i: index,
      });
    }
  }
  if (!compact && ui.free) {
    // Foco en un casillero libre: los botones agregan en esa fila.
    label(c, "+   AGREGAR BLOQUE", 52, 421, 28, cyan, 700, "left");
    ["CHAIN", "MODULE", "MODEL", "MOVE", "COPY / PASTE"].forEach((s, i) => {
      const x = 16 + i * 206;
      rect(c, x, 460, 194, 118, 6, "#567e9c");
      rect(c, x + 3, 463, 188, 77, 5, dark);
      if (i === 0) chainIcon(c, net.mode, x + 97, 502);
      else if (i <= 2) label(c, "+", x + 97, 504, 43, cyan, 400);
      label(c, s, x + 97, 560, 23, i <= 2 ? pale : "#5d6b78");
      if (i === 0) hit(x, 460, 195, 120, s, () => fxButton(0, fx));
      else if (i <= 2) hit(x, 460, 195, 120, "Agregar bloque", () => browse(true, ui.free.row));
    });
    hit(0, 0, 1056, 99, "Inicio", back);
    return true;
  }
  if (!compact) {
    label(c, "★   " + displayModel(fx.model), 52, 421, 28, cyan, 700, "left");
    ["CHAIN", "MODULE", "MODEL", "MOVE", "COPY / PASTE"].forEach((s, i) => {
      const x = 16 + i * 206;
      rect(c, x, 460, 194, 118, 6, "#567e9c");
      rect(c, x + 3, 463, 188, 77, 5, dark);
      if (i === 0) chainIcon(c, net.mode, x + 97, 502);
      else if (i === 3) moveIcon(c, x + 97, 502);
      else if (i === 4) pagesIcon(c, rect, x + 97, 502);
      else {
        const v = i === 1 ? tagName(fx) : displayModel(fx.model);
        if (i === 1) rect(c, x + 49, 480, 96, 41, 7, colors[fx.block] || cyan);
        label(c, v, x + 97, 504, Math.min(i === 2 ? 26 : 23, 290 / v.length), i === 1 ? dark : cyan);
      }
      label(c, s, x + 97, 560, 23, pale);
      hit(x, 460, 195, 120, s, () => fxButton(i, fx));
    });
    hit(0, 0, 1056, 99, "Inicio", back);
    return true;
  }
  const amp = fx.block === "AMP",
    color = colors[fx.block] || "#568add";
  rect(c, 0, 103, 1056, 45, 2, "#171520");
  // Pestaña de la categoría con el borde derecho en diagonal, como en el LCD.
  c.fillStyle = color;
  c.beginPath();
  c.moveTo(0, 103);
  c.lineTo(262, 103);
  c.lineTo(306, 148);
  c.lineTo(0, 148);
  c.fill();
  const category = fx.block === "NG" ? "GATE" : fx.block;
  label(c, category, 140, 127, 31, readable(color));
  label(
    c,
    displayModel(fx.model) + (fx.on ? "" : " · BYPASS"),
    663,
    126,
    Math.min(31, 991 / fx.model.length),
    pale,
  );
  // Panel claro teñido por la categoría, con textos oscuros. El AMP usa metal cepillado gris,
  // como la pantalla de la pedalera.
  const ink = amp ? pale : "#141c24";
  const paint = c.createLinearGradient(285, 143, 1056, 453);
  paint.addColorStop(0, amp ? "#5d666b" : tint(color, "#f4f7f6", 0.62));
  paint.addColorStop(1, amp ? "#9aa3a6" : tint(color, "#8b9aa3", 0.45));
  rect(c, 284, 149, 772, 291, 0, paint);
  if (amp) {
    // Vetas horizontales del metal cepillado.
    c.fillStyle = "#ffffff10";
    for (let y = 152; y < 438; y += 6) c.fillRect(284, y, 772, 2);
  }
  cabinet(c, w, fx.model, 24, 214, 1, amp, color);
  hit(0, 102, 1056, 48, "Modelo", () => browse(false));
  hit(0, 150, 280, 294, "Modelo", () => browse(false));
  const keys = edit.params(fx);
  keys.slice(edit.page * 4, edit.page * 4 + 4).forEach((key, i) => {
    if (!key) return;
    const x = 396 + i * 181,
      v = fx.params[key] ?? 1,
      name = paramLabel(fx, key);
    label(c, name, x, 200, Math.min(27, 245 / name.length), ink);
    if (key === "power amp") tube(c, x, 300);
    else if (key === "inputs") {
      for (let k = 0; k < 2; k++) {
        const y = 257 + k * 53;
        label(c, String(k + 1), x - 39, y, 24, ink);
        rect(c, x - 18, y - 19, 39, 39, 20, pale);
        if (k !== v % 2) rect(c, x - 11, y - 12, 24, 24, 12, dark);
        else
          line(
            c,
            [
              [x + 10, y + 10],
              [x + 29, y + 27],
            ],
            "#556579",
            8,
          );
      }
    } else if (amp) {
      dial(c, x, 290, v);
      label(c, String(v), x, 372, 27, ink, 800);
    } else {
      knob(c, x, 290, v, ink);
      // SUB D. no muestra número en la pedalera: es una subdivisión de tempo.
      if (key !== "sub d.") label(c, String(v), x, 372, 27, ink, 800);
    }
    // El arrastre de main.mjs toma la clave antes de " · ".
    const text = key + " · " + (key === "power amp" ? name : v);
    hit(x - 88, 163, 176, 237, text, (px, py) => adjust(i, px < x ? -1 : 1), true);
  });
  // Pestañas de página numeradas, como "1" y "2" en la pantalla de la pedalera.
  const pages = Math.max(1, Math.ceil(keys.length / 4));
  for (let j = 0; j < pages; j++) {
    const on = j === edit.page,
      x = 310 + j * 151;
    rect(c, x, 400, 145, 28, 3, on ? (amp ? "#dfe5e6" : ink) : amp ? "#ffffff30" : ink + "30");
    label(c, String(j + 1), x + 72, 415, 22, on ? (amp ? dark : pale) : ink);
  }
  if (pages > 1) label(c, "›", 1024, 413, 30, ink);
  hit(284, 399, 772, 45, "Más parámetros", () => {
    edit.next();
    refresh();
  });
  hit(0, 0, 1056, 99, "Ver cadena", back);
  return true;
}
