const fs = require("fs"),
  path = require("path"),
  esbuild = require("esbuild");
const dir = "../presets/specs",
  out = "dist/MG-50Li.html";
const presets = fs
  .readdirSync(dir)
  .filter((f) => /^9[5678][ABC]_.*\.json$/.test(f))
  .sort()
  .map((f) => {
    const p = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
    // La fila B de estos bancos es la rama entre DIV y MIX. Sus claves de escena terminan en 2.
    const scenes = [1, 2, 3].map((i) => {
      const sc = p.scenes?.[i] || {};
      const resolve = (row, suffix) =>
        row.map(({ block, model, params, enabled }) => {
          const id = block + suffix,
            change = sc.models?.[id];
          return {
            id,
            block,
            model: change?.model ?? model ?? block,
            params: { ...(change ? change.params : params), ...sc.params?.[id] },
            on: sc.on?.includes(id) ? true : sc.off?.includes(id) ? false : enabled !== false,
          };
        });
      return { a: resolve(p.chain, ""), b: resolve(p.branch_b ?? [], "2") };
    });
    return {
      slot: p.slot,
      name: p.name,
      ctrl: p.ctrl,
      target: p.exp.join(" "),
      scenes,
    };
  });
if (presets.map((p) => p.slot).join() !== "95A,95B,95C,96A,96B,96C,97A,97B,97C,98A,98B,98C")
  throw Error("Se espera una especificación por preset en los bancos 95 a 98.");
fs.mkdirSync("dist", { recursive: true });
// El entorno del clon y, si no existe, el que usa el conector (UV_PROJECT_ENVIRONMENT).
// PYTHONPATH=../src: el catálogo sale del código de este clon aunque el entorno sea otro.
const own = path.resolve("../.venv");
const python = [own, process.env.UV_PROJECT_ENVIRONMENT]
  .filter(Boolean)
  .map((env) =>
    path.resolve("..", env, process.platform === "win32" ? "Scripts/python.exe" : "bin/python"),
  )
  .find((candidate) => fs.existsSync(candidate));
const readCatalog = () =>
  JSON.parse(
    require("node:child_process").execFileSync(python, ["../scripts/visor_catalogo.py"], {
      encoding: "utf8",
      env: {
        ...process.env,
        PYTHONPATH: [path.resolve("../src"), process.env.PYTHONPATH]
          .filter(Boolean)
          .join(path.delimiter),
      },
    }),
  );
let catalog = {};
if (python && python.startsWith(own + path.sep)) catalog = readCatalog();
else if (python)
  try {
    catalog = readCatalog();
  } catch (error) {
    // Un entorno ajeno sin las dependencias del proyecto no debe frenar la compilación.
    console.warn("Sin catálogo de " + python + ": " + error.message.split("\n")[0]);
  }
// Sin Python quedan disponibles los modelos de los bancos incluidos.
for (const { scenes } of presets)
  for (const { a, b } of scenes)
    for (const fx of [...a, ...b]) {
      if (["DIV", "MIX"].includes(fx.block)) continue;
      const group = (catalog[fx.block] ??= {});
      group[fx.model] ??= Object.fromEntries(Object.keys(fx.params).map((k) => [k, null]));
    }
const code = esbuild.buildSync({
  entryPoints: ["main.mjs"],
  define: { PRESET_DATA: JSON.stringify(presets), FX_CATALOG: JSON.stringify(catalog) },
  bundle: true,
  write: false,
  minify: true,
  format: "iife",
  target: "es2021",
  legalComments: "inline",
  charset: "utf8",
}).outputFiles[0].text;
const license = fs.readFileSync("node_modules/three/LICENSE", "utf8");
// Favicon incrustado: la ventana de Edge en modo app lo usa en la barra de tareas.
// Lo genera scripts/visor_icono.py junto con app/mg50li.ico.
const icon = fs.existsSync("app/icono.png")
  ? '\n    <link rel="icon" href="data:image/png;base64,' +
    fs.readFileSync("app/icono.png").toString("base64") +
    '" />'
  : "";
// Fuentes variables (SIL OFL 1.1), solo el subconjunto latino, incrustadas con su licencia
// para no depender de las fuentes instaladas ni de la red.
// Inter para la interfaz, Space Grotesk para títulos y JetBrains Mono para números.
const embed = (pkg, family, weights) => {
  const dir = "node_modules/@fontsource-variable/" + pkg + "/";
  return (
    "/* " +
    family +
    "\n" +
    fs.readFileSync(dir + "LICENSE", "utf8").replaceAll("*/", "* /") +
    "\n*/\n" +
    '@font-face{font-family:"' +
    family +
    '";font-style:normal;font-display:swap;font-weight:' +
    weights +
    ";src:url(data:font/woff2;base64," +
    fs.readFileSync(dir + "files/" + pkg + "-latin-wght-normal.woff2").toString("base64") +
    ') format("woff2");}\n'
  );
};
const font =
  embed("inter", "Inter", "100 900") +
  embed("space-grotesk", "Space Grotesk", "300 700") +
  embed("jetbrains-mono", "JetBrains Mono", "100 800");
// El simulador sólo ofrece la copia privada cuando ya está generada junto al HTML.
const snapshot = "dist/MG-50Li-respaldo.html";
const hasComparison = fs.existsSync(snapshot) && fs.readFileSync(snapshot, "utf8").includes('id="backup-name"');
const html = fs
  .readFileSync("layout.html", "utf8")
  .replace("</title>", () => "</title>" + icon)
  .replace("/*FONT*/", () => font)
  .replace("<!--COMPARE-LINK-->", hasComparison
    ? '<a class="tool" href="MG-50Li-respaldo.html" target="_blank" rel="noopener" id="compareLink">Comparar respaldo</a>'
    : "")
  .replace("/*CODE*/", () => "/* " + license + " */\n" + code);
fs.writeFileSync(out, html);
console.log(out, fs.statSync(out).size);
