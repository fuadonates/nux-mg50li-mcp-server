"""Offline audit of the device catalog against the real stored preset backups.

Reads files only (the full backups in ``NUX_BACKUP_DIR``, or an explicit
``backup_file``): it never opens a MIDI port, writes a file or touches the pedal.
It reuses the same readers as health/find: pedal_tools._latest_full_backup,
pedal_tools._load_backup_file, pedal_tools._readable_preset, pedal_tools._controls,
mg50_protocol._describe_scenes and backup.PresetBlock (through _describe_scenes).

Audit criteria
--------------
Every used preset slot in ``first``..``last`` is inspected in its 3 scenes; each chain
entry is a "block reviewed".

* Model existence: the canonical block is resolved with device_catalog.BLOCK_TYPES /
  BLOCK_ALIASES and the model and readable control names come from
  pedal_tools._controls (the same mapping readable_chain uses):
  - AMP: modeling amps use AMP_ORDER + CATALOG["AMP"]["models"]; DeepImage amps are
    "IMG <name>" from IMAGE_AMP_ORDER + image_amp_controls().
  - IR: the model byte is 0 and the cab is the first raw parameter byte; ir_cab_name()
    names named factory cabs and user cabs U61..U120; an unnamed/invalid cab ("#N") is
    reported as unknown model.
  - Other blocks: preset_builder.MODELS (model order and readable controls); WAH and
    P.L take their tables from the catalog but their block type ids are a probable
    (unverified) mapping. That warning is documented in the catalog and is NOT an
    audit finding: if the model exists and the counts match, WAH/P.L are accepted.
  - DIV and MIX are verified routing blocks defined by CATALOG["routing"]; they are not
    under CATALOG[*]["models"], so their model/knob table comes from
    preset_builder.MODELS (Split: 3 controls, Mix: 4). They are valid, not unknown.
  S/R Ch 2 (model index 1 of S/R, observed in factory presets 18B/60B as the second
  S/R instance, type 0x29 = INSTANCE_2 | S/R) is a normal writable model of the S/R
  table (CATALOG["S/R"]["models"] and preset_builder.MODELS), accepted like S/R Ch 1
  with its 3 controls. A model not present in its block table is finding
  ``unknown_model`` (severity alta). A chain type id outside the catalog block table is
  ``unknown_block`` (alta).

* Stored parameters vs catalog knobs: the chain stores a fixed 15-byte parameter area
  per block; readable controls only name the first len(controls) bytes. "Stored named
  parameters" = min(len(controls), len(raw)) (normally len(controls)). "Catalog knobs"
  = number of control keys the catalog declares for that model (IR uses the 7 readable
  layout controls IR_CONTROLS because CATALOG["IR"] has no per-model knob dict; DIV/MIX
  use their verified routing definitions). For normal models the expected stored named
  count is the catalog knob count; EFX/MOD/DLY/... are therefore cross-checked between
  CATALOG and preset_builder.MODELS. A difference is finding
  ``parameter_count_mismatch`` (severity media).

* DeepImage (read-only): image_amp_controls() exposes "gain", "volume", then two
  placeholder labels "byte 2" and "byte 3", then the tone controls from catalog index
  2. For ordinary DeepImage models the expected named count is therefore
  catalog_knobs + 2; the extra two labelled placeholder bytes are intentional and are
  NOT a mismatch. PV 5150 and XTC Blue / XTC Red intentionally expose only gain and
  volume because their byte layout is not verified; they are recorded in the inventory
  as ``read_only_partial`` (known limitation, no per-block finding) to avoid false
  positives. DeepImage amps are never considered writable by this module.

* Extra bytes / unnamed parameters: beyond the named controls, the fixed 15-byte slot
  keeps additional bytes. They are legitimate or residual data, not a count mismatch:
  AMP stores the power section (POWER AMP / BIAS / CUT / LEVEL and other unnamed bytes)
  after the preamp knobs; MOD and DLY carry a hidden byte after their controls (6 in
  captured presets); DeepImage stores unnamed bytes 2/3 and opaque trailing data; IR,
  EQ, RVB, CMP and occasional EFX presets also carry residual/unlabelled bytes in real
  factory backups. Those bytes are expected storage capacity or, at most, informative:
  this audit counts every byte after the named controls as ``unnamed_parameters``
  and the non-zero ones as ``unnamed_nonzero`` (global summary and per inventory
  entry) but does NOT emit a per-block finding for them and does NOT treat an excess
  of raw bytes as a mismatch. Only unknown models/blocks and named-parameter count
  mismatches are findings.
"""

from __future__ import annotations

from typing import Any

SEVERITY_ORDER = {"alta": 0, "media": 1, "baja": 2}

# Models corrected in the catalog that this audit inventories explicitly. "Fireman HBE"
# exists both as a modeling amp (AMP) and as a DeepImage amp (IMG ...), so both entries
# are included; TK Fal Rhythm only exists as a DeepImage amp.
RECENT_MODELS: tuple[tuple[str, str], ...] = (
    ("AMP", "Die VH4"),
    ("AMP", "Vib King"),
    ("AMP", "Fireman HBE"),
    ("AMP", "IMG Fireman HBE"),
    ("AMP", "IMG TK Fal Rhythm"),
    ("EFX", "Blues Drv"),
    ("EFX", "Crunch"),
    ("EFX", "Touch Wah"),
    ("MOD", "U-Vibe"),
    ("MOD", "Harmonist"),
    ("MOD", "S.C.F"),
)
_RECENT_ORDER = {key: index for index, key in enumerate(RECENT_MODELS)}


def _new_stats() -> dict[str, Any]:
    return {
        "found": 0,
        "matched": 0,
        "mismatched": 0,
        "catalog_knobs": set(),
        "expected_params": set(),
        "observed_params": set(),
        "unnamed_parameters": 0,
        "unnamed_nonzero": 0,
        "unknown": False,
        "unknown_block": False,
        "read_only_partial": False,
    }


def _single(values: set[Any]) -> Any:
    return next(iter(values)) if len(values) == 1 else None


def _catalog_expectation(
    block: str, model: str, model_index: int
) -> tuple[str, int | None, int | None]:
    """Return (kind, catalog_knobs, expected_named_params) for a mapped model.

    kind is "ok", "unknown" or "read_only_partial". See the module docstring for the
    exact per-block rules (AMP/DeepImage, IR, DIV/MIX, WAH/P.L and the other blocks).
    """
    from ..device_catalog import CATALOG
    from .backup import IMAGE_PREFIX
    from .preset_builder import IR_CONTROLS, MODELS

    if model.startswith("#"):
        return "unknown", None, None
    if block == "AMP":
        if model.startswith(IMAGE_PREFIX):
            base = model[len(IMAGE_PREFIX) :]
            models = CATALOG["AMP_IMAGE"]["models"]
            if base not in models:
                return "unknown", None, None
            knobs = len(models[base])
            if base in {"PV 5150", "XTC Blue", "XTC Red"}:
                return "read_only_partial", knobs, 2
            return "ok", knobs, knobs + 2
        models = CATALOG["AMP"]["models"]
        if model not in models:
            return "unknown", None, None
        knobs = len(models[model])
        return "ok", knobs, knobs
    if block == "IR":
        # The model name is the cab name; "#N" was rejected above. Named factory cabs
        # and user cabs U61..U120 are valid and share the 7-control IR layout.
        return "ok", len(IR_CONTROLS), len(IR_CONTROLS)
    if block in {"DIV", "MIX"}:
        table = dict(MODELS.get(block, []))
        if model not in table:
            return "unknown", None, None
        knobs = len(table[model])
        return "ok", knobs, knobs
    if block in {"WAH", "PL"}:
        models = CATALOG.get(block, {}).get("models", {})
    else:
        models = CATALOG.get(block, {}).get("models", {})
    if model not in models:
        return "unknown", None, None
    knobs = len(models[model])
    return "ok", knobs, knobs


def _finding(
    *,
    code: str,
    severity: str,
    file: str | None,
    slot: str,
    name: str,
    scene: int,
    block: str,
    model: str,
    expected: Any,
    observed: Any,
    detail: str,
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "file": file,
        "slot": slot,
        "name": name,
        "scene": scene,
        "block": block,
        "model": model,
        "expected": expected,
        "observed": observed,
        "detail": detail,
    }


def _inventory_detail(entry: dict[str, Any]) -> str:
    block, model = entry["block"], entry["model"]
    status = entry["status"]
    knobs, expected, observed = (
        entry["catalog_knobs"],
        entry["expected_params"],
        entry["observed_params"],
    )
    if status == "not_found":
        return "no aparece en los respaldos revisados."
    if status == "unknown_block":
        return f"el tipo de bloque {block} no está en la tabla de bloques del catálogo."
    if status == "unknown_model":
        return f"el modelo {model} no está en el catálogo de {block}."
    if status == "mismatch":
        return (
            f"el catálogo declara {knobs} perillas y se esperaban {expected} parámetros "
            f"con nombre, pero los bloques guardan {observed}."
        )
    if status == "read_only_partial":
        return (
            f"DeepImage de solo lectura: se leen {observed} perillas (gain, volume) de "
            f"{knobs} declaradas; el mapeo parcial es conocido y no se marca como desajuste."
        )
    if model.startswith("IMG "):
        return (
            f"{entry['matched']} bloques calzan: {knobs} perillas del catálogo más 2 "
            "bytes de solo lectura etiquetados como 'byte 2' y 'byte 3'."
        )
    if block in {"DIV", "MIX"}:
        return (
            f"{entry['matched']} bloques calzan con la definición de ruteo verificada "
            f"({expected} parámetros)."
        )
    if block == "IR":
        return (
            f"{entry['matched']} bloques calzan con los {expected} controles de layout "
            "del IR (cab, mic, posición, nivel, cortes y pan)."
        )
    if block in {"WAH", "PL"}:
        return (
            f"{entry['matched']} bloques calzan con el catálogo ({expected} perillas); "
            "el id de bloque es un mapeo probable documentado."
        )
    return f"{entry['matched']} bloques calzan con las {expected} perillas del catálogo."


def _slot_origins(
    sources: list[str], slots: dict[str, Any], backup_file: str | None
) -> dict[str, str | None]:
    """Map each slot label to the backup file it was read from (newest files first)."""
    if backup_file or len(sources) == 1:
        name = sources[0] if sources else backup_file
        return {label: name for label in slots}
    from .pedal_tools import _load_backup_file

    origin: dict[str, str | None] = {}
    for name in sources:
        try:
            loaded = _load_backup_file(name)
        except (OSError, ValueError):
            continue
        for label in loaded:
            if label in slots:
                origin.setdefault(label, name)
    fallback = sources[0] if sources else None
    for label in slots:
        origin.setdefault(label, fallback)
    return origin


def audit_catalog(
    first: str = "01A",
    last: str = "99C",
    backup_file: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Audit the catalog models and knob counts of the presets stored in backups.

    Reads files only, never MIDI. ``backup_file`` is a name in NUX_BACKUP_DIR (a full
    or single-slot backup); when omitted, the newest copy of each slot across the full
    backups is used (see the module docstring for the exact criteria). Findings are
    sorted by severity, slot, scene, block and model, and capped to ``limit``; the
    inventory is never truncated. Returns JSON-serializable data.
    """
    from ..device_catalog import BLOCK_ALIASES
    from .backup import slot_index, slot_label
    from .mg50_protocol import _describe_scenes
    from .pedal_tools import (
        _controls,
        _latest_full_backup,
        _load_backup_file,
        _readable_preset,
    )
    from .preset_builder import EMPTY_NAME

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    start, end = slot_index(first), slot_index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    if backup_file:
        sources, slots = [backup_file], _load_backup_file(backup_file)
    else:
        sources, slots = _latest_full_backup()
    origins = _slot_origins(sources, slots, backup_file)

    stats: dict[tuple[str, str], dict[str, Any]] = {}
    for key in RECENT_MODELS:
        kind, knobs, expected = _catalog_expectation(key[0], key[1], -1)
        entry = _new_stats()
        if knobs is not None:
            entry["catalog_knobs"].add(knobs)
        if expected is not None:
            entry["expected_params"].add(expected)
        stats[key] = entry

    findings: list[dict[str, Any]] = []
    unreadable: list[str] = []
    slots_scanned = slots_with_preset = blocks_checked = 0
    unnamed_parameters = unnamed_nonzero = 0

    for index in range(start, end + 1):
        label = slot_label(index)
        if label not in slots:
            continue
        slots_scanned += 1
        entry = slots.get(label)
        if not isinstance(entry, dict) or entry.get("name") == EMPTY_NAME:
            continue
        try:
            scenes = {int(k): bytes.fromhex(v) for k, v in entry["scene_bytes"].items()}
            preset = _readable_preset(index, scenes)
            described = _describe_scenes(index, scenes)
        except (KeyError, ValueError, TypeError, AttributeError):
            unreadable.append(label)
            continue
        name = preset["name"]
        if not name or name == EMPTY_NAME:
            continue
        slots_with_preset += 1
        file = origins.get(label)
        for scene, chain in sorted(described["chain"].items()):
            for item in chain:
                blocks_checked += 1
                raw = list(item["params_raw"])
                model_index = item["model_index"]
                type_id = item["type_id"]
                display = item.get("block")
                if display is None:
                    block = f"type {type_id}"
                    model = f"#{model_index}"
                    kind, knobs, expected = "unknown_block", None, None
                    controls: tuple[str, ...] = ()
                else:
                    block = BLOCK_ALIASES.get(display, display)
                    model, controls = _controls(block, model_index, raw)
                    kind, knobs, expected = _catalog_expectation(block, model, model_index)
                key = (block, model)
                st = stats.setdefault(key, _new_stats())
                observed_named = min(len(controls), len(raw))
                unnamed_total = max(0, len(raw) - observed_named)
                unnamed_nz = sum(1 for value in raw[observed_named:] if value)
                unnamed_parameters += unnamed_total
                unnamed_nonzero += unnamed_nz
                st["found"] += 1
                st["unnamed_parameters"] += unnamed_total
                st["unnamed_nonzero"] += unnamed_nz
                st["observed_params"].add(observed_named)
                if kind == "unknown_block":
                    st["unknown_block"] = True
                    st["mismatched"] += 1
                    findings.append(
                        _finding(
                            code="unknown_block",
                            severity="alta",
                            file=file,
                            slot=label,
                            name=name,
                            scene=int(scene),
                            block=block,
                            model=model,
                            expected="tipo de bloque del catálogo",
                            observed=f"type {type_id}",
                            detail=(
                                f"el id de tipo {type_id} no está en la tabla de bloques "
                                "del catálogo"
                            ),
                        )
                    )
                    continue
                if kind == "unknown":
                    st["unknown"] = True
                    st["mismatched"] += 1
                    findings.append(
                        _finding(
                            code="unknown_model",
                            severity="alta",
                            file=file,
                            slot=label,
                            name=name,
                            scene=int(scene),
                            block=block,
                            model=model,
                            expected=f"modelo de {block} del catálogo",
                            observed=model,
                            detail=(
                                f"el modelo con índice {model_index} ({model}) no está en "
                                f"el catálogo de {block}"
                            ),
                        )
                    )
                    continue
                if knobs is not None:
                    st["catalog_knobs"].add(knobs)
                if expected is not None:
                    st["expected_params"].add(expected)
                if observed_named != expected:
                    st["mismatched"] += 1
                    findings.append(
                        _finding(
                            code="parameter_count_mismatch",
                            severity="media",
                            file=file,
                            slot=label,
                            name=name,
                            scene=int(scene),
                            block=block,
                            model=model,
                            expected=expected,
                            observed=observed_named,
                            detail=(
                                f"{block} {model}: el catálogo declara {knobs} perillas "
                                f"y se esperaban {expected} parámetros con nombre; el "
                                f"bloque guarda {observed_named}"
                            ),
                        )
                    )
                else:
                    st["matched"] += 1
                    if kind == "read_only_partial":
                        st["read_only_partial"] = True

    inventory: list[dict[str, Any]] = []
    for key, st in stats.items():
        block, model = key
        recent = key in _RECENT_ORDER
        if st["found"] == 0 and not recent:
            continue
        if st["unknown_block"]:
            status = "unknown_block"
        elif st["unknown"]:
            status = "unknown_model"
        elif st["mismatched"] > 0:
            status = "mismatch"
        elif st["found"] == 0:
            status = "not_found"
        elif st["read_only_partial"]:
            status = "read_only_partial"
        else:
            status = "ok"
        if not recent and status not in {
            "unknown_model",
            "unknown_block",
            "mismatch",
            "read_only_partial",
        }:
            continue
        fits = {
            "ok": True,
            "not_found": None,
            "read_only_partial": None,
            "mismatch": False,
            "unknown_model": False,
            "unknown_block": False,
        }[status]
        record: dict[str, Any] = {
            "block": block,
            "model": model,
            "recent": recent,
            "found": st["found"],
            "matched": st["matched"],
            "mismatched": st["mismatched"],
            "catalog_knobs": _single(st["catalog_knobs"]),
            "expected_params": _single(st["expected_params"]),
            "observed_params": _single(st["observed_params"]),
            "unnamed_parameters": st["unnamed_parameters"],
            "unnamed_nonzero": st["unnamed_nonzero"],
            "status": status,
            "fits": fits,
        }
        record["detail"] = _inventory_detail(record)
        inventory.append(record)
    inventory.sort(
        key=lambda item: (
            0 if item["recent"] else 1,
            _RECENT_ORDER.get((item["block"], item["model"]), 999),
            item["block"],
            item["model"],
        )
    )

    findings.sort(
        key=lambda f: (
            SEVERITY_ORDER[f["severity"]],
            slot_index(f["slot"]),
            f.get("scene", 0),
            f["block"],
            f["model"],
        )
    )
    by_severity = {s: sum(f["severity"] == s for f in findings) for s in SEVERITY_ORDER}
    shown = findings[:limit]
    return {
        "range": f"{slot_label(start)}-{slot_label(end)}",
        "sources": sources,
        "slots_scanned": slots_scanned,
        "slots_with_preset": slots_with_preset,
        "blocks_checked": blocks_checked,
        "unnamed_parameters": unnamed_parameters,
        "unnamed_nonzero": unnamed_nonzero,
        "by_severity": by_severity,
        "unreadable": unreadable,
        "total_findings": len(findings),
        "returned": len(shown),
        "truncated": len(findings) > len(shown),
        "inventory": inventory,
        "findings": shown,
    }


def report_markdown(result: dict[str, Any]) -> str:
    """The catalog audit as a readable Spanish Markdown report."""
    sources = ", ".join(result.get("sources", [])) or "ninguno"
    lines = [
        f"# Auditoría del catálogo {result['range']}",
        "",
        f"Archivos leídos: {sources}.",
        (
            f"Slots revisados: {result['slots_scanned']}; con preset: "
            f"{result['slots_with_preset']}. Bloques revisados: {result['blocks_checked']}."
        ),
        (
            f"Parámetros sin nombre: {result['unnamed_parameters']} "
            f"({result['unnamed_nonzero']} con valor distinto de 0; solo informativo)."
        ),
        "Hallazgos: "
        + ", ".join(f"{severity}: {count}" for severity, count in result["by_severity"].items())
        + f" (total {result['total_findings']}).",
    ]
    if result.get("unreadable"):
        lines.append(f"Sin poder leer: {', '.join(result['unreadable'])}.")
    recent = [item for item in result.get("inventory", []) if item.get("recent")]
    if recent:
        lines += ["", "## Modelos recién corregidos", ""]
        for item in recent:
            lines.append(
                f"- {item['block']} {item['model']}: {item['found']} bloques, "
                f"{item['matched']} calzan, {item['mismatched']} no calzan "
                f"({item['status']}). {item['detail']}"
            )
    others = [item for item in result.get("inventory", []) if not item.get("recent")]
    if others:
        lines += ["", "## Modelos problemáticos o con limitaciones", ""]
        for item in others:
            lines.append(
                f"- {item['block']} {item['model']}: {item['found']} bloques, "
                f"{item['matched']} calzan, {item['mismatched']} con problema "
                f"({item['status']}). {item['detail']}"
            )
    if result.get("findings"):
        current = None
        for finding in result["findings"]:
            if finding["severity"] != current:
                current = finding["severity"]
                lines += ["", f"## Prioridad {current}", ""]
            lines.append(
                f"- {finding['file']} {finding['slot']} {finding['name']} "
                f"(escena {finding['scene']}, {finding['block']} {finding['model']}): "
                f"{finding['detail']}. Esperado: {finding['expected']}; "
                f"observado: {finding['observed']}."
            )
        if result.get("truncated"):
            lines += [
                "",
                (
                    f"Se muestran los primeros {result['returned']} de "
                    f"{result['total_findings']} hallazgos; aumentá limit para verlos todos."
                ),
            ]
    else:
        lines += ["", "Sin anomalías."]
    return "\n".join(lines) + "\n"
