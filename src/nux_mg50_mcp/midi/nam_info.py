"""Offline inspector for Neural Amp Modeler (``.nam``) captures.

MG-50Li firmware V1.1.1 loads NAM A2-Lite natively inside its User Amp slots
(via NUX IMAGE; MIDI only reads the 30 slot names). Tone3000 A2 captures ship
as a ``SlimmableContainer`` JSON file holding both the Lite submodel
(``max_value <= 0.5``) and the Full submodel (``max_value == 1``).

Reading files here only inspects JSON on disk: it never imports or opens MIDI
ports and never touches the pedal.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SAMPLE_RATE = 48000
A2_LITE_MAX_VALUE = 0.5
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_RIG_GEARS = {"amp_cab", "amp-cab", "full_rig", "full-rig", "rig"}
_IR_ON_GEARS = {"amp", "preamp", "head", "di", "pedal", "overdrive", "fuzz", "distortion"}


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _str_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _ir_recommendation(gear_type: str | None, t3k_gear: str | None, filename: str) -> str:
    for raw in (gear_type, t3k_gear):
        if not raw:
            continue
        norm = raw.strip().lower()
        if norm in _RIG_GEARS:
            return "off"
        if norm in _IR_ON_GEARS:
            return "on"
    tokens = set(_TOKEN_RE.findall(Path(filename).stem.lower()))
    if "rig" in tokens:
        return "off"
    if "di" in tokens or "pedal" in tokens:
        return "on"
    return "check"


def _submodel_summary(raw_submodels: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    if not isinstance(raw_submodels, list):
        return [], None
    summaries: list[dict[str, Any]] = []
    lite: dict[str, Any] | None = None
    for entry in raw_submodels:
        if not isinstance(entry, dict):
            continue
        model = entry.get("model")
        if not isinstance(model, dict):
            continue
        weights = model.get("weights")
        weight_count = len(weights) if isinstance(weights, list) else 0
        max_value = _numeric(entry.get("max_value"))
        meta = model.get("metadata") if isinstance(model.get("metadata"), dict) else {}
        loud = _numeric(meta.get("loudness"))
        item = {
            "max_value": max_value,
            "architecture": _str_or_none(model.get("architecture")),
            "weight_count": weight_count,
            "sample_rate": int(sr)
            if (sr := _numeric(model.get("sample_rate"))) is not None
            else None,
            "loudness_db": round(loud, 2) if loud is not None else None,
        }
        summaries.append(item)
        if (
            lite is None
            and max_value is not None
            and max_value <= A2_LITE_MAX_VALUE
            and weight_count > 0
            and item["architecture"] is not None
        ):
            lite = item
    return summaries, lite


def nam_info(path: str | Path) -> dict[str, Any]:
    """Offline summary of one ``.nam`` capture for MG-50Li A2-Lite compatibility."""
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise ValueError(f"NAM file not found: {file_path}")
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"NAM file is not valid UTF-8 JSON: {exc}") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"NAM file is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise TypeError("NAM JSON root must be an object")

    architecture = _str_or_none(data.get("architecture"))
    if architecture is None:
        raise ValueError("NAM file is missing a non-empty architecture field")

    config = data.get("config") if isinstance(data.get("config"), dict) else {}
    top_weights = data.get("weights")
    top_weight_count = len(top_weights) if isinstance(top_weights, list) else 0

    submodels: list[dict[str, Any]] = []
    lite_sub: dict[str, Any] | None = None
    if architecture == "SlimmableContainer":
        submodels, lite_sub = _submodel_summary(config.get("submodels"))
        total_weights = sum(item["weight_count"] for item in submodels)
        if total_weights == 0 and top_weight_count == 0:
            raise ValueError("the NAM file has no weights")
    else:
        if top_weight_count == 0:
            raise ValueError("the NAM file has no weights")

    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    training = meta.get("training") if isinstance(meta.get("training"), dict) else {}
    raw_sr = _numeric(data.get("sample_rate"))
    if raw_sr is None and lite_sub is not None and lite_sub["sample_rate"] is not None:
        sample_rate: int | None = lite_sub["sample_rate"]
    elif raw_sr is not None:
        sample_rate = int(raw_sr)
    else:
        sample_rate = None

    loud = _numeric(meta.get("loudness"))
    loudness_db = round(loud, 2) if loud is not None else None
    lite_loudness_db = lite_sub["loudness_db"] if lite_sub is not None else None
    raw_esr = _numeric(training.get("validation_esr"))
    validation_esr = round(raw_esr, 6) if raw_esr is not None else None

    gear_type = _str_or_none(meta.get("gear_type"))
    t3k_gear = _str_or_none(meta.get("t3k_gear"))
    ir_rec = _ir_recommendation(gear_type, t3k_gear, file_path.name)

    a2_lite = architecture == "SlimmableContainer" and lite_sub is not None
    sr_ok = sample_rate == SAMPLE_RATE
    compatible = a2_lite and sr_ok

    warnings: list[str] = []
    if not a2_lite:
        warnings.append(
            "not an A2-Lite SlimmableContainer capture; MG-50Li V1.1.1 loads NAM A2-Lite natively"
        )
    if sample_rate is None:
        warnings.append(f"missing sample_rate; confirm it is {SAMPLE_RATE} Hz before loading")
    elif sample_rate != SAMPLE_RATE:
        warnings.append(f"sample rate is {sample_rate} Hz; MG-50Li runs at {SAMPLE_RATE} Hz")
    if loudness_db is None:
        warnings.append("missing metadata.loudness; level manually after loading")
    if (gear_type or "").lower() == "pedal" or (t3k_gear or "").lower() == "pedal":
        warnings.append(
            "pedal-only capture: in the AMP block it runs without an amp unless paired with an amp/cab"
        )
    if ir_rec == "check":
        warnings.append(
            "unknown gear type (amp vs amp+cab): verify whether to keep the IR block on or off"
        )

    return {
        "file": str(file_path),
        "size_bytes": file_path.stat().st_size,
        "name": _str_or_none(meta.get("name")),
        "architecture": architecture,
        "version": _str_or_none(data.get("version")),
        "sample_rate": sample_rate,
        "gear_type": gear_type or t3k_gear,
        "modeled_by": _str_or_none(meta.get("modeled_by")),
        "loudness_db": loudness_db,
        "lite_loudness_db": lite_loudness_db,
        "validation_esr": validation_esr,
        "a2_lite": a2_lite,
        "mg50li_compatible": compatible,
        "ir_block_recommendation": ir_rec,
        "submodels": submodels,
        "warnings": warnings,
    }


def _nam_files(folder: Path, recursive: bool) -> list[Path]:
    if recursive:
        found = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".nam"]
    else:
        found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".nam"]

    def order(path: Path) -> tuple[str, str]:
        relative = path.relative_to(folder).as_posix()
        return relative.casefold(), relative

    return sorted(found, key=order)


def _nam_item(path: Path) -> dict[str, Any]:
    try:
        info = nam_info(path)
    except (OSError, ValueError, TypeError) as exc:
        return {"ok": False, "file": str(path), "error": str(exc)}
    return {"ok": True, **info}


def nam_info_batch(paths: list[str | Path], recursive: bool = False) -> dict[str, Any]:
    """Offline summary of several ``.nam`` files and folders (no MIDI, never raises per item)."""
    files: list[dict[str, Any]] = []
    for raw in paths:
        path = Path(raw).expanduser()
        if path.is_dir():
            try:
                candidates = _nam_files(path, recursive)
            except OSError as exc:
                files.append({"ok": False, "file": str(path), "error": str(exc)})
                continue
            files.extend(_nam_item(candidate) for candidate in candidates)
        else:
            files.append(_nam_item(path))
    ok_count = sum(1 for item in files if item["ok"])
    error_count = len(files) - ok_count
    compatible_count = sum(1 for item in files if item["ok"] and item.get("mg50li_compatible"))
    return {
        "ok": error_count == 0,
        "total": len(files),
        "ok_count": ok_count,
        "error_count": error_count,
        "compatible_count": compatible_count,
        "summary": {
            "total": len(files),
            "ok": ok_count,
            "errors": error_count,
            "compatible": compatible_count,
        },
        "files": files,
    }
