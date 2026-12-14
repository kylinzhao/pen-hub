#!/usr/bin/env python3
"""Render the V2 castle-at-night art of the pen's screen: every pen-ui/art/*.svg
becomes a 1x pen-ui/assets/*.png.

    scripts/build_magic_assets.py            render into pen-ui/assets
    scripts/build_magic_assets.py --check    exit 1 when a PNG is not what its SVG renders to

The pen's panel is 320 by 170 and the screen is Qt 5.9.4 QML, so the art is
baked once, at exactly the panel's size, with no text in it: Main.qml draws the
nine labels, the status strip and the owl's wait as live QML on top.

Each SVG is opened in headless Chrome, which is what rendered the prototypes in
docs/design/launcher/magic, and screenshotted at a device scale of 1. A layer
marked transparent is shot over a transparent page and keeps its alpha.

Needs Chrome (CHROME, or the macOS default) and Python 3.11. Nothing else.
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "pen-ui" / "art"
ASSETS = ROOT / "pen-ui" / "assets"
DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
# The pen's assets are one tftp batch: 80 KB is about a second at the measured 95 KB/s.
BUDGET_BYTES = 80 * 1024

# name: (width, height, transparent). Every art/*.svg must be listed, and nothing else.
LAYERS: dict[str, tuple[int, int, bool]] = {
    "castle-bg": (320, 170, False),
    "thinking-bg": (320, 170, False),
    "stars-1": (320, 170, True),
    "stars-2": (320, 170, True),
    "stars-3": (320, 170, True),
    "owl-up": (28, 28, True),
    "owl-dn": (28, 28, True),
    "wifi": (15, 13, True),
}


def png_header(data: bytes) -> tuple[int, int, int]:
    """Width, height and color type of a PNG, from its IHDR chunk."""
    if not data.startswith(PNG_SIG) or data[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    width, height, _depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, color_type


def render(chrome: str, svg: Path, size: tuple[int, int, bool], work: Path) -> bytes:
    width, height, transparent = size
    # The page is the SVG's size, with no margin, so the screenshot is the SVG pixel for pixel.
    page = work / f"{svg.stem}.html"
    background = "transparent" if transparent else "#0a0d22"
    page.write_text(
        "<!doctype html><meta charset='utf-8'><style>"
        f"html,body{{margin:0;width:{width}px;height:{height}px;overflow:hidden;"
        f"background:{background}}}svg{{display:block}}</style>\n{svg.read_text(encoding='utf-8')}",
        encoding="utf-8",
    )
    shot = work / f"{svg.stem}.png"
    command = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        f"--user-data-dir={work / 'profile'}",
        "--force-device-scale-factor=1",
        f"--window-size={width},{height}",
        f"--screenshot={shot}",
    ]
    if transparent:
        command.append("--default-background-color=00000000")
    command.append(page.as_uri())
    run = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    if run.returncode != 0 or not shot.is_file():
        raise RuntimeError(
            f"Chrome did not render {svg.name} (exit {run.returncode}): {run.stderr.strip()}"
        )
    data = shot.read_bytes()
    got = png_header(data)
    want = (width, height, 6 if transparent else 2)
    if got != want:
        raise RuntimeError(
            f"{svg.name} rendered as {got[0]}x{got[1]} type {got[2]}, expected {want}"
        )
    return data


def build(chrome: str, out: Path) -> dict[str, bytes]:
    """Render every layer, returning the PNG bytes by file name."""
    svgs = sorted(ART.glob("*.svg"))
    names = {svg.stem for svg in svgs}
    if names != set(LAYERS):
        only_art = sorted(names - set(LAYERS))
        only_layers = sorted(set(LAYERS) - names)
        raise SystemExit(
            f"pen-ui/art and LAYERS disagree: only in art {only_art}, only in LAYERS {only_layers}"
        )
    rendered: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="magic-assets-") as tmp:
        work = Path(tmp)
        (work / "profile").mkdir()
        for svg in svgs:
            rendered[f"{svg.stem}.png"] = render(chrome, svg, LAYERS[svg.stem], work)
    total = sum(len(data) for data in rendered.values())
    if total > BUDGET_BYTES:
        raise SystemExit(f"the art is {total} bytes, over the {BUDGET_BYTES} byte budget")
    for name, data in rendered.items():
        target = out / name
        # Stage then rename, so an interrupted run leaves no half-written PNG.
        staging = out / f".{name}.part"
        staging.write_bytes(data)
        staging.replace(target)
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare pen-ui/assets with a fresh render; write nothing",
    )
    parser.add_argument("--chrome", default=os.environ.get("CHROME", DEFAULT_CHROME))
    args = parser.parse_args()

    chrome = args.chrome
    if not Path(chrome).is_file():
        print(f"Chrome not found at {chrome}: set CHROME to its path", file=sys.stderr)
        return 2

    ASSETS.mkdir(parents=True, exist_ok=True)
    if args.check:
        with tempfile.TemporaryDirectory(prefix="magic-assets-check-") as tmp:
            rendered = build(chrome, Path(tmp))
        stale = sorted(
            name
            for name, data in rendered.items()
            if not (ASSETS / name).is_file() or (ASSETS / name).read_bytes() != data
        )
        for name in stale:
            print(
                f"STALE  pen-ui/assets/{name} is not what pen-ui/art renders to; "
                "run scripts/build_magic_assets.py"
            )
        print("up to date" if not stale else f"{len(stale)} file(s) out of date")
        return 1 if stale else 0

    rendered = build(chrome, ASSETS)
    for name in sorted(rendered):
        print(f"pen-ui/assets/{name}  {len(rendered[name])} bytes")
    print(f"total {sum(len(data) for data in rendered.values())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
