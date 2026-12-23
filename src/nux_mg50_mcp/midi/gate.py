"""Calibrate the noise gate of a stored preset through the pedal's REAMP mode.

A synthetic dry signal is played through each scene: a few seconds of pickup noise
(mains hum at 50 Hz and its odd harmonics, plus hiss) and then a chord that dies away
like a real one, with the same noise under it. Each take measures

- the noise left in the silence before the chord (RMS dBFS of the output), and
- how much of the chord's tail survives, compared with a take with the gate off.

Delay and reverb are switched off live while measuring, so one take's echoes do not
land in the next take's silence. A block that cannot be switched off live is listed
under ``measured_with``, and one that sits before the gate gets a ``tail_note``.

Unless the stored SENS already brings the silence under ``QUIET_DB`` and keeps the
tail, the gate's SENS is then moved live (CC, not saved) to the lowest value that brings
the silence under ``QUIET_DB``, and the tail loss at that value is reported, so the
result is a nux_pedal_set_params proposal for the user to confirm. Nothing is saved.

Needs the "levels" extra (numpy, scipy, sounddevice).
"""

from __future__ import annotations

from typing import Any

from .levels import SAMPLE_RATE, SILENCE_LUFS, _np, lufs, play_record

QUIET_DB = -65.0  # silence quieter than this (RMS dBFS at the output, about 45 dB under a
# preset levelled to -20 LUFS) needs no more gate
TAIL_LOSS_DB = 3.0  # a gate that takes more than this off the chord's tail cuts it
MAX_SLOTS = 1
MAX_TAKES = 4  # SENS takes per scene after the gate-off and stored takes
PRE_ROLL = 2.5  # seconds of noise before the chord
NOISE_WINDOW = (1.5, 2.3)  # where the silence is measured (play_record drops the first
# 0.1 s, so this ends 0.1 s plus the latency before the chord)
TAIL_WINDOW = (1.5, 2.5)  # seconds after the chord: where a gate cuts the sustain
CHORD_SECONDS = 4.5
FLOOR_DB = -120.0  # digital silence (a closed gate) reads as this, not -inf (not JSON)
# (hum, hiss) RMS in dBFS at the input, for a bridge humbucker and a single coil
PICKUP_NOISE = {"hb": (-70.0, -80.0), "sc": (-58.0, -78.0)}


def gate_di(pickup: str = "hb", sample_rate: int = SAMPLE_RATE) -> Any:
    """Pickup noise alone for PRE_ROLL seconds, then a decaying E chord over it."""
    np = _np()
    if pickup not in PICKUP_NOISE:
        raise ValueError(f"pickup must be one of {sorted(PICKUP_NOISE)}")
    rng = np.random.default_rng(11)
    n = int((PRE_ROLL + CHORD_SECONDS) * sample_rate)
    t = np.arange(n) / sample_rate
    hum_db, hiss_db = PICKUP_NOISE[pickup]
    hum = sum(np.sin(2 * np.pi * f * t) / k for k, f in ((1, 50), (2, 150), (3, 250)))
    hum *= 10 ** (hum_db / 20) / np.sqrt(np.mean(hum**2))
    hiss = rng.standard_normal(n) * 10 ** (hiss_db / 20)
    start = int(PRE_ROLL * sample_rate)
    tc = t[: n - start]
    chord = sum(
        np.sin(2 * np.pi * f * tc + rng.uniform(0, 6.3)) / k
        for k, f in enumerate((82.4, 123.5, 164.8, 207.7, 246.9, 329.6), start=1)
    )
    chord *= np.exp(-tc / 0.6)  # about -60 dB after 4 s, like a plucked string
    chord *= 10 ** (-12 / 20) / np.max(np.abs(chord))
    out = hum + hiss
    out[start:] += chord
    return out.astype(np.float32)


def _db(x: Any) -> float:
    np = _np()
    power = float(np.mean(np.asarray(x, dtype=np.float64) ** 2))
    return max(FLOOR_DB, float(10 * np.log10(power))) if power > 0 else FLOOR_DB


def measure(recorded: Any, sample_rate: int = SAMPLE_RATE) -> tuple[float, float]:
    """(noise dBFS in the silence, tail dBFS) of a take recorded from gate_di."""
    np = _np()
    x = np.asarray(recorded, dtype=np.float64)
    mono = x.mean(axis=1) if x.ndim == 2 else x

    def window(a: float, b: float) -> Any:
        return mono[int(a * sample_rate) : int(b * sample_rate)]

    noise = _db(window(*NOISE_WINDOW))
    tail = _db(window(PRE_ROLL + TAIL_WINDOW[0], PRE_ROLL + TAIL_WINDOW[1]))
    return round(float(noise), 1), round(float(tail), 1)


def _tail_blocks(scenes: dict[int, bytes], scene: int) -> list[tuple[str, bool]]:
    """(block, sits before the gate) for the delay and reverb blocks switched on in the
    scene. They are turned off live while calibrating: their tails would carry one take's
    chord into the next take's silence. A gate after them also cuts their echoes, which
    the measurement then misses, so the caller says so."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK
    from .preset_builder import BLOCK_TYPE

    data = scenes[scene]

    def position(block: str, on_only: bool) -> int | None:
        for p in range(CHAIN_SLOTS):
            at = p * CHAIN_SLOT_SIZE
            if (data[at] or not on_only) and data[at + 1] & TYPE_MASK == BLOCK_TYPE[block]:
                return p
        return None

    gate_at = position("NG", on_only=False)
    found = []
    for block in ("DLY", "RVB"):
        at = position(block, on_only=True)
        if at is not None:
            found.append((block, gate_at is not None and at < gate_at))
    return found


def _gate(scenes: dict[int, bytes], scene: int) -> tuple[bool, int | None]:
    """(switched on, SENS) of the scene's noise gate; SENS None when it has none."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK
    from .pedal_tools import _controls
    from .preset_builder import BLOCK_TYPE, _norm

    data = scenes[scene]
    for p in range(CHAIN_SLOTS):
        at = p * CHAIN_SLOT_SIZE
        if data[at + 1] & TYPE_MASK != BLOCK_TYPE["NG"]:
            continue
        raw = list(data[at + 3 : at + CHAIN_SLOT_SIZE])
        _, controls = _controls("NG", data[at + 2], raw)
        names = [_norm(c) for c in controls]
        if "sens" in names:
            return bool(data[at]), raw[names.index("sens")]
    return False, None


def calibrate_gate(
    slots: list[str],
    scenes: list[int] | None = None,
    pickup: str = "hb",
    device: str | None = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Find, per scene, the lowest noise-gate SENS that silences the pickup noise (or keep
    the stored one when it already does and keeps the tail), and how much of a chord's
    tail the gate takes at that value (live changes only)."""
    from . import pedal_tools
    from .backup import slot_label
    from .levels import _read_stored
    from .preset_builder import _slot_name

    scenes = [1, 2, 3] if scenes is None else scenes
    if not scenes or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes):
        raise ValueError("scenes must be a non-empty list of 1, 2 or 3")
    if not slots or len(slots) > MAX_SLOTS:
        raise ValueError(f"give 1..{MAX_SLOTS} slots per call; call again for the rest")
    di = gate_di(pickup)
    play = _play or (lambda signal: play_record(signal, device))
    index = pedal_tools._index(slots[0])
    label = slot_label(index)
    results, changes = [], []
    heard = False  # a first silent take means no REAMP; a later one, a muted scene
    pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    try:
        stored = _read_stored(index, _rtmidi_module)
        name = _slot_name(stored[1])
        for scene in scenes:
            pedal_tools.live_set_scene(scene, _rtmidi_module=_rtmidi_module)
            on, sens = _gate(stored, scene)
            muted, kept, before_gate = [], [], []
            for block, before in _tail_blocks(stored, scene):
                try:
                    done = pedal_tools.live_set_block(block, False, _rtmidi_module=_rtmidi_module)
                except RuntimeError:  # e.g. two of them: measure with its tail
                    kept.append(block)
                    continue
                if done.get("scene") is None:  # the pedal did not switch it off
                    kept.append(block)
                    continue
                muted.append(block)
                if before:
                    before_gate.append(block)
            tails: dict[str, Any] = {}
            if muted:
                tails["measured_without"] = muted
            if kept:
                tails["measured_with"] = kept
            if before_gate:
                tails["tail_note"] = (
                    f"{', '.join(before_gate)} sits before the gate, which also cuts its echoes; "
                    "the tail loss here does not include them"
                )
            take = play(di)
            if lufs(take) < SILENCE_LUFS:
                if not heard:
                    raise RuntimeError(
                        f"{label} scene {scene} came back silent: put the pedal in REAMP mode "
                        "(knob 4 > big knob > SEL REAMP) and check the USB audio device"
                    )
                results.append({"slot": label, "name": name, "scene": scene, "gate_on": on,
                                "sens": sens, "note": "silent; not calibrated",
                                **tails})  # fmt: skip
                continue
            heard = True
            noise_now, tail_now = measure(take)
            entry: dict[str, Any] = {"slot": label, "name": name, "scene": scene,
                                     "gate_on": on, "sens": sens, "noise_db": noise_now}  # fmt: skip
            entry.update(tails)
            results.append(entry)
            if sens is None or not on:
                entry["note"] = "no noise gate on in this scene; nothing to calibrate"
                continue
            try:
                pedal_tools.live_set_block("NG", False, _rtmidi_module=_rtmidi_module)
            except RuntimeError as exc:  # e.g. the gate moves or changes model by scene
                entry["note"] = f"the gate cannot be changed live ({exc}); not calibrated"
                continue
            noise_off, tail_ref = measure(play(di))
            pedal_tools.live_set_block("NG", True, _rtmidi_module=_rtmidi_module)
            entry.update(noise_without_gate_db=noise_off,
                         tail_loss_db=round(max(0.0, tail_ref - tail_now), 1))  # fmt: skip
            seen = {sens: (noise_now, tail_now)}
            if noise_off <= QUIET_DB:
                # quiet without a gate: only make sure the gate is not cutting the tail
                best = sens
                if tail_ref - tail_now > TAIL_LOSS_DB:
                    lo, hi = 0, sens  # tail kept at lo (no gate), cut at hi
                    for _ in range(MAX_TAKES):
                        if hi - lo <= 3:
                            break
                        mid = (lo + hi) // 2
                        pedal_tools.live_set_param("NG", "sens", mid, _rtmidi_module=_rtmidi_module)
                        seen[mid] = measure(play(di))
                        if tail_ref - seen[mid][1] > TAIL_LOSS_DB:
                            hi = mid
                        else:
                            lo = mid
                    best = lo
                    if best not in seen:  # lo never measured (0): take it, to report it
                        pedal_tools.live_set_param(
                            "NG", "sens", best, _rtmidi_module=_rtmidi_module
                        )
                        seen[best] = measure(play(di))
                    entry["note"] = (
                        "quiet without the gate; SENS lowered so the tail rings"
                        if sens - best >= 3
                        else f"quiet without a gate; SENS {best} keeps the tail (small change)"
                    )
                else:
                    entry["note"] = "quiet already and the tail rings; leave it"
            elif noise_now <= QUIET_DB and tail_ref - tail_now <= TAIL_LOSS_DB:
                best = sens  # silences the noise and keeps the tail: no search needed
                entry["note"] = "the stored SENS silences the noise and keeps the tail; leave it"
            else:
                ok = noise_now <= QUIET_DB  # True once hi is known to silence the noise
                lo, hi = (0, sens) if ok else (sens, 100)
                for _ in range(MAX_TAKES):
                    if ok and hi - lo <= 3:
                        break
                    mid = (lo + hi + 1) // 2 if hi - lo > 3 else hi
                    if mid in seen:
                        break
                    pedal_tools.live_set_param("NG", "sens", mid, _rtmidi_module=_rtmidi_module)
                    seen[mid] = measure(play(di))
                    if seen[mid][0] <= QUIET_DB:
                        hi, ok = mid, True
                    else:
                        lo = mid
                best = hi if ok else None
                if best is None:
                    entry["note"] = (
                        f"SENS up to {lo} does not bring the silence under {QUIET_DB:.0f} dBFS; "
                        "the noise may come after the gate or the gain is very high"
                    )
            if best is not None and best in seen:
                noise_best, tail_best = seen[best]
                entry.update(proposed_sens=best, noise_at_proposed_db=noise_best,
                             tail_loss_at_proposed_db=round(max(0.0, tail_ref - tail_best), 1))  # fmt: skip
                if tail_ref - tail_best > TAIL_LOSS_DB and "note" not in entry:
                    entry["note"] = (
                        "silencing the noise also shortens the tail; raise the gate's DECAY "
                        "or accept a little noise"
                    )
                if abs(best - sens) >= 3:
                    changes.append({"block": "NG", "param": "sens", "value": best,
                                    "scenes": [scene]})  # fmt: skip
            pedal_tools.live_set_param("NG", "sens", sens, _rtmidi_module=_rtmidi_module)
    finally:
        pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    proposals = [{"slot": label, "expect_name": name, "changes": changes}] if changes else []
    return {
        "pickup": pickup,
        "quiet_db": QUIET_DB,
        "measurements": results,
        "proposals": proposals,
        "saved": False,
        "note": "apply a proposal with nux_pedal_set_params after the user's OK",
    }
