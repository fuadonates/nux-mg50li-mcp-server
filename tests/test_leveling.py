import json
from pathlib import Path

import pytest

from nux_mg50_mcp.midi import leveling, levels, pedal_tools


def _fake_match(calls, fail=None):
    def fake(
        slots,
        target=-20.0,
        tolerance=1.0,
        scenes=None,
        di_file=None,
        device=None,
        targets=None,
        _rtmidi_module=None,
        _play=None,
    ):
        label = slots[0]
        calls.append(label)
        if fail and label == fail:
            raise RuntimeError(
                f"{label} came back silent: put the pedal in REAMP mode "
                "(knob 4 > big knob > SEL REAMP)"
            )
        scene = (scenes or [1, 2, 3])[0]
        return {
            "target_lufs": target,
            "di": di_file or "synthetic riff",
            "measurements": [
                {
                    "slot": label,
                    "name": f"P {label}",
                    "scene": scene,
                    "lufs": -23.0,
                    "target_lufs": target,
                    "ir_level": 50,
                    "changed": ["IR level 50->60"],
                    "new_lufs": -20.0,
                }
            ],
            "proposals": [
                {
                    "slot": label,
                    "expect_name": f"P {label}",
                    "changes": [{"block": "IR", "param": "level", "value": 60, "scenes": [scene]}],
                }
            ],
            "saved": False,
            "note": "apply a proposal with nux_pedal_set_params after the user's OK",
        }

    return fake


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    return backups


def test_expand_slots_accepts_labels_ranges_and_repeats():
    assert leveling.expand_slots(["91C", "91C", "92A-92C"]) == ["91C", "92A", "92B", "92C"]
    assert leveling.expand_slots(["89C-91A"]) == ["89C", "90A", "90B", "90C", "91A"]
    assert len(leveling.expand_slots(["01A-99C"])) == 297
    # the range covers labels a hand-written list would forget (banks are 3 slots)
    assert leveling.expand_slots(["90C-91B"]) == ["90C", "91A", "91B"]
    for bad in ("92C-91A", "91D", "91C-", "91C-92A-93B", "nope"):
        with pytest.raises(ValueError):
            leveling.expand_slots([bad])


def test_batch_leveling_keeps_history_and_writes_report(env, monkeypatch):
    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))
    first = leveling.run_leveling(["91C", "92A"], target=-20.0, tolerance=1.0, scenes=[1])
    assert first["status"] == "ok" and calls == ["91C", "92A"]
    assert first["slots"] == ["91C", "92A"]
    assert [m["slot"] for m in first["measurements"]] == ["91C", "92A"]
    assert len(first["proposals"]) == 2
    assert first["saved"] is False and first["applied"] == [] and first["errors"] == []
    report, history_path = Path(first["report"]), Path(first["history"])
    assert report.is_file() and history_path.is_file()
    text = report.read_text(encoding="utf-8")
    assert "Objetivo: -20.0 LUFS (±1.0)" in text
    assert "| 91C | P 91C | S1 | -20.0 | -23.0 | -20.0 | IR level 50->60 |" in text
    assert "No se guardó nada en la pedalera." in text
    history = json.loads(history_path.read_text(encoding="utf-8"))
    assert len(history["runs"]) == 1
    second = leveling.run_leveling(["92A"], scenes=[2])
    assert second["run_id"] != first["run_id"]
    history = json.loads(history_path.read_text(encoding="utf-8"))
    assert len(history["runs"]) == 2
    assert [r["id"] for r in history["runs"]] == [first["run_id"], second["run_id"]]
    text2 = Path(second["report"]).read_text(encoding="utf-8")
    assert "## Historial (LUFS antes de cada corrida)" in text2
    assert "91C" in text2 and "92A" in text2
    assert "92A | S1" in text2 and "92A | S2" in text2


def test_batch_leveling_aborts_on_error_and_keeps_partial_measurements(env, monkeypatch):
    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls, fail="92A"))
    out = leveling.run_leveling(["91C", "92A", "92B"], scenes=[1])
    assert out["status"] == "aborted" and calls == ["91C", "92A"]
    assert [m["slot"] for m in out["measurements"]] == ["91C"]
    assert out["errors"][0]["slot"] == "92A" and "REAMP" in out["errors"][0]["error"]
    assert out["saved"] is False
    report = Path(out["report"]).read_text(encoding="utf-8")
    assert "Estado: aborted" in report and "## Errores" in report and "92A" in report


def test_batch_leveling_apply_saves_proposals(env, monkeypatch):
    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))
    saved = []

    def fake_set_params(slot, expect_name, changes, _rtmidi_module=None):
        saved.append((slot, expect_name, changes))
        return {"verified": True, "backup": f"params_{slot}.json"}

    monkeypatch.setattr(pedal_tools, "set_params", fake_set_params)
    out = leveling.run_leveling(["91C"], scenes=[1], apply=True)
    assert out["status"] == "ok" and out["saved"] is True
    assert out["applied"] == [{"slot": "91C", "verified": True, "backup": "params_91C.json"}]
    assert saved[0][0] == "91C" and saved[0][1] == "P 91C"
    assert saved[0][2][0]["block"] == "IR" and saved[0][2][0]["value"] == 60
    report = Path(out["report"]).read_text(encoding="utf-8")
    assert "## Aplicado a la pedalera" in report and "params_91C.json" in report


def test_batch_leveling_apply_failure_is_reported(env, monkeypatch):
    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))

    def refuse(slot, expect_name, changes, _rtmidi_module=None):
        raise RuntimeError(f"slot {slot} holds something else")

    monkeypatch.setattr(pedal_tools, "set_params", refuse)
    out = leveling.run_leveling(["91C"], scenes=[1], apply=True)
    assert out["status"] == "apply_failed" and out["saved"] is False
    assert out["applied"] == [] and out["errors"][0]["slot"] == "91C"
    assert out["measurements"]  # the measurement is still in the report


def test_batch_leveling_validates_arguments(env):
    with pytest.raises(ValueError, match="at least one slot"):
        leveling.run_leveling([])
    with pytest.raises(ValueError, match="scenes"):
        leveling.run_leveling(["91C"], scenes=[4])
    with pytest.raises(ValueError, match="target"):
        leveling.run_leveling(["91C"], target=-1)
    with pytest.raises(ValueError, match="tolerance"):
        leveling.run_leveling(["91C"], tolerance=-1)
    with pytest.raises(ValueError, match="backwards"):
        leveling.run_leveling(["92C-91A"])


def test_cli_level_prints_json_and_writes_report(env, monkeypatch, capsys):
    from nux_mg50_mcp import cli

    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))
    assert cli.main(["level", "91C", "92A", "--scenes", "1", "--target", "-21"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok" and out["slots"] == ["91C", "92A"]
    assert out["target_lufs"] == -21.0 and out["saved"] is False
    assert Path(out["report"]).is_file() and calls == ["91C", "92A"]


def test_parse_targets_accepts_json_strings_files_and_mixed_shapes(tmp_path):
    assert leveling.parse_targets(None) is None
    parsed = leveling.parse_targets('{"91C": {"1": -20, "2": -21, "3": -18}, "92A": -21}')
    assert parsed == {
        "91C": {1: -20.0, 2: -21.0, 3: -18.0},
        "92A": {1: -21.0, 2: -21.0, 3: -21.0},
    }
    assert leveling.parse_targets({"91C:2": -19, "91C:s3": -18}) == {"91C": {2: -19.0, 3: -18.0}}
    assert leveling.parse_targets({"92A-92B": -22}) == {
        "92A": {1: -22.0, 2: -22.0, 3: -22.0},
        "92B": {1: -22.0, 2: -22.0, 3: -22.0},
    }
    path = tmp_path / "targets.json"
    path.write_text(json.dumps({"91C": {"2": -21}}), encoding="utf-8")
    assert leveling.parse_targets(str(path)) == {"91C": {2: -21.0}}
    for bad in (
        "",
        "not json",
        "{}",
        {"91C": {"4": -20}},
        {"91C": {"2": "loud"}},
        {"91C": -1},
        {"nope": -20},
        {"91C:0": -20},
    ):
        with pytest.raises(ValueError):
            leveling.parse_targets(bad)


def test_batch_leveling_passes_scene_targets_and_records_them(env, monkeypatch):
    seen = {}

    def fake(
        slots,
        target=-20.0,
        tolerance=1.0,
        scenes=None,
        di_file=None,
        device=None,
        targets=None,
        _rtmidi_module=None,
        _play=None,
    ):
        label = slots[0]
        seen[label] = (target, dict(targets or {}))
        scene = (scenes or [1, 2, 3])[0]
        scene_target = (targets or {}).get(scene, target)
        return {
            "target_lufs": target,
            "di": "synthetic riff",
            "measurements": [
                {
                    "slot": label,
                    "name": f"P {label}",
                    "scene": scene,
                    "lufs": -23.0,
                    "target_lufs": scene_target,
                    "changed": ["IR level 50->60"],
                    "new_lufs": scene_target,
                }
            ],
            "proposals": [],
            "saved": False,
        }

    monkeypatch.setattr(levels, "match_levels", fake)
    targets = '{"91C": {"1": -20, "2": -21}, "92A": -18}'
    out = leveling.run_leveling(["91C", "92A"], scenes=[1, 2], targets=targets)
    assert seen["91C"] == (-20.0, {1: -20.0, 2: -21.0})
    assert seen["92A"] == (-20.0, {1: -18.0, 2: -18.0, 3: -18.0})
    assert out["target_lufs"] == -20.0
    assert out["targets"] == {
        "91C": {"1": -20.0, "2": -21.0},
        "92A": {"1": -18.0, "2": -18.0, "3": -18.0},
    }
    assert [m["target_lufs"] for m in out["measurements"]] == [-20.0, -18.0]
    report = Path(out["report"]).read_text(encoding="utf-8")
    assert "Objetivo base: -20.0 LUFS; por escena: 91C S1 -20, 91C S2 -21" in report
    assert "| 91C | P 91C | S1 | -20.0 | -23.0 | -20.0 |" in report
    assert "| 92A | P 92A | S1 | -18.0 | -23.0 | -18.0 |" in report
    history = json.loads(Path(out["history"]).read_text(encoding="utf-8"))
    assert history["runs"][0]["targets"] == out["targets"]


def test_cli_level_targets_accepts_json_and_keeps_target_default(env, monkeypatch, capsys):
    from nux_mg50_mcp import cli

    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))
    targets = json.dumps({"91C": {"1": -21, "2": -18}})
    assert cli.main(["level", "91C", "--scenes", "1", "--targets", targets]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["target_lufs"] == -20.0
    assert out["targets"]["91C"]["1"] == -21.0
    assert "por escena: 91C S1 -21" in Path(out["report"]).read_text(encoding="utf-8")
    assert cli.main(["level", "91C", "--scenes", "1", "--target", "-21"]) == 0
    plain = json.loads(capsys.readouterr().out)
    assert plain["target_lufs"] == -21.0 and plain["targets"] == {}


def test_parse_targets_accepts_explicit_slots_and_scene_maps(tmp_path):
    parsed = leveling.parse_targets('{"91C:2": -21, "92A": {"S3": -18, "1": -20}, "93A": -19}')
    assert parsed == {
        "91C": {2: -21.0},
        "92A": {1: -20.0, 3: -18.0},
        "93A": {1: -19.0, 2: -19.0, 3: -19.0},
    }
    path = tmp_path / "objetivos.json"
    path.write_text('{"91C": {"1": -20}}', encoding="utf-8")
    assert leveling.parse_targets(str(path)) == {"91C": {1: -20.0}}
    assert leveling.parse_targets({"91C": -22}) == {"91C": {1: -22.0, 2: -22.0, 3: -22.0}}


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("   ", "non-empty JSON object"),
        ("no-existe-objetivos.json", "existing JSON file"),
        ("{roto", "existing JSON file"),
        ("[]", "non-empty JSON object"),
        ("{}", "non-empty JSON object"),
        ('{"ZZ:2": -20}', "invalid targets slot"),
        ('{"91C-92A:2": -20}', "must be a single slot"),
        ('{"91C:4": -20}', "must be 1, 2 or 3"),
        ('{"91C:1": "alto"}', "must be a number"),
        ('{"91C:1": true}', "must be a number"),
        ('{"91C:1": -5}', "between -40 and -6"),
        ('{"91C": true}', "must be a number or a scene map"),
        ('{"91C": []}', "must be a number -40..-6 or a scene map"),
        ('{"91C": {}}', "must be a number -40..-6 or a scene map"),
        ('{"ZZ": -20}', "invalid targets slot"),
        ('{"91C": {"4": -20}}', "must be 1, 2 or 3"),
        ('{"91C": {"1": true}}', "must be a number"),
        ('{"91C": {"1": -3}}', "between -40 and -6"),
    ],
)
def test_parse_targets_rejects_malformed_values(raw, message):
    with pytest.raises(ValueError, match=message):
        leveling.parse_targets(raw)


def test_parse_targets_reports_unreadable_json_file(tmp_path):
    path = tmp_path / "roto.json"
    path.write_text("{no es json", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read targets file"):
        leveling.parse_targets(str(path))


def test_leveling_recovers_from_corrupt_history_and_renders_empty_rows(env, monkeypatch):
    folder = leveling.leveling_dir()
    history = folder / "historial.json"
    history.write_text("{corrupto", encoding="utf-8")
    assert leveling._read_history(history) == {"runs": []}
    history.write_text('{"runs": "no es una lista"}', encoding="utf-8")
    assert leveling._read_history(history) == {"runs": []}
    calls = []
    monkeypatch.setattr(levels, "match_levels", _fake_match(calls))
    out = leveling.run_leveling(["91C"], scenes=[1])
    assert out["status"] == "ok"
    saved = json.loads(history.read_text(encoding="utf-8"))
    assert [r["id"] for r in saved["runs"]] == [out["run_id"]]
    run = {
        "id": "vacio",
        "at": "2026-12-14T11:00:00",
        "target_lufs": -20.0,
        "tolerance": 1.0,
        "di": "riff",
        "scenes": [1],
        "status": "aborted",
        "measurements": [],
        "proposals": [],
        "errors": [{"slot": "92A", "error": "sin REAMP"}],
        "saved": False,
    }
    old = {"runs": [{"id": "viejo", "measurements": [{"slot": "91C", "scene": 1, "lufs": None}]}]}
    text = leveling.render_markdown(run, old)
    assert "sin mediciones" in text and "## Errores" in text and "No se guardó nada" in text
