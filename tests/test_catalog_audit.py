import json

import pytest

from nux_mg50_mcp.device_catalog import BLOCK_TYPE, CATALOG
from nux_mg50_mcp.midi import catalog_audit
from nux_mg50_mcp.midi.backup import AMP_ORDER, IMAGE_AMP_ORDER
from nux_mg50_mcp.midi.preset_builder import EMPTY_NAME, model_info


def _params(values):
    raw = list(values) + [0] * (15 - len(values))
    assert len(raw) == 15
    return raw


def _b(block, model_index, values, on=1):
    return (on, BLOCK_TYPE[block], model_index, _params(values))


def _scene(name, chain):
    data = bytearray(343)
    for position, (on, type_id, model_index, params) in enumerate(chain):
        at = position * 18
        data[at : at + 18] = bytes([on, type_id, model_index, *params])
    data[318 : 318 + len(name)] = name.encode("ascii")
    return bytes(data)


def _slot(name, chain=None, scenes=None):
    if scenes is None:
        chain = chain or []
        scenes = {1: chain, 2: chain, 3: chain}
    return {
        "name": name,
        "scene_bytes": {str(n): _scene(name, c).hex() for n, c in scenes.items()},
    }


def _write_full(folder, slots, stamp="20261214-100000"):
    path = folder / f"full_01A-99C_{stamp}_01.json"
    path.write_text(
        json.dumps({"kind": "full", "complete": True, "slots": slots}), encoding="utf-8"
    )
    return path


def _inv(result, block, model):
    return next(
        item for item in result["inventory"] if item["block"] == block and item["model"] == model
    )


def _img_index(name):
    return len(AMP_ORDER) + IMAGE_AMP_ORDER.index(name)


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    return backups


def test_audit_all_ok_counts_unnamed_and_inventory(env):
    backups = env
    chain = [
        _b("NG", 0, [18, 47]),
        _b("EFX", model_info("EFX", "Blues Drv")[0], [30, 50, 70]),
        _b(
            "AMP",
            model_info("AMP", "Twin Rvb")[0],
            [40, 50, 50, 50, 50, 50, 80, 70, 3, 50, 45, 50, 0, 0, 0],
        ),
        _b("MOD", model_info("MOD", "U-Vibe")[0], [50, 60, 70, 0, 6]),
        _b("DLY", model_info("DLY", "Reverse")[0], [50, 25, 30, 6]),
        _b("IR", 0, [0, 6, 2, 50, 0, 100, 50, 1, 8, 1, 50, 0, 100, 50, 0]),
    ]
    path = _write_full(backups, {"91C": _slot("SANO", chain)})
    result = catalog_audit.audit_catalog()

    assert result["range"] == "01A-99C"
    assert result["sources"] == [path.name]
    assert result["slots_scanned"] == 1
    assert result["slots_with_preset"] == 1
    assert result["blocks_checked"] == len(chain) * 3
    assert result["unnamed_parameters"] == 195
    assert result["unnamed_nonzero"] == 42
    assert result["findings"] == []
    assert result["total_findings"] == 0
    assert result["returned"] == 0 and result["truncated"] is False
    assert result["by_severity"] == {"alta": 0, "media": 0, "baja": 0}
    assert result["unreadable"] == []
    json.dumps(result)

    blues = _inv(result, "EFX", "Blues Drv")
    assert blues["recent"] is True
    assert (blues["found"], blues["matched"], blues["mismatched"]) == (3, 3, 0)
    assert blues["status"] == "ok" and blues["fits"] is True
    assert (blues["catalog_knobs"], blues["expected_params"], blues["observed_params"]) == (
        3,
        3,
        3,
    )
    assert blues["unnamed_parameters"] == 36 and blues["unnamed_nonzero"] == 0
    vibe = _inv(result, "MOD", "U-Vibe")
    assert (vibe["found"], vibe["status"], vibe["fits"]) == (3, "ok", True)
    missing = _inv(result, "AMP", "IMG TK Fal Rhythm")
    assert missing["found"] == 0 and missing["matched"] == 0
    assert missing["status"] == "not_found" and missing["fits"] is None
    assert missing["observed_params"] is None
    assert missing["detail"] == "no aparece en los respaldos revisados."

    markdown = catalog_audit.report_markdown(result)
    assert "# Auditoría del catálogo 01A-99C" in markdown
    assert f"Archivos leídos: {path.name}." in markdown
    assert "Modelos recién corregidos" in markdown
    assert "EFX Blues Drv: 3 bloques, 3 calzan, 0 no calzan (ok)." in markdown
    assert "Sin anomalías." in markdown


def test_unknown_model_is_reported_with_full_location(env):
    path = _write_full(env, {"92A": _slot("RARO", [_b("CMP", 50, [0] * 15)])})
    result = catalog_audit.audit_catalog()
    assert result["total_findings"] == 3
    finding = result["findings"][0]
    assert finding == {
        "code": "unknown_model",
        "severity": "alta",
        "file": path.name,
        "slot": "92A",
        "name": "RARO",
        "scene": 1,
        "block": "CMP",
        "model": "#50",
        "expected": "modelo de CMP del catálogo",
        "observed": "#50",
        "detail": "el modelo con índice 50 (#50) no está en el catálogo de CMP",
    }
    assert result["by_severity"] == {"alta": 3, "media": 0, "baja": 0}
    item = _inv(result, "CMP", "#50")
    assert item["recent"] is False
    assert (item["found"], item["matched"], item["mismatched"]) == (3, 0, 3)
    assert item["status"] == "unknown_model" and item["fits"] is False
    assert item["catalog_knobs"] is None and item["observed_params"] == 0
    assert item["unnamed_parameters"] == 45
    assert "no está en el catálogo de CMP" in item["detail"]
    markdown = catalog_audit.report_markdown(result)
    assert "Prioridad alta" in markdown
    assert "92A RARO" in markdown and "CMP #50" in markdown
    assert "Modelos problemáticos o con limitaciones" in markdown


def test_parameter_count_mismatch_when_catalog_and_reader_diverge(env, monkeypatch):
    models = CATALOG["EFX"]["models"]
    patched = {
        **models["Blues Drv"],
        "extra": {"type": "number", "min": 0, "max": 100},
    }
    monkeypatch.setitem(models, "Blues Drv", patched)
    path = _write_full(
        env,
        {"91C": _slot("DESFASE", [_b("EFX", model_info("EFX", "Blues Drv")[0], [10, 20, 30])])},
    )
    result = catalog_audit.audit_catalog()
    assert result["total_findings"] == 3
    finding = result["findings"][0]
    assert finding["code"] == "parameter_count_mismatch"
    assert finding["severity"] == "media"
    assert finding["file"] == path.name
    assert finding["slot"] == "91C" and finding["scene"] == 1
    assert finding["block"] == "EFX" and finding["model"] == "Blues Drv"
    assert finding["expected"] == 4 and finding["observed"] == 3
    assert "4" in finding["detail"] and "3" in finding["detail"]
    item = _inv(result, "EFX", "Blues Drv")
    assert item["recent"] is True
    assert (item["found"], item["matched"], item["mismatched"]) == (3, 0, 3)
    assert item["status"] == "mismatch" and item["fits"] is False
    assert (item["catalog_knobs"], item["expected_params"], item["observed_params"]) == (
        4,
        4,
        3,
    )
    assert "Prioridad media" in catalog_audit.report_markdown(result)


def test_unnamed_parameters_are_counted_but_not_findings(env):
    chain = [_b("EFX", model_info("EFX", "Dist One")[0], [10, 20, 30, 0, 0, 7])]
    _write_full(env, {"92A": _slot("BYTES", chain)})
    result = catalog_audit.audit_catalog()
    assert result["findings"] == []
    assert result["blocks_checked"] == 3
    # 15 raw bytes - 3 named controls = 12 unnamed bytes per block, one non-zero.
    assert result["unnamed_parameters"] == 36
    assert result["unnamed_nonzero"] == 3
    markdown = catalog_audit.report_markdown(result)
    assert "Parámetros sin nombre: 36 (3 con valor distinto de 0; solo informativo)." in markdown
    assert "Sin anomalías." in markdown
    assert not any(item["block"] == "EFX" for item in result["inventory"] if not item["recent"])


def test_empty_and_unreadable_slots_are_skipped(env):
    _write_full(
        env,
        {
            "93A": _slot(EMPTY_NAME, []),
            "93B": {"garbage": True},
            "93C": _slot("VALIDO", [_b("NG", 0, [15, 50])]),
        },
    )
    result = catalog_audit.audit_catalog()
    assert result["slots_scanned"] == 3
    assert result["slots_with_preset"] == 1
    assert result["blocks_checked"] == 3
    assert result["unreadable"] == ["93B"]
    assert result["findings"] == []
    markdown = catalog_audit.report_markdown(result)
    assert "Slots revisados: 3; con preset: 1. Bloques revisados: 3." in markdown
    assert "Sin poder leer: 93B." in markdown


def test_first_last_range_narrows_slots_and_validates_order(env):
    _write_full(
        env,
        {
            "91C": _slot("MALO1", [_b("CMP", 50, [0] * 15)]),
            "92A": _slot("BUENO", [_b("NG", 0, [15, 50])]),
            "92B": _slot("MALO2", [_b("CMP", 51, [0] * 15)]),
        },
    )
    whole = catalog_audit.audit_catalog()
    assert whole["total_findings"] == 6
    assert whole["slots_with_preset"] == 3

    only = catalog_audit.audit_catalog(first="92A", last="92A")
    assert only["range"] == "92A-92A"
    assert only["slots_scanned"] == 1 and only["slots_with_preset"] == 1
    assert only["blocks_checked"] == 3
    assert only["findings"] == []
    assert not [item for item in only["inventory"] if not item["recent"]]

    first = catalog_audit.audit_catalog(first="91c", last="91c")
    assert first["range"] == "91C-91C"
    assert first["total_findings"] == 3
    assert {f["slot"] for f in first["findings"]} == {"91C"}
    assert _inv(first, "CMP", "#50")["found"] == 3
    assert not any(item["model"] == "#51" for item in first["inventory"])

    with pytest.raises(ValueError, match="comes after"):
        catalog_audit.audit_catalog(first="92B", last="92A")


def test_backup_file_and_latest_merge_report_per_slot_origin(env):
    backups = env
    older = _write_full(
        backups,
        {
            "91C": _slot("VIEJO", [_b("CMP", 50, [0] * 15)]),
            "92A": _slot("BUENO", [_b("NG", 0, [15, 50])]),
        },
        stamp="20261213-100000",
    )
    newer = _write_full(
        backups,
        {"92A": _slot("NUEVO", [_b("NG", 0, [20, 60])])},
        stamp="20261214-100000",
    )
    merged = catalog_audit.audit_catalog()
    assert merged["sources"] == [newer.name, older.name]
    assert merged["slots_with_preset"] == 2 and merged["blocks_checked"] == 6
    assert merged["total_findings"] == 3
    assert {f["slot"] for f in merged["findings"]} == {"91C"}
    assert {f["file"] for f in merged["findings"]} == {older.name}

    explicit = catalog_audit.audit_catalog(backup_file=newer.name)
    assert explicit["sources"] == [newer.name]
    assert explicit["slots_with_preset"] == 1 and explicit["blocks_checked"] == 3
    assert explicit["findings"] == [] and explicit["slots_scanned"] == 1
    with pytest.raises(ValueError, match="backup file"):
        catalog_audit.audit_catalog(backup_file="../fuera.json")


def test_missing_backup_raises_runtime_error(tmp_path, monkeypatch):
    empty = tmp_path / "sin_respaldos"
    empty.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(empty))
    with pytest.raises(RuntimeError, match="no full backup"):
        catalog_audit.audit_catalog()


def test_limit_truncates_sorted_findings_and_validates(env):
    _write_full(
        env,
        {
            "91C": _slot("A", [_b("CMP", 50, [0] * 15)]),
            "92A": _slot("B", [_b("CMP", 50, [0] * 15)]),
        },
    )
    limited = catalog_audit.audit_catalog(limit=2)
    assert limited["total_findings"] == 6
    assert limited["returned"] == 2 and limited["truncated"] is True
    assert len(limited["findings"]) == 2
    assert [f["slot"] for f in limited["findings"]] == ["91C", "91C"]
    assert [f["scene"] for f in limited["findings"]] == [1, 2]
    assert limited["by_severity"]["alta"] == 6
    assert _inv(limited, "CMP", "#50")["found"] == 6
    assert "Se muestran los primeros 2 de 6 hallazgos" in catalog_audit.report_markdown(limited)

    full = catalog_audit.audit_catalog(limit=100)
    assert full["returned"] == 6 and full["truncated"] is False
    for bad in (0, -1, True, "2"):
        with pytest.raises(ValueError, match="limit"):
            catalog_audit.audit_catalog(limit=bad)


def test_deepimage_routing_and_probable_blocks_have_no_false_positives(env):
    chain = [
        _b("AMP", _img_index("Fireman HBE"), [50] * 15),
        _b("AMP", _img_index("PV 5150"), [50] * 15),
        _b("AMP", _img_index("TK Fal Rhythm"), [50] * 15),
        _b("AMP", AMP_ORDER.index("Fireman HBE"), [50] * 15),
        _b("DIV", 0, [2, 100, 100]),
        _b("MIX", 0, [100, 50, 100, 50]),
        _b("WAH", 3, [50, 3]),  # Horse Wah
        _b("PL", 0, [20, 80]),
    ]
    _write_full(env, {"91C": _slot("EXCEPCIONES", chain)})
    result = catalog_audit.audit_catalog()
    assert result["findings"] == []
    assert result["total_findings"] == 0
    assert result["blocks_checked"] == len(chain) * 3

    modeling = _inv(result, "AMP", "Fireman HBE")
    assert modeling["recent"] is True and modeling["fits"] is True
    assert modeling["found"] == 3

    img = _inv(result, "AMP", "IMG Fireman HBE")
    assert img["recent"] is True and img["status"] == "ok" and img["fits"] is True
    assert (img["catalog_knobs"], img["expected_params"], img["observed_params"]) == (
        5,
        7,
        7,
    )
    assert "byte 2" in img["detail"] and "byte 3" in img["detail"]

    tk = _inv(result, "AMP", "IMG TK Fal Rhythm")
    assert tk["recent"] is True and tk["found"] == 3 and tk["status"] == "ok"
    assert (tk["catalog_knobs"], tk["expected_params"], tk["observed_params"]) == (4, 6, 6)

    pv = _inv(result, "AMP", "IMG PV 5150")
    assert pv["recent"] is False and pv["found"] == 3 and pv["matched"] == 3
    assert pv["mismatched"] == 0 and pv["status"] == "read_only_partial"
    assert pv["fits"] is None and pv["catalog_knobs"] == 7
    assert (pv["expected_params"], pv["observed_params"]) == (2, 2)
    assert "solo lectura" in pv["detail"]

    # Routing and probable blocks (DIV/MIX/WAH/PL) fit and are not in the inventory.
    assert not [
        item
        for item in result["inventory"]
        if item["block"] in {"DIV", "MIX", "WAH", "PL"} and not item["recent"]
    ]
    markdown = catalog_audit.report_markdown(result)
    assert "Modelos problemáticos o con limitaciones" in markdown
    assert "IMG PV 5150" in markdown and "solo lectura" in markdown


def test_unknown_block_type_is_reported(env):
    chain = [(1, 31, 0, [0] * 15)]
    _write_full(env, {"91C": _slot("TIPO RARO", chain)})
    result = catalog_audit.audit_catalog()
    assert result["total_findings"] == 3
    finding = result["findings"][0]
    assert finding["code"] == "unknown_block" and finding["severity"] == "alta"
    assert finding["block"] == "type 31" and finding["model"] == "#0"
    assert finding["expected"] == "tipo de bloque del catálogo"
    assert finding["observed"] == "type 31"
    item = _inv(result, "type 31", "#0")
    assert item["status"] == "unknown_block" and item["fits"] is False
    assert item["found"] == 3 and item["mismatched"] == 3


def test_cli_audit_catalog_prints_markdown_or_json(env, capsys):
    from nux_mg50_mcp import cli

    chain = [_b("EFX", model_info("EFX", "Blues Drv")[0], [30, 50, 70])]
    _write_full(env, {"91C": _slot("SANO", chain)})
    assert cli.main(["audit-catalog"]) == 0
    text = capsys.readouterr().out
    assert "# Auditoría del catálogo 01A-99C" in text and "Sin anomalías." in text
    assert cli.main(["audit-catalog", "--first", "91C", "--last", "91C", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["range"] == "91C-91C" and data["findings"] == []
    assert data["blocks_checked"] == 3 and data["slots_with_preset"] == 1
    with pytest.raises(ValueError, match="limit"):
        cli.main(["audit-catalog", "--limit", "0"])


def test_mcp_audit_catalog_is_read_only_files_only(env, monkeypatch):
    import asyncio

    from nux_mg50_mcp.driver import MockDriver
    from nux_mg50_mcp.midi import mg50_protocol
    from nux_mg50_mcp.server import create_server

    def refuse(*args, **kwargs):
        raise AssertionError("audit-catalog must not open MIDI")

    monkeypatch.setattr(mg50_protocol, "_Pedal", refuse)
    _write_full(env, {"92A": _slot("RARO", [_b("CMP", 50, [0] * 15)])})
    server = create_server(MockDriver())
    tool = asyncio.run(server.list_tools())
    entry = next(t for t in tool if t.name == "nux_pedal_audit_catalog")
    assert entry.annotations.read_only_hint is True
    result = asyncio.run(server.call_tool("nux_pedal_audit_catalog", {"limit": 1}))
    assert not result.is_error
    payload = result.structured_content
    assert payload["total_findings"] == 3 and payload["returned"] == 1
    assert payload["truncated"] is True
    assert payload["findings"][0]["code"] == "unknown_model"
    assert "# Auditoría del catálogo 01A-99C" in payload["markdown"]


def test_sr_ch2_is_a_known_writable_model_and_not_a_finding(env):
    chain = [
        (0, 9, 0, _params([0, 50, 50])),
        (0, 41, 1, _params([1, 50, 50])),  # second S/R instance, model 1 = S/R Ch 2
    ]
    _write_full(env, {"91C": _slot("PAX METOFGOD", chain)})
    result = catalog_audit.audit_catalog()
    assert result["blocks_checked"] == 6
    assert result["total_findings"] == 0 and result["findings"] == []
    assert result["by_severity"] == {"alta": 0, "media": 0, "baja": 0}
    assert result["unnamed_parameters"] == 72 and result["unnamed_nonzero"] == 0
    assert not any(item["model"].startswith("#") for item in result["inventory"])
    assert "Sin anomalías." in catalog_audit.report_markdown(result)


def test_catalog_expectation_accepts_both_sr_channels():
    from nux_mg50_mcp.midi.preset_builder import MODELS

    assert MODELS["S/R"][1] == ("S/R Ch 2", ("mode", "send 2", "return 2"))
    assert catalog_audit._catalog_expectation("S/R", "S/R Ch 1", 0) == ("ok", 3, 3)
    assert catalog_audit._catalog_expectation("S/R", "S/R Ch 2", 1) == ("ok", 3, 3)


def test_other_sr_model_indices_are_still_unknown(env):
    chain = [(0, 41, 2, _params([1, 50, 50]))]
    _write_full(env, {"92A": _slot("RARO", chain)})
    result = catalog_audit.audit_catalog()
    assert result["total_findings"] == 3
    finding = result["findings"][0]
    assert finding["code"] == "unknown_model" and finding["severity"] == "alta"
    assert finding["block"] == "S/R" and finding["model"] == "#2"
