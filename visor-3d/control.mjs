// Los cambios de pantalla llegan por SSE. Solo los gestos del usuario llaman a send().
export function pedalControls(root) {
  const note = root.querySelector("#controlFeedback"),
    discard = root.querySelector("#discardPreset");
  let current = null,
    pending = null,
    queued = null,
    timer = 0,
    proposal = null;
  function show(text = "", error = false) {
    clearTimeout(timer);
    note.hidden = !text;
    note.dataset.error = String(error);
    note.textContent = text;
  }
  function update(frame) {
    const next =
      frame?.control && frame?.patch && frame?.revision && frame?.activeScene
        ? { revision: frame.revision, scene: frame.activeScene, slot: frame.patch.slot }
        : null;
    const expectedScene = pending?.cmd.op === "scene" && pending.cmd.value === next?.scene;
    if (!next || next.slot !== current?.slot || (next.scene !== current?.scene && !expectedScene)) {
      queued = null;
      if (!next) {
        pending?.abort.abort();
        pending = null;
      }
      show();
    }
    if (proposal && proposal.revision !== next?.revision) {
      proposal = null;
      discard.close();
    }
    current = next;
    root.dataset.control = String(!!next);
  }
  const key = (cmd) => (cmd ? [cmd.op, cmd.block, cmd.key].join("/") : "");
  const last = (cmd, base) => {
    const item = queued || pending?.cmd;
    return key(item) === key(cmd) ? item.value : base;
  };
  function send(cmd) {
    if (!current) return;
    if (pending) {
      if (
        key(pending.cmd) === key(cmd) &&
        ["param", "exp", "scene", "block", "brightness", "instrument", "level"].includes(cmd.op)
      ) {
        queued = cmd;
      } else show("Esperá la confirmación del cambio anterior", true);
      return;
    }
    void run(cmd, current);
  }
  async function run(cmd, before) {
    const abort = new AbortController(),
      ticket = { cmd, abort };
    pending = ticket;
    const saving = cmd.op === "save";
    if (saving) root.dataset.saving = "true";
    show(saving ? "Guardando en la MG-50Li…" : "Enviando a la MG-50Li…");
    const timeout = setTimeout(() => abort.abort(), saving ? 17000 : 2600);
    try {
      const response = await fetch("/control", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...cmd, revision: before.revision }),
        signal: abort.signal,
      });
      const result = await response.json();
      if (ticket !== pending) return;
      if (result.dirty && cmd.op === "preset" && current?.revision === before.revision) {
        queued = null;
        proposal = { ...before, cmd };
        discard.querySelector("p").textContent =
          result.message + ". Si cargás " + cmd.value + ", se perderán esos cambios.";
        discard.showModal();
        show();
        return;
      }
      if (!result.ok) throw Error(result.message || "Sin confirmación de la pedalera");
      // El HTTP puede llegar antes que el evento del mismo ciclo. No reusar
      // una revisión antigua para los siguientes pasos de un arrastre.
      if (current === before && queued) {
        await new Promise((resolve) => {
          let n = 0;
          const check = () => (current !== before || ++n === 30 ? resolve() : setTimeout(check, 8));
          check();
        });
      }
      if (ticket !== pending) return;
      if (saving) root.dispatchEvent(new CustomEvent("pedalsaved"));
      show(saving ? result.message : "Confirmado por la MG-50Li");
      timer = setTimeout(() => {
        if (!pending) show();
      }, 1500);
    } catch (error) {
      if (ticket !== pending) return;
      queued = null;
      show(
        error.name === "AbortError" ||
          !(error instanceof Error) ||
          error instanceof SyntaxError ||
          error instanceof TypeError
          ? "Sin confirmación USB. Revisá la pedalera."
          : error.message,
        true,
      );
    } finally {
      clearTimeout(timeout);
      if (saving) delete root.dataset.saving;
      if (ticket === pending) {
        pending = null;
        const next = queued;
        queued = null;
        if (next && current && next.value !== cmd.value) send(next);
      }
    }
  }
  discard.addEventListener("close", () => {
    const item = proposal;
    proposal = null;
    if (item && discard.returnValue === "discard" && current?.revision === item.revision)
      send({ ...item.cmd, discard: true });
    discard.returnValue = "";
  });
  return {
    update,
    send,
    last,
    get active() {
      return !!current;
    },
    preset(slot) {
      if (current && current.slot !== slot) send({ op: "preset", value: slot, discard: false });
    },
  };
}
