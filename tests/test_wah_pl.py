"""WAH (type 10) and P.L (type 12): unified block table, reading, builder and tools."""

import json

import pytest
from test_mg50_protocol import FakeWritablePedal
from test_preset_builder import SPEC, _backup, _block, _named_scene

from nux_mg50_mcp.device_catalog import (
    BLOCK_ALIASES,
    BLOCK_TYPE,
    BLOCK_TYPES,
    BLOCKS,
    PROBABLE_BLOCKS,
)
from nux_mg50_mcp.midi import backup, find, health, library, pedal_tools
from nux_mg50_mcp.midi import preset_builder as builder


def _spec_with(*entries, exp=None):
    spec = json.loads(json.dumps(SPEC))
    spec["chain"].extend(entries)
    if exp is not None:
        spec["exp"] = exp
    return spec


def test_one_block_table_is_shared_by_reader_builder_and_catalog():
    assert backup.BLOCK_TYPES == BLOCK_TYPES
    assert builder.BLOCK_TYPE == BLOCK_TYPE
    assert BLOCK_TYPES[10] == "WAH" and BLOCK_TYPES[12] == "P.L"
    assert BLOCK_TYPE["WAH"] == 10 and BLOCK_TYPE["PL"] == 12
    assert BLOCK_ALIASES == {"GATE": "NG", "P.L": "PL"}
    assert PROBABLE_BLOCKS == frozenset({"WAH", "PL"})
    for key, meta in BLOCKS.items():
        assert BLOCK_TYPES[BLOCK_TYPE[key]] == meta["name"]


def test_reading_wah_and_pl_names_models_and_knobs_with_a_warning():
    block = _block(
        "01A",
        "WAH PL",
        [
            (1, 10, 3, [33, 3]),  # Horse Wah
            (1, 12, 0, [30, 75]),  # P.L
            (1, 10, 0, []),  # Clyde: no knobs
        ],
    )
    chain = block.chain(1)
    assert [item["block"] for item in chain] == ["WAH", "P.L", "WAH"]
    assert chain[0]["mapping"] == "probable"
    assert "forma de datos" in chain[0]["warning"]
    readable = pedal_tools.readable_chain(chain)
    assert readable[0]["block"] == "WAH"
    assert readable[0]["model"] == "Horse Wah"
    assert readable[0]["params"] == {"contour": 33, "range": 3}
    assert readable[0]["mapping"] == "probable" and "probable" in readable[0]["warning"]
    assert readable[1]["block"] == "PL"
    assert readable[1]["model"] == "P.L"
    assert readable[1]["params"] == {"min": 30, "max": 75}
    assert readable[1]["warning"]
    assert readable[2]["model"] == "Clyde" and readable[2]["params"] == {}
    assert readable[2]["params_raw"] == [0] * 15


def test_reading_wah_octave_shift_and_unknown_models():
    block = _block(
        "01A",
        "WAH MODES",
        [(1, 10, 4, [1]), (1, 10, 9, [7])],
    )
    readable = pedal_tools.readable_chain(block.chain(1))
    assert readable[0]["model"] == "Octave-Shift"
    assert readable[0]["params"] == {"mode": 1}
    assert readable[1]["model"] == "#9" and readable[1]["params"] == {}
    assert readable[1]["params_raw"][0] == 7


def test_readable_preset_carries_the_probable_mapping_warning():
    block = _block("01A", "WAH PL", [(1, 10, 3, [33, 3]), (1, 12, 0, [30, 75])])
    scenes = {n: block.data[80 + (n - 1) * 343 : 80 + (n - 1) * 343 + 343] for n in (1, 2, 3)}
    preset = pedal_tools._readable_preset(0, scenes)
    assert preset["scenes"][1][0]["block"] == "WAH"
    assert preset["scenes"][1][1]["block"] == "PL"
    assert any("mapeo probable" in warning for warning in preset["warnings"])


def test_models_and_knobs_follow_the_catalog():
    assert builder.model_info("WAH", "Clyde") == (0, ())
    assert builder.model_info("WAH", "Cry BB") == (1, ())
    assert builder.model_info("WAH", "V847") == (2, ())
    assert builder.model_info("WAH", "Horse Wah") == (3, ("contour", "range"))
    assert builder.model_info("WAH", "Octave-Shift") == (4, ("mode",))
    assert builder.model_info("WAH", "horse wah")[0] == 3
    assert builder.model_info("PL", "P.L") == (0, ("min", "max"))
    assert builder.model_info("P.L", "p.l") == (0, ("min", "max"))
    with pytest.raises(ValueError, match="unknown WAH model"):
        builder.model_info("WAH", "Nope")
    assert builder.control_range("WAH", "Horse Wah", "contour") == (0, 100)
    assert builder.control_range("WAH", "Horse Wah", "range") == (1, 6)
    assert builder.control_range("WAH", "Octave-Shift", "mode") == (0, 1)
    assert builder.control_range("PL", "P.L", "min") == (0, 50)
    assert builder.control_range("PL", "P.L", "max") == (51, 100)
    table = pedal_tools.list_models()
    assert [e["model"] for e in table["WAH"]] == [
        "Clyde",
        "Cry BB",
        "V847",
        "Horse Wah",
        "Octave-Shift",
    ]
    assert table["WAH"][3]["params"] == ["contour", "range"]
    assert table["PL"] == [
        {"model": "P.L", "params": ["min", "max"], "note": table["PL"][0]["note"]}
    ]
    assert "probable" in table["WAH"][0]["note"]
    assert pedal_tools.list_models("wah")["WAH"] == table["WAH"]
    assert pedal_tools.list_models("P.L")["PL"] == table["PL"]
    assert pedal_tools.list_models("PL")["PL"] == table["PL"]


def test_builder_writes_wah_and_pl_bytes_and_warns():
    spec = _spec_with(
        {"block": "WAH", "model": "Horse Wah", "params": {"contour": 33, "range": 3}},
        {"block": "P.L", "model": "P.L", "params": {"min": 30, "max": 75}},
    )
    built = builder.build_scenes(spec, _backup())
    scene = built["scenes"][1]
    assert scene[90:95] == bytes([1, 10, 3, 33, 3])
    assert scene[108:113] == bytes([1, 12, 0, 30, 75])
    assert any("mapeo probable" in warning for warning in built["warnings"])
    decoded = builder.describe(272, built["scenes"])
    chain = decoded["chain"][1]
    assert [(b["block"], b["model_index"]) for b in chain[-2:]] == [("WAH", 3), ("P.L", 0)]


def test_builder_wah_models_without_knobs_and_octave_shift():
    spec = _spec_with(
        {"block": "WAH", "model": "Octave-Shift", "params": {"mode": 1}},
        {"block": "P.L", "params": {"min": 0, "max": 100}},
        exp=["WAH", "Octave-Shift", "mode"],
    )
    built = builder.build_scenes(spec, _backup())
    scene = built["scenes"][1]
    assert scene[90:94] == bytes([1, 10, 4, 1])
    assert scene[108:112] == bytes([1, 12, 0, 0])
    assert scene[108:113] == bytes([1, 12, 0, 0, 100])
    assert scene[308:311] == bytes([10, 4, 0])
    clyde = _spec_with({"block": "WAH", "model": "Clyde"})
    scene = builder.build_scenes(clyde, _backup())["scenes"][1]
    assert scene[90:93] == bytes([1, 10, 0])


@pytest.mark.parametrize(
    ("block", "model", "params", "match"),
    [
        ("WAH", "Horse Wah", {"range": 0}, "1..6"),
        ("WAH", "Horse Wah", {"range": 7}, "1..6"),
        ("WAH", "Horse Wah", {"contour": 101}, "0..100"),
        ("WAH", "Octave-Shift", {"mode": 2}, "0..1"),
        ("PL", "P.L", {"min": 51}, "0..50"),
        ("PL", "P.L", {"max": 50}, "51..100"),
        ("WAH", "Nope", {}, "unknown WAH model"),
        ("WAH", "Horse Wah", {"bogus": 1}, "unknown control"),
    ],
)
def test_builder_validates_wah_and_pl_ranges(block, model, params, match):
    spec = _spec_with({"block": block, "model": model, "params": params})
    with pytest.raises(ValueError, match=match):
        builder.build_scenes(spec, _backup())


@pytest.fixture
def backups(tmp_path, monkeypatch):
    folder = tmp_path / "bk"
    folder.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(folder))
    return folder


def _full_entry(scenes, name):
    return {"name": name, "scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()}}


def test_find_by_block_wah_pl_and_model(backups):
    spec = _spec_with(
        {"block": "WAH", "model": "Horse Wah", "params": {"contour": 33, "range": 3}},
        {"block": "P.L", "params": {"min": 30, "max": 75}},
    )
    spec["slot"] = "91C"
    spec["name"] = "WAH PL"
    scenes = builder.build_scenes(spec, _backup())["scenes"]
    path = backups / "full_01A-99C_20261214-130000_01.json"
    path.write_text(
        json.dumps(
            {
                "kind": "full",
                "complete": True,
                "slots": {"91C": _full_entry(scenes, "WAH PL")},
            }
        )
    )
    found = find.find_presets(block="WAH")
    assert found["total"] == 1
    match = found["presets"][0]["matched_blocks"][0]
    assert match["block"] == "WAH" and match["model"] == "Horse Wah"
    assert match["params"] == {"contour": 33, "range": 3}
    assert find.find_presets(block="P.L")["total"] == 1
    pl = find.find_presets(block="PL")["presets"][0]["matched_blocks"][0]
    assert pl["block"] == "PL" and pl["model"] == "P.L"
    assert pl["params"] == {"min": 30, "max": 75}
    assert find.find_presets(model="horse wah")["total"] == 1
    assert find.find_presets(block="WAH")["filters"]["block"] == "WAH"


def test_health_and_library_understand_wah_and_pl(backups, tmp_path):
    spec = _spec_with(
        {"block": "WAH", "model": "Horse Wah", "params": {"contour": 40, "range": 3}},
        {"block": "PL", "params": {"min": 30, "max": 75}},
        exp=["WAH", "Horse Wah", "contour"],
    )
    spec["ctrl"] = "PL"
    spec["slot"] = "91C"
    spec["name"] = "WAH PL"
    scenes = builder.build_scenes(spec, _backup())["scenes"]
    preset = pedal_tools._readable_preset(272, scenes)
    assert preset["exp"] == "WAH Horse Wah contour"
    assert preset["ctrl"] == "PL"
    findings = health.check_preset(preset, scenes)
    assert not [f for f in findings if f["code"].endswith("_missing_block")]
    path = backups / "full_01A-99C_20261214-140000_01.json"
    path.write_text(
        json.dumps(
            {
                "kind": "full",
                "complete": True,
                "slots": {"91C": _full_entry(scenes, "WAH PL")},
            }
        )
    )
    out = library.write_library(backup_file=path.name, out_dir=tmp_path / "lib")
    assert out["added"] == ["91C"]
    text = (tmp_path / "lib" / "91C.md").read_text("utf-8")
    assert "| WAH | Horse Wah | on | contour 40, range 3 |" in text
    assert "| PL | P.L | on | min 30, max 75 |" in text
    assert "Aviso:" in text and "mapeo probable" in text


def _wpl_scene():
    scene = bytearray(_named_scene("WPL", [(1, 10, 3), (1, 12, 0)]))
    scene[0:18] = bytes([1, 10, 3, 33, 3]) + bytes(13)
    scene[18:36] = bytes([1, 12, 0, 30, 75]) + bytes(13)
    return bytes(scene)


@pytest.fixture
def pedal_env(tmp_path, monkeypatch):
    folder = tmp_path / "bk"
    folder.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(folder))
    monkeypatch.setattr(pedal_tools, "_check_ports", lambda: None)
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)
    return folder


def test_set_params_validates_wah_pl_ranges(pedal_env):
    fake = FakeWritablePedal(_wpl_scene())
    out = pedal_tools.set_params(
        "92A",
        "WPL",
        [
            {"block": "WAH", "param": "contour", "value": 40},
            {"block": "WAH", "param": "range", "value": 5},
            {"block": "P.L", "param": "min", "value": 40},
        ],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    assert fake.stored[1][0:5] == bytes([1, 10, 3, 40, 5])
    assert fake.stored[1][18:23] == bytes([1, 12, 0, 40, 75])
    for change, match in (
        ({"block": "WAH", "param": "range", "value": 7}, "1..6"),
        ({"block": "WAH", "param": "range", "value": 0}, "1..6"),
        ({"block": "PL", "param": "min", "value": 51}, "0..50"),
        ({"block": "PL", "param": "max", "value": 50}, "51..100"),
    ):
        with pytest.raises(ValueError, match=match):
            pedal_tools.set_params("92A", "WPL", [change], _rtmidi_module=fake)


def test_set_model_and_set_exp_accept_wah(pedal_env):
    fake = FakeWritablePedal(_wpl_scene())
    out = pedal_tools.set_model(
        "92A", "WPL", "WAH", "Octave-Shift", {"mode": 1}, [1], _rtmidi_module=fake
    )
    assert out["verified"] is True
    assert fake.stored[1][0:4] == bytes([1, 10, 4, 1])
    assert fake.stored[2][0:4] == bytes([1, 10, 3, 33])
    out = pedal_tools.set_exp("92A", "WPL", "P.L", "max", _rtmidi_module=fake)
    assert out["verified"] is True
    assert bytes(fake.stored[1][308:311]) == bytes([12, 0, 1])
