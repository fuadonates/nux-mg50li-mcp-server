import json

from nux_mg50_mcp.midi import auto_backup

SCENE = 343


def _scene(name, amp_gain=40, dly_on=1):
    data = bytearray(SCENE)
    data[0:18] = bytes([1, 4, 4, 0, 0, amp_gain, 30, 37, 32]) + bytes(9)  # Twin Rvb
    data[18:36] = bytes([dly_on, 7, 3, 40, 30, 20, 6]) + bytes(11)  # Tape Echo
    data[308] = 15
    data[318 : 318 + len(name)] = name.encode()
    return data.hex()


def _slot(name, **kw):
    return {"name": name, "scene_bytes": {str(n): _scene(name, **kw) for n in (1, 2, 3)}}


def test_slot_changes_names_params_and_switches():
    before = _slot("MURO FUZZ")
    after = _slot("MURO FUZZ", amp_gain=45)
    after["scene_bytes"]["2"] = _scene("MURO FUZZ", dly_on=0)
    lines = auto_backup.slot_changes("90A", before, after)
    # scenes with the same change are listed together
    assert lines == ["escenas 1 y 3, AMP gain: 40 -> 45", "escena 2, DLY: on -> off"]


def test_slot_changes_new_and_deleted():
    empty = _slot("USER'S EMPTY")
    assert auto_backup.slot_changes("99C", empty, _slot("JC AC DOBLE")) == [
        "nuevo preset: JC AC DOBLE"
    ]
    assert auto_backup.slot_changes("99C", _slot("X"), empty) == ["borrado (era X)"]


def test_report_lists_changed_slots(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    for file, gain in (("full_a.json", 40), ("full_b.json", 50)):
        (tmp_path / file).write_text(
            json.dumps(
                {"kind": "full", "complete": True, "slots": {"90A": _slot("M", amp_gain=gain)}}
            )
        )
    result = {
        "file": "full_b.json", "slots_read": 1, "used": 1, "empty": 0, "complete": True,
        "compared_with": "full_a.json",
        "changed": [{"slot": "90A", "name_a": "M", "name_b": "M", "bytes_changed": 3}],
    }  # fmt: skip
    text = auto_backup.report(result)
    assert "## 1 slots cambiaron" in text
    assert "- escenas 1, 2 y 3, AMP gain: 40 -> 50" in text
    assert "Sin cambios" in auto_backup.report({**result, "changed": []})
    assert "Primer respaldo" in auto_backup.report({**result, "compared_with": None})


def test_watch_backs_up_once_per_connection_and_retries():
    present = iter([False, True, True, True, False, True])
    outcomes = iter([RuntimeError("Close NUX Audio first"), None, None])
    runs, logs = [], []

    def run():
        outcome = next(outcomes)
        if outcome:
            raise outcome
        runs.append(1)
        return {"file": "full_x.json", "changed": [], "report": "cambios.md"}

    auto_backup.watch(
        log=logs.append,
        _present=lambda: next(present),
        _run=run,
        _sleep=lambda s: None,
        _max_polls=6,
    )
    # poll 2 fails (NUX Audio open), poll 3 backs up, poll 4 skips, poll 5 unplugged,
    # poll 6 is a new connection
    assert len(runs) == 2
    assert logs[0].startswith("respaldo pendiente")
    assert "pedalera desconectada" in logs


def test_watch_survives_any_error_and_logs_it_once():
    present = iter([True, True, True])
    logs = []

    def run():
        raise ValueError("bad json")

    auto_backup.watch(
        log=logs.append, _present=lambda: next(present), _run=run,
        _sleep=lambda s: None, _max_polls=3,
    )  # fmt: skip
    assert logs == ["respaldo pendiente: bad json"]


def test_watch_retries_an_incomplete_backup():
    runs = []

    def run():
        runs.append(1)
        return {"file": "f", "changed": [], "report": "r", "complete": len(runs) > 1}

    auto_backup.watch(
        log=lambda m: None, _present=lambda: True, _run=run,
        _sleep=lambda s: None, _max_polls=4,
    )  # fmt: skip
    assert len(runs) == 2
