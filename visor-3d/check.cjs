const pw = require("playwright-core"),
  path = require("path"),
  { pathToFileURL } = require("url");
(async () => {
  const browser = await pw.chromium.launch({
    // CHROME_PATH permite correr el chequeo con Chromium fuera de Windows.
    ...(process.env.CHROME_PATH
      ? { executablePath: process.env.CHROME_PATH }
      : { channel: process.env.BROWSER_CHANNEL || "msedge" }),
    headless: true,
    args: ["--enable-webgl", "--use-angle=swiftshader"],
  });
  try {
    // 860 px de alto: la página entera sin desplazar. El escenario mide casi lo mismo (1 px menos).
    let page = await browser.newPage({
      viewport: { width: 1220, height: 860 },
      deviceScaleFactor: 1,
      reducedMotion: "reduce",
    });
    // Con SwiftShader en CPU un redimensionado del canvas tras varios redibujos puede superar 30 s.
    page.setDefaultTimeout(60000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    await page.context().setOffline(true);
    if (process.argv.includes("--usb")) return await checkUSB(page, errors);
    await page.goto(pathToFileURL(path.resolve("dist/MG-50Li.html")).href);
    await page.waitForSelector("canvas", { timeout: 9000 });
    await page.screenshot({ path: "dist/viewer.png", fullPage: true });
    const assert = require("assert");
    assert.match(await page.locator("#info").textContent(), /^98A · S1/);
    await page.click('[data-view="6"]');
    await page.screenshot({ path: "dist/lcd.png", fullPage: true });
    const tapLCD = async (u, v) => {
      const bounds = await page.locator("#stage").boundingBox();
      // Proyección en el primer plano de 1220 × 860, con el LCD centrado.
      await page.mouse.click(
        bounds.x + bounds.width / 2 + u * bounds.height,
        bounds.y + bounds.height / 2 + v * bounds.height,
      );
    };
    await tapLCD(0.415, 0.111);
    assert.match(await page.textContent("#info"), /^98A · S2/);
    await tapLCD(0.25, 0.111);
    assert.match(await page.textContent("#info"), /^98A · S1/);
    await tapLCD(0, 0.312);
    assert.equal(await page.getAttribute("#mg50", "data-screen"), "image");
    assert.equal(await page.getAttribute('[data-view="6"]', "aria-pressed"), "true");
    await page.click("#backKey");
    await page.click('[data-view="3"]');
    await page.screenshot({ path: "dist/home.png", fullPage: true });
    await page.click('[data-view="5"]');
    await page.screenshot({ path: "dist/front.png", fullPage: true });
    await page.click('[data-view="3"]');
    const screen = async (name) => {
      await page.evaluate(
        () => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => ok()))),
      );
      assert.equal(await page.getAttribute("#mg50", "data-screen"), name, errors.join(" / ") || name);
    };
    const onBoard = async (x, y) => {
      const origin = await page.locator("#stage").boundingBox();
      await page.mouse.click(origin.x + x - 49, origin.y + y - 99);
    };
    await onBoard(809, 366);
    await screen("effect");
    await page.screenshot({ path: "dist/class-a30.png", fullPage: true });
    await onBoard(465, 485);
    assert.match(await page.textContent("#info"), /gain 31/);
    // La rueda sobre una perilla del LCD sube o baja de a un paso por golpe.
    {
      const origin = await page.locator("#stage").boundingBox();
      await page.mouse.move(origin.x + 465 - 49, origin.y + 485 - 99);
      await page.mouse.wheel(0, -100);
      assert.match(await page.textContent("#info"), /gain 32/);
      await page.mouse.wheel(0, 100);
      assert.match(await page.textContent("#info"), /gain 31/);
    }
    await page.click("#editKey");
    await screen("models");
    await page.screenshot({ path: "dist/models.png", fullPage: true });
    // La rueda y el arrastre recorren la lista de modelos; la vista previa nombra el elegido.
    const atBoard = async (x, y) => {
      const origin = await page.locator("#stage").boundingBox();
      return [origin.x + x - 49, origin.y + y - 99];
    };
    const preview = async () => {
      await page.mouse.move(...(await atBoard(600, 300)));
      await page.mouse.move(...(await atBoard(602, 302)));
      return page.textContent("#tip");
    };
    assert.match(await preview(), /Class A30/);
    await page.mouse.move(...(await atBoard(445, 280)));
    await page.mouse.wheel(0, 100);
    assert.match(await preview(), /Plexi 100W/);
    await page.mouse.wheel(0, -100);
    const [bx, by] = await atBoard(445, 300);
    await page.mouse.move(bx, by);
    await page.mouse.down();
    await page.mouse.move(bx, by + 24, { steps: 4 });
    await page.mouse.move(bx, by + 48, { steps: 4 });
    await page.mouse.up();
    // Bajar la lista con el dedo vuelve tres modelos.
    assert.match(await preview(), /Class A15|Cali Crunch|Hiwire/);
    const back = (await preview()).match(/Class A15|Cali Crunch|Hiwire/)[0];
    // La barra lateral va al revés: bajarla avanza.
    let bar = null;
    for (let x = 450; x <= 600 && !bar; x += 6) {
      await page.mouse.move(...(await atBoard(x, 300)));
      await page.mouse.move(...(await atBoard(x + 1, 301)));
      if (/Anterior|Siguiente/.test(await page.textContent("#tip"))) bar = x;
    }
    assert.ok(bar, "la barra del selector responde al puntero");
    const [sx, sy] = await atBoard(bar, 300);
    await page.mouse.move(sx, sy);
    await page.mouse.down();
    await page.mouse.move(sx, sy + 24, { steps: 4 });
    await page.mouse.move(sx, sy + 48, { steps: 4 });
    await page.mouse.up();
    assert.doesNotMatch(await preview(), new RegExp(back));
    await page.click("#backKey");
    await page.click("#backKey");
    await screen("chain");
    await page.screenshot({ path: "dist/chain.png", fullPage: true });
    // La perilla de edición recorre también los "+" vacíos y al presionarla abre Agregar.
    await page.focus("canvas");
    let free = false;
    for (let k = 0; k < 16 && !free; k++) {
      await page.keyboard.press("ArrowDown");
      free = (await page.getAttribute("#mg50", "data-screen")) === "chain";
    }
    assert.ok(free, "la perilla llega a un casillero vacío");
    await page.keyboard.press("e");
    await screen("models");
    await page.keyboard.press("Escape");
    await screen("chain");
    await page.click("#saveKey");
    await screen("save");
    await page.screenshot({ path: "dist/save.png", fullPage: true });
    await onBoard(487, 328);
    await page.click("#backKey");
    if ((await page.getAttribute("#mg50", "data-screen")) === "chain") await page.click("#backKey");
    await screen("home");
    await page.click("#globalMenu");
    await screen("grid");
    await page.screenshot({ path: "dist/global.png", fullPage: true });
    await onBoard(337, 232);
    await screen("trim");
    await page.screenshot({ path: "dist/trim.png", fullPage: true });
    await page.click("#backKey");
    await onBoard(648, 302);
    await screen("console");
    await page.screenshot({ path: "dist/console.png", fullPage: true });
    await onBoard(880, 266);
    await screen("usb");
    await page.click("#globalMenu");
    await onBoard(378, 491);
    await screen("ctrl");
    await page.screenshot({ path: "dist/ctrl.png", fullPage: true });
    await page.click("#backKey");
    await onBoard(467, 490);
    await screen("image");
    await page.screenshot({ path: "dist/image.png", fullPage: true });
    await page.click("#backKey");
    console.log("Edición en 3D, selector de modelos, ajustes, consola, USB, CTRL e IMAGE OK");
    await page.click('[data-view="4"]');
    await page.locator("#exp").press("End");
    await page.screenshot({ path: "dist/profile.png", fullPage: true });
    await page.locator("#exp").press("Home");
    await page.screenshot({ path: "dist/heel.png", fullPage: true });
    await page.selectOption("#preset", "8");
    await page.click('[data-view="1"]');
    await page.screenshot({ path: "dist/top.png", fullPage: true });
    // Coordenadas del panel en la vista cenital de 1220 × 860.
    for (const [x, y, expected] of [
      [281, 513, "97A"],
      [428, 513, "97B"],
      [576, 513, "97C"],
      [574, 380, "96C"],
      [720, 380, "97C"],
    ]) {
      await page.mouse.click(x, y);
      let status = await page.locator("#info").textContent();
      assert.ok(status.startsWith(expected), status + " vs " + expected);
    }
    await page.mouse.click(720, 513);
    assert.ok((await page.locator("#info").textContent()).includes("S1"));
    await page.mouse.click(948, 260);
    assert.ok(Number(await page.locator("#exp").inputValue()) > 70);
    console.log("6 footswitches + EXP OK");
    async function drag(x, y, end) {
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x, end, { steps: 3 });
      await page.mouse.up();
      assert.equal(await page.locator('[data-view="1"]').getAttribute("aria-pressed"), "true");
    }
    await drag(935, 260, 476);
    assert.ok(Number(await page.locator("#exp").inputValue()) < 25);
    await drag(275, 366, 359);
    assert.match(await page.locator("#info").textContent(), /98A · S1/);
    await page.selectOption("#preset", "1");
    assert.match(await page.locator("#amp").textContent(), /Plexi 100W \+ Class A30/);
    await page.click('[data-view="3"]');
    await page.click("#lcdMode");
    await page.screenshot({ path: "dist/detail.png", fullPage: true });
    // MOD2 en la rama paralela de 95B, con la cadena dibujada como el LCD.
    await page.mouse.click(507, 291);
    assert.match(await page.locator("#info").textContent(), /MOD2 · Tremolo · rate 40/);
    await page.click('[data-scene="2"]');
    assert.match(await page.locator("#info").textContent(), /MOD2 · Tremolo · BYPASS/);
    await page.selectOption("#preset", "8");
    await onBoard(513, 249);
    assert.match(await page.locator("#info").textContent(), /MOD · ST.Chorus/);
    console.log("Arrastre y ruta paralela de 95B OK");
    await page.click(".look summary");
    await page.click('[data-color="1"]');
    await page.click(".look summary");
    await page.click('[data-scene="3"]');
    await page.locator("#exp").press("End");
    assert.equal(await page.locator("#val").textContent(), "100 %");
    assert.match(await page.locator("#info").textContent(), /97C · S3/);
    assert.match(await page.locator("#info").textContent(), /MOD · Flanger · level 45/);
    // Atajos de página: escena con 1-3 y preset con Av Pág / Re Pág.
    await page.click("#status"); // foco fuera de los campos del formulario
    await page.keyboard.press("2");
    assert.match(await page.locator("#info").textContent(), /^97C · S2/);
    await page.keyboard.press("PageDown");
    assert.match(await page.locator("#info").textContent(), /^98A · /);
    await page.keyboard.press("PageUp");
    assert.match(await page.locator("#info").textContent(), /^97C · /);
    // Selector propio: buscar, elegir con Enter y volver con Re Pág.
    await page.click(".pickerTrigger");
    await page.keyboard.type("98a");
    await page.keyboard.press("Enter");
    assert.match(await page.locator("#info").textContent(), /^98A · /);
    assert.match(await page.textContent(".pickerTrigger span"), /^98A \/ /);
    assert.equal(await page.isVisible(".pickerPop"), false);
    await page.keyboard.press("PageUp");
    assert.match(await page.textContent(".pickerTrigger span"), /^97C \/ /);
    console.log("Atajos de teclado y selector de presets OK");
    await page.click('[data-view="2"]');
    await page.screenshot({ path: "dist/rear.png", fullPage: true });
    await page.emulateMedia({ colorScheme: "dark" });
    await page.setViewportSize({ width: 390, height: 780 });
    await page.click("#home");
    await page.selectOption("#preset", "1");
    await page.screenshot({ path: "dist/phone.png", fullPage: true });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    assert.match(await page.locator("#info").textContent(), /95B · S1/);
    await page.selectOption("#block", "MOD2");
    assert.match(await page.locator("#info").textContent(), /MOD2 · Tremolo/);
    assert.equal(await page.locator("#search").isVisible(), false);
    await page.setViewportSize({ width: 1220, height: 860 });
    await page.click("#power");
    assert.equal(await page.getAttribute("#mg50", "data-power"), "off");
    await page.screenshot({ path: "dist/off.png", fullPage: true });
    await page.click("#power");
    await page.click("#rigToggle");
    assert.equal(await page.locator("[data-port]").count(), 17);
    for (const id of ["input", "left", "phones", "diR", "dc", "nbt"])
      await page.click('[data-port="' + id + '"]');
    assert.match(await page.textContent("#portCount"), /^6 /);
    // Solo puertos de prueba. La suite no solicita permisos al navegador ni abre MIDI.
    await page.evaluate(() => {
      const access = new EventTarget();
      access.inputs = new Map();
      access.outputs = new Map([["a", { name: "NUX Other", state: "connected" }]]);
      window.midiTest = access;
      Object.defineProperty(navigator, "requestMIDIAccess", {
        configurable: true,
        value: async (opts) => {
          if (opts.sysex !== false) throw Error("Unexpected SysEx request");
          return access;
        },
      });
    });
    await page.click("#detect");
    assert.equal(await page.getAttribute("#mg50", "data-power"), "unknown");
    const connection = (state) =>
      page.evaluate((state) => {
        window.midiTest.inputs.set("p", { name: "NUX MG-50 MIDI IN 0", state });
        window.midiTest.dispatchEvent(new Event("statechange"));
      }, state);
    await connection("connected");
    assert.equal(await page.getAttribute("#mg50", "data-power"), "on");
    assert.ok(await page.locator('[data-port="usb"]').isDisabled());
    assert.match(await page.textContent("#portCount"), /^7 /);
    await page.screenshot({ path: "dist/cables.png", fullPage: true });
    await connection("disconnected");
    assert.equal(await page.getAttribute("#mg50", "data-power"), "unknown");
    await page.click("#detect");
    await page.click("#power");
    await connection("connected");
    assert.equal(await page.getAttribute("#mg50", "data-power"), "off");
    await page.evaluate(() =>
      Object.defineProperty(navigator, "requestMIDIAccess", {
        value: async () => {
          throw Error("denied");
        },
      }),
    );
    await page.click("#detect");
    assert.match(await page.textContent("#liveNote"), /Sin permiso/);
    await page.click("#clearPorts");
    assert.match(await page.textContent("#portCount"), /^0 /);
    await page.setViewportSize({ width: 390, height: 780 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    console.log("Conexiones, alimentación y detección MIDI simulada OK");
    if (process.argv.includes("--respaldo")) {
      await page.goto(pathToFileURL(path.resolve("dist/MG-50Li-respaldo.html")).href);
      await page.waitForSelector("#search:visible");
      assert.equal(await page.locator("#preset option").count(), 297);
      if (await page.locator("#backup-name").count()) {
        const slots = await page.locator("#backup-data").evaluate((el) =>
          JSON.parse(el.textContent).map((p) => [p.slot, p.versions?.length ?? 0]),
        );
        assert.ok(await page.isVisible("#comparison"));
        const duplicate = slots.find(([, count]) => count > 1);
        if (duplicate) {
          await page.fill("#search", duplicate[0]);
          assert.equal(await page.inputValue("#specFile"), "");
          assert.ok(await page.isHidden("#changes"));
          await page.selectOption("#specFile", { index: 1 });
          assert.ok(await page.inputValue("#specFile"));
        }
        const missing = slots.find(([, count]) => !count);
        if (missing) {
          await page.fill("#search", missing[0]);
          assert.ok(await page.isDisabled("#specFile"));
          assert.ok(await page.isHidden("#changes"));
        }
        await page.click("#compareToggle");
        assert.ok(await page.isHidden("#comparison"));
        await page.click("#compareToggle");
        assert.ok(await page.isVisible("#comparison"));
        console.log("Comparación, selección de versión y posición sin archivo OK");
      }
      await page.fill("#search", "99c");
      assert.equal(await page.locator("#preset option").count(), 1);
      assert.match(await page.locator("#info").textContent(), /^99C/);
      await page.click('[data-scene="3"]');
      assert.match(await page.locator("#info").textContent(), /^99C · S3/);
      await page.fill("#search", "zzzzzzzzzzzzzzzzzzz");
      assert.ok(await page.locator("#preset").isDisabled());
      await page.fill("#search", "");
      assert.equal(await page.locator("#preset option").count(), 297);
      await page.selectOption("#preset", "0");
      assert.match(await page.locator("#info").textContent(), /^01A · S1/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
      console.log("Biblioteca local, filtro y cambio de escena OK");
    }
    await checkUSB(page, errors);
    console.log("Vistas, preset, escenas y versión móvil OK");
    await checkMove(browser);
    await checkUsbSave(browser);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

// Mover y borrar bloques en una página nueva, para no alterar los presets de los demás pasos.
async function checkMove(browser) {
  const assert = require("assert");
  const page = await browser.newPage({ viewport: { width: 1220, height: 860 }, deviceScaleFactor: 1, reducedMotion: "reduce" });
  await page.context().setOffline(true);
  await page.goto(pathToFileURL(path.resolve("dist/MG-50Li.html")).href);
  await page.waitForSelector("canvas", { timeout: 9000 });
  const onBoard = async (x, y) => {
    const origin = await page.locator("#stage").boundingBox();
    await page.mouse.click(origin.x + x - 49, origin.y + y - 99);
  };
  await page.click('[data-view="3"]');
  await page.click("#lcdMode");
  await page.selectOption("#preset", "8");
  await onBoard(513, 249);
  assert.match(await page.locator("#info").textContent(), /MOD · ST.Chorus/);
  // Modo MOVE: M lo activa, la perilla corre el bloque y al presionarla (E) se confirma.
  await page.focus("canvas");
  await page.keyboard.press("Escape");
  const before = await page.locator("#info").textContent();
  await onBoard(513, 249);
  await page.keyboard.press("m");
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("e");
  await page.keyboard.press("Escape");
  const after = await page.locator("#info").textContent();
  assert.notEqual(after, before, "MOVE cambió el orden de la cadena");
  assert.equal(after.split(" › ").length, before.split(" › ").length);
  // Supr borra el bloque elegido.
  await onBoard(513, 249);
  const gone = (await page.locator("#info").textContent()).match(/\/\s+(\w+) · /)[1];
  await page.keyboard.press("Delete");
  const left = await page.locator("#info").textContent();
  assert.equal(left.split(" › ").length, after.split(" › ").length - 1, left);
  assert.doesNotMatch(left, new RegExp("\\b" + gone + "\\b"));
  // Arrastrar un bloque en la cadena lo cambia de lugar y deja la vista en la cadena.
  await page.selectOption("#preset", "9");
  if ((await page.getAttribute("#mg50", "data-screen")) !== "chain") await page.click("#lcdMode");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "chain");
  const order = await page.locator("#info").textContent();
  const origin = await page.locator("#stage").boundingBox();
  const [gx, gy] = [origin.x + 321 - 49, origin.y + 240 - 99];
  await page.mouse.move(gx, gy);
  await page.mouse.down();
  for (let k = 1; k <= 6; k++) await page.mouse.move(gx + (97 * k) / 6, gy);
  await page.mouse.up();
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "chain");
  assert.match(await page.locator("#info").textContent(), /CMP › AMP › NG/, order);
  // En el inicio, las perillas 3 y 4 regulan XLR y auriculares: no cambian de escena.
  await page.click("#lcdMode");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "home");
  for (const x of [557, 650]) {
    await page.mouse.move(origin.x + x - 49, origin.y + 485 - 99);
    await page.mouse.wheel(0, -100);
    await page.mouse.wheel(0, -100);
  }
  assert.match(await page.locator("#info").textContent(), /^98A · S1/);
  await page.close();
  console.log("MOVE, arrastrar y borrar en el simulador OK");
}


// Cadena editada en modo USB: el borrador se guarda con confirmación y una sola orden "save".
async function checkUsbSave(browser) {
  const assert = require("assert");
  const page = await browser.newPage({ viewport: { width: 1220, height: 860 }, deviceScaleFactor: 1, reducedMotion: "reduce" });
  const local = "http://127.0.0.1:8765/";
  const demo = require("fs").readFileSync("dist/MG-50Li.html", "utf8");
  await page.route(local, (route) =>
    route.fulfill({
      contentType: "text/html; charset=utf-8",
      body: demo.replace('<main id="mg50">', '<main id="mg50" data-live="true">'),
    }),
  );
  const sent = [];
  await page.route(local + "control", (route) => {
    sent.push(JSON.parse(route.request().postData()));
    route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, saved: true, message: "Guardado en 89C. Respaldo: visor_89C.json" }) });
  });
  await page.addInitScript(() => {
    window.EventSource = class {
      constructor() {
        window.feed = this;
        // Repite el último cuadro como haría el lector en vivo.
        this.timer = setInterval(() => this.last && this.onmessage({ data: this.last }), 700);
      }
      close() {
        clearInterval(this.timer);
      }
    };
  });
  await page.goto(local);
  await page.waitForSelector("#follow");
  const feed = (order) =>
    page.evaluate((order) => {
      const fx = {
        NG: { id: "NG", pos: 1, block: "NG", model: "Noise Gate", on: true, params: { sens: 40 } },
        AMP: { id: "AMP", pos: 2, block: "AMP", model: "Deluxe Rvb", on: true, params: { gain: 30 } },
      };
      const scene = () => ({ a: order.map((k) => fx[k]), b: [], target: "AMP gain", ctrl: "TAP", assignments: [["----"], ["----"], ["----", "----"], ["TAP"]] });
      window.feed.last = JSON.stringify({
          online: true, reads: 3, ms: 20, match: "panel", activeScene: 1, brightness: { lcd: 9, led: 2 },
          instrument: 0, levels: { phones: 40, output: 95, xlr: 70 }, mutes: { phones: false, output: false, xlr: false },
          control: true, revision: "r" + order.join(""),
          patch: { slot: "89C", name: "PRUEBA", scenes: [scene(), scene(), scene()] },
      });
      window.feed.onmessage({ data: window.feed.last });
    }, order);
  await feed(["NG", "AMP"]);
  assert.equal(await page.isHidden("#pedalSave"), true);
  await page.focus("canvas");
  for (let k = 0; k < 8 && !/NG · /.test(await page.textContent("#info")); k++)
    await page.keyboard.press("ArrowDown");
  assert.match(await page.textContent("#info"), /NG · /);
  await page.keyboard.press("m");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("e");
  assert.equal(await page.isVisible("#pedalSave"), true, "aparece Guardar en la pedalera: " + (await page.textContent("#info")));
  // Un cuadro en vivo con la misma cadena no pisa el borrador.
  await feed(["NG", "AMP"]);
  assert.equal(await page.isVisible("#pedalSave"), true);
  // Clic directo: el lienzo en swiftshader deja muy lenta la espera de estabilidad.
  await page.evaluate(() => document.querySelector("#pedalSave").click());
  assert.match(await page.textContent("#savePedal p"), /89C · PRUEBA/);
  await page.evaluate(() => document.querySelector('#savePedal button[value="save"]').click());
  await page.waitForFunction(() => document.querySelector("#pedalSave").hidden);
  assert.equal(sent.length, 1);
  const cmd = sent[0];
  assert.equal(cmd.op, "save");
  assert.equal(cmd.value, "89C");
  assert.equal(cmd.name, "PRUEBA");
  assert.deepEqual(cmd.scenes[0].a.map((e) => [e.pos, e.block]), [[2, "AMP"], [1, "NG"]]);
  assert.deepEqual(cmd.scenes[1].a.map((e) => e.pos), [1, 2]);
  await page.close();
  console.log("Guardar en la pedalera con confirmación (USB simulado) OK");
}

async function checkUSB(page, errors) {
  const assert = require("assert");
  await page.setViewportSize({ width: 390, height: 780 });
  // Prueba sin conexión. Las lecturas, los latidos y las respuestas son sintéticos.
  const local = "http://127.0.0.1:8765/";
  const demo = require("fs").readFileSync("dist/MG-50Li.html", "utf8");
  await page.route(local, (route) =>
    route.fulfill({
      contentType: "text/html; charset=utf-8",
      body: demo.replace('<main id="mg50">', '<main id="mg50" data-live="true">'),
    }),
  );
  await page.addInitScript(() => {
    window.EventSource = class {
      constructor(url) {
        if (url !== "/events") throw Error(url);
        window.feed = this;
        this.timer = setInterval(() => {
          if (this.online) this.onmessage({ data: JSON.stringify({ online: true, reads: 4, ms: 20 }) });
        }, 600);
      }
      close() {
        clearInterval(this.timer);
        this.closed = true;
      }
    };
  });
  await page.goto(local + "#lcd");
  await page.waitForSelector("#follow");
  assert.equal(await page.getAttribute('[data-view="6"]', "aria-pressed"), "true");
  assert.equal(await page.getAttribute("#lcdWindow", "href"), "#lcd");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  const feed = (online, n = 40, active = 0, ctrl = "TAP", phones = false) =>
    page.evaluate(
      ({ online, n, active, ctrl, phones }) => {
        window.feed.online = online;
        const scene = (value) => ({
          a: [{ id: "AMP", block: "AMP", model: "Test", on: true, params: { gain: value } }],
          volume: value === 20 ? 4 : 0,
          b: [],
          target: "AMP gain",
          ctrl,
          assignments: [["AMP1", "Test", "gain"], ["----"], ["----", "DLY2"], [ctrl]],
        });
        window.feed.onmessage({
          data: JSON.stringify({
            online,
            reads: 3,
            ms: 20,
            match: active ? "panel" : "match",
            activeScene: active || undefined,
            brightness: active ? { lcd: 9, led: 2 } : null,
            instrument: active ? active - 1 : null,
            levels: active ? { phones: n, output: 95, xlr: 70 } : null,
            mutes: active ? { phones, output: false, xlr: false } : null,
            control: !!active,
            revision: "r" + active,
            reason: "Sin respuesta MIDI",
            patch: { slot: "12B", name: "MUESTRA", tempo: 73, scenes: [scene(20), scene(n), scene(60)] },
            change: active
              ? { label: "Escena" }
              : { scene: 2, block: "AMP", param: "gain", label: "gain " + n, exp: n },
          }),
        });
      },
      { online, n, active, ctrl, phones },
    );
  await feed(true, 72);
  assert.match(await page.textContent("#info"), /^12B · S2.*gain 72/);
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "effect");
  assert.equal(await page.inputValue("#exp"), "72");
  assert.equal(await page.textContent("#val"), "≈ 72 %");
  assert.equal(await page.getAttribute("#mg50", "data-power"), "on");
  await feed(false);
  assert.equal(await page.getAttribute("#mg50", "data-power"), "unknown");
  assert.equal(await page.textContent("#info"), "Sin lectura actual");
  await feed(true);
  assert.match(await page.textContent("#info"), /gain 40/);
  await page.evaluate(() => {
    window.orders = [];
    window.fetch = async (url, options) => {
      if (url !== "/control") throw Error(url);
      const cmd = JSON.parse(options.body);
      window.orders.push(cmd);
      return {
        json: async () =>
          cmd.op === "preset" ? { ok: false, dirty: true, message: "Cambios en 12B" } : { ok: true },
      };
    };
  });
  // Capturar el texto realmente pintado en la textura, incluso con el monitor cerrado.
  await page.evaluate(() => {
    const original = CanvasRenderingContext2D.prototype.fillText;
    window.painted = [];
    CanvasRenderingContext2D.prototype.fillText = function (text, ...args) {
      if (this.canvas.width === 2112) window.painted.push(String(text));
      return original.call(this, text, ...args);
    };
    window.restoreText = () => { CanvasRenderingContext2D.prototype.fillText = original; };
  });
  const lcdText = () => page.evaluate(() => window.painted.splice(0).join("|"));
  await feed(false);
  await lcdText();
  await feed(true, 51, 1);
  const initial = await lcdText();
  for (const label of ["+4dB", "=073", "XLR 70", "PHONES 51"]) assert.ok(initial.includes(label), initial);
  await feed(true, 68, 2);
  const changed = await lcdText();
  assert.match(changed, /PHONES 68/);
  assert.match(changed, /\|0dB\|/);
  await page.evaluate(() => window.feed.onmessage({ data: JSON.stringify({
    online: true, activeScene: 1, patch: { scenes: [] },
  }) }));
  assert.equal(await page.getAttribute("#mg50", "data-control"), "false");
  assert.equal(await page.getAttribute("#usbLive", "data-ready"), "false");
  assert.equal(await page.textContent("#info"), "Sin lectura actual");
  await lcdText();
  await feed(true, 0, 1);
  assert.match(await lcdText(), /PHONES 0\b/);
  await page.evaluate(() => window.restoreText());
  assert.deepEqual(await page.evaluate(() => window.orders), []);
  console.log("Precarga, dB, tempo, consola y reconexión sin eco OK");
  await feed(true, 40, 1);
  const options = page.locator("#preset option");
  assert.equal(await options.count(), 297);
  await page.evaluate(() => {
    const catalog = {
      names: { "01A": "TEST <1>", "01B": "TEST <1>", "12B": "GUARDADO", "99C": "FINAL" },
      backup: { "02A": "COPIA" },
      pending: 0,
    };
    window.feed.onmessage({ data: JSON.stringify({ online: true, reads: 4, ms: 20, catalog }) });
  });
  assert.equal(await options.first().textContent(), "01A / TEST <1>");
  assert.equal(await options.nth(1).textContent(), "01B / TEST <1>");
  assert.equal(await options.nth(2).textContent(), "01C / Sin lectura");
  assert.equal(await options.nth(3).textContent(), "02A / COPIA · respaldo");
  assert.equal(await options.last().textContent(), "99C / FINAL");
  assert.equal(await page.textContent("#preset option:checked"), "12B / MUESTRA");
  assert.deepEqual(await page.evaluate(() => window.orders), []);
  await page.click("#monitorToggle");
  assert.match(await page.textContent("#monitorState"), /12B · S1 · INST 1 · LCD 9\/10 · LED 2\/4/);
  const activity = (session) =>
    page.evaluate((session) => {
      window.feed.onmessage({
        data: JSON.stringify({
          online: true,
          reads: 5,
          ms: 19,
          activity: {
            session,
            rows: [{ id: 1, time: "13:20:01", label: "Sin identificar · byte 7", value: "12 → 11" }],
          },
        }),
      });
    }, session);
  await activity("a");
  await activity("a");
  assert.equal(await page.locator("#activity li").count(), 1);
  assert.match(await page.textContent("#activity"), /12 → 11/);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await page.click("#clearActivity");
  await activity("a");
  assert.equal(await page.locator("#activity li").count(), 0);
  await activity("b");
  assert.equal(await page.locator("#activity li").count(), 1);
  await feed(false);
  assert.equal(await page.textContent("#monitorState"), "Sin lectura USB");
  assert.equal(await page.locator("#activity li").count(), 0);
  await feed(true, 40, 1);
  await page.click("#monitorToggle");
  assert.deepEqual(await page.evaluate(() => window.orders), []);
  console.log("Monitor MIDI, actividad sin escenas, limpieza y reconexión sin órdenes OK");
  await page.click('[data-scene="2"]');
  const orders = () => page.evaluate(() => window.orders);
  assert.deepEqual(await orders(), [{ op: "scene", value: 2, revision: "r1" }]);
  assert.match(await page.textContent("#info"), /^12B · S1/);
  for (const n of [2, 3]) {
    await feed(true, 40, n);
    assert.ok((await page.textContent("#info")).startsWith("12B · S" + n));
  }
  assert.equal((await orders()).length, 1);
  await page.selectOption("#preset", "12C");
  await page.click('#discardPreset button[value="cancel"]');
  assert.equal(await page.inputValue("#preset"), "12B");
  assert.equal((await orders()).length, 2);
  await feed(true, 40, 1);
  await page.selectOption("#block", "AMP");
  await page.click("#bypassKey");
  assert.deepEqual((await orders())[2], { op: "block", block: "AMP", value: false, revision: "r1" });
  console.log("Control USB simulado, ausencia de eco, cancelación y bypass OK");
  await page.click("#lcdMode");
  await page.click("#editKey", { delay: 800 });
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "models");
  assert.match(await page.textContent("#status"), /Vista previa/);
  await page.click("#globalMenu");
  const canvas = page.locator("canvas").first();
  await canvas.focus();
  for (let i = 0; i < 5; i++) await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "brightness");
  assert.match(await page.textContent("#status"), /LCD · 9/);
  await page.keyboard.press("ArrowLeft");
  assert.deepEqual((await orders()).slice(3), [
    { op: "brightness", key: "lcd", value: 8, revision: "r1" },
  ]);
  console.log("Edit sostenido, brillo USB y navegación en el LCD OK");
  await page.keyboard.press("Escape");
  for (let i = 0; i < 5; i++) await page.keyboard.press("ArrowUp");
  await page.keyboard.press("Enter");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "trim");
  assert.match(await page.textContent("#status"), /INST 1 activo/);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.match(await page.textContent("#status"), /INST 1 activo/);
  await feed(true, 40, 2);
  assert.match(await page.textContent("#status"), /INST 2 activo/);
  assert.deepEqual((await orders()).slice(4), [{ op: "instrument", value: 1, revision: "r1" }]);
  console.log("Selección y relectura de instrumento USB OK");
  await page.click("#ctrlKey");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "ctrl");
  assert.match(await page.textContent("#status"), /CTRL · S2 · TAP/);
  await canvas.focus();
  await page.keyboard.press("ArrowRight");
  assert.deepEqual((await orders()).slice(5), [{ op: "ctrl", value: "SCENE", revision: "r2" }]);
  assert.match(await page.textContent("#status"), /CTRL · S2 · TAP/);
  await feed(true, 40, 2, "SCENE");
  assert.match(await page.textContent("#status"), /CTRL · S2 · SCENE/);
  await feed(true, 40, 3, "DLY");
  assert.match(await page.textContent("#status"), /CTRL · S3 · DLY · Solo lectura/);
  await page.keyboard.press("Enter");
  assert.equal((await orders()).length, 6);
  await page.click("#ctrlKey");
  console.log("CTRL por escena, confirmación y destinos de solo lectura OK");
  await page.click("#globalMenu");
  await canvas.focus();
  for (let i = 0; i < 7; i++) await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.equal(await page.getAttribute("#mg50", "data-screen"), "console");
  assert.match(await page.textContent("#status"), /USB ↔ .*PHONES · 40/);
  await page.keyboard.press("ArrowLeft");
  assert.deepEqual((await orders()).slice(6), [
    { op: "level", key: "phones", value: 39, revision: "r3" },
  ]);
  assert.match(await page.textContent("#status"), /PHONES · 40/);
  await feed(true, 39, 3, "DLY");
  assert.match(await page.textContent("#status"), /PHONES · 39/);
  assert.equal((await orders()).length, 7);
  await page.keyboard.press("Enter");
  assert.deepEqual((await orders()).slice(7), [
    { op: "mute", key: "phones", value: true, revision: "r3" },
  ]);
  assert.doesNotMatch(await page.textContent("#status"), /MUTE/);
  await feed(true, 39, 3, "DLY", true);
  assert.match(await page.textContent("#status"), /PHONES · 39 · MUTE/);
  assert.match(await page.textContent("#monitorState"), /PHONES 39 MUTE/);
  await feed(true, 39, 3, "DLY", false);
  assert.doesNotMatch(await page.textContent("#status"), /MUTE/);
  await feed(true, 39, 3, "DLY", null);
  await page.keyboard.press("Enter");
  assert.equal((await orders()).length, 8);
  console.log("Consola USB con confirmación y sin eco OK");
  await page.click("#follow");
  assert.equal(await page.evaluate(() => window.feed.closed), true);
  assert.equal(await page.locator("#preset").isEnabled(), true);
  console.log("Buffer de edición simulado, cambio de escena, pérdida y reconexión OK");
  assert.deepEqual(errors, []);
}
