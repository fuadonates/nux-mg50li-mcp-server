import math
from typing import ClassVar

import pytest

from nux_mg50_mcp.midi import levels, mg50_protocol, parallel, pedal_tools

np = pytest.importorskip("numpy")  # the "levels" extra
pytest.importorskip("scipy")


def _scene(name=b"TEST DIV", exp=(15, 0, 0), b_level=100):
    data = bytearray(343)
    empty = bytes([1]) + bytes(17)
    for p in range(16):
        data[p * 18 : p * 18 + 18] = empty
    data[0:6] = bytes([1, 13, 0, 2, 100, b_level])  # DIV: mode 2, A 100, B b_level
    data[18:21] = bytes([1, 4, 0])  # AMP, branch A
    data[36:40] = bytes([1, 14, 0, 100])  # MIX
    data[162:165] = bytes([1, 36, 8])  # AMP copy, branch B
    data[308:311] = bytes(exp)
    data[318 : 318 + len(name)] = name
    return bytes(data)


class FakePedal:
    """The pedal for the parallel helpers: CC14/15/16 set the branches, each branch has
    its own loudness, and reads return the stored scenes or the edit buffer."""

    sent: ClassVar[list[tuple[int, int]]] = []
    buffers: ClassVar[list[dict[int, bytes]]] = []
    stored: ClassVar[dict[int, bytes]] = {}

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send_cc(self, cc, value):
        assert value in mg50_protocol.ALLOWED_LIVE_CC[cc]
        FakePedal.sent.append((cc, value))

    def read_scenes(self, index, edit_buffer=False):
        if edit_buffer:
            return FakePedal.buffers.pop(0) if len(FakePedal.buffers) > 1 else FakePedal.buffers[0]
        return FakePedal.stored


@pytest.fixture
def rig(monkeypatch):
    FakePedal.sent, FakePedal.buffers = [], []
    FakePedal.stored = {n: _scene() for n in (1, 2, 3)}
    monkeypatch.setattr(mg50_protocol, "_Pedal", FakePedal)
    monkeypatch.setattr(pedal_tools, "_check_ports", lambda: None)
    selected = []

    def select(slot, _rtmidi_module=None):
        selected.append(slot)
        return {"verified": True}

    monkeypatch.setattr(pedal_tools, "select_preset", select)
    monkeypatch.setattr(pedal_tools, "live_set_scene", lambda scene, _rtmidi_module=None: None)
    monkeypatch.setattr(parallel.time, "sleep", lambda s: None)
    return selected


def _play_following_ccs(di):
    """Branch A at 0.25, branch B at 0.5, mixed by the last CC14/15/16 sent."""
    route, a, b = 62, 100, 100
    for cc, value in FakePedal.sent:
        if cc == 14:
            route = value
        elif cc == 15:
            a = value
        elif cc == 16:
            b = value
    gain = 0.0
    if route in (60, 62):
        gain += 0.25 * a / 100
    if route in (61, 62):
        gain += 0.5 * b / 100
    t = np.arange(levels.SAMPLE_RATE * 2) / levels.SAMPLE_RATE
    return np.stack([gain * np.sin(2 * math.pi * 997 * t)] * 2, axis=1)


def test_measure_parallel_reports_takes_and_reloads(rig):
    out = parallel.measure_parallel("89C", "TEST DIV", _play=_play_following_ccs)
    assert out["takes"][0]["take"] == "stored routing"
    by_take = {t["take"]: t["lufs"] for t in out["takes"]}
    assert by_take["only branch B (CC14 61)"] - by_take["only branch A (CC14 60)"] == (
        pytest.approx(6.0, abs=0.2)
    )
    assert out["findings"][0].startswith("CC14 (DIV-A / DIV-B / DIV-BOTH) changes")
    assert out["findings"][1].startswith("CC15/CC16 (DIV A/B level) change")
    assert out["stored"]["DIV"] == {"position": 0, "a_level": 100, "b_level": 100}
    assert out["saved"] is False
    assert out["reloaded"] is True
    assert rig == ["89C", "89C"]  # selected first and reloaded at the end


def test_measure_parallel_sees_level_ccs_with_equal_branches(rig):
    def equal(di):
        a, b = 100, 100
        for cc, value in FakePedal.sent:
            a, b = (value, b) if cc == 15 else (a, value) if cc == 16 else (a, b)
        gain = 0.3 * (a + b) / 200
        t = np.arange(levels.SAMPLE_RATE * 2) / levels.SAMPLE_RATE
        return np.stack([gain * np.sin(2 * math.pi * 997 * t)] * 2, axis=1)

    out = parallel.measure_parallel("89C", "TEST DIV", _play=equal)
    assert out["findings"][1].startswith("CC15/CC16 (DIV A/B level) change")


def test_measure_parallel_sees_a_pedal_that_ignores_the_ccs(rig):
    def flat(di):
        t = np.arange(levels.SAMPLE_RATE * 2) / levels.SAMPLE_RATE
        return np.stack([0.3 * np.sin(2 * math.pi * 997 * t)] * 2, axis=1)

    out = parallel.measure_parallel("89C", "TEST DIV", _play=flat)
    assert out["findings"] == [
        "CC14 made no difference of 1 dB or more",
        "CC15/CC16 made no difference of 1 dB or more",
    ]


def test_measure_parallel_refuses_wrong_name_or_serial_preset(rig):
    with pytest.raises(ValueError, match="not 'OTHER'"):
        parallel.measure_parallel("89C", "OTHER", _play=_play_following_ccs)
    serial = bytearray(_scene())
    serial[0:18] = bytes([1]) + bytes(17)
    FakePedal.stored = {n: bytes(serial) for n in (1, 2, 3)}
    with pytest.raises(ValueError, match="no DIV and MIX"):
        parallel.measure_parallel("89C", "TEST DIV", _play=_play_following_ccs)
    assert rig == []  # refused before touching the preset


def test_measure_parallel_reloads_after_a_silent_take(rig):
    def silent(di):
        return np.zeros((levels.SAMPLE_RATE, 2))

    with pytest.raises(RuntimeError, match="REAMP"):
        parallel.measure_parallel("89C", "TEST DIV", _play=silent)
    assert rig == ["89C", "89C"]


def test_watch_exp_reports_the_div_b_level_moving(rig, monkeypatch):
    exp = (13, 0, 2)  # EXP -> DIV control 2 (B level), as 89C TEST JC AC
    FakePedal.buffers = [
        {n: _scene(exp=exp, b_level=v) for n in (1, 2, 3)} for v in (100, 60, 20, 20)
    ]
    clock = iter(range(100))
    monkeypatch.setattr(parallel.time, "monotonic", lambda: next(clock))
    out = parallel.watch_exp(seconds=3)
    assert out["moved"] is True
    assert out["values_seen"]["1"] == [100, 60, 20]
    assert out["exp_target"][1] == {"block": "DIV", "position": 0, "control_index": 2}


def test_watch_exp_without_movement_or_assignment(rig, monkeypatch):
    FakePedal.buffers = [{n: _scene() for n in (1, 2, 3)}]
    clock = iter(range(100))
    monkeypatch.setattr(parallel.time, "monotonic", lambda: next(clock))
    out = parallel.watch_exp(seconds=2)
    assert out["moved"] is False
    assert out["exp_target"][1] == {"assigned": None}
    with pytest.raises(ValueError):
        parallel.watch_exp(seconds=60)


def test_routing_ccs_are_the_only_new_live_ccs():
    allowed = mg50_protocol.ALLOWED_LIVE_CC
    # 2 = COMP1 ON from the official Midi List (as tuner/Bluetooth/mutes in CC6);
    # 60..62 are the parallel-routing controls.
    assert set(allowed[14]) == {2, 60, 61, 62}
    assert max(allowed[15]) == max(allowed[16]) == 100
