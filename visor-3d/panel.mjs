import * as T from "three";
import { emblem } from "./workshop.mjs";

export const switches = [
  [33, 182, "A"],
  [105, 182, "B"],
  [177, 182, "C"],
  [249, 182, "CTRL"],
  [177, 114, "▼"],
  [249, 114, "▲"],
];
export const dials = [35, 57, 79, 101, 123, 177, 249];
export const keys = [163, 191, 235, 263];

export function chassis(w, board) {
  const {
    round,
    cyl,
    paints: { shell, base, edge, rubber, black },
    decal,
    basic,
    painted,
    rect,
  } = w;
  round(387, 35, 198, 4, base, 0, 14.5, 0, board);
  round(390, 1.8, 199, 0.7, black, 0, 14.7, 0, board);
  round(391, 2.2, 200, 1, edge, 0, 16, 0, board);
  round(392, 26.2, 202, 2.35, shell, 0, 29.4, 0, board);
  // Frente negro embutido y borde superior de chapa plegada.
  round(388, 38.4, 3.2, 1.15, black, 0, 18.15, 100.1, board);
  round(390, 1.25, 2.3, 0.58, edge, 0, 38.15, 100.23, board);
  for (const x of [-171, 171])
    for (const z of [-79, 79]) {
      cyl(12, 5, rubber, x, -5, z, board, 36, 11);
      cyl(12.6, 1, black, x, -2.8, z, board);
    }
  for (const side of [-1, 1]) {
    round(3.1, 42, 201.5, 1.52, edge, side * 195, 21.4, 0, board);
  }
  // Sombra de estudio horneada, con núcleo corto junto a las patas y penumbra más ancha.
  const shade = painted(1024, 600),
    c = shade.ctx;
  for (const [blur, opacity, off] of [
    [38, 0.25, 9],
    [17, 0.26, 5],
    [6, 0.32, 0],
  ]) {
    c.filter = "blur(" + blur + "px)";
    rect(c, 132 + off, 111 - off, 760, 380, 19, "rgba(6,9,14," + opacity + ")");
  }
  decal(
    512,
    300,
    0,
    -7.52,
    0,
    basic(0xffffff, { map: shade.map, transparent: true, depthWrite: false }),
    board,
  );
  const plate = painted(2358, 1212);
  decal(
    393,
    202,
    0,
    42.58,
    0,
    basic(0xffffff, { map: plate.map, transparent: true, depthWrite: false }),
    board,
  );
  const film = round(
    214,
    0.39,
    198,
    0.18,
    w.mat(0xf9e7cb, 0.23, 0.19, { transparent: true, opacity: 0.065, depthWrite: false }),
    -87,
    42.87,
    0,
    board,
  );
  const lip = round(
    211,
    0.46,
    0.8,
    0.21,
    w.mat(0xc8c5bb, 0.34, 0.26, { transparent: true, opacity: 0.52 }),
    -87,
    42.84,
    99,
    board,
  );
  return (dark, on) => {
    film.visible = lip.visible = !dark;
    printPanel(w, plate, dark, on);
  };
}

function printPanel(w, plate, dark, on) {
  const { line, label, rect } = w,
    c = plate.ctx,
    ink = dark ? "#f7f7f5" : "#242325",
    inverse = dark ? "#25282d" : "#fff";
  c.setTransform(c.canvas.width / 393, 0, 0, c.canvas.height / 202, 0, 0);
  c.clearRect(0, 0, 393, 202);
  function shadow(x, z, w, h, r, blur, opacity) {
    c.save();
    c.filter = "blur(" + blur * 6 + "px)";
    rect(c, x - w / 2, z - h / 2, w, h, r, "rgba(3,4,7," + opacity + ")");
    c.restore();
  }
  // Oclusión que permanece debajo de los mandos incluso con luz rasante.
  shadow(352, 105, 71, 176, 4, 3.4, 0.55);
  shadow(352, 105, 67, 176, 4, 1.9, 0.4);
  shadow(79, 133, 99, 3.5, 1.7, 1.95, 0.32);
  shadow(79, 53, 114, 65, 3, 1.25, 0.4);
  for (const [x, z] of switches) {
    shadow(x, z + 1, 21, 21, 10.5, 2.1, 0.31);
    shadow(x, z, 19.6, 19.6, 9.8, 0.68, 0.6);
  }
  for (const [i, x] of dials.entries()) {
    const r = i > 4 ? 10 : 7,
      z = i > 4 ? 46 : 106;
    shadow(x, z + 1, 2 * r, 2 * r, r, 2.5, 0.36);
    shadow(x, z, 2 * r - 2, 2 * r - 2, r - 1, 0.9, 0.41);
  }
  for (const x of keys) shadow(x, 69.4, 17, 4.8, 1, 0.8, 0.5);
  if (dark) {
    for (let j = 0; j < 1187; j++) {
      c.fillStyle = j % 3 ? "#00000014" : "#ffffff13";
      c.fillRect(3, j * 0.167 + 2, 387, 0.11);
    }
  }
  line(
    c,
    [
      [2, 131],
      [391, 131],
    ],
    dark ? "#11161d8a" : "#56555838",
    0.48,
  );
  line(
    c,
    [
      [2, 131.45],
      [391, 131.45],
    ],
    "#ffffff50",
    0.32,
  );
  c.save();
  c.translate(0, -3.5);
  emblem(c, 159, 20.5, 57, ink);
  c.save();
  c.translate(218, 0);
  c.scale(1.36, 1);
  label(c, "MG-50Li", 0, 23, 7.1, ink, 900, "left");
  label(c, "MODELER & PROFILER", 0, 28, 3.4, ink, 500, "left");
  c.restore();
  c.restore();
  label(c, "MASTER", 249, 59.8, 3.6, ink, 900);
  for (let i = -1; i <= 1; i++) {
    line(
      c,
      [
        [172 + i * 1.5, 59.6 + i * 1.37],
        [182 + i * 1.5, 59.6 + i * 1.37],
      ],
      ink,
      0.45,
    );
    rect(c, 176 + i * 3, 58.95 + i * 1.37, 2, 1.25, 0.3, ink);
  }
  label(c, "SEL", 35, 116.5, 3.9, ink, 900);
  for (const [i, x] of dials.slice(1, 5).entries()) {
    c.save();
    c.translate(x, 106);
    c.fillStyle = ink;
    c.fill(new Path2D("M-11 1 Q-10 10 -1 11.5 H-11 Z"));
    label(c, i + 1, -9, 9.7, 3.2, inverse, 800);
    c.restore();
  }
  const icons = [
    "M0 -2.3 H-2.5 V2.5 H2.5 V0 M-1 1 L2.7 -2.7",
    "M-2.8 0 L-.6 -1.8 V-.8 Q2 -.7 2.6 1.8 Q1 .4 -.6 .65 V1.8 Z",
    "M-2.5 2.5 V-2.5 H1.3 L2.5 -1.3 V2.5 Z M-1 2.5 V.5 H1 V2.5",
    "M0 -3 V-1.7 M0 1.7 V3 M-3 0 H-1.7 M1.7 0 H3 M-2.1 -2.1 L-1.2 -1.2 M1.2 1.2 L2.1 2.1 M-2.1 2.1 L-1.2 1.2 M1.2 -1.2 L2.1 -2.1 M1.9 0 A1.9 1.9 0 1 0 -1.9 0 A1.9 1.9 0 1 0 1.9 0",
  ];
  for (const [i, x] of keys.entries()) {
    c.save();
    c.translate(x, 77);
    c.strokeStyle = c.fillStyle = ink;
    c.lineWidth = i === 3 ? 0.95 : 0.66;
    const path = new Path2D(icons[i]);
    c.stroke(path);
    if (i === 1) c.fill(path);
    c.restore();
  }
  label(c, "STOMP", 209, 111, 3.6, ink, 900);
  line(
    c,
    [
      [192, 114],
      [226, 114],
    ],
    ink,
    0.53,
  );
  label(c, "HOLD FOR LOOPER", 209, 117, 2.95, ink);
  label(c, "CTRL", 225, 166.5, 5.6, ink, 900);
  line(
    c,
    [
      [203, 183],
      [237, 183],
    ],
    ink,
    0.52,
  );
  label(c, "HOLD FOR TUNER", 220, 186.3, 2.95, ink);
  for (const [i, [x, z, s]] of switches.entries()) {
    if (i === 3) continue;
    c.save();
    c.translate(x, z);
    c.fillStyle = ink;
    c.fill(new Path2D("M-18.5 -18.5 H0 V-17 A17 17 0 0 0 -17 0 H-18.5 Z"));
    label(c, s, -15.5, -15.4, 4.85, inverse, 900);
    c.restore();
  }
  line(
    c,
    [
      [291, 31],
      [293, 28.5],
      [295, 31],
    ],
    ink,
    0.62,
  );
  line(
    c,
    [
      [291, 33.4],
      [293, 31],
      [295, 33.4],
    ],
    ink,
    0.62,
  );
  line(
    c,
    [
      [297, 29],
      [299, 31.5],
      [301, 29],
    ],
    ink,
    0.62,
  );
  const led = c.createLinearGradient(0, 35, 0, 72);
  led.addColorStop(0, "#00f77d");
  led.addColorStop(0.7, "#05faad");
  led.addColorStop(1, "#1bffbe");
  for (const x of [293, 299]) {
    rect(c, x - 1.42, 34.9, 2.84, 37, 1.42, "#28292c");
    rect(c, x - 1.22, 35, 2.44, 36.7, 1.22, "#68676a");
    if (on) {
      c.save();
      c.shadowBlur = 13;
      c.shadowColor = "#07ff87";
      const height = x === 293 ? 35.6 : 16.2;
      rect(c, x - 1.35, 71.7 - height, 2.7, height, 1.35, led);
      c.restore();
    }
    rect(c, x - 0.93, 35.7, 0.41, 35, 0.2, "#ffffff42");
  }
  c.save();
  c.translate(377, 9);
  c.fillStyle = ink;
  c.fill(new Path2D("M-.53 -6 H.6 V1 L2 0 Q1.2 1 2 2 Q3 5 0 5 Q-3 5 -2 2 Q-1 1 -2 0 L-.53 1 Z"));
  c.restore();
  if (!dark) {
    // Lámina translúcida con leyendas de fábrica, como en la unidad de referencia.
    c.save();
    c.strokeStyle = "#584f3b35";
    c.lineWidth = 0.32;
    c.beginPath();
    c.roundRect(2.6, 1.7, 214, 198.1, 4);
    c.stroke();
    rect(c, 217, 3.2, 5.4, 7.6, 0.55, "#12512d");
    const notes = [
      [35, 90, "Press this knob to", "turn on/off STOMP mode."],
      [79, 90, "Press this knob to profile your", "amp with the IMAGE app."],
      [123, 90, "Press this knob to set up", "the input trim."],
      [57, 123, "Press this knob to set up", "CTRL/EXP for this preset."],
      [101, 123, "Press this knob to set up", "IN-OUT & level."],
      [177, 62.8, "Press this knob to edit the effect chain", "and toggle the effect block on or off."],
      [177, 84, "Press this button to edit the effect.", "Hold to select the effect module."],
    ];
    for (const [x, y, a, b] of notes) {
      label(c, a, x, y, 2.26, "#4b443b75", 500);
      label(c, b, x, y + 2.65, 2.26, "#4b443b75", 500);
    }
    c.restore();
  }
  plate.map.needsUpdate = true;
}

// Los aros son difusores curvos sobre la chapa. Solo cambia su emisión al cambiar de preset.
// Degradado radial blanco compartido por los resplandores de las luces.
let sharedGlow = null;
function glowMap() {
  if (sharedGlow) return sharedGlow;
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d"),
    r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, "#ffffffff");
  r.addColorStop(0.35, "#ffffff66");
  r.addColorStop(1, "#ffffff00");
  g.fillStyle = r;
  g.fillRect(0, 0, 64, 64);
  sharedGlow = new T.CanvasTexture(c);
  return sharedGlow;
}
export function disposeGlow() {
  sharedGlow?.dispose();
  sharedGlow = null;
}
export function hardware(w, parent) {
  const {
    mat,
    paints: { steel, chrome, black, ink, brushed, button },
    group,
    cyl,
    tor,
    lathe,
    round,
    mesh,
    box,
    painted,
    packMoving,
  } = w;
  const rail = new T.CurvePath();
  const pt = (x, y) => new T.Vector3(x, y, 132);
  rail.add(new T.LineCurve3(pt(30, 43), pt(30, 50)));
  rail.add(new T.QuadraticBezierCurve3(pt(30, 50), pt(30, 55), pt(35, 55)));
  rail.add(new T.LineCurve3(pt(35, 55), pt(123, 55)));
  rail.add(new T.QuadraticBezierCurve3(pt(123, 55), pt(128, 55), pt(128, 50)));
  rail.add(new T.LineCurve3(pt(128, 50), pt(128, 43)));
  mesh(new T.TubeGeometry(rail, 96, 2.22, 24), chrome, 0, 0, 0, parent);
  for (const x of [30, 128]) cyl(2.85, 0.95, steel, x, 43.28, 132, parent);
  const buttons = keys.map((x) => {
    round(17.5, 1.3, 5.2, 0.65, ink, x, 42.7, 69, parent);
    return round(16.4, 2.8, 4.5, 0.7, button, x, 44, 69, parent);
  });
  const lenses = switches.map(([x, z], i) => {
    const points = Array.from({ length: 33 }, (_, j) => {
      const angle = Math.PI * (1.015 + (0.47 * j) / 32);
      return new T.Vector3(x + 16.68 * Math.cos(angle), 42.74, z + 16.68 * Math.sin(angle));
    });
    const curve = new T.CatmullRomCurve3(points);
    const lens = mat(0x696b6f, 0.12, 0.24);
    mesh(new T.TubeGeometry(curve, 32, 1.59, 14), lens, 0, 0, 0, parent);
    for (const p of [points[0], points.at(-1)])
      mesh(new T.SphereGeometry(1.59, 12, 8), lens, p.x, p.y, p.z, parent);
    const light = mat(0xffffff, 0, 0.6, {
      transparent: true,
      opacity: 0.14,
      depthWrite: false,
      blending: T.AdditiveBlending,
    });
    mesh(new T.TubeGeometry(curve, 30, 2.29, 10), light, 0, 0, 0, parent);
    const halo = mat(0x1058ff, 0, 1, {
      emissive: 0x1058ff,
      transparent: true,
      opacity: 0.15,
      depthWrite: false,
      blending: T.AdditiveBlending,
    });
    mesh(new T.TubeGeometry(curve, 32, 4.8, 12), halo, 0, 0, 0, parent);
    // Resplandor sobre el chasis: luz que se derrama alrededor del aro encendido.
    const spill = new T.MeshBasicMaterial({
      map: glowMap(),
      transparent: true,
      opacity: 0,
      depthWrite: false,
      blending: T.AdditiveBlending,
      toneMapped: false,
    });
    const arc = points[16];
    const glow = mesh(new T.PlaneGeometry(30, 30), spill, arc.x, 42.8, arc.z, parent);
    glow.rotation.x = -Math.PI / 2;
    return (slot, brightness) => {
      const on = brightness > 0 && slot >= 0 && i === slot,
        color = i > 3 ? 0x78ef35 : i === 3 ? 0xac60ff : 0x1682ff;
      lens.color.set(on ? color : 0x68686a);
      lens.emissive.set(on ? color : 0);
      lens.emissiveIntensity = 0.13 * brightness;
      if (on) lens.color.multiplyScalar(0.25 * brightness);
      halo.visible = light.visible = on;
      halo.opacity = 0.039 * brightness;
      light.color.set(color);
      spill.color.set(color);
      spill.opacity = on ? Math.min(0.55, 0.11 * brightness) : 0;
      glow.visible = on;
    };
  });
  const switches3d = switches.map(([x, z]) => {
    cyl(9.65, 0.8, black, x, 42.96, z, parent);
    lathe(
      [
        [9.6, 0],
        [9.6, 0.55],
        [9.35, 0.93],
        [8.2, 1.32],
        [7.75, 1.33],
        [7.6, 1.1],
        [0, 1.1],
      ],
      steel,
      x,
      43.1,
      z,
      parent,
    );
    cyl(7.85, 2.8, brushed, x, 45.5, z, parent, 12);
    tor(7.1, 0.64, chrome, x, 47, z, parent);
    for (let j = 0; j < 4; j++) {
      const notch = group(parent, x, 47.15, z);
      notch.rotation.y = (j * Math.PI) / 2;
      box(1.55, 0.8, 1.52, steel, 0, 0, 7, notch);
    }
    cyl(5.8, 1, ink, x, 47, z, parent);
    const lever = group(parent, x, 47.5, z);
    cyl(3.45, 6, steel, 0, 1.1, 0, lever);
    lathe(
      [
        [3.3, 3.5],
        [4.75, 3.5],
        [5.14, 3.92],
        [5.14, 6],
        [5.02, 6.48],
        [4.75, 6.9],
        [4, 7.4],
        [3, 7.79],
        [2, 8.06],
        [1, 8.19],
        [0, 8.24],
      ],
      chrome,
      0,
      0,
      0,
      lever,
    );
    if (z === 114) {
      const orange = mat(0xd95303, 0.01, 0.48);
      lathe(
        [
          [4, 4.8],
          [11.8, 4.8],
          [12.7, 5.1],
          [13.1, 5.9],
          [13.35, 15.1],
          [13.22, 15.8],
          [12.7, 16.4],
          [11.85, 16.7],
          [10.7, 16.5],
          [8.5, 16.1],
          [7.7, 16.12],
          [5, 16.34],
          [2, 16.47],
          [0, 16.48],
        ],
        orange,
        0,
        0,
        0,
        lever,
        80,
      );
      tor(11.66, 0.24, orange, 0, 16.67, 0, lever);
    }
    packMoving(lever);
    return lever;
  });
  // Direcciones tangenciales del cepillado concéntrico. Los reflejos siguen la cámara.
  const face = painted(256, 256),
    ctx = face.ctx,
    img = ctx.createImageData(256, 256);
  for (let i = 0; i < 256 * 256; i++) {
    const x = (i % 256) - 127.5,
      y = 127.5 - Math.floor(i / 256),
      r = Math.hypot(x, y);
    img.data.set(
      [127.5 - (127 * y) / r, 127.5 + (127 * x) / r, 220 + 30 * Math.sin(2.1 * r), 255],
      4 * i,
    );
  }
  ctx.putImageData(img, 0, 0);
  face.map.colorSpace = T.NoColorSpace;
  const cap = new T.MeshPhysicalMaterial({
    color: 0xcccccc,
    metalness: 0.9,
    roughness: 0.31,
    envMap: chrome.envMap,
    envMapIntensity: 1.19,
    anisotropy: 0.95,
    anisotropyMap: face.map,
  });
  const knobs = dials.map((x, i) => {
    const big = i > 4,
      r = big ? 9.55 : 6.8,
      h = big ? 10.6 : 9,
      z = big ? 46 : 106;
    cyl(r - 0.62, 1.3, ink, x, 43.25, z, parent);
    const shaft = group(parent, x, 43.88, z);
    // Flancos fresados con un perfil alternado en cada diente.
    const n = big ? 144 : 108,
      grooves = new T.CylinderGeometry(r, r, h, n, 1, true);
    const attr = grooves.attributes.position;
    for (let v = 0; v < attr.count; v++)
      if ((v % (n + 1)) % 2) {
        attr.setX(v, attr.getX(v) * 0.976);
        attr.setZ(v, attr.getZ(v) * 0.976);
      }
    grooves.computeVertexNormals();
    mesh(grooves, brushed, 0, h / 2, 0, shaft);
    lathe(
      [
        [r - 0.4, -0.25],
        [r, 0],
        [r, 0.6],
        [r - 0.32, 0.71],
        [r - 0.32, h - 0.6],
        [r, h - 0.43],
        [r, h],
        [r - 0.46, h + 0.52],
        [r - 0.62, h + 0.52],
        [r - 0.65, h + 0.45],
      ],
      brushed,
      0,
      0,
      0,
      shaft,
    );
    const disk = mesh(new T.CircleGeometry(r - 0.45, 64), cap, 0, h + 0.53, 0, shaft);
    disk.rotation.x = -Math.PI / 2;
    if (i === 6) round(1.42, 0.33, r * 0.48, 0.16, ink, 0, h + 0.61, -r * 0.63, shaft);
    const screw = group(shaft, r * 0.46, h * 0.38, r * 0.884);
    screw.rotation.y = 0.48;
    const recess = cyl(1.26, 0.45, ink, 0, 0, 0, screw, 24);
    recess.rotation.x = Math.PI / 2;
    const hex = cyl(0.72, 0.29, black, 0, 0, 0.17, screw, 6);
    hex.rotation.x = Math.PI / 2;
    packMoving(shaft);
    return shaft;
  });
  return {
    buttons,
    knobs,
    switches3d,
    setLED: (slot, brightness = 3) => lenses.forEach((update) => update(slot, brightness)),
    cap,
  };
}
