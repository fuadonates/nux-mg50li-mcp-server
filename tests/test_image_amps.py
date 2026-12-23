import json
from pathlib import Path

import pytest

from nux_mg50_mcp.device_catalog import CATALOG
from nux_mg50_mcp.midi.backup import (
    AMP_ORDER,
    IMAGE_AMP_ORDER,
    PresetBlock,
    amp_model_name,
    image_amp_controls,
)
from nux_mg50_mcp.midi.mg50_protocol import scenes_to_block
from nux_mg50_mcp.midi.pedal_tools import _controls, _writable_controls, list_models, readable_chain

HOST_BACKUPS = Path(__file__).resolve().parents[2] / "respaldo" / "mcp"


def test_every_image_amp_is_in_the_catalog_once():
    assert len(IMAGE_AMP_ORDER) == 44 == len(set(IMAGE_AMP_ORDER))
    assert set(IMAGE_AMP_ORDER) == set(CATALOG["AMP_IMAGE"]["models"])


def test_model_names_by_index():
    assert amp_model_name(0) == "Jazz Clean"
    assert amp_model_name(27) == "Stageman"
    assert amp_model_name(28) == "IMG Deluxe Rvb"  # not the modeling Deluxe Rvb (1)
    assert amp_model_name(60) == "IMG Mars Asto 50 HG"  # factory "LT Astoria"
    assert amp_model_name(63) == "IMG Ora Dual Dark CHB"  # factory "LT Doomor"
    assert amp_model_name(68) == "IMG AMG SVT Pro Bass"  # factory bass preset "Lo Octo"
    assert amp_model_name(len(AMP_ORDER) + len(IMAGE_AMP_ORDER)) is None
    assert amp_model_name(-1) is None


def test_controls_and_readable_chain_keep_raw_bytes():
    assert image_amp_controls("IMG Randl Satan HG") == (
        "gain", "volume", "byte 2", "byte 3", "bass", "middle", "treble",
    )  # fmt: skip
    assert image_amp_controls("IMG PV 5150") == ("gain", "volume")
    assert image_amp_controls("IMG XTC Red") == ("gain", "volume")
    name, controls = _controls("AMP", 64, [])
    assert name == "IMG Randl Satan HG" and controls[0] == "gain"
    raw = [85, 45, 50, 50, 77, 48, 31, 50, 50]
    item = readable_chain(
        [{"block": "AMP", "enabled": True, "model_index": 64, "params_raw": raw}]
    )[0]
    assert item["model"] == "IMG Randl Satan HG"
    assert item["params"]["gain"] == 85 and item["params"]["treble"] == 31
    assert item["params_raw"] == raw
    assert _controls("AMP", 90, []) == ("#90", ())


def test_image_amp_catalog_matches_the_manual_for_tk_fal_xtc_and_pv():
    assert CATALOG["AMP_IMAGE"]["models"]["TK Fal Rhythm"] == {
        name: {"type": "number", "min": 0, "max": 100}
        for name in ("gain", "volume", "bass", "treble")
    }
    assert list(CATALOG["AMP_IMAGE"]["models"]["XTC Blue"]) == [
        "gain",
        "volume",
        "bass",
        "middle",
        "treble",
    ]
    assert list(CATALOG["AMP_IMAGE"]["models"]["XTC Red"]) == [
        "gain",
        "volume",
        "bass",
        "middle",
        "treble",
    ]
    assert list(CATALOG["AMP_IMAGE"]["models"]["PV 5150"]) == [
        "gain",
        "volume",
        "bass",
        "middle",
        "treble",
        "pres.",
        "depth",
    ]
    # Read-only names stay reduced to the two verified bytes for these three models.
    assert image_amp_controls("IMG TK Fal Rhythm") == (
        "gain",
        "volume",
        "byte 2",
        "byte 3",
        "bass",
        "treble",
    )
    for partial in ("IMG PV 5150", "IMG XTC Blue", "IMG XTC Red"):
        assert image_amp_controls(partial) == ("gain", "volume")


def test_readable_chain_names_image_tk_fal_rhythm_pv_and_xtc():
    # IMAGE_AMP_ORDER: TK Fal Rhythm = 18, PV 5150 = 3, XTC Blue = 42, XTC Red = 43.
    cases = [
        (
            len(AMP_ORDER) + 18,
            "IMG TK Fal Rhythm",
            ["gain", "volume", "byte 2", "byte 3", "bass", "treble"],
        ),
        (len(AMP_ORDER) + 3, "IMG PV 5150", ["gain", "volume"]),
        (len(AMP_ORDER) + 42, "IMG XTC Blue", ["gain", "volume"]),
        (len(AMP_ORDER) + 43, "IMG XTC Red", ["gain", "volume"]),
    ]
    for index, expected_name, expected_params in cases:
        raw = [40, 55, 50, 50, 30, 45, 60, 50, 50]
        item = readable_chain(
            [{"block": "AMP", "enabled": True, "model_index": index, "params_raw": raw}]
        )[0]
        assert item["model"] == expected_name
        assert list(item["params"]) == expected_params
        assert item["params"]["gain"] == 40 and item["params"]["volume"] == 55
        assert item["params_raw"] == raw
        table = {e["model"]: e for e in list_models("AMP")["AMP"]}
        assert table[expected_name]["params"] == expected_params
        assert "read-only" in table[expected_name]["note"]


def test_image_amps_cannot_be_changed():
    with pytest.raises(ValueError, match="DeepImage amps can be read but not changed"):
        _writable_controls("AMP", 60, [])
    assert _writable_controls("AMP", 4, [])[0] == "Twin Rvb"


def test_list_models_includes_deepimage_read_only_entries():
    table = list_models("AMP")["AMP"]
    models = [entry["model"] for entry in table]
    assert models[: len(AMP_ORDER)] == list(AMP_ORDER)
    assert models[len(AMP_ORDER) :] == ["IMG " + name for name in IMAGE_AMP_ORDER]
    by_name = {entry["model"]: entry for entry in table}
    satan = by_name["IMG Randl Satan HG"]
    assert satan["params"] == list(image_amp_controls("IMG Randl Satan HG"))
    assert satan["params"] == ["gain", "volume", "byte 2", "byte 3", "bass", "middle", "treble"]
    assert "read-only" in satan["note"] and "DeepImage" in satan["note"]
    for partial in ("IMG PV 5150", "IMG XTC Blue", "IMG XTC Red"):
        assert by_name[partial]["params"] == ["gain", "volume"]
        assert "read-only" in by_name[partial]["note"]
    # The list is for reading: writing DeepImage amps stays refused.
    with pytest.raises(ValueError, match="DeepImage amps can be read but not changed"):
        _writable_controls("AMP", 31, [])


def test_local_backups_name_every_amp_and_have_no_user_amp_models():
    files = sorted(HOST_BACKUPS.glob("full_*.json"))
    if not files:
        pytest.skip("no local backups in respaldo/mcp")
    seen: set[int] = set()
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for entry in (payload.get("slots") or {}).values():
            hexed = entry.get("scene_bytes") or {}
            try:
                scenes = {int(n): bytes.fromhex(h) for n, h in hexed.items()}
            except (TypeError, ValueError):
                continue
            if sorted(scenes) != [1, 2, 3]:
                continue
            block = PresetBlock(0, 0, scenes_to_block(scenes))
            for scene in block.scenes():
                for item in scene["chain"]:
                    if item["block"] == "AMP":
                        seen.add(item["model_index"])
    assert seen and max(seen) == 68
    assert all(amp_model_name(index) is not None for index in seen)
    image_names = {amp_model_name(index) for index in seen if index >= len(AMP_ORDER)}
    assert {"IMG Mars Asto 50 HG", "IMG Ora Dual Dark CHB", "IMG AMG SVT Pro Bass"} <= image_names
