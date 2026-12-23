// Miniaturas de modelos con el aspecto del equipo real: color de la caja, cantidad de
// perillas, forma (compacto, ancho, redondo, pedal de expresión) y, en los amplificadores,
// cabezal o combo, tolex, panel y tela de la rejilla. Sin logotipos ni marcas: el nombre
// que se ve es el del modelo en la MG-50Li.
//
// Coordenadas en el mismo marco que usaba el dibujo genérico: el pedal ocupa x 33..194 con
// la franja del nombre en y 48..74; el amplificador ocupa 0..229 x 0..155 con el panel del
// nombre en y 0..43.

// Pedales: [caja, perillas, forma, tinta del nombre, franja opcional].
// Formas: "std" caja clásica, "plate" con placa de pedal grande, "small" compacto de
// 1 o 2 perillas, "wide" caja ancha, "round" carcasa redonda, "wah" pedal de expresión,
// "rack" unidad de estudio.
const PEDALS = {
  "Distortion+": ["#f2d531", 2, "small", "#1d1d1d"],
  "RC Boost": ["#c9ced3", 4, "std", "#1d2a36"],
  "AC Boost": ["#d0442f", 4, "std", "#fff3ea"],
  "Dist One": ["#f07a1f", 3, "plate", "#1b1b1b"],
  "Turbo OD": ["#f1a43a", 3, "plate", "#1b1b1b"],
  "OD/Dist": ["#e8662a", 4, "plate", "#1b1b1b"],
  "T Screamer": ["#2f9d55", 3, "std", "#f4fff4"],
  "Red Dirt": ["#b3262c", 3, "std", "#fff0ee"],
  Screamer: ["#6dc066", 3, "std", "#102914"],
  "Blues Drv": ["#2e6fc4", 3, "plate", "#f4f8ff"],
  Crunch: ["#6f8a9c", 3, "std", "#f3f8fb"],
  "Morning Drv": ["#e9e3d3", 3, "std", "#3b3427"],
  "Full-OD HP": ["#ece7dc", 4, "std", "#2a2620"],
  "Full-OD LP": ["#ece7dc", 4, "std", "#2a2620"],
  "Eat Dist": ["#1e1f22", 3, "small", "#f1f1f1"],
  "Muff Fuzz": ["#c4c8cc", 3, "wide", "#1d1d1d"],
  Katana: ["#b8bfc6", 1, "small", "#1f252b"],
  "Red Fuzz": ["#c9302c", 2, "round", "#fff4f0"],
  "ST Singer": ["#3a7dbf", 3, "std", "#f2f8ff"],
  "Touch Wah": ["#4f9bd6", 4, "plate", "#0d2134"],
  "Nob ODR": ["#3b8a4c", 3, "std", "#effbef"],
  "Crazy Pro OD": ["#7d55b0", 3, "std", "#f7f1ff"],
  "Horseman OD": ["#d2b25a", 3, "std", "#2c2412"],
  "British OD": ["#28477f", 3, "std", "#eef3ff"],
  "Riv Blueflog Stack": ["#3667ae", 3, "std", "#f0f5ff"],
  "Riv Blueflog Combo": ["#4a86c9", 3, "std", "#f0f5ff"],
  "80s' Dist": ["#e9d043", 3, "plate", "#1b1b1b"],
  "90s' Heavy Dist": ["#2a2b2f", 4, "plate", "#ff6a2a"],
  "Oct Bassline": ["#6e5f52", 3, "std", "#fbf4ec"],
  "Mono Octave": ["#5a6070", 3, "plate", "#f1f3f8"],
  // Wah
  Clyde: ["#1d1e21", 0, "wah", "#e9e9e9"],
  "Cry BB": ["#1a1a1c", 0, "wah", "#e9e9e9"],
  V847: ["#26272b", 0, "wah", "#e3e3e3"],
  "Horse Wah": ["#7a2d2a", 0, "wah", "#f4e9e6"],
  "Octave-Shift": ["#3b4a63", 0, "wah", "#eef2fa"],
  // Modulación
  "CE-1": ["#8d9aa6", 3, "wide", "#1d2530"],
  "CE-2": ["#7ec3e8", 2, "plate", "#0d2433"],
  "ST.Chorus": ["#55b6d9", 3, "std", "#082431"],
  Vibrator: ["#7c5cc4", 2, "std", "#f6f1ff"],
  Tremolo: ["#2fa37f", 3, "std", "#effff9"],
  Detune: ["#e2b8d9", 2, "plate", "#2a1426"],
  Flanger: ["#7d4fb0", 4, "plate", "#f5efff"],
  "Phaser 90": ["#ef7b23", 1, "small", "#1b1b1b"],
  "Phaser 100": ["#e05a3a", 2, "small", "#fff3ee"],
  "S.C.F": ["#c3c7cc", 2, "std", "#1d2a36"],
  "U-Vibe": ["#2f3a44", 4, "wide", "#e7eef4"],
  Rotary: ["#8b5a34", 3, "wide", "#fbf0e4"],
  Harmonist: ["#2e3c78", 4, "plate", "#eef1ff"],
  "SCH-1": ["#4bb3a6", 3, "std", "#052a26"],
  Pan: ["#5f7fd1", 2, "std", "#f1f5ff"],
  // Compresores
  "Rose Comp": ["#b9bec4", 2, "small", "#1d2a36"],
  "K Comp": ["#2a5fae", 4, "std", "#f1f6ff"],
  "Studio Comp": ["#2a2d33", 4, "rack", "#cfd6de"],
  // Delay. Digi Delay sigue la foto de la pantalla: caja blanca con placa de pedal.
  "Analog Delay": ["#3e7d44", 3, "std", "#f1fbf1"],
  "Digi Delay": ["#e8ecef", 3, "plate", "#1d2a36"],
  Modulation: ["#4b5f93", 4, "std", "#eef2ff"],
  "Tape Echo": ["#c8b38a", 3, "wide", "#2a2216"],
  Reverse: ["#6c4290", 3, "std", "#f6efff"],
  "Pan Delay": ["#2f7280", 3, "std", "#effbff"],
  "Phi Delay": ["#202b3b", 3, "std", "#e6eef8"],
  "Stereo Delay": ["#2b2f36", 4, "rack", "#cfd6de"],
  // Reverb, según las fotos de la pantalla: Spring dorado, Plate plateado, Shimmer oscuro
  // y Damp azul.
  Room: ["#3f4f70", 3, "std", "#eef3ff"],
  Hall: ["#5c4d8c", 4, "std", "#f3efff"],
  Plate: ["#d6dbde", 2, "std", "#1d2a36"],
  Spring: ["#d8c26a", 2, "std", "#2a2412"],
  Shimmer: ["#2b2f35", 3, "std", "#eef2f6"],
  Damp: ["#3c6fa9", 2, "std", "#f0f6ff"],
};

// Amplificadores: [forma, tolex, panel, rejilla, tinta del nombre, adorno].
// Formas: "head" cabezal, "combo". Rejillas: "silver" (tela plateada), "salt" (sal y
// pimienta), "oxblood", "wheat", "diamond" (rombos marrones), "black", "plate" (chapa
// de rombos), "grey". Adorno: "piping" (vivo blanco), "gold", "tweed".
const AMPS = {
  "Jazz Clean": ["combo", "#1f2124", "#c9ced3", "grey", "#1b1f24"],
  "Deluxe Rvb": ["combo", "#1b1b1d", "#1b1b1d", "silver", "#e8ecef"],
  Bassmate: ["combo", "#c9a865", "#2a1e12", "wheat", "#f1e5c8", "tweed"],
  Tweedy: ["combo", "#cfae6a", "#2a1e12", "oxblood", "#f1e5c8", "tweed"],
  "Twin Rvb": ["combo", "#1b1b1d", "#1b1b1d", "silver", "#e8ecef"],
  Hiwire: ["head", "#141416", "#181818", "black", "#f2f2f2", "piping"],
  "Cali Crunch": ["combo", "#151618", "#151618", "black", "#d8dde3"],
  "Class A15": ["combo", "#26211d", "#8f4f1f", "diamond", "#fff3e6", "piping"],
  "Class A30": ["combo", "#26211d", "#8f4f1f", "diamond", "#fff3e6", "piping"],
  "Plexi 100W": ["head", "#17171a", "#d9b65a", "salt", "#231a07", "piping"],
  "Plexi 45": ["head", "#17171a", "#d9b65a", "salt", "#231a07", "piping"],
  "Brit 800": ["head", "#151518", "#cfae57", "salt", "#231a07", "piping"],
  "1987 X 50W": ["head", "#17171a", "#d9b65a", "salt", "#231a07", "piping"],
  "SLO 100": ["head", "#121315", "#c9d0d6", "black", "#14181c"],
  "Fireman HBE": ["head", "#151517", "#cfae57", "black", "#231a07", "gold"],
  "Dual Rect": ["head", "#101113", "#1a1b1e", "plate", "#e2e6ea"],
  "Die VH4": ["head", "#121315", "#9aa2aa", "black", "#111418"],
  "Vib King": ["combo", "#e7dcc0", "#2a2420", "oxblood", "#f6efe0"],
  Budda: ["head", "#2a2c31", "#3c3f46", "grey", "#e9ecf0"],
  "Mr.Z38": ["combo", "#2f4a3a", "#c9ced3", "salt", "#1a2420"],
  Princetone: ["combo", "#1b1b1d", "#1b1b1d", "silver", "#e8ecef"],
  "Brit Blues": ["combo", "#17171a", "#d9b65a", "salt", "#231a07", "piping"],
  "Match D30": ["combo", "#161618", "#1b1b1d", "silver", "#e8ecef", "piping"],
  "Brit 2000": ["head", "#151518", "#cfae57", "black", "#231a07", "piping"],
  "Uber Higain": ["head", "#151517", "#b9bec4", "black", "#15191d"],
  Vivo: ["combo", "#e9ecef", "#2a2d33", "grey", "#e9ecef"],
  Lionstar: ["head", "#3a2a1e", "#d3a14a", "wheat", "#2a1c0b"],
  Stageman: ["combo", "#202226", "#3b6fb2", "black", "#eef3ff"],
};

function knob(c, rect, x, y, r, cap, mark) {
  rect(c, x - r, y - r, 2 * r, 2 * r, r, "#0c0f14");
  rect(c, x - r + 2, y - r + 2, 2 * r - 4, 2 * r - 4, r - 2, cap);
  rect(c, x - 1.6, y - r + 3, 3.2, r * 0.75, 1.6, mark);
}

function grille(c, kind, x, y, w, h) {
  const fills = {
    silver: "#b9bfc6",
    salt: "#57534d",
    oxblood: "#6a2a23",
    wheat: "#a68e62",
    diamond: "#5b3b26",
    black: "#1c1d20",
    plate: "#9ea4aa",
    grey: "#5e646b",
  };
  c.save();
  c.fillStyle = fills[kind] || fills.grey;
  c.fillRect(x, y, w, h);
  c.beginPath();
  c.rect(x, y, w, h);
  c.clip();
  c.lineWidth = 1.2;
  if (kind === "diamond" || kind === "plate") {
    c.strokeStyle = kind === "plate" ? "#e4e8ec" : "#b98a5c";
    for (let i = -h; i < w + h; i += 14)
      for (const d of [-1, 1]) {
        c.beginPath();
        c.moveTo(x + i, y);
        c.lineTo(x + i + d * h, y + h);
        c.stroke();
      }
  } else {
    // Trama fina de la tela: horizontales y verticales tenues.
    c.strokeStyle = kind === "silver" ? "#dde2e7" : kind === "black" ? "#2c2e33" : "#ffffff22";
    for (let i = 0; i < w; i += 4) {
      c.beginPath();
      c.moveTo(x + i, y);
      c.lineTo(x + i, y + h);
      c.stroke();
    }
    c.strokeStyle = "#0003";
    for (let j = 0; j < h; j += 5) {
      c.beginPath();
      c.moveTo(x, y + j);
      c.lineTo(x + w, y + j);
      c.stroke();
    }
  }
  c.restore();
}

// Gabinetes de los IR: parlantes según el nombre (412 es 4x12, 112 es 1x12...), tolex y tela
// aproximados al equipo de cada modelo. Sin marcas: solo el nombre que muestra la pedalera.
// [disposición, tolex, tela, adorno]
const CABS = {
  "M1960+V30": ["4x12", "#151517", "salt", "piping"],
  FBluesDeville112: ["1x12", "#cfae6a", "wheat", "tweed"],
  "M425+G12C": ["4x12", "#151517", "salt", "piping"],
  "M1960+G12M": ["4x12", "#151517", "salt", "piping"],
  "M1974+G12M": ["1x12", "#151517", "salt", "piping"],
  "Budda112+AlnicoBlue": ["1x12", "#2a2c31", "grey"],
  "MBMK2+EV12": ["1x12", "#151618", "black"],
  "AC15+AlnicoSilver": ["1x12", "#26211d", "diamond", "piping"],
  "AC30+AlnicoBlue": ["2x12", "#26211d", "diamond", "piping"],
  "F112+V-Type": ["1x12", "#1b1b1d", "silver"],
  "Die412+V30": ["4x12", "#121315", "black"],
  "MBOS412+V30": ["4x12", "#151618", "black"],
  "Fire412+M75": ["4x12", "#151517", "black", "gold"],
  "Hiwa412+Fane": ["4x12", "#141416", "wheat"],
  JC120: ["2x12", "#141416", "black", "silver"],
  "MBLStar+AlnicoRub": ["1x12", "#3a2a1e", "wheat"],
  "Match412+G12H30": ["4x12", "#161618", "silver", "piping"],
  "Dr. Z212+G12M": ["2x12", "#1b1b1d", "salt"],
  "M1960+G1250": ["4x12", "#151517", "salt", "piping"],
  "MSilverJubilee+G12T": ["4x12", "#c9ced3", "salt", "piping"],
  "FPrince112+Ten30": ["1x12", "#1b1b1d", "silver"],
  "SLO412+G12M": ["4x12", "#121315", "black"],
  "FSuperRvb410+CTS": ["4x10", "#1b1b1d", "silver"],
  "FDeluxe112+AlnicoBlue": ["1x12", "#1b1b1d", "silver"],
  "FTwinRvb+JenC12K": ["2x12", "#1b1b1d", "silver"],
  "BOG412+V-Type": ["4x12", "#151517", "salt"],
  "F112+EMIGA-SC64": ["1x12", "#1b1b1d", "silver"],
  "AVE Friedboy V30": ["4x12", "#151517", "black"],
  "AVE Jeezus Pierce": ["2x12", "#1e1f23", "grey"],
  "AVE Fuzz Chain": ["2x12", "#2a2c31", "oxblood"],
  "AVE OD Chain": ["2x12", "#2a2c31", "wheat"],
  "AGL DB810": ["8x10", "#141416", "grey"],
  "AMP SV810": ["8x10", "#141416", "black", "silver"],
  "MKB 410": ["4x10", "#141416", "black"],
  "TRC 410": ["4x10", "#141416", "grey"],
  "AMP SV410": ["4x10", "#141416", "black", "silver"],
  "Bassguy 410": ["4x10", "#1b1b1d", "silver"],
  "Eden 410": ["4x10", "#141416", "black"],
  "AMP SV212": ["2x12", "#141416", "black", "silver"],
  "G HBird": ["acoustic", "#b8662a"],
  "G J-15": ["acoustic", "#d8b07a"],
  "M D45": ["acoustic", "#c3925a"],
};

// Centros y radio de los parlantes de cada disposición, dentro del frente (x, y, ancho, alto).
function speakers(layout, x, y, w, h) {
  const grid = { "1x12": [1, 1], "2x12": [2, 1], "4x12": [2, 2], "4x10": [2, 2], "8x10": [2, 4] }[layout];
  const [cols, rows] = grid;
  const r = Math.min(w / cols, h / rows) * 0.42;
  const out = [];
  for (let j = 0; j < rows; j++)
    for (let i = 0; i < cols; i++) out.push([x + (w * (i + 0.5)) / cols, y + (h * (j + 0.5)) / rows, r]);
  return out;
}

function drawCab(c, rect, [layout, tolex, cloth, trim]) {
  const ink = "#f2f2f2";
  if (layout === "acoustic") {
    // Guitarra acústica: cuerpo de madera con boca, mástil y clavijero.
    rect(c, 104, -16, 20, 70, 4, "#3a2616");
    rect(c, 98, -22, 32, 18, 6, "#2a1a0e");
    c.save();
    for (const [color, grow] of [["#120c08", 3], [tolex, 0]]) {
      c.fillStyle = color;
      c.beginPath();
      c.ellipse(114, 64, 54 + grow, 48 + grow, 0, 0, Math.PI * 2);
      c.ellipse(114, 128, 78 + grow, 50 + grow, 0, 0, Math.PI * 2);
      c.fill();
    }
    c.fillStyle = "#1a120b";
    c.beginPath();
    c.arc(114, 96, 18, 0, Math.PI * 2);
    c.fill();
    c.restore();
    rect(c, 92, 150, 44, 8, 3, "#2a1a0e");
    rect(c, 36, 48, 155, 26, 4, "#0e1014cc");
    return { ink, band: 155 };
  }
  const tall = layout === "8x10",
    left = tall ? 44 : layout === "1x12" ? 30 : 8,
    width = tall ? 140 : layout === "1x12" ? 168 : 212,
    // Un 2x12 es más ancho que alto.
    top = tall ? -16 : layout === "2x12" ? 14 : -8,
    height = tall ? 190 : layout === "2x12" ? 150 : 176;
  rect(c, left - 3, top - 3, width + 6, height + 6, 10, "#0b0c0e");
  rect(c, left, top, width, height, 9, tolex);
  if (trim === "tweed") {
    c.save();
    c.strokeStyle = "#8a6d3a55";
    c.lineWidth = 2;
    c.beginPath();
    c.rect(left, top, width, height);
    c.clip();
    for (let i = -height; i < width + height; i += 6) {
      c.beginPath();
      c.moveTo(left + i, top);
      c.lineTo(left + i + height, top + height);
      c.stroke();
    }
    c.restore();
  }
  const gx = left + 8,
    gy = top + 8,
    gw = width - 16,
    gh = height - 16;
  grille(c, cloth, gx, gy, gw, gh);
  // Los parlantes se adivinan detrás de la tela.
  c.save();
  c.beginPath();
  c.rect(gx, gy, gw, gh);
  c.clip();
  for (const [sx, sy, r] of speakers(layout, gx, gy, gw, gh)) {
    c.fillStyle = "#00000030";
    c.beginPath();
    c.arc(sx, sy, r, 0, Math.PI * 2);
    c.fill();
    c.strokeStyle = "#00000055";
    c.lineWidth = 2;
    c.stroke();
    c.fillStyle = "#00000040";
    c.beginPath();
    c.arc(sx, sy, r * 0.32, 0, Math.PI * 2);
    c.fill();
  }
  c.restore();
  if (trim === "piping" || trim === "gold" || trim === "silver") {
    c.save();
    c.strokeStyle = trim === "gold" ? "#e5c56d" : trim === "silver" ? "#c9cfd4" : "#f2f2f2";
    c.lineWidth = trim === "silver" ? 4 : 1.8;
    c.strokeRect(gx, gy, gw, gh);
    c.restore();
  }
  // Placa del nombre sobre la tela.
  const band = Math.min(width - 12, 196);
  rect(c, 114 - band / 2, 48, band, 26, 4, "#0e1014dd");
  return { ink, band };
}

// Luminancia aproximada de un color #rrggbb, para elegir el tono de la franja del nombre.
const light = (hex) => {
  const n = parseInt(hex.slice(1, 7), 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
};

// Devuelve { ink, band }: el color del nombre y el ancho de su franja, o null si el
// modelo no tiene aspecto propio.
export function drawLook(c, w, model, amp) {
  const { rect } = w;
  if (amp) {
    const look = AMPS[model];
    if (!look) return null;
    const [form, tolex, panel, cloth, ink, trim] = look;
    // Manija y cuerpo con tolex.
    rect(c, 62, -12, 104, 8, 3, "#2b2d31");
    rect(c, 0, 0, 229, 155, 9, "#0d0f12");
    rect(c, 2, 2, 225, 151, 8, tolex);
    if (trim === "tweed") {
      c.save();
      c.strokeStyle = "#8a6d3a55";
      c.lineWidth = 2;
      c.beginPath();
      c.rect(2, 2, 225, 151);
      c.clip();
      for (let i = -160; i < 240; i += 6) {
        c.beginPath();
        c.moveTo(i, 2);
        c.lineTo(i + 150, 153);
        c.stroke();
      }
      c.restore();
    }
    // Panel de controles arriba, con perillas pequeñas.
    rect(c, 8, 6, 213, 34, 4, panel);
    if (trim === "gold" || trim === "piping") rect(c, 8, 39, 213, 1.6, 0, trim === "gold" ? "#e5c56d" : "#f2f2f2");
    // Perillas en los extremos del panel: el centro queda para el nombre del modelo.
    for (const x of [17, 30, 199, 212]) knob(c, rect, x, 23, 4.6, "#e7e9ec", "#111");
    if (form === "head") {
      // Cabezal: frente de rejilla bajo y un vivo; debajo, el gabinete con su tela.
      grille(c, cloth, 10, 46, 209, 30);
      if (trim === "piping") rect(c, 6, 80, 217, 1.6, 0, "#f2f2f2");
      rect(c, 4, 86, 221, 67, 5, "#0d0f12");
      rect(c, 6, 88, 217, 63, 4, tolex);
      grille(c, cloth === "plate" ? "black" : cloth === "black" ? "grey" : cloth, 12, 93, 205, 53);
    } else {
      grille(c, cloth, 10, 46, 209, 101);
      if (trim === "piping") {
        c.save();
        c.strokeStyle = "#f2f2f2";
        c.lineWidth = 1.6;
        c.strokeRect(10, 46, 209, 101);
        c.restore();
      }
    }
    return { ink, band: 213 };
  }
  if (CABS[model]) return drawCab(c, rect, CABS[model]);
  const look = PEDALS[model];
  if (!look) return null;
  const [body, knobs, form, ink] = look;
  // Franja que oscurece para tinta clara y aclara para tinta oscura: el nombre siempre contrasta.
  const shade = light(ink) < 0.5 ? "#ffffff66" : "#00000055";
  if (form === "wah") {
    // Pedal de expresión: base y plataforma inclinada con goma.
    rect(c, 46, -14, 136, 192, 18, "#0b0c0e");
    rect(c, 49, -11, 130, 186, 16, body);
    rect(c, 58, 2, 112, 148, 10, "#121315");
    for (let j = 0; j < 12; j++) rect(c, 66, 10 + j * 11.5, 96, 5, 2, "#2a2c30");
    rect(c, 49, 48, 130, 26, 4, body);
    rect(c, 70, 158, 88, 10, 4, "#c9cfd4");
    return { ink, band: 130 };
  }
  if (form === "round") {
    // Carcasa redonda con dos perillas arriba y el pulsador al centro.
    c.save();
    c.fillStyle = "#0c0e12";
    c.beginPath();
    c.arc(114, 82, 94, 0, Math.PI * 2);
    c.fill();
    c.fillStyle = body;
    c.beginPath();
    c.arc(114, 82, 90, 0, Math.PI * 2);
    c.fill();
    c.restore();
    rect(c, 36, 48, 155, 26, 4, shade);
    knob(c, rect, 84, 20, 13, "#16181c", "#f2f2f2");
    knob(c, rect, 144, 20, 13, "#16181c", "#f2f2f2");
    rect(c, 100, 106, 28, 28, 14, "#c9d2d8");
    return { ink, band: 150 };
  }
  if (form === "rack") {
    rect(c, 12, 18, 204, 118, 6, "#0b0c0e");
    rect(c, 14, 20, 200, 114, 5, body);
    for (const y of [28, 118]) for (const x of [22, 200]) rect(c, x, y, 7, 7, 3.5, "#8b939b");
    rect(c, 36, 48, 155, 26, 3, "#14161a");
    for (let i = 0; i < knobs; i++) knob(c, rect, 58 + i * 38, 98, 11, "#d8dde2", "#111");
    return { ink, band: 150 };
  }
  const wide = form === "wide",
    small = form === "small",
    left = wide ? 16 : small ? 52 : 36,
    width = wide ? 196 : small ? 124 : 155,
    top = small ? -2 : -12,
    height = small ? 172 : 184;
  rect(c, left - 3, top - 3, width + 6, height + 6, 16, "#0d0f12");
  rect(c, left, top, width, height, 14, body);
  // Brillo suave arriba para que no se vea plano.
  rect(c, left + 4, top + 3, width - 8, 10, 6, "#ffffff22");
  rect(c, left, 48, width, 26, 0, shade);
  // Perillas repartidas arriba.
  const n = Math.max(1, knobs),
    span = width - 34,
    r = n >= 4 ? 11 : 13;
  for (let j = 0; j < n; j++) {
    const x = n === 1 ? left + width / 2 : left + 17 + (span * j) / (n - 1);
    knob(c, rect, x, 20, r, "#15181d", "#f4f4f4");
  }
  // LED arriba a la derecha.
  rect(c, left + width - 18, 34, 7, 7, 3.5, "#ff3b30");
  if (form === "plate") {
    // Placa de pedal grande con ranuras.
    rect(c, left + 8, 84, width - 16, 80, 8, "#2a2c31");
    for (let j = 0; j < 6; j++) rect(c, left + 18, 96 + j * 11, width - 36, 4, 2, "#3b3e45");
  } else {
    rect(c, left + width / 2 - 15, 108, 30, 30, 15, "#0d0f12");
    rect(c, left + width / 2 - 12, 111, 24, 24, 12, "#c9d2d8");
  }
  return { ink, band: width };
}
