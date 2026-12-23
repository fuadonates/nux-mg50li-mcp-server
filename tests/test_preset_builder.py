import json

import pytest

from nux_mg50_mcp.midi.backup import PresetBlock, slot_index
from nux_mg50_mcp.midi.preset_builder import (
    EMPTY_NAME,
    IR_CABS,
    IR_CONTROLS,
    build_scenes,
    describe,
    ir_cab_name,
    model_info,
    write_preset,
)

BLOCK = 1169


def _block(slot, name, chain):
    """A backup block whose 3 scenes hold ``chain`` = [(on, type, model, params)]."""
    data = bytearray(BLOCK)
    for scene in range(3):
        base = 80 + 343 * scene
        for position, (on, type_id, model, params) in enumerate(chain):
            at = base + position * 18
            data[at : at + 3 + len(params)] = bytes([on, type_id, model, *params])
        data[base + 308 : base + 318] = bytes([8, 1, 3, 15, 0, 0, 15, 15, 16, 15])
        data[base + 318 : base + 318 + len(name)] = name.encode()
        data[base + 342] = 0x32
    return PresetBlock(slot_index(slot), 0, bytes(data))


class FakeBackup:
    def __init__(self, blocks):
        self.blocks = blocks

    def block(self, slot):
        return next(b for b in self.blocks if b.index == slot_index(slot))


def _backup():
    template = _block(
        "90B",
        "CATEDRAL",
        [
            (1, 1, 0, [18, 47]),
            (1, 2, 0, [39, 53, 69]),  # Rose Comp with its hidden third byte
            (1, 5, 0, [23, 0, 5, 50, 36, 34, 50]),  # user IR, mono
            (1, 4, 4, [1, 1, 35, 30, 37, 32, 80, 70, 3, 50, 45, 50]),  # Twin Rvb
        ],
    )
    twin = [(1, 4, 4, [0, 0, 5, 5, 5, 5, 80, 70, 3, 50, 45, 50])]  # same power section
    odd = [(1, 4, 4, [0, 0, 1, 1, 1, 1, 9, 9, 9])]  # one odd factory preset
    return FakeBackup([_block("01A", "Odd", odd), _block("02A", "Factory", twin), template])


SPEC = {
    "slot": "91C",
    "name": "REVERSO LUSH",
    "exp": ["DLY", "Reverse", "mix"],
    "chain": [
        {"block": "NG", "model": "Noise Gate", "params": {"sens": 15, "decay": 50}},
        {"block": "CMP", "model": "Rose Comp", "params": {"sustain": 35, "level": 55}},
        {"block": "AMP", "model": "Twin Rvb", "params": {"gain": 30, "treble": 60}},
        {"block": "IR", "model": "FTwinRvb+JenC12K", "params": {"low cut": 36}},
        {"block": "DLY", "model": "Reverse", "params": {"time": 50, "mix": 25, "f.back": 30}},
    ],
    "scenes": {"1": {"off": ["CMP"]}, "3": {"params": {"DLY": {"mix": 50}}}},
}


def test_model_indices_checked_against_user_presets():
    expected = {
        ("EFX", "Dist One"): 3,
        ("EFX", "T Screamer"): 4,
        ("EFX", "Muff Fuzz"): 10,
        ("EFX", "Red Fuzz"): 12,
        ("MOD", "CE-1"): 0,
        ("MOD", "CE-2"): 1,
        ("MOD", "Detune"): 4,
        ("MOD", "Flanger"): 5,
        ("MOD", "Tremolo"): 10,
        ("DLY", "Analog Delay"): 0,
        ("DLY", "Digi Delay"): 1,
        ("DLY", "Tape Echo"): 3,
        ("RVB", "Hall"): 1,
        ("RVB", "Plate"): 2,
        ("RVB", "Spring"): 3,
        ("RVB", "Shimmer"): 4,
        ("CMP", "Rose Comp"): 0,
        ("CMP", "Studio Comp"): 2,
        ("AMP", "Jazz Clean"): 0,
        ("AMP", "Deluxe Rvb"): 1,
        ("AMP", "Hiwire"): 5,
        ("AMP", "Class A30"): 8,
        ("AMP", "Plexi 100W"): 9,
        ("IR", "AC30+AlnicoBlue"): 8,
        ("IR", "JC120"): 14,
        ("IR", "FDeluxe112+AlnicoBlue"): 23,
    }
    for (block, model), index in expected.items():
        assert model_info(block, model)[0] == index, (block, model)
    assert model_info("EFX", "T Screamer")[1] == ("drive", "tone", "level")


def test_factory_ir_names_come_from_the_device_catalog_with_gaps():
    from nux_mg50_mcp.device_catalog import CATALOG

    assert IR_CABS == tuple(CATALOG["IR"]["slots"])
    assert len(IR_CABS) == 60
    assert IR_CABS[27] == "AVE Friedboy V30"
    assert IR_CABS[28] == "AVE Jeezus Pierce"
    assert IR_CABS[43] == "AMP SV212"
    assert IR_CABS[31] is None
    assert ir_cab_name(27) == "AVE Friedboy V30"
    assert ir_cab_name(28) == "AVE Jeezus Pierce"
    assert ir_cab_name(43) == "AMP SV212"
    assert ir_cab_name(50) == "M D45"
    assert ir_cab_name(31) == "#31"
    assert ir_cab_name(44) == "#44"
    assert ir_cab_name(59) == "#59"
    assert ir_cab_name(60) == "U61"
    assert ir_cab_name(119) == "U120"
    assert ir_cab_name(120) == "#120"
    assert model_info("IR", "ave friedboy v30") == (27, IR_CONTROLS)
    assert model_info("IR", "AVE Jeezus Pierce")[0] == 28
    assert model_info("IR", "AMP SV212")[0] == 43


@pytest.mark.parametrize("bad", ["#31", "31", "#35", "#44", "#47", "#51", "#59"])
def test_unnamed_factory_ir_slots_are_not_choosable_by_name(bad):
    with pytest.raises(ValueError, match="unknown IR cab"):
        model_info("IR", bad)


@pytest.mark.parametrize(
    ("name", "cab"),
    [("AVE Friedboy V30", 27), ("AVE Jeezus Pierce", 28), ("AMP SV212", 43)],
)
def test_build_scenes_accepts_named_factory_ir_cabs(name, cab):
    spec = json.loads(json.dumps(SPEC))
    spec["chain"][3]["model"] = name
    result = build_scenes(spec, _backup())
    for scene in (1, 2, 3):
        assert result["scenes"][scene][54:58] == bytes([1, 5, 0, cab])


def test_build_scenes_bytes():
    result = build_scenes(SPEC, _backup())
    s1, s3 = result["scenes"][1], result["scenes"][3]
    assert s1[0:5] == bytes([1, 1, 0, 15, 50])  # NG
    assert s1[18:24] == bytes([0, 2, 0, 35, 55, 69])  # CMP off in S1, hidden byte kept
    assert result["scenes"][2][18] == 1  # CMP on elsewhere
    # Twin Rvb: named controls from the spec, power section from the most common pattern
    assert s1[36:51] == bytes([1, 4, 4, 0, 0, 30, 5, 5, 60, 80, 70, 3, 50, 45, 50])
    assert s1[54:64] == bytes([1, 5, 0, 24, 0, 5, 50, 36, 34, 50])  # user IR, new cab
    assert s1[72:79] == bytes([1, 7, 4, 50, 25, 30, 6])  # Reverse: hidden 6 added
    assert s3[72:79] == bytes([1, 7, 4, 50, 50, 30, 6])
    assert s1[90:108] == bytes([1]) + bytes(17)  # unused positions like NUX Audio
    assert s1[308:311] == bytes([7, 4, 1])  # EXP = DLY Reverse MIX
    assert s1[318:342] == b"REVERSO LUSH" + bytes(12) and s1[342] == 0x32
    assert any("Reverse" in w for w in result["warnings"])
    decoded = describe(272, result["scenes"])
    assert decoded["slot"] == "91C" and decoded["name"] == "REVERSO LUSH"
    assert decoded["scenes"][0]["amp_model"] == "Twin Rvb"


@pytest.mark.parametrize(
    "change, match",
    [
        (lambda s: s["chain"][0]["params"].update(bogus=1), "unknown control"),
        (lambda s: s["chain"][0].update(model="Nope"), "unknown NG model"),
        (lambda s: s.update(name="X" * 17), "name"),
        (lambda s: s["scenes"].update({"2": {"off": ["RVB"]}}), "not in the chain"),
        (lambda s: s.update(exp=["RVB", "Hall", "level"]), "EXP block"),
        (lambda s: s["chain"].append(dict(s["chain"][0])), "once"),
        (lambda s: s.update(exp=["DLY", "Digi Delay", "f.back"]), "EXP model"),
        (lambda s: s.pop("exp"), 'set "exp"'),
        (lambda s: s["chain"][0]["params"].update(sens=101), "0..100"),
        (lambda s: s["chain"][3]["params"].update(cab=3), "cab"),
        (lambda s: s.update(name="user's empty"), "look empty"),
        (lambda s: s["chain"][0].update(block="NOPE"), "unknown block"),
        (lambda s: s["scenes"].update({"4": {"off": ["CMP"]}}), '"scenes" keys'),
        (lambda s: s["scenes"]["1"].update(of=["NG"]), "unknown keys"),
        (lambda s: s["scenes"]["1"].update(on=["CMP"]), "both off and on"),
        (lambda s: s.update(ctrl="RVB"), "not TAP, SCENE"),
        (lambda s: s.update(ctrl={"pedal": "TAP"}), "unknown switch"),
        (lambda s: s.update(exp2=["RVB", "Hall", "level"]), "EXP2 block"),
        (lambda s: s["scenes"]["2"].update(models={"DLY": {"model": "Tape Echo"}}), "keep its"),
        (lambda s: s["scenes"]["2"].update(models={"RVB": {"model": "Hall"}}), "not in the"),
        (lambda s: s["scenes"]["2"].update(models={"CMP": "K Comp"}), "give"),
        (  # the template's EXP is on RVB Hall; scene 2 would leave it on a missing model
            lambda s: (
                s.pop("exp"),
                s["chain"].append({"block": "RVB", "model": "Hall"}),
                s["scenes"]["2"].update(models={"RVB": {"model": "Room"}}),
            ),
            "assigns EXP",
        ),
    ],
)
def test_build_scenes_rejects_bad_specs(change, match):
    spec = json.loads(json.dumps(SPEC))
    spec["scenes"].setdefault("2", {})
    change(spec)
    with pytest.raises(ValueError, match=match):
        build_scenes(spec, _backup())


def test_build_scenes_ctrl_exp2_and_scene_models():
    spec = json.loads(json.dumps(SPEC))
    spec["ctrl"] = {"footswitch": "SCENE", "external1": "DLY", "external2": "TAP"}
    spec["exp2"] = ["AMP", "Twin Rvb", "gain"]
    spec["scenes"]["2"] = {
        "models": {"CMP": {"model": "Studio Comp", "params": {"thr": 40}}},
        "params": {"CMP": {"gain": 60}},
    }
    result = build_scenes(spec, _backup())
    s1, s2 = result["scenes"][1], result["scenes"][2]
    assert s1[314:317] == bytes([7, 16, 17])  # external1 DLY, external2 TAP, footswitch SCENE
    assert s1[311:314] == bytes([4, 4, 2])  # EXP2 = AMP Twin Rvb gain
    assert s1[18:21] == bytes([0, 2, 0])  # Rose Comp, off in S1
    assert s2[18:25] == bytes([1, 2, 2, 40, 0, 60, 0])  # Studio Comp in S2 only
    assert result["scenes"][3][20] == 0
    assert any("EXP2" in w for w in result["warnings"])
    assert any("Studio Comp" in w for w in result["warnings"])
    spec["scenes"]["2"]["models"] = [{"CMP": "K Comp"}]
    with pytest.raises(TypeError, match="must be"):
        build_scenes(spec, _backup())


def test_sr_ch2_is_a_writable_model_in_catalog_and_builder():
    from nux_mg50_mcp.device_catalog import CATALOG, INSTANCE_2, resolve_block_label
    from nux_mg50_mcp.midi import preset_builder as pb

    assert pb.READ_ONLY_MODELS == {}
    assert "read_only_models" not in CATALOG["S/R"]
    assert list(CATALOG["S/R"]["models"]) == ["S/R Ch 1", "S/R Ch 2"]
    assert tuple(CATALOG["S/R"]["models"]["S/R Ch 2"]) == ("mode", "send 2", "return 2")
    assert [name for name, _ in pb.MODELS["S/R"]] == ["S/R Ch 1", "S/R Ch 2"]
    assert model_info("S/R", "S/R Ch 1") == (0, ("mode", "send 1", "return 1"))
    assert model_info("S/R", "S/R Ch 2") == (1, ("mode", "send 2", "return 2"))
    # Stored-preset labels: the second copy is the trailing 2, never an alias or IR cab.
    assert resolve_block_label("S/R2") == ("S/R", INSTANCE_2)
    assert resolve_block_label("s/r2") == ("S/R", INSTANCE_2)
    assert resolve_block_label("IR2") == ("IR", INSTANCE_2)
    assert resolve_block_label("AMP") == ("AMP", 0)
    for bad in ("AMP3", "S/R3", "CAB2", "NOPE"):
        with pytest.raises(ValueError, match="unknown block"):
            resolve_block_label(bad)


def test_sr_control_ranges_are_raw_for_both_channels():
    from nux_mg50_mcp.midi.preset_builder import control_limit, control_range

    for model in ("S/R Ch 1", "S/R Ch 2"):
        assert control_range("S/R", model, "mode") == (0, 1)
    for model, control in (
        ("S/R Ch 1", "send 1"),
        ("S/R Ch 1", "return 1"),
        ("S/R Ch 2", "send 2"),
        ("S/R Ch 2", "return 2"),
    ):
        assert control_range("S/R", model, control) == (0, 100)
        assert control_limit("S/R", model, control) == 100


def _sr_pair_spec(sr1=None, sr2=None, enabled1=False, enabled2=False):
    spec = json.loads(json.dumps(SPEC))
    spec["chain"].append(
        {
            "block": "S/R",
            "model": "S/R Ch 1",
            "params": dict(sr1 or {}),
            "enabled": enabled1,
        }
    )
    spec["branch_b"] = [
        {
            "block": "S/R",
            "model": "S/R Ch 2",
            "params": dict(sr2 or {}),
            "enabled": enabled2,
        }
    ]
    return spec


def test_build_scenes_sr_pair_serial_row_b_without_div():
    spec = _sr_pair_spec(sr1={"mode": 0}, sr2={"mode": 1})
    built = build_scenes(spec, _backup())
    for scene in (1, 2, 3):
        data = built["scenes"][scene]
        assert data[288] == 0  # serial continuation: no parallel flag, no DIV/MIX
        assert list(_cell(data, 5)) == [0, 9, 0, 0, 50, 50] + [0] * 12
        assert list(_cell(data, 13)) == [0, 41, 1, 1, 50, 50] + [0] * 12
        assert all(_cell(data, p)[1] == 0 for p in range(6, 9))
        assert all(_cell(data, p)[1] == 0 for p in range(9, 16) if p != 13)
    assert any("cuts the sound" in w for w in built["warnings"])
    # Describe decodes both S/R instances as their own models.
    decoded = describe(272, built["scenes"])
    chain = decoded["chain"][1]
    assert [(c["position"], c["type_id"], c["model_index"]) for c in chain] == [
        (1, 1, 0),
        (2, 2, 0),
        (3, 4, 4),
        (4, 5, 0),
        (5, 7, 4),
        (6, 9, 0),
        (14, 41, 1),
    ]


def test_build_scenes_sr_defaults_and_explicit_knobs():
    defaults = build_scenes(_sr_pair_spec(), _backup())["scenes"][1]
    assert list(_cell(defaults, 5))[:6] == [0, 9, 0, 0, 50, 50]
    assert list(_cell(defaults, 13))[:6] == [0, 41, 1, 1, 50, 50]  # S/R Ch 2 defaults mode 1
    spec = _sr_pair_spec(
        sr1={"mode": 0, "send 1": 30, "return 1": 70},
        sr2={"mode": 0, "send 2": 40, "return 2": 60},
    )
    data = build_scenes(spec, _backup())["scenes"][1]
    assert list(_cell(data, 5))[:6] == [0, 9, 0, 0, 30, 70]
    assert list(_cell(data, 13))[:6] == [0, 41, 1, 0, 40, 60]
    spec = _sr_pair_spec(sr2={"mode": 2})
    with pytest.raises(ValueError, match="0\\.\\.1"):
        build_scenes(spec, _backup())
    spec = _sr_pair_spec(sr2={"send 2": 101})
    with pytest.raises(ValueError, match="0\\.\\.100"):
        build_scenes(spec, _backup())


def test_build_scenes_sr2_scene_rules_and_hardware_warning():
    spec = _sr_pair_spec()
    spec["scenes"]["2"] = {
        "on": ["S/R2"],
        "params": {"S/R2": {"send 2": 45}},
    }
    built = build_scenes(spec, _backup())
    s1, s2 = built["scenes"][1], built["scenes"][2]
    assert _cell(s1, 13)[0] == 0 and _cell(s2, 13)[0] == 1
    assert list(_cell(s2, 13))[:6] == [1, 41, 1, 1, 45, 50]
    assert _cell(s2, 5)[0] == 0  # S/R Ch 1 stays off
    assert any("S/R2" in w and "hardware" in w for w in built["warnings"])


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (
            lambda s: s["chain"].append({"block": "S/R", "model": "S/R Ch 2"}),
            "only supported as the second S/R in branch_b",
        ),
        (
            lambda s: s.update(
                branch_b=[{"block": "S/R", "model": "S/R Ch 2", "params": {"mode": 1}}]
            ),
            "only supported after S/R Ch 1",
        ),
        (
            lambda s: (
                s["chain"].append({"block": "S/R", "model": "S/R Ch 1"}),
                s.update(branch_b=[{"block": "S/R", "model": "S/R Ch 1", "params": {"mode": 1}}]),
            ),
            "a second S/R must be S/R Ch 2",
        ),
        (
            lambda s: (
                s["chain"].append({"block": "S/R", "model": "S/R Ch 1"}),
                s["chain"].append({"block": "S/R", "model": "S/R Ch 2"}),
            ),
            "only one S/R block fits in the chain",
        ),
    ],
)
def test_build_scenes_rejects_unobserved_sr_combinations(change, match):
    spec = json.loads(json.dumps(SPEC))
    change(spec)
    with pytest.raises(ValueError, match=match):
        build_scenes(spec, _backup())


def test_parallel_routing_refuses_a_second_sr():
    parallel = json.loads(json.dumps(PARALLEL))
    parallel["chain"].insert(-1, {"block": "S/R", "model": "S/R Ch 1", "params": {"mode": 1}})
    parallel["branch_b"].append({"block": "S/R", "model": "S/R Ch 2", "params": {}})
    with pytest.raises(ValueError, match="parallel routing with a second S/R"):
        build_scenes(parallel, _backup())
    parallel["branch_b"][-1]["model"] = "S/R Ch 1"
    with pytest.raises(ValueError, match="a second S/R must be S/R Ch 2"):
        build_scenes(parallel, _backup())


def test_scene_models_keep_sr_instance_pairing():
    spec = _sr_pair_spec()
    spec["scenes"]["2"] = {"models": {"S/R2": {"model": "S/R Ch 1"}}}
    with pytest.raises(ValueError, match="was not observed at S/R2"):
        build_scenes(spec, _backup())
    spec = _sr_pair_spec()
    spec["scenes"]["2"] = {"models": {"S/R": {"model": "S/R Ch 2"}}}
    with pytest.raises(ValueError, match="was not observed at S/R"):
        build_scenes(spec, _backup())


def test_serial_sr2_with_other_branch_blocks_is_refused():
    spec = _sr_pair_spec()
    spec["branch_b"].append({"block": "EQ", "model": "6-Band EQ"})
    with pytest.raises(ValueError, match="needs a DIV and a MIX"):
        build_scenes(spec, _backup())


def test_build_scenes_send_return():
    spec = json.loads(json.dumps(SPEC))
    spec["chain"].append({"block": "S/R", "model": "S/R Ch 1", "params": {"mode": 1}})
    result = build_scenes(spec, _backup())
    assert result["scenes"][1][90:96] == bytes([1, 9, 0, 1, 50, 50])  # 0 dB
    assert any("cuts the sound" in w for w in result["warnings"])
    spec["chain"][-1]["params"]["mode"] = 2
    with pytest.raises(ValueError, match="0..1"):
        build_scenes(spec, _backup())


def test_write_preset_only_into_empty_slot(tmp_path):
    from test_mg50_protocol import FakeWritablePedal

    empty = bytearray(343)
    empty[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    fake = FakeWritablePedal(bytes(empty))
    scenes = build_scenes(SPEC, _backup())["scenes"]
    result = write_preset(272, scenes, tmp_path / "before.json", timeout=0.5, _rtmidi_module=fake)
    assert result["verified"] is True and result["preset"]["name"] == "REVERSO LUSH"
    assert json.loads((tmp_path / "before.json").read_text())["name"] == EMPTY_NAME
    with pytest.raises(RuntimeError, match="not empty"):
        write_preset(272, scenes, tmp_path / "again.json", timeout=0.5, _rtmidi_module=fake)
    assert not (tmp_path / "again.json").exists()


def _named_scene(name, chain):
    scene = bytearray(343)
    for position, (on, type_id, model) in enumerate(chain):
        scene[position * 18 : position * 18 + 3] = bytes([on, type_id, model])
    scene[318 : 318 + len(name)] = name.encode()
    return bytes(scene)


def test_set_block_enabled_turns_amp_on(tmp_path):
    from test_mg50_protocol import FakeWritablePedal

    from nux_mg50_mcp.midi.preset_builder import set_block_enabled

    scene = _named_scene("MURO FUZZ", [(1, 1, 0), (1, 3, 10), (0, 4, 8), (1, 5, 0)])
    fake = FakeWritablePedal(scene)
    result = set_block_enabled(
        267, "AMP", True, "MURO FUZZ", tmp_path / "b.json", timeout=0.5, _rtmidi_module=fake
    )
    assert result["verified"] is True
    assert [
        (c["scene"], c["block_offset"] - 80 - 343 * (c["scene"] - 1)) for c in result["changes"]
    ] == [
        (1, 36),
        (2, 36),
        (3, 36),
    ]
    assert all(fake.stored[n][36] == 1 for n in (1, 2, 3))
    again = set_block_enabled(
        267, "AMP", True, "MURO FUZZ", tmp_path / "c.json", timeout=0.5, _rtmidi_module=fake
    )
    assert again["changed"] is False and not (tmp_path / "c.json").exists()


def test_set_block_enabled_refuses_wrong_name(tmp_path):
    from test_mg50_protocol import FakeWritablePedal

    from nux_mg50_mcp.midi.preset_builder import set_block_enabled

    fake = FakeWritablePedal(_named_scene("OTHER", [(0, 4, 8)]))
    with pytest.raises(RuntimeError, match="not 'MURO FUZZ'"):
        set_block_enabled(
            267, "AMP", True, "MURO FUZZ", tmp_path / "b.json", timeout=0.5, _rtmidi_module=fake
        )
    assert not [m for m in fake.sent if m[6:7] == b"\x01"]


def test_set_block_enabled_targets_sr2_and_base_sr_separately(tmp_path):
    from test_mg50_protocol import FakeWritablePedal

    from nux_mg50_mcp.midi.preset_builder import set_block_enabled

    scene = build_scenes(_sr_pair_spec(), _backup())["scenes"][1]
    fake = FakeWritablePedal(scene)
    out = set_block_enabled(
        267, "S/R2", True, "REVERSO LUSH", tmp_path / "b.json", timeout=0.5, _rtmidi_module=fake
    )
    assert out["verified"] is True and out["block"] == "S/R2" and out["changed"] is True
    assert all(fake.stored[n][13 * 18] == 1 for n in (1, 2, 3))
    assert all(fake.stored[n][5 * 18] == 0 for n in (1, 2, 3))
    assert (tmp_path / "b.json").exists()
    out = set_block_enabled(
        267, "S/R", True, "REVERSO LUSH", tmp_path / "c.json", timeout=0.5, _rtmidi_module=fake
    )
    assert out["verified"] is True and out["block"] == "S/R"
    assert all(fake.stored[n][5 * 18] == 1 and fake.stored[n][13 * 18] == 1 for n in (1, 2, 3))
    out = set_block_enabled(
        267, "s/r2", False, "REVERSO LUSH", tmp_path / "d.json", timeout=0.5, _rtmidi_module=fake
    )
    assert out["verified"] is True
    assert all(fake.stored[n][5 * 18] == 1 and fake.stored[n][13 * 18] == 0 for n in (1, 2, 3))
    with pytest.raises(RuntimeError, match="0 AMP2"):
        set_block_enabled(
            267,
            "AMP2",
            True,
            "REVERSO LUSH",
            tmp_path / "e.json",
            timeout=0.5,
            _rtmidi_module=fake,
        )


def test_write_preset_restores_slot_when_pedal_stops_answering(tmp_path):
    from test_mg50_protocol import FakeWritablePedal

    empty = bytearray(343)
    empty[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    fake = FakeWritablePedal(bytes(empty), fail_first_write=True)
    scenes = build_scenes(SPEC, _backup())["scenes"]
    with pytest.raises(RuntimeError, match="written back and verified.*before.json"):
        write_preset(272, scenes, tmp_path / "before.json", timeout=0.2, _rtmidi_module=fake)


def test_lint_spec_advice():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    spec = {
        "slot": "99A",
        "name": "LANA",
        "chain": [
            {"block": "RVB", "model": "Hall"},
            {"block": "EFX", "model": "Muff Fuzz"},
            {"block": "AMP", "model": "Twin Rvb"},
        ],
    }
    warnings = lint_spec(spec)
    assert any("no NG block" in w for w in warnings)
    assert any("RVB before EFX" in w for w in warnings)
    assert any('no "exp"' in w for w in warnings)
    spec["chain"].insert(0, {"block": "NG", "model": "Noise Gate"})
    spec["chain"].insert(2, {"block": "DLY", "model": "Tape Echo"})
    spec["exp"] = ["RVB", "Hall", "level"]
    (only,) = lint_spec(spec)
    assert only.startswith("RVB, DLY before EFX:")


def test_lint_spec_duplicate_name():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    backup = _backup()
    used = next(b for b in backup.blocks if not b.empty)
    spec = {"slot": "99C", "name": used.name.lower(), "exp": ["AMP", "x", "gain"], "chain": []}
    assert any(f"slot {used.slot}" in w for w in lint_spec(spec, backup))
    spec["slot"] = used.slot
    assert not any("already used" in w for w in lint_spec(spec, backup))


def test_lint_spec_gate_switched_off_and_bad_slot():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    spec = {
        "slot": "XYZ",
        "name": "X",
        "exp": ["EFX", "Muff Fuzz", "sustain"],
        "chain": [
            {"block": "NG", "model": "Noise Gate", "enabled": False},
            {"block": "EFX", "model": "Muff Fuzz"},
        ],
    }
    assert any("no NG block" in w for w in lint_spec(spec, _backup()))
    spec["scenes"] = {"2": {"on": ["NG"]}}
    assert lint_spec(spec, _backup()) == []


def test_unknown_spec_keys_are_rejected_with_a_clear_message():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    spec = json.loads(json.dumps(SPEC))
    spec["preset_volum"] = 3
    assert any("unknown key 'preset_volum'" in warning for warning in lint_spec(spec))
    with pytest.raises(ValueError, match="unknown key"):
        build_scenes(spec, _backup())


def test_preset_volume_db_writes_scene_byte_342():
    from nux_mg50_mcp.midi.preset_builder import (
        lint_spec,
        preset_volume_level,
        preset_volume_raw,
    )

    # Hardware-verified samples: neutral 50, +3 dB 62, +5 dB 70, +6 dB 75, -6 dB 25.
    assert [preset_volume_raw(db) for db in (-12, -6, 0, 3, 5, 6, 12)] == [
        0,
        25,
        50,
        62,
        70,
        75,
        100,
    ]
    assert [preset_volume_level(raw) for raw in (0, 25, 50, 62, 70, 75, 100)] == [
        -12,
        -6,
        0,
        3,
        5,
        6,
        12,
    ]
    plain = build_scenes(json.loads(json.dumps(SPEC)), _backup())["scenes"]
    assert [plain[n][342] for n in (1, 2, 3)] == [50, 50, 50]
    spec = json.loads(json.dumps(SPEC)) | {"preset_volume_db": 3}
    assert not any("preset_volume" in warning for warning in lint_spec(spec))
    built = build_scenes(spec, _backup())["scenes"]
    assert [built[n][342] for n in (1, 2, 3)] == [62, 62, 62]
    # Per-scene override: only the named scene changes; the top-level value is the base.
    spec["scenes"] = {"2": {"preset_volume_db": -6}, "3": {"preset_volume_db": 6}}
    built = build_scenes(spec, _backup())["scenes"]
    assert [built[n][342] for n in (1, 2, 3)] == [62, 25, 75]
    # Nothing else in the scene changed when only the volume changed.
    base = json.loads(json.dumps(SPEC))
    base_built = build_scenes(base, _backup())["scenes"]
    only_volume = json.loads(json.dumps(base)) | {"preset_volume_db": 6}
    vol_built = build_scenes(only_volume, _backup())["scenes"]
    for n in (1, 2, 3):
        assert vol_built[n][342] == 75
        assert [i for i in range(343) if vol_built[n][i] != base_built[n][i]] == [342]


def test_preset_volume_db_rejects_non_whole_or_out_of_range_values():
    from nux_mg50_mcp.midi.preset_builder import preset_volume_raw

    for bad in (-13, 13, 3.5, True, "3", None):
        with pytest.raises(ValueError, match="preset_volume_db"):
            preset_volume_raw(bad)
        spec = json.loads(json.dumps(SPEC)) | {"preset_volume_db": bad}
        with pytest.raises(ValueError, match="preset_volume_db"):
            build_scenes(spec, _backup())
        spec = json.loads(json.dumps(SPEC)) | {"scenes": {"2": {"preset_volume_db": bad}}}
        with pytest.raises(ValueError, match="preset_volume_db"):
            build_scenes(spec, _backup())


def test_unknown_keys_in_blocks_and_scene_models_are_rejected():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    spec = json.loads(json.dumps(SPEC))
    spec["chain"][0]["sens"] = 10
    assert any("chain[0]" in warning and "unknown key" in warning for warning in lint_spec(spec))
    with pytest.raises(ValueError, match=r"chain\[0\]"):
        build_scenes(spec, _backup())

    spec = json.loads(json.dumps(SPEC))
    spec["scenes"]["2"] = {
        "models": {"CMP": {"model": "K Comp", "params": {"sustain": 30}, "enabled": False}}
    }
    assert any("models[CMP]" in warning for warning in lint_spec(spec))
    with pytest.raises(ValueError, match=r"models\[CMP\]"):
        build_scenes(spec, _backup())
    assert not any("unknown key" in warning for warning in lint_spec(SPEC))


def test_build_scenes_limits_chain_to_row_a():
    spec = json.loads(json.dumps(SPEC))
    blocks = {b["block"] for b in spec["chain"]}
    extra = [
        {"block": "EQ", "model": "6-Band EQ", "params": {}},
        {"block": "CMP", "model": "Rose Comp", "params": {}},
        {"block": "NG", "model": "Noise Gate", "params": {}},
        {"block": "EFX", "model": "Muff Fuzz", "params": {}},
        {"block": "MOD", "model": "CE-2", "params": {}},
        {"block": "S/R", "model": "S/R Ch 1", "params": {}},
    ]
    spec["chain"] += [e for e in extra if e["block"] not in blocks]
    spec["chain"] = spec["chain"][:9]
    assert len(spec["chain"]) == 9
    with pytest.raises(ValueError, match="row A"):
        build_scenes(spec, _backup())


PARALLEL = {
    "slot": "99C",
    "name": "PARALELO",
    "exp": ["DLY", "Reverse", "mix"],
    "chain": [
        {"block": "NG", "model": "Noise Gate", "params": {"sens": 30}},
        {"block": "AMP", "model": "Twin Rvb", "params": {"gain": 30}},
        {"block": "DIV", "params": {"a level": 80, "b level": 100}},
        {"block": "IR", "model": "FTwinRvb+JenC12K"},
        {"block": "MIX", "params": {"b pan": 70}},
        {"block": "DLY", "model": "Reverse"},
    ],
    "branch_b": [
        {"block": "AMP", "model": "Twin Rvb", "params": {"gain": 60}},
        {"block": "IR", "model": "JC120"},
    ],
    "scenes": {"2": {"off": ["AMP2"], "params": {"DIV": {"b level": 0}}}},
}


def _cell(scene_bytes, position):
    return scene_bytes[position * 18 : position * 18 + 18]


def test_parallel_layout_and_flag():
    built = build_scenes(json.loads(json.dumps(PARALLEL)), _backup())
    s1, s2 = built["scenes"][1], built["scenes"][2]
    assert s1[288] == 2
    assert list(_cell(s1, 2)[:6]) == [1, 13, 0, 2, 80, 100]  # DIV, mode fixed at 2
    assert list(_cell(s1, 4)[:7]) == [1, 14, 0, 100, 50, 100, 70]  # MIX defaults + pan
    # branch B starts under the DIV's column, second copies get type id + 0x20
    assert list(_cell(s1, 11)[:3]) == [1, 36, 4]
    assert _cell(s1, 11)[5] == 60  # gain of the second amp
    assert list(_cell(s1, 12)[:4]) == [1, 37, 0, 14]  # JC120 cab
    assert _cell(s1, 8)[1] == 0 and _cell(s1, 9)[1] == 0
    assert _cell(s2, 11)[0] == 0  # AMP2 off in scene 2
    assert _cell(s2, 2)[5] == 0  # DIV b level 0 in scene 2
    assert _cell(s2, 1)[0] == 1  # row A amp untouched


def test_serial_preset_clears_parallel_flag():
    built = build_scenes(json.loads(json.dumps(SPEC)), _backup())
    assert all(scene[288] == 0 for scene in built["scenes"].values())


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda s: s["chain"].pop(4), "both a DIV and a MIX"),
        (lambda s: s["chain"].insert(1, s["chain"].pop(4)), "DIV must come before MIX"),
        (lambda s: s.pop("branch_b"), "branch_b"),
        (lambda s: s["chain"][2]["params"].update(mode=0), "mode is fixed"),
        (lambda s: s["branch_b"].append({"block": "MIX"}), "not in branch_b"),
        (lambda s: s["branch_b"].append(dict(s["branch_b"][0])), "once in branch_b"),
        (lambda s: s.update(exp=["AMP2", "Twin Rvb", "gain"]), "second copy"),
        (lambda s: s.update(exp=["DIV", "Split", "mode"]), "mode is fixed"),
        (lambda s: s.update(ctrl="DIV"), "second copy"),
        (lambda s: s["scenes"]["2"].update(off=["MIX"]), "stay on"),
        (lambda s: s["chain"][2].update(enabled=False), "stay on"),
        (lambda s: s["branch_b"].append({"block": ["X"]}), "block"),
        (lambda s: s["scenes"]["2"].update(models={"DIV": {"model": "Split"}}), "one DIV"),
    ],
)
def test_parallel_rejects_bad_specs(change, match):
    spec = json.loads(json.dumps(PARALLEL))
    change(spec)
    with pytest.raises((ValueError, TypeError), match=match):
        build_scenes(spec, _backup())


def test_branch_b_without_div_is_refused():
    spec = json.loads(json.dumps(SPEC))
    spec["branch_b"] = [{"block": "EQ", "model": "6-Band EQ"}]
    with pytest.raises(ValueError, match="needs a DIV"):
        build_scenes(spec, _backup())


def test_lint_warns_about_branch_without_cab():
    from nux_mg50_mcp.midi.preset_builder import lint_spec

    spec = json.loads(json.dumps(PARALLEL))
    spec["branch_b"].pop()  # branch B keeps its amp but loses its IR
    warnings = lint_spec(spec)
    assert any("branch B has an AMP with no IR" in w for w in warnings)
    assert not any("branch A" in w for w in warnings)


def test_user_ir_models_and_ir_by_scene():
    assert model_info("IR", "U61")[0] == 60
    assert model_info("IR", "u120")[0] == 119
    for bad in ("U60", "U121", "U"):
        with pytest.raises(ValueError):
            model_info("IR", bad)
    spec = {
        "slot": "89C",
        "name": "TEST AC30 IR",
        "exp": ["AMP", "Twin Rvb", "gain"],
        "chain": [
            {"block": "AMP", "model": "Twin Rvb", "params": {"gain": 30}},
            {"block": "IR", "model": "AC30+AlnicoBlue", "params": {"level": 50}},
        ],
        "scenes": {
            "2": {"models": {"IR": {"model": "U61", "params": {"level": 40}}}},
            "3": {"models": {"IR": {"model": "U63"}}},
        },
    }
    spec["chain"][1]["params"]["low cut"] = 33
    scenes = build_scenes(spec, _backup())["scenes"]
    assert scenes[3][18 + 7] == 33  # a scene's IR keeps the chain's other IR values
    ir = 18  # second chain position
    assert scenes[1][ir : ir + 4] == bytes([1, 5, 0, 8])
    assert scenes[2][ir : ir + 4] == bytes([1, 5, 0, 60])
    assert scenes[2][ir + 6] == 40  # IR level from the scene's own params
    assert scenes[3][ir : ir + 4] == bytes([1, 5, 0, 62])


def test_scene_models_still_refuse_div_and_mix():
    spec = {
        "slot": "89C",
        "name": "PARALELO",
        "exp": ["AMP", "Twin Rvb", "gain"],
        "chain": [
            {"block": "DIV"},
            {"block": "AMP", "model": "Twin Rvb"},
            {"block": "MIX"},
        ],
        "branch_b": [{"block": "AMP", "model": "Twin Rvb"}],
        "scenes": {"2": {"models": {"DIV": {"model": "Split"}}}},
    }
    with pytest.raises(ValueError, match="one DIV model"):
        build_scenes(spec, _backup())
