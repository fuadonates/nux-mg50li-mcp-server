"""Read-only inspection of NUX Audio export files (.mg50AllPreset, single presets).

The format is undocumented. This module only reports structure clues so a decoder can
be written from evidence: container type, ASCII strings (preset names), and whether
the content resembles the MG-30 family 7-bit SysEx dumps.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import math
import re
import zipfile
import zlib
from collections import Counter
from pathlib import Path
from typing import Any


def _entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    return -sum(c / len(data) * math.log2(c / len(data)) for c in counts.values())


def _strings(data: bytes, minimum: int = 4, limit: int = 80) -> list[str]:
    found = re.findall(rb"[\x20-\x7e]{%d,}" % minimum, data)
    return [s.decode("ascii") for s in found[:limit]]


def _describe(data: bytes, depth: int = 0) -> dict[str, Any]:
    info: dict[str, Any] = {
        "size": len(data),
        "head_hex": data[:32].hex(" ").upper(),
        "entropy_bits_per_byte": round(_entropy(data), 2),
    }
    if depth > 2:
        return info
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info["container"] = "zip"
            info["entries"] = [
                {"name": n.filename, **_describe(archive.read(n), depth + 1)}
                for n in archive.infolist()[:20]
            ]
        return info
    if data[:2] == b"\x1f\x8b":
        info["container"] = "gzip"
        info["inner"] = _describe(gzip.decompress(data), depth + 1)
        return info
    if data[:1] in (b"\x78",):
        try:
            info["inner"] = _describe(zlib.decompress(data), depth + 1)
            info["container"] = "zlib"
            return info
        except zlib.error:
            pass
    stripped = data.strip()
    if stripped[:1] in (b"{", b"["):
        try:
            parsed = json.loads(stripped)
            info["container"] = "json"
            info["json_shape"] = _json_shape(parsed)
            return info
        except ValueError:
            pass
    if data[:16] == b"SQLite format 3\x00":
        info["container"] = "sqlite"
        return info
    if re.fullmatch(rb"[A-Za-z0-9+/=\r\n]+", stripped[:4096] or b"-"):
        try:
            info["container"] = "base64"
            info["inner"] = _describe(base64.b64decode(stripped), depth + 1)
            return info
        except ValueError:
            info.pop("container")
    info["container"] = "binary"
    info["f0_count"] = data.count(b"\xf0")
    info["nux_sysex_headers"] = data.count(b"\xf0\x43\x58")
    info["high_bit_ratio"] = round(sum(b > 0x7F for b in data) / max(len(data), 1), 3)
    info["strings"] = _strings(data)
    return info


def _json_shape(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return type(value).__name__
    if isinstance(value, dict):
        return {k: _json_shape(v, depth + 1) for k, v in list(value.items())[:25]}
    if isinstance(value, list):
        return [f"len={len(value)}", _json_shape(value[0], depth + 1)] if value else []
    return type(value).__name__


def inspect_file(path: str | Path) -> dict[str, Any]:
    file = Path(path)
    data = file.read_bytes()
    return {
        "path": str(file),
        "sha256": hashlib.sha256(data).hexdigest(),
        **_describe(data),
    }
