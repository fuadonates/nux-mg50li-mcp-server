import asyncio
import json
import struct

import pytest

from nux_mg50_mcp.cli import parser
from nux_mg50_mcp.midi import pedal_tools, ports, user_amp
from nux_mg50_mcp.midi.mg50_protocol import HEADER, pack7


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)


# Frames copied from respaldo/mapeo/usb_capture_01.pcap and usb_capture_04_ir.pcap
# (identical in both): cmd 58 requests for slots 0 and 29, and their replies.
CAPTURED_REQ_SLOT0 = bytes.fromhex(
    "f0 00 21 7a 70 58 00 00 00 10 00 00 00 00 00 00 00 00 00 00 00 f7 "
)

CAPTURED_REQ_SLOT29 = bytes.fromhex(
    "f0 00 21 7a 70 58 00 00 3a 10 00 00 00 00 00 00 00 00 00 00 00 f7 "
)

CAPTURED_RESP_SLOT0 = bytes.fromhex(
    "f0 00 21 7a 70 58 02 00 00 10 00 00 00 00 00 00 "
    "00 02 00 00 20 55 29 45 24 01 09 54 09 14 10 30 "
    "62 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 00 00 08 08 00 00 00 00 00 "
    "00 00 00 00 00 05 14 3c 20 11 03 00 00 00 00 00 "
    "00 00 00 78 07 00 00 00 7f 00 00 00 70 0f 00 00 "
    "00 7e 01 00 00 60 1f 00 00 00 7c 03 00 00 40 3f "
    "00 00 00 78 07 00 00 00 7f 00 00 00 70 0f 00 00 "
    "00 7e 01 00 00 60 1f 32 64 48 11 23 46 0c 19 32 "
    "64 48 11 23 06 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 f7 "
)

CAPTURED_RESP_SLOT29 = bytes.fromhex(
    "f0 00 21 7a 70 58 02 00 3a 10 00 00 00 00 00 00 "
    "00 02 00 00 20 55 29 45 24 01 09 54 09 14 10 33 "
    "60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 00 00 08 08 00 00 00 00 00 "
    "00 00 00 00 00 05 14 3c 20 11 03 00 00 00 00 00 "
    "00 00 00 78 07 00 00 00 7f 00 00 00 70 0f 00 00 "
    "00 7e 01 00 00 60 1f 00 00 00 7c 03 00 00 40 3f "
    "00 00 00 78 07 00 00 00 7f 00 00 00 70 0f 00 00 "
    "00 7e 01 00 00 60 1f 32 64 48 11 23 46 0c 19 32 "
    "64 48 11 23 06 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 f7 "
)


def test_name_request_matches_capture():
    assert user_amp.name_request(0) == CAPTURED_REQ_SLOT0
    assert user_amp.name_request(29) == CAPTURED_REQ_SLOT29
    for bad in (-1, 30, "0"):
        with pytest.raises(ValueError):
            user_amp.name_request(bad)


def test_captured_replies_decode_name_and_ignore_parameter_bytes():
    parsed = user_amp.parse_amp_message(CAPTURED_RESP_SLOT0)
    assert (parsed["op"], parsed["slot"], parsed["part"], parsed["offset"], parsed["total"]) == (
        0x02,
        0,
        4,
        0,
        128,
    )
    assert len(parsed["data"]) == 128
    assert user_amp.decode_name_record(parsed["data"]) == {"name": "USER AMP 01"}
    last = user_amp.parse_amp_message(CAPTURED_RESP_SLOT29)
    assert (last["slot"], len(last["data"])) == (29, 128)
    assert user_amp.decode_name_record(last["data"]) == {"name": "USER AMP 30"}
    # The last 96 bytes are never interpreted: decoding only looks at the first 32.
    tail = bytes(parsed["data"][32:])
    assert len(tail) == 96
    assert user_amp.decode_name_record(parsed["data"][:32] + bytes(96)) == {"name": "USER AMP 01"}
    assert user_amp.parse_amp_message(b"\xf0\x00\x21\x7a\x70\x0b\x02\x00\xf7") is None


def test_decode_name_record_handles_zero_padding_and_spaces():
    assert user_amp.decode_name_record(b"MI AMP  1".ljust(128, b"\x00")) == {"name": "MI AMP  1"}
    assert user_amp.decode_name_record(b"TAIL   " + bytes(122)) == {"name": "TAIL"}
    full = b"A" * 32
    assert user_amp.decode_name_record(full + bytes(96)) == {"name": "A" * 32}
    assert user_amp.decode_name_record(bytes(128)) == {"name": ""}
    with pytest.raises(ValueError, match="short"):
        user_amp.decode_name_record(bytes(127))


class FakeUserAmpRtmidi:
    """Fake RtMidi module answering cmd 58 name reads with a 128-byte record."""

    def __init__(self, names=None, golden=None):
        self.names = dict(names or {})
        self.golden = dict(golden if golden is not None else {0: CAPTURED_RESP_SLOT0})
        self.sent: list[bytes] = []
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
                outer.receive(bytes(message))

        self.MidiIn, self.MidiOut = MidiIn, MidiOut

    def receive(self, data):
        self.sent.append(data)
        info = user_amp.parse_amp_message(data)
        if not info or info["op"] != 0x00:
            return
        slot = info["slot"]
        if slot in self.golden:
            self.queue.append(self.golden[slot])
            return
        name = self.names.get(slot, f"USER AMP {slot + 1:02d}")
        record = name.encode("ascii").ljust(32, b"\x00") + bytes(96)
        header = struct.pack("<BBHII", 0, slot, 4, 0, 128)
        self.queue.append(b"\xf0\x43\xf7")  # unrelated sysex is skipped
        self.queue.append(HEADER + b"\x58\x02" + pack7(header + record) + b"\xf7")


def test_list_user_amps_reads_all_30_slots():
    fake = FakeUserAmpRtmidi(golden={0: CAPTURED_RESP_SLOT0, 29: CAPTURED_RESP_SLOT29})
    out = pedal_tools.list_user_amps(_rtmidi_module=fake)
    assert [s["slot"] for s in out["amps"]] == list(range(1, 31))
    assert [s["name"] for s in out["amps"]] == [f"USER AMP {n:02d}" for n in range(1, 31)]
    assert fake.sent == [user_amp.name_request(slot) for slot in range(30)]
    assert "not interpreted" in out["note"]


def test_list_user_amps_keeps_spaces_and_padding_names():
    fake = FakeUserAmpRtmidi(
        names={0: "MI AMP  1", 14: "TWO WORDS", 29: "Z"},
        golden={},
    )
    out = pedal_tools.list_user_amps(_rtmidi_module=fake)
    by_slot = {s["slot"]: s["name"] for s in out["amps"]}
    assert by_slot[1] == "MI AMP  1"
    assert by_slot[15] == "TWO WORDS"
    assert by_slot[30] == "Z"
    assert by_slot[2] == "USER AMP 02"


def test_user_amp_pedal_refuses_anything_but_name_reads():
    fake = FakeUserAmpRtmidi(golden={})
    write_header = HEADER + b"\x58\x01" + pack7(struct.pack("<BBHII", 0, 0, 4, 0, 128))
    bad_messages = [
        write_header + b"\xf7",
        HEADER + b"\x58\x00" + pack7(struct.pack("<BBHII", 0, 0, 3, 0, 0)) + b"\xf7",
        HEADER + b"\x58\x02" + pack7(struct.pack("<BBHII", 0, 0, 4, 0, 128)) + b"\xf7",
        user_amp.name_request(0)[:-1] + b"\x00\xf7",
        bytes.fromhex("f0 00 21 7a 70 57 00 00 00 f7"),
        bytes.fromhex("f0 00 21 7a 70 75 01 00 00 5b 64 0a f7"),
        bytes.fromhex("f0 00 21 7a 70 0b 01 00 f7"),
        bytes([0xBF, 6, 20]),
    ]
    with user_amp.UserAmpPedal(_rtmidi_module=fake) as pedal:
        with pytest.raises(AssertionError):
            pedal._send(
                HEADER + b"\x58\x00" + pack7(struct.pack("<BBHII", 0, 30, 4, 0, 0)) + b"\xf7"
            )
        for message in bad_messages:
            with pytest.raises(AssertionError):
                pedal._send(message)
        assert fake.sent == []
        assert pedal.read_name(3) == {"name": "USER AMP 04"}
    assert fake.sent == [user_amp.name_request(3)]
    assert all(m[6] == 0x00 and m[5] == 0x58 for m in fake.sent)


def test_cli_exposes_list_user_amps():
    assert parser().parse_args(["list-user-amps"]).command == "list-user-amps"


def test_cli_list_user_amps_dispatches(monkeypatch, capsys):
    from nux_mg50_mcp import cli

    called = []

    def fake(_rtmidi_module=None):
        called.append(True)
        return {"amps": [{"slot": 1, "name": "USER AMP 01"}]}

    monkeypatch.setattr(pedal_tools, "list_user_amps", fake)
    assert cli.main(["list-user-amps"]) == 0
    assert called == [True]
    assert json.loads(capsys.readouterr().out) == {"amps": [{"slot": 1, "name": "USER AMP 01"}]}


def test_server_tool_lists_user_amps(monkeypatch):
    from nux_mg50_mcp.driver import MockDriver
    from nux_mg50_mcp.server import create_server

    monkeypatch.setattr(
        pedal_tools,
        "list_user_amps",
        lambda _rtmidi_module=None: {"amps": [{"slot": 1, "name": "USER AMP 01"}]},
    )
    result = asyncio.run(create_server(MockDriver()).call_tool("nux_pedal_list_user_amps", {}))
    assert not result.is_error
    assert result.structured_content["amps"] == [{"slot": 1, "name": "USER AMP 01"}]


def test_user_amp_request_and_parser_reject_edge_cases():
    for bad in (True, False, 1.5, None, -30):
        with pytest.raises(ValueError):
            user_amp.name_request(bad)
    assert user_amp.parse_amp_message(b"") is None
    assert user_amp.parse_amp_message(HEADER + b"\x58\x02") is None
    assert user_amp.parse_amp_message(HEADER + b"\x57\x02" + b"\x00" * 20 + b"\xf7") is None
    short = user_amp.parse_amp_message(HEADER + b"\x58\x02" + pack7(b"\x00\x01") + b"\xf7")
    assert short["op"] == 0x02 and len(short["payload"]) < 12 and "slot" not in short


def test_user_amp_read_times_out_without_raising_anything_else():
    fake = FakeUserAmpRtmidi(golden={})
    fake.receive = lambda data: fake.sent.append(data)
    with (
        user_amp.UserAmpPedal(timeout=0.02, _rtmidi_module=fake) as pedal,
        pytest.raises(TimeoutError, match="no answer to name read of user amp 04"),
    ):
        pedal.read_name(3)
    assert fake.sent == [user_amp.name_request(3)]


def test_user_amp_short_reply_is_reported_not_decoded():
    short_header = struct.pack("<BBHII", 0, 3, 4, 0, 64)
    short_reply = HEADER + b"\x58\x02" + pack7(short_header + b"x" * 64) + b"\xf7"
    fake = FakeUserAmpRtmidi(golden={3: short_reply})
    with (
        user_amp.UserAmpPedal(_rtmidi_module=fake) as pedal,
        pytest.raises(RuntimeError, match="short reply to user amp 04 name read"),
    ):
        pedal.read_name(3)


def test_user_amp_read_drains_stale_messages_before_asking():
    fake = FakeUserAmpRtmidi(golden={})
    fake.queue.extend([b"stale-one", b"stale-two"])
    with user_amp.UserAmpPedal(_rtmidi_module=fake) as pedal:
        assert pedal.read_name(3) == {"name": "USER AMP 04"}
    assert fake.queue == []
