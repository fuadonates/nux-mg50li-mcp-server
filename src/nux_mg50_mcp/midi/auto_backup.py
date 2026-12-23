"""Back up the whole pedal every time it is plugged in, and say what changed.

``nux-mg50 auto-backup --watch`` polls the MIDI ports. When the MG-50Li appears (it was
not there on the previous poll, or the watcher just started), it waits a few seconds
for the pedal to settle, runs the same full backup as ``nux_pedal_backup_compare``
(read requests only, about 7 s) and writes a readable report of what changed since the
previous complete full backup: ``cambios_<fecha>.md`` next to the backups, and rebuilds
the day-by-day ``reporte_respaldos.html`` (see backup_report.py). It never
writes to the pedal. If NUX Audio holds the ports, it waits and tries again.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

MAX_LINES_PER_SLOT = 25


def _scenes(saved: dict[str, Any]) -> dict[int, bytes]:
    raw = saved.get("scene_bytes") or {}
    return {int(n): bytes.fromhex(h) for n, h in raw.items()}


def _block_label(block: dict[str, Any]) -> str:
    return f"{block['block']} {block['model']}"


def _chain_change(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> str:
    """'se agregó NG Noise Gate' when blocks were only added or removed (order of the
    rest kept); the whole chain before and after otherwise."""
    old = [_block_label(x) for x in before]
    new = [_block_label(x) for x in after]
    added = [x for x in new if x not in old]
    gone = [x for x in old if x not in new]
    kept_old = [x for x in old if x in new]
    kept_new = [x for x in new if x in old]
    if (
        0 < len(added) + len(gone) <= 3
        and kept_old == kept_new
        and len(set(old)) == len(old)
        and len(set(new)) == len(new)
    ):
        if len(added) == len(gone) == 1 and old.index(gone[0]) == new.index(added[0]):
            a, b = gone[0].split(" ", 1), added[0].split(" ", 1)
            if a[0] == b[0] and len(a) == len(b) == 2:  # same block, other model
                return f"{a[0]} {a[1]} -> {b[1]}"
        parts = []
        if added:
            verb = "se agregó" if len(added) == 1 else "se agregaron"
            parts.append(f"{verb} {', '.join(added)}")
        if gone:
            verb = "se quitó" if len(gone) == 1 else "se quitaron"
            parts.append(f"{verb} {', '.join(gone)}")
        return "; ".join(parts)
    return f"{', '.join(old) or 'vacía'} -> {', '.join(new) or 'vacía'}"


def _merge_scenes(lines: list[str]) -> list[str]:
    """'escena 1, X', 'escena 2, X', 'escena 3, X' -> 'escenas 1, 2 y 3, X'."""
    import re

    scenes_of: dict[str, list[str]] = {}
    order: list[str] = []
    for line in lines:
        m = re.match(r"escena (\d), (.*)$", line)
        key = m.group(2) if m else line
        if key not in scenes_of:
            scenes_of[key] = []
            order.append(key)
        if m and m.group(1) not in scenes_of[key]:
            scenes_of[key].append(m.group(1))
    out = []
    for key in order:
        found = scenes_of[key]
        if not found:
            out.append(key)
        elif len(found) == 1:
            out.append(f"escena {found[0]}, {key}")
        else:
            out.append(f"escenas {', '.join(found[:-1])} y {found[-1]}, {key}")
    return out


def slot_changes(slot: str, before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Readable lines saying what changed in one slot between two backups."""
    from .backup import slot_index
    from .pedal_tools import _readable_preset
    from .preset_builder import EMPTY_NAME

    index = slot_index(slot)
    a, b = _readable_preset(index, _scenes(before)), _readable_preset(index, _scenes(after))
    if a["name"] != b["name"]:
        if a["name"] == EMPTY_NAME:
            return [f"nuevo preset: {b['name']}"]
        if b["name"] == EMPTY_NAME:
            return [f"borrado (era {a['name']})"]
    lines = []
    if a["name"] != b["name"]:
        lines.append(f"nombre: {a['name']} -> {b['name']}")
    for key, label in (("ctrl", "CTRL"), ("exp", "EXP")):
        if a.get(key) != b.get(key):
            lines.append(f"{label}: {a.get(key) or 'nada'} -> {b.get(key) or 'nada'}")
    for n in sorted(b["scenes"]):
        ca, cb = a["scenes"].get(n, []), b["scenes"][n]
        if [_block_label(x) for x in ca] != [_block_label(x) for x in cb]:
            lines.append(f"escena {n}, cadena: {_chain_change(ca, cb)}")
            continue
        for x, y in zip(ca, cb, strict=True):
            where = f"escena {n}, {x['block']}"
            if x["on"] != y["on"]:
                lines.append(
                    f"{where}: {'on' if x['on'] else 'off'} -> {'on' if y['on'] else 'off'}"
                )
            for k, v in y.get("params", {}).items():
                if x.get("params", {}).get(k) != v:
                    lines.append(f"{where} {k}: {x.get('params', {}).get(k)} -> {v}")
            if x.get("params_raw") != y.get("params_raw") and "params_raw" in y:
                lines.append(f"{where}: bytes {x.get('params_raw')} -> {y['params_raw']}")
    lines = _merge_scenes(lines)
    if not lines:
        lines.append("cambiaron bytes que el lector no nombra")
    if len(lines) > MAX_LINES_PER_SLOT:
        lines = [*lines[:MAX_LINES_PER_SLOT], f"... y {len(lines) - MAX_LINES_PER_SLOT} más"]
    return lines


def report(result: dict[str, Any]) -> str:
    """Markdown for a backup_and_compare result."""
    from .pedal_tools import _load_backup_file

    stamp = time.strftime("%Y-%m-%d %H:%M")
    head = [f"# Respaldo automático {stamp}", ""]
    head.append(f"Archivo: `{result['file']}` (slots leídos: {result['slots_read']}, "
                f"usados: {result['used']}, vacíos: {result['empty']}).")  # fmt: skip
    if not result.get("complete"):
        head.append(f"Ojo: respaldo incompleto ({result.get('error')}).")
    previous = result.get("compared_with")
    if not previous:
        return "\n".join([*head, "", "Primer respaldo completo: no hay con qué comparar.", ""])
    head.append(f"Comparado con: `{previous}`.")
    changed = result.get("changed")
    if changed is None:
        return "\n".join([*head, "", f"No se pudo comparar: {result.get('compare_error')}", ""])
    if not changed:
        return "\n".join([*head, "", "Sin cambios desde el respaldo anterior.", ""])
    old, new = _load_backup_file(previous), _load_backup_file(result["file"])
    body = ["", f"## {len(changed)} slots cambiaron", ""]
    for item in changed:
        slot = item["slot"]
        body.append(f"### {slot} {item.get('name_b') or ''}".rstrip())
        try:
            details = slot_changes(slot, old[slot], new[slot])
        except (KeyError, ValueError, TypeError) as exc:
            details = [f"no se pudo leer el detalle ({exc})"]
        body += [f"- {line}" for line in details] + [""]
    return "\n".join(head + body)


def run_once(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Full backup now plus a cambios_*.md report. Returns the backup result and the
    report's path."""
    from .pedal_tools import _check_ports, backup_and_compare, backup_dir

    _check_ports()
    result = backup_and_compare(_rtmidi_module=_rtmidi_module)
    folder = backup_dir()
    path = folder / f"cambios_{time.strftime('%Y%m%d-%H%M%S')}.md"
    path.write_text(report(result), encoding="utf-8")
    out = {**result, "report": str(path)}
    try:  # the day-by-day report must never cost a backup
        from .backup_report import write_report

        out["daily_report"] = write_report(folder)["html"]
    except Exception as exc:  # noqa: BLE001
        out["daily_report_error"] = str(exc)
    return out


def pedal_present() -> bool:
    from .ports import list_ports

    try:
        found = list_ports()
    except Exception:  # noqa: BLE001 - rtmidi raises SystemError subclasses; just poll again
        return False
    return bool(found.get("nux_input") and found.get("nux_output"))


def watch(
    interval: float = 15.0,
    settle: float = 5.0,
    log: Callable[[str], None] = print,
    _present: Callable[[], bool] = pedal_present,
    _run: Callable[[], dict[str, Any]] = run_once,
    _sleep: Callable[[float], None] = time.sleep,
    _max_polls: int | None = None,
) -> None:
    """Poll for the pedal; back it up once per connection. Runs until stopped."""
    done = False  # backed up completely during this connection
    last_error = None
    polls = 0
    while _max_polls is None or polls < _max_polls:
        polls += 1
        try:
            present = _present()
        except Exception:  # noqa: BLE001 - the watcher must outlive driver hiccups
            present = False
        if not present:
            if done:
                log("pedalera desconectada")
            done, last_error = False, None
        elif not done:
            _sleep(settle)
            try:
                result = _run()
            except Exception as exc:  # noqa: BLE001 - read only; log it and try again
                if str(exc) != last_error:  # NUX Audio open, port busy... log it once
                    log(f"respaldo pendiente: {exc}")
                last_error = str(exc)
            else:
                changed = result.get("changed")
                count = "?" if changed is None else len(changed)
                log(f"respaldo {result['file']}: {count} slots cambiaron; {result['report']}")
                done = result.get("complete", True) is True
                last_error = None
        _sleep(interval)


def log_to(path: Path) -> Callable[[str], None]:
    def write(line: str) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")

    return write
