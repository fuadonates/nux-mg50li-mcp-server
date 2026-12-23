"""Genera una copia del visor con una instantánea de un respaldo completo del MCP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from nux_mg50_mcp.midi.backup import BLOCK_TYPES, TYPE_MASK, slot_label
from nux_mg50_mcp.midi.drift import _scenes_from_entry
from nux_mg50_mcp.midi.mg50_protocol import _describe_scenes
from nux_mg50_mcp.midi.pedal_tools import CTRL_NAMES, _assignments, _controls, readable_chain
from nux_mg50_mcp.midi.preset_builder import (
    CTRL_OFFSETS,
    EXP2_OFFSET,
    EXP_OFFSET,
    PRESET_VOLUME_OFFSET,
    ROW_B_FIRST,
    preset_volume_level,
)

DIST = Path(__file__).resolve().parents[1] / "visor-3d" / "dist"
MARKER = "<!--LOCAL-LIBRARY-->"
# Bytes que la pedalera muestra en páginas propias y el catálogo del MCP no nombra. En
# un AMP de modelado los 8 primeros bytes son el preamp; siguen la válvula de potencia
# (0 EL84, 1 EL34, 2 6V6, 3 6L6, 4 estado sólido), BIAS o CUT y LEVEL. Comprobado con el
# respaldo completo del 20/12/2026 (cada modelo usa la válvula del equipo original) y
# con la pantalla de 90B. MOD y DLY guardan la subdivisión (SUB D.) tras sus controles.
POWER_AMP_AT = 8
# Modelos sin subdivisión: en el respaldo ese byte vale 0 siempre (Detune, Harmonist, Pan)
# o es otro control (Stereo Delay, de 40 a 69).
NO_SUB_D = {"Detune", "Harmonist", "Pan", "Stereo Delay"}


def extra_params(entry: dict[str, Any], item: dict[str, Any]) -> dict[str, int]:
    raw = entry.get("params_raw") or []
    block, model = item["block"], str(item["model"])
    if block == "AMP" and not model.startswith("IMG ") and len(raw) > POWER_AMP_AT + 2:
        power, bias, level = raw[POWER_AMP_AT : POWER_AMP_AT + 3]
        return {"power amp": power, "bias": bias, "level": level}
    params = item["params"]
    if block in ("MOD", "DLY") and params and model not in NO_SUB_D and len(raw) > len(params):
        return {"sub d.": raw[len(params)]}
    return {}


def scene_data(chain: list[dict[str, Any]], exp: str | None) -> dict[str, Any]:
    """Conserva fila e instancia. La fila B también puede continuar una cadena en serie."""
    a, b = [], []
    for entry, item in zip(chain, readable_chain(chain), strict=True):
        block = item["block"]
        fx = {
            "id": block if entry["instance"] == 1 else block + str(entry["instance"]),
            "pos": entry["position"],
            "block": block,
            "model": item["model"],
            "on": item["on"],
            "params": {**item["params"], **extra_params(entry, item)},
        }
        if item.get("warning"):
            fx["warning"] = item["warning"]
        # El lector numera desde 1 y el constructor desde 0.
        row = a if entry["position"] - 1 < ROW_B_FIRST else b
        row.append(fx)
    return {"a": a, "b": b, "target": exp or "Sin asignar"}


def assignment_cells(data: bytes) -> list[list[str]]:
    """Conservar ambas entradas externas e índices de instancia sin partir nombres."""

    def target(value: int) -> str:
        if value in CTRL_NAMES:
            return CTRL_NAMES[value] or "----"
        name = BLOCK_TYPES.get(value & TYPE_MASK)
        return f"{name}{(value >> 5) + 1}" if name else "?"

    def exp(offset: int) -> list[str]:
        kind, model, key = data[offset : offset + 3]
        if kind in (0, 15):
            return ["----"] * 3
        block = BLOCK_TYPES.get(kind & TYPE_MASK)
        if not block:
            return ["?"] * 3
        name, controls = _controls(block, model, [])
        param = controls[key] if key < len(controls) and not name.startswith("IMG ") else "?"
        return [target(kind), "----" if block == "IR" else name, param]

    return [
        exp(EXP_OFFSET),
        exp(EXP2_OFFSET),
        [target(data[CTRL_OFFSETS[k]]) for k in ("external1", "external2")],
        [target(data[CTRL_OFFSETS["footswitch"]])],
    ]


TEMPO_OFFSET = 291


def read_patch(raw: dict[int, bytes], index: int) -> dict[str, Any]:
    """La misma proyección para el respaldo y la lectura temporal."""
    preset = _describe_scenes(index, raw)
    scenes = []
    for n in (1, 2, 3):
        controls = _assignments(raw[n])
        scene = scene_data(preset["chain"][n], controls["exp"])
        ctrl = controls["ctrl"]
        instance = (raw[n][CTRL_OFFSETS["footswitch"]] >> 5) + 1
        scene["ctrl"] = f"{ctrl}{instance}" if ctrl and instance > 1 else ctrl
        scene["assignments"] = assignment_cells(raw[n])
        scene["volume"] = preset_volume_level(raw[n][PRESET_VOLUME_OFFSET])
        scenes.append(scene)
    patch = {"slot": slot_label(index), "name": preset["name"], "scenes": scenes}
    # Tempo del preset en BPM, igual en las tres escenas (sesión guiada del 21/12/2026:
    # TAP a 73 BPM dejó 73 en el byte 291 de cada escena).
    tempo = raw[1][TEMPO_OFFSET]
    if 30 <= tempo <= 250:
        patch["tempo"] = tempo
    return patch


def library(backup: dict[str, Any]) -> list[dict[str, Any]]:
    slots = backup.get("slots")
    if (
        backup.get("kind") != "full"
        or backup.get("complete") is not True
        or not isinstance(slots, dict)
    ):
        raise ValueError("Se necesita un respaldo completo del MCP de 01A a 99C.")
    result = []
    for index in range(297):
        slot = slot_label(index)
        saved = slots.get(slot)
        raw = _scenes_from_entry(saved) if isinstance(saved, dict) else None
        if raw is None:
            raise ValueError(f"Faltan datos o escenas válidas en {slot}.")
        result.append(read_patch(raw, index))
    return result


def compare_library(
    data: list[dict[str, Any]], slots: dict[str, Any], reference: Any, folder: Path
) -> list[str]:
    """Comparar la instantánea elegida, sin buscar respaldos más nuevos ni elegir versiones."""
    from nux_mg50_mcp.midi.drift import _load_specs, compare_presets
    from nux_mg50_mcp.midi.pedal_tools import TEMPLATE_SLOT, _index, _readable_preset
    from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, build_scenes

    if not folder.is_dir():
        raise ValueError("Falta la carpeta de especificaciones.")
    patches = {patch["slot"]: patch for patch in data}
    skipped = []
    for name, spec in _load_specs(folder):
        try:
            index = _index(str(spec["slot"]))
        except (ValueError, KeyError):
            skipped.append(name)
            continue
        key = slot_label(index)
        if key not in patches:
            continue
        patch = patches[key]
        version: dict[str, Any] = {"file": name}
        patch.setdefault("versions", []).append(version)
        if patch["name"] == EMPTY_NAME:
            version["error"] = "Posición vacía en el respaldo."
            continue
        raw = _scenes_from_entry(slots[key])
        if raw is None:
            raise ValueError(f"Faltan escenas en {key}.")
        try:
            built = build_scenes(spec, reference, TEMPLATE_SLOT)
            want = _readable_preset(index, built["scenes"])
        except (ValueError, KeyError, TypeError, RuntimeError, AttributeError, IndexError):
            version["error"] = "No se pudo construir esta especificación. Revisá el archivo."
            skipped.append(name)
            continue
        have = _readable_preset(index, raw)
        version["changes"] = compare_presets(want, have)["changes"]
        version["warnings"] = list(
            dict.fromkeys(
                [*built.get("warnings", []), *want.get("warnings", []), *have.get("warnings", [])]
            )
        )
    if not any(p.get("versions") for p in data):
        raise ValueError("No se encontraron especificaciones con una posición válida.")
    return skipped


def embed(template: str, data: list[dict[str, Any]]) -> str:
    if template.count(MARKER) != 1:
        raise ValueError("Volvé a compilar el visor base con npm run build.")
    # Los nombres de usuario son texto, incluso si contienen el cierre de una etiqueta.
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace(
        MARKER, f'<script type="application/json" id="backup-data">{payload}</script>'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("respaldo", type=Path)
    parser.add_argument(
        "--referencia",
        type=Path,
        help="Exportación .mg50AllPreset para comparar las tres escenas con las specs.",
    )
    parser.add_argument("--specs", type=Path, help="Carpeta de especificaciones para --referencia.")
    args = parser.parse_args()
    if args.specs and not args.referencia:
        parser.error("--specs requiere --referencia")
    target = DIST / "MG-50Li-respaldo.html"
    try:
        if args.respaldo.resolve() == target.resolve():
            raise ValueError("El destino debe ser distinto del respaldo.")
        backup = json.loads(args.respaldo.read_text(encoding="utf-8-sig"))
        if not isinstance(backup, dict):
            raise TypeError("Se esperaba el JSON de respaldo del MCP.")
        data = library(backup)
        template = (DIST / "MG-50Li.html").read_text(encoding="utf-8")
        if args.referencia:
            from nux_mg50_mcp.midi.backup import load_backup
            from nux_mg50_mcp.midi.setlist import specs_dir

            if args.referencia.resolve() == target.resolve():
                raise ValueError("El destino debe ser distinto de la referencia.")
            if 'id="comparison"' not in template:
                raise ValueError("Volvé a compilar el visor con npm run build.")
            skipped = compare_library(
                data, backup["slots"], load_backup(args.referencia), args.specs or specs_dir()
            )
            for file in skipped:
                print(f"No se pudo comparar {file}")
            print(f"{sum(bool(p.get('versions')) for p in data)} posiciones con especificación")
            # Identificar el origen sin incluir la ruta privada ni los bytes del respaldo.
            template = template.replace(
                MARKER,
                MARKER
                + '<script id="backup-name" type="application/json">'
                + json.dumps(args.respaldo.name).replace("<", r"\u003c")
                + "</script>",
            )
        html = embed(template, data)
        target.write_text(html, encoding="utf-8")
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{target} · {len(data)} posiciones · {3 * len(data)} escenas")


if __name__ == "__main__":
    main()
