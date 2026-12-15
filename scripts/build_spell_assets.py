#!/usr/bin/env python3
"""Render the art of the spell home screen: for each look, every icon, frame and
background of pen-unified/CastleHome.qml becomes a 1x pen-ui/assets/spells/<look>/*.png.

    scripts/build_spell_assets.py             render every look
    scripts/build_spell_assets.py --look night
    scripts/build_spell_assets.py --check     exit 1 when a PNG is not what the code draws

Nothing here is drawn by hand. Every icon is a spell sigil made of strokes in a 32 by 32
grid, an object and one four-point star, and the three looks differ only in ink, glow,
frame and ground. The screen is Qt 5.9.4 at 320 by 170, so the art is baked once at the
panel's size; the labels are live QML text. Each SVG is opened in headless Chrome and
screenshotted at a device scale of 1, as scripts/build_magic_assets.py does.

Needs Chrome (CHROME, or the macOS default) and Python 3.11. Nothing else.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_magic_assets import DEFAULT_CHROME, render  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "pen-ui" / "assets" / "spells"
# One file goes to the pen as one adb push, and 49,152 bytes is the ceiling.
FILE_LIMIT_BYTES = 45_000


def f(value: float) -> str:
    """A number for an SVG path: two decimals, no trailing zeros."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def spark_path(cx: float, cy: float, r: float, waist: float = 0.2) -> str:
    """A four-point star, the mark every sigil carries."""
    w = waist * r
    return (
        f"M{f(cx)} {f(cy - r)}Q{f(cx + w)} {f(cy - w)} {f(cx + r)} {f(cy)}"
        f"Q{f(cx + w)} {f(cy + w)} {f(cx)} {f(cy + r)}"
        f"Q{f(cx - w)} {f(cy + w)} {f(cx - r)} {f(cy)}"
        f"Q{f(cx - w)} {f(cy - w)} {f(cx)} {f(cy - r)}Z"
    )


def arc(cx: float, cy: float, r: float, a0: float, a1: float) -> str:
    """An arc round a centre, in degrees of the screen (0 is right, 90 is down)."""
    x0, y0 = cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
    large = int(abs(a1 - a0) > 180)
    sweep = int(a1 > a0)
    return f"M{f(x0)} {f(y0)}A{f(r)} {f(r)} 0 {large} {sweep} {f(x1)} {f(y1)}"


def round_rect(x: float, y: float, w: float, h: float, r: float) -> str:
    return (
        f"M{f(x + r)} {f(y)}H{f(x + w - r)}A{f(r)} {f(r)} 0 0 1 {f(x + w)} {f(y + r)}"
        f"V{f(y + h - r)}A{f(r)} {f(r)} 0 0 1 {f(x + w - r)} {f(y + h)}"
        f"H{f(x + r)}A{f(r)} {f(r)} 0 0 1 {f(x)} {f(y + h - r)}"
        f"V{f(y + r)}A{f(r)} {f(r)} 0 0 1 {f(x + r)} {f(y)}Z"
    )


def circle(cx: float, cy: float, r: float) -> str:
    return (
        f"M{f(cx - r)} {f(cy)}A{f(r)} {f(r)} 0 1 0 {f(cx + r)} {f(cy)}"
        f"A{f(r)} {f(r)} 0 1 0 {f(cx - r)} {f(cy)}Z"
    )


class Sigil:
    """One icon: strokes and dots in the ink, stars and moons in the accent."""

    def __init__(self) -> None:
        self.strokes: list[str] = []
        self.dots: list[tuple[float, float, float, str]] = []  # x, y, r, fill ("ink" or "accent")
        self.accents: list[str] = []
        self.touched: list[str] = []  # strokes drawn in the accent, where the spell is

    def line(self, d: str) -> None:
        self.strokes.append(d)

    def enchant(self, d: str) -> None:
        self.touched.append(d)

    def dot(self, cx: float, cy: float, r: float, fill: str = "ink") -> None:
        self.dots.append((cx, cy, r, fill))

    def spark(self, cx: float, cy: float, r: float) -> None:
        self.accents.append(spark_path(cx, cy, r))


SIGILS: dict[str, Sigil] = {}


def sigil(name: str) -> Sigil:
    def put(make) -> None:
        s = Sigil()
        make(s)
        SIGILS[name] = s

    return put


@sigil("dict")
def _(s: Sigil) -> None:
    # An open book, and light rising out of its spine.
    s.line("M16 26.5C12.5 24 8 23.4 4.5 24.4V10.2C8 9.2 12.5 9.8 16 12.3")
    s.line("M16 26.5C19.5 24 24 23.4 27.5 24.4V10.2C24 9.2 19.5 9.8 16 12.3")
    s.line("M16 12.3V26.5")
    s.line("M9.5 9.2L8 6.6")
    s.line("M22.5 9.2L24 6.6")
    s.spark(16, 6.2, 3.0)


@sigil("translate")
def _(s: Sigil) -> None:
    # Two speech scrolls; what leaves one arrives in the other as a star.
    s.line(round_rect(3.5, 4.5, 15, 11, 3))
    s.line("M7 15.5V18.8L10.3 15.5")
    s.line("M7 9.4H14.5")
    s.line("M7 12H11.5")
    s.line(round_rect(14, 18, 14.5, 10.5, 3))
    s.line("M25 18V14.7L21.7 18")
    s.spark(21.2, 23.2, 2.8)
    s.spark(10, 21.5, 1.5)


@sigil("capture")
def _(s: Sigil) -> None:
    # The eye that reads, with a star for what it lights on.
    s.line("M3.5 17.5C7.2 11.2 24.8 11.2 28.5 17.5C24.8 23.8 7.2 23.8 3.5 17.5Z")
    s.line(circle(16, 17.5, 4.6))
    s.line("M8.6 10.2L6.4 7.8")
    s.line("M23.4 10.2L25.6 7.8")
    s.dot(16, 17.5, 1.9)
    s.spark(16, 5.4, 2.9)


@sigil("chat")
def _(s: Sigil) -> None:
    # A crystal ball with a moon and a star in it.
    s.line(circle(16, 13.5, 9))
    s.line("M10.5 27H21.5")
    s.line("M11.8 27C12.3 24 19.7 24 20.2 27")
    s.accents.append("M14.6 8.4A5.2 5.2 0 1 0 20.6 15.6A4 4 0 1 1 14.6 8.4Z")
    s.spark(19.8, 11.4, 1.9)
    s.spark(6.2, 5.8, 1.2)
    s.spark(25.8, 5.8, 1.2)


@sigil("memo")
def _(s: Sigil) -> None:
    # A quill whose trail turns into stars.
    s.line("M8.5 27.5C12.5 19.5 16.5 11.5 22 4.5")
    s.line("M21 4.8C14.5 6.5 10.6 12 11.2 20.5")
    s.line("M14.6 16.6L11.6 14.4")
    s.line("M16.8 12.6L13.9 10.6")
    s.line("M19.2 8.8L16.6 7.2")
    s.line("M21.8 4.6C22.6 8.6 21 12.4 18.6 16.4")
    s.line("M19.8 9.6L22.2 10.6")
    s.line("M17.8 13.4L20 14.6")
    s.line("M10.5 29.5C15.5 27.5 18.5 30.5 22.5 28.5")
    s.spark(26, 26.2, 2.8)
    s.spark(19.5, 24.6, 1.3)


@sigil("read")
def _(s: Sigil) -> None:
    # A scroll that speaks: its voice is the spell.
    s.line("M7 13.5C3.2 13.5 3.2 25.5 7 25.5")
    s.line("M7 13.5H23")
    s.line("M7 25.5H23")
    s.line("M23 13.5C26.8 13.5 26.8 25.5 23 25.5")
    s.line("M10.5 17.5H19.5")
    s.line("M10.5 21H16.5")
    s.enchant(arc(23, 12.5, 3.8, -80, 10))
    s.enchant(arc(23, 12.5, 6.4, -78, 8))


@sigil("words")
def _(s: Sigil) -> None:
    # A closed book with a star on its cover and a ribbon.
    s.line(round_rect(6.5, 4.5, 18.5, 22, 2.2))
    s.line("M10.2 4.5V26.5")
    s.line("M25 8L27.6 9.6V26.2L25 26.5")
    s.line("M14.8 21.5H21.2")
    s.line("M14.8 26.5V30.6L17 29L19.2 30.6V26.5")
    s.spark(18, 13.2, 4.0)


@sigil("history")
def _(s: Sigil) -> None:
    # An hourglass, the sand still falling.
    s.line("M9 5H23")
    s.line("M9 27H23")
    s.line("M10.5 5C10.5 10.8 14.6 13.6 16 16C14.6 18.4 10.5 21.2 10.5 27")
    s.line("M21.5 5C21.5 10.8 17.4 13.6 16 16C17.4 18.4 21.5 21.2 21.5 27")
    s.accents.append("M12.6 26H19.4L16 21.6Z")
    s.dot(16, 18.6, 0.55, "accent")
    s.dot(16, 20.2, 0.55, "accent")
    s.spark(26.5, 9, 2.4)
    s.spark(5.5, 23.5, 1.6)


@sigil("settings")
def _(s: Sigil) -> None:
    # A wheel with eight teeth.
    s.line(circle(15, 17.5, 6.0))
    s.line(circle(15, 17.5, 2.5))
    for k in range(8):
        a = math.radians(k * 45)
        s.line(
            f"M{f(15 + 6.0 * math.cos(a))} {f(17.5 + 6.0 * math.sin(a))}"
            f"L{f(15 + 8.3 * math.cos(a))} {f(17.5 + 8.3 * math.sin(a))}"
        )
    s.spark(25.5, 7.5, 3.0)


@sigil("tuner")
def _(s: Sigil) -> None:
    # A tuning fork that rings.
    s.line("M11.5 4.5V13C11.5 15 20.5 15 20.5 13V4.5")
    s.line("M16 14.8V27")
    s.line("M13 27H19")
    s.line(arc(20.5, 9, 4.0, -60, 60))
    s.line(arc(20.5, 9, 6.5, -55, 55))
    s.spark(7, 8, 2.2)
    s.spark(24.5, 21, 1.4)


@sigil("octave")
def _(s: Sigil) -> None:
    # Five notes set as a constellation.
    cx, cy, r = 15.5, 16.8, 10.6
    points = [
        (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
        for a in (-90, -18, 54, 126, 198)
    ]
    for i in (0, 2, 4, 1, 3):
        a, b = points[i], points[(i + 2) % 5]
        s.line(f"M{f(a[0])} {f(a[1])}L{f(b[0])} {f(b[1])}")
    for x, y in points[1:]:
        s.dot(x, y, 1.3)
    s.spark(points[0][0], points[0][1], 2.8)


@sigil("voicefx")
def _(s: Sigil) -> None:
    # Rings of a voice round a star.
    s.line(arc(16, 16, 8.5, 125, 235))
    s.line(arc(16, 16, 8.5, -55, 55))
    s.line(arc(16, 16, 12.5, 130, 230))
    s.line(arc(16, 16, 12.5, -50, 50))
    s.spark(16, 16, 4.2)


@sigil("radio")
def _(s: Sigil) -> None:
    # A beacon sending waves.
    s.line("M16 11V27")
    s.line("M11.5 27H20.5")
    s.line(arc(16, 9.5, 5, 150, 210))
    s.line(arc(16, 9.5, 8.5, 145, 215))
    s.line(arc(16, 9.5, 5, -30, 30))
    s.line(arc(16, 9.5, 8.5, -35, 35))
    s.dot(16, 9.5, 1.8, "accent")


@sigil("record")
def _(s: Sigil) -> None:
    # A seal with a drop of wax: the recorder.
    s.line(circle(16, 16, 10.5))
    s.dot(16, 16, 4.6, "accent")


@sigil("wifi")
def _(s: Sigil) -> None:
    # Three arcs over a point.
    s.line(arc(16, 22, 11, 225, 315))
    s.line(arc(16, 22, 7, 227, 313))
    s.dot(16, 21.5, 1.9)


# The accent of each tile: its star, its glow.
ACCENTS = {
    "dict": "#f2cc6e",
    "translate": "#86baff",
    "capture": "#74dfa4",
    "chat": "#bda0ff",
    "memo": "#ffa3b5",
    "read": "#ffbb70",
    "words": "#6fdcd4",
    "history": "#d4abff",
    "settings": "#a6c9ec",
    "tuner": "#8fe3a0",
    "octave": "#7fd0ff",
    "voicefx": "#ffe0a0",
    "radio": "#ff9fb0",
}


class Look:
    """One look: its inks, its ground and its frames."""

    def __init__(self, name: str, ink: str, glow: float, accents: dict) -> None:
        self.name = name
        self.ink = ink
        self.glow = glow
        self.accents = accents

    def accent(self, name: str) -> str:
        """The colour of a tile's star and glass: the look's, or the tile's own."""
        return self.accents.get(name) or ACCENTS.get(name) or self.ink

    def svg_icon(self, name: str, size: int, stroke: float) -> str:
        sigil = SIGILS[name]
        accent = self.accent(name)
        body = "".join(f'<path d="{d}"/>' for d in sigil.strokes)
        dots = "".join(
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" '
            f'fill="{accent if fill == "accent" else self.ink}" stroke="none"/>'
            for x, y, r, fill in sigil.dots
        )
        stars = "".join(f'<path d="{d}" fill="{accent}" stroke="none"/>' for d in sigil.accents)
        touched = "".join(f'<path d="{d}"/>' for d in sigil.touched)
        glow = ""
        if self.glow:
            glow = f'<g filter="url(#glow)" opacity="{self.glow}">{body}{stars}{dots}{touched}</g>'
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{size}" height="{size}" viewBox="0 0 32 32">'
            '<defs><filter id="glow" x="-40%" y="-40%" width="180%" height="180%">'
            '<feGaussianBlur stdDeviation="1.1"/></filter></defs>'
            f'<g stroke="{accent}">{glow}</g>'
            f'<g fill="none" stroke="{self.ink}" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</g>'
            f'<g fill="none" stroke="{accent}" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round">{touched}</g>{dots}{stars}</svg>'
        )


LOOKS: dict[str, Look] = {}


def look(name: str, ink: str, glow: float, accents: dict | None = None) -> None:
    LOOKS[name] = Look(name, ink, glow, accents or {})


look("night", ink="#ecdcae", glow=0.55)
look("glass", ink="#f3ead6", glow=0.6)
look(
    "letter",
    ink="#3a2a1b",
    glow=0.0,
    accents={
        "dict": "#9a6b1f",
        "translate": "#2f4f8f",
        "capture": "#1f6f4b",
        "chat": "#6d3f7a",
        "memo": "#a03a52",
        "read": "#a8561b",
        "words": "#1f6f6b",
        "history": "#5a3f8f",
        "settings": "#3f5566",
        "tuner": "#1f6f6b",
        "octave": "#2f4f8f",
        "voicefx": "#6d3f7a",
        "radio": "#a03a52",
        "record": "#8a1f2b",
    },
)
LOOKS["glass"].accents = {**ACCENTS, "record": "#c8384a"}
LOOKS["night"].accents = {**ACCENTS, "record": "#e04a5e"}


def stars(seed: int, count: int) -> str:
    """A fixed scatter of small stars, the same at every run."""
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        x, y = rng.uniform(0, 320), rng.uniform(0, 170)
        r = rng.choice((0.45, 0.5, 0.6, 0.75))
        out.append(
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="#fff6dc" '
            f'opacity="{f(rng.uniform(0.18, 0.6))}"/>'
        )
    for x, y, r in (
        (36, 150, 2.0),
        (292, 34, 1.7),
        (150, 120, 1.4),
        (250, 158, 1.5),
        (70, 60, 1.2),
    ):
        out.append(f'<path d="{spark_path(x, y, r)}" fill="#fff6dc" opacity="0.5"/>')
    return "".join(out)


def background(lk: Look) -> str:
    head = '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="170" viewBox="0 0 320 170">'
    if lk.name == "night":
        return head + (
            "<defs>"
            '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#05070f"/><stop offset="0.55" stop-color="#0a1028"/>'
            '<stop offset="1" stop-color="#121c42"/></linearGradient>'
            '<radialGradient id="neb" cx="0.2" cy="0.08" r="0.62">'
            '<stop offset="0" stop-color="#5a4cb0" stop-opacity="0.26"/>'
            '<stop offset="1" stop-color="#5a4cb0" stop-opacity="0"/></radialGradient>'
            '<radialGradient id="ember" cx="0.94" cy="0.98" r="0.46">'
            '<stop offset="0" stop-color="#c9963e" stop-opacity="0.14"/>'
            '<stop offset="1" stop-color="#c9963e" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="rule" x1="0" y1="0" x2="1" y2="0">'
            '<stop offset="0" stop-color="#d7b56c" stop-opacity="0"/>'
            '<stop offset="0.5" stop-color="#d7b56c" stop-opacity="0.55"/>'
            '<stop offset="1" stop-color="#d7b56c" stop-opacity="0"/></linearGradient>'
            "</defs>"
            '<rect width="320" height="170" fill="url(#sky)"/>'
            '<rect width="320" height="170" fill="url(#neb)"/>'
            '<rect width="320" height="170" fill="url(#ember)"/>'
            '<g fill="none" stroke="#d7b56c" opacity="0.08">'
            f'<path d="{circle(300, 196, 150)}"/><path d="{circle(300, 196, 118)}"/>'
            f'<path d="{circle(18, -12, 96)}"/></g>'
            + stars(7, 90)
            + '<rect x="6" y="17" width="308" height="1" fill="url(#rule)"/></svg>'
        )
    if lk.name == "glass":
        spokes = "".join(
            f'<path d="M160 150L{f(160 + 112 * math.cos(math.radians(a)))} '
            f'{f(150 + 112 * math.sin(math.radians(a)))}"/>'
            for a in range(0, 360, 30)
        )
        return head + (
            "<defs>"
            '<linearGradient id="wall" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#0a0910"/><stop offset="0.6" stop-color="#14111b"/>'
            '<stop offset="1" stop-color="#1b1720"/></linearGradient>'
            '<radialGradient id="candleL" cx="0" cy="1" r="0.5">'
            '<stop offset="0" stop-color="#ff9a3c" stop-opacity="0.13"/>'
            '<stop offset="1" stop-color="#ff9a3c" stop-opacity="0"/></radialGradient>'
            '<radialGradient id="candleR" cx="1" cy="1" r="0.5">'
            '<stop offset="0" stop-color="#ff9a3c" stop-opacity="0.13"/>'
            '<stop offset="1" stop-color="#ff9a3c" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="rule" x1="0" y1="0" x2="1" y2="0">'
            '<stop offset="0" stop-color="#d9c9a4" stop-opacity="0"/>'
            '<stop offset="0.5" stop-color="#d9c9a4" stop-opacity="0.5"/>'
            '<stop offset="1" stop-color="#d9c9a4" stop-opacity="0"/></linearGradient>'
            "</defs>"
            '<rect width="320" height="170" fill="url(#wall)"/>'
            '<g fill="none" stroke="#d9c9a4" opacity="0.055">'
            f'<path d="{circle(160, 150, 112)}"/><path d="{circle(160, 150, 90)}"/>'
            f'<path d="{circle(160, 150, 22)}"/>{spokes}</g>'
            '<rect width="320" height="170" fill="url(#candleL)"/>'
            '<rect width="320" height="170" fill="url(#candleR)"/>'
            + stars(11, 26).replace("#fff6dc", "#e9d9b0")
            + '<rect x="6" y="17" width="308" height="1" fill="url(#rule)"/></svg>'
        )
    # letter: parchment with a double rule, as a letter or a certificate
    rng = random.Random(23)
    blobs = "".join(
        f'<circle cx="{f(rng.uniform(0, 320))}" cy="{f(rng.uniform(0, 170))}" '
        f'r="{f(rng.uniform(18, 46))}" fill="#8a6438" opacity="{f(rng.uniform(0.015, 0.035))}"/>'
        for _ in range(26)
    )
    return head + (
        "<defs>"
        '<radialGradient id="sheet" cx="0.5" cy="0.42" r="0.8">'
        '<stop offset="0" stop-color="#faf3e2"/><stop offset="0.7" stop-color="#f3e9d3"/>'
        '<stop offset="1" stop-color="#e6d6b8"/></radialGradient>'
        "</defs>"
        '<rect width="320" height="170" fill="url(#sheet)"/>'
        f"{blobs}"
        '<g fill="none" stroke="#5a4430">'
        '<rect x="1.5" y="1.5" width="317" height="167" opacity="0.42"/>'
        '<rect x="3.5" y="3.5" width="313" height="163" opacity="0.22"/>'
        '<path d="M4 17.5H316" opacity="0.3"/></g>'
        f'<path d="{spark_path(160, 17.5, 2.6)}" fill="#5a4430" opacity="0.5"/>'
        '<rect x="154" y="17" width="12" height="1" fill="#f4ead4"/>'
        "</svg>"
    )


def hex_rgba(color: str, alpha: float) -> str:
    r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
    return f"rgba({r},{g},{b},{f(alpha)})"


def framed(w: int, h: int, ink: str, fill: str, radius: float, lit: str | None = None) -> str:
    """A plate with corner marks; `lit` adds an inner light and a brighter edge."""
    corner = 5.0
    marks = "".join(
        f'<path d="M{x} {y1}V{y}H{x1}"/>'
        for x, x1, y, y1 in (
            (0.75, 0.75 + corner, 0.75 + corner, 0.75),
            (w - 0.75, w - 0.75 - corner, 0.75 + corner, 0.75),
            (0.75, 0.75 + corner, h - 0.75 - corner, h - 0.75),
            (w - 0.75, w - 0.75 - corner, h - 0.75 - corner, h - 0.75),
        )
    )
    glow = (
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{f(radius)}" fill="{lit}" '
        'filter="url(#soft)"/>'
        if lit
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        '<defs><filter id="soft" x="-20%" y="-20%" width="140%" height="140%">'
        '<feGaussianBlur stdDeviation="4"/></filter></defs>'
        f"{glow}"
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="{f(radius)}" fill="{fill}" '
        f'stroke="{ink}" stroke-width="1"/>'
        f'<g fill="none" stroke="{ink}" stroke-width="1.5" stroke-linecap="square">{marks}</g>'
        "</svg>"
    )


def arch(w: int, h: int, hue: str, lit: bool) -> str:
    """A pointed window `w` by `h`: two arcs that meet in an apex, as a lancet has.

    Each side is an arc round a centre on the far side of the springing line,
    which is what makes the point. The apex sits APEX below the top edge.
    """
    mid = w / 2
    spring = h - FRAME_H + 27  # the shoulder: the sides are straight under it
    rise = spring - 3.0
    span = w - 5
    c = 0.75 * span - rise * rise / span
    rho = span - c
    left, right, top = 2.5, w - 2.5, 3.0
    outer = (
        f"M{f(left)} {h - 2.5}V{f(spring)}"
        f"A{f(rho)} {f(rho)} 0 0 1 {f(mid)} {f(top)}"
        f"A{f(rho)} {f(rho)} 0 0 1 {f(right)} {f(spring)}V{h - 2.5}Z"
    )
    # The inner line, 2.5 inside the outer one.
    rise_in = spring - 7.5
    c_in = 0.75 * span - rise_in * rise_in / span + 1.2
    rho_in = span - c_in
    inner = (
        f"M5.5 {h - 5.5}V{f(spring + 1)}"
        f"A{f(rho_in)} {f(rho_in)} 0 0 1 {f(mid)} 7.5"
        f"A{f(rho_in)} {f(rho_in)} 0 0 1 {f(w - 5.5)} {f(spring + 1)}V{h - 5.5}Z"
    )
    edge = "#fff0c8" if lit else "#d9c9a4"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        "<defs>"
        f'<radialGradient id="glass" cx="0.5" cy="0.42" r="0.62">'
        f'<stop offset="0" stop-color="{hue}" stop-opacity="{0.55 if lit else 0.3}"/>'
        '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
        "</defs>"
        f'<path d="{outer}" fill="rgba(255,255,255,0.025)"/>'
        f'<path d="{outer}" fill="url(#glass)"/>'
        f'<path d="{outer}" fill="none" stroke="{edge}" stroke-width="1.6" '
        'stroke-linejoin="round"/>'
        f'<path d="{inner}" fill="none" stroke="{edge}" stroke-width="0.8" opacity="0.4"/>'
        "</svg>"
    )


def glow(d: int, hue: str) -> str:
    """The light of one colour behind a sigil, `d` across, brightest in its middle."""
    c = d / 2
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{d}" height="{d}" viewBox="0 0 {d} {d}">'
        "<defs>"
        f'<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">'
        f'<stop offset="0" stop-color="{hue}" stop-opacity="0.42"/>'
        f'<stop offset="0.55" stop-color="{hue}" stop-opacity="0.16"/>'
        '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>'
        f'<circle cx="{c}" cy="{c}" r="{c}" fill="url(#glow)"/></svg>'
    )


TILE_KEYS = ("dict", "translate", "capture", "chat", "memo", "read", "words", "history", "settings")
PLAY_KEYS = ("record", "tuner", "octave", "voicefx", "radio")
# The plate of 查词典 is FRAME wide; the two beside it are PLATE wide; both are y 20 to 80.
FRAME, PLATE, FRAME_H = 124, 89, 60
CELL_H = 40  # the frame a press gives a flat tile
# edge, fill, lit fill, lit edge, inner light: the plates of a look.
PLATES = {
    "night": (
        "#c9a961",
        "rgba(255,255,255,0.025)",
        "rgba(255,220,130,0.15)",
        "#ffe4a3",
        "rgba(255,214,120,0.45)",
    ),
    "glass": (
        "#d9c9a4",
        "rgba(255,255,255,0.03)",
        "rgba(255,236,190,0.1)",
        "#fff0c8",
        "rgba(255,214,140,0.4)",
    ),
    "letter": (
        "#5a4430",
        "rgba(255,252,244,0.35)",
        "rgba(31,111,75,0.13)",
        "#1f6f4b",
        "rgba(31,111,75,0.22)",
    ),
}
# key, pixels across, stroke width in the 32 grid
SIGIL_SIZES = (
    ("dict", 30, 1.7),
    ("translate", 30, 1.7),
    ("capture", 30, 1.7),
    ("chat", 22, 2.0),
    ("memo", 22, 2.0),
    ("read", 22, 2.0),
    ("words", 22, 2.0),
    ("history", 22, 2.0),
    ("settings", 22, 2.0),
    ("tuner", 28, 1.7),
    ("octave", 28, 1.7),
    ("voicefx", 28, 1.7),
    ("radio", 28, 1.7),
    ("record", 14, 2.4),
    ("wifi", 14, 2.2),
)


def layers(lk: Look) -> dict[str, tuple[str, tuple[int, int, bool]]]:
    """Every picture of one look: its SVG and its size."""
    edge, fill, lit_fill, lit_edge, light = PLATES[lk.name]
    out: dict[str, tuple[str, tuple[int, int, bool]]] = {}
    out["bg"] = (background(lk), (320, 170, False))
    for name, w in (("frame-wide", FRAME), ("frame-tall", PLATE)):
        out[name] = (framed(w, FRAME_H, edge, fill, 4), (w, FRAME_H, True))
        out[f"{name}-lit"] = (framed(w, FRAME_H, lit_edge, lit_fill, 4, light), (w, FRAME_H, True))
    for name, w in (("cell-wide", FRAME), ("cell-tall", PLATE)):
        out[f"{name}-lit"] = (framed(w, CELL_H, lit_edge, lit_fill, 4, light), (w, CELL_H, True))
    out["card"] = (framed(150, 64, edge, fill, 5), (150, 64, True))
    out["card-lit"] = (framed(150, 64, lit_edge, lit_fill, 5, light), (150, 64, True))
    out["card-narrow"] = (framed(98, 64, edge, fill, 5), (98, 64, True))
    out["card-narrow-lit"] = (framed(98, 64, lit_edge, lit_fill, 5, light), (98, 64, True))
    if lk.name == "glass":
        for key, w in (("dict", FRAME), ("translate", PLATE), ("capture", PLATE)):
            for lit in (False, True):
                name = f"arch-{key}{'-lit' if lit else ''}"
                out[name] = (arch(w, FRAME_H, lk.accent(key), lit), (w, FRAME_H, True))
        for key in TILE_KEYS + PLAY_KEYS:
            out[f"glow-{key}"] = (glow(44, lk.accent(key)), (44, 44, True))
            if key in TILE_KEYS:
                out[f"haze-{key}"] = (glow(30, lk.accent(key)), (30, 30, True))
    for key, size, stroke in SIGIL_SIZES:
        out[f"sigil-{key}"] = (lk.svg_icon(key, size, stroke), (size, size, True))
    return out


def build(chrome: str, out: Path, wanted: list[str]) -> dict[str, bytes]:
    """Render every picture of the looks wanted, returning the PNG bytes by look and name."""
    rendered: dict[str, dict[str, bytes]] = {}
    with tempfile.TemporaryDirectory(prefix="spell-assets-") as tmp:
        work = Path(tmp)
        (work / "profile").mkdir()
        for name in wanted:
            rendered[name] = {}
            for layer, (svg, size) in layers(LOOKS[name]).items():
                svg_file = work / f"{name}-{layer}.svg"
                svg_file.write_text(svg, encoding="utf-8")
                rendered[name][layer] = render(chrome, svg_file, size, work)
    for name, files in rendered.items():
        (out / name).mkdir(parents=True, exist_ok=True)
        # Out with what an earlier version of this script drew and no longer does.
        for stale in (out / name).glob("*.png"):
            if f"{stale.stem}.png" not in files:
                stale.unlink()
        for layer, data in files.items():
            target = out / name / f"{layer}.png"
            staging = out / name / f".{layer}.part"
            staging.write_bytes(data)
            staging.replace(target)
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--look", action="append", choices=sorted(LOOKS), help="render only these")
    parser.add_argument(
        "--check", action="store_true", help="compare the PNGs with a fresh render; write nothing"
    )
    parser.add_argument("--chrome", default=os.environ.get("CHROME", DEFAULT_CHROME))
    args = parser.parse_args()

    chrome = args.chrome
    if not Path(chrome).is_file():
        print(f"Chrome not found at {chrome}: set CHROME to its path", file=sys.stderr)
        return 2
    wanted = args.look or sorted(LOOKS)

    if args.check:
        with tempfile.TemporaryDirectory(prefix="spell-assets-check-") as tmp:
            rendered = build(chrome, Path(tmp), wanted)
        stale = []
        for name, files in rendered.items():
            for layer, data in files.items():
                target = ASSETS / name / f"{layer}.png"
                if not target.is_file() or target.read_bytes() != data:
                    stale.append(target.relative_to(ROOT))
        for target in stale:
            print(f"STALE  {target} is not what scripts/build_spell_assets.py draws")
        print("up to date" if not stale else f"{len(stale)} file(s) out of date")
        return 1 if stale else 0

    rendered = build(chrome, ASSETS, wanted)
    biggest = 0
    for name, files in rendered.items():
        total = sum(len(data) for data in files.values())
        biggest = max(biggest, max(len(data) for data in files.values()))
        print(f"pen-ui/assets/spells/{name}/  {len(files)} files, {total} bytes")
    if biggest > FILE_LIMIT_BYTES:
        print(
            f"a picture is {biggest} bytes, over the {FILE_LIMIT_BYTES} byte ceiling",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
