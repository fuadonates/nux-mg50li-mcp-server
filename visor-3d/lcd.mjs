import * as T from "three";
import { drawHome, homeTargets } from "./home.mjs";
import { drawSettings } from "./settings-display.mjs";
import { drawEditor, editHeader } from "./editor-display.mjs";

export const colors = {
  WAH: "#f1bd83",
  PL: "#bde4ad",
  "S/R": "#97d166",
  NG: "#b6ed47",
  CMP: "#dcfb61",
  EFX: "#ff763e",
  AMP: "#f43942",
  IR: "#2ec5e6",
  EQ: "#ebeff3",
  MOD: "#269dff",
  DLY: "#98e5ed",
  RVB: "#e0e3f4",
  DIV: "#72bcf2",
  MIX: "#a4a8da",
};
const symbols = {
  WAH: "M-22 6 L-4 -8 L22 -2 L22 9 L-22 9 Z",
  PL: "M-19 -12 H14 L8 -18 M19 12 H-14 L-8 18",
  "S/R": "M-21 -8 H19 L11 -15 M21 8 H-19 L-11 15",
  NG: "M-22 0 H-8 V-13 H8 V13 H22",
  CMP: "M-21 14 Q-9 -7 0 -8 L22 -13",
  EFX: "M-22 11 L-14 11 L-4 -15 L4 15 L14 -11 H22",
  AMP: "M-22 -14 H22 V15 H-22 Z M-22 -3 H22 M-14 -8 H-10 M-3 -8 H1 M8 -8 H12",
  IR: "M-19 -6 H-8 L3 -15 V15 L-8 6 H-19 Z M10 -8 Q18 0 10 8 M17 -15 Q31 0 17 15",
  EQ: "M-15 -16 V16 M0 -16 V16 M15 -16 V16 M-20 -5 H-10 M-5 6 H5 M10 -3 H20",
  MOD: "M-24 0 Q-12 -21 0 0 T24 0 M-24 9 Q-12 -12 0 9 T24 9",
  DLY: "M-22 0 L-16 -15 L-8 14 L0 -10 L8 9 L14 -5 L22 4",
  RVB: "M-18 -10 H5 V12 H-18 Z M-11 -15 H11 V7 M-4 -20 H17 V1",
  DIV: "M-19 0 H-8 L12 -12 H20 M-8 0 L12 12 H20",
  MIX: "M-20 -12 H-12 L8 0 H20 M-20 12 H-12 L8 0",
};

export function screen(w, parent) {
  const {
    painted,
    decal,
    round,
    paints: { ink, edge },
    mat,
    basic,
    rect,
    line,
    label,
  } = w;
  round(118.5, 3.8, 70.2, 1.9, edge, 79, 41.12, 53, parent);
  // Bisel satinado. La cara inferior recoge la luz del panel y el borde interior
  // da sombra al vidrio. Se pinta una sola vez, separado de la textura dinámica.
  const rim = painted(1186, 702);
  const bevel = rim.ctx.createLinearGradient(0, 0, 0, 702);
  bevel.addColorStop(0, "#a19484");
  bevel.addColorStop(0.16, "#afa99c");
  bevel.addColorStop(0.86, "#cdc7bd");
  bevel.addColorStop(1, "#f2ece0");
  rect(rim.ctx, 0, 0, 1186, 702, 50, bevel);
  rim.ctx.shadowColor = "#241e1ed9";
  rim.ctx.shadowBlur = 20;
  rim.ctx.shadowOffsetY = -7;
  rect(rim.ctx, 32, 32, 1122, 638, 31, "#202124");
  decal(118.6, 70.2, 79, 44.06, 53, basic(0xffffff, { map: rim.map, alphaTest: 0.4 }), parent);
  round(111.5, 2.18, 63.6, 1.07, ink, 79, 43.06, 53, parent);
  // Lienzo al doble de la resolución lógica (1056 × 594): texto nítido también en perspectiva.
  const { map, ctx: c } = painted(2112, 1188);
  const display = decal(110.5, 62.2, 79, 44.22, 53, basic(0xffffff, { map }), parent);
  // El cristal es independiente de los píxeles: un reflejo nítido y tenue, sin velar el texto.
  const glass = mat(0xb9cadb, 0.6, 0.06, { opacity: 0.034, transparent: true, depthWrite: false });
  decal(110.5, 62.2, 79, 44.28, 53, glass, parent);
  let areas = [],
    actions = [];
  const hit = (x, y, w, h, name, run, drag = false) => actions.push({ x, y, w, h, name, run, drag });
  function touch(uv) {
    if (!uv) return;
    const x = uv.x * 1056,
      y = (1 - uv.y) * 594;
    for (let i = actions.length - 1; i >= 0; i--) {
      const a = actions[i];
      if (x >= a.x && x <= a.x + a.w && y >= a.y && y <= a.y + a.h) return a;
    }
  }
  function draw(p, number, selected, notice, power, home, photo, ui) {
    actions = [];
    areas = [];
    const { panel } = ui;
    // Con brillo bajo el LCD sigue legible: piso de 0.3 en lugar de 0.15.
    display.material.color.setScalar(Math.min(1, 0.3 + 0.07 * panel.state.lcd));
    const { a, b, target = p.target } = p.scenes[number - 1];
    const chosen = [...a, ...b].find((f) => f.id === selected);
    c.setTransform(2, 0, 0, 2, 0, 0);
    c.fillStyle = "#060607";
    c.fillRect(0, 0, 1056, 594);
    if (power !== "on") {
      areas = [];
      if (power === "unknown") label(c, "SIN CONFIRMAR", 528, 297, 53, "#a8b0b7", 550);
      if (power === "sync") {
        // Mientras consulta o sin respuesta: el motivo es el mismo que muestra el panel USB.
        const why = ui.reading || "Consultando la MG-50Li…";
        const asking = why.startsWith("Consultando");
        label(c, asking ? "LEYENDO LA MG-50Li" : "SIN LECTURA DE LA MG-50Li", 528, 270, 44, asking ? "#8ddddf" : "#e0b070", 640);
        label(c, why, 528, 335, 26, "#a8b0b7", 640);
      }
      map.needsUpdate = true;
      return;
    }
    const head = () => editHeader(c, w, p, number, ui.target, photo, ui.live);
    if (panel.page) {
      drawSettings(c, w, panel, hit, head);
      map.needsUpdate = true;
      return;
    }
    if (home && !ui.edit.picker) {
      areas = [];
      drawHome(c, w, p, number, ui.target, notice, photo, ui);
      homeTargets.shortcuts.forEach(({ x, text }, i) =>
        hit(x - 9, 445, 204, 148, text, () => ui.shortcut(i)),
      );
      hit(0, 0, 1056, 105, "Global Setting", () => ui.open("grid"));
      hit(565, 325, 77, 109, "Guardar en sesión", () => ui.open("save"));
      homeTargets.scenes.forEach((x, i) => {
        if (i === 2 && !panel.state.s3 && !ui.live) return;
        hit(x - 8, 325, 121, 110, "S" + (i + 1), () => ui.scene(i + 1));
      });
      map.needsUpdate = true;
      return;
    }
    head();
    if (drawEditor(c, w, ui, p.scenes[number - 1], selected, colors, symbols, hit)) {
      if (notice) {
        rect(c, 300, 13, 470, 76, 8, "#172234");
        label(c, notice, 535, 53, Math.min(32, 700 / notice.length), "#aaffff");
      }
      map.needsUpdate = true;
      return;
    }
    rect(c, 0, 0, 1056, 105, 16, "#171a1e");
    label(c, p.slot, 20, 58, 79, "#a9f5fa", 900, "left");
    rect(c, 191, 24, 70, 53, 6, "#a2edf8");
    label(c, "S" + number, 226, 54, 34, "#19252b", 800);
    label(c, p.name, 286, 57, 40, "#fcf8fa", 650, "left");
    label(c, "SIM", 990, 55, 27, "#a7bfc9");
    areas = [];
    const y = b.length ? 195 : 250,
      step = 928 / Math.max(a.length, 1),
      px = (i) => 64 + (i + 0.5) * step;
    const trace = "#83ccd2";
    line(
      c,
      [
        [32, y],
        [1020, y],
      ],
      trace,
      3.5,
    );
    label(c, "IN", 30, y - 21, 19, "#cccccc");
    const div = a.findIndex((f) => f.block === "DIV"),
      mix = a.findIndex((f) => f.block === "MIX");
    const parallel = b.length > 0 && div >= 0 && mix > div;
    label(c, "OUT", 1017, b.length && !parallel ? 317 : y - 21, 19, "#cccccc");
    if (parallel) {
      // La fila inferior puede tener más bloques que el espacio entre DIV y MIX.
      const left = px(div),
        right = px(mix),
        pitch = Math.max(114, Math.min(148, (right - left) / (b.length + 1)));
      const width = pitch * (b.length - 1) + 124;
      const x = Math.max(25, Math.min((left + right - width) / 2, 1031 - width));
      line(
        c,
        [
          [left, y],
          [left, 266],
          [x, 266],
          [x, 337],
          [x + width, 337],
          [x + width, 266],
          [right, 266],
          [right, y],
        ],
        trace,
        3.5,
      );
      b.forEach((fx, i) => block(fx, x + 62 + pitch * i, 337));
    } else if (b.length) {
      line(
        c,
        [
          [1020, y],
          [1020, 266],
          [32, 266],
          [32, 337],
          [1020, 337],
        ],
        trace,
        3.5,
      );
      b.forEach((fx, i) => block(fx, 64 + (928 * (i + 0.5)) / b.length, 337));
    }
    a.forEach((fx, i) => block(fx, px(i), y));
    function block(fx, x, y) {
      const color = colors[fx.block] || "#eee";
      const fg = fx.on ? "#101319" : color;
      if (chosen === fx) rect(c, x - 54, y - 56, 108, 112, 12, "#cafff8");
      rect(c, x - 48, y - 50, 96, 100, 8, fx.on ? color : "#232830");
      c.save();
      c.translate(x, y - 13);
      c.strokeStyle = fg;
      c.lineWidth = 4;
      c.lineJoin = c.lineCap = "round";
      c.stroke(new Path2D(symbols[fx.block] || "M-15 0 H15"));
      c.restore();
      label(
        c,
        fx.id + (fx.warning ? "?" : ""),
        x,
        y + 28,
        Math.min(26, 139 / (fx.id.length + (fx.warning ? 1 : 0))),
        fg,
        800,
      );
      areas.push({ x, y, fx });
    }
    let summary = chosen
      ? chosen.id + "   " + chosen.model + (chosen.on ? "" : "   BYPASS")
      : target.toUpperCase();
    const amps = [...a, ...b].filter((f) => f.block === "AMP");
    const amp = amps[0]?.model || "Sin AMP";
    if (!chosen) summary = amp + "    /    " + (amps[1]?.model || summary);
    label(
      c,
      notice || summary,
      528,
      b.length ? 431 : 390,
      Math.min(b.length ? 32 : 43, 1540 / (notice || summary).length),
      "#a5f4f2",
      680,
    );
    const params = chosen ? Object.entries(chosen.params) : [];
    const cells = chosen
      ? [["BLOQUE", chosen.id], ...params.slice(0, 4)]
      : [
          ["CHAIN", parallel ? "PARALLEL" : "SINGLE"],
          ["MODULE", amps.length ? "AMP" : "OFF"],
          ["MODEL", amp],
          ["EXP", target.toUpperCase()],
          ["SCENE", "S" + number],
        ];
    cells.forEach(([key, value], i) => {
      const x = 20 + 205 * i;
      rect(c, x, 467, 191, 106, 6, i ? "#444848" : "#a1e4f2");
      rect(c, x + 3, 470, 185, 64, 4, "#0d1217");
      const str = String(value);
      label(c, str, x + 95, 505, Math.min(34, 292 / str.length), "#9fe3ec", 700);
      label(c, key.toUpperCase(), x + 95, 555, 24, i ? "#eff2f1" : "#14191b");
    });
    const sheen = c.createLinearGradient(0, 0, 375, 440);
    sheen.addColorStop(0, "#ebf7ff38");
    sheen.addColorStop(0.8, "#ebf7ff00");
    sheen.addColorStop(1, "#ebf7ff00");
    rect(c, 0, 0, 1056, 594, 8, sheen);
    map.needsUpdate = true;
  }
  function at(uv) {
    if (!uv) return;
    return areas.find(
      ({ x, y }) => Math.abs(uv.x * 1056 - x) < 54 && Math.abs((1 - uv.y) * 594 - y) < 57,
    )?.fx;
  }
  return { display, draw, at, touch };
}
