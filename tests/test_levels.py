import math

import pytest

from nux_mg50_mcp.midi import levels, pedal_tools

np = pytest.importorskip("numpy")  # the "levels" extra
pytest.importorskip("scipy")


def _sine(amplitude, seconds=3.0):
    t = np.arange(int(seconds * levels.SAMPLE_RATE)) / levels.SAMPLE_RATE
    return amplitude * np.sin(2 * math.pi * 997 * t)


def test_lufs_is_relative_and_silence_is_minus_inf():
    loud, quiet = levels.lufs(_sine(0.5)), levels.lufs(_sine(0.25))
    assert loud - quiet == pytest.approx(6.02, abs=0.05)
    # a full-scale 997 Hz sine in one channel reads about -3.0 LUFS (BS.1770 check)
    assert levels.lufs(_sine(1.0)) == pytest.approx(-3.0, abs=0.2)
    assert levels.lufs(np.zeros(levels.SAMPLE_RATE * 2)) == float("-inf")


def test_synth_di_peaks_at_minus_12():
    di = levels.synth_di(seconds=2.0)
    assert 20 * math.log10(np.max(np.abs(di))) == pytest.approx(-12, abs=0.01)


def test_load_di_reads_24_bit(tmp_path):
    import wave

    path = tmp_path / "di.wav"
    data = (_sine(0.5, 1.5) * (1 << 23)).astype(np.int32)
    raw = b"".join(int(v).to_bytes(3, "little", signed=True) for v in data)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(levels.SAMPLE_RATE)
        w.writeframes(raw)
    got = levels.load_di(path)
    assert np.max(np.abs(got)) == pytest.approx(0.5, abs=1e-3)


class FakeRig:
    """Stands in for the pedal: each slot/scene has a loudness offset; IR LEVEL adds
    0.2 dB per unit and, when ``efx`` is set, a drive's LEVEL 0.4 dB per unit (live)."""

    def __init__(self, offsets, monkeypatch, efx=False):
        self.offsets, self.efx, self.slot, self.scene, self.live = offsets, efx, None, 1, {}
        monkeypatch.setattr(pedal_tools, "select_preset", self.select)
        monkeypatch.setattr(pedal_tools, "live_set_scene", self.set_scene)
        monkeypatch.setattr(pedal_tools, "live_set_param", self.set_param)
        monkeypatch.setattr(levels, "_read_stored", self.stored)

    def select(self, slot, _rtmidi_module=None):
        self.slot, self.scene, self.live = slot, 1, {}

    def set_scene(self, scene, _rtmidi_module=None):
        self.scene = scene

    def set_param(self, block, control, value, _rtmidi_module=None):
        assert (block, control) in {("IR", "level"), ("EFX", "level")}
        self.live[(self.scene, block)] = value

    def stored(self, index, _rtmidi_module=None):
        scenes = {}
        for n in (1, 2, 3):
            data = bytearray(343)
            data[0:7] = bytes([1, 5, 0, 8, 0, 5, 50])  # IR on, LEVEL 50
            if self.efx:
                data[18:24] = bytes([1, 3, 3, 60, 45, 70])  # Dist One on, LEVEL 60
            data[318:322] = b"TEST"
            scenes[n] = bytes(data)
        return scenes

    def play(self, di):
        ir = self.live.get((self.scene, "IR"), 50)
        gain_db = self.offsets[(self.slot, self.scene)] + 0.2 * (ir - 50)
        if self.efx:
            gain_db += 0.4 * (self.live.get((self.scene, "EFX"), 60) - 60)
        return np.stack([di, di], axis=1) * 10 ** (gain_db / 20)


def _base(di):
    return levels.lufs(np.stack([di, di], axis=1))


def test_match_levels_proposes_ir_levels_without_saving(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    base = _base(di)
    offsets = {("85A", 1): -20 - base, ("85A", 2): -16 - base, ("85A", 3): -25 - base}
    rig = FakeRig(offsets, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["85A"], target=-20, _play=rig.play)
    by = {m["scene"]: m for m in out["measurements"]}
    assert by[1]["lufs"] == pytest.approx(-20, abs=0.1) and "changed" not in by[1]
    for scene in (2, 3):
        assert by[scene]["new_lufs"] == pytest.approx(-20, abs=1)
        assert "note" not in by[scene]
    assert out["saved"] is False
    proposal = out["proposals"][0]
    assert proposal["slot"] == "85A" and proposal["expect_name"] == "TEST"
    values = {c["scenes"][0]: c["value"] for c in proposal["changes"]}
    assert set(values) == {2, 3} and values[2] < 50 < values[3]
    assert all(c["block"] == "IR" for c in proposal["changes"])
    with pytest.raises(ValueError, match="1 slots per call"):
        levels.match_levels(["85A", "85B"], _play=rig.play)


def test_match_levels_turns_the_drive_down_first(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("87B", 1): -8 - _base(di)}, monkeypatch, efx=True)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["87B"], target=-20, scenes=[1], _play=rig.play)
    entry = out["measurements"][0]
    assert entry["new_lufs"] == pytest.approx(-20, abs=1)
    assert entry["changed"][0].startswith("EFX level 60->")
    assert out["proposals"][0]["changes"][0]["block"] == "EFX"


def test_match_levels_reports_what_it_cannot_reach(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("97B", 1): -45 - _base(di)}, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["97B"], target=-20, scenes=[1], _play=rig.play)
    entry = out["measurements"][0]
    assert entry["changed"] == ["IR level 50->100"]
    assert "could not reach the target" in entry["note"]


def test_match_levels_leaves_a_knob_that_does_nothing(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("97B", 1): -16 - _base(di)}, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    sent = []
    set_param = rig.set_param
    monkeypatch.setattr(
        pedal_tools,
        "live_set_param",
        lambda b, c, v, _rtmidi_module=None: (sent.append(v), set_param(b, c, v)),
    )

    def deaf(signal):  # IR LEVEL does nothing here
        return np.stack([signal, signal], axis=1) * 10 ** (rig.offsets[("97B", 1)] / 20)

    out = levels.match_levels(["97B"], target=-20, scenes=[1], _play=deaf)
    entry = out["measurements"][0]
    assert "barely changes the loudness; left at 50" in entry["note"]
    assert sent[-1] == 50  # put back before moving on
    assert out["proposals"] == []


def test_match_levels_stops_when_not_in_reamp(monkeypatch):
    rig = FakeRig({("85A", 1): -200}, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: _sine(0.1))
    with pytest.raises(RuntimeError, match="REAMP"):
        levels.match_levels(["85A"], scenes=[1], _play=rig.play)


def test_match_levels_notes_a_silent_later_scene_and_reloads_the_preset(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    base = levels.lufs(np.stack([di, di], axis=1))
    rig = FakeRig({("85A", 1): -20 - base, ("85A", 2): -200}, monkeypatch)
    selected = []
    select = rig.select
    monkeypatch.setattr(
        pedal_tools, "select_preset", lambda s, _rtmidi_module=None: (selected.append(s), select(s))
    )
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["85A"], target=-20, scenes=[1, 2], _play=rig.play)
    assert out["measurements"][1]["note"] == "came back silent; not matched"
    assert out["measurements"][1]["lufs"] is None
    assert selected == ["85A", "85A"]


def test_match_levels_skips_an_ir_it_cannot_turn_live(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    base = levels.lufs(np.stack([di, di], axis=1))
    rig = FakeRig({("85A", 1): -16 - base}, monkeypatch)

    def refuse(block, control, value, _rtmidi_module=None):
        raise RuntimeError("scene 1 has 2 IR blocks; expected 1")

    monkeypatch.setattr(pedal_tools, "live_set_param", refuse)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["85A"], target=-20, scenes=[1], _play=rig.play)
    assert "2 IR blocks" in out["measurements"][0]["note"]
    assert out["proposals"] == []


def test_find_device_pairs_input_and_output_on_one_host_api():
    class FakeSd:
        @staticmethod
        def query_devices():
            return [
                {"name": "In (NUX MG-50Li)", "hostapi": 0, "max_input_channels": 2,
                 "max_output_channels": 0},
                {"name": "In (NUX MG-50Li)", "hostapi": 2, "max_input_channels": 2,
                 "max_output_channels": 0},
                {"name": "Out (NUX MG-50Li)", "hostapi": 2, "max_input_channels": 0,
                 "max_output_channels": 2},
            ]  # fmt: skip

    assert levels.find_device(FakeSd) == (1, 2)


def test_load_di_rejects_a_non_pcm_file(tmp_path):
    path = tmp_path / "di.wav"
    path.write_bytes(b"not a wav")
    with pytest.raises(ValueError, match="PCM WAV"):
        levels.load_di(path)


def test_match_levels_moves_a_knob_in_small_steps_and_never_overshoots(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("87B", 3): -2 - _base(di)}, monkeypatch, efx=True)
    seen = []
    set_param = rig.set_param
    monkeypatch.setattr(
        pedal_tools,
        "live_set_param",
        lambda b, c, v, _rtmidi_module=None: (seen.append((b, v)), set_param(b, c, v)),
    )
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["87B"], target=-20, scenes=[3], _play=rig.play)
    efx = [v for b, v in seen if b == "EFX"]
    assert all(abs(a - b) <= levels.MAX_STEP for a, b in zip([60, *efx], efx))
    entry = out["measurements"][0]
    assert entry["new_lufs"] == pytest.approx(-20, abs=1)


def test_match_levels_retries_a_steep_knob_after_an_overshoot(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("87B", 1): -14 - _base(di)}, monkeypatch, efx=True)
    monkeypatch.setattr(levels, "synth_di", lambda: di)

    def steep(signal):  # the drive's LEVEL moves 1.5 dB per unit, far more than guessed
        gain_db = rig.offsets[("87B", 1)] + 1.5 * (rig.live.get((1, "EFX"), 60) - 60)
        return np.stack([signal, signal], axis=1) * 10 ** (gain_db / 20)

    out = levels.match_levels(["87B"], target=-20, scenes=[1], _play=steep)
    entry = out["measurements"][0]
    assert entry["new_lufs"] == pytest.approx(-20, abs=1)
    assert entry["changed"] == ["EFX level 60->56"]
    assert "note" not in entry


def test_match_levels_uses_a_target_per_scene(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    base = _base(di)
    offsets = {("85A", 1): -20 - base, ("85A", 2): -16 - base, ("85A", 3): -25 - base}
    rig = FakeRig(offsets, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(
        ["85A"], targets={1: -20, "2": -21, 3: -18}, scenes=[1, 2, 3], _play=rig.play
    )
    by = {m["scene"]: m for m in out["measurements"]}
    assert out["target_lufs"] == -20.0
    assert out["targets"] == {"1": -20.0, "2": -21.0, "3": -18.0}
    assert by[1]["target_lufs"] == -20.0 and "changed" not in by[1]
    assert by[1]["lufs"] == pytest.approx(-20, abs=0.1)
    assert by[2]["target_lufs"] == -21.0
    assert by[2]["new_lufs"] == pytest.approx(-21, abs=1)
    assert by[3]["target_lufs"] == -18.0
    assert by[3]["new_lufs"] == pytest.approx(-18, abs=1)
    values = {c["scenes"][0]: c["value"] for c in out["proposals"][0]["changes"]}
    assert set(values) == {2, 3} and values[2] < 50 < values[3]
    assert out["saved"] is False


def test_match_levels_scene_target_falls_back_to_global_target(monkeypatch):
    di = levels.synth_di(seconds=2.0)
    rig = FakeRig({("85A", 1): -20 - _base(di)}, monkeypatch)
    monkeypatch.setattr(levels, "synth_di", lambda: di)
    out = levels.match_levels(["85A"], target=-19, scenes=[1], targets={2: -18}, _play=rig.play)
    assert out["measurements"][0]["target_lufs"] == -19.0
    assert out["targets"] == {"2": -18.0}


def test_match_levels_validates_scene_targets(monkeypatch):
    for bad, message in (
        ({4: -20}, "scene 1, 2 or 3"),
        ({"x": -20}, "scene 1, 2 or 3"),
        ({1: -1}, "between -40 and -6"),
        ({1: True}, "must be a number"),
        ([(-20)], "must map scene"),
    ):
        with pytest.raises(ValueError, match=message):
            levels.match_levels(["85A"], targets=bad)
