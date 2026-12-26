"""Draws the icon. Run it again only to change it:  python packaging/icon.py"""

import struct
import zlib
from pathlib import Path

LINE = [(0.17, 0.70), (0.36, 0.52), (0.52, 0.62), (0.82, 0.27)]
BACK, BLUE, CLEAR = (25, 25, 25, 255), (51, 140, 237, 255), (0, 0, 0, 0)


def distance(x: float, y: float, a: tuple[float, float], b: tuple[float, float]) -> float:
    """From a point to a piece of the line."""
    across, down = b[0] - a[0], b[1] - a[1]
    along = ((x - a[0]) * across + (y - a[1]) * down) / (across**2 + down**2)
    along = max(0.0, min(1.0, along))
    return ((x - a[0] - along * across) ** 2 + (y - a[1] - along * down) ** 2) ** 0.5


def color(x: float, y: float) -> tuple[int, int, int, int]:
    corner = 0.2
    out = [max(corner - v, v - (1 - corner), 0.0) for v in (x, y)]
    if (out[0] ** 2 + out[1] ** 2) ** 0.5 > corner:
        return CLEAR
    near = min(distance(x, y, a, b) for a, b in zip(LINE, LINE[1:]))
    return BLUE if near < 0.055 else BACK


def png(size: int) -> bytes:
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            spots = [color((x + i / 3 + 1 / 6) / size, (y + j / 3 + 1 / 6) / size)
                     for i in range(3) for j in range(3)]  # fmt: skip
            solid = sum(spot[3] for spot in spots)
            for part in range(3):
                rows.append(round(sum(s[part] * s[3] for s in spots) / solid) if solid else 0)
            rows.append(round(solid / 9))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    head = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    body = zlib.compress(bytes(rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", body) + chunk(b"IEND", b"")


pictures = [(size, png(size)) for size in (16, 24, 32, 48, 256)]
start = 6 + 16 * len(pictures)
table = b""
for size, picture in pictures:
    table += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(picture), start)
    start += len(picture)
target = Path(__file__).parents[1] / "src" / "training_tracker" / "icon.ico"
icon = struct.pack("<HHH", 0, 1, len(pictures)) + table + b"".join(p for _, p in pictures)
target.write_bytes(icon)
