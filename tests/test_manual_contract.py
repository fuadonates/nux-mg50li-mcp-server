"""Contract tests against the official manual's parameter tables (pp. 14-20).

The tables below are literal transcriptions of the English manual (Firmware V1.0.8
header). They pin model names, model order where the pedal indices follow it, and knob
names/order for the catalog, the validation layer and the USB-MIDI preset builder.
Only fakes and in-memory data are used: no MIDI port is opened.
"""

import json

import pytest
from test_mg50_protocol import FakeWritablePedal
from test_preset_builder import SPEC, _backup, _block, _named_scene

from nux_mg50_mcp.device_catalog import (
    BLOCK_ALIASES,
    CATALOG,
    MODEL_ALIASES,
    OUTPUT_MODE_ALIASES,
    capabilities,
    resolve_control_alias,
    resolve_model_alias,
)
from nux_mg50_mcp.midi import pedal_tools
from nux_mg50_mcp.midi import preset_builder as builder
from nux_mg50_mcp.midi.backup import AMP_ORDER, IMAGE_AMP_ORDER, amp_model_name
from nux_mg50_mcp.midi.preset_builder import (
    IR_CABS,
    IR_CONTROLS,
    MODELS,
    build_scenes,
    model_info,
)
from nux_mg50_mcp.models import ToneSpec
from nux_mg50_mcp.planner import plan_tone
from nux_mg50_mcp.validation import validate_tone_spec


def _squash(value: str) -> str:
    return "".join(ch for ch in value.casefold() if ch.isalnum())


POWER_SECTION = {"power amp", "bias", "cut", "level"}

# Manual pp. 15-16, AMP / MODELING (28 rows).
MANUAL_AMP_MODELING = [
    (
        "JAZZ CLEAN",
        "INPUTS, BRIGHT, GAIN, BASS, MIDDLE, TREBLE, POWER AMP, LEVEL",
    ),
    ("DELUXE RVB", "INPUTS, GAIN, BASS, TREBLE, POWER AMP, BIAS, LEVEL"),
    (
        "BASSMATE",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES., POWER AMP, LEVEL",
    ),
    ("TWEEDY", "INPUTS, INST, MIC, TONE, POWER AMP, CUT, LEVEL"),
    (
        "TWIN RVB",
        "INPUTS, BRIGHT, GAIN, BASS, MIDDLE, TREBLE, POWER AMP, BIAS, LEVEL",
    ),
    (
        "HIWIRE",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, MASTER, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "CALI CRUNCH",
        "INPUTS, VOL1, VOL2, BASS, MIDDLE, TREBLE, MASTER, PRES., POWER AMP, BIAS, LEVEL",
    ),
    ("CLASS A15", "INPUTS, GAIN, POWER AMP, CUT, LEVEL"),
    ("CLASS A30", "INPUTS, GAIN, BASS, TREBLE, POWER AMP, CUT, LEVEL"),
    (
        "PLEXI 100W",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "PLEXI 45",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "BRIT 800",
        "INPUTS, GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "1987 X 50W",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES., POWER AMP, CUT, LEVEL",
    ),
    (
        "SLO 100",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., DEEP, POWER AMP, BIAS, LEVEL",
    ),
    (
        "FIREMAN HBE",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "DUAL RECT",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    (
        "DIE VH4",
        "GAIN, BASS, MIDDLE, TREBLE, PRES., DEEP, POWER AMP, BIAS, LEVEL",
    ),
    (
        "VIB KING",
        "INPUTS, GAIN, BASS, MIDDLE, TREBLE, POWER AMP, BIAS, LEVEL",
    ),
    ("BUDDA", "GAIN, BASS, TREBLE, POWER AMP, CUT, LEVEL"),
    ("MR.Z38", "INPUTS, GAIN, BASS, TREBLE, POWER AMP, CUT, LEVEL"),
    ("PRINCETONE", "INPUTS, GAIN, BASS, TREBLE, POWER AMP, BIAS, LEVEL"),
    (
        "BRIT BLUES",
        "INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES., POWER AMP, BIAS, LEVEL",
    ),
    ("MATCH D30", "INPUTS, GAIN, BASS, TREBLE, POWER AMP, CUT, LEVEL"),
    (
        "BRIT 2000",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., DEEP, POWER AMP, BIAS, LEVEL",
    ),
    (
        "UBER HIGAIN",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., DEEP, POWER AMP, BIAS, LEVEL",
    ),
    (
        "VIVO",
        "GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., DEEP, POWER AMP, BIAS, LEVEL",
    ),
    (
        "LIONSTAR",
        "DRIVE, VOICE, GAIN, BASS, MIDDLE, TREBLE, MASTER, PRES., POWER AMP, BIAS, LEVEL",
    ),
    ("STAGEMAN", "GAIN, BASS, MIDDLE, TREBLE, POWER AMP, LEVEL"),
]

# Manual pp. 16-17, AMP / DEEPIMAGE (44 rows, in printed table order).
MANUAL_AMP_IMAGE = [
    ("DELUXE RVB", "GAIN, VOLUME, BASS, TREBLE"),
    ("CLASS A30", "GAIN, VOLUME, BASS, TREBLE"),
    ("FIREMAN HBE", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("PV 5150", "GAIN, VOLUME, BASS, MIDDLE, TREBLE, PRES., DEPTH"),
    ("BLUES JR LTD", "GAIN, VOLUME, BASS, TREBLE"),
    ("SUPER CHAM CLN", "GAIN, VOLUME, BASS, TREBLE"),
    ("SUPER CHAM LEAD", "GAIN, VOLUME, BASS, TREBLE"),
    ('TWIN CUSTOM15"', "GAIN, VOLUME, BASS, TREBLE"),
    ("HOT ROAD DLX NOR", "GAIN, VOLUME, BASS, TREBLE"),
    ("HOT ROAD DLX DRIVE", "GAIN, VOLUME, BASS, TREBLE"),
    ("MARS JV410 CLN", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MARS JV410 CRUNCH", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MATCH Dc30", "GAIN, VOLUME, BASS, TREBLE"),
    ("MB TRIPLE RECT RAW", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MB TRIPLE RECT VINTAGE", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MB TRIPLE RECT MODERN", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MB CALI 50 NOR", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("ORA ROCK 50TH LEAD", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("TK FAL RHYTHM", "GAIN, VOLUME, BASS, TREBLE"),
    ("TK FAL LEAD", "GAIN, VOLUME, BASS, TREBLE"),
    ("TK GAL60 RHYTHM", "GAIN, VOLUME, BASS, TREBLE"),
    ("TK GAL60 LEAD", "GAIN, VOLUME, BASS, TREBLE"),
    ("T-R EXO 15", "GAIN, VOLUME, BASS, TREBLE"),
    ("T-R GMASTER 50 CLN", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("T-R GMASTER 50 LEAD", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("T-R DRAGAN LTD OD", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("T-R STUDIO PLUS CLN", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("CLAYMORE MKIII CLN", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("CLAYMORE MKIII JUICY", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("CLAYMORE MKIII CRUSH", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("DEEZL VH4 HG", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MARS VS 8100 HG", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MARS ASTO 50 HG", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("MB RA-100 HG", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("ORA DUAL DARK CHA", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("ORA DUAL DARK CHB", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("RANDL SATAN HG", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("RANDL SATAN HG FAT", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("RIV KNUCKLE TRE&TRE", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("AGL DB700 BASS", "GAIN, VOLUME, BASS, MIDDLE, MID FREQ, TREBLE"),
    ("AMG SVT PRO BASS", "GAIN, VOLUME, BASS, MIDDLE, MID FREQ, TREBLE"),
    ("MB WALK BASS", "GAIN, VOLUME, BASS, MIDDLE, MID FREQ, TREBLE"),
    ("XTC BLUE", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
    ("XTC RED", "GAIN, VOLUME, BASS, MIDDLE, TREBLE"),
]

# Manual pp. 14-15, EFX (30 rows).
MANUAL_EFX = [
    ("DISTORTION+", "OUTPUT, SENSITIVITY"),
    ("RC BOOST", "GAIN, VOL, BASS, TREBLE"),
    ("AC BOOST", "GAIN, VOL, BASS, TREBLE"),
    ("DIST ONE", "LEVEL, TONE, DRIVE"),
    ("T SCREAMER", "DRIVE, TONE, LEVEL"),
    ("BLUES DRV", "LEVEL, TONE, GAIN"),
    ("MORNING DRV", "VOLUME, DRIVE, TONE"),
    ("EAT DIST", "DISTORTION, FILTER, VOLUME"),
    ("RED DIRT", "DRIVE, TONE, LEVEL"),
    ("CRUNCH", "VOLUME, TONE, GAIN"),
    ("MUFF FUZZ", "VOLUME, TONE, SUSTAIN"),
    ("KATANA", "BOOST, VOLUME"),
    ("RED FUZZ", "GAIN, TONE, OUTPUT"),
    ("ST SINGER", "VOLUME, GAIN, FILTER"),
    ("TOUCH WAH", "TYPE, DECAY, SENS., UP/DOWN, LEVEL"),
    ("NOB ODR", "DRIVE, LEVEL, SPECTRUM"),
    ("SCREAMER", "DRIVE, TONE, LEVEL"),
    ("CRAZY PRO OD", "VOLUME, DRIVE, BASS, TREBLE"),
    ("HORSEMAN OD", "GAIN, TREBLE, OUTPUT"),
    ("FULL-OD HP", "VOLUME, DRIVE, TONE"),
    ("FULL-OD LP", "VOLUME, DRIVE, TONE"),
    ("BRITISH OD", "DRIVE, TONE, VOLUME"),
    ("RIV BLUEFLOG STACK", "LEVEL, GAIN, TONE"),
    ("RIV BLUEFLOG COMBO", "LEVEL, GAIN, TONE"),
    ("TURBO OD", "LEVEL, TONE, DRIVE"),
    ("OD/DIST", "LEVEL, TONE, DRIVE"),
    ("80S' DIST", "LEVEL, TONE, DIST"),
    ("90S' HEAVY DIST", "LEVEL, BASS, TREBLE, DIST"),
    ("OCT BASSLINE", "DRY, RANGE, SUB"),
    ("MONO OCTAVE", "SUB, DRY, UP"),
]

# Manual p. 19, MOD (15 rows).
MANUAL_MOD = [
    ("CE-1", "INTEN., DEPTH, RATE"),
    ("CT-2", "RATE, DEPTH"),
    ("ST.CHORUS", "INTEN., WIDTH, RATE"),
    ("VIBRATOR", "RATE, DEPTH"),
    ("DETUNE", "SHIFT-L, MIX, SHIFT-R"),
    ("FLANGER", "LEVEL, RATE, WIDTH, F.BACK"),
    ("PHASER 90", "SPEED"),
    ("PHASER 100", "INTENSITY, SPEED"),
    ("S.C.F", "SPEED, WIDTH, CHO/CH/FL, INTEN."),
    ("U-VIBE", "SPEED, VOLUME, INTEN., CH/VIB"),
    ("TREMOLO", "RATE, DEPTH"),
    ("ROTARY", "BALANCE, SPEED"),
    ("HARMONIST", "KEY, MINOR/MAJOR, HARMO, BLEND"),
    ("SCH-1", "RATE, DEPTH, TONE"),
    ("PAN", "RATE, DEPTH, WAVEFORM, MIX"),
]

MANUAL_SIMPLE_BLOCKS = {
    "NG": [
        ("NOISE GATE", "SENS., DECAY"),
        ("HUM NOISE", "FREQ, HARMO., MODE"),
    ],
    "CMP": [
        ("ROSE COMP", "SUSTAIN, LEVEL"),
        ("K COMP", "SUSTAIN, LEVEL, CLIPPING"),
        ("STUDIO COMP", "THR, RATIO, GAIN, RELEASE"),
    ],
    "EQ": [
        ("6-BAND EQ", "100, 220, 500, 1.2K, 2.6K, 6.4K, LEVEL"),
        ("ALIGN EQ", "HPF, 110, 340, 660, 1300, 2600, 5000, VOLUME"),
        ("10-BAND EQ", "VOL, 31.25, 62.5, 125, 250, 500, 1K, 2K, 4K, 8K, 16K, GAIN"),
    ],
    "DLY": [
        ("ANALOG DELAY", "REPEAT, ECHO, INTEN."),
        ("DIGITAL DELAY", "E.LEVEL, F.BACK, D.TIME"),
        ("MODULATION", "TIME, LEVEL, MOD, REPEAT"),
        ("TAPE ECHO", "TIME, LEVEL, REPEAT"),
        ("REVERSE", "TIME, MIX, F.BACK"),
        ("PAN DELAY", "TIME, REPEAT, D.LEVEL"),
        ("PHI DELAY", "MIX, REPEATS, TIME"),
        ("STEREO DELAY", "L.LEVEL, L.REPEAT, L.TIME, R.LEVEL, R.REPEAT, R.TIME"),
    ],
    "RVB": [
        ("ROOM", "DECAY, TONE, LEVEL"),
        ("HALL", "DECAY, PRE.D, LIVELINESS, LEVEL"),
        ("PLATE", "DECAY, LEVEL"),
        ("SPRING", "DECAY, LEVEL"),
        ("SHIMMER", "MIX, DECAY, SHIM"),
        ("DAMP", "MIX, DEPTH"),
    ],
}


def _controls(text: str) -> tuple[str, ...]:
    return tuple(part.strip().casefold() for part in text.split(","))


def _canonical_model(block: str, manual_name: str) -> str:
    resolved = resolve_model_alias(block, manual_name)
    return _squash(resolved)


def test_manual_modeling_amp_table_matches_catalog_and_amp_order():
    assert len(MANUAL_AMP_MODELING) == 28
    assert len(AMP_ORDER) == 28
    catalog_models = CATALOG["AMP"]["models"]
    assert list(catalog_models) == list(AMP_ORDER)
    for index, (manual_name, control_text) in enumerate(MANUAL_AMP_MODELING):
        assert _squash(AMP_ORDER[index]) == _squash(manual_name)
        controls = catalog_models[AMP_ORDER[index]]
        expected = tuple(c for c in _controls(control_text) if c not in POWER_SECTION)
        assert tuple(controls) == expected, manual_name
        assert not (set(controls) & POWER_SECTION), manual_name
        assert model_info("AMP", AMP_ORDER[index]) == (index, expected)
    # The two manual rows that used to be wrong.
    assert list(catalog_models["Die VH4"]) == ["gain", "bass", "middle", "treble", "pres.", "deep"]
    assert list(catalog_models["Vib King"]) == [
        "inputs",
        "gain",
        "bass",
        "middle",
        "treble",
    ]


def test_manual_deepimage_table_matches_catalog_and_image_order():
    assert len(MANUAL_AMP_IMAGE) == 44
    assert len(IMAGE_AMP_ORDER) == 44 == len(set(IMAGE_AMP_ORDER))
    catalog_models = CATALOG["AMP_IMAGE"]["models"]
    by_norm = {_squash(name): name for name in catalog_models}
    manual_names = set()
    for manual_name, control_text in MANUAL_AMP_IMAGE:
        key = _canonical_model("AMP", manual_name)
        assert key in by_norm, manual_name
        canonical = by_norm[key]
        manual_names.add(canonical)
        assert tuple(catalog_models[canonical]) == _controls(control_text), manual_name
    # The printed table order is also the model byte order (factories 60/63/68 anchor
    # Mars Asto 50 HG, Ora Dual Dark CHB and AMG SVT Pro Bass).
    assert len(manual_names) == 44
    assert [by_norm[_canonical_model("AMP", name)] for name, _ in MANUAL_AMP_IMAGE] == list(
        IMAGE_AMP_ORDER
    )
    assert list(catalog_models["XTC Blue"]) == ["gain", "volume", "bass", "middle", "treble"]
    assert list(catalog_models["XTC Red"]) == ["gain", "volume", "bass", "middle", "treble"]
    assert list(catalog_models["TK Fal Rhythm"]) == [
        "gain",
        "volume",
        "bass",
        "treble",
    ]
    assert amp_model_name(28 + IMAGE_AMP_ORDER.index("TK Fal Rhythm")) == "IMG TK Fal Rhythm"


@pytest.mark.parametrize("block,table", [("EFX", MANUAL_EFX), ("MOD", MANUAL_MOD)])
def test_manual_efx_and_mod_tables_match_catalog_and_builder(block, table):
    catalog_models = CATALOG[block]["models"]
    builder_models = MODELS[block]
    by_norm = {_squash(name): name for name in catalog_models}
    resolved_manual = [
        (by_norm[_canonical_model(block, name)], _controls(control_text))
        for name, control_text in table
    ]
    assert [name for name, _ in resolved_manual] == [name for name, _ in builder_models]
    assert len(resolved_manual) == len(catalog_models)
    for name, expected in resolved_manual:
        assert tuple(catalog_models[name]) == expected, name
        assert tuple(builder_models[[n for n, _ in builder_models].index(name)][1]) == expected
        assert model_info(block, name) == (
            [n for n, _ in builder_models].index(name),
            expected,
        )


@pytest.mark.parametrize("block", sorted(MANUAL_SIMPLE_BLOCKS))
def test_manual_simple_tables_match_catalog_and_builder(block):
    table = MANUAL_SIMPLE_BLOCKS[block]
    catalog_models = CATALOG[block]["models"]
    builder_models = MODELS[block]
    by_norm = {_squash(name): name for name in catalog_models}
    for index, (manual_name, control_text) in enumerate(table):
        canonical = by_norm[_canonical_model(block, manual_name)]
        expected = _controls(control_text)
        catalog_controls = tuple(catalog_models[canonical])
        assert tuple(_squash(c) for c in catalog_controls) == tuple(_squash(c) for c in expected), (
            manual_name
        )
        assert builder_models[index][0] == canonical
        assert tuple(builder_models[index][1]) == catalog_controls
        assert model_info(block, canonical) == (index, catalog_controls)
    assert len(table) == len(catalog_models) == len(builder_models)


def test_manual_wah_and_pl_models_and_knobs():
    assert list(CATALOG["WAH"]["models"]) == [
        "Clyde",
        "Cry BB",
        "V847",
        "Horse Wah",
        "Octave-Shift",
    ]
    assert model_info("WAH", "Clyde") == (0, ())
    assert model_info("WAH", "Cry BB") == (1, ())
    assert model_info("WAH", "V847") == (2, ())
    assert model_info("WAH", "HOSE WAH") == (3, ("contour", "range"))
    assert model_info("WAH", "OCTAE-SHIFT") == (4, ("mode",))
    assert model_info("PL", "P.L") == (0, ("min", "max"))


def test_catalog_builder_and_list_models_agree_for_every_block():
    caps = capabilities()
    table = pedal_tools.list_models()
    for block in ("NG", "CMP", "EFX", "EQ", "DLY", "RVB", "S/R", "MOD"):
        catalog = caps["catalog"][block]["models"]
        listed = table[block]
        assert [entry["model"] for entry in listed] == [name for name, _ in MODELS[block]]
        assert [entry["params"] for entry in listed] == [
            list(controls) for _, controls in MODELS[block]
        ]
        for entry in listed:
            assert entry["params"] == list(catalog[entry["model"]])
            assert model_info(block, entry["model"])[1] == tuple(entry["params"])
    amp_listed = [entry for entry in table["AMP"] if not entry["model"].startswith("IMG ")]
    assert [entry["model"] for entry in amp_listed] == list(AMP_ORDER)
    for entry in amp_listed:
        assert entry["params"] == list(CATALOG["AMP"]["models"][entry["model"]])
        assert model_info("AMP", entry["model"])[1] == tuple(entry["params"])
    assert table["IR"][0]["params"] == list(IR_CONTROLS)
    assert [entry["model"] for entry in table["IR"][:-1]] == [c for c in IR_CABS if c]
    assert table["IR"][-1]["model"] == "U61..U120"
    assert caps["catalog"]["AMP"]["models"] == CATALOG["AMP"]["models"]


def test_model_and_control_aliases_resolve_to_the_verified_names():
    assert resolve_model_alias("MOD", "CT-2") == "CE-2"
    assert resolve_model_alias("WAH", "HOSE WAH") == "Horse Wah"
    assert resolve_model_alias("WAH", "OCTAE-SHIFT") == "Octave-Shift"
    assert resolve_model_alias("DLY", "DIGITAL DELAY") == "Digi Delay"
    assert resolve_control_alias("EFX", "Touch Wah", "direction") == "up/down"
    assert resolve_control_alias("MOD", "S.C.F", "mode") == "cho/ch/fl"
    assert resolve_control_alias("MOD", "U-Vibe", "mode") == "ch/vib"
    assert resolve_control_alias("MOD", "Harmonist", "mode") == "minor/major"
    assert MODEL_ALIASES["MOD"]["CT-2"] == "CE-2"
    assert model_info("MOD", "CT-2") == model_info("MOD", "CE-2") == (1, ("rate", "depth"))
    assert (
        model_info("WAH", "HOSE WAH")
        == model_info("WAH", "Horse Wah")
        == (
            3,
            ("contour", "range"),
        )
    )
    assert model_info("WAH", "OCTAE-SHIFT") == model_info("WAH", "Octave-Shift") == (4, ("mode",))
    assert (
        model_info("DLY", "DIGITAL DELAY")
        == model_info("DLY", "Digi Delay")
        == (
            1,
            ("e.level", "f.back", "d.time"),
        )
    )
    assert BLOCK_ALIASES["P.L"] == "PL"
    assert model_info("P.L", "P.L") == model_info("PL", "P.L") == (0, ("min", "max"))


@pytest.mark.parametrize(
    ("alias", "canonical", "cab"),
    [
        ("F12+V-Type", "F112+V-Type", 9),
        ("FIRE412+Fane", "Fire412+M75", 12),
        ("MBLSAR+AlnicoRub", "MBLStar+AlnicoRub", 15),
        ("FPrice112+Ten30", "FPrince112+Ten30", 20),
        ("FDeluxe112+AlnicoBL", "FDeluxe112+AlnicoBlue", 23),
    ],
)
def test_manual_ir_aliases_keep_the_verified_cab_indices(alias, canonical, cab):
    assert model_info("IR", alias) == model_info("IR", canonical) == (cab, IR_CONTROLS)


def test_validation_accepts_manual_names_and_aliases():
    spec = ToneSpec.model_validate(
        {
            "modules": {
                "EFX": {
                    "model": "BLUES DRV",
                    "parameters": {"level": 50, "tone": 50, "gain": 60},
                },
                "MOD": {"model": "CT-2", "parameters": {"rate": 40, "depth": 60}},
                "AMP": {
                    "model": "Die Vh4",
                    "parameters": {
                        "gain": 50,
                        "bass": 40,
                        "middle": 30,
                        "treble": 20,
                        "pres.": 10,
                        "deep": 5,
                    },
                },
                "IR": {"model": "FIRE412+Fane", "parameters": {"level": 50}},
                "WAH": {"model": "HOSE WAH", "parameters": {"contour": 30, "range": 2}},
                "DLY": {"model": "DIGITAL DELAY", "parameters": {"e.level": 20}},
            }
        }
    )
    assert validate_tone_spec(spec) == []
    plan_tone(spec)

    for parameters in (
        {"volume": 60, "tone": 50, "gain": 40},
        {"volume": 60},
    ):
        crunch = ToneSpec.model_validate(
            {"modules": {"EFX": {"model": "Crunch", "parameters": parameters}}}
        )
        assert validate_tone_spec(crunch) == []
    for parameters in (
        {"type": "cry", "decay": 50, "sens": 40, "up/down": "up", "level": 50},
        {"direction": "down"},
    ):
        wah = ToneSpec.model_validate(
            {"modules": {"EFX": {"model": "Touch Wah", "parameters": parameters}}}
        )
        assert validate_tone_spec(wah) == []
    for model, parameters in (
        ("Vib King", {"middle": 40}),
        ("TK Fal Rhythm", {"treble": 50}),
        ("PV 5150", {"depth": 40}),
    ):
        amp = ToneSpec.model_validate(
            {"modules": {"AMP": {"model": model, "parameters": parameters}}}
        )
        assert validate_tone_spec(amp) == []
    for model, parameters in (
        ("S.C.F", {"cho/ch/fl": "cho"}),
        ("S.C.F", {"mode": "ch/fl"}),
        ("U-Vibe", {"ch/vib": "vib"}),
        ("U-Vibe", {"mode": "ch"}),
        ("Harmonist", {"minor/major": "major"}),
        ("Harmonist", {"mode": "minor"}),
    ):
        spec = ToneSpec.model_validate(
            {"modules": {"MOD": {"model": model, "parameters": parameters}}}
        )
        assert validate_tone_spec(spec) == []
    with pytest.raises(ValueError, match="unknown control 'drive'"):
        spec = ToneSpec.model_validate(
            {"modules": {"EFX": {"model": "Blues Drv", "parameters": {"drive": 50}}}}
        )
        validate_tone_spec(spec)
    with pytest.raises(ValueError, match="unknown control 'master'"):
        spec = ToneSpec.model_validate(
            {"modules": {"AMP": {"model": "Die Vh4", "parameters": {"master": 50}}}}
        )
        validate_tone_spec(spec)


def test_builder_accepts_manual_aliases_and_matches_canonical_bytes():
    spec = {
        "slot": "91C",
        "name": "ALIAS TEST",
        "exp": ["WAH", "HOSE WAH", "contour"],
        "chain": [
            {"block": "EFX", "model": "Blues Drv", "params": {"level": 10, "tone": 20, "gain": 30}},
            {
                "block": "AMP",
                "model": "Die Vh4",
                "params": {
                    "gain": 11,
                    "bass": 22,
                    "middle": 33,
                    "treble": 44,
                    "pres.": 55,
                    "deep": 66,
                },
            },
            {"block": "IR", "model": "FIRE412+Fane", "params": {"level": 50}},
            {"block": "MOD", "model": "CT-2", "params": {"rate": 15, "depth": 25}},
            {"block": "WAH", "model": "HOSE WAH", "params": {"contour": 35, "range": 4}},
            {
                "block": "DLY",
                "model": "DIGITAL DELAY",
                "params": {"e.level": 20, "f.back": 30, "d.time": 40},
            },
        ],
    }
    built = builder.build_scenes(spec, _backup())
    scene = built["scenes"][1]
    assert scene[0:6] == bytes([1, 3, 5, 10, 20, 30])
    assert scene[18:27] == bytes([1, 4, 16, 11, 22, 33, 44, 55, 66])
    assert scene[36:43] == bytes([1, 5, 0, 12, 0, 5, 50])
    assert scene[54:60] == bytes([1, 11, 1, 15, 25, 6])
    assert scene[72:77] == bytes([1, 10, 3, 35, 4])
    assert scene[90:97] == bytes([1, 7, 1, 20, 30, 40, 6])
    assert scene[308:311] == bytes([10, 3, 0])

    canonical = json.loads(json.dumps(spec))
    canonical["exp"] = ["WAH", "Horse Wah", "contour"]
    canonical["chain"][2]["model"] = "Fire412+M75"
    canonical["chain"][3]["model"] = "CE-2"
    canonical["chain"][4]["model"] = "Horse Wah"
    canonical["chain"][5]["model"] = "Digi Delay"
    assert builder.build_scenes(canonical, _backup())["scenes"] == built["scenes"]

    control_alias_spec = json.loads(json.dumps(SPEC))
    control_alias_spec["exp"] = ["EFX", "Touch Wah", "direction"]
    control_alias_spec["scenes"] = {}
    control_alias_spec["chain"] = [
        {"block": "NG", "model": "Noise Gate", "params": {"sens": 15, "decay": 50}},
        {
            "block": "EFX",
            "model": "Touch Wah",
            "params": {"type": 0, "decay": 10, "sens": 20, "direction": 0, "level": 30},
        },
        {
            "block": "MOD",
            "model": "S.C.F",
            "params": {"speed": 10, "width": 20, "mode": 0, "inten.": 30},
        },
    ]
    alias_scene = build_scenes(control_alias_spec, _backup())["scenes"][1]
    assert alias_scene[18:26] == bytes([1, 3, 14, 0, 10, 20, 0, 30])
    assert alias_scene[36:44] == bytes([1, 11, 8, 10, 20, 0, 30, 6])
    assert alias_scene[308:311] == bytes([3, 14, 3])


def _amp_scene(name: str, model_index: int, raw: list[int]) -> bytes:
    scene = bytearray(_named_scene(name, [(1, 4, model_index)]))
    scene[3 : 3 + len(raw)] = bytes(raw)
    return bytes(scene)


def test_backup_reading_labels_die_vh4_vib_king_and_img_tk_fal_rhythm():
    die_block = _block("01A", "DIE VH4", [(1, 4, 16, [10, 20, 30, 40, 50, 60])])
    assert die_block.scenes()[0]["amp_model"] == "Die VH4"
    assert die_block.scenes()[0]["amp_params"] == {
        "gain": 10,
        "bass": 20,
        "middle": 30,
        "treble": 40,
        "pres.": 50,
        "deep": 60,
    }
    readable = pedal_tools.readable_chain(die_block.chain(1))[0]
    assert readable["model"] == "Die VH4"
    assert readable["params"] == {
        "gain": 10,
        "bass": 20,
        "middle": 30,
        "treble": 40,
        "pres.": 50,
        "deep": 60,
    }

    vib_block = _block("01B", "VIB KING", [(1, 4, 17, [1, 20, 30, 40, 50])])
    assert vib_block.scenes()[0]["amp_model"] == "Vib King"
    assert vib_block.scenes()[0]["amp_params"] == {
        "inputs": 1,
        "gain": 20,
        "bass": 30,
        "middle": 40,
        "treble": 50,
    }
    assert pedal_tools.readable_chain(vib_block.chain(1))[0]["params"] == {
        "inputs": 1,
        "gain": 20,
        "bass": 30,
        "middle": 40,
        "treble": 50,
    }

    tk_index = 28 + IMAGE_AMP_ORDER.index("TK Fal Rhythm")
    tk_block = _block("01C", "IMG TK", [(1, 4, tk_index, [40, 55, 50, 50, 30, 45])])
    assert tk_block.scenes()[0]["amp_model"] == "IMG TK Fal Rhythm"
    tk = pedal_tools.readable_chain(tk_block.chain(1))[0]
    assert tk["model"] == "IMG TK Fal Rhythm"
    assert tk["params"] == {
        "gain": 40,
        "volume": 55,
        "byte 2": 50,
        "byte 3": 50,
        "bass": 30,
        "treble": 45,
    }


@pytest.fixture
def pedal_env(tmp_path, monkeypatch):
    from nux_mg50_mcp.midi import ports

    folder = tmp_path / "bk"
    folder.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(folder))
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)
    monkeypatch.setattr(pedal_tools, "_check_ports", lambda: None)
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)
    return folder


def test_set_params_and_read_slot_use_manual_order_for_amp_fixes(pedal_env):
    die_scene = _amp_scene("DIE VH4", 16, [10, 20, 30, 40, 50, 60, 0, 0, 0])
    fake = FakeWritablePedal(die_scene)
    out = pedal_tools.read_slot("92A", _rtmidi_module=fake)
    amp = out["scenes"][1][0]
    assert amp["model"] == "Die VH4"
    assert amp["params"] == {
        "gain": 10,
        "bass": 20,
        "middle": 30,
        "treble": 40,
        "pres.": 50,
        "deep": 60,
    }
    out = pedal_tools.set_params(
        "92A", "DIE VH4", [{"block": "AMP", "param": "bass", "value": 77}], _rtmidi_module=fake
    )
    assert out["verified"] is True
    assert fake.stored[1][3:9] == bytes([10, 77, 30, 40, 50, 60])
    out = pedal_tools.set_params(
        "92A",
        "DIE VH4",
        [{"block": "AMP", "param": "middle", "value": 66}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and fake.stored[1][5] == 66 and fake.stored[1][4] == 77
    with pytest.raises(ValueError, match="unknown control 'master'"):
        pedal_tools.set_params(
            "92A",
            "DIE VH4",
            [{"block": "AMP", "param": "master", "value": 5}],
            _rtmidi_module=fake,
        )

    vib_scene = _amp_scene("VIB KING", 17, [1, 20, 30, 40, 50])
    fake = FakeWritablePedal(vib_scene)
    out = pedal_tools.set_params(
        "92A",
        "VIB KING",
        [{"block": "AMP", "param": "middle", "value": 88}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    assert fake.stored[1][3:8] == bytes([1, 20, 30, 88, 50])
    out = pedal_tools.set_params(
        "92A",
        "VIB KING",
        [{"block": "AMP", "param": "treble", "value": 99}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and fake.stored[1][7] == 99

    tk_index = 28 + IMAGE_AMP_ORDER.index("TK Fal Rhythm")
    tk_scene = _amp_scene("IMG TK", tk_index, [40, 55, 50, 50, 30, 45])
    fake = FakeWritablePedal(tk_scene)
    out = pedal_tools.read_slot("92A", _rtmidi_module=fake)
    tk = out["scenes"][1][0]
    assert tk["model"] == "IMG TK Fal Rhythm"
    assert tk["params"]["bass"] == 30 and tk["params"]["treble"] == 45
    assert tk["params_raw"][:6] == [40, 55, 50, 50, 30, 45]
    with pytest.raises(ValueError, match="DeepImage amps can be read but not changed"):
        pedal_tools.set_params(
            "92A",
            "IMG TK",
            [{"block": "AMP", "param": "bass", "value": 10}],
            _rtmidi_module=fake,
        )


def test_manual_parameter_aliases_work_in_pedal_tools_and_builder(pedal_env):
    # EFX Touch Wah: direction is an accepted alias for up/down (byte 3).
    scene = bytearray(_named_scene("TOUCH", [(1, 3, 14)]))
    scene[3:8] = bytes([0, 10, 20, 0, 30])
    fake = FakeWritablePedal(bytes(scene))
    out = pedal_tools.set_params(
        "92A",
        "TOUCH",
        [{"block": "EFX", "param": "direction", "value": 1}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and fake.stored[1][3:8] == bytes([0, 10, 20, 1, 30])
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_params(
            "92A",
            "TOUCH",
            [{"block": "EFX", "param": "bogus", "value": 1}],
            _rtmidi_module=fake,
        )

    # MOD S.C.F mode alias maps to its switch position (byte 2), same as cho/ch/fl.
    mod_scene = bytearray(_named_scene("SCF", [(1, 11, 8)]))
    mod_scene[3:7] = bytes([10, 20, 0, 30])
    fake = FakeWritablePedal(bytes(mod_scene))
    out = pedal_tools.set_params(
        "92A", "SCF", [{"block": "MOD", "param": "mode", "value": 1}], _rtmidi_module=fake
    )
    assert out["verified"] is True and fake.stored[1][3:7] == bytes([10, 20, 1, 30])
    out = pedal_tools.set_params(
        "92A",
        "SCF",
        [{"block": "MOD", "param": "cho/ch/fl", "value": 0}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and fake.stored[1][3:7] == bytes([10, 20, 0, 30])
    assert OUTPUT_MODE_ALIASES == {"Studio Direct (Line/Phones)": "Studio Direct(Line/Phones)"}
