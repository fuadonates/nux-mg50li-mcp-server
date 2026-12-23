"""Órdenes transitorias del visor. Solo el hilo de lectura posee el puerto MIDI."""

from __future__ import annotations

import time
from concurrent.futures import Future
from dataclasses import dataclass
from queue import Empty, Full, Queue
from typing import Any

from nux_mg50_mcp.device_catalog import BLOCK_ALIASES, block_mapping_note
from nux_mg50_mcp.midi.backup import BLOCK_TYPES, CHAIN_SLOT_SIZE, TYPE_MASK, slot_label
from nux_mg50_mcp.midi.mg50_protocol import (
    CTRL_PAIRS,
    LIVE_BLOCK_CC,
    LIVE_LETTER_CC,
    LIVE_ON_CC,
    LIVE_PARAM_CC,
    LIVE_PRESET_CC,
    LIVE_SCENE_CC,
    panel_position,
)
from nux_mg50_mcp.midi.parallel import _exp_places
from nux_mg50_mcp.midi.pedal_tools import (
    GLOBAL_COMMANDS,
    GLOBAL_SETTINGS,
    _index,
    _live_target,
    _writable_controls,
)
from nux_mg50_mcp.midi.preset_builder import CTRL_OFFSETS, CTRL_SPECIAL, EXP_OFFSET, control_range

FIELDS = {
    "scene": {"value"},
    "ctrl": {"value"},
    "preset": {"value", "discard"},
    "block": {"block", "value"},
    "param": {"block", "key", "value"},
    "exp": {"value"},
    "brightness": {"key", "value"},
    "instrument": {"value"},
    "level": {"key", "value"},
    "mute": {"key", "value"},
    "save": {"value", "name", "scenes"},
}
OUTPUTS = {"phones": 20, "output": 22, "xlr": 24}
MUTES = {key: offset + 1 for key, offset in OUTPUTS.items()}


def console_mutes(record: bytes | None) -> tuple[bool, ...] | None:
    if record is None or len(record) != 59:
        return None
    values = tuple(record[i] for i in MUTES.values())
    return tuple(map(bool, values)) if max(values) <= 1 else None


def console_levels(record: bytes | None) -> tuple[int, ...] | None:
    if record is None or len(record) != 59:
        return None
    values = tuple(record[i] for i in OUTPUTS.values())
    return values if max(values) <= 100 else None


LIGHTS = ("lcd", "led")
LIGHT_RANGES = {
    key: GLOBAL_SETTINGS[setting][1:]
    for key, setting in zip(LIGHTS, ("lcd_brightness", "footswitch_brightness"), strict=True)
}


@dataclass(frozen=True)
class State:
    slot: int
    scene: int
    raw: dict[int, bytes]
    brightness: tuple[int, int] | None
    instrument: int | None
    levels: tuple[int, ...] | None = None
    mutes: tuple[bool, ...] | None = None


def observe(pedal: Any) -> State:
    """No mezclar escenas si el usuario pisa otro banco durante los nueve trozos."""
    for _ in range(3):
        position = panel_position(pedal.read_panel())
        raw = pedal.read_scenes(0, edit_buffer=True)
        brightness, instrument = pedal.read_panel_settings()
        if position == panel_position(pedal.read_panel()):
            return State(
                *position,
                raw,
                brightness,
                instrument,
                console_levels(getattr(pedal, "last_settings", None)),
                console_mutes(getattr(pedal, "last_settings", None)),
            )
    raise RuntimeError("El panel sigue cambiando")


def validate(command: Any) -> None:
    if not isinstance(command, dict) or not isinstance(command.get("op"), str):
        raise TypeError("Orden inválida")
    op = command["op"]
    if op not in FIELDS or set(command) != FIELDS[op] | {"op", "revision"}:
        raise ValueError("Orden desconocida")
    if not isinstance(command["revision"], str) or not command["revision"]:
        raise ValueError("Falta la lectura de referencia")
    for field in ("block", "key"):
        if field in command and (
            not isinstance(command[field], str) or not 1 <= len(command[field]) <= 64
        ):
            raise ValueError("Control inválido")
    value = command["value"]
    if op == "save":
        from visor_guardar import check

        check(command)
        return
    if op == "preset":
        if (
            type(command["discard"]) is not bool
            or not isinstance(value, str)
            or value != slot_label(_index(value))
        ):
            raise ValueError("Preset inválido")
    elif op == "ctrl":
        if not isinstance(value, str) or value not in CTRL_PAIRS:
            raise ValueError("Destino CTRL inválido")
    elif op in {"block", "mute"}:
        if type(value) is not bool:
            raise ValueError("Estado inválido")
        if op == "mute" and command["key"] not in MUTES:
            raise ValueError("Salida inválida")
    elif (
        type(value) is not int
        or not 0 <= value <= 127
        or (op == "scene" and value not in (1, 2, 3))
        or (op == "instrument" and value > 5)
    ):
        raise ValueError("Valor inválido")
    if op == "brightness" and (
        command["key"] not in LIGHT_RANGES or value > LIGHT_RANGES[command["key"]][1]
    ):
        raise ValueError("Brillo fuera de rango")
    if op == "level" and (command["key"] not in OUTPUTS or value > 100):
        raise ValueError("Salida o nivel inválido")


def target(state: State, command: dict[str, Any]) -> tuple[int, int, int, int]:
    """Calcular posición, CC, valor y byte de comprobación desde la lectura real."""
    data = state.raw[state.scene]
    op = command["op"]
    value = command["value"]
    if op == "exp":
        kind, model_id, i = data[EXP_OFFSET : EXP_OFFSET + 3]
        positions = _exp_places(data, kind, model_id)
        name = BLOCK_TYPES.get(kind & TYPE_MASK)
        if len(positions) != 1 or not name or positions[0] > 10:
            raise ValueError("EXP sin destino único compatible")
        name = BLOCK_ALIASES.get(name, name)
        pos = positions[0]
    else:
        name, _, pos, model_id = _live_target({state.scene: data}, command["block"])
    if block_mapping_note(name) or name in {"DIV", "MIX"}:
        raise ValueError("El bloque no tiene edición en vivo verificada")
    at = pos * CHAIN_SLOT_SIZE
    if op == "block":
        return pos, LIVE_ON_CC, int(value), at
    model, controls = _writable_controls(name, model_id, list(data[at + 3 : at + CHAIN_SLOT_SIZE]))
    if op == "param":
        if command["key"] not in controls:
            raise ValueError("El control no existe en el modelo activo")
        i = controls.index(command["key"])
    if i >= min(len(controls), CHAIN_SLOT_SIZE - 3) or (name == "IR" and i == 0):
        raise ValueError("Control no disponible en vivo")
    low, high = control_range(name, model, controls[i])
    if not low <= value <= high:
        raise ValueError(f"Rango permitido de {low} a {high}")
    return pos, LIVE_PARAM_CC + i, value, at + 3 + i


def execute(pedal: Any, state: State, command: dict[str, Any]) -> tuple[State, dict[str, Any]]:
    """Comprobar el destino actual y releer antes de declarar un cambio confirmado."""
    validate(command)
    op = command["op"]
    value = command["value"]
    if op == "save":
        return save(pedal, state, command)
    slot, scene = state.slot, state.scene
    expected = dict(state.raw)
    changes = []
    if op in {"brightness", "instrument", "level", "mute"}:
        brightness, instrument = pedal.read_panel_settings()
        if op in {"level", "mute"}:
            levels = console_levels(getattr(pedal, "last_settings", None))
            if levels is None or levels != state.levels:
                raise ValueError("Niveles sin confirmar o modificados en la pedalera")
            key = command["key"]
            i = list(OUTPUTS).index(key)
            mutes = console_mutes(pedal.last_settings)
            if mutes != state.mutes or (op == "mute" and mutes is None):
                raise ValueError("MUTE sin confirmar o modificado en la pedalera")
            expected_levels, expected_mutes = levels, mutes
            if op == "mute":
                # CC6 alterna, pero la interfaz pide un estado absoluto. Enviar solo una vez.
                if mutes[i] == value:
                    return state, {"ok": True}
                expected_mutes = (*mutes[:i], value, *mutes[i + 1 :])
                pedal.toggle_console_mute(GLOBAL_COMMANDS["mute_" + key][1])
            else:
                if levels[i] == value:
                    return state, {"ok": True}
                expected_levels = (*levels[:i], value, *levels[i + 1 :])
                pedal.send_console_level(GLOBAL_SETTINGS[key + "_volume"][0], value)
        elif op == "instrument":
            if instrument is None or instrument != state.instrument:
                raise ValueError("Instrumento sin confirmar o modificado en la pedalera")
            if value == instrument:
                return state, {"ok": True}
            pedal.select_input_trim(value)
        else:
            key = command["key"]
            i = LIGHTS.index(key)
            if brightness is None or brightness != state.brightness:
                raise ValueError("Brillo sin confirmar o modificado en la pedalera")
            if brightness[i] == value:
                return state, {"ok": True}
            pedal.send_brightness(LIGHT_RANGES[key][0] + value)
        limit = time.monotonic() + 0.5
        while True:
            current = observe(pedal)
            if op in {"level", "mute"}:
                values = current.mutes if op == "mute" else current.levels
                actual = values[i] if values is not None else None
                if actual == value and (
                    current.levels != expected_levels or current.mutes != expected_mutes
                ):
                    return current, {
                        "ok": False,
                        "message": "La lectura de la consola no coincide. Revisá niveles y MUTE.",
                    }
            elif op == "instrument":
                actual = current.instrument
            else:
                actual = current.brightness[i] if current.brightness is not None else None
            if actual == value:
                return current, {"ok": True}
            if time.monotonic() >= limit or actual is None:
                return current, {
                    "ok": False,
                    "message": "La MG-50Li no confirmó el ajuste. Revisá el canal MIDI 1.",
                }
            time.sleep(0.012)
    if op == "scene":
        scene = value
        if scene != state.scene:
            changes = [(LIVE_SCENE_CC, scene - 1)]
    elif op == "ctrl":
        at = CTRL_OFFSETS["footswitch"]
        changed = bytearray(state.raw[scene])
        if changed[at] not in {CTRL_SPECIAL[key] for key in CTRL_PAIRS}:
            raise ValueError("CTRL solo admite intercambiar TAP y SCENE")
        if changed[at] == CTRL_SPECIAL[value]:
            return state, {"ok": True}
        changed[at] = CTRL_SPECIAL[value]
        expected[scene] = bytes(changed)
    elif op == "preset":
        slot = _index(value)
        if slot != state.slot:
            stored = pedal.read_scenes(state.slot)
            if stored != state.raw and not command["discard"]:
                return state, {
                    "ok": False,
                    "dirty": True,
                    "message": "Hay cambios sin guardar en " + slot_label(state.slot),
                }
            expected = pedal.read_scenes(slot)
            if observe(pedal) != state:
                raise ValueError("Cambió el preset durante la comprobación")
            changes = [(LIVE_PRESET_CC, slot // 3), (LIVE_LETTER_CC, slot % 3)]
    else:
        pos, cc, v, at = target(state, command)
        if state.raw[scene][at] != v:
            changed = bytearray(state.raw[scene])
            changed[at] = v
            expected[scene] = bytes(changed)
            changes = [(LIVE_BLOCK_CC, pos), (cc, v)]
    if not changes and op != "ctrl":
        return state, {"ok": True}
    if panel_position(pedal.read_panel()) != (state.slot, state.scene):
        raise ValueError("Cambió la escena física antes del envío")
    if op == "ctrl":
        pedal.assign_footswitch(value)
    else:
        for cc, v in changes:
            pedal.send_cc(cc, v)
    limit = time.monotonic() + (0.75 if op == "preset" else 0.32)
    while True:
        current = observe(pedal)
        if (
            current.slot == slot
            and (op == "preset" or current.scene == scene)
            and current.raw == expected
        ):
            return current, {"ok": True}
        if time.monotonic() >= limit:
            return current, {
                "ok": False,
                "message": "La relectura difiere. Se muestra el estado físico.",
            }
        time.sleep(0.012)


def _now(pedal: Any, state: State) -> State:
    """El estado actual, o el anterior si la pedalera ya no responde."""
    try:
        return observe(pedal)
    except (RuntimeError, OSError, TimeoutError):
        return state


def save(pedal: Any, state: State, command: dict[str, Any]) -> tuple[State, dict[str, Any]]:
    """Escribir en el slot que suena la cadena editada en el visor, con respaldo previo del
    slot guardado y relectura. Después vuelve a cargar el preset para que suene lo guardado."""
    from visor_guardar import rebuild, reference_backup

    from nux_mg50_mcp.midi.pedal_tools import _new_backup_path
    from nux_mg50_mcp.midi.preset_builder import _write_verified

    index = _index(command["value"])
    if index != state.slot:
        raise ValueError("La pedalera está en otro preset. Volvé a leerla.")
    new = rebuild(state.raw, command, reference_backup())
    if observe(pedal) != state:
        raise ValueError("La pedalera cambió durante la preparación")
    stored = pedal.read_scenes(index)
    path = _new_backup_path("visor", command["value"])
    slot = command["value"]
    # Las escrituras esperan cada confirmación como las demás herramientas (3 s), no como
    # las lecturas rápidas del visor.
    quick, pedal.timeout = pedal.timeout, max(pedal.timeout, 3.0)
    try:
        try:
            after = _write_verified(pedal, index, stored, new, path)
        except RuntimeError as exc:
            return _now(pedal, state), {
                "ok": False,
                "saved": None,
                "backup": path.name,
                "message": str(exc),
            }
        if after != new:
            # Lo releído no es lo escrito: volver a escribir lo que había y no cargarlo.
            # _write_verified ya cerró el permiso de escritura: abrirlo solo para esto.
            pedal.allow_writes_to = index
            try:
                pedal.write_scenes(index, stored)
                restored = pedal.read_scenes(index) == stored
            except Exception:  # noqa: BLE001  el visor debe recibir la respuesta igual
                restored = False
            finally:
                pedal.allow_writes_to = None
            return _now(pedal, state), {
                "ok": False,
                "saved": False,
                "restored": restored,
                "backup": path.name,
                "message": (
                    f"La relectura de {slot} no coincide. "
                    + (
                        "Se restauró lo que había."
                        if restored
                        else f"Revisá el slot. Respaldo: {path.name}"
                    )
                ),
            }
    finally:
        pedal.timeout = quick
    # Volver a cargar el preset solo si la pedalera sigue en ese slot.
    current = observe(pedal)
    if current.slot == index:
        pedal.send_cc(LIVE_PRESET_CC, index // 3)
        pedal.send_cc(LIVE_LETTER_CC, index % 3)
        limit = time.monotonic() + 1.5
        current = observe(pedal)
        while current.raw != after and time.monotonic() < limit:
            time.sleep(0.05)
            current = observe(pedal)
    return current, {
        "ok": True,
        "saved": True,
        "backup": path.name,
        "message": f"Guardado en {slot}. Respaldo: {path.name}",
    }


class Commands:
    """Un pedido en espera como máximo. Ninguna repetición después de un corte."""

    def __init__(self) -> None:
        self.queue: Queue[tuple[float, dict[str, Any], Future[dict[str, Any]]]] = Queue(maxsize=1)

    def submit(self, command: dict[str, Any]) -> dict[str, Any]:
        try:
            validate(command)
        except ValueError as exc:
            # Los rechazos del guardado se explican en el visor; el resto sigue siendo un 400.
            if isinstance(command, dict) and command.get("op") == "save":
                return {"ok": False, "message": str(exc)}
            raise
        reply: Future[dict[str, Any]] = Future()
        try:
            self.queue.put_nowait((time.monotonic() + 0.5, command, reply))
            return reply.result(timeout=15 if command["op"] == "save" else 2)
        except Full:
            return {"ok": False, "message": "Hay un cambio en curso"}
        except TimeoutError:
            reply.cancel()
            return {"ok": False, "message": "Sin confirmación USB. Revisá la pedalera."}

    def process(self, pedal: Any, state: State, revision: str) -> State:
        try:
            deadline, command, reply = self.queue.get_nowait()
        except Empty:
            return state
        if not reply.set_running_or_notify_cancel():
            return state
        if time.monotonic() > deadline or command["revision"] != revision:
            reply.set_result({"ok": False, "message": "La pedalera cambió. Revisá la selección."})
            return state
        try:
            current, result = execute(pedal, state, command)
        except ValueError as exc:
            reply.set_result({"ok": False, "message": str(exc)})
            return state
        except (RuntimeError, SystemError, OSError):
            reply.set_result({"ok": False, "message": "No se confirmó el cambio en la pedalera"})
            raise
        reply.set_result(result)
        return current
