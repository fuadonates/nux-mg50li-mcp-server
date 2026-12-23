import json
import struct
from pathlib import Path

import pytest

from nux_mg50_mcp.midi import pedal_tools, ports, user_ir
from nux_mg50_mcp.midi.mg50_protocol import HEADER, pack7


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)


def _wav(path, samples, rate=48000, bits=24):
    width = bits // 8
    data = b"".join(
        round(s * ((1 << (bits - 1)) - 1)).to_bytes(width, "little", signed=True) for s in samples
    )
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * width, width, bits)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data"
    body += struct.pack("<I", len(data)) + data
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return path


def _wav_format(path, samples, rate=48000, bits=16, tag=1, channels=1):
    width = bits // 8
    if tag == 3:
        data = b"".join(struct.pack("<f", s) for s in samples)
    else:
        data = b"".join(
            round(s * ((1 << (bits - 1)) - 1)).to_bytes(width, "little", signed=True)
            for s in samples
        )
    align = channels * width
    fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * align, align, bits)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data"
    body += struct.pack("<I", len(data)) + data
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return path


# Two messages NUX Audio sent while loading U62 (respaldo/mapeo/usb_capture_04_ir.pcap)
CAPTURED_NAME = bytes.fromhex(
    "f0 00 21 7a 70 57 01 01 00 0c 00 00 00 00 00 00 48 00 00 00 20 00 00 00 00 3c 2a "
    "74 4b 10 39 69 68 05 62 66 2d 5a 31 6f 64 44 11 03 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 00 f7"
)


def test_messages_match_capture_framing():
    impulse = bytes(user_ir.IMPULSE_BYTES)
    msgs = user_ir.upload_messages(1, impulse, "OE_BritAlnico212")
    assert msgs[0].hex(" ") == "f0 00 21 7a 70 75 01 00 00 5b 64 0a f7"
    assert msgs[-2].hex(" ") == "f0 00 21 7a 70 75 01 00 00 5b 64 14 01 01 f7"
    assert msgs[-1].hex(" ") == "f0 00 21 7a 70 75 01 00 00 5b 64 0b f7"
    assert len(msgs) == 1 + 61 + 1 + 2
    first = user_ir.parse_ir_message(msgs[1])
    assert (first["slot"], first["part"], first["offset"], first["total"]) == (1, 1, 0, 8192)
    last = user_ir.parse_ir_message(msgs[61])
    assert (last["offset"], len(last["data"])) == (0x1FE0, 32)


def test_name_message_matches_capture():
    msgs = user_ir.upload_messages(1, bytes(8192), "OE_BritAlnico212")
    assert msgs[-3] == CAPTURED_NAME


def test_impulse_is_reversed_and_peak_normalized(tmp_path):
    samples = [0.0, 0.5, -0.25] + [0.0] * 10
    impulse, info = user_ir.impulse_from_wav(_wav(tmp_path / "a.wav", samples))
    floats = struct.unpack("<2048f", impulse)
    assert floats[-2] == pytest.approx(user_ir.PEAK, rel=1e-5)  # 0.5 is the peak
    assert floats[-3] == pytest.approx(-user_ir.PEAK / 2, rel=1e-4)
    assert floats[0] == 0.0 and info["samples_in_file"] == 13


@pytest.mark.parametrize("bits,tag", [(16, 1), (24, 1), (32, 1), (32, 3)])
def test_wav_info_matches_impulse_info_for_pcm_and_float(tmp_path, bits, tag):
    samples = [0.0, 0.5, -0.25] + [0.0] * 10
    wav = _wav_format(tmp_path / f"a{bits}_{tag}.wav", samples, bits=bits, tag=tag)
    info = user_ir.wav_info(wav)
    impulse, full = user_ir.impulse_from_wav(wav)
    assert info == {"file": str(wav), **full}
    assert len(impulse) == user_ir.IMPULSE_BYTES
    assert info["sample_rate"] == 48000 and info["channels"] == 1
    assert info["samples_in_file"] == 13 and info["samples_used"] == 13
    assert info["milliseconds_used"] == 0.3
    assert info["peak_in_file"] == pytest.approx(0.5, abs=1e-6)


def test_wav_info_uses_first_channel_and_first_2048_frames(tmp_path):
    frames = [[0.4, 0.9]] + [[0.1, 0.8]] * 2499 + [[0.8, 0.8]]  # 2501 frames
    interleaved = [sample for frame in frames for sample in frame]
    wav = _wav_format(tmp_path / "stereo.wav", interleaved, bits=16, channels=2)
    info = user_ir.wav_info(wav)
    assert info["channels"] == 2 and info["channel_used"] == 1
    assert info["samples_in_file"] == 2501
    assert info["samples_used"] == 2048
    assert info["milliseconds_used"] == 42.7
    assert info["peak_in_file"] == pytest.approx(0.4, abs=1e-4)  # right channel and tail ignored
    assert info["warnings"] == [
        "the WAV has 2 channels; only the first (left) channel is used",
        "the WAV has 2501 frames; only the first 2048 (42.7 ms) are used",
    ]


def test_wav_info_warns_when_a_short_mono_file_is_zero_padded(tmp_path):
    wav = _wav(tmp_path / "short.wav", [0.0, 0.5, -0.25])
    info = user_ir.wav_info(wav)
    assert info["samples_in_file"] == 3 and info["samples_used"] == 3
    assert info["warnings"] == ["the WAV has 3 frames; it is zero-padded to 2048 for the pedal"]
    impulse, full = user_ir.impulse_from_wav(wav)
    assert len(impulse) == user_ir.IMPULSE_BYTES and info == {"file": str(wav), **full}


def test_wav_info_has_no_warnings_for_a_mono_exact_length_file(tmp_path):
    wav = _wav_format(tmp_path / "exact.wav", [0.5] * user_ir.SAMPLES)
    info = user_ir.wav_info(wav)
    assert info["samples_used"] == user_ir.SAMPLES and info["warnings"] == []


def test_wav_info_rejects_invalid_files_with_load_errors(tmp_path):
    tiny = tmp_path / "tiny.wav"
    tiny.write_bytes(b"RIFF")
    with pytest.raises(ValueError, match="not a WAV"):
        user_ir.wav_info(tiny)
    with pytest.raises(ValueError, match="WAV not found"):
        user_ir.wav_info(tmp_path / "nope.wav")
    no_data = tmp_path / "no_data.wav"
    no_data.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt " + struct.pack("<I", 16) + bytes(16))
    with pytest.raises(ValueError, match="fmt or data"):
        user_ir.wav_info(no_data)
    with pytest.raises(ValueError, match="48 kHz"):
        user_ir.wav_info(_wav_format(tmp_path / "44k.wav", [0.5], rate=44100))
    with pytest.raises(ValueError, match="silent"):
        user_ir.wav_info(_wav_format(tmp_path / "zero.wav", [0.0] * 8))
    with pytest.raises(ValueError, match="no samples"):
        user_ir.wav_info(_wav_format(tmp_path / "empty.wav", []))
    with pytest.raises(ValueError, match="unsupported WAV format"):
        user_ir.wav_info(_wav_format(tmp_path / "tag2.wav", [0.5], bits=16, tag=2))
    with pytest.raises(ValueError, match="NaN or infinite"):
        user_ir.wav_info(_wav_format(tmp_path / "nan.wav", [0.5, float("nan")], bits=32, tag=3))


def test_cli_ir_info_never_opens_midi(tmp_path, capsys, monkeypatch):
    from nux_mg50_mcp import cli
    from nux_mg50_mcp.midi import mg50_protocol

    def refuse(*args, **kwargs):
        raise AssertionError("ir-info must not touch MIDI or the pedal")

    monkeypatch.setattr(user_ir, "IrPedal", refuse)
    monkeypatch.setattr(ports, "nux_audio_running", refuse)
    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    wav = _wav(tmp_path / "local.wav", [0.0, 1.0, -0.5])
    assert cli.main(["ir-info", str(wav)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["file"] == str(wav)
    assert out["sample_rate"] == 48000 and out["channels"] == 1
    assert out["samples_used"] == 3 and out["milliseconds_used"] == 0.1
    assert out["peak_in_file"] == 1.0


def test_wav_info_on_local_origin_wav():
    path = (
        Path(__file__).resolve().parents[2]
        / "irs"
        / "cargados"
        / "OE_BritAlnico212_Medium_Mix_48k.wav"
    )
    if not path.is_file():
        pytest.skip("no local Origin WAV in irs/cargados")
    info = user_ir.wav_info(path)
    assert info["sample_rate"] == 48000 and info["channels"] == 1
    assert info["samples_used"] == 2048 and info["milliseconds_used"] == 42.7
    assert 0 < info["peak_in_file"] <= 1.0


def test_wav_info_batch_single_valid_file_matches_wav_info(tmp_path):
    wav = _wav_format(tmp_path / "solo.wav", [0.0, 0.5, -0.25] + [0.0] * 10, bits=24)
    info = user_ir.wav_info(wav)
    out = user_ir.wav_info_batch([str(wav)])
    assert out["ok"] is True
    assert out["total"] == 1 and out["ok_count"] == 1 and out["error_count"] == 0
    assert out["summary"] == {"total": 1, "ok": 1, "errors": 0}
    assert out["files"] == [{"ok": True, **info}]
    assert {k: v for k, v in out["files"][0].items() if k != "ok"} == info
    assert json.loads(json.dumps(out)) == out


def test_wav_info_batch_empty_and_folders_without_wavs_are_valid(tmp_path):
    empty = {
        "ok": True,
        "total": 0,
        "ok_count": 0,
        "error_count": 0,
        "summary": {"total": 0, "ok": 0, "errors": 0},
        "files": [],
    }
    assert user_ir.wav_info_batch([]) == empty
    folder = tmp_path / "sin_wavs"
    (folder / "sub").mkdir(parents=True)
    (folder / "notas.txt").write_text("no es un WAV")
    (folder / "sub" / "inner.wav").write_bytes(b"RIFF")  # nested, ignored without recursive
    assert user_ir.wav_info_batch([folder]) == empty
    assert user_ir.wav_info_batch([folder], recursive=True) == {
        **empty,
        "ok": False,
        "total": 1,
        "error_count": 1,
        "summary": {"total": 1, "ok": 0, "errors": 1},
        "files": [
            {
                "ok": False,
                "file": str(folder / "sub" / "inner.wav"),
                "error": "not a WAV file",
            }
        ],
    }


def test_wav_info_batch_folder_reports_good_and_bad_and_keeps_going(tmp_path):
    folder = tmp_path / "lote"
    folder.mkdir()
    good = _wav(folder / "b_good.wav", [0.0, 0.5, -0.25])
    bad_rate = _wav(folder / "a_rate.wav", [0.5], rate=44100)
    silent = _wav(folder / "c_silent.wav", [0.0] * 8)
    garbage = folder / "d_garbage.wav"
    garbage.write_bytes(b"RIFF")
    (folder / "notes.txt").write_text("not a WAV")
    missing = tmp_path / "missing.wav"
    out = user_ir.wav_info_batch([folder, missing])
    assert out["ok"] is False
    assert out["total"] == 5 and out["ok_count"] == 1 and out["error_count"] == 4
    assert out["summary"] == {"total": 5, "ok": 1, "errors": 4}
    assert [item["file"] for item in out["files"]] == [
        str(bad_rate),
        str(good),
        str(silent),
        str(garbage),
        str(missing),
    ]
    by_file = {item["file"]: item for item in out["files"]}
    assert by_file[str(good)] == {"ok": True, **user_ir.wav_info(good)}
    assert by_file[str(bad_rate)] == {
        "ok": False,
        "file": str(bad_rate),
        "error": "the WAV is 44100 Hz; the pedal runs at 48 kHz, use the 48 kHz version",
    }
    assert by_file[str(silent)]["ok"] is False
    assert "silent" in by_file[str(silent)]["error"]
    assert by_file[str(garbage)]["ok"] is False
    assert "not a WAV" in by_file[str(garbage)]["error"]
    assert by_file[str(missing)]["ok"] is False
    assert "WAV not found" in by_file[str(missing)]["error"]
    assert json.loads(json.dumps(out)) == out


def test_wav_info_batch_keeps_explicit_order_and_duplicates(tmp_path):
    z = _wav(tmp_path / "z.wav", [0.25])
    a = _wav(tmp_path / "a.wav", [0.5])
    folder = tmp_path / "par"
    folder.mkdir()
    inside = _wav(folder / "m.wav", [0.75])
    missing = tmp_path / "nope.wav"
    out = user_ir.wav_info_batch([z, a, z, missing, folder, folder, a])
    assert [item["file"] for item in out["files"]] == [
        str(z),
        str(a),
        str(z),
        str(missing),
        str(inside),
        str(inside),
        str(a),
    ]
    assert [item["ok"] for item in out["files"]] == [True, True, True, False, True, True, True]
    assert out["ok"] is False
    assert out["total"] == 7 and out["ok_count"] == 6 and out["error_count"] == 1
    assert out["summary"] == {"total": 7, "ok": 6, "errors": 1}


def test_wav_info_batch_folder_order_ignores_extension_case(tmp_path):
    folder = tmp_path / "mixta"
    folder.mkdir()
    for name, value in [("c.Wav", 0.25), ("B.WAV", 0.5), ("a.wav", 0.75)]:
        _wav(folder / name, [value])
    _wav(folder / "ignore.wave", [0.5])
    (folder / "readme.WAV.txt").write_text("not a WAV")
    (folder / "folder.wav").mkdir()  # a directory is not a WAV
    out = user_ir.wav_info_batch([folder])
    assert out["ok"] is True
    assert [Path(item["file"]).name for item in out["files"]] == ["a.wav", "B.WAV", "c.Wav"]
    assert [item["peak_in_file"] for item in out["files"]] == [0.75, 0.5, 0.25]
    again = user_ir.wav_info_batch([folder])
    assert again == out


def test_wav_info_batch_recursive_finds_nested_wavs_sorted(tmp_path):
    folder = tmp_path / "pack"
    (folder / "sub" / "deep").mkdir(parents=True)
    _wav(folder / "b.wav", [0.25])
    _wav(folder / "a.wav", [0.5])
    _wav(folder / "sub" / "c.wav", [0.75])
    _wav(folder / "sub" / "deep" / "d.WAV", [0.1])
    flat = user_ir.wav_info_batch([folder])
    assert flat["ok"] is True and flat["total"] == 2
    assert [Path(item["file"]).relative_to(folder).as_posix() for item in flat["files"]] == [
        "a.wav",
        "b.wav",
    ]
    deep = user_ir.wav_info_batch([folder], recursive=True)
    assert deep["ok"] is True and deep["total"] == 4 and deep["ok_count"] == 4
    assert [Path(item["file"]).relative_to(folder).as_posix() for item in deep["files"]] == [
        "a.wav",
        "b.wav",
        "sub/c.wav",
        "sub/deep/d.WAV",
    ]
    assert deep == user_ir.wav_info_batch([folder], recursive=True)


def test_wav_info_batch_never_opens_midi(tmp_path, monkeypatch):
    from nux_mg50_mcp.midi import mg50_protocol

    def refuse(*args, **kwargs):
        raise AssertionError("wav_info_batch must not touch MIDI or the pedal")

    monkeypatch.setattr(user_ir, "IrPedal", refuse)
    monkeypatch.setattr(ports, "nux_audio_running", refuse)
    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    folder = tmp_path / "offline"
    folder.mkdir()
    good = _wav(folder / "good.wav", [0.0, 1.0, -0.5])
    bad = _wav(folder / "bad.wav", [0.5], rate=44100)
    out = user_ir.wav_info_batch([folder, tmp_path / "missing.wav"])
    assert out["ok"] is False
    assert [(item["file"], item["ok"]) for item in out["files"]] == [
        (str(bad), False),
        (str(good), True),
        (str(tmp_path / "missing.wav"), False),
    ]
    assert out["files"][1]["sample_rate"] == 48000


def test_rejects_other_rates_and_bad_slots_and_names(tmp_path):
    with pytest.raises(ValueError, match="48 kHz"):
        user_ir.impulse_from_wav(_wav(tmp_path / "b.wav", [0.5], rate=44100))
    for bad in ("U60", "U121", "61A", 5):
        with pytest.raises(ValueError):
            user_ir.user_slot(bad)
    assert user_ir.user_slot("u62") == 1
    with pytest.raises(ValueError):
        user_ir.check_name("x" * 17)


class FakeIrPedal:
    """Answers cmd 57 name reads and acks uploads, keeping per-slot name records."""

    def __init__(self, names=None):
        self.names = dict(names or {})
        self.sent: list[bytes] = []
        self.queue: list[bytes] = []
        self.impulse = bytearray(8192)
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
        if data[5] == user_ir.FRAME_CMD:
            self.queue.append(HEADER + b"\x75\x03" + bytes(8) + b"\xf7")
            return
        info = user_ir.parse_ir_message(data)
        header = struct.pack("<BBHII", info["slot"], 0, info["part"], info["offset"], info["total"])
        if info["op"] == 0x00:
            name = self.names.get(info["slot"])
            record = (user_ir.name_record(name) if name else struct.pack("<I", 0) + b"-" * 8).ljust(
                36, b"\x00"
            )
            reply = struct.pack("<BBHII", info["slot"], 0, 4, 0, 36) + record
            self.queue.append(b"\xf0\x43\xf7")  # noise is skipped
            self.queue.append(HEADER + b"\x57\x02" + pack7(reply) + b"\xf7")
        elif info["part"] == 1:
            o = info["offset"]
            self.impulse[o : o + len(info["data"])] = info["data"][: 8192 - o]
            self.queue.append(HEADER + b"\x57\x03" + pack7(header) + b"\xf7")
        else:
            self.names[info["slot"]] = user_ir.decode_name_record(info["data"])["name"]
            self.queue.append(HEADER + b"\x57\x03" + pack7(header) + b"\xf7")


def test_load_into_empty_slot_and_list(tmp_path):
    fake = FakeIrPedal({0: "OE_BritAlnico212"})
    wav = _wav(tmp_path / "c.wav", [0.0, 1.0, -0.5])
    out = pedal_tools.load_user_ir(str(wav), "U62", "MI CAJA", _rtmidi_module=fake)
    assert out["verified"] is True and out["replaced"] is None
    assert out["preset_model_number"] == 61
    assert struct.unpack_from("<f", fake.impulse, 8192 - 8)[0] == pytest.approx(user_ir.PEAK)
    record = json.loads((tmp_path / "bk" / out["record"]).read_text())
    assert record["before"] == {"loaded": False, "name": None}
    listed = pedal_tools.list_user_irs(_rtmidi_module=fake)
    assert [s["slot"] for s in listed["loaded"]] == ["U61", "U62"]
    assert len(listed["empty"]) == 58


def test_occupied_slot_needs_expect_name(tmp_path):
    fake = FakeIrPedal({0: "OE_BritAlnico212"})
    wav = _wav(tmp_path / "d.wav", [1.0])
    with pytest.raises(ValueError, match="already holds"):
        pedal_tools.load_user_ir(str(wav), "U61", "NUEVO", _rtmidi_module=fake)
    assert not any(m[6] == 0x01 for m in fake.sent)  # nothing written
    out = pedal_tools.load_user_ir(
        str(wav), "U61", "NUEVO", expect_name="OE_BritAlnico212", _rtmidi_module=fake
    )
    assert out["verified"] is True and out["replaced"] == "OE_BritAlnico212"


def test_ir_pedal_refuses_other_slots_and_commands():
    fake = FakeIrPedal()
    with user_ir.IrPedal(write_slot=3, _rtmidi_module=fake) as pedal:
        with pytest.raises(AssertionError):
            pedal._send(user_ir.upload_messages(4, bytes(8192), "X")[1])
        with pytest.raises(AssertionError):
            pedal._send(user_ir.frame_message(user_ir.frame_loaded(4)))
        with pytest.raises(AssertionError):
            pedal._send(bytes.fromhex("f0 00 21 7a 70 0b 01 00 f7"))
    with user_ir.IrPedal(_rtmidi_module=fake) as pedal, pytest.raises(AssertionError):
        pedal._send(user_ir.frame_message(user_ir.FRAME_BEGIN))


def test_records_are_never_overwritten(tmp_path):
    fake = FakeIrPedal()
    wav = _wav(tmp_path / "e.wav", [1.0])
    first = pedal_tools.load_user_ir(str(wav), "U63", "UNO", _rtmidi_module=fake)
    second = pedal_tools.load_user_ir(
        str(wav), "U63", "DOS", expect_name="UNO", _rtmidi_module=fake
    )
    assert first["record"] != second["record"]
    kept = json.loads((tmp_path / "bk" / first["record"]).read_text())
    assert kept["before"] == {"loaded": False, "name": None}


def test_failed_upload_closes_frame_and_says_so(tmp_path, monkeypatch):
    fake = FakeIrPedal()
    wav = _wav(tmp_path / "f.wav", [1.0])
    real = fake.receive

    def drop_impulse_acks(data):
        real(data)
        info = user_ir.parse_ir_message(data)
        if info and info.get("part") == 1:
            fake.queue.pop()  # no ack: the upload times out

    fake.receive = drop_impulse_acks
    monkeypatch.setattr(user_ir.IrPedal, "__init__", _short_timeout(user_ir.IrPedal.__init__))
    with pytest.raises(RuntimeError, match="partial IR"):
        pedal_tools.load_user_ir(str(wav), "U64", "MAL", _rtmidi_module=fake)
    assert fake.sent[-1] == user_ir.frame_message(user_ir.FRAME_END)


def _short_timeout(init):
    def wrapper(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.timeout = 0.05

    return wrapper


def test_cli_ir_info_folder_reports_batch_and_exit_code(tmp_path, capsys):
    from nux_mg50_mcp import cli

    folder = tmp_path / "irs"
    (folder / "sub").mkdir(parents=True)
    good = _wav(folder / "good.wav", [0.0, 0.5, -0.25])
    _wav(folder / "bad_rate.wav", [0.25], rate=44100)
    nested = _wav(folder / "sub" / "nested.wav", [0.25, 0.0])
    (folder / "notas.txt").write_text("no es un WAV", encoding="utf-8")

    assert cli.main(["ir-info", str(folder)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["total"] == 2
    assert out["ok_count"] == 1 and out["error_count"] == 1
    # Folder expansion is sorted by name: bad_rate.wav comes before good.wav.
    assert [item["file"] for item in out["files"]] == [str(folder / "bad_rate.wav"), str(good)]
    assert out["files"][1]["sample_rate"] == 48000
    assert "44100" in out["files"][0]["error"]

    assert cli.main(["ir-info", str(folder), "--recursive"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["total"] == 3 and out["ok_count"] == 2
    assert str(nested) in [item["file"] for item in out["files"] if item["ok"]]

    assert cli.main(["ir-info", str(folder / "good.wav"), str(nested)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["total"] == 2

    assert cli.main(["ir-info", str(tmp_path / "missing")]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "WAV not found" in out["files"][0]["error"]
