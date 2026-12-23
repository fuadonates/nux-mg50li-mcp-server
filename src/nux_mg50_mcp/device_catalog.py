"""Human-audited MG-50Li control catalogue.

This is descriptive rather than a protocol table. Unknown names are allowed so a new
NUX Audio/firmware release remains usable through the generic MCP surface.
"""

from __future__ import annotations

from typing import Any

from .catalog import canonical_module

PERCENT = {"type": "number", "min": 0, "max": 100}
BOOLEAN = {"type": "boolean"}

DEVICE_SURFACE: dict[str, Any] = {
    "presets": {"range": "1A-99C", "save_default": False},
    "preset_volume_db": {"type": "number", "min": -12, "max": 12},
    "scenes": [1, 2, 3],
    "tempo_bpm": {"type": "number", "min": 40, "max": 240},
    "stomp_switches": ["A", "B", "C"],
}

# Signal-chain blocks: single source of truth for the backup reader (backup.BLOCK_TYPES),
# the preset builder (preset_builder.BLOCK_TYPE) and every tool that names blocks.
# ``type`` is the low 5 bits of the chain type byte. Blocks marked verified were turned
# on/off or identified in NUX Audio (89C / preset 91B) or by REAMP for DIV/MIX.
# WAH (10) and P.L (12) are probable mappings only: their ids fit the data shape of the
# backups and the manual model/knob tables below, but they were not confirmed yet in
# NUX Audio, so they are read/validated with a warning.
BLOCKS: dict[str, dict[str, Any]] = {
    "NG": {"type": 1, "name": "GATE", "verified": True},
    "CMP": {"type": 2, "name": "CMP", "verified": True},
    "EFX": {"type": 3, "name": "EFX", "verified": True},
    "AMP": {"type": 4, "name": "AMP", "verified": True},
    "IR": {"type": 5, "name": "IR", "verified": True},
    "EQ": {"type": 6, "name": "EQ", "verified": True},
    "DLY": {"type": 7, "name": "DLY", "verified": True},
    "RVB": {"type": 8, "name": "RVB", "verified": True},
    "S/R": {"type": 9, "name": "S/R", "verified": True},
    "WAH": {"type": 10, "name": "WAH", "verified": False},
    "MOD": {"type": 11, "name": "MOD", "verified": True},
    "PL": {"type": 12, "name": "P.L", "verified": False},
    "DIV": {"type": 13, "name": "DIV", "verified": True},
    "MIX": {"type": 14, "name": "MIX", "verified": True},
}
BLOCK_TYPE: dict[str, int] = {key: meta["type"] for key, meta in BLOCKS.items()}
BLOCK_TYPES: dict[int, str] = {meta["type"]: meta["name"] for meta in BLOCKS.values()}
# Display names (backup/read side) and aliases -> canonical builder block names.
BLOCK_ALIASES: dict[str, str] = {
    meta["name"]: key for key, meta in BLOCKS.items() if meta["name"] != key
}
# Type-id bit of a block's second copy (factory 07C: AMP 4 and 36; 18B/60B: S/R 9
# and 41).
INSTANCE_2 = 0x20


def resolve_block_label(label: str) -> tuple[str, int]:
    """Canonical block name and type-id instance bit for a stored-preset label.

    A base label (``"AMP"``, ``"S/R"``, ``"gate"``) selects the first instance
    (bit 0). A trailing ``2`` in any case (``"AMP2"``, ``"s/r2"``, ``"IR2"``)
    selects the second copy (bit ``INSTANCE_2``). The label is resolved before
    model names and user IRs, so ``"IR2"`` is the second IR block, never a user IR.
    """
    text = str(label).strip().upper()
    base = BLOCK_ALIASES.get(text, text)
    if base in BLOCK_TYPE:
        return base, 0
    if len(text) > 2 and text.endswith("2"):
        base = BLOCK_ALIASES.get(text[:-1], text[:-1])
        if base in BLOCK_TYPE:
            return base, INSTANCE_2
    raise ValueError(
        f"unknown block {label!r}; known {sorted(BLOCK_TYPE)}; "
        "a trailing 2 selects a second copy (e.g. AMP2, IR2, S/R2)"
    )


PROBABLE_BLOCKS = frozenset(key for key, meta in BLOCKS.items() if not meta["verified"])
UNVERIFIED_BLOCK_NOTE = (
    "mapeo probable: tipo {type} ({block}) verificado solo por forma de datos; "
    "falta confirmar el id y las perillas en NUX Audio"
)

# Manual spellings and typographical variants that resolve to the verified names used
# by the pedal and backups (manual parameter table, firmware V1.0.8 pages 14-20).
# Aliases only change name matching: model indices and byte layout stay untouched.
MODEL_ALIASES: dict[str, dict[str, str]] = {
    "DLY": {"Digital Delay": "Digi Delay"},
    "MOD": {"CT-2": "CE-2"},
    "WAH": {"HOSE WAH": "Horse Wah", "OCTAE-SHIFT": "Octave-Shift"},
    "IR": {
        "F12+V-Type": "F112+V-Type",
        "FIRE412+Fane": "Fire412+M75",
        "MBLSAR+AlnicoRub": "MBLStar+AlnicoRub",
        "FPrice112+Ten30": "FPrince112+Ten30",
        "FDeluxe112+AlnicoBL": "FDeluxe112+AlnicoBlue",
    },
}
# Switch-like knobs whose manual/UI names differ from the older generic catalog key.
# Both spellings are accepted by validation, the builder and the pedal edit tools.
CONTROL_ALIASES: dict[str, dict[str, dict[str, str]]] = {
    "EFX": {"Touch Wah": {"direction": "up/down"}},
    "MOD": {
        "S.C.F": {"mode": "cho/ch/fl"},
        "U-Vibe": {"mode": "ch/vib"},
        "Harmonist": {"mode": "minor/major"},
    },
}
# NUX Audio 1.1.7 shows "Studio Direct(Line/Phones)" without a space before the
# parenthesis (verified in its Settings screen, 2026-12-14); that is the canonical label.
# The spaced spelling stays as an alias for older specs and docs.
OUTPUT_MODE_ALIASES: dict[str, str] = {
    "Studio Direct (Line/Phones)": "Studio Direct(Line/Phones)",
}


def _norm_key(value: object) -> str:
    return "".join(char for char in str(value).casefold() if char.isalnum())


_MODEL_ALIASES_BY_NORM = {
    block: {_norm_key(alias): canonical for alias, canonical in pairs.items()}
    for block, pairs in MODEL_ALIASES.items()
}
_CONTROL_ALIASES_BY_NORM = {
    block: {
        _norm_key(model): {_norm_key(alias): canonical for alias, canonical in pairs.items()}
        for model, pairs in models.items()
    }
    for block, models in CONTROL_ALIASES.items()
}


def resolve_model_alias(block: str, model: str) -> str:
    """Canonical model name for a known alias or manual spelling, else ``model``."""
    return _MODEL_ALIASES_BY_NORM.get(block, {}).get(_norm_key(model), model)


def resolve_control_alias(block: str, model: str, control: str) -> str:
    """Canonical control name for a known alias, else ``control``."""
    models = _CONTROL_ALIASES_BY_NORM.get(block, {})
    return models.get(_norm_key(model), {}).get(_norm_key(control), control)


def block_mapping_note(block: str) -> str | None:
    """Warning for a block whose type/model mapping is not confirmed on the pedal yet."""
    key = BLOCK_ALIASES.get(str(block).upper(), str(block).upper())
    meta = BLOCKS.get(key)
    if meta is None or meta["verified"]:
        return None
    return UNVERIFIED_BLOCK_NOTE.format(type=meta["type"], block=key)


def percent(*names: str) -> dict[str, dict[str, Any]]:
    return {name: PERCENT for name in names}


def grouped(*groups: tuple[str, tuple[str, ...]]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for names, parameters in groups:
        for name in names.split("|"):
            output[name] = percent(*parameters)
    return output


CATALOG: dict[str, Any] = {
    "routing": {
        "modes": ["serial", "parallel_merge", "split_outputs"],
        "parameters": {"split_mode": ["dual", "chain_a_b"], "a_level": PERCENT, "b_level": PERCENT},
    },
    "NG": {
        "models": {
            "Noise Gate": percent("sens", "decay"),
            "Hum Noise": {
                "freq": ["50hz", "60hz"],
                "harmo": ["odd", "even"],
                "mode": ["slight", "severe"],
            },
        }
    },
    "CMP": {
        "models": {
            "Rose Comp": percent("sustain", "level"),
            "K Comp": percent("sustain", "level", "clipping"),
            "Studio Comp": percent("thr", "ratio", "gain", "release"),
        }
    },
    "EFX": {
        "models": grouped(
            ("Distortion+", ("output", "sensitivity")),
            ("RC Boost|AC Boost", ("gain", "vol", "bass", "treble")),
            ("Dist One|Turbo OD|OD/Dist", ("level", "tone", "drive")),
            ("T Screamer|Red Dirt|Screamer", ("drive", "tone", "level")),
            ("Blues Drv", ("level", "tone", "gain")),
            ("Crunch", ("volume", "tone", "gain")),
            ("Morning Drv|Full-OD HP|Full-OD LP", ("volume", "drive", "tone")),
            ("Eat Dist", ("distortion", "filter", "volume")),
            ("Muff Fuzz", ("volume", "tone", "sustain")),
            ("Katana", ("boost", "volume")),
            ("Red Fuzz", ("gain", "tone", "output")),
            ("ST Singer", ("volume", "gain", "filter")),
            ("Touch Wah", ("type", "decay", "sens.", "up/down", "level")),
            ("Nob ODR", ("drive", "level", "spectrum")),
            ("Crazy Pro OD", ("volume", "drive", "bass", "treble")),
            ("Horseman OD", ("gain", "treble", "output")),
            ("British OD", ("drive", "tone", "volume")),
            ("Riv Blueflog Stack|Riv Blueflog Combo", ("level", "gain", "tone")),
            ("80s' Dist", ("level", "tone", "dist")),
            ("90s' Heavy Dist", ("level", "bass", "treble", "dist")),
            ("Oct Bassline", ("dry", "range", "sub")),
            ("Mono Octave", ("sub", "dry", "up")),
        )
    },
    "AMP": {
        # Preamp knobs in manual order (pages 15-16). POWER AMP, BIAS/CUT and LEVEL are
        # per-amp power-section controls in the manual, not exposed by the USB-MIDI
        # builder (it copies those unnamed bytes from a real reference preset).
        "models": {
            "Jazz Clean": percent("inputs", "bright", "gain", "bass", "middle", "treble"),
            "Deluxe Rvb": percent("inputs", "gain", "bass", "treble"),
            "Bassmate": percent("inputs", "normal", "bright", "bass", "middle", "treble", "pres."),
            "Tweedy": percent("inputs", "inst", "mic", "tone"),
            "Twin Rvb": percent("inputs", "bright", "gain", "bass", "middle", "treble"),
            "Hiwire": percent(
                "inputs", "normal", "bright", "bass", "middle", "treble", "master", "pres."
            ),
            "Cali Crunch": percent(
                "inputs", "vol1", "vol2", "bass", "middle", "treble", "master", "pres."
            ),
            "Class A15": percent("inputs", "gain"),
            "Class A30": percent("inputs", "gain", "bass", "treble"),
            "Plexi 100W": percent(
                "inputs", "normal", "bright", "bass", "middle", "treble", "pres."
            ),
            "Plexi 45": percent("inputs", "normal", "bright", "bass", "middle", "treble", "pres."),
            "Brit 800": percent("inputs", "gain", "master", "bass", "middle", "treble", "pres."),
            "1987 X 50W": percent(
                "inputs", "normal", "bright", "bass", "middle", "treble", "pres."
            ),
            "SLO 100": percent("gain", "master", "bass", "middle", "treble", "pres.", "deep"),
            "Fireman HBE": percent("gain", "master", "bass", "middle", "treble", "pres."),
            "Dual Rect": percent("gain", "master", "bass", "middle", "treble", "pres."),
            "Die VH4": percent("gain", "bass", "middle", "treble", "pres.", "deep"),
            "Vib King": percent("inputs", "gain", "bass", "middle", "treble"),
            "Budda": percent("gain", "bass", "treble"),
            "Mr.Z38": percent("inputs", "gain", "bass", "treble"),
            "Princetone": percent("inputs", "gain", "bass", "treble"),
            "Brit Blues": percent(
                "inputs", "normal", "bright", "bass", "middle", "treble", "pres."
            ),
            "Match D30": percent("inputs", "gain", "bass", "treble"),
            "Brit 2000": percent("gain", "master", "bass", "middle", "treble", "pres.", "deep"),
            "Uber Higain": percent("gain", "master", "bass", "middle", "treble", "pres.", "deep"),
            "Vivo": percent("gain", "master", "bass", "middle", "treble", "pres.", "deep"),
            "Lionstar": percent(
                "drive", "voice", "gain", "bass", "middle", "treble", "master", "pres."
            ),
            "Stageman": percent("gain", "bass", "middle", "treble"),
        },
    },
    "AMP_IMAGE": {
        "models": grouped(
            (
                "Deluxe Rvb|Class A30|Blues Jr Ltd|Super Cham Cln|Super Cham Lead|Twin Custom15|Hot Road Dlx Nor|Hot Road Dlx Drive|Match DC30|TK Fal Rhythm|TK Fal Lead|TK Gal60 Rhythm|TK Gal60 Lead|T-R Exo15",
                ("gain", "volume", "bass", "treble"),
            ),
            ("PV 5150", ("gain", "volume", "bass", "middle", "treble", "pres.", "depth")),
            (
                "Fireman HBE|Mars JV410 Cln|Mars JV410 Crunch|MB Triple Rect Raw|MB Triple Rect Vintage|MB Triple Rect Modern|MB Cali 50 Nor|Ora Rock 50th Lead|T-R GMaster50 Cln|T-R GMaster50 Lead|T-R DraganLtd OD|T-R Studio Plus Cln|Claymore MkIII Cln|Claymore MkIII Juicy|Claymore MkIII Crush|Deezl VH4 HG|Mars VS 8100 HG|Mars Asto 50 HG|MB RA-100 HG|Ora Dual Dark CHA|Ora Dual Dark CHB|Randl Satan HG|Randl Satan HG Fat|Riv Knuckle Tre&Tre",
                ("gain", "volume", "bass", "middle", "treble"),
            ),
            (
                "AGL DB700 Bass|AMG SVT Pro Bass|MB Walk Bass",
                ("gain", "volume", "bass", "middle", "mid freq", "treble"),
            ),
            ("XTC Blue|XTC Red", ("gain", "volume", "bass", "middle", "treble")),
        )
    },
    "POWER_AMP": {
        "models": {
            "Solid State": percent("level"),
            "EL84": percent("cut", "level"),
            "EL34": percent("bias", "level"),
            "6V6": percent("bias", "level"),
            "6L6": percent("bias", "level"),
        }
    },
    "IR": {
        "modes": ["mono", "stereo"],
        "microphones": ["B52", "C414", "C3000", "DYN421", "R121", "R122", "S57", "U87"],
        "positions": ["cone edge", "cone", "cap edge", "cap"],
        "distances": ['0"', '2"', '4"', '6"', '8"'],
        "parameters": ["level_db", "low_cut_hz", "high_cut_hz", "pan"],
        "slots": [
            "M1960+V30",
            "FBluesDeville112",
            "M425+G12C",
            "M1960+G12M",
            "M1974+G12M",
            "Budda112+AlnicoBlue",
            "MBMK2+EV12",
            "AC15+AlnicoSilver",
            "AC30+AlnicoBlue",
            "F112+V-Type",
            "Die412+V30",
            "MBOS412+V30",
            "Fire412+M75",
            "Hiwa412+Fane",
            "JC120",
            "MBLStar+AlnicoRub",
            "Match412+G12H30",
            "Dr. Z212+G12M",
            "M1960+G1250",
            "MSilverJubilee+G12T",
            "FPrince112+Ten30",
            "SLO412+G12M",
            "FSuperRvb410+CTS",
            "FDeluxe112+AlnicoBlue",
            "FTwinRvb+JenC12K",
            "BOG412+V-Type",
            "F112+EMIGA-SC64",
            "AVE Friedboy V30",
            "AVE Jeezus Pierce",
            "AVE Fuzz Chain",
            "AVE OD Chain",
            None,
            None,
            None,
            None,
            None,
            "AGL DB810",
            "AMP SV810",
            "MKB 410",
            "TRC 410",
            "AMP SV410",
            "Bassguy 410",
            "Eden 410",
            "AMP SV212",
            None,
            None,
            None,
            None,
            "G HBird",
            "G J-15",
            "M D45",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        ],
    },
    "EQ": {
        "models": {
            "6-Band EQ": {
                name: {"min": -15, "max": 15, "unit": "dB"}
                for name in ("100", "220", "500", "1.2k", "2.6k", "6.4k", "level")
            },
            "Align EQ": {"hpf": [50, 80, 160]}
            | percent("110", "340", "660", "1300", "2600", "5000", "volume"),
            "10-Band EQ": {
                name: {"min": -12, "max": 12, "unit": "dB"}
                for name in (
                    "vol",
                    "31.25",
                    "62.5",
                    "125",
                    "250",
                    "500",
                    "1k",
                    "2k",
                    "4k",
                    "8k",
                    "16k",
                    "gain",
                )
            },
        }
    },
    "DLY": {
        "models": grouped(
            ("Analog Delay", ("repeat", "echo", "inten.")),
            ("Digi Delay", ("e.level", "f.back", "d.time")),
            ("Modulation", ("time", "level", "mod", "repeat")),
            ("Tape Echo", ("time", "level", "repeat")),
            ("Reverse", ("time", "mix", "f.back")),
            ("Pan Delay", ("time", "repeat", "d.level")),
            ("Phi Delay", ("mix", "repeats", "time")),
            ("Stereo Delay", ("l.level", "l.repeat", "l.time", "r.level", "r.repeat", "r.time")),
        )
    },
    "RVB": {
        "models": grouped(
            ("Room", ("decay", "tone", "level")),
            ("Hall", ("decay", "pre.d", "liveliness", "level")),
            ("Plate|Spring", ("decay", "level")),
            ("Shimmer", ("mix", "decay", "shim")),
            ("Damp", ("mix", "depth")),
        )
    },
    "S/R": {
        "models": {
            "S/R Ch 1": {
                "mode": ["branch", "serial"],
                "send 1": {"min": -15, "max": 15},
                "return 1": {"min": -15, "max": 15},
            },
            # Second S/R: observed on the pedal as model index 1 of the second S/R
            # instance (type 0x29 = INSTANCE_2 | S/R) in factory presets 18B/60B,
            # always disabled with raw bytes [1, 50, 50]. In 89C the raw bytes 0..100
            # were verified (byte 0 mode, byte 1 send, byte 2 return, 50 = 0 dB);
            # control_range() keeps those raw ranges for both S/R channels.
            "S/R Ch 2": {
                "mode": ["branch", "serial"],
                "send 2": {"min": -15, "max": 15},
                "return 2": {"min": -15, "max": 15},
            },
        },
    },
    "WAH": {
        "models": {
            "Clyde": {},
            "Cry BB": {},
            "V847": {},
            "Horse Wah": percent("contour") | {"range": {"type": "integer", "min": 1, "max": 6}},
            "Octave-Shift": {"mode": ["up", "down"]},
        }
    },
    "MOD": {
        "models": grouped(
            ("CE-1", ("inten.", "depth", "rate")),
            ("CE-2", ("rate", "depth")),
            ("ST.Chorus", ("inten.", "width", "rate")),
            ("Vibrator|Tremolo", ("rate", "depth")),
            ("Detune", ("shift-l", "mix", "shift-r")),
            ("Flanger", ("level", "rate", "width", "f.back")),
            ("Phaser 90", ("speed",)),
            ("Phaser 100", ("intensity", "speed")),
            ("S.C.F", ("speed", "width", "cho/ch/fl", "inten.")),
            ("U-Vibe", ("speed", "volume", "inten.", "ch/vib")),
            ("Rotary", ("balance", "speed")),
            ("Harmonist", ("key", "minor/major", "harmo", "blend")),
            ("SCH-1", ("rate", "depth", "tone")),
            ("Pan", ("rate", "depth", "waveform", "mix")),
        )
    },
    "PL": {"models": {"P.L": {"min": {"min": 0, "max": 50}, "max": {"min": 51, "max": 100}}}},
    "settings": {
        "input_trim": ["inst.1", "inst.2", "inst.3", "inst.4", "inst.5", "inst.6"],
        "output_mode": [
            "Studio Direct(Line/Phones)",
            "Combo 1x12 Return",
            "Combo 1x12 Input",
            "Combo 2x12 Return",
            "Combo 2x12 Input",
            "Stack 4x12 Return",
            "Stack 4x12 Input",
            "Bass Amp",
            "Bass Amp (No Tweeter)",
        ],
        # Bands observed in the local NUX Audio driver/captures use 200 (not the 220
        # printed in the manual's page 8 screenshot). The manual text says 10-band while
        # its screen shows these 7 bands plus HPF, LPF and LEVEL; do not invent a band.
        "global_eq": [
            "enabled",
            "hpf",
            "100",
            "200",
            "500",
            "1.2k",
            "2.6k",
            "6.4k",
            "10k",
            "level",
            "lpf",
            "lpf_enabled",
        ],
        "display": ["home_display", "boot_up_picture"],
        "brightness": ["display", "footswitch"],
        "parameter_follow": ["enabled", "amp_connects_default_ir"],
        "output_console": [
            "phones",
            "phones_mute",
            "output",
            "output_mute",
            "xlr",
            "xlr_mute",
            "usb_in_1/2",
            "usb_in_1/2_mute",
            "usb_in_3/4",
            "usb_in_3/4_mute",
            "input_monitor",
            "usb_mode",
            "dry_in",
            "loopback",
        ],
        "midi": ["channel", "midi_in", "midi_out", "program_change"],
        # "language" is not in the manual's page 10 list (S3, TAP, PHONES, PATCH ROLLING,
        # PATCH TAIL); it comes from a later NUX Audio build and stays for compatibility.
        "other": ["s3_scene", "tap", "phones", "patch_rolling", "patch_tail", "language"],
    },
}

# Parameters that are switches or selectors override the percent-based shorthand
# used for the predominantly numeric model catalogue above.
CATALOG["EFX"]["models"]["Katana"]["boost"] = BOOLEAN
CATALOG["EFX"]["models"]["Touch Wah"].update(
    {"type": ["cry", "vx", "full", "talk"], "up/down": ["up", "down"]}
)
for amp_name in ("Jazz Clean", "Twin Rvb"):
    CATALOG["AMP"]["models"][amp_name].update({"inputs": [1, 2], "bright": BOOLEAN})
for amp_name in (
    "Deluxe Rvb",
    "Vib King",
    "Mr.Z38",
    "Princetone",
    "Match D30",
    "Class A15",
    "Class A30",
):
    CATALOG["AMP"]["models"][amp_name]["inputs"] = [1, 2]
for amp_name in ("Bassmate", "Hiwire", "Plexi 100W", "Plexi 45", "1987 X 50W", "Brit Blues"):
    CATALOG["AMP"]["models"][amp_name]["inputs"] = ["bri. 1", "bri. 2", "nor. 1", "nor. 2"]
CATALOG["AMP"]["models"]["Tweedy"]["inputs"] = ["inst. 1", "inst. 2", "mic. 1", "mic. 2"]
CATALOG["AMP"]["models"]["Cali Crunch"]["inputs"] = [1, 2]
CATALOG["AMP"]["models"]["Brit 800"]["inputs"] = [1, 2]
CATALOG["AMP"]["models"]["Lionstar"]["voice"] = BOOLEAN
CATALOG["MOD"]["models"]["S.C.F"]["cho/ch/fl"] = ["cho", "ch/fl"]
CATALOG["MOD"]["models"]["U-Vibe"]["ch/vib"] = ["ch", "vib"]
CATALOG["MOD"]["models"]["Harmonist"]["minor/major"] = ["minor", "major"]


def capabilities(module: str | None = None) -> dict[str, Any]:
    if module is None:
        return {
            "device": DEVICE_SURFACE,
            "modules": list(CATALOG),
            "chain_modules": [
                "NG",
                "CMP",
                "EFX",
                "AMP",
                "AMP2",
                "IR",
                "EQ",
                "DLY",
                "RVB",
                "S/R",
                "WAH",
                "MOD",
                "PL",
            ],
            "sections": list(CATALOG),
            "catalog": CATALOG,
        }
    canonical = canonical_module(module)
    wanted = {"AMP2": "AMP"}.get(canonical, canonical)
    for name, data in CATALOG.items():
        if name.upper() == wanted:
            result = {"module": name, "capabilities": data}
            if name == "AMP":
                result["related"] = {
                    "image_models": CATALOG["AMP_IMAGE"],
                    "power_amp": CATALOG["POWER_AMP"],
                }
            return result
    return {
        "module": module,
        "capabilities": None,
        "note": "Unknown to bundled catalogue; use nux_snapshot and nux_set_control.",
    }
