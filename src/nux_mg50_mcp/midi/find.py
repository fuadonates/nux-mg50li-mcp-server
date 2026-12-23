"""Search the stored presets in the full backups: by free text, block, model, on/off
state, scene and/or slot range. Reads files only; never touches the pedal."""

from __future__ import annotations

from typing import Any


def _block_list(scene_chain: dict[int, list[dict[str, Any]]], scene: int | None) -> list[dict]:
    out = []
    for number, chain in scene_chain.items():
        if scene is not None and number != scene:
            continue
        for item in chain:
            out.append({"scene": number, **item})
    return out


def find_presets(
    query: str | None = None,
    block: str | None = None,
    model: str | None = None,
    on: bool | None = None,
    scene: int | None = None,
    slots: list[str] | None = None,
    backup_file: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Find used presets of the newest full backups (or ``backup_file``, a name in
    NUX_BACKUP_DIR) whose name, slot or blocks match. ``query`` matches slot, name,
    CTRL/EXP and every block name and model (case-insensitive substring). ``block``
    (NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, S/R, WAH, MOD, PL, DIV, MIX), ``model``
    (substring, e.g. "Muff", "Tape Echo", "U61") and ``on``/``scene`` filter the
    blocks; a block filter needs at least one block of that preset (in ``scene`` if
    given) that satisfies them. ``slots`` accepts labels or ranges like 83A-99C.
    Returns the matching presets (up to ``limit``) with their matched blocks and params."""
    from .backup import slot_index
    from .leveling import expand_slots
    from .pedal_tools import (
        BLOCK_ALIASES,
        _latest_full_backup,
        _load_backup_file,
        _readable_preset,
    )
    from .preset_builder import BLOCK_TYPE, EMPTY_NAME

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    if scene is not None and (isinstance(scene, bool) or scene not in (1, 2, 3)):
        raise ValueError("scene must be 1, 2 or 3")
    if on is not None and not isinstance(on, bool):
        raise ValueError("on must be true or false")
    text = str(query).strip().casefold() if query is not None else ""
    block_name = None
    if block is not None:
        block_name = str(block).strip().upper()
        block_name = BLOCK_ALIASES.get(block_name, block_name)
        if block_name not in BLOCK_TYPE:
            raise ValueError(f"unknown block {block!r}; known: {', '.join(sorted(BLOCK_TYPE))}")
    model_text = str(model).strip().casefold() if model is not None else ""
    if not (text or block_name or model_text or on is not None):
        raise ValueError("give at least one of query, block, model or on")
    wanted: set[str] | None = None
    if slots is not None:
        labels = expand_slots(slots)
        if not labels:
            raise ValueError("slots must be a non-empty list, or omitted")
        wanted = set(labels)
    if backup_file:
        sources, saved = [backup_file], _load_backup_file(backup_file)
    else:
        sources, saved = _latest_full_backup()
    block_filters = block_name is not None or bool(model_text) or on is not None
    results: list[dict[str, Any]] = []
    checked = 0
    unreadable: list[str] = []

    def _order(slot: Any) -> int:
        try:
            return slot_index(slot) if isinstance(slot, str) else 999
        except ValueError:
            return 999

    for label in sorted(saved, key=_order):
        if not isinstance(label, str):
            continue
        if wanted is not None and label not in wanted:
            continue
        entry = saved[label]
        if not isinstance(entry, dict):
            unreadable.append(label)
            continue
        try:
            scenes = {int(n): bytes.fromhex(h) for n, h in entry["scene_bytes"].items()}
            preset = _readable_preset(slot_index(label), scenes)
        except (KeyError, ValueError, TypeError, AttributeError):
            unreadable.append(label)
            continue
        if not preset["name"] or preset["name"] == EMPTY_NAME:
            continue
        checked += 1
        blocks = _block_list(preset["scenes"], scene)
        matching = [
            b
            for b in blocks
            if (block_name is None or b["block"] == block_name)
            and (not model_text or model_text in str(b["model"]).casefold())
            and (on is None or bool(b["on"]) is on)
        ]
        if block_filters and not matching:
            continue
        if text:
            names = [
                preset["slot"],
                preset["name"],
                str(preset.get("ctrl") or ""),
                str(preset.get("exp") or ""),
                *preset.get("ctrl_external", []),
                *(f"{b['block']} {b['model']}" for b in blocks),
            ]
            if text not in " ".join(names).casefold():
                continue
        if block_filters:
            matched = matching
        else:
            matched = [b for b in blocks if text in f"{b['block']} {b['model']}".casefold()]
        results.append(
            {
                "slot": preset["slot"],
                "name": preset["name"],
                "ctrl": preset.get("ctrl"),
                "exp": preset.get("exp"),
                "matched_blocks": matched,
            }
        )
    total = len(results)
    shown = results[:limit]
    return {
        "filters": {
            "query": text or None,
            "block": block_name,
            "model": model_text or None,
            "on": on,
            "scene": scene,
            "slots": sorted(wanted) if wanted is not None else None,
        },
        "sources": sources,
        "checked": checked,
        "total": total,
        "returned": len(shown),
        "truncated": total > len(shown),
        "unreadable": unreadable,
        "presets": shown,
        "note": "read from the newest full backups; run nux_pedal_backup_compare first "
        "for fresh data",
    }
