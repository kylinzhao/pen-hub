"""设置's own volume page: the dedicated adjuster behind the 设置 card.

The 设置 card opened the stock settings page, where the volume is one small
row among ten; the owner asked (2026-12-19) for a dedicated adjuster inside
设置, so the card now opens VolumePage.qml — − and + as wide as the page
allows, the level as ten blocks and a number, and the stock settings one tap
deeper under 更多设置. The pen is not here, so what these checks hold, on this
Mac:

- the page as text: JavaScript 5 for the pen's Qt 5.9, the tree-sitter QML
  parser, the keys wired through VolumeKeys with adjusts (a tap of 音量减 is
  quieter, of 音量加 louder, and the factory's own step is overridden by the
  absolute value the page sets), 更多设置 still pushing the stock page, nothing
  running at rest;
- what the page computes, under Node: the read of configManager.volume on
  both scales (the carved stock scale 0–10 and a build that keeps 0–100,
  stepped ten at a time, as RadioPage's pills do), the ends held, an unknown
  value left unknown until a key or a finger speaks, and back popping the
  stack;
- VolumeKeys' adjusts switch: without it the level the factory stepped is
  put back, as the twelve pages that talk and step have always had.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_unified import ES6, qml_tree, tappables

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
# The tree-sitter QML parser that scripts/qml_syntax_check.sh builds on this
# Mac (a scratch directory; absent elsewhere, and then these checks are
# skipped).
TREE_SITTER = Path(os.environ.get("PEN_UI_TREE_SITTER_DIR", "/tmp/pen-ui-tree-sitter"))


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def test_the_page_is_javascript_5_for_the_pens_qt_5_9():
    assert not ES6.search(read("VolumePage.qml"))


@pytest.mark.skipif(
    not (TREE_SITTER / "qmljs.dylib").exists(), reason="no tree-sitter QML parser on this Mac"
)
def test_the_qml_parses():
    run = subprocess.run(
        [
            str(TREE_SITTER / "node_modules/tree-sitter-cli/tree-sitter"),
            "parse",
            "-l",
            str(TREE_SITTER / "qmljs.dylib"),
            "--lang-name",
            "qmljs",
            str(UNIFIED / "VolumePage.qml"),
        ],
        capture_output=True,
        text=True,
    )
    assert run.stdout.startswith("(program"), run.stderr
    assert not re.search(r"\((ERROR|MISSING|UNEXPECTED)", run.stdout), run.stdout


def test_a_child_can_read_and_tap_the_page():
    """The floors of AGENTS.md, held by the shared rule test too; here also
    that every tap target is named by what it does."""
    source = read("VolumePage.qml")
    sizes = [int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", source)]
    assert sizes and min(sizes) >= 14
    areas = tappables(source, qml_tree(source)[0])
    assert len(areas) == 4, "back, quieter, louder, 更多设置"
    for head, height in areas:
        assert height is not None and height >= 44, f"{head}: 44 px or more high"


def test_the_keys_adjust_and_the_stock_settings_stay_reachable():
    source = read("VolumePage.qml")
    keys = re.search(r"\n    VolumeKeys \{.*?\n    \}\n", source, re.S)
    assert keys, "VolumeKeys"
    assert "adjusts: true" in keys.group(0), "the taps adjust, nothing is put back"
    assert 'onTapped: page.stepVolume(key === "down" ? -1 : 1)' in keys.group(0), (
        "音量减 quieter, 音量加 louder"
    )
    assert "onBack: page.goBack()" in keys.group(0)
    assert "PenSettings.pageStack.pushPage(PenSettings.page_sys_settings)" in source, (
        "更多设置 reaches the stock settings"
    )
    assert "onVisibleChanged: if (visible) page.readVolume()" in source, (
        "the stock app may have stepped the volume while the page was under another"
    )
    assert "Timer" not in source, "nothing runs on its own at rest"


def test_the_keys_put_the_level_back_only_where_taps_are_navigation():
    source = read("VolumeKeys.qml")
    assert "property bool adjusts: false" in source, "the default is the old way"
    announced = re.search(r"\n    function _announced\(key\) \{.*?\n    \}\n", source, re.S)
    assert announced, "_announced"
    assert "if (!keys.adjusts)" in announced.group(0)
    assert "devManager.setVolume(keys._level)" in announced.group(0), (
        "the talking and stepping pages still put the level back"
    )


# ---- what the page computes, run outside QML ----


def functions() -> str:
    """The page's functions as JavaScript 5 text, each put on `page`, the
    page's own object as the harness has it."""
    source = read("VolumePage.qml")
    found = list(re.finditer(r"\n    function (\w+)\([^)]*\) \{.*?\n    \}\n", source, re.S))
    assert found, "functions"
    return "".join(f.group(0) for f in found) + "".join(
        f"\npage.{f.group(1)} = {f.group(1)}" for f in found
    )


needs_node = pytest.mark.skipif(
    not shutil.which("node"), reason="needs Node to run the page's JavaScript"
)


def in_node(script: str) -> None:
    subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30, check=True)


# The stock app as the page meets it: configManager.volume, what setVolume is
# called with, and the stack that back pops.
HARNESS = """
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
var sets = []
var configManager = { volume: 5 }
var devManager = { setVolume: function (v) { sets.push(v) } }
var PenSettings = { pageStack: { pops: 0, pop: function () { PenSettings.pageStack.pops += 1 } } }
var page = { level: -1, scaleTop: 10 }
%s
"""


@needs_node
def test_the_volume_is_read_and_stepped_on_both_scales():
    in_node(
        HARNESS % functions()
        + """
page.readVolume()
same([page.level, page.scaleTop], [5, 10], "a value of 5 is the native scale")
page.stepVolume(1)
same([page.level, configManager.volume, sets[sets.length - 1]], [6, 6, 60],
    "louder: 6 kept, and setVolume takes ten times it")
page.stepVolume(-99)
same([page.level, sets[sets.length - 1]], [0, 0], "quiet holds at 0")
page.stepVolume(99)
same([page.level, sets[sets.length - 1]], [10, 100], "loud holds at 10, ten times it")
same(page.blocksLit(), 10, "the bar is full")
page.goBack()
same(PenSettings.pageStack.pops, 1, "back pops the stack")
"""
    )


@needs_node
def test_a_wide_scale_is_stept_ten_at_a_time_and_set_as_it_is_kept():
    in_node(
        HARNESS % functions()
        + """
configManager.volume = 30
page.readVolume()
same([page.level, page.scaleTop], [30, 100], "a value over 10 is the wide scale")
same(page.blocksLit(), 3, "three of ten blocks")
page.stepVolume(1)
same([page.level, configManager.volume, sets[sets.length - 1]], [40, 40, 40],
    "the wide scale steps ten at a time and sets what it keeps")
page.stepVolume(99)
same([page.level, sets[sets.length - 1]], [100, 100], "the wide scale holds at 100")
page.stepVolume(-99)
same([page.level, sets[sets.length - 1]], [0, 0], "the wide scale holds at 0")
"""
    )


@needs_node
def test_an_unknown_value_stays_unknown_until_a_key_or_a_finger_speaks():
    in_node(
        HARNESS % functions()
        + """
configManager.volume = "loud"
page.readVolume()
same(page.level, -1, "a value that is not a number is unknown")
same(page.blocksLit(), 0, "an unknown level lights no block")
configManager.volume = NaN
page.readVolume()
same(page.level, -1, "a value that is NaN is unknown too")
page.stepVolume(1)
same([page.level, configManager.volume, sets[sets.length - 1]], [3, 3, 30],
    "an unknown level starts mid and quiet, on the native scale")
"""
    )


@needs_node
def test_the_page_s_step_overrides_what_the_factory_stepped():
    """The factory steps the volume itself as a short press ends, before the
    tap is announced; the page sets an absolute value, so its own step wins."""
    in_node(
        HARNESS % functions()
        + """
configManager.volume = 4
page.readVolume()
sets.length = 0
devManager.setVolume(29)  // what the factory's own step left behind
page.stepVolume(1)
same([page.level, configManager.volume, sets[sets.length - 1]], [5, 5, 50],
    "the page's value is set over the factory's")
"""
    )
