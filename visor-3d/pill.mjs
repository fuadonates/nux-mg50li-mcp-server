// Pastilla que se desliza detrás del botón presionado de un grupo (vistas, escenas).
// Sigue el atributo aria-pressed que ya maneja el visor; sin botón presionado se oculta.
export function slidingPill(group) {
  const pill = document.createElement("span");
  pill.className = "pill";
  pill.setAttribute("aria-hidden", "true");
  group.append(pill); // al final: no altera :first-child de los botones
  const place = () => {
    const on = group.querySelector('button[aria-pressed="true"]');
    // Solo tocar el atributo si cambia: reescribirlo igual dispara el observador otra vez.
    const hide = !on || on.hidden;
    if (pill.hidden !== hide) pill.hidden = hide;
    if (hide) return;
    pill.style.transform = "translate(" + on.offsetLeft + "px, " + on.offsetTop + "px)";
    pill.style.width = on.offsetWidth + "px";
    pill.style.height = on.offsetHeight + "px";
  };
  new MutationObserver(place).observe(group, {
    attributes: true,
    subtree: true,
    attributeFilter: ["aria-pressed", "hidden"],
  });
  new ResizeObserver(place).observe(group);
  // La primera ubicación no se anima: la pastilla aparece ya en su lugar.
  pill.classList.add("still");
  place();
  requestAnimationFrame(() => pill.classList.remove("still"));
  document.fonts?.ready.then(place);
  return place;
}
