import asyncio
import json

import pytest
from test_preset_builder import SPEC, _backup

from nux_mg50_mcp.driver import MockDriver
from nux_mg50_mcp.midi import health
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, build_scenes
from nux_mg50_mcp.server import create_server


def _b(block, on=True, model="X", **params):
    return {"block": block, "on": on, "model": model, "params": params}


def _preset(**overrides):
    preset = {
        "slot": "90A",
        "name": "TEST",
        "scenes": {n: [_b("AMP", volume=60), _b("IR", level=50)] for n in (1, 2, 3)},
        "ctrl": "TAP",
        "exp": None,
    }
    preset.update(overrides)
    return preset


def _codes(findings):
    return {(f["code"], f.get("scene")) for f in findings}


def test_check_preset_flags_stage_problems():
    scenes = {1: b"a", 2: b"b", 3: b"c"}
    preset = _preset(
        ctrl="RVB",
        exp="WAH level",
        scenes={
            1: [_b("S/R", True), _b("AMP", True, volume=95), _b("DLY", True, level=0)],
            2: [_b("EFX", True, level=5)],
            3: [_b("IR", False, level=50)],
        },
    )
    findings = health.check_preset(preset, scenes)
    codes = _codes(findings)
    assert ("send_return_on", 1) in codes
    assert ("volume_high", 1) in codes
    assert ("block_does_nothing", 1) in codes
    assert ("efx_muted", 2) in codes
    assert ("no_amp_no_cab", 2) in codes
    assert ("scene_all_off", 3) in codes
    assert ("ctrl_missing_block", None) in codes
    assert ("exp_missing_block", None) in codes
    assert all(f["slot"] == "90A" and f["name"] == "TEST" for f in findings)
    assert {f["severity"] for f in findings} <= set(health.SEVERITY_ORDER)


def test_check_preset_flags_low_volume_and_identical_scenes():
    same = b"s"
    preset = _preset(
        scenes={n: [_b("AMP", volume=8), _b("IR", level=50)] for n in (1, 2, 3)},
    )
    findings = health.check_preset(preset, {1: same, 2: same, 3: same})
    codes = _codes(findings)
    assert ("volume_low", 1) in codes
    assert ("scenes_identical", None) in codes
    assert ("scene_all_off", 1) not in codes
    # CTRL/EXP pointing at a real block, or at TAP/SCENE, are not findings
    ok = health.check_preset(_preset(ctrl="AMP", exp="IR level"), {1: same, 2: b"2", 3: b"3"})
    assert not [f for f in ok if f["code"].endswith("_missing_block")]


def test_check_preset_accepts_ctrl_values_from_assignments():
    # _assignments returns e.g. "AMP Twin Rvb gain"; the block is the first word
    preset = _preset(exp="AMP Twin Rvb gain", ctrl="SCENE")
    findings = health.check_preset(preset, {1: b"a", 2: b"b", 3: b"c"})
    assert not [f for f in findings if f["code"] == "exp_missing_block"]


def _entry(scenes, name=None):
    entry = {"scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()}}
    if name is not None:
        entry["name"] = name
    return entry


def _built(spec):
    return build_scenes(spec, _backup(), "90B")["scenes"]


def _empty():
    data = bytearray(343)
    data[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    return {n: bytes(data) for n in (1, 2, 3)}


def _write_full(backups, slots, stamp="20261214-100000"):
    path = backups / f"full_01A-99C_{stamp}_01.json"
    path.write_text(json.dumps({"kind": "full", "complete": True, "slots": slots}))
    return path


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    return backups


def test_check_slots_finds_duplicates_and_ignores_empty(env):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    b = _built(SPEC | {"slot": "92A", "name": "UNO", "scenes": {"1": {"off": ["DLY"]}}})
    c = _built(SPEC | {"slot": "92B", "name": "COPIA X"})
    assert a != b and _entry(a) != _entry(c)
    _write_full(
        backups,
        {
            "91C": _entry(a, "UNO"),
            "92A": _entry(b, "UNO"),
            "92B": _entry(c, "COPIA X"),
            "93A": _entry(_empty(), EMPTY_NAME),
            "93B": {"garbage": True},
        },
    )
    result = health.health_report()
    assert result["range"] == "01A-99C"
    assert result["presets_checked"] == 3
    assert result["unreadable"] == ["93B"]
    assert result["sources"] == ["full_01A-99C_20261214-100000_01.json"]
    assert sum(result["by_severity"].values()) == len(result["findings"])
    dup = [f for f in result["findings"] if f["code"] == "duplicate_name"]
    assert dup and dup[0]["slot"] == "91C, 92A" and "UNO" in dup[0]["message"]
    copies = [f for f in result["findings"] if f["code"] == "identical_presets"]
    assert copies and copies[0]["slot"] == "91C, 92B"
    markdown = health.report_markdown(result)
    assert "# Revisión de presets 01A-99C" in markdown
    assert "Presets repetidos" in markdown
    assert "93B" in markdown
    # the range can be narrowed
    only = health.check_slots({"91C": _entry(a, "UNO"), "92B": _entry(c, "COPIA X")}, "91C", "92B")
    assert only["presets_checked"] == 2
    assert only["range"] == "91C-92B"
    with pytest.raises(ValueError, match="comes after"):
        health.check_slots({}, "92B", "91C")


def test_health_report_reads_one_backup_and_markdown_no_findings(env):
    backups = env
    _write_full(backups, {"93A": _entry(_empty(), EMPTY_NAME)})
    result = health.health_report(backup_file="full_01A-99C_20261214-100000_01.json")
    assert result["presets_checked"] == 0 and result["findings"] == []
    assert "Sin observaciones." in health.report_markdown(result)
    with pytest.raises(ValueError, match="backup file"):
        health.health_report(backup_file="../fuera.json")
    (backups / "full_01A-99C_20261214-100000_01.json").unlink()
    with pytest.raises(RuntimeError, match="no full backup"):
        health.health_report()


def test_mcp_tool_health_returns_findings_and_markdown(env):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    _write_full(backups, {"91C": _entry(a, "UNO")})

    async def exercise():
        server = create_server(MockDriver())
        tools = await server.list_tools()
        assert "nux_pedal_health" in {t.name for t in tools}
        result = await server.call_tool("nux_pedal_health", {})
        assert not result.is_error
        payload = result.structured_content
        assert payload["presets_checked"] == 1
        assert "findings" in payload and "markdown" in payload

    asyncio.run(exercise())


def test_cli_health_prints_markdown_or_json(env, capsys):
    from nux_mg50_mcp import cli

    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    _write_full(backups, {"91C": _entry(a, "UNO")})
    assert cli.main(["health"]) == 0
    text = capsys.readouterr().out
    assert "# Revisión de presets" in text and "Presets revisados: 1" in text
    assert cli.main(["health", "--json", "--first", "91C", "--last", "91C"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["range"] == "91C-91C" and "findings" in data
