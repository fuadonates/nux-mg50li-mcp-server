import * as T from "three";
import { emblem } from "./workshop.mjs";

// Coordenadas vistas desde atrás. La cara útil va de y = -3 a y = 40.
export function rearPanel(w, board) {
  const {
    group,
    mesh,
    round,
    box,
    cyl,
    tor,
    lathe,
    paints: { ink, rubber, base, steel, black, chrome, button, gold },
    basic,
    painted,
    label,
    rect,
    line,
    screw,
  } = w;
  const rear = group(board, 0, 0, -101);
  rear.rotation.y = Math.PI;
  round(386, 43, 2.3, 1.1, base, 0, 18.5, 0, rear);
  const { map, ctx: c } = painted(3072, 352);
  c.setTransform(8, 0, 0, 8, 1536, 0);
  const ivory = "#f0eee8",
    accent = "#e2bf72";
  const mark = (s, x, y, size = 2.65, tone = ivory) => label(c, s, x, 40 - y, size, tone, 700);
  function category(name, x, y, width) {
    rect(c, x - width / 2, 38.22 - y, width, 3.5, 0.9, accent);
    mark(name, x, y - 0.12, 2.48, "#2d2c2c");
  }
  category("INPUT", -174, 36, 15);
  category("OUTPUT", -88, 36, 18);
  category("DI OUT", -41, 36, 16);
  c.strokeStyle = accent;
  c.lineWidth = 0.28;
  c.beginPath();
  c.roundRect(-56, 4.1, 76, 29, 2.4);
  c.stroke();
  for (const [x, title] of [
    [-146, "SEND 1"],
    [-124, "SEND 2"],
    [-102, "L/MONO"],
    [-76, "R"],
    [-19, "L/MONO"],
    [7, "R"],
    [36, "EXP"],
    [58, "AUX IN"],
    [80, "MIDI IN"],
    [101, "NBT-1"],
    [122, "USB"],
    [160, "DC IN"],
  ]) {
    if (x === -19 || x === 7) c.clearRect(x - 6, 2, 12, 4);
    mark(title, x, 36);
  }
  for (const [x, s] of [
    [-146, "RETURN 1"],
    [-124, "RETURN 2"],
    [58, "PHONES"],
    [80, "MIDI OUT"],
  ])
    mark(s, x, 2.2, 2.4);
  line(
    c,
    [
      [-135, 1],
      [-135, 39],
    ],
    "#88898a",
    0.28,
  );
  mark("MG-50Li", -170, 8.5, 4.8, accent);
  emblem(c, -183, 34.2, 26, ivory);
  mark("DI OUT", -55, 16, 2.22);
  mark("LEVEL", -55, 13.3, 2.22);
  mark("LIFT", -41, 31, 2.35);
  mark("GND", -41, 20, 2.35);
  mark("ON", 125, 22, 2.4);
  mark("OFF", 125, 8, 2.4);
  mark("12V  1.5A", 160, 18.4);
  mark("MADE IN CHINA", 154, 3, 2.3);
  mark("WWW.NUXAUDIO.COM", 154, 0.1, 2.3);
  const decal = mesh(
    new T.PlaneGeometry(384, 44),
    basic(0xffffff, { map, transparent: true, depthWrite: false }),
    0,
    18,
    1.23,
    rear,
  );
  decal.castShadow = false;
  const voidMat = basic(0x080809);
  function face(x, y) {
    const p = group(rear, x, y, 1.17);
    p.rotation.x = Math.PI / 2;
    return p;
  }
  for (const x of [-189, -67, 67, 189]) for (const y of [2.8, 35.6]) screw(0, 0, 0, face(x, y), x * 0.7);
  function jack(x, y, r = 7.5, mini = false) {
    const p = face(x, y),
      m = mini ? black : steel;
    cyl(r + 0.37, 0.7, rubber, 0, 0.3, 0, p);
    cyl(r, 0.81, m, 0, 0.83, 0, p);
    cyl(r * 0.95, 1.56, m, 0, 1.72, 0, p, 6);
    lathe(
      [
        [r * 0.79, 2.49],
        [r * 0.74, 3.16],
        [r * 0.61, 3.18],
        [r * 0.53, 2.97],
        [r * 0.48, 2.5],
        [r * 0.46, 1.9],
      ],
      m,
      0,
      0,
      0,
      p,
      36,
    );
    tor(r * 0.66, 0.22, mini ? base : chrome, 0, 3.16, 0, p);
    cyl(r * 0.51, 0.3, voidMat, 0, 2.37, 0, p);
  }
  for (const x of [-174, -102, -80, 36]) jack(x, 25);
  for (const x of [-146, -124]) for (const y of [25, 10]) jack(x, y, 6.8);
  for (const x of [58, 80])
    for (const y of [25, 13]) {
      jack(x, y, 4.1, true);
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        line(
          c,
          [
            [x + Math.sin(a) * 4.5, 40 - y + Math.cos(a) * 4.5],
            [x + Math.sin(a) * 6, 40 - y + Math.cos(a) * 6],
          ],
          "#bcbcb9",
          0.25,
        );
      }
    }
  for (const x of [-20, 7]) {
    const p = face(x, 19.6);
    cyl(10.8, 1.22, ink, 0, 0.62, 0, p);
    lathe(
      [
        [10.9, 0],
        [10.9, 2.9],
        [10.35, 3.48],
        [8.64, 3.48],
        [8.1, 3],
        [8.1, 0.8],
      ],
      black,
      0,
      0,
      0,
      p,
    );
    tor(10.49, 0.29, button, 0, 3.15, 0, p);
    for (const [dx, dz] of [
      [0, -3.9],
      [4, 0],
      [-4, 0],
    ]) {
      cyl(1.52, 0.89, rubber, dx, 1.5, dz, p, 20);
      cyl(0.86, 2.88, gold, dx, 2.84, dz, p, 16);
      mesh(new T.SphereGeometry(0.86, 14, 8), gold, dx, 4.28, dz, p);
    }
    for (const side of [-1, 1]) screw(9.7 * side, 0, 9.6 * side, p, 0.28);
  }
  const level = face(-55, 22);
  tor(3.57, 0.43, gold, 0, 0.55, 0, level);
  cyl(3.31, 6, black, 0, 3, 0, level);
  box(0.52, 0.2, 1.8, steel, 0, 6, -1.86, level);
  round(3.2, 5.4, 1.9, 0.65, ink, -41, 25.6, 1.75, rear);
  round(2.4, 2.5, 2.8, 0.4, steel, -41, 26.7, 2.92, rear);
  for (const x of [101, 122]) {
    round(10.4, 4.15, 1.55, 0.75, steel, x, 29.2, 1.66, rear);
    round(9.65, 3.45, 0.96, 0.45, ink, x, 29.2, 2.26, rear);
    round(7, 0.69, 0.58, 0.25, base, x, 29.2, 2.79, rear);
    for (let i = -5; i <= 5; i++) box(0.26, 0.2, 0.15, gold, x + i * 0.5, 29.38, 3.06, rear);
  }
  round(15.3, 20, 3.3, 1, ink, 137, 15.4, 2.43, rear);
  const rocker = round(10.3, 15.6, 4.4, 1.6, base, 137, 15.4, 4, rear);
  rocker.userData.moving = true;
  const supply = face(160, 25);
  round(10, 1.8, 10, 0.86, black, 0, 0.75, 0, supply);
  cyl(3.4, 0.4, voidMat, 0, 1.6, 0, supply);
  cyl(0.94, 1.65, steel, 0, 2, 0, supply);
  round(3, 14, 4, 1, black, 182, 15, 3, rear);
  round(19, 7, 4, 1.8, rubber, 181, 15, 6, rear);
  screw(0, 6.8, 0, face(181, 15), 0.65);
  return { rear, rocker };
}
