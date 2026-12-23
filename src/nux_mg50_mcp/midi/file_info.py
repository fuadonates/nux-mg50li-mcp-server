"""Single-file and batch inspection shared by the CLI and MCP. No MIDI access."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal


def inspect_files(
    kind: Literal["nam", "ir"], paths: Sequence[str | Path], recursive: bool = False
) -> dict[str, Any]:
    """A single existing file returns its metadata. All other inputs use the batch report."""
    if not paths or any(not str(path).strip() for path in paths):
        raise ValueError("Specify at least one file or folder and no blank paths")
    if kind == "nam":
        from .nam_info import nam_info as single
        from .nam_info import nam_info_batch as batch
    elif kind == "ir":
        from .user_ir import wav_info as single
        from .user_ir import wav_info_batch as batch
    else:
        raise ValueError("Unknown file type")
    if len(paths) == 1 and Path(paths[0]).expanduser().is_file():
        return single(paths[0])
    return batch(list(paths), recursive=recursive)
