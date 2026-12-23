"""Guardar la cadena editada en el visor: bytes sintéticos, sin MIDI ni datos personales."""

import importlib
from pathlib import Path

import pytest
from test_visor_vivo import fake_scene

from nux_mg50_mcp.midi.backup import CHAIN_SLOT_SIZE as S
from nux_mg50_mcp.midi.preset_builder import (
    CTRL_OFFSETS,
    EXP_OFFSET,
    PARALLEL_FLAG_OFFSET,
    ROW_B_FIRST,
    model_info,
)


@pytest.fixture
def save(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("visor_guardar")


def chain_scene(exp=False):
    """NG en 1, AMP Deluxe Rvb en 2 con bytes sin nombre, MOD CE-1 apagado en 3."""
    b = bytearray(fake_scene())
    b[EXP_OFFSET : EXP_OFFSET + 3] = bytes([4, 1, 0]) if exp else bytes(3)
    b[S : 2 * S] = bytes([1, 4, 1, 30, 40, 50, 60, 70, 0, 0, 0, 2, 50, 50] + [0] * 4)
    b[2 * S : 3 * S] = bytes([0, 11, 0, 40, 50, 60] + [0] * 12)
    return bytes(b)


def command(scenes, slot="89C", name="TEST"):
    return {"op": "save", "revision": "r", "value": slot, "name": name, "scenes": scenes}


NG = {"pos": 1, "block": "NG", "model": "Noise Gate", "on": True}
AMP = {"pos": 2, "block": "AMP", "model": "Deluxe Rvb", "on": True}
MOD = {"pos": 3, "block": "MOD", "model": "CE-1", "on": False}
SAME = {"a": [NG, AMP, MOD], "b": []}


def test_move_keeps_bytes_and_untouched_scenes(save):
    raw = {1: chain_scene(), 2: chain_scene(), 3: chain_scene()}
    scenes = [{"a": [AMP, NG, MOD], "b": []}, {"a": [AMP, NG, {**MOD, "on": True}], "b": []}, SAME]
    out = save.rebuild(raw, command(scenes))
    old = raw[1]
    assert out[1][:S] == old[S : 2 * S] and out[1][S : 2 * S] == old[:S]
    assert out[1][2 * S : 3 * S] == old[2 * S : 3 * S]
    assert out[2][2 * S] == 1 and out[2][2 * S + 1 : 3 * S] == old[2 * S + 1 : 3 * S]
    assert out[3] is raw[3]
    assert out[1][8 * S : 16 * S] == (bytes([1]) + bytes(S - 1)) * 8
    for n in (1, 2):
        assert out[n][16 * S :] == old[16 * S :]


def test_new_blocks_keep_level_and_take_free_instance(save):
    raw = dict.fromkeys((1, 2, 3), chain_scene())
    efx = {
        "pos": None,
        "block": "EFX",
        "model": "Dist One",
        "on": True,
        "params": {"level": 80, "drive": 40},
    }
    amp = {**AMP, "model": "Plexi 100W"}
    out = save.rebuild(raw, command([{"a": [NG, amp, efx, MOD], "b": []}] * 3))[1]
    assert out[S + 1] == 4 and out[S + 2] == model_info("AMP", "Plexi 100W")[0]
    index, _ = model_info("EFX", "Dist One")
    assert out[2 * S : 2 * S + 6] == bytes([1, 3, index, 80, 0, 40])
    assert out[PARALLEL_FLAG_OFFSET] == 0


def test_parallel_branch_and_flag(save):
    raw = dict.fromkeys((1, 2, 3), chain_scene())
    div = {"pos": None, "block": "DIV", "model": "Split", "on": True}
    scenes = [
        {"a": [NG, div, AMP, {"pos": None, "block": "MIX", "model": "Mix", "on": True}], "b": [MOD]}
    ] * 3
    with pytest.raises(ValueError, match="DIV no se agrega"):
        save.rebuild(raw, command(scenes))
    base = bytearray(chain_scene())
    base[3 * S : 4 * S] = bytes([1, 13, 0, 2, 100, 100] + [0] * 12)
    base[4 * S : 5 * S] = bytes([1, 14, 0, 100, 50, 100, 50] + [0] * 11)
    raw = dict.fromkeys((1, 2, 3), bytes(base))
    div, mix = (
        {"pos": 4, "block": "DIV", "model": "Split", "on": True},
        {"pos": 5, "block": "MIX", "model": "Mix", "on": True},
    )
    out = save.rebuild(raw, command([{"a": [NG, div, AMP, mix], "b": [MOD]}] * 3))[1]
    assert out[PARALLEL_FLAG_OFFSET] == 2
    assert out[(ROW_B_FIRST + 1) * S + 1] == 11  # la fila B arranca en la columna del DIV


@pytest.mark.parametrize(
    "change,message",
    [
        ({"name": "USER'S EMPTY"}, "vacío"),
        ({"name": "OTRO"}, "nombre"),
        ({"scenes": [SAME] * 2}, "escenas"),
        ({"scenes": [{"a": [NG, AMP, AMP], "b": []}] * 3}, "dos veces"),
        ({"scenes": [{"a": [{**AMP, "block": "MOD"}], "b": []}] * 3}, "cambió"),
        ({"scenes": [{"a": [{**NG, "pos": None}] * 9, "b": []}] * 3}, "Máximo"),
        ({"scenes": [{"a": [NG, AMP], "b": [MOD]}] * 3}, "no admitida"),
        ({"scenes": [{"a": [NG, AMP, MOD, {**MOD, "pos": None}], "b": []}] * 3}, "no admitida"),
    ],
)
def test_refuses(save, change, message):
    raw = dict.fromkeys((1, 2, 3), chain_scene())
    scenes = change.pop("scenes", [{"a": [AMP, NG, MOD], "b": []}] * 3)
    with pytest.raises(ValueError, match=message):
        save.rebuild(raw, command(scenes, change.get("slot", "89C"), change.get("name", "TEST")))


def test_exp_and_ctrl_must_keep_their_block(save):
    raw = dict.fromkeys((1, 2, 3), chain_scene(exp=True))
    moved = save.rebuild(raw, command([{"a": [MOD, AMP, NG], "b": []}] * 3))[1]
    assert moved[EXP_OFFSET : EXP_OFFSET + 2] == bytes([4, 1])
    with pytest.raises(ValueError, match="EXP apunta a AMP"):
        save.rebuild(raw, command([{"a": [NG, MOD], "b": []}] * 3))
    with pytest.raises(ValueError, match="EXP apunta a AMP"):
        save.rebuild(raw, command([{"a": [NG, {**AMP, "model": "Plexi 100W"}, MOD], "b": []}] * 3))
    ctrl = bytearray(chain_scene())
    ctrl[CTRL_OFFSETS["footswitch"]] = 11
    raw = dict.fromkeys((1, 2, 3), bytes(ctrl))
    with pytest.raises(ValueError, match="CTRL apunta a MOD"):
        save.rebuild(raw, command([{"a": [NG, AMP], "b": []}] * 3))


def panel_pedal(monkeypatch, tmp_path, save):
    from test_visor_control import Panel

    from nux_mg50_mcp.midi import pedal_tools

    monkeypatch.setattr(pedal_tools, "backup_dir", lambda create=True: tmp_path)
    monkeypatch.setattr(save, "reference_backup", lambda: None)
    pedal = Panel()
    pedal.slot = 266  # 89C
    pedal.timeout = 0.6
    pedal.raw = dict.fromkeys((1, 2, 3), chain_scene())
    pedal.stored = dict(pedal.raw)
    return pedal


def test_execute_backs_up_writes_and_reloads(save, monkeypatch, tmp_path):
    control = importlib.import_module("visor_control")
    pedal = panel_pedal(monkeypatch, tmp_path, save)
    written = {}

    def write_scenes(index, scenes):
        assert pedal.allow_writes_to == index == 266 and pedal.timeout == 3.0
        written.update(scenes)
        pedal.stored = dict(scenes)

    pedal.write_scenes = write_scenes
    cmd = command([{"a": [AMP, NG, MOD], "b": []}] * 3)
    state, result = control.execute(pedal, control.observe(pedal), cmd)
    assert result["ok"] and result["saved"] and pedal.timeout == 0.6
    assert [p.name for p in tmp_path.iterdir()] == [result["backup"]]
    assert state.raw == written and pedal.sent[-2:] == [(84, 88), (85, 2)]
    pedal.slot = 0
    with pytest.raises(ValueError, match="otro preset"):
        control.execute(pedal, control.observe(pedal), cmd)


def test_execute_reports_a_bad_write_and_restores(save, monkeypatch, tmp_path):
    control = importlib.import_module("visor_control")
    pedal = panel_pedal(monkeypatch, tmp_path, save)
    original = dict(pedal.stored)
    writes = []

    def write_scenes(index, scenes):
        assert pedal.allow_writes_to == index == 266
        writes.append(dict(scenes))
        pedal.stored = {**scenes, 2: original[2]} if len(writes) == 1 else dict(scenes)

    pedal.write_scenes = write_scenes
    _, result = control.execute(
        pedal, control.observe(pedal), command([{"a": [AMP, NG, MOD], "b": []}] * 3)
    )
    assert not result["ok"] and result["restored"] is True
    assert writes[-1] == original and pedal.stored == original
    assert not any(cc in (84, 85) for cc, _ in pedal.sent)


def test_submit_answers_shape_errors_in_json(save):
    control = importlib.import_module("visor_control")
    result = control.Commands().submit(command([SAME] * 3, name="USER'S EMPTY"))
    assert result["ok"] is False and "vacío" in result["message"]


def test_ir_cab_change_keeps_its_exp(save):
    base = bytearray(chain_scene())
    base[3 * S : 4 * S] = bytes([1, 5, 0, 3, 50] + [0] * 13)
    base[EXP_OFFSET : EXP_OFFSET + 3] = bytes([5, 0, 1])
    raw = dict.fromkeys((1, 2, 3), bytes(base))
    from nux_mg50_mcp.midi.preset_builder import ir_cab_name

    ir = {"pos": None, "block": "IR", "model": ir_cab_name(7), "on": True}
    out = save.rebuild(raw, command([{"a": [NG, AMP, ir, MOD], "b": []}] * 3))[1]
    assert out[2 * S + 1] == 5 and out[EXP_OFFSET : EXP_OFFSET + 2] == bytes([5, 0])
