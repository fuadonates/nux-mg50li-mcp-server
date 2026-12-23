import json
import math
import wave

import pytest

from nux_mg50_mcp.midi import audition, levels, pedal_tools

np = pytest.importorskip("numpy")  # the "levels" extra
pytest.importorskip("scipy")

EMPTY = "USER'S EMPTY"


class FakeRig:
    """Stands in for the pedal: a slot/scene plays the DI back at a fixed gain."""

    def __init__(self, gains, names, monkeypatch):
        self.gains, self.names, self.slot, self.scene, self.selected = gains, names, None, 1, []
        monkeypatch.setattr(pedal_tools, "select_preset", self.select)
        monkeypatch.setattr(pedal_tools, "live_set_scene", self.set_scene)
        monkeypatch.setattr(levels, "_read_stored", self.stored)

    def select(self, slot, _rtmidi_module=None):
        self.slot, self.scene = slot, 1
        self.selected.append(slot)

    def set_scene(self, scene, _rtmidi_module=None):
        self.scene = scene

    def stored(self, index, _rtmidi_module=None):
        from nux_mg50_mcp.midi.backup import slot_label

        data = bytearray(343)
        name = self.names[slot_label(index)].encode()
        data[318 : 318 + len(name)] = name
        return {n: bytes(data) for n in (1, 2, 3)}

    def play(self, di):
        gain = self.gains[(self.slot, self.scene)]
        out = np.asarray(di, dtype=np.float64) * gain
        return np.stack([out, out], axis=1)


def _di():
    t = np.arange(int(2.0 * levels.SAMPLE_RATE)) / levels.SAMPLE_RATE
    return (0.25 * np.sin(2 * math.pi * 220 * t)).astype(np.float32)


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setattr(audition, "synth_di", _di)


def test_audition_writes_clips_page_and_keeps_other_clips(monkeypatch, tmp_path):
    gains = {("95B", 1): 1.0, ("95B", 2): 2.0, ("95B", 3): 0.0, ("96A", 1): 1.0}
    rig = FakeRig(gains, {"95B": "ONLY SHALLOW", "96A": "CRISTAL/80"}, monkeypatch)
    out = audition.audition(["95B"], _play=rig.play)
    folder = tmp_path / "bk" / "audicion"
    assert out["folder"] == str(folder) and not out["saved_to_pedal"]
    assert [c["scene"] for c in out["clips"]] == [1, 2, 3]
    s1, s2, s3 = out["clips"]
    assert s2["lufs"] - s1["lufs"] == pytest.approx(6.02, abs=0.1)
    assert s3["lufs"] is None and s3["peak_db"] is None  # a muted scene after a heard one
    with wave.open(str(folder / s1["file"]), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2, 3, 48000)
    assert s1["file"] == "95B_S1_ONLY_SHALLOW.wav"
    assert (folder / audition.DI_FILE).is_file()
    assert rig.selected == ["95B", "95B"]  # reloaded at the end

    audition.audition(["96a"], scenes=[1], _play=rig.play)
    index = json.loads((folder / audition.INDEX_JSON).read_text("utf-8"))
    assert sorted(index["clips"]) == ["95B S1", "95B S2", "95B S3", "96A S1"]
    page = (folder / audition.INDEX_HTML).read_text("utf-8")
    assert page.index("95B_S1") < page.index("96A_S1_CRISTAL_80")
    assert "silencio" in page and chr(0x2014) not in page


def test_bad_index_is_cleaned_and_rows_name_their_di(monkeypatch, tmp_path):
    folder = tmp_path / "bk" / "audicion"
    folder.mkdir(parents=True)
    bad = {"clips": {"X": "texto", "Y": {"slot": "90A", "lufs": "alto"}}}
    (folder / audition.INDEX_JSON).write_text(json.dumps(bad))
    rig = FakeRig({("90A", 1): 1.0}, {"90A": "MURO FUZZ"}, monkeypatch)
    audition.audition(["90A"], scenes=[1], _play=rig.play)
    index = json.loads((folder / audition.INDEX_JSON).read_text("utf-8"))
    assert list(index["clips"]) == ["90A S1"]
    assert index["clips"]["90A S1"]["di"] == "riff sintético"
    assert "riff sintético</td>" in (folder / audition.INDEX_HTML).read_text("utf-8")


def test_renamed_preset_replaces_its_old_clip(monkeypatch, tmp_path):
    rig = FakeRig({("90A", 1): 1.0}, {"90A": "MURO FUZZ"}, monkeypatch)
    audition.audition(["90A"], scenes=[1], _play=rig.play)
    rig.names["90A"] = "MURO NUEVO"
    audition.audition(["90A"], scenes=[1], _play=rig.play)
    files = sorted(p.name for p in (tmp_path / "bk" / "audicion").glob("90A_*.wav"))
    assert files == ["90A_S1_MURO_NUEVO.wav"]


def test_first_silent_take_means_no_reamp_and_preset_is_reloaded(monkeypatch):
    rig = FakeRig({("90A", 1): 0.0}, {"90A": "MURO FUZZ"}, monkeypatch)
    with pytest.raises(RuntimeError, match="REAMP mode"):
        audition.audition(["90A"], _play=rig.play)
    assert rig.selected == ["90A", "90A"]


def test_empty_slot_is_skipped(monkeypatch):
    rig = FakeRig({}, {"99A": EMPTY}, monkeypatch)
    out = audition.audition(["99A"], _play=rig.play)
    assert out["clips"] == [] and out["skipped"] == ["99A está vacío"]


def test_arguments_are_checked():
    with pytest.raises(ValueError, match="1..2 slots"):
        audition.audition(["90A", "90B", "90C"])
    with pytest.raises(ValueError, match="scenes"):
        audition.audition(["90A"], scenes=[4])
    with pytest.raises(ValueError, match="not valid"):
        audition.audition(["91"])


def test_write_wav_clips_overs(tmp_path):
    path = tmp_path / "x.wav"
    audition.write_wav(path, np.array([0.0, 2.0, -2.0, 0.5]))
    with wave.open(str(path), "rb") as w:
        raw = w.readframes(4)
    values = [int.from_bytes(raw[i : i + 3], "little", signed=True) for i in range(0, 12, 3)]
    assert values == [0, (1 << 23) - 1, -(1 << 23), 1 << 22]
