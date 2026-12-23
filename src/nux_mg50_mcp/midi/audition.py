"""Listen to stored presets without playing: record each preset and scene through REAMP.

With the pedal in REAMP mode (knob 4 > big knob > SEL REAMP), a dry guitar signal (a
WAV the user recorded, or the synthetic riff of levels.synth_di) is played through each
scene of a stored preset and the pedal's output is saved as a short WAV, with a page
(audicion.html) that lists every clip with a player and its loudness. Clips keep their
real level, so the page also shows which scene jumps out.

Only selects presets and scenes (as a footswitch would): nothing is saved. Each recorded
preset is reloaded as stored when its takes end, so the last one stays selected (not the
preset that was playing before), as with nux_pedal_match_levels. Needs the "levels" extra (numpy, scipy, sounddevice).
"""

from __future__ import annotations

import html
import json
import re
import time
import wave
from pathlib import Path
from typing import Any

from .levels import SAMPLE_RATE, SILENCE_LUFS, load_di, lufs, play_record, synth_di

MAX_SLOTS = 2  # about 7 s per scene: 2 presets stay under a minute per call
INDEX_JSON = "audicion.json"
INDEX_HTML = "audicion.html"
DI_FILE = "DI_seco.wav"


def audition_dir(out_dir: str | None = None) -> Path:
    from .pedal_tools import backup_dir

    path = Path(out_dir) if out_dir else backup_dir() / "audicion"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe(name: str) -> str:
    """A file-name-safe version of a preset name (letters, digits, - and _)."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:24] or "preset"


def write_wav(path: Path, samples: Any) -> None:
    """Save float samples shaped (frames,) or (frames, channels) as 24-bit PCM, 48 kHz.
    Values past full scale are clipped, as the converter would."""
    import numpy as np

    x = np.asarray(samples, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    ints = np.round(np.clip(x, -1.0, 1.0 - 1.0 / (1 << 23)) * (1 << 23)).astype("<i4")
    raw = ints.reshape(-1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(3)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(raw)
    tmp.replace(path)


def _peak_db(samples: Any) -> float | None:
    import numpy as np

    peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
    return round(20 * np.log10(peak), 1) if peak > 0 else None


def _load_index(folder: Path) -> dict[str, Any]:
    path = folder / INDEX_JSON
    if not path.is_file():
        return {"clips": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"clips": {}}
    if not isinstance(data, dict) or not isinstance(data.get("clips"), dict):
        return {"clips": {}}
    # keep only clips the page can show, so a hand-edited file cannot break every call
    data["clips"] = {
        k: c
        for k, c in data["clips"].items()
        if isinstance(c, dict)
        and (c.get("lufs") is None or isinstance(c.get("lufs"), (int, float)))
        and isinstance(c.get("file", ""), str)
    }
    return data


def _slot_order(key: str) -> tuple[int, str]:
    from .backup import slot_index

    slot, _, scene = key.partition(" S")
    try:
        return slot_index(slot), scene
    except ValueError:
        return 999, key


def render_html(index: dict[str, Any]) -> str:
    """The listening page: one row per clip, sorted by slot and scene."""
    clips = index.get("clips", {})
    rows = []
    for key in sorted(clips, key=_slot_order):
        c = clips[key]
        level = "silencio" if c.get("lufs") is None else f"{c['lufs']:.1f} LUFS"
        source = html.escape(str(c.get("di", "")))
        peak = c.get("peak_db")
        warn = " clip" if peak is not None and peak >= -0.1 else ""
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(c.get('slot', '')))}</td>"
            f"<td>{html.escape(str(c.get('name', '')))}</td>"
            f"<td>S{html.escape(str(c.get('scene', '')))}</td>"
            f"<td class='n{warn}'>{html.escape(level)}</td>"
            f"<td><audio controls preload='none' src='{html.escape(str(c.get('file', '')))}'>"
            "</audio></td>"
            f"<td class='t'>{html.escape(str(c.get('recorded', '')))}<br>{source}</td>"
            "</tr>"
        )
    di = html.escape(str(index.get("di", "")))  # the newest; each row says its own
    body = "\n".join(rows) or "<tr><td colspan='6'>Sin clips todavía.</td></tr>"
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Audición de presets MG-50Li</title>
<style>
body{{font:15px system-ui,sans-serif;margin:24px;color:#222;max-width:1000px}}
table{{border-collapse:collapse;width:100%}}
td,th{{padding:6px 8px;border-bottom:1px solid #ddd;text-align:left}}
.n{{font-variant-numeric:tabular-nums;white-space:nowrap}} .clip{{color:#b00}}
.t{{color:#777;font-size:12px}} audio{{height:32px;width:260px}}
</style></head><body>
<h1>Audición de presets MG-50Li</h1>
<p>Cada clip es la señal seca pasada por el preset en modo REAMP, con su nivel real
(objetivo de la biblioteca: -20 LUFS). Compara niveles solo entre clips grabados con la
misma señal seca (columna Grabado). Última señal seca: {di}.
<a href="{DI_FILE}">Escuchar la señal seca</a>.</p>
<table><tr><th>Slot</th><th>Nombre</th><th>Escena</th><th>Nivel</th><th>Clip</th>
<th>Grabado / señal seca</th></tr>
{body}
</table></body></html>
"""


def audition(
    slots: list[str],
    scenes: list[int] | None = None,
    di_file: str | None = None,
    device: str | None = None,
    out_dir: str | None = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Record each scene of each slot through REAMP into a WAV clip and rebuild the
    listening page. Clips of the same slot and scene are replaced; others are kept."""
    from . import pedal_tools
    from .backup import slot_label
    from .levels import _read_stored
    from .preset_builder import EMPTY_NAME, _slot_name

    scenes = [1, 2, 3] if scenes is None else scenes
    if not scenes or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes):
        raise ValueError("scenes must be a non-empty list of 1, 2 or 3")
    if not slots or len(slots) > MAX_SLOTS:
        raise ValueError(f"give 1..{MAX_SLOTS} slots per call; call again for the rest")
    indices = [pedal_tools._index(s) for s in slots]
    di = load_di(di_file) if di_file else synth_di()
    play = _play or (lambda signal: play_record(signal, device))
    folder = audition_dir(out_dir)
    index = _load_index(folder)
    index["di"] = Path(di_file).name if di_file else "riff sintético"
    write_wav(folder / DI_FILE, di)

    heard = False  # a first silent take means no REAMP; a later one, a muted scene
    stamp = time.strftime("%Y-%m-%d %H:%M")
    made, skipped = [], []
    for slot_number in indices:
        label = slot_label(slot_number)
        pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
        try:
            stored = _read_stored(slot_number, _rtmidi_module)
            name = _slot_name(stored[1])
            if name == EMPTY_NAME:
                skipped.append(f"{label} está vacío")
                continue
            for scene in scenes:
                pedal_tools.live_set_scene(scene, _rtmidi_module=_rtmidi_module)
                take = play(di)
                loud = lufs(take)
                if loud < SILENCE_LUFS and not heard:
                    raise RuntimeError(
                        f"{label} scene {scene} came back silent ({loud:.1f} LUFS): "
                        "put the pedal in REAMP mode (knob 4 > big knob > SEL REAMP) "
                        "and check the USB audio device"
                    )
                heard = heard or loud >= SILENCE_LUFS
                file_name = f"{label}_S{scene}_{_safe(name)}.wav"
                write_wav(folder / file_name, take)
                for old in folder.glob(f"{label}_S{scene}_*.wav"):
                    if old.name != file_name:  # the preset was renamed since
                        old.unlink()
                clip = {
                    "slot": label,
                    "name": name,
                    "scene": scene,
                    "file": file_name,
                    "lufs": round(loud, 1) if loud >= SILENCE_LUFS else None,
                    "peak_db": _peak_db(take),
                    "recorded": stamp,
                    "di": index["di"],
                }
                index["clips"][f"{label} S{scene}"] = clip
                made.append(clip)
        finally:
            try:
                (folder / INDEX_JSON).write_text(
                    json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8"
                )
                (folder / INDEX_HTML).write_text(render_html(index), encoding="utf-8")
            finally:
                # back to the stored preset in scene 1, as a fresh preset change leaves it
                pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    return {
        "folder": str(folder),
        "page": str(folder / INDEX_HTML),
        "di": index["di"],
        "clips": made,
        "skipped": skipped,
        "saved_to_pedal": False,
        "note": "open the page in a browser to listen; nothing was saved to the pedal",
    }
