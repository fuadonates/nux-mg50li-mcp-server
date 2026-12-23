"""REAPER template: the .RPP is well formed and nux_preparar_plantilla.lua does its job
against a fake REAPER API (needs the lupa package or a lua/lua5.4 binary; else skipped)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RPP = ROOT / "reaper" / "plantilla_grabacion_mg50li.RPP"
SCRIPT = ROOT / "reaper" / "nux_preparar_plantilla.lua"
MOCK = Path(__file__).resolve().parent / "reaper" / "mock_plantilla.lua"


def _tracks(text):
    """[(name, REC fields, MAINSEND, MIDIOUT)] per <TRACK chunk."""
    out = []
    for chunk in text.split("<TRACK ")[1:]:
        name = re.search(r'NAME "([^"]*)"', chunk).group(1)
        rec = re.search(r"^\s*REC ([\d ]+)$", chunk, re.MULTILINE).group(1).split()
        main = re.search(r"^\s*MAINSEND (\d)", chunk, re.MULTILINE).group(1)
        out.append((name, [int(x) for x in rec], int(main)))
    return out


def test_rpp_is_balanced_and_48k():
    text = RPP.read_text(encoding="utf-8")
    depth = 0
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("<"):
            depth += 1
        elif s == ">":
            depth -= 1
        assert depth >= 0
    assert depth == 0
    assert re.search(r"^\s*SAMPLERATE 48000 1 0$", text, re.MULTILINE)
    assert re.search(r'^\s*RECORD_PATH "Audio"', text, re.MULTILINE)
    assert "\u2014" not in text  # sin guion largo


def test_rpp_tracks_inputs_and_routing():
    tracks = {name.split(" (")[0]: (rec, main) for name, rec, main in _tracks(RPP.read_text())}
    assert list(tracks) == [
        "GTR PROCESADA", "GTR DI", "REAMP", "BATERIA", "REVERB BUS", "NUX MIDI",
    ]  # fmt: skip
    # REC armed input monitor: IN 1/2 stereo armed, no REAPER monitoring (pedal monitors)
    assert tracks["GTR PROCESADA"][0][:3] == [1, 1024, 0]
    assert tracks["GTR DI"][0][:3] == [1, 2, 0] and tracks["GTR DI"][1] == 0  # not to master
    assert tracks["REAMP"][0][:2] == [0, 1024]
    assert tracks["BATERIA"][0][:3] == [0, 6112, 1]  # MIDI in, monitored
    assert tracks["NUX MIDI"][1] == 0
    # REVERB BUS receives from tracks 1 and 3 (0-based 0 and 2) at -12 dB
    sends = re.findall(r"AUXRECV (\d+) 0 ([\d.]+)", RPP.read_text())
    assert [(int(i), round(float(v), 3)) for i, v in sends] == [(0, 0.251), (2, 0.251)]


def _runner():
    try:
        import lupa  # noqa: F401

        return "lupa"
    except ImportError:
        return shutil.which("lua5.4") or shutil.which("lua")


RUNNER = _runner()
lua_only = pytest.mark.skipif(RUNNER is None, reason="no Lua runtime (lupa or lua)")


def _lua_str(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def run(tracks, installed=(), midi_outs=(), save_api=True):
    rows = ", ".join(
        "{name = "
        + _lua_str(n)
        + f", input = {i}, fx = {{"
        + ", ".join(_lua_str(f) for f in fx)
        + "}}"
        for n, i, fx in tracks
    )
    outs = ", ".join(
        "{name = " + _lua_str(n) + ", ok = " + str(ok).lower() + "}" for n, ok in midi_outs
    )
    prelude = (
        f"TRACKS = {{{rows}}}; INSTALLED = {{{', '.join(map(_lua_str, installed))}}}; "
        f"MIDI_OUTS = {{{outs}}}; SAVE_API = {str(save_api).lower()}"
    )
    code = f"{prelude}; dofile({_lua_str(str(MOCK))}); dofile({_lua_str(str(SCRIPT))})"
    if RUNNER == "lupa":
        import lupa

        lua = lupa.LuaRuntime()
        lua.execute(code)
        return lua.eval("report()").splitlines()
    done = subprocess.run(
        [RUNNER, "-e", code + "; print(report())"],
        check=False, capture_output=True, text=True, timeout=20,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


TEMPLATE = [
    ("GTR PROCESADA (IN 1-2)", 1024, ()),
    ("GTR DI (IN 3)", 2, ()),
    ("REAMP (IN 1-2)", 1024, ()),
    ("BATERIA (MT Power Drum Kit 2)", 6112, ()),
    ("REVERB BUS (Valhalla Supermassive)", 0, ()),
    ("NUX MIDI", 6112, ()),
]


@lua_only
def test_inserts_plugins_sets_mix_points_midi_and_saves():
    out = run(
        TEMPLATE,
        installed=("VST3i: MT-PowerDrumKit", "VST3: ValhallaSupermassive"),
        midi_outs=(("Microsoft GS Wavetable", True), ("NUX MG-50 MIDI OUT", True)),
    )
    assert "FX BATERIA (MT Power Drum Kit 2) VST3i: MT-PowerDrumKit" in out
    assert "PARAM REVERB BUS (Valhalla Supermassive) VST3: ValhallaSupermassive Mix 1.00" in out
    assert "MIDIOUT NUX MIDI 32" in out  # device 1, all channels
    saved = [x.replace("/", "\\") for x in out if x.startswith("SAVED ")]
    assert saved == ["SAVED C:\\REAPER\\ProjectTemplates\\MG-50Li grabacion.RPP"]
    msg = "\n".join(out[out.index(next(x for x in out if x.startswith("MSG "))) :])
    assert "no encontré" not in msg and "\u2014" not in msg


@lua_only
def test_does_not_duplicate_plugins_and_fixes_inputs():
    tracks = [list(t) for t in TEMPLATE]
    tracks[1][1] = 0  # someone changed the DI input
    tracks[3][2] = ("MT-PowerDrumKit (Manda Audio)",)
    out = run([tuple(t) for t in tracks], installed=("VST3i: MT-PowerDrumKit",))
    assert sum(x.startswith("FX BATERIA") for x in out) == 1
    assert "INPUT GTR DI (IN 3) 2" in out
    text = "\n".join(out)
    assert "GTR DI: entrada corregida" in text
    assert "REVERB BUS: no encontré el plugin" in text
    assert "REAPER no ve el puerto MIDI" in text


@lua_only
def test_without_save_api_tells_how_to_save():
    out = run(TEMPLATE, save_api=False)
    assert not any(x.startswith("SAVED") for x in out)
    assert "Save project as template" in "\n".join(out)
