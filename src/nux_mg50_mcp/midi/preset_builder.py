"""Build MG-50Li preset scenes from a readable spec and write them to an empty slot.

Model order and control order come from the parameter table of the MG-50Li manual
(firmware V1.0.8, pages 14 to 20). It was checked against the user presets 90A to 91B,
made in NUX Audio 1.1.7 on firmware 1.1.1: every model index and control position
there matches (EFX Dist One 3, T Screamer 4, Muff Fuzz 10, Red Fuzz 12; MOD CE-1 0,
CE-2 1, Detune 4, Flanger 5, Tremolo 10; DLY Analog 0, Digi 1, Tape 3; RVB Hall 1,
Plate 2, Spring 3, Shimmer 4; CMP Rose 0, Studio 2; IR cab = position in the IR list).

Bytes the manual does not name (amp power section, hidden trailing bytes, the area
after the chain) are copied from real presets: each block starts from a reference
instance of the same model found in a backup, and the area after the chain (CTRL,
EXP, name) starts from a template preset.

A spec looks like::

    {
      "slot": "91C", "name": "REVERSO LUSH",
      "exp": ["DLY", "Reverse", "mix"],
      "chain": [
        {"block": "NG", "model": "Noise Gate", "params": {"sens": 15, "decay": 50}},
        {"block": "AMP", "model": "Twin Rvb", "params": {"gain": 30}},
        ...
      ],
      "scenes": {"1": {"off": ["EFX"]}, "2": {"params": {"RVB": {"level": 50}}}}
    }

Optional keys:

- ``"ctrl"``: what the CTRL switches do, in every scene. A string sets the pedal's
  own CTRL footswitch; a dict sets any of ``footswitch``, ``external1``,
  ``external2``. Values: ``"TAP"``, ``"SCENE"``, ``"NONE"`` or a block of the chain.
- ``"exp2"``: like ``"exp"`` but for an external expression pedal (bytes 311..313;
  same layout as EXP1, inferred, never seen set in a real preset).
- ``"branch_b"``: parallel routing. Put ``{"block": "DIV"}`` and ``{"block": "MIX"}`` in
  ``"chain"`` (row A); the blocks between them are branch A and ``"branch_b"`` lists
  branch B (row B of NUX Audio, up to 7 blocks). A block in branch B may repeat a block
  of row A (a second AMP, IR, DLY...); scene rules call that copy ``"AMP2"``, ``"IR2"``.
  Verified on the pedal by REAMP in 89C (2026-12-13): row B is branch B, DIV A/B levels
  mix both branches, scene byte 288 must be 2 and the DIV's first byte must be 2
  (0 made the output silent).
- per scene ``"models"``: another model for a block in that scene only, e.g.
  ``{"EFX": {"model": "Red Fuzz", "params": {"gain": 70}}}``; the block keeps its
  place in the chain. For the IR this picks another cab (56 factory presets change the
  cab by scene). Not allowed for DIV, MIX or a block the EXP pedal controls.
- IR models: the named factory cabs of the catalog (``CATALOG["IR"]["slots"]``;
  unnamed slots are refused), or a user IR "U61".."U120" (cab byte 60..119).

Values are the raw 0..100 bytes the pedal stores (for the 6-band EQ 50 is flat).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from ..device_catalog import (
    BLOCK_ALIASES,
    BLOCK_TYPE,
    CATALOG,
    INSTANCE_2,
    PROBABLE_BLOCKS,
    block_mapping_note,
    resolve_block_label,
    resolve_control_alias,
    resolve_model_alias,
)
from .backup import AMP_ORDER, CHAIN_OFFSET, CHAIN_SLOT_SIZE, CHAIN_SLOTS, ROW_A_SLOTS, TYPE_MASK
from .mg50_protocol import SCENE_BASE, SCENE_SIZE

CHAIN_BYTES = CHAIN_SLOTS * CHAIN_SLOT_SIZE  # 288: the chain area of a scene
NAME_OFFSET = 318  # inside a scene
NAME_LENGTH = 16  # longest name accepted
NAME_FIELD = 24  # zeroed before writing the name (byte 342 is not part of it)
PRESET_VOLUME_OFFSET = 342  # inside a scene: preset volume byte, 50 = 0 dB
PRESET_VOLUME_DB_MIN = -12
PRESET_VOLUME_DB_MAX = 12
EXP_OFFSET = 308  # inside a scene: block type, model, control
EXP2_OFFSET = 311  # external expression pedal, same layout (inferred)
CTRL_OFFSETS = {"footswitch": 316, "external1": 314, "external2": 315}
CTRL_SPECIAL = {"NONE": 15, "TAP": 16, "SCENE": 17}  # verified in NUX Audio, 2026-12-12
EMPTY_NAME = "USER'S EMPTY"
SPEC_KEYS = frozenset(
    {"slot", "name", "exp", "exp2", "ctrl", "chain", "branch_b", "scenes", "preset_volume_db"}
)
BLOCK_KEYS = frozenset({"block", "model", "params", "enabled"})
SCENE_MODEL_KEYS = frozenset({"model", "params"})

# BLOCK_TYPE is the unified table in device_catalog (re-exported here for callers).
PARALLEL_FLAG_OFFSET = 288  # inside a scene: 2 with a DIV block, 0 without (all factory)
ROW_B_FIRST = 9  # chain position of row B's first cell
ROW_B_SLOTS = 7  # positions 9..15
# Chain position of S/R Ch 2 in factory presets 18B/60B: row B cell 4 (position 13).
# Without DIV/MIX, the second S/R continues the serial chain from there.
SERIAL_SR2_POSITION = 13
DIV_MODE = 2  # first DIV byte in every factory preset; 0 silenced the pedal in a test

# Manual order = model index; controls in manual order = byte order.
MODELS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "NG": [
        ("Noise Gate", ("sens", "decay")),
        ("Hum Noise", ("freq", "harmo", "mode")),
    ],
    "CMP": [
        ("Rose Comp", ("sustain", "level")),
        ("K Comp", ("sustain", "level", "clipping")),
        ("Studio Comp", ("thr", "ratio", "gain", "release")),
    ],
    "EFX": [
        ("Distortion+", ("output", "sensitivity")),
        ("RC Boost", ("gain", "vol", "bass", "treble")),
        ("AC Boost", ("gain", "vol", "bass", "treble")),
        ("Dist One", ("level", "tone", "drive")),
        ("T Screamer", ("drive", "tone", "level")),
        ("Blues Drv", ("level", "tone", "gain")),
        ("Morning Drv", ("volume", "drive", "tone")),
        ("Eat Dist", ("distortion", "filter", "volume")),
        ("Red Dirt", ("drive", "tone", "level")),
        ("Crunch", ("volume", "tone", "gain")),
        ("Muff Fuzz", ("volume", "tone", "sustain")),
        ("Katana", ("boost", "volume")),
        ("Red Fuzz", ("gain", "tone", "output")),
        ("ST Singer", ("volume", "gain", "filter")),
        ("Touch Wah", ("type", "decay", "sens.", "up/down", "level")),
        ("Nob ODR", ("drive", "level", "spectrum")),
        ("Screamer", ("drive", "tone", "level")),
        ("Crazy Pro OD", ("volume", "drive", "bass", "treble")),
        ("Horseman OD", ("gain", "treble", "output")),
        ("Full-OD HP", ("volume", "drive", "tone")),
        ("Full-OD LP", ("volume", "drive", "tone")),
        ("British OD", ("drive", "tone", "volume")),
        ("Riv Blueflog Stack", ("level", "gain", "tone")),
        ("Riv Blueflog Combo", ("level", "gain", "tone")),
        ("Turbo OD", ("level", "tone", "drive")),
        ("OD/Dist", ("level", "tone", "drive")),
        ("80s' Dist", ("level", "tone", "dist")),
        ("90s' Heavy Dist", ("level", "bass", "treble", "dist")),
        ("Oct Bassline", ("dry", "range", "sub")),
        ("Mono Octave", ("sub", "dry", "up")),
    ],
    "EQ": [
        ("6-Band EQ", ("100", "220", "500", "1.2k", "2.6k", "6.4k", "level")),
        ("Align EQ", ("hpf", "110", "340", "660", "1300", "2600", "5000", "volume")),
        (
            "10-Band EQ",
            ("vol", "31.25", "62.5", "125", "250", "500", "1k", "2k", "4k", "8k", "16k", "gain"),
        ),
    ],
    "DLY": [
        ("Analog Delay", ("repeat", "echo", "inten.")),
        ("Digi Delay", ("e.level", "f.back", "d.time")),
        ("Modulation", ("time", "level", "mod", "repeat")),
        ("Tape Echo", ("time", "level", "repeat")),
        ("Reverse", ("time", "mix", "f.back")),
        ("Pan Delay", ("time", "repeat", "d.level")),
        ("Phi Delay", ("mix", "repeats", "time")),
        ("Stereo Delay", ("l.level", "l.repeat", "l.time", "r.level", "r.repeat", "r.time")),
    ],
    "RVB": [
        ("Room", ("decay", "tone", "level")),
        ("Hall", ("decay", "pre.d", "liveliness", "level")),
        ("Plate", ("decay", "level")),
        ("Spring", ("decay", "level")),
        ("Shimmer", ("mix", "decay", "shim")),
        ("Damp", ("mix", "depth")),
    ],
    # S/R: mode 0 branch / 1 serial; send and return are raw 0..100 with 50 = 0 dB
    # (every factory S/R block stores 0/1, 50, 50). Index 0 is S/R Ch 1 (first
    # instance, type 9); index 1 is S/R Ch 2 (second instance, type 41), observed in
    # factory presets 18B/60B as the serial continuation in row B (position 13).
    "S/R": [
        ("S/R Ch 1", ("mode", "send 1", "return 1")),
        ("S/R Ch 2", ("mode", "send 2", "return 2")),
    ],
    # DIV: the first byte is fixed (DIV_MODE); A/B level 100 = unity (factory 2, 100, 100).
    "DIV": [
        ("Split", ("mode", "a level", "b level")),
    ],
    # MIX: pan 50 = center (factory 100, 50, 100, 50).
    "MIX": [
        ("Mix", ("a level", "a pan", "b level", "b pan")),
    ],
    "MOD": [
        ("CE-1", ("inten.", "depth", "rate")),
        ("CE-2", ("rate", "depth")),
        ("ST.Chorus", ("inten.", "width", "rate")),
        ("Vibrator", ("rate", "depth")),
        ("Detune", ("shift-l", "mix", "shift-r")),
        ("Flanger", ("level", "rate", "width", "f.back")),
        ("Phaser 90", ("speed",)),
        ("Phaser 100", ("intensity", "speed")),
        ("S.C.F", ("speed", "width", "cho/ch/fl", "inten.")),
        ("U-Vibe", ("speed", "volume", "inten.", "ch/vib")),
        ("Tremolo", ("rate", "depth")),
        ("Rotary", ("balance", "speed")),
        ("Harmonist", ("key", "minor/major", "harmo", "blend")),
        ("SCH-1", ("rate", "depth", "tone")),
        ("Pan", ("rate", "depth", "waveform", "mix")),
    ],
    # WAH and P.L: model order and control order come from the device catalog, which
    # follows the manual. Their block type ids (10 and 12) are probable mappings only
    # (data shape + manual); read/built with a warning until confirmed in NUX Audio.
    "WAH": [(name, tuple(controls)) for name, controls in CATALOG["WAH"]["models"].items()],
    "PL": [(name, tuple(controls)) for name, controls in CATALOG["PL"]["models"].items()],
}

# Empty registry kept for callers that imported it: every model in MODELS is writable,
# including S/R Ch 2 (raw mode/send/return bytes verified in 89C).
READ_ONLY_MODELS: dict[str, dict[int, tuple[str, tuple[str, ...]]]] = {}

# IR block: model byte is 0, the first control is the cab (position in this list).
# The manual's table in device_catalog is the single source of truth; None marks a
# position with no name in the manual, kept as a gap so indices stay aligned with the
# pedal (it shows as "#N" when reading and is refused when choosing a cab by name).
IR_CABS: tuple[str | None, ...] = tuple(CATALOG["IR"]["slots"])
IR_CONTROLS = ("cab", "mic", "position", "level", "low cut", "high cut", "pan")
# User IRs (U61..U120 in NUX Audio) are cab bytes 60..119: factory presets 14B and 15A
# store 60 for U61, and the live CC that picked U62 in capture 04 sent 61.
USER_IR_FIRST_CAB = 60
USER_IR_COUNT = 60


def user_ir_cab(model: str) -> int | None:
    """Cab byte for a user IR model "U61".."U120", or None for any other name."""
    text = str(model).strip().upper()
    if not text.startswith("U") or not text[1:].isdigit():
        return None
    number = int(text[1:])
    first = USER_IR_FIRST_CAB + 1
    if not first <= number < first + USER_IR_COUNT:
        raise ValueError(f"user IR {model!r} is not valid (use U61..U120)")
    return number - 1


def ir_cab_name(cab: int) -> str:
    """The name NUX Audio shows for an IR cab byte; unnamed catalog slots show "#N"."""
    if 0 <= cab < len(IR_CABS):
        name = IR_CABS[cab]
        if name is not None:
            return name
    if USER_IR_FIRST_CAB <= cab < USER_IR_FIRST_CAB + USER_IR_COUNT:
        return f"U{cab + 1}"
    return f"#{cab}"


# MOD and DLY carry one hidden byte after their controls; every captured preset has 6.
HIDDEN_AFTER_CONTROLS = {"MOD": 6, "DLY": 6}


def preset_volume_raw(db: int) -> int:
    """Raw byte 342 of a scene for a whole-dB preset volume (-12..12).

    Verified on the pedal (89C, 2026-12-14): +6 dB stored 75, +5 dB stored 70,
    +3 dB stored 62, raw 25 displayed -6 dB and 50 is 0 dB. The conversion is
    ``floor(50 + db * 50 / 12)``; 0 -> -12 dB, 50 -> 0 dB, 100 -> +12 dB."""
    if isinstance(db, bool) or not isinstance(db, int) or not -12 <= db <= 12:
        raise ValueError(
            "preset_volume_db must be a whole number from -12 to 12 (the pedal stores "
            "whole-dB preset-volume steps in scene byte 342)"
        )
    return max(0, min(100, math.floor(50 + db * 50 / 12)))


def preset_volume_level(raw: int) -> int:
    """Whole dB shown by NUX Audio for a raw preset-volume byte (50 = 0 dB)."""
    return round((raw - 50) * 12 / 50)


def _norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def model_info(block: str, model: str) -> tuple[int, tuple[str, ...]]:
    """(model index, control names in byte order) for a block and model name."""
    block = BLOCK_ALIASES.get(str(block).upper(), str(block).upper())
    if block == "AMP":
        model = resolve_model_alias("AMP", model)
        names = [_norm(m) for m in AMP_ORDER]
        if _norm(model) not in names:
            raise ValueError(f"unknown AMP model {model!r}")
        index = names.index(_norm(model))
        controls = CATALOG["AMP"]["models"].get(AMP_ORDER[index])
        if not controls:
            raise ValueError(f"AMP model {model!r} has no known controls")
        return index, tuple(controls)
    if block == "IR":
        model = resolve_model_alias("IR", model)
        user = user_ir_cab(model)
        if user is not None:
            return user, IR_CONTROLS
        wanted = _norm(model)
        for index, cab in enumerate(IR_CABS):
            if cab is not None and _norm(cab) == wanted:
                return index, IR_CONTROLS
        raise ValueError(f"unknown IR cab {model!r}")
    if block not in MODELS:
        raise ValueError(f"block {block!r} is not supported by the builder")
    model = resolve_model_alias(block, model)
    for index, (name, controls) in enumerate(MODELS[block]):
        if _norm(name) == _norm(model):
            return index, controls
    raise ValueError(f"unknown {block} model {model!r}")


def control_range(block: str, model: str, control: str) -> tuple[int, int]:
    """Lowest and highest raw byte a control takes.

    AMP switches and WAH/P.L controls use the catalog rules (small enums, ``range``
    1..6, P.L ``min`` 0..50 / ``max`` 51..100); S/R and DIV modes are fixed enums;
    everything else is 0..100. ``model`` is the catalog model name.
    """
    if block == "S/R" and _norm(control) == "mode":
        return 0, 1
    if block == "DIV" and _norm(control) == "mode":
        return 0, DIV_MODE
    if block == "AMP":
        rules = CATALOG["AMP"]["models"].get(model) or {}
    elif block in {"WAH", "PL"}:
        rules = CATALOG[block]["models"].get(model) or {}
    else:
        return 0, 100
    rule = rules.get(control)
    if isinstance(rule, list):
        return 0, len(rule) - 1
    if isinstance(rule, dict) and rule.get("type") == "boolean":
        return 0, 1
    if isinstance(rule, dict):
        low, high = rule.get("min"), rule.get("max")
        if isinstance(low, int) and isinstance(high, int):
            return low, high
    return 0, 100


def control_limit(block: str, model: str, control: str) -> int:
    """Highest raw byte a control takes (see control_range)."""
    return control_range(block, model, control)[1]


def _user_slot(slot: str) -> bool:
    return "90A" <= slot <= "91B"  # the presets Fuad made in NUX Audio 1.1.7


def find_reference(backup: Any, block: str, model: str) -> list[int] | None:
    """15 control bytes to start a block from, taken from real presets in ``backup``.

    IR: an IR the user made in NUX Audio (mono, any cab) wins, since factory IRs are
    often stereo pairs; otherwise an instance with the same cab. Other blocks: among
    all instances of the model, the one whose unnamed bytes (power section, hidden
    bytes) are the most common pattern, so one odd factory preset is not copied.
    """
    from collections import Counter

    index, controls = model_info(block, model)
    type_id = BLOCK_TYPE[block]
    found: list[tuple[str, list[int]]] = []
    for preset in backup.blocks:
        if preset.empty:
            continue
        for scene in (1, 2, 3):
            for entry in preset.chain(scene):
                if entry["type_id"] & TYPE_MASK != type_id:
                    continue
                raw = list(entry["params_raw"])
                if block == "IR":
                    if _user_slot(preset.slot) or raw[0] == index:
                        found.append((preset.slot, raw))
                elif entry["model_index"] == index:
                    found.append((preset.slot, raw))
    if not found:
        return None
    if block == "IR":
        user = [raw for slot, raw in found if _user_slot(slot)]
        return user[0] if user else found[0][1]
    named = len(controls)
    patterns = Counter(tuple(raw[named:]) for _, raw in found)
    best = patterns.most_common(1)[0][0]
    return next(raw for _, raw in found if tuple(raw[named:]) == best)


def _block_bytes(entry: dict[str, Any], enabled: bool, reference: list[int] | None) -> bytes:
    block, model = entry["block"], entry["model"]
    index, controls = model_info(block, model)
    if block == "AMP":
        catalog_model = AMP_ORDER[index]
    elif block in MODELS:
        catalog_model = MODELS[block][index][0]
    else:
        catalog_model = model
    raw = list(reference) if reference else [0] * 15
    if reference is None and block in HIDDEN_AFTER_CONTROLS:
        raw[len(controls)] = HIDDEN_AFTER_CONTROLS[block]
    if reference is None and block == "S/R":
        # Send and return at 0 dB, as every factory S/R block. S/R Ch 1 is branch
        # (0) by default; S/R Ch 2 is serial (1), its observed factory value.
        raw[0] = 1 if index == 1 else 0
        raw[1] = raw[2] = 50
    if reference is None and block == "DIV":
        raw[0:3] = [DIV_MODE, 100, 100]
    if reference is None and block == "MIX":
        raw[0:4] = [100, 50, 100, 50]
    params = {
        _norm(resolve_control_alias(block, catalog_model, str(k))): v
        for k, v in entry.get("params", {}).items()
    }
    if block == "S/R" and index == 1 and "mode" not in params:
        # The only observed S/R Ch 2 is serial (mode 1); keep that default even when a
        # reference block in the backup stores something else.
        raw[0] = 1
    names = [_norm(c) for c in controls]
    for key, value in params.items():
        if key not in names:
            raise ValueError(f"{block} {model}: unknown control {key!r}; known {controls}")
        if block == "IR" and key == "cab":
            raise ValueError('IR: choose the cab with "model", not with the cab control')
        if block == "DIV" and key == "mode":
            raise ValueError("DIV mode is fixed at 2 (another value silenced the pedal)")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError(f"{block} {model} {key}: value must be an integer 0..100")
        position = names.index(key)
        low, high = control_range(block, catalog_model, controls[position])
        if not low <= value <= high:
            raise ValueError(f"{block} {model} {controls[position]}: value must be {low}..{high}")
        raw[position] = value
    if block == "IR":
        raw[0] = index
        model_byte = 0
    else:
        model_byte = index
    if block == "DIV":
        raw[0] = DIV_MODE
    type_id = BLOCK_TYPE[block] | (INSTANCE_2 if entry.get("_copy") else 0)
    return bytes([1 if enabled else 0, type_id, model_byte, *raw])


DEFAULT_MODEL = {"DIV": "Split", "MIX": "Mix", "PL": "P.L"}


def _layout(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Where each block of a spec goes: [{"label", "block", "entry", "position", "copy"}].

    Row A ("chain") fills positions 0..7. With parallel routing, "branch_b" fills row B
    (positions 9..15) from the DIV's column on, as factory 07C does; where it sits in
    row B does not change the sound. A branch B block that repeats a row A block is its
    second copy: type id + 0x20, label with a "2" ("AMP2").

    Without DIV/MIX, row B only accepts the serial continuation formed by a second S/R:
    S/R Ch 1 in "chain" (row A, type 9, model 0) and exactly one
    {"block": "S/R", "model": "S/R Ch 2"} in "branch_b" (type 9 | 0x20 = 41, model 1).
    It lands at chain position 13, the row B cell it occupies in factory presets
    18B/60B, and the parallel flag stays 0. S/R Ch 2 alone or in row A, a second S/R
    Ch 1, and any second S/R inside parallel routing are refused: those pairings were
    never observed on the pedal.
    """
    chain = spec.get("chain")
    branch = spec.get("branch_b") or []
    if not isinstance(chain, list) or not isinstance(branch, list):
        raise TypeError('"chain" and "branch_b" must be lists of blocks')
    if not 0 < len(chain) <= ROW_A_SLOTS:
        # factory presets never use position 8; a serial chain is not continued on
        # row B by the builder
        raise ValueError(f"chain must have 1..{ROW_A_SLOTS} blocks (row A)")
    if len(branch) > ROW_B_SLOTS:
        raise ValueError(f"branch_b must have at most {ROW_B_SLOTS} blocks (row B)")

    def norm(entry: Any, where: str) -> dict[str, Any]:
        if not isinstance(entry, dict) or not isinstance(entry.get("block"), str):
            raise ValueError(f'{where}: each block needs a "block" name')  # noqa: TRY004
        entry = dict(entry)
        entry["block"] = BLOCK_ALIASES.get(entry["block"].upper(), entry["block"].upper())
        if entry["block"] not in BLOCK_TYPE:
            raise ValueError(f"{where}: unknown block {entry['block']!r}")
        if "model" not in entry:
            if entry["block"] not in DEFAULT_MODEL:
                raise ValueError(f'{where}: {entry["block"]} needs a "model"')
            entry["model"] = DEFAULT_MODEL[entry["block"]]
        return entry

    row_a = [norm(e, "chain") for e in chain]
    row_b = [norm(e, "branch_b") for e in branch]
    names_a = [e["block"] for e in row_a]
    if names_a.count("S/R") > 1:
        raise ValueError(
            "only one S/R block fits in the chain (row A): S/R Ch 1 goes there and "
            'S/R Ch 2 goes in "branch_b" as the second S/R'
        )
    if len(set(names_a)) != len(names_a):
        raise ValueError("each block type may appear once in the chain")
    names_b = [e["block"] for e in row_b]
    if len(set(names_b)) != len(names_b):
        raise ValueError("each block type may appear once in branch_b")
    for e in row_a:
        if e["block"] == "S/R" and model_info("S/R", e["model"])[0] != 0:
            raise ValueError(
                "S/R Ch 2 is only supported as the second S/R in branch_b, after "
                "S/R Ch 1 in the chain (row A); type 9 with model 1 was not observed"
            )
    for e in row_b:
        if e["block"] == "S/R" and model_info("S/R", e["model"])[0] != 1:
            raise ValueError(
                "a second S/R must be S/R Ch 2; S/R Ch 1 was only observed as the "
                "first instance (type 9, row A)"
            )
    if any(e["block"] == "S/R" for e in row_b) and "S/R" not in names_a:
        raise ValueError(
            "S/R Ch 2 is only supported after S/R Ch 1 in the chain (both S/R blocks "
            "were observed together as a pair)"
        )
    divs, mixes = names_a.count("DIV"), names_a.count("MIX")
    for e in row_a:
        if e["block"] in {"DIV", "MIX"} and e.get("enabled", True) is not True:
            raise ValueError("DIV and MIX stay on; set their levels to 0 to mute a branch")
    if divs != mixes:
        raise ValueError("parallel routing needs both a DIV and a MIX block in the chain")
    if {"DIV", "MIX"} & set(names_b):
        raise ValueError("DIV and MIX go in the chain (row A), not in branch_b")
    if divs:
        if names_a.index("DIV") > names_a.index("MIX"):
            raise ValueError("DIV must come before MIX in the chain")
        if not row_b:
            raise ValueError('parallel routing: give branch B\'s blocks in "branch_b"')
        if any(e["block"] == "S/R" for e in row_b):
            raise ValueError(
                "parallel routing with a second S/R block was not observed; S/R Ch 2 "
                "is only supported as the serial continuation in branch_b without DIV/MIX"
            )
    elif row_b:
        serial_sr2 = len(row_b) == 1 and row_b[0]["block"] == "S/R"
        if not serial_sr2:
            raise ValueError(
                '"branch_b" needs a DIV and a MIX block in the chain (without them, '
                "branch_b only accepts S/R Ch 2 as the second S/R)"
            )
    cells = [
        {"label": e["block"], "block": e["block"], "entry": e, "position": i, "copy": False}
        for i, e in enumerate(row_a)
    ]
    if row_b:
        if divs:
            start = min(names_a.index("DIV"), ROW_B_SLOTS - len(row_b))
            first = ROW_B_FIRST + start
        else:
            first = SERIAL_SR2_POSITION
        for i, e in enumerate(row_b):
            copy = e["block"] in names_a
            e["_copy"] = copy
            cells.append(
                {
                    "label": e["block"] + ("2" if copy else ""),
                    "block": e["block"],
                    "entry": e,
                    "position": first + i,
                    "copy": copy,
                }
            )
    return cells


def build_scenes(spec: dict[str, Any], backup: Any, template_slot: str = "90B") -> dict:
    """Return {"scenes": {1: bytes, 2: bytes, 3: bytes}, "warnings": [...]}."""
    issues = _unknown_key_issues(spec)
    if issues:
        raise ValueError("; ".join(issues))
    name = spec["name"]
    if (
        not isinstance(name, str)
        or not 0 < len(name.strip()) <= NAME_LENGTH
        or not all(" " <= ch <= "~" for ch in name)
    ):
        raise ValueError(f"name must be 1..{NAME_LENGTH} printable ASCII characters")
    # the pedal's name reader drops surrounding spaces, so store what it will show
    name = name.strip()
    if name.strip().upper() == EMPTY_NAME:
        raise ValueError(f"name {EMPTY_NAME!r} would make the preset look empty")
    cells = _layout(spec)
    chain = [cell["entry"] for cell in cells]
    blocks = [cell["label"] for cell in cells]
    parallel = any(cell["block"] == "DIV" for cell in cells)
    template = backup.block(template_slot)
    if template.empty:
        raise ValueError(f"template slot {template_slot} is empty")
    warnings = []
    references = {}
    for cell in cells:
        if cell["block"] in PROBABLE_BLOCKS:
            note = block_mapping_note(cell["block"])
            if note and note not in warnings:
                warnings.append(note)
    for cell in cells:
        entry = cell["entry"]
        if entry["block"] in {"DIV", "MIX"}:
            # start from unity levels, not from a factory mix that happens to come first
            references[cell["label"]] = None
            continue
        ref = find_reference(backup, entry["block"], entry["model"])
        if ref is None:
            warnings.append(
                f"{entry['block']} {entry['model']}: no instance in the backup; unnamed "
                "bytes are zero (hidden byte 6 for MOD/DLY)"
            )
        references[cell["label"]] = ref
    warnings.extend(lint_spec(spec, backup))
    for key in ("exp", "exp2"):
        exp = spec.get(key)
        if exp and isinstance(exp, (list, tuple)) and exp:
            exp_block = BLOCK_ALIASES.get(str(exp[0]).upper(), str(exp[0]).upper())
        else:
            exp_block = None
        if exp_block in blocks:
            if exp_block not in BLOCK_TYPE:
                raise ValueError(f"{key.upper()} cannot control a second copy ({exp[0]})")
            if exp_block == "DIV" and len(exp) == 3 and _norm(str(exp[2])) == "mode":
                raise ValueError("DIV mode is fixed at 2 (another value silenced the pedal)")
            if exp_block in {"DIV", "MIX"}:
                warnings.append(f"{key.upper()} on {exp_block} is not verified on the pedal yet")
    exp_bytes = _exp_bytes(spec.get("exp"), chain, blocks, "EXP")
    exp2_bytes = _exp_bytes(spec.get("exp2"), chain, blocks, "EXP2")
    if exp2_bytes:
        warnings.append("EXP2 layout is inferred from EXP1; check it in NUX Audio")
    ctrl = _ctrl_bytes(spec.get("ctrl"), blocks)
    kept = template.data[SCENE_BASE : SCENE_BASE + SCENE_SIZE]
    for which, offset in CTRL_OFFSETS.items():
        type_id = kept[offset] & TYPE_MASK
        if (
            offset not in ctrl
            and 0 < type_id < 15
            and type_id not in {BLOCK_TYPE.get(b) for b in blocks}
        ):
            warnings.append(
                f"template {template_slot} sets CTRL {which} to a block not in this chain; "
                'set "ctrl" in the spec'
            )
    if any(cell["block"] == "S/R" for cell in cells):
        warnings.append("S/R switched on with nothing in the loop cuts the sound")
    scene_rules = spec.get("scenes", {})
    extra_refs: dict[tuple[str, str], list[int] | None] = {}
    base_volume = 50
    if "preset_volume_db" in spec:
        base_volume = preset_volume_raw(spec["preset_volume_db"])
    bad_scenes = set(scene_rules) - {"1", "2", "3"}
    if bad_scenes:
        raise ValueError(f'"scenes" keys must be "1", "2" or "3", got {sorted(bad_scenes)}')
    scenes = {}
    sr2_on = False
    for scene in (1, 2, 3):
        rules = scene_rules.get(str(scene), {})
        bad_keys = set(rules) - {"off", "on", "params", "models", "preset_volume_db"}
        if bad_keys:
            raise ValueError(
                f"scene {scene}: unknown keys {sorted(bad_keys)}; "
                'use "off", "on", "params", "models", "preset_volume_db"'
            )
        volume_raw = base_volume
        if "preset_volume_db" in rules:
            volume_raw = preset_volume_raw(rules["preset_volume_db"])
        models = rules.get("models", {})
        if not isinstance(models, dict):
            raise TypeError(f'scene {scene}: "models" must be {{block: {{"model": ...}}}}')
        for label, change in models.items():
            if label not in blocks:
                raise ValueError(f"scene {scene} changes the model of {label}, not in the chain")
            cell = cells[blocks.index(label)]
            block = cell["block"]
            if block in {"DIV", "MIX"}:
                raise ValueError(f"choose one {block} model for the whole preset")
            if not isinstance(change, dict) or "model" not in change:
                raise ValueError(f'scene {scene} {label}: give {{"model": ..., "params": ...}}')
            if block == "S/R":
                model_index = model_info("S/R", change["model"])[0]
                expected_index = 1 if cell["copy"] else 0
                if model_index != expected_index:
                    raise ValueError(
                        f"scene {scene} {label}: S/R Ch 1 only pairs with the first "
                        "instance (type 9, model 0) and S/R Ch 2 only with the second "
                        "(type 41, model 1); "
                        f"{change['model']!r} was not observed at {label}"
                    )
            for exp, exp_label in ((spec.get("exp"), "EXP"), (spec.get("exp2"), "EXP2")):
                if exp and BLOCK_ALIASES.get(str(exp[0]).upper(), str(exp[0]).upper()) == label:
                    raise ValueError(f"{exp_label} controls {label}; keep its model in every scene")
            key = (block, change["model"])
            if key not in extra_refs:
                extra_refs[key] = find_reference(backup, block, change["model"])
                if extra_refs[key] is None:
                    warnings.append(
                        f"{block} {change['model']}: no instance in the backup; unnamed "
                        "bytes are zero (hidden byte 6 for MOD/DLY)"
                    )
        off, on = set(rules.get("off", [])), set(rules.get("on", []))
        overrides = rules.get("params", {})
        unknown = (off | on | set(overrides)) - set(blocks)
        if unknown:
            raise ValueError(f"scene {scene} names blocks not in the chain: {sorted(unknown)}")
        if off & on:
            raise ValueError(f"scene {scene} turns {sorted(off & on)} both off and on")
        if off & {"DIV", "MIX"}:
            raise ValueError("DIV and MIX stay on; set their levels to 0 to mute a branch")
        start = SCENE_BASE + (scene - 1) * SCENE_SIZE
        data = bytearray(template.data[start : start + SCENE_SIZE])
        empty_slot = bytes([1]) + bytes(CHAIN_SLOT_SIZE - 1)
        data[0:CHAIN_BYTES] = empty_slot * CHAIN_SLOTS
        data[PARALLEL_FLAG_OFFSET] = 2 if parallel else 0
        scene_chain = []
        for cell in cells:
            label, entry = cell["label"], cell["entry"]
            merged = dict(entry)
            ref = references[label]
            if label in models:
                change = models[label]
                merged["model"] = change["model"]
                base = change.get("params", {})
                if entry["block"] == "IR":  # every cab has the same controls: keep the rest
                    base = {**entry.get("params", {}), **base}
                ref = extra_refs[(entry["block"], change["model"])]
            else:
                base = entry.get("params", {})
            if not cell["copy"]:
                scene_chain.append(merged)
            merged["params"] = {**base, **overrides.get(label, {})}
            enabled = entry.get("enabled", True)
            if label in off:
                enabled = False
            if label in on:
                enabled = True
            if cell["block"] == "S/R" and cell["copy"] and enabled:
                sr2_on = True
            at = cell["position"] * CHAIN_SLOT_SIZE
            data[at : at + CHAIN_SLOT_SIZE] = _block_bytes(merged, enabled, ref)
        if exp_bytes:
            data[EXP_OFFSET : EXP_OFFSET + 3] = exp_bytes
        else:
            # a scene "models" change must not leave the template's EXP on the old model
            _check_template_exp(data, scene_chain, template_slot)
        if exp2_bytes:
            data[EXP2_OFFSET : EXP2_OFFSET + 3] = exp2_bytes
        for offset, value in ctrl.items():
            data[offset] = value
        data[NAME_OFFSET : NAME_OFFSET + NAME_FIELD] = name.encode().ljust(NAME_FIELD, b"\0")
        data[PRESET_VOLUME_OFFSET] = volume_raw
        scenes[scene] = bytes(data)
    if sr2_on:
        warnings.append(
            "S/R Ch 2 (S/R2) switched on has not been tested on hardware; it is only "
            "observed disabled in factory presets"
        )
    assert CHAIN_OFFSET == SCENE_BASE  # the chain starts the scene
    return {"scenes": scenes, "warnings": warnings}


def lint_spec(spec: dict[str, Any], backup: Any = None) -> list[str]:
    """Advice on a preset spec before it is written; lint_spec itself never blocks
    the write, but ``build_scenes`` raises ValueError on the unknown keys reported here.

    Checks what is easy to get wrong on the MG-50Li: a drive with no noise gate, time
    effects placed before the drive (the gate can no longer cut the amplified tails), no
    EXP assignment, a name that another slot of the backup already uses and, with
    parallel routing, a branch whose AMP has no IR after it. A switched-on S/R block is
    reported by ``build_scenes`` itself.
    """
    out = [f"ignored key: {issue}" for issue in _unknown_key_issues(spec)]
    chain = [entry for entry in spec.get("chain") or [] if isinstance(entry, dict)]
    branch = [entry for entry in spec.get("branch_b") or [] if isinstance(entry, dict)]
    blocks = [entry.get("block") for entry in chain]
    out.extend(
        _lint_parallel(
            [b for b in blocks if isinstance(b, str)],
            [entry.get("block") for entry in branch if isinstance(entry.get("block"), str)],
        )
    )
    scenes = spec.get("scenes") or {}
    turned_on = {
        b for rules in scenes.values() if isinstance(rules, dict) for b in rules.get("on", [])
    }
    gate_on = any(
        e.get("block") == "NG" and (e.get("enabled", True) or "NG" in turned_on) for e in chain
    )
    branch_blocks = {entry.get("block") for entry in branch if isinstance(entry.get("block"), str)}
    if "EFX" in branch_blocks and "EFX" not in blocks and not gate_on:
        out.append("EFX in branch B with no NG block switched on: expect hiss between notes")
    if "EFX" in blocks and not gate_on:
        out.append("EFX drive/fuzz with no NG block switched on: expect hiss and hum between notes")
    if "EFX" in blocks:
        early = [b for b in blocks[: blocks.index("EFX")] if b in {"DLY", "RVB"}]
        if early:
            out.append(
                f"{', '.join(early)} before EFX: the drive amplifies the tails and a gate "
                "before them cannot cut them (fine if intended)"
            )
    if not spec.get("exp"):
        out.append('no "exp" in the spec: the EXP pedal keeps the template assignment')
    name = str(spec.get("name", "")).strip().upper()
    slot = spec.get("slot")
    if backup is not None and name and hasattr(backup, "blocks"):
        from .backup import slot_index

        try:
            own = slot_index(slot) if slot is not None else None
        except ValueError:
            own = None  # the caller validates the slot; a bad one only skips this check
        for block in backup.blocks:
            if block.index != own and not block.empty and block.name.strip().upper() == name:
                out.append(f"name {name!r} is already used by slot {block.slot} in the backup")
                break
    return out


def _unknown_key_issues(spec: dict[str, Any]) -> list[str]:
    """Clear messages for keys the builder would otherwise ignore silently."""
    issues: list[str] = []
    for key in sorted(set(spec) - SPEC_KEYS):
        issues.append(f"unknown key {key!r} in preset spec; allowed keys are {sorted(SPEC_KEYS)}")
    for where in ("chain", "branch_b"):
        entries = spec.get(where)
        if not isinstance(entries, list):
            continue
        for position, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            extra = sorted(set(entry) - BLOCK_KEYS)
            if extra:
                issues.append(
                    f"{where}[{position}]: unknown key(s) {extra}; "
                    'use "block", "model", "params" and "enabled"'
                )
    scenes = spec.get("scenes")
    if isinstance(scenes, dict):
        for scene, rules in scenes.items():
            if not isinstance(rules, dict):
                continue
            models = rules.get("models")
            if not isinstance(models, dict):
                continue
            for label, change in models.items():
                if not isinstance(change, dict):
                    continue
                extra = sorted(set(change) - SCENE_MODEL_KEYS)
                if extra:
                    issues.append(
                        f"scene {scene} models[{label}]: unknown key(s) {extra}; "
                        'use "model" and "params"'
                    )
    return issues


def _lint_parallel(row_a: list[Any], branch_b: list[Any]) -> list[str]:
    """Each signal path through DIV and MIX should have an IR after every AMP on it."""
    if "DIV" not in row_a or "MIX" not in row_a or row_a.index("DIV") > row_a.index("MIX"):
        return []
    div, mix = row_a.index("DIV"), row_a.index("MIX")
    before, after = row_a[:div], row_a[mix + 1 :]
    out = []
    for label, middle in (("A", row_a[div + 1 : mix]), ("B", branch_b)):
        path = [*before, *middle, *after]
        if "AMP" in path and "IR" not in path[path.index("AMP") :]:
            out.append(
                f"branch {label} has an AMP with no IR after it: it will sound harsh and "
                "fizzy (put an IR in the branch or after MIX)"
            )
    return out


def _exp_bytes(
    exp: Any, chain: list[dict[str, Any]], blocks: list[str], label: str
) -> bytes | None:
    """The 3 bytes (block type, model, control) of an EXP assignment, or None."""
    if not exp:
        return None
    if not isinstance(exp, (list, tuple)) or len(exp) != 3:
        raise ValueError(f'"{label.lower()}" must be [block, model, control]')
    block, model, control = exp
    block = BLOCK_ALIASES.get(str(block).upper(), str(block).upper())
    if block not in blocks:
        raise ValueError(f"{label} block {block} is not in the chain")
    chain_model = chain[blocks.index(block)]["model"]
    resolved_model = resolve_model_alias(block, model)
    resolved_chain = resolve_model_alias(block, chain_model)
    if _norm(resolved_model) != _norm(resolved_chain):
        raise ValueError(
            f"{label} model {model!r} is not the chain's {block} model {chain_model!r}"
        )
    index, controls = model_info(block, resolved_chain)
    names = [_norm(c) for c in controls]
    resolved_control = resolve_control_alias(block, resolved_chain, control)
    if _norm(resolved_control) not in names:
        raise ValueError(f"{label} control {control!r} unknown for {model}")
    if block == "IR" and _norm(control) == "cab":
        raise ValueError(f"assigning {label} to the IR cab is not supported")
    return bytes(
        [BLOCK_TYPE[block], 0 if block == "IR" else index, names.index(_norm(resolved_control))]
    )


def _ctrl_bytes(ctrl: Any, blocks: list[str]) -> dict[int, int]:
    """{scene offset: value} for the "ctrl" key of a spec."""
    if ctrl is None:
        return {}
    if isinstance(ctrl, str):
        ctrl = {"footswitch": ctrl}
    if not isinstance(ctrl, dict):
        raise TypeError('"ctrl" must be a string or {"footswitch"|"external1"|"external2": ...}')
    out = {}
    for which, target in ctrl.items():
        if which not in CTRL_OFFSETS:
            raise ValueError(f"ctrl: unknown switch {which!r}; use {sorted(CTRL_OFFSETS)}")
        name = str(target).upper().strip()
        name = BLOCK_ALIASES.get(name, name)
        if name in CTRL_SPECIAL:
            out[CTRL_OFFSETS[which]] = CTRL_SPECIAL[name]
        elif name in blocks and name in BLOCK_TYPE and name not in {"IR", "DIV", "MIX"}:
            out[CTRL_OFFSETS[which]] = BLOCK_TYPE[name]
        else:
            raise ValueError(
                f"ctrl {which}: {target!r} is not TAP, SCENE, NONE or a block of the chain "
                "(not IR, DIV, MIX or a second copy)"
            )
    return out


def _check_template_exp(data: bytes, chain: list[dict[str, Any]], template_slot: str) -> None:
    """Without "exp" in the spec the template's EXP assignment is kept; refuse it when it
    points at a block or model that the new chain does not have."""
    exp_type, exp_model = data[EXP_OFFSET] & TYPE_MASK, data[EXP_OFFSET + 1]
    if exp_type == 0:
        return
    for entry in chain:
        if BLOCK_TYPE[entry["block"]] != exp_type:
            continue
        index = model_info(entry["block"], entry["model"])[0]
        if exp_model == (0 if entry["block"] == "IR" else index):
            return
    raise ValueError(
        f"template {template_slot} assigns EXP to a block or model not in this chain; "
        'set "exp" in the spec'
    )


def load_spec(path: str | Path) -> dict[str, Any]:
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))


def describe(index: int, scenes: dict[int, bytes]) -> dict[str, Any]:
    from .mg50_protocol import _describe_scenes

    out = _describe_scenes(index, scenes)
    out.pop("scene_bytes")
    return out


def _slot_name(scene: bytes) -> str:
    """The name as PresetBlock.name reads it: printable ASCII up to the first other
    byte, surrounding spaces dropped, over the whole name field (not only 16 bytes)."""
    raw = bytearray()
    for byte in scene[NAME_OFFSET : NAME_OFFSET + NAME_FIELD]:
        if not 0x20 <= byte <= 0x7E:
            break
        raw.append(byte)
    return raw.decode("ascii").strip()


def _write_verified(
    pedal: Any, index: int, before: dict[int, bytes], scenes: dict[int, bytes], backup_path: Path
) -> dict[int, bytes]:
    """Save ``before`` to ``backup_path`` (new file), write ``scenes``, read back.
    If the write fails, write ``before`` back and say whether that verified."""
    import json
    import time

    from .backup import slot_label

    with backup_path.open("x", encoding="utf-8") as fh:
        json.dump(
            {
                "slot": slot_label(index),
                "name": _slot_name(before[1]),
                "read_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "scene_bytes": {n: d.hex() for n, d in before.items()},
            },
            fh,
            indent=2,
        )
    pedal.allow_writes_to = index
    try:
        try:
            pedal.write_scenes(index, scenes)
        except Exception as exc:
            state = "the slot may hold a partial preset; check it before using it"
            # Report the original error, whatever the restore attempt raises.
            try:
                pedal.write_scenes(index, before)
                state = "the previous preset was written back but could not be read to verify it"
                if pedal.read_scenes(index) == before:
                    state = "the previous preset was written back and verified"
                else:
                    state = "the previous preset was written back but reads back different"
            except Exception as restore_exc:  # noqa: BLE001 - reported in the message below
                state += f" (restore step failed: {restore_exc})"
            raise RuntimeError(
                f"Writing {slot_label(index)} failed ({exc}); {state}. What the slot "
                f"held is saved in {backup_path}."
            ) from exc
    finally:
        pedal.allow_writes_to = None
    try:
        return pedal.read_scenes(index)
    except Exception as exc:
        raise RuntimeError(
            f"{slot_label(index)} was written but could not be read back to verify it "
            f"({exc}). What the slot held is saved in {backup_path}."
        ) from exc


def write_preset(
    index: int,
    scenes: dict[int, bytes],
    backup_path: str | Path,
    timeout: float = 3.0,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Write built scenes to an EMPTY slot: read it, refuse unless its name is
    "USER'S EMPTY", save what was there to ``backup_path``, write, read back, compare."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal

    backup_path = Path(backup_path)
    if backup_path.exists():
        raise FileExistsError(f"{backup_path} already exists; pick a new backup name")
    with _Pedal(timeout, _rtmidi_module) as pedal:
        before = pedal.read_scenes(index)
        current = _slot_name(before[1])
        if current != EMPTY_NAME:
            raise RuntimeError(f"slot {slot_label(index)} is not empty (it holds {current!r})")
        after = _write_verified(pedal, index, before, scenes, backup_path)
    verified = after == scenes
    return {
        "slot": slot_label(index),
        "backup": str(backup_path),
        "verified": verified,
        "note": None if verified else "The slot does not match what was written; check it.",
        "preset": describe(index, after),
    }


def set_block_enabled(
    index: int,
    block: str,
    enabled: bool,
    expect_name: str,
    backup_path: str | Path,
    timeout: float = 3.0,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Turn one block on or off in all 3 scenes of a stored preset. Only the block's
    on/off byte changes. Refuses unless the slot's name is ``expect_name`` and the block
    appears exactly once in every scene. A trailing "2" (any case) selects the second
    copy (type id | 0x20), e.g. "S/R2"; the base label selects the first instance."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal, _scene_diffs

    # show-preset/list-presets call NG "GATE"; resolve_block_label maps it back to NG
    block, instance_bit = resolve_block_label(block)
    label = block + ("2" if instance_bit else "")
    type_id = BLOCK_TYPE[block] | instance_bit
    backup_path = Path(backup_path)
    if backup_path.exists():
        raise FileExistsError(f"{backup_path} already exists; pick a new backup name")
    with _Pedal(timeout, _rtmidi_module) as pedal:
        before = pedal.read_scenes(index)
        current = _slot_name(before[1])
        if current != expect_name:
            raise RuntimeError(
                f"slot {slot_label(index)} holds {current!r}, not {expect_name!r}; nothing sent"
            )
        new = {}
        for scene, data in before.items():
            positions = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == type_id]
            if len(positions) != 1:
                raise RuntimeError(
                    f"scene {scene} has {len(positions)} {label} blocks; expected exactly 1"
                )
            edited = bytearray(data)
            edited[positions[0] * CHAIN_SLOT_SIZE] = 1 if enabled else 0
            new[scene] = bytes(edited)
        if new == before:
            return {
                "slot": slot_label(index),
                "changed": False,
                "note": f"{label} was already {'on' if enabled else 'off'}; nothing sent",
            }
        after = _write_verified(pedal, index, before, new, backup_path)
    verified = after == new
    return {
        "slot": slot_label(index),
        "name": current,
        "block": label,
        "enabled": enabled,
        "changed": True,
        "backup": str(backup_path),
        "changes": _scene_diffs(before, after),
        "verified": verified,
        "note": None if verified else "The slot does not match what was written; check it.",
    }
