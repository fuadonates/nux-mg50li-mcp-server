import json
from pathlib import Path

import pytest
from test_preset_builder import SPEC, _backup

from nux_mg50_mcp.cli import main
from nux_mg50_mcp.midi import setlist
from nux_mg50_mcp.midi.preset_builder import build_scenes

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "setlist-ejemplo.json"


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.delenv("NUX_SPECS_DIR", raising=False)


def _song(**extra):
    return {"title": "Tema", "preset": "97C", **extra}


def test_example_plan_from_repo_specs():
    plan = setlist.build_plan(json.loads(EXAMPLE.read_text("utf-8")), "specs")
    assert plan["warnings"] == [] and plan["source"] == ["spec"]
    first, second = plan["songs"][:2]
    assert (
        first["preset_name"] == "SLOWDIVE ALISON"
        and first["how_to_get_there"] == "Banco 97, pisa C"
    )
    assert second["how_to_get_there"] == "DOWN x2 hasta banco 95, pisa B"
    assert first["sections"][0]["does"] == "sin Turbo OD"
    final = first["sections"][3]["does"]
    assert final.startswith("con Turbo OD;") and "MOD ST.Chorus pasa a Flanger" in final
    assert "Hall decay 85 a 100" in final
    assert plan["songs"][3]["how_to_get_there"] == "Mismo banco, pisa B"
    # specs are not proof of what the pedal holds, so nothing is offered for arranging
    assert plan["arrange_presets"] == []


def test_validation_errors():
    with pytest.raises(ValueError, match="songs"):
        setlist.build_plan({"songs": []}, "specs")
    with pytest.raises(ValueError, match="needs a preset"):
        setlist.build_plan({"songs": [{"title": "X"}]}, "specs")
    with pytest.raises(ValueError, match="not valid"):
        setlist.build_plan({"songs": [_song(preset="100A")]}, "specs")
    with pytest.raises(ValueError, match="scene must be 1, 2 or 3"):
        setlist.build_plan({"songs": [_song(sections=[{"scene": 4}])]}, "specs")
    with pytest.raises(ValueError, match="bpm"):
        setlist.build_plan({"songs": [_song(bpm="rápido")]}, "specs")
    with pytest.raises(ValueError, match="source"):
        setlist.build_plan({"songs": [_song()]}, "pedal")


def test_scene_accepts_s_prefix_and_lowercase_slot():
    plan = setlist.build_plan(
        {"songs": [_song(preset="97c", sections=[{"name": "Coro", "scene": "S3"}])]}, "specs"
    )
    assert plan["songs"][0]["preset"] == "97C"
    assert plan["songs"][0]["sections"][0]["scene"] == 3


def test_warnings_for_wrong_name_unknown_slot_and_test_slot(tmp_path, monkeypatch):
    monkeypatch.setenv("NUX_SPECS_DIR", str(tmp_path / "specs"))
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "89C.json").write_text(json.dumps(SPEC | {"slot": "89C"}))
    plan = setlist.build_plan(
        {
            "songs": [
                _song(preset="89C", preset_name="OTRO"),
                _song(title="Sin preset", preset="12A"),
            ]
        },
        "specs",
    )
    text = " | ".join(plan["warnings"])
    assert "89C se llama REVERSO LUSH, no OTRO" in text
    assert "slot de prueba" in text
    assert "no encuentro el preset 12A" in text
    assert plan["arrange_presets"] == []


def test_backup_source_reads_what_the_pedal_holds(tmp_path):
    scenes = build_scenes(SPEC, _backup())["scenes"]
    folder = tmp_path / "bk"
    folder.mkdir()
    full = {
        "kind": "full",
        "complete": True,
        "slots": {
            "91C": {
                "name": "REVERSO LUSH",
                "scene_bytes": {str(n): scenes[n].hex() for n in (1, 2, 3)},
            }
        },
    }
    (folder / "full_01A-99C_20261213-000000_01.json").write_text(json.dumps(full))
    plan = setlist.build_plan(
        {"songs": [_song(preset="91C", sections=[{"scene": 1}, {"scene": 2}, {"scene": 3}])]},
        "backup",
    )
    song = plan["songs"][0]
    assert plan["source"] == ["respaldo"] and song["preset_name"] == "REVERSO LUSH"
    assert song["sections"][0]["does"] == "sin Rose Comp"
    assert song["sections"][1]["does"] == "con Rose Comp"
    assert "Reverse mix 25 a 50" in song["sections"][2]["does"]
    assert song["exp"] and "Reverse" in song["exp"]
    assert plan["arrange_presets"] == [{"slot": "91C", "name": "REVERSO LUSH"}]


def test_backup_source_without_backups_fails():
    with pytest.raises(RuntimeError, match="no full backup"):
        setlist.build_plan({"songs": [_song()]}, "backup")


def test_sheet_files_escape_html(tmp_path):
    data = {"title": "Show <b>", "songs": [_song(title="A & B", notes="<script>")]}
    out = setlist.write_sheet(data, "specs")
    page = Path(out["html"]).read_text("utf-8")
    assert "A &amp; B" in page and "<script>" not in page and "Show &lt;b&gt;" in page
    assert Path(out["markdown"]).read_text("utf-8").startswith("# Show <b>")
    again = setlist.write_sheet(data, "specs")
    assert again["folder"] != out["folder"]


def test_cli_prints_markdown(capsys):
    assert main(["setlist", str(EXAMPLE), "--source", "specs"]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("# Ensayo de ejemplo") and "| 2 | Only Shallow" in printed


def test_parallel_spec_names_branch_b_blocks():
    plan = setlist.build_plan(
        {"songs": [_song(preset="99C", preset_name="JC AC DOBLE", sections=[{"scene": 3}])]},
        "specs",
    )
    song = plan["songs"][0]
    assert "Class A30 gain 55 a 75" in song["sections"][0]["does"]
    assert "Class A30" in song["chain"] and "DIV" in song["chain"]
    assert "?" not in " ".join(song["chain"])


def test_backup_keys_second_copy_of_a_block():
    chain = [
        {"block": "AMP", "model": "Jazz Clean", "on": True, "params": {}},
        {"block": "AMP", "model": "Class A30", "on": False, "params": {}},
    ]
    assert list(setlist._keyed(chain)) == ["AMP", "AMP2"]


def test_float_scene_and_malformed_spec(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="scene must be"):
        setlist.build_plan({"songs": [_song(sections=[{"scene": 3.0}])]}, "specs")
    monkeypatch.setenv("NUX_SPECS_DIR", str(tmp_path / "specs"))
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "x.json").write_text(json.dumps({"slot": "97C", "chain": ["AMP"]}))
    plan = setlist.build_plan({"songs": [_song()]}, "specs")
    assert len(plan["warnings"]) == 1 and "mal formado" in plan["warnings"][0]


def test_navigation_counts_banks():
    assert setlist._navigation("99C", "01A") == "DOWN x98 hasta banco 01, pisa A"
    assert setlist._navigation("95B", "95B") == "Mismo preset"


def test_spec_summary_reads_enabled_and_model_dicts():
    spec = {
        "slot": "89C",
        "name": "X",
        "chain": [
            {"block": "EFX", "model": "Muff Fuzz", "enabled": False, "params": {"sustain": 70}},
            {"block": "RVB", "model": "Hall", "params": {"level": 40}},
        ],
        "scenes": {
            "2": {"on": ["EFX"], "models": {"RVB": {"model": "Room", "params": {"level": 30}}}}
        },
    }
    info = setlist._from_spec(spec)
    assert setlist._describe(info["scenes"][1]) == "sin Muff Fuzz"
    assert setlist._describe(info["scenes"][2]) == "con Muff Fuzz; RVB Hall pasa a Room"
