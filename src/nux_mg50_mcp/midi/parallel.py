"""Check what controls a parallel (DIV/MIX) preset from outside, without saving anything.

Two tests, both on the preset that is playing:

- ``measure_parallel``: through REAMP (see levels.py), measure the preset with the
  stored routing and then with the routing CCs of NUX Audio's official MIDI list
  (channel 16): CC14 = 60 only branch A, 61 only branch B, 62 both; CC15/CC16 = DIV A/B
  level 0..100. If the takes differ the pedal follows those CCs, and the result says
  which branch carries what. The stored preset is reloaded at the end.
- ``watch_exp``: read the edit buffer again and again for a few seconds while the user
  moves the EXP pedal, and report the values the EXP target takes. It shows whether the
  EXP assignment of the preset (for example DIV B level) really moves that control.

Neither writes a stored preset.
"""

from __future__ import annotations

import contextlib
import time
from typing import Any

DIV_ROUTE_CC = 14  # official MIDI list: DIV-A 60, DIV-B 61, DIV-BOTH 62
DIV_ROUTES = {"A": 60, "B": 61, "BOTH": 62}
DIV_A_LEVEL_CC = 15
DIV_B_LEVEL_CC = 16
SAME_DB = 1.0  # takes closer than this count as the same loudness


def _div_mix(scene: bytes) -> dict[str, Any]:
    """Positions and level bytes of the DIV and MIX blocks of a scene."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK
    from .preset_builder import BLOCK_TYPE

    out: dict[str, Any] = {}
    for position in range(CHAIN_SLOTS):
        at = position * CHAIN_SLOT_SIZE
        kind = scene[at + 1] & TYPE_MASK
        if kind == BLOCK_TYPE["DIV"]:
            out["DIV"] = {"position": position, "a_level": scene[at + 4], "b_level": scene[at + 5]}
        elif kind == BLOCK_TYPE["MIX"]:
            out["MIX"] = {
                "position": position,
                "a_level": scene[at + 3],
                "a_pan": scene[at + 4],
                "b_level": scene[at + 5],
                "b_pan": scene[at + 6],
            }
    return out


def measure_parallel(
    slot: str,
    expect_name: str,
    scene: int = 1,
    di_file: str | None = None,
    device: str | None = None,
    _rtmidi_module: Any = None,
    _play: Any = None,
) -> dict[str, Any]:
    """Measure a parallel preset through REAMP with each DIV route and level CC. Live
    only: the stored preset is reloaded at the end, also after an error."""
    from . import pedal_tools
    from .backup import slot_label
    from .levels import SILENCE_LUFS, load_di, lufs, play_record, synth_di
    from .mg50_protocol import _Pedal
    from .preset_builder import _slot_name

    if isinstance(scene, bool) or scene not in (1, 2, 3):
        raise ValueError("scene must be 1, 2 or 3")
    index = pedal_tools._index(slot)
    label = slot_label(index)
    pedal_tools._check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        stored = pedal.read_scenes(index)
    name = _slot_name(stored[1])
    if name != expect_name:
        raise ValueError(f"{label} is {name!r}, not {expect_name!r}; nothing was changed")
    found = _div_mix(stored[scene])
    if "DIV" not in found or "MIX" not in found:
        raise ValueError(f"{label} scene {scene} has no DIV and MIX blocks (no parallel routing)")

    di = load_di(di_file) if di_file else synth_di()
    play = _play or (lambda signal: play_record(signal, device))
    takes: list[dict[str, Any]] = []

    def take(what: str, sends: list[tuple[int, int]]) -> float | None:
        if sends:
            with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
                for cc, value in sends:
                    pedal.send_cc(cc, value)
            time.sleep(0.2)
        value = lufs(play(di))
        heard = value >= SILENCE_LUFS
        takes.append(
            {
                "take": what,
                "sent": ", ".join(f"BF {cc:02X} {v:02X}" for cc, v in sends) or "nothing",
                "lufs": round(value, 1) if heard else None,
            }
        )
        return value if heard else None

    pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    try:
        pedal_tools.live_set_scene(scene, _rtmidi_module=_rtmidi_module)
        stored_lufs = take("stored routing", [])
        if stored_lufs is None:
            raise RuntimeError(
                f"{label} came back silent: put the pedal in REAMP mode "
                "(knob 4 > big knob > SEL REAMP) and check the USB audio device"
            )
        only_a = take("only branch A (CC14 60)", [(DIV_ROUTE_CC, DIV_ROUTES["A"])])
        only_b = take("only branch B (CC14 61)", [(DIV_ROUTE_CC, DIV_ROUTES["B"])])
        both = take("both branches (CC14 62)", [(DIV_ROUTE_CC, DIV_ROUTES["BOTH"])])
        a_full = take("DIV A 100 / B 0 (CC15, CC16)", [(DIV_A_LEVEL_CC, 100), (DIV_B_LEVEL_CC, 0)])
        b_full = take("DIV A 0 / B 100 (CC15, CC16)", [(DIV_A_LEVEL_CC, 0), (DIV_B_LEVEL_CC, 100)])
        none = take("DIV A 0 / B 0 (CC15, CC16)", [(DIV_A_LEVEL_CC, 0), (DIV_B_LEVEL_CC, 0)])
    except BaseException:
        with contextlib.suppress(Exception):  # drop the live changes, keep the original error
            pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
        raise
    # drop the live changes: reload the stored preset, and check it took
    restored = pedal_tools.select_preset(label, _rtmidi_module=_rtmidi_module)
    reloaded = bool(restored and restored.get("verified"))

    def differ(x: float | None, y: float | None) -> bool:
        if x is None or y is None:
            return x is not y
        return abs(x - y) >= SAME_DB

    route_cc = differ(only_a, only_b) or differ(only_a, both) or differ(only_b, both)
    level_cc = differ(a_full, b_full) or differ(a_full, none) or differ(b_full, none)
    findings = [
        "CC14 (DIV-A / DIV-B / DIV-BOTH) changes the sound"
        if route_cc
        else "CC14 made no difference of 1 dB or more",
        "CC15/CC16 (DIV A/B level) change the sound"
        if level_cc
        else "CC15/CC16 made no difference of 1 dB or more",
    ]
    return {
        "slot": label,
        "name": name,
        "scene": scene,
        "stored": found,
        "takes": takes,
        "findings": findings,
        "saved": False,
        "reloaded": reloaded,
        "note": (
            "the stored preset was reloaded; nothing was written"
            if reloaded
            else "the edit buffer does not match the stored preset after reloading: select "
            "another preset and come back before playing; nothing was written"
        ),
    }


def _exp_places(data: bytes, kind: int, model: int) -> list[int]:
    """Chain positions of the block an EXP assignment (type byte, model) points at. The
    type byte is matched with its instance bits first, then without them."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, TYPE_MASK

    for mask in (0xFF, TYPE_MASK):
        places = [
            p
            for p in range(CHAIN_SLOTS)
            if data[p * CHAIN_SLOT_SIZE + 1] & mask == kind & mask
            and (kind & TYPE_MASK == 5 or data[p * CHAIN_SLOT_SIZE + 2] == model)
        ]
        if places:
            return places
    return []


def watch_exp(seconds: float = 10.0, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Read the edit buffer for ``seconds`` while the user moves the EXP pedal and report
    the values of the control the EXP is assigned to, in every scene."""
    from . import pedal_tools
    from .backup import BLOCK_TYPES, CHAIN_SLOT_SIZE, TYPE_MASK
    from .mg50_protocol import _Pedal
    from .preset_builder import EXP_OFFSET

    if isinstance(seconds, bool) or not 2 <= seconds <= 30:
        raise ValueError("seconds must be 2..30")
    pedal_tools._check_ports()
    seen: dict[int, list[int]] = {1: [], 2: [], 3: []}
    target: dict[int, dict[str, Any]] = {}
    reads = 0
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        deadline = time.monotonic() + seconds
        while True:
            buffer = pedal.read_scenes(0, edit_buffer=True)
            reads += 1
            for n, data in buffer.items():
                kind, model, control = data[EXP_OFFSET : EXP_OFFSET + 3]
                if kind & TYPE_MASK in (0, 15):
                    target[n] = {"assigned": None}
                    continue

                places = _exp_places(data, kind, model)
                if control >= CHAIN_SLOT_SIZE - 3:
                    target[n] = {"assigned": [kind, model, control], "bad_control": True}
                    continue
                if len(places) != 1:
                    target[n] = {"assigned": [kind, model, control], "found": len(places)}
                    continue
                at = places[0] * CHAIN_SLOT_SIZE
                value = data[at + 3 + control]
                target[n] = {
                    "block": BLOCK_TYPES.get(kind & TYPE_MASK, f"type {kind}"),
                    "position": places[0],
                    "control_index": control,
                }
                if not seen[n] or seen[n][-1] != value:
                    seen[n].append(value)
            if time.monotonic() >= deadline:
                break
            time.sleep(0.05)
    moved = {n: values for n, values in seen.items() if len(values) > 1}
    return {
        "reads": reads,
        "seconds": seconds,
        "exp_target": target,
        "values_seen": {str(n): v for n, v in seen.items()},
        "moved": bool(moved),
        "note": (
            "the EXP target changed while watching: the pedal drives it"
            if moved
            else "no change seen: either the pedal was not moved, or the edit buffer does "
            "not follow the EXP (then check by ear)"
        ),
    }
