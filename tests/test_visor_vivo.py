"""Synthetic edit-buffer frames. No MIDI device, network service or personal data."""

import importlib
import threading
from email.message import Message
from io import BytesIO
from pathlib import Path
from queue import Queue
from types import SimpleNamespace

import pytest

from nux_mg50_mcp.midi.preset_builder import EXP_OFFSET, NAME_OFFSET


@pytest.fixture
def live(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("visor_vivo")


@pytest.mark.parametrize(
    "control,overrides,code",
    [
        (False, {}, 403),
        (True, {"Origin": "http://localhost:8765"}, 403),
        (True, {"Host": "other"}, 403),
        (True, {"Sec-Fetch-Site": "cross-site"}, 403),
        (True, {"Content-Type": "text/plain"}, 403),
        (True, {"Content-Length": "16385"}, 400),
        (True, {}, 409),
    ],
)
def test_control_requires_local_live_session(live, tmp_path, control, overrides, code):
    handler = live.make_handler(live.SlotIndex(), tmp_path, control)
    request = object.__new__(handler)
    request.server = SimpleNamespace(server_address=("127.0.0.1", 8765))
    request.path = "/control"
    request.headers = Message()
    headers = {
        "Origin": "http://127.0.0.1:8765",
        "Host": "127.0.0.1:8765",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "Content-Length": "2",
    }
    for key, value in (headers | overrides).items():
        request.headers[key] = value
    request.rfile = BytesIO(b"{}")
    request.wfile = BytesIO()
    results = []
    request.send_error = request.send_response = results.append
    request.send_header = lambda *args: None
    request.end_headers = lambda: None
    request.do_POST()
    assert results == [code]


def fake_scene(value=45):
    b = bytearray(343)
    b[:5] = bytes([1, 1, 0, value, 60])
    b[EXP_OFFSET : EXP_OFFSET + 3] = bytes([1, 0, 0])
    b[NAME_OFFSET : NAME_OFFSET + 4] = b"TEST"
    b[-1] = 50
    return bytes(b)


def test_live_uses_the_modified_scene_and_only_estimates_assigned_exp(live):
    a = dict.fromkeys((1, 2, 3), fake_scene())
    b = {**a, 2: fake_scene(77)}
    index = live.SlotIndex()
    f = live.snapshot(b, a, index)
    assert f["match"] == "unknown" and f["patch"]["slot"] == "???"
    assert f["change"] == {
        "scene": 2,
        "block": "NG",
        "param": "sens",
        "label": "sens 77",
        "exp": 77,
    }
    assert "scene_bytes" not in str(f)
    c = bytearray(b[2])
    c[4] = 43
    assert live.snapshot({**b, 2: bytes(c)}, b, index)["change"] == {
        "scene": 2,
        "block": "NG",
        "param": "decay",
        "label": "decay 43",
    }
    c[0] = 0
    assert live.snapshot({**b, 2: bytes(c)}, b, index)["change"]["label"] == "BYPASS"
    assert "scene" not in live.snapshot({**b, 3: fake_scene(79)}, a, index)["change"]


def test_exp_cannot_be_deduced_on_target_or_preset_change(live):
    a = fake_scene()
    for start, values in [
        (EXP_OFFSET, [1, 0, 1]),
        (1, [4]),
        (0, [0]),
        (3, [101]),
        (18, list(fake_scene()[:5])),
    ]:
        b = bytearray(fake_scene(99))
        b[start : start + len(values)] = bytes(values)
        assert live.exp_change(a, bytes(b)) is None
    new = bytearray(fake_scene(99))
    new[NAME_OFFSET : NAME_OFFSET + 4] = b"NEXT"
    frame = live.snapshot(
        dict.fromkeys((1, 2, 3), bytes(new)), dict.fromkeys((1, 2, 3), a), live.SlotIndex()
    )
    assert frame["change"] == {"label": "Preset"}


def test_unique_slot_by_content_or_name_and_no_guess_for_duplicates(live):
    index = live.SlotIndex()
    a = dict.fromkeys((1, 2, 3), fake_scene())
    b = {**a, 1: fake_scene(99)}
    index.keys[live.fingerprint(a)] = ["67C"]
    index.names["TEST"] = ["67C"]
    assert index.identify(a) == ("67C", "match")
    assert index.identify(b) == ("67C", "name")
    index.names["TEST"].append("01A")
    index.keys[live.fingerprint(a)].append("01A")
    assert index.identify(a) == ("???", "unknown")
    assert index.identify(b) == ("???", "unknown")


def test_read_only_stream_handles_loss_and_reconnection(monkeypatch, live):
    calls = []

    class Reader:
        def read_panel_settings(self):
            return None, None

        def read_panel(self):
            return bytes(8)

        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append("close")

        def read_scenes(self, index, *, edit_buffer):
            assert index == 0 and edit_buffer is True
            calls.append("read")
            if len(calls) == 2:
                raise TimeoutError
            return dict.fromkeys((1, 2, 3), fake_scene())

    monkeypatch.setattr(live, "check_device", lambda: None)
    monkeypatch.setattr(live.time, "sleep", lambda t: None)
    stream = live.frames(live.SlotIndex(), pedal_factory=Reader)
    assert next(stream)["patch"]["name"] == "TEST"
    assert not next(stream)["online"]
    assert next(stream)["reads"] == 2
    stream.close()
    assert calls == ["read", "read", "close", "read", "close"]


def test_two_windows_share_one_reader_and_release_on_last_close(monkeypatch, live):
    incoming = Queue()
    closed = threading.Event()
    opens = []
    reader = live.SharedReader(live.SlotIndex())

    def events(index, *, stop, commands=None):
        opens.append(index)
        try:
            yield {"online": True, "reads": 1, "patch": {"name": "TEST"}}
            while True:
                event = incoming.get(timeout=3)
                if event is None:
                    assert stop.wait(3)
                    return
                yield event
        finally:
            closed.set()

    monkeypatch.setattr(live, "frames", events)
    a = reader.subscribe()
    assert next(a)["patch"]["name"] == "TEST"
    incoming.put({"online": True, "reads": 9})
    assert next(a) == {"online": True, "reads": 9}
    b = reader.subscribe()
    assert next(b) == {"online": True, "reads": 9, "patch": {"name": "TEST"}}
    catalog = {"names": {"01A": "TEST"}}
    incoming.put({"online": True, "reads": 10, "catalog": catalog})
    assert next(a)["catalog"] == catalog
    incoming.put({"online": True, "reads": 11, "patch": {"name": "NEW"}})
    assert next(a)["patch"]["name"] == "NEW"
    incoming.put({"online": True, "reads": 17})
    assert next(a)["reads"] == 17
    # La ventana lenta saltó una actualización, recupera las escenas con el latido.
    assert next(b) == {"online": True, "reads": 17, "patch": {"name": "NEW"}, "catalog": catalog}
    a.close()
    assert not reader.stop.is_set()
    incoming.put({"online": False, "reason": "offline"})
    assert not next(b)["online"]
    c = reader.subscribe()
    assert next(c) == {"online": False, "reason": "offline"}
    c.close()
    incoming.put({"online": True, "reads": 18, "patch": {"name": "RECOVERED"}})
    assert next(b)["patch"]["name"] == "RECOVERED"
    incoming.put(None)
    b.close()
    assert closed.wait(3)
    assert opens == [reader.index]

    # Una apertura posterior empieza con una lectura nueva, sin datos de la anterior.
    closed.clear()
    d = reader.subscribe()
    assert next(d)["reads"] == 1
    incoming.put(None)
    d.close()
    assert closed.wait(3)
    assert opens == [reader.index, reader.index]


def test_monitor_limits_history_and_ignores_missing_samples(monkeypatch, live):
    monitor = live.PanelMonitor()
    state = SimpleNamespace(slot=0, scene=1)
    a = bytes(59)
    b = bytearray(a)
    b[1], b[37], b[38] = 5, 10, 2
    monitor.sample(a, None, state)
    monitor.sample(None, state, state)
    monitor.sample(bytes(b), state, state)
    assert not monitor.rows
    monitor.sample(a, state, state)
    assert [(r["label"], r["value"]) for r in monitor.rows] == [
        ("Brillo LED", "2 → 0"),
        ("Brillo LCD", "10 → 0"),
        ("Instrumento", "6 → 1"),
    ]
    now = iter([0, 1, 2, 3])
    monkeypatch.setattr(live.time, "monotonic", lambda: next(now))
    monitor.on_control(0xBF, 86, 50)
    monitor.on_control(0xBF, 87, 9)
    monitor.on_control(0xB0, 86, 51)
    monitor.on_control(0xBF, 87, 2)
    assert monitor.serial == 3
    for i in range(30):
        monitor.sample(a if i % 2 else bytes(b), state, state)
    assert len(monitor.rows) == 24
    assert monitor.rows[0]["id"] == 93
    assert monitor.session != live.PanelMonitor().session


def test_stop_releases_midi_without_an_extra_poll(monkeypatch, live):
    stop = threading.Event()
    calls = []

    class Reader:
        def read_panel_settings(self):
            return None, None

        def read_panel(self):
            return bytes(8)

        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append("closed")

        def read_scenes(self, index, *, edit_buffer):
            calls.append("read")
            return dict.fromkeys((1, 2, 3), fake_scene())

    monkeypatch.setattr(live, "check_device", lambda: None)
    stream = live.frames(live.SlotIndex(), pedal_factory=Reader, stop=stop)
    assert next(stream)["online"]
    stop.set()
    assert next(stream, None) is None
    assert calls == ["read", "closed"]


def test_exp_value_reports_the_current_target_of_every_scene(live):
    a = {1: fake_scene(12), 2: fake_scene(77), 3: fake_scene()}
    assert live.snapshot(a, None, live.SlotIndex())["exp_values"] == [12, 77, 45]
    unassigned = bytearray(fake_scene())
    unassigned[EXP_OFFSET] = 0
    assert live.exp_value(bytes(unassigned)) is None
    out_of_range = bytearray(fake_scene())
    out_of_range[3] = 101
    assert live.exp_value(bytes(out_of_range)) is None
