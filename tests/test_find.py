import asyncio
import json

import pytest
from test_preset_builder import SPEC, _backup

from nux_mg50_mcp.driver import MockDriver
from nux_mg50_mcp.midi import find
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, build_scenes
from nux_mg50_mcp.server import create_server


def _built(spec):
    return build_scenes(spec, _backup(), "90B")["scenes"]


def _entry(scenes, name):
    return {"name": name, "scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()}}


def _empty():
    data = bytearray(343)
    data[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    return {n: bytes(data) for n in (1, 2, 3)}


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    slots = {
        "91C": _entry(_built(SPEC | {"slot": "91C", "name": "REVERSO LUSH"}), "REVERSO LUSH"),
        "92A": _entry(_built(SPEC | {"slot": "92A", "name": "OTRO"}), "OTRO"),
        "93A": _entry(_empty(), EMPTY_NAME),
        "93B": {"garbage": True},
    }
    path = backups / "full_01A-99C_20261214-130000_01.json"
    path.write_text(json.dumps({"kind": "full", "complete": True, "slots": slots}))
    return path.name


def test_find_by_text_block_model_and_state(env):
    out = find.find_presets(query="reverse")
    assert out["total"] == 2 and out["checked"] == 2
    assert [p["slot"] for p in out["presets"]] == ["91C", "92A"]
    assert out["unreadable"] == ["93B"]
    blocks = out["presets"][0]["matched_blocks"]
    assert blocks and all(b["block"] == "DLY" and b["model"] == "Reverse" for b in blocks)
    assert {b["scene"] for b in blocks} == {1, 2, 3}
    assert "params" in blocks[0] and "mix" in blocks[0]["params"]
    # CTRL/EXP are searchable too
    exp = find.find_presets(query="DLY Reverse mix")
    assert exp["total"] == 2
    # a block + model filter only needs one block satisfying all of them
    model = find.find_presets(model="twin")
    assert model["total"] == 2
    twin = {b["block"] for b in model["presets"][0]["matched_blocks"]}
    assert twin == {"AMP", "IR"}
    # scene 1 switches CMP off (SPEC): same block, different state
    off = find.find_presets(block="CMP", scene=1, on=False)
    on = find.find_presets(block="CMP", scene=1, on=True)
    assert off["total"] == 2 and on["total"] == 0
    assert find.find_presets(block="dly", scene=2, on=True)["total"] == 2
    # the query also matches the slot or the preset name
    assert [p["slot"] for p in find.find_presets(query="91c")["presets"]] == ["91C"]
    assert find.find_presets(query="muerto")["total"] == 0


def test_find_filters_slots_limit_and_reports_total(env):
    assert [p["slot"] for p in find.find_presets(query="reverse", slots=["92A"])["presets"]] == [
        "92A"
    ]
    ranged = find.find_presets(query="reverse", slots=["91C-92A"])
    assert [p["slot"] for p in ranged["presets"]] == ["91C", "92A"]
    assert find.find_presets(query="reverse", slots=["91A-91C"])["total"] == 1
    limited = find.find_presets(query="reverse", limit=1)
    assert limited["total"] == 2 and limited["returned"] == 1 and limited["truncated"] is True
    full = find.find_presets(query="reverse", backup_file=env)
    assert full["sources"] == [env] and full["total"] == 2


def test_find_validates_its_filters(env):
    with pytest.raises(ValueError, match="at least one"):
        find.find_presets()
    with pytest.raises(ValueError, match="unknown block"):
        find.find_presets(block="NOPE")
    with pytest.raises(ValueError, match="scene"):
        find.find_presets(query="x", scene=4)
    with pytest.raises(ValueError, match="on must be"):
        find.find_presets(on="yes")
    with pytest.raises(ValueError, match="limit"):
        find.find_presets(query="x", limit=0)
    with pytest.raises(ValueError, match="slots"):
        find.find_presets(query="x", slots=[])
    with pytest.raises(ValueError, match="not a backup file"):
        find.find_presets(query="x", backup_file="../fuera.json")


def test_cli_find_prints_json(env, capsys):
    from nux_mg50_mcp import cli

    assert cli.main(["find", "reverse", "--limit", "1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total"] == 2 and out["returned"] == 1
    argv = ["find", "--block", "DLY", "--state", "on", "--scene", "1"]
    assert cli.main(argv) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["filters"]["block"] == "DLY" and out["filters"]["on"] is True
    assert out["total"] == 2


def test_mcp_tool_find_presets(env):
    async def exercise():
        server = create_server(MockDriver())
        tools = await server.list_tools()
        assert "nux_find_presets" in {t.name for t in tools}
        result = await server.call_tool("nux_find_presets", {"model": "reverse", "scene": 2})
        assert not result.is_error
        payload = result.structured_content
        assert payload["total"] == 2
        assert all(b["scene"] == 2 for b in payload["presets"][0]["matched_blocks"])

    asyncio.run(exercise())
