"""fb2png.py — turn a raw TR205 framebuffer dump into a PNG.

    python3 fb2png.py IN.raw OUT.png [--rotate 0|90|180|270] [--order bgra|rgba]

The pen's /dev/fb0 is 170 wide, 320 tall, 32 bpp, stride 680: 217,600 bytes,
read top to bottom. Weston composites the 320×170 UI onto it rotated, so a
viewable picture needs --rotate. Only the standard library is used, because
this runs on the system Python 3.9.
"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

WIDTH, HEIGHT, BYTES_PER_PIXEL = 170, 320, 4


def read_pixels(raw: bytes, order: str) -> list[list[tuple[int, int, int]]]:
    """Rows of (r, g, b), in the framebuffer's own orientation."""
    needed = WIDTH * HEIGHT * BYTES_PER_PIXEL
    if len(raw) < needed:
        raise SystemExit(f"framebuffer dump is {len(raw)} bytes, expected {needed}")
    rows = []
    for y in range(HEIGHT):
        line = raw[y * WIDTH * BYTES_PER_PIXEL : (y + 1) * WIDTH * BYTES_PER_PIXEL]
        row = []
        for x in range(WIDTH):
            a, b, c, _alpha = line[x * 4 : x * 4 + 4]
            row.append((c, b, a) if order == "bgra" else (a, b, c))
        rows.append(row)
    return rows


def rotate(rows: list[list[tuple[int, int, int]]], degrees: int):
    """Turn the picture clockwise by 0, 90, 180 or 270 degrees."""
    if degrees == 0:
        return rows
    if degrees == 180:
        return [list(reversed(row)) for row in reversed(rows)]
    turned = [list(column) for column in zip(*rows)]  # 90 degrees clockwise
    if degrees == 90:
        return turned
    if degrees == 270:
        return [list(reversed(row)) for row in reversed(turned)]
    raise SystemExit(f"cannot rotate by {degrees}")


def write_png(rows: list[list[tuple[int, int, int]]], path: Path, scale: int = 1) -> None:
    """Rows of (r, g, b) to an 8-bit RGB PNG, each pixel blown up to scale×scale."""
    height, width = len(rows) * scale, len(rows[0]) * scale
    raw = bytearray()
    for row in rows:
        line = bytearray(b"\x00")  # filter type 0 on every scanline
        for pixel in row:
            line += bytes(pixel) * scale
        raw += bytes(line) * scale
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    path.write_bytes(png + chunk(b"IEND", b""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("raw", type=Path)
    parser.add_argument("png", type=Path)
    parser.add_argument("--rotate", type=int, default=270, choices=(0, 90, 180, 270))
    parser.add_argument("--order", default="bgra", choices=("bgra", "rgba"))
    parser.add_argument("--scale", type=int, default=2, help="each pixel becomes scale×scale pixels")
    args = parser.parse_args(argv)
    write_png(rotate(read_pixels(args.raw.read_bytes(), args.order), args.rotate), args.png, args.scale)
    print(f"{args.png}: {args.rotate} degrees, {args.order}, scale {args.scale}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
