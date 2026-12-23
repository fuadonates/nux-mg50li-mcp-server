import json

import pytest

from nux_mg50_mcp.midi import firmware_prep, pedal_tools


def _full(folder, name, slots, complete=True):
    (folder / name).write_text(json.dumps({"kind": "full", "complete": complete, "slots": slots}))


def _slot(name, byte=0):
    return {"name": name, "scene_bytes": {n: bytes([byte] * 4).hex() for n in "123"}}


@pytest.fixture
def pedal(tmp_path, monkeypatch):
    """Fake pedal: backup_all writes a full JSON from state['slots']."""
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path))
    state = {
        "slots": {"90A": _slot("MURO FUZZ"), "99C": _slot("USER'S EMPTY")},
        "irs": [{"slot": "U61", "name": "AC30 MCP", "loaded": True}],
        "amps": [{"slot": 1, "name": "USER AMP 01"}, {"slot": 2, "name": "MI AMP 2"}],
        "n": 0,
        "complete": True,
    }

    def backup_all(_rtmidi_module=None):
        state["n"] += 1
        name = f"full_01A-99C_test_{state['n']:02d}.json"
        _full(tmp_path, name, state["slots"], state["complete"])
        used = {k: v["name"] for k, v in state["slots"].items() if v["name"] != "USER'S EMPTY"}
        return {
            "file": name,
            "complete": state["complete"],
            "error": None if state["complete"] else "stopped after 1 slots: timeout",
            "used": len(used),
            "empty": len(state["slots"]) - len(used),
            "user_presets": used,
        }

    def list_user_irs(_rtmidi_module=None):
        return {"loaded": state["irs"], "empty": []}

    def list_user_amps(_rtmidi_module=None):
        return {"amps": state["amps"]}

    monkeypatch.setattr(pedal_tools, "backup_all", backup_all)
    monkeypatch.setattr(pedal_tools, "list_user_irs", list_user_irs)
    monkeypatch.setattr(pedal_tools, "list_user_amps", list_user_amps)
    return state


def test_prepare_writes_folder_with_backup_irs_and_checklist(tmp_path, pedal):
    out = firmware_prep.prepare()
    folder = tmp_path / "firmware" / out["folder"].split("firmware")[-1].strip("/\\")
    assert out["ok"] and out["user_irs"] == ["U61 AC30 MCP"]
    assert out["user_amps"] == ["01 USER AMP 01", "02 MI AMP 2"]
    assert (folder / out["backup"]).is_file()
    state = json.loads((folder / "estado.json").read_text(encoding="utf-8"))
    assert state["backup"] == out["backup"] and state["user_presets"] == {"90A": "MURO FUZZ"}
    amps = json.loads((folder / "amps.json").read_text(encoding="utf-8"))
    assert amps["amps"] == pedal["amps"] and amps["error"] is None
    readme = (folder / "LEEME.md").read_text(encoding="utf-8")
    assert "U61 AC30 MCP" in readme and ".mg50AllPreset" in readme
    assert "USER AMP 01" in readme
    assert "Por MIDI solo se lee el nombre" in readme and "impulso real" in readme
    assert "—" not in readme  # sin guion largo


def test_prepare_refuses_incomplete_backup(tmp_path, pedal):
    pedal["complete"] = False
    with pytest.raises(RuntimeError, match="NO actualices"):
        firmware_prep.prepare()
    assert not (tmp_path / "firmware").exists()


def test_prepare_survives_ir_read_error(tmp_path, pedal, monkeypatch):
    def broken(_rtmidi_module=None):
        raise RuntimeError("no answer")

    monkeypatch.setattr(pedal_tools, "list_user_irs", broken)
    out = firmware_prep.prepare()
    assert out["ok"] and out["ir_error"] == "no answer"


def test_prepare_survives_amp_read_error(tmp_path, pedal, monkeypatch):
    def broken(_rtmidi_module=None):
        raise RuntimeError("no answer")

    monkeypatch.setattr(pedal_tools, "list_user_amps", broken)
    out = firmware_prep.prepare()
    assert out["ok"] and out["amp_error"] == "no answer" and out["user_amps"] == []


def test_check_lists_erased_presets_and_irs(tmp_path, pedal):
    before = firmware_prep.prepare()
    pedal["slots"] = {"90A": _slot("USER'S EMPTY", 1), "99C": _slot("USER'S EMPTY")}
    pedal["irs"] = []
    pedal["amps"] = [{"slot": 1, "name": "USER AMP 01"}, {"slot": 2, "name": "OTRO"}]
    out = firmware_prep.check()
    assert out["before"] == before["backup"]
    assert out["changed_slots"] == ["90A"]
    assert [c["slot"] for c in out["changed_user_presets"]] == ["90A"]
    assert out["user_irs_missing"] == ["U61 AC30 MCP"]
    assert out["user_amps_missing"] == ["02 MI AMP 2"]


def test_check_restores_moved_backup_copy(tmp_path, pedal):
    before = firmware_prep.prepare()
    (tmp_path / before["backup"]).unlink()  # the user tidied the backup folder
    out = firmware_prep.check()
    assert out["changed"] == 0 and (tmp_path / before["backup"]).is_file()


def test_check_without_prep_says_so(tmp_path, pedal):
    with pytest.raises(RuntimeError, match="firmware-prep"):
        firmware_prep.check()


def test_cli_has_firmware_commands():
    from nux_mg50_mcp.cli import parser

    assert parser().parse_args(["firmware-prep"]).command == "firmware-prep"
    args = parser().parse_args(["firmware-check", "--from", "x"])
    assert str(args.prep) == "x"


def test_check_refuses_incomplete_after_backup(tmp_path, pedal):
    firmware_prep.prepare()
    pedal["complete"] = False
    with pytest.raises(RuntimeError, match="incompleto"):
        firmware_prep.check()


def test_check_rejects_backup_name_outside_folder(tmp_path, pedal):
    out = firmware_prep.prepare()
    state_path = next((tmp_path / "firmware").glob("antes_*")) / "estado.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["backup"] = "../../x.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ValueError, match="respaldo válido"):
        firmware_prep.check(out["folder"])


def test_check_says_when_ir_list_was_missing(tmp_path, pedal, monkeypatch):
    def broken(_rtmidi_module=None):
        raise RuntimeError("no answer")

    monkeypatch.setattr(pedal_tools, "list_user_irs", broken)
    firmware_prep.prepare()
    monkeypatch.setattr(pedal_tools, "list_user_irs", lambda _rtmidi_module=None: {"loaded": []})
    out = firmware_prep.check()
    assert out["user_irs_missing"] is None and "sin lista previa" in out["ir_error"]
