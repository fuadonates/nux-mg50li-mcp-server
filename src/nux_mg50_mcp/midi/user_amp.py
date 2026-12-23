"""Read the names of the MG-50Li user amp slots over USB-MIDI (cmd 58, op 00).

Decoded from ``respaldo/mapeo/usb_capture_01.pcap`` (60 reads, two passes over slots
0..29) and ``respaldo/mapeo/usb_capture_04_ir.pcap`` (30 reads, one pass):

- Command ``58`` carries the 30 user amps. Its unpacked payload starts with a 12-byte
  header: ``u8 0, u8 slot, u16 part, u32 byte offset, u32 total size``. Part 4 reads
  the name record: the request is ``0, slot, 4, 0, 0`` and the reply is
  ``0, slot, 4, 0, 128`` followed by a 128-byte record.
- The record starts with the ASCII name in 32 bytes, padded with zero bytes
  (``USER AMP 01`` .. ``USER AMP 30`` by default). The remaining 96 bytes are the
  parameters; they were identical in every slot and in both captures (empty/default
  state, no amp loaded and no cmd 58 write observed), so they are not interpreted and
  slots are not mapped to amp models.
- Only name reads are implemented. :class:`UserAmpPedal` is the only code here that
  sends anything, and it sends nothing but those reads.
"""

from __future__ import annotations

import struct
import time
from typing import Any, Self

from .mg50_protocol import HEADER, pack7, unpack7

AMP_CMD = 0x58
USER_AMP_SLOTS = 30
NAME_BYTES = 32
RECORD_BYTES = 128
PART_NAME_READ = 4


def name_request(slot: int) -> bytes:
    """Build the cmd 58 name-read request for user amp slot 0..29 (bytes only)."""
    if isinstance(slot, bool) or not isinstance(slot, int) or not 0 <= slot < USER_AMP_SLOTS:
        raise ValueError("user amp slot 0..29")
    header = struct.pack("<BBHII", 0, slot, PART_NAME_READ, 0, 0)
    return HEADER + bytes([AMP_CMD, 0x00]) + pack7(header) + b"\xf7"


def parse_amp_message(message: bytes) -> dict[str, Any] | None:
    """Decode a cmd 58 message (header and data), or None."""
    if not message.startswith(HEADER) or len(message) < 8 or message[5] != AMP_CMD:
        return None
    payload = unpack7(message[7:-1])
    if len(payload) < 12:
        return {"op": message[6], "payload": payload}
    _pad, slot, part, offset, total = struct.unpack_from("<BBHII", payload, 0)
    return {
        "op": message[6],
        "slot": slot,
        "part": part,
        "offset": offset,
        "total": total,
        "data": payload[12:],
    }


def decode_name_record(data: bytes) -> dict[str, Any]:
    """Decode the 32-byte zero-padded ASCII name at the start of the 128-byte record."""
    if len(data) < RECORD_BYTES:
        raise ValueError("short user amp record")
    raw = data[:NAME_BYTES].split(b"\x00", 1)[0]
    return {"name": raw.decode("ascii", "replace").strip()}


class UserAmpPedal:
    """MG-50Li ports that send only user amp name reads (cmd 58, op 00, part 4)."""

    def __init__(self, timeout: float = 3.0, _rtmidi_module: Any = None) -> None:
        from .mg50_protocol import _Pedal

        self._ports = _Pedal(timeout=timeout, _rtmidi_module=_rtmidi_module)
        self.timeout = timeout

    def __enter__(self) -> Self:
        self._ports.__enter__()
        return self

    def __exit__(self, *_: object) -> None:
        self._ports.close()

    def _allowed(self, data: bytes) -> bool:
        info = parse_amp_message(data)
        if not info or info["op"] != 0x00:
            return False
        slot = info.get("slot")
        if not isinstance(slot, int) or not 0 <= slot < USER_AMP_SLOTS:
            return False
        return data == name_request(slot)

    def _send(self, data: bytes) -> None:
        if not self._allowed(data):
            raise AssertionError(f"refusing to send {data.hex(' ')}")
        self._ports.midi_out.send_message(list(data))

    def _wait(self, match: Any, what: str) -> bytes:
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            event = self._ports.midi_in.get_message()
            if event is None:
                time.sleep(0.002)
                continue
            data = bytes(event[0])
            if match(data):
                return data
        raise TimeoutError(f"no answer to {what}")

    def _drain(self) -> None:
        while self._ports.midi_in.get_message() is not None:
            pass

    def read_name(self, slot: int) -> dict[str, Any]:
        self._drain()
        self._send(name_request(slot))

        def match(data: bytes) -> bool:
            info = parse_amp_message(data)
            return bool(
                info
                and info["op"] == 0x02
                and info.get("slot") == slot
                and info.get("part") == PART_NAME_READ
            )

        reply = parse_amp_message(self._wait(match, f"name read of user amp {slot + 1:02d}"))
        if len(reply["data"]) < RECORD_BYTES:
            raise RuntimeError(f"short reply to user amp {slot + 1:02d} name read")
        return decode_name_record(reply["data"])
