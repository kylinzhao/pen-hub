"""The pages of the rhythm games (docs/research/plays/games.md §6 to §8, §11 and §12).

The pen is not here, so its pages are held to what can be read: JavaScript 5
for the pen's Qt 5.9, the tree-sitter QML parser, the floors of `AGENTS.md`
(nothing a child must read under 12, nothing tapped under 44 px), a KeyMenu
driven by the keys in every page, a back pill of 56 by 44 that stops the round
and pops, the stop verb on destruction too, nothing running at rest, and only
the verbs the helper answers. What the pages compute runs under Node.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_unified import ES6, qml_tree, tappables

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
INDEX = json.loads((UNIFIED / "games" / "index.json").read_text(encoding="utf-8"))
USB_LIMIT = 49152
TREE_SITTER = Path(os.environ.get("PEN_UI_TREE_SITTER_DIR", "/tmp/pen-ui-tree-sitter"))
PAGES = ["LanesPage.qml", "CopycatPage.qml", "DancingLinePage.qml"]
PARTS = ["GameKit.js", "KeyMenu.qml", *PAGES]
KINDS = {"LanesPage.qml": "lanes", "CopycatPage.qml": "echo", "DancingLinePage.qml": "line"}
VERBS = {"game-start", "game-stop", "game-calib", "game-db"}
STATES = {"game", "game-calib"}


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def block(source: str, head: str) -> str:
    """The lines of a block from its head to its closing brace."""
    found = re.search(rf"\n    {re.escape(head)}.*?\n    \}}\n", source, re.S)
    assert found, head
    return found.group(0)


@pytest.mark.parametrize("name", PARTS)
def test_the_pages_and_their_parts_are_javascript_5(name):
    assert not ES6.search(read(name)), name


@pytest.mark.skipif(
    not (TREE_SITTER / "qmljs.dylib").exists(), reason="no tree-sitter QML parser on this Mac"
)
@pytest.mark.parametrize("name", ["KeyMenu.qml", *PAGES])
def test_the_qml_parses(name):
    run = subprocess.run(
        [
            str(TREE_SITTER / "node_modules/tree-sitter-cli/tree-sitter"),
            "parse",
            "-l",
            str(TREE_SITTER / "qmljs.dylib"),
            "--lang-name",
            "qmljs",
            str(UNIFIED / name),
        ],
        capture_output=True,
        text=True,
    )
    assert run.stdout.startswith("(program"), run.stderr
    assert not re.search(r"\((ERROR|MISSING|UNEXPECTED)", run.stdout), run.stdout


@pytest.mark.parametrize("name", PARTS)
def test_each_file_is_small_enough_for_the_cable_and_has_no_unknown_glyphs(name):
    text = read(name)
    assert len(text.encode()) < USB_LIMIT, name
    assert not set("♯♭♪♫●") & set(text), f"{name}: the pen's font is not known to have these"
    assert "component " not in text, f"{name}: inline components are Qt 5.15"


@pytest.mark.parametrize("name", PAGES)
def test_a_child_can_read_and_tap_the_pages(name):
    """AGENTS.md, product rules: 14 px or more for every word on a page, and
    nothing a child must read under 12; a thing that can be tapped is 44 px
    high. games.md §6 allows the menu's second line at 12 px, which is
    KeyMenu's alone."""
    source = read(name)
    sizes = [int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", source)]
    assert sizes and min(sizes) >= 14, (name, sorted(sizes))
    areas = tappables(source, qml_tree(source)[0])
    assert len(areas) >= 3, "the back pill and the two ways on"
    for head, height in areas:
        assert height is not None and height >= 44, (name, head, height)


def test_the_menu_s_rows_are_44_px_with_three_shown_and_a_12_px_line_under_a_16_px_name():
    source = read("KeyMenu.qml")
    sizes = sorted(set(int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", source)))
    assert sizes == [12, 16]
    for kept in [
        "readonly property int rowH: 44",
        "readonly property int shown: 3",
        "height: rowH * shown",
        "y: index * menu.rowH",
        "height: menu.rowH",
        'border.color: framed ? "#ffd35e"',
        "clip: true",
        "function place()",
        "function step(by)",
        "function choose()",
        "function first()",
    ]:
        assert kept in source, kept
    # three rows from 44 px reach 176: the third is cut off by the 170 of the screen
    assert 44 + 3 * 44 > 170
    assert "Timer" not in source and "Animation" not in source, "nothing moves on its own"


@pytest.mark.parametrize("name", PAGES)
def test_every_page_is_on_the_skeleton_with_a_key_menu_the_keys_and_the_back_pill(name):
    source = read(name)
    for kept in [
        "import QtQuick 2.9",
        'import "qrc:/sogou/qmls/AppUI"',
        'import "qrc:/sogou/qmls/settings"',
        'import "PenKit.js" as Kit',
        'import "GameKit.js" as Game',
        "width: AppTheme.currentTheme.var_screen_width",
        "height: AppTheme.currentTheme.var_screen_height",
        "property bool slidePopEnabled: true",
        "property bool hideStockStatusBar: true",
        "PenSettings.pageStack.pop()",
        # the list driven by the keys, and the keys
        "    KeyMenu {\n        id: menu\n",
        "        onChosen: ",
        "    VolumeKeys {\n        id: keys\n",
        "onTapped: ",
        "onTalkPressed: ",
        "onTalkReleased: ",
        # a back pill of 56 by 44
        "        x: 0\n        y: 0\n        width: 56\n        height: 44\n",
        'text: "返回"',
        # the score and the index are read beside the page, not through the hook
        'Qt.resolvedUrl("games/index.json")',
        'Qt.resolvedUrl("games/scores/" + ',
        "JSON.parse(xhr.responseText)",
        "setScrBrightTimeTimerEnabled",
    ]:
        assert kept in source, (name, kept)
    # a round keeps the screen lit, and gives it back on the way out
    assert "devManager.setScrBrightTimeTimerEnabled(!on)" in source, name
    death = block(source, "Component.onDestruction: {")
    assert 'Kit.post("game-stop"' in death and "setScrBrightTimeTimerEnabled(true)" in death, name
    # An engine that cannot start writes no line at all (measured on its host
    # build): the page gives up on a round two seconds and a half after it began.
    assert 'lost("没有开始，再试一次")' in source and "Date.now() - startedAt > 2500" in source, (
        name
    )
    assert 'lost("这一轮断了，再试一次")' in source, name
    # a round is polled one read at a time (the timer never repeats: each
    # answer starts the next), and nothing runs at rest
    assert "read.restart()" in source, name
    poll = re.search(r"Timer \{\n        id: read\n.*?\n    \}", source, re.S)
    assert poll and "repeat" not in poll.group(0), f"{name}: one read at a time"
    assert not re.search(r"running:\s*true", source), f"{name}: something runs at rest"


@pytest.mark.parametrize("name", PAGES)
def test_every_verb_a_page_calls_is_one_the_helper_answers(name):
    source = read(name)
    verbs = set(re.findall(r'Kit\.post\("([\w-]+)"', source))
    assert verbs <= VERBS, (name, verbs - VERBS)
    assert {"game-start", "game-stop", "game-db"} <= verbs, name
    for state in set(re.findall(r'Kit\.readState\("([\w.-]+)"', source)):
        assert state in STATES, (name, state)
    assert "ttsManager.play(" not in source
    # the body of a start, as games.md §5 has it (the line has no hint of its own)
    assert "JSON.stringify({id: id, latency: latency, hint: " in source, name
    dispatcher = read("pen_cmd.sh")
    assert 'game-*) exec "$UNIFIED/games_once.sh" "$verb" ;;' in dispatcher


KIT = [
    "num",
    "verdict",
    "verdictColor",
    "nowBeats",
    "originAt",
    "countLeft",
    "ahead",
    "beatInBar",
    "place",
    "passed",
    "where",
    "better",
    "record",
    "biasText",
    "gradeColor",
    "hintName",
    "phaseWord",
]
SAME = """function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want));
}
"""


def under_node(body: str) -> subprocess.CompletedProcess:
    """A page's JavaScript run by Node; what it prints, or the error it threw."""
    return subprocess.run(
        ["node", "-e", body], capture_output=True, text=True, timeout=30, check=True
    )


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_the_verdict_word_its_colour_and_the_count_in_read_as_the_design_says():
    source = read("GameKit.js").replace(".pragma library\n", "")
    script = (
        "var Game = (function () {\n"
        + source
        + "\nreturn {"
        + ", ".join(f"{name}: {name}" for name in [*KIT, "HINTS"])
        + "};\n})()\n"
        + SAME
        + """
same([Game.verdict(1), Game.verdict(2), Game.verdict(3), Game.verdict(0)],
     ["完美", "良好", "错过", ""], "the words");
same([Game.verdictColor(1), Game.verdictColor(2), Game.verdictColor(3)],
     ["#ffd35e", "#43d98a", "#8b94c8"], "the colours");
// a frame is heard at Date.now(): t and w are the engine's
same(Game.nowBeats({t: 12.5, w: 1000}, 2500), 14, "the beat heard now");
// whether t counts the count-in is read off the first frame after it
same([Game.originAt({t: 0.4}, 4), Game.originAt({t: 4.4}, 4)], [0, 4], "the origin");
same([Game.countLeft({t: -3.2, phase: "countin"}, 4),
      Game.countLeft({t: -0.1, phase: "countin"}, 4),
      Game.countLeft({t: 0.2, phase: "countin"}, 4), Game.countLeft({t: 3.9, phase: "countin"}, 4),
      Game.countLeft({t: 9, phase: "play"}, 4)], [4, 1, 4, 1, 0], "4, 3, 2, 1 on either reading");
// the notes a page draws: half a beat past at the most, the span ahead
var notes = [{t: 0}, {t: 1}, {t: 2}, {t: 3}, {t: 4}, {t: 9}];
same(Game.ahead(notes, 2.3, 2).map(function (n) { return n.t }), [2, 3, 4], "ahead");
same(Game.ahead(notes, 2.9, 2).map(function (n) { return n.t }), [3, 4], "half a beat past");
same(Game.beatInBar(6.5, 4), 2.5, "the beat in its bar");
same(Game.place(2, 31), "3/31", "the place");
// echo: seven notes in ten
same([Game.passed({perfect: 6, good: 4, total: 13}), Game.passed({perfect: 6, good: 4, total: 15}),
      Game.passed({perfect: 7, good: 0, total: 10})], [true, false, true],
     "过了: ten in thirteen is seven in ten, ten in fifteen is not");
// where the presses were
same([Game.where({early: 9, late: 1}), Game.where({early: 1, late: 9}),
      Game.where({early: 5, late: 5}), Game.where({early: 0, late: 0})],
     ["偏早", "偏晚", "很准", "很准"], "偏早 / 偏晚 / 很准");
// what is kept, and whether a round beats it
var best = {score: 100, grade: "B", combo: 5};
same(Game.better("lanes", null, {score: 50}), true, "a first round is a best");
same(Game.better("lanes", best, {score: 100}), false, "not better at the same score");
same(Game.better("lanes", best, {score: 101}), true, "better");
same(Game.better("echo", {passed: true, score: 10},
                 {perfect: 7, good: 0, total: 10, score: 5}), false,
     "a pass against a pass: the points decide");
same(Game.better("echo", {passed: false, score: 10},
                 {perfect: 7, good: 0, total: 10, score: 5}), true, "a pass beats a fail");
same(Game.better("line", {x: 12}, {x: 12.9}), false, "the line's distance is whole beats");
same(Game.better("line", {x: 12}, {x: "13"}), true, "a number read as text");
same(Game.record("lanes", {score: 100, grade: "A", max_combo: 17}),
     {score: 100, grade: "A", combo: 17}, "the record");
same(Game.record("line", {x: 12.9, score: 12, grade: "C"}), {x: 12, score: 12, grade: "C"},
     "the line's record");
same([Game.num("150", 0), Game.num(null, 7), Game.num("soon", 7), Game.num(2.5, 0)],
     [150, 7, 7, 2.5], "a number read from anywhere");
same([Game.biasText(0), Game.biasText(-34), Game.biasText(31)],
     ["很准", "偏早 34 毫秒", "偏晚 31 毫秒"], "the calibration's answer");
same([Game.hintName("ears"), Game.hintName("light"), Game.hintName("full")],
     ["只听", "亮灯", "全图"], "the hints");
same([Game.phaseWord("listen"), Game.phaseWord("answer"), Game.phaseWord("play")],
     ["先听", "该你了", ""], "who is to play");
same([Game.gradeColor("S"), Game.gradeColor("D")], ["#ffd35e", "#8b94c8"], "the grades");
console.log("ok");
"""
    )
    assert under_node(script).stdout.strip() == "ok"


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_the_menu_keeps_the_framed_row_in_the_middle_and_wraps_at_the_ends():
    # The menu's functions in QML's scope: the rows, the framed row, the
    # signals. Under Node that scope is made by hand.
    functions = "".join(
        re.search(
            rf"\n    function {name}\([^)]*\) {{.*?\n    \}}\n", read("KeyMenu.qml"), re.S
        ).group(0)
        for name in ("step", "choose", "first", "place", "tap")
    )
    script = (
        """
var rows = new Array(36), at = 0, shown = 3, chosenBy = null;
function chosen(i) { chosenBy = i }
function stepped(i) {}
"""
        + functions
        + SAME
        + """
at = 0; same([first(), place()], [0, "1/36"], "the first row");
at = 5; same(first(), 4, "the framed one in the middle");
at = 35; same([first(), place()], [33, "36/36"], "the last row");
at = 35; step(1); same(at, 0, "wraps at the end");
step(-1); same(at, 35, "and before the start");
at = 2; tap(4); same([at, chosenBy], [4, null], "a tap frames another row");
tap(4); same(chosenBy, 4, "a second tap chooses it");
at = 0; step(-1); same(at, 35, "the first row's previous one is the last");
rows = []; at = 0; step(1); same([at, first(), place(), choose()], [0, 0, "1/0", undefined],
                             "an empty list is harmless");
console.log("ok");
"""
    )
    assert under_node(script).stdout.strip() == "ok"


@pytest.mark.parametrize(
    "name,shown",
    [
        (
            "LanesPage.qml",
            ["节奏大师", "难度", "稀  中  密", "再来一次", "回到歌单", "得分", "最大连击", "连击"],
        ),
        (
            "CopycatPage.qml",
            [
                "节奏闯关",
                "提示",
                "校准",
                "跟着节拍按",
                "过了",
                "再试一次",
                "保存",
                "不保存",
                "回到关卡",
                "秒",
            ],
        ),
        ("DancingLinePage.qml", ["跳舞的线", "撞了", "最远", "拍", "再来一次", "回到关卡"]),
    ],
)
def test_the_pages_show_what_the_design_shows(name, shown):
    source = read(name)
    for word in shown:
        assert word in source, (name, word)
    # the verdict at 28 px and the combo at 24
    assert "font.pixelSize: 28" in source and "font.pixelSize: 24" in source, name
    assert "Game.verdict(" in source and "Game.verdictColor(" in source, name


def test_the_levels_and_stages_the_menus_list_are_the_baked_ones():
    echo = [entry for entry in INDEX if entry["kind"] == "echo"]
    line = [entry for entry in INDEX if entry["kind"] == "line"]
    assert len(echo) == 21 and len(line) == 12
    # the names the echo menu shows are the index's, with their numeral in them
    for entry in echo:
        assert entry["zh"] in entry["name"], entry
    source = read("DancingLinePage.qml")
    assert 'stages[i].name + " " + stages[i].zh' in source
    assert all(entry["track"]["cells"] for entry in line)
