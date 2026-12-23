"""User IR upload to the MG-50Li, decoded from ``respaldo/mapeo/usb_capture_04_ir.pcap``.

That capture (2026-12-13, firmware 1.1.1) holds NUX Audio importing one 48 kHz,
24-bit mono WAV into user IR U62. What it showed:

- User IRs live in slots 0..59, shown by NUX Audio as U61..U120 in the IR list. In a
  preset the IR model number is ``60 + slot`` (the live Control Change that picked U62
  sent value 61; the factory "M1960+G12M", 4th in the list, sent 3).
- Command ``57`` carries them. Its unpacked payload starts with a 12-byte header:
  ``u8 slot, u8 0, u16 part, u32 byte offset, u32 total size``. Part 1 is the
  impulse (8192 bytes = 2048 little-endian float32), part 3 writes the name record and
  part 4 reads it. Every write chunk is acknowledged (op 03) with the same header.
- The name record is 36 bytes: ``u32 1 when the slot holds an IR (0 when empty)`` and a
  zero-padded name of up to 32 bytes. NUX Audio cut the file name to 16 characters.
- The impulse is the WAV's first 2048 samples, reversed (the pedal convolves with it as
  it is), scaled by 0.2058642. The WAV peaked at 1.0, so whether NUX Audio scales every
  file by that constant or brings each one's peak to 0.2058642 is not known from one
  file; :func:`impulse_from_wav` normalizes the peak to it, which matches the capture
  exactly and keeps quiet and loud files at the same level.
- Command ``75`` (raw bytes, not 7-bit packed) framed the upload: ``00 00 5B 64 0A``
  before, ``00 00 5B 64 14 <slot> 01`` and ``00 00 5B 64 0B`` after, each acknowledged.
  The middle one is inferred to mean "slot holds a new IR": only slot 1 was seen.

Building messages here only makes bytes. :class:`IrPedal` is the only code that sends
them, and it sends nothing else.

The official manuals (English User Manual p. 13, Spanish Quick Start p. 9) declare 60
factory Cyber IRs and 60 user IRs at 48 kHz, but do not publish the user IR WAV format,
the U61..U120 names or the 120 name records NUX Audio read in the capture.
"""

from __future__ import annotations

import math
import struct
import time
from pathlib import Path
from typing import Any, Self

from .mg50_protocol import HEADER, pack7, unpack7

IR_CMD = 0x57
FRAME_CMD = 0x75
SAMPLES = 2048
IMPULSE_BYTES = SAMPLES * 4
CHUNK = 136
NAME_BYTES = 32
NAME_RECORD = 4 + NAME_BYTES
NAME_CHARS = 16
PEAK = 0.20586422  # peak of the impulse NUX Audio sent for a WAV that peaked at 1.0
SAMPLE_RATE = 48000
USER_SLOTS = 60
FIRST_USER_NUMBER = 61  # NUX Audio lists user IRs as U61..U120
MODEL_OFFSET = 60  # IR model number of user slot 0 inside a preset
PART_IMPULSE, PART_NAME_WRITE, PART_NAME_READ = 1, 3, 4
FRAME_BEGIN = bytes([0x00, 0x00, 0x5B, 0x64, 0x0A])
FRAME_END = bytes([0x00, 0x00, 0x5B, 0x64, 0x0B])


def frame_loaded(slot: int) -> bytes:
    return bytes([0x00, 0x00, 0x5B, 0x64, 0x14, slot, 0x01])


def user_slot(label: str | int) -> int:
    """'U61'..'U120' (or 61..120) -> slot 0..59."""
    text = str(label).strip().upper().removeprefix("U")
    if not text.isdigit() or not FIRST_USER_NUMBER <= int(text) < FIRST_USER_NUMBER + USER_SLOTS:
        raise ValueError(f"user IR {label!r} is not valid (use U61..U120)")
    return int(text) - FIRST_USER_NUMBER


def slot_label(slot: int) -> str:
    return f"U{slot + FIRST_USER_NUMBER}"


def _header(slot: int, part: int, offset: int, total: int) -> bytes:
    if not 0 <= slot < USER_SLOTS:
        raise ValueError("user IR slot 0..59")
    return struct.pack("<BBHII", slot, 0, part, offset, total)


def _message(cmd: int, op: int, body: bytes) -> bytes:
    return HEADER + bytes([cmd, op]) + pack7(body) + b"\xf7"


def name_request(slot: int) -> bytes:
    """Cmd 57 op 00 part 4 name-read request for id 0..119.

    NUX Audio 1.1.7 reads the 120 ids interleaved as n, n+60. Ids 0..59 are the user IR
    slots U61..U120; ids 60..119 are the second group read by the editor (possibly L/R,
    not confirmed). This only builds the read-only name query; writes (``_header``) and
    uploads stay limited to the 60 verified user slots 0..59."""
    if isinstance(slot, bool) or not isinstance(slot, int) or not 0 <= slot < 120:
        raise ValueError("IR name id must be an integer 0..119")
    body = struct.pack("<BBHII", slot, 0, PART_NAME_READ, 0, 0)
    return _message(IR_CMD, 0x00, body)


def frame_message(payload: bytes) -> bytes:
    return HEADER + bytes([FRAME_CMD, 0x01]) + payload + b"\xf7"


def check_name(name: str) -> str:
    name = name.strip()
    if not name or len(name) > NAME_CHARS or not name.isascii() or not name.isprintable():
        raise ValueError(f"IR name must be 1..{NAME_CHARS} printable ASCII characters")
    return name


def name_record(name: str, loaded: bool = True) -> bytes:
    return struct.pack("<I", 1 if loaded else 0) + check_name(name).encode().ljust(
        NAME_BYTES, b"\x00"
    )


def upload_messages(slot: int, impulse: bytes, name: str) -> list[bytes]:
    """The SysEx NUX Audio sends to load one user IR, in order (bytes only)."""
    if len(impulse) != IMPULSE_BYTES:
        raise ValueError(f"impulse must be {IMPULSE_BYTES} bytes")
    record = name_record(name)
    messages = [frame_message(FRAME_BEGIN)]
    for offset in range(0, IMPULSE_BYTES, CHUNK):
        body = _header(slot, PART_IMPULSE, offset, IMPULSE_BYTES) + impulse[offset : offset + CHUNK]
        messages.append(_message(IR_CMD, 0x01, body))
    messages.append(_message(IR_CMD, 0x01, _header(slot, PART_NAME_WRITE, 0, NAME_RECORD) + record))
    messages += [frame_message(frame_loaded(slot)), frame_message(FRAME_END)]
    return messages


def parse_ir_message(message: bytes) -> dict[str, Any] | None:
    """Decode a cmd 57 message (header and data), or None."""
    if not message.startswith(HEADER) or len(message) < 8 or message[5] != IR_CMD:
        return None
    payload = unpack7(message[7:-1])
    if len(payload) < 12:
        return {"op": message[6], "payload": payload}
    slot, _pad, part, offset, total = struct.unpack_from("<BBHII", payload, 0)
    return {
        "op": message[6],
        "slot": slot,
        "part": part,
        "offset": offset,
        "total": total,
        "data": payload[12:],
    }


def decode_name_record(data: bytes) -> dict[str, Any]:
    if len(data) < NAME_RECORD:
        raise ValueError("short IR name record")
    loaded = struct.unpack_from("<I", data, 0)[0] == 1
    name = data[4:NAME_RECORD].split(b"\x00", 1)[0].decode("ascii", "replace")
    return {"loaded": loaded, "name": name if loaded else None}


def _read_wav(raw: bytes, limit: int | None = None) -> tuple[int, int, int, list[float]]:
    """PCM 16/24/32-bit or float32 WAV -> (sample rate, channels, frames in the file,
    first channel as floats, only the first ``limit`` frames when given)."""
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("not a WAV file")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        chunk_id, size = raw[pos : pos + 4], struct.unpack_from("<I", raw, pos + 4)[0]
        body = raw[pos + 8 : pos + 8 + size]
        if chunk_id == b"fmt ":
            fmt = body
        elif chunk_id == b"data":
            data = body
        pos += 8 + size + (size & 1)
    if fmt is None or data is None or len(fmt) < 16:
        raise ValueError("WAV without fmt or data chunk")
    tag, channels, rate, _byte_rate, align, bits = struct.unpack_from("<HHIIHH", fmt, 0)
    if tag == 0xFFFE and len(fmt) >= 26:  # WAVE_FORMAT_EXTENSIBLE: real tag in the GUID
        tag = struct.unpack_from("<H", fmt, 24)[0]
    width = bits // 8
    if channels < 1 or align != channels * width:
        raise ValueError("unsupported WAV layout")
    frames = len(data) // align
    samples: list[float] = []
    for i in range(frames if limit is None else min(frames, limit)):
        frame = data[i * align : i * align + width]
        if tag == 3 and bits == 32:
            samples.append(struct.unpack("<f", frame)[0])
        elif tag == 1 and bits in (16, 24, 32):
            value = int.from_bytes(frame, "little", signed=True)
            samples.append(value / float(1 << (bits - 1)))
        else:
            raise ValueError(f"unsupported WAV format (tag {tag}, {bits} bit)")
    return rate, channels, frames, samples


def _validated_wav(path: Path) -> tuple[list[float], float, dict[str, Any]]:
    """Read a WAV and apply the validation shared by ``wav_info`` and
    ``impulse_from_wav``: 48 kHz, at least one sample, finite, and the used head not
    silent. Returns the padded first-channel head, its peak and the summary info."""
    rate, channels, frames, samples = _read_wav(path.read_bytes(), limit=SAMPLES)
    if rate != SAMPLE_RATE:
        raise ValueError(f"the WAV is {rate} Hz; the pedal runs at 48 kHz, use the 48 kHz version")
    if not samples:
        raise ValueError("the WAV has no samples")
    if not all(math.isfinite(s) for s in samples):
        raise ValueError("the WAV holds NaN or infinite samples")
    head = (samples + [0.0] * SAMPLES)[:SAMPLES]
    peak = max(abs(s) for s in head)
    if peak == 0:
        raise ValueError("the first 2048 samples of the WAV are silent")
    warnings: list[str] = []
    if channels > 1:
        warnings.append(f"the WAV has {channels} channels; only the first (left) channel is used")
    used = len(samples)
    if frames > SAMPLES:
        warnings.append(f"the WAV has {frames} frames; only the first {SAMPLES} (42.7 ms) are used")
    elif frames < SAMPLES:
        warnings.append(
            f"the WAV has {frames} frames; it is zero-padded to {SAMPLES} for the pedal"
        )
    info = {
        "sample_rate": rate,
        "channels": channels,
        "channel_used": 1,
        "samples_in_file": frames,
        "samples_used": used,
        "milliseconds_used": round(used / rate * 1000, 1),
        "peak_in_file": round(peak, 6),
        "warnings": warnings,
    }
    return head, peak, info


def wav_info(path: str | Path) -> dict[str, Any]:
    """Offline summary of a WAV for user IR loading (no MIDI, no pedal): sample rate,
    channels, samples used, milliseconds used and peak, with the same validation as
    ``impulse_from_wav``. ``warnings`` lists what is ignored or padded when the file
    has more than one channel, more than 2048 frames or fewer than 2048 frames."""
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise ValueError(f"WAV not found: {file_path}")
    _head, _peak, info = _validated_wav(file_path)
    return {"file": str(file_path), **info}


def _wav_files(folder: Path, recursive: bool) -> list[Path]:
    """WAV files directly in ``folder`` (or in all its subfolders when ``recursive``),
    extension match case-insensitive, sorted case-insensitively by relative path."""
    if recursive:
        found = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".wav"]
    else:
        found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".wav"]

    def order(path: Path) -> tuple[str, str]:
        relative = path.relative_to(folder).as_posix()
        return relative.casefold(), relative

    return sorted(found, key=order)


def _wav_item(path: Path) -> dict[str, Any]:
    """One ``wav_info_batch`` entry: ``wav_info`` plus ``ok``, or ``ok`` False and the
    error message. Never raises for a missing path or an invalid WAV."""
    try:
        info = wav_info(path)
    except (OSError, ValueError, struct.error, ZeroDivisionError) as exc:
        # Keep the batch going on missing, unreadable or malformed WAVs.
        return {"ok": False, "file": str(path), "error": str(exc)}
    return {"ok": True, **info}


def wav_info_batch(paths: list[str | Path], recursive: bool = False) -> dict[str, Any]:
    """Offline summary of several WAV files and folders for user IR loading. It only
    reads files on this PC: it opens no MIDI ports and does not touch the pedal.

    Each entry of ``paths`` may be a file or a folder. Files are kept in the order
    given, duplicates included. Folders expand to their ``*.wav`` files (extension
    matched case-insensitively), sorted case-insensitively by relative path; with
    ``recursive=True`` nested subfolders are included too. Non-WAV files and folders
    without WAVs add nothing, and an empty batch is valid.

    Every valid WAV becomes ``{"ok": True, **wav_info(path)}``. A missing path, an
    unreadable folder or an invalid WAV becomes ``{"ok": False, "file": str,
    "error": message}`` and the batch continues without raising.

    The returned dict is JSON-serializable: ``ok`` is the global verdict (True when
    no item failed, including an empty batch), ``total``, ``ok_count`` and
    ``error_count`` summarize the counts, ``summary`` repeats them as ``total``,
    ``ok`` and ``errors``, and ``files`` holds one item per expanded WAV or error."""
    files: list[dict[str, Any]] = []
    for raw in paths:
        path = Path(raw).expanduser()
        if path.is_dir():
            try:
                candidates = _wav_files(path, recursive)
            except OSError as exc:
                files.append({"ok": False, "file": str(path), "error": str(exc)})
                continue
            files.extend(_wav_item(candidate) for candidate in candidates)
        else:
            files.append(_wav_item(path))
    ok_count = sum(1 for item in files if item["ok"])
    error_count = len(files) - ok_count
    return {
        "ok": error_count == 0,
        "total": len(files),
        "ok_count": ok_count,
        "error_count": error_count,
        "summary": {"total": len(files), "ok": ok_count, "errors": error_count},
        "files": files,
    }


def impulse_from_wav(path: str | Path) -> tuple[bytes, dict[str, Any]]:
    """Turn a 48 kHz WAV into the 8192-byte impulse the pedal stores (see module doc)."""
    head, peak, info = _validated_wav(Path(path))
    scale = PEAK / peak
    impulse = struct.pack(f"<{SAMPLES}f", *(s * scale for s in reversed(head)))
    return impulse, info


class IrPedal:
    """MG-50Li ports that send only user IR name reads and, for the one slot given,
    the upload messages built by :func:`upload_messages`."""

    def __init__(
        self, write_slot: int | None = None, timeout: float = 3.0, _rtmidi_module: Any = None
    ) -> None:
        from .mg50_protocol import _Pedal

        self._ports = _Pedal(timeout=timeout, _rtmidi_module=_rtmidi_module)
        self.timeout = timeout
        self.write_slot = write_slot

    def __enter__(self) -> Self:
        self._ports.__enter__()
        return self

    def __exit__(self, *_: object) -> None:
        self._ports.close()

    def _allowed(self, data: bytes) -> bool:
        info = parse_ir_message(data)
        if info and info["op"] == 0x00 and info.get("part") == PART_NAME_READ:
            return True
        if self.write_slot is None:
            return False
        if info and info["op"] == 0x01 and info.get("slot") == self.write_slot:
            return info["part"] in (PART_IMPULSE, PART_NAME_WRITE)
        return data in {
            frame_message(FRAME_BEGIN),
            frame_message(FRAME_END),
            frame_message(frame_loaded(self.write_slot)),
        }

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
            info = parse_ir_message(data)
            return bool(
                info
                and info["op"] == 0x02
                and info.get("slot") == slot
                and info.get("part") == PART_NAME_READ
            )

        reply = parse_ir_message(self._wait(match, f"name read of {slot_label(slot)}"))
        return decode_name_record(reply["data"])

    def upload(self, slot: int, impulse: bytes, name: str) -> None:
        if slot != self.write_slot:
            raise AssertionError("upload slot differs from the one this connection allows")
        self._drain()
        for message in upload_messages(slot, impulse, name):
            self._send(message)
            if message[5] == FRAME_CMD:

                def match(data: bytes) -> bool:
                    return data[:7] == HEADER + bytes([FRAME_CMD, 0x03])
            else:
                sent = parse_ir_message(message)

                def match(data: bytes, sent: dict = sent) -> bool:
                    info = parse_ir_message(data)
                    return bool(
                        info
                        and info["op"] == 0x03
                        and (info.get("slot"), info.get("part"), info.get("offset"))
                        == (sent["slot"], sent["part"], sent["offset"])
                    )

            self._wait(match, message[:20].hex(" "))

    def end_upload(self) -> None:
        """Send the closing frame (cmd 75 ``... 0B``) without waiting, after a failed upload."""
        if self.write_slot is None:
            raise AssertionError("no upload slot on this connection")
        self._send(frame_message(FRAME_END))
