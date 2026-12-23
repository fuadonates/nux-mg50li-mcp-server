// Textura del LCD en coordenadas de 1056 × 594. La misma geometría da las zonas táctiles.
const cyan = "#6dffff",
  pale = "#c3faff",
  base = "#111724",
  pink = "#ff9cde";
const icons = [
  "M14 -16 A24 24 0 1 0 15 16 M12 -10 A17 17 0 1 0 12 10 M22 -26 V14 M16 14 H28 V21 H16 Z",
  "M-26 -22 H-7 V-4 H-26 Z M-26 6 H-7 V24 H-26 Z M6 6 H25 V24 H6 Z M3 -2 Q20 -2 20 -21 M11 -15 L20 -24 L29 -15",
  "M-23 -27 V8 M-23 18 V27 M0 -28 V-16 M0 -6 V27 M23 -27 V6 M23 16 V27 M-28 8 H-18 V18 H-28 Z M-5 -16 H5 V-6 H-5 Z M18 6 H28 V16 H18 Z",
  "M-22 -28 H22 L15 28 H-15 Z M-12 -18 H12 M-11 -8 H11 M-9 3 H9 M-7 14 H7",
  "M-28 -21 H28 V18 H-28 Z M-13 25 H13 M-5 -11 L10 -1 L-5 9 Z",
  "M-19 0 A19 19 0 1 1 19 0 A19 19 0 1 1 -19 0 M-32 0 H-26 M26 0 H32 M0 -32 V-26 M0 26 V32 M-22 -22 L-18 -18 M18 18 L22 22 M22 -22 L18 -18 M-18 18 L-22 22 M-3 -10 Q11 -11 9 2 L2 12 H-5",
  "M-23 0 A23 23 0 1 1 23 0 A23 23 0 1 1 -23 0 M-32 0 H-14 M32 0 H14 M0 32 V14 M0 -32 V-14 M-6 0 A6 6 0 1 0 6 0 A6 6 0 1 0 -6 0",
  "M-25 -27 H25 V29 H-25 Z M-13 -17 V10 M0 -17 V10 M13 -17 V10 M-17 -11 H-9 M-4 3 H4 M9 -5 H17 M-14 19 H-9 M6 18 H13",
  "M-19 -16 L16 15 L-1 30 V-30 L16 -15 L-19 16",
  "M-34 -19 H34 V19 H-34 Z",
  "M-28 0 A28 28 0 1 0 28 0 A28 28 0 1 0 -28 0 M-13 0 H-11 M-1 0 H1 M11 0 H13",
  "M-30 0 A30 30 0 1 0 30 0 A30 30 0 1 0 -30 0 M-19 0 L0 -17 L19 0 M-14 -3 V17 H-4 V5 H4 V17 H14 V-3",
];
export function drawSettings(c, w, panel, hit, head) {
  const { page, cursor } = panel,
    rows = panel.rows();
  const box = (...args) => w.rect(c, ...args),
    text = (s, x, y, size, color = pale, align = "center") => {
      c.save();
      c.shadowBlur = 5;
      c.shadowColor = color;
      w.label(c, s, x, y, size, color, 600, align);
      c.restore();
    };
  const glyph = (i, x, y, color, scale = 1) => {
    c.save();
    c.translate(x, y);
    c.scale(scale, scale);
    c.lineWidth = i === 10 ? 5 : 3.2;
    c.lineCap = c.lineJoin = "round";
    c.shadowColor = c.strokeStyle = color;
    c.shadowBlur = 5;
    c.stroke(new Path2D(icons[i]));
    if (i === 9) text("MIDI", 0, 2, 21, color);
    c.restore();
  };
  const bg = c.createLinearGradient(0, 0, 1056, 594);
  bg.addColorStop(0, "#2d2539");
  bg.addColorStop(0.55, "#0f111d");
  bg.addColorStop(1, "#0c262d");
  box(0, 0, 1056, 594, 0, bg);
  box(0, 0, 1056, 89, 0, "#566a9b48");
  const title = page === "console" ? "OUTPUT CONSOLE" : page === "image" ? "IMAGE" : panel.title();
  text((page === "grid" ? "⚙  " : "") + title, 527, 48, 42, cyan);
  if (page !== "grid") text("‹", 60, 42, 65);
  hit(0, 0, 895, 90, "Atrás", panel.back);
  if (page === "console" || page === "usb") {
    text(page === "console" ? "● ○" : "○ ●", 986, 46, 31, cyan);
    hit(895, 0, 161, 90, page === "usb" ? "Consola" : "Ajustes USB", () =>
      page === "usb" ? panel.back() : panel.show("usb", true),
    );
  }
  const touch = (i, x, y, width, height, adjust = false, n = 1) =>
    hit(x, y, width, height, rows[i].name + " · " + rows[i].value, () => panel.activate(i, n, !adjust));
  if (page === "grid") {
    const shades = [
      "#543037",
      "#452b23",
      "#383828",
      "#44451e",
      "#343835",
      "#13333d",
      "#10394b",
      "#194556",
      "#172b50",
      "#062c4c",
      "#09264a",
      "#082768",
    ];
    rows.forEach(({ name, value }, i) => {
      const x = 12 + 260 * (i % 4),
        y = 97 + 164 * Math.floor(i / 4),
        on = i === cursor,
        fg = on ? "#4a284b" : cyan;
      const grad = c.createLinearGradient(x, y, x + 245, y + 142);
      grad.addColorStop(0, on ? "#ffc1ef" : shades[i]);
      grad.addColorStop(1, on ? pink : shades[i] + "af");
      if (on) {
        c.shadowBlur = 12;
        c.shadowColor = pink;
      }
      box(x, y, 251, 152, 11, grad);
      c.shadowBlur = 0;
      glyph(i, x + 125, y + (value ? 42 : 58), fg, value ? 0.84 : 1);
      text(name, x + 125, y + (value ? 94 : 120), Math.min(28, 360 / name.length), fg);
      if (value)
        text(value, x + 125, y + 129, 21, on ? fg : value.startsWith("USB") ? "#7dffba" : "#b8c4d9");
      touch(i, x, y, 256, 160);
    });
  } else if (page === "brightness") {
    text(panel.lightMode, 922, 47, 26, cyan);
    rows.forEach((row, i) => {
      const y = 114 + i * 230,
        max = i === 0 ? 10 : 4;
      box(23, y, 1010, 207, 13, i === cursor ? "#164762" : "#203043");
      glyph(5, 77, y + 48, cyan, 0.75);
      text(row.name, 125, y + 51, 34, pale, "left");
      text(row.value + " / " + max, 907, y + 51, 36, cyan);
      for (const n of [-1, 1]) {
        const x = n === -1 ? 48 : 897;
        box(x, y + 92, 110, 92, 12, "#101c2d");
        text(n === -1 ? "−" : "+", x + 55, y + 136, 52, cyan);
        touch(i, x - 15, y + 74, 140, 130, true, n);
      }
      const step = 692 / max;
      for (let j = 0; j < max; j++)
        box(
          182 + j * step,
          y + 111,
          step - 8,
          54,
          6,
          row.fraction != null && j < Math.round(row.fraction * max) ? cyan : "#101c2d",
        );
      hit(175, y + 85, 703, 105, row.name, (x) => panel.fader(i, (x - 182) / 684), true);
    });
  } else if (page === "trim") {
    text(panel.trimMode, 922, 47, 26, cyan);
    text("SELECT AN INPUT TRIM FOR YOUR INSTRUMENT.", 528, 139, 32);
    rows.forEach((row, i) => {
      const x = 67 + 322 * (i % 3),
        y = 189 + 194 * Math.floor(i / 3),
        fg = row.active ? cyan : "#5889ad";
      box(x, y, 250, 144, 8, i === cursor ? "#abffff" : fg);
      box(x + 4, y + 5, 242, 134, 5, base);
      box(x, y, 250, 51, 6, fg);
      text("♬  INST." + (i + 1), x + 125, y + 27, 26, row.active ? base : pale);
      text(row.value, x + 125, y + 95, 36, cyan);
      touch(i, x, y, 250, 144);
      if (!row.adjust) return;
      for (const n of [-1, 1]) {
        const at = x + (n > 0 ? 202 : 0);
        text(n > 0 ? "+" : "−", at + 24, y + 96, 26, "#81adcb");
        touch(i, at, y + 52, 48, 89, true, n);
      }
    });
  } else if (page === "eq" || page === "console") {
    const consolePage = page === "console",
      pitch = 1020 / rows.length;
    rows.forEach((row, i) => {
      const x = 18 + pitch * (i + 0.5),
        rail = x + (consolePage ? 21 : 0),
        usb = consolePage && i >= 3;
      const top = row.usbLevel ? 261 : 201;
      const step = (471 - top) / 6;
      if (row.usbLevel) {
        box(x - 72, 101, 144, 52, 8, row.muted ? "#cc2d40" : "#344365");
        text(
          row.muted == null ? "MUTE --" : row.muted ? "MUTE ON" : "MUTE",
          x,
          127,
          24,
          row.muted ? "#fff" : pale,
        );
        if (row.run)
          hit(x - 76, 96, 152, 62, row.name + (row.muted ? " · Reactivar" : " · Silenciar"), () =>
            panel.activate(i),
          );
        text(row.value, x, 195, 32, cyan);
        if (row.adjust)
          for (const n of [-1, 1]) {
            const at = x + n * 67;
            box(at - 26, 170, 52, 50, 8, "#24546a");
            text(n > 0 ? "+" : "−", at, 195, 36);
            touch(i, at - 31, 164, 62, 60, true, n);
          }
      } else if (consolePage) {
        box(x - 53, 110, 106, 44, 7, row.muted ? "#e63e45" : "#344365");
        text("MUTE", x, 132, 23, row.muted ? "#fff" : pale);
        touch(i, x - pitch * 0.48, 97, pitch * 0.96, 66);
      } else text(row.value, x, 139, 26, i === cursor ? pink : cyan);
      for (let j = 0; j < 7; j++) {
        if (consolePage && j % 3 === 0)
          text(
            (usb ? ["+12dB", "0dB", "-∞"] : ["100", "50", "0"])[j / 3],
            rail - 34,
            top + j * step,
            22,
            pale,
            "right",
          );
        else box(rail - 36, top - 1 + j * step, 15, 2, 1, "#9acee4");
      }
      box(rail - 8, top - 31, 16, 532 - top, 8, "#425779");
      if (usb) box(rail + 15, 170, 14, 331, 7, "#425779");
      if (row.fraction != null) {
        const y = 471 - (471 - top) * row.fraction;
        box(rail - 29, y - 35, usb ? 79 : 58, 70, 7, consolePage ? cyan : "#ff674d");
        for (let k = -1; k < 2; k++) box(rail - 14, y + 12 * k, usb ? 47 : 28, 5, 2, base);
      }
      text(row.name, x, 545, consolePage ? 30 : 23, i === cursor ? cyan : pale);
      if (row.local) text("LOCAL", x, 578, 18);
      if (row.usbLevel) {
        text(panel.consoleMode, x, 578, 18);
        hit(
          x - pitch / 2,
          226,
          pitch,
          289,
          row.name + " · " + row.value,
          (_x, _y, n = 0) => panel.activate(i, n, false),
          row.adjust ? "level" : false,
        );
        return;
      }
      hit(
        x - pitch / 2,
        165,
        pitch,
        350,
        row.name + " · " + row.value,
        (_x, py) => panel.fader(i, (471 - py) / 270),
        true,
      );
    });
  } else if (page === "image") {
    drawImageDiagram(c, box, text);
    hit(0, 95, 1056, 499, "Ver las conexiones 3D", () => panel.activate(0));
  } else if (page === "ctrl") {
    head();
    box(25, 182, 242, 159, 10, "#536680");
    box(204, 188, 53, 145, 3, base);
    box(39, 196, 100, 57, 4, base);
    for (let i = 0; i < 5; i++) box(46 + 30 * i, 265, 16, 16, 8, pale);
    for (let i = 0; i < 4; i++) box(50 + i * 43, 300, 19, 19, 10, base);
    text("1 · EXP", 150, 389, 24);
    text("4 · CTRL", 150, 426, 24);
    const live = !!rows[3].pieces;
    rows.forEach((row, i) => {
      const y = [124, 233, 358, 475][i],
        x = 313;
      box(x, y, 66, 77, 6, i === cursor ? "#087b90" : "#274256");
      text(String(Math.min(i + 1, 4)), x + 33, y + 39, 38, cyan);
      if (i === 3 && panel.ctrlEditable) {
        ["TAP", "SCENE"].forEach((choice, j) => {
          const tx = x + 78 + j * 216,
            active = choice === row.value;
          box(tx, y, 201, 77, 7, active ? cyan : "#345366");
          text(choice, tx + 100, y + 40, 31, active ? base : pale);
          hit(tx, y, 201, 77, "CTRL · " + choice, () => panel.chooseCtrl(choice));
        });
        text("USB ↔", 923, 515, 27, cyan);
        return;
      }
      const pieces = row.pieces ?? (i < 2 ? row.value.split(" ") : [row.value]);
      if (!live && i < 2 && /^[A-Z]+$/.test(pieces[0]) && pieces[0] !== "VOLUME") pieces[0] += "1";
      if (!live && i < 2 && pieces.length === 2) pieces.splice(1, 0, "----");
      for (let j = 0; j < (i === 3 ? 1 : i === 2 ? 2 : 3); j++) {
        const tx = x + 78 + j * 216;
        box(tx, y, 201, 77, 7, j === 0 ? cyan : "#345366");
        const str = String(pieces[j] || "----").toUpperCase();
        text(str, tx + 100, y + 40, Math.min(32, 300 / str.length), j === 0 ? base : pale);
      }
      touch(i, x, y, i === 3 ? 285 : 719, 87);
    });
    text(live ? "EXT 1" : "RING", 435, 341, 22);
    text(live ? "EXT 2" : "TIP", 650, 341, 22);
    if (!live) {
      text("PRESS SAVE", 893, 515, 28);
      hit(807, 475, 244, 88, "Guardar en sesión", () => panel.show("save", true));
    } else if (!panel.ctrlEditable) text("USB · LECTURA", 845, 515, 25);
  } else {
    const start = 5 * Math.floor(cursor / 5),
      h = Math.min(117, 448 / Math.min(rows.length, 5));
    if (page === "test")
      ["#ee4848", "#66db70", "#499dff"].forEach((v, i) => box(30 + 332 * i, 93, 325, 25, 5, v));
    rows.slice(start, start + 5).forEach((r, k) => {
      const i = k + start,
        y = page === "test" ? 126 + k * h : 110 + k * h,
        focus = i === cursor;
      box(21, y, 1014, h - 9, 10, focus ? "#19617a" : "#263345");
      text(r.name, 52, y + h / 2 - 3, Math.min(33, 935 / r.name.length), focus ? cyan : pale, "left");
      text(r.value, 790, y + h / 2 - 3, Math.min(34, 450 / Math.max(1, r.value.length)), cyan);
      touch(i, 22, y, 1012, h - 9);
      if (r.adjust) {
        for (const n of [-1, 1]) {
          const x = n > 0 ? 983 : 599;
          text(n === 1 ? "+" : "−", x, y + h / 2 - 5, 45);
          touch(i, x - 54, y, 104, h - 9, true, n);
        }
        if (r.fraction != null) box(30, y + h - 16, 991 * r.fraction, 5, 2, cyan);
      }
    });
    if (rows.length > 5) {
      text(
        "‹   " + (Math.floor(cursor / 5) + 1) + " / " + Math.ceil(rows.length / 5) + "   ›",
        528,
        570,
        29,
      );
      hit(0, 540, 1056, 54, "Cambiar página", () => panel.move(start ? -start : 5));
    }
  }
  const gloss = c.createLinearGradient(0, 0, 520, 390);
  gloss.addColorStop(0, "#c0c7ff25");
  gloss.addColorStop(1, "#c0c7ff00");
  box(0, 0, 1056, 594, 0, gloss);
}
function drawImageDiagram(c, box, text) {
  const stroke = (d, fg = cyan, n = 6) => {
    c.lineWidth = n;
    c.lineJoin = c.lineCap = "round";
    c.shadowBlur = 6;
    c.shadowColor = c.strokeStyle = fg;
    c.stroke(new Path2D(d));
    c.shadowBlur = 0;
  };
  stroke(
    "M80 360 Q40 318 40 390 Q-5 469 55 508 Q150 528 132 450 Q100 430 148 357 L112 375 L139 160 L153 116 L129 110 L115 146 L91 367 Z",
    pale,
    4,
  );
  stroke("M73 462 L128 143 M84 463 L137 143 M48 451 H110 M57 424 H108", cyan, 3);
  box(184, 227, 383, 195, 12, "#365071");
  for (let i = 0; i < 12; i++) box(189 + i * 31, 236, 12, 178, 4, "#13254155");
  for (const [x, y, l] of [
    [262, 304, "INPUT"],
    [365, 304, "SEND 1"],
    [365, 382, "RETURN 1"],
    [456, 304, "SEND 2"],
    [531, 304, "L/MONO"],
  ]) {
    box(x - 20, y - 20, 40, 40, 20, pale);
    box(x - 14, y - 14, 28, 28, 14, base);
    text(l, x, y - 35, 15);
  }
  box(588, 214, 436, 294, 13, pale);
  box(591, 217, 430, 288, 10, base);
  for (const [x, y, width, h, label] of [
    [875, 101, 143, 97, "SPEAKER"],
    [680, 267, 250, 77, "AMP"],
    [729, 401, 151, 74, "LOAD BOX"],
  ]) {
    box(x, y, width, h, 5, pale);
    box(x + 4, y + 4, width - 8, h - 8, 4, base);
    text(label, x + width / 2, y + 26, label === "SPEAKER" ? 20 : 24);
    for (let j = 1; j < 7; j++) box(x + (j * width) / 7 - 4, y + h - 24, 9, 9, 5, pale);
  }
  stroke(
    "M74 510 V547 H262 V304 M365 304 H321 V182 H803 V267 M531 304 V125 H875 M803 344 V401 M803 475 V554 H365 V382",
  );
  text("INPUT", 863, 245, 23);
  text("SPEAKER OUT", 904, 372, 23);
  text("RETURN 1  ←  LINE OUT", 604, 531, 22);
}
