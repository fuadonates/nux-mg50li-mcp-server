"""Preset library: one readable Markdown file per preset, meant to live in git.

``nux-mg50 library`` (or the ``nux_preset_library`` tool) takes the newest copy of each
slot from the full backups in NUX_BACKUP_DIR (or one backup file) and writes, into the
library folder (default ``presets/biblioteca`` of the repository, or NUX_LIBRARY_DIR):

- ``<slot>.md`` per used preset: name, CTRL, EXP, and per scene a table with every
  block, its model, on/off and values, plus the raw bytes of the three scenes (enough
  to rebuild the preset);
- ``README.md``: index of every preset in the library;
- ``HISTORIAL.md``: one entry per run that changed something (new, changed or removed
  presets, with what changed), newest first.

The files hold no dates or source names, so running it twice on the same pedal
contents changes nothing and git only shows real changes. It reads files only;
nothing is sent to the pedal.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

SCENE_SIZE = 343
HISTORY = "HISTORIAL.md"
INDEX = "README.md"
SLOT_FILE = re.compile(r"^(\d\d[ABC])\.md$")
MAX_HISTORY_LINES = 30


def library_dir() -> Path:
    env = os.environ.get("NUX_LIBRARY_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / "presets" / "biblioteca"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _cell(value: Any) -> str:
    return str(value).replace("|", "/").replace("\n", " ")


def preset_markdown(preset: dict[str, Any], scenes: dict[int, bytes]) -> str:
    """The library file for one preset (deterministic: same bytes, same text)."""
    lines = [f"# {preset['slot']} {preset['name']}", ""]
    lines.append(f"- CTRL: {preset.get('ctrl') or 'nada'}")
    lines.append(f"- EXP: {preset.get('exp') or 'nada'}")
    if preset.get("ctrl_external"):
        lines.append(f"- CTRL externo: {', '.join(preset['ctrl_external'])}")
    for warning in preset.get("warnings") or []:
        lines.append(f"- Aviso: {warning}")
    for n, chain in sorted(preset["scenes"].items(), key=lambda kv: int(kv[0])):
        lines += ["", f"## Escena {n}", ""]
        volume = (preset.get("preset_volume_db") or {}).get(str(n))
        if volume is not None:
            lines += [f"- Volumen del preset: {volume:+d} dB", ""]
        if not chain:
            lines.append("Cadena vacía.")
            continue
        lines += ["| Bloque | Modelo | Estado | Valores |", "|---|---|---|---|"]
        for b in chain:
            values = ", ".join(f"{k} {v}" for k, v in b.get("params", {}).items())
            raw = b.get("params_raw")
            if raw and not values:
                values = "bytes " + " ".join(str(x) for x in raw)
            state = "on" if b["on"] else "off"
            lines.append(
                f"| {_cell(b['block'])} | {_cell(b['model'])} | {state} | {_cell(values)} |"
            )
    lines += ["", "<details><summary>Bytes de las 3 escenas (para reconstruir)</summary>", ""]
    for n in (1, 2, 3):
        lines += [f"Escena {n}:", "", "```", scenes[n].hex(), "```", ""]
    lines.append("</details>")
    return "\n".join(lines) + "\n"


def _scene_bytes(entry: Any) -> dict[int, bytes] | None:
    if not isinstance(entry, dict):
        return None
    hexed = entry.get("scene_bytes") or {}
    if not isinstance(hexed, dict):
        return None
    try:
        scenes = {n: bytes.fromhex(str(hexed.get(str(n)) or hexed.get(n) or "")) for n in (1, 2, 3)}
    except ValueError:
        return None
    if any(len(s) != SCENE_SIZE for s in scenes.values()):
        return None
    return scenes


def _summary_line(preset: dict[str, Any]) -> str:
    """Scene 1 chain, short: 'NG, Muff Fuzz, Class A30, ...' (blocks that are on)."""
    chain = preset["scenes"].get(1) or preset["scenes"].get("1") or []
    return ", ".join(b["model"] for b in chain if b["on"]) or "sin bloques encendidos"


def _old_name(text: str) -> str:
    first = text.split("\n", 1)[0]
    parts = first.removeprefix("# ").split(" ", 1)
    return parts[1] if len(parts) > 1 else ""


def _changed_lines(slot: str, old: str, new_scenes: dict[int, bytes]) -> list[str]:
    """What changed in a slot, read from the bytes kept in the old library file."""
    from .auto_backup import slot_changes

    found = re.findall(r"```\n([0-9a-f]+)\n```", old)
    if len(found) != 3:
        return ["cambió (el archivo anterior no tenía bytes legibles)"]
    before = {"scene_bytes": {str(n): h for n, h in zip((1, 2, 3), found, strict=True)}}
    after = {"scene_bytes": {str(n): d.hex() for n, d in new_scenes.items()}}
    try:
        return slot_changes(slot, before, after)
    except (KeyError, ValueError, TypeError) as exc:
        return [f"cambió (sin detalle: {exc})"]


def write_library(
    first: str = "01A",
    last: str = "99C",
    backup_file: str | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Bring the library folder up to date with the backups. Returns what changed."""
    from .pedal_tools import _index, _latest_full_backup, _load_backup_file, _readable_preset
    from .preset_builder import EMPTY_NAME

    start, end = _index(first), _index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    if backup_file:
        slots, sources = _load_backup_file(backup_file), [backup_file]
    else:
        sources, slots = _latest_full_backup()
    folder = Path(out_dir) if out_dir else library_dir()
    folder.mkdir(parents=True, exist_ok=True)

    wanted: dict[str, tuple[dict[str, Any], dict[int, bytes]]] = {}
    read_slots: set[str] = set()
    for label in slots:
        try:
            index = _index(label)
        except ValueError:
            continue
        if not start <= index <= end:
            continue
        scenes = _scene_bytes(slots[label])
        if scenes is None:
            continue
        read_slots.add(label)
        preset = _readable_preset(index, scenes)
        if preset["name"] != EMPTY_NAME:
            wanted[label] = (preset, scenes)

    existing = {
        m.group(1): p for p in folder.iterdir() if (m := SLOT_FILE.match(p.name)) and p.is_file()
    }
    added, changed, removed = [], [], []
    history: list[str] = []
    for label in sorted(wanted, key=_index):
        preset, scenes = wanted[label]
        text = preset_markdown(preset, scenes)
        path = folder / f"{label}.md"
        old = path.read_text("utf-8") if path.exists() else None
        if old == text:
            continue
        path.write_text(text, "utf-8", newline="\n")
        if old is None:
            added.append(label)
            history.append(f"- {label} {preset['name']}: nuevo en la biblioteca")
            continue
        changed.append(label)
        details = _changed_lines(label, old, scenes)
        old_name = _old_name(old)
        title = f"{old_name} -> {preset['name']}" if old_name != preset["name"] else preset["name"]
        history.append(f"- {label} {title}:")
        history += [f"  - {line}" for line in details]
    # a slot read as empty in the backups leaves the library; slots outside the range
    # (or not in any backup) are kept as they are
    for label in sorted(set(existing) - set(wanted), key=_index):
        if label in read_slots:
            name = _old_name(existing[label].read_text("utf-8"))
            existing[label].unlink()
            removed.append(label)
            history.append(f"- {label} {name}: borrado de la pedalera")

    if not existing and added and not changed and not removed:
        history = [
            f"- Primera versión: {_plural(len(added), 'preset', 'presets')} ({added[0]} a {added[-1]})"
        ]
    index_text = _index_markdown(folder)
    index_path = folder / INDEX
    if not index_path.exists() or index_path.read_text("utf-8") != index_text:
        index_path.write_text(index_text, "utf-8", newline="\n")
    if history:
        _add_history(folder / HISTORY, history, sources, added, changed, removed)
    return {
        "folder": str(folder),
        "sources": sources,
        "presets": len(wanted),
        "added": added,
        "changed": changed,
        "removed": removed,
        "unchanged": not history,
    }


def _index_markdown(folder: Path) -> str:
    rows = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        m = SLOT_FILE.match(path.name)
        if not m:
            continue
        text = path.read_text("utf-8")
        name = _old_name(text)
        chain = re.search(r"## Escena 1\n\n\| Bloque.*?\n\|---.*?\n((?:\|.*\n)+)", text)
        models = []
        if chain:
            for row in chain.group(1).splitlines():
                cells = [c.strip() for c in row.strip("|").split("|")]
                if len(cells) >= 3 and cells[2] == "on":
                    models.append(cells[1])
        rows.append(f"| [{m.group(1)}]({path.name}) | {_cell(name)} | {', '.join(models)} |")
    lines = [
        "# Biblioteca de presets MG-50Li",
        "",
        "Un archivo por preset, generado desde los respaldos con `nux-mg50 library`.",
        "El historial de cambios está en [HISTORIAL.md](HISTORIAL.md) y en `git log` de",
        "cada archivo. No se edita a mano: se regenera.",
        "",
        f"{_plural(len(rows), 'preset', 'presets')}.",
        "",
        "| Slot | Nombre | Escena 1 (bloques encendidos) |",
        "|---|---|---|",
        *rows,
    ]
    return "\n".join(lines) + "\n"


def _source_time(sources: list[str]) -> str:
    """When the newest source backup was read ("2026-12-13 15:31"); now if unknown."""
    import json

    from .pedal_tools import backup_dir

    try:
        saved = json.loads((backup_dir(create=False) / sources[0]).read_text("utf-8"))
        return str(saved["read_at"]).replace("T", " ")[:16]
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return time.strftime("%Y-%m-%d %H:%M")


def _add_history(
    path: Path,
    entry: list[str],
    sources: list[str],
    added: list[str],
    changed: list[str],
    removed: list[str],
) -> None:
    head = "# Historial de la biblioteca"
    old = path.read_text("utf-8") if path.exists() else head + "\n"
    body = old[len(head) :].lstrip("\n") if old.startswith(head) else old
    counts = (
        f"{_plural(len(added), 'nuevo', 'nuevos')}, "
        f"{_plural(len(changed), 'cambiado', 'cambiados')}, "
        f"{_plural(len(removed), 'borrado', 'borrados')}"
    )
    if len(entry) > MAX_HISTORY_LINES:
        entry = [*entry[:MAX_HISTORY_LINES], f"- ... y {len(entry) - MAX_HISTORY_LINES} líneas más"]
    block = [
        f"## {_source_time(sources)} ({counts})",
        "",
        f"Desde: {', '.join(f'`{s}`' for s in sources)}",
        "",
        *entry,
        "",
    ]
    text = "\n".join([head, "", *block]) + ("\n" + body if body.strip() else "")
    path.write_text(text, "utf-8", newline="\n")
