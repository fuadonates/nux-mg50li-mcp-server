"""MG-50Li USB-MIDI protocol, decoded from a USBPcap capture of NUX Audio.

Verified on 2026-12-11 (firmware 1.1.1) with ``respaldo/mapeo/usb_capture_01.pcap``:
every preset NUX Audio read over SysEx matched the ``.mg50AllPreset`` backup byte for
byte (890 of 891 scenes; the other one differed only where the user had just edited).

SysEx layout: ``F0 00 21 7A 70 <cmd> <op> <payload> F7``. ``op`` is 00 request,
01 write, 02 reply, 03 write acknowledged. The payload is an 8-bit byte string packed
into 7-bit MIDI bytes least significant bit first (see :func:`unpack7`).

For ``cmd`` 0B (stored preset) and 0C (edit buffer) the unpacked payload is::

    u16 preset index (0 = 01A ... 296 = 99C), u8 scene (0..2), u8 0,
    u32 byte offset inside the scene, u32 scene size (343), then up to 136 data bytes

A scene's 343 bytes are exactly the 343 bytes at ``80 + 343 * scene`` of the
backup's preset block, so :class:`~.backup.PresetBlock` decodes them. Live knob moves
are plain Control Change on channel 16 (``BF``), not SysEx.

Everything here only parses and builds bytes, except :func:`read_preset`, which opens
the MIDI ports and sends read requests only, and :func:`live_cc_test`, which also sends
the live GAIN Control Changes, and :func:`slot_write_test`, the only function that writes
a stored preset (one slot, backed up first, then restored). :class:`_Pedal` sends only
reads, the live Control Changes in ``ALLOWED_LIVE_CC`` (block, knob, on/off, preset and
scene changes), the fixed panel commands and CTRL pairs below, and writes to the
one slot it is opened for.
"""

from __future__ import annotations

import struct
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, Self

HEADER = bytes([0xF0, 0x00, 0x21, 0x7A, 0x70])
PANEL_REQUEST = HEADER + b"\x15\x00\xf7"
SETTINGS_REQUEST = HEADER + b"\x14\x00\xf7"
IDENTITY = bytes([0xF0, 0x00, 0x21, 0x7A])
OPS = {0x00: "read_request", 0x01: "write", 0x02: "data", 0x03: "ack"}  # as nux_sysex
COMMANDS = {0x0B: "stored_preset", 0x0C: "edit_buffer"}
PRESET_COMMANDS = (0x0B, 0x0C)
SCENE_SIZE = 343
CHUNK = 136
SCENE_BASE = 80  # where scene 1 starts inside a backup preset block


def panel_position(payload: bytes) -> tuple[int, int]:
    """Decode the 15/02 wire fields before unpacking. Return slot index and scene 1..3."""
    if len(payload) != 8 or any(b > 127 for b in payload):
        raise ValueError("invalid MG-50 panel status")
    slot = payload[1] | (payload[2] << 7)
    if slot > 296 or payload[3] > 2:
        raise ValueError("invalid MG-50 slot or scene")
    return slot, payload[3] + 1


def unpack7(payload: bytes) -> bytes:
    """7-bit MIDI bytes -> 8-bit bytes, least significant bit first."""
    acc = bits = 0
    out = bytearray()
    for value in payload:
        acc |= (value & 0x7F) << bits
        bits += 7
        while bits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            bits -= 8
    return bytes(out)


def pack7(data: bytes) -> bytes:
    """8-bit bytes -> 7-bit MIDI bytes, least significant bit first (inverse of unpack7)."""
    acc = bits = 0
    out = bytearray()
    for value in data:
        acc |= value << bits
        bits += 8
        while bits >= 7:
            out.append(acc & 0x7F)
            acc >>= 7
            bits -= 7
    if bits:
        out.append(acc & 0x7F)
    return bytes(out)


def parse_message(message: bytes) -> dict[str, Any] | None:
    """Decode one MG-50Li SysEx message, or return None if it is not one."""
    if not message.startswith(HEADER) or message[-1:] != b"\xf7" or len(message) < 8:
        return None
    cmd, op = message[5], message[6]
    payload = unpack7(message[7:-1])
    info: dict[str, Any] = {
        "cmd": f"{cmd:02X}",
        "name": COMMANDS.get(cmd),
        "op": OPS.get(op, f"{op:02X}"),
    }
    if cmd in PRESET_COMMANDS and len(payload) >= 12:
        index, scene, _pad, offset, total = struct.unpack_from("<HBBII", payload, 0)
        info.update(
            {
                "index": index,
                "scene": scene + 1,
                "offset": offset,
                "scene_size": total,
                "data": payload[12 : 12 + max(0, min(CHUNK, SCENE_SIZE - offset))]
                if op in (0x01, 0x02)
                else b"",
            }
        )
    else:
        info["payload"] = payload
    return info


def preset_request(index: int, scene: int, offset: int, edit_buffer: bool = False) -> bytes:
    """Build the read request NUX Audio sends for one chunk (bytes only; nothing is sent).

    Matches the captured requests byte for byte: index, scene (1..3) and offset
    (0, 136 or 272); scene size is 0 for the first chunk and 343 after it.
    """
    if not 0 <= index <= 296 or scene not in (1, 2, 3) or offset not in (0, CHUNK, 2 * CHUNK):
        raise ValueError("index 0..296, scene 1..3, offset 0/136/272")
    cmd = 0x0C if edit_buffer else 0x0B
    total = SCENE_SIZE if offset else 0
    body = struct.pack("<HBBII", 0 if edit_buffer else index, scene - 1, 0, offset, total)
    return HEADER + bytes([cmd, 0x00]) + pack7(body) + b"\xf7"


def preset_write(index: int, scene: int, offset: int, data: bytes) -> bytes:
    """Build one stored-preset write chunk as NUX Audio sends it when saving (bytes only).

    Matches the captured writes byte for byte: scene size is always 343 and ``data`` is
    the 136 (or last 71) bytes of the scene starting at ``offset``.
    """
    if not 0 <= index <= 296 or scene not in (1, 2, 3) or offset not in (0, CHUNK, 2 * CHUNK):
        raise ValueError("index 0..296, scene 1..3, offset 0/136/272")
    if len(data) != min(CHUNK, SCENE_SIZE - offset):
        raise ValueError(
            f"chunk at offset {offset} must be {min(CHUNK, SCENE_SIZE - offset)} bytes"
        )
    body = struct.pack("<HBBII", index, scene - 1, 0, offset, SCENE_SIZE) + data
    return HEADER + bytes([0x0B, 0x01]) + pack7(body) + b"\xf7"


def assemble_presets(messages: list[tuple[str, bytes]]) -> dict[str, Any]:
    """Rebuild preset scenes from (direction, sysex) pairs, e.g. a decoded capture.

    Returns the last complete copy of each preset scene seen in replies (cmd 0B, op 02)
    and in writes (op 01), plus counts. A copy counts only when its three chunks arrive
    in order (0, 136, 272) and add up to 343 bytes.
    """
    # One transfer = chunks at offsets 0, 136, 272 in that order. A new offset 0 starts a
    # new copy, so a scene is never stitched together from two different reads.
    pending: dict[tuple[str, int, int], list[bytes]] = {}
    counts: Counter[str] = Counter()
    scenes: dict[str, dict[int, dict[int, bytes]]] = {"data": {}, "write": {}}
    for direction, raw in messages:
        info = parse_message(raw)
        if info is None:
            continue
        counts[f"{direction}:{info['cmd']}:{info['op']}"] += 1
        if info["cmd"] != "0B" or info["op"] not in ("data", "write") or "index" not in info:
            continue
        key = (info["op"], info["index"], info["scene"])
        parts = pending.get(key)
        if info["offset"] == 0:
            parts = pending[key] = []
        elif parts is None or info["offset"] != CHUNK * len(parts):
            pending.pop(key, None)  # out of order or missing start: drop this copy
            continue
        parts.append(info["data"])
        if len(parts) == 3:
            data = b"".join(parts)
            if len(data) == SCENE_SIZE:
                scenes[info["op"]].setdefault(info["index"], {})[info["scene"]] = data
            del pending[key]
    return {"counts": dict(counts), "read": scenes["data"], "written": scenes["write"]}


def scenes_to_block(scenes: dict[int, bytes]) -> bytes:
    """Place decoded scenes where a backup block keeps them, so PresetBlock can read them.

    Bytes outside the scenes (the block's own header) are zero.
    """
    from .backup import BLOCK_SIZE

    block = bytearray(BLOCK_SIZE)
    for scene, data in scenes.items():
        start = SCENE_BASE + (scene - 1) * SCENE_SIZE
        block[start : start + SCENE_SIZE] = data
    return bytes(block)


def decode_capture(path: str | Path, device: int | None = None) -> dict[str, Any]:
    """Summarise a USBPcap capture: presets read and written, and live CC traffic."""
    from .backup import PresetBlock, slot_label
    from .capture import extract_midi

    extracted = extract_midi(path, device)
    messages = extracted["messages"]
    sysex = [(m.direction, m.data) for m in messages if m.data[:1] == b"\xf0"]
    result = assemble_presets(sysex)
    cc = Counter(
        f"ch{(m.data[0] & 0x0F) + 1} cc{m.data[1]}"
        for m in messages
        if len(m.data) == 3 and m.data[0] & 0xF0 == 0xB0
    )

    def describe(table: dict[int, dict[int, bytes]], detail: bool) -> list[dict[str, Any]]:
        out = []
        for index in sorted(table):
            block = PresetBlock(index, 0, scenes_to_block(table[index]))
            entry: dict[str, Any] = {
                "slot": slot_label(index),
                "name": block.name if 1 in table[index] else None,
                "scenes": sorted(table[index]),
            }
            if detail:
                entry["decoded"] = [
                    {k: v for k, v in scene.items() if k != "chain"}
                    for scene in block.scenes()
                    if scene["scene"] in table[index]
                ]
            out.append(entry)
        return out

    return {
        "selected": extracted.get("selected"),
        "devices": extracted.get("devices"),
        "note": extracted.get("note"),
        "messages": len(messages),
        "sysex_counts": result["counts"],
        "control_changes": dict(cc),
        "presets_read": len(result["read"]),
        "presets_written": describe(result["written"], detail=True),
        "read_sample": describe(result["read"], detail=False)[:5],
    }


LIVE_CC_STATUS = 0xBF  # Control Change on channel 16, as NUX Audio sends it
# Only the live CCs NUX Audio sent in captures 01 and 02 may leave this module. They edit
# the edit buffer or change preset/scene; none of them saves (verified 2026-12-12).
LIVE_BLOCK_CC = 64  # chain position 0..10 of the block the next CC acts on
LIVE_ON_CC = 65  # 1 on, 0 off
LIVE_PARAM_CC = 68  # 68 + i = control i of that block (byte 3 + i of the chain slot)
LIVE_PRESET_CC = 84  # preset number - 1 (01..99), then LIVE_LETTER_CC
LIVE_LETTER_CC = 85  # 0 A, 1 B, 2 C
LIVE_SCENE_CC = 93  # 0..2
# Capture 02, 188.363 s and 197.433 s. Never allow either half as a generic CC.
CTRL_PAIRS = {
    "TAP": bytes.fromhex("bf 61 08 bf 62 10"),
    "SCENE": bytes.fromhex("bf 61 08 bf 62 11"),
}
ALLOWED_LIVE_CC = {
    LIVE_BLOCK_CC: range(11),
    LIVE_ON_CC: range(2),
    **{cc: range(128) for cc in range(LIVE_PARAM_CC, LIVE_PARAM_CC + 15)},
    LIVE_PRESET_CC: range(99),
    LIVE_LETTER_CC: range(3),
    LIVE_SCENE_CC: range(3),
    # Global settings from NUX Audio's official MIDI list (menu "..." > Midi List). Unlike
    # the CCs above these come from the list, not from captures, and are global settings
    # the pedal may keep after power-off. Input trim, brightness, the PHONES/OUTPUT/XLR
    # volumes (CC7/8/9) and their mutes (CC6 40..42) were verified on channel 1 and go
    # through the panel methods below, not through this channel-16 table. Left here,
    # still unverified on the pedal: CC6 = Bluetooth on/off 36, tuner on/off 37, and
    # CC11 = loop volume (0..100).
    6: [36, 37],
    # Parallel routing, also from the official list: CC14 60/61/62 = DIV only A / only B
    # / both, CC15/CC16 = DIV A/B level, and CC14 2 = COMP1 ON. Live only, like the
    # block CCs.
    14: (2, 60, 61, 62),
    15: range(101),
    16: range(101),
    11: range(101),
}


class _Pedal:
    """Open MG-50Li ports that can only send preset and panel reads (0B/0C/14/15, op 00)
    and the live Control Changes in ALLOWED_LIVE_CC. Anything else is refused. Stored
    preset writes (cmd 0B, op 01) are refused too, unless ``allow_writes_to`` names the
    preset index, and then only for that index.
    """

    allow_writes_to: int | None = None
    on_control: Callable[[int, int, int], None] | None = None
    _settings_retry = 0.0
    last_settings: bytes | None = None

    def __init__(self, timeout: float = 3.0, _rtmidi_module: Any = None) -> None:
        from .ports import _rtmidi, list_ports

        rtmidi = _rtmidi_module or _rtmidi()
        self.timeout = timeout
        self.midi_in, self.midi_out = rtmidi.MidiIn(), rtmidi.MidiOut()
        names = list_ports() if _rtmidi_module is None else {}
        in_ports, out_ports = self.midi_in.get_ports(), self.midi_out.get_ports()
        in_name = names.get("nux_input") or next((p for p in in_ports if "MG-50" in p), None)
        out_name = names.get("nux_output") or next((p for p in out_ports if "MG-50" in p), None)
        if in_name not in in_ports or out_name not in out_ports:
            raise RuntimeError(f"MG-50Li MIDI ports not found: in={in_ports} out={out_ports}")
        self._in_index, self._out_index = in_ports.index(in_name), out_ports.index(out_name)

    def __enter__(self) -> Self:
        self.midi_in.ignore_types(sysex=False, timing=True, active_sense=True)
        try:
            try:
                self.midi_in.open_port(self._in_index)
                self.midi_out.open_port(self._out_index)
            except Exception as exc:  # rtmidi raises SystemError subclasses
                raise RuntimeError(
                    "Could not open the MG-50Li MIDI ports; close NUX Audio"
                ) from exc
            while self.midi_in.get_message() is not None:  # drop anything already waiting
                pass
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.midi_in.close_port()
        self.midi_out.close_port()

    def _send(self, data: bytes) -> None:
        if data in CTRL_PAIRS.values():
            import time

            self.midi_out.send_message(list(data[:3]))
            time.sleep(0.012)
            self.midi_out.send_message(list(data[3:]))
            return
        is_read = (
            data[:5] == HEADER and len(data) > 7 and data[5] in PRESET_COMMANDS and data[6] == 0x00
        )
        is_live_cc = (
            len(data) == 3
            and data[0] == LIVE_CC_STATUS
            and data[2] in ALLOWED_LIVE_CC.get(data[1], ())
        )
        is_allowed_write = (
            self.allow_writes_to is not None
            and data[:7] == HEADER + b"\x0b\x01"
            and (parse_message(data) or {}).get("index") == self.allow_writes_to
        )
        is_panel_cc = (
            len(data) == 3
            and data[0] == 0xB0
            and (
                (data[1] == 6 and (data[2] <= 5 or 20 <= data[2] <= 35 or 40 <= data[2] <= 42))
                or (data[1] in (7, 8, 9) and data[2] <= 100)
            )
        )
        if not (
            is_read
            or data in (PANEL_REQUEST, SETTINGS_REQUEST)
            or is_panel_cc
            or is_live_cc
            or is_allowed_write
        ):
            raise AssertionError(f"refusing to send {data.hex(' ')}")
        self.midi_out.send_message(list(data))

    def send_cc(self, cc: int, value: int) -> None:
        self._send(bytes([LIVE_CC_STATUS, cc, value]))

    def assign_footswitch(self, target: str) -> None:
        if target not in CTRL_PAIRS:
            raise ValueError("invalid CTRL assignment")
        self._send(CTRL_PAIRS[target])

    def send_brightness(self, value: int) -> None:
        if not 20 <= value <= 35:
            raise ValueError("invalid brightness command")
        self._send(bytes([0xB0, 6, value]))

    def select_input_trim(self, instrument: int) -> None:
        if type(instrument) is not int or not 0 <= instrument <= 5:
            raise ValueError("invalid input trim selection")
        self._send(bytes([0xB0, 6, instrument]))

    def send_console_level(self, cc: int, value: int) -> None:
        if (
            type(cc) is not int
            or cc not in (7, 8, 9)
            or type(value) is not int
            or not 0 <= value <= 100
        ):
            raise ValueError("invalid console level")
        self._send(bytes([0xB0, cc, value]))

    def toggle_console_mute(self, code: int) -> None:
        """Toggle one output once. The caller must check its state before and after."""
        if type(code) is not int or code not in (40, 41, 42):
            raise ValueError("invalid console mute")
        self._send(bytes([0xB0, 6, code]))

    def _receive(self) -> bytes | None:
        event = self.midi_in.get_message()
        if event is None:
            return None
        data = bytes(event[0])
        if self.on_control and len(data) == 3 and data[0] & 0xF0 == 0xB0:
            self.on_control(data[0], data[1], data[2])
        return data

    def read_panel(self) -> bytes:
        """Read the fixed-size status reply seen in the NUX Audio startup sequence."""
        return self._read_status(PANEL_REQUEST, 16)

    def read_settings(self) -> bytes:
        """Read the global settings record from the NUX Audio startup sequence."""
        return unpack7(self._read_status(SETTINGS_REQUEST, 76))

    def read_panel_settings(self) -> tuple[tuple[int, int] | None, int | None]:
        """Read brightness and selected instrument in a single panel query."""
        import time

        self.last_settings = None
        if time.monotonic() < self._settings_retry:
            return None, None
        try:
            record = self.read_settings()
        except TimeoutError:
            self._settings_retry = time.monotonic() + 15
            return None, None
        self.last_settings = record
        lcd, led = record[37:39]
        brightness = (lcd, led) if lcd <= 10 and led <= 4 else None
        return brightness, record[1] if record[1] <= 5 else None

    def read_brightness(self) -> tuple[int, int] | None:
        return self.read_panel_settings()[0]

    def _read_status(self, request: bytes, size: int) -> bytes:
        import time

        self._send(request)
        prefix = request[:6] + b"\x02"
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            data = self._receive()
            if data is None:
                time.sleep(0.001)
            elif (
                len(data) == size
                and data.startswith(prefix)
                and data[-1] == 0xF7
                and max(data[7:-1]) < 128
            ):
                return data[7:-1]
        raise TimeoutError(f"no reply to panel status request {request[5]:02X}")

    def write_scenes(self, index: int, scenes: dict[int, bytes]) -> None:
        """Write a stored preset the way NUX Audio saves one: 9 chunks (cmd 0B, op 01),
        each confirmed by an ack (op 03) before the next is sent."""
        import time

        if sorted(scenes) != [1, 2, 3] or any(len(v) != SCENE_SIZE for v in scenes.values()):
            raise ValueError("need scenes 1..3 of 343 bytes each")
        # Drop anything already waiting, e.g. a late ack from an earlier write that timed
        # out, so it cannot be taken as the ack for a chunk of this write.
        while self.midi_in.get_message() is not None:
            pass
        for scene in (1, 2, 3):
            for offset in (0, CHUNK, 2 * CHUNK):
                message = preset_write(index, scene, offset, scenes[scene][offset : offset + CHUNK])
                self._send(message)
                deadline = time.monotonic() + self.timeout
                while time.monotonic() < deadline:
                    event = self.midi_in.get_message()
                    if event is None:
                        time.sleep(0.002)
                        continue
                    info = parse_message(bytes(event[0]))
                    if (
                        info
                        and info["cmd"] == "0B"
                        and info["op"] == "ack"
                        and (info.get("index"), info.get("scene"), info.get("offset"))
                        == (index, scene, offset)
                    ):
                        break
                else:
                    raise TimeoutError(f"no ack for write of scene {scene} offset {offset}")

    def _read_chunk(
        self, index: int, scene: int, offset: int, edit_buffer: bool, timeout: float
    ) -> bytes:
        import time

        request = preset_request(index, scene, offset, edit_buffer=edit_buffer)
        cmd = "0C" if edit_buffer else "0B"
        self._send(request)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = self._receive()
            if message is None:
                time.sleep(0.002)
                continue
            info = parse_message(message)
            if (
                info
                and info["cmd"] == cmd
                and info["op"] == "data"
                and (info.get("scene"), info.get("offset")) == (scene, offset)
                # the edit buffer request carries index 0; its reply may carry
                # the active slot instead, so only stored reads match on index
                and (edit_buffer or info.get("index") == index)
            ):
                chunk = info.get("data", b"")[: SCENE_SIZE - offset]
                if len(chunk) != min(CHUNK, SCENE_SIZE - offset):
                    raise RuntimeError(f"short reply to {request.hex(' ')}")
                return chunk
        raise TimeoutError(f"no reply to {request.hex(' ')}")

    def read_preset_tail(self, index: int) -> bytes:
        """Fetch only the name-bearing chunk of stored S1, without selecting the slot."""
        return self._read_chunk(index, 1, 2 * CHUNK, False, min(self.timeout, 0.08))

    def read_scenes(self, index: int, edit_buffer: bool = False) -> dict[int, bytes]:
        """Read the 3 scenes of a stored preset (cmd 0B) or of the edit buffer (cmd 0C)."""
        return {
            scene: b"".join(
                self._read_chunk(index, scene, offset, edit_buffer, self.timeout)
                for offset in (0, CHUNK, 2 * CHUNK)
            )
            for scene in (1, 2, 3)
        }


def _describe_scenes(index: int, scenes: dict[int, bytes]) -> dict[str, Any]:
    from .backup import PresetBlock, slot_label

    block = PresetBlock(index, 0, scenes_to_block(scenes))
    return {
        "slot": slot_label(index),
        "name": block.name,
        "scenes": [{k: v for k, v in s.items() if k != "chain"} for s in block.scenes()],
        "chain": {s["scene"]: s["chain"] for s in block.scenes()},
        "scene_bytes": {n: data.hex() for n, data in scenes.items()},
    }


def _scene_diffs(before: dict[int, bytes], after: dict[int, bytes]) -> list[dict[str, int]]:
    return [
        {
            "scene": scene,
            "block_offset": SCENE_BASE + (scene - 1) * SCENE_SIZE + i,
            "before": before[scene][i],
            "after": after[scene][i],
        }
        for scene in sorted(before)
        for i in range(SCENE_SIZE)
        if before[scene][i] != after[scene][i]
    ]


def read_preset(index: int, timeout: float = 3.0, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Read one stored preset from the pedal: sends only the 9 read requests NUX Audio
    sends (cmd 0B, op 00) and waits for the replies. Never sends a write.

    Close NUX Audio first: on Windows the MIDI ports are exclusive.
    """
    with _Pedal(timeout, _rtmidi_module) as pedal:
        scenes = pedal.read_scenes(index)
    return _describe_scenes(index, scenes)


def live_cc_test(
    index: int,
    value: int,
    timeout: float = 3.0,
    settle: float = 0.5,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Change GAIN live the way NUX Audio does (CC 64=3, then CC 69=value on channel 16),
    check the change in the edit buffer, put the old value back and check that the stored
    preset never changed. Sends no SysEx write: nothing is saved.

    Refuses to start unless the edit buffer equals the stored preset at ``index``, which
    means the pedal is on that slot with no unsaved edits.
    """
    import time

    if value not in range(101):
        raise ValueError("value must be 0..100")
    with _Pedal(timeout, _rtmidi_module) as pedal:
        stored_before = pedal.read_scenes(index)
        buffer_before = pedal.read_scenes(index, edit_buffer=True)
        if buffer_before != stored_before:
            raise RuntimeError(
                "The pedal is not on this slot or has unsaved edits: select it on the pedal "
                "(without editing) and run again."
            )
        pedal.send_cc(64, 3)
        pedal.send_cc(69, value)
        try:
            time.sleep(settle)
            buffer_after = pedal.read_scenes(index, edit_buffer=True)
            changes = _scene_diffs(buffer_before, buffer_after)
            restored: bool | None = None
            if (
                len(changes) == 1
                and changes[0]["after"] == value
                and changes[0]["before"] in range(101)
            ):
                pedal.send_cc(64, 3)
                pedal.send_cc(69, changes[0]["before"])
                time.sleep(settle)
                restored = pedal.read_scenes(index, edit_buffer=True) == buffer_before
            stored_after = pedal.read_scenes(index)
        except Exception as exc:
            raise RuntimeError(
                "GAIN was sent live but the test stopped before restoring it: reselect the "
                "preset on the pedal (do not save) to discard any change."
            ) from exc
    result = _describe_scenes(index, buffer_after)
    result.pop("scene_bytes")
    if restored:
        note = None
    elif not changes:
        note = "No byte changed in the edit buffer: nothing to restore."
    else:
        note = (
            "Edit buffer not restored automatically: reselect the preset on the pedal "
            "(do not save) to discard the change."
        )
    return {
        "slot": result["slot"],
        "name": result["name"],
        "value_sent": value,
        "edit_buffer_changes": changes,
        "edit_buffer_after_change": result["scenes"],
        "restored": restored,
        "stored_unchanged": stored_after == stored_before,
        "note": note,
    }


def amp_gain_offset(scenes: dict[int, bytes], scene: int = 1) -> int:
    """Offset inside a scene's 343 bytes of the first AMP block's GAIN control."""
    from ..device_catalog import CATALOG
    from .backup import AMP_ORDER, AMP_TYPE, TYPE_MASK, PresetBlock

    block = PresetBlock(0, 0, scenes_to_block(scenes))
    amp = next((b for b in block.chain(scene) if b["type_id"] & TYPE_MASK == AMP_TYPE), None)
    if amp is None:
        raise ValueError(f"scene {scene} has no AMP block")
    number = amp["model_index"] + 1
    name = AMP_ORDER[number - 1] if number <= len(AMP_ORDER) else None
    controls = list(CATALOG["AMP"]["models"].get(name, ())) if name else []
    if "gain" not in controls:
        raise ValueError(f"amp model {name!r} has no known GAIN control")
    return amp["offset"] - SCENE_BASE + 3 + controls.index("gain")


def slot_write_test(
    index: int,
    value: int,
    backup_path: str | Path,
    timeout: float = 3.0,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Save GAIN of scene 1 into a stored preset over SysEx, verify, then restore it.

    1. Reads the stored preset and writes it to ``backup_path`` (refuses to overwrite)
       before anything is sent to the pedal.
    2. Writes the preset with only GAIN of scene 1 changed (9 chunks, each acked).
    3. Reads it back and checks it equals what was written.
    4. Always writes the original back and checks it, even if a step failed.
    """
    import json
    import time

    if not 0 <= value <= 100:
        raise ValueError("value must be 0..100")
    backup_path = Path(backup_path)
    if backup_path.exists():
        raise FileExistsError(f"{backup_path} already exists; pick a new backup name")
    with _Pedal(timeout, _rtmidi_module) as pedal:
        original = pedal.read_scenes(index)
        described = _describe_scenes(index, original)
        offset = amp_gain_offset(original)
        old = original[1][offset]
        if old == value:
            raise ValueError(f"GAIN of scene 1 is already {value}; pick another value")
        # "x" refuses to overwrite a file created since the check above.
        with backup_path.open("x", encoding="utf-8") as backup_file:
            json.dump(
                {
                    "slot": described["slot"],
                    "name": described["name"],
                    "read_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "scene_bytes": described["scene_bytes"],
                },
                backup_file,
                indent=2,
            )
        modified = dict(original)
        scene1 = bytearray(original[1])
        scene1[offset] = value
        modified[1] = bytes(scene1)
        written: dict[int, bytes] | None = None
        restored = False
        pedal.allow_writes_to = index
        try:
            try:
                pedal.write_scenes(index, modified)
                written = pedal.read_scenes(index)
            finally:
                pedal.write_scenes(index, original)
                restored = pedal.read_scenes(index) == original
        except Exception as exc:
            state = (
                "the original was written back and verified"
                if restored
                else "check the slot before using it"
            )
            raise RuntimeError(
                f"The slot write test failed ({exc}); {state}. The original preset is "
                f"saved in {backup_path}."
            ) from exc
        finally:
            pedal.allow_writes_to = None
    return {
        "slot": described["slot"],
        "name": described["name"],
        "backup": str(backup_path),
        "gain_block_offset": SCENE_BASE + offset,
        "gain_before": old,
        "value_written": value,
        "write_verified": written == modified,
        "changes_after_write": _scene_diffs(original, written) if written else None,
        "restored": restored,
        "note": None
        if restored
        else (
            f"The original was NOT restored: the slot differs from {backup_path}; "
            "check the slot before using it."
        ),
    }


def restore_slot_from_json(
    index: int, backup_path: str | Path, timeout: float = 3.0, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Write back a preset saved by :func:`slot_write_test` and verify it by reading."""
    import json

    from .backup import slot_label

    saved = json.loads(Path(backup_path).read_text(encoding="utf-8"))
    if saved.get("slot") != slot_label(index):
        raise ValueError(f"{backup_path} holds slot {saved.get('slot')}, not {slot_label(index)}")
    scenes = {int(n): bytes.fromhex(h) for n, h in saved["scene_bytes"].items()}
    with _Pedal(timeout, _rtmidi_module) as pedal:
        pedal.allow_writes_to = index
        try:
            pedal.write_scenes(index, scenes)
        finally:
            pedal.allow_writes_to = None
        verified = pedal.read_scenes(index) == scenes
    return {"slot": slot_label(index), "backup": str(backup_path), "verified": verified}


def compare_with_backup(read: dict[str, Any], backup_path: str | Path) -> dict[str, Any]:
    """Byte-compare a live read with the same slot in a backup file."""
    from .backup import load_backup

    block = load_backup(backup_path).block(read["slot"]).data
    diffs = []
    for scene, hexdata in read["scene_bytes"].items():
        live = bytes.fromhex(hexdata)
        start = SCENE_BASE + (int(scene) - 1) * SCENE_SIZE
        ref = block[start : start + SCENE_SIZE]
        if len(ref) != SCENE_SIZE:
            raise ValueError(f"backup block for {read['slot']} is truncated")
        diffs += [
            {"scene": int(scene), "block_offset": start + i, "backup": ref[i], "pedal": live[i]}
            for i in range(SCENE_SIZE)
            if ref[i] != live[i]
        ]
    return {
        "backup": str(backup_path),
        "identical": not diffs,
        "difference_count": len(diffs),
        "differences": diffs[:50],
    }
