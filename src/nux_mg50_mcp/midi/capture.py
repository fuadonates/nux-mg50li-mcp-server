"""Read USBPcap captures (pcapng or classic pcap) and extract USB-MIDI traffic.

Workflow on Windows: install Wireshark with USBPcap, record the root hub the
MG-50Li is on while NUX Audio performs a few known actions, save as .pcapng, then
call `analyze_capture`. Reading a capture never touches the device.
"""

from __future__ import annotations

import struct
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .nux_sysex import describe_sysex
from .usb_midi import MidiMessage, MidiParser, usb_packets_to_midi

LINKTYPE_USBPCAP = 249
USBPCAP_BULK = 3
USBPCAP_INTERRUPT = 1


@dataclass
class UsbTransfer:
    timestamp: float
    bus: int
    device: int
    endpoint: int
    transfer: int
    data: bytes

    @property
    def direction(self) -> str:
        return "from_device" if self.endpoint & 0x80 else "to_device"


def _pcap_records(raw: bytes) -> Iterator[tuple[int, float, bytes]]:
    magic = raw[:4]
    if magic == b"\x0a\x0d\x0d\x0a":
        yield from _pcapng_records(raw)
        return
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian, nano = "<", magic == b"\x4d\x3c\xb2\xa1"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian, nano = ">", magic == b"\xa1\xb2\x3c\x4d"
    else:
        raise ValueError("not a pcap/pcapng file")
    linktype = struct.unpack_from(endian + "I", raw, 20)[0]
    offset = 24
    while offset + 16 <= len(raw):
        sec, frac, incl, _orig = struct.unpack_from(endian + "IIII", raw, offset)
        offset += 16
        yield linktype, sec + frac / (1e9 if nano else 1e6), raw[offset : offset + incl]
        offset += incl


def _pcapng_records(raw: bytes) -> Iterator[tuple[int, float, bytes]]:
    endian = "<"
    interfaces: list[tuple[int, float]] = []
    offset = 0
    while offset + 12 <= len(raw):
        if raw[offset : offset + 4] == b"\x0a\x0d\x0d\x0a":
            bom = raw[offset + 8 : offset + 12]
            endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">"
            interfaces = []
        block_type, block_len = struct.unpack_from(endian + "II", raw, offset)
        if block_len < 12:
            break
        body = raw[offset + 8 : offset + block_len - 4]
        if block_type == 1:  # Interface Description Block
            linktype = struct.unpack_from(endian + "H", body, 0)[0]
            resolution = 1e-6
            opt = 8
            while opt + 4 <= len(body):
                code, length = struct.unpack_from(endian + "HH", body, opt)
                if code == 0:
                    break
                if code == 9 and length >= 1:  # if_tsresol
                    value = body[opt + 4]
                    resolution = 2 ** -(value & 0x7F) if value & 0x80 else 10**-value
                opt += 4 + ((length + 3) // 4) * 4
            interfaces.append((linktype, resolution))
        elif block_type == 6 and interfaces:  # Enhanced Packet Block
            iface, ts_hi, ts_lo, captured, _orig = struct.unpack_from(endian + "IIIII", body, 0)
            linktype, resolution = interfaces[iface] if iface < len(interfaces) else (0, 1e-6)
            yield linktype, ((ts_hi << 32) | ts_lo) * resolution, body[20 : 20 + captured]
        offset += block_len


def read_usb_transfers(path: str | Path) -> list[UsbTransfer]:
    raw = Path(path).read_bytes()
    transfers: list[UsbTransfer] = []
    for linktype, timestamp, packet in _pcap_records(raw):
        if linktype != LINKTYPE_USBPCAP or len(packet) < 27:
            continue
        header_len = struct.unpack_from("<H", packet, 0)[0]
        info = packet[16]
        bus, device = struct.unpack_from("<HH", packet, 17)
        endpoint, transfer = packet[21], packet[22]
        data_len = struct.unpack_from("<I", packet, 23)[0]
        data = packet[header_len : header_len + data_len]
        if transfer not in (USBPCAP_BULK, USBPCAP_INTERRUPT) or not data:
            continue
        # info bit0 = PDO->FDO (completion). OUT data is in the request, IN data in completion.
        is_in = bool(endpoint & 0x80)
        if is_in != bool(info & 0x01):
            continue
        transfers.append(UsbTransfer(timestamp, bus, device, endpoint, transfer, data))
    return transfers


def _looks_like_usb_midi(payload: bytes) -> bool:
    if len(payload) % 4:
        return False
    return all(
        (payload[i] & 0x0F) in range(0x2, 0x10) or payload[i : i + 4] == b"\0\0\0\0"
        for i in range(0, len(payload), 4)
    )


def extract_midi(path: str | Path, device: int | None = None) -> dict[str, Any]:
    transfers = read_usb_transfers(path)
    candidates: dict[tuple[int, int], int] = Counter()
    for t in transfers:
        if _looks_like_usb_midi(t.data):
            candidates[(t.bus, t.device)] += 1
    if not candidates:
        return {"devices": [], "messages": [], "note": "No USB-MIDI bulk traffic found."}
    if device is None:
        key = max(candidates, key=candidates.get)
    else:
        key = next((k for k in candidates if k[1] == device), None)
        if key is None:
            raise ValueError(
                f"device {device} has no USB-MIDI traffic; candidates: {dict(candidates)}"
            )
    parsers = defaultdict(MidiParser)
    messages: list[MidiMessage] = []
    start = None
    for t in transfers:
        if (t.bus, t.device) != key or not _looks_like_usb_midi(t.data):
            continue
        start = t.timestamp if start is None else start
        for data in parsers[t.direction].feed(usb_packets_to_midi(t.data)):
            messages.append(MidiMessage(data, t.timestamp - start, t.direction))
    return {
        "devices": [
            {"bus": b, "device": d, "midi_transfers": n} for (b, d), n in candidates.items()
        ],
        "selected": {"bus": key[0], "device": key[1]},
        "messages": messages,
    }


def analyze_capture(
    path: str | Path, device: int | None = None, limit: int = 200
) -> dict[str, Any]:
    """Summarize a capture: message kinds, SysEx command table and a timeline."""
    result = extract_midi(path, device)
    messages: list[MidiMessage] = result.pop("messages")
    sysex_table: Counter[tuple[str, str, str, str, int]] = Counter()
    timeline = []
    for message in messages:
        entry: dict[str, Any] = {
            "t": round(message.timestamp, 3),
            "dir": message.direction,
            "kind": message.kind,
        }
        if message.kind == "sysex":
            info = describe_sysex(message.data)
            entry["sysex"] = info
            entry["hex"] = message.hex()[:96] + ("…" if len(message.data) > 32 else "")
            sysex_table[
                (
                    message.direction,
                    info.get("family_byte", "-"),
                    info.get("cmd", "-"),
                    str(info.get("op", "-")),
                    info["length"],
                )
            ] += 1
        else:
            entry["hex"] = message.hex()
        timeline.append(entry)
    result["counts"] = dict(Counter(m.kind for m in messages))
    result["sysex_commands"] = [
        {"dir": d, "family": f, "cmd": c, "op": o, "length": n, "count": count}
        for (d, f, c, o, n), count in sorted(sysex_table.items())
    ]
    result["total_messages"] = len(timeline)
    result["timeline"] = timeline[:limit]
    result["has_more"] = len(timeline) > limit
    return result
