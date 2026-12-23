import copy
import json

import pytest
from test_preset_builder import SPEC, _backup

from nux_mg50_mcp import cli
from nux_mg50_mcp.midi import drift, pedal_tools
from nux_mg50_mcp.midi.preset_builder import build_scenes

EMPTY = "USER'S EMPTY"


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups, specs = tmp_path / "bk", tmp_path / "specs"
    backups.mkdir()
    specs.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    monkeypatch.setenv("NUX_SPECS_DIR", str(specs))
    monkeypatch.setattr(pedal_tools, "_reference_backup", _backup)
    return backups, specs


def _entry(scenes):
    return {"scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()}}


def _empty():
    data = bytearray(343)
    data[318 : 318 + len(EMPTY)] = EMPTY.encode()
    return {n: bytes(data) for n in (1, 2, 3)}


def _write(backups, slots, stamp="20261213-100000"):
    path = backups / f"full_01A-99C_{stamp}_01.json"
    path.write_text(json.dumps({"kind": "full", "complete": True, "slots": slots}))


def _built(spec):
    return build_scenes(spec, _backup(), "90B")["scenes"]


def _param_offset(scenes, block_type, param):
    """Byte offset of a block's param (0-based after on/type/model) in scene 1."""
    data = scenes[1]
    for p in range(16):
        if data[p * 18 + 1] & 0x1F == block_type and data[p * 18]:
            return p * 18 + 3 + param
    raise AssertionError("block not found")


def test_same_tuned_and_different(env):
    backups, specs = env
    same = SPEC | {"slot": "91C"}
    tuned = SPEC | {"slot": "92A", "name": "AFINADO"}
    other = SPEC | {"slot": "92B", "name": "OTRO"}
    for i, spec in enumerate((same, tuned, other)):
        (specs / f"{spec['slot']}_{i}.json").write_text(json.dumps(spec))
    s_tuned = {n: bytearray(s) for n, s in _built(tuned).items()}
    at = _param_offset(s_tuned, 1, 0)  # NG sens, as the gate calibration leaves it
    for scene in s_tuned.values():
        scene[at] = 33
    s_other = {n: bytearray(s) for n, s in _built(other).items()}
    at = _param_offset(s_other, 1, 1)  # NG decay: not a tuning knob
    s_other[2][at] = 77
    _write(backups, {
        "91C": _entry(_built(same)), "92A": _entry(s_tuned), "92B": _entry(s_other),
        "93A": _entry(_empty()), "90A": _entry(_built(SPEC | {"name": "SIN SPEC"})),
    })  # fmt: skip
    out = drift.spec_drift()
    status = {p["slot"]: p["status"] for p in out["presets"]}
    assert status == {"91C": "igual", "92A": "solo ajustes de nivel o gate", "92B": "distinto"}
    tuned_item = next(p for p in out["presets"] if p["slot"] == "92A")
    assert tuned_item["tuned"][0] == "S1 NG sens: spec 15, pedal 33"
    other_item = next(p for p in out["presets"] if p["slot"] == "92B")
    assert other_item["detail"] == ["S2 NG decay: spec 50, pedal 77"]
    assert out["user_slots_without_spec"] == ["90A SIN SPEC"]
    assert out["summary"] == {"igual": 1, "solo ajustes de nivel o gate": 1, "distinto": 1}


def test_two_specs_for_one_slot_and_missing_data(env):
    backups, specs = env
    current = SPEC | {"slot": "89C", "name": "SUN HITS"}
    old = SPEC | {"slot": "89C", "name": "TEST VIEJO"}
    (specs / "89C_a_test.json").write_text(json.dumps(old))
    (specs / "89C_b_sun.json").write_text(json.dumps(current))
    (specs / "94A.json").write_text(json.dumps(SPEC | {"slot": "94A"}))
    (specs / "94B.json").write_text(json.dumps(SPEC | {"slot": "94B"}))
    (specs / "roto.json").write_text("{")
    _write(backups, {"89C": _entry(_built(current)), "94B": _entry(_empty())})
    out = drift.spec_drift()
    items = {(p["slot"], p["name"]): p["status"] for p in out["presets"]}
    assert items[("89C", "SUN HITS")] == "igual"
    assert items[("89C", "TEST VIEJO")].startswith("otra spec del mismo slot")
    assert items[("94A", "REVERSO LUSH")] == "sin respaldo"
    assert items[("94B", "REVERSO LUSH")] == "slot vacío"
    assert out["problems"][0].startswith("roto.json: JSON ilegible")
    only = drift.spec_drift(["89c"])
    assert {p["slot"] for p in only["presets"]} == {"89C"}
    assert only["user_slots_without_spec"] == []


def test_compare_reports_model_order_and_missing_blocks():
    def preset(chain, **kw):
        return {
            "name": "X",
            "exp": None,
            "ctrl": "TAP",
            "scenes": {n: chain for n in (1, 2, 3)},
            **kw,
        }

    ng = {"block": "NG", "on": True, "model": "Noise Gate", "params": {"sens": 10}}
    amp = {"block": "AMP", "on": True, "model": "Twin Rvb", "params": {"gain": 40}}
    amp2 = amp | {"model": "JC120"}
    rvb = {"block": "RVB", "on": False, "model": "Hall", "params": {}}
    diff = drift.compare_presets(preset([ng, amp]), preset([amp, ng], ctrl="SCENE"))
    assert diff["other"][0] == "CTRL: spec TAP, pedal SCENE"
    assert "S1 orden: spec NG > AMP, pedal AMP > NG" in diff["other"]
    diff = drift.compare_presets(preset([ng, amp]), preset([ng, amp2, rvb]))
    assert "S1 AMP: modelo spec Twin Rvb, pedal JC120" in diff["other"]
    assert "S3 RVB: en la pedalera, no en la spec" in diff["other"]
    # a reverb's level is its mix, not a leveling knob; an IR level is
    rvb_on = rvb | {"on": True, "params": {"level": 30}}
    ir = {"block": "IR", "on": True, "model": "JC120", "params": {"level": 50}}
    diff = drift.compare_presets(
        preset([rvb_on, ir]),
        preset([rvb_on | {"params": {"level": 45}}, ir | {"params": {"level": 60}}]),
    )
    assert diff["other"] == ["S1 RVB level: spec 30, pedal 45", "S2 RVB level: spec 30, pedal 45",
                             "S3 RVB level: spec 30, pedal 45"]  # fmt: skip
    assert diff["tuned"][0] == "S1 IR level: spec 50, pedal 60"


def test_spec_sync_dry_run_then_writes_only_tuned_values(env, capsys):
    backups, specs = env
    tuned = SPEC | {"slot": "92A", "name": "AFINADO"}
    path = specs / "92A_afinado.json"
    original_text = json.dumps(tuned, indent=4).replace("\n", "\r\n") + "\r\n"
    path.write_bytes(original_text.encode("utf-8"))
    scenes = {n: bytearray(s) for n, s in _built(tuned).items()}
    at = _param_offset(scenes, 1, 0)  # NG sens in scene 1 only
    scenes[1][at] = 33
    _write(backups, {"92A": _entry(scenes)})

    plan = drift.spec_sync()
    assert plan["dry_run"] is True and plan["written"] == [] and plan["saved"] is False
    assert plan["summary"]["would_update"] == 1
    entry = next(f for f in plan["files"] if f["action"] == "would-update")
    assert entry["changes"] == [
        {"scene": 1, "block": "NG", "control": "sens", "from": 15, "to": 33}
    ]
    assert path.read_bytes().decode("utf-8") == original_text

    out = drift.spec_sync(apply=True)
    assert out["dry_run"] is False and out["written"] == ["92A_afinado.json"]
    assert out["saved"] is True
    updated_entry = next(f for f in out["files"] if f["action"] == "updated")
    assert updated_entry["verified"] is True
    text = path.read_bytes().decode("utf-8")
    assert "\r\n" in text and text.endswith("\r\n")
    assert text.splitlines()[1].startswith('    "slot"')
    updated = json.loads(text)
    assert list(updated) == list(tuned)
    assert updated["chain"][0]["params"] == {"sens": 15, "decay": 50}
    assert updated["scenes"]["1"]["params"]["NG"] == {"sens": 33}
    assert updated["scenes"]["3"]["params"]["DLY"] == {"mix": 50}
    assert drift.spec_drift()["presets"][0]["status"] == "igual"

    capsys.readouterr()
    assert drift.spec_sync()["written"] == []
    assert cli.main(["spec-sync", "92A"]) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["summary"]["would_update"] == 0


def test_spec_sync_skips_distinct_unless_flagged(env):
    backups, specs = env
    other = SPEC | {"slot": "92B", "name": "OTRO"}
    path = specs / "92B_otro.json"
    path.write_text(json.dumps(other, indent=2) + "\n", encoding="utf-8")
    scenes = {n: bytearray(s) for n, s in _built(other).items()}
    scenes[1][_param_offset(scenes, 1, 0)] = 33  # NG sens: tuned
    scenes[2][_param_offset(scenes, 1, 1)] = 77  # NG decay: a real change
    _write(backups, {"92B": _entry(scenes)})

    plan = drift.spec_sync()
    skipped = next(f for f in plan["files"] if f["file"] == "92B_otro.json")
    assert skipped["action"] == "skipped" and "include-distinct" in skipped["reason"]
    assert json.loads(path.read_text(encoding="utf-8")) == other
    assert drift.spec_sync(apply=True)["written"] == []

    out = drift.spec_sync(apply=True, include_distinct=True)
    assert out["written"] == ["92B_otro.json"]
    updated_file = json.loads(path.read_text(encoding="utf-8"))
    assert updated_file["scenes"]["1"]["params"]["NG"] == {"sens": 33}
    assert updated_file["chain"][0]["params"]["decay"] == 50
    assert "2" not in updated_file["scenes"]
    rebuilt = build_scenes(updated_file, _backup(), "90B")["scenes"]
    index = pedal_tools._index("92B")
    tuned_after = drift.compare_presets(
        pedal_tools._readable_preset(index, rebuilt),
        pedal_tools._readable_preset(index, {n: bytes(v) for n, v in scenes.items()}),
    )
    assert tuned_after["tuned"] == []
    assert "S2 NG decay: spec 50, pedal 77" in tuned_after["other"]


def test_spec_sync_skips_duplicate_spec_unless_flagged(env):
    backups, specs = env
    spec = SPEC | {"slot": "89C", "name": "SUN HITS"}
    first, second = specs / "89C_a.json", specs / "89C_b.json"
    text = json.dumps(spec, indent=2) + "\n"
    first.write_text(text, encoding="utf-8")
    second.write_text(text, encoding="utf-8")
    scenes = {n: bytearray(s) for n, s in _built(spec).items()}
    for scene in scenes.values():
        scene[_param_offset(scenes, 1, 0)] = 33
    _write(backups, {"89C": _entry(scenes)})

    plan = drift.spec_sync()
    actions = {f["file"]: f["action"] for f in plan["files"]}
    assert actions == {"89C_a.json": "would-update", "89C_b.json": "skipped"}
    skipped = next(f for f in plan["files"] if f["action"] == "skipped")
    assert "include-duplicates" in skipped["reason"]
    out = drift.spec_sync(apply=True)
    assert out["written"] == ["89C_a.json"]
    assert first.read_text(encoding="utf-8") != text
    assert second.read_text(encoding="utf-8") == text
    out = drift.spec_sync(apply=True, include_duplicates=True)
    assert out["written"] == ["89C_b.json"]
    assert second.read_text(encoding="utf-8") != text
    assert json.loads(second.read_text(encoding="utf-8"))["scenes"]["1"]["params"]["NG"] == {
        "sens": 33
    }


def _rb(block, model, on=True, params=None, raw=None):
    item = {"block": block, "model": model, "on": on, "params": params or {}}
    if raw is not None:
        item["params_raw"] = raw
    return item


def test_compare_presets_reports_missing_blocks_states_and_unmapped_bytes():
    want = {
        "name": "X",
        "exp": None,
        "ctrl": "TAP",
        "scenes": {
            1: [
                _rb("NG", "Noise Gate", params={"sens": 15}),
                _rb("EFX", "Desconocido", raw=[1, 2]),
                _rb("DLY", "Reverse", on=True),
                _rb("RVB", "Hall", on=False),
            ],
            2: [],
            3: [],
        },
    }
    have = {
        "name": "X",
        "exp": None,
        "ctrl": "TAP",
        "scenes": {
            1: [
                _rb("EFX", "Desconocido", raw=[9, 9]),
                _rb("DLY", "Reverse", on=False),
                _rb("RVB", "Hall", on=True),
            ],
            2: [],
            3: [_rb("CMP", "Rose Comp")],
        },
    }
    diff = drift.compare_presets(want, have)
    assert "S1 NG: en la spec, no en la pedalera" in diff["other"]
    assert "S1 DLY: spec on, pedal off" in diff["other"]
    assert "S1 RVB: spec off, pedal on" in diff["other"]
    assert "S1 EFX: bytes distintos (modelo sin mapa)" in diff["other"]
    assert "S3 CMP: en la pedalera, no en la spec" in diff["other"]
    assert diff["tuned"] == [] and diff["tuned_values"] == []


def test_scenes_from_entry_rejects_bad_hex_or_length():
    assert drift._scenes_from_entry({"scene_bytes": {"1": "zz", "2": "00", "3": "00"}}) is None
    assert drift._scenes_from_entry({"scene_bytes": {"1": "00"}}) is None
    assert drift._scenes_from_entry(None) is None


def test_dump_like_single_line_spec():
    assert drift._dump_like('{"slot": "92A"}', {"a": 1}) == '{"a": 1}'


def test_apply_tuned_rejects_malformed_spec_shapes():
    change = {"block": "NG", "scene": 1, "control": "sens", "pedal": 33}
    with pytest.raises(ValueError, match="not in the spec chain"):
        drift._apply_tuned(copy.deepcopy(SPEC), [{**change, "block": "NOEXISTE"}])
    bad_scenes = copy.deepcopy(SPEC)
    bad_scenes["scenes"] = "no es un objeto"
    with pytest.raises(ValueError, match='spec "scenes" must be an object'):
        drift._apply_tuned(bad_scenes, [change])
    bad_rule = copy.deepcopy(SPEC)
    bad_rule["scenes"] = {"1": "no es un objeto"}
    with pytest.raises(ValueError, match='scenes\\["1"\\] must be an object'):
        drift._apply_tuned(bad_rule, [change])
    bad_params = copy.deepcopy(SPEC)
    bad_params["scenes"] = {"1": {"params": "no es un objeto"}}
    with pytest.raises(ValueError, match="params.*must be an object"):
        drift._apply_tuned(bad_params, [change])
    bad_block = copy.deepcopy(SPEC)
    bad_block["scenes"] = {"1": {"params": {"NG": "no es un objeto"}}}
    with pytest.raises(ValueError, match="NG.*must be an object"):
        drift._apply_tuned(bad_block, [change])


def test_spec_drift_reports_missing_folder_invalid_slots_and_build_errors(env, monkeypatch):
    backups, specs = env
    _write(backups, {"91C": _entry(_built(SPEC | {"slot": "91C"}))})
    (specs / "sin_slot.json").write_text(json.dumps({"name": "X"}), encoding="utf-8")
    malo = {"slot": "94A", "name": "MALO", "chain": [{"block": "AMP", "model": "No Existe"}]}
    (specs / "malo.json").write_text(json.dumps(malo), encoding="utf-8")
    out = drift.spec_drift()
    assert "sin_slot.json: spec sin slot válido" in out["problems"]
    item = next(p for p in out["presets"] if p["file"] == "malo.json")
    assert item["status"] == "error" and "no se puede construir" in item["detail"][0]
    plan = drift.spec_sync()
    skipped = next(f for f in plan["files"] if f["file"] == "malo.json")
    assert skipped["action"] == "skipped"
    assert skipped["reason"] == "sin datos comparables: error"
    missing = specs / "no-existe"
    monkeypatch.setenv("NUX_SPECS_DIR", str(missing))
    with pytest.raises(RuntimeError, match="no specs folder"):
        drift.spec_drift()


def test_spec_sync_reports_apply_and_verification_errors(env, monkeypatch):
    backups, specs = env
    tuned = SPEC | {"slot": "92A", "name": "AFINADO"}
    path = specs / "92A_afinado.json"
    path.write_text(json.dumps(tuned, indent=2) + "\n", encoding="utf-8")
    scenes = {n: bytearray(s) for n, s in _built(tuned).items()}
    scenes[1][_param_offset(scenes, 1, 0)] = 33
    _write(backups, {"92A": _entry(scenes)})
    real_analyze = drift._analyze

    def failing_apply(spec, changes):
        raise RuntimeError("no se pudo aplicar")

    with monkeypatch.context() as patch:
        patch.setattr(drift, "_apply_tuned", failing_apply)
        failed = drift.spec_sync(apply=True)
    assert failed["written"] == [] and failed["saved"] is False
    assert failed["summary"]["errors"] == 1
    entry = next(f for f in failed["files"] if f["action"] == "error")
    assert entry["reason"] == "no se pudo aplicar"
    assert failed["errors"] == [
        {"file": "92A_afinado.json", "slot": "92A", "error": "no se pudo aplicar"}
    ]
    calls = {"n": 0}

    def stale_after(real):
        def fake_analyze(slots=None):
            result, records = real(slots)
            calls["n"] += 1
            if calls["n"] == 1:
                return result, records
            stale = {}
            for name, rec in records.items():
                copy_rec = dict(rec)
                copy_rec["tuned_values"] = [
                    {"scene": 1, "block": "NG", "control": "sens", "spec": 33, "pedal": 33}
                ]
                stale[name] = copy_rec
            return result, stale

        return fake_analyze

    monkeypatch.setattr(drift, "_analyze", stale_after(real_analyze))
    out = drift.spec_sync(apply=True)
    assert out["written"] == ["92A_afinado.json"] and out["saved"] is True
    assert out["summary"]["errors"] == 1
    entry = next(f for f in out["files"] if f["file"] == "92A_afinado.json")
    assert entry["action"] == "error" and entry["verified"] is False
    assert entry["reason"] == "the rebuilt spec still differs in tuned values"


def test_compare_presets_reports_preset_volume_differences_as_other():
    idx = pedal_tools._index("91C")
    want = pedal_tools._readable_preset(idx, _built(SPEC))
    scenes = {n: bytearray(s) for n, s in _built(SPEC).items()}
    scenes[2][342] = 75  # +6 dB tuned on the pedal
    have = pedal_tools._readable_preset(idx, {n: bytes(d) for n, d in scenes.items()})
    assert want["preset_volume_db"] == {"1": 0, "2": 0, "3": 0}
    assert have["preset_volume_db"] == {"1": 0, "2": 6, "3": 0}
    diff = drift.compare_presets(want, have)
    assert diff["tuned"] == []
    assert diff["other"] == ["S2 preset_volume_db: spec 0, pedal 6"]
