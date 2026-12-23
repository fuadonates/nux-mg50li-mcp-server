"""Compare a preset's tone with a reference recording and suggest EQ moves.

The preset is heard through the pedal's REAMP mode (see levels.py): a dry guitar
signal goes to USB OUT 1/2 and the processed sound comes back on USB IN 1/2. It can
also be a WAV the user recorded. Both are reduced to the level in the six bands of the
pedal's 6-Band EQ (100, 220, 500, 1.2k, 2.6k and 6.4k Hz), each relative to the
recording's own average, so the comparison ignores overall loudness. A measure of
dynamics (how much louder the peaks are than the body) hints at gain or compression.

Nothing is changed or saved: the result lists the differences and, when the scene has
a 6-Band EQ, nux_pedal_set_params proposals to try live first (nux_pedal_live_param).
Needs the "levels" extra (numpy, scipy, sounddevice).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

# (EQ control, low edge, high edge) in Hz: geometric midpoints between the EQ bands.
BANDS = (
    ("100", 70.0, 150.0),
    ("220", 150.0, 330.0),
    ("500", 330.0, 780.0),
    ("1.2k", 780.0, 1800.0),
    ("2.6k", 1800.0, 4100.0),
    ("6.4k", 4100.0, 11000.0),
)
BAND_WORDS = {
    "100": "graves",
    "220": "graves altos",
    "500": "medios bajos",
    "1.2k": "medios",
    "2.6k": "medios altos",
    "6.4k": "agudos",
}
# Without a verified dB scale for the EQ, assume the usual +-15 dB over 0..100.
EQ_DB_PER_UNIT = 0.3
MAX_EQ_STEP = 20  # largest proposed move per band, to try and listen before more
THRESHOLD_DB = 2.0  # smaller differences are not worth a move
DYNAMICS_THRESHOLD_DB = 2.0
MIN_SECONDS = 2.0


def _np() -> Any:
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - depends on install
        raise RuntimeError("install the levels extra: uv sync --extra midi --extra levels") from exc
    return np


def load_audio(
    path: str | Path, start: float | None = None, seconds: float | None = None
) -> tuple[Any, int]:
    """(mono float signal, sample rate) of a WAV (16/24/32-bit PCM or 32-bit float),
    optionally only ``seconds`` from ``start``."""
    np = _np()
    from scipy.io import wavfile

    try:
        rate, data = wavfile.read(str(path))
    except (ValueError, OSError) as exc:
        raise ValueError(f"{path}: not a readable WAV ({exc}); export it as WAV") from exc
    x = np.asarray(data)
    if x.dtype.kind == "i":
        x = x / float(np.iinfo(x.dtype).max)
    elif x.dtype.kind == "u":
        x = (x.astype(np.float64) - 128) / 128.0
    x = x.astype(np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    first = int((start or 0) * rate)
    last = len(x) if seconds is None else first + int(seconds * rate)
    x = x[first:last]
    if len(x) < MIN_SECONDS * rate:
        raise ValueError(f"{path}: need at least {MIN_SECONDS:g} seconds of audio")
    return x, int(rate)


def profile(samples: Any, sample_rate: int) -> dict[str, Any]:
    """Band levels (dB, relative to their own mean) and dynamics of a recording."""
    np = _np()
    from scipy.signal import welch

    x = np.asarray(samples, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if not np.any(x):
        raise ValueError("the recording is silent")
    freqs, power = welch(x, fs=sample_rate, nperseg=min(8192, len(x)))
    # Floor relative to the loudest bin, so empty bands and the band balance do not
    # depend on how loud the recording is (a fixed epsilon breaks that for quiet takes).
    floor = float(power.max()) * 1e-12 + 1e-30
    levels = {}
    for name, low, high in BANDS:
        if high > sample_rate / 2:
            raise ValueError(f"sample rate {sample_rate} Hz is too low for the {name} band")
        mask = (freqs >= low) & (freqs < high)
        levels[name] = 10 * np.log10(power[mask].mean() + floor)
    mean = float(np.mean(list(levels.values())))
    # dynamics: loud parts (95th percentile) against the body (median) of 50 ms RMS
    win = max(1, int(0.05 * sample_rate))
    frames = len(x) // win
    rms = np.sqrt(np.mean(x[: frames * win].reshape(frames, win) ** 2, axis=1))
    rms = rms[rms > rms.max() * 10 ** (-40 / 20)]  # leave out silence
    dynamics = 20 * np.log10(np.percentile(rms, 95) / np.percentile(rms, 50))
    return {
        "bands_db": {k: round(float(v) - mean, 1) for k, v in levels.items()},
        "dynamics_db": round(float(dynamics), 1),
    }


def _distance(
    reference: dict[str, Any], preset: dict[str, Any]
) -> tuple[float, dict[str, float], float]:
    """(score dB, band differences, dynamics difference) of two profiles. The score is
    the RMS of the six band differences: 0 is identical balance, lower is closer."""
    diffs = {
        name: round(reference["bands_db"][name] - preset["bands_db"][name], 1)
        for name, _, _ in BANDS
    }
    score = round(math.sqrt(sum(d * d for d in diffs.values()) / len(diffs)), 1)
    dynamics = round(preset["dynamics_db"] - reference["dynamics_db"], 1)
    return score, diffs, dynamics


def rank_tone(
    reference_file: str,
    slots: list[str] | None = None,
    scenes: list[int] | None = None,
    top: int = 5,
    reference_start: float | None = None,
    reference_seconds: float | None = None,
    folder: str | None = None,
) -> dict[str, Any]:
    """Rank the WAV clips made by nux_pedal_audition (in NUX_BACKUP_DIR/audicion, or
    ``folder``) by how close their tone is to a reference recording: the six-band
    balance plus dynamics of tone.profile. Returns the closest ``top`` clips with
    score_db (RMS of the band differences, lower is closer), difference_db,
    dynamics_difference_db and where the clip is. Optional slots/scenes filter the
    clips. Reads files only; saves nothing and never touches the pedal."""
    from .audition import _load_index
    from .backup import slot_label
    from .pedal_tools import _index, backup_dir

    if isinstance(top, bool) or not isinstance(top, int) or top < 1:
        raise ValueError("top must be a positive integer")
    if scenes is not None and (
        not scenes or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes)
    ):
        raise ValueError("scenes must be a non-empty list of 1, 2 or 3")
    if slots is not None and not slots:
        raise ValueError("slots must be a non-empty list of slots like 95B, or omitted")
    wanted = {slot_label(_index(s)) for s in slots} if slots else None
    folder_path = Path(folder) if folder else backup_dir(create=False) / "audicion"
    index = _load_index(folder_path)
    if not index["clips"]:
        raise RuntimeError(
            f"no audition clips in {folder_path}: record the presets with nux_pedal_audition first"
        )
    ref_audio, ref_rate = load_audio(reference_file, reference_start, reference_seconds)
    reference = profile(ref_audio, ref_rate)
    matches, skipped = [], []
    for key, clip in index["clips"].items():
        if wanted is not None and clip.get("slot") not in wanted:
            continue
        if scenes is not None and clip.get("scene") not in scenes:
            continue
        path = folder_path / str(clip.get("file", ""))
        if not path.is_file():
            skipped.append(f"{key}: falta {clip.get('file', '')}")
            continue
        try:
            audio, rate = load_audio(path)
            preset = profile(audio, rate)
        except (ValueError, OSError) as exc:
            skipped.append(f"{key}: {exc}")
            continue
        score, diffs, dynamics = _distance(reference, preset)
        matches.append(
            {
                "slot": clip.get("slot"),
                "name": clip.get("name", ""),
                "scene": clip.get("scene"),
                "score_db": score,
                "difference_db": diffs,
                "dynamics_difference_db": dynamics,
                "preset_profile": preset,
                "file": str(clip.get("file", "")),
                "di": clip.get("di"),
                "lufs": clip.get("lufs"),
            }
        )
    matches.sort(key=lambda m: (m["score_db"], abs(m["dynamics_difference_db"]), str(m["slot"])))
    for rank, match in enumerate(matches[:top], 1):
        match["rank"] = rank
    return {
        "reference": reference_file,
        "reference_profile": reference,
        "folder": str(folder_path),
        "di": index.get("di"),
        "considered": len(matches),
        "skipped": skipped,
        "matches": matches[:top],
        "saved": False,
        "note": "score_db is the RMS of the six band differences (lower is closer); "
        "clips are comparable when recorded with the same dry signal",
    }


def _eq_block(scene: bytes) -> tuple[str, dict[str, int]] | None:
    """(model, params) of the 6-Band EQ in a stored scene, switched on or not."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK
    from .pedal_tools import _controls
    from .preset_builder import BLOCK_TYPE

    for p in range(CHAIN_SLOTS):
        at = p * CHAIN_SLOT_SIZE
        if scene[at + 1] & TYPE_MASK != BLOCK_TYPE["EQ"]:
            continue
        raw = list(scene[at + 3 : at + CHAIN_SLOT_SIZE])
        model, controls = _controls("EQ", scene[at + 2], raw)
        params = {c: raw[i] for i, c in enumerate(controls) if i < len(raw)}
        if all(name in params for name, _, _ in BANDS):
            return model, {**params, "_on": scene[at]}
    return None


def compare_profiles(
    reference: dict[str, Any], preset: dict[str, Any], eq: tuple[str, dict[str, int]] | None
) -> dict[str, Any]:
    """Differences (dB the preset needs, per band) and what to try."""
    diffs = {
        name: round(reference["bands_db"][name] - preset["bands_db"][name], 1)
        for name, _, _ in BANDS
    }
    advice = []
    for name, d in diffs.items():
        if abs(d) >= THRESHOLD_DB:
            verb = "subir" if d > 0 else "bajar"
            advice.append(f"{verb} {BAND_WORDS[name]} ({name} Hz) unos {abs(d):.0f} dB")
    if not advice:
        advice.append("el balance de frecuencias ya se parece (menos de 2 dB por banda)")
    dyn = round(preset["dynamics_db"] - reference["dynamics_db"], 1)
    if dyn >= DYNAMICS_THRESHOLD_DB:
        advice.append(
            f"la referencia está más comprimida ({dyn:.1f} dB menos de dinámica): "
            "probar más gain, un drive o el compresor"
        )
    elif dyn <= -DYNAMICS_THRESHOLD_DB:
        advice.append(
            f"la referencia tiene más dinámica ({-dyn:.1f} dB): probar menos gain o "
            "menos compresión"
        )
    changes = []
    if eq is not None:
        _, params = eq
        for name, d in diffs.items():
            if abs(d) < THRESHOLD_DB:
                continue
            step = max(-MAX_EQ_STEP, min(MAX_EQ_STEP, round(d / EQ_DB_PER_UNIT)))
            value = max(0, min(100, params[name] + step))
            if value != params[name]:
                changes.append({"block": "EQ", "param": name, "value": value,
                                "from": params[name]})  # fmt: skip
    elif any(abs(d) >= THRESHOLD_DB for d in diffs.values()):
        advice.append(
            "la escena no tiene 6-Band EQ: usar bass, middle y treble del AMP, o el "
            "high cut del IR para el brillo"
        )
    return {"difference_db": diffs, "dynamics_difference_db": dyn, "advice": advice,
            "eq_changes": changes}  # fmt: skip


def _stored_scenes(index: int, live: bool, _rtmidi_module: Any = None) -> dict[int, bytes]:
    from .backup import slot_label

    if live:
        from .levels import _read_stored

        return _read_stored(index, _rtmidi_module)
    from .pedal_tools import _latest_full_backup

    _, slots = _latest_full_backup()
    entry = slots.get(slot_label(index))
    if entry is None:
        raise ValueError(f"slot {slot_label(index)} is not in the full backups")
    scenes = entry["scene_bytes"]
    return {int(k): bytes.fromhex(v) for k, v in scenes.items()}


def compare_tone(
    reference_file: str,
    slot: str | None = None,
    scene: int = 1,
    recorded_file: str | None = None,
    reference_start: float | None = None,
    reference_seconds: float | None = None,
    di_file: str | None = None,
    device: str | None = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Compare ``reference_file`` with a preset scene heard through REAMP (``slot``),
    or with ``recorded_file`` (a WAV of the preset). Saves nothing."""
    from . import pedal_tools
    from .backup import slot_label
    from .levels import SAMPLE_RATE, SILENCE_LUFS, load_di, lufs, play_record, synth_di
    from .preset_builder import _slot_name

    if scene not in (1, 2, 3) or isinstance(scene, bool):
        raise ValueError("scene must be 1, 2 or 3")
    if not slot and not recorded_file:
        raise ValueError("give the slot to hear through REAMP, or recorded_file")
    ref_audio, ref_rate = load_audio(reference_file, reference_start, reference_seconds)
    reference = profile(ref_audio, ref_rate)
    index = pedal_tools._index(slot) if slot else None
    stored = None
    if recorded_file:
        audio, rate = load_audio(recorded_file)
        source = recorded_file
        if index is not None:
            stored = _stored_scenes(index, live=False)
    else:
        assert index is not None
        di = load_di(di_file) if di_file else synth_di()
        play = _play or (lambda signal: play_record(signal, device))
        label = slot_label(index)
        pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
        try:
            stored = _stored_scenes(index, live=True, _rtmidi_module=_rtmidi_module)
            pedal_tools.live_set_scene(scene, _rtmidi_module=_rtmidi_module)
            audio = play(di)
        finally:
            pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
        if lufs(audio) < SILENCE_LUFS:
            raise RuntimeError(
                f"{label} came back silent: put the pedal in REAMP mode (knob 4 > big "
                "knob > SEL REAMP) and check the USB audio device"
            )
        rate, source = SAMPLE_RATE, f"REAMP {label} escena {scene}"
    preset = profile(audio, rate)
    eq = _eq_block(stored[scene]) if stored else None
    result = compare_profiles(reference, preset, eq)
    out: dict[str, Any] = {
        "reference": reference_file,
        "preset_audio": source,
        "reference_profile": reference,
        "preset_profile": preset,
        **result,
        "saved": False,
    }
    if stored is not None:
        name = _slot_name(stored[1])
        out["slot"], out["name"], out["scene"] = slot_label(index), name, scene
        if eq is not None and not eq[1]["_on"]:
            out["advice"].append("el 6-Band EQ de esa escena está apagado: encenderlo")
        if result["eq_changes"]:
            out["proposal"] = {
                "slot": slot_label(index),
                "expect_name": name,
                "changes": [
                    {"block": "EQ", "param": c["param"], "value": c["value"], "scenes": [scene]}
                    for c in result["eq_changes"]
                ],
            }
            out["note"] = (
                f"EQ en pasos de {EQ_DB_PER_UNIT} dB por unidad (aproximado): probar cada "
                "cambio con nux_pedal_live_param, escuchar y medir de nuevo antes de "
                "guardar con nux_pedal_set_params tras el OK del usuario"
            )
    return out
