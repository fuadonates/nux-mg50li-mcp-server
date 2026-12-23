import struct

import pytest

from nux_mg50_mcp.midi.backup import PresetBlock
from nux_mg50_mcp.midi.mg50_protocol import (
    HEADER,
    assemble_presets,
    pack7,
    parse_message,
    preset_request,
    scenes_to_block,
    unpack7,
)
from nux_mg50_mcp.midi.nux_sysex import describe_sysex

# Requests NUX Audio sent for preset 89C (index 266), copied from a real capture.
CAPTURED = [
    "f0 00 21 7a 70 0b 00 0a 02 00 00 00 00 00 00 00 00 00 00 00 00 f7",
    "f0 00 21 7a 70 0b 00 0a 02 04 00 00 11 00 00 00 2e 05 00 00 00 f7",
    "f0 00 21 7a 70 0b 00 0a 02 08 00 00 22 00 00 00 2e 05 00 00 00 f7",
]


def test_pack_roundtrip():
    data = bytes(range(256)) + b"\x32" * 14
    assert unpack7(pack7(data))[: len(data)] == data
    assert pack7(b"\x32" * 7) == bytes([50, 100, 72, 17, 35, 70, 12, 25])
    assert all(b < 0x80 for b in pack7(bytes(range(256))))


def test_request_matches_capture():
    built = [preset_request(266, 1, 0), preset_request(266, 2, 136), preset_request(266, 3, 272)]
    assert built == [bytes.fromhex(h) for h in CAPTURED]
    info = parse_message(built[1])
    assert (info["cmd"], info["op"], info["index"], info["scene"], info["offset"]) == (
        "0B",
        "read_request",
        266,
        2,
        136,
    )
    with pytest.raises(ValueError):
        preset_request(297, 1, 0)


def _reply(index, scene, offset, data, op=0x02, cmd=0x0B):
    body = struct.pack("<HBBII", index, scene - 1, 0, offset, 343) + data
    return HEADER + bytes([cmd, op]) + pack7(body) + b"\xf7"


def test_assemble_and_decode_scene():
    scene = bytearray(343)
    scene[54:60] = bytes([1, 4, 1, 0, 52, 25])  # AMP at chain position 4: Deluxe Rvb
    scene[318:323] = b"Test\x00"  # name at block offset 398
    msgs = [("from_device", _reply(3, 1, o, bytes(scene[o : o + 136]))) for o in (0, 136, 272)]
    msgs.append(("to_device", preset_request(3, 1, 0)))
    msgs.append(("to_device", b"\xbf\x45\x26"))  # not SysEx: ignored
    result = assemble_presets(msgs)
    assert result["read"][3][1] == bytes(scene)
    assert result["counts"]["to_device:0B:read_request"] == 1
    block = PresetBlock(3, 0, scenes_to_block(result["read"][3]))
    assert block.name == "Test"
    s1 = block.scenes()[0]
    assert s1["amp_model"] == "Deluxe Rvb" and s1["amp_params"]["gain"] == 52


def test_incomplete_scene_is_skipped():
    msgs = [("from_device", _reply(3, 1, 0, bytes(136)))]
    assert assemble_presets(msgs)["read"] == {}


def test_describe_sysex_knows_mg50():
    info = describe_sysex(bytes.fromhex(CAPTURED[0]))
    assert info["family"] == "MG-50Li" and info["cmd"] == "0B" and info["op"] == "read_request"
    assert info["family_byte"] == "70"
    assert parse_message(b"\xf0\x43\x58\x70\x0b\x00\xf7") is None


def test_copies_are_not_mixed():
    old, new = bytes([1]) * 343, bytes([2]) * 343
    msgs = [("from_device", _reply(5, 1, o, old[o : o + 136])) for o in (0, 136, 272)]
    msgs.append(("from_device", _reply(5, 1, 0, new[:136])))  # re-read cut short
    msgs.append(("from_device", _reply(5, 2, 136, new[136:272])))  # no start: dropped
    result = assemble_presets(msgs)
    assert result["read"][5] == {1: old}


class FakeRtmidi:
    """Answers preset read requests from a stored scene; records what was sent."""

    def __init__(self, scene_data):
        self.sent: list[bytes] = []
        self.scene_data = scene_data
        self.queue: list[bytes] = []
        outer = self

        class MidiIn:
            def get_ports(self):
                return ["NUX MG-50 MIDI IN 0"]

            def ignore_types(self, **_):
                pass

            def open_port(self, _):
                pass

            def close_port(self):
                pass

            def get_message(self):
                return (list(outer.queue.pop(0)), 0.0) if outer.queue else None

        class MidiOut:
            def get_ports(self):
                return ["NUX MG-50 MIDI OUT 1"]

            def open_port(self, _):
                pass

            def close_port(self):
                pass

            def send_message(self, message):
                data = bytes(message)
                outer.sent.append(data)
                info = parse_message(data)
                o = info["offset"]
                chunk = outer.scene_data[o : o + 136]
                outer.queue.append(b"\xf0\x43")  # unrelated noise is skipped
                stray = _reply(info["index"], 3, 272, bytes(71))  # wrong chunk: skipped
                if (info["scene"], o) != (3, 272):
                    outer.queue.append(stray)
                outer.queue.append(_reply(info["index"], info["scene"], o, chunk))

        self.MidiIn, self.MidiOut = MidiIn, MidiOut


def test_name_scan_requests_only_stored_scene_one_tail():
    from nux_mg50_mcp.midi.mg50_protocol import _Pedal

    scene = bytes(318) + b"Test".ljust(25, b"\0")
    fake = FakeRtmidi(scene)
    fake.queue.append(_reply(0, 1, 272, bytes(71)))
    with _Pedal(0.5, fake) as pedal:
        assert pedal.read_preset_tail(296) == scene[272:]
    assert fake.sent == [preset_request(296, 1, 272)]


def test_read_preset_sends_only_read_requests(tmp_path):
    from nux_mg50_mcp.midi.mg50_protocol import compare_with_backup, read_preset

    scene = bytearray(343)
    scene[54:59] = bytes([1, 4, 13, 0, 40])
    scene[318:322] = b"Live"
    fake = FakeRtmidi(bytes(scene))
    result = read_preset(266, timeout=0.5, _rtmidi_module=fake)
    assert result["slot"] == "89C" and result["name"] == "Live"
    assert len(fake.sent) == 9 and all(m[5:7] == b"\x0b\x00" for m in fake.sent)
    assert result["scenes"][0]["amp_model"] == "SLO 100"
    # compare against a synthetic backup holding the same scene in slot 89C
    from test_backup import make_backup

    names = ["x"] * 297
    file = make_backup(tmp_path, names)
    raw = bytearray(file.read_bytes())
    start = 68 + 266 * 1169
    for s in range(3):
        raw[start + 80 + 343 * s : start + 80 + 343 * (s + 1)] = scene
    file.write_bytes(bytes(raw))
    comparison = compare_with_backup(result, file)
    assert comparison["identical"]


class FakePedal(FakeRtmidi):
    """Stored preset + edit buffer; CC 69 after CC 64=3 sets GAIN (scene 1 byte 58)."""

    GAIN = 58

    def __init__(self, scene_data, buffer_differs=False):
        super().__init__(scene_data)
        self.stored = {n: bytearray(scene_data) for n in (1, 2, 3)}
        self.buffer = {n: bytearray(scene_data) for n in (1, 2, 3)}
        if buffer_differs:
            self.buffer[2][0] ^= 1
        outer = self
        base_out = self.MidiOut

        class MidiOut(base_out):
            def send_message(self, message):
                data = bytes(message)
                outer.sent.append(data)
                if data[0] == 0xB0:  # channel-1 panel CCs: nothing to answer
                    return
                if data[0] == 0xBF:
                    if data[1] == 69:
                        outer.buffer[1][outer.GAIN] = data[2]
                    return
                if data[0] == 0xC0:  # program change: nothing to answer
                    return
                info = parse_message(data)
                source = outer.buffer if data[5] == 0x0C else outer.stored
                o, n = info["offset"], info["scene"]
                chunk = bytes(source[n][o : o + 136])
                outer.queue.append(_reply(info["index"], n, o, chunk, cmd=data[5]))

        self.MidiOut = MidiOut


def test_live_cc_test_changes_buffer_restores_and_never_writes():
    from nux_mg50_mcp.midi.mg50_protocol import live_cc_test

    scene = bytearray(343)
    scene[FakePedal.GAIN] = 52
    fake = FakePedal(bytes(scene))
    result = live_cc_test(266, 40, timeout=0.5, settle=0, _rtmidi_module=fake)
    assert result["edit_buffer_changes"] == [
        {"scene": 1, "block_offset": 80 + 58, "before": 52, "after": 40}
    ]
    assert result["restored"] is True and result["stored_unchanged"] is True
    assert fake.buffer[1][FakePedal.GAIN] == 52
    sysex = [m for m in fake.sent if m[0] == 0xF0]
    assert all(m[6] == 0x00 for m in sysex)  # only read requests
    assert [m for m in fake.sent if m[0] == 0xBF] == [
        b"\xbf\x40\x03",
        b"\xbf\x45\x28",
        b"\xbf\x40\x03",
        b"\xbf\x45\x34",
    ]


def test_live_cc_test_refuses_when_pedal_not_on_slot():
    from nux_mg50_mcp.midi.mg50_protocol import live_cc_test

    fake = FakePedal(bytes(343), buffer_differs=True)
    with pytest.raises(RuntimeError, match="not on this slot"):
        live_cc_test(266, 40, timeout=0.5, settle=0, _rtmidi_module=fake)
    assert not [m for m in fake.sent if m[0] == 0xBF]


def test_ctrl_only_sends_complete_captured_pairs():
    from nux_mg50_mcp.midi.mg50_protocol import _Pedal

    fake = FakePedal(bytes(343))
    with _Pedal(0.5, fake) as pedal:
        for cc, value in [(97, 8), (98, 16), (98, 17)]:
            with pytest.raises(AssertionError):
                pedal.send_cc(cc, value)
        with pytest.raises(AssertionError):
            pedal._send(bytes.fromhex("bf 61 08 bf 62 07"))
        with pytest.raises(ValueError):
            pedal.assign_footswitch("NONE")
        pedal.assign_footswitch("SCENE")
        pedal.assign_footswitch("TAP")
    assert fake.sent == [bytes.fromhex(s) for s in ("bf6108", "bf6211", "bf6108", "bf6210")]


def test_pedal_refuses_writes():
    from nux_mg50_mcp.midi.mg50_protocol import _Pedal

    fake = FakePedal(bytes(343))
    with _Pedal(0.5, fake) as pedal:
        write = bytearray(preset_request(266, 1, 0))
        write[6] = 0x01
        with pytest.raises(AssertionError):
            pedal._send(bytes(write))
        with pytest.raises(AssertionError):
            pedal.send_cc(97, 6)  # live CTRL assignment: not allowed
        with pytest.raises(AssertionError):
            pedal.send_cc(64, 11)  # no chain position 11
        with pytest.raises(AssertionError):
            pedal.send_cc(84, 99)  # no preset 100
        with pytest.raises(AssertionError):
            pedal._send(bytes([0xC0, 5]))  # program change is no longer sent
    assert fake.sent == []


# Last chunk NUX Audio wrote when saving 89C (scene 3, offset 272), from the capture.
CAPTURED_WRITE = (
    "f000217a700b010a02080000220000002e0500000000000000000000000000000000000000000000000040"
    "070000000000000000000000000000000000400700003c0000604307111e1c6a5229183c2006312b164c1b"
    "0000000000000000000000000000400cf7"
)


def test_preset_write_matches_capture():
    from nux_mg50_mcp.midi.mg50_protocol import preset_write

    captured = bytes.fromhex(CAPTURED_WRITE)
    info = parse_message(captured)
    assert (info["op"], info["index"], info["scene"], info["offset"]) == ("write", 266, 3, 272)
    assert preset_write(266, 3, 272, info["data"]) == captured
    with pytest.raises(ValueError):
        preset_write(266, 3, 272, info["data"] + b"\x00")


class FakeWritablePedal(FakePedal):
    """FakePedal that also stores writes (op 01) and acks them (op 03)."""

    def __init__(self, scene_data, fail_first_write=False):
        super().__init__(scene_data)
        self.fail_first_write = fail_first_write
        outer = self
        base_out = self.MidiOut

        class MidiOut(base_out):
            def send_message(self, message):
                data = bytes(message)
                if data[:7] != HEADER + b"\x0b\x01":
                    return super().send_message(message)
                outer.sent.append(data)
                info = parse_message(data)
                n, o = info["scene"], info["offset"]
                if outer.fail_first_write:  # never acked: simulates a stuck pedal
                    outer.fail_first_write = False
                    return
                outer.stored[n][o : o + len(info["data"])] = info["data"]
                outer.queue.append(_reply(info["index"], n, o, b"", op=0x03))

        self.MidiOut = MidiOut


def _amp_scene(gain):
    scene = bytearray(343)
    scene[54:60] = bytes([1, 4, 1, 0, gain, 25])  # AMP at chain position 4: Deluxe Rvb
    return scene


def test_slot_write_test_writes_verifies_and_restores(tmp_path):
    import json

    from nux_mg50_mcp.midi.mg50_protocol import slot_write_test

    fake = FakeWritablePedal(bytes(_amp_scene(52)))
    backup = tmp_path / "89C.json"
    result = slot_write_test(266, 40, backup, timeout=0.5, _rtmidi_module=fake)
    assert result["gain_block_offset"] == 138 and result["gain_before"] == 52
    assert result["write_verified"] is True and result["restored"] is True
    assert result["changes_after_write"] == [
        {"scene": 1, "block_offset": 138, "before": 52, "after": 40}
    ]
    assert fake.stored[1][58] == 52
    writes = [m for m in fake.sent if m[:7] == HEADER + b"\x0b\x01"]
    assert len(writes) == 18 and {parse_message(m)["index"] for m in writes} == {266}
    saved = json.loads(backup.read_text())
    assert bytes.fromhex(saved["scene_bytes"]["1"])[58] == 52
    with pytest.raises(FileExistsError):
        slot_write_test(266, 40, backup, timeout=0.5, _rtmidi_module=fake)


def test_slot_write_test_reports_backup_when_pedal_stops_answering(tmp_path):
    from nux_mg50_mcp.midi.mg50_protocol import slot_write_test

    fake = FakeWritablePedal(bytes(_amp_scene(52)), fail_first_write=True)
    backup = tmp_path / "89C.json"
    with pytest.raises(RuntimeError, match="89C.json"):
        slot_write_test(266, 40, backup, timeout=0.2, _rtmidi_module=fake)
    assert backup.exists()


def test_writes_refused_for_other_slots():
    from nux_mg50_mcp.midi.mg50_protocol import _Pedal, preset_write

    fake = FakeWritablePedal(bytes(343))
    with _Pedal(0.5, fake) as pedal:
        message = preset_write(10, 1, 0, bytes(136))
        with pytest.raises(AssertionError):
            pedal._send(message)
        pedal.allow_writes_to = 266
        with pytest.raises(AssertionError):
            pedal._send(message)
    assert fake.sent == []


def test_restore_slot_from_json(tmp_path):
    from nux_mg50_mcp.midi.mg50_protocol import restore_slot_from_json, slot_write_test

    fake = FakeWritablePedal(bytes(_amp_scene(52)))
    backup = tmp_path / "89C.json"
    slot_write_test(266, 40, backup, timeout=0.5, _rtmidi_module=fake)
    fake.stored[1][58] = 7  # pretend the slot got damaged
    result = restore_slot_from_json(266, backup, timeout=0.5, _rtmidi_module=fake)
    assert result["verified"] is True and fake.stored[1][58] == 52
    with pytest.raises(ValueError, match="not 01A"):
        restore_slot_from_json(0, backup, timeout=0.5, _rtmidi_module=fake)
