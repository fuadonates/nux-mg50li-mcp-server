"""Restore the stored presets from a full backup JSON, e.g. after a firmware update or
a factory reset. dry_run=True (default) only reads the pedal and reports the plan.
dry_run=False writes every slot that differs from the backup: what the slot holds now
is saved first and each write is verified by reading it back. Slots that already match
and slots that are empty or missing in the backup are left alone. User IRs and global
settings cannot be read back over MIDI, so they are not in these backups and are only
reported as not restored.
"""

from __future__ import annotations

from typing import Any

NOT_RESTORED = {
    "user_irs": "A JSON backup does not hold user IR impulses: MIDI can only read their names "
    "(the backup stores the name, not the WAV), so the impulse cannot be backed up or "
    "restored over MIDI: reload the WAVs from irs/cargados with nux_pedal_load_user_ir or "
    "NUX Audio; the NUX Audio .mg50AllPreset export from the firmware prep does include them.",
    "global_settings": "Global settings are not readable over MIDI and are not in the "
    "backup: set them again (see the LEEME and the NUX Audio export from the firmware prep).",
}


def _indices(slots: list[str] | None, first: str, last: str) -> list[int]:
    from . import pedal_tools

    if slots is not None:
        if not slots:
            raise ValueError("slots must be a non-empty list, or omitted to use the range")
        out: list[int] = []
        for slot in slots:
            index = pedal_tools._index(slot)
            if index not in out:
                out.append(index)
        return out
    start, end = pedal_tools._index(first), pedal_tools._index(last)
    if start > end:
        raise ValueError(f"{first} comes after {last}")
    return list(range(start, end + 1))


def _targets(
    backup_slots: dict[str, Any], indices: list[int]
) -> tuple[list[dict[str, Any]], list[str]]:
    from .backup import slot_label
    from .mg50_protocol import SCENE_SIZE
    from .preset_builder import EMPTY_NAME, _slot_name

    targets: list[dict[str, Any]] = []
    skipped: list[str] = []
    for index in indices:
        label = slot_label(index)
        entry = backup_slots.get(label)
        if not isinstance(entry, dict):
            skipped.append(f"{label}: not in the backup")
            continue
        try:
            scenes = {int(n): bytes.fromhex(h) for n, h in entry["scene_bytes"].items()}
        except (KeyError, AttributeError, TypeError, ValueError):
            skipped.append(f"{label}: unreadable scene_bytes in the backup")
            continue
        if sorted(scenes) != [1, 2, 3] or any(len(d) != SCENE_SIZE for d in scenes.values()):
            skipped.append(f"{label}: the backup does not hold 3 scenes of {SCENE_SIZE} bytes")
            continue
        name = _slot_name(scenes[1])
        if name == EMPTY_NAME or entry.get("name") == EMPTY_NAME:
            skipped.append(f"{label}: empty in the backup")
            continue
        targets.append({"index": index, "slot": label, "name": name, "scenes": scenes})
    return targets, skipped


def restore_all(
    backup_file: str,
    slots: list[str] | None = None,
    first: str = "01A",
    last: str = "99C",
    dry_run: bool = True,
    _rtmidi_module: Any = None,
) -> dict[str, Any]:
    """Plan (dry_run=True) or perform (dry_run=False) restoring the used presets of
    ``backup_file`` (a file name in NUX_BACKUP_DIR) into the pedal. See module docstring."""
    from .mg50_protocol import _Pedal
    from .pedal_tools import _check_ports, _load_backup_file, _new_backup_path
    from .preset_builder import _slot_name, _write_verified

    indices = _indices(slots, first, last)
    saved = _load_backup_file(backup_file)
    targets, skipped = _targets(saved, indices)
    result: dict[str, Any] = {
        "backup": backup_file,
        "dry_run": dry_run,
        "skipped": skipped,
        "not_restored": NOT_RESTORED,
    }
    if not targets:
        return result | {
            "status": "nothing_to_do",
            "counts": {"to_restore": 0, "restored": 0, "unchanged": 0, "skipped": len(skipped)},
            "to_restore": [],
            "restored": [],
            "unchanged": [],
            "note": "the backup holds no used presets in the requested slots; nothing was written",
        }
    _check_ports()
    with _Pedal(_rtmidi_module=_rtmidi_module) as pedal:
        current = {t["index"]: pedal.read_scenes(t["index"]) for t in targets}
        diffs = [
            {
                "slot": t["slot"],
                "name": t["name"],
                "current_name": _slot_name(current[t["index"]][1]),
                "changed_scenes": [
                    n for n in (1, 2, 3) if current[t["index"]][n] != t["scenes"][n]
                ],
            }
            for t in targets
            if current[t["index"]] != t["scenes"]
        ]
        unchanged = [t["slot"] for t in targets if current[t["index"]] == t["scenes"]]
        if dry_run:
            return result | {
                "status": "plan",
                "to_restore": diffs,
                "unchanged": unchanged,
                "counts": {
                    "to_restore": len(diffs),
                    "unchanged": len(unchanged),
                    "skipped": len(skipped),
                },
                "note": "dry_run: nothing was written. Show this plan to the user and call "
                "again with dry_run=False only after their explicit OK.",
            }
        restored: list[dict[str, Any]] = []
        failed = None
        for target in targets:
            index, label = target["index"], target["slot"]
            before = pedal.read_scenes(index)
            if before == target["scenes"]:
                if label not in unchanged:
                    unchanged.append(label)
                continue
            path = _new_backup_path("restoreall", label)
            try:
                after = _write_verified(pedal, index, before, target["scenes"], path)
            except (RuntimeError, OSError) as exc:
                failed = {"slot": label, "error": str(exc), "previous_saved_in": path.name}
                break
            if after != target["scenes"]:
                failed = {
                    "slot": label,
                    "error": "read back after the write does not match the backup",
                    "previous_saved_in": path.name,
                }
                break
            restored.append(
                {
                    "slot": label,
                    "name": target["name"],
                    "verified": True,
                    "previous_saved_in": path.name,
                    "previous_name": _slot_name(before[1]),
                    "changed_scenes": [n for n in (1, 2, 3) if before[n] != target["scenes"][n]],
                }
            )
        return result | {
            "status": "stopped" if failed else ("restored" if restored else "nothing_to_do"),
            "restored": restored,
            "failed": failed,
            "unchanged": unchanged,
            "counts": {
                "restored": len(restored),
                "unchanged": len(unchanged),
                "skipped": len(skipped),
            },
            "note": (
                f"stopped at {failed['slot']} after restoring {len(restored)} slot(s): fix "
                "the error and run restore-all again; slots that already match are skipped"
                if failed
                else "done: every differing slot was restored, backed up first and verified; "
                "run again to confirm nothing is left to restore"
            ),
        }
