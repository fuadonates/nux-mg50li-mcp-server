"""Run reaper/nux_marcadores_a_midi.lua against a fake REAPER API (needs lua5.4 or lua)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reaper" / "nux_marcadores_a_midi.lua"
MOCK = Path(__file__).resolve().parent / "reaper" / "mock_reaper.lua"
LUA = shutil.which("lua5.4") or shutil.which("lua")

pytestmark = pytest.mark.skipif(LUA is None, reason="no Lua interpreter installed")


def _lua_string(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def run(markers, tracks=("NUX MIDI",), old_items=0):
    rows = ", ".join(
        f"{{pos = {pos}, name = {_lua_string(name)}, region = {'true' if region else 'false'}}}"
        for pos, name, region in markers
    )
    names = ", ".join(_lua_string(t) for t in tracks)
    prelude = f"MARKERS = {{{rows}}}; TRACKS = {{{names}}}; OLD_ITEMS = {old_items}"
    code = (
        f"{prelude}; dofile({_lua_string(str(MOCK))}); dofile({_lua_string(str(SCRIPT))}); report()"
    )
    done = subprocess.run(
        [LUA, "-e", code], check=False, capture_output=True, text=True, timeout=20
    )
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    ccs = [tuple(int(x) for x in line.split()[1:]) for line in lines if line.startswith("CC ")]
    messages = [line[4:] for line in lines if line.startswith("MSG ")]
    deleted = [int(line.split()[1]) for line in lines if line.startswith("DELETED ")]
    return ccs, messages, deleted


def m(pos, name, region=False):
    return (pos, name, region)


def test_preset_and_scene_markers_become_cc_on_channel_16():
    ccs, messages, _ = run([m(0, "89C"), m(4, "S2"), m(8, "89C S3"), m(12, "90A")])
    # (ms, cc, value, channel from 0): CC84 = number - 1, CC85 = letter, CC93 = scene - 1
    assert ccs == [
        (0, 84, 88, 15),
        (10, 85, 2, 15),
        (4000, 93, 1, 15),
        (8000, 84, 88, 15),
        (8010, 85, 2, 15),
        (8150, 93, 2, 15),
        (12000, 84, 89, 15),
        (12010, 85, 0, 15),
    ]
    assert messages == ["4 cambios escritos en la pista NUX MIDI."]


def test_other_names_regions_and_out_of_range_are_ignored():
    ccs, _, _ = run(
        [
            m(0, "Intro"),
            m(1, "RIFFS2"),
            m(2, "00A"),
            m(3, "91D"),
            m(4, "s1"),
            m(5, "90B", region=True),
            m(6, " 01a s3 "),
        ]
    )
    assert ccs == [(4000, 93, 0, 15), (6000, 84, 0, 15), (6010, 85, 0, 15), (6150, 93, 2, 15)]


def test_rerun_replaces_old_midi_items():
    _, _, deleted = run([m(0, "89C")], old_items=2)
    assert deleted == [2]


def test_missing_track_or_no_markers_explains():
    _, messages, _ = run([m(0, "89C")], tracks=("Guitarra",))
    assert messages == ['No hay una pista llamada "NUX MIDI".']
    ccs, messages, _ = run([m(0, "Intro")])
    assert ccs == []
    assert "Ningún marcador" in messages[0]


def test_markers_out_of_order_are_handled_by_position():
    ccs, _, _ = run([m(8, "S3"), m(0, "89C")])
    assert ccs == [(0, 84, 88, 15), (10, 85, 2, 15), (8000, 93, 2, 15)]
