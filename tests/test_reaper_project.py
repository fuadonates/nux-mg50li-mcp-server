"""REAPER project from a setlist: layout, a well formed .RPP, markers that
nux_marcadores_a_midi.lua understands, and never overwriting a project."""

import json
import re
from pathlib import Path

import pytest

from nux_mg50_mcp.midi import reaper_project
from nux_mg50_mcp.midi.setlist import validate_setlist

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = json.loads((ROOT / "examples" / "setlist-ejemplo.json").read_text("utf-8"))
SCRIPT = ROOT / "reaper" / "nux_marcadores_a_midi.lua"
MOCK = ROOT / "tests" / "reaper" / "mock_reaper.lua"

SETLIST = {
    "title": "Ensayo \"viernes\"",
    "date": "2026-12-20",
    "songs": [
        {"title": "When the Sun Hits", "preset": "97C", "bpm": 120,
         "sections": [{"name": "Verso", "scene": 1, "bars": 4},
                      {"name": "Coro", "scene": 3, "bars": 2},
                      {"name": "Verso 2", "scene": 3}]},
        {"title": "Sin partes", "preset": "95B", "bpm": 60},
    ],
}  # fmt: skip


def _balanced(text):
    depth = 0
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("<"):
            depth += 1
        elif s == ">":
            depth -= 1
        assert depth >= 0
    return depth == 0


def test_layout_times_markers_and_regions():
    plan = reaper_project.layout(validate_setlist(SETLIST))
    # 120 bpm: 2 s per bar; 2 bars of count-in (4 s), then 4 + 2 + 8 bars (28 s)
    assert plan["tempos"] == [(0.0, 120.0), (32.0, 60.0)]
    assert [(m["pos"], m["name"]) for m in plan["markers"]] == [
        (0.0, "97C S1"), (12.0, "S3"), (32.0, "95B"),
    ]  # fmt: skip
    names = {r["name"]: (r["start"], r["end"]) for r in plan["regions"]}
    assert names["1. When the Sun Hits"] == (4.0, 32.0)
    assert names["Coro (S3)"] == (12.0, 16.0)
    # a song without sections: one region of 32 bars at 60 bpm (4 s per bar)
    assert names["2. Sin partes"] == (40.0, 40.0 + 32 * 4.0)
    assert plan["length"] == 40.0 + 128.0


def test_rpp_has_tempo_markers_regions_and_notes():
    template = (ROOT / "reaper" / "plantilla_grabacion_mg50li.RPP").read_text("utf-8")
    text = reaper_project.build_rpp(validate_setlist(SETLIST), template)
    assert _balanced(text)
    assert re.search(r"^\s*TEMPO 120 4 4$", text, re.MULTILINE)
    env = text.split("<TEMPOENVEX", 1)[1].split("\n  >", 1)[0]
    assert re.findall(r"PT ([\d.]+) ([\d.]+) 1", env) == [("0", "120"), ("32", "60")]
    markers = re.findall(r'^\s*MARKER (\d+) ([\d.]+) "([^"]*)" ([01])$', text, re.MULTILINE)
    assert ("1", "0", "97C S1", "0") in markers
    assert ("3", "32", "95B", "0") in markers
    regions = [m for m in markers if m[3] == "1"]
    assert len(regions) == 2 * 5  # start and end of 2 songs + 3 sections
    # markers sit before the tracks, and every track of the template is still there
    assert text.index("MARKER") < text.index("<TRACK")
    assert text.count("<TRACK") == template.count("<TRACK")
    assert "|Setlist: Ensayo 'viernes' (2026-12-20)" not in text  # names are cleaned...
    assert '|Setlist: Ensayo "viernes" (2026-12-20)' in text  # ...notes keep the text
    assert chr(0x2014) not in text


def test_rebuilding_replaces_old_markers_and_tempo_points():
    template = (ROOT / "reaper" / "plantilla_grabacion_mg50li.RPP").read_text("utf-8")
    once = reaper_project.build_rpp(validate_setlist(EXAMPLE), template)
    twice = reaper_project.build_rpp(validate_setlist(SETLIST), once)
    assert twice.count("MARKER ") == reaper_project.build_rpp(
        validate_setlist(SETLIST), template
    ).count("MARKER ")
    env = twice.split("<TEMPOENVEX", 1)[1].split("\n  >", 1)[0]
    assert len(re.findall(r"PT ", env)) == 2
    assert re.search(r"^\s*ACT 1 -1$", env, re.MULTILINE)
    assert twice.count("|Setlist: ") == 1


def test_bars_are_checked():
    bad = json.loads(json.dumps(SETLIST))
    bad["songs"][0]["sections"][0]["bars"] = 0
    with pytest.raises(ValueError, match="bars"):
        validate_setlist(bad)


def test_write_project_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.delenv("NUX_REAPER_TEMPLATE", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    first = reaper_project.write_project(SETLIST, tmp_path)
    second = reaper_project.write_project(SETLIST, tmp_path)
    assert Path(first["folder"]).name == "2026-12-20_ensayo_viernes"
    assert Path(second["folder"]).name == "2026-12-20_ensayo_viernes_02"
    assert Path(first["project"]).read_text("utf-8").startswith("<REAPER_PROJECT")
    assert "nux_marcadores_a_midi.lua" in (Path(first["folder"]) / "LEEME.txt").read_text("utf-8")
    assert first["markers"][0] == {"at_s": 0.0, "name": "97C S1"}
    assert first["warnings"] == []
    no_bpm = {"title": "x", "songs": [{"title": "Sin tempo", "preset": "97C"}]}
    third = reaper_project.write_project(no_bpm, tmp_path)
    assert third["warnings"] == ["Sin tempo: sin bpm, se usó 120"]
    assert "Sin tempo: sin bpm" in (Path(third["folder"]) / "LEEME.txt").read_text("utf-8")


def test_saved_reaper_template_is_preferred(tmp_path, monkeypatch):
    saved = tmp_path / "REAPER" / "ProjectTemplates" / reaper_project.SAVED_TEMPLATE
    saved.parent.mkdir(parents=True)
    saved.write_text("<REAPER_PROJECT 0.1\n>\n", "utf-8")
    monkeypatch.delenv("NUX_REAPER_TEMPLATE", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert reaper_project.template_path() == saved
    monkeypatch.setenv("NUX_REAPER_TEMPLATE", str(tmp_path / "otro.RPP"))
    assert reaper_project.template_path() == tmp_path / "otro.RPP"


def test_broken_template_is_refused():
    with pytest.raises(ValueError, match="REAPER"):
        reaper_project.build_rpp(validate_setlist(SETLIST), "no es un proyecto")


def test_markers_drive_the_midi_script(capfd):
    lupa = pytest.importorskip("lupa")
    plan = reaper_project.layout(validate_setlist(SETLIST))
    rows = [(m["pos"], m["name"], False) for m in plan["markers"]]
    rows += [(r["start"], r["name"], True) for r in plan["regions"]]

    def lua_str(text):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'

    listed = ", ".join(
        f"{{pos = {p}, name = {lua_str(n)}, region = {'true' if r else 'false'}}}"
        for p, n, r in rows
    )
    lua = lupa.LuaRuntime()
    lua.execute(
        f'MARKERS = {{{listed}}}; TRACKS = {{"NUX MIDI"}}; OLD_ITEMS = 0; '
        f"dofile({lua_str(str(MOCK))}); dofile({lua_str(str(SCRIPT))}); report()"
    )
    out = capfd.readouterr().out.splitlines()
    ccs = [tuple(int(x) for x in line.split()[1:]) for line in out if line.startswith("CC ")]
    # 97C: CC84 96, CC85 2, then scene 1 (CC93 0); S3 at 12 s; 95B at 32 s, no scene
    assert [(cc, value) for _, cc, value, _ in ccs] == [
        (84, 96), (85, 2), (93, 0), (93, 2), (84, 94), (85, 1),
    ]  # fmt: skip
    assert [ms for ms, *_ in ccs][3] == 12000
