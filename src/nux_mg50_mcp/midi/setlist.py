"""Setlist by song: which preset and scene each part of each song uses, in order.

Reads files only (backups and preset specs); nothing is sent to the pedal. A setlist
looks like::

    {
      "title": "Ensayo viernes",
      "date": "2026-12-20",
      "songs": [
        {"title": "Only Shallow", "preset": "95B", "preset_name": "MBV ONLY SHALLOW", "bpm": 126,
         "notes": "afinar medio tono abajo",
         "sections": [{"name": "Intro", "scene": 3},
                      {"name": "Verso", "scene": 1, "note": "EXP a la mitad", "bars": 16}]}
      ]
    }

Only ``title`` and ``preset`` are required per song. ``bars`` (section length) is only
used by the REAPER project (reaper_project.py). What each preset and scene does
comes from the newest full backups in NUX_BACKUP_DIR (what the pedal really holds) or,
when there is none, from the preset specs in the repository (presets/specs or
NUX_SPECS_DIR).
"""

from __future__ import annotations

import html
import json
import os
import re
import time
from pathlib import Path
from typing import Any

MAX_SONGS = 60
MAX_SECTIONS = 20
TEST_SLOT = "89C"
SOURCES = ("auto", "backup", "specs")


def specs_dir() -> Path:
    env = os.environ.get("NUX_SPECS_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / "presets" / "specs"


def _slot(value: Any) -> str:
    from .backup import slot_label
    from .pedal_tools import _index

    return slot_label(_index(str(value).strip().upper()))


def _text(value: Any, field: str, limit: int = 120) -> str:
    if value is None:
        return ""
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        raise ValueError(f"{field} must be text")  # noqa: TRY004
    text = " ".join(str(value).split())
    if len(text) > limit:
        raise ValueError(f"{field} is longer than {limit} characters")
    return text


def validate_setlist(setlist: Any) -> dict[str, Any]:
    """Checked copy of a setlist (see the module docstring). Raises ValueError."""
    if not isinstance(setlist, dict):
        raise ValueError('the setlist must be an object with "songs"')  # noqa: TRY004
    songs = setlist.get("songs")
    if not isinstance(songs, list) or not 0 < len(songs) <= MAX_SONGS:
        raise ValueError(f'"songs" must list 1..{MAX_SONGS} songs')
    out_songs = []
    for n, song in enumerate(songs, 1):
        where = f"song {n}"
        if not isinstance(song, dict):
            raise ValueError(f"{where} must be an object")  # noqa: TRY004
        title = _text(song.get("title"), f"{where} title")
        if not title:
            raise ValueError(f"{where} needs a title")
        if "preset" not in song:
            raise ValueError(f"{where} ({title}) needs a preset slot like 95B")
        try:
            slot = _slot(song["preset"])
        except ValueError as exc:
            raise ValueError(f"{where} ({title}): {exc}") from exc
        bpm = song.get("bpm")
        if bpm is not None:
            if isinstance(bpm, bool) or not isinstance(bpm, int | float) or not 20 <= bpm <= 300:
                raise ValueError(f"{where} ({title}): bpm must be a number 20..300")
            bpm = round(float(bpm), 1)
            bpm = int(bpm) if bpm.is_integer() else bpm
        sections = song.get("sections") or []
        if not isinstance(sections, list) or len(sections) > MAX_SECTIONS:
            raise ValueError(f"{where} ({title}): sections must be a list of 0..{MAX_SECTIONS}")
        out_sections = []
        for m, section in enumerate(sections, 1):
            if not isinstance(section, dict):
                raise ValueError(f"{where} ({title}) section {m} must be an object")  # noqa: TRY004
            scene = section.get("scene")
            if isinstance(scene, str) and re.fullmatch(r"[sS]?[123]", scene.strip()):
                scene = int(scene.strip()[-1])
            if type(scene) is not int or scene not in (1, 2, 3):
                raise ValueError(f"{where} ({title}) section {m}: scene must be 1, 2 or 3")
            bars = section.get("bars")
            if bars is not None and (type(bars) is not int or not 1 <= bars <= 256):
                raise ValueError(f"{where} ({title}) section {m}: bars must be 1..256")
            out_sections.append(
                {
                    "name": _text(section.get("name"), "section name", 40) or f"Parte {m}",
                    "scene": scene,
                    "note": _text(section.get("note"), "section note"),
                    "bars": bars,
                }
            )
        out_songs.append(
            {
                "title": title,
                "preset": slot,
                "preset_name": _text(song.get("preset_name"), f"{where} preset_name", 16),
                "bpm": bpm,
                "key": _text(song.get("key"), f"{where} key", 20),
                "notes": _text(song.get("notes"), f"{where} notes", 300),
                "sections": out_sections,
            }
        )
    return {
        "title": _text(setlist.get("title"), "title", 80) or "Setlist",
        "date": _text(setlist.get("date"), "date", 40),
        "notes": _text(setlist.get("notes"), "notes", 300),
        "songs": out_songs,
    }


# --- what each preset does -------------------------------------------------------


def _changes(base: dict[str, Any], other: dict[str, Any]) -> list[str]:
    """Readable differences of a scene's chain against the base chain."""
    out = []
    for block, item in other.items():
        ref = base.get(block)
        if ref is None:
            continue
        if item["model"] != ref["model"]:
            out.append(f"{block} {ref['model']} pasa a {item['model']}")
            continue
        for control, value in item["params"].items():
            before = ref["params"].get(control)
            if before is not None and before != value:
                out.append(f"{item['model']} {control} {before} a {value}")
    return out


def _scene_summary(base: dict[str, Any], scene: dict[str, Any]) -> dict[str, Any]:
    return {
        "off": [item["model"] for item in scene.values() if not item["on"]],
        "on": [
            item["model"]
            for block, item in scene.items()
            if item["on"] and block in base and not base[block]["on"]
        ],
        "changes": _changes(base, scene),
    }


def _chain_label(block: str, model: str) -> str:
    if block == "NG":
        return "NG"
    if block in ("IR", "IR2"):
        return f"IR {model}"
    return model


def _keyed(chain: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Blocks by name; a second copy of a block (branch B of a parallel preset) is
    AMP2, IR2..., as preset_builder names them."""
    out: dict[str, dict[str, Any]] = {}
    for item in chain:
        key, n = item["block"], 1
        while key in out:
            n += 1
            key = f"{item['block']}{n}"
        out[key] = item
    return out


def _from_backup(slot: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    from .pedal_tools import _index, _readable_preset
    from .preset_builder import EMPTY_NAME

    hexed = entry.get("scene_bytes") or {}
    try:
        scenes = {n: bytes.fromhex(str(hexed.get(str(n)) or hexed.get(n) or "")) for n in (1, 2, 3)}
    except ValueError:
        return None
    if any(len(s) != 343 for s in scenes.values()):
        return None
    preset = _readable_preset(_index(slot), scenes)
    if preset["name"] == EMPTY_NAME:
        return {"slot": slot, "name": EMPTY_NAME, "empty": True}
    by_scene = {n: _keyed(chain) for n, chain in preset["scenes"].items()}
    s1 = by_scene[1]
    scenes_out = {}
    for n in (1, 2, 3):
        summary = _scene_summary(s1, by_scene[n])
        if n == 1:
            summary["changes"] = []
        scenes_out[n] = summary
    return {
        "slot": slot,
        "name": preset["name"],
        "chain": [_chain_label(b["block"], b["model"]) for b in preset["scenes"][1]],
        "scenes": scenes_out,
        "exp": preset["exp"],
        "ctrl": preset["ctrl"],
        "source": "respaldo",
    }


def _from_spec(spec: dict[str, Any]) -> dict[str, Any]:
    row_a = list(spec.get("chain") or [])
    row_b = list(spec.get("branch_b") or [])
    names_a = {str(i.get("block", "")).upper() for i in row_a}
    labelled = [(str(i.get("block", "")).upper(), i) for i in row_a]
    for item in row_b:
        block = str(item.get("block", "")).upper()
        labelled.append((block + "2" if block in names_a else block, item))
    base = {}
    for block, item in labelled:
        base[block] = {
            "model": item.get("model") or block.rstrip("2"),
            # specs say "enabled": false; "on" is accepted too
            "on": item.get("on", item.get("enabled", True)) is not False,
            "params": dict(item.get("params") or {}),
        }
    scenes_out = {}
    for n in (1, 2, 3):
        rule = (spec.get("scenes") or {}).get(str(n)) or {}
        scene = {k: {**v, "params": dict(v["params"])} for k, v in base.items()}
        for block in rule.get("off") or []:
            if str(block).upper() in scene:
                scene[str(block).upper()]["on"] = False
        for block in rule.get("on") or []:
            if str(block).upper() in scene:
                scene[str(block).upper()]["on"] = True
        for block, model in (rule.get("models") or {}).items():
            key = str(block).upper()
            if key not in scene:
                continue
            if isinstance(model, dict):  # {"model": ..., "params": {...}}, as preset_builder
                scene[key]["model"] = str(model.get("model") or scene[key]["model"])
                scene[key]["params"] = dict(model.get("params") or {})
            else:
                scene[key]["model"] = str(model)
        for block, params in (rule.get("params") or {}).items():
            if str(block).upper() in scene and isinstance(params, dict):
                scene[str(block).upper()]["params"].update(params)
        scenes_out[n] = _scene_summary(base, scene)
    exp = spec.get("exp")
    ctrl = spec.get("ctrl")
    return {
        "slot": spec["slot"],
        "name": spec.get("name", "?"),
        "chain": [_chain_label(b.rstrip("2"), base[b]["model"]) for b, _ in labelled],
        "scenes": scenes_out,
        "exp": " ".join(str(x) for x in exp) if isinstance(exp, list) else exp,
        "ctrl": ctrl if isinstance(ctrl, str) or ctrl is None else str(ctrl),
        "source": "spec",
    }


def _load_specs() -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {}
    folder = specs_dir()
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
            slot = _slot(spec["slot"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        found.setdefault(slot, []).append(spec)
    return found


def _load_backups() -> tuple[list[str], dict[str, Any]]:
    from .pedal_tools import _latest_full_backup

    try:
        return _latest_full_backup()
    except (RuntimeError, OSError):
        return [], {}


def build_plan(setlist: Any, source: str = "auto") -> dict[str, Any]:
    """Song by song: preset, how to reach it from the previous one, and what each
    section's scene does. Reads backups or specs only."""
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    checked = validate_setlist(setlist)
    backup_files, backups = ([], {}) if source == "specs" else _load_backups()
    if source == "backup" and not backups:
        raise RuntimeError("no full backup yet: run nux_pedal_backup_all first")
    specs = {} if source == "backup" else _load_specs()
    warnings: list[str] = []
    used_sources: set[str] = set()
    songs = []
    previous: str | None = None
    for n, song in enumerate(checked["songs"], 1):
        slot = song["preset"]
        info = None
        if slot in backups and isinstance(backups[slot], dict):
            info = _from_backup(slot, backups[slot])
        if info is None and slot in specs:
            options = specs[slot]
            if len(options) > 1 and song["preset_name"]:
                named = [s for s in options if s.get("name") == song["preset_name"]]
                options = named or options
            if len(options) > 1:
                warnings.append(
                    f"{song['title']}: hay {len(options)} specs para {slot}; uso "
                    f"{options[0].get('name')}. Indica preset_name o usa un respaldo."
                )
            try:
                info = _from_spec(options[0])
            except (AttributeError, TypeError, ValueError, KeyError) as exc:
                warnings.append(f"{song['title']}: el spec de {slot} está mal formado ({exc})")
                info = None
        if info is None:
            if slot not in specs:
                warnings.append(
                    f"{song['title']}: no encuentro el preset {slot} en respaldos ni specs"
                )
            info = {"slot": slot, "name": "?", "chain": [], "scenes": {}, "exp": None}
        elif info.get("empty"):
            warnings.append(f"{song['title']}: el slot {slot} está vacío en el respaldo")
        else:
            used_sources.add(info["source"])
        if song["preset_name"] and info["name"] not in ("?", song["preset_name"]):
            warnings.append(
                f"{song['title']}: {slot} se llama {info['name']}, no {song['preset_name']}"
            )
        if slot == TEST_SLOT:
            warnings.append(f"{song['title']}: {TEST_SLOT} es el slot de prueba, puede cambiar")
        sections = [
            {
                **section,
                "does": _describe((info.get("scenes") or {}).get(section["scene"])),
            }
            for section in song["sections"]
        ]
        songs.append(
            {
                "number": n,
                **song,
                "preset_name": info["name"],
                "from_backup": info.get("source") == "respaldo",
                "how_to_get_there": _navigation(previous, slot),
                "chain": info.get("chain", []),
                "exp": info.get("exp"),
                "ctrl": info.get("ctrl"),
                "scenes": {str(k): v for k, v in (info.get("scenes") or {}).items()},
                "sections": sections,
            }
        )
        previous = slot
    arrange = []
    for song in songs:
        if song["from_backup"] and all(a["slot"] != song["preset"] for a in arrange):
            arrange.append({"slot": song["preset"], "name": song["preset_name"]})
    return {
        "title": checked["title"],
        "date": checked["date"],
        "notes": checked["notes"],
        "songs": songs,
        "warnings": warnings,
        "source": sorted(used_sources),
        "backup_files": backup_files if "respaldo" in used_sources else [],
        "arrange_presets": arrange,
    }


def _describe(summary: dict[str, Any] | None) -> str:
    """One line for a scene: which blocks are off and which values change."""
    if summary is None:
        return ""
    parts = []
    if summary.get("on"):
        on = summary["on"]
        parts.append("con " + (", ".join(on[:-1]) + " y " + on[-1] if len(on) > 1 else on[0]))
    if summary["off"]:
        off = summary["off"]
        parts.append("sin " + (", ".join(off[:-1]) + " ni " + off[-1] if len(off) > 1 else off[0]))
    parts.extend(summary["changes"])
    return "; ".join(parts) or "todo lo de la base"


def _navigation(previous: str | None, slot: str) -> str:
    from .pedal_tools import _index

    target_bank, letter = slot[:2], slot[2]
    if previous is None:
        return f"Banco {target_bank}, pisa {letter}"
    if previous == slot:
        return "Mismo preset"
    delta = _index(slot) // 3 - _index(previous) // 3
    if delta == 0:
        return f"Mismo banco, pisa {letter}"
    button = "UP" if delta > 0 else "DOWN"
    steps = abs(delta)
    return f"{button} x{steps} hasta banco {target_bank}, pisa {letter}"


# --- printable sheet -------------------------------------------------------------

CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; color: #111; margin: 0; }
h1 { font-size: 18pt; margin: 0 0 2mm; }
.sub { color: #555; margin-bottom: 4mm; }
table.run { width: 100%; border-collapse: collapse; margin-bottom: 6mm; }
table.run th, table.run td { border: 1px solid #999; padding: 1.5mm 2mm; text-align: left;
  vertical-align: top; }
table.run th { background: #eee; font-size: 9pt; }
.slot { font-weight: 700; font-size: 13pt; font-family: Consolas, monospace; }
.song { break-inside: avoid; border: 1px solid #999; border-radius: 2mm; padding: 3mm;
  margin-bottom: 4mm; }
.song h2 { font-size: 13pt; margin: 0 0 1mm; }
.meta { color: #444; font-size: 9.5pt; margin-bottom: 2mm; }
.chain { font-size: 9pt; color: #333; margin-bottom: 2mm; }
.sec { display: flex; gap: 2mm; padding: 1mm 0; border-top: 1px dotted #bbb; }
.sec .sc { font-weight: 700; min-width: 9mm; font-family: Consolas, monospace; }
.sec .nm { font-weight: 600; min-width: 24mm; }
.sec .does { color: #333; }
.warn { background: #fff3cd; border: 1px solid #e0c060; padding: 2mm; margin-bottom: 4mm; }
.legend { font-size: 9pt; color: #444; }
@media print { .song { page-break-inside: avoid; } }
"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render_html(plan: dict[str, Any]) -> str:
    rows = []
    for song in plan["songs"]:
        order = " · ".join(f"{s['name']} S{s['scene']}" for s in song["sections"]) or "S1"
        rows.append(
            "<tr>"
            f"<td>{song['number']}</td>"
            f"<td><b>{_e(song['title'])}</b></td>"
            f"<td>{_e(song['bpm'] or '')}</td>"
            f'<td><span class="slot">{_e(song["preset"])}</span> {_e(song["preset_name"])}</td>'
            f"<td>{_e(song['how_to_get_there'])}</td>"
            f"<td>{_e(order)}</td>"
            "</tr>"
        )
    cards = []
    for song in plan["songs"]:
        meta = [f"Preset {song['preset']} {song['preset_name']}"]
        if song["bpm"]:
            tap = " (tap con CTRL)" if song["ctrl"] == "TAP" else ""
            meta.append(f"{song['bpm']} BPM{tap}")
        if song["key"]:
            meta.append(f"Tono {song['key']}")
        if song["exp"]:
            meta.append(f"EXP: {song['exp']}")
        secs = song["sections"] or [{"name": "Toda", "scene": 1, "note": "", "does": ""}]
        sec_html = "".join(
            '<div class="sec">'
            f'<span class="sc">S{s["scene"]}</span>'
            f'<span class="nm">{_e(s["name"])}</span>'
            f'<span class="does">{_e(s["does"] or _describe(song["scenes"].get(str(s["scene"]))))}'
            f"{' · <b>' + _e(s['note']) + '</b>' if s['note'] else ''}</span>"
            "</div>"
            for s in secs
        )
        notes = (
            f'<div class="meta"><b>Notas:</b> {_e(song["notes"])}</div>' if song["notes"] else ""
        )
        chain = " > ".join(song["chain"])
        cards.append(
            '<div class="song">'
            f"<h2>{song['number']}. {_e(song['title'])}</h2>"
            f'<div class="meta">{_e(" · ".join(meta))}</div>'
            f'<div class="chain">{_e(chain)}</div>'
            f"{sec_html}{notes}</div>"
        )
    warn = ""
    if plan["warnings"]:
        items = "".join(f"<li>{_e(w)}</li>" for w in plan["warnings"])
        warn = f'<div class="warn"><b>Revisar:</b><ul>{items}</ul></div>'
    sub = " · ".join(
        x
        for x in (
            plan["date"],
            f"{len(plan['songs'])} canciones",
            "datos de " + " y ".join(plan["source"]) if plan["source"] else "",
        )
        if x
    )
    general = f"<p>{_e(plan['notes'])}</p>" if plan["notes"] else ""
    return (
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
        f"<title>{_e(plan['title'])}</title><style>{CSS}</style></head><body>"
        f'<h1>{_e(plan["title"])}</h1><div class="sub">{_e(sub)}</div>{general}{warn}'
        '<table class="run"><tr><th>#</th><th>Canción</th><th>BPM</th><th>Preset</th>'
        "<th>Cómo llegar</th><th>Escenas en orden</th></tr>"
        f"{''.join(rows)}</table>"
        f"{''.join(cards)}"
        '<p class="legend">Modo SCENE: DOWN + UP juntos una vez; A/B/C = S1/S2/S3. '
        "CTRL = TAP en los presets que lo tienen asignado. "
        "&quot;Cómo llegar&quot; cuenta los bancos desde el preset de la canción anterior, "
        "sin dar la vuelta de 99 a 01.</p>"
        "</body></html>"
    )


def render_markdown(plan: dict[str, Any]) -> str:
    lines = [f"# {plan['title']}", ""]
    if plan["date"]:
        lines += [plan["date"], ""]
    if plan["notes"]:
        lines += [plan["notes"], ""]
    if plan["warnings"]:
        lines += ["Revisar:", *[f"- {w}" for w in plan["warnings"]], ""]
    lines += ["| # | Canción | BPM | Preset | Cómo llegar | Escenas |", "|---|---|---|---|---|---|"]
    for song in plan["songs"]:
        order = " · ".join(f"{s['name']} S{s['scene']}" for s in song["sections"]) or "S1"
        cells = [
            str(song["number"]),
            song["title"],
            str(song["bpm"] or ""),
            f"{song['preset']} {song['preset_name']}",
            song["how_to_get_there"],
            order,
        ]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    for song in plan["songs"]:
        lines += ["", f"## {song['number']}. {song['title']}", ""]
        lines.append(
            f"Preset {song['preset']} {song['preset_name']}. EXP: {song['exp'] or 'nada'}."
        )
        if song["chain"]:
            lines.append("Cadena: " + " > ".join(song["chain"]) + ".")
        for s in song["sections"]:
            note = f" ({s['note']})" if s["note"] else ""
            lines.append(f"- {s['name']}: S{s['scene']}, {s['does']}{note}")
        if song["notes"]:
            lines.append(f"Notas: {song['notes']}")
    return "\n".join(lines) + "\n"


def write_sheet(
    setlist: Any, source: str = "auto", out_dir: str | Path | None = None
) -> dict[str, Any]:
    """Write the setlist as a printable HTML sheet plus Markdown into a new
    setlist_ folder (default: next to the backups). Never touches the pedal."""
    from .pedal_tools import backup_dir

    plan = build_plan(setlist, source)
    base = Path(out_dir) if out_dir else backup_dir() / "setlists"
    base.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", plan["title"]).strip("_").lower() or "setlist"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = next(
        (
            f
            for f in (base / f"setlist_{slug}_{stamp}_{n:02d}" for n in range(1, 100))
            if not f.exists()
        ),
        None,
    )
    if folder is None:
        raise RuntimeError(f"no free setlist folder name in {base}")
    folder.mkdir()
    (folder / "setlist.html").write_text(render_html(plan), "utf-8")
    (folder / "setlist.md").write_text(render_markdown(plan), "utf-8")
    (folder / "setlist.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), "utf-8")
    return {
        "folder": str(folder),
        "html": str(folder / "setlist.html"),
        "markdown": str(folder / "setlist.md"),
        "songs": len(plan["songs"]),
        "warnings": plan["warnings"],
        "arrange_presets": plan["arrange_presets"],
    }
