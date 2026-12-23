"""Offline inspection of Neural Amp Modeler (.nam) captures for MG-50Li A2-Lite."""

import json
from pathlib import Path

import pytest

from nux_mg50_mcp import cli
from nux_mg50_mcp.midi import mg50_protocol, nam_info, user_amp, user_ir


def _a2_capture(
    path: Path,
    *,
    name: str = "VOX AC30TB",
    gear_type: str | None = "amp",
    t3k_gear: str | None = None,
    loudness: float | None = -18.5,
    lite_loudness: float | None = -18.6,
    sample_rate: int | None = 48000,
    esr: float | None = 0.0025,
) -> Path:
    meta: dict = {"name": name, "modeled_by": "tester"}
    if gear_type is not None:
        meta["gear_type"] = gear_type
    if t3k_gear is not None:
        meta["t3k_gear"] = t3k_gear
    if loudness is not None:
        meta["loudness"] = loudness
    if esr is not None:
        meta["training"] = {"validation_esr": esr}
    lite_meta: dict = {}
    if lite_loudness is not None:
        lite_meta["loudness"] = lite_loudness
    payload: dict = {
        "version": "0.7.0",
        "architecture": "SlimmableContainer",
        "metadata": meta,
        "config": {
            "submodels": [
                {
                    "max_value": 0.5,
                    "model": {
                        "version": "0.7.0",
                        "architecture": "WaveNet",
                        "metadata": lite_meta,
                        "weights": [0.1, -0.2, 0.3],
                        "sample_rate": sample_rate,
                    },
                },
                {
                    "max_value": 1,
                    "model": {
                        "version": "0.7.0",
                        "architecture": "WaveNet",
                        "metadata": {},
                        "weights": [0.1] * 8,
                        "sample_rate": sample_rate,
                    },
                },
            ]
        },
        "weights": [],
    }
    if sample_rate is not None:
        payload["sample_rate"] = sample_rate
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _legacy_wavenet(path: Path, sample_rate: int = 48000) -> Path:
    payload = {
        "version": "0.5.4",
        "architecture": "WaveNet",
        "metadata": {"name": "Legacy Amp", "gear_type": "amp", "loudness": -20.0},
        "config": {},
        "weights": [0.1, 0.2, 0.3],
        "sample_rate": sample_rate,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_nam_info_accepts_a2_lite_amp_and_rig(tmp_path):
    di = _a2_capture(tmp_path / "AC01_DI.nam", gear_type="amp", loudness=-23.29, esr=0.001899)
    info = nam_info.nam_info(di)
    assert info["a2_lite"] is True
    assert info["mg50li_compatible"] is True
    assert info["sample_rate"] == 48000
    assert info["name"] == "VOX AC30TB"
    assert info["modeled_by"] == "tester"
    assert info["loudness_db"] == -23.29
    assert info["lite_loudness_db"] == -18.6
    assert info["validation_esr"] == 0.001899
    assert info["ir_block_recommendation"] == "on"
    assert info["warnings"] == []
    assert [s["weight_count"] for s in info["submodels"]] == [3, 8]

    rig = _a2_capture(tmp_path / "AC03_RIG.nam", gear_type="amp_cab", t3k_gear="amp-cab")
    rig_info = nam_info.nam_info(rig)
    assert rig_info["mg50li_compatible"] is True
    assert rig_info["ir_block_recommendation"] == "off"
    assert rig_info["warnings"] == []


def test_nam_info_warns_for_pedal_and_unknown_gear_and_filename_fallback(tmp_path):
    pedal = _a2_capture(tmp_path / "BM01.nam", gear_type="pedal", t3k_gear="pedal")
    pedal_info = nam_info.nam_info(pedal)
    assert pedal_info["ir_block_recommendation"] == "on"
    assert any("pedal-only" in w for w in pedal_info["warnings"])

    fb_rig = _a2_capture(tmp_path / "acme_rig_test.nam", gear_type=None, t3k_gear=None)
    assert nam_info.nam_info(fb_rig)["ir_block_recommendation"] == "off"

    fb_di = _a2_capture(tmp_path / "acme_di_test.nam", gear_type=None, t3k_gear=None)
    assert nam_info.nam_info(fb_di)["ir_block_recommendation"] == "on"

    unknown = _a2_capture(tmp_path / "mystery.nam", gear_type=None, t3k_gear=None, loudness=None)
    u_info = nam_info.nam_info(unknown)
    assert u_info["ir_block_recommendation"] == "check"
    assert any("unknown gear type" in w for w in u_info["warnings"])
    assert any("loudness" in w for w in u_info["warnings"])


def test_nam_info_flags_legacy_wavenet_and_wrong_sample_rate(tmp_path):
    legacy = _legacy_wavenet(tmp_path / "old.nam")
    info = nam_info.nam_info(legacy)
    assert info["a2_lite"] is False
    assert info["mg50li_compatible"] is False
    assert any("A2-Lite" in w for w in info["warnings"])

    sr44 = _a2_capture(tmp_path / "44k.nam", sample_rate=44100)
    sr_info = nam_info.nam_info(sr44)
    assert sr_info["a2_lite"] is True
    assert sr_info["mg50li_compatible"] is False
    assert any("44100 Hz" in w for w in sr_info["warnings"])


def test_nam_info_rejects_invalid_files(tmp_path):
    with pytest.raises(ValueError, match="not found"):
        nam_info.nam_info(tmp_path / "missing.nam")

    bad_json = tmp_path / "bad.nam"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="valid JSON"):
        nam_info.nam_info(bad_json)

    not_obj = tmp_path / "list.nam"
    not_obj.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(TypeError, match="object"):
        nam_info.nam_info(not_obj)

    no_arch = tmp_path / "noarch.nam"
    no_arch.write_text(json.dumps({"weights": [0.1]}), encoding="utf-8")
    with pytest.raises(ValueError, match="architecture"):
        nam_info.nam_info(no_arch)

    empty_w = tmp_path / "empty.nam"
    empty_w.write_text(json.dumps({"architecture": "WaveNet", "weights": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="no weights"):
        nam_info.nam_info(empty_w)

    empty_sub = tmp_path / "empty_sub.nam"
    empty_sub.write_text(
        json.dumps(
            {"architecture": "SlimmableContainer", "config": {"submodels": []}, "weights": []}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no weights"):
        nam_info.nam_info(empty_sub)


def test_nam_info_batch_empty_order_recursive_and_errors(tmp_path):
    empty = {
        "ok": True,
        "total": 0,
        "ok_count": 0,
        "error_count": 0,
        "compatible_count": 0,
        "summary": {"total": 0, "ok": 0, "errors": 0, "compatible": 0},
        "files": [],
    }
    assert nam_info.nam_info_batch([]) == empty

    folder = tmp_path / "caps"
    nested = folder / "sub"
    nested.mkdir(parents=True)
    assert nam_info.nam_info_batch([folder]) == empty
    assert nam_info.nam_info_batch([folder], recursive=True) == empty

    z = _a2_capture(folder / "z.NAM")
    a = _legacy_wavenet(folder / "a.nam")
    bad = folder / "broken.nam"
    bad.write_text("oops", encoding="utf-8")
    (folder / "notes.txt").write_text("ignore", encoding="utf-8")
    deep = _a2_capture(nested / "b.nam")

    flat = nam_info.nam_info_batch([folder, tmp_path / "nope.nam"])
    assert flat["ok"] is False
    assert flat["total"] == 4
    assert flat["ok_count"] == 2
    assert flat["error_count"] == 2
    assert flat["compatible_count"] == 1
    assert [Path(item["file"]).name for item in flat["files"][:3]] == [
        "a.nam",
        "broken.nam",
        "z.NAM",
    ]

    rec = nam_info.nam_info_batch([folder], recursive=True)
    assert [Path(item["file"]).name for item in rec["files"]] == [
        "a.nam",
        "broken.nam",
        "b.nam",
        "z.NAM",
    ]
    assert rec["compatible_count"] == 2

    explicit = nam_info.nam_info_batch([z, a, z, deep])
    assert explicit["ok"] is True
    assert [item["file"] for item in explicit["files"]] == [
        str(z),
        str(a),
        str(z),
        str(deep),
    ]


def test_cli_nam_info_and_never_opens_midi(tmp_path, capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("nam-info must not touch MIDI or the pedal")

    monkeypatch.setattr(mg50_protocol, "_Pedal", fail)
    monkeypatch.setattr(user_ir, "IrPedal", fail)
    monkeypatch.setattr(user_amp, "UserAmpPedal", fail)

    folder = tmp_path / "batch"
    nested = folder / "nested"
    nested.mkdir(parents=True)
    good = _a2_capture(folder / "good.nam")
    _a2_capture(nested / "deep.nam")
    bad = folder / "bad.nam"
    bad.write_text("{broken", encoding="utf-8")

    assert cli.main(["nam-info", str(good)]) == 0
    single = json.loads(capsys.readouterr().out)
    assert single["mg50li_compatible"] is True

    assert cli.main(["nam-info", str(folder)]) == 1
    flat = json.loads(capsys.readouterr().out)
    assert flat["ok"] is False and flat["compatible_count"] == 1

    assert cli.main(["nam-info", str(folder), "--recursive"]) == 1
    deep = json.loads(capsys.readouterr().out)
    assert deep["total"] == 3 and deep["compatible_count"] == 2

    assert cli.main(["nam-info", str(tmp_path / "missing.nam")]) == 1
    missing = json.loads(capsys.readouterr().out)
    assert missing["ok"] is False and missing["error_count"] == 1


def test_nam_info_on_local_tone3000_captures():
    folder = Path(__file__).resolve().parents[2] / "nam" / "tone3000"
    if not folder.is_dir():
        pytest.skip("local Tone3000 captures are not present")
    files = list(folder.glob("*.nam"))
    if not files:
        pytest.skip("no .nam files in local nam/tone3000 folder")
    out = nam_info.nam_info_batch([folder])
    assert out["ok"] is True
    assert out["error_count"] == 0
    assert out["compatible_count"] == out["total"]
