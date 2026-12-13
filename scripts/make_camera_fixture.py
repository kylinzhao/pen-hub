"""Render what the pen's camera sees of one printed line, as a frame for the checks.

The camera shows a strip about 35 px tall and 500 px wide across the middle of its
640×480 frame (measured on the pen on 2026-12-13 at 23:23). This draws one line of
Chinese and English in such a strip with headless Chrome, turns the picture into
the NV12 frame the pen posts, and keeps it zlib-compressed, because 460,800 raw
bytes would not belong in the repository. Runs once; Chrome's rendering is not
guaranteed to repeat byte for byte.

    uv run python scripts/make_camera_fixture.py
"""

from __future__ import annotations

import pathlib
import struct
import subprocess
import tempfile
import zlib

import numpy as np

from pen_hub.camera import FRAME_HEIGHT, FRAME_WIDTH, nv12_to_rgb

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
OUT = pathlib.Path(__file__).resolve().parent.parent / "tests/fixtures/camera"
MAX_BYTES = 100 * 1024

BAND_LEFT, BAND_TOP, BAND_WIDTH, BAND_HEIGHT = 70, 222, 500, 35
# The Chinese sits in a box of its own, so a check can cut the band into two lines.
ZH_WIDTH = 240
ZH = "小猫在花园里追蝴蝶。"
EN = "The quick brown fox"

PAGE = f"""<!doctype html>
<meta charset="utf-8">
<style>
  html, body {{ margin: 0; width: {FRAME_WIDTH}px; height: {FRAME_HEIGHT}px; background: #000; }}
  #band {{
    position: absolute; left: {BAND_LEFT}px; top: {BAND_TOP}px;
    width: {BAND_WIDTH}px; height: {BAND_HEIGHT}px; background: #d9d9d9;
    font: 24px/{BAND_HEIGHT}px "PingFang SC", "Noto Sans SC", sans-serif;
    color: #111; white-space: nowrap;
  }}
  #zh {{ display: inline-block; width: {ZH_WIDTH}px; padding-left: 8px; }}
</style>
<body><div id="band"><span id="zh">{ZH}</span><span id="en">{EN}</span></div></body>
"""


def main() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        page = pathlib.Path(scratch) / "line.html"
        shot = pathlib.Path(scratch) / "line.png"
        page.write_text(PAGE, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless",
                f"--screenshot={shot}",
                f"--window-size={FRAME_WIDTH},{FRAME_HEIGHT}",
                "--force-device-scale-factor=1",
                "--hide-scrollbars",
                "--no-first-run",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
        rgb = png_rgb(shot.read_bytes())

    frame = rgb_to_nv12(rgb)
    packed = zlib.compress(frame, 9)
    if len(packed) > MAX_BYTES:
        raise SystemExit(f"the frame compresses to {len(packed)} bytes, over {MAX_BYTES}")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "one_line_zh_en.nv12.zlib"
    target.write_bytes(packed)
    off_by = np.abs(nv12_to_rgb(frame).astype(int) - rgb.astype(int)).max()
    print(
        f"{target.relative_to(pathlib.Path.cwd())}: {len(packed)} bytes of zlib, "
        f"{len(frame)} as the pen posts them, the round trip off by at most {off_by}"
    )


def png_rgb(png: bytes) -> np.ndarray:
    """The pixels of an 8-bit RGB or RGBA PNG that is not interlaced, as height × width × RGB."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width = height = channels = 0
    data = bytearray()
    at = 8
    while at < len(png):
        (length,), kind = struct.unpack(">I", png[at : at + 4]), png[at + 4 : at + 8]
        body = png[at + 8 : at + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, lace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or colour not in (2, 6) or lace:
                raise ValueError("the PNG is not 8-bit RGB or RGBA, or it is interlaced")
            channels = 3 if colour == 2 else 4
        elif kind == b"IDAT":
            data += body
        at += 12 + length
    return _unfilter(zlib.decompress(data), width, height, channels)[:, :, :3]


def _unfilter(raw: bytes, width: int, height: int, channels: int) -> np.ndarray:
    """Undo the PNG row filters (RFC 2083, section 6). Row by row and byte by byte,
    because each byte depends on the one reconstructed to its left."""
    stride = width * channels
    pixels = np.empty((height, stride), np.uint8)
    up = bytes(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], raw[start + 1 : start + 1 + stride]
        row = bytearray(stride)
        for i, value in enumerate(line):
            left = row[i - channels] if i >= channels else 0
            above = up[i]
            corner = up[i - channels] if i >= channels else 0
            if kind == 1:
                row[i] = (value + left) & 255
            elif kind == 2:
                row[i] = (value + above) & 255
            elif kind == 3:
                row[i] = (value + ((left + above) >> 1)) & 255
            elif kind == 4:
                paeth = _paeth(left, above, corner)
                row[i] = (value + paeth) & 255
            else:
                row[i] = value
        up = bytes(row)
        pixels[y] = np.frombuffer(up, np.uint8)
    return pixels.reshape(height, width, channels)


def _paeth(left: int, above: int, corner: int) -> int:
    distance = left + above - corner
    to_left, to_above, to_corner = (
        abs(distance - left),
        abs(distance - above),
        abs(distance - corner),
    )
    if to_left <= to_above and to_left <= to_corner:
        return left
    return above if to_above <= to_corner else corner


def rgb_to_nv12(rgb: np.ndarray) -> bytes:
    """The reverse of pen_hub.camera.nv12_to_rgb: a Y plane, then U and V averaged
    over each 2×2 block and interleaved."""
    x = rgb.astype(np.float32)
    red, green, blue = x[..., 0], x[..., 1], x[..., 2]
    luma = 0.299 * red + 0.587 * green + 0.114 * blue
    u = -0.168736 * red - 0.331264 * green + 0.5 * blue + 128
    v = 0.5 * red - 0.418688 * green - 0.081312 * blue + 128
    height, width = luma.shape
    uv = np.stack((u, v), -1).reshape(height // 2, 2, width // 2, 2, 2).mean(axis=(1, 3))
    return luma.round().astype(np.uint8).tobytes() + uv.round().astype(np.uint8).tobytes()


if __name__ == "__main__":
    main()
