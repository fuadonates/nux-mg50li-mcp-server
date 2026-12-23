import * as T from "three";
import { emblem } from "./workshop.mjs";

// Cada surco corta la suela en dos. Se deja un canal abierto entre los bordes biselados.
function treads() {
  const outline = [
    [1.5, 0.5],
    [69.5, 0.5],
    [70.5, 1.5],
    [70.5, 175.5],
    [69.5, 176.5],
    [1.5, 176.5],
    [0.5, 175.5],
    [0.5, 1.5],
  ];
  function split(poly, ax, ay, bx, by) {
    const dx = bx - ax,
      dy = by - ay;
    const distance = ([x, y]) => ((x - ax) * dy - (y - ay) * dx) / Math.hypot(dx, dy);
    return [-1, 1]
      .map((side) => {
        const result = [];
        poly.forEach(([x, y], i) => {
          const end = poly[(i + 1) % poly.length];
          const a = side * distance([x, y]) - 0.94,
            b = side * distance(end) - 0.94;
          if (a >= 0) result.push([x, y]);
          if (a >= 0 !== b >= 0)
            result.push([x + ((end[0] - x) * a) / (a - b), y + ((end[1] - y) * a) / (a - b)]);
        });
        return result;
      })
      .filter((p) => p.length >= 3);
  }
  const [left, right] = split(outline, 50, 0, 0, 105);
  let tiles = [...split(left, 4, 0, 30, 40), right];
  for (const cut of [
    [71, 4, 7, 177],
    [0, 61, 71, 120],
    [0, 121, 33, 177],
    [44, 177, 71, 126],
  ])
    tiles = tiles.flatMap((tile) => split(tile, ...cut));
  return tiles;
}

export function expression(w, parent) {
  const {
    group,
    mesh,
    round,
    cyl,
    tor,
    paints: { base, black, steel, chrome, ink, button, rubber },
    mat,
    painted,
    decal,
    grain,
    packMoving,
  } = w;
  // El eje se apoya hacia el talón. La plataforma se desplaza con respecto a ese eje.
  const hinge = group(parent, 352, 49, 146);
  const pivot = group(hinge, 0, 11, -41);
  const axle = cyl(3.3, 74, steel, 352, 49, 146, parent);
  axle.rotation.z = Math.PI / 2;
  // Hueco del sensor y lengüeta solidaria a la plataforma.
  round(19, 0.35, 29, 0.17, ink, 364, 42.72, 62, parent);
  round(13, 13, 4, 0.55, black, 364, 44, 62, parent);
  round(9, 13, 2.5, 0.45, rubber, 5, -7, -43, pivot);
  for (const x of [-20, 20]) {
    round(8, 4.5, 9, 1, rubber, x, -2.4, -78, pivot);
    round(8, 5, 9, 1, rubber, x, -2.65, 77, pivot);
  }
  // Casquillo, contratuerca y corona moleteada en el centro de la base.
  for (const [r, h, y, m, n] of [
    [7, 0.8, 43, steel, 48],
    [6.7, 2.3, 44.6, chrome, 6],
    [5, 3.4, 47.3, steel, 36],
    [6.5, 1.6, 49.6, chrome, 48],
    [7.5, 2.2, 51.5, button, 60],
  ]) {
    cyl(r, h, m, 356, y, 106, parent, n);
  }
  for (let j = 0; j < 40; j++) {
    const a = (Math.PI * j) / 20;
    w.box(
      0.33,
      1.85,
      0.38,
      steel,
      356 + 7.52 * Math.sin(a),
      51.5,
      106 + 7.52 * Math.cos(a),
      parent,
    ).rotation.y = a;
  }
  for (const side of [-1, 1]) {
    const bracket = group(parent, 352 + side * 32, 49, 146);
    round(6, 10, 19, 1.1, steel, 0, -1.5, 0, bracket);
    const cheek = new T.Shape(
      [
        [-13, 10],
        [13, 10],
        [6, -2],
        [3, -4.5],
        [-3, -4.5],
        [-6, -2],
      ].map(([z, y]) => new T.Vector2(z, y)),
    );
    const part = mesh(
      new T.ExtrudeGeometry(cheek, {
        depth: 1.5,
        bevelThickness: 0.35,
        bevelSize: 0.35,
        bevelSegments: 3,
      }),
      black,
      side * 35,
      0,
      0,
      hinge,
    );
    part.rotation.y = (side * Math.PI) / 2;
    const pin = group(bracket, side * 5.2, 0, 0);
    pin.rotation.z = (-side * Math.PI) / 2;
    cyl(5.2, 1.45, steel, 0, 0, 0, pin);
    tor(3.8, 0.46, chrome, 0, 1, 0, pin);
    cyl(3.6, 1, button, 0, 1.4, 0, pin, 6);
    cyl(2.5, 0.5, chrome, 0, 2, 0, pin);
    cyl(2.09, 0.43, steel, 0, 2.42, 0, pin);
  }
  round(73, 4.6, 181, 0.7, base, 0, 1.9, 0, pivot);
  round(72.3, 1.8, 180, 0.85, ink, 0, 5.05, 0, pivot);
  const noise = grain(false);
  const grip = mat(0x363537, 0.02, 0.93, { map: noise, bumpMap: noise, bumpScale: 0.00024 });
  for (const poly of treads()) {
    const shape = new T.Shape(poly.map(([x, z]) => new T.Vector2(x - 35.5, 88.5 - z)));
    const g = new T.ExtrudeGeometry(shape, {
      depth: 1.45,
      bevelSize: 0.38,
      bevelThickness: 0.48,
      bevelSegments: 3,
    });
    const { position, uv } = g.attributes;
    for (let i = 0; i < uv.count; i++)
      uv.setXY(i, position.getX(i) / 71 + 0.5, position.getY(i) / 177 + 0.5);
    mesh(g, grip, 0, 5.98, 0, pivot).rotation.x = -Math.PI / 2;
  }
  const badge = painted(284, 520),
    c = badge.ctx;
  c.beginPath();
  c.moveTo(274, 31);
  c.lineTo(274, 510);
  c.lineTo(20, 510);
  c.closePath();
  c.clip();
  c.fillStyle = "#c3c2bd";
  for (let j = -135; j < 290; j += 6) c.fillRect(j, 0, 3.6, 520);
  c.fillStyle = "#191a1d";
  c.fill(new Path2D("M145 476 L240 476 L240 292 Z"));
  c.translate(66, 477);
  c.rotate(-1.08);
  emblem(c, 0, 0, 257, "#111216");
  decal(
    28.4,
    52,
    21,
    7.96,
    62.3,
    mat(0xd9d9d9, 0.28, 0.54, { map: badge.map, transparent: true, depthWrite: false }),
    pivot,
  );
  packMoving(hinge);
  return { deck: pivot, hinge };
}
