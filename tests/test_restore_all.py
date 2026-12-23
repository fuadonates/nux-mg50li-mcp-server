import asyncio
import json

import pytest
from test_preset_builder import SPEC, _backup

from nux_mg50_mcp.driver import MockDriver
from nux_mg50_mcp.midi import mg50_protocol, pedal_tools, ports
from nux_mg50_mcp.midi.backup import slot_index
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, _slot_name, build_scenes
from nux_mg50_mcp.midi.restore_all import restore_all
from nux_mg50_mcp.server import create_server


class MemoryPedal:
    """Stands in for _Pedal: stored scenes per preset index, no MIDI."""

    def __init__(self, stored, fail_on=None):
        self.stored = {
            index: {n: bytes(v) for n, v in scenes.items()} for index, scenes in stored.items()
        }
        self.allow_writes_to = None
        self.fail_on = fail_on
        self.writes = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read_scenes(self, index, edit_buffer=False):
        return dict(self.stored[index])

    def write_scenes(self, index, scenes):
        assert self.allow_writes_to == index
        if self.fail_on == index:
            raise RuntimeError("pedal stopped answering")
        self.writes.append(index)
        self.stored[index] = {n: bytes(v) for n, v in scenes.items()}


def _empty_scenes():
    data = bytearray(343)
    data[318 : 318 + len(EMPTY_NAME)] = EMPTY_NAME.encode()
    return {n: bytes(data) for n in (1, 2, 3)}


def _built(spec):
    return build_scenes(spec, _backup(), "90B")["scenes"]


def _write_full(backups, slots, stamp="20261214-120000"):
    encoded = {}
    for label, scenes in slots.items():
        if isinstance(scenes, dict) and "scene_bytes" not in scenes:
            scenes = {
                "name": _slot_name(scenes[1]),
                "scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()},
            }
        encoded[label] = scenes
    payload = {"kind": "full", "complete": True, "slots": encoded}
    path = backups / f"full_01A-99C_{stamp}_01.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path.name


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    monkeypatch.delenv("NUX_DRIVER", raising=False)
    monkeypatch.setattr(ports, "nux_audio_running", lambda: False)
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)
    return backups


def _use_pedal(monkeypatch, pedal):
    monkeypatch.setattr(mg50_protocol, "_Pedal", lambda *args, **kwargs: pedal)


def test_restore_all_dry_run_plans_without_writing(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    b = _built(SPEC | {"slot": "92A", "name": "DOS", "scenes": {"1": {"off": ["DLY"]}}})
    file = _write_full(backups, {"91C": a, "92A": b})
    pedal = MemoryPedal({slot_index("91C"): _empty_scenes(), slot_index("92A"): a})
    _use_pedal(monkeypatch, pedal)
    out = restore_all(file, slots=["91C", "92A"])
    assert out["dry_run"] is True and out["status"] == "plan"
    by = {t["slot"]: t for t in out["to_restore"]}
    assert set(by) == {"91C", "92A"}
    assert by["91C"]["name"] == "UNO" and by["91C"]["current_name"] == EMPTY_NAME
    assert by["91C"]["changed_scenes"] == [1, 2, 3]
    assert by["92A"]["current_name"] == "UNO" and by["92A"]["name"] == "DOS"
    assert out["unchanged"] == [] and out["skipped"] == []
    assert out["counts"] == {"to_restore": 2, "unchanged": 0, "skipped": 0}
    assert set(out["not_restored"]) == {"user_irs", "global_settings"}
    assert pedal.writes == []  # dry_run never writes


def test_restore_all_apply_writes_verifies_and_backs_up(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    b = _built(SPEC | {"slot": "92A", "name": "DOS", "scenes": {"1": {"off": ["DLY"]}}})
    file = _write_full(backups, {"91C": a, "92A": b})
    pedal = MemoryPedal({slot_index("91C"): _empty_scenes(), slot_index("92A"): a})
    _use_pedal(monkeypatch, pedal)
    out = restore_all(file, slots=["91C", "92A"], dry_run=False)
    assert out["dry_run"] is False and out["status"] == "restored"
    assert [r["slot"] for r in out["restored"]] == ["91C", "92A"]
    assert all(r["verified"] for r in out["restored"])
    assert pedal.stored[slot_index("91C")] == a
    assert pedal.stored[slot_index("92A")] == b
    first = out["restored"][0]
    assert first["previous_saved_in"].startswith("restoreall_91C_")
    saved = json.loads((backups / first["previous_saved_in"]).read_text())
    assert saved["slot"] == "91C" and saved["name"] == EMPTY_NAME
    assert out["failed"] is None
    # a second run finds nothing left to do and writes nothing new
    out2 = restore_all(file, slots=["91C", "92A"], dry_run=False)
    assert out2["status"] == "nothing_to_do" and out2["restored"] == []
    assert out2["unchanged"] == ["91C", "92A"]
    assert len(pedal.writes) == 2


def test_restore_all_skips_matching_empty_and_malformed_slots(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    file = _write_full(
        backups,
        {
            "91C": a,
            "92A": _empty_scenes(),
            "92B": {"name": "ROTO", "scene_bytes": {"1": "00"}},
            "92C": "nope",
        },
    )
    pedal = MemoryPedal({slot_index("91C"): a})
    _use_pedal(monkeypatch, pedal)
    out = restore_all(file, first="91C", last="92C")
    assert out["to_restore"] == [] and out["unchanged"] == ["91C"]
    skipped = " ".join(out["skipped"])
    assert "92A: empty in the backup" in skipped
    assert "92B:" in skipped and "3 scenes" in skipped
    assert "92C: not in the backup" in skipped
    # slots outside the range do not even count as skipped
    only = restore_all(file, slots=["91C"])
    assert only["skipped"] == []
    with pytest.raises(ValueError, match="not a backup file"):
        restore_all("../fuera.json")
    with pytest.raises(ValueError, match="slots"):
        restore_all(file, slots=[])
    with pytest.raises(ValueError, match="comes after"):
        restore_all(file, first="99C", last="01A")


def test_restore_all_stops_on_a_failed_write_and_keeps_prior_ones(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    b = _built(SPEC | {"slot": "92A", "name": "DOS"})
    file = _write_full(backups, {"91C": a, "92A": b})
    pedal = MemoryPedal(
        {slot_index("91C"): _empty_scenes(), slot_index("92A"): _empty_scenes()},
        fail_on=slot_index("92A"),
    )
    _use_pedal(monkeypatch, pedal)
    out = restore_all(file, slots=["91C", "92A"], dry_run=False)
    assert out["status"] == "stopped"
    assert [r["slot"] for r in out["restored"]] == ["91C"]
    assert out["failed"]["slot"] == "92A" and "failed" in out["failed"]["error"]
    assert pedal.stored[slot_index("91C")] == a
    assert out["counts"]["restored"] == 1
    assert "run restore-all again" in out["note"]


def test_restore_all_nothing_to_restore_does_not_open_the_pedal(env, monkeypatch):
    backups = env
    file = _write_full(backups, {"91C": _empty_scenes()})

    def refuse(*args, **kwargs):
        raise AssertionError("the pedal must not be opened")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    out = restore_all(file, slots=["91C"])
    assert out["status"] == "nothing_to_do"
    assert out["to_restore"] == [] and out["restored"] == []
    assert out["dry_run"] is True


def test_cli_restore_all_plans_and_applies(env, monkeypatch, capsys):
    from nux_mg50_mcp import cli

    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    file = _write_full(backups, {"91C": a})
    pedal = MemoryPedal({slot_index("91C"): _empty_scenes()})
    _use_pedal(monkeypatch, pedal)
    argv = ["restore-all", "--from", file, "--slots", "91C"]
    assert cli.main(argv) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["dry_run"] is True and plan["to_restore"][0]["slot"] == "91C"
    assert pedal.writes == []
    assert cli.main([*argv, "--apply"]) == 0
    done = json.loads(capsys.readouterr().out)
    assert done["dry_run"] is False and done["restored"][0]["slot"] == "91C"
    assert pedal.stored[slot_index("91C")] == a


def test_mcp_tool_restore_all_defaults_to_dry_run(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    file = _write_full(backups, {"91C": a})
    pedal = MemoryPedal({slot_index("91C"): _empty_scenes()})
    _use_pedal(monkeypatch, pedal)

    async def exercise():
        server = create_server(MockDriver())
        tools = await server.list_tools()
        assert "nux_pedal_restore_all" in {t.name for t in tools}
        result = await server.call_tool(
            "nux_pedal_restore_all", {"backup_file": file, "slots": ["91C"]}
        )
        assert not result.is_error
        payload = result.structured_content
        assert payload["dry_run"] is True and payload["to_restore"][0]["slot"] == "91C"
        assert not pedal.writes

    asyncio.run(exercise())


def test_restore_all_skips_unreadable_scene_bytes_without_opening_the_pedal(env, monkeypatch):
    backups = env
    file = _write_full(
        backups,
        {
            "92B": {"name": "ROTO", "scene_bytes": ["no", "es", "un", "dict"]},
            "92C": {"name": "HEX MALO", "scene_bytes": {"1": "zz", "2": "00", "3": "00"}},
        },
    )

    def refuse(*args, **kwargs):
        raise AssertionError("nothing to restore: the pedal must not be opened")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    out = restore_all(file, slots=["92B", "92C"])
    assert out["status"] == "nothing_to_do" and out["to_restore"] == []
    skipped = " ".join(out["skipped"])
    assert "92B: unreadable scene_bytes in the backup" in skipped
    assert "92C: unreadable scene_bytes in the backup" in skipped


def test_restore_all_slot_that_changes_to_the_backup_between_reads_is_unchanged(env, monkeypatch):
    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    file = _write_full(backups, {"91C": a})

    class FlipsToTarget(MemoryPedal):
        def __init__(self, stored, target):
            super().__init__(stored)
            self.target = target
            self.reads = 0

        def read_scenes(self, index, edit_buffer=False):
            self.reads += 1
            if self.reads >= 2:
                return dict(self.target)
            return super().read_scenes(index, edit_buffer)

    pedal = FlipsToTarget({slot_index("91C"): _empty_scenes()}, a)
    _use_pedal(monkeypatch, pedal)
    out = restore_all(file, slots=["91C"], dry_run=False)
    assert out["status"] == "nothing_to_do"
    assert out["unchanged"] == ["91C"] and out["restored"] == []
    assert out["failed"] is None and pedal.writes == []


def test_restore_all_stops_when_the_verifier_returns_a_different_scene_set(env, monkeypatch):
    from nux_mg50_mcp.midi import preset_builder

    backups = env
    a = _built(SPEC | {"slot": "91C", "name": "UNO"})
    file = _write_full(backups, {"91C": a})
    pedal = MemoryPedal({slot_index("91C"): _empty_scenes()})
    _use_pedal(monkeypatch, pedal)

    def wrong_read_back(pedal, index, before, scenes, path):
        return {**a, 2: b"\x00" * 343}

    monkeypatch.setattr(preset_builder, "_write_verified", wrong_read_back)
    out = restore_all(file, slots=["91C"], dry_run=False)
    assert out["status"] == "stopped"
    assert out["failed"]["slot"] == "91C"
    assert out["failed"]["error"] == "read back after the write does not match the backup"
    assert out["failed"]["previous_saved_in"].startswith("restoreall_91C_")
    assert out["restored"] == [] and out["counts"]["restored"] == 0
    assert "run restore-all again" in out["note"]
