"""Readable report of the backup folder, day by day, rebuilt after every automatic backup.

``reporte_respaldos.html`` (and ``.md``) in NUX_BACKUP_DIR says, newest day first:

- each complete full backup (``full_01A-99C_*.json``) and what changed in the pedal
  since the previous one, slot by slot (same wording as ``cambios_*.md``);
- each write made by the MCP tools that day (the ``write_``, ``params_``, ``restore_``...
  files every write leaves with what the slot held before).

It is rebuilt from the files each time, so it never drifts from what is on disk.
Reads files only; nothing is sent to the pedal.
"""

from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path
from typing import Any

MAX_BACKUPS = 40
MAX_WRITE_DAYS = 30
FULL = re.compile(r"^full_01A-99C_(\d{8})-(\d{6})_\d\d\.json$")
WRITE = re.compile(r"^([a-z-]+)_(\d\d[ABC]|U\d{1,3})_(\d{8})-(\d{6})_\d\d\.json$")
ACTIONS = {
    "write": "preset escrito",
    "params": "valores cambiados",
    "restore": "restaurado desde respaldo",
    "rename": "renombrado",
    "copy": "preset copiado aquí",
    "model": "modelo cambiado",
    "exp": "EXP asignado",
    "ctrl": "CTRL asignado",
    "clear": "slot vaciado",
    "move": "preset movido",
    "swap": "presets intercambiados",
    "setblock": "bloque encendido/apagado",
    "ir": "IR de usuario cargado",
}
HTML_NAME = "reporte_respaldos.html"
MD_NAME = "reporte_respaldos.md"


def _day(date: str) -> str:
    return f"{date[:4]}-{date[4:6]}-{date[6:]}"


def _hour(clock: str) -> str:
    return f"{clock[:2]}:{clock[2:4]}"


def _minutes(a: str, b: str) -> float:
    """Minutes between two YYYYmmddHHMMSS stamps."""
    fmt = "%Y%m%d%H%M%S"
    return abs(time.mktime(time.strptime(b, fmt)) - time.mktime(time.strptime(a, fmt))) / 60


def _write_line(w: dict[str, Any]) -> tuple[str, str]:
    when = w["time"] if w["until"] == w["time"] else f"{w['time']} a {w['until']}"
    slots = ", ".join(w["slots"])
    extra = f" ({w['count']} escrituras)" if w["count"] > len(w["slots"]) else ""
    return when, f"{w['action']}: {slots}{extra}"


def _load_full(path: Path) -> dict[str, Any] | None:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(saved, dict) or saved.get("complete") is not True:
        return None
    slots = saved.get("slots")
    return slots if isinstance(slots, dict) else None


def _slot_changes(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    from .auto_backup import slot_changes
    from .pedal_tools import _index

    changed = []
    for slot in sorted(set(before) & set(after), key=_index):
        a, b = before[slot], after[slot]
        if not isinstance(a, dict) or not isinstance(b, dict):
            continue
        if a.get("name") == b.get("name") and a.get("scene_bytes") == b.get("scene_bytes"):
            continue
        try:
            lines = slot_changes(slot, a, b)
        except (KeyError, ValueError, TypeError) as exc:
            lines = [f"no se pudo leer el detalle ({exc})"]
        changed.append({"slot": slot, "name": b.get("name") or "", "lines": lines})
    return changed


def build_report(folder: Path | None = None) -> dict[str, Any]:
    """Report data from the files in the backup folder (see the module docstring)."""
    from .pedal_tools import backup_dir
    from .preset_builder import EMPTY_NAME

    folder = folder or backup_dir(create=False)
    fulls = []
    writes: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in folder.iterdir():
            if m := FULL.match(path.name):
                try:
                    time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
                except ValueError:
                    continue
                fulls.append((m.group(1) + m.group(2), path))
            elif m := WRITE.match(path.name):
                action, slot, date, clock = m.groups()
                try:
                    time.strptime(date + clock, "%Y%m%d%H%M%S")
                except ValueError:
                    continue  # not a name the MCP makes; skip it
                writes.append(
                    {
                        "day": _day(date),
                        "time": _hour(clock),
                        "stamp": date + clock,
                        "slot": slot,
                        "action": ACTIONS.get(action, action),
                        "file": path.name,
                    }
                )
    fulls.sort()
    fulls = fulls[-(MAX_BACKUPS + 1) :]
    backups: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    previous_name = None
    latest: dict[str, Any] | None = None
    for stamp, path in fulls:
        slots = _load_full(path)
        if slots is None:
            continue
        entry: dict[str, Any] = {
            "day": _day(stamp[:8]),
            "time": _hour(stamp[8:]),
            "stamp": stamp,
            "file": path.name,
            "compared_with": previous_name,
            "changes": None if previous is None else _slot_changes(previous, slots),
        }
        used = sum(1 for v in slots.values() if isinstance(v, dict) and v.get("name") != EMPTY_NAME)
        latest = {"file": path.name, "day": entry["day"], "time": entry["time"],
                  "used": used, "empty": len(slots) - used}  # fmt: skip
        backups.append(entry)
        previous, previous_name = slots, path.name
    # the oldest file is only the baseline for the next one when there are more than
    # MAX_BACKUPS; leave it out of the list then
    if len(fulls) > MAX_BACKUPS and backups and backups[0]["changes"] is None:
        backups = backups[1:]
    oldest = backups[0]["stamp"] if backups else None
    if oldest:
        writes = [w for w in writes if w["stamp"] >= oldest[:8] + "000000"]
    write_days = sorted({w["day"] for w in writes}, reverse=True)[:MAX_WRITE_DAYS]
    writes = [w for w in writes if w["day"] in write_days]
    days: dict[str, dict[str, Any]] = {}
    for item in backups:
        days.setdefault(item["day"], {"day": item["day"], "backups": [], "writes": []})
        days[item["day"]]["backups"].append(item)
    for item in sorted(writes, key=lambda w: (w["stamp"], w["file"])):
        day = days.setdefault(item["day"], {"day": item["day"], "backups": [], "writes": []})
        last = day["writes"][-1] if day["writes"] else None
        # a run of the same action a few minutes apart (31 presets written in a row,
        # a level pass over 40 slots) reads better as one line
        if (
            last
            and last["action"] == item["action"]
            and _minutes(last["last"], item["stamp"]) <= 10
        ):
            if item["slot"] not in last["slots"]:
                last["slots"].append(item["slot"])
            last["count"] += 1
            last["last"] = item["stamp"]
            last["until"] = item["time"]
            continue
        day["writes"].append(
            {"time": item["time"], "until": item["time"], "last": item["stamp"],
             "stamp": item["stamp"],
             "action": item["action"], "slots": [item["slot"]], "count": 1}
        )  # fmt: skip
    return {
        "folder": str(folder),
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "latest": latest,
        "days": [days[d] for d in sorted(days, reverse=True)],
    }


def _backup_summary(item: dict[str, Any]) -> str:
    if item["changes"] is None:
        return "primer respaldo completo de la lista"
    if not item["changes"]:
        return "sin cambios"
    n = len(item["changes"])
    return "1 slot cambió" if n == 1 else f"{n} slots cambiaron"


def _timeline(day: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """A day's backups and writes in the order they happened."""
    events = [("backup", b) for b in day["backups"]] + [("write", w) for w in day["writes"]]
    return sorted(events, key=lambda kv: kv[1]["stamp"])


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# Reporte de respaldos MG-50Li", ""]
    latest = report["latest"]
    if latest:
        lines.append(
            f"Último respaldo completo: {latest['day']} {latest['time']} "
            f"(`{latest['file']}`), {latest['used']} presets usados, {latest['empty']} vacíos."
        )
    else:
        lines.append("Todavía no hay respaldos completos.")
    lines += [f"Generado: {report['generated']}.", ""]
    for day in report["days"]:
        lines += [f"## {day['day']}", ""]
        for kind, item in _timeline(day):
            if kind == "write":
                lines.append("- {} MCP, {}".format(*_write_line(item)))
                continue
            lines.append(f"- {item['time']} respaldo: {_backup_summary(item)}")
            for change in item["changes"] or []:
                lines.append(f"  - **{change['slot']} {change['name']}**")
                lines += [f"    - {line}" for line in change["lines"]]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


STYLE = """
body{font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;background:#f6f5f2;color:#1d1d1f}
main{max-width:860px;margin:0 auto;padding:24px 20px 60px}
h1{font-size:22px;margin:0 0 4px}
.top{color:#555;margin:0 0 20px}
section{background:#fff;border:1px solid #e3e1dc;border-radius:10px;padding:14px 18px;margin:0 0 14px}
h2{font-size:17px;margin:0 0 8px}
.row{display:flex;gap:10px;align-items:baseline;margin:6px 0}
.t{font-variant-numeric:tabular-nums;color:#666;min-width:44px}
.tag{font-size:12px;padding:1px 8px;border-radius:999px;background:#eceae5;color:#444}
.tag.c{background:#fde8c8;color:#7a4a00}
.tag.w{background:#dbe8fb;color:#1d4d8f}
ul{margin:4px 0 8px 54px;padding:0}
li{margin:2px 0}
.slot{font-weight:600}
.empty{color:#777}
"""


def render_html(report: dict[str, Any]) -> str:
    e = html.escape
    parts = [
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>Reporte de respaldos MG-50Li</title>",
        f"<style>{STYLE}</style></head><body><main>",
        "<h1>Reporte de respaldos MG-50Li</h1>",
    ]
    latest = report["latest"]
    if latest:
        top = (
            f"Último respaldo completo: {e(latest['day'])} {e(latest['time'])}, "
            f"{latest['used']} presets usados, {latest['empty']} vacíos. "
            f"Generado {e(report['generated'])}."
        )
    else:
        top = "Todavía no hay respaldos completos."
    parts.append(f"<p class='top'>{top}</p>")
    if not report["days"]:
        parts.append("<p class='empty'>Nada que mostrar aún.</p>")
    for day in report["days"]:
        parts.append(f"<section><h2>{e(day['day'])}</h2>")
        for event, item in _timeline(day):
            if event == "write":
                when, what = _write_line(item)
                parts.append(
                    f"<div class='row'><span class='t'>{e(when)}</span>"
                    f"<span class='tag w'>MCP</span><span>{e(what)}</span></div>"
                )
                continue
            kind = "c" if item["changes"] else ""
            parts.append(
                f"<div class='row'><span class='t'>{e(item['time'])}</span>"
                f"<span class='tag {kind}'>respaldo</span>"
                f"<span>{e(_backup_summary(item))}</span></div>"
            )
            if item["changes"]:
                parts.append("<ul>")
                for change in item["changes"]:
                    inner = "".join(f"<li>{e(line)}</li>" for line in change["lines"])
                    parts.append(
                        f"<li><span class='slot'>{e(change['slot'])} {e(change['name'])}</span>"
                        f"<ul style='margin-left:18px'>{inner}</ul></li>"
                    )
                parts.append("</ul>")
        parts.append("</section>")
    parts.append("</main></body></html>")
    return "\n".join(parts) + "\n"


def write_report(folder: str | Path | None = None) -> dict[str, Any]:
    """Rebuild reporte_respaldos.html and .md in the backup folder."""
    from .pedal_tools import backup_dir

    base = Path(folder) if folder else backup_dir()
    report = build_report(base)
    (base / HTML_NAME).write_text(render_html(report), "utf-8", newline="\n")
    (base / MD_NAME).write_text(render_markdown(report), "utf-8", newline="\n")
    backups = sum(len(d["backups"]) for d in report["days"])
    writes = sum(w["count"] for d in report["days"] for w in d["writes"])
    return {
        "html": str(base / HTML_NAME),
        "markdown": str(base / MD_NAME),
        "days": len(report["days"]),
        "backups": backups,
        "writes": writes,
        "latest": report["latest"],
    }
