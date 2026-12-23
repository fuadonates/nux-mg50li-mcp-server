import struct

import pytest

from nux_mg50_mcp.errors import ProtocolNotVerified
from nux_mg50_mcp.midi.capture import analyze_capture
from nux_mg50_mcp.midi.driver import MidiDriver
from nux_mg50_mcp.midi.nux_sysex import describe_sysex, unpack_7bit_slots
from nux_mg50_mcp.midi.preset_file import inspect_file
from nux_mg50_mcp.midi.usb_midi import MidiParser, usb_packets_to_midi
from nux_mg50_mcp.models import ApplyPlan


def to_usb_midi(midi: bytes) -> bytes:
    """Encode a SysEx message as USB-MIDI packets (cable 0)."""
    out = bytearray()
    i = 0
    while i < len(midi):
        chunk = midi[i : i + 3]
        i += 3
        if chunk[-1] == 0xF7 or i >= len(midi):
            cin = {1: 0x5, 2: 0x6, 3: 0x7}[len(chunk)]
        else:
            cin = 0x4
        out += bytes([cin]) + chunk + b"\0" * (3 - len(chunk))
    return bytes(out)


def usbpcap_packet(endpoint: int, info: int, data: bytes, device: int = 5) -> bytes:
    header = struct.pack("<HQIHBHHBBI", 27, 1, 0, 0x09, info, 1, device, endpoint, 3, len(data))
    return header + data


def pcapng(packets: list[bytes]) -> bytes:
    def block(kind: int, body: bytes) -> bytes:
        body += b"\0" * (-len(body) % 4)
        length = len(body) + 12
        return struct.pack("<II", kind, length) + body + struct.pack("<I", length)

    out = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    out += block(1, struct.pack("<HHI", 249, 0, 65535))
    for n, packet in enumerate(packets):
        ts = 1_000_000 * n
        out += block(
            6,
            struct.pack("<IIIII", 0, ts >> 32, ts & 0xFFFFFFFF, len(packet), len(packet)) + packet,
        )
    return out


REQUEST = bytes.fromhex("F0 43 58 70 0C 00 05 00 00 00 00 00 00 00 F7")
REPLY = bytes.fromhex("F0 43 58 70 0C 02 05 00 11 22 33 F7")


def test_usb_packets_roundtrip_to_sysex():
    midi = usb_packets_to_midi(to_usb_midi(REQUEST))
    assert MidiParser().feed(midi) == [REQUEST]


def test_parser_handles_running_status_and_split_sysex():
    parser = MidiParser()
    assert parser.feed(bytes([0xB0, 1, 2, 3, 4])) == [bytes([0xB0, 1, 2]), bytes([0xB0, 3, 4])]
    assert parser.feed(REPLY[:5]) == []
    assert parser.feed(REPLY[5:]) == [REPLY]


def test_describe_sysex_labels_mg30_family():
    info = describe_sysex(REQUEST)
    assert info["nux"] and info["cmd"] == "0C" and info["op"] == "read_request"
    assert info["mg30_label"] == "edit_buffer"


def test_unpack_7bit_slots():
    # 7-bit stream 0b0000001 0b0000010 0b0000000 -> slot0 starts at bit 6
    assert unpack_7bit_slots(bytes([0x01, 0x02, 0x00]), 1) == [int("1" + "000001", 2)]
    assert len(unpack_7bit_slots(bytes(30))) > 0


def test_analyze_capture(tmp_path):
    capture = tmp_path / "nux.pcapng"
    capture.write_bytes(
        pcapng(
            [
                usbpcap_packet(0x02, 0, to_usb_midi(REQUEST)),  # OUT request
                usbpcap_packet(0x02, 1, b""),  # OUT completion (no data)
                usbpcap_packet(0x81, 1, to_usb_midi(REPLY)),  # IN completion
                usbpcap_packet(0x81, 1, bytes([0x0B, 0xB0, 7, 100])),  # CC from device
            ]
        )
    )
    result = analyze_capture(capture)
    assert result["selected"] == {"bus": 1, "device": 5}
    assert result["counts"] == {"sysex": 2, "control_change": 1}
    dirs = [entry["dir"] for entry in result["timeline"]]
    assert dirs == ["to_device", "from_device", "from_device"]
    assert result["sysex_commands"][0]["cmd"] == "0C"


def test_inspect_binary_file(tmp_path):
    file = tmp_path / "all.mg50AllPreset"
    file.write_bytes(b"\x01\x02" + b"MURO FUZZ\x00" + REPLY * 3)
    info = inspect_file(file)
    assert info["container"] == "binary"
    assert info["nux_sysex_headers"] == 3
    assert "MURO FUZZ" in info["strings"]


def test_midi_driver_refuses_real_writes():
    driver = MidiDriver()
    plan = ApplyPlan(operations=[], warnings=[])
    assert driver.apply(plan, dry_run=True)["dry_run"] is True
    with pytest.raises(ProtocolNotVerified):
        driver.apply(plan)
