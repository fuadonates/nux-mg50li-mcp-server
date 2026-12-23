import * as T from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

// Coordenadas de construcción en milímetros. El tablero se escala a metros en la escena.
export function workshop(renderer, board) {
  const maps = new Set();
  const mat = (color, metalness = 0, roughness = 0.5, options = {}) =>
    new T.MeshStandardMaterial({ color, metalness, roughness, ...options });
  const basic = (color, props = {}) => new T.MeshBasicMaterial({ color, toneMapped: false, ...props });

  function mesh(g, m, x, y, z, parent = board) {
    const ob = new T.Mesh(g, m);
    ob.position.set(x, y, z);
    parent.add(ob);
    ob.castShadow = !m.transparent && m.visible;
    ob.receiveShadow = !m.isMeshBasicMaterial;
    return ob;
  }
  const round = (w, h, d, r, m, x, y, z, p) =>
    mesh(new RoundedBoxGeometry(w, h, d, 2, r), m, x, y, z, p);
  const box = (w, h, d, m, x, y, z, p) => mesh(new T.BoxGeometry(w, h, d), m, x, y, z, p);
  const cyl = (r, h, m, x, y, z, p, n = 36, r0 = r) =>
    mesh(new T.CylinderGeometry(r, r0, h, n), m, x, y, z, p);
  const tor = (r, t, m, x, y, z, p) => {
    let o = mesh(new T.TorusGeometry(r, t, 8, 44), m, x, y, z, p);
    o.rotation.x = -Math.PI / 2;
    return o;
  };
  function painted(w, h) {
    const cv = document.createElement("canvas");
    cv.width = w;
    cv.height = h;
    const ctx = cv.getContext("2d"),
      map = new T.CanvasTexture(cv);
    maps.add(map);
    map.colorSpace = T.SRGBColorSpace;
    map.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), 8);
    return { ctx, map };
  }
  function decal(w, d, x, y, z, m, p) {
    const o = mesh(new T.PlaneGeometry(w, d), m, x, y, z, p);
    o.rotation.x = -Math.PI / 2;
    o.castShadow = false;
    return o;
  }
  function label(c, str, x, y, s, col, bold = 700, align = "center", family = "Arial") {
    c.font = bold + " " + s + "px " + family;
    c.textBaseline = "middle";
    c.textAlign = align;
    c.fillStyle = col;
    c.fillText(str, x, y);
  }
  function rect(c, x, y, w, h, r, col) {
    c.fillStyle = col;
    c.beginPath();
    c.roundRect(x, y, w, h, r);
    c.fill();
  }
  function line(c, pts, col, width) {
    c.lineWidth = width;
    c.strokeStyle = col;
    c.beginPath();
    for (let a of pts) c.lineTo(...a);
    c.stroke();
  }

  function lathe(profile, m, x, y, z, parent, segments = 56) {
    return mesh(
      new T.LatheGeometry(
        profile.map(([r, h]) => new T.Vector2(r, h)),
        segments,
      ),
      m,
      x,
      y,
      z,
      parent,
    );
  }
  function group(parent, x = 0, y = 0, z = 0) {
    const p = new T.Group();
    p.position.set(x, y, z);
    parent.add(p);
    return p;
  }
  // Microtexturas repetibles. Una veta larga para la pintura y grano fino para la goma.
  function grain(brushed) {
    const { ctx, map } = painted(256, 256),
      pixels = ctx.createImageData(256, 256);
    let seed = 0x507;
    function next() {
      seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    for (let y = 0; y < 256; y++) {
      const stripe = brushed ? 162 + next() * 65 : 40;
      for (let x = 0; x < 256; x++) {
        const p = 4 * (y * 256 + x);
        pixels.data.fill(stripe + next() * (brushed ? 28 : 200), p, p + 3);
        pixels.data[p + 3] = 255;
      }
    }
    ctx.putImageData(pixels, 0, 0);
    map.wrapS = map.wrapT = T.RepeatWrapping;
    map.repeat.set(brushed ? 3 : 2, brushed ? 5 : 5);
    map.colorSpace = T.NoColorSpace;
    return map;
  }
  const satin = grain(true);
  // Cajas de luz y banderas negras reflejadas en las piezas mecanizadas.
  const studio = painted(512, 256),
    c = studio.ctx,
    sky = c.createLinearGradient(0, 0, 0, 256);
  for (const [y, color] of [
    [0, "#9a9da1"],
    [0.22, "#e1e4e9"],
    [0.4, "#f9f8f5"],
    [0.49, "#8e9094"],
    [0.5, "#101113"],
    [0.57, "#17171a"],
    [0.7, "#c8c4c0"],
    [1, "#e5e5e5"],
  ])
    sky.addColorStop(y, color);
  c.fillStyle = sky;
  c.fillRect(0, 0, 512, 256);
  for (const x of [32, 168, 278, 413]) {
    rect(c, x, 18, 32, 108, 1, "#18191d");
    rect(c, x + 37, 63, 45, 80, 1, "#ffffff");
  }
  studio.map.mapping = T.EquirectangularReflectionMapping;
  const polished = { envMap: studio.map, envMapIntensity: 1.55 };
  const paints = {
    shell: mat(0xe1e1df, 0.32, 0.45, { roughnessMap: satin, bumpMap: satin, bumpScale: 0.000035 }),
    edge: mat(0xbdbec0, 0.58, 0.35),
    rubber: mat(0x222326, 0, 0.83),
    base: mat(0x282a2f, 0.25, 0.56),
    ink: mat(0x080a0d, 0.08, 0.48),
    steel: mat(0xa2a4a8, 0.91, 0.3, polished),
    chrome: mat(0xe5e4e1, 1, 0.105, polished),
    brushed: mat(0xbbbab9, 0.86, 0.34, polished),
    button: mat(0x767574, 0.48, 0.34),
    black: mat(0x15171a, 0.18, 0.62),
    gold: mat(0xd5a853, 0.82, 0.22),
  };
  function screw(x, y, z, parent, angle = 0) {
    const head = group(parent, x, y, z);
    head.rotation.y = angle;
    cyl(2.45, 0.38, paints.ink, 0, 0, 0, head, 20);
    cyl(1.94, 0.65, paints.button, 0, 0.26, 0, head, 24, 2.19);
    for (let i = 0; i < 2; i++)
      box(2.65, 0.1, 0.56, paints.ink, 0, 0.58, 0, head).rotation.y = (i * Math.PI) / 2;
    return head;
  }
  // Unir las piezas fijas para reducir las llamadas de dibujo.
  function pack(parent) {
    parent.updateWorldMatrix(true, true);
    const inv = parent.matrixWorld.clone().invert(),
      groups = new Map();
    parent.traverse((ob) => {
      if (
        !ob.isMesh ||
        ob.userData.moving ||
        ob.userData.hit ||
        ob.material.transparent ||
        ob.material.map ||
        !ob.material.visible
      )
        return;
      let a = groups.get(ob.material) || [];
      a.push(ob);
      groups.set(ob.material, a);
    });
    for (let [m, objects] of groups) {
      if (objects.length < 2) continue;
      const parts = objects.map((o) => {
        let g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
        g.applyMatrix4(new T.Matrix4().multiplyMatrices(inv, o.matrixWorld));
        o.removeFromParent();
        o.geometry.dispose();
        return g;
      });
      const merged = mergeGeometries(parts);
      for (let p of parts) p.dispose();
      mesh(merged, m, 0, 0, 0, parent);
    }
  }

  function packMoving(parent) {
    pack(parent);
    parent.traverse((o) => (o.userData.moving = true));
  }
  return {
    mat,
    basic,
    group,
    mesh,
    round,
    box,
    cyl,
    tor,
    lathe,
    decal,
    painted,
    label,
    rect,
    line,
    grain,
    screw,
    paints,
    pack,
    packMoving,
    dispose: () => maps.forEach((m) => m.dispose()),
  };
}

// Letras trazadas con segmentos para que el estampado conserve las proporciones en cualquier sistema.
export function emblem(c, x, y, width, color) {
  c.save();
  c.translate(x, y);
  c.scale(width / 100, width / 100);
  c.fillStyle = color;
  c.fill(
    new Path2D(
      "M0 16 V0 H8 L21 9 V0 H29 V16 H21 L8 7 V16 Z M32 0 H40 V9 Q40 12 43 12 H48 Q51 12 51 9 V0 H59 V11 Q59 16 54 16 H37 Q32 16 32 11 Z M62 0 L72 8 L62 16 Z M68 0 H80 L85 4 L90 0 H100 L90 8 L100 16 H89 L84 12 L79 16 H68 L78 8 Z",
    ),
  );
  c.restore();
}
