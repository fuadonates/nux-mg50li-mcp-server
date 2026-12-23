"""Guardar en la pedalera la cadena que se editó en el visor.

El visor manda, por escena, el orden de los bloques de cada fila. Se escribe el buffer en
vivo, así que también quedan guardados los cambios de perillas, CTRL y volumen que suenan.
Los bloques que ya estaban se copian byte a byte (con sus valores actuales y los bytes sin
nombre), y solo los bloques nuevos o con otro modelo se arman desde el catálogo. Las
escenas sin cambios de cadena no se tocan. La cadena nueva pasa por las mismas reglas que
el constructor de presets, y EXP, EXP2 y CTRL deben seguir apuntando al mismo bloque.
"""

from __future__ import annotations

from typing import Any

from nux_mg50_mcp.device_catalog import BLOCK_ALIASES, BLOCK_TYPE, INSTANCE_2
from nux_mg50_mcp.midi.backup import (
    BLOCK_TYPES,
    CHAIN_SLOT_SIZE,
    CHAIN_SLOTS,
    TYPE_MASK,
    slot_label,
)
from nux_mg50_mcp.midi.parallel import _exp_places
from nux_mg50_mcp.midi.pedal_tools import _controls, _index
from nux_mg50_mcp.midi.preset_builder import (
    CTRL_OFFSETS,
    CTRL_SPECIAL,
    EXP2_OFFSET,
    EXP_OFFSET,
    PARALLEL_FLAG_OFFSET,
    ROW_B_FIRST,
    _block_bytes,
    _layout,
    _slot_name,
)

# Todos los slots con un preset. Un slot vacío se crea con las herramientas de presets.
EMPTY_NAME = "USER'S EMPTY"
ROW_A_MAX = ROW_B_FIRST - 1  # posiciones 0..7
ROW_B_MAX = CHAIN_SLOTS - ROW_B_FIRST  # posiciones 9..15
JOINS = {"DIV", "MIX"}
# Bytes que el visor muestra en páginas propias y no son controles del catálogo. "level"
# solo es de la etapa de potencia en el AMP: en EFX, RVB, DLY y otros es un control real.
EXTRA = {"sub d."}
EXTRA_AMP = {"power amp", "bias", "level", "sub d."}
ENTRY_KEYS = {"pos", "block", "model", "on", "params"}


def _block_name(type_id: int) -> str | None:
    name = BLOCK_TYPES.get(type_id & TYPE_MASK)
    return BLOCK_ALIASES.get(name, name) if name else None


def check(command: dict[str, Any]) -> None:
    """Forma de la orden, antes de tocar el puerto."""
    slot, name, scenes = command["value"], command["name"], command["scenes"]
    if not isinstance(slot, str) or slot != slot_label(_index(slot)):
        raise ValueError("Preset inválido")
    if command["name"] == EMPTY_NAME:
        raise ValueError("El slot está vacío: crealo con las herramientas de presets")
    if not isinstance(name, str) or not 1 <= len(name) <= 32:
        raise ValueError("Nombre inválido")
    if not isinstance(scenes, list) or len(scenes) != 3:
        raise ValueError("Faltan escenas")
    for scene in scenes:
        if not isinstance(scene, dict) or set(scene) != {"a", "b"}:
            raise ValueError("Escena inválida")
        a, b = scene["a"], scene["b"]
        if not isinstance(a, list) or not isinstance(b, list):
            raise ValueError("Escena inválida")  # noqa: TRY004  el visor muestra el mensaje
        if len(a) > ROW_A_MAX or len(b) > ROW_B_MAX:
            raise ValueError(f"Máximo {ROW_A_MAX} bloques en la fila A y {ROW_B_MAX} en la B")
        for entry in (*a, *b):
            if not isinstance(entry, dict) or not set(entry) <= ENTRY_KEYS:
                raise ValueError("Bloque inválido")
            pos = entry.get("pos")
            if pos is not None and (type(pos) is not int or not 1 <= pos <= CHAIN_SLOTS):
                raise ValueError("Posición inválida")
            if not all(isinstance(entry.get(k), str) for k in ("block", "model")):
                raise ValueError("Bloque inválido")
            if type(entry.get("on")) is not bool:
                raise ValueError("Estado inválido")
            params = entry.get("params", {})
            if not isinstance(params, dict) or not all(
                isinstance(k, str) and type(v) is int for k, v in params.items()
            ):
                raise ValueError("Valores inválidos")


def _slots(data: bytes) -> list[bytes]:
    return [data[p * CHAIN_SLOT_SIZE : (p + 1) * CHAIN_SLOT_SIZE] for p in range(CHAIN_SLOTS)]


def _unchanged(data: bytes, scene: dict[str, Any]) -> bool:
    """La misma cadena, en el mismo orden y posiciones: la escena no se reescribe."""
    old = _slots(data)
    rows = (range(ROW_B_FIRST - 1), range(ROW_B_FIRST - 1, CHAIN_SLOTS))
    for row, positions in zip(("a", "b"), rows, strict=True):
        used = [p + 1 for p in positions if old[p][1]]
        if [e.get("pos") for e in scene[row]] != used:
            return False
        for e in scene[row]:
            raw = old[e["pos"] - 1]
            if (
                _block_name(raw[1]) != e["block"]
                or _controls(e["block"], raw[2], list(raw[3:]))[0] != e["model"]
            ):
                return False
    return True


def _targets(data: bytes) -> list[tuple[str, int, int | None]]:
    """(nombre, offset, posición) de lo que EXP, EXP2 y CTRL apuntan en una escena."""
    found = []
    for label, at in (("EXP", EXP_OFFSET), ("EXP2", EXP2_OFFSET)):
        kind, model = data[at], data[at + 1]
        if kind & TYPE_MASK in (0, 15):
            continue
        exact = [p for p in _exp_places(data, kind, model) if data[p * CHAIN_SLOT_SIZE + 1] == kind]
        found.append((label, at, exact[0] if len(exact) == 1 else None))
    specials = set(CTRL_SPECIAL.values()) | {0}
    for key, at in CTRL_OFFSETS.items():
        kind = data[at]
        if kind in specials or not BLOCK_TYPES.get(kind & TYPE_MASK):
            continue
        places = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == kind]
        found.append(
            ("CTRL" if key == "footswitch" else key, at, places[0] if len(places) == 1 else None)
        )
    return found


def _scene(data: bytes, scene: dict[str, Any], reference: Any) -> bytes:
    if _unchanged(data, scene):
        return data
    old = _slots(data)
    used: set[int] = set()
    rows: dict[str, list[dict[str, Any]]] = {"a": [], "b": []}
    raws: list[bytearray] = []
    origin: list[Any] = []
    for row in ("a", "b"):
        for entry in scene[row]:
            block, model, pos = entry["block"], entry["model"], entry.get("pos")
            if block not in BLOCK_TYPE:
                raise ValueError(f"Bloque desconocido: {block}")
            raw = None
            if pos is not None:
                if pos in used:
                    raise ValueError("Un bloque aparece dos veces")
                used.add(pos)
                was = old[pos - 1]
                if was[1] == 0 or _block_name(was[1]) != block:
                    raise ValueError("La cadena de la pedalera cambió. Volvé a leerla.")
                if _controls(block, was[2], list(was[3:]))[0] == model:
                    raw = bytearray(was)
                    raw[0] = 1 if entry["on"] else 0
                elif block in JOINS:
                    raise ValueError(f"{block} no cambia de modelo")
            elif block in JOINS:
                raise ValueError(f"{block} no se agrega desde el visor")
            if raw is None:
                raw = bytearray(_new(entry, reference))
            # DIV y MIX quedan siempre encendidos, como los guarda la pedalera.
            rows[row].append(
                {"block": block, "model": model, "enabled": entry["on"] or block in JOINS}
            )
            raws.append(raw)
            origin.append(pos - 1 if pos is not None and raw[2] == old[pos - 1][2] else None)
            # Un IR nuevo hereda el EXP del IR que reemplaza: el EXP del IR no mira la caja.
            if origin[-1] is None and block == "IR":
                gone = [
                    p for p, b in enumerate(old) if _block_name(b[1]) == "IR" and p + 1 not in used
                ]
                origin[-1] = ("IR", gone)
    if sum(1 for row in rows.values() for e in row if e["block"] not in JOINS) > 14:
        raise ValueError("La pedalera admite hasta 14 bloques")
    # Las mismas reglas que el constructor de presets: filas, DIV antes de MIX, S/R, copias.
    try:
        cells = _layout({"chain": rows["a"], "branch_b": rows["b"]})
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Cadena no admitida por la pedalera: {exc}") from exc
    out = bytearray(data)
    # Las celdas vacías llevan 01 y ceros, como las guarda la pedalera y el constructor.
    out[: CHAIN_SLOTS * CHAIN_SLOT_SIZE] = (bytes([1]) + bytes(CHAIN_SLOT_SIZE - 1)) * CHAIN_SLOTS
    moved: dict[int, int] = {}
    for cell, raw, before in zip(cells, raws, origin, strict=True):
        raw[1] = BLOCK_TYPE[cell["block"]] | (INSTANCE_2 if cell["copy"] else 0)
        at = cell["position"] * CHAIN_SLOT_SIZE
        out[at : at + CHAIN_SLOT_SIZE] = raw
        if isinstance(before, tuple):
            # El IR nuevo toma el lugar del IR viejo con el mismo tipo e instancia.
            for p in before[1]:
                if old[p][1] == raw[1] and p not in moved:
                    moved[p] = cell["position"]
                    break
        elif before is not None:
            moved[before] = cell["position"]
    out[PARALLEL_FLAG_OFFSET] = 2 if any(e["block"] == "DIV" for e in rows["a"]) else 0
    # EXP, EXP2 y CTRL deben seguir apuntando al mismo bloque, con el mismo tipo e instancia.
    for label, at, place in _targets(data):
        target = moved.get(place) if place is not None else None
        kind = data[at]
        if (
            target is None
            or out[target * CHAIN_SLOT_SIZE + 1] != kind
            or (
                label.startswith("EXP")
                and out[target * CHAIN_SLOT_SIZE + 2] != data[at + 1]
                and kind & TYPE_MASK != 5
            )
        ):
            name = _block_name(kind) or "?"
            raise ValueError(
                f"{label} apunta a {name}, que cambia o deja la cadena. Reasigná {label} antes de guardar."
            )
    return bytes(out)


def _new(entry: dict[str, Any], reference: Any) -> bytes:
    from nux_mg50_mcp.midi.preset_builder import find_reference

    block, model = entry["block"], entry["model"]
    skip = EXTRA_AMP if block == "AMP" else EXTRA
    params = {k: v for k, v in entry.get("params", {}).items() if k not in skip}
    ref = find_reference(reference, block, model) if reference is not None else None
    spec = {"block": block, "model": model, "params": params}
    return _block_bytes(spec, entry["on"], ref)


def rebuild(
    raw: dict[int, bytes], command: dict[str, Any], reference: Any = None
) -> dict[int, bytes]:
    """Las 3 escenas con la cadena pedida. El resto de cada escena no cambia."""
    check(command)
    if _slot_name(raw[1]) != command["name"]:
        raise ValueError("El nombre del preset no coincide. Volvé a leerlo.")
    return {n: _scene(raw[n], command["scenes"][n - 1], reference) for n in (1, 2, 3)}


def reference_backup() -> Any:
    """Respaldo de referencia para los valores iniciales de un bloque nuevo, si hay."""
    from nux_mg50_mcp.midi.pedal_tools import _reference_backup

    try:
        return _reference_backup()
    except (RuntimeError, OSError, ValueError):
        return None
