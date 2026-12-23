import json

import pytest
from test_mg50_protocol import FakeWritablePedal
from test_preset_builder import SPEC, _backup, _named_scene

from nux_mg50_mcp.device_catalog import CATALOG
from nux_mg50_mcp.midi import pedal_tools, ports
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)


def _empty():
    scene = bytearray(343)
    scene[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    return bytes(scene)


def test_preview_does_not_need_pedal():
    out = pedal_tools.preview_preset(SPEC)
    assert out["dry_run"] is True and out["preset"]["name"] == "REVERSO LUSH"


def test_write_backs_up_and_list_and_restore(tmp_path):
    fake = FakeWritablePedal(_empty())
    result = pedal_tools.write_preset(SPEC, _rtmidi_module=fake)
    assert result["verified"] is True
    listed = pedal_tools.list_backups("91C")["backups"]
    assert len(listed) == 1 and listed[0]["name"] == EMPTY_NAME
    restored = pedal_tools.restore_slot("91C", listed[0]["file"], _rtmidi_module=fake)
    assert restored["verified"] is True and restored["restored_name"] == EMPTY_NAME
    assert bytes(fake.stored[1]) == _empty()
    # the restore saved REVERSO LUSH first, so it can be undone too
    saved = json.loads((tmp_path / "bk" / restored["previous_saved_in"]).read_text())
    assert saved["name"] == "REVERSO LUSH"


def test_restore_refuses_paths_outside_backup_dir(tmp_path):
    outside = tmp_path / "x.json"
    outside.write_text("{}")
    with pytest.raises(ValueError, match="not a backup file"):
        pedal_tools.restore_slot("91C", "../x.json")


def test_set_block_uses_new_backup_each_time():
    fake = FakeWritablePedal(_named_scene("MURO FUZZ", [(1, 1, 0), (0, 4, 8)]))
    out = pedal_tools.set_block("90A", "amp", True, "MURO FUZZ", _rtmidi_module=fake)
    assert out["verified"] is True
    assert out["backup"].endswith(".json") and "setblock_90A_" in out["backup"]


def test_refuses_while_nux_audio_runs(monkeypatch):
    monkeypatch.setattr(ports, "nux_audio_running", lambda: True)
    with pytest.raises(RuntimeError, match="Close NUX Audio"):
        pedal_tools.write_preset(SPEC, _rtmidi_module=FakeWritablePedal(_empty()))


def test_bad_slot_and_models():
    with pytest.raises(ValueError):
        pedal_tools.read_slot("ZZ")
    assert "DLY" in pedal_tools.list_models("dly")
    amps = pedal_tools.list_models("amp")["AMP"]
    assert any(a["model"] == "Twin Rvb" and "gain" in a["params"] for a in amps)
    assert pedal_tools.list_models("IR")["IR"][0]["params"][0] == "cab"
    with pytest.raises(ValueError):
        pedal_tools.list_models("nope")


def test_list_models_includes_factory_irs_and_skips_unnamed_slots():
    entries = pedal_tools.list_models("IR")["IR"]
    models = [entry["model"] for entry in entries]
    expected = [name for name in CATALOG["IR"]["slots"] if name is not None]
    assert models == [*expected, "U61..U120"]
    assert "AVE Friedboy V30" in models
    assert "AVE Jeezus Pierce" in models
    assert "AMP SV212" in models
    assert not any(str(model).startswith("#") for model in models)
    assert all(entry["params"][0] == "cab" for entry in entries)


def test_readable_chain_names_factory_irs_and_unnamed_slots():
    raw = [27, 6, 2, 50, 36, 29, 50]
    chain = [
        {"block": "IR", "enabled": True, "model_index": 0, "params_raw": raw},
        {"block": "IR", "enabled": True, "model_index": 0, "params_raw": [28, *raw[1:]]},
        {"block": "IR", "enabled": True, "model_index": 0, "params_raw": [43, *raw[1:]]},
        {"block": "IR", "enabled": True, "model_index": 0, "params_raw": [31, *raw[1:]]},
        {"block": "IR", "enabled": True, "model_index": 0, "params_raw": [60, *raw[1:]]},
    ]
    out = pedal_tools.readable_chain(chain)
    assert [item["model"] for item in out] == [
        "AVE Friedboy V30",
        "AVE Jeezus Pierce",
        "AMP SV212",
        "#31",
        "U61",
    ]


@pytest.mark.parametrize(
    ("name", "cab"),
    [("AVE Friedboy V30", 27), ("AVE Jeezus Pierce", 28), ("AMP SV212", 43)],
)
def test_preview_accepts_named_factory_ir_cabs(name, cab):
    spec = json.loads(json.dumps(SPEC))
    spec["chain"][3]["model"] = name
    out = pedal_tools.preview_preset(spec)
    assert out["dry_run"] is True
    ir = next(entry for entry in out["preset"]["chain"][1] if entry["type_id"] & 0x1F == 5)
    assert ir["params_raw"][0] == cab


def test_preview_rejects_unnamed_factory_ir_slot():
    spec = json.loads(json.dumps(SPEC))
    spec["chain"][3]["model"] = "#31"
    with pytest.raises(ValueError, match="unknown IR cab"):
        pedal_tools.preview_preset(spec)


def test_bare_number_is_not_taken_as_a_slot():
    with pytest.raises(ValueError, match="01A..99C"):
        pedal_tools.preview_preset({**SPEC, "slot": "91"})
    with pytest.raises(ValueError, match="01A..99C"):
        pedal_tools.preview_preset({**SPEC, "slot": 270})


def test_list_backups_newest_first(tmp_path):
    import os

    folder = pedal_tools.backup_dir()
    for name, stamp in (("write_91C_x.json", 1_000), ("restore_91C_y.json", 2_000)):
        (folder / name).write_text(json.dumps({"slot": "91C", "scene_bytes": {}}))
        os.utime(folder / name, (stamp, stamp))
    assert [b["file"] for b in pedal_tools.list_backups()["backups"]] == [
        "restore_91C_y.json",
        "write_91C_x.json",
    ]


def test_restore_rolls_back_when_the_write_fails(tmp_path):
    fake = FakeWritablePedal(_empty())
    pedal_tools.write_preset(SPEC, _rtmidi_module=fake)
    listed = pedal_tools.list_backups("91C")["backups"]
    fake.fail_first_write = True
    with pytest.raises(RuntimeError, match="written back and verified"):
        pedal_tools.restore_slot("91C", listed[0]["file"], _rtmidi_module=fake)


def test_mock_driver_never_touches_pedal(monkeypatch):
    monkeypatch.setenv("NUX_DRIVER", "mock")
    with pytest.raises(RuntimeError, match="mock"):
        pedal_tools.read_slot("91C")


def _dly_scene():
    # NG on, DLY Digi Delay (model 1): e.level 20, f.back 30, d.time 42, hidden 6
    scene = bytearray(_named_scene("ECO", [(1, 1, 0), (1, 7, 1)]))
    scene[18 + 3 : 18 + 7] = bytes([20, 30, 42, 6])
    return bytes(scene)


def test_set_params_changes_only_requested_scenes():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.set_params(
        "92A",
        "ECO",
        [{"block": "dly", "param": "F.Back", "value": 55, "scenes": [2]}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and out["changed"] is True
    assert fake.stored[2][18 + 4] == 55 and fake.stored[1][18 + 4] == 30


def test_set_params_changes_preset_volume_per_scene_and_read_slot_shows_it():
    import os
    from pathlib import Path

    neutral = bytearray(_dly_scene())
    neutral[342] = 50
    fake = FakeWritablePedal(bytes(neutral))
    before = {n: bytes(fake.stored[n]) for n in (1, 2, 3)}
    out = pedal_tools.set_params(
        "92A",
        "ECO",
        [{"block": "PRESET", "param": "volume_db", "value": 6, "scenes": [1, 3]}],
        _rtmidi_module=fake,
    )
    assert out["changed"] is True and out["verified"] is True
    assert [fake.stored[n][342] for n in (1, 2, 3)] == [75, 50, 75]
    for n in (1, 3):
        assert [i for i in range(343) if fake.stored[n][i] != before[n][i]] == [342]
    assert bytes(fake.stored[2]) == before[2]
    # Backup saved the previous content before writing.
    saved = json.loads(
        (Path(os.environ["NUX_BACKUP_DIR"]) / out["backup"]).read_text(encoding="utf-8")
    )
    assert saved["scene_bytes"]["1"] == before[1].hex()
    # Negative value on another scene; alias spellings of the special block/param work.
    out2 = pedal_tools.set_params(
        "92A",
        "ECO",
        [{"block": "preset_volume", "param": "preset_volume_db", "value": -6, "scenes": [2]}],
        _rtmidi_module=fake,
    )
    assert out2["verified"] is True
    assert [fake.stored[n][342] for n in (1, 2, 3)] == [75, 25, 75]
    view = pedal_tools.read_slot("92A", _rtmidi_module=fake)
    assert view["preset_volume_db"] == {"1": 6, "2": -6, "3": 6}
    # Same values again: no write, no new backup.
    again = pedal_tools.set_params(
        "92A",
        "ECO",
        [{"block": "PRESET", "param": "volume_db", "value": 6, "scenes": [1, 3]}],
        _rtmidi_module=fake,
    )
    assert again["changed"] is False and again["note"] == "values already set"
    for bad in (-13, 13, 3.5, True, "3", None):
        with pytest.raises(ValueError, match="preset_volume_db"):
            pedal_tools.set_params(
                "92A",
                "ECO",
                [{"block": "PRESET", "param": "volume_db", "value": bad}],
                _rtmidi_module=fake,
            )
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_params(
            "92A",
            "ECO",
            [{"block": "PRESET", "param": "mode", "value": 1}],
            _rtmidi_module=fake,
        )
    with pytest.raises(ValueError, match="scenes"):
        pedal_tools.set_params(
            "92A",
            "ECO",
            [{"block": "PRESET", "param": "volume_db", "value": 3, "scenes": [4]}],
            _rtmidi_module=fake,
        )
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_params(
            "92A", "ECO", [{"block": "DLY", "param": "mix", "value": 5}], _rtmidi_module=fake
        )
    with pytest.raises(RuntimeError, match="not 'OTRO'"):
        pedal_tools.set_params(
            "92A", "OTRO", [{"block": "DLY", "param": "f.back", "value": 5}], _rtmidi_module=fake
        )


def test_read_slot_is_readable():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.read_slot("92A", _rtmidi_module=fake)
    dly = out["scenes"][1][1]
    assert dly["block"] == "DLY" and dly["model"] == "Digi Delay"
    assert dly["params"] == {"e.level": 20, "f.back": 30, "d.time": 42}
    assert out["scenes"][1][0]["block"] == "NG"


def test_server_shows_pedal_error_text():
    import asyncio

    from nux_mg50_mcp.driver import MockDriver
    from nux_mg50_mcp.server import create_server

    server = create_server(MockDriver())
    with pytest.raises(Exception, match="unknown block"):
        asyncio.run(server.call_tool("nux_pedal_list_models", {"block": "nope"}))


class MultiSlotPedal(FakeWritablePedal):
    """FakeWritablePedal with one stored preset per slot index."""

    def __init__(self, slots):
        first = next(iter(slots.values()))
        super().__init__(first)
        self.slots = {i: {n: bytearray(d) for n in (1, 2, 3)} for i, d in slots.items()}
        outer = self
        base_out = self.MidiOut

        class MidiOut(base_out):
            def send_message(self, message):
                from nux_mg50_mcp.midi.mg50_protocol import parse_message

                info = parse_message(bytes(message))
                if info and info.get("index") in outer.slots and message[5] == 0x0B:
                    outer.stored = outer.slots[info["index"]]
                return super().send_message(message)

        self.MidiOut = MidiOut


def test_rename_preset():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.rename_preset("92A", "ECO", "ECO NUEVO", _rtmidi_module=fake)
    assert out["verified"] is True and out["name"] == "ECO NUEVO"
    with pytest.raises(ValueError, match="ASCII"):
        pedal_tools.rename_preset("92A", "ECO NUEVO", "AÑO", _rtmidi_module=fake)
    with pytest.raises(ValueError):
        pedal_tools.rename_preset("92A", "ECO NUEVO", "X" * 17, _rtmidi_module=fake)


def test_copy_preset_only_into_empty_slot():
    from nux_mg50_mcp.midi.backup import slot_index

    a, b = slot_index("92A"), slot_index("93B")
    fake = MultiSlotPedal({a: _dly_scene(), b: _empty()})
    out = pedal_tools.copy_preset("92A", "93B", "ECO COPIA", _rtmidi_module=fake)
    assert out["verified"] is True and out["name"] == "ECO COPIA"
    assert fake.slots[a][1] == bytearray(_dly_scene())  # source untouched
    with pytest.raises(RuntimeError, match="not empty"):
        pedal_tools.copy_preset("92A", "93B", _rtmidi_module=fake)


def test_set_model_swaps_block_keeps_state():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.set_model(
        "92A", "ECO", "DLY", "Tape Echo", {"time": 58}, [2], _rtmidi_module=fake
    )
    assert out["verified"] is True
    s2, s1 = fake.stored[2], fake.stored[1]
    assert s2[18] == 1 and s2[19] == 7 and s2[20] == 3 and s2[21] == 58
    assert s1[20] == 1  # scene 1 still Digi Delay
    with pytest.raises(ValueError, match="unknown"):
        pedal_tools.set_model("92A", "ECO", "DLY", "Nope", _rtmidi_module=fake)


def test_backup_all_diff_and_restore_from_full(tmp_path):
    from nux_mg50_mcp.midi.backup import slot_index

    a, b = slot_index("92A"), slot_index("92B")
    fake = MultiSlotPedal({a: _dly_scene(), b: _empty()})
    full = pedal_tools.backup_all("92A", "92B", _rtmidi_module=fake)
    assert full["slots_read"] == 2 and full["used"] == 1
    listed = pedal_tools.list_backups("92A")["backups"]
    assert listed[0]["slot"] == "full"
    pedal_tools.rename_preset("92A", "ECO", "ECO 2", _rtmidi_module=fake)
    full2 = pedal_tools.backup_all("92A", "92B", _rtmidi_module=fake)
    diff = pedal_tools.diff_backups(full["file"], full2["file"])
    assert [c["slot"] for c in diff["changed"]] == ["92A"]
    out = pedal_tools.restore_slot("92A", full["file"], _rtmidi_module=fake)
    assert out["verified"] is True and out["restored_name"] == "ECO"


def test_set_exp_points_at_block_control():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.set_exp("92A", "ECO", "DLY", "f.back", _rtmidi_module=fake)
    assert out["verified"] is True
    assert all(bytes(fake.stored[n][308:311]) == bytes([7, 1, 1]) for n in (1, 2, 3))
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_exp("92A", "ECO", "DLY", "nope", _rtmidi_module=fake)
    with pytest.raises(RuntimeError, match="0 AMP"):
        pedal_tools.set_exp("92A", "ECO", "AMP", "gain", _rtmidi_module=fake)


def test_set_ctrl_tap_scene_and_block():
    fake = FakeWritablePedal(_dly_scene())
    out = pedal_tools.set_ctrl("92A", "ECO", "TAP", _rtmidi_module=fake)
    assert out["verified"] is True
    assert all(fake.stored[n][316] == 16 for n in (1, 2, 3))
    pedal_tools.set_ctrl("92A", "ECO", "dly", "external2", _rtmidi_module=fake)
    assert all(fake.stored[n][315] == 7 for n in (1, 2, 3))
    assert all(fake.stored[n][316] == 16 for n in (1, 2, 3))
    pedal_tools.set_ctrl("92A", "ECO", "scene", _rtmidi_module=fake)
    assert fake.stored[1][316] == 17
    with pytest.raises(RuntimeError, match="0 AMP"):
        pedal_tools.set_ctrl("92A", "ECO", "AMP", _rtmidi_module=fake)
    with pytest.raises(ValueError, match="which"):
        pedal_tools.set_ctrl("92A", "ECO", "TAP", "pedal", _rtmidi_module=fake)
    with pytest.raises(ValueError, match="IR"):
        pedal_tools.set_ctrl("92A", "ECO", "IR", _rtmidi_module=fake)


def test_active_preset_found_from_full_backup():
    fake = FakeWritablePedal(_dly_scene())
    with pytest.raises(RuntimeError, match="no full backup"):
        pedal_tools.active_preset(_rtmidi_module=fake)
    pedal_tools.backup_all("92A", "92B", _rtmidi_module=fake)
    out = pedal_tools.active_preset(_rtmidi_module=fake)
    assert out["slot"] == "92A" and out["name"] == "ECO"


class LivePedal(MultiSlotPedal):
    """MultiSlotPedal whose edit buffer follows the live CCs NUX Audio sends."""

    def __init__(self, slots):
        super().__init__(slots)
        self.scene, self.position, self.preset = 1, 0, None
        outer = self
        base_out = self.MidiOut

        class MidiOut(base_out):
            def send_message(self, message):
                data = bytes(message)
                if data[0] != 0xBF:
                    return super().send_message(message)
                outer.sent.append(data)
                cc, value = data[1], data[2]
                if cc == 93:
                    outer.scene = value + 1
                elif cc == 64:
                    outer.position = value
                elif cc == 65:
                    outer.buffer[outer.scene][outer.position * 18] = value
                elif 68 <= cc <= 82:
                    outer.buffer[outer.scene][outer.position * 18 + 3 + cc - 68] = value
                elif cc == 84:
                    outer.preset = value * 3
                elif cc == 85:
                    index = outer.preset + value
                    outer.buffer = {n: bytearray(d) for n, d in outer.slots[index].items()}

        self.MidiOut = MidiOut


def test_select_preset_reaches_every_slot_and_verifies():
    from nux_mg50_mcp.midi.backup import slot_index

    fake = LivePedal({slot_index("92A"): _dly_scene(), slot_index("99C"): _empty()})
    out = pedal_tools.select_preset("99C", _rtmidi_module=fake)
    assert out["verified"] is True and out["name"] == "USER'S EMPTY"
    assert fake.sent[:2] == [bytes([0xBF, 84, 98]), bytes([0xBF, 85, 2])]
    out = pedal_tools.select_preset("92A", _rtmidi_module=fake)
    assert out["verified"] is True and out["name"] == "ECO"


def test_live_param_block_and_scene_touch_only_the_active_scene():
    from nux_mg50_mcp.midi.backup import slot_index

    fake = LivePedal({slot_index("92A"): _dly_scene()})
    pedal_tools.live_set_scene(2, _rtmidi_module=fake)
    out = pedal_tools.live_set_param("dly", "F.Back", 55, _rtmidi_module=fake)
    assert out["scene"] == 2 and out["before"] == 30 and out["note"] is None
    assert fake.buffer[2][18 + 4] == 55 and fake.buffer[1][18 + 4] == 30
    assert fake.stored[2][18 + 4] == 30  # nothing saved
    out = pedal_tools.live_set_block("DLY", False, _rtmidi_module=fake)
    assert out["scene"] == 2 and fake.buffer[2][18] == 0 and fake.buffer[1][18] == 1
    out = pedal_tools.live_set_block("DLY", False, _rtmidi_module=fake)
    assert out["scene"] is None and "already" in out["note"]
    with pytest.raises(ValueError, match="takes 0"):
        pedal_tools.live_set_param("DLY", "f.back", 101, _rtmidi_module=fake)
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.live_set_param("DLY", "nope", 1, _rtmidi_module=fake)
    with pytest.raises(RuntimeError, match="0 AMP"):
        pedal_tools.live_set_block("AMP", True, _rtmidi_module=fake)
    with pytest.raises(ValueError, match="scene"):
        pedal_tools.live_set_scene(4, _rtmidi_module=fake)


def test_live_refuses_block_that_moves_between_scenes():
    from nux_mg50_mcp.midi.backup import slot_index

    fake = LivePedal({slot_index("92A"): _dly_scene()})
    fake.buffer[3][18:36], fake.buffer[3][36:54] = bytes(18), bytes(fake.buffer[3][18:36])
    with pytest.raises(RuntimeError, match="differs between scenes"):
        pedal_tools.live_set_param("DLY", "f.back", 5, _rtmidi_module=fake)


def _live_copies_scene():
    scene = bytearray(343)

    def put(position, type_id, model, raw):
        at = position * 18
        scene[at : at + 3 + len(raw)] = bytes([1, type_id, model, *raw])

    put(0, 4, 4, [0, 0, 30, 50, 50, 50])  # AMP Twin Rvb
    put(1, 36, 4, [0, 0, 60, 50, 50, 50])  # AMP2 Twin Rvb
    put(9, 41, 1, [1, 50, 50])  # S/R2 at a position live CC64 can reach
    scene[318:322] = b"LIVE"
    return bytes(scene)


def test_live_tools_select_first_and_second_copies_by_label():
    from nux_mg50_mcp.midi.backup import slot_index

    fake = LivePedal({slot_index("92A"): _live_copies_scene()})
    out = pedal_tools.live_set_param("S/R2", "send 2", 45, _rtmidi_module=fake)
    assert out["block"] == "S/R2" and out["model"] == "S/R Ch 2"
    assert out["control"] == "send 2" and out["scene"] == 1 and out["before"] == 50
    assert out["note"] is None
    assert fake.buffer[1][9 * 18 + 4] == 45 and fake.buffer[2][9 * 18 + 4] == 50
    out = pedal_tools.live_set_block("S/R2", False, _rtmidi_module=fake)
    assert out["block"] == "S/R2" and out["scene"] == 1 and fake.buffer[1][9 * 18] == 0
    out = pedal_tools.live_set_param("AMP2", "gain", 55, _rtmidi_module=fake)
    assert out["block"] == "AMP2" and out["before"] == 60 and out["note"] is None
    assert fake.buffer[1][1 * 18 + 5] == 55 and fake.buffer[1][0 * 18 + 5] == 30
    out = pedal_tools.live_set_block("AMP2", False, _rtmidi_module=fake)
    assert out["scene"] == 1 and fake.buffer[1][1 * 18] == 0 and fake.buffer[1][0 * 18] == 1
    out = pedal_tools.live_set_param("amp", "gain", 44, _rtmidi_module=fake)
    assert out["block"] == "AMP" and fake.buffer[1][0 * 18 + 5] == 44
    assert fake.buffer[1][1 * 18 + 5] == 55  # AMP2 untouched by the base label
    with pytest.raises(ValueError, match="unknown block"):
        pedal_tools.live_set_block("AMP3", True, _rtmidi_module=fake)
    missing = LivePedal({slot_index("92A"): _dly_scene()})
    with pytest.raises(RuntimeError, match="0 S/R2"):
        pedal_tools.live_set_param("S/R2", "send 2", 45, _rtmidi_module=missing)


def test_live_refuses_sr2_at_observed_row_b_position():
    from nux_mg50_mcp.midi.backup import slot_index

    fake = LivePedal({slot_index("89C"): _sr_pair_scene()})
    with pytest.raises(RuntimeError, match="position 13"):
        pedal_tools.live_set_param("S/R2", "send 2", 45, _rtmidi_module=fake)
    with pytest.raises(RuntimeError, match="nux_pedal_set_params"):
        pedal_tools.live_set_block("S/R2", True, _rtmidi_module=fake)


def test_active_preset_uses_every_full_backup_range():
    fake = FakeWritablePedal(_dly_scene())
    pedal_tools.backup_all("92A", "92A", _rtmidi_module=fake)
    pedal_tools.backup_all("93A", "93A", _rtmidi_module=fake)  # newest, another range
    out = pedal_tools.active_preset(_rtmidi_module=fake)
    assert out["same_content_in"] == ["92A", "93A"] and out["slot"] == "92A"
    assert len(out["compared_with"]) == 2


def _slots(**named):
    from nux_mg50_mcp.midi.backup import slot_index

    return {slot_index(k): v for k, v in named.items()}


def test_clear_move_and_swap(monkeypatch):
    from nux_mg50_mcp.midi.backup import slot_index

    monkeypatch.setattr(pedal_tools, "_empty_scenes", lambda: {n: _empty() for n in (1, 2, 3)})
    other = _named_scene("OTRO", [(1, 1, 0)])
    fake = MultiSlotPedal(_slots(**{"92A": _dly_scene(), "92B": other, "99C": _empty()}))
    with pytest.raises(RuntimeError, match="not empty"):
        pedal_tools.move_preset("92A", "ECO", "92B", _rtmidi_module=fake)
    out = pedal_tools.move_preset("92A", "ECO", "99C", _rtmidi_module=fake)
    assert out["moved"] is True
    assert bytes(fake.slots[slot_index("92A")][1]) == _empty()
    assert bytes(fake.slots[slot_index("99C")][1]) == _dly_scene()
    out = pedal_tools.swap_presets("99C", "ECO", "92B", "OTRO", _rtmidi_module=fake)
    assert out["swapped"] is True
    assert bytes(fake.slots[slot_index("92B")][1]) == _dly_scene()
    assert bytes(fake.slots[slot_index("99C")][1]) == bytes(other)
    with pytest.raises(RuntimeError, match="not 'X'"):
        pedal_tools.swap_presets("99C", "X", "92B", "ECO", _rtmidi_module=fake)
    out = pedal_tools.clear_slot("92B", "ECO", _rtmidi_module=fake)
    assert out["verified"] is True and bytes(fake.slots[slot_index("92B")][1]) == _empty()
    with pytest.raises(ValueError, match="already empty"):
        pedal_tools.clear_slot("92B", EMPTY_NAME, _rtmidi_module=fake)


def test_backup_compare_and_export(tmp_path):
    fake = MultiSlotPedal(_slots(**{"92A": _dly_scene(), "92B": _empty()}))
    first = pedal_tools.backup_and_compare(_rtmidi_module=fake)
    assert first["compared_with"] is None
    pedal_tools.rename_preset("92A", "ECO", "ECO 2", _rtmidi_module=fake)
    import time

    time.sleep(1.1)  # a new file name second
    second = pedal_tools.backup_and_compare(_rtmidi_module=fake)
    assert second["compared_with"] == first["file"]
    changed = {c["slot"]: c for c in second["changed"]}
    # the fake answers unknown slots with the last slot it served, so only 92A is checked
    assert changed["92A"]["name_a"] == "ECO" and changed["92A"]["name_b"] == "ECO 2"
    out = pedal_tools.export_presets("92A", "92C")
    assert out["presets"] == 1
    from pathlib import Path

    folder = Path(out["folder"])
    md = (folder / "92A_ECO_2.md").read_text()
    assert "DLY Digi Delay (on): e.level 20, f.back 30, d.time 42" in md
    assert json.loads((folder / "presets.json").read_text())[0]["name"] == "ECO 2"


def test_set_global_sends_official_ccs():
    fake = FakeWritablePedal(_empty())
    out = pedal_tools.set_global("output_volume", 40, _rtmidi_module=fake)
    assert out["sent"] == "B0 08 28" and fake.sent[-1] == bytes([0xB0, 8, 40])
    for setting, cc in (("phones_volume", 7), ("xlr_volume", 9)):
        out = pedal_tools.set_global(setting, 100, _rtmidi_module=fake)
        assert out["sent"] == f"B0 {cc:02X} 64" and fake.sent[-1] == bytes([0xB0, cc, 100])
    pedal_tools.set_global("lcd_brightness", 10, _rtmidi_module=fake)
    assert fake.sent[-1] == bytes([0xB0, 6, 30])
    out = pedal_tools.set_global("footswitch_brightness", 2, _rtmidi_module=fake)
    assert out["sent"] == "B0 06 21" and fake.sent[-1] == bytes([0xB0, 6, 33])
    out = pedal_tools.set_global("input_trim", 5, _rtmidi_module=fake)
    assert out["sent"] == "B0 06 05" and fake.sent[-1] == bytes([0xB0, 6, 5])
    pedal_tools.set_global("tuner", _rtmidi_module=fake)
    assert fake.sent[-1] == bytes([0xBF, 6, 37])
    for setting, expected in (
        ("bluetooth", (0xBF, 6, 36)),
        ("comp1_on", (0xBF, 14, 2)),
    ):
        out = pedal_tools.set_global(setting, _rtmidi_module=fake)
        assert fake.sent[-1] == bytes(expected)
        assert out["value"] is None and "not verified" in out["note"]
    # the verified channel-1 globals are no longer accepted as channel-16 CCs
    from nux_mg50_mcp.midi.mg50_protocol import _Pedal

    with _Pedal(_rtmidi_module=fake) as pedal:
        for cc, value in ((7, 40), (8, 40), (9, 40), (6, 40), (6, 41), (6, 42)):
            with pytest.raises(AssertionError):
                pedal.send_cc(cc, value)
    with pytest.raises(ValueError, match="0..5"):
        pedal_tools.set_global("input_trim", 6, _rtmidi_module=fake)
    with pytest.raises(ValueError, match="takes no value"):
        pedal_tools.set_global("bluetooth", 1, _rtmidi_module=fake)
    with pytest.raises(ValueError, match="takes no value"):
        pedal_tools.set_global("comp1_on", 0, _rtmidi_module=fake)
    with pytest.raises(ValueError, match="unknown setting"):
        pedal_tools.set_global("not_a_setting", 1, _rtmidi_module=fake)


def _console_pedal():
    from test_mg50_protocol import FakePedal

    from nux_mg50_mcp.midi.mg50_protocol import HEADER, pack7

    fake = FakePedal(bytes(343))
    fake.record = bytearray(59)
    base = fake.MidiOut

    class ConsoleOut(base):
        def send_message(self, message):
            data = bytes(message)
            fake.sent.append(data)
            if data == HEADER + b"\x14\x00\xf7":
                fake.queue.append(HEADER + b"\x14\x02" + pack7(bytes(fake.record)) + b"\xf7")
            elif data[:2] == b"\xb0\x06" and data[2] in (40, 41, 42):
                fake.record[21 + 2 * (data[2] - 40)] ^= 1

    fake.MidiOut = ConsoleOut
    return fake


def test_set_global_mute_reads_toggles_once_and_rereads():
    fake = _console_pedal()
    out = pedal_tools.set_global("mute_xlr", 1, _rtmidi_module=fake)
    assert out["muted_before"] is False and out["muted"] is True and out["sent"] == "B0 06 2A"
    assert [m for m in fake.sent if m[0] == 0xB0] == [bytes([0xB0, 6, 42])]
    # asking again for the same state sends nothing
    out = pedal_tools.set_global("mute_xlr", 1, _rtmidi_module=fake)
    assert out["sent"] is None and out["muted"] is True
    assert [m for m in fake.sent if m[0] == 0xB0] == [bytes([0xB0, 6, 42])]
    out = pedal_tools.set_global("mute_phones", _rtmidi_module=fake)  # toggle
    assert out["muted"] is True and fake.record[21] == 1 and fake.record[23] == 0
    out = pedal_tools.set_global("mute_phones", 0, _rtmidi_module=fake)
    assert out["muted"] is False and fake.record[21] == 0
    # a pedal that does not change: one toggle, unconfirmed, never resent
    stuck = _console_pedal()
    stuck_out = stuck.MidiOut

    class StuckOut(stuck_out):
        def send_message(self, message):
            if bytes(message)[:2] == b"\xb0\x06":
                stuck.sent.append(bytes(message))
                return
            super().send_message(message)

    stuck.MidiOut = StuckOut
    out = pedal_tools.set_global("mute_output", 1, _rtmidi_module=stuck)
    assert out["muted"] is None and "did not confirm" in out["note"]
    assert stuck.sent.count(bytes([0xB0, 6, 41])) == 1
    fake.record[25] = 7  # unknown state: refuse without sending
    with pytest.raises(RuntimeError, match="nothing sent"):
        pedal_tools.set_global("mute_xlr", _rtmidi_module=fake)
    assert fake.sent.count(bytes([0xB0, 6, 42])) == 1
    with pytest.raises(ValueError, match="1 \\(muted\\)"):
        pedal_tools.set_global("mute_output", 2, _rtmidi_module=fake)


def test_arrange_setlist_keeps_every_preset():
    from nux_mg50_mcp.midi.backup import slot_index

    a = _named_scene("A", [(1, 1, 0)])
    b = _named_scene("B", [(1, 2, 0)])
    c = _named_scene("C", [(1, 4, 0)])
    d = _named_scene("D", [(1, 7, 0)])
    fake = MultiSlotPedal(_slots(**{"85A": a, "85B": b, "90A": c, "90B": d}))
    order = [{"slot": "90B", "name": "D"}, {"slot": "90A", "name": "C"}]
    plan = pedal_tools.arrange_setlist(order, "85A", _rtmidi_module=fake)
    assert plan["dry_run"] is True and plan["writes"] == 4
    assert bytes(fake.slots[slot_index("85A")][1]) == bytes(a)  # nothing written
    out = pedal_tools.arrange_setlist(order, "85A", dry_run=False, _rtmidi_module=fake)
    assert out["arranged"] is True
    got = {k: bytes(fake.slots[slot_index(k)][1]) for k in ("85A", "85B", "90A", "90B")}
    assert got == {"85A": bytes(d), "85B": bytes(c), "90A": bytes(b), "90B": bytes(a)}
    with pytest.raises(RuntimeError, match="not 'X'"):
        pedal_tools.arrange_setlist([{"slot": "85A", "name": "X"}], "90A", _rtmidi_module=fake)
    with pytest.raises(ValueError, match="twice"):
        pedal_tools.arrange_setlist(order + order[:1], "85A", _rtmidi_module=fake)
    with pytest.raises(ValueError, match="past 99C"):
        pedal_tools.arrange_setlist(order, "99C", _rtmidi_module=fake)


def test_sr_ch2_is_readable_and_writable_with_inferred_knobs():
    from nux_mg50_mcp.midi.preset_builder import MODELS, READ_ONLY_MODELS, model_info

    raw = [1, 50, 50] + [0] * 12
    assert READ_ONLY_MODELS == {}
    assert model_info("S/R", "S/R Ch 2") == (1, ("mode", "send 2", "return 2"))
    assert MODELS["S/R"][1] == ("S/R Ch 2", ("mode", "send 2", "return 2"))
    assert pedal_tools._controls("S/R", 0, raw) == ("S/R Ch 1", ("mode", "send 1", "return 1"))
    assert pedal_tools._controls("S/R", 1, raw) == ("S/R Ch 2", ("mode", "send 2", "return 2"))
    assert pedal_tools._controls("S/R", 2, raw) == ("#2", ())
    assert pedal_tools._writable_controls("S/R", 1, raw) == (
        "S/R Ch 2",
        ("mode", "send 2", "return 2"),
    )
    # The first channel keeps its writable mapping.
    assert pedal_tools._writable_controls("S/R", 0, [0, 50, 50] + [0] * 12) == (
        "S/R Ch 1",
        ("mode", "send 1", "return 1"),
    )

    chain = pedal_tools.readable_chain(
        [
            {
                "block": "S/R",
                "type_id": 41,
                "enabled": False,
                "model_index": 1,
                "params_raw": raw,
            }
        ]
    )
    assert chain == [
        {
            "block": "S/R",
            "on": False,
            "model": "S/R Ch 2",
            "params": {"mode": 1, "send 2": 50, "return 2": 50},
        }
    ]
    assert "read_only" not in chain[0] and "note" not in chain[0]


def test_list_models_includes_both_sr_channels_without_read_only_notes():
    table = pedal_tools.list_models("S/R")["S/R"]
    assert table == [
        {"model": "S/R Ch 1", "params": ["mode", "send 1", "return 1"]},
        {"model": "S/R Ch 2", "params": ["mode", "send 2", "return 2"]},
    ]
    assert all("note" not in entry and "read_only" not in entry for entry in table)
    assert pedal_tools.list_models()["S/R"] == table
    assert not any("read-only" in str(entry) for entry in table)


def _sr_pair_scene(name="PAX METOFGOD"):
    """Factory-style 18B/60B chain: S/R Ch 1 at cell 3 and S/R Ch 2 at cell 12."""
    scene = bytearray(343)
    scene[3 * 18 : 3 * 18 + 18] = bytes([0, 9, 0, 0, 50, 50]) + bytes(12)
    scene[13 * 18 : 13 * 18 + 18] = bytes([0, 41, 1, 1, 50, 50]) + bytes(12)
    scene[318 : 318 + len(name)] = name.encode()
    return bytes(scene)


def _copies_scene():
    """A preset with first and second copies of AMP, DLY and IR."""
    chain = [
        (1, 4, 4),  # AMP  (Twin Rvb), position 0
        (1, 36, 4),  # AMP2 (Twin Rvb), position 1
        (1, 7, 1),  # DLY  (Digi Delay), position 2
        (1, 39, 1),  # DLY2 (Digi Delay), position 3
        (1, 5, 0),  # IR   cab 8, position 4
        (1, 37, 0),  # IR2  cab 14, position 5
    ]
    scene = bytearray(_named_scene("COPIA", chain))
    scene[0 * 18 + 3 : 0 * 18 + 9] = bytes([0, 0, 30, 50, 50, 50])
    scene[1 * 18 + 3 : 1 * 18 + 9] = bytes([0, 0, 60, 50, 50, 50])
    scene[2 * 18 + 3 : 2 * 18 + 7] = bytes([20, 30, 42, 6])
    scene[3 * 18 + 3 : 3 * 18 + 7] = bytes([25, 35, 45, 6])
    scene[4 * 18 + 3 : 4 * 18 + 10] = bytes([8, 6, 2, 50, 36, 29, 50])
    scene[5 * 18 + 3 : 5 * 18 + 10] = bytes([14, 6, 2, 50, 36, 29, 50])
    return bytes(scene)


def test_set_params_edits_sr2_with_backup_and_reread():
    fake = FakeWritablePedal(_sr_pair_scene())
    out = pedal_tools.set_params(
        "89C",
        "PAX METOFGOD",
        [{"block": "S/R2", "param": "send 2", "value": 45}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True and out["changed"] is True
    for scene in (1, 2, 3):
        assert fake.stored[scene][13 * 18 : 13 * 18 + 6] == bytes([0, 41, 1, 1, 45, 50])
        assert fake.stored[scene][3 * 18 : 3 * 18 + 6] == bytes([0, 9, 0, 0, 50, 50])
    backup = pedal_tools.backup_dir() / out["backup"]
    assert backup.exists()
    saved = json.loads(backup.read_text(encoding="utf-8"))
    assert bytes.fromhex(saved["scene_bytes"]["1"])[13 * 18 + 4] == 50
    assert saved["name"] == "PAX METOFGOD"
    reread = pedal_tools.read_slot("89C", _rtmidi_module=fake)
    for scene in (1, 2, 3):
        sr2 = next(i for i in reread["scenes"][scene] if i["model"] == "S/R Ch 2")
        assert sr2["params"] == {"mode": 1, "send 2": 45, "return 2": 50}
        assert "read_only" not in sr2 and "note" not in sr2
    # Mode and return 2 also change, and the ranges are raw 0..1 and 0..100.
    out = pedal_tools.set_params(
        "89C",
        "PAX METOFGOD",
        [
            {"block": "s/r2", "param": "mode", "value": 0},
            {"block": "S/R2", "param": "return 2", "value": 70},
        ],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    assert fake.stored[1][13 * 18 : 13 * 18 + 6] == bytes([0, 41, 1, 0, 45, 70])
    with pytest.raises(ValueError, match="0\\.\\.1"):
        pedal_tools.set_params(
            "89C",
            "PAX METOFGOD",
            [{"block": "S/R2", "param": "mode", "value": 2}],
            _rtmidi_module=fake,
        )
    for param in ("send 2", "return 2"):
        with pytest.raises(ValueError, match="0\\.\\.100"):
            pedal_tools.set_params(
                "89C",
                "PAX METOFGOD",
                [{"block": "S/R2", "param": param, "value": 101}],
                _rtmidi_module=fake,
            )


def test_set_params_base_sr_label_selects_first_channel_with_two_sr():
    fake = FakeWritablePedal(_sr_pair_scene())
    out = pedal_tools.set_params(
        "89C",
        "PAX METOFGOD",
        [{"block": "S/R", "param": "send 1", "value": 40}],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    assert fake.stored[1][3 * 18 : 3 * 18 + 6] == bytes([0, 9, 0, 0, 40, 50])
    assert fake.stored[1][13 * 18 : 13 * 18 + 6] == bytes([0, 41, 1, 1, 50, 50])
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_params(
            "89C",
            "PAX METOFGOD",
            [{"block": "S/R", "param": "send 2", "value": 40}],
            _rtmidi_module=fake,
        )
    with pytest.raises(ValueError, match="unknown control"):
        pedal_tools.set_params(
            "89C",
            "PAX METOFGOD",
            [{"block": "S/R2", "param": "send 1", "value": 40}],
            _rtmidi_module=fake,
        )


def test_set_params_and_set_block_edit_other_second_copies():
    fake = FakeWritablePedal(_copies_scene())
    out = pedal_tools.set_params(
        "92A",
        "COPIA",
        [
            {"block": "amp2", "param": "gain", "value": 77},
            {"block": "DLY2", "param": "f.back", "value": 55},
            {"block": "IR2", "param": "level", "value": 40},
        ],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    s = fake.stored[1]
    assert s[1 * 18 + 5] == 77 and s[0 * 18 + 5] == 30  # AMP2 gain; AMP untouched
    assert s[3 * 18 + 4] == 55 and s[2 * 18 + 4] == 30  # DLY2 f.back; DLY untouched
    assert s[5 * 18 + 6] == 40 and s[4 * 18 + 6] == 50  # IR2 level; IR untouched
    out = pedal_tools.set_block("92A", "AMP2", False, "COPIA", _rtmidi_module=fake)
    assert out["verified"] is True and out["block"] == "AMP2"
    assert fake.stored[1][1 * 18] == 0 and fake.stored[1][0 * 18] == 1


def test_set_params_base_labels_select_first_copy_when_second_exists():
    fake = FakeWritablePedal(_copies_scene())
    out = pedal_tools.set_params(
        "92A",
        "COPIA",
        [
            {"block": "AMP", "param": "gain", "value": 11},
            {"block": "DLY", "param": "f.back", "value": 12},
            {"block": "IR", "param": "level", "value": 13},
        ],
        _rtmidi_module=fake,
    )
    assert out["verified"] is True
    s = fake.stored[1]
    assert s[0 * 18 + 5] == 11 and s[1 * 18 + 5] == 60
    assert s[2 * 18 + 4] == 12 and s[3 * 18 + 4] == 35
    assert s[4 * 18 + 6] == 13 and s[5 * 18 + 6] == 50


def test_set_model_targets_second_copy_and_keeps_instance_bit():
    fake = FakeWritablePedal(_copies_scene())
    out = pedal_tools.set_model(
        "92A", "COPIA", "DLY2", "Tape Echo", {"time": 58}, [1], _rtmidi_module=fake
    )
    assert out["verified"] is True
    s = fake.stored[1]
    assert s[3 * 18 : 3 * 18 + 4] == bytes([1, 39, 3, 58])
    assert s[2 * 18 : 2 * 18 + 4] == bytes([1, 7, 1, 20])
    with pytest.raises(ValueError, match="cannot change the model of block 'S/R2'"):
        pedal_tools.set_model(
            "89C", "PAX METOFGOD", "S/R2", "S/R Ch 2", None, [1], _rtmidi_module=fake
        )


def test_second_copy_labels_for_exp_ctrl_and_missing_instances():
    fake = FakeWritablePedal(_copies_scene())
    out = pedal_tools.set_exp("92A", "COPIA", "AMP2", "gain", _rtmidi_module=fake)
    assert out["verified"] is True
    assert all(bytes(fake.stored[n][308:311]) == bytes([36, 4, 2]) for n in (1, 2, 3))
    out = pedal_tools.set_ctrl("92A", "COPIA", "AMP2", _rtmidi_module=fake)
    assert out["verified"] is True
    assert all(fake.stored[n][316] == 36 for n in (1, 2, 3))
    with pytest.raises(ValueError, match="unknown block"):
        pedal_tools.set_params(
            "92A", "COPIA", [{"block": "S/R3", "param": "mode", "value": 1}], fake
        )
    with pytest.raises(ValueError, match="unknown block"):
        pedal_tools.set_params(
            "92A", "COPIA", [{"block": "CAB2", "param": "level", "value": 1}], fake
        )
    # A missing second copy is reported as 0 AMP2, never as editing the first AMP.
    single = FakeWritablePedal(_named_scene("SOLO", [(1, 4, 4), (1, 5, 0)]))
    with pytest.raises(RuntimeError, match="0 AMP2"):
        pedal_tools.set_params(
            "92A", "SOLO", [{"block": "AMP2", "param": "gain", "value": 5}], single
        )
    with pytest.raises(RuntimeError, match="0 IR2"):
        pedal_tools.set_exp("92A", "SOLO", "IR2", "level", _rtmidi_module=single)
