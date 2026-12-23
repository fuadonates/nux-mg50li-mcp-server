"""REAPER recording project from a setlist: tracks, tempo per song and preset markers.

``nux-mg50 reaper-project ensayo.json`` (or the ``nux_reaper_project`` tool) takes the
same setlist as ``nux-mg50 setlist`` and writes a new REAPER project folder with:

- the tracks of the recording template (the one saved by
  ``reaper/nux_preparar_plantilla.lua`` in REAPER's ProjectTemplates when it exists,
  with plugins and MIDI output already set; else ``reaper/plantilla_grabacion_mg50li.RPP``);
- one region per song and one per section, laid out one after the other, with each
  song's tempo (2 bars of count-in before each song, sections of 8 bars unless the
  setlist gives ``"bars"``);
- markers named the way ``reaper/nux_marcadores_a_midi.lua`` reads them: ``"97C S1"``
  in the count-in before each song and ``"S2"`` where a section changes scene. Running
  that script once turns them into the MIDI changes on the "NUX MIDI" track.

Writes a new folder only (never overwrites a project); nothing is sent to the pedal.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

DEFAULT_BPM = 120
DEFAULT_BARS = 8
NO_SECTION_BARS = 32
COUNT_IN_BARS = 2
BEATS_PER_BAR = 4
SAVED_TEMPLATE = "MG-50Li grabacion.RPP"


def _repo_template() -> Path:
    return Path(__file__).resolve().parents[3] / "reaper" / "plantilla_grabacion_mg50li.RPP"


def template_path() -> Path:
    """NUX_REAPER_TEMPLATE, else the template saved in REAPER, else the repo's."""
    env = os.environ.get("NUX_REAPER_TEMPLATE")
    if env:
        return Path(env)
    appdata = os.environ.get("APPDATA")
    if appdata:
        saved = Path(appdata) / "REAPER" / "ProjectTemplates" / SAVED_TEMPLATE
        if saved.is_file():
            return saved
    return _repo_template()


def projects_dir() -> Path:
    env = os.environ.get("NUX_REAPER_DIR")
    if env:
        return Path(env)
    return Path.home() / "Music" / "REAPER"


def _quote(text: str) -> str:
    """A name as an RPP string (no double quotes inside, so plain quoting is safe)."""
    clean = " ".join(str(text).replace('"', "'").replace("`", "'").split())
    return f'"{clean}"'


def _num(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


def layout(setlist: dict[str, Any]) -> dict[str, Any]:
    """Times (seconds) of every tempo change, region and marker for a checked setlist."""
    tempos: list[tuple[float, float]] = []
    regions: list[dict[str, Any]] = []
    markers: list[dict[str, Any]] = []
    t = 0.0
    for n, song in enumerate(setlist["songs"], 1):
        bpm = float(song["bpm"] or DEFAULT_BPM)
        bar = BEATS_PER_BAR * 60.0 / bpm
        tempos.append((t, bpm))
        sections = song["sections"]
        first_scene = sections[0]["scene"] if sections else None
        name = song["preset"] + (f" S{first_scene}" if first_scene else "")
        markers.append({"pos": t, "name": name})
        start = t + COUNT_IN_BARS * bar
        pos = start
        current = first_scene
        parts = sections or [{"name": song["title"], "scene": None, "bars": NO_SECTION_BARS}]
        for section in parts:
            if section["scene"] and section["scene"] != current:
                markers.append({"pos": pos, "name": f"S{section['scene']}"})
                current = section["scene"]
            length = (section.get("bars") or DEFAULT_BARS) * bar
            if sections:
                label = f"{section['name']} (S{section['scene']})"
                regions.append({"start": pos, "end": pos + length, "name": label})
            pos += length
        regions.append({"start": start, "end": pos, "name": f"{n}. {song['title']}"})
        t = pos
    regions.sort(key=lambda r: (r["start"], -r["end"]))
    return {"tempos": tempos, "regions": regions, "markers": markers, "length": t}


def _block_end(lines: list[str], start: int) -> int:
    """Index of the '>' that closes the chunk opened at lines[start]."""
    depth = 0
    for i in range(start, len(lines)):
        s = lines[i].strip()
        if s.startswith("<"):
            depth += 1
        elif s == ">":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("the REAPER template is not well formed (unclosed chunk)")


def build_rpp(setlist: dict[str, Any], template: str) -> str:
    """The template with the setlist's tempo map, regions and markers (any old ones
    removed) and the setlist in the project notes."""
    plan = layout(setlist)
    lines = [ln for ln in template.splitlines() if not re.match(r"^\s*MARKER ", ln)]
    if not lines or not lines[0].startswith("<REAPER_PROJECT"):
        raise ValueError("the template is not a REAPER project (.RPP)")
    indent = "  "
    first_bpm = plan["tempos"][0][1]
    for i, ln in enumerate(lines):
        m = re.match(r"^(\s*)TEMPO [\d.]+(.*)$", ln)
        if m:
            lines[i] = f"{m.group(1)}TEMPO {_num(first_bpm)}{m.group(2)}"
            break
    else:
        raise ValueError("the REAPER template has no TEMPO line")
    # tempo points (square shape: the tempo holds until the next song)
    env = next((i for i, ln in enumerate(lines) if ln.strip().startswith("<TEMPOENVEX")), None)
    if env is None:
        raise ValueError("the REAPER template has no tempo envelope (<TEMPOENVEX)")
    end = _block_end(lines, env)
    body = [ln for ln in lines[env + 1 : end] if not re.match(r"^\s*PT ", ln)]
    # the tempo envelope must be active for the points to count
    body = [re.sub(r"^(\s*)ACT \S+ (\S+)", r"\1ACT 1 \2", ln) for ln in body]
    inner = re.match(r"^(\s*)", lines[env]).group(1) + indent
    points = [f"{inner}PT {_num(t)} {_num(bpm)} 1" for t, bpm in plan["tempos"]]
    lines[env + 1 : end] = body + points
    # markers and regions go before the project bay / first track, as REAPER saves them
    at = next((i for i, ln in enumerate(lines) if re.match(r"^\s*<(PROJBAY|TRACK)\b", ln)), None)
    if at is None:
        raise ValueError("the REAPER template has no tracks")
    marks = []
    for n, mk in enumerate(sorted(plan["markers"], key=lambda m: m["pos"]), 1):
        marks.append(f"{indent}MARKER {n} {_num(mk['pos'])} {_quote(mk['name'])} 0")
    for n, rg in enumerate(plan["regions"], 1):
        marks.append(f"{indent}MARKER {n} {_num(rg['start'])} {_quote(rg['name'])} 1")
        marks.append(f'{indent}MARKER {n} {_num(rg["end"])} "" 1')
    lines[at:at] = marks
    # setlist in the project notes
    notes = next((i for i, ln in enumerate(lines) if ln.strip().startswith("<NOTES")), None)
    summary = [
        f"Setlist: {setlist['title']}" + (f" ({setlist['date']})" if setlist["date"] else "")
    ]
    for n, song in enumerate(setlist["songs"], 1):
        parts = ", ".join(f"{s['name']} S{s['scene']}" for s in song["sections"])
        bpm = song["bpm"] or DEFAULT_BPM
        summary.append(f"{n}. {song['title']}: {song['preset']}, {bpm} bpm. {parts}".rstrip(". "))
    summary.append("MIDI de la pedalera: correr reaper/nux_marcadores_a_midi.lua una vez.")
    summary = [s.replace("\n", " ") for s in summary]
    if notes is None:
        lines[1:1] = [f"{indent}<NOTES 0 2", *[f"{indent}  |{s}" for s in summary], f"{indent}>"]
    else:
        close = _block_end(lines, notes)
        pad = re.match(r"^(\s*)", lines[notes]).group(1) + indent
        # a project made from an earlier generated one: replace the old summary
        old = next(
            (i for i in range(notes + 1, close) if lines[i].strip().startswith("|Setlist: ")),
            None,
        )
        if old is not None:
            if lines[old - 1].strip() == "|":
                old -= 1
            del lines[old:close]
            close = old
        lines[close:close] = [f"{pad}|", *[f"{pad}|{s}" for s in summary]]
    return "\n".join(lines) + "\n"


def _slug(text: str) -> str:
    plain = text.translate(str.maketrans("áéíóúñÁÉÍÓÚÑü", "aeiounAEIOUNu"))
    return re.sub(r"[^A-Za-z0-9]+", "_", plain).strip("_").lower()[:40] or "setlist"


def write_project(
    setlist: Any, out_dir: str | Path | None = None, template: str | Path | None = None
) -> dict[str, Any]:
    """Write <out_dir>/<fecha>_<titulo>/<titulo>.RPP plus LEEME.txt. Returns paths and
    the layout. Never overwrites: a taken folder name gets _02, _03..."""
    from .setlist import validate_setlist

    checked = validate_setlist(setlist)
    source = Path(template) if template else template_path()
    if not source.is_file():
        raise ValueError(f"REAPER template not found: {source}")
    text = build_rpp(checked, source.read_text(encoding="utf-8-sig", errors="replace"))
    date = checked["date"] if re.fullmatch(r"\d{4}-\d\d-\d\d", checked["date"]) else ""
    slug = _slug(checked["title"])
    base = Path(out_dir) if out_dir else projects_dir()
    base.mkdir(parents=True, exist_ok=True)
    stem = f"{date or time.strftime('%Y-%m-%d')}_{slug}"
    folder = next(
        (
            f
            for f in (base / (stem if n == 1 else f"{stem}_{n:02d}") for n in range(1, 100))
            if not f.exists()
        ),
        None,
    )
    if folder is None:
        raise RuntimeError(f"no free project folder name in {base}")
    folder.mkdir()
    project = folder / f"{slug}.RPP"
    project.write_text(text, encoding="utf-8")
    plan = layout(checked)
    warnings = [
        f"{song['title']}: sin bpm, se usó {DEFAULT_BPM}"
        for song in checked["songs"]
        if not song["bpm"]
    ]
    readme = [
        f"Proyecto REAPER: {checked['title']}",
        "",
        f"Plantilla usada: {source}",
        f"Canciones: {len(checked['songs'])}. Largo aprox.: {round(plan['length'] / 60, 1)} min.",
        "",
        "1. Abre el .RPP en REAPER (ASIO NUX, 48 kHz).",
        "2. Cierra NUX Audio y corre reaper/nux_marcadores_a_midi.lua (Acciones > Load",
        '   ReaScript): convierte los marcadores "97C S1" y "S2" en cambios MIDI en la',
        "   pista NUX MIDI. Vuelve a correrlo si mueves marcadores.",
        f'3. Cada parte dura {DEFAULT_BARS} compases salvo que el setlist diga "bars", con',
        f'   {COUNT_IN_BARS} de cuenta antes de cada canción. Para cambiar largos, pon "bars"',
        "   en el setlist y genera el proyecto de nuevo (mover una región a mano no mueve",
        "   su marcador S ni el tempo).",
        "",
        "Las grabaciones quedan en la carpeta Audio de este proyecto (fuera de OneDrive).",
        *(["", "Avisos:", *[f"- {w}" for w in warnings]] if warnings else []),
    ]
    (folder / "LEEME.txt").write_text("\n".join(readme) + "\n", encoding="utf-8")
    return {
        "folder": str(folder),
        "project": str(project),
        "template": str(source),
        "songs": len(checked["songs"]),
        "minutes": round(plan["length"] / 60, 1),
        "markers": [{"at_s": round(m["pos"], 2), "name": m["name"]} for m in plan["markers"]],
        "regions": len(plan["regions"]),
        "warnings": warnings,
    }
