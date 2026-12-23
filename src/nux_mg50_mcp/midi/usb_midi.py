"""USB-MIDI 1.0 event packet decoding and MIDI message reassembly."""

from __future__ import annotations

from dataclasses import dataclass, field

# Code Index Number -> number of MIDI bytes carried in the 4-byte event packet.
_CIN_LENGTH = {
    0x2: 2,
    0x3: 3,
    0x4: 3,
    0x5: 1,
    0x6: 2,
    0x7: 3,
    0x8: 3,
    0x9: 3,
    0xA: 3,
    0xB: 3,
    0xC: 2,
    0xD: 2,
    0xE: 3,
    0xF: 1,
}


def usb_packets_to_midi(payload: bytes) -> bytes:
    """Convert a buffer of 4-byte USB-MIDI event packets to a raw MIDI byte stream."""
    out = bytearray()
    for offset in range(0, len(payload) - len(payload) % 4, 4):
        header = payload[offset]
        cin = header & 0x0F
        length = _CIN_LENGTH.get(cin)
        if length is None:  # 0x0/0x1 are reserved; also skips zero padding
            continue
        out.extend(payload[offset + 1 : offset + 1 + length])
    return bytes(out)


@dataclass
class MidiMessage:
    data: bytes
    timestamp: float = 0.0
    direction: str = "?"  # "to_device", "from_device" or "?"

    @property
    def kind(self) -> str:
        status = self.data[0] if self.data else 0
        if status == 0xF0:
            return "sysex"
        return {
            0x80: "note_off",
            0x90: "note_on",
            0xA0: "poly_pressure",
            0xB0: "control_change",
            0xC0: "program_change",
            0xD0: "channel_pressure",
            0xE0: "pitch_bend",
        }.get(status & 0xF0, "system")

    def hex(self) -> str:
        return self.data.hex(" ").upper()


@dataclass
class MidiParser:
    """Stateful MIDI byte-stream parser (handles running status and split SysEx)."""

    _sysex: bytearray | None = None
    _running: int | None = None
    _pending: bytearray = field(default_factory=bytearray)

    @staticmethod
    def _data_len(status: int) -> int:
        high = status & 0xF0
        if high in (0xC0, 0xD0):
            return 1
        if high in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
            return 2
        return {0xF1: 1, 0xF2: 2, 0xF3: 1}.get(status, 0)

    def feed(self, data: bytes) -> list[bytes]:
        messages: list[bytes] = []
        for byte in data:
            if byte >= 0xF8:  # real-time bytes may interleave anywhere
                messages.append(bytes([byte]))
                continue
            if self._sysex is not None:
                if byte == 0xF7:
                    self._sysex.append(byte)
                    messages.append(bytes(self._sysex))
                    self._sysex = None
                elif byte & 0x80:  # unterminated sysex aborted by a new status
                    messages.append(bytes(self._sysex))
                    self._sysex = None
                else:
                    self._sysex.append(byte)
                    continue
                if byte == 0xF7:
                    continue
            if byte == 0xF0:
                self._sysex = bytearray([byte])
                self._pending.clear()
                continue
            if byte & 0x80:
                self._running = byte if byte < 0xF0 else None
                self._pending = bytearray([byte])
                if self._data_len(byte) == 0:
                    messages.append(bytes(self._pending))
                    self._pending.clear()
                continue
            if not self._pending and self._running is not None:
                self._pending = bytearray([self._running])
            if not self._pending:
                continue  # stray data byte
            self._pending.append(byte)
            if len(self._pending) - 1 == self._data_len(self._pending[0]):
                messages.append(bytes(self._pending))
                self._pending.clear()
        return messages
