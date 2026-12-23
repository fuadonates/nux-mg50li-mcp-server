"""Read-only decoder for NUX Audio ``.mg50AllPreset`` backups.

Layout observed on a real MG-50Li backup (firmware 1.1.1, presetV 3):

* ASCII magic ``NUXGeneralData`` at the start, then a header with metadata.
* 297 fixed-size preset blocks (99 banks x A/B/C) of 1169 bytes, each tagged
  ``PRE_E``. Unused slots carry the name ``USER'S EMPTY``.

Decoded: names, slot positions, and per scene the signal chain (16 positions of
18 bytes: on/off, block type, model, controls), the amp model and amp controls
(see docs/PRESET-MAP.md for the evidence). Everything else stays raw;
``diff_steps`` exists to map more from evidence. Nothing here writes to the pedal or
modifies the backup.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..device_catalog import BLOCK_ALIASES, BLOCK_TYPES, PROBABLE_BLOCKS, block_mapping_note

MAGIC = b"NUXGeneralData"
BLOCK_TAG = b"PRE_E"
BLOCK_SIZE = 1169
EXPECTED_BLOCKS = 297
EMPTY_NAME = "USER'S EMPTY"
NAME_OFFSET = 398  # verified on a real backup; repeated at +343 per scene (741, 1084)
NAME_MAX = 32
SCENE_STRIDE = 343  # each of the 3 scenes is a full copy, 343 bytes apart
# Offsets inside a scene, verified with one-change-per-step backups (docs/PRESET-MAP.md).
# The chain is 16 positions of 18 bytes from offset 80: [on/off, block type, model,
# 15 control bytes]. Position order is the chain order NUX Audio draws, so a block
# type can sit at any position; find blocks by type, never by a fixed offset.
CHAIN_OFFSET = 80
CHAIN_SLOT_SIZE = 18
CHAIN_SLOTS = 16  # row A = positions 0..7, 8 never used, row B = 9..15 (factory presets)
ROW_A_SLOTS = 8
CHAIN_PARAMS = 15
AMP_PARAM_COUNT = 8  # raw bytes shown when the model's control list is unknown
VERIFIED_SCENES = (1, 2, 3)
# BLOCK_TYPES is the unified table in device_catalog (re-exported here for callers).
# The low 5 bits are the block type; higher bits look like an instance number
# (36 = 0x20 | 4 holds amp-shaped data, 37 = 0x20 | 5 IR-shaped data, and 36 shares a
# scene with 4 in factory presets). 13 = DIV and 14 = MIX (parallel routing) were
# confirmed by REAMP in 89C on 2026-12-13. 10 = WAH and 12 = P.L are probable mappings
# (data shape + manual); they are read with a warning until confirmed in NUX Audio.
AMP_TYPE = 4
DLY_TYPE = 7
TYPE_MASK = 0x1F
VERIFIED_PRESET_VERSION = 3
# NUX Audio amp list order 1..28 (firmware 1.1.1); 29+ are the DeepImage amps (IMAGE_AMP_ORDER).
AMP_ORDER = (
    "Jazz Clean", "Deluxe Rvb", "Bassmate", "Tweedy", "Twin Rvb", "Hiwire",
    "Cali Crunch", "Class A15", "Class A30", "Plexi 100W", "Plexi 45", "Brit 800",
    "1987 X 50W", "SLO 100", "Fireman HBE", "Dual Rect", "Die VH4", "Vib King",
    "Budda", "Mr.Z38", "Princetone", "Brit Blues", "Match D30", "Brit 2000",
    "Uber Higain", "Vivo", "Lionstar", "Stageman",
)  # fmt: skip
# DeepImage amps, model index 28..71, in the order of the manual's parameter table
# (V1.0.8, "AMP / DEEPIMAGE"). Checked against factory preset names: 60 is used by
# "LT Astoria" (Mars Asto 50 HG), 63 by "LT Doomor" (Ora Dual Dark CHB), 68 by the bass
# preset "Lo Octo" (AMG SVT Pro Bass). Bytes: 0 gain, 1 volume, 2 and 3 unknown (50 in
# every factory preset), then the tone controls from byte 4.
IMAGE_AMP_ORDER = (
    "Deluxe Rvb", "Class A30", "Fireman HBE", "PV 5150", "Blues Jr Ltd", "Super Cham Cln",
    "Super Cham Lead", "Twin Custom15", "Hot Road Dlx Nor", "Hot Road Dlx Drive",
    "Mars JV410 Cln", "Mars JV410 Crunch", "Match DC30", "MB Triple Rect Raw",
    "MB Triple Rect Vintage", "MB Triple Rect Modern", "MB Cali 50 Nor", "Ora Rock 50th Lead",
    "TK Fal Rhythm", "TK Fal Lead", "TK Gal60 Rhythm", "TK Gal60 Lead", "T-R Exo15",
    "T-R GMaster50 Cln", "T-R GMaster50 Lead", "T-R DraganLtd OD", "T-R Studio Plus Cln",
    "Claymore MkIII Cln", "Claymore MkIII Juicy", "Claymore MkIII Crush", "Deezl VH4 HG",
    "Mars VS 8100 HG", "Mars Asto 50 HG", "MB RA-100 HG", "Ora Dual Dark CHA",
    "Ora Dual Dark CHB", "Randl Satan HG", "Randl Satan HG Fat", "Riv Knuckle Tre&Tre",
    "AGL DB700 Bass", "AMG SVT Pro Bass", "MB Walk Bass", "XTC Blue", "XTC Red",
)  # fmt: skip
IMAGE_PREFIX = "IMG "  # "IMG Deluxe Rvb" is not the modeling "Deluxe Rvb"


def amp_model_name(model_index: int) -> str | None:
    """Name of a stored AMP model byte: a modeling amp, "IMG <name>" for a DeepImage
    amp, or None when unknown (user .image / NAM amps are not mapped)."""
    if 0 <= model_index < len(AMP_ORDER):
        return AMP_ORDER[model_index]
    image = model_index - len(AMP_ORDER)
    if 0 <= image < len(IMAGE_AMP_ORDER):
        return IMAGE_PREFIX + IMAGE_AMP_ORDER[image]
    return None


def image_amp_controls(name: str) -> tuple[str, ...]:
    """Control names in byte order for an "IMG ..." amp (reading only)."""
    from ..device_catalog import CATALOG

    model = name.removeprefix(IMAGE_PREFIX)
    controls = list(CATALOG["AMP_IMAGE"]["models"].get(model) or ())
    # PV 5150 bytes do not line up with the manual; the catalog gives XTC Blue/Red three
    # controls the manual does not list. Name only gain and volume for those.
    if model in {"PV 5150", "XTC Blue", "XTC Red"} or controls[:2] != ["gain", "volume"]:
        return ("gain", "volume")
    return ("gain", "volume", "byte 2", "byte 3", *controls[2:])


_PRINTABLE = re.compile(rb"[\x20-\x7e]{3,}")


@dataclass(frozen=True)
class PresetBlock:
    index: int
    offset: int
    data: bytes

    @property
    def slot(self) -> str:
        return slot_label(self.index)

    @property
    def strings(self) -> list[str]:
        return [s.decode("ascii").strip() for s in _PRINTABLE.findall(self.data)]

    @property
    def name(self) -> str:
        """Preset name at the verified fixed offset; heuristic fallback otherwise."""
        fixed = bytearray()
        for byte in self.data[NAME_OFFSET : NAME_OFFSET + NAME_MAX]:
            if not 0x20 <= byte <= 0x7E:
                break
            fixed.append(byte)
        if fixed.strip():
            return fixed.decode("ascii").strip()
        return self._guess_name()

    def _guess_name(self) -> str:
        candidates = [
            text
            for text in self.strings
            if len(text) >= 3
            and not text.startswith(BLOCK_TAG.decode())
            and sum(c.isalpha() for c in text) / len(text) >= 0.5
        ]
        if not candidates:
            return ""
        return max(candidates, key=lambda t: (candidates.count(t), len(t)))

    @property
    def name_offsets(self) -> list[int]:
        name = self.name.encode("ascii")
        if not name:
            return []
        found, start = [], 0
        while (pos := self.data.find(name, start)) >= 0:
            found.append(pos)
            start = pos + 1
        return found

    @property
    def empty(self) -> bool:
        return EMPTY_NAME in self.strings or self.name.upper() == EMPTY_NAME

    @property
    def sha1(self) -> str:
        return hashlib.sha1(self.data).hexdigest()

    def chain(self, scene: int) -> list[dict[str, Any]]:
        """The used chain positions of a scene (1..3), in chain order."""
        if scene not in (1, 2, 3):
            raise ValueError(f"scene must be 1, 2 or 3, got {scene}")
        base = (scene - 1) * SCENE_STRIDE + CHAIN_OFFSET
        result = []
        for position in range(CHAIN_SLOTS):
            start = base + position * CHAIN_SLOT_SIZE
            raw = self.data[start : start + CHAIN_SLOT_SIZE]
            if len(raw) < CHAIN_SLOT_SIZE or raw[1] == 0:
                continue
            block = BLOCK_TYPES.get(raw[1] & TYPE_MASK)
            entry: dict[str, Any] = {
                "position": position + 1,
                "offset": start - (scene - 1) * SCENE_STRIDE,
                "type_id": raw[1],
                "block": block,
                "instance": (raw[1] >> 5) + 1,
                "enabled": bool(raw[0]),
                "model_index": raw[2],
                "params_raw": list(raw[3 : 3 + CHAIN_PARAMS]),
            }
            if block and BLOCK_ALIASES.get(block, block) in PROBABLE_BLOCKS:
                entry["mapping"] = "probable"
                entry["warning"] = block_mapping_note(block)
            result.append(entry)
        return result

    def scenes(self) -> list[dict[str, Any]]:
        """Decode the mapped fields of each scene. Unmapped bytes stay raw."""
        from ..device_catalog import CATALOG

        amps = CATALOG["AMP"]["models"]
        result = []
        for scene in range(1, 4):
            end = (scene - 1) * SCENE_STRIDE + CHAIN_OFFSET + CHAIN_SLOTS * CHAIN_SLOT_SIZE
            if end > len(self.data):
                break
            chain = self.chain(scene)
            from .preset_builder import preset_volume_level

            entry: dict[str, Any] = {
                "scene": scene,
                "verified": scene in VERIFIED_SCENES,
                "preset_volume_db": preset_volume_level(
                    self.data[(scene - 1) * SCENE_STRIDE + 342]
                ),
                "chain": chain,
            }
            amp_blocks = [b for b in chain if b["type_id"] & TYPE_MASK == AMP_TYPE]
            delays = [b for b in chain if b["type_id"] & TYPE_MASK == DLY_TYPE]
            amp = amp_blocks[0] if amp_blocks else None
            # None means the scene has no DLY block; True if any DLY block is on.
            entry["delay_on"] = any(b["enabled"] for b in delays) if delays else None
            entry["amp_blocks"] = len(amp_blocks)
            if amp is None:
                entry["amp_model_number"] = None
                entry["amp_model"] = None
            else:
                number = amp["model_index"] + 1
                name = amp_model_name(number - 1)
                entry["amp_model_number"] = number
                entry["amp_model"] = name
                start = (scene - 1) * SCENE_STRIDE + amp["offset"] + 3
                if name and name in amps:
                    controls = list(amps[name])
                    values = self.data[start : start + len(controls)]
                    entry["amp_params"] = dict(zip(controls, values, strict=False))
                else:
                    entry["amp_params_raw"] = list(self.data[start : start + AMP_PARAM_COUNT])
            result.append(entry)
        return result

    def summary(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "slot": self.slot,
            "name": self.name,
            "empty": self.empty,
            "name_offsets": self.name_offsets,
            "offset": self.offset,
            "sha1": self.sha1[:12],
        }


def slot_label(index: int) -> str:
    """0 -> 01A, 1 -> 01B, 2 -> 01C, 3 -> 02A ... 296 -> 99C (order to be confirmed)."""
    return f"{index // 3 + 1:02d}{'ABC'[index % 3]}"


def slot_index(slot: str | int) -> int:
    if isinstance(slot, int):
        return slot
    text = slot.strip().upper()
    if text.isdigit():
        return int(text)
    match = re.fullmatch(r"(\d{1,2})([ABC])", text)
    if not match:
        raise ValueError(f"slot must look like 01A..99C or be an index, got {slot!r}")
    bank, letter = int(match[1]), match[2]
    if not 1 <= bank <= 99:
        raise ValueError("bank must be 01..99")
    return (bank - 1) * 3 + "ABC".index(letter)


@dataclass(frozen=True)
class Backup:
    path: Path
    raw: bytes
    header: bytes
    blocks: list[PresetBlock]
    trailer: bytes

    @property
    def header_strings(self) -> list[str]:
        return [s.decode("ascii") for s in _PRINTABLE.findall(self.header)]

    def block(self, slot: str | int) -> PresetBlock:
        index = slot_index(slot)
        if not 0 <= index < len(self.blocks):
            raise ValueError(f"slot {slot!r} out of range (0..{len(self.blocks) - 1})")
        return self.blocks[index]


def _locate_blocks(raw: bytes) -> tuple[int, int]:
    """Return (start, count) using the observed fixed layout, verified by the tag."""
    first = raw.find(BLOCK_TAG)
    if first < 0:
        raise ValueError("no PRE_E preset blocks found; not an .mg50AllPreset backup?")
    # The tag may sit a few bytes into the block; align on the stride.
    count = 0
    while (
        raw.find(BLOCK_TAG, first + count * BLOCK_SIZE, first + count * BLOCK_SIZE + len(BLOCK_TAG))
        >= 0
    ):
        count += 1
    return first, count


def load_backup(path: str | Path) -> Backup:
    file = Path(path)
    raw = file.read_bytes()
    if not raw.startswith(MAGIC):
        raise ValueError(f"{file.name}: missing NUXGeneralData header")
    start, count = _locate_blocks(raw)
    blocks = [
        PresetBlock(
            i, start + i * BLOCK_SIZE, raw[start + i * BLOCK_SIZE : start + (i + 1) * BLOCK_SIZE]
        )
        for i in range(count)
    ]
    end = start + count * BLOCK_SIZE
    return Backup(file, raw, raw[:start], blocks, raw[end:])


def describe_backup(path: str | Path, include_empty: bool = False) -> dict[str, Any]:
    backup = load_backup(path)
    used = [b for b in backup.blocks if not b.empty]
    warnings = []
    if len(backup.blocks) != EXPECTED_BLOCKS:
        warnings.append(f"expected {EXPECTED_BLOCKS} blocks, found {len(backup.blocks)}")
    return {
        "path": str(backup.path),
        "sha256": hashlib.sha256(backup.raw).hexdigest(),
        "size": len(backup.raw),
        "header_size": len(backup.header),
        "header_strings": backup.header_strings,
        "block_size": BLOCK_SIZE,
        "blocks": len(backup.blocks),
        "used": len(used),
        "empty": len(backup.blocks) - len(used),
        "trailer_size": len(backup.trailer),
        "trailer_strings": [s.decode("ascii") for s in _PRINTABLE.findall(backup.trailer)][:40],
        "presets": [b.summary() for b in (backup.blocks if include_empty else used)],
        "warnings": warnings,
        "note": "Slot labels assume blocks are stored 01A,01B,01C,02A...; confirm on the pedal.",
    }


def _preset_version(backup: Backup) -> int | None:
    match = re.search(rb'"presetV":(\d+)', backup.trailer)
    return int(match[1]) if match else None


def preset_detail(path: str | Path, slot: str | int) -> dict[str, Any]:
    backup = load_backup(path)
    block = backup.block(slot)
    warnings = []
    scenes = block.scenes()
    if len(block.data) != BLOCK_SIZE:
        warnings.append(f"block is {len(block.data)} bytes, expected {BLOCK_SIZE}")
    version = _preset_version(backup)
    if version != VERIFIED_PRESET_VERSION:
        warnings.append(
            f"presetV {version} is not the verified layout ({VERIFIED_PRESET_VERSION}); "
            "decoded scene fields may be wrong"
        )
    for scene in scenes:
        for item in scene["chain"]:
            if item.get("warning") and item["warning"] not in warnings:
                warnings.append(item["warning"])
    return {
        "warnings": warnings,
        **block.summary(),
        "scenes": scenes,
        "size": len(block.data),
        "strings": block.strings,
        "hex": block.data.hex(" ").upper(),
    }


def diff_presets(
    path: str | Path,
    a: str | int,
    b: str | int,
    other_path: str | Path | None = None,
    limit: int = 400,
) -> dict[str, Any]:
    """Byte-level diff of two preset blocks (same or different backups)."""
    left = load_backup(path).block(a)
    right = load_backup(other_path or path).block(b)
    changes = _byte_changes(left.data, right.data, ("a", "b"))
    return {
        "a": left.summary(),
        "b": right.summary(),
        "differences": len(changes),
        "changes": changes[:limit],
        "has_more": len(changes) > limit,
    }


def export_backup(
    path: str | Path, out_dir: str | Path, include_empty: bool = False
) -> dict[str, Any]:
    """Write index.json plus one JSON per preset (raw hex) into a NEW folder."""
    backup = load_backup(path)
    target = Path(out_dir)
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} is not empty; choose a new folder")
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for block in backup.blocks:
        if block.empty and not include_empty:
            continue
        safe = re.sub(r"[^A-Za-z0-9_-]+", "_", block.name).strip("_") or "sin_nombre"
        file = target / f"{block.slot}_{safe}.json"
        file.write_text(
            json.dumps(
                {**block.summary(), "strings": block.strings, "hex": block.data.hex()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        written.append(file.name)
    index = describe_backup(path, include_empty=include_empty)
    (target / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"out_dir": str(target), "files": len(written) + 1, "presets": written}


def _byte_changes(a: bytes, b: bytes, labels: tuple[str, str]) -> list[dict[str, Any]]:
    changes = [
        {"offset": i, "offset_hex": f"0x{i:03X}", labels[0]: x, labels[1]: y}
        for i, (x, y) in enumerate(zip(a, b, strict=False))
        if x != y
    ]
    for i in range(min(len(a), len(b)), max(len(a), len(b))):
        changes.append(
            {
                "offset": i,
                "offset_hex": f"0x{i:03X}",
                labels[0]: a[i] if i < len(a) else None,
                labels[1]: b[i] if i < len(b) else None,
            }
        )
    return changes


def diff_steps(paths: list[str | Path], slot: str | int, limit: int = 200) -> dict[str, Any]:
    """Diff one slot across backups in the given order (one change per step)."""
    if len(paths) < 2:
        raise ValueError("need at least two backups in order")
    blocks = [load_backup(p).block(slot) for p in paths]
    steps = []
    for (before, prev), (after, path) in zip(
        zip(blocks, paths, strict=True), zip(blocks[1:], paths[1:], strict=True), strict=False
    ):
        changes = _byte_changes(before.data, after.data, ("before", "after"))
        steps.append(
            {
                "from": str(prev),
                "to": str(path),
                "name": after.name,
                "differences": len(changes),
                "changes": changes[:limit],
                "has_more": len(changes) > limit,
            }
        )
    return {
        "slot": blocks[0].slot,
        "baseline": str(paths[0]),
        "baseline_name": blocks[0].name,
        "steps": steps,
    }
