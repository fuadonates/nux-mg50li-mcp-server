"""Health check of stored presets, from the full backups (never touches the pedal).

Flags settings that make a preset misbehave on stage: S/R switched on (without a loop
connected it cuts the sound), switched-on blocks that do nothing or nearly mute the
signal, volume knobs at the extremes, scenes with no amp and no cab, CTRL or EXP
pointing at a block the preset does not have, repeated names and copies of the same
preset. It only reports; fixes go through nux_pedal_set_params / set_block after the
user's OK.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

# Controls that set how much of a block reaches the output, per block. At 0 the block
# is switched on but adds nothing (or mutes the signal, for EFX).
WET_CONTROLS = {"DLY": ("level", "mix"), "RVB": ("level", "mix"), "MOD": ("mix", "level")}
OUTPUT_CONTROLS = {"EFX": ("volume", "level", "output", "vol")}
# Volume knobs whose extremes usually mean clipping (high) or a hole in the set (low).
VOLUME_KNOBS = {"AMP": ("master", "volume"), "IR": ("level",)}
HIGH, LOW = 92, 8
EFX_MUTED = 5

SEVERITY_ORDER = {"alta": 0, "media": 1, "baja": 2}


def _finding(
    slot: str, name: str, severity: str, code: str, message: str, scene: int | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {"slot": slot, "name": name, "severity": severity, "code": code}
    if scene is not None:
        out["scene"] = scene
    out["message"] = message
    return out


def _first(params: dict[str, int], wanted: tuple[str, ...]) -> tuple[str, int] | None:
    from .preset_builder import _norm

    normalized = {_norm(k): (k, v) for k, v in params.items()}
    for want in wanted:
        if want in normalized:
            return normalized[want]
    return None


def check_preset(preset: dict[str, Any], scenes: dict[int, bytes]) -> list[dict[str, Any]]:
    """Findings for one readable preset (see pedal_tools._readable_preset)."""
    slot, name = preset["slot"], preset["name"]
    out: list[dict[str, Any]] = []
    present: set[str] = set()
    for scene_key, chain in preset["scenes"].items():
        scene = int(scene_key)
        on = [b for b in chain if b["on"]]
        present.update(b["block"] for b in chain)
        for b in on:
            block, params = b["block"], b.get("params", {})
            if block == "S/R":
                out.append(_finding(slot, name, "alta", "send_return_on",
                                    "S/R encendido: sin un loop conectado corta el sonido",
                                    scene))  # fmt: skip
            if block in WET_CONTROLS and (hit := _first(params, WET_CONTROLS[block])):
                control, value = hit
                if value == 0:
                    out.append(_finding(slot, name, "baja", "block_does_nothing",
                                        f"{block} {b['model']} encendido con {control} 0: "
                                        "no se oye", scene))  # fmt: skip
            if block in OUTPUT_CONTROLS and (hit := _first(params, OUTPUT_CONTROLS[block])):
                control, value = hit
                if value <= EFX_MUTED:
                    out.append(_finding(slot, name, "alta", "efx_muted",
                                        f"EFX {b['model']} encendido con {control} {value}: "
                                        "casi no deja pasar señal", scene))  # fmt: skip
            if block in VOLUME_KNOBS and (hit := _first(params, VOLUME_KNOBS[block])):
                control, value = hit
                if value >= HIGH:
                    out.append(_finding(slot, name, "media", "volume_high",
                                        f"{block} {control} en {value}: puede saturar o "
                                        "saltar de volumen frente a los demás", scene))  # fmt: skip
                elif value <= LOW:
                    out.append(_finding(slot, name, "media", "volume_low",
                                        f"{block} {control} en {value}: muy bajo frente a "
                                        "los demás", scene))  # fmt: skip
        blocks_on = {b["block"] for b in on}
        if not on:
            out.append(_finding(slot, name, "media", "scene_all_off",
                                "todos los bloques apagados", scene))  # fmt: skip
        elif not blocks_on & {"AMP", "IR"}:
            out.append(_finding(slot, name, "baja", "no_amp_no_cab",
                                "sin AMP ni IR encendidos: suena directo, sin amplificador",
                                scene))  # fmt: skip
    if len(scenes) == 3 and scenes[1] == scenes[2] == scenes[3]:
        out.append(_finding(slot, name, "baja", "scenes_identical",
                            "las 3 escenas son iguales: cambiar de escena no hace nada"))  # fmt: skip
    for label, target in (("CTRL", preset.get("ctrl")), ("EXP", preset.get("exp"))):
        if not target or target in ("TAP", "SCENE"):
            continue
        words = target.split()
        block = " ".join(words[:2]) if words[0] == "type" else words[0]
        if block not in present:
            out.append(_finding(slot, name, "media", f"{label.lower()}_missing_block",
                                f"{label} apunta a {target}, que no está en la cadena"))  # fmt: skip
    return out


def _content_key(scenes: dict[int, bytes]) -> bytes:
    """The preset's bytes without its name, to find copies under other names."""
    from .preset_builder import NAME_FIELD, NAME_OFFSET

    key = bytearray()
    for n in sorted(scenes):
        data = bytearray(scenes[n])
        data[NAME_OFFSET : NAME_OFFSET + NAME_FIELD] = bytes(NAME_FIELD)
        key += data
    return bytes(key)


def check_slots(slots: dict[str, Any], first: str = "01A", last: str = "99C") -> dict[str, Any]:
    """Findings for every used slot from ``first`` to ``last`` in ``slots`` ({label:
    {"name", "scene_bytes"}} as the full backups hold them)."""
    from .backup import slot_index, slot_label
    from .pedal_tools import _readable_preset
    from .preset_builder import EMPTY_NAME

    start, end = slot_index(first), slot_index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    findings: list[dict[str, Any]] = []
    names: dict[str, list[str]] = defaultdict(list)
    copies: dict[bytes, list[str]] = defaultdict(list)
    checked, unreadable = 0, []
    for index in range(start, end + 1):
        label = slot_label(index)
        entry = slots.get(label)
        if not isinstance(entry, dict) or entry.get("name") == EMPTY_NAME:
            continue
        try:
            scenes = {int(k): bytes.fromhex(v) for k, v in entry["scene_bytes"].items()}
            preset = _readable_preset(index, scenes)
        except (KeyError, ValueError, TypeError, AttributeError):
            unreadable.append(label)
            continue
        if preset["name"] == EMPTY_NAME:
            continue
        checked += 1
        findings += check_preset(preset, scenes)
        names[preset["name"].upper()].append(label)
        copies[_content_key(scenes)].append(label)
    copied = {frozenset(labels) for labels in copies.values() if len(labels) > 1}
    for name, labels in names.items():
        if len(labels) > 1 and frozenset(labels) not in copied:
            findings.append(
                _finding(
                    ", ".join(labels),
                    name,
                    "baja",
                    "duplicate_name",
                    f"el nombre {name!r} se repite en {len(labels)} slots",
                )
            )
    for labels in copies.values():
        if len(labels) > 1:
            findings.append(
                _finding(
                    ", ".join(labels),
                    slots[labels[0]].get("name", ""),
                    "baja",
                    "identical_presets",
                    "presets idénticos salvo el nombre: uno de esos slots se puede "
                    "usar para otra cosa",
                )
            )
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["slot"], f.get("scene", 0)))
    by_severity = {s: sum(f["severity"] == s for f in findings) for s in SEVERITY_ORDER}
    return {
        "range": f"{slot_label(start)}-{slot_label(end)}",
        "presets_checked": checked,
        "unreadable": unreadable,
        "by_severity": by_severity,
        "findings": findings,
    }


def health_report(
    first: str = "01A", last: str = "99C", backup_file: str | None = None
) -> dict[str, Any]:
    """Check the used presets in a range, from ``backup_file`` or the newest copy of
    each slot in the full backups. Reads files only."""
    from .pedal_tools import _latest_full_backup, _load_backup_file

    if backup_file:
        sources, slots = [backup_file], _load_backup_file(backup_file)
    else:
        sources, slots = _latest_full_backup()
    return {"sources": sources, **check_slots(slots, first, last)}


def report_markdown(result: dict[str, Any]) -> str:
    """The health report as Markdown, most serious first."""
    lines = [
        f"# Revisión de presets {result['range']}",
        "",
        f"Presets revisados: {result['presets_checked']}. "
        + ", ".join(f"{s}: {n}" for s, n in result["by_severity"].items())
        + ".",
        f"Fuente: {', '.join(result.get('sources', []))}.",
    ]
    if result.get("unreadable"):
        lines.append(f"Sin poder leer: {', '.join(result['unreadable'])}.")
    current = None
    copies = [f for f in result["findings"] if f["code"] == "identical_presets"]
    for f in result["findings"]:
        if f["code"] == "identical_presets":
            continue
        if f["severity"] != current:
            current = f["severity"]
            lines += ["", f"## Prioridad {current}", ""]
        scene = f" escena {f['scene']}" if "scene" in f else ""
        lines.append(f"- {f['slot']} {f['name']}{scene}: {f['message']}")
    if copies:
        lines += [
            "",
            "## Presets repetidos",
            "",
            (
                f"{len(copies)} grupos de presets idénticos salvo el nombre. En cada grupo "
                "basta uno; los demás slots se pueden usar para presets nuevos."
            ),
            "",
        ]
        lines += [f"- {f['slot']} ({f['name']})" for f in copies]
    if not result["findings"]:
        lines += ["", "Sin observaciones."]
    return "\n".join(lines) + "\n"
