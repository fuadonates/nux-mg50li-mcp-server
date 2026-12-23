"""Batch leveling through REAMP with a LUFS history.

Calls levels.match_levels once per slot (one at a time, like the MCP tool) for a list
or a range of slots, and keeps every run in NUX_BACKUP_DIR/nivelacion: an append-only
historial.json and a Markdown report per run with the before/after loudness, the live
adjustments that were tried, the nux_pedal_set_params proposals and the LUFS values of
the earlier runs per slot and scene. Nothing is written to the pedal unless apply=True,
which saves each proposal with pedal_tools.set_params (backup and read-back verify).
The pedal must be in REAMP mode with NUX Audio closed; needs the "levels" extra.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def expand_slots(tokens: list[str]) -> list[str]:
    """Slots from tokens like ``91C`` or an inclusive range ``89C-91A``, in order and
    without repeats. A range also covers the A/B/C banks between its ends."""
    from .backup import slot_label
    from .pedal_tools import _index

    out: list[str] = []
    for token in tokens:
        text = str(token).strip()
        if "-" in text:
            left, _, right = text.partition("-")
            if not left or not right or "-" in right:
                raise ValueError(f"slot range {token!r} is not like 89C-91A")
            start, end = _index(left), _index(right)
            if start > end:
                raise ValueError(f"slot range {token!r} goes backwards")
            labels = [slot_label(i) for i in range(start, end + 1)]
        else:
            labels = [slot_label(_index(text))]
        for label in labels:
            if label not in out:
                out.append(label)
    return out


def leveling_dir(out_dir: str | None = None) -> Path:
    from .pedal_tools import backup_dir

    path = Path(out_dir) if out_dir else backup_dir() / "nivelacion"
    path.mkdir(parents=True, exist_ok=True)
    return path


def parse_targets(value: Any) -> dict[str, dict[int, float]] | None:
    """Per-slot/scene LUFS targets from a mapping, a JSON string or a JSON file.

    Accepted shapes::

        {"91C": {"1": -20, "2": -21, "3": -18}, "92A": -21}
        {"91C:2": -21}

    A number applies to all three scenes of that slot; a scene mapping only overrides
    the scenes it names (the others keep the global --target). Slots are normalized
    to labels like 91C (ranges like 83A-90C are expanded)."""
    from .backup import slot_label
    from .pedal_tools import _index

    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("targets must be a non-empty JSON object")
        path = Path(raw)
        if path.is_file():
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ValueError(f"cannot read targets file {raw}: {exc}") from exc
        else:
            try:
                value = json.loads(raw)
            except ValueError as exc:
                raise ValueError(
                    f"targets must be a JSON object or an existing JSON file: {exc}"
                ) from exc
    if not isinstance(value, dict) or not value:
        raise ValueError('targets must be a non-empty JSON object like {"91C": {"2": -21}}')
    out: dict[str, dict[int, float]] = {}
    for raw_key, raw_value in value.items():
        key = str(raw_key).strip()
        if ":" in key:
            slot_token, _, scene_token = key.partition(":")
            try:
                labels_one = expand_slots([slot_token])
            except ValueError as exc:
                raise ValueError(f"invalid targets slot {slot_token!r}: {exc}") from exc
            if len(labels_one) != 1:
                raise ValueError(f"targets slot {slot_token!r} must be a single slot")
            scene_text = scene_token.strip().upper().removeprefix("S")
            if scene_text not in {"1", "2", "3"}:
                raise ValueError(f"targets scene {scene_token!r} must be 1, 2 or 3")
            if isinstance(raw_value, bool) or not isinstance(raw_value, int | float):
                raise ValueError(f"target for {key!r} must be a number")
            if not -40 <= raw_value <= -6:
                raise ValueError("targets must be between -40 and -6 LUFS")
            out.setdefault(labels_one[0], {})[int(scene_text)] = float(raw_value)
            continue
        try:
            labels = expand_slots([key])
        except ValueError as exc:
            raise ValueError(f"invalid targets slot {key!r}: {exc}") from exc
        if isinstance(raw_value, bool):
            raise ValueError(  # noqa: TRY004
                f"target for {key!r} must be a number or a scene map"
            )
        if isinstance(raw_value, int | float):
            if not -40 <= raw_value <= -6:
                raise ValueError("targets must be between -40 and -6 LUFS")
            for label in labels:
                out.setdefault(label, {}).update({scene: float(raw_value) for scene in (1, 2, 3)})
        elif isinstance(raw_value, dict) and raw_value:
            for scene_key, number in raw_value.items():
                scene_text = str(scene_key).strip().upper().removeprefix("S")
                if scene_text not in {"1", "2", "3"}:
                    raise ValueError(f"targets scene {scene_key!r} for {key!r} must be 1, 2 or 3")
                if isinstance(number, bool) or not isinstance(number, int | float):
                    raise ValueError(  # noqa: TRY004
                        f"target for {key!r} scene {scene_key!r} must be a number"
                    )
                if not -40 <= number <= -6:
                    raise ValueError("targets must be between -40 and -6 LUFS")
                for label in labels:
                    out.setdefault(label, {})[int(scene_text)] = float(number)
        else:
            raise ValueError(
                f'target for {key!r} must be a number -40..-6 or a scene map like {{"1": -20}}'
            )
    # Validate labels eagerly (also catches numbers out of the slot range).
    for label in out:
        slot_label(_index(label))
    return out


def _read_history(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"runs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"runs": []}
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        return {"runs": []}
    return data


def _write_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _lufs_text(value: Any) -> str:
    return "—" if value is None else f"{value:.1f}"


def render_markdown(run: dict[str, Any], history: dict[str, Any]) -> str:
    """A readable report of one leveling run, with the history per slot and scene."""
    objective = f"Objetivo: {run['target_lufs']} LUFS"
    if run.get("targets"):
        parts = []
        for slot, scene_targets in run["targets"].items():
            for scene, value in scene_targets.items():
                parts.append(f"{slot} S{scene} {value:g}")
        if parts:
            objective = f"Objetivo base: {run['target_lufs']} LUFS; por escena: " + ", ".join(parts)
    lines = [
        f"# Nivelación de presets — {run['id']}",
        "",
        (
            f"Fecha: {run['at']}. {objective} "
            f"(±{run['tolerance']}). Señal seca: {run['di']}. "
            f"Escenas: {', '.join(str(n) for n in run['scenes'])}. Estado: {run['status']}."
        ),
        "",
        "| Slot | Preset | Escena | Objetivo | Antes | Después | Ajuste | Nota |",
        "|---|---|---|---|---|---|---|---|",
    ]
    rows = 0
    for m in run["measurements"]:
        rows += 1
        after = m.get("new_lufs", m.get("lufs"))
        scene_target = (run.get("targets") or {}).get(m["slot"], {}).get(str(m["scene"]))
        if scene_target is None:
            scene_target = m.get("target_lufs", run["target_lufs"])
        lines.append(
            f"| {m['slot']} | {m['name']} | S{m['scene']} | "
            f"{_lufs_text(scene_target)} | {_lufs_text(m.get('lufs'))} | "
            f"{_lufs_text(after)} | {'; '.join(m.get('changed', [])) or '—'} | "
            f"{m.get('note', '')} |"
        )
    if not rows:
        lines.append("| — | — | — | — | — | — | — | sin mediciones |")
    if run.get("errors"):
        lines += ["", "## Errores", ""]
        lines += [f"- {e['slot']}: {e['error']}" for e in run["errors"]]
    lines += ["", "## Propuestas (nux_pedal_set_params)", ""]
    if run["proposals"]:
        for p in run["proposals"]:
            changes = ", ".join(
                f"{c['block']} {c['param']} -> {c['value']} (escena {c.get('scenes')})"
                for c in p["changes"]
            )
            lines.append(f"- {p['slot']} {p['expect_name']}: {changes}")
    else:
        lines.append("Sin propuestas: todo quedó dentro de la tolerancia o no se pudo mover.")
    if run.get("applied"):
        lines += ["", "## Aplicado a la pedalera", ""]
        for a in run["applied"]:
            lines.append(
                f"- {a['slot']}: verificado={a.get('verified')}, respaldo={a.get('backup')}"
            )
    elif run.get("saved") is False:
        lines += ["", "No se guardó nada en la pedalera."]
    by: dict[tuple[str, int], list[str]] = {}
    for previous in history.get("runs", []):
        for m in previous.get("measurements", []):
            if m.get("lufs") is None:
                continue
            by.setdefault((m["slot"], m["scene"]), []).append(
                f"{previous.get('id', '?')}: {m['lufs']:.1f}"
            )
    lines += ["", "## Historial (LUFS antes de cada corrida)", ""]
    if by:
        lines += ["| Slot | Escena | Corridas |", "|---|---|---|"]
        for (slot, scene), values in sorted(by.items()):
            lines.append(f"| {slot} | S{scene} | {'; '.join(values)} |")
    else:
        lines.append("Sin mediciones previas.")
    if not run.get("applied"):
        lines += [
            "",
            (
                "Los cambios en vivo no se guardan: aplica las propuestas con "
                "nux_pedal_set_params (o repite con --apply) después de tu OK."
            ),
        ]
    return "\n".join(lines) + "\n"


def run_leveling(
    slots: list[str],
    target: float = -20.0,
    tolerance: float = 1.0,
    scenes: list[int] | None = None,
    di_file: str | None = None,
    device: str | None = None,
    apply: bool = False,
    out_dir: str | None = None,
    targets: Any = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Level each slot of ``slots`` (labels or ranges like "89C-91A") one at a time with
    levels.match_levels, append the run to historial.json and write its Markdown report.
    With apply=True the proposals are saved with pedal_tools.set_params (which backs up
    and verifies each slot)."""
    from . import levels, pedal_tools

    labels = expand_slots(slots)
    if not labels:
        raise ValueError("give at least one slot (e.g. 91C, or a range 83A-99C)")
    scenes = [1, 2, 3] if scenes is None else scenes
    if not scenes or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes):
        raise ValueError("scenes must be a non-empty list of 1, 2 or 3")
    if not -40 <= target <= -6:
        raise ValueError("target must be between -40 and -6 LUFS")
    if tolerance < 0:
        raise ValueError("tolerance must be 0 or more")
    parsed_targets = parse_targets(targets)
    folder = leveling_dir(out_dir)
    base = time.strftime("%Y%m%d-%H%M%S")
    stamp, n = base, 1
    while (folder / f"nivelacion_{stamp}.md").exists():
        n += 1
        stamp = f"{base}-{n:02d}"
    run: dict[str, Any] = {
        "id": stamp,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "target_lufs": target,
        "targets": {
            label: {str(scene): value for scene, value in sorted(parsed_targets[label].items())}
            for label in labels
            if parsed_targets and label in parsed_targets
        },
        "tolerance": tolerance,
        "di": di_file or "synthetic riff",
        "scenes": list(scenes),
        "slots": labels,
        "status": "ok",
        "measurements": [],
        "proposals": [],
        "applied": [],
        "errors": [],
    }
    for label in labels:
        try:
            out = levels.match_levels(
                [label],
                target,
                tolerance,
                scenes,
                di_file,
                device,
                targets=parsed_targets.get(label) if parsed_targets else None,
                _rtmidi_module=_rtmidi_module,
                _play=_play,
            )
        except (RuntimeError, OSError, ValueError) as exc:
            run["errors"].append({"slot": label, "error": str(exc)})
            run["status"] = "aborted"
            break
        run["measurements"].extend(out.get("measurements", []))
        run["proposals"].extend(out.get("proposals", []))
    if apply and run["proposals"] and run["status"] == "ok":
        for proposal in run["proposals"]:
            try:
                result = pedal_tools.set_params(
                    proposal["slot"],
                    proposal["expect_name"],
                    proposal["changes"],
                    _rtmidi_module=_rtmidi_module,
                )
            except (RuntimeError, OSError, ValueError) as exc:
                run["errors"].append({"slot": proposal["slot"], "error": str(exc)})
                run["status"] = "apply_failed"
                break
            run["applied"].append(
                {
                    "slot": proposal["slot"],
                    "verified": result.get("verified"),
                    "backup": result.get("backup"),
                }
            )
    run["saved"] = bool(run["applied"]) and run["status"] == "ok"
    history_path = folder / "historial.json"
    history = _read_history(history_path)
    history["runs"].append(run)
    _write_text(history_path, json.dumps(history, ensure_ascii=False, indent=1))
    report_path = folder / f"nivelacion_{stamp}.md"
    _write_text(report_path, render_markdown(run, history))
    return {
        "run_id": stamp,
        "status": run["status"],
        "report": str(report_path),
        "history": str(history_path),
        "target_lufs": target,
        "targets": run["targets"],
        "tolerance": tolerance,
        "di": run["di"],
        "scenes": list(scenes),
        "slots": labels,
        "measurements": run["measurements"],
        "proposals": run["proposals"],
        "applied": run["applied"],
        "errors": run["errors"],
        "saved": run["saved"],
        "note": "live matching does not save; proposals are written only with --apply "
        "(or nux_pedal_set_params after the user's OK)",
    }
