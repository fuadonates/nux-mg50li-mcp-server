"""MIDI port discovery and a passive listener (never sends)."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import Any

from .usb_midi import MidiMessage

PORT_HINTS = ("MG-50", "MG50", "NUX")


def _rtmidi():
    try:
        import rtmidi  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depends on platform extras
        raise RuntimeError(
            "python-rtmidi is not installed. Install with: uv sync --extra midi"
        ) from exc
    return rtmidi


def list_ports() -> dict[str, Any]:
    rtmidi = _rtmidi()
    inputs = rtmidi.MidiIn().get_ports()
    outputs = rtmidi.MidiOut().get_ports()
    hint = os.environ.get("NUX_MIDI_PORT")
    hints = (hint,) if hint else PORT_HINTS

    def match(name: str) -> bool:
        return any(h.casefold() in name.casefold() for h in hints)

    return {
        "inputs": inputs,
        "outputs": outputs,
        "nux_input": next((p for p in inputs if match(p)), None),
        "nux_output": next((p for p in outputs if match(p)), None),
    }


def nux_audio_running() -> bool | None:
    """Best effort: NUX Audio holds the MIDI port exclusively on classic Windows MIDI."""
    try:
        if sys.platform == "win32":
            out = subprocess.run(
                ["tasklist"], check=False, capture_output=True, text=True, timeout=5
            ).stdout
        else:
            out = subprocess.run(
                ["ps", "-A"], check=False, capture_output=True, text=True, timeout=5
            ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return "nux audio" in out.casefold() or "nuxaudio" in out.casefold()


def monitor(seconds: float = 10.0, port: str | None = None) -> list[MidiMessage]:
    """Open only the INPUT port and record what the pedal sends. Transmits nothing."""
    rtmidi = _rtmidi()
    midi_in = rtmidi.MidiIn()
    ports = midi_in.get_ports()
    name = port or list_ports()["nux_input"]
    if name is None or name not in ports:
        raise RuntimeError(f"MG-50Li MIDI input not found. Ports: {ports}")
    midi_in.ignore_types(sysex=False, timing=True, active_sense=True)
    try:
        midi_in.open_port(ports.index(name))
    except Exception as exc:  # rtmidi raises SystemError subclasses
        raise RuntimeError(
            f"Could not open {name!r}. On Windows close NUX Audio first: classic MIDI "
            "ports are exclusive."
        ) from exc
    messages: list[MidiMessage] = []
    start = time.monotonic()
    try:
        while time.monotonic() - start < seconds:
            event = midi_in.get_message()
            if event:
                data, _delta = event
                messages.append(MidiMessage(bytes(data), time.monotonic() - start, "from_device"))
            else:
                time.sleep(0.002)
    finally:
        midi_in.close_port()
    return messages
