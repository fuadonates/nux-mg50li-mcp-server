import { unverified } from "./editor.mjs";
// Pantalla y mandos comparten el estado. En USB, el lector confirma el brillo.
export const categories = [
  ["trim", "INPUT TRIM"],
  ["output", "OUTPUT MODE"],
  ["eq", "GLOBAL EQ"],
  ["exp", "EXP SETUP"],
  ["display", "DISPLAY"],
  ["brightness", "BRIGHTNESS"],
  ["follow", "PARA. FOLLOW"],
  ["console", "CONSOLE"],
  ["bluetooth", "BLUETOOTH"],
  ["midi", "MIDI SETTING"],
  ["other", "OTHER"],
  ["system", "SYSTEM"],
];
const outputs = [
  "Studio Direct (Line/Phones)",
  "Combo 1x12 Return",
  "Combo 1x12 Input",
  "Combo 2x12 Return",
  "Combo 2x12 Input",
  "Stack 4x12 Return",
  "Stack 4x12 Input",
  "Bass Amp",
  "Bass Amp (No Tweeter)",
];
const bands = ["HPF", "100", "220", "500", "1.2k", "2.6k", "6.4k", "10k", "LPF", "LEVEL"];
const buses = ["PHONES", "OUTPUT", "XLR", "USB 1/2", "USB 3/4"];
const titles = Object.fromEntries([
  ...categories,
  ["grid", "GLOBAL SETTING"],
  ["usb", "CONSOLE / USB"],
  ["ctrl", "CTRL / EXP"],
  ["image", "NUX IMAGE"],
  ["save", "SAVE · LOCAL"],
  ["reset", "RESET · LOCAL"],
  ["test", "SYSTEM INSPECTION"],
  ["calibrate", "EXP · CALIBRATION"],
  ["tuner", "TUNER · SIM"],
  ["modes", "FOOTSWITCH MODE"],
  ["looper", "LOOPER · SIM"],
]);
const wrap = (v, n) => ((v % n) + n) % n;
const limit = (v, min, max) => Math.min(max, Math.max(min, v));
const onOff = ["OFF", "ON"];
function defaults() {
  return {
    trim: 0,
    trims: [0, 0, 0, 0, 0, 0],
    out: 0,
    bands: [20, 0, 0, 0, 0, 0, 0, 0, 20000, 0],
    independent: 0,
    large: 1,
    boot: 0,
    lcd: 10,
    led: 3,
    follow: 0,
    autoIR: 1,
    levels: [0, 100, 100, 0, 0],
    muted: [0, 0, 0, 0, 0],
    reamp: 0,
    mix: 50,
    dry: 1,
    loopback: 0,
    bt: 0,
    channel: 16,
    in: 1,
    outMidi: 1,
    range: 0,
    s3: 1,
    tap: 0,
    phones: 0,
    rolling: 0,
    tail: 1,
    tuneOut: 0,
    tuneMode: 0,
    flat: 0,
    hz: 440,
    loopMode: 0,
    pre: 1,
    loopVolume: 60,
    minExp: 0,
    maxExp: 100,
  };
}
export function createPanel(api) {
  const state = defaults();
  let page = "",
    cursor = 0,
    section = 0,
    history = [],
    step = 0,
    low = 0,
    top = 100,
    test = "--",
    loop = "EMPTY";
  const title = () => titles[page] || "";
  function show(id, fromParent = false) {
    if (fromParent) history.push([page, cursor]);
    else history = [];
    page = id;
    cursor = id === "grid" ? section : id === "trim" ? state.trim : id === "output" ? state.out : 0;
    if (id === "trim" && api.live?.()) cursor = api.instrument() ?? 0;
    if (id === "ctrl" && api.live?.()) cursor = 3;
    if (id === "calibrate") step = 0;
  }
  function back() {
    [page, cursor] = history.pop() || ["", 0];
  }
  function rows() {
    const next = (name, id) => ({ name, value: "›", run: () => show(id, true) });
    const number = (name, obj, key, min, max, unit = "", step = 1) => ({
      name,
      value: String(obj[key]) + unit,
      fraction: (obj[key] - min) / (max - min),
      adjust: (n) => {
        obj[key] = limit(obj[key] + n * step, min, max);
      },
    });
    const option = (name, key, choices = onOff, obj = state) => ({
      name,
      value: choices[obj[key]],
      adjust: (n) => {
        obj[key] = wrap(obj[key] + n, choices.length);
      },
    });
    const action = (name, value, run) => ({ name, value, run });
    const done = (message) => {
      show("");
      api.message(message);
    };
    const patch = api.patch();
    switch (page) {
      case "grid":
        return categories.map(([id, name], i) =>
          action(
            name,
            api.live?.()
              ? id === "trim"
                ? trimMode()
                : id === "brightness"
                  ? lightMode()
                  : id === "console"
                    ? consoleMode()
                    : "LOCAL"
              : "",
            () => {
              section = i;
              show(id, true);
            },
          ),
        );
      case "trim":
        if (api.live?.())
          return state.trims.map((_, i) => ({
            name: "INST " + (i + 1),
            active: api.instrument() === i,
            value: api.instrument() === i ? "ACTIVO" : "--",
            run: () => api.selectInstrument(i),
          }));
        return state.trims.map((_, i) => ({
          ...number("INST " + (i + 1), state.trims, i, -12, 12, " dB"),
          active: i === state.trim,
          run: () => {
            state.trim = i;
          },
        }));
      case "output":
        return outputs.map((name, i) =>
          action(name, state.out === i ? "✓" : "", () => {
            state.out = i;
          }),
        );
      case "eq":
        return bands.map((name, i) =>
          i === 0
            ? number(name, state.bands, i, 20, 500, "", 10)
            : i === 8
              ? number(name, state.bands, i, 1000, 20000, "", 100)
              : number(name, state.bands, i, -12, 12),
        );
      case "exp":
        return [option("INDEPENDENT W/ PATCH", "independent"), next("CALIBRATION · CTRL", "calibrate")];
      case "calibrate":
        return [
          action(
            step === 0 ? "HEEL · MIN → CTRL" : step === 1 ? "TOE · MAX → CTRL" : "SAVE RANGE",
            step === 2 ? low + " – " + top : api.position() + " %",
            () => {
              if (step === 0) {
                low = api.position();
                step = 1;
              } else if (step === 1) {
                top = api.position();
                if (top > low) step = 2;
                else step = 0;
              } else {
                state.minExp = low;
                state.maxExp = top;
                back();
              }
            },
          ),
        ];
      case "display":
        return [
          option("PATCH NAME", "large", ["NUMBER", "LARGE NAME"]),
          option("STARTUP", "boot", ["HOME", "CHAIN"]),
        ];
      case "brightness":
        return [
          ["LCD", "lcd", 10],
          ["FOOTSWITCH", "led", 4],
        ].map(([name, key, max]) => {
          const row = number(name, state, key, 0, max);
          if (!api.live?.()) return row;
          return {
            ...row,
            value: api.lightsReady() ? row.value : "--",
            fraction: api.lightsReady() ? row.fraction : null,
            adjust: (n) => api.light(key, n, max),
          };
        });
      case "follow":
        return [option("PARA. FOLLOW", "follow"), option("AMP → DEFAULT IR", "autoIR")];
      case "console":
        return buses.map((name, i) => {
          if (api.live?.() && i < 3) {
            const level = api.levels?.()?.[i];
            const muted = api.mutes?.()?.[i];
            const writable = level != null && api.panelControl();
            return {
              name,
              value: level == null ? "--" : String(level),
              fraction: level == null ? null : level / 100,
              usbLevel: true,
              muted,
              adjust: writable ? (n) => api.level(i, n) : undefined,
              run: writable && typeof muted === "boolean" ? () => api.mute(i, !muted) : undefined,
            };
          }
          return {
            local: !!api.live?.(),
            ...number(name, state.levels, i, i < 3 ? 0 : -12, i < 3 ? 100 : 12, i < 3 ? "" : " dB"),
            muted: !!state.muted[i],
            run: () => {
              state.muted[i] ^= 1;
            },
          };
        });
      case "usb":
        return [
          option("USB MODE", "reamp", ["NORMAL", "REAMP"]),
          number("PLAYBACK", state, "mix", 0, 100, " %"),
          option("DRY CHANNEL", "dry", ["USB 1/2", "USB 3/4"]),
          option("LOOPBACK", "loopback"),
        ];
      case "bluetooth":
        return [option("NBT-1", "bt")];
      case "midi":
        return [
          number("CHANNEL", state, "channel", 1, 16),
          option("MIDI IN", "in"),
          option("MIDI OUT", "outMidi"),
          option("PROGRAM CHANGE", "range", ["01A – 42C", "43A – 84C", "85A – 99C"]),
          action("USB · WEB MIDI", api.detection(), () => api.detect()),
        ];
      case "other":
        return [
          option("S3 (SCENE)", "s3"),
          option("TAP", "tap", ["PRESET", "GLOBAL"]),
          option("PHONES", "phones", ["OUTPUT", "XLR"]),
          option("PATCH ROLLING", "rolling", ["CW", "CCW"]),
          option("PATCH TAIL", "tail"),
        ];
      case "system":
        return [next("SYSTEM INSPECTION", "test"), next("RESET · VISOR", "reset")];
      case "test":
        return [
          action("LCD · RGB", test, () => {
            test = "LCD";
          }),
          action("EXP", api.position() + " %", () => {}),
          action("JACKS · LOCAL", api.jacks() + " / 17", () => api.rear()),
          action("EXIT", "↩", back),
        ];
      case "reset":
        return [
          action("CANCEL", "↩", back),
          action("RESET LOCAL SETTINGS", "RESET", () => {
            const lights = api.live?.() ? { lcd: state.lcd, led: state.led } : {};
            Object.assign(state, defaults(), lights);
            done("RESET · LOCAL");
          }),
        ];
      case "ctrl": {
        if (api.live?.()) {
          const cells = api.assignments();
          return ["EXP", "EXP 2", "CTRL EXT", "CTRL"].map((name, i) => {
            const pieces = cells?.[i] ?? (i === 3 ? [api.control()] : ["--"]);
            return { name, pieces, value: pieces.join(" · ") };
          });
        }
        const targets = ["SCENE", "TAP", ...api.blocks().map((f) => f.id)];
        const assign = (name, key, list, original) => ({
          name,
          value: patch[key] ?? original,
          adjust: (n) => {
            patch[key] = list[wrap(list.indexOf(patch[key] ?? original) + n, list.length)];
          },
        });
        // Los controles de solo lectura (etapa de potencia, SUB D.) no son destino de EXP.
        const options = api
          .blocks()
          .flatMap((f) => Object.keys(f.params).filter((k) => !unverified(f, k)).map((k) => f.id + " " + k));
        return [
          assign("EXP", "expression", ["VOLUME", ...options], api.target()),
          assign("EXP 2", "expression2", ["----", ...options], "----"),
          assign("RING", "external", ["----", ...targets], "----"),
          assign("CTRL", "control", targets, api.control()),
        ];
      }
      case "image":
        return [
          action("PROFILING", "NUX IMAGE", () => api.ports()),
          action("USB-C", "CONEXIONES", () => api.ports()),
        ];
      case "save":
        return [
          action("GUARDAR EN SESIÓN", patch.slot, () => {
            api.save();
            done("GUARDADO · LOCAL");
          }),
          action("RECUPERAR GUARDADO", api.saved() ? patch.slot : "--", () => {
            if (api.saved()) {
              api.restore(false);
              done("RECUPERADO");
            }
          }),
          action("VOLVER AL ORIGINAL", patch.slot, () => {
            api.restore(true);
            done("ORIGINAL");
          }),
          ...(patch.specs ? [action("COMPARAR RESPALDO", "›", () => api.compare())] : []),
          action("CANCELAR", "↩", back),
        ];
      case "tuner":
        return [
          option("OUTPUT", "tuneOut"),
          option("MODE", "tuneMode", ["CHROMATIC", "G-STD", "G-CPS", "BASS"]),
          option("FLAT", "flat", ["0", "♭", "♭♭"]),
          number("A4", state, "hz", 430, 450, " Hz"),
        ];
      case "modes":
        return ["PRESET", "SCENE", "STOMP", "LOOPER"].map((m, i) =>
          action(m, api.mode() === m ? "✓" : "›", () => {
            if (i === 3) show("looper", true);
            else {
              show("");
              api.setMode(m);
            }
          }),
        );
      case "looper":
        return [
          action("A · REC / PLAY", loop, () => {
            loop =
              loop === "EMPTY"
                ? "REC"
                : loop === "REC" || loop === "STOP"
                  ? "PLAY"
                  : loop === "PLAY"
                    ? "OVERDUB"
                    : "PLAY";
          }),
          action("B · STOP / CLEAR", "■", () => {
            loop = loop === "STOP" || loop === "EMPTY" ? "EMPTY" : "STOP";
          }),
          option("MODE", "loopMode", ["N.R", "A.R"]),
          option("POSITION", "pre", ["PRE", "POST"]),
          number("VOLUME", state, "loopVolume", 0, 100),
        ];
      default:
        return [];
    }
  }
  function activate(i = cursor, n = 1, press = true) {
    const row = rows()[i];
    if (!row) return;
    cursor = i;
    if (page === "ctrl" && api.live?.()) {
      if (i === 3 && ctrlEditable()) api.assignCtrl(api.control() === "TAP" ? "SCENE" : "TAP");
      return;
    }
    if (page === "grid") section = i;
    if (row.usbLevel) {
      if (press) row.run?.();
      else if (n) row.adjust?.(n);
      return;
    }
    if (row.run && (press || !row.adjust)) row.run();
    else row.adjust?.(n);
  }
  function move(n) {
    if (!page) return;
    cursor = wrap(cursor + n, rows().length);
    if (page === "grid") section = cursor;
  }
  function turn(i, n, press = false) {
    if (page === "ctrl" && api.live?.()) {
      if (i === 0 || i === 5) {
        if (press) activate();
        else move(n);
      } else if (i === 4 || (i === 1 && cursor === 3)) {
        if (press) activate(3);
        else chooseCtrl(n > 0 ? "SCENE" : "TAP");
      }
      return;
    }
    if (page === "test") {
      test = i === 0 ? "SEL" : i === 5 ? "EDIT" : "K" + i;
      return;
    }
    if (page === "console") {
      if (i === 5) {
        if (press) show("usb", true);
        else move(n);
      } else activate(i, n, press);
    } else if (i === 0 || i === 5) {
      if (press) activate();
      else move(n);
    } else if (page === "grid") {
      if (press) activate(4 * Math.floor(cursor / 4) + i - 1);
      else move(n);
    } else if (page === "trim" && api.live?.()) {
      if (press) activate();
      else move(n);
    } else if (page === "output") {
      if (press) activate();
      else {
        move(n);
        activate();
      }
    } else activate(i === 1 ? cursor : i - 1, n, press);
  }
  function foot(i) {
    if (page === "ctrl" && api.live?.()) {
      if (i === 1) back();
      return;
    }
    if (page === "test") {
      test = ["A", "B", "C", "CTRL", "DOWN", "UP"][i];
      return;
    }
    if (page === "looper" && i < 3) {
      if (i === 2) show("");
      else activate(i);
      return;
    }
    if (i === 3 && page === "exp") show("calibrate", true);
    else if (i === 3 && page === "calibrate") activate();
    else if (i >= 4) move(i === 4 ? -1 : 1);
    else if (i === 1) back();
    else activate();
  }
  function fader(i, ratio) {
    const row = rows()[i];
    if (row?.fraction == null || row.usbLevel) return;
    if (page === "brightness") {
      const max = i === 0 ? 10 : 4;
      const value = Math.round(limit(ratio, 0, 1) * max);
      cursor = i;
      if (api.live?.()) api.light(i === 0 ? "lcd" : "led", 0, max, value);
      else row.adjust(value - Number(row.value));
      return;
    }
    const span = page === "console" ? (i < 3 ? 100 : 24) : i === 0 ? 48 : i === 8 ? 190 : 24;
    activate(i, Math.round((limit(ratio, 0, 1) - row.fraction) * span), false);
  }
  function ctrlEditable() {
    return api.live?.() && api.panelControl() && ["TAP", "SCENE"].includes(api.control());
  }
  function chooseCtrl(value) {
    if (page !== "ctrl" || !ctrlEditable() || !["TAP", "SCENE"].includes(value)) return;
    cursor = 3;
    if (value !== api.control()) api.assignCtrl(value);
  }
  return {
    state,
    chooseCtrl,
    get ctrlEditable() {
      return ctrlEditable();
    },
    show,
    back,
    title,
    rows,
    move,
    activate,
    turn,
    foot,
    fader,
    get page() {
      return page;
    },
    get cursor() {
      return cursor;
    },
    get ready() {
      return page === "calibrate" && step === 2;
    },
    get trimMode() {
      return trimMode();
    },
    get lightMode() {
      return lightMode();
    },
    get consoleMode() {
      return consoleMode();
    },
    get description() {
      if (!page) return "";
      const row = rows()[cursor];
      return [title(), row?.name, row?.value, row?.muted ? "MUTE" : null].filter(Boolean).join(" · ");
    },
  };
  function mode(ready) {
    if (!ready) return "SIN LECTURA";
    return api.panelControl() ? "USB ↔" : "USB · LECTURA";
  }
  function trimMode() {
    return api.live?.() ? mode(api.instrument() != null) : "SIM";
  }
  function lightMode() {
    return api.live?.() ? mode(api.lightsReady()) : "SIM";
  }
  function consoleMode() {
    return api.live?.() ? mode(!!api.levels?.()) : "SIM";
  }
}
