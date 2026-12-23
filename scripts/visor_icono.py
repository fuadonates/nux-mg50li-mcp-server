"""Dibuja el ícono del visor (pedalera con pantalla, pulsadores y EXP) sin dependencias.

Escribe visor-3d/app/mg50li.ico (16 a 256 px) y visor-3d/app/icono.png (64 px, el
favicon que build.cjs incrusta). Cada tamaño se rasteriza con distancias con signo,
así los bordes quedan suaves también en 16 px. Uso: python scripts/visor_icono.py
"""

from __future__ import annotations

import math
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "visor-3d" / "app"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
FAVICON = 64

Color = tuple[float, float, float, float]
Shape = tuple[Callable[[float, float], float], Callable[[float, float], Color]]


def _hex(value: str, alpha: float = 1.0) -> Color:
    return (int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16), alpha)


def _box(x0: float, y0: float, x1: float, y1: float, r: float) -> Callable[[float, float], float]:
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r

    def sdf(x: float, y: float) -> float:
        dx, dy = abs(x - cx) - hx, abs(y - cy) - hy
        return math.hypot(max(dx, 0.0), max(dy, 0.0)) + min(max(dx, dy), 0.0) - r

    return sdf


def _circle(cx: float, cy: float, r: float) -> Callable[[float, float], float]:
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def _flat(color: Color) -> Callable[[float, float], Color]:
    return lambda x, y: color


def _vertical(top: Color, bottom: Color, y0: float, y1: float) -> Callable[[float, float], Color]:
    def paint(x: float, y: float) -> Color:
        t = min(max((y - y0) / (y1 - y0), 0.0), 1.0)
        return tuple(a + (b - a) * t for a, b in zip(top, bottom, strict=True))  # type: ignore[return-value]

    return paint


def _diagonal(start: Color, end: Color, box: tuple[float, ...]) -> Callable[[float, float], Color]:
    x0, y0, x1, y1 = box

    def paint(x: float, y: float) -> Color:
        t = min(max(((x - x0) / (x1 - x0) + (y - y0) / (y1 - y0)) / 2, 0.0), 1.0)
        return tuple(a + (b - a) * t for a, b in zip(start, end, strict=True))  # type: ignore[return-value]

    return paint


def shapes() -> list[Shape]:
    """Capas de atrás hacia adelante, en un lienzo de 256 unidades."""
    layers: list[Shape] = [
        (_box(10, 42, 246, 218, 30), _flat(_hex("#0b0d10"))),
        (_box(14, 44, 242, 212, 27), _vertical(_hex("#3a4049"), _hex("#1c2026"), 44, 212)),
        # Pantalla con degradado violeta a cian, el color del visor.
        (_box(30, 60, 170, 120, 10), _flat(_hex("#07090c"))),
        (
            _box(35, 65, 165, 115, 7),
            _diagonal(_hex("#8b3dff"), _hex("#19d3e6"), (35, 65, 165, 115)),
        ),
        (_box(48, 84, 118, 92, 4), _flat(_hex("#ffffff", 0.85))),
        (_box(48, 98, 96, 104, 3), _flat(_hex("#ffffff", 0.55))),
        # Pedal de expresión con estrías.
        (_box(184, 56, 234, 202, 14), _flat(_hex("#0b0d10"))),
        (_box(188, 60, 230, 198, 11), _vertical(_hex("#2d3138"), _hex("#16191d"), 60, 198)),
    ]
    layers += [(_box(194, y, 224, y + 4, 2), _flat(_hex("#4b525c"))) for y in range(76, 190, 14)]
    for x in (52, 100, 148):
        layers += [
            (_circle(x, 140, 8), _flat(_hex("#0b0d10"))),
            (_circle(x, 140, 6), _flat(_hex("#9aa3ad"))),
            (_circle(x, 178, 19), _flat(_hex("#0b0d10"))),
            (_circle(x, 178, 16), _vertical(_hex("#e7ebef"), _hex("#7c858f"), 162, 194)),
            (_circle(x, 178, 8), _flat(_hex("#5b636c"))),
        ]
    return layers


def render(size: int) -> bytes:
    """Píxeles RGBA de un tamaño, mezclando cada capa por su cobertura."""
    scale = size / 256
    layers = shapes()
    out = bytearray()
    for py in range(size):
        out.append(0)  # filtro PNG "None" al comienzo de cada fila
        for px in range(size):
            x, y = (px + 0.5) / scale, (py + 0.5) / scale
            r = g = b = a = 0.0
            for sdf, paint in layers:
                cover = min(max(0.5 - sdf(x, y) * scale, 0.0), 1.0)
                if cover <= 0:
                    continue
                cr, cg, cb, ca = paint(x, y)
                k = cover * ca
                na = k + a * (1 - k)
                if na > 0:
                    r = (cr * k + r * a * (1 - k)) / na
                    g = (cg * k + g * a * (1 - k)) / na
                    b = (cb * k + b * a * (1 - k)) / na
                a = na
            out += bytes((round(r), round(g), round(b), round(a * 255)))
    return bytes(out)


def png(size: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(render(size), 9))
        + chunk(b"IEND", b"")
    )


def ico(images: dict[int, bytes]) -> bytes:
    """Contenedor ICO con imágenes PNG, admitido por Windows desde Vista."""
    entries, data = b"", b""
    offset = 6 + 16 * len(images)
    for size, blob in sorted(images.items()):
        side = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset)
        data += blob
        offset += len(blob)
    return struct.pack("<HHH", 0, 1, len(images)) + entries + data


def main() -> None:
    APP.mkdir(parents=True, exist_ok=True)
    images = {size: png(size) for size in SIZES}
    (APP / "mg50li.ico").write_bytes(ico(images))
    (APP / "icono.png").write_bytes(images[FAVICON])
    print(APP / "mg50li.ico")


if __name__ == "__main__":
    main()
