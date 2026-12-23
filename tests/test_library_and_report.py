"""Preset library (one .md per preset, history) and the day-by-day backup report."""

import json

from nux_mg50_mcp.midi import auto_backup, backup_report, library

SCENE = 343
EMPTY = "USER'S EMPTY"


def _scene(name, amp_gain=40, dly_on=1, gate=False):
    data = bytearray(SCENE)
    blocks = []
    if gate:
        blocks.append(bytes([1, 1, 0, 30, 40]) + bytes(13))  # Noise Gate
    blocks.append(bytes([1, 4, 4, 0, 0, amp_gain, 30, 37, 32]) + bytes(9))  # Twin Rvb
    blocks.append(bytes([dly_on, 7, 3, 40, 30, 20, 6]) + bytes(11))  # Tape Echo
    for i, block in enumerate(blocks):
        data[18 * i : 18 * i + 18] = block
    data[308] = 15
    data[318 : 318 + len(name)] = name.encode()
    return data.hex()


def _slot(name, **kw):
    return {"name": name, "scene_bytes": {str(n): _scene(name, **kw) for n in (1, 2, 3)}}


def _full(folder, stamp, slots, complete=True):
    path = folder / f"full_01A-99C_{stamp}_01.json"
    path.write_text(json.dumps({"kind": "full", "complete": complete, "slots": slots}))
    return path


def test_chain_change_says_what_was_added():
    lines = auto_backup.slot_changes("95B", _slot("LOVELESS"), _slot("LOVELESS", gate=True))
    assert lines == ["escenas 1, 2 y 3, cadena: se agregó NG Noise Gate"]


def test_library_writes_one_file_per_preset_and_history(tmp_path, monkeypatch):
    backups, lib = tmp_path / "bk", tmp_path / "lib"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    a = _full(backups, "20261212-100000", {"90A": _slot("MURO FUZZ"), "90B": _slot("CATEDRAL"),
                                           "90C": _slot(EMPTY)})  # fmt: skip
    first = library.write_library(backup_file=a.name, out_dir=lib)
    assert first["added"] == ["90A", "90B"] and not first["unchanged"]
    text = (lib / "90A.md").read_text("utf-8")
    assert text.startswith("# 90A MURO FUZZ\n")
    assert "| AMP | Twin Rvb | on | " in text and "gain 40" in text
    assert chr(0x2014) not in text
    assert not (lib / "90C.md").exists()
    assert "[90B](90B.md) | CATEDRAL" in (lib / "README.md").read_text("utf-8")
    assert "Primera versión: 2 presets" in (lib / "HISTORIAL.md").read_text("utf-8")

    # same data again: nothing changes, not even the history
    history = (lib / "HISTORIAL.md").read_text("utf-8")
    assert library.write_library(backup_file=a.name, out_dir=lib)["unchanged"]
    assert (lib / "HISTORIAL.md").read_text("utf-8") == history

    b = _full(backups, "20261213-100000", {"90A": _slot("MURO FUZZ", amp_gain=55),
                                           "90B": _slot(EMPTY), "90C": _slot("NUEVO")})  # fmt: skip
    second = library.write_library(backup_file=b.name, out_dir=lib)
    assert (second["added"], second["changed"], second["removed"]) == (["90C"], ["90A"], ["90B"])
    assert not (lib / "90B.md").exists()
    history = (lib / "HISTORIAL.md").read_text("utf-8")
    assert history.index("1 nuevo, 1 cambiado, 1 borrado") < history.index("Primera versión")
    assert "escenas 1, 2 y 3, AMP gain: 40 -> 55" in history
    assert "90B CATEDRAL: borrado de la pedalera" in history


def test_library_keeps_slots_outside_the_range(tmp_path, monkeypatch):
    backups, lib = tmp_path / "bk", tmp_path / "lib"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    a = _full(backups, "20261212-100000", {"01A": _slot("G-MAX"), "90A": _slot("MURO")})
    library.write_library(backup_file=a.name, out_dir=lib)
    b = _full(backups, "20261213-100000", {"90A": _slot("MURO")})
    out = library.write_library("90A", "90C", backup_file=b.name, out_dir=lib)
    assert out["unchanged"] and (lib / "01A.md").exists()


def test_report_days_backups_and_grouped_writes(tmp_path):
    _full(tmp_path, "20261212-195210", {"90A": _slot("MURO FUZZ")})
    _full(tmp_path, "20261213-051125", {"90A": _slot("MURO FUZZ", amp_gain=50)})
    _full(tmp_path, "20261213-080000", {"90A": _slot("MURO FUZZ")}, complete=False)
    _full(tmp_path, "20261213-153102", {"90A": _slot("MURO FUZZ", amp_gain=50)})
    for name in (
        "write_85A_20261212-043814_01.json",
        "write_85B_20261212-043819_01.json",
        "params_89C_20261213-153305_01.json",
        "ir_U63_20261213-040802_01.json",
        "gate_94C_aplicar.json",
    ):
        (tmp_path / name).write_text("{}")
    out = backup_report.write_report(tmp_path)
    assert out["backups"] == 3 and out["writes"] == 4 and out["days"] == 2
    md = (tmp_path / backup_report.MD_NAME).read_text("utf-8")
    assert md.index("## 2026-12-13") < md.index("## 2026-12-12")
    assert "05:11 respaldo: 1 slot cambió" in md
    assert "escenas 1, 2 y 3, AMP gain: 40 -> 50" in md
    assert "15:31 respaldo: sin cambios" in md
    assert "04:38 MCP, preset escrito: 85A, 85B" in md
    assert "04:08 MCP, IR de usuario cargado: U63" in md
    # writes and backups of a day appear in the order they happened
    assert md.index("04:08 MCP") < md.index("05:11 respaldo") < md.index("15:33 MCP")
    page = (tmp_path / backup_report.HTML_NAME).read_text("utf-8")
    assert page.startswith("<!DOCTYPE html>") and "MURO FUZZ" in page
    assert chr(0x2014) not in md + page


def test_report_with_no_backups(tmp_path):
    out = backup_report.write_report(tmp_path)
    assert out["latest"] is None
    assert "Todavía no hay respaldos" in (tmp_path / backup_report.MD_NAME).read_text("utf-8")


def test_auto_backup_rebuilds_the_report(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    monkeypatch.setattr("nux_mg50_mcp.midi.pedal_tools._check_ports", lambda: None)

    def fake_backup(_rtmidi_module=None):
        path = _full(tmp_path, "20261213-120000", {"90A": _slot("MURO")})
        return {"file": path.name, "slots_read": 1, "used": 1, "empty": 0,
                "complete": True, "compared_with": None, "changed": []}  # fmt: skip

    monkeypatch.setattr("nux_mg50_mcp.midi.pedal_tools.backup_and_compare", fake_backup)
    out = auto_backup.run_once()
    assert out["daily_report"].endswith(backup_report.HTML_NAME)
    assert (tmp_path / backup_report.HTML_NAME).exists()


def test_chain_change_wording():
    tw = {"block": "AMP", "model": "Twin Rvb"}
    dx = {"block": "AMP", "model": "Deluxe Rvb"}
    ng = {"block": "NG", "model": "Noise Gate"}
    md = {"block": "MOD", "model": "Phaser"}
    assert auto_backup._chain_change([tw], [dx]) == "AMP Twin Rvb -> Deluxe Rvb"
    assert auto_backup._chain_change([tw], [ng, md, tw]) == (
        "se agregaron NG Noise Gate, MOD Phaser"
    )
    assert auto_backup._merge_scenes(["escena 1, x", "escena 1, x", "escena 2, x"]) == [
        "escenas 1 y 2, x"
    ]


def test_report_skips_bad_names_and_history_survives_header_only(tmp_path, monkeypatch):
    (tmp_path / "write_01A_20261399-250000_01.json").write_text("{}")
    (tmp_path / "write_01A_20261212-100000_01.json").write_text("{}")
    assert backup_report.write_report(tmp_path)["writes"] == 1
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / library.HISTORY).write_text("# Historial de la biblioteca")
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    a = _full(tmp_path, "20261212-100000", {"90A": _slot("MURO")})
    out = library.write_library(backup_file=a.name, out_dir=lib)
    assert out["added"] == ["90A"]
    text = (lib / library.HISTORY).read_text("utf-8")
    assert "1 nuevo, 0 cambiados, 0 borrados" in text
    assert "Primera versión: 1 preset (90A a 90A)" in text
    assert "\r" not in (lib / "90A.md").read_bytes().decode()
