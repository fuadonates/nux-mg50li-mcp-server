"""Offline viewer tests with generated scenes, independent of personal backups."""

import json
import runpy
from pathlib import Path

import pytest

from nux_mg50_mcp.midi.backup import slot_label

viewer = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "visor_respaldo.py"))


def test_export_preserves_both_rows_and_instances():
    def block(position, instance):
        return {
            "block": "MOD",
            "position": position,
            "instance": instance,
            "enabled": instance == 1,
            "model_index": 10,
            "params_raw": [40, 85],
        }

    scene = viewer["scene_data"]([block(8, 1), block(10, 2)], "MOD rate")
    assert scene["a"][0]["id"] == "MOD"
    assert scene["b"][0]["id"] == "MOD2"
    assert not scene["b"][0]["on"]
    assert scene["b"][0]["params"]["rate"] == 40
    assert scene["target"] == "MOD rate"


def test_ctrl_preserves_empty_first_input_external_exp_and_instances():
    data = bytearray(343)
    data[308:317] = bytes([15, 0, 0, 1, 0, 0, 15, 39, 17])
    exp, exp2, external, ctrl = viewer["assignment_cells"](bytes(data))
    assert exp == ["----"] * 3
    assert exp2[0] == "GATE1" and exp2[-1] == "sens"
    assert external == ["----", "DLY2"]
    assert ctrl == ["SCENE"]
    data[316] = 39
    patch = viewer["read_patch"](dict.fromkeys((1, 2, 3), bytes(data)), 0)
    assert all(s["ctrl"] == "DLY2" for s in patch["scenes"])


def test_complete_snapshot_without_raw_data():
    entry = {"scene_bytes": {str(n): bytes(343).hex() for n in (1, 2, 3)}}
    slots = {slot_label(i): entry for i in range(297)}
    backup = {"kind": "full", "complete": True, "slots": slots}
    data = viewer["library"](backup)
    assert len(data) == 297
    assert data[0]["slot"] == "01A" and data[-1]["slot"] == "99C"
    assert all(len(p["scenes"]) == 3 for p in data)
    assert "scene_bytes" not in json.dumps(data)


@pytest.mark.parametrize("entry", [None, {}, {"scene_bytes": {"1": "00", "2": "xx"}}])
def test_bad_data_does_not_shift_slot_numbers(entry):
    with pytest.raises(ValueError, match="01A"):
        viewer["library"]({"kind": "full", "complete": True, "slots": {"01A": entry}})


def test_text_round_trip_and_missing_marker():
    data = [{"name": "Guitarra </script> á & <"}]
    html = viewer["embed"](viewer["MARKER"], data)
    assert html.count("</script>") == 1
    assert json.loads(html.split(">", 1)[1].split("</script>")[0]) == data
    with pytest.raises(ValueError):
        viewer["embed"]("", data)


def _item(block, model, params):
    return {"block": block, "model": model, "params": dict.fromkeys(params, 0)}


def test_extra_params_power_amp_and_sub_division():
    extra = viewer["extra_params"]
    raw = [0, 27, 37, 58, 60, 50, 50, 50, 2, 45, 55, 50, 0, 0, 0]
    amp = _item("AMP", "Deluxe Rvb", ["inputs", "gain", "bass", "treble"])
    assert extra({"params_raw": raw}, amp) == {"power amp": 2, "bias": 45, "level": 55}
    # DeepImage guarda otros datos en esos bytes.
    assert extra({"params_raw": raw}, _item("AMP", "IMG Deluxe Rvb", ["gain"])) == {}
    ce2 = _item("MOD", "CE-2", ["rate", "depth"])
    assert extra({"params_raw": [22, 41, 6] + [0] * 12}, ce2) == {"sub d.": 6}
    # Sin subdivisión: el byte vale 0 o es otro control.
    stereo = _item("DLY", "Stereo Delay", ["l.level", "l.repeat"])
    assert extra({"params_raw": [1, 2, 55] + [0] * 12}, stereo) == {}
    assert extra({"params_raw": [6] * 15}, _item("MOD", "Desconocido", [])) == {}


def test_preset_volume_is_independent_per_scene():
    raw = {n: bytes(342) + bytes([v]) for n, v in enumerate((67, 50, 0), start=1)}
    patch = viewer["read_patch"](raw, 0)
    assert [scene["volume"] for scene in patch["scenes"]] == [4, 0, -12]


def test_tempo_comes_from_byte_291():
    data = bytearray(343)
    data[291] = 73
    patch = viewer["read_patch"](dict.fromkeys((1, 2, 3), bytes(data)), 0)
    assert patch["tempo"] == 73
    data[291] = 0
    assert "tempo" not in viewer["read_patch"](dict.fromkeys((1, 2, 3), bytes(data)), 0)


def test_comparison_uses_selected_backup_normalized_specs_and_all_versions(tmp_path, monkeypatch):
    from test_preset_builder import SPEC, _backup

    from nux_mg50_mcp.midi import pedal_tools
    from nux_mg50_mcp.midi.preset_builder import build_scenes

    monkeypatch.setattr(pedal_tools, "_latest_full_backup", lambda: pytest.fail("wrong backup"))
    spec = SPEC | {"slot": "95B"}
    reference = _backup()
    raw = build_scenes(spec, reference, "90B")["scenes"]
    slots = {"95B": {"scene_bytes": {str(k): v.hex() for k, v in raw.items()}}}
    (tmp_path / "one.json").write_text(json.dumps(spec))
    (tmp_path / "two.json").write_text(json.dumps(spec | {"name": "OTHER"}))
    (tmp_path / "wrong.json").write_text(json.dumps({"slot": "95B"}))
    (tmp_path / "bad.json").write_text("{broken")
    patches = [{"slot": "95B", "name": spec["name"]}, {"slot": "97C", "name": "other"}]
    skipped = viewer["compare_library"](patches, slots, reference, tmp_path)
    assert skipped == ["bad.json", "wrong.json"]
    first, second, invalid = patches[0]["versions"]
    assert first["file"] == "one.json" and first["changes"] == []
    assert second["file"] == "two.json" and len(second["changes"]) == 1
    assert second["changes"][0]["kind"] == "name"
    assert second["changes"][0]["backup"] == spec["name"]
    assert "error" in invalid and "versions" not in patches[1]
    assert "scene_bytes" not in json.dumps(patches)


def test_visual_differences_are_scoped_to_instance_scene_and_control():
    from copy import deepcopy

    from nux_mg50_mcp.midi.drift import compare_presets

    mod = {"block": "MOD", "model": "Chorus", "on": True, "params": {"rate": 5}}
    gate = {"block": "NG", "model": "Noise Gate", "on": True, "params": {"sens": 8}}
    want = {"name": "TEST", "scenes": {n: [gate, mod, mod.copy()] for n in (1, 2, 3)}}
    have = {"name": "TEST", "scenes": {n: deepcopy(chain) for n, chain in want["scenes"].items()}}
    have["scenes"][1][0]["params"]["sens"] = 20
    have["scenes"][2][2]["on"] = False
    have["scenes"][3][1]["model"] = "Flanger"
    result = compare_presets(want, have)
    assert [(row["scene"], row["block"], row["kind"]) for row in result["changes"]] == [
        (1, "NG", "tuned"),
        (2, "MOD2", "state"),
        (3, "MOD", "model"),
    ]
    assert result["changes"][0]["spec"] == 8
    assert result["changes"][0]["backup"] == 20
    assert result["changes"][0]["control"] == "sens"
    have["scenes"][1] = [mod, gate, mod]
    order = compare_presets(want, have)["changes"][0]
    assert order["kind"] == "order"
    assert order["spec"] == ["NG", "MOD", "MOD2"]
    assert order["backup"] == ["MOD", "NG", "MOD2"]
