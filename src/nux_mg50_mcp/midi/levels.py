"""Measure and match the loudness of stored presets through the pedal's REAMP mode.

With the pedal in REAMP mode (knob 4 > big knob > SEL REAMP), audio sent to USB OUT 1/2
runs through the active preset and comes back on USB IN 1/2. A dry guitar signal (a
WAV the user recorded, or a synthetic plucked-string riff) is played through each
preset and scene, and the result's integrated loudness is measured (ITU-R BS.1770,
K-weighted, gated LUFS, 48 kHz).

Matching turns, in this order, a switched-on drive pedal's output, the IR block's
LEVEL and an amp's master, live (CC, not saved), measuring after each change, so
nothing is written to a stored preset here: the result is a list of
nux_pedal_set_params changes for the user to confirm.

Needs the "levels" extra (numpy, scipy, sounddevice).
"""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

SAMPLE_RATE = 48000
SILENCE_LUFS = -60.0  # quieter than this: the pedal is not in REAMP mode
MAX_STEP = 15  # largest knob move per take
MAX_SLOTS = 1  # more slots per call hit the client's tool timeout
MAX_TAKES = 6  # adjusting takes per scene, so one preset stays near a minute or two

# K-weighting at 48 kHz (ITU-R BS.1770-4): high shelf, then high pass.
_SHELF = ([1.53512485958697, -2.69169618940638, 1.19839281085285],
          [1.0, -1.69065929318241, 0.73248077421585])  # fmt: skip
_HIGHPASS = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])


def _np() -> Any:
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - depends on install
        raise RuntimeError("install the levels extra: uv sync --extra midi --extra levels") from exc
    return np


def lufs(samples: Any, sample_rate: int = SAMPLE_RATE) -> float:
    """Integrated loudness (LUFS) of ``samples`` shaped (frames,) or (frames, channels)."""
    np = _np()
    from scipy.signal import lfilter

    if sample_rate != SAMPLE_RATE:
        raise ValueError(f"loudness is measured at {SAMPLE_RATE} Hz only")
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    y = lfilter(*_HIGHPASS, lfilter(*_SHELF, x, axis=0), axis=0)
    block, hop = int(0.4 * sample_rate), int(0.1 * sample_rate)
    if len(y) < block:
        return float("-inf")
    starts = range(0, len(y) - block + 1, hop)
    power = np.array([np.mean(y[s : s + block] ** 2, axis=0).sum() for s in starts])
    with np.errstate(divide="ignore"):
        loud = -0.691 + 10 * np.log10(power)
    gated = power[loud > -70]
    if not len(gated):
        return float("-inf")
    relative = -0.691 + 10 * np.log10(gated.mean()) - 10
    with np.errstate(divide="ignore"):
        final = power[(loud > -70) & (loud > relative)]
    return float(-0.691 + 10 * np.log10(final.mean()))


def synth_di(seconds: float = 6.0, sample_rate: int = SAMPLE_RATE) -> Any:
    """A dry guitar-like riff (Karplus-Strong plucks: chords, then single notes) at a
    pickup-like level, so the measurement needs no recording."""
    np = _np()
    rng = np.random.default_rng(7)
    out = np.zeros(int(seconds * sample_rate))
    chords = [(82.4, 123.5, 164.8), (110.0, 164.8, 220.0), (98.0, 146.8, 196.0)]
    notes = [329.6, 293.7, 246.9, 220.0, 196.0, 246.9, 293.7, 329.6][:4]
    events = [(i * 1.0, chord) for i, chord in enumerate(chords + chords[:1])]
    events += [(4.0 + i * 0.4, (f,)) for i, f in enumerate(notes)]
    for start, freqs in events:
        for f in freqs:
            period = int(sample_rate / f)
            length = min(int(1.2 * sample_rate), len(out) - int(start * sample_rate))
            if length <= 0:
                continue
            buf = rng.uniform(-1, 1, period)
            pluck = np.empty(length)
            for i in range(length):
                pluck[i] = buf[i % period]
                buf[i % period] = 0.996 * 0.5 * (buf[i % period] + buf[(i + 1) % period])
            at = int(start * sample_rate)
            out[at : at + length] += pluck
    out *= 10 ** (-12 / 20) / np.max(np.abs(out))  # peaks at -12 dBFS
    return out.astype(np.float32)


def load_di(path: str | Path) -> Any:
    """A mono float signal from a 16/24/32-bit PCM WAV at 48 kHz (first channel)."""
    np = _np()
    try:
        with wave.open(str(path), "rb") as w:
            if w.getframerate() != SAMPLE_RATE:
                raise ValueError(f"{path}: the DI must be {SAMPLE_RATE} Hz")
            width, channels = w.getsampwidth(), w.getnchannels()
            raw = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as exc:
        # wave reads integer PCM only: a 32-bit float export lands here
        raise ValueError(
            f"{path}: not a readable PCM WAV ({exc}); export it as 16 or 24-bit PCM"
        ) from exc
    if width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        ints = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8)
                | (b[:, 2].astype(np.int32) << 16))  # fmt: skip
        ints = np.where(ints >= 1 << 23, ints - (1 << 24), ints)
        data = ints / float(1 << 23)
    elif width in (2, 4):
        dtype = np.int16 if width == 2 else np.int32
        data = np.frombuffer(raw, dtype=dtype) / float(np.iinfo(dtype).max)
    else:
        raise ValueError(f"{path}: unsupported sample width {width}")
    data = data.reshape(-1, channels)[:, 0]
    if len(data) < SAMPLE_RATE:
        raise ValueError(f"{path}: the DI must be at least 1 second long")
    return data.astype(np.float32)


def find_device(sd: Any, name: str | None = None) -> tuple[int, int]:
    """(input, output) device numbers of the pedal's USB audio (or of ``name``)."""
    wanted = (name or "NUX").lower()
    inputs, outputs = [], []
    for number, dev in enumerate(sd.query_devices()):
        if wanted in dev["name"].lower() or (not name and "mg-50" in dev["name"].lower()):
            if dev["max_input_channels"] >= 2:
                inputs.append((number, dev.get("hostapi")))
            if dev["max_output_channels"] >= 2:
                outputs.append((number, dev.get("hostapi")))
    # PortAudio cannot open an input and an output of different host APIs (Windows lists
    # the same device under MME, DirectSound, WASAPI...), so pick a pair that shares one.
    for number_in, api in inputs:
        for number_out, out_api in outputs:
            if out_api == api:
                return number_in, number_out
    raise RuntimeError(
        f"no audio device with {wanted!r} in its name with 2 inputs and 2 outputs "
        "on the same host API; pass the device name"
    )


def play_record(di: Any, device: str | None = None) -> Any:
    """Play ``di`` on the pedal's USB OUT 1/2 and record USB IN 1/2 at the same time."""
    np = _np()
    try:
        import sounddevice as sd
    except ImportError as exc:  # pragma: no cover - depends on install
        raise RuntimeError("install the levels extra: uv sync --extra midi --extra levels") from exc
    pad = np.zeros(int(0.5 * SAMPLE_RATE), dtype=np.float32)  # tails and latency
    signal = np.concatenate([di, pad])
    stereo = np.stack([signal, signal], axis=1)
    try:
        recorded = sd.playrec(
            stereo,
            samplerate=SAMPLE_RATE,
            channels=2,
            device=find_device(sd, device),
            blocking=True,
        )
    except sd.PortAudioError as exc:
        raise RuntimeError(f"USB audio failed: {exc}") from exc
    return recorded[int(0.1 * SAMPLE_RATE) :]


OUTPUT_CONTROLS = ("level", "output", "volume", "vol")
# Order the knobs are tried in, and a first guess of dB per unit (measured afterwards):
# a drive pedal's output first (its level is what makes S2/S3 jump), then the IR
# LEVEL, then an amp's master.
KNOBS = (("EFX", OUTPUT_CONTROLS, 0.3), ("IR", ("level",), 0.24), ("AMP", ("master",), 0.3))


def _knobs(scenes: dict[int, bytes], scene: int) -> list[tuple[str, str, int, float]]:
    """(block, control, current value, guessed dB per unit) of the switched-on blocks
    in ``scene`` that can set its volume, in the order they are tried."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK
    from .pedal_tools import _controls
    from .preset_builder import BLOCK_TYPE, _norm

    data = scenes[scene]
    out = []
    for block, wanted, slope in KNOBS:
        for p in range(CHAIN_SLOTS):
            at = p * CHAIN_SLOT_SIZE
            if data[at + 1] & TYPE_MASK != BLOCK_TYPE[block] or not data[at]:
                continue
            raw = list(data[at + 3 : at + CHAIN_SLOT_SIZE])
            _, controls = _controls(block, data[at + 2], raw)
            names = [_norm(c) for c in controls]
            for want in wanted:
                if want in names:
                    i = names.index(want)
                    out.append((block, controls[i], raw[i], slope))
                    break
            break
    return out


def _ir_level(scenes: dict[int, bytes], scene: int) -> int | None:
    for block, _, value, _ in _knobs(scenes, scene):
        if block == "IR":
            return value
    return None


class _NotLive(Exception):
    """A block of this preset cannot be turned live."""


def _read_stored(index: int, _rtmidi_module: Any = None) -> dict[int, bytes]:
    from .mg50_protocol import _Pedal

    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        return pedal.read_scenes(index)


def match_levels(
    slots: list[str],
    target: float = -20.0,
    tolerance: float = 1.0,
    scenes: list[int] | None = None,
    di_file: str | None = None,
    device: str | None = None,
    targets: dict[int | str, float] | None = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Measure each preset and scene through REAMP and find the volume settings that
    bring it to ``target`` LUFS (or ``targets[scene]`` for the scenes given there; live
    changes only): a switched-on drive pedal's output first, then the IR LEVEL, then an
    amp's master. Returns the measurements and, per slot, the nux_pedal_set_params
    changes that would keep those levels. Saves nothing."""
    from . import pedal_tools
    from .backup import slot_label
    from .preset_builder import _slot_name

    scenes = [1, 2, 3] if scenes is None else scenes
    if not scenes or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes):
        raise ValueError("scenes must be a non-empty list of 1, 2 or 3")
    if not slots or len(slots) > MAX_SLOTS:
        # each scene takes several seconds; long calls hit the client's tool timeout
        raise ValueError(f"give 1..{MAX_SLOTS} slots per call; call again for the rest")
    if not -40 <= target <= -6:
        raise ValueError("target must be between -40 and -6 LUFS")
    scene_targets: dict[int, float] = {}
    if targets is not None:
        if not isinstance(targets, dict):
            raise ValueError("targets must map scene 1, 2 or 3 to a LUFS value")
        for raw_scene, value in targets.items():
            if isinstance(raw_scene, bool) or str(raw_scene).strip() not in {"1", "2", "3"}:
                raise ValueError("targets keys must be scene 1, 2 or 3")
            scene = int(str(raw_scene).strip())
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"target for scene {scene} must be a number")  # noqa: TRY004
            if not -40 <= value <= -6:
                raise ValueError("targets must be between -40 and -6 LUFS")
            scene_targets[scene] = float(value)
    di = load_di(di_file) if di_file else synth_di()
    play = _play or (lambda signal: play_record(signal, device))
    indices = [pedal_tools._index(s) for s in slots]

    def set_live(block: str, control: str, value: int) -> None:
        try:
            pedal_tools.live_set_param(block, control, value, _rtmidi_module=_rtmidi_module)
        except RuntimeError as exc:  # e.g. 2 IR blocks (stereo pair), block moves by scene
            raise _NotLive(str(exc)) from exc

    heard = False  # a first silent take means no REAMP; a later one, a muted scene
    results, proposals = [], []
    for index in indices:
        label = slot_label(index)
        pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
        try:
            stored = _read_stored(index, _rtmidi_module)
            name = _slot_name(stored[1])
            changes = []
            for scene in scenes:
                scene_target = scene_targets.get(scene, target)
                pedal_tools.live_set_scene(scene, _rtmidi_module=_rtmidi_module)
                level = _ir_level(stored, scene)
                before = lufs(play(di))
                if before < SILENCE_LUFS:
                    if not heard:
                        raise RuntimeError(
                            f"{label} scene {scene} came back silent ({before:.1f} LUFS): "
                            "put the pedal in REAMP mode (knob 4 > big knob > SEL REAMP) "
                            "and check the USB audio device"
                        )
                    results.append({
                        "slot": label, "name": name, "scene": scene, "lufs": None,
                        "target_lufs": scene_target, "ir_level": level,
                        "note": "came back silent; not matched",
                    })  # fmt: skip
                    continue
                heard = True
                entry: dict[str, Any] = {
                    "slot": label, "name": name, "scene": scene,
                    "lufs": round(before, 1), "target_lufs": scene_target,
                    "ir_level": level,
                }  # fmt: skip
                results.append(entry)
                if abs(before - scene_target) <= tolerance:
                    continue
                measured, notes, used = before, [], []
                takes = 0
                for block, control, start, slope in _knobs(stored, scene):
                    if abs(measured - scene_target) <= tolerance or takes >= MAX_TAKES:
                        break
                    value, last_value, last_lufs = start, start, measured
                    try:
                        for _ in range(MAX_TAKES):  # a guess, then corrections with the slope seen
                            if takes >= MAX_TAKES:
                                break
                            step = round((scene_target - last_lufs) / slope)
                            step = max(-MAX_STEP, min(MAX_STEP, step))  # tapers are not linear
                            value = max(0, min(100, value + step))
                            if value == last_value:
                                break
                            set_live(block, control, value)
                            now = lufs(play(di))
                            takes += 1
                            moved = now - last_lufs
                            if now < SILENCE_LUFS:
                                why = "mutes the scene"
                            elif abs(moved) >= 0.3 and moved / (value - last_value) <= 0:
                                why = "moves the loudness the wrong way"
                            elif abs(moved) < 0.2 and abs(value - last_value) >= 5:
                                why = "barely changes the loudness"
                            elif abs(now - scene_target) > abs(last_lufs - scene_target) + 0.3:
                                # overshot: put it back and retry with the slope just seen
                                set_live(block, control, last_value)
                                slope = max(0.02, moved / (value - last_value))
                                value = last_value
                                continue
                            else:
                                why = ""
                            if why:  # put it back and leave it to the next knob
                                set_live(block, control, last_value)
                                notes.append(
                                    f"{block} {control} {value} {why}; left at {last_value}"
                                )
                                break
                            if abs(moved) >= 0.3:
                                slope = max(0.02, moved / (value - last_value))
                            last_value, last_lufs = value, now
                            if abs(now - scene_target) <= tolerance or value in (0, 100):
                                break
                    except _NotLive as exc:
                        notes.append(f"{block} {control} cannot be changed live ({exc})")
                        continue
                    measured = last_lufs
                    if last_value != start:
                        used.append(f"{block} {control} {start}->{last_value}")
                        changes.append({"block": block, "param": control,
                                        "value": last_value, "scenes": [scene]})  # fmt: skip
                if used:
                    entry.update(changed=used, new_lufs=round(measured, 1))
                if abs(measured - scene_target) > tolerance:
                    notes.append(
                        "could not reach the target"
                        + ("" if _knobs(stored, scene) else ": no EFX, IR or AMP master on")
                    )
                if notes:
                    entry["note"] = "; ".join(notes)
            if changes:
                proposals.append({"slot": label, "expect_name": name, "changes": changes})
        finally:
            # drop the live changes, also when a take fails: reload the stored preset
            pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    return {
        "target_lufs": target,
        "targets": {str(scene): value for scene, value in scene_targets.items()},
        "di": di_file or "synthetic riff",
        "measurements": results,
        "proposals": proposals,
        "saved": False,
        "note": "apply a proposal with nux_pedal_set_params after the user's OK",
    }
