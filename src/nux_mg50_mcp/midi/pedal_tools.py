"""Direct MIDI preset tools for the MCP server (no NUX Audio needed).

Settings come from environment variables, so the MCP client only has to pass slots,
blocks and specs:

- ``NUX_BACKUP_DIR``: where every write saves what the slot held before
  (default ``~/nux-mg50-respaldos``). Backup names are made up here, never reused.
- ``NUX_REFERENCE_BACKUP``: a ``.mg50AllPreset`` export; building a preset copies the
  bytes the manual does not name from real presets found in it.

Every write refuses while NUX Audio is running (it holds the MIDI ports on Windows).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from ..device_catalog import (
    BLOCK_ALIASES,
    block_mapping_note,
    resolve_block_label,
    resolve_control_alias,
)
from . import ports

TEMPLATE_SLOT = "90B"


def backup_dir(create: bool = True) -> Path:
    path = Path(os.environ.get("NUX_BACKUP_DIR") or Path.home() / "nux-mg50-respaldos")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def _reference_backup() -> Any:
    from .backup import load_backup

    path = os.environ.get("NUX_REFERENCE_BACKUP")
    if not path:
        raise RuntimeError(
            "NUX_REFERENCE_BACKUP is not set: point it at a .mg50AllPreset export "
            "in the MCP server's env settings"
        )
    return load_backup(path)


def _index(slot: str) -> int:
    from .backup import slot_index

    # slot_index also takes a bare preset index ("91" -> 31B); a tool caller that means
    # bank 91 would hit the wrong slot, so only the 01A..99C form is accepted here.
    if not isinstance(slot, str) or slot.strip().isdigit():
        raise ValueError(f"slot {slot!r} is not valid (use 01A..99C)")
    try:
        index = slot_index(slot)
    except ValueError as exc:
        raise ValueError(f"slot {slot!r} is not valid (use 01A..99C)") from exc
    if not 0 <= index <= 296:
        raise ValueError(f"slot {slot!r} out of range (01A..99C)")
    return index


def _check_ports() -> None:
    if os.environ.get("NUX_DRIVER", "").casefold() == "mock":
        raise RuntimeError("NUX_DRIVER=mock: the nux_pedal_* tools do not touch the pedal")
    if ports.nux_audio_running():
        raise RuntimeError("Close NUX Audio first: it holds the MIDI ports.")


def _new_backup_path(action: str, slot: str) -> Path:
    from .backup import slot_label

    label = slot_label(_index(slot))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = backup_dir()
    for n in range(1, 100):
        path = folder / f"{action}_{label}_{stamp}_{n:02d}.json"
        if not path.exists():
            return path
    raise RuntimeError(f"no free backup name in {folder}")


def _controls(block: str, model_index: int, raw: list[int]) -> tuple[str, tuple[str, ...]]:
    """(model name, control names in byte order) for a block as stored."""
    from ..device_catalog import CATALOG
    from .backup import IMAGE_PREFIX, amp_model_name, image_amp_controls
    from .preset_builder import IR_CONTROLS, MODELS, ir_cab_name

    block = BLOCK_ALIASES.get(str(block).upper(), str(block).upper())
    if block == "AMP":
        name = amp_model_name(model_index)
        if name is None:
            return f"#{model_index}", ()
        if name.startswith(IMAGE_PREFIX):
            return name, image_amp_controls(name)
        return name, tuple(CATALOG["AMP"]["models"].get(name) or ())
    if block == "IR":
        cab = raw[0] if raw else -1
        return ir_cab_name(cab), IR_CONTROLS
    models = MODELS.get(block, [])
    if 0 <= model_index < len(models):
        return models[model_index]
    return f"#{model_index}", ()


def _writable_controls(block: str, model_index: int, raw: list[int]) -> tuple[str, tuple[str, ...]]:
    """_controls for the tools that change a value: DeepImage amps are readable only,
    because their byte layout is not verified on the pedal for writing."""
    from .backup import IMAGE_PREFIX

    block = BLOCK_ALIASES.get(str(block).upper(), str(block).upper())
    model, controls = _controls(block, model_index, raw)
    if model.startswith(IMAGE_PREFIX):
        raise ValueError(f"{block} {model}: DeepImage amps can be read but not changed yet")
    return model, controls


def _max_value(block: str, model: str, control: str) -> int:
    """Highest raw byte a control takes (see preset_builder.control_limit)."""
    from .preset_builder import control_limit

    return control_limit(block, model, control)


def _control_range(block: str, model: str, control: str) -> tuple[int, int]:
    """Lowest and highest raw byte a control takes (preset_builder.control_range)."""
    from .preset_builder import control_range

    return control_range(block, model, control)


def readable_chain(chain: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from .backup import IMAGE_PREFIX

    out = []
    for entry in chain:
        block = BLOCK_ALIASES.get(entry["block"], entry["block"])
        raw = entry.get("params_raw", [])
        model, controls = _controls(block, entry.get("model_index", -1), raw)
        item: dict[str, Any] = {
            # unknown type ids have no name in the unified block table
            "block": block or f"type {entry.get('type_id')}",
            "on": entry["enabled"],
            "model": model,
            "params": {c: raw[i] for i, c in enumerate(controls) if i < len(raw)},
        }
        note = block_mapping_note(block) if block else None
        if note:
            item["mapping"] = "probable"
            item["warning"] = note
        if not controls or model.startswith(IMAGE_PREFIX):
            # unknown model or DeepImage amp whose bytes are only partly named:
            # keep the values visible
            item["params_raw"] = list(raw)
        out.append(item)
    return out


def read_slot(slot: str, raw: bool = False, _rtmidi_module: Any = None) -> dict[str, Any]:
    from .mg50_protocol import read_preset

    _check_ports()
    from .preset_builder import _slot_name, preset_volume_level

    result = read_preset(_index(slot), _rtmidi_module=_rtmidi_module)
    scene_bytes = result.pop("scene_bytes", None) or {}
    if raw:
        return result
    first = scene_bytes.get(1) or scene_bytes.get("1")
    volumes = {}
    for n in (1, 2, 3):
        hexed = scene_bytes.get(n) or scene_bytes.get(str(n))
        if hexed:
            volumes[str(n)] = preset_volume_level(bytes.fromhex(hexed)[342])
    return {
        "slot": result["slot"],
        # the name the write tools compare expect_name with (PresetBlock.name may
        # fall back to a guessed name, which those tools would then refuse)
        "name": _slot_name(bytes.fromhex(first)) if first else result["name"],
        "preset_volume_db": volumes,
        "scenes": {n: readable_chain(chain) for n, chain in result["chain"].items()},
    }


def set_params(
    slot: str,
    expect_name: str,
    changes: list[dict[str, Any]],
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Change control values of blocks in a stored preset. Each change is
    {"block", "param", "value" 0..100, "scenes": [1, 2, 3] (optional, default all)}.
    A trailing "2" on the block (any case, e.g. "AMP2", "S/R2") selects the second
    copy (type id | 0x20); the base label selects the first instance.

    The preset volume is changed with {"block": "PRESET", "param": "volume_db",
    "value": whole dB -12..12, "scenes": [...]}: it writes scene byte 342 (50 = 0 dB,
    per scene; verified on the pedal). Refuses unless the slot's name is
    ``expect_name``; backs up, writes, verifies."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS, slot_label
    from .mg50_protocol import _Pedal, _scene_diffs
    from .preset_builder import (
        BLOCK_TYPE,
        PRESET_VOLUME_OFFSET,
        _norm,
        _slot_name,
        _write_verified,
        preset_volume_raw,
    )

    if not changes:
        raise ValueError("no changes given")
    index = _index(slot)
    plan = []
    for change in changes:
        raw_block = str(change.get("block", "")).strip().upper()
        scenes = change.get("scenes")
        if scenes is None:
            scenes = [1, 2, 3]
        if (
            not isinstance(scenes, list)
            or not scenes
            or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes)
        ):
            raise ValueError(f"scenes must be a non-empty list of 1, 2 or 3, not {scenes!r}")
        if raw_block in {"PRESET", "PRESET_VOLUME"}:
            param_norm = _norm(str(change.get("param", "")))
            if param_norm not in {"volumedb", "presetvolumedb"}:
                raise ValueError(
                    f"PRESET: unknown control {change.get('param')!r}; use 'volume_db'"
                )
            value = change.get("value")
            preset_volume_raw(value)  # validates whole dB -12..12 with a clear error
            plan.append(("PRESET", "PRESET", 0, "volume_db", value, scenes))
            continue
        block, instance_bit = resolve_block_label(change.get("block", ""))
        label = block + ("2" if instance_bit else "")
        value = change.get("value")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError(f"{label} {change.get('param')}: value must be an integer 0..100")
        if block == "IR" and _norm(str(change.get("param", ""))) == "cab":
            raise ValueError("changing the IR cab is not supported here")
        plan.append(
            (label, block, instance_bit, _norm(str(change.get("param", ""))), value, scenes)
        )
    _check_ports()
    backup_path = _new_backup_path("params", slot)
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_scenes(index)
        current = _slot_name(before[1])
        if current != expect_name:
            raise RuntimeError(
                f"slot {slot_label(index)} holds {current!r}, not {expect_name!r}; nothing sent"
            )
        new = {n: bytearray(d) for n, d in before.items()}
        for label, block, instance_bit, param, value, scenes in plan:
            if block == "PRESET":
                raw_volume = preset_volume_raw(value)
                for scene in scenes:
                    new[scene][PRESET_VOLUME_OFFSET] = raw_volume
                continue
            for scene in scenes:
                data = new[scene]
                type_id = BLOCK_TYPE[block] | instance_bit
                found = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == type_id]
                if len(found) != 1:
                    raise RuntimeError(
                        f"scene {scene} has {len(found)} {label} blocks; expected exactly 1"
                    )
                at = found[0] * CHAIN_SLOT_SIZE
                raw = list(data[at + 3 : at + CHAIN_SLOT_SIZE])
                model, controls = _writable_controls(block, data[at + 2], raw)
                resolved = resolve_control_alias(block, model, param)
                names = [_norm(c) for c in controls]
                if _norm(resolved) not in names:
                    raise ValueError(
                        f"{block} {model}: unknown control {param!r}; known {controls}"
                    )
                position = names.index(_norm(resolved))
                low, high = _control_range(block, model, controls[position])
                if not low <= value <= high:
                    raise ValueError(
                        f"{label} {model} {controls[position]}: value must be {low}..{high}"
                    )
                data[at + 3 + position] = value
        new = {n: bytes(d) for n, d in new.items()}
        if new == before:
            return {"slot": slot_label(index), "changed": False, "note": "values already set"}
        after = _write_verified(pedal, index, before, new, backup_path)
    verified = after == new
    return {
        "slot": slot_label(index),
        "name": current,
        "changed": True,
        "backup": backup_path.name,
        "changes": _scene_diffs(before, after),
        "verified": verified,
        "note": None if verified else "The slot does not match what was written; check it.",
    }


def list_models(block: str | None = None) -> dict[str, Any]:
    """Model names and control names (in byte order) that a preset spec accepts.
    AMP also lists the DeepImage amps ("IMG ...") with the controls that can be read;
    those entries are read-only and a spec does not accept them yet."""
    from ..device_catalog import CATALOG
    from .backup import AMP_ORDER, IMAGE_AMP_ORDER, IMAGE_PREFIX, image_amp_controls
    from .preset_builder import IR_CABS, IR_CONTROLS, MODELS

    table: dict[str, Any] = {}
    for name, models in MODELS.items():
        note = block_mapping_note(name)
        table[name] = [
            ({"model": m, "params": list(p)} | ({"note": note} if note else {})) for m, p in models
        ]
    table["AMP"] = [
        {"model": m, "params": list(CATALOG["AMP"]["models"].get(m) or [])} for m in AMP_ORDER
    ]
    for name in IMAGE_AMP_ORDER:
        model = IMAGE_PREFIX + name
        table["AMP"].append(
            {
                "model": model,
                "params": list(image_amp_controls(model)),
                "note": "DeepImage amp: read-only, cannot be written to a preset yet",
            }
        )
    table["IR"] = [{"model": c, "params": list(IR_CONTROLS)} for c in IR_CABS if c is not None]
    table["IR"].append(
        {"model": "U61..U120", "params": list(IR_CONTROLS), "note": "user IRs; see list_user_irs"}
    )
    if not block:
        return table
    key = block.upper()
    key = BLOCK_ALIASES.get(key, key)
    if key not in table:
        raise ValueError(f"unknown block {block!r}; known {sorted(table)}")
    return {key: table[key]}


def _build(spec: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    from .preset_builder import build_scenes

    if "slot" not in spec:
        raise ValueError("spec needs a 'slot'")
    index = _index(spec["slot"])
    return index, build_scenes(spec, _reference_backup(), TEMPLATE_SLOT)


def preview_preset(spec: dict[str, Any]) -> dict[str, Any]:
    from .preset_builder import describe

    index, built = _build(spec)
    return {
        "dry_run": True,
        "warnings": built["warnings"],
        "preset": describe(index, built["scenes"]),
    }


def write_preset(spec: dict[str, Any], _rtmidi_module: Any = None) -> dict[str, Any]:
    from .preset_builder import write_preset as _write

    index, built = _build(spec)
    _check_ports()
    result = _write(
        index,
        built["scenes"],
        _new_backup_path("write", spec["slot"]),
        _rtmidi_module=_rtmidi_module,
    )
    result["warnings"] = built["warnings"]
    return result


def set_block(
    slot: str, block: str, enabled: bool, expect_name: str, _rtmidi_module: Any = None
) -> dict[str, Any]:
    from .preset_builder import set_block_enabled

    index = _index(slot)
    _check_ports()
    return set_block_enabled(
        index,
        block.upper(),
        enabled,
        expect_name,
        _new_backup_path("setblock", slot),
        _rtmidi_module=_rtmidi_module,
    )


def list_backups(slot: str | None = None) -> dict[str, Any]:
    from .backup import slot_label

    label = slot_label(_index(slot)) if slot else None
    folder = backup_dir(create=False)
    items = []
    found = []
    for path in folder.glob("*.json"):
        try:
            found.append((path.stat().st_mtime_ns, path.name, path))
        except OSError:
            continue
    # Newest first by file time: names start with the action ("write_", "restore_"),
    # so sorting by name would not put the latest backup first.
    for _, _, path in sorted(found, reverse=True):
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(saved, dict) and saved.get("kind") == "full":
            slots = saved.get("slots")
            if not isinstance(slots, dict):
                continue
            if label and label not in slots:
                continue
            items.append(
                {
                    "file": path.name,
                    "slot": "full",
                    "slots": len(slots),
                    "read_at": saved.get("read_at"),
                }
            )
            continue
        if not isinstance(saved, dict) or "scene_bytes" not in saved:
            continue
        if label and saved.get("slot") != label:
            continue
        items.append(
            {
                "file": path.name,
                "slot": saved.get("slot"),
                "name": saved.get("name"),
                "read_at": saved.get("read_at"),
            }
        )
    return {"folder": str(folder), "backups": items}


def restore_slot(slot: str, backup_file: str, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Write back a backup from NUX_BACKUP_DIR (by file name) into the slot it came from.
    What the slot holds now is saved first, so the restore can be undone too. If the
    write fails part way, what the slot held is written back, as for any other write."""
    from .backup import slot_label
    from .mg50_protocol import SCENE_SIZE, _Pedal
    from .preset_builder import _write_verified

    index = _index(slot)
    saved = _load_backup_file(backup_file).get(slot_label(index))
    if not isinstance(saved, dict):
        raise ValueError(f"{backup_file} has no copy of slot {slot_label(index)}")  # noqa: TRY004
    path = backup_dir() / backup_file
    try:
        scenes = {int(n): bytes.fromhex(h) for n, h in saved["scene_bytes"].items()}
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{backup_file} has no readable scene_bytes") from exc
    if sorted(scenes) != [1, 2, 3] or any(len(d) != SCENE_SIZE for d in scenes.values()):
        raise ValueError(f"{backup_file} does not hold 3 scenes of {SCENE_SIZE} bytes")
    _check_ports()
    before_path = _new_backup_path("restore", slot)
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_scenes(index)
        after = _write_verified(pedal, index, before, scenes, before_path)
    return {
        "slot": slot_label(index),
        "backup": str(path),
        "verified": after == scenes,
        "previous_saved_in": before_path.name,
        "restored_name": saved.get("name"),
    }


def _check_name(name: str) -> str:
    from .preset_builder import EMPTY_NAME, NAME_LENGTH

    if not isinstance(name, str) or not 0 < len(name.strip()) <= NAME_LENGTH:
        raise ValueError(f"name must be 1..{NAME_LENGTH} characters")
    if not all(" " <= ch <= "~" for ch in name):
        raise ValueError("name must be plain ASCII (no accents or ñ)")
    if name.strip().upper() == EMPTY_NAME:
        raise ValueError(f"name {EMPTY_NAME!r} would make the preset look empty")
    return name.strip()


def _with_name(scenes: dict[int, bytes], name: str) -> dict[int, bytes]:
    from .preset_builder import NAME_FIELD, NAME_OFFSET

    out = {}
    for n, data in scenes.items():
        edited = bytearray(data)
        edited[NAME_OFFSET : NAME_OFFSET + NAME_FIELD] = name.encode().ljust(NAME_FIELD, b"\0")
        out[n] = bytes(edited)
    return out


def _edit_stored(
    slot: str, expect_name: str, action: str, mutate: Any, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Read ``slot``, refuse unless its name is ``expect_name``, apply ``mutate`` to the
    scenes, back up, write and verify."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal, _scene_diffs
    from .preset_builder import _slot_name, _write_verified

    index = _index(slot)
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_scenes(index)
        current = _slot_name(before[1])
        if current != expect_name:
            raise RuntimeError(
                f"slot {slot_label(index)} holds {current!r}, not {expect_name!r}; nothing sent"
            )
        new = mutate(before)
        if new == before:
            return {"slot": slot_label(index), "changed": False, "note": "nothing to change"}
        backup_path = _new_backup_path(action, slot)
        after = _write_verified(pedal, index, before, new, backup_path)
    verified = after == new
    return {
        "slot": slot_label(index),
        "name": _slot_name(after[1]),
        "changed": True,
        "backup": backup_path.name,
        "changes": len(_scene_diffs(before, after)),
        "verified": verified,
        "note": None if verified else "The slot does not match what was written; check it.",
    }


def rename_preset(
    slot: str, expect_name: str, new_name: str, _rtmidi_module: Any = None
) -> dict[str, Any]:
    name = _check_name(new_name)
    return _edit_stored(slot, expect_name, "rename", lambda s: _with_name(s, name), _rtmidi_module)


def copy_preset(
    source: str, target: str, new_name: str | None = None, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Copy all 3 scenes of ``source`` into ``target``, which must be USER'S EMPTY."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal
    from .preset_builder import EMPTY_NAME, _slot_name, _write_verified

    src, dst = _index(source), _index(target)
    if src == dst:
        raise ValueError("source and target are the same slot")
    name = _check_name(new_name) if new_name else None
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        scenes = pedal.read_scenes(src)
        if _slot_name(scenes[1]) == EMPTY_NAME:
            raise RuntimeError(f"slot {slot_label(src)} is empty; nothing to copy")
        if name:
            scenes = _with_name(scenes, name)
        before = pedal.read_scenes(dst)
        current = _slot_name(before[1])
        if current != EMPTY_NAME:
            raise RuntimeError(f"slot {slot_label(dst)} is not empty (it holds {current!r})")
        backup_path = _new_backup_path("copy", target)
        after = _write_verified(pedal, dst, before, scenes, backup_path)
    verified = after == scenes
    return {
        "source": slot_label(src),
        "slot": slot_label(dst),
        "name": _slot_name(after[1]),
        "backup": backup_path.name,
        "verified": verified,
        "note": None if verified else "The slot does not match what was written; check it.",
    }


def set_model(
    slot: str,
    expect_name: str,
    block: str,
    model: str,
    params: dict[str, int] | None = None,
    scenes: list[int] | None = None,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Swap the model of one block (keeping its place and on/off state). Controls start
    from a real instance of the new model in NUX_REFERENCE_BACKUP, then ``params``.
    A trailing "2" on the block (e.g. "AMP2", "S/R2") selects the second copy; S/R
    models keep their verified instance pairing and cannot be swapped here."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS
    from .preset_builder import (
        BLOCK_TYPE,
        EXP_OFFSET,
        _block_bytes,
        find_reference,
        model_info,
    )

    block, instance_bit = resolve_block_label(block)
    label = block + ("2" if instance_bit else "")
    if block == "S/R":
        raise ValueError(f"cannot change the model of block {label!r}")
    type_id = BLOCK_TYPE[block] | instance_bit
    model_info(block, model)  # raises on an unknown model
    if scenes is None:
        scenes = [1, 2, 3]
    if (
        not isinstance(scenes, list)
        or not scenes
        or any(isinstance(n, bool) or n not in (1, 2, 3) for n in scenes)
    ):
        raise ValueError(f"scenes must be a non-empty list of 1, 2 or 3, not {scenes!r}")
    reference = find_reference(_reference_backup(), block, model)
    entry = {"block": block, "model": model, "params": dict(params or {})}
    fresh = _block_bytes(entry, True, reference)  # validates params too

    def mutate(before: dict[int, bytes]) -> dict[int, bytes]:
        out = dict(before)
        for n in scenes:
            data = bytearray(before[n])
            found = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == type_id]
            if len(found) != 1:
                raise RuntimeError(f"scene {n} has {len(found)} {label} blocks; expected 1")
            at = found[0] * CHAIN_SLOT_SIZE
            # EXP names (block type, model, control index); a new model would leave it on
            # a control of the old one. The IR model byte is always 0, so IR is safe.
            exp_type, exp_model = data[EXP_OFFSET], data[EXP_OFFSET + 1]
            if block != "IR" and exp_type == type_id and exp_model != fresh[2]:
                raise ValueError(
                    f"scene {n}: EXP is assigned to this {label} block; changing its model "
                    "would leave EXP on a control of the old model"
                )
            enabled = data[at]
            data[at : at + CHAIN_SLOT_SIZE] = fresh
            data[at] = enabled
            data[at + 1] = before[n][at + 1]  # keep the type byte (instance bits)
            out[n] = bytes(data)
        return out

    result = _edit_stored(slot, expect_name, "model", mutate, _rtmidi_module)
    result["warning"] = (
        None
        if reference
        else f"no {block} {model} found in the reference backup; unnamed bytes set to 0"
    )
    return result


def backup_all(first: str = "01A", last: str = "99C", _rtmidi_module: Any = None) -> dict:
    """Read every slot from ``first`` to ``last`` (only read requests) and save them in
    one JSON file in NUX_BACKUP_DIR. Each slot can later be restored with restore_slot."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal
    from .preset_builder import EMPTY_NAME, _slot_name

    start, end = _index(first), _index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    _check_ports()
    began = time.monotonic()
    slots: dict[str, Any] = {}
    error = None
    try:
        with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
            for index in range(start, end + 1):
                scenes = pedal.read_scenes(index)
                slots[slot_label(index)] = {
                    "name": _slot_name(scenes[1]),
                    "scene_bytes": {n: d.hex() for n, d in scenes.items()},
                }
    except (OSError, RuntimeError) as exc:  # TimeoutError is an OSError
        if not slots:
            raise
        error = f"stopped after {len(slots)} slots: {exc}"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = f"full_{slot_label(start)}-{slot_label(end)}_{stamp}"
    folder = backup_dir()
    path = next(
        (p for p in (folder / f"{base}_{n:02d}.json" for n in range(1, 100)) if not p.exists()),
        None,
    )
    if path is None:
        raise RuntimeError(f"no free backup name in {folder}")
    with path.open("x", encoding="utf-8") as fh:
        json.dump(
            {
                "kind": "full",
                "read_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "complete": error is None,
                "slots": slots,
            },
            fh,
            indent=1,
        )
    used = {k: v["name"] for k, v in slots.items() if v["name"] != EMPTY_NAME}
    return {
        "file": path.name,
        "complete": error is None,
        "error": error,
        "slots_read": len(slots),
        "used": len(used),
        "empty": len(slots) - len(used),
        "seconds": round(time.monotonic() - began, 1),
        "user_presets": {k: n for k, n in used.items() if _index(k) >= _index("80A")},
    }


def _load_backup_file(backup_file: str) -> dict[str, dict[str, Any]]:
    """{slot label: {"name", "scene_bytes"}} from a single-slot or full backup file."""
    folder = backup_dir(create=False).resolve()
    path = (folder / backup_file).resolve()
    if path.parent != folder or path.suffix != ".json" or not path.is_file():
        raise ValueError(f"{backup_file!r} is not a backup file in {folder}")
    saved = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(saved, dict):
        raise ValueError(f"{backup_file} is not a backup")  # noqa: TRY004
    if saved.get("kind") == "full":
        slots = saved.get("slots")
        if not isinstance(slots, dict):
            raise ValueError(f"{backup_file} has no slots")
        return slots
    if "slot" not in saved:
        raise ValueError(f"{backup_file} is not a backup")
    return {saved["slot"]: saved}


def diff_backups(file_a: str, file_b: str) -> dict[str, Any]:
    """Which slots differ between two backup files (names, and how many bytes)."""
    a, b = _load_backup_file(file_a), _load_backup_file(file_b)
    changed = []
    for slot in sorted(set(a) & set(b), key=_index):
        if not isinstance(a[slot], dict) or not isinstance(b[slot], dict):
            raise ValueError(f"slot {slot} is not readable in one of the backups")  # noqa: TRY004
        da, db = a[slot].get("scene_bytes") or {}, b[slot].get("scene_bytes") or {}
        if not isinstance(da, dict) or not isinstance(db, dict):
            raise ValueError(f"slot {slot} has no readable scene_bytes")  # noqa: TRY004
        diff = 0
        for n in ("1", "2", "3"):
            xa = bytes.fromhex(str(da.get(n) or da.get(int(n)) or ""))
            xb = bytes.fromhex(str(db.get(n) or db.get(int(n)) or ""))
            # a scene missing or shorter in one file counts its extra bytes as changed
            diff += sum(x != y for x, y in zip(xa, xb, strict=False)) + abs(len(xa) - len(xb))
        if diff or a[slot].get("name") != b[slot].get("name"):
            changed.append(
                {"slot": slot, "name_a": a[slot].get("name"), "name_b": b[slot].get("name"),
                 "bytes_changed": diff}
            )  # fmt: skip
    return {
        "a": file_a,
        "b": file_b,
        "compared": len(set(a) & set(b)),
        "only_in_a": sorted(set(a) - set(b), key=_index),
        "only_in_b": sorted(set(b) - set(a), key=_index),
        "changed": changed,
    }


def set_exp(
    slot: str,
    expect_name: str,
    block: str,
    control: str,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Point the expression pedal (EXP) of a stored preset at one control of a block
    in its chain, in all 3 scenes. The block must have the same model in every scene.
    A trailing "2" on the block (e.g. "AMP2") selects the second copy."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS
    from .preset_builder import BLOCK_TYPE, EXP_OFFSET, _norm

    block, instance_bit = resolve_block_label(block)
    label = block + ("2" if instance_bit else "")
    type_id = BLOCK_TYPE[block] | instance_bit

    if block == "IR" and _norm(str(control)) == "cab":
        raise ValueError("assigning EXP to the IR cab is not supported")

    def mutate(before: dict[int, bytes]) -> dict[int, bytes]:
        out = {}
        models = set()
        for n, data in before.items():
            found = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == type_id]
            if len(found) != 1:
                raise RuntimeError(f"scene {n} has {len(found)} {label} blocks; expected 1")
            at = found[0] * CHAIN_SLOT_SIZE
            models.add(0 if block == "IR" else data[at + 2])
            if len(models) != 1:
                raise RuntimeError(f"{label} has a different model in scene {n}; expected the same")
            raw = list(data[at + 3 : at + CHAIN_SLOT_SIZE])
            model, controls = _writable_controls(block, data[at + 2], raw)
            resolved = resolve_control_alias(block, model, str(control))
            names = [_norm(c) for c in controls]
            if _norm(resolved) not in names:
                raise ValueError(f"{block} {model}: unknown control {control!r}; known {controls}")
            edited = bytearray(data)
            edited[EXP_OFFSET : EXP_OFFSET + 3] = bytes(
                [
                    data[at + 1],  # the block's type byte, instance bits included
                    0 if block == "IR" else data[at + 2],
                    names.index(_norm(resolved)),
                ]
            )
            out[n] = bytes(edited)
        return out

    return _edit_stored(slot, expect_name, "exp", mutate, _rtmidi_module)


from .preset_builder import CTRL_OFFSETS, CTRL_SPECIAL  # one source for both


def set_ctrl(
    slot: str,
    expect_name: str,
    target: str,
    which: str = "footswitch",
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Assign what a CTRL switch does in a stored preset, in all 3 scenes: TAP, SCENE,
    NONE, or turning one block of the chain on and off. ``which`` is the pedal's own
    CTRL footswitch or one of the two targets of an external switch."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS
    from .preset_builder import BLOCK_TYPE

    if which not in CTRL_OFFSETS:
        raise ValueError(f"which must be one of {sorted(CTRL_OFFSETS)}")
    offset = CTRL_OFFSETS[which]
    raw = str(target).upper().strip()
    name = BLOCK_ALIASES.get(raw, raw)
    if name in CTRL_SPECIAL:
        special: str | None = name
        label = name
        type_id = 0
    else:
        try:
            block, instance_bit = resolve_block_label(raw)
        except ValueError as exc:
            raise ValueError(
                f"unknown target {target!r}; use TAP, SCENE, NONE or a block "
                f"{sorted(BLOCK_TYPE)} (add 2 for a second copy, e.g. AMP2)"
            ) from exc
        label = block + ("2" if instance_bit else "")
        type_id = BLOCK_TYPE[block] | instance_bit
        special = None
    if special is None and block == "IR":
        raise ValueError("the IR cab cannot be switched by CTRL")

    def mutate(before: dict[int, bytes]) -> dict[int, bytes]:
        out = {}
        values = set()
        for n, data in before.items():
            if special is not None:
                value = CTRL_SPECIAL[special]
            else:
                found = [
                    data[p * CHAIN_SLOT_SIZE + 1]
                    for p in range(CHAIN_SLOTS)
                    if data[p * CHAIN_SLOT_SIZE + 1] == type_id
                ]
                if len(found) != 1:
                    raise RuntimeError(f"scene {n} has {len(found)} {label} blocks; expected 1")
                value = found[0]  # the type byte, instance bits included
            values.add(value)
            if len(values) != 1:
                raise RuntimeError(f"{label} differs between scenes; expected the same block")
            edited = bytearray(data)
            edited[offset] = value
            out[n] = bytes(edited)
        return out

    return _edit_stored(slot, expect_name, "ctrl", mutate, _rtmidi_module)


def _latest_full_backup() -> tuple[list[str], dict[str, Any]]:
    """Every slot's newest copy across all full backups. backup_all is often run in
    ranges (01A-33C, 34A-66C, 67A-99C) or stops part way, so the newest file alone
    may not hold the slot that is playing."""
    folder = backup_dir(create=False)
    found = []
    import re

    for path in folder.glob("full_*.json"):
        # the stamp in the name says when it was read; OneDrive can touch mtimes
        m = re.search(r"_(\d{8}-\d{6})_(\d\d)\.json$", path.name)
        try:
            found.append((m.group(1) + m.group(2) if m else "", path.stat().st_mtime_ns, path.name))
        except OSError:
            continue
    used: list[str] = []
    slots: dict[str, Any] = {}
    for _, _, name in sorted(found, reverse=True):
        try:
            loaded = _load_backup_file(name)
        except (OSError, ValueError):
            continue
        new = {k: v for k, v in loaded.items() if k not in slots and isinstance(v, dict)}
        if new:
            slots.update(new)
            used.append(name)
    if not slots:
        raise RuntimeError("no full backup yet: run nux_pedal_backup_all first")
    return used, slots


def active_preset(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Which stored preset the pedal is playing: the edit buffer's chain and name are
    compared with the newest copy of each slot in the full backups (the edit buffer
    reply carries no slot)."""
    from .mg50_protocol import _Pedal
    from .preset_builder import CHAIN_BYTES, NAME_FIELD, NAME_OFFSET, _slot_name

    name_files, slots = _latest_full_backup()
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        buffer = pedal.read_scenes(0, edit_buffer=True)
    key = buffer[1][:CHAIN_BYTES] + buffer[1][NAME_OFFSET : NAME_OFFSET + NAME_FIELD]
    matches = []
    for label, entry in slots.items():
        hexed = (entry.get("scene_bytes") or {}).get("1") or (entry.get("scene_bytes") or {}).get(1)
        if not hexed:
            continue
        data = bytes.fromhex(hexed)
        if data[:CHAIN_BYTES] + data[NAME_OFFSET : NAME_OFFSET + NAME_FIELD] == key:
            matches.append(label)
    matches.sort(key=_index)
    return {
        "name": _slot_name(buffer[1]),
        "slot": matches[0] if matches else None,
        "same_content_in": matches,
        "compared_with": name_files,
        "note": None
        if matches
        else "edited and not saved, or changed since that backup; run nux_pedal_backup_all",
    }


def select_preset(slot: str, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Make ``slot`` the active preset, the way NUX Audio does (CC 84 = preset number - 1,
    CC 85 = letter, channel 16). Reaches every slot, 01A..99C. Saves nothing; unsaved
    edits of the preset that was playing are lost. Verified by reading the edit buffer."""
    import time

    from .backup import slot_label
    from .mg50_protocol import LIVE_LETTER_CC, LIVE_PRESET_CC, _Pedal

    index = _index(slot)
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        pedal.send_cc(LIVE_PRESET_CC, index // 3)
        pedal.send_cc(LIVE_LETTER_CC, index % 3)
        time.sleep(0.4)
        stored = pedal.read_scenes(index)
        buffer = pedal.read_scenes(0, edit_buffer=True)
    from .preset_builder import _slot_name

    return {
        "slot": slot_label(index),
        "name": _slot_name(stored[1]),
        "sent": f"BF 54 {index // 3:02X}, BF 55 {index % 3:02X}",
        "verified": buffer == stored,
    }


def _live_target(buffer: dict[int, bytes], block: str) -> tuple[str, str, int, int]:
    """(block, label, chain position, model) of a block in the edit buffer. Live CCs
    name a chain position, so the block must sit at the same position with the same
    model in all 3 scenes. A trailing "2" on the block (e.g. "AMP2") selects the
    second copy (type id | 0x20); the base label selects the first instance."""
    from .backup import CHAIN_SLOT_SIZE, CHAIN_SLOTS
    from .preset_builder import BLOCK_TYPE

    name, instance_bit = resolve_block_label(block)
    label = name + ("2" if instance_bit else "")
    type_id = BLOCK_TYPE[name] | instance_bit
    places = set()
    for n, data in buffer.items():
        found = [p for p in range(CHAIN_SLOTS) if data[p * CHAIN_SLOT_SIZE + 1] == type_id]
        if len(found) != 1:
            raise RuntimeError(f"scene {n} has {len(found)} {label} blocks; expected 1")
        places.add((found[0], data[found[0] * CHAIN_SLOT_SIZE + 2]))
    if len(places) != 1:
        raise RuntimeError(
            f"{label} differs between scenes (position or model); "
            "edit the stored preset with nux_pedal_set_params instead"
        )
    position, model = places.pop()
    if position > 10:
        # live CC64 is only verified for positions 0..10 (row A and the start of row B)
        raise RuntimeError(
            f"{label} sits at chain position {position}; live editing reaches 0..10 only, "
            "edit the stored preset with nux_pedal_set_params instead"
        )
    return name, label, position, model


def _live_change(
    before: dict[int, bytes], after: dict[int, bytes], at: int
) -> tuple[int | None, bool]:
    """(scene whose byte ``at`` changed, whether anything else changed)."""
    changed = [n for n in before if before[n][at] != after[n][at]]
    others = any(
        before[n][:at] + before[n][at + 1 :] != after[n][:at] + after[n][at + 1 :] for n in before
    )
    return (changed[0] if len(changed) == 1 else None), others or len(changed) > 1


def _live_note(
    after: dict[int, bytes], at: int, value: int, scene: int | None, others: bool, idle: str
) -> str | None:
    """None when exactly one scene's byte ``at`` became ``value`` and nothing else moved."""
    if others:
        return "other bytes changed too: check with nux_pedal_read_preset"
    if scene is None:
        return idle
    if after[scene][at] != value:
        return f"scene {scene} now holds {after[scene][at]}, not {value}: check it"
    return None


def live_set_param(
    block: str, control: str, value: int, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Turn one control of a block in the preset that is playing, in the active scene
    only, the way NUX Audio does. Nothing is saved: changing preset drops it."""
    import time

    from .backup import CHAIN_SLOT_SIZE
    from .mg50_protocol import LIVE_BLOCK_CC, LIVE_PARAM_CC, _Pedal
    from .preset_builder import _norm

    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("value must be a whole number")
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_scenes(0, edit_buffer=True)
        name, label, position, model_index = _live_target(before, block)
        at = position * CHAIN_SLOT_SIZE
        raw = list(before[1][at + 3 : at + CHAIN_SLOT_SIZE])
        model, controls = _writable_controls(name, model_index, raw)
        resolved = resolve_control_alias(name, model, str(control))
        names = [_norm(c) for c in controls]
        if _norm(resolved) not in names:
            raise ValueError(f"{name} {model}: unknown control {control!r}; known {controls}")
        i = names.index(_norm(resolved))
        if name == "IR" and i == 0:
            raise ValueError("the IR cab cannot be changed live; use nux_pedal_set_model")
        low, high = _control_range(name, model, controls[i])
        if not low <= value <= high:
            raise ValueError(f"{name} {controls[i]} takes {low}..{high}")
        pedal.send_cc(LIVE_BLOCK_CC, position)
        pedal.send_cc(LIVE_PARAM_CC + i, value)
        time.sleep(0.3)
        after = pedal.read_scenes(0, edit_buffer=True)
    scene, other_changes = _live_change(before, after, at + 3 + i)
    return {
        "block": label,
        "model": model,
        "control": controls[i],
        "value": value,
        "scene": scene,
        "before": before[scene][at + 3 + i] if scene else None,
        "saved": False,
        "note": _live_note(
            after,
            at + 3 + i,
            value,
            scene,
            other_changes,
            "no single scene changed: the control may already have that value",
        ),
    }


def live_set_block(block: str, on: bool, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Turn a block of the preset that is playing on or off, in the active scene only.
    Nothing is saved."""
    import time

    from .backup import CHAIN_SLOT_SIZE
    from .mg50_protocol import LIVE_BLOCK_CC, LIVE_ON_CC, _Pedal

    if not isinstance(on, bool):
        raise TypeError("on must be true or false")
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_scenes(0, edit_buffer=True)
        _name, label, position, _ = _live_target(before, block)
        pedal.send_cc(LIVE_BLOCK_CC, position)
        pedal.send_cc(LIVE_ON_CC, int(on))
        time.sleep(0.3)
        after = pedal.read_scenes(0, edit_buffer=True)
    at = position * CHAIN_SLOT_SIZE
    scene, other_changes = _live_change(before, after, at)
    return {
        "block": label,
        "on": on,
        "scene": scene,
        "saved": False,
        "note": _live_note(
            after,
            at,
            int(on),
            scene,
            other_changes,
            "no single scene changed: the block may already be in that state",
        ),
    }


def live_set_scene(scene: int, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Switch the pedal to scene 1, 2 or 3 of the preset that is playing (CC 93)."""
    from .mg50_protocol import LIVE_SCENE_CC, _Pedal

    if isinstance(scene, bool) or scene not in (1, 2, 3):
        raise ValueError("scene must be 1, 2 or 3")
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        pedal.send_cc(LIVE_SCENE_CC, scene - 1)
    return {"scene": scene, "sent": f"BF 5D {scene - 1:02X}"}


# ---------------------------------------------------------------- slot management


def _empty_scenes() -> dict[int, bytes]:
    """The 3 scenes of a USER'S EMPTY slot, as the reference backup holds them."""
    from .mg50_protocol import SCENE_BASE, SCENE_SIZE

    backup = _reference_backup()
    for index in range(297):
        block = backup.block(index)
        if block.empty:
            return {
                n: bytes(
                    block.data[SCENE_BASE + (n - 1) * SCENE_SIZE : SCENE_BASE + n * SCENE_SIZE]
                )
                for n in (1, 2, 3)
            }
    raise RuntimeError("the reference backup has no empty slot to copy")


def _write_checked(pedal: Any, index: int, before: dict, new: dict, action: str) -> dict:
    from .backup import slot_label
    from .preset_builder import _slot_name, _write_verified

    path = _new_backup_path(action, slot_label(index))
    after = _write_verified(pedal, index, before, new, path)
    return {
        "slot": slot_label(index),
        "name": _slot_name(after[1]),
        "backup": path.name,
        "verified": after == new,
    }


def clear_slot(slot: str, expect_name: str, _rtmidi_module: Any = None) -> dict[str, Any]:
    """Empty a slot (USER'S EMPTY). Backs up its content first and verifies."""
    from .preset_builder import EMPTY_NAME

    if expect_name == EMPTY_NAME:
        raise ValueError("the slot is already empty")
    empty = _empty_scenes()
    return _edit_stored(slot, expect_name, "clear", lambda _before: empty, _rtmidi_module)


def move_preset(
    source: str, expect_name: str, target: str, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Move a preset into an empty slot and empty its old slot. Both slots are backed up
    and verified; the old slot is only emptied once the copy verified."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal
    from .preset_builder import EMPTY_NAME, _slot_name

    src, dst = _index(source), _index(target)
    if src == dst:
        raise ValueError("source and target are the same slot")
    empty = _empty_scenes()
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        scenes = pedal.read_scenes(src)
        if _slot_name(scenes[1]) != expect_name or expect_name == EMPTY_NAME:
            raise RuntimeError(
                f"slot {slot_label(src)} holds {_slot_name(scenes[1])!r}, "
                f"not {expect_name!r}; nothing sent"
            )
        before = pedal.read_scenes(dst)
        if _slot_name(before[1]) != EMPTY_NAME:
            raise RuntimeError(
                f"slot {slot_label(dst)} is not empty (it holds {_slot_name(before[1])!r})"
            )
        copied = _write_checked(pedal, dst, before, scenes, "move")
        if not copied["verified"]:
            return {"moved": False, "copy": copied, "note": "the copy did not verify; source kept"}
        try:
            cleared = _write_checked(pedal, src, scenes, empty, "move")
        except RuntimeError as exc:
            raise RuntimeError(
                f"{exc} The copy in {slot_label(dst)} was written and verified, so the "
                f"preset is now in both {slot_label(src)} and {slot_label(dst)}."
            ) from exc
    note = None
    if not cleared["verified"]:
        note = f"{slot_label(dst)} holds the copy, but {slot_label(src)} did not read back empty"
    return {"moved": cleared["verified"], "copy": copied, "cleared": cleared, "note": note}


def swap_presets(
    slot_a: str, expect_a: str, slot_b: str, expect_b: str, _rtmidi_module: Any = None
) -> dict[str, Any]:
    """Exchange the presets of two slots. Both are backed up first and verified."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal
    from .preset_builder import _slot_name

    a, b = _index(slot_a), _index(slot_b)
    if a == b:
        raise ValueError("the two slots are the same")
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        scenes_a, scenes_b = pedal.read_scenes(a), pedal.read_scenes(b)
        for index, scenes, expect in ((a, scenes_a, expect_a), (b, scenes_b, expect_b)):
            if _slot_name(scenes[1]) != expect:
                raise RuntimeError(
                    f"slot {slot_label(index)} holds {_slot_name(scenes[1])!r}, "
                    f"not {expect!r}; nothing sent"
                )
        first = _write_checked(pedal, a, scenes_a, scenes_b, "swap")
        if not first["verified"]:
            return {"swapped": False, "a": first, "note": f"{slot_label(b)} was not touched"}
        lost = (
            f"{slot_label(a)} already holds {expect_b!r}; its old preset {expect_a!r} is "
            f"saved in {first['backup']} (restore it with nux_pedal_restore_slot)."
        )
        try:
            second = _write_checked(pedal, b, scenes_b, scenes_a, "swap")
        except RuntimeError as exc:
            raise RuntimeError(f"{exc} {lost}") from exc
    note = None if second["verified"] else f"{slot_label(b)} did not verify; {lost}"
    return {"swapped": second["verified"], "a": first, "b": second, "note": note}


MAX_SETLIST = 30


def arrange_setlist(
    presets: list[dict[str, str]],
    start: str,
    dry_run: bool = True,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Put ``presets`` ([{"slot", "name"}, ...], in song order) into consecutive slots
    from ``start``. Presets already in that range are not lost: each one moves into a
    slot that a setlist preset left. With ``dry_run`` only reads and returns the plan.
    Every slot is backed up before it is written and read back after."""
    from .backup import slot_label
    from .mg50_protocol import _Pedal
    from .preset_builder import EMPTY_NAME, _slot_name

    if not isinstance(presets, list) or not 0 < len(presets) <= MAX_SETLIST:
        raise ValueError(f"give 1..{MAX_SETLIST} presets as [{{'slot', 'name'}}, ...]")
    sources = []
    for item in presets:
        if not isinstance(item, dict) or "slot" not in item or "name" not in item:
            raise ValueError('each preset needs "slot" and "name"')
        sources.append(_index(item["slot"]))
    if len(set(sources)) != len(sources):
        raise ValueError("a slot appears twice in the setlist")
    first = _index(start)
    targets = list(range(first, first + len(sources)))
    if targets[-1] > 296:
        raise ValueError(f"{len(sources)} presets from {start} go past 99C")
    final = dict(zip(targets, sources, strict=True))  # slot -> slot whose preset lands there
    displaced = [t for t in targets if t not in sources]
    freed = [s for s in sources if s not in targets]
    final.update(zip(freed, displaced, strict=True))
    touched = sorted(final)
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        current = {i: pedal.read_scenes(i) for i in touched}
        for item, index in zip(presets, sources, strict=True):
            name = _slot_name(current[index][1])
            if name != item["name"] or name == EMPTY_NAME:
                raise RuntimeError(
                    f"slot {slot_label(index)} holds {name!r}, not {item['name']!r}; nothing sent"
                )
        plan = [
            {
                "slot": slot_label(i),
                "now": _slot_name(current[i][1]),
                "gets": _slot_name(current[final[i]][1]),
                "from": slot_label(final[i]),
            }
            for i in touched
            if final[i] != i and current[final[i]] != current[i]
        ]
        if dry_run:
            return {"dry_run": True, "writes": len(plan), "plan": plan}
        done = []
        for step in plan:
            index = _index(step["slot"])
            try:
                result = _write_checked(
                    pedal, index, current[index], current[_index(step["from"])], "setlist"
                )
            except RuntimeError as exc:
                raise RuntimeError(
                    f"{exc} Already written: {[d['slot'] for d in done]}. Every slot's old "
                    "preset is in its setlist_ backup (nux_pedal_restore_slot)."
                ) from exc
            done.append(result)
            if not result["verified"]:
                return {
                    "arranged": False,
                    "done": done,
                    "note": f"{step['slot']} did not verify; stopped. Old presets are in "
                    "the setlist_ backups.",
                }
    return {"arranged": True, "writes": len(done), "done": done}


# ---------------------------------------------------------------- readable export

CTRL_NAMES = {15: None, 16: "TAP", 17: "SCENE"}


def _assignments(scene: bytes) -> dict[str, Any]:
    """EXP and CTRL of a scene, by name."""
    from .backup import BLOCK_TYPES, TYPE_MASK
    from .preset_builder import EXP_OFFSET

    def block_name(type_byte: int) -> str:
        name = BLOCK_TYPES.get(type_byte & TYPE_MASK)
        return BLOCK_ALIASES.get(name, name) if name else f"type {type_byte}"

    def target(value: int) -> str | None:
        return CTRL_NAMES[value] if value in CTRL_NAMES else block_name(value)

    exp = None
    t, model, control = scene[EXP_OFFSET : EXP_OFFSET + 3]
    if t not in (0, 15):
        block = block_name(t)
        name, controls = _controls(block, model, [])
        if block == "IR":
            name = ""  # the EXP field holds no cab; _controls would show "#-1"
        if name.startswith("IMG "):
            controls = ()  # not verified which index the pedal means here
        label = controls[control] if control < len(controls) else control
        exp = " ".join(str(x) for x in (block, name, label) if x != "")
    return {
        "exp": exp,
        "ctrl": target(scene[CTRL_OFFSETS["footswitch"]]),
        "ctrl_external": [
            x
            for x in (
                target(scene[CTRL_OFFSETS["external1"]]),
                target(scene[CTRL_OFFSETS["external2"]]),
            )
            if x
        ],
    }


def _readable_preset(index: int, scenes: dict[int, bytes]) -> dict[str, Any]:
    from .backup import slot_label
    from .mg50_protocol import _describe_scenes
    from .preset_builder import _slot_name, preset_volume_level

    described = _describe_scenes(index, scenes)
    warnings: list[str] = []
    for chain in described["chain"].values():
        for item in readable_chain(chain):
            note = item.get("warning")
            if note and note not in warnings:
                warnings.append(note)
    return {
        "slot": slot_label(index),
        "name": _slot_name(scenes[1]),
        "preset_volume_db": {str(n): preset_volume_level(scenes[n][342]) for n in (1, 2, 3)},
        "scenes": {n: readable_chain(chain) for n, chain in described["chain"].items()},
        **({"warnings": warnings} if warnings else {}),
        **_assignments(scenes[1]),
    }


def _preset_markdown(p: dict[str, Any]) -> str:
    lines = [f"# {p['slot']} {p['name']}", ""]
    lines.append(f"CTRL: {p['ctrl'] or 'nada'}. EXP: {p['exp'] or 'nada'}.")
    if p["ctrl_external"]:
        lines.append(f"CTRL externo: {', '.join(p['ctrl_external'])}.")
    for warning in p.get("warnings") or []:
        lines.append(f"Aviso: {warning}")
    for n, chain in p["scenes"].items():
        lines += ["", f"## Escena {n}", ""]
        volume = (p.get("preset_volume_db") or {}).get(str(n))
        if volume is not None:
            lines += [f"- Volumen del preset: {volume:+d} dB", ""]
        for b in chain:
            values = ", ".join(f"{k} {v}" for k, v in b.get("params", {}).items())
            raw = b.get("params_raw")
            if raw and not values:
                values = "bytes " + " ".join(str(x) for x in raw)
            state = "on" if b["on"] else "off"
            lines.append(f"- {b['block']} {b['model']} ({state}): {values}")
    return "\n".join(lines) + "\n"


def export_presets(
    first: str = "51A", last: str = "99C", backup_file: str | None = None
) -> dict[str, Any]:
    """Write every used preset from ``first`` to ``last`` as Markdown and JSON, from a
    backup file (default: the newest copy of each slot in the full backups). Reads
    files only; nothing is sent to the pedal."""
    import re

    from .preset_builder import EMPTY_NAME

    start, end = _index(first), _index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    if backup_file:
        slots, sources = _load_backup_file(backup_file), [backup_file]
    else:
        sources, slots = _latest_full_backup()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = backup_dir()
    folder = next(
        (f for f in (base / f"export_{stamp}_{n:02d}" for n in range(1, 100)) if not f.exists()),
        None,
    )
    if folder is None:
        raise RuntimeError(f"no free export folder name in {base}")
    folder.mkdir()
    written = []
    everything = []
    for label in sorted(slots, key=_index):
        index = _index(label)
        if not start <= index <= end or not isinstance(slots[label], dict):
            continue
        hexed = slots[label].get("scene_bytes") or {}
        scenes = {n: bytes.fromhex(str(hexed.get(str(n)) or hexed.get(n) or "")) for n in (1, 2, 3)}
        if any(len(s) != 343 for s in scenes.values()):
            continue
        preset = _readable_preset(index, scenes)
        if preset["name"] == EMPTY_NAME:
            continue
        safe = re.sub(r"[^A-Za-z0-9]+", "_", preset["name"]).strip("_") or "preset"
        (folder / f"{preset['slot']}_{safe}.md").write_text(_preset_markdown(preset), "utf-8")
        everything.append(preset)
        written.append(f"{preset['slot']} {preset['name']}")
    (folder / "presets.json").write_text(
        json.dumps(everything, ensure_ascii=False, indent=1), "utf-8"
    )
    index_md = ["# Presets", "", f"Exportado {stamp} desde {', '.join(sources)}.", ""]
    index_md += [f"- {line}" for line in written]
    (folder / "README.md").write_text("\n".join(index_md) + "\n", "utf-8")
    return {"folder": str(folder), "presets": len(written), "from": sources}


def backup_and_compare(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Full backup of 01A..99C, then compare it with the previous complete full backup:
    which slots changed since then."""
    folder = backup_dir(create=False)

    def complete(path: Path) -> bool:
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("complete") is True
        except (OSError, ValueError, AttributeError):
            return False

    previous = (
        sorted(
            (p for p in folder.glob("full_01A-99C_*.json") if p.is_file() and complete(p)),
            key=lambda p: p.stat().st_mtime_ns,
        )
        if folder.exists()
        else []
    )
    result = backup_all(_rtmidi_module=_rtmidi_module)
    previous = [p for p in previous if p.name != result["file"]]
    if not previous:
        return {**result, "compared_with": None, "changed": []}
    try:
        diff = diff_backups(previous[-1].name, result["file"])
    except ValueError as exc:
        return {**result, "compared_with": previous[-1].name, "changed": None,
                "compare_error": str(exc)}  # fmt: skip
    return {**result, "compared_with": previous[-1].name, "changed": diff["changed"]}


# ---------------------------------------------------------------- global settings

GLOBAL_SETTINGS = {
    # name: (CC, first value sent, highest setting)
    "phones_volume": (7, 0, 100),
    "output_volume": (8, 0, 100),
    "xlr_volume": (9, 0, 100),
    "loop_volume": (11, 0, 100),
    "input_trim": (6, 0, 5),
    "lcd_brightness": (6, 20, 10),
    "footswitch_brightness": (6, 31, 4),
}
# Fixed-value commands from the same official MIDI list (manual page 10). Each one is a
# one-shot trigger/toggle. The output mutes can be read back from the 14/00 record (see
# the live viewer); the rest have no verified state readback.
GLOBAL_COMMANDS = {
    "tuner": (6, 37),
    "bluetooth": (6, 36),
    "mute_phones": (6, 40),
    "mute_output": (6, 41),
    "mute_xlr": (6, 42),
    "comp1_on": (14, 2),
}

# Sent on channel 1. The protocol was verified with the 14/00 readback in the live
# viewer (docs/PROTOCOL-MG50LI.md); set_global itself only rereads the mutes.
CHANNEL_1_SETTINGS = {
    "input_trim",
    "lcd_brightness",
    "footswitch_brightness",
    "phones_volume",
    "output_volume",
    "xlr_volume",
    "mute_phones",
    "mute_output",
    "mute_xlr",
}
# Byte of each output mute in the unpacked 14/00 record: 0 audio on, 1 muted.
MUTE_INDEX = {"mute_phones": 21, "mute_output": 23, "mute_xlr": 25}


def _set_mute(pedal: Any, setting: str, code: int, wanted: int | None) -> dict:
    """Read the mute, toggle it at most once, and read it back for about a second (one
    slow read can take up to the pedal timeout). Never resend the toggle."""
    import time

    i = MUTE_INDEX[setting]
    try:
        before = pedal.read_settings()
    except TimeoutError as exc:
        raise TimeoutError(f"{exc}: mute state unknown, nothing sent") from exc
    if len(before) != 59 or max(before[j] for j in MUTE_INDEX.values()) > 1:
        raise RuntimeError("unexpected settings record: mute state unknown, nothing sent")
    result = {"setting": setting, "value": wanted, "muted_before": bool(before[i])}
    if wanted is not None and before[i] == wanted:
        return {**result, "sent": None, "muted": bool(before[i]), "note": "already set"}
    pedal.toggle_console_mute(code)
    muted = None
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        try:
            after = pedal.read_settings()
        except TimeoutError:
            break
        if len(after) == 59 and after[i] != before[i] and after[i] <= 1:
            muted = bool(after[i])
            break
        time.sleep(0.05)
    note = "toggled once on channel 1 and read back"
    if muted is None:
        note = "toggled once on channel 1; readback did not confirm it: check the pedal"
    return {**result, "sent": f"B0 06 {code:02X}", "muted": muted, "note": note}


def set_global(setting: str, value: int | None = None, _rtmidi_module: Any = None) -> dict:
    """Change a global setting with the CCs of NUX Audio's official MIDI list, or
    send a fixed command such as tuner, Bluetooth, the output mutes or COMP1 on (no
    value). Input trim, brightness, the PHONES/OUTPUT/XLR volumes and their mutes go on
    channel 1, as verified with the live viewer; the rest go on channel 16 and are not
    verified on the pedal. A mute takes 1 (muted), 0 (audio on) or no value (toggle):
    it reads the mute first, sends at most one toggle and reads it back. The other
    settings only report the bytes sent. Verify on the pedal."""
    from .mg50_protocol import _Pedal

    if setting == "tuner":
        if value is not None:
            raise ValueError(
                "tuner takes no value: it only toggles, and the pedal cannot report "
                "whether it is on, so it cannot be set to on or off"
            )
        cc, sent = 6, 37
    elif setting in MUTE_INDEX:
        if value is not None and (isinstance(value, bool) or value not in (0, 1)):
            raise ValueError(f"{setting} takes 1 (muted), 0 (audio on) or no value (toggle)")
        cc, sent = GLOBAL_COMMANDS[setting]
    elif setting in GLOBAL_COMMANDS:
        if value is not None:
            raise ValueError(
                f"{setting} takes no value: it sends one fixed command of the official "
                "MIDI list, and the pedal cannot report its state"
            )
        cc, sent = GLOBAL_COMMANDS[setting]
    elif setting in GLOBAL_SETTINGS:
        cc, first, highest = GLOBAL_SETTINGS[setting]
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= highest:
            raise ValueError(f"{setting} takes a whole number 0..{highest}")
        sent = first + value
    else:
        raise ValueError(
            f"unknown setting {setting!r}; known {sorted([*GLOBAL_SETTINGS, *GLOBAL_COMMANDS])}"
        )
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        if setting in CHANNEL_1_SETTINGS:
            if setting == "input_trim":
                pedal.select_input_trim(sent)
            elif setting in {"lcd_brightness", "footswitch_brightness"}:
                pedal.send_brightness(sent)
            elif setting in MUTE_INDEX:
                return _set_mute(pedal, setting, sent, value)
            else:
                pedal.send_console_level(cc, sent)
            return {
                "setting": setting,
                "value": value,
                "sent": f"B0 {cc:02X} {sent:02X}",
                "note": "sent on channel 1; check the pedal or live viewer for confirmation",
            }
        pedal.send_cc(cc, sent)
    return {
        "setting": setting,
        "value": value,
        "sent": f"BF {cc:02X} {sent:02X}",
        "note": "sent on channel 16, not verified on the pedal: check its screen",
    }


def list_user_irs(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Read the names of the 60 user IR slots (U61..U120)."""
    from .user_ir import USER_SLOTS, IrPedal, slot_label

    _check_ports()
    slots = []
    with IrPedal(_rtmidi_module=_rtmidi_module) as pedal:
        for slot in range(USER_SLOTS):
            record = pedal.read_name(slot)
            slots.append({"slot": slot_label(slot), **record})
    loaded = [s for s in slots if s["loaded"]]
    return {
        "loaded": loaded,
        "empty": [s["slot"] for s in slots if not s["loaded"]],
        "note": "in NUX Audio and on the pedal these are the IR models U61..U120",
    }


def list_user_amps(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Read the names of the 30 user amp slots (USER AMP 01..USER AMP 30). Read-only:
    only the 32-byte name of each 128-byte record is decoded."""
    from .user_amp import USER_AMP_SLOTS, UserAmpPedal

    _check_ports()
    amps = []
    with UserAmpPedal(_rtmidi_module=_rtmidi_module) as pedal:
        for slot in range(USER_AMP_SLOTS):
            record = pedal.read_name(slot)
            amps.append({"slot": slot + 1, **record})
    return {
        "amps": amps,
        "note": "read-only: only the name of each user amp is decoded; the 96 remaining "
        "record bytes are parameters and are not interpreted, and slots are not mapped "
        "to amp models",
    }


def load_user_ir(
    wav_path: str,
    slot: str,
    name: str,
    expect_name: str | None = None,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Load a 48 kHz WAV into a user IR slot. An empty slot needs no expect_name; a slot
    that holds an IR is replaced only when expect_name equals its current name. The old
    impulse cannot be read back over MIDI, so only its name is saved before writing."""
    from .user_ir import IrPedal, check_name, impulse_from_wav, slot_label, user_slot

    index = user_slot(slot)
    name = check_name(name)
    path = Path(wav_path).expanduser()
    if not path.is_file():
        raise ValueError(f"WAV not found: {path}")
    impulse, info = impulse_from_wav(path)
    _check_ports()
    label = slot_label(index)
    with IrPedal(write_slot=index, _rtmidi_module=_rtmidi_module) as pedal:
        before = pedal.read_name(index)
        if before["loaded"] and before["name"] != expect_name:
            raise ValueError(
                f"{label} already holds {before['name']!r}; pass expect_name with that "
                "name to replace it"
            )
        folder = backup_dir()
        stamp = time.strftime("%Y%m%d-%H%M%S")
        content = json.dumps(
            {"slot": label, "before": before, "wav": str(path), "name": name, **info},
            indent=2,
        )
        for n in range(1, 100):
            record = folder / f"ir_{label}_{stamp}_{n:02d}.json"
            try:
                with record.open("x", encoding="utf-8") as fh:  # never reuse a record
                    fh.write(content)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError(f"no free record name in {folder}")
        try:
            pedal.upload(index, impulse, name)
        except Exception as exc:
            closed = "the upload frame was closed"
            try:  # close the upload frame so the pedal does not wait for more chunks
                pedal.end_upload()
            except Exception as end_exc:  # noqa: BLE001 - reported in the message below
                closed = f"closing the upload frame failed too ({end_exc})"
            raise RuntimeError(
                f"{exc}; {closed}. {label} may hold a partial IR: load it again before using it "
                f"(its previous name is in {record.name})"
            ) from exc
        after = pedal.read_name(index)
    verified = after == {"loaded": True, "name": name}
    return {
        "slot": label,
        "name": name,
        "replaced": before["name"],
        "verified": verified,
        "record": record.name,
        "wav": info,
        "preset_model_number": 60 + index,
        "note": (
            f"pick it in a preset's IR block as {label}; the impulse itself cannot be "
            "read back, only its name"
        )
        if verified
        else f"{label} does not show the new name after the upload; check it, or load it again",
    }
