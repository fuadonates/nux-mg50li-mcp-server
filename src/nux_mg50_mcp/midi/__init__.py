"""Direct USB-MIDI layer for the MG-50Li (Windows-first, cross-platform).

Phase 0 is strictly passive: list ports, listen, decode captures and inspect files.
Nothing in this package transmits bytes to the device unless a later, verified
protocol module explicitly enables it.
"""
