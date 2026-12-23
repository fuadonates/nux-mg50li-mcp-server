"""Bidirectional viewer tests, with all MIDI traffic simulated."""

import importlib
from concurrent.futures import Future
from contextlib import nullcontext
from pathlib import Path

import pytest
from test_mg50_protocol import FakePedal
from test_visor_vivo import fake_scene

from nux_mg50_mcp.midi.mg50_protocol import HEADER, _Pedal, pack7, panel_position


@pytest.fixture
def control(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("visor_control")


@pytest.mark.parametrize("scene", [1, 2, 3])
def test_status_and_interleaved_cc(scene):
    fake = FakePedal(bytes(343))
    base = fake.MidiOut

    class PanelOut(base):
        def send_message(self, message):
            status = bytes(message)
            if status == bytes.fromhex("f0 00 21 7a 70 15 00 f7"):
                fake.sent.append(status)
                fake.queue.append(
                    HEADER + b"\x15\x02\x02\x23\x02" + bytes([scene - 1]) + bytes(4) + b"\xf7"
                )
            else:
                super().send_message(message)

    fake.MidiOut = PanelOut
    changes = []
    with _Pedal(_rtmidi_module=fake) as pedal:
        pedal.on_control = lambda *cc: changes.append(cc)
        fake.queue.append(bytes([0xBF, 93, scene - 1]))
        assert panel_position(pedal.read_panel()) == (291, scene)
        assert pedal.read_scenes(0, edit_buffer=True)[scene] == bytes(343)
        assert changes == [(0xBF, 93, scene - 1)]
        with pytest.raises(AssertionError):
            pedal._send(HEADER + b"\x15\x01\xf7")
        with pytest.raises(AssertionError):
            pedal._send(HEADER + b"\x15\x00\x00\xf7")
    assert len(fake.sent) == 10
    assert panel_position(bytes.fromhex("03 0a 02 00 00 00 00 00")) == (266, 1)
    for bad in [
        bytes(7),
        bytes.fromhex("02 29 02 00 00 00 00 00"),
        bytes.fromhex("02 23 02 03 00 00 00 00"),
    ]:
        with pytest.raises(ValueError):
            panel_position(bad)


class Panel:
    def __init__(self):
        self.slot = 291
        self.scene = 1
        self.sent = []
        self.raw = {n: fake_scene(41 + n) for n in range(1, 4)}
        self.stored = dict(self.raw)
        self.levels = (10, 2)
        self.instrument = 0

    def read_panel_settings(self):
        return self.levels, self.instrument

    def assign_footswitch(self, value):
        self.sent.append(("ctrl", value))
        data = bytearray(self.raw[self.scene])
        data[316] = {"TAP": 16, "SCENE": 17}[value]
        self.raw[self.scene] = bytes(data)

    def select_input_trim(self, value):
        self.sent.append((6, value))
        self.instrument = value

    def send_brightness(self, value):
        self.sent.append((6, value))
        self.levels = (value - 20, self.levels[1]) if value <= 30 else (self.levels[0], value - 31)

    def read_panel(self):
        return bytes([2, self.slot % 128, self.slot // 128, self.scene - 1, 0, 0, 0, 0])

    def read_scenes(self, slot, edit_buffer=False):
        return dict(self.raw if edit_buffer else self.stored)

    def send_cc(self, cc, value):
        self.sent.append((cc, value))
        if cc == 93:
            self.scene = value + 1
        elif cc == 84:
            self.bank = value
        elif cc == 85:
            self.slot = self.bank * 3 + value
            self.raw = dict(self.stored)
        elif cc == 64:
            assert value == 0
        else:
            assert cc in (65, 68, 69)
            data = bytearray(self.raw[self.scene])
            data[0 if cc == 65 else cc - 65] = value
            self.raw[self.scene] = bytes(data)


def test_settings_query_and_brightness_channel():
    fake = FakePedal(bytes(343))
    base = fake.MidiOut
    raw = bytearray(59)
    raw[37:39] = bytes([10, 2])

    class SettingsOut(base):
        def send_message(self, message):
            data = bytes(message)
            fake.sent.append(data)
            if data == bytes.fromhex("f0 00 21 7a 70 14 00 f7"):
                fake.queue.append(HEADER + b"\x14\x02" + pack7(raw) + b"\xf7")

    fake.MidiOut = SettingsOut
    with _Pedal(_rtmidi_module=fake, timeout=0.05) as p:
        assert p.read_brightness() == (10, 2)
        assert p.last_settings == bytes(raw)
        p._settings_retry = float("inf")
        assert p.read_panel_settings() == (None, None) and p.last_settings is None
        p._settings_retry = 0
        for instrument in range(6):
            raw[1] = instrument
            assert p.read_panel_settings() == ((10, 2), instrument)
            p.select_input_trim(instrument)
            assert fake.sent[-1] == bytes([0xB0, 6, instrument])
        raw[1] = 6
        assert p.read_panel_settings() == ((10, 2), None)
        with pytest.raises(ValueError):
            p.select_input_trim(20)
        with pytest.raises(ValueError):
            p.send_brightness(5)
        raw[38] = 5
        assert p.read_brightness() is None
        for value in [20, 30, 31, 35]:
            p.send_brightness(value)
            assert fake.sent[-1] == bytes([0xB0, 6, value])
        for blocked in [
            HEADER + b"\x14\x01\xf7",
            HEADER + b"\x14\x00\x00\xf7",
            bytes([0xB0, 6, 19]),
            bytes([0xB0, 6, 6]),
            bytes([0xBF, 6, 4]),
            bytes([0xB0, 6, 36]),
            bytes([0xB0, 7, 101]),
            bytes([0xB0, 9, 127]),
            bytes([0xB0, 10, 23]),
            bytes([0xBF, 6, 23]),
        ]:
            with pytest.raises(AssertionError):
                p._send(blocked)


def test_mute_only_allows_the_three_output_toggles():
    fake = FakePedal(bytes(343))
    with _Pedal(_rtmidi_module=fake) as p:
        p.midi_out.send_message = lambda message: fake.sent.append(bytes(message))
        for code in (40, 41, 42):
            p.toggle_console_mute(code)
        for code in (True, 40.0, 0, 36, 37, 39, 43, 127):
            with pytest.raises(ValueError):
                p.toggle_console_mute(code)
        for code in (37, 39, 43):
            with pytest.raises(AssertionError):
                p._send(bytes([0xB0, 6, code]))
    assert fake.sent == [bytes([0xB0, 6, code]) for code in (40, 41, 42)]


def test_console_level_is_limited_to_three_output_controllers():
    fake = FakePedal(bytes(343))
    with _Pedal(_rtmidi_module=fake) as p:
        p.midi_out.send_message = lambda message: fake.sent.append(bytes(message))
        for cc in (7, 8, 9):
            for level in (0, 4, 99, 100):
                p.send_console_level(cc, level)
                assert fake.sent[-1] == bytes([0xB0, cc, level])
        for cc, level in [(6, 3), (10, 10), (7, True), (7.0, 1), (8, -1), (9, 101)]:
            with pytest.raises(ValueError):
                p.send_console_level(cc, level)
    assert len(fake.sent) == 12


def test_levels_require_current_readback_and_preserve_scenes(control, monkeypatch):
    p = Panel()
    raw = bytearray(59)
    raw[20:25:2] = bytes([5, 100, 100])
    p.last_settings = bytes(raw)

    def send(cc, value):
        p.sent.append((cc, value))
        raw[20 + (cc - 7) * 2] = value
        p.last_settings = bytes(raw)

    p.send_console_level = send
    original = state = control.observe(p)
    for key, level in [("phones", 5), ("output", 100), ("xlr", 100)]:
        for v in [level - 1, level]:
            state, ack = control.execute(p, state, cmd("level", v, key=key))
            assert ack["ok"] and state.raw == original.raw
        assert state == original
    assert p.sent == [(7, 4), (7, 5), (8, 99), (8, 100), (9, 99), (9, 100)]
    for key, value in [("output", 101), ("phones", -1), ("xlr", True), ("mute", 1), ("usb", 1)]:
        with pytest.raises(ValueError):
            control.execute(p, state, cmd("level", value, key=key))
    for stale in [None, bytes(58), bytes(59), bytes([101]) * 59]:
        p.last_settings = stale
        with pytest.raises(ValueError, match="Niveles"):
            control.execute(p, state, cmd("level", 10, key="phones"))
    assert len(p.sent) == 6
    p.last_settings = bytes(raw)
    p.send_console_level = lambda *a: None
    now = iter([0, 1])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    current, ack = control.execute(p, state, cmd("level", 4, key="phones"))
    assert not ack["ok"] and current == original


def test_mute_checks_readback_and_is_idempotent(control):
    p = Panel()
    raw = bytearray(59)
    raw[20:25:2] = bytes([5, 100, 100])
    p.last_settings = bytes(raw)

    def toggle(code):
        p.sent.append(code)
        raw[21 + 2 * (code - 40)] ^= 1
        p.last_settings = bytes(raw)

    p.toggle_console_mute = toggle
    original = state = control.observe(p)
    for key, i in [("phones", 0), ("output", 1), ("xlr", 2)]:
        for muted in [True, True, False, False]:
            state, ack = control.execute(p, state, cmd("mute", muted, key=key))
            assert ack["ok"] and state.mutes[i] is muted
            assert state.levels == original.levels and state.raw == original.raw
        assert state == original
    assert p.sent == [40, 40, 41, 41, 42, 42]
    for key, value in [("output", 1), ("phones", "on"), ("usb", True), ("xlr", None)]:
        with pytest.raises(ValueError):
            control.execute(p, state, cmd("mute", value, key=key))
    for pos, value in [(21, 1), (23, 2), (25, 255), (22, 0)]:
        altered = bytearray(raw)
        altered[pos] = value
        p.last_settings = bytes(altered)
        with pytest.raises(ValueError):
            control.execute(p, state, cmd("mute", True, key="phones"))
    for stale in (None, bytes(58), bytes([2]) * 59):
        p.last_settings = stale
        with pytest.raises(ValueError):
            control.execute(p, control.observe(p), cmd("mute", False, key="phones"))
    assert len(p.sent) == 6


def test_mute_never_retries_on_conflict_or_timeout(control, monkeypatch):
    p = Panel()
    p.last_settings = bytes(59)
    state = control.observe(p)
    command = cmd("mute", True, key="phones")

    def conflict(code):
        p.sent.append(code)
        p.last_settings = bytes(21) + bytes([1, 50]) + bytes(36)

    p.toggle_console_mute = conflict
    current, ack = control.execute(p, state, command)
    assert not ack["ok"] and current.levels[1] == 50
    p.last_settings = bytes(59)
    p.toggle_console_mute = p.sent.append
    now = iter([0, 1])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    current, ack = control.execute(p, state, command)
    assert not ack["ok"] and current == state
    assert p.sent == [40, 40]


def test_physical_console_levels_arrive_without_echo(control, monkeypatch):
    live = importlib.import_module("visor_vivo")
    monkeypatch.setattr(live, "check_device", lambda: None)
    p = Panel()
    p.last_settings = bytes(59)
    stream = live.frames(live.SlotIndex(), interval=0, pedal_factory=lambda timeout: nullcontext(p))
    before = next(stream)
    raw = bytearray(59)
    raw[20:25:2] = bytes([8, 88, 99])
    p.last_settings = bytes(raw)
    now = next(stream)
    assert now["levels"] == {"phones": 8, "output": 88, "xlr": 99}
    assert now["revision"] != before["revision"] and now["patch"] == before["patch"]
    assert [a["label"] for a in now["activity"]["rows"]] == ["XLR", "OUTPUT", "PHONES"]
    for i, key in enumerate(("phones", "output", "xlr")):
        for value in [1, 0]:
            raw[21 + 2 * i] = value
            p.last_settings = bytes(raw)
            event = next(stream)
            assert event["revision"] != now["revision"] and event["patch"] == now["patch"]
            assert event["levels"] == now["levels"]
            assert event["mutes"][key] is bool(value)
            assert event["activity"]["rows"][0]["label"] == "MUTE " + key.upper()
            now = event
    p.last_settings = None
    lost = next(stream)
    assert lost["levels"] is None and lost["mutes"] is None
    assert not p.sent
    stream.close()


def test_brightness_without_preset_or_scene_changes(control, monkeypatch):
    p = Panel()
    state = control.observe(p)
    for key, value in [("lcd", 9), ("lcd", 10), ("led", 3), ("led", 2)]:
        state, ack = control.execute(p, state, cmd("brightness", value, key=key))
        assert ack["ok"] and state.brightness == p.levels and state.raw == p.stored
    assert state.brightness == (10, 2)
    for key, value in [("lcd", 11), ("led", 5), ("output_volume", 1), ("led", False)]:
        with pytest.raises(ValueError):
            control.execute(p, state, cmd("brightness", value, key=key))
    p.levels = (9, 2)
    with pytest.raises(ValueError):
        control.execute(p, state, cmd("brightness", 8, key="lcd"))
    assert p.sent == [(6, 29), (6, 30), (6, 34), (6, 33)]
    monkeypatch.setattr(p, "send_brightness", lambda v: None)
    now = iter([0, 1])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    current, ack = control.execute(p, control.observe(p), cmd("brightness", 8, key="lcd"))
    assert not ack["ok"] and current.brightness == (9, 2)


def test_instrument_selection_and_stale_state(control, monkeypatch):
    p = Panel()
    state = control.observe(p)
    for i in [1, 2, 3, 4, 5, 0]:
        state, ack = control.execute(p, state, cmd("instrument", i))
        assert ack["ok"] and state.instrument == i and state.raw == p.stored
    for invalid in [True, 6, -1, 20, "3"]:
        with pytest.raises(ValueError):
            control.execute(p, state, cmd("instrument", invalid))
    for stale in [None, 4]:
        p.instrument = stale
        with pytest.raises(ValueError, match="Instrumento"):
            control.execute(p, state, cmd("instrument", 1))
    assert p.sent == [(6, i) for i in [1, 2, 3, 4, 5, 0]]
    monkeypatch.setattr(p, "select_input_trim", lambda v: None)
    now = iter([0, 1])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    current, ack = control.execute(p, control.observe(p), cmd("instrument", 0))
    assert not ack["ok"] and current.instrument == 4


def cmd(op, value, **fields):
    return {"op": op, "value": value, "revision": "now", **fields}


def test_catalog_does_not_select_presets_or_invalidate_revision(control, monkeypatch):
    live = importlib.import_module("visor_vivo")
    monkeypatch.setattr(live, "check_device", lambda: None)
    monkeypatch.setattr(live.time, "sleep", lambda t: None)
    index = live.SlotIndex()
    index.labels = {"01A": "OLD", "01C": "BACKUP"}
    pedal = Panel()
    reads = []

    def tail(i):
        reads.append(i)
        if i == 2 or (i == 1 and reads.count(1) == 1):
            raise TimeoutError
        return bytes(46) + b"TEST".ljust(25, b"\0")

    pedal.read_preset_tail = tail
    commands = control.Commands()
    stream = live.frames(
        index, interval=0, pedal_factory=lambda timeout: nullcontext(pedal), commands=commands
    )
    first = next(stream)
    assert first["catalog"]["backup"] == index.labels and not reads
    for _ in range(20):
        frame = next(stream)
        assert "patch" not in frame and "revision" not in frame
        if "catalog" in frame and not frame["catalog"]["pending"]:
            break
    result = frame["catalog"]
    assert result["backup"] == {"01C": "BACKUP"}
    assert len(result["names"]) == 296
    assert result["names"]["01A"] == result["names"]["01B"] == result["names"]["99C"] == "TEST"
    assert reads == [*range(297), 1, 2] and not pedal.sent
    assert first["catalog"]["names"] == {}
    reply = Future()
    commands.queue.put((float("inf"), {**cmd("scene", 2), "revision": first["revision"]}, reply))
    assert next(stream)["activeScene"] == 2 and reply.result()["ok"]
    stream.close()


def test_physical_scenes_without_buffer_changes(control, monkeypatch):
    live = importlib.import_module("visor_vivo")
    monkeypatch.setattr(live, "check_device", lambda: None)
    pedal = Panel()
    commands = control.Commands()
    stream = live.frames(
        live.SlotIndex(),
        interval=0,
        pedal_factory=lambda timeout: nullcontext(pedal),
        commands=commands,
    )
    first = next(stream)
    assert first["patch"]["slot"] == "98A" and first["activeScene"] == 1
    revision = first["revision"]
    for scene in [2, 3, 1]:
        pedal.scene = scene
        pedal.on_control(0xBF, 93, scene - 1)
        frame = next(stream)
        assert frame["activeScene"] == scene and frame["patch"] == first["patch"]
        assert frame["revision"] != revision and frame["control"]
        assert frame["change"] == {"label": "Escena MIDI"}
        revision = frame["revision"]
    assert not pedal.sent
    future = Future()
    commands.queue.put((float("inf"), {**cmd("scene", 2), "revision": revision}, future))
    assert next(stream)["activeScene"] == 2
    assert future.result()["ok"] and pedal.sent == [(93, 1)]
    pedal.levels = (4, 1)
    assert next(stream)["brightness"] == {"lcd": 4, "led": 1}
    pedal.instrument = 5
    assert next(stream)["instrument"] == 5
    assert pedal.sent == [(93, 1)]
    stream.close()


def test_monitor_does_not_change_revision_or_send_commands(control, monkeypatch):
    live = importlib.import_module("visor_vivo")
    monkeypatch.setattr(live, "check_device", lambda: None)
    pedal = Panel()
    record = bytearray(59)
    record[37:39] = bytes(pedal.levels)
    pedal.last_settings = bytes(record)
    commands = control.Commands()
    stream = live.frames(
        live.SlotIndex(),
        interval=0,
        pedal_factory=lambda timeout: nullcontext(pedal),
        commands=commands,
    )
    first = next(stream)
    assert first["activity"]["rows"] == []
    pedal.on_control(0xBF, 86, 16)
    pedal.on_control(0xBF, 87, 42)
    record[7] = 42
    pedal.last_settings = bytes(record)
    event = next(stream)
    assert "patch" not in event and "revision" not in event
    rows = event["activity"]["rows"]
    assert [(r["label"], r["value"]) for r in rows] == [
        ("Sin identificar · byte 7", "0 → 42"),
        ("MIDI · canal 16", "CC86 = 16 · CC87 = 42"),
    ]
    assert not pedal.sent
    future = Future()
    commands.queue.put((float("inf"), {**cmd("scene", 2), "revision": first["revision"]}, future))
    second = next(stream)
    assert future.result()["ok"] and pedal.sent == [(93, 1)]
    assert second["activity"]["rows"][0]["value"] == "S1 → S2"
    assert second["activity"]["rows"][1:] == rows
    assert first["activity"]["rows"] == []
    stream.close()


@pytest.mark.parametrize("scene", [1, 2, 3])
def test_ctrl_affects_only_the_selected_scene(control, scene):
    pedal = Panel()
    pedal.scene = scene
    data = bytearray(pedal.raw[scene])
    data[316] = 16
    pedal.raw[scene] = bytes(data)
    original = control.observe(pedal)
    state, ack = control.execute(pedal, original, cmd("ctrl", "SCENE"))
    assert ack["ok"]
    data[316] = 17
    assert state.raw == {**original.raw, scene: bytes(data)}
    assert control.execute(pedal, state, cmd("ctrl", "SCENE"))[1]["ok"]
    state, ack = control.execute(pedal, state, cmd("ctrl", "TAP"))
    assert ack["ok"] and state == original
    pedal.scene = scene % 3 + 1
    with pytest.raises(ValueError, match="escena"):
        control.execute(pedal, state, cmd("ctrl", "SCENE"))
    assert pedal.sent == [("ctrl", "SCENE"), ("ctrl", "TAP")]


def test_ctrl_detects_changes_in_other_scenes(control, monkeypatch):
    pedal = Panel()
    data = bytearray(pedal.raw[1])
    data[316] = 16
    pedal.raw[1] = bytes(data)
    assign = pedal.assign_footswitch

    def unexpected(value):
        assign(value)
        pedal.raw[2] = pedal.raw[1]

    monkeypatch.setattr(pedal, "assign_footswitch", unexpected)
    now = iter([0, 1])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    _, ack = control.execute(pedal, control.observe(pedal), cmd("ctrl", "SCENE"))
    assert not ack["ok"]


def test_roundtrip_without_any_preset_write(control):
    pedal = Panel()
    state = control.observe(pedal)
    for scene in [2, 3, 1]:
        state, ack = control.execute(pedal, state, cmd("scene", scene))
        assert ack["ok"] and state.scene == scene and state.raw == pedal.stored
    assert pedal.sent == [(93, 1), (93, 2), (93, 0)]
    pedal.scene = 2
    state = control.observe(pedal)
    state, ack = control.execute(pedal, state, cmd("param", 33, block="NG", key="sens"))
    assert ack["ok"] and state.raw[2][3] == 33
    state, ack = control.execute(pedal, state, cmd("block", False, block="NG"))
    assert ack["ok"] and state.raw[2][0] == 0
    state, ack = control.execute(pedal, state, cmd("exp", 79))
    assert ack["ok"] and state.raw[2][3] == 79
    assert state.raw[1] == pedal.stored[1] and state.raw[3] == pedal.stored[3]
    n = len(pedal.sent)
    _, ack = control.execute(pedal, state, cmd("preset", "99C", discard=False))
    assert ack["dirty"] and len(pedal.sent) == n
    new, ack = control.execute(pedal, state, cmd("preset", "99C", discard=True))
    assert ack["ok"] and new.slot == 296
    assert pedal.sent[n:] == [(84, 98), (85, 2)]


def test_invalid_or_stale_requests_do_not_send(control):
    pedal = Panel()
    state = control.observe(pedal)
    for command in [
        cmd("scene", True),
        cmd("scene", 4),
        cmd("ctrl", "TAP"),
        cmd("ctrl", "DLY"),
        cmd("ctrl", 17),
        cmd("ctrl", ["SCENE"]),
        cmd("save", 1),
        cmd("cc", 0),
        cmd("preset", "00B", discard=False),
        cmd("block", 1, block="NG"),
        cmd("param", 112, block="NG", key="sens"),
        cmd("scene", 2, extra=True),
    ]:
        with pytest.raises((TypeError, ValueError)):
            control.execute(pedal, state, command)
    worker = control.Commands()
    for deadline, revision in [(0, "now"), (float("inf"), "old")]:
        future = Future()
        worker.queue.put((deadline, cmd("scene", 2), future))
        assert worker.process(pedal, state, revision) == state
        assert not future.result()["ok"]
    pedal.scene = 3
    with pytest.raises(ValueError, match="escena"):
        control.execute(pedal, state, cmd("scene", 2))
    assert not pedal.sent


def test_failed_confirmation_does_not_claim_success(control, monkeypatch):
    pedal = Panel()
    monkeypatch.setattr(pedal, "send_cc", lambda *args: None)
    now = iter([0, 2])
    monkeypatch.setattr(control.time, "monotonic", lambda: next(now))
    state, ack = control.execute(pedal, control.observe(pedal), cmd("scene", 2))
    assert not ack["ok"] and state.scene == 1
