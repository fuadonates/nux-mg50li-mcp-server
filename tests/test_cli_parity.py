"""Console commands that mirror the nux_pedal_* MCP tools, exercised with fakes only."""

import json

import pytest
from test_preset_builder import SPEC, _backup, _named_scene
from test_user_ir import _wav

from nux_mg50_mcp import cli
from nux_mg50_mcp.cli import PEDAL_TOOL_COMMANDS
from nux_mg50_mcp.midi import mg50_protocol, pedal_tools, ports, user_ir
from nux_mg50_mcp.midi.backup import slot_index
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, build_scenes


def _empty_scene():
    data = bytearray(343)
    data[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    return bytes(data)


def _empty_scenes():
    return {n: _empty_scene() for n in (1, 2, 3)}


def _eco_scenes(name="ECO"):
    return build_scenes(SPEC | {"slot": "92A", "name": name}, _backup(), "90B")["scenes"]


def _triple(scene):
    return {n: scene for n in (1, 2, 3)}


class FakeCliPedal:
    """Stands in for mg50_protocol._Pedal: stored scenes, edit buffer and live CCs."""

    def __init__(self, stored):
        self.stored = {
            index: {n: bytes(v) for n, v in scenes.items()} for index, scenes in stored.items()
        }
        first = next(iter(self.stored.values()))
        self.buffer = {n: bytes(v) for n, v in first.items()}
        self.allow_writes_to = None
        self.writes = []
        self.cc = []
        self.console = []
        self.scene = 1
        self.position = 0
        self.preset = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read_scenes(self, index, edit_buffer=False):
        if edit_buffer:
            return {n: bytes(v) for n, v in self.buffer.items()}
        if index in self.stored:
            return {n: bytes(v) for n, v in self.stored[index].items()}
        return _empty_scenes()

    def write_scenes(self, index, scenes):
        assert self.allow_writes_to == index
        self.writes.append(index)
        self.stored[index] = {n: bytes(v) for n, v in scenes.items()}

    def send_console_level(self, cc, value):
        self.console.append((cc, value))

    def send_cc(self, cc, value):
        self.cc.append((cc, value))
        if cc == 93:
            self.scene = value + 1
        elif cc == 64:
            self.position = value
        elif cc == 65:
            data = bytearray(self.buffer[self.scene])
            data[self.position * 18] = value
            self.buffer[self.scene] = bytes(data)
        elif 68 <= cc <= 82:
            data = bytearray(self.buffer[self.scene])
            data[self.position * 18 + 3 + cc - 68] = value
            self.buffer[self.scene] = bytes(data)
        elif cc == 84:
            self.preset = value * 3
        elif cc == 85:
            index = self.preset + value
            if index in self.stored:
                self.buffer = {n: bytes(v) for n, v in self.stored[index].items()}


class FakeIrPedal:
    """Stands in for user_ir.IrPedal, the only class that reads or loads user IRs."""

    def __init__(self, names=None):
        self.names = dict(names or {})
        self.uploads = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read_name(self, slot):
        name = self.names.get(slot)
        return {"loaded": name is not None, "name": name}

    def upload(self, slot, impulse, name):
        self.uploads.append((slot, name))
        self.names[slot] = name

    def end_upload(self):
        pass


@pytest.fixture
def env(tmp_path, monkeypatch):
    folder = tmp_path / "bk"
    folder.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(folder))
    monkeypatch.delenv("NUX_DRIVER", raising=False)
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)
    monkeypatch.setattr(pedal_tools, "_empty_scenes", _empty_scenes)
    return folder


def _use_pedal(monkeypatch, pedal):
    monkeypatch.setattr(mg50_protocol, "_Pedal", lambda *args, **kwargs: pedal)


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_parser_exposes_every_console_parity_command():
    subs = next(a for a in cli.parser()._actions if a.dest == "command")
    assert PEDAL_TOOL_COMMANDS <= set(subs.choices)
    parsed = cli.parser().parse_args(["load-user-ir", "a.wav", "U62", "X", "--expect-name", "Y"])
    assert parsed.slot == "U62" and parsed.expect_name == "Y"


def test_cli_list_models_reads_the_catalog_without_a_pedal(env, capsys, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the pedal must not be opened")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    assert cli.main(["list-models", "DLY"]) == 0
    out = _json(capsys)
    assert out["DLY"][0]["model"] == "Analog Delay"
    assert cli.main(["list-models"]) == 0
    all_models = _json(capsys)
    assert {"AMP", "IR", "DLY"} <= set(all_models)


def test_cli_preview_preset_builds_without_a_pedal(env, capsys, monkeypatch, tmp_path):
    def refuse(*args, **kwargs):
        raise AssertionError("the pedal must not be opened")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert cli.main(["preview-preset", str(spec)]) == 0
    out = _json(capsys)
    assert out["dry_run"] is True and out["preset"]["name"] == "REVERSO LUSH"
    spec.write_text(json.dumps(SPEC | {"preset_volume_db": 3}), encoding="utf-8")
    assert cli.main(["preview-preset", str(spec)]) == 0
    adjusted = _json(capsys)
    assert adjusted["dry_run"] is True
    assert not any("preset_volume_db" in warning for warning in adjusted["warnings"])


def test_cli_set_params_rename_copy_swap_clear(env, capsys, monkeypatch):
    slots = {
        slot_index("92A"): _eco_scenes("ECO"),
        slot_index("92B"): _eco_scenes("OTRO"),
        slot_index("92C"): _empty_scenes(),
    }
    fake = FakeCliPedal(slots)
    _use_pedal(monkeypatch, fake)

    argv = [
        "set-params",
        "92A",
        "--expect-name",
        "ECO",
        "--set",
        "DLY",
        "f.back",
        "35",
        "--scenes",
        "1",
        "2",
    ]
    assert cli.main(argv) == 0
    out = _json(capsys)
    assert out["changed"] is True and out["verified"] is True
    # Preset volume per scene through the special PRESET block (whole dB, byte 342).
    volume_argv = [
        "set-params",
        "92A",
        "--expect-name",
        "ECO",
        "--set",
        "PRESET",
        "volume_db",
        "-3",
        "--scenes",
        "1",
    ]
    assert cli.main(volume_argv) == 0
    volume_out = _json(capsys)
    assert volume_out["changed"] is True and volume_out["verified"] is True
    assert fake.stored[slot_index("92A")][1][342] == 37  # -3 dB

    assert cli.main(["rename", "92A", "ECO NUEVO", "--expect-name", "ECO"]) == 0
    assert _json(capsys)["name"] == "ECO NUEVO"

    assert cli.main(["copy", "92A", "92C", "--name", "COPIA"]) == 0
    out = _json(capsys)
    assert out["verified"] is True and out["name"] == "COPIA"

    assert cli.main(["swap", "92A", "92B", "--expect-a", "ECO NUEVO", "--expect-b", "OTRO"]) == 0
    assert _json(capsys)["swapped"] is True

    assert cli.main(["clear", "92A", "--expect-name", "OTRO"]) == 0
    out = _json(capsys)
    assert out["verified"] is True and out["name"] == EMPTY_NAME
    assert fake.stored[slot_index("92A")][1] == _empty_scene()


def test_cli_set_params_accepts_a_changes_file(env, capsys, monkeypatch, tmp_path):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO")})
    _use_pedal(monkeypatch, fake)
    changes = tmp_path / "changes.json"
    changes.write_text(
        json.dumps([{"block": "DLY", "param": "mix", "value": 40}]), encoding="utf-8"
    )
    assert cli.main(["set-params", "92A", "--expect-name", "ECO", "--changes", str(changes)]) == 0
    out = _json(capsys)
    assert out["verified"] is True and out["changed"] is True


def test_cli_set_exp_ctrl_model_and_move(env, capsys, monkeypatch):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO"), slot_index("92B"): _empty_scenes()})
    _use_pedal(monkeypatch, fake)

    assert cli.main(["set-exp", "92A", "AMP", "gain", "--expect-name", "ECO"]) == 0
    assert _json(capsys)["verified"] is True
    assert all(fake.stored[slot_index("92A")][n][308:310] == bytes([4, 4]) for n in (1, 2, 3))

    argv = ["set-ctrl", "92A", "TAP", "--which", "external2", "--expect-name", "ECO"]
    assert cli.main(argv) == 0
    assert _json(capsys)["verified"] is True
    assert all(fake.stored[slot_index("92A")][n][315] == 16 for n in (1, 2, 3))

    argv = [
        "set-model",
        "92A",
        "DLY",
        "Tape Echo",
        "--expect-name",
        "ECO",
        "--param",
        "time=58",
        "--scenes",
        "2",
    ]
    assert cli.main(argv) == 0
    out = _json(capsys)
    assert out["verified"] is True and "no DLY Tape Echo" in out["warning"]
    assert fake.stored[slot_index("92A")][2][72:76] == bytes([1, 7, 3, 58])

    assert cli.main(["move", "92A", "92B", "--expect-name", "ECO"]) == 0
    out = _json(capsys)
    assert out["moved"] is True and out["copy"]["verified"] is True
    assert out["cleared"]["name"] == EMPTY_NAME
    assert fake.stored[slot_index("92B")][1][318:321] == b"ECO"


def test_cli_backup_list_diff_and_restore_slot(env, capsys, monkeypatch):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO"), slot_index("92B"): _empty_scenes()})
    _use_pedal(monkeypatch, fake)

    assert cli.main(["backup-all", "--first", "92A", "--last", "92B"]) == 0
    full = _json(capsys)
    assert full["slots_read"] == 2 and full["used"] == 1

    assert cli.main(["list-backups", "92A"]) == 0
    listed = _json(capsys)
    assert listed["backups"][0]["file"] == full["file"] and listed["backups"][0]["slot"] == "full"

    assert cli.main(["rename", "92A", "ECO 2", "--expect-name", "ECO"]) == 0
    capsys.readouterr()
    assert cli.main(["backup-all", "--first", "92A", "--last", "92B"]) == 0
    second = _json(capsys)

    assert cli.main(["diff-backups", full["file"], second["file"]]) == 0
    diff = _json(capsys)
    assert [change["slot"] for change in diff["changed"]] == ["92A"]

    assert cli.main(["restore-slot", "92A", "--from", full["file"]]) == 0
    restored = _json(capsys)
    assert restored["verified"] is True and restored["restored_name"] == "ECO"
    assert fake.stored[slot_index("92A")][1][318:321] == b"ECO"


def test_cli_backup_compare_reports_changes(env, capsys, monkeypatch):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO")})
    _use_pedal(monkeypatch, fake)
    assert cli.main(["backup-compare"]) == 0
    first = _json(capsys)
    assert first["slots_read"] == 297 and first["compared_with"] is None
    fake.stored[slot_index("92A")] = {n: bytes(v) for n, v in _eco_scenes("ECO 2").items()}
    assert cli.main(["backup-compare"]) == 0
    second = _json(capsys)
    assert second["compared_with"] == first["file"]
    assert "92A" in {change["slot"] for change in second["changed"]}


def test_cli_active_preset_select_and_live_commands(env, capsys, monkeypatch):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO")})
    _use_pedal(monkeypatch, fake)
    assert cli.main(["backup-all", "--first", "92A", "--last", "92A"]) == 0
    capsys.readouterr()

    assert cli.main(["active-preset"]) == 0
    out = _json(capsys)
    assert out["slot"] == "92A" and out["name"] == "ECO"

    assert cli.main(["select-preset", "92A"]) == 0
    assert _json(capsys)["verified"] is True

    assert cli.main(["live-scene", "2"]) == 0
    assert _json(capsys)["scene"] == 2 and fake.cc[-1] == (93, 1)

    assert cli.main(["live-param", "DLY", "f.back", "55"]) == 0
    out = _json(capsys)
    assert out["value"] == 55 and out["saved"] is False

    assert cli.main(["live-block", "DLY", "off"]) == 0
    out = _json(capsys)
    assert out["on"] is False and out["saved"] is False


def test_cli_arrange_setlist_plans_then_applies(env, capsys, monkeypatch, tmp_path):
    named = {
        "85A": "A",
        "85B": "B",
        "90A": "C",
        "90B": "D",
    }
    blocks = {
        "A": (1, 1, 0),
        "B": (1, 2, 0),
        "C": (1, 4, 0),
        "D": (1, 7, 0),
    }
    stored = {}
    for slot, name in named.items():
        stored[slot_index(slot)] = _triple(_named_scene(name, [blocks[name]]))
    fake = FakeCliPedal(stored)
    _use_pedal(monkeypatch, fake)
    order = tmp_path / "order.json"
    order.write_text(
        json.dumps([{"slot": "90B", "name": "D"}, {"slot": "90A", "name": "C"}]),
        encoding="utf-8",
    )
    assert cli.main(["arrange-setlist", str(order), "--start", "85A"]) == 0
    plan = _json(capsys)
    assert plan["dry_run"] is True and plan["writes"] == 4
    assert fake.writes == []
    assert cli.main(["arrange-setlist", str(order), "--start", "85A", "--apply"]) == 0
    out = _json(capsys)
    assert out["arranged"] is True
    assert fake.stored[slot_index("85A")][1][318:319] == b"D"
    assert fake.stored[slot_index("85B")][1][318:319] == b"C"


def test_cli_list_and_load_user_ir(env, capsys, monkeypatch, tmp_path):
    fake = FakeIrPedal({0: "OE_BritAlnico212"})
    monkeypatch.setattr(user_ir, "IrPedal", lambda *args, **kwargs: fake)

    assert cli.main(["list-user-irs"]) == 0
    out = _json(capsys)
    assert [item["slot"] for item in out["loaded"]] == ["U61"]
    assert len(out["empty"]) == 59

    wav = _wav(tmp_path / "a.wav", [0.0, 0.5, -0.25])
    assert cli.main(["load-user-ir", str(wav), "U62", "MI CAJA"]) == 0
    out = _json(capsys)
    assert out["verified"] is True and out["slot"] == "U62"
    assert fake.uploads == [(1, "MI CAJA")]

    with pytest.raises(ValueError, match="already holds"):
        cli.main(["load-user-ir", str(wav), "U61", "NUEVO"])


def test_cli_set_global(env, capsys, monkeypatch):
    fake = FakeCliPedal({slot_index("92A"): _eco_scenes("ECO")})
    _use_pedal(monkeypatch, fake)
    assert cli.main(["set-global", "output_volume", "40"]) == 0
    out = _json(capsys)
    assert out["sent"] == "B0 08 28" and fake.console[-1] == (8, 40)
    assert cli.main(["set-global", "tuner"]) == 0
    out = _json(capsys)
    assert out["sent"] == "BF 06 25" and fake.cc[-1] == (6, 37)


@pytest.mark.parametrize("kind", ["nam", "ir"])
def test_offline_inspection_matches_mcp(kind, tmp_path, capsys, monkeypatch):
    import asyncio

    from mcp.server.mcpserver.exceptions import ToolError
    from test_nam_info import _a2_capture

    from nux_mg50_mcp.driver import MockDriver
    from nux_mg50_mcp.midi import user_amp
    from nux_mg50_mcp.server import create_server

    def refuse(*args, **kwargs):
        pytest.fail("offline inspection attempted MIDI access")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    monkeypatch.setattr(user_ir, "IrPedal", refuse)
    monkeypatch.setattr(user_amp, "UserAmpPedal", refuse)
    monkeypatch.setattr(ports, "nux_audio_running", refuse)
    folder = tmp_path / "my files"
    nested = folder / "sub"
    nested.mkdir(parents=True)
    if kind == "nam":
        good = _a2_capture(folder / "one.nam")
        _a2_capture(nested / "two.nam")
    else:
        good = _wav(folder / "one.wav", [0.25])
        _wav(nested / "two.wav", [-0.5])
    bad = folder / ("broken" + good.suffix)
    bad.write_bytes(b"broken")
    tool = f"nux_{kind}_info"

    async def exercise():
        server = create_server(MockDriver())
        for paths, recursive, code in (
            ([good], False, 0),
            ([folder], False, 1),
            ([folder], True, 1),
            ([good, nested], False, 0),
            ([folder / "missing"], False, 1),
        ):
            args = list(map(str, paths))
            options = ["--recursive"] if recursive else []
            assert cli.main([f"{kind}-info", *args, *options]) == code
            expected = json.loads(capsys.readouterr().out)
            result = await server.call_tool(tool, {"paths": args, "recursive": recursive})
            assert not result.is_error
            assert result.structured_content == expected
        for paths in ([], [""], [str(bad)]):
            with pytest.raises(ToolError):
                await server.call_tool(tool, {"paths": paths})

    asyncio.run(exercise())
