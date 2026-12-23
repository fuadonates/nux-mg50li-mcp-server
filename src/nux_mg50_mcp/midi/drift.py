"""Spec drift: does the pedal still hold what each spec in presets/specs describes?

Each spec is built the way nux_pedal_write_preset would build it and compared, block by
block and scene by scene, with the newest copy of its slot in the full backups (run
nux_pedal_backup_compare first for fresh data). Volume and gate knobs that were tuned
after writing (nux_pedal_match_levels, nux_pedal_calibrate_gate) are reported apart, as
"tuned", so the spec can be brought up to date. spec_sync writes those tuned values back
to the JSON specs (files only, never the pedal). Reads files only.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

# (block, control) pairs that the leveling (levels.KNOBS) and gate tools change after a
# preset is written; any other difference, even another "level", is a real change
TUNED = {("EFX", c) for c in ("level", "output", "volume", "vol")} | {
    ("IR", "level"),
    ("AMP", "master"),
    ("NG", "sens"),
}
FIRST_USER_SLOT = "85A"
MAX_LINES = 40  # differences listed per preset


def _scenes_from_entry(entry: Any) -> dict[int, bytes] | None:
    hexed = (entry or {}).get("scene_bytes") or {}
    try:
        scenes = {n: bytes.fromhex(str(hexed.get(str(n)) or hexed.get(n) or "")) for n in (1, 2, 3)}
    except (ValueError, AttributeError):
        return None
    return scenes if all(len(s) == 343 for s in scenes.values()) else None


def compare_presets(want: dict[str, Any], have: dict[str, Any]) -> dict[str, Any]:
    """{"tuned": [...], "other": [...]} differences between two readable presets
    (pedal_tools._readable_preset), worded as "spec X, pedal Y"."""
    from .setlist import _keyed

    tuned: list[str] = []
    other: list[str] = []
    tuned_values: list[dict[str, Any]] = []
    # The viewer consumes typed differences, never parses translated report text.
    # Scene 0 denotes preset-wide metadata. Keep unmapped bytes out of exported data.
    changes: list[dict[str, Any]] = []

    def record(
        kind: str, spec: Any, backup: Any, scene: int = 0, block: str = "", control: str = ""
    ) -> None:
        changes.append(
            {
                "scene": scene,
                "block": block,
                "kind": kind,
                "control": control,
                "spec": spec,
                "backup": backup,
            }
        )

    if want["name"] != have["name"]:
        record("name", want["name"], have["name"])
        other.append(f"nombre: spec {want['name']}, pedal {have['name']}")
    for field, label in (("exp", "EXP"), ("ctrl", "CTRL")):
        if want.get(field) != have.get(field):
            record(field, want.get(field), have.get(field))
            other.append(
                f"{label}: spec {want.get(field) or 'nada'}, pedal {have.get(field) or 'nada'}"
            )
    for n in (1, 2, 3):
        want_volume = (want.get("preset_volume_db") or {}).get(str(n))
        have_volume = (have.get("preset_volume_db") or {}).get(str(n))
        if want_volume is not None and have_volume is not None and want_volume != have_volume:
            record("volume", want_volume, have_volume, n)
            other.append(f"S{n} preset_volume_db: spec {want_volume}, pedal {have_volume}")
        a, b = _keyed(want["scenes"][n]), _keyed(have["scenes"][n])
        order_a = [k for k in a]
        order_b = [k for k in b]
        if set(order_a) == set(order_b) and order_a != order_b:
            record("order", order_a, order_b, n)
            other.append(f"S{n} orden: spec {' > '.join(order_a)}, pedal {' > '.join(order_b)}")
        for key in order_a:
            if key not in b:
                record("presence", a[key]["model"], None, n, key)
                other.append(f"S{n} {key}: en la spec, no en la pedalera")
                continue
            x, y = a[key], b[key]
            if x["model"] != y["model"]:
                record("model", x["model"], y["model"], n, key)
                other.append(f"S{n} {key}: modelo spec {x['model']}, pedal {y['model']}")
                continue
            if x["on"] != y["on"]:
                record("state", x["on"], y["on"], n, key)
                state = {True: "on", False: "off"}
                other.append(f"S{n} {key}: spec {state[x['on']]}, pedal {state[y['on']]}")
            px, py = x.get("params", {}), y.get("params", {})
            for control in px:
                if control in py and px[control] != py[control]:
                    line = f"S{n} {key} {control}: spec {px[control]}, pedal {py[control]}"
                    pair = (key.rstrip("0123456789"), control.lower())
                    record(
                        "tuned" if pair in TUNED else "parameter",
                        px[control],
                        py[control],
                        n,
                        key,
                        control,
                    )
                    if pair in TUNED:
                        tuned.append(line)
                        tuned_values.append(
                            {
                                "scene": n,
                                "block": key,
                                "control": control,
                                "spec": px[control],
                                "pedal": py[control],
                            }
                        )
                    else:
                        other.append(line)
            rx, ry = x.get("params_raw"), y.get("params_raw")
            if rx is not None and ry is not None and rx != ry:
                record("unmapped", None, None, n, key)
                other.append(f"S{n} {key}: bytes distintos (modelo sin mapa)")
        for key in order_b:
            if key not in a:
                record("presence", None, b[key]["model"], n, key)
                other.append(f"S{n} {key}: en la pedalera, no en la spec")
    return {"tuned": tuned, "other": other, "tuned_values": tuned_values, "changes": changes}


def _load_specs(folder: Path) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for path in sorted(folder.glob("*.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            out.append((path.name, {"_error": f"JSON ilegible: {exc}"}))
            continue
        out.append((path.name, spec if isinstance(spec, dict) else {}))
    return out


def _analyze(slots: list[str] | None = None) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Run spec_drift and also keep the per-file spec and structured tuned values."""
    from .backup import slot_label
    from .pedal_tools import (
        TEMPLATE_SLOT,
        _index,
        _latest_full_backup,
        _readable_preset,
        _reference_backup,
    )
    from .preset_builder import EMPTY_NAME, build_scenes
    from .setlist import specs_dir

    wanted = {slot_label(_index(s)) for s in slots} if slots else None
    used_files, stored = _latest_full_backup()
    reference = _reference_backup()
    folder = specs_dir()
    if not folder.is_dir():
        raise RuntimeError(f"no specs folder at {folder}")

    by_slot: dict[str, list[dict[str, Any]]] = {}
    records: dict[str, dict[str, Any]] = {}
    problems = []
    for file_name, spec in _load_specs(folder):
        if "_error" in spec:
            problems.append(f"{file_name}: {spec['_error']}")
            continue
        try:
            label = slot_label(_index(str(spec["slot"])))
        except (KeyError, ValueError):
            problems.append(f"{file_name}: spec sin slot válido")
            continue
        if wanted and label not in wanted:
            continue
        item: dict[str, Any] = {"file": file_name, "name": spec.get("name")}
        record: dict[str, Any] = {
            "path": folder / file_name,
            "spec": spec,
            "original_status": None,
            "duplicate": False,
            "tuned_values": [],
        }
        records[file_name] = record
        try:
            built = build_scenes(spec, reference, TEMPLATE_SLOT)
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            item.update(status="error", detail=[f"no se puede construir: {exc}"])
            record["original_status"] = "error"
            by_slot.setdefault(label, []).append(item)
            continue
        entry = stored.get(label)
        scenes = _scenes_from_entry(entry)
        if scenes is None:
            item.update(status="sin respaldo", detail=[])
            record["original_status"] = "sin respaldo"
        else:
            index = _index(label)
            have = _readable_preset(index, scenes)
            if have["name"] == EMPTY_NAME:
                item.update(status="slot vacío", detail=[])
                record["original_status"] = "slot vacío"
            else:
                want = _readable_preset(index, built["scenes"])
                diff = compare_presets(want, have)
                if not diff["tuned"] and not diff["other"]:
                    status = "igual"
                elif not diff["other"]:
                    status = "solo ajustes de nivel o gate"
                else:
                    status = "distinto"
                item.update(
                    status=status,
                    pedal_name=have["name"],
                    tuned=diff["tuned"][:MAX_LINES],
                    detail=diff["other"][:MAX_LINES],
                )
                record["original_status"] = status
                record["tuned_values"] = diff["tuned_values"]
        by_slot.setdefault(label, []).append(item)

    rank = {"igual": 0, "solo ajustes de nivel o gate": 1, "distinto": 2}
    presets = []
    for label in sorted(by_slot, key=_index):
        items = by_slot[label]
        # several specs for one slot (old test, song version): the closest one is current
        items.sort(key=lambda i: (rank.get(i["status"], 3), len(i.get("detail", []))))
        for extra in items[1:]:
            if extra["status"] in rank:
                extra["status"] = "otra spec del mismo slot (no es la que está en la pedalera)"
                records[extra["file"]]["duplicate"] = True
        for item in items:
            presets.append({"slot": label, **item})

    without_spec = []
    if not slots:
        first = _index(FIRST_USER_SLOT)
        for label, entry in stored.items():
            try:
                index = _index(label)
            except ValueError:
                continue
            scenes = _scenes_from_entry(entry)
            if index < first or label in by_slot or scenes is None:
                continue
            name = _readable_preset(index, scenes)["name"]
            if name != EMPTY_NAME:
                without_spec.append(f"{label} {name}")
        without_spec.sort(key=lambda s: _index(s.split()[0]))

    counts: dict[str, int] = {}
    for p in presets:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    result = {
        "backups": used_files,
        "summary": counts,
        "presets": presets,
        "user_slots_without_spec": without_spec,
        "problems": problems,
        "note": (
            "reads files only. 'solo ajustes de nivel o gate' = knobs tuned after writing; "
            "update the spec to keep it the source of truth"
        ),
    }
    return result, records


def spec_drift(slots: list[str] | None = None) -> dict[str, Any]:
    """Compare every spec (or those of ``slots``) with the newest full backups."""
    return _analyze(slots)[0]


def _apply_tuned(spec: dict[str, Any], changes: list[dict[str, Any]]) -> dict[str, Any]:
    """Copy of ``spec`` with the tuned values written as scene overrides.

    Only the tuned blocks/controls are touched: existing keys keep their order and
    the base chain stays as it is, so scenes that already match keep matching."""
    from .preset_builder import _layout, _norm

    updated = copy.deepcopy(spec)
    labels = {cell["label"] for cell in _layout(updated)}
    for change in changes:
        label, scene = str(change["block"]), change["scene"]
        control, value = str(change["control"]), change["pedal"]
        if label not in labels:
            raise ValueError(f"block {label!r} is not in the spec chain")
        scenes = updated.setdefault("scenes", {})
        if not isinstance(scenes, dict):
            raise ValueError('spec "scenes" must be an object')  # noqa: TRY004
        rules = scenes.setdefault(str(scene), {})
        if not isinstance(rules, dict):
            raise ValueError(f'scenes["{scene}"] must be an object')  # noqa: TRY004
        params = rules.setdefault("params", {})
        if not isinstance(params, dict):
            raise ValueError(f'scenes["{scene}"]["params"] must be an object')  # noqa: TRY004
        block_params = params.setdefault(label, {})
        if not isinstance(block_params, dict):
            raise ValueError(  # noqa: TRY004
                f'scenes["{scene}"]["params"]["{label}"] must be an object'
            )
        key = next(
            (k for k in block_params if _norm(str(k)) == _norm(control)),
            control,
        )
        block_params[key] = value
    return updated


def _dump_like(text: str, spec: dict[str, Any]) -> str:
    """Serialize ``spec`` keeping the original indentation, line endings and final newline."""
    match = re.search(r'\n( +)"', text)
    indent = len(match.group(1)) if match else 2
    newline = "\r\n" if "\r\n" in text else "\n"
    if "\n" not in text.strip():
        dumped = json.dumps(spec, ensure_ascii=False, separators=(", ", ": "))
    else:
        dumped = json.dumps(spec, ensure_ascii=False, indent=indent)
        if newline != "\n":
            dumped = dumped.replace("\n", newline)
    if text.endswith(("\n", "\r")):
        dumped += newline
    return dumped


def spec_sync(
    slots: list[str] | None = None,
    apply: bool = False,
    include_distinct: bool = False,
    include_duplicates: bool = False,
) -> dict[str, Any]:
    """Bring the JSON specs under presets/specs up to date with the tuned level/gate
    values in the newest backups (files only, never the pedal).

    Dry-run by default: returns the plan with every old -> new value and writes
    nothing. With apply=True each eligible spec is rewritten, preserving formatting
    and key order, touching only the tuned controls as scene overrides. Specs whose
    drift is "distinto" and duplicate specs for the same slot are left alone unless
    include_distinct / include_duplicates are given."""
    from .preset_builder import build_scenes
    from .setlist import specs_dir

    result, records = _analyze(slots)
    folder = specs_dir()
    files: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    unchanged = 0
    planned = 0
    written: list[str] = []
    errors: list[dict[str, Any]] = []
    rank_names = ("igual", "solo ajustes de nivel o gate", "distinto")
    for preset in result["presets"]:
        name = str(preset["file"])
        status = str(preset["status"])
        record = records.get(name)
        reason = None
        if status == "igual":
            unchanged += 1
            continue
        original = record.get("original_status") if record else None
        changes = (record or {}).get("tuned_values") or []
        duplicate = bool(record and record.get("duplicate"))
        if duplicate and not include_duplicates:
            reason = "otra spec del mismo slot (usa --include-duplicates)"
        elif original == "distinto" and not include_distinct:
            reason = "cambios 'distinto' ademas de la nivelacion (usa --include-distinct)"
        elif original not in rank_names:
            reason = f"sin datos comparables: {original or status}"
        elif not changes:
            reason = "sin ajustes de nivel o gate"
        if reason:
            entry = {
                "file": name,
                "slot": preset["slot"],
                "status": status,
                "reason": reason,
                "changes": [
                    {
                        "scene": c["scene"],
                        "block": c["block"],
                        "control": c["control"],
                        "from": c["spec"],
                        "to": c["pedal"],
                    }
                    for c in changes
                ],
            }
            skipped.append(entry)
            files.append(entry | {"action": "skipped"})
            continue
        path = Path(record["path"])
        original_text = path.read_bytes().decode("utf-8")
        try:
            updated = _apply_tuned(record["spec"], changes)
            from .pedal_tools import TEMPLATE_SLOT, _reference_backup

            reference = _reference_backup()
            build_scenes(updated, reference, TEMPLATE_SLOT)
            new_text = _dump_like(original_text, updated)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            errors.append({"file": name, "slot": preset["slot"], "error": str(exc)})
            files.append(
                {
                    "file": name,
                    "slot": preset["slot"],
                    "status": status,
                    "action": "error",
                    "reason": str(exc),
                    "changes": [],
                }
            )
            continue
        entry = {
            "file": name,
            "slot": preset["slot"],
            "status": status,
            "action": "updated" if apply else "would-update",
            "changes": [
                {
                    "scene": c["scene"],
                    "block": c["block"],
                    "control": c["control"],
                    "from": c["spec"],
                    "to": c["pedal"],
                }
                for c in changes
            ],
        }
        planned += 1
        if apply:
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(new_text.encode("utf-8"))
            tmp.replace(path)
            written.append(name)
        files.append(entry)
    if apply and written:
        _, after = _analyze(slots)
        for entry in files:
            if entry["action"] != "updated":
                continue
            record = after.get(entry["file"], {})
            entry["verified"] = not record.get("tuned_values")
            if not entry["verified"]:
                entry["action"] = "error"
                entry["reason"] = "the rebuilt spec still differs in tuned values"
                errors.append(
                    {"file": entry["file"], "slot": entry["slot"], "error": entry["reason"]}
                )
    return {
        "dry_run": not apply,
        "folder": str(folder),
        "backups": result["backups"],
        "summary": {
            "would_update": planned if not apply else 0,
            "updated": len(written),
            "skipped": len(skipped),
            "unchanged": unchanged,
            "errors": len(errors),
        },
        "files": files,
        "skipped": skipped,
        "written": written,
        "errors": errors,
        "problems": result["problems"],
        "saved": bool(written),
        "note": (
            "files only (presets/specs), never the pedal. dry-run by default: pass "
            "--apply (or apply=True) to rewrite the specs"
        ),
    }
