#!/usr/bin/env python3
"""Draw the art of the home screen: gilt on midnight.

    scripts/build_home_art.py            write pen-ui/assets/home/*.png
    scripts/build_home_art.py --check    exit 1 when a PNG is not what this code draws

The owner rejected two rounds of flat line work as not refined enough
(2026-12-15) and asked for the stuff of the films' own graphic design: deep,
saturated grounds, very fine gold ornament, warm light against cool dark, and
letterspaced serif names in gold. So the home is drawn as a gilded object:

  light.png      a soft light from the top middle of the ground, drawn small
  frame.png      the border of the whole screen: a double gold rule, a scroll at
                 each corner, faint stars, the rule under the header
  med-46, 36    a medallion: a beaded gold ring round a dark glass disc; -lit
  plate-tall,   the cards: dark glass in a double gold rule, 96 by 124 and
  plate-wide    148 by 58; -lit when a finger rests on the card
  halo-54, 44   a breath of gold light round a card a finger rests on
  glow-<key>    the light of one colour inside a medallion, different for each
                 function (amber for the dictionary, sapphire for translation...)
  sig-<key>     the sigil of one function, drawn in gold with a sheen and a shadow
  label-<key>   the name of a function, baked in Noto Serif SC SemiBold, in gold
                 with a rim of light and a shadow, letterspaced; twenty pixels on
                 a tall card, sixteen on a wide one. No card says more
  title-<page>  the name of a page, in the header at the left

Everything but the labels is SVG shot by headless Chrome at exactly the panel's
size; the labels are drawn with Pillow at that size, letter by letter. The
ground itself is a QML gradient; the pictures carry what a gradient cannot.
Each file stays under 45,000 bytes: one file travels to the pen as one adb push.

Needs Chrome (CHROME, or the macOS default), Python 3.11, Pillow, numpy, and
the font in FONT_DIR (tools/ui_preview/fonts.sh fetches it).
"""

from __future__ import annotations

import argparse
import io
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_magic_assets import DEFAULT_CHROME, render  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pen-ui" / "assets" / "home"
FONT_DIR = Path(os.environ.get("FONT_DIR", Path.home() / ".cache" / "pen-hub" / "fonts"))
LABEL_FONT = FONT_DIR / "NotoSerifSC-SemiBold.otf"
FILE_LIMIT_BYTES = 45_000

# Antique gold, top to bottom: the sheen, the metal, the depth.
GOLD = ("#f9e7b0", "#e3c06a", "#c79a3c", "#8c6620")
INK = "#120c04"
GLASS_TOP, GLASS_BOTTOM = "#1a2350", "#0a0e24"

# The light inside each medallion.
HUES = {
    "dict": "#ffb63d",
    "translate": "#4f9dff",
    "capture": "#4fe0a0",
    "chat": "#b08cff",
    "memo": "#ff86a6",
    "words": "#4fdcd0",
    "history": "#d79cff",
    "settings": "#9cc4ff",
    "record": "#ff5a6e",
    "tuner": "#7fe89a",
    "octave": "#7cc8ff",
    "voicefx": "#ffe08a",
    "radio": "#ff9fb8",
    "dictation": "#8fe6ff",
    "library": "#ffc35a",
    "copycat": "#ff9f6e",
    "lanes": "#7cf2cf",
    "line": "#9fb8ff",
    "sums": "#ffd76e",
    "cards": "#ff9ccf",
    "poem": "#b6f07a",
    "idiom": "#c9a6ff",
}
# 常用 and 背一背 stand tall cards. 对话翻译, 语音速记 and 识图朗读 keep their tall
# pictures on the wide cards of 说与听 (the trunk, 2026-12-17: their names at 20 px
# fit the 90 px a wide card gives); every other card of a page of four is wide.
TALL = ("dict", "chat", "record", "translate", "memo", "capture", "cards", "poem", "idiom")
WIDE = (
    "library",
    "words",
    "dictation",
    "history",
    "settings",
    "tuner",
    "octave",
    "voicefx",
    "radio",
    "copycat",
    "lanes",
    "line",
    "sums",
)
NAMES = {
    "dict": "查词典",
    "translate": "对话翻译",
    "capture": "识图朗读",
    "chat": "AI 聊天",
    "memo": "语音速记",
    "library": "我的音乐",
    "words": "生词本",
    "history": "历史记录",
    "settings": "设置",
    "record": "录音",
    "tuner": "调音器",
    "octave": "音乐工具箱",
    "voicefx": "变声魔法",
    "radio": "城市电台",
    "dictation": "听写",
    "copycat": "节奏闯关",
    "lanes": "节奏大师",
    "line": "跳舞的线",
    "sums": "听算口算",
    "cards": "单词卡",
    "poem": "古诗接句",
    "idiom": "成语接龙",
}
TITLES = ("常用", "说与听", "记录与设置", "音乐", "游戏", "背一背")


def f(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def spark_path(cx: float, cy: float, r: float, waist: float = 0.2) -> str:
    w = waist * r
    return (
        f"M{f(cx)} {f(cy - r)}Q{f(cx + w)} {f(cy - w)} {f(cx + r)} {f(cy)}"
        f"Q{f(cx + w)} {f(cy + w)} {f(cx)} {f(cy + r)}"
        f"Q{f(cx - w)} {f(cy + w)} {f(cx - r)} {f(cy)}"
        f"Q{f(cx - w)} {f(cy - w)} {f(cx)} {f(cy - r)}Z"
    )


def arc(cx: float, cy: float, r: float, a0: float, a1: float) -> str:
    x0, y0 = cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
    large, sweep = int(abs(a1 - a0) > 180), int(a1 > a0)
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
    """One sigil: strokes in gold, and stars and moons as jewels."""

    def __init__(self) -> None:
        self.strokes: list[str] = []  # a stroke may begin with ENCHANT: and take the jewel
        self.dots: list[tuple[float, float, float, str]] = []
        self.jewels: list[str] = []

    def line(self, d: str) -> None:
        self.strokes.append(d)

    def enchant(self, d: str) -> None:
        self.strokes.append("ENCHANT:" + d)

    def dot(self, cx: float, cy: float, r: float, jewel: bool = False) -> None:
        self.dots.append((cx, cy, r, "jewel" if jewel else "gold"))

    def spark(self, cx: float, cy: float, r: float) -> None:
        self.jewels.append(spark_path(cx, cy, r))


SIGILS: dict[str, Sigil] = {}


def sigil(name: str):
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
    # Two speech scrolls; what leaves one arrives in the other as a jewel.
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
    # The eye that reads, with a jewel for what it lights on.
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
    s.jewels.append("M14.6 8.4A5.2 5.2 0 1 0 20.6 15.6A4 4 0 1 1 14.6 8.4Z")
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


@sigil("words")
def _(s: Sigil) -> None:
    # A closed book with a jewel on its cover and a ribbon.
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
    s.jewels.append("M12.6 26H19.4L16 21.6Z")
    s.dot(16, 18.6, 0.55, True)
    s.dot(16, 20.2, 0.55, True)


@sigil("library")
def _(s: Sigil) -> None:
    # A lyre: two arms rising from one foot to a yoke, and the strings between.
    # A wide card's sigil is drawn at 26 px, so everything stays within 8..24.
    s.line("M11.5 25.5H20.5")
    s.line("M12.5 25.5C10 23.5 9 20 9.5 16.5C10 13.5 11 10.5 12.5 8.5")
    s.line("M19.5 25.5C22 23.5 23 20 22.5 16.5C22 13.5 21 10.5 19.5 8.5")
    s.line("M11.5 8.5H20.5")
    s.line("M13.5 8.5V21.5")
    s.line("M16 8.5V21.5")
    s.line("M18.5 8.5V21.5")
    s.line("M13.5 21.5H18.5")
    s.spark(16, 15, 2.2)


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
    s.dot(16, 9.5, 1.8, True)


@sigil("record")
def _(s: Sigil) -> None:
    # A seal: the recorder.
    s.line(circle(16, 16, 10.5))
    s.line(circle(16, 16, 7.2))
    s.spark(16, 16, 4.2)


@sigil("dictation")
def _(s: Sigil) -> None:
    # A pencil at work on a ruled sheet: the lines it has written.
    s.line("M19.5 22.5L22.78 19.71L29.91 6.25L27.09 4.75L19.96 18.21Z")
    s.line("M22.78 19.71L19.96 18.21")
    s.line("M28.74 8.46L25.92 6.96")
    s.line("M5 12.5H14.5")
    s.line("M5 17.5H11.5")
    s.line("M5 22.5H17")
    s.spark(5.5, 5.5, 2.4)


@sigil("copycat")
def _(s: Sigil) -> None:
    # A call that goes out from the left, and the answer that comes back from the right.
    s.line(arc(5.5, 16, 9, -62, 62))
    s.line(arc(5.5, 16, 5, -62, 62))
    s.dot(5.5, 16, 1.6)
    s.line(arc(26.5, 16, 6.5, 118, 242))
    s.dot(26.5, 16, 1.6)
    s.spark(16, 16, 2.6)


@sigil("lanes")
def _(s: Sigil) -> None:
    # Two lanes, a bar falling in each, and the line they land on.
    s.line("M10.5 4V24")
    s.line("M21.5 4V24")
    s.line("M7.5 10.5H13.5")
    s.line("M18.5 17.5H24.5")
    s.line("M4.5 27.5H27.5")
    s.spark(16, 20.5, 2.4)


@sigil("line")
def _(s: Sigil) -> None:
    # The line that turns at each corner of its track.
    s.line("M4.5 25L12.5 17H19.5L26.5 10")
    s.dot(4.5, 25, 1.8)
    s.dot(12.5, 17, 1.2)
    s.dot(19.5, 17, 1.2)
    s.spark(26.5, 10, 2.8)


@sigil("sums")
def _(s: Sigil) -> None:
    # A sum heard, not read: a ring round a plus, and the answer as a jewel.
    s.line(circle(16, 17, 10.5))
    s.line("M16 11.5V22.5")
    s.line("M10.5 17H21.5")
    s.spark(25.5, 6.5, 2.6)


@sigil("cards")
def _(s: Sigil) -> None:
    # Two word cards, one behind the other, and what is remembered as a jewel.
    s.line(round_rect(5, 10, 14, 16, 2.5))
    s.line(round_rect(13, 6, 14, 16, 2.5))
    s.line("M16.5 11.5H23.5")
    s.line("M16.5 15H21.5")
    s.spark(25.5, 26.5, 2.4)


@sigil("poem")
def _(s: Sigil) -> None:
    # A scroll with its lines, and the moon over it.
    s.line(round_rect(6.5, 8.5, 19, 17, 2))
    s.line("M10.5 13.5H21.5")
    s.line("M10.5 17.5H18.5")
    s.line("M10.5 21.5H16")
    s.spark(26, 5.5, 2.6)


@sigil("idiom")
def _(s: Sigil) -> None:
    # Four links of a chain, one a character of the idiom.
    for cx in (6, 12.7, 19.4, 26.1):
        s.line(circle(cx, 17, 3.6))
    s.spark(16, 6.5, 2.6)


def svg_wifi_mark() -> str:
    """The status bar's Wi-Fi mark: three flat cream arcs over a point, drawn
    at four times and downscaled to the bar's 14 px. The card-sigil machinery
    (gold metal over a dark ink edge) turns to mush at 14, and the 32-grid
    arcs clipped to a corner speck there — the owner found the mark empty,
    2026-12-19."""
    cream = "#f1e4c0"
    head = SVG_HEAD.format(w=56, h=56)
    return (
        head
        + f'<path d="{arc(28, 46.4, 22, 225, 315)}" fill="none" stroke="{cream}" '
        + 'stroke-width="6.4" stroke-linecap="round"/>'
        + f'<path d="{arc(28, 46.4, 12.6, 227, 313)}" fill="none" stroke="{cream}" '
        + 'stroke-width="5.6" stroke-linecap="round"/>'
        + f'<circle cx="28" cy="45.6" r="4.4" fill="{cream}"/>'
        + "</svg>"
    )


SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'


def gold_gradient(ident: str) -> str:
    stops = "".join(
        f'<stop offset="{o}" stop-color="{c}"/>'
        for o, c in zip(("0", "0.45", "0.8", "1"), GOLD, strict=True)
    )
    return f'<linearGradient id="gold{ident}" x1="0" y1="0" x2="0" y2="1">{stops}</linearGradient>'


def jewel_gradient(ident: str, hue: str) -> str:
    r, g, b = rgb(hue)
    light = "#{:02x}{:02x}{:02x}".format(*(min(255, v + 90) for v in (r, g, b)))
    return (
        f'<linearGradient id="jewel{ident}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{light}"/>'
        f'<stop offset="1" stop-color="{hue}"/></linearGradient>'
    )


def svg_sigil(key: str, size: int, stroke: float) -> str:
    """A sigil in gold: a dark edge under it, the metal, a sheen along its upper
    edge, and its stars and moons as jewels. At the panel's size a blurred
    shadow is a smudge, so the edge is drawn crisp."""
    s = SIGILS[key]
    plain = "".join(f'<path d="{d}"/>' for d in s.strokes if not d.startswith("ENCHANT:"))
    voice = "".join(f'<path d="{d[8:]}"/>' for d in s.strokes if d.startswith("ENCHANT:"))
    dots = "".join(
        f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="url(#jewel)" '
        f'stroke="{INK}" stroke-width="0.5"/>'
        if kind == "jewel"
        else f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="url(#gold)"/>'
        for x, y, r, kind in s.dots
    )
    jewels = "".join(
        f'<path d="{d}" fill="url(#jewel)" stroke="{INK}" stroke-width="0.6" '
        f'stroke-linejoin="round"/>'
        for d in s.jewels
    )
    return "".join(
        (
            SVG_HEAD.format(w=size, h=size),
            "<defs>",
            gold_gradient(""),
            jewel_gradient("", HUES.get(key, "#fff0c0")),
            "</defs>",
            f'<g fill="none" stroke="{INK}" stroke-width="{f(stroke + 0.9)}"'
            'stroke-linecap="round" '
            f'stroke-linejoin="round" opacity="0.6" transform="translate(0.2 0.7)">',
            plain,
            voice,
            "</g>",
            f'<g fill="none" stroke="url(#gold)" stroke-width="{f(stroke)}" stroke-linecap="round" '
            f'stroke-linejoin="round">',
            plain,
            "</g>",
            f'<g fill="none" stroke="url(#jewel)" stroke-width="{f(stroke)}"'
            'stroke-linecap="round" '
            f'stroke-linejoin="round">',
            voice,
            "</g>",
            f'<g fill="none" stroke="#fff6d8" stroke-width="{f(stroke * 0.32)}"'
            'stroke-linecap="round" '
            f'stroke-linejoin="round" opacity="0.6" transform="translate(-0.2 -0.35)">',
            plain,
            "</g>",
            dots,
            jewels,
            "</svg>",
        )
    )


def svg_medallion(d: int, lit: bool) -> str:
    """A beaded gold ring round a dark glass disc; lit, the gold brightens and the
    glass warms."""
    c = d / 2
    ring = "#ffe9a8" if lit else "#d9b25a"
    glass = "#27346c" if lit else GLASS_TOP
    beads = "".join(
        f'<circle cx="{f(c + (c - 3.3) * math.cos(math.radians(a)))}" '
        f'cy="{f(c + (c - 3.3) * math.sin(math.radians(a)))}" r="0.55" fill="url(#gold)"/>'
        for a in range(0, 360, 15 if d >= 30 else 24)
    )
    return "".join(
        (
            SVG_HEAD.format(w=d, h=d),
            "<defs>",
            gold_gradient("m"),
            f'<radialGradient id="glassm" cx="0.5" cy="0.45" r="0.5">'
            f'<stop offset="0" stop-color="{glass}"/><stop offset="1" stop-color="{GLASS_BOTTOM}"/>'
            "</radialGradient>",
            "</defs>",
            f'<ellipse cx="{c}" cy="{f(c + 1.2)}" rx="{f(c - 2)}" ry="{f(c - 2.6)}" fill="#000" '
            'opacity="0.45" filter="url(#soft)"/>',
            f'<circle cx="{c}" cy="{c}" r="{f(c - 2.2)}" fill="url(#glassm)"/>',
            f'<circle cx="{c}" cy="{c}" r="{f(c - 1.1)}" fill="none" stroke="{ring}" '
            'stroke-width="1.1"/>',
            f'<circle cx="{c}" cy="{c}" r="{f(c - 2.2)}" fill="none" stroke="{GOLD[3]}" '
            'stroke-width="0.6"/>',
            beads,
            f'<path d="{arc(c, c, c - 1.1, 200, 250)}" fill="none" stroke="#fff6d8" '
            'stroke-width="0.5" '
            'opacity="0.8"/>',
            "</svg>",
        )
    )


def svg_halo(d: int) -> str:
    """A breath of gold light round a tile a finger rests on."""
    c = d / 2
    return "".join(
        (
            SVG_HEAD.format(w=d, h=d),
            '<radialGradient id="h" cx="0.5" cy="0.5" r="0.5">'
            '<stop offset="0.3" stop-color="#ffdf9a" stop-opacity="0.5"/>'
            '<stop offset="0.7" stop-color="#ffdf9a" stop-opacity="0.16"/>'
            '<stop offset="1" stop-color="#ffdf9a" stop-opacity="0"/></radialGradient>',
            f'<circle cx="{c}" cy="{c}" r="{c}" fill="url(#h)"/></svg>',
        )
    )


def svg_glow(d: int, hue: str) -> str:
    c = d / 2
    return "".join(
        (
            SVG_HEAD.format(w=d, h=d),
            f'<radialGradient id="g" cx="0.5" cy="0.5" r="0.5">'
            f'<stop offset="0" stop-color="{hue}" stop-opacity="0.62"/>'
            f'<stop offset="0.55" stop-color="{hue}" stop-opacity="0.22"/>'
            '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>',
            f'<circle cx="{c}" cy="{c}" r="{c}" fill="url(#g)"/></svg>',
        )
    )


def svg_light() -> str:
    """A soft light from the top middle of the ground, drawn small: the home
    stretches it to the screen, and a soft gradient loses nothing by that. The
    file is a few kilobytes where at full size it is forty."""
    return "".join(
        (
            SVG_HEAD.format(w=80, h=43),
            "<defs>"
            '<radialGradient id="light" cx="0.5" cy="0" r="0.95">'
            '<stop offset="0" stop-color="#4a5aa8" stop-opacity="0.4"/>'
            '<stop offset="0.5" stop-color="#2a3470" stop-opacity="0.14"/>'
            '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
            "</defs>",
            '<rect width="80" height="43" fill="url(#light)"/></svg>',
        )
    )


CURLS = (
    '<path d="M6.5 6.5C6.5 12.5 9.5 16 15.5 16C19 16 21.2 14 21.2 11.4C21.2 9.2 19.6 7.6 17.5 7.6'
    'C15.9 7.6 14.8 8.7 14.8 10.2"/>'
    '<path d="M6.5 6.5C12.5 6.5 16 9.5 16 15.5"/>'
    '<path d="M11.6 6.5C11.6 9.2 9.2 11.6 6.5 11.6"/>'
    '<path d="M18.5 16C20.5 17.8 23.2 17.8 25 16.4C24.6 14.6 23 13.4 21.2 13.4"/>'
)


def svg_frame() -> str:
    """The border of the screen: two gold rules, a scroll at each corner, faint
    stars, the rule under the header with a star at its middle, and three arcs
    round a centre above the screen, as an astrolabe at the edge of sight."""
    rng = random.Random(5)
    arcs = "".join(
        f'<path d="{arc(160, -30, r, 30, 150)}" opacity="{o}"/>'
        for r, o in ((78, "0.09"), (104, "0.07"), (130, "0.05"))
    )
    stars = "".join(
        f'<circle cx="{f(rng.uniform(6, 314))}" cy="{f(rng.uniform(20, 164))}" '
        f'r="{f(rng.choice((0.4, 0.5, 0.6)))}" fill="#fff3cf" '
        f'opacity="{f(rng.uniform(0.12, 0.4))}"/>'
        for _ in range(46)
    )
    stars += "".join(
        f'<path d="{spark_path(x, y, r)}" fill="#fff3cf" opacity="0.4"/>'
        for x, y, r in ((34, 160, 1.3), (286, 28, 1.2), (160, 100, 1.0), (292, 150, 1.1))
    )
    scroll = (
        '<g fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round" '
        f'opacity="0.5" filter="url(#soft)" transform="translate(0.5 0.8)">{CURLS}</g>'
        f'<g fill="none" stroke="url(#gold)" stroke-width="1.05" stroke-linecap="round" '
        f'stroke-linejoin="round">{CURLS}</g>'
        '<circle cx="6.5" cy="6.5" r="1.6" fill="url(#gold)" stroke="#120c04" stroke-width="0.5"/>'
    )
    # Each corner carries the scroll, kept within about 19 pixels of the corner.
    corners = "".join(
        f'<g transform="{t} scale(0.82)">{scroll}</g>'
        for t in (
            "",
            "translate(320 0) scale(-1 1)",
            "translate(0 170) scale(1 -1)",
            "translate(320 170) scale(-1 -1)",
        )
    )
    mid = "".join(f'<circle cx="{x}" cy="85" r="1" fill="url(#gold)"/>' for x in (4, 316))
    return "".join(
        (
            SVG_HEAD.format(w=320, h=170),
            "<defs>",
            gold_gradient(""),
            '<filter id="soft" x="-40%" y="-40%" width="180%" height="180%">'
            '<feGaussianBlur stdDeviation="0.7"/></filter>',
            '<linearGradient id="hr" x1="0" y1="0" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{GOLD[2]}" stop-opacity="0"/>'
            f'<stop offset="0.5" stop-color="{GOLD[1]}" stop-opacity="0.9"/>'
            f'<stop offset="1" stop-color="{GOLD[2]}" stop-opacity="0"/></linearGradient>',
            "</defs>",
            f'<g fill="none"><rect x="0.5" y="0.5" width="319" height="169" stroke="{GOLD[3]}" '
            'stroke-width="1"/>'
            f'<path d="M3.5 166.5V3.5H316.5" stroke="{GOLD[0]}" stroke-width="1"/>'
            f'<path d="M4.5 166.5V4.5H316.5" stroke="{GOLD[2]}" stroke-width="0.6"/>'
            f'<path d="M3.5 166.5H316.5V3.5" stroke="{GOLD[3]}" stroke-width="1"/></g>',
            f'<g fill="none" stroke="#d9b25a">{arcs}</g>',  # an astrolabe at the edge of sight
            corners,
            mid,
            stars,
            '<rect x="8" y="18" width="304" height="1" fill="url(#hr)"/>',
            "</svg>",
        )
    )


def svg_plate(w: int, h: int, lit: bool) -> str:
    """A card of the second page: dark glass in a double gold rule, a stud at each
    corner."""
    rule = "#ffe9a8" if lit else "#d9b25a"
    studs = "".join(
        f'<circle cx="{x}" cy="{y}" r="0.9" fill="url(#gold)"/>'
        for x in (1.5, w - 1.5)
        for y in (1.5, h - 1.5)
    )
    return "".join(
        (
            SVG_HEAD.format(w=w, h=h),
            "<defs>",
            gold_gradient("p"),
            '<radialGradient id="glassp" cx="0.5" cy="0.4" r="0.7">'
            f'<stop offset="0" stop-color="{"#2a3778" if lit else "#1b2452"}"/>'
            '<stop offset="1" stop-color="#0c1030"/></radialGradient>',
            "</defs>",
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="3" fill="url(#glassp)" '
            f'stroke="{rule}" stroke-width="1"/>',
            f'<rect x="2.5" y="2.5" width="{w - 5}" height="{h - 5}" rx="2" fill="none" '
            f'stroke="{GOLD[3]}" stroke-width="0.6"/>',
            studs,
            "</svg>",
        )
    )


def bake(text: str, size: int, spacing: float, fill: tuple[str, str], shadow: bool) -> bytes:
    """Text in the serif at the panel's own size: gold from `fill[0]` down to
    `fill[1]`, `spacing` pixels between the letters, a rim of light along the
    upper edge of every letter and, with `shadow`, a shadow under them."""
    font = ImageFont.truetype(str(LABEL_FONT), size)
    widths = [font.getlength(ch) for ch in text]
    width = int(sum(widths) + spacing * (len(text) - 1)) + 4
    mask = Image.new("L", (width, size * 2), 0)
    draw = ImageDraw.Draw(mask)
    x = 2.0
    for ch, w in zip(text, widths, strict=True):
        draw.text((round(x), 2), ch, font=font, fill=255)
        x += w + spacing
    mask = mask.crop(mask.getbbox())
    w, h = mask.size
    picture = Image.new("RGBA", (w, h + 1), (0, 0, 0, 0))
    if shadow:
        under = Image.new("L", picture.size, 0)
        under.paste(mask, (0, 1))
        dark = Image.new("RGBA", picture.size, (4, 2, 0, 0))
        dark.putalpha(under.point(lambda v: v * 170 // 255))
        picture = Image.alpha_composite(picture, dark)
    gold = Image.new("RGBA", (w, h))
    top, bottom = rgb(fill[0]), rgb(fill[1])
    gd = ImageDraw.Draw(gold)
    for y in range(h):
        t = y / max(1, h - 1)
        shade = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        gd.line([(0, y), (w, y)], fill=shade + (255,))
    gold.putalpha(mask)
    picture.alpha_composite(gold, (0, 0))
    above = Image.new("L", (w, h), 0)
    above.paste(mask, (0, 1))
    rim = np.clip(np.asarray(mask, dtype="int16") - np.asarray(above, dtype="int16"), 0, 255)
    light = Image.new("RGBA", (w, h), (255, 246, 214, 0))
    light.putalpha(Image.fromarray(rim.astype("uint8")).point(lambda v: v * 150 // 255))
    picture.alpha_composite(light, (0, 0))
    out = io.BytesIO()
    picture.save(out, "PNG", optimize=True)
    return out.getvalue()


# name: SVG with its size, or PNG bytes already made (None for the size).
Layer = tuple[bytes | str, tuple[int, int, bool] | None]


def layers() -> dict[str, Layer]:
    """Every picture of the home.

    A tall card (96 by 124) stands a medallion of 46 over its name, in twenty
    pixels; a wide card (148 by 58) has a medallion of 36 beside its name, in
    sixteen, with a sigil of 34 and of 26. No card says more than its name: the
    owner asked for no line under the names (2026-12-15). A finger resting on a
    card lights its plate and a breath of gold round the medallion. The names of
    the pages are thirteen.
    """
    gold = ("#f9e7b0", "#b8892e")
    out: dict[str, Layer] = {}
    out["light"] = (svg_light(), (80, 43, True))
    out["frame"] = (svg_frame(), (320, 170, True))
    for lit in (False, True):
        for d in (46, 36):
            out[f"med-{d}{'-lit' if lit else ''}"] = (svg_medallion(d, lit), (d, d, True))
        out[f"plate-tall{'-lit' if lit else ''}"] = (svg_plate(96, 124, lit), (96, 124, True))
        out[f"plate-wide{'-lit' if lit else ''}"] = (svg_plate(148, 58, lit), (148, 58, True))
    for d in (54, 44):
        out[f"halo-{d}"] = (svg_halo(d), (d, d, True))
    sizes = [(k, 40, 34, 2.1) for k in TALL] + [(k, 30, 26, 2.4) for k in WIDE]
    for key, d, size, stroke in sizes:
        out[f"glow-{key}"] = (svg_glow(d, HUES[key]), (d, d, True))
        out[f"sig-{key}"] = (svg_sigil(key, size, stroke), (size, size, True))
    for key in TALL:
        out[f"label-{key}"] = (bake(NAMES[key], 20, 2, gold, True), None)
    for key in WIDE:
        out[f"label-{key}"] = (bake(NAMES[key], 16, 1.5, gold, True), None)
    for page, title in enumerate(TITLES):
        out[f"title-{page}"] = (bake(title, 13, 2, gold, True), None)
    out["sig-wifi"] = (svg_wifi_mark(), (56, 56, True))
    return out


def draw(chrome: str, work: Path) -> dict[str, bytes]:
    """Draw every layer; a screenshot that hangs or fails is tried twice more,
    because headless Chrome now and then hangs on one page."""
    (work / "profile").mkdir()
    made: dict[str, bytes] = {}
    downscale = {"sig-wifi": 14}  # drawn at four times, delivered at the bar's 14
    for name, (art, size) in layers().items():
        if size is None:
            made[f"{name}.png"] = art  # type: ignore[assignment]
            continue
        svg = work / f"{name}.svg"
        svg.write_text(art, encoding="utf-8")  # type: ignore[arg-type]
        for attempt in range(3):
            try:
                made[f"{name}.png"] = render(chrome, svg, size, work)  # type: ignore[arg-type]
                if name in downscale:
                    side = downscale[name]
                    image = Image.open(work / f"{name}.png")
                    image.resize((side, side), Image.LANCZOS).save(work / f"{name}.png")
                break
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                if attempt == 2:
                    raise
                print(f"{name}: {type(error).__name__}, drawing it again", file=sys.stderr)
    return made


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--check", action="store_true", help="compare the PNGs with a fresh draw; write nothing"
    )
    parser.add_argument("--chrome", default=os.environ.get("CHROME", DEFAULT_CHROME))
    args = parser.parse_args()

    if not LABEL_FONT.is_file():
        print(f"no {LABEL_FONT.name} in {FONT_DIR}: run tools/ui_preview/fonts.sh", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="home-art-") as tmp:
        made = draw(args.chrome, Path(tmp))
    name, data = max(made.items(), key=lambda kv: len(kv[1]))
    if len(data) > FILE_LIMIT_BYTES:
        print(f"{name} is {len(data)} bytes, over {FILE_LIMIT_BYTES}", file=sys.stderr)
        return 1
    if args.check:
        stale = sorted(
            n for n, d in made.items() if not (OUT / n).is_file() or (OUT / n).read_bytes() != d
        )
        for n in stale:
            print(f"STALE  pen-ui/assets/home/{n}")
        print("up to date" if not stale else f"{len(stale)} file(s) out of date")
        return 1 if stale else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):  # out with what an earlier draw left
        if old.name not in made:
            old.unlink()
    for n, d in made.items():
        staging = OUT / f".{n}.part"
        staging.write_bytes(d)
        staging.replace(OUT / n)
    total = sum(len(d) for d in made.values())
    print(f"pen-ui/assets/home: {len(made)} files, {total} bytes, largest {name} {len(data)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
