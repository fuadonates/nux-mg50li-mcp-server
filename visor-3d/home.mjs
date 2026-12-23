// Página de interpretación. El modo de foto usa la referencia de 98A.
// Con USB solo se muestran los indicadores que tienen una fuente de datos.
const cyan = "#15f4ff";
const muted = "#80b9c8";
const shortcuts = [
  {
    text: "STOMP / BPM",
    ink: "#ffdd63",
    tint: "#8d742a",
    path: "M-52 -4 L-32 -8 L-18 -20 Q-13 -12 -2 -15 Q9 -19 16 -21 Q19 -11 5 -6 L-14 2 L-20 6 L-30 5 L-36 15 Z M5 -1 V12 M-2 14 H12 M-3 2 H13 M45 8 V-19",
    fill: "M45 5 A10 7 -20 1 0 45 10 Z",
  },
  {
    text: "CTRL/EXP / VOL",
    ink: "#e8ff26",
    tint: "#95ac14",
    path: "M-27 -18 H-6 V18 H-31 V6 M-22 -11 H-10 M-21 -4 H-11 M-22 4 H-11 M4 -18 V18 M15 16 V9 M26 16 V2 M37 16 V-6 M48 16 V-16",
    fill: "M-40 4 A7 7 0 1 1 -39 4 Q-29 5 -28 15 H-51 Q-51 6 -40 4",
  },
  {
    text: "IMAGE",
    ink: "#a0ff29",
    tint: "#00cc59",
    path: "M-23 0 A23 23 0 1 0 23 0 A23 23 0 1 0 -23 0 M-16 0 H-10 L-7 -5 L-4 6 L0 -15 L4 13 L8 -5 L11 0 H16",
  },
  {
    text: "IN-TRIM / XLR",
    ink: "#ff92a8",
    tint: "#83536a",
    path: "M-52 0 A20 20 0 1 1 -12 0 A20 20 0 1 1 -52 0 M-45 0 A13 13 0 1 1 -19 0 A13 13 0 1 1 -45 0 M0 -21 V21 M11 0 A21 21 0 1 1 53 0 A21 21 0 1 1 11 0 M22 -3 L25 0 M32 -8 L35 -5 M31 6 L34 9",
  },
  {
    text: "CONSOLE",
    ink: "#49dcff",
    tint: "#0071b9",
    path: "M-44 -21 H-20 Q-14 -21 -14 -14 V13 Q-14 20 -20 20 H-44 Q-49 20 -49 13 V-14 Q-49 -21 -44 -21 M-41 -13 V9 M-32 -13 V9 M-23 -13 V9 M-43 -6 H-39 M-34 2 H-30 M-25 -4 H-21 M-2 -20 V20 M11 10 V-2 A17 17 0 1 1 45 -2 V10",
    fill: "M6 1 H16 V17 H6 Z M40 1 H50 V17 H40 Z",
  },
];
export const homeTargets = {
  shortcuts: shortcuts.map(({ text }, i) => ({ x: 24 + 204 * i, text })),
  scenes: [650, 771, 892],
};

export function drawHome(c, w, p, scene, target, notice, showReference, ui) {
  const { label, rect } = w;
  const reference = showReference && p.slot === "98A" && !ui.live;
  const glow = (
    str,
    x,
    y,
    size,
    fg = cyan,
    strength = 9,
    align = "center",
    weight = 700,
    maxWidth = Infinity,
  ) => {
    c.save();
    c.translate(x, y);
    c.shadowColor = fg;
    c.shadowBlur = strength;
    c.font = weight + " " + size + "px Arial, sans-serif";
    c.scale(Math.min(1, maxWidth / Math.max(1, c.measureText(str).width)), 1);
    label(c, str, 0, 0, size, fg, weight, align, "Arial, sans-serif");
    c.restore();
  };
  function icon(x, y, color, path, fill, width = 4) {
    c.save();
    c.translate(x, y);
    c.lineWidth = width;
    c.lineCap = "round";
    c.lineJoin = "round";
    c.fillStyle = c.strokeStyle = c.shadowColor = color;
    c.shadowBlur = 7;
    c.stroke(new Path2D(path));
    if (fill) c.fill(new Path2D(fill));
    c.restore();
  }
  c.save();
  c.beginPath();
  c.roundRect(0, 0, 1056, 594, 21);
  c.clip();
  const bg = c.createLinearGradient(0, 0, 0, 594);
  bg.addColorStop(0, "#2d2031");
  bg.addColorStop(0.53, "#211e2c");
  bg.addColorStop(0.72, "#061622");
  bg.addColorStop(1, "#06121a");
  rect(c, 0, 0, 1056, 594, 0, bg);
  const strip = c.createLinearGradient(0, 0, 1056, 0);
  strip.addColorStop(0, "#252a48");
  strip.addColorStop(0.39, "#252e3b");
  strip.addColorStop(1, "#344133");
  rect(c, 0, 0, 1056, 102, 0, strip);
  glow(p.slot, 26, 56, 90, "#06edff", 14, "left", 900, 192);
  if (ui.mode !== "PRESET" && !ui.live) glow(ui.mode, 366, 56, 32);
  rect(c, 550, 21, 80, 58, 6, "#04071170");
  icon(
    590,
    50,
    "#8ddddf",
    "M-21 0 H-12 L1 -13 H20 M-12 0 L1 13 H20 M-27 0 A4 4 0 1 0 -19 0 A4 4 0 1 0 -27 0",
    "M14 -18 L26 -13 L14 -8 Z M14 8 L26 13 L14 18 Z",
    3,
  );
  rect(c, 654, 21, 130, 58, 6, "#04071178");
  if (reference || ui.tempo) {
    icon(681, 51, cyan, "M11 7 V-17", "M11 6 A10 7 -20 1 0 11 11 Z", 6);
    glow("=" + String(ui.tempo || 34).padStart(3, "0"), 734, 54, 30);
  } else glow(ui.live ? "USB" : "SIM", 719, 53, 26, muted, 4);
  rect(c, 805, 21, 140, 58, 6, "#04071178");
  icon(835, 52, cyan, "M-18 11 H21 M-17 7 L17 -6 M-10 4 L-3 7 H14 L10 0", null, 4);
  const block = target.split(" ")[0];
  const exp =
    target === "Sin asignar"
      ? "OFF"
      : block === "VOLUME"
        ? "VOL"
        : /\d$/.test(block)
          ? block
          : block + "1";
  glow(exp, 900, 55, 24, cyan, 6, "center", 700, 72);
  if (reference) {
    glow("CPU:36%", 960, 131, 22, "#3afaff", 7);
    const battery = "#64ff6a";
    icon(981, 51, battery, "M-5 3 H0 L-1 10 L6 -3 H0 L2 -10 Z", null, 3);
    rect(c, 992, 41, 44, 22, 7, "#a6ffba");
    rect(c, 995, 44, 38, 16, 5, "#08dc25");
    rect(c, 1036, 47, 3, 10, 2, battery);
  } else {
    glow("S" + scene, 997, 53, 26, cyan, 6);
  }
  const title = notice || (ui.panel.state.large ? p.name : p.slot);
  c.save();
  c.translate(544, 263);
  c.scale(0.86, 1);
  glow(title, 0, 0, 90, "#04f1ff", 17, "center", 700, 1100);
  c.restore();
  if (reference || ui.live || ui.volume) {
    rect(c, 33, 348, 169, 65, 6, "#8bc6da");
    rect(c, 36, 351, 163, 59, 4, "#091827");
    for (let i = 0; i < 5; i++) rect(c, 50 + i * 9, 392 - 6 * i, 6, 6 + 6 * i, 2, cyan);
    glow(ui.volumeText === "Sin dato" ? "--" : ui.volumeText.replace(" ", ""), 145, 383, 29, cyan, 8, "center", 700, 86);
  }
  glow("★", 609, 380, 50, cyan, 9);
  homeTargets.scenes.forEach((x, i) => {
    if (i === 2 && !ui.panel.state.s3 && !ui.live) return;
    const active = i + 1 === scene;
    c.save();
    if (active) {
      c.shadowColor = "#07ebff";
      c.shadowBlur = 15;
    }
    rect(c, x, 354, 105, 49, 6, active ? "#30fbff" : muted);
    c.restore();
    if (!active) rect(c, x + 3, 357, 99, 43, 4, "#111b28");
    glow("S" + (i + 1), x + 52, 381, 32, active ? "#0a4e6b" : "#90c6d5", active ? 1 : 4, "center", 600);
  });
  const base = c.createLinearGradient(0, 443, 1056, 594);
  base.addColorStop(0, "#1b4230");
  base.addColorStop(0.6, "#003830");
  base.addColorStop(1, "#002339");
  rect(c, 0, 441, 1056, 153, 0, base);
  shortcuts.forEach(({ text, ink, tint, path, fill }, i) => {
    const x = homeTargets.shortcuts[i].x;
    const gradient = c.createLinearGradient(x, 462, x + 95, 573);
    gradient.addColorStop(0, tint + "5a");
    gradient.addColorStop(1, tint + "a0");
    rect(c, x, 462, 186, 110, 8, gradient);
    // Al girar la perilla 3 o 4 el acceso muestra el nivel, como la pantalla de la pedalera.
    const shown = ui.homeShown?.tile === i ? ui.homeShown.value : null;
    icon(x + 93, 502, ink, path, fill, i === 4 ? 3.3 : 4.5);
    if (ui.live && (i === 3 || i === 4)) {
      const bus = i === 3 ? 2 : 0;
      const name = i === 3 ? "XLR" : "PHONES";
      const muted = ui.mutes?.[bus];
      const level = ui.levels?.[bus] ?? "--";
      glow(name + " " + level, x + 93, 550, 28, "#e0fbff", 6, "center", 700, 174);
      if (muted) glow("MUTE", x + 150, 480, 16, "#ffdf77", 2);
      return;
    }
    glow(shown == null ? text : String(shown), x + 93, 550, shown == null ? 26 : 34, "#e0fbff", 6, "center", 700, 174);
  });
  // Estrías subpíxel y luz de ambiente reflejada en el cristal del LCD.
  for (let j = 0; j < 594; j += 3) rect(c, 0, j, 1056, 0.73, 0, "#0000000e");
  const reflection = c.createLinearGradient(0, 0, 260, 547);
  reflection.addColorStop(0, "#b4cfff25");
  reflection.addColorStop(0.45, "#f6c39916");
  reflection.addColorStop(0.67, "#fcdbc302");
  reflection.addColorStop(1, "#bccdee00");
  rect(c, 0, 0, 1056, 594, 0, reflection);
  c.restore();
}
