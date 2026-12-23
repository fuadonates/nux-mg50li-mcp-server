"""Extra offline coverage: malformed inputs, backup edges, capture formats, rollbacks.

Everything here uses tmp_path, in-memory bytes, fakes or monkeypatch. No test opens a
MIDI port or touches the pedal.
"""

from __future__ import annotations

import base64
import gzip
import io
import json
import struct
import zipfile
import zlib
from pathlib import Path

import pytest

from nux_mg50_mcp.midi import auto_backup, capture, preset_builder, preset_file

REQUEST = bytes.fromhex("F0 43 58 70 0C 00 05 00 00 00 00 00 00 00 F7")
REPLY = bytes.fromhex("F0 43 58 70 0C 02 05 00 11 22 33 F7")


# --- midi/preset_file.py branches -------------------------------------------------


def test_inspect_file_reads_zip_entries_and_stops_describing_past_depth_two(tmp_path):
    deep = gzip.compress(b"deep payload " * 8)
    inner_buffer = io.BytesIO()
    with zipfile.ZipFile(inner_buffer, "w") as inner:
        inner.writestr("deep.gz", deep)
    outer_buffer = io.BytesIO()
    with zipfile.ZipFile(outer_buffer, "w") as outer:
        outer.writestr("readme.txt", b"MURO FUZZ\x00")
        outer.writestr("inner.zip", inner_buffer.getvalue())
    file = tmp_path / "pack.mg50Preset"
    file.write_bytes(outer_buffer.getvalue())

    info = preset_file.inspect_file(file)
    assert info["container"] == "zip"
    entries = {entry["name"]: entry for entry in info["entries"]}
    assert entries["readme.txt"]["container"] == "binary"
    assert "MURO FUZZ" in entries["readme.txt"]["strings"]
    nested_zip = entries["inner.zip"]
    assert nested_zip["container"] == "zip"
    gzip_entry = nested_zip["entries"][0]
    assert gzip_entry["name"] == "deep.gz" and gzip_entry["container"] == "gzip"
    # depth 3 returns only the basic info dict, with no container/strings keys
    at_limit = gzip_entry["inner"]
    assert "container" not in at_limit and "strings" not in at_limit
    assert at_limit["size"] == len(b"deep payload " * 8)
    assert at_limit["head_hex"] == (b"deep payload " * 8)[:32].hex(" ").upper()


def test_inspect_file_reads_gzip_zlib_and_recovers_from_bad_zlib(tmp_path):
    gz = tmp_path / "a.gz"
    payload = b"MURO FUZZ\x00 loud"
    gz.write_bytes(gzip.compress(payload))
    info = preset_file.inspect_file(gz)
    assert info["container"] == "gzip"
    assert info["inner"]["container"] == "binary" and info["inner"]["size"] == len(payload)
    assert "MURO FUZZ" in info["inner"]["strings"]

    zl = tmp_path / "z.zlib"
    zl.write_bytes(zlib.compress(b'{"amp": "Twin Rvb"}'))
    zinfo = preset_file.inspect_file(zl)
    assert zinfo["container"] == "zlib"
    assert zinfo["inner"]["container"] == "json"
    assert zinfo["inner"]["json_shape"] == {"amp": "str"}

    # Starts with 0x78 (the zlib marker) but is not valid zlib: falls through to binary.
    bad = tmp_path / "bad.deflate"
    bad.write_bytes(b"\x78not-zlib")
    binfo = preset_file.inspect_file(bad)
    assert binfo["container"] == "binary"
    assert "inner" not in binfo
    assert "xnot-zlib" in binfo["strings"]


def test_inspect_file_json_shapes_lists_dicts_scalars_and_depth(tmp_path):
    document = {
        "a": 1,
        "b": [True, {"c": [1, 2]}],
        "d": [],
        "e": None,
        "f": 1.5,
        "nested": {"l2": {"l3": {"l4": {"l5": 1}}}},
        "big": {f"k{i}": i for i in range(30)},
    }
    file = tmp_path / "doc.json"
    file.write_bytes(b"  " + json.dumps(document).encode() + b"\n")
    info = preset_file.inspect_file(file)
    assert info["container"] == "json"
    shape = info["json_shape"]
    assert shape["a"] == "int" and shape["e"] == "NoneType" and shape["f"] == "float"
    assert shape["b"] == ["len=2", "bool"]
    assert shape["d"] == []
    assert shape["nested"]["l2"]["l3"]["l4"] == "dict"
    assert len(shape["big"]) == 25 and "k0" in shape["big"] and "k24" in shape["big"]
    assert "k25" not in shape["big"]

    # Starts like JSON but is not valid JSON: falls through to binary.
    broken = tmp_path / "broken.json"
    broken.write_bytes(b'{"a": ')
    binfo = preset_file.inspect_file(broken)
    assert binfo["container"] == "binary"
    assert any(text.startswith('{"a":') for text in binfo["strings"])


def test_inspect_file_base64_sqlite_empty_and_binary_strings(tmp_path):
    raw = b"MURO FUZZ\x00\x01 binary payload"
    b64 = tmp_path / "wrapped.b64"
    b64.write_bytes(base64.b64encode(raw))
    info = preset_file.inspect_file(b64)
    assert info["container"] == "base64"
    assert info["inner"]["container"] == "binary"
    assert info["inner"]["size"] == len(raw) and "MURO FUZZ" in info["inner"]["strings"]

    # Base64 alphabet but invalid length: b64decode raises ValueError and it stays binary.
    invalid = tmp_path / "invalid.b64"
    invalid.write_bytes(b"abcde")
    bad = preset_file.inspect_file(invalid)
    assert bad["container"] == "binary" and "inner" not in bad

    sqlite = tmp_path / "db.sqlite"
    sqlite.write_bytes(b"SQLite format 3\x00" + bytes(64))
    assert preset_file.inspect_file(sqlite)["container"] == "sqlite"

    empty = tmp_path / "empty.mg50Preset"
    empty.write_bytes(b"")
    einfo = preset_file.inspect_file(empty)
    assert einfo["container"] == "binary"
    assert einfo["size"] == 0 and einfo["entropy_bits_per_byte"] == 0.0
    assert einfo["head_hex"] == "" and einfo["strings"] == []
    assert einfo["f0_count"] == 0 and einfo["high_bit_ratio"] == 0.0
    assert len(einfo["sha256"]) == 64

    many = tmp_path / "many.bin"
    many.write_bytes(b"\x00".join(f"WORD{i:02d}".encode() for i in range(85)) + b"\xff" * 2)
    minfo = preset_file.inspect_file(many)
    assert len(minfo["strings"]) == 80  # capped at 80 strings
    assert minfo["strings"][0] == "WORD00" and minfo["strings"][-1] == "WORD79"
    assert 0 < minfo["high_bit_ratio"] < 1


def test_inspect_file_truncated_archives_raise_standard_errors(tmp_path):
    """Characterizes today's behavior: corrupt PK/gzip headers are not swallowed."""
    zip_like = tmp_path / "bad.zip"
    zip_like.write_bytes(b"PK\x03\x04broken")
    with pytest.raises(zipfile.BadZipFile):
        preset_file.inspect_file(zip_like)
    gz_like = tmp_path / "bad.gz"
    gz_like.write_bytes(b"\x1f\x8bnotgzip")
    with pytest.raises((EOFError, gzip.BadGzipFile, zlib.error)):
        preset_file.inspect_file(gz_like)
    with pytest.raises(FileNotFoundError):
        preset_file.inspect_file(tmp_path / "missing.mg50Preset")


def test_backup_list_and_show_reject_invalid_and_warn_on_truncated_exports(tmp_path):
    from nux_mg50_mcp.midi import backup

    header = backup.MAGIC + bytes(68 - len(backup.MAGIC))
    no_blocks = tmp_path / "empty.mg50AllPreset"
    no_blocks.write_bytes(header + bytes(50))
    for call in (backup.describe_backup, lambda path: backup.preset_detail(path, "01A")):
        with pytest.raises(ValueError, match="no PRE_E preset blocks"):
            call(no_blocks)

    truncated = tmp_path / "truncated.mg50AllPreset"
    truncated.write_bytes(header + backup.BLOCK_TAG + bytes(700))
    listed = backup.describe_backup(truncated)
    assert listed["blocks"] == 1 and listed["size"] == 773
    assert any("expected 297 blocks, found 1" in warning for warning in listed["warnings"])

    shown = backup.preset_detail(truncated, "01A")
    assert shown["size"] == 705
    assert any("block is 705 bytes, expected 1169" in warning for warning in shown["warnings"])
    assert any(
        "presetV None is not the verified layout" in warning for warning in shown["warnings"]
    )


# --- midi/auto_backup.py branches -------------------------------------------------


SCENE = 343


def _scene(name: str, amp_gain: int = 40, dly_on: int = 1, extra=None) -> str:
    data = bytearray(SCENE)
    data[0:18] = bytes([1, 4, 4, 0, 0, amp_gain, 30, 37, 32]) + bytes(9)  # Twin Rvb
    data[18:36] = bytes([dly_on, 7, 3, 40, 30, 20, 6]) + bytes(11)  # Tape Echo
    data[308] = 15
    for offset, value in (extra or {}).items():
        data[offset] = value
    data[318 : 318 + len(name)] = name.encode()
    return data.hex()


def _slot(name: str, **kw) -> dict:
    return {"name": name, "scene_bytes": {str(n): _scene(name, **kw) for n in (1, 2, 3)}}


def test_chain_change_covers_removals_plural_verbs_and_full_fallback():
    tw = {"block": "AMP", "model": "Twin Rvb"}
    ng = {"block": "NG", "model": "Noise Gate"}
    md = {"block": "MOD", "model": "Phaser"}
    eq = {"block": "EQ", "model": "6-Band EQ"}
    rvb = {"block": "RVB", "model": "Hall"}
    assert auto_backup._chain_change([tw, ng], [tw]) == "se quitó NG Noise Gate"
    assert auto_backup._chain_change([tw, ng, md], [tw]) == (
        "se quitaron NG Noise Gate, MOD Phaser"
    )
    assert auto_backup._chain_change([tw], [tw, ng, md]) == (
        "se agregaron NG Noise Gate, MOD Phaser"
    )
    assert auto_backup._chain_change([tw, ng], [tw, md]) == (
        "se agregó MOD Phaser; se quitó NG Noise Gate"
    )
    # More than 3 changes and duplicates fall back to the complete chain before/after.
    assert auto_backup._chain_change([tw], [ng, md, eq, rvb]) == (
        "AMP Twin Rvb -> NG Noise Gate, MOD Phaser, EQ 6-Band EQ, RVB Hall"
    )
    assert auto_backup._chain_change([tw, tw], [tw]) == (
        "AMP Twin Rvb, AMP Twin Rvb -> AMP Twin Rvb"
    )
    assert auto_backup._chain_change([], []) == "vacía -> vacía"


def test_merge_scenes_keeps_lines_without_scene_prefix():
    assert auto_backup._merge_scenes(["linea suelta", "linea suelta", "escena 1, x"]) == [
        "linea suelta",
        "escena 1, x",
    ]
    assert auto_backup._merge_scenes(["escena 2, x", "escena 1, x"]) == [
        "escenas 2 y 1, x",
    ]


def test_slot_changes_reports_renames_assignments_and_raw_bytes():
    before = _slot("VIEJO", extra={316: 16})  # CTRL footswitch = TAP
    after = _slot("NUEVO", extra={308: 7, 316: 17})  # EXP -> DLY, CTRL = SCENE
    lines = auto_backup.slot_changes("90A", before, after)
    assert lines[0] == "nombre: VIEJO -> NUEVO"
    assert any(line.startswith("CTRL: TAP -> SCENE") for line in lines)
    assert any(line.startswith("EXP: nada -> DLY") for line in lines)

    # Unknown model: changed bytes are reported through params_raw.
    raw_before = _slot("RARO", amp_gain=40, extra={2: 200})
    raw_after = _slot("RARO", amp_gain=50, extra={2: 200})
    raw_lines = auto_backup.slot_changes("90A", raw_before, raw_after)
    assert len(raw_lines) == 1
    assert raw_lines[0].startswith("escenas 1, 2 y 3, AMP: bytes [")
    assert "40" in raw_lines[0] and "50" in raw_lines[0]

    # Only an ignored byte (342) changes: the reader cannot name it.
    quiet_before = _slot("IGUAL")
    quiet_after = json.loads(json.dumps(quiet_before))
    for n in ("1", "2", "3"):
        changed = bytearray(bytes.fromhex(quiet_after["scene_bytes"][n]))
        changed[342] = 50
        quiet_after["scene_bytes"][n] = changed.hex()
    assert auto_backup.slot_changes("90A", quiet_before, quiet_after) == [
        "cambiaron bytes que el lector no nombra"
    ]


def test_slot_changes_truncates_to_max_lines(monkeypatch):
    monkeypatch.setattr(auto_backup, "MAX_LINES_PER_SLOT", 2)
    before = _slot("UNO")
    after = _slot("DOS", amp_gain=45, dly_on=0)
    lines = auto_backup.slot_changes("90A", before, after)
    assert len(lines) == 3
    assert lines[0] == "nombre: UNO -> DOS"
    assert lines[-1] == "... y 1 más"


def test_report_incomplete_and_compare_error_messages():
    base = {
        "file": "full_b.json",
        "slots_read": 1,
        "used": 1,
        "empty": 0,
        "complete": False,
        "error": "stopped after 1 slots: timeout",
        "compared_with": None,
        "changed": [],
    }
    text = auto_backup.report(base)
    assert "Ojo: respaldo incompleto (stopped after 1 slots: timeout)." in text
    assert "Primer respaldo completo: no hay con qué comparar." in text

    uncomparable = {
        **base,
        "complete": True,
        "compared_with": "full_a.json",
        "changed": None,
        "compare_error": "previous backup is unreadable",
    }
    text = auto_backup.report(uncomparable)
    assert "Comparado con: `full_a.json`." in text
    assert "No se pudo comparar: previous backup is unreadable" in text


def test_report_catches_unreadable_slot_details(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    for name in ("full_a.json", "full_b.json"):
        (tmp_path / name).write_text(
            json.dumps({"kind": "full", "complete": True, "slots": {}}), encoding="utf-8"
        )
    result = {
        "file": "full_b.json",
        "slots_read": 1,
        "used": 1,
        "empty": 0,
        "complete": True,
        "compared_with": "full_a.json",
        "changed": [{"slot": "90A", "name_b": "NUEVO"}],
    }
    text = auto_backup.report(result)
    assert "## 1 slots cambiaron" in text
    assert "### 90A NUEVO" in text
    assert "- no se pudo leer el detalle (" in text


def test_run_once_records_daily_report_failure(tmp_path, monkeypatch):
    from nux_mg50_mcp.midi import backup_report, pedal_tools

    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    monkeypatch.setattr(pedal_tools, "_check_ports", lambda: None)
    monkeypatch.setattr(
        pedal_tools,
        "backup_and_compare",
        lambda _rtmidi_module=None: {
            "file": "full_x.json",
            "slots_read": 0,
            "used": 0,
            "empty": 0,
            "complete": True,
            "compared_with": None,
            "changed": [],
        },
    )

    def broken_report(folder):
        raise RuntimeError("report boom")

    monkeypatch.setattr(backup_report, "write_report", broken_report)
    out = auto_backup.run_once()
    assert out["daily_report_error"] == "report boom"
    assert "daily_report" not in out
    assert Path(out["report"]).is_file()
    assert "Primer respaldo completo" in Path(out["report"]).read_text(encoding="utf-8")


def test_pedal_present_checks_both_ports_and_swallows_driver_errors(monkeypatch):
    from nux_mg50_mcp.midi import ports

    monkeypatch.setattr(ports, "list_ports", dict)
    assert auto_backup.pedal_present() is False
    monkeypatch.setattr(ports, "list_ports", lambda: {"nux_input": "MG-50 IN"})
    assert auto_backup.pedal_present() is False
    monkeypatch.setattr(ports, "list_ports", lambda: {"nux_output": "MG-50 OUT"})
    assert auto_backup.pedal_present() is False
    monkeypatch.setattr(
        ports, "list_ports", lambda: {"nux_input": "MG-50 IN", "nux_output": "MG-50 OUT"}
    )
    assert auto_backup.pedal_present() is True

    def boom():
        raise RuntimeError("driver hiccup")

    monkeypatch.setattr(ports, "list_ports", boom)
    assert auto_backup.pedal_present() is False


def test_watch_treats_present_error_as_unplugged_and_logs_unknown_changed_count():
    calls = {"n": 0}

    def present():
        calls["n"] += 1
        if calls["n"] == 1:
            return True
        raise RuntimeError("driver hiccup")

    logs: list[str] = []
    sleeps: list[float] = []
    auto_backup.watch(
        interval=3.0,
        settle=1.0,
        log=logs.append,
        _present=present,
        _run=lambda: {
            "file": "full_x.json",
            "changed": None,
            "report": "cambios.md",
            "complete": True,
        },
        _sleep=sleeps.append,
        _max_polls=2,
    )
    assert logs == [
        "respaldo full_x.json: ? slots cambiaron; cambios.md",
        "pedalera desconectada",
    ]
    # settle before the backup, interval after each of the two polls
    assert sleeps == [1.0, 3.0, 3.0]


def test_log_to_appends_timestamped_lines(tmp_path):
    path = tmp_path / "auto_respaldo.log"
    log = auto_backup.log_to(path)
    log("vigilando la pedalera")
    log("segunda línea")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0].endswith(" vigilando la pedalera")
    assert lines[1].endswith(" segunda línea")
    for line in lines:
        assert len(line) == 19 + 1 + len(line.split(" ", 2)[2])
        assert line[4] == "-" and line[7] == "-" and line[10] == " "
        assert line[13] == ":" and line[16] == ":"


# --- midi/capture.py branches -----------------------------------------------------


def _to_usb_midi(midi: bytes) -> bytes:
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


def _usbpcap_packet(endpoint: int, info: int, data: bytes, device: int = 5) -> bytes:
    header = struct.pack("<HQIHBHHBBI", 27, 1, 0, 0x09, info, 1, device, endpoint, 3, len(data))
    return header + data


def _block(kind: int, body: bytes) -> bytes:
    body += b"\0" * (-len(body) % 4)
    length = len(body) + 12
    return struct.pack("<II", kind, length) + body + struct.pack("<I", length)


def _pcapng(
    packets: list[bytes],
    *,
    linktype: int = 249,
    tsresol: int | None = None,
    units: int | None = None,
    iface: int = 0,
) -> bytes:
    out = _block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    options = b""
    if tsresol is not None:
        options = struct.pack("<HH", 9, 1) + bytes([tsresol, 0, 0, 0])
        options += struct.pack("<HH", 0, 0)
    out += _block(1, struct.pack("<HHI", linktype, 0, 65535) + options)
    for n, packet in enumerate(packets):
        ts = units if units is not None else 1_000_000 * n
        body = struct.pack("<IIIII", iface, ts >> 32, ts & 0xFFFFFFFF, len(packet), len(packet))
        out += _block(6, body + packet)
    return out


def _classic_pcap(
    records: list[tuple[float, bytes]],
    *,
    magic: bytes,
    endian: str,
    nano: bool = False,
    linktype: int = 249,
) -> bytes:
    raw = magic + struct.pack(endian + "HHIIII", 2, 4, 0, 0, 65536, linktype)
    for seconds, packet in records:
        whole = int(seconds)
        frac = round((seconds - whole) * (1e9 if nano else 1e6))
        raw += struct.pack(endian + "IIII", whole, frac, len(packet), len(packet)) + packet
    return raw


@pytest.mark.parametrize(
    ("magic", "endian", "nano"),
    [
        (b"\xd4\xc3\xb2\xa1", "<", False),
        (b"\xa1\xb2\xc3\xd4", ">", False),
        (b"\x4d\x3c\xb2\xa1", "<", True),
        (b"\xa1\xb2\x3c\x4d", ">", True),
    ],
)
def test_classic_pcap_variants_decode_usb_midi_and_timestamps(tmp_path, magic, endian, nano):
    path = tmp_path / "classic.pcap"
    records = [
        (1.25, _usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST))),
        (1.5, _usbpcap_packet(0x81, 1, _to_usb_midi(REPLY))),
    ]
    path.write_bytes(_classic_pcap(records, magic=magic, endian=endian, nano=nano))
    transfers = capture.read_usb_transfers(path)
    assert [t.direction for t in transfers] == ["to_device", "from_device"]
    assert transfers[0].timestamp == pytest.approx(1.25, abs=1e-6)
    assert transfers[1].timestamp == pytest.approx(1.5, abs=1e-6)
    result = capture.extract_midi(path)
    assert result["selected"] == {"bus": 1, "device": 5}
    assert [m.data for m in result["messages"]] == [REQUEST, REPLY]


def test_classic_pcap_ignores_other_linktypes_and_nonexistent_magic(tmp_path):
    path = tmp_path / "other.pcap"
    record = [(1.0, _usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST)))]
    path.write_bytes(_classic_pcap(record, magic=b"\xd4\xc3\xb2\xa1", endian="<", linktype=1))
    assert capture.read_usb_transfers(path) == []
    fake = tmp_path / "fake.pcap"
    fake.write_bytes(b"NOTP" + bytes(30))
    with pytest.raises(ValueError, match="not a pcap/pcapng file"):
        capture.read_usb_transfers(fake)
    (tmp_path / "empty.pcap").write_bytes(b"")
    with pytest.raises(ValueError, match="not a pcap/pcapng file"):
        capture.read_usb_transfers(tmp_path / "empty.pcap")


@pytest.mark.parametrize(
    ("tsresol", "units", "expected"),
    [
        (9, 1_000_000_123, 1.000000123),  # decimal nanoseconds (10^-9 s)
        (0x80 | 10, 1024, 1.0),  # binary 2^-10 s
    ],
)
def test_pcapng_honours_if_tsresol_option(tmp_path, tsresol, units, expected):
    path = tmp_path / "res.pcapng"
    path.write_bytes(
        _pcapng(
            [_usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST))],
            tsresol=tsresol,
            units=units,
        )
    )
    transfers = capture.read_usb_transfers(path)
    assert len(transfers) == 1
    assert transfers[0].timestamp == pytest.approx(expected, rel=1e-9)
    assert transfers[0].data == _to_usb_midi(REQUEST)


def test_pcapng_malformed_short_block_and_unknown_interface_are_ignored(tmp_path):
    path = tmp_path / "short.pcapng"
    # A valid section + interface, then a block whose declared length is below 12.
    path.write_bytes(_pcapng([]) + struct.pack("<II", 6, 8) + bytes(4))
    assert capture.read_usb_transfers(path) == []

    unknown_iface = tmp_path / "iface.pcapng"
    unknown_iface.write_bytes(_pcapng([_usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST))], iface=5))
    assert capture.read_usb_transfers(unknown_iface) == []


def test_pcapng_skips_short_packets_and_wrong_direction_completions(tmp_path):
    path = tmp_path / "filtered.pcapng"
    good = _usbpcap_packet(0x81, 1, _to_usb_midi(REPLY))
    packets = [
        b"\x00" * 20,  # shorter than the 27-byte USBPcap header
        _usbpcap_packet(0x02, 1, _to_usb_midi(REQUEST)),  # OUT completion: wrong direction
        _usbpcap_packet(0x81, 0, _to_usb_midi(REPLY)),  # IN request: wrong direction
        good,
    ]
    path.write_bytes(_pcapng(packets))
    transfers = capture.read_usb_transfers(path)
    assert [t.data for t in transfers] == [good[27:]]
    assert [t.direction for t in transfers] == ["from_device"]

    other_linktype = tmp_path / "eth.pcapng"
    other_linktype.write_bytes(_pcapng([good], linktype=1))
    assert capture.read_usb_transfers(other_linktype) == []


def test_extract_midi_reports_no_traffic_and_unknown_devices(tmp_path):
    no_midi = tmp_path / "nomidi.pcapng"
    packets = [
        _usbpcap_packet(0x02, 0, b"\x02\xb0\x07"),  # 3 bytes: not 4-byte aligned
        _usbpcap_packet(0x02, 0, b"\x01\xb0\x07\x64"),  # CIN 1 is not USB-MIDI data
        _usbpcap_packet(0x02, 0, b"\x00\xf0\xf7\x00"),  # CIN 0 with non-zero bytes
    ]
    no_midi.write_bytes(_pcapng(packets))
    assert capture.read_usb_transfers(no_midi)  # transfers exist; none looks like MIDI
    assert capture.extract_midi(no_midi) == {
        "devices": [],
        "messages": [],
        "note": "No USB-MIDI bulk traffic found.",
    }

    mixed = tmp_path / "mixed.pcapng"
    packets = [
        _usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST), device=5),
        _usbpcap_packet(0x02, 0, b"\x02\xb0\x07"),  # same device, not MIDI: skipped
        _usbpcap_packet(0x02, 0, _to_usb_midi(REQUEST), device=5),
        _usbpcap_packet(0x81, 1, _to_usb_midi(REPLY), device=6),
    ]
    mixed.write_bytes(_pcapng(packets))
    result = capture.extract_midi(mixed)
    assert result["selected"] == {"bus": 1, "device": 5}
    assert [m.data for m in result["messages"]] == [REQUEST, REQUEST]
    assert {(d["device"], d["midi_transfers"]) for d in result["devices"]} == {(5, 2), (6, 1)}
    only_six = capture.extract_midi(mixed, device=6)
    assert only_six["selected"] == {"bus": 1, "device": 6}
    assert [m.data for m in only_six["messages"]] == [REPLY]
    with pytest.raises(ValueError, match="device 99 has no USB-MIDI traffic"):
        capture.extract_midi(mixed, device=99)


# --- preset_builder._write_verified rollback and read-back branches ---------------


def _scenes(fill: int) -> dict[int, bytes]:
    return {n: bytes([fill]) * 343 for n in (1, 2, 3)}


class ScriptedPedal:
    """write_scenes/read_scenes pop scripted results or raise scripted exceptions."""

    def __init__(self, writes=(), reads=()):
        self.writes = list(writes)
        self.reads = list(reads)
        self.allow_writes_to: int | None = 123  # sentinel: must be cleared by the code

    def write_scenes(self, index: int, scenes: dict[int, bytes]) -> None:
        effect = self.writes.pop(0)
        if isinstance(effect, BaseException):
            raise effect

    def read_scenes(self, index: int) -> dict[int, bytes]:
        effect = self.reads.pop(0)
        if isinstance(effect, BaseException):
            raise effect
        return effect


def test_write_verified_reports_restore_read_back_mismatch(tmp_path):
    before, after = _scenes(1), _scenes(2)
    write_error = RuntimeError("new write failed")
    pedal = ScriptedPedal(writes=[write_error, None], reads=[_scenes(9)])
    backup = tmp_path / "before.json"
    with pytest.raises(RuntimeError) as caught:
        preset_builder._write_verified(pedal, 272, before, after, backup)
    message = str(caught.value)
    assert "Writing 91C failed (new write failed)" in message
    assert "the previous preset was written back but reads back different" in message
    assert str(backup) in message
    assert caught.value.__cause__ is write_error
    assert pedal.allow_writes_to is None
    assert backup.is_file()


def test_write_verified_reports_restore_step_failure_and_keeps_cause(tmp_path):
    before, after = _scenes(1), _scenes(2)
    write_error = RuntimeError("new write failed")
    restore_error = RuntimeError("restore write failed")
    pedal = ScriptedPedal(writes=[write_error, restore_error], reads=[])
    with pytest.raises(RuntimeError) as caught:
        preset_builder._write_verified(pedal, 272, before, after, tmp_path / "before.json")
    message = str(caught.value)
    assert "the slot may hold a partial preset; check it before using it" in message
    assert "(restore step failed: restore write failed)" in message
    assert caught.value.__cause__ is write_error
    assert pedal.allow_writes_to is None


def test_write_verified_reports_restore_verification_read_error(tmp_path):
    before, after = _scenes(1), _scenes(2)
    write_error = RuntimeError("new write failed")
    read_error = RuntimeError("restore read failed")
    pedal = ScriptedPedal(writes=[write_error, None], reads=[read_error])
    with pytest.raises(RuntimeError) as caught:
        preset_builder._write_verified(pedal, 272, before, after, tmp_path / "before.json")
    message = str(caught.value)
    assert "the previous preset was written back but could not be read to verify it" in message
    assert "(restore step failed: restore read failed)" in message
    assert caught.value.__cause__ is write_error
    assert pedal.allow_writes_to is None


def test_write_verified_reports_read_back_failure_after_writing(tmp_path):
    before, after = _scenes(1), _scenes(2)
    read_error = RuntimeError("read back failed")
    pedal = ScriptedPedal(writes=[None], reads=[read_error])
    backup = tmp_path / "before.json"
    with pytest.raises(RuntimeError) as caught:
        preset_builder._write_verified(pedal, 272, before, after, backup)
    message = str(caught.value)
    assert "91C was written but could not be read back to verify it (read back failed)" in message
    assert str(backup) in message
    assert caught.value.__cause__ is read_error
    assert pedal.allow_writes_to is None
    assert backup.is_file()


def test_write_verified_success_returns_read_back_scenes_and_refuses_existing_backup(tmp_path):
    before, after = _scenes(1), _scenes(2)
    pedal = ScriptedPedal(writes=[None], reads=[after])
    backup = tmp_path / "before.json"
    assert preset_builder._write_verified(pedal, 272, before, after, backup) == after
    assert pedal.allow_writes_to is None
    saved = json.loads(backup.read_text(encoding="utf-8"))
    assert saved["slot"] == "91C" and saved["scene_bytes"]["1"] == before[1].hex()

    untouched = ScriptedPedal()
    with pytest.raises(FileExistsError):
        preset_builder._write_verified(untouched, 272, before, after, backup)
    assert untouched.allow_writes_to == 123 and untouched.writes == []
