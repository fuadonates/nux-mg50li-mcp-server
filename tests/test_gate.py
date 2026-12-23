import pytest

from nux_mg50_mcp.midi import gate, levels, pedal_tools

np = pytest.importorskip("numpy")  # the "levels" extra
pytest.importorskip("scipy")


def test_gate_di_has_noise_then_a_dying_chord():
    di = gate.gate_di("hb")
    noise, tail = gate.measure(np.stack([di, di], axis=1))
    assert -72 < noise < -68  # hum dominates the humbucker noise
    assert tail > noise + 10
    loud = gate._db(di[int(2.6 * 48000) : int(2.8 * 48000)])
    assert loud > tail + 10  # the tail is the chord dying away
    assert gate.measure(gate.gate_di("sc"))[0] > noise + 8
    with pytest.raises(ValueError):
        gate.gate_di("p90")


class GateRig:
    """A pedal whose gate mutes everything under a threshold that SENS sets, after
    ``gain_db`` of drive: threshold dBFS = -90 + 0.6 * SENS."""

    def __init__(self, monkeypatch, sens=20, gain_db=25.0, on=True):
        self.sens0, self.gain, self.on0 = sens, gain_db, on
        self.sens, self.on, self.calls, self.blocks = sens, on, [], []
        self.delay = False
        monkeypatch.setattr(pedal_tools, "select_preset", self.select)
        monkeypatch.setattr(pedal_tools, "live_set_scene", lambda s, _rtmidi_module=None: None)
        monkeypatch.setattr(pedal_tools, "live_set_param", self.set_param)
        monkeypatch.setattr(pedal_tools, "live_set_block", self.set_block)
        monkeypatch.setattr(levels, "_read_stored", self.stored)

    def select(self, slot, _rtmidi_module=None):
        self.sens, self.on = self.sens0, self.on0

    def set_param(self, block, control, value, _rtmidi_module=None):
        assert (block, control) == ("NG", "sens")
        self.calls.append(value)
        self.sens = value

    def set_block(self, block, on, _rtmidi_module=None):
        assert block in ("NG", "DLY", "RVB")
        self.blocks.append((block, on))
        if block == "NG":
            self.on = on
        return {"block": block, "on": on, "scene": 1, "saved": False, "note": None}

    def stored(self, index, _rtmidi_module=None):
        data = bytearray(343)
        data[0:5] = bytes([int(self.on0), 1, 0, self.sens0, 40])  # NG: sens, decay
        if self.delay:
            data[18:24] = bytes([1, 7, 0, 30, 40, 50])  # a delay switched on
        data[318:322] = b"GATE"
        return {n: bytes(data) for n in (1, 2, 3)}

    def play(self, di):
        x = di.astype(np.float64) * 10 ** (self.gain / 20)
        if self.on:
            block = 480
            for at in range(0, len(x), block):
                if gate._db(x[at : at + block]) < -90 + 0.6 * self.sens:
                    x[at : at + block] = 0
        return np.stack([x, x], axis=1)


def test_calibrate_gate_raises_sens_until_the_silence_is_quiet(monkeypatch):
    rig = GateRig(monkeypatch, sens=10, gain_db=25)
    out = gate.calibrate_gate(["90A"], scenes=[1], _play=rig.play)
    entry = out["measurements"][0]
    assert entry["noise_without_gate_db"] > gate.QUIET_DB
    assert entry["noise_at_proposed_db"] <= gate.QUIET_DB
    assert entry["proposed_sens"] > 10
    change = out["proposals"][0]["changes"][0]
    assert change == {"block": "NG", "param": "sens", "value": entry["proposed_sens"],
                      "scenes": [1]}  # fmt: skip
    assert out["proposals"][0]["expect_name"] == "GATE" and out["saved"] is False
    assert rig.calls[-1] == 10  # SENS put back after the search
    assert len(rig.calls) <= gate.MAX_TAKES + 1


def test_calibrate_gate_lowers_a_gate_that_only_cuts_the_tail(monkeypatch):
    rig = GateRig(monkeypatch, sens=90, gain_db=0)  # clean: quiet without a gate
    out = gate.calibrate_gate(["96A"], scenes=[1], _play=rig.play)
    entry = out["measurements"][0]
    assert entry["noise_without_gate_db"] <= gate.QUIET_DB
    assert entry["tail_loss_db"] > gate.TAIL_LOSS_DB
    assert entry["proposed_sens"] < 90
    assert entry["tail_loss_at_proposed_db"] <= gate.TAIL_LOSS_DB
    assert "SENS lowered" in entry["note"]


def test_calibrate_gate_skips_a_scene_without_a_gate(monkeypatch):
    rig = GateRig(monkeypatch, on=False)
    out = gate.calibrate_gate(["89A"], scenes=[2], _play=rig.play)
    assert "no noise gate" in out["measurements"][0]["note"]
    assert out["proposals"] == [] and rig.calls == []


def test_calibrate_gate_reports_silence_as_no_reamp(monkeypatch):
    rig = GateRig(monkeypatch)
    with pytest.raises(RuntimeError, match="REAMP"):
        gate.calibrate_gate(["90A"], scenes=[1], _play=lambda di: np.zeros((len(di), 2)))
    with pytest.raises(ValueError, match="1 slots per call"):
        gate.calibrate_gate(["90A", "90B"], _play=rig.play)


def test_calibrate_gate_switches_the_delay_off_while_measuring(monkeypatch):
    rig = GateRig(monkeypatch, sens=10, gain_db=25)
    rig.delay = True
    out = gate.calibrate_gate(["90A"], scenes=[1], _play=rig.play)
    assert ("DLY", False) in rig.blocks
    assert out["measurements"][0]["measured_without"] == ["DLY"]


def test_tail_blocks_flags_a_delay_before_the_gate():
    data = bytearray(343)
    data[0:3] = bytes([1, 7, 0])  # delay first, switched on
    data[18:20] = bytes([1, 1])  # then the gate
    data[36:38] = bytes([1, 8])  # reverb after the gate
    assert gate._tail_blocks({1: bytes(data)}, 1) == [("DLY", True), ("RVB", False)]


def test_calibrate_gate_leaves_a_gate_that_already_works(monkeypatch):
    rig = GateRig(monkeypatch, sens=80, gain_db=25)
    out = gate.calibrate_gate(["85B"], scenes=[1], _play=rig.play)
    entry = out["measurements"][0]
    assert entry["proposed_sens"] == 80 and "leave it" in entry["note"]
    assert out["proposals"] == []
    assert rig.calls == [80]  # only the final put-back, no search
