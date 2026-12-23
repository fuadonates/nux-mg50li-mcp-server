// Selector de preset propio sobre el <select id="preset">. El select sigue siendo la fuente
// de verdad (el resto del visor y las pruebas lo leen y lo cambian); este control solo lo
// muestra mejor: búsqueda, banco y una mini cadena de colores por preset.
export function presetPicker(select, chainOf) {
  const wrap = document.createElement("div");
  wrap.className = "picker";
  select.before(wrap);
  wrap.append(select);
  select.tabIndex = -1;
  select.setAttribute("aria-hidden", "true");

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "pickerTrigger";
  trigger.setAttribute("aria-haspopup", "dialog");
  trigger.setAttribute("aria-expanded", "false");
  const label = document.createElement("span");
  const caret = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  caret.setAttribute("viewBox", "0 0 24 24");
  caret.setAttribute("width", "18");
  caret.setAttribute("height", "18");
  caret.setAttribute("aria-hidden", "true");
  caret.innerHTML =
    '<path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>';
  trigger.append(label, caret);
  const labelFor = document.querySelector('label[for="' + select.id + '"]');
  if (labelFor) {
    labelFor.id ||= select.id + "Label";
    trigger.setAttribute("aria-labelledby", labelFor.id + " " + (trigger.id = select.id + "Pick"));
    // La etiqueta enfocaría el select invisible: que lleve al botón visible.
    labelFor.addEventListener("click", (e) => {
      e.preventDefault();
      trigger.focus();
    });
  }
  wrap.append(trigger);

  const pop = document.createElement("div");
  pop.className = "pickerPop";
  pop.hidden = true;
  const search = document.createElement("input");
  search.type = "search";
  search.placeholder = "Buscar por posición o nombre";
  search.setAttribute("aria-label", "Buscar preset");
  const list = document.createElement("ul");
  list.setAttribute("role", "listbox");
  list.id = select.id + "List";
  list.setAttribute("aria-label", "Presets");
  search.setAttribute("aria-controls", list.id);
  search.setAttribute("role", "combobox");
  search.setAttribute("aria-expanded", "true");
  search.setAttribute("aria-autocomplete", "list");
  pop.id = select.id + "Pop";
  trigger.setAttribute("aria-controls", pop.id);
  pop.append(search, list);
  wrap.append(pop);

  let items = [],
    active = -1;
  const text = () => select.options[select.selectedIndex]?.text ?? "";

  function sync() {
    const t = text().replace(/\s+\/\s+/, " / ");
    if (label.textContent !== t) label.textContent = t;
    trigger.disabled = select.disabled;
    trigger.title = select.title;
    if (select.disabled && !pop.hidden) close(false);
  }
  function render(keepValue = null) {
    const q = search.value.trim().toUpperCase();
    items = [...select.options].filter((o) => o.value !== "" && o.text.toUpperCase().includes(q));
    list.replaceChildren(
      ...items.map((o, i) => {
        const li = document.createElement("li");
        li.setAttribute("role", "option");
        li.id = list.id + "-" + i;
        li.setAttribute("aria-selected", String(o.value === select.value));
        const [slot, ...rest] = o.text.split(/\s+\/\s+/);
        const s = document.createElement("b");
        s.textContent = slot;
        const n = document.createElement("span");
        n.textContent = rest.join(" / ");
        const dots = document.createElement("i");
        for (const color of chainOf(o.value) ?? []) {
          const d = document.createElement("em");
          d.style.background = color;
          dots.append(d);
        }
        li.append(s, n, dots);
        li.onpointerdown = (e) => e.preventDefault();
        li.onclick = () => pick(o.value);
        return li;
      }),
    );
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.setAttribute("role", "presentation");
      li.textContent = "Sin coincidencias";
      list.append(li);
    }
    const keep = items.findIndex((o) => o.value === keepValue);
    move(keep >= 0 ? keep : Math.max(0, items.findIndex((o) => o.value === select.value)));
  }
  function move(i) {
    active = items.length ? Math.min(Math.max(i, 0), items.length - 1) : -1;
    [...list.children].forEach((li, j) => li.classList.toggle("active", j === active));
    const li = list.children[active];
    if (li && active >= 0) {
      search.setAttribute("aria-activedescendant", li.id);
      // Solo desplazar la lista, nunca la página.
      if (li.offsetTop < list.scrollTop) list.scrollTop = li.offsetTop;
      else if (li.offsetTop + li.offsetHeight > list.scrollTop + list.clientHeight)
        list.scrollTop = li.offsetTop + li.offsetHeight - list.clientHeight;
    } else search.removeAttribute("aria-activedescendant");
  }
  function pick(value) {
    close();
    if (value === select.value) return;
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    sync();
  }
  function open() {
    if (select.disabled) return;
    pop.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    search.value = "";
    render();
    search.focus();
    document.addEventListener("pointerdown", outside, true);
  }
  function close(focus = true) {
    pop.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outside, true);
    if (focus) trigger.focus();
  }
  function outside(e) {
    if (!wrap.contains(e.target)) close(false);
  }
  trigger.onclick = () => (pop.hidden ? open() : close());
  trigger.onkeydown = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      e.stopPropagation();
      open();
    }
  };
  search.oninput = render;
  search.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === "ArrowDown") move(active + 1);
    else if (e.key === "ArrowUp") move(active - 1);
    else if (e.key === "Enter") {
      if (items[active]) pick(items[active].value);
    } else if (e.key === "Escape") close();
    else if (e.key === "Tab") {
      close();
      return;
    }
    else return;
    e.preventDefault();
  };
  select.addEventListener("change", sync);
  // El visor cambia select.value por código (USB, atajos): reflejarlo en el botón.
  for (const key of ["value", "selectedIndex"]) {
    const native = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, key);
    Object.defineProperty(select, key, {
      configurable: true,
      get() {
        return native.get.call(this);
      },
      set(v) {
        native.set.call(this, v);
        sync();
      },
    });
  }
  // En vivo por USB las opciones cambian con el panel abierto: refrescar la lista también.
  new MutationObserver(() => {
    sync();
    if (!pop.hidden) render(items[active]?.value ?? null);
  }).observe(select, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
  });
  sync();
  return { sync };
}
