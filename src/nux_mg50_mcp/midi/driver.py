"""Direct USB-MIDI driver (Windows-first).

Phase 0 status: discovery and passive listening only. `apply` supports dry runs and
refuses real writes with ProtocolNotVerified until captured MG-50Li request/response
pairs are encoded as golden tests (see docs/WINDOWS-es.md).
"""

from __future__ import annotations

import platform
import sys
from typing import Any

from ..driver import Driver
from ..errors import ProtocolNotVerified
from ..models import ApplyPlan
from . import ports


class MidiDriver(Driver):
    phase = "0-read-only"

    def status(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "driver": "midi",
            "phase": self.phase,
            "platform": f"{platform.system()} {platform.release()}",
            "python": sys.version.split()[0],
            "writes_enabled": False,
            "note": (
                "writes_enabled is about the NUX Audio style tools (apply_tone, set_*). "
                "Stored presets are read and written with the nux_pedal_* tools."
            ),
        }
        try:
            found = ports.list_ports()
        except RuntimeError as exc:
            return result | {"ready": False, "error": str(exc)}
        running = ports.nux_audio_running()
        result |= found | {"nux_audio_running": running}
        result["ready"] = bool(found["nux_input"] and found["nux_output"])
        hints = []
        if not result["ready"]:
            hints.append(
                "Connect the MG-50Li by USB and check Device Manager > Sound, "
                "video and game controllers."
            )
        if running:
            hints.append(
                "NUX Audio is open: close it before listening/editing over MIDI "
                "(Windows MIDI ports are usually exclusive)."
            )
        result["hints"] = hints
        return result

    def snapshot(self) -> dict[str, Any]:
        return {
            "driver": "midi",
            "available": False,
            "reason": "Reading the edit buffer needs the verified read request. Use "
            "nux_midi_monitor or nux_analyze_usb_capture meanwhile.",
        }

    def apply(self, plan: ApplyPlan, *, dry_run: bool = False) -> dict[str, Any]:
        rendered = [operation.model_dump() for operation in plan.operations]
        if dry_run:
            return {"ok": True, "dry_run": True, "operations": rendered, "warnings": plan.warnings}
        raise ProtocolNotVerified(
            "Writes over USB-MIDI are disabled in phase 0. Use dry_run=true to validate "
            "the tone, or apply it by hand in NUX Audio. Writing unlocks only after the "
            "MG-50Li protocol is confirmed from real captures."
        )
