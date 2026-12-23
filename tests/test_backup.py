import json

import pytest

from nux_mg50_mcp.midi.backup import (
    BLOCK_SIZE,
    describe_backup,
    diff_presets,
    diff_steps,
    export_backup,
    load_backup,
    preset_detail,
    slot_index,
    slot_label,
)


def block(name: str, fill: int = 0) -> bytes:
    data = bytearray([fill]) * BLOCK_SIZE
    data[:7] = b"PRE_E\x04\x00"
    for offset in (398, 741, 1084):
        text = name.encode() + b"\x00"
        data[offset : offset + len(text)] = text
    data[370:380] = b"2A&d\x002A&d\x00"  # repeated parameter bytes must not win
    return bytes(data)


def make_backup(tmp_path, names, fills=None):
    header = b"NUXGeneralData" + b"\x00" * 10 + b"presetV\x003\x00firmwareV\x001.1.1"
    header += b"\x00" * (68 - len(header))
    fills = fills or [0] * len(names)
    data = header + b"".join(block(n, f) for n, f in zip(names, fills, strict=True))
    file = tmp_path / "all.mg50AllPreset"
    file.write_bytes(data)
    return file


def test_slot_labels():
    assert slot_label(0) == "01A" and slot_label(4) == "02B" and slot_label(296) == "99C"
    assert slot_index("02b") == 4 and slot_index("99C") == 296 and slot_index("7") == 7
    with pytest.raises(ValueError):
        slot_index("00A")


def test_describe_lists_used_presets(tmp_path):
    file = make_backup(tmp_path, ["Shoe Fuzz", "USER'S EMPTY", "Post Punk"])
    info = describe_backup(file)
    assert info["header_size"] == 68 and info["blocks"] == 3 and info["used"] == 2
    assert [p["slot"] for p in info["presets"]] == ["01A", "01C"]
    assert info["presets"][0]["name"] == "Shoe Fuzz"
    assert info["warnings"]  # not 297 blocks
    assert len(describe_backup(file, include_empty=True)["presets"]) == 3


def test_detail_and_diff(tmp_path):
    file = make_backup(tmp_path, ["One", "One"], fills=[0, 0])
    raw = bytearray(file.read_bytes())
    raw[68 + BLOCK_SIZE + 100] = 50
    file.write_bytes(bytes(raw))
    assert len(bytes.fromhex(preset_detail(file, "01A")["hex"].replace(" ", ""))) == BLOCK_SIZE
    diff = diff_presets(file, "01A", "01B")
    assert diff["differences"] == 1 and diff["changes"][0] == {
        "offset": 100,
        "offset_hex": "0x064",
        "a": 0,
        "b": 50,
    }


def test_export_refuses_non_empty_folder(tmp_path):
    file = make_backup(tmp_path, ["Shoe Fuzz", "USER'S EMPTY"])
    out = tmp_path / "out"
    result = export_backup(file, out)
    assert result["presets"] == ["01A_Shoe_Fuzz.json"]
    assert json.loads((out / "index.json").read_text())["used"] == 1
    with pytest.raises(FileExistsError):
        export_backup(file, out)


def test_rejects_other_files(tmp_path):
    bad = tmp_path / "x.bin"
    bad.write_bytes(b"hello")
    with pytest.raises(ValueError):
        describe_backup(bad)


def test_diff_steps(tmp_path):
    a = make_backup(tmp_path, ["Map"])
    raw = bytearray(a.read_bytes())
    raw[68 + 300] = 7
    b = tmp_path / "paso01.mg50AllPreset"
    b.write_bytes(bytes(raw))
    result = diff_steps([a, b], "01A")
    step = result["steps"][0]
    assert step["changes"] == [{"offset": 300, "offset_hex": "0x12C", "before": 0, "after": 7}]
    assert step["from"] == str(a) and step["to"] == str(b) and not step["has_more"]
    assert result["baseline_name"] == "Map"
    back = diff_steps([b, a], "01A")["steps"][0]["changes"][0]
    assert (back["before"], back["after"]) == (7, 0)  # order given is kept


def test_cli_diff_steps_needs_two_files(tmp_path, capsys):
    from nux_mg50_mcp.cli import main

    a = make_backup(tmp_path, ["Map"])
    with pytest.raises(SystemExit):
        main(["diff-steps", str(a), "--slot", "01A"])
    assert "at least two" in capsys.readouterr().err


def _put_chain(raw, scene_base, slots):
    for position, values in slots.items():
        start = scene_base + 80 + 18 * (position - 1)
        raw[start : start + len(values)] = bytes(values)


def test_scene_fields(tmp_path):
    file = make_backup(tmp_path, ["Map"])
    raw = bytearray(file.read_bytes())
    base = 68 + 343  # scene 2 of slot 01A
    _put_chain(
        raw,
        base,
        {1: [1, 1, 0, 10], 4: [1, 4, 13, 40, 42, 30], 10: [1, 7, 7, 60], 11: [0, 8, 1, 77]},
    )
    _put_chain(raw, 68, {4: [1, 4, 1, 0, 38]})  # scene 1: amp only, no delay block
    file.write_bytes(bytes(raw))
    scenes = preset_detail(file, "01A")["scenes"]
    assert len(scenes) == 3 and all(s["verified"] for s in scenes)
    s2 = scenes[1]
    assert s2["amp_model"] == "SLO 100" and s2["amp_model_number"] == 14
    assert list(s2["amp_params"].items())[:3] == [("gain", 40), ("master", 42), ("bass", 30)]
    assert len(s2["amp_params"]) == 7
    assert s2["delay_on"] is True
    assert [b["block"] for b in s2["chain"]] == ["GATE", "AMP", "DLY", "RVB"]
    assert s2["chain"][3]["enabled"] is False and s2["chain"][3]["offset"] == 260
    assert s2["chain"][0]["params_raw"] == [10] + [0] * 14
    assert scenes[0]["amp_model"] == "Deluxe Rvb" and scenes[0]["delay_on"] is None
    assert scenes[0]["chain"] == [scenes[0]["chain"][0]]  # fixture filler stays outside
    assert scenes[2]["amp_model"] is None and scenes[2]["chain"] == []
    with pytest.raises(ValueError):
        load_backup(file).block("01A").chain(0)


def test_second_instance_blocks(tmp_path):
    file = make_backup(tmp_path, ["Map"])
    raw = bytearray(file.read_bytes())
    # amp as a second instance only (0x20 | 4), two delays with only the second on
    _put_chain(raw, 68, {1: [1, 36, 13, 60], 2: [0, 7, 0], 3: [1, 39, 0]})
    file.write_bytes(bytes(raw))
    s1 = preset_detail(file, "01A")["scenes"][0]
    assert s1["amp_model"] == "SLO 100" and s1["amp_params"]["gain"] == 60
    assert [(b["block"], b["instance"]) for b in s1["chain"]] == [
        ("AMP", 2),
        ("DLY", 1),
        ("DLY", 2),
    ]
    assert s1["delay_on"] is True and s1["amp_blocks"] == 1


def test_amp_found_at_any_chain_position(tmp_path):
    file = make_backup(tmp_path, ["Map"])
    raw = bytearray(file.read_bytes())
    _put_chain(raw, 68, {1: [1, 29, 0], 2: [1, 4, 13, 55], 3: [1, 99, 2]})
    file.write_bytes(bytes(raw))
    detail = preset_detail(file, "01A")
    s1 = detail["scenes"][0]
    assert s1["amp_model"] == "SLO 100" and s1["amp_params"]["gain"] == 55
    assert s1["chain"][0]["block"] is None and s1["chain"][0]["type_id"] == 29
    raw[68 + 80 + 18 + 2] = 60  # a DeepImage amp: named, values left raw
    file.write_bytes(bytes(raw))
    detail = preset_detail(file, "01A")
    assert detail["scenes"][0]["amp_model"] == "IMG Mars Asto 50 HG"
    assert detail["scenes"][0]["amp_params_raw"][0] == 55
    assert len(detail["scenes"][0]["amp_params_raw"]) == 8
    assert detail["warnings"]  # synthetic file has no presetV 3 trailer


def test_efx_type_named(tmp_path):
    file = make_backup(tmp_path, ["Map"])
    raw = bytearray(file.read_bytes())
    _put_chain(raw, 68, {1: [1, 3, 4, 53], 2: [0, 35, 0]})
    file.write_bytes(bytes(raw))
    chain = preset_detail(file, "01A")["scenes"][0]["chain"]
    assert [(b["block"], b["instance"]) for b in chain] == [("EFX", 1), ("EFX", 2)]


def test_chain_reads_row_b_up_to_position_16(tmp_path):
    file = make_backup(tmp_path, ["Map"])
    raw = bytearray(file.read_bytes())
    # factory layout: row A from position 1, row B from position 10 (0-based 9) to 16
    _put_chain(raw, 68, {1: [1, 13, 0, 2, 100, 100], 10: [1, 36, 0], 16: [1, 8, 1, 50]})
    raw[68 + 80 + 18 * 16 : 68 + 80 + 18 * 16 + 4] = bytes([2, 1, 1, 8])  # not a block
    file.write_bytes(bytes(raw))
    chain = preset_detail(file, "01A")["scenes"][0]["chain"]
    assert [(b["position"], b["type_id"]) for b in chain] == [(1, 13), (10, 36), (16, 8)]
