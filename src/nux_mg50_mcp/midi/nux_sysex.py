"""Describe NUX SysEx messages.

The layout below is the *MG-30 family* protocol documented by the community
(voronkovd/nux-mg30-mcp docs/PROTOCOL.md, MIT; szabarnabas/OpenTone research, MIT).
It is used here only to LABEL captured MG-50Li traffic. Whether the MG-50Li uses the
same commands is exactly what Phase 0 captures must confirm; nothing here is used to
build outgoing writes.
"""

from __future__ import annotations

from typing import Any

NUX_PREFIX = bytes([0x43, 0x58])  # seen in every MG-30/MG-300 SysEx after F0

OPS = {0x00: "read_request", 0x01: "write", 0x02: "data", 0x03: "ack"}
MG30_COMMANDS = {
    0x07: "commit",
    0x0B: "stored_preset",
    0x0C: "edit_buffer",
}


def describe_sysex(message: bytes) -> dict[str, Any]:
    from .mg50_protocol import parse_message

    mg50 = parse_message(message)
    if mg50 is not None:
        info = {"length": len(message), "nux": True, "family": "MG-50Li"}
        info["family_byte"] = f"{message[4]:02X}"
        info.update({k: v for k, v in mg50.items() if k not in ("data", "payload")})
        return info
    body = message[1:-1] if message[-1:] == b"\xf7" else message[1:]
    info: dict[str, Any] = {"length": len(message), "nux": body[:2] == NUX_PREFIX}
    if not info["nux"] or len(body) < 5:
        return info
    info["family_byte"] = f"{body[2]:02X}"
    cmd, op = body[3], body[4]
    info["cmd"] = f"{cmd:02X}"
    info["op"] = OPS.get(op, f"{op:02X}")
    info["mg30_label"] = MG30_COMMANDS.get(cmd)
    if len(body) >= 7:
        info["arg1"], info["arg2"] = body[5], body[6]
    return info


def unpack_7bit_slots(payload: bytes, count: int | None = None) -> list[int]:
    """MG-30 packing: 7-bit stream, MSB first, two 7-bit slots every 21 bits.

    slot k starts at bit 6 + 21*(k//2) + 8*(k%2). Exposed for exploratory decoding.
    """
    bits = "".join(f"{byte & 0x7F:07b}" for byte in payload)
    slots: list[int] = []
    k = 0
    while True:
        start = 6 + 21 * (k // 2) + 8 * (k % 2)
        if start + 7 > len(bits) or (count is not None and k >= count):
            break
        slots.append(int(bits[start : start + 7], 2))
        k += 1
    return slots
