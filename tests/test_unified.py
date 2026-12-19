"""The unified system: the castle home screen inside the stock app's own process.

`/oem/bin/dicpen` is started with `pen-unified/libqthook.so` preloaded. The hook
answers the app's one `QQmlApplicationEngine::load(QUrl)` with
`pen-unified/CastleRoot.qml`, the stock `main.qml` whose page stack starts at
`pen-unified/CastleHome.qml`, and it serves `127.0.0.1:18791` for the 识图朗读
page. Nothing on the pen's side can run here, so these checks hold the pieces
to what was measured on the real pen on 2026-12-14: the stock pages open on
`PenSettings.pageStack`, and the photo goes through `capture_once.sh` to
`POST /api/pen/read-photo`.
"""

from __future__ import annotations

import codecs
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HOOK = UNIFIED / "libqthook.so"
EAR = UNIFIED / "arkasr.so"

# The stock ids CastleHome may open, from PenSettings.qml of the factory app.
STOCK_PAGES = {
    "page_dictionary_main",
    "page_dialogue_trans",
    "page_ask_wiki",
    "page_new_words_book",
    "page_history",
    "page_sys_settings",
}
TILES = [
    "查词典",
    "对话翻译",
    "识图朗读",
    "AI 聊天",
    "语音速记",
    "生词本",
    "历史记录",
    "设置",
]
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def c_string_define(source: str, name: str) -> str:
    """The value of a #define that is made of string literals."""
    match = re.search(rf"^#define {name} (.*?(?<!\\)\n)((?:(?<!\\)\n|^))", source, re.M | re.S)
    assert match, name
    literals = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    return "".join(codecs.decode(lit, "unicode_escape") for lit in literals)


@pytest.mark.parametrize(
    "name",
    [
        "CastleRoot.qml",
        "CastleHome.qml",
        "HomeKeys.qml",
        "VolumeKeys.qml",
        "VolumePage.qml",
        "TranslatePage.qml",
        "PenKit.js",
        "CapturePage.qml",
        "ChatPage.qml",
        "MemoPage.qml",
        "RecorderPage.qml",
        "VoicesPage.qml",
        "SettingsVoiceRow.qml",
        "DictButton.qml",
        "DictationPage.qml",
        "DictationRunPage.qml",
        "Dictation.js",
    ],
)
def test_the_qml_is_javascript_5_for_the_pens_qt_5_9(name):
    assert not ES6.search(read(name)), name


# The tree-sitter QML parser that scripts/qml_syntax_check.sh builds on this Mac
# (a scratch directory; absent elsewhere, and then these checks are skipped).
TREE_SITTER = Path(os.environ.get("PEN_UI_TREE_SITTER_DIR", "/tmp/pen-ui-tree-sitter"))


@pytest.mark.skipif(
    not (TREE_SITTER / "qmljs.dylib").exists(), reason="no tree-sitter QML parser on this Mac"
)
@pytest.mark.parametrize("name", sorted(p.name for p in UNIFIED.glob("*.qml")))
def test_the_qml_parses(name):
    # A string check cannot see one brace too many; this one did (ChatPage.qml,
    # 2026-12-15) before the pen would have shown a page that never loads.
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


# The pages changed since the rule for a child's screen (AGENTS.md, Product rules:
# 14 px or more for words, 44 px or more for anything tapped). A page built before
# it is brought up to it when it is next changed, and then it joins this list.
PAGES_TO_THE_RULE = [
    "CapturePage.qml",
    "ChatPage.qml",
    "MemoPage.qml",
    "RecorderPage.qml",
    "TranslatePage.qml",
    "VoicesPage.qml",
    "VolumePage.qml",
]


def qml_tree(source: str, start: int = 0) -> tuple[list[dict], int]:
    """The blocks of a QML file as a tree: each with its head line, its span and its children."""
    nodes = []
    while True:
        opens = source.find("{", start)
        closes = source.find("}", start)
        if closes != -1 and (opens == -1 or closes < opens):
            return nodes, closes + 1
        if opens == -1:
            return nodes, len(source)
        children, end = qml_tree(source, opens + 1)
        nodes.append(
            {
                "head": source[source.rfind("\n", 0, opens) + 1 : opens].strip(),
                "span": (opens + 1, end - 1),
                "children": children,
            }
        )
        start = end


def own_lines(source: str, node: dict) -> str:
    """The lines of a block that are not inside the blocks it holds."""
    at, end = node["span"]
    parts = []
    for child in node["children"]:
        parts.append(source[at : child["span"][0] - 1])
        at = child["span"][1] + 1
    parts.append(source[at:end])
    return "".join(parts)


def tappables(
    source: str, nodes: list[dict], parent: dict | None = None
) -> list[tuple[str, int | None]]:
    """Every MouseArea with its height: its own, or the height of what it fills."""
    found = []
    for node in nodes:
        if node["head"].startswith("MouseArea"):
            lines = own_lines(source, node)
            size = re.search(r"^\s*height:\s*(\d+)\s*$", lines, re.M)
            if size:
                found.append((node["head"], int(size.group(1))))
            elif "anchors.fill: parent" in lines and parent is not None:
                outer = re.search(r"^\s*height:\s*(\d+)\s*$", own_lines(source, parent), re.M)
                found.append((node["head"], int(outer.group(1)) if outer else None))
            else:
                found.append((node["head"], None))
        found.extend(tappables(source, node["children"], node))
    return found


@pytest.mark.parametrize("name", PAGES_TO_THE_RULE)
def test_a_child_can_read_and_tap_the_pages_made_to_the_rule(name):
    source = read(name)
    sizes = [int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", source)]
    assert sizes and min(sizes) >= 14, "every word on a page is 14 px or more"
    areas = tappables(source, qml_tree(source)[0])
    assert len(areas) >= 2, "a page has its back key and more for a finger"
    for head, height in areas:
        assert height is not None and height >= 44, f"{head}: 44 px or more high"


def home_functions(wanted):
    """Functions of the castle home as JavaScript 5 text, to run outside QML."""
    text = read("CastleHome.qml")
    out = []
    for function in wanted:
        found = re.search(rf"\n    function {function}\([^)]*\) {{.*?\n    \}}\n", text, re.S)
        assert found, function
        out.append(found.group(0))
    return "".join(out)


def home_tables():
    """The home's table as JavaScript text: its cards."""
    text = read("CastleHome.qml")
    found = re.search(r"readonly property var tiles: (\[.*?\n    \])", text, re.S)
    assert found, "tiles"
    return found.group(1)


def keys_functions(wanted):
    """Functions of HomeKeys.qml as JavaScript 5 text, to run outside QML."""
    text = read("HomeKeys.qml")
    out = []
    for function in wanted:
        found = re.search(rf"\n    function {function}\([^)]*\) {{.*?\n    \}}\n", text, re.S)
        assert found, function
        out.append(found.group(0))
    return "".join(out)


# A card as the table states it: key, name, page, x, y, w, h, sigil, kind, target.
CARD = re.compile(
    r'\["(\w+)",\s+"([^"]*)",\s+(\d+),\s+(\d+),\s+(\d+),\s+(\d+),\s+(\d+),'
    r'\s+"(\w+)",\s+"(stock|page)",\s*(PenSettings\.\w+|"\w+\.qml")\]'
)


def cards_of(text: str) -> list:
    return CARD.findall(text)


def test_the_home_has_six_pages_with_room_round_every_card():
    """“这版本可以，但是很多文字截断了，允许排列宽松点，不一定一个界面一大堆按钮”
    (the owner, 2026-12-15), and “首页 3 个，查词典、AI 聊天、录音。其他页面都是
    4 个卡片，归归类排就可以了” (2026-12-17), and the games of 2026-12-17: six
    pages, three cards on the first, four on each of the next four and three on
    the last. Every card is at least 95 by 44, inside
    the screen and clear of the frame's corner scrolls, and over no other card of
    its page."""
    cards = cards_of(home_tables())
    assert len(cards) == 22
    by_page: dict = {}
    for key, name, page, x, y, w, h, *_ in cards:
        page, x, y, w, h = (int(value) for value in (page, x, y, w, h))
        assert w >= 95 and h >= 44, (key, w, h)
        # The frame's rules are at 3.5 and 316.5, 3.5 and 166.5; its corner scrolls
        # reach 21 pixels in from the corners, and end 21 pixels below the top.
        assert 8 <= x and x + w <= 312 and 21 < y and y + h <= 148, (key, x, y, w, h)
        assert name, key
        by_page.setdefault(page, []).append((x, y, w, h))
    assert sorted(by_page) == [0, 1, 2, 3, 4, 5]
    # 说与听 holds four again since 我的音乐 came (2026-12-17): the three tall
    # cards of 朗读's leaving became four wide ones, the music the last
    # (“音乐播放放到第二页最后一个”, the owner, 2026-12-16). 背一背, the three learnt
    # by ear (games.md §10), stands three tall cards like 常用.
    assert [len(by_page[page]) for page in sorted(by_page)] == [3, 4, 4, 4, 4, 3]
    for boxes in by_page.values():
        for a in boxes:
            for b in boxes:
                if a is not b:
                    assert (
                        a[0] + a[2] <= b[0]
                        or b[0] + b[2] <= a[0]
                        or a[1] + a[3] <= b[1]
                        or b[1] + b[3] <= a[1]
                    ), (a, b)
    home = read("CastleHome.qml")
    assert "readonly property int pageCount: 6" in home
    # A card of a later page stands that many screens to the right of the first.
    assert "x: home.width * tile[2] + tile[3]" in home
    assert "x: -home.page * home.width + home.dragX" in home
    assert "property bool hideStockStatusBar: true" in home
    # Nothing runs on its own at rest — with one exception the owner asked for
    # on 2026-12-19: the Wi-Fi mark's minute read of the net probe
    # (housekeeping.sh's net.json through the hook), interval 60000 and no
    # other Timer anywhere on the home.
    assert home.count("Timer {") == 1, "only the net probe's minute read runs on its own"
    assert "interval: 60000" in home
    assert home.count("RecorderPage.qml") == 1
    assert not re.search(r"Rectangle \{\n        x: 42\n        y: 3\n", home), "no pill"
    # The pager takes its own touches: it is declared with z: 1, and the area
    # that takes a drag on the cards is the last thing.
    gesture = home.index("onPressed: home.press(mouse.x, mouse.y)")
    assert home.rindex("z: 1") < gesture
    assert home.index("onClicked: home.goTo(home.page + 1)") < gesture
    assert home.rindex("MouseArea {") < gesture


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_a_tap_opens_a_card_and_a_drag_turns_the_home_page():
    script = """
var opened = []
var Qt = { resolvedUrl: function(url) { return url } }
var PenSettings = {
    pageStack: {
        push: function(page) { opened.push(String(page)) },
        pushPage: function(page) { opened.push(page) }
    },
    page_dictionary_main: "page_dictionary_main", page_dialogue_trans: "page_dialogue_trans",
    page_new_words_book: "page_new_words_book", page_history: "page_history",
    page_sys_settings: "page_sys_settings" }
var home = { pageCount: 6, page: 0, pressX: 0, dragX: 0, dragging: false, lit: "" }
// The home's melody: whatever opens from the home silences it.
var chime = { stops: 0, stop: function() { chime.stops++ } }
home.tiles = %s
%s
home.tileAt = tileAt; home.press = press; home.move = move; home.release = release
home.cancel = cancel; home.goTo = goTo; home.open = open
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
// 常用: three tall cards, a finger put in the middle of each.
home.press(56, 60); home.release(56, 60)
same(opened, ["page_dictionary_main"], "a tap on 查词典")
same(chime.stops, 1, "opening a card silences the melody")
home.press(160, 60); home.release(160, 60)
same(opened.slice(1), ["ChatPage.qml"], "a tap on AI 聊天, our own page")
home.press(264, 60); home.release(264, 60)
same(opened.slice(2), ["RecorderPage.qml"], "a tap on 录音")
// Between two cards, above them and in the corner of the frame there is nothing.
same([home.tileAt(108, 60), home.tileAt(56, 20), home.tileAt(2, 2)], ["", "", ""], "the gaps")
home.press(108, 60); home.release(108, 60)
same([opened.length, chime.stops], [3, 3],
    "a tap on nothing opens nothing and stops nothing")
// A finger that moves less than 12 pixels is still a tap; one that moves more is a drag.
home.press(160, 60); home.move(166, 60)
same([home.dragging, home.lit], [false, "chat"], "6 pixels along: still a tap on AI 聊天")
home.move(140, 60)
same([home.dragging, home.dragX, home.lit], [true, -20, ""],
    "20 pixels along: a drag, and no card lit")
home.release(100, 60)
same([home.page, home.dragging, home.dragX, opened.length], [1, false, 0, 3],
    "60 pixels: the second page, nothing opened")
// A drag too short to turn springs back.
home.press(80, 50); home.move(50, 50); home.release(52, 50)
same(home.page, 1, "28 pixels back does not turn")
// 说与听: four wide cards, the pages that talk and read, and the music.
home.press(82, 53); home.release(82, 53)
same(opened.slice(3), ["TranslatePage.qml"], "a tap on 对话翻译")
home.press(234, 53); home.release(234, 53)
same(opened.slice(4), ["MemoPage.qml"], "a tap on 语音速记")
home.press(82, 117); home.release(82, 117)
same(opened.slice(5), ["CapturePage.qml"], "a tap on 识图朗读")
home.press(234, 117); home.release(234, 117)
same(opened.slice(6), ["LibraryPage.qml"], "a tap on 我的音乐, the last card")
same([home.tileAt(158, 53), home.tileAt(158, 117)], ["", ""], "the gaps between four cards")
same(home.tileAt(5, 80), "", "and the edge of the page")
// A drag turns to 记录与设置: the book of new words beside its 听写.
home.press(80, 50); home.move(30, 50); home.release(30, 50)
same(home.page, 2, "a drag of 50 pixels turns")
home.press(80, 50); home.release(80, 50)
same(opened.slice(7), ["page_new_words_book"], "a tap on 生词本")
home.press(240, 50); home.release(240, 50)
same(opened.slice(8), ["DictationPage.qml"], "a tap on 听写, our own page")
home.press(80, 116); home.release(80, 116)
same(opened.slice(9), ["page_history"], "a tap on 历史记录")
home.press(240, 116); home.release(240, 116)
same(opened.slice(10), ["VolumePage.qml"], "a tap on 设置, our own volume page")
// On to 音乐: one card for each play.
home.press(80, 50); home.move(30, 50); home.release(30, 50)
same(home.page, 3, "the fourth page")
home.press(80, 50); home.release(80, 50)
home.press(240, 50); home.release(240, 50)
home.press(80, 116); home.release(80, 116)
home.press(240, 116); home.release(240, 116)
same(opened.slice(11), ["TunerPage.qml", "OctaveHome.qml", "VoiceFxPage.qml", "RadioPage.qml"],
    "the four plays")
// On to 游戏: the three rhythm games and the sums heard, four wide cards.
home.press(80, 50); home.move(30, 50); home.release(30, 50)
same(home.page, 4, "the fifth page")
home.press(80, 50); home.release(80, 50)
home.press(240, 50); home.release(240, 50)
home.press(80, 116); home.release(80, 116)
home.press(240, 116); home.release(240, 116)
same(opened.slice(15), ["CopycatPage.qml", "LanesPage.qml", "DancingLinePage.qml",
    "MentalSumsPage.qml"], "the games")
// 背一背: three tall cards, the ones learnt by ear.
home.press(80, 50); home.move(30, 50); home.release(30, 50)
same(home.page, 5, "the sixth page")
home.press(58, 80); home.release(58, 80)
home.press(160, 80); home.release(160, 80)
home.press(262, 80); home.release(262, 80)
same(opened.slice(19), ["WordCardsPage.qml", "PoemChainPage.qml", "IdiomChainPage.qml"],
    "the three learnt by ear")
// Past the last page a drag meets resistance: a third of its way.
home.press(200, 100); home.move(140, 100)
same([home.dragging, Math.round(home.dragX)], [true, -20], "resistance at the end")
home.release(100, 100)
same(home.page, 5, "nothing past the last page")
// A drag to the right turns back, and before the first page it meets resistance.
home.press(80, 50); home.move(110, 50); home.release(150, 50)
same(home.page, 4, "a drag to the right turns back")
home.goTo(0)
home.press(100, 100); home.move(130, 100)
same(Math.round(home.dragX), 10, "resistance before the first page")
home.cancel()
same([home.dragging, home.dragX, home.lit], [false, 0, ""], "a cancelled touch leaves nothing")
// A diamond can only name a page there is.
same([home.goTo(9), home.page], [undefined, 5], "the ninth page is the sixth")
same([home.goTo(-1), home.page], [undefined, 0], "before the first page is the first")
// No card of another page lies under a finger: the foot of 查词典's card, where
// on the fourth page there is nothing.
home.goTo(3)
same([home.tileAt(56, 147), home.tileAt(2, 2)], ["", ""], "only the page shown has cards")
same(chime.stops, opened.length,
    "every card opened silenced the melody once, and no drag or tap on nothing did")
"""
    done = subprocess.run(
        [
            "node",
            "-e",
            script
            % (
                home_tables(),
                home_functions(
                    (
                        "tileAt",
                        "press",
                        "move",
                        "release",
                        "cancel",
                        "goTo",
                        "open",
                    )
                ),
            ),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert done.stdout == ""


def test_the_home_keys_open_memo_and_record_on_a_hold():
    # The owner, 2026-12-19: on the home, 音量加 held three seconds opens
    # 语音速记, 音量减 held ten the 录音. The count starts at the moment
    # DevManager calls the press long (about 0.48 s in), so the goal is the
    # rest of the hold in hundreds of a second: 25 and 95.
    script = """
var fired = { memo: 0, record: 0, started: [], moved: 0, ended: 0 }
var Holders = { holders: 0 }
var PenSettings = { showVolumeSlider: true }
var homeKeys = { active: true, holding: "", held: 0, part: 0, _sliderWasShown: true }
homeKeys.memoRequested = function() { fired.memo++ }
homeKeys.recordRequested = function() { fired.record++ }
homeKeys.holdStarted = function(key) { fired.started.push(key) }
homeKeys.holdMoved = function(part) { fired.moved++ }
homeKeys.holdEnded = function() { fired.ended++ }
%s
homeKeys.goalOf = goalOf; homeKeys.targetOf = targetOf
homeKeys._begin = _begin; homeKeys._tick = _tick; homeKeys._fire = _fire
homeKeys._end = _end; homeKeys._released = _released
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
// 音量加, held: the factory slider goes away while the hold lasts, and after
// 25 hundredths the 语音速记 opens — the 25th tick is the first that opens.
homeKeys._begin("up")
same([fired.started, PenSettings.showVolumeSlider, Holders.holders], [["up"], false, 1],
    "a hold takes the slider away while it lasts")
var i
for (i = 0; i < 24; i++) homeKeys._tick()
same([fired.memo, homeKeys.held, Math.round(homeKeys.part * 100)], [0, 24, 96],
    "24 hundredths of up: not yet")
homeKeys._tick()
same([fired.memo, fired.record, fired.ended, homeKeys.holding, homeKeys.held],
     [1, 0, 1, "", 0], "25 hundredths: the memo opens and the hold is over")
same(PenSettings.showVolumeSlider, true, "the slider comes back")
// 音量减, held five seconds: 50 hundredths more (the owner, 2026-12-19
// evening: the first ten was too long).
homeKeys._begin("down")
for (i = 0; i < 49; i++) homeKeys._tick()
same(fired.record, 0, "49 hundredths of down: not yet")
homeKeys._tick()
same([fired.record, fired.memo], [1, 1], "50 hundredths: the recorder opens")
// Let go early and nothing opens, and the slider comes back.
homeKeys._begin("up")
homeKeys._tick()
homeKeys._tick()
homeKeys._released("up")
same([fired.memo, homeKeys.holding, PenSettings.showVolumeSlider, Holders.holders],
     [1, "", true, 0], "an early release opens nothing")
// A second key while one is held waits; the first one's page wins, and the
// other key's release ends nothing.
homeKeys._begin("up")
homeKeys._begin("down")
same(homeKeys.holding, "up", "a second key does not take the hold")
homeKeys._released("down")
same(homeKeys.holding, "up", "the other key's release ends nothing")
for (i = 0; i < 25; i++) homeKeys._tick()
same(fired.memo, 2, "the first key still opens its page")
// The keys act only while the home is the page shown: under a page — the
// memo's own VolumeKeys is talking then — the home hears nothing.
homeKeys.active = false
homeKeys._begin("down")
same([homeKeys.holding, Holders.holders], ["", 0], "under a page the home takes nothing")
"""
    done = subprocess.run(
        [
            "node",
            "-e",
            script
            % keys_functions(
                ("goalOf", "targetOf", "_begin", "_tick", "_fire", "_end", "_released")
            ),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert done.stdout == ""


def test_the_home_holds_a_side_key_and_leaves_a_tap_to_the_factory():
    keys = read("HomeKeys.qml")
    # The keys arrive as DevManager's signals; only the long ones are ours.
    for kept in [
        "Connections {",
        "target: devManager",
        "onLongVolUpPressed:",
        "onLongVolDownPressed:",
        "onLongVolUpReleased:",
        "onLongVolDownReleased:",
    ]:
        assert kept in keys, kept
    # A tap steps the volume as the factory does: the home never announces one
    # and never sets a level of its own.
    assert "onVolDown:" not in keys and "onVolUp:" not in keys
    assert "devManager.setVolume" not in keys
    # The keys act only while the home is the page shown, which the factory
    # stack shows as the page's own visibility.
    assert "readonly property bool active: page !== null && page.visible" in keys
    # The factory slider stays away only while a hold lasts, through the same
    # count of holders the pages' VolumeKeys keeps.
    assert "PenSettings.showVolumeSlider = false" in keys
    assert "PenSettings.showVolumeSlider = homeKeys._sliderWasShown" in keys
    assert "Holders.holders += 1" in keys and "Holders.holders -= 1" in keys
    # The hold ticks only while a key is down and the home is the page shown.
    assert 'running: homeKeys.active && homeKeys.holding !== ""' in keys
    # What a hold opens, said where the child can see it.
    assert "音量加" in keys and "语音速记" in keys
    assert "音量减" in keys and "录音" in keys

    home = read("CastleHome.qml")
    # The instance carries the id its handlers use: on 2026-12-19 17:22 the
    # pen logged `ReferenceError: homeKeys is not defined` from the hold's
    # own handler, because the id lived only inside HomeKeys.qml.
    assert "HomeKeys {\n        id: homeKeys\n        page: home\n" in home
    assert 'onMemoRequested: home.openAndBegin("memo")' in home
    assert 'onRecordRequested: home.openAndBegin("record")' in home
    # The hold goes into the function already recording, not merely into the
    # page (the owner, 2026-12-19): the page the card opens is told to begin.
    assert "function openAndBegin(key)" in home
    assert "top.beginByKey()" in home
    # The hold turns to the page of the card it opens and lights it, so the
    # child sees what is coming from wherever the home stands.
    assert "onHoldStarted:" in home
    assert "home.goTo(home.pageOf(homeKeys.targetOf(key)))" in home
    assert "home.lit = homeKeys.targetOf(key)" in home
    assert "property real hold: 0" in home
    assert "hold: home.lit === tile[0] ? home.hold : 0" in home

    tile = read("HomeTile.qml")
    # The gold line of the hold, along the foot of the card it opens, there
    # only while the hold lasts.
    assert "property real hold: 0" in tile
    assert "visible: tileItem.hold > 0" in tile
    assert "Look.palette.gold" in tile


def test_the_pages_a_hold_opens_begin_at_once():
    # 语音速记 begins at once and its own key idiom ends it: letting the key
    # go fires onTalkReleased → stopRecording. 录音 begins at once and a tap
    # of either key or the page's own button ends it.
    memo = read("MemoPage.qml")
    assert "function beginByKey()" in memo
    assert "memo.startRecording()" in memo
    assert "onTalkReleased: memo.stopRecording()" in memo
    record = read("RecorderPage.qml")
    assert "function beginByKey()" in record
    assert "recorder.toggle()" in record
    assert "onTalkReleased" not in record


def test_the_home_opens_and_begins_a_hold_target():
    # The page the hold opens is pushed like a card's tap, and the page's
    # beginByKey is called once the stack has put it on top; a page without a
    # beginByKey (the stock pages) is opened only.
    script = """
var pushed = [], begun = 0, popped = 0
var Qt = { resolvedUrl: function(url) { return url }, callLater: function(f) { f() } }
var PenSettings = { pageStack: {
    push: function(page) { pushed.push(String(page)) },
    pushPage: function(page) { pushed.push(page) },
    currentItem: { beginByKey: function() { begun++ } }
} }
var home = { pageCount: 4, page: 0, pressX: 0, dragX: 0, dragging: false, lit: "" }
// The home's melody: whatever opens from the home silences it.
var chime = { stops: 0, stop: function() { chime.stops++ } }
home.tiles = %s
%s
home.open = open
home.openAndBegin = openAndBegin
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
home.openAndBegin("memo")
same(pushed.slice(-1), ["MemoPage.qml"], "the memo page is pushed like a card's tap")
same([begun, chime.stops], [1, 1], "the memo begins and the melody is silenced")
home.openAndBegin("record")
same(pushed.slice(-1), ["RecorderPage.qml"], "the recorder page is pushed")
same(begun, 2, "the recorder begins")
// A stock page has no beginByKey of its own: opened only, nothing breaks.
PenSettings.pageStack.currentItem = {}
home.openAndBegin("dictation")
same(pushed.slice(-1), ["DictationPage.qml"], "our own page without a begin opens")
same(begun, 2, "nothing was called on it")
"""
    done = subprocess.run(
        ["node", "-e", script % (home_tables(), home_functions(("open", "openAndBegin")))],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert done.stdout == ""


def test_the_root_is_the_stock_main_with_the_castle_first():
    root = read("CastleRoot.qml")

    for directory in [
        "qrc:/sogou/qmls",
        "qrc:/sogou/qmls/AppUI",
        "qrc:/sogou/qmls/components",
        "qrc:/sogou/qmls/translator",
        "qrc:/sogou/qmls/popups",
        "qrc:/sogou/qmls/settings",
        "qrc:/sogou/qmls/helpers",
        "qrc:/sogou/qmls/pages/common",
    ]:
        assert f'import "{directory}"' in root, directory
    assert 'initialItem: Qt.resolvedUrl("CastleHome.qml")' in root
    # What the stock pages need from their root.
    for kept in [
        "PenSettings.pageStack = stack",
        "ConfigHelper {}",
        "DeviceHelper {}",
        "LoginHelper {}",
        "GlobalPopup {",
        "VolumeSlider {",
        "StatusBar {",
        "stack.pushInitPage(PenSettings.page_welcome)",
    ]:
        assert kept in root, kept


def test_the_home_opens_with_the_three_the_owner_named_and_groups_the_rest():
    """“首页 3 个，查词典、AI 聊天、录音。其他页面都是 4 个卡片，归归类排就可以了”
    (the owner, 2026-12-17): the first page is those three, in that order; every
    other page holds four (说与听 was three while 朗读 was gone and is four
    again with 我的音乐 last, “音乐播放放到第二页最后一个”, 2026-12-16), each
    page's cards of one kind, and the functions of the brief are all still on
    the home."""
    home = read("CastleHome.qml")
    pages: dict = {}
    for _, name, page, *_ in cards_of(home_tables()):
        pages.setdefault(int(page), []).append(name)
    assert pages == {
        0: ["查词典", "AI 聊天", "录音"],
        1: ["对话翻译", "语音速记", "识图朗读", "我的音乐"],
        2: ["生词本", "听写", "历史记录", "设置"],
        3: ["调音器", "音乐工具箱", "变声魔法", "城市电台"],
        4: ["节奏闯关", "节奏大师", "跳舞的线", "听算口算"],
        5: ["单词卡", "古诗接句", "成语接龙"],
    }
    assert set(TILES) <= {name for names in pages.values() for name in names}
    # 常用, 说与听, 记录与设置, 音乐, 游戏, 背一背: the name of each page is what its cards are.
    art = (ROOT / "scripts" / "build_home_art.py").read_text(encoding="utf-8")
    assert 'TITLES = ("常用", "说与听", "记录与设置", "音乐", "游戏", "背一背")' in art
    assert "property bool slidePopEnabled: false" in home
    # One Timer only: the Wi-Fi mark's minute read (the owner, 2026-12-19).
    assert home.count("Timer {") == 1, "nothing else runs on its own at rest"


def test_each_card_opens_the_stock_page_or_our_own_page():
    home = read("CastleHome.qml")
    actions = {
        key: (kind, target) for key, _, _, _, _, _, _, _, kind, target in cards_of(home_tables())
    }
    assert actions["dict"] == ("stock", "PenSettings.page_dictionary_main")
    assert actions["translate"] == ("page", '"TranslatePage.qml"')
    assert actions["dictation"] == ("page", '"DictationPage.qml"')
    assert actions["words"] == ("stock", "PenSettings.page_new_words_book")
    assert actions["history"] == ("stock", "PenSettings.page_history")
    assert actions["settings"] == ("page", '"VolumePage.qml"')
    assert actions["capture"] == ("page", '"CapturePage.qml"')
    assert actions["chat"] == ("page", '"ChatPage.qml"')
    assert actions["memo"] == ("page", '"MemoPage.qml"')
    assert actions["record"] == ("page", '"RecorderPage.qml"')
    assert actions["tuner"] == ("page", '"TunerPage.qml"')
    assert actions["octave"] == ("page", '"OctaveHome.qml"')
    assert actions["voicefx"] == ("page", '"VoiceFxPage.qml"')
    assert actions["radio"] == ("page", '"RadioPage.qml"')
    for kind, target in actions.values():
        if kind == "stock":
            assert target.removeprefix("PenSettings.") in STOCK_PAGES, target
        else:
            assert (UNIFIED / target.strip('"')).is_file(), target
    assert "PenSettings.pageStack.pushPage(tile[9])" in home
    assert "PenSettings.pageStack.push(Qt.resolvedUrl(tile[9]))" in home
    assert "soon" not in home, "every card does something now"


def test_the_capture_page_asks_the_pen_and_never_the_stock_speech():
    page = read("CapturePage.qml")

    assert 'xhr.open("POST", "http://127.0.0.1:18791/capture", true)' in page
    assert '"/replay"' in page and '"/stop-tts"' in page
    assert "ttsManager.play(" not in page, "the pen speaks through capture_once.sh"
    # Each way of failing has its own words; nothing says "not clear" when the
    # camera was covered, had no network, or saw no text.
    for shown in [
        "没有拍到画面",
        "太暗了",
        "没看到字",
        "家里服务器没有回应",
        "现在没有网络",
        "没有看清，请再拍一次",
        "超时了",
    ]:
        assert shown in page, shown
    # The shot the camera took is on the page, read again each time.
    assert "file:///tmp/vibewand-capture-once/last.jpg" in page
    assert "cache: false" in page
    assert 'shot.source = ""' in page
    # A finger's three targets are 44 high at least (AGENTS.md, product rules).
    assert page.count("height: 44") == 3
    assert "PenSettings.pageStack.pop()" in page


def test_the_helper_waits_for_the_exposure_and_keeps_the_shot():
    script = UNIFIED / "capture_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/dev/video1",
        "/sys/class/leds/camera-led/brightness",
        # twenty frames are thrown away, then the one kept: the exposure climbs
        # for about eleven frames (measured on the pen, 2026-12-15)
        "FRAMES=21",
        'num-buffers="$FRAMES"',
        "tee name=t",
        'SHOT="$WORK/last.jpg"',
        "trap 'lamp_back' EXIT INT TERM HUP",
        "/api/pen/read-photo",
        "$(cfg api_token)",
        # speech is stopped through the one script that knows what to stop
        'sh "$UNIFIED/stop_speech.sh"',
        '"camera_failed"',
        '"too_dark"',
        '"empty"',
        '"hub_down"',
        '"offline"',
        # GLM answers an empty string for a frame without text; it does not think first
        "''|空|没有|无) return 0",
        "'max_tokens', 300",
        r"'thinking', json('{\"type\":\"disabled\"}')",
    ]:
        assert kept in text, kept
    assert "--stream-count=4" not in text and "num-buffers=6" not in text


GST_STANDIN = r"""#!{python}
import os, sys
# gst-launch-1.0 for the test: one pass of a camera that is fine, dark or absent.
args = sys.argv[1:]
if os.environ.get("FAKE_CAMERA") == "none":
    sys.exit(1)
locations = [a.split("=", 1)[1] for a in args if a.startswith("location=")]
frames = [p for p in locations if "%" not in p][0]
pattern = [p for p in locations if "%" in p][0]
luma = int(os.environ.get("FAKE_LUMA", "60"))
count = int(args[args.index("num-buffers") + 1]) if "num-buffers" in args else 21
with open(frames, "wb") as out:
    for _ in range(count):
        out.write(bytes([luma]) * 307200 + bytes([128]) * 153600)
for i in range(count):
    with open(pattern.replace("%02d", "%02d" % i), "wb") as out:
        out.write(b"\xff\xd8jpeg\xff\xd9")
"""

CURL_STANDIN = r"""#!{python}
import json, os, sys
# curl for the test: the hub and GLM answer as the test says; the body is kept.
args = sys.argv[1:]
out = args[args.index("-o") + 1] if "-o" in args else None
url = args[-1]
body = args[args.index("--data-binary") + 1][1:] if "--data-binary" in args else None
def answer(spec):
    code, _, text = spec.partition(":")
    return code, text.replace("\\n", "\n")
# FAKE_HUB is the probe's code, ">code" for the reading's own, then ":text".
codes, _, text = os.environ.get("FAKE_HUB", "000").partition(":")
probe, _, post = codes.partition(">")
if url.endswith("/healthz"):
    code = probe
elif "/api/pen/read-photo" in url:
    code = post or probe
    if out:
        open(out, "w").write(json.dumps({"ok": bool(text), "text": text}))
elif "chat/completions" in url:
    # FAKE_GLM is one answer per call, comma separated; the last one repeats.
    tries = os.environ["FAKE_GLM"].split(",")
    counter = os.environ["FAKE_CALLS"]
    calls = int(open(counter).read() or 0) if os.path.exists(counter) else 0
    open(counter, "w").write(str(calls + 1))
    code, text = answer(tries[min(calls, len(tries) - 1)])
    if body and os.environ.get("FAKE_SAVE"):
        with open(os.environ["FAKE_SAVE"], "wb") as keep:
            keep.write(open(body, "rb").read())
    if out and code == "200":
        open(out, "w").write(json.dumps({"choices": [{"message": {"content": text}}]}))
else:
    code = "000"
sys.stdout.write(code)
sys.exit(22 if code == "000" else 0)
"""


def run_capture(tmp_path: Path, **fake: str) -> tuple[str, Path]:
    """The helper on this Mac, with a camera, a hub and GLM that answer as told."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, source in [("gst-launch-1.0", GST_STANDIN), ("curl", CURL_STANDIN)]:
        path = bin_dir / name
        path.write_text(source.replace("{python}", sys.executable), encoding="utf-8")
        path.chmod(0o755)
    base64 = bin_dir / "base64"
    # the pen's base64 takes "-w 0"; this Mac's takes the file after -i
    base64.write_text(
        '#!/bin/sh\nwhile [ "$1" = "-w" ]; do shift 2; done\nexec /usr/bin/base64 -i "$1"\n',
        encoding="utf-8",
    )
    base64.chmod(0o755)
    work = tmp_path / "work"
    vw_dir = tmp_path / "vibewand"
    vw_dir.mkdir(exist_ok=True)
    # the pen's config, with a hub to ask
    (vw_dir / "config.json").write_text(
        '{"api_url": "http://127.0.0.1:9", "api_token": "the-token"}\n', encoding="utf-8"
    )
    helper = tmp_path / "capture_once.sh"
    helper.write_text(
        read("capture_once.sh")
        .replace("WORK=/tmp/vibewand-capture-once", f"WORK={work}")
        .replace("VW_DIR=/userdata/vibewand", f"VW_DIR={vw_dir}"),
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "PEN_HUB_CLOUD_ENV": str(tmp_path / "cloud.env"),
        "FAKE_SAVE": str(tmp_path / "glm_req.json"),
        "FAKE_CALLS": str(tmp_path / "glm_calls"),
        **fake,
    }
    (tmp_path / "cloud.env").write_text('GLM_API_KEY="a-key-for-the-test"\n', encoding="utf-8")
    for left in ("glm_req.json", "glm_calls"):
        if (tmp_path / left).exists():
            (tmp_path / left).unlink()
    run = subprocess.run(
        ["sh", str(helper), "capture"], env=env, capture_output=True, text=True, timeout=60
    )
    assert run.returncode == 0, run.stderr
    if fake.get("FAKE_CAMERA") != "none":
        assert (work / "last.jpg").read_bytes().startswith(b"\xff\xd8"), "the shot stays"
    assert not (work / "frames").exists() and not (work / "frame").exists(), "the raw frames go"
    return run.stdout.strip(), tmp_path / "glm_req.json"


def test_the_capture_helper_reads_the_settled_shot_at_home(tmp_path):
    line, sent = run_capture(tmp_path, FAKE_HUB="200:小猫在花园里追蝴蝶。")
    assert json.loads(line) == {"ok": True, "text": "小猫在花园里追蝴蝶。"}
    assert not sent.exists(), "at home GLM is not asked"
    line, _ = run_capture(tmp_path, FAKE_HUB="200:")
    assert json.loads(line) == {"ok": False, "text": ""}


def test_the_capture_helper_reads_the_settled_shot_away_with_glm(tmp_path):
    line, sent = run_capture(tmp_path, FAKE_GLM="200:\n小猫在花园里追蝴蝶。")
    assert json.loads(line) == {
        "ok": True,
        "text": "小猫在花园里追蝴蝶。",
        "error": "",
        "source": "glm",
    }
    request = json.loads(sent.read_text(encoding="utf-8"))
    assert request["model"] == "glm-4.6v"
    assert request["thinking"] == {"type": "disabled"}
    assert request["max_tokens"] >= 300
    picture = request["messages"][0]["content"][0]["image_url"]["url"]
    assert picture.startswith("data:image/jpeg;base64,/")
    # A stalled link is tried once more on a new connection.
    line, _ = run_capture(tmp_path, FAKE_GLM="000,200:\n小猫在花园里追蝴蝶。")
    assert json.loads(line)["ok"] is True


def test_the_capture_helper_names_what_went_wrong(tmp_path):
    # GLM answers an empty string, or the word, for a frame without text.
    for answer in ["", "没有", "空"]:
        line, _ = run_capture(tmp_path, FAKE_GLM=f"200:{answer}")
        assert json.loads(line) == {"ok": False, "text": "", "error": "empty", "source": "glm"}, (
            answer
        )
    line, _ = run_capture(tmp_path, FAKE_GLM="000")
    assert json.loads(line) == {"ok": False, "text": "", "error": "offline"}
    line, _ = run_capture(tmp_path, FAKE_HUB="200>503", FAKE_GLM="401")
    assert json.loads(line) == {"ok": False, "text": "", "error": "hub_down"}
    line, _ = run_capture(tmp_path, FAKE_LUMA="4")
    assert json.loads(line) == {"ok": False, "text": "", "error": "too_dark"}
    line, _ = run_capture(tmp_path, FAKE_CAMERA="none")
    assert json.loads(line) == {"ok": False, "text": "", "error": "camera_failed"}


def test_the_wrapper_boots_into_the_stock_app_with_the_hook_and_falls_back_without_it():
    wrapper_path = ROOT / "pen-scripts" / "dicpen"
    wrapper = wrapper_path.read_text(encoding="utf-8")

    subprocess.run(["sh", "-n", str(wrapper_path)], check=True)
    both_files = (
        '[ -r "${VW_DIR}/unified/libqthook.so" ] && [ -r "${VW_DIR}/unified/CastleRoot.qml" ]'
    )
    assert f'if {both_files}; then\n    MODE="stock"' in wrapper
    assert wrapper.count("launch_stock_dicpen") == 3, (
        "defined once, for the first start and the restart"
    )
    assert "/oem/bin/dicpen >" not in wrapper and "/oem/bin/dicpen >>" not in wrapper
    for variable in ["LD_PRELOAD=", "PEN_HUB_UNIFIED_QML=", "PEN_HUB_CAPTURE_CMD="]:
        assert f'{variable}"${{VW_DIR}}/unified/' in wrapper, variable


def test_the_return_gesture_watcher_runs_only_when_there_is_no_castle():
    # The owner's word (2026-12-15): the physical keys come first in every
    # feature, and a volume key held down is how the pen is talked to. The
    # upstream watcher reads that very gesture (a volume key held three seconds,
    # or four taps) as "back to the old launcher", so it has no place beside
    # the castle.
    wrapper = (ROOT / "pen-scripts" / "dicpen").read_text(encoding="utf-8")

    launches = [m.start() for m in re.finditer(r'"\$\{DAEMON_BIN\}" --watch-return', wrapper)]
    assert launches, "the wrapper still starts the watcher for the launcher-only pen"
    for at in launches:
        before = wrapper[:at]
        last_if = list(re.finditer(r"\n[ \t]*if ", before))[-1].start()
        assert '[ "${UNIFIED}" = "0" ]; then' in before[last_if : last_if + 60], wrapper[
            last_if : last_if + 120
        ]
    assert 'UNIFIED="1"' in wrapper and 'UNIFIED="0"' in wrapper


def test_every_own_page_puts_the_pen_s_side_keys_first():
    # The keys reach QML as DevManager's signals (its symbols in the factory
    # binary), never as key events; the factory translation page talks this way.
    keys = read("VolumeKeys.qml")
    for kept in [
        "Connections {",
        "target: devManager",
        "onLongVolDownPressed:",
        "onLongVolUpPressed:",
        "onLongVolDownReleased:",
        "onLongVolUpReleased:",
        "onVolDown:",
        "onVolUp:",
        "PenSettings.showVolumeSlider = false",
        "onActiveChanged:",
        "Component.onCompleted: if (keys.active) keys._take()",
        "Component.onDestruction: keys._giveBack()",
        "PenSettings.showVolumeSlider = false",
        "PenSettings.showVolumeSlider = keys._sliderWasShown",
        # a tap is not about the volume: the factory step is put back at once
        "devManager.setVolume(keys._level)",
        "keys._level = configManager.volume",
        "signal talkPressed(string key)",
        "signal talkReleased(string key)",
        "signal tapped(string key)",
        "signal back()",
        "Keys.onPressed:",
        "Qt.Key_Escape",
        'import "qrc:/sogou/qmls/settings"',
    ]:
        assert kept in keys, kept
    # The keys act only while their page is shown, and "shown" is the page's
    # own visibility, not the factory stack's currentItem.
    assert "readonly property bool active: page !== null && page.visible" in keys
    assert "PenSettings.pageStack" not in keys
    assert "Qt.callLater(keys.forceActiveFocus)" in keys
    assert "devManager.setVolumeEnabled" not in keys
    assert "if (!keys.active)" in keys
    assert ".pragma library" in read("VolumeKeys.js")

    # (page, its id, what the keys do there: "press" acts when a key is held
    # down, "release" when it is let go, "tap" on a tap)
    for name, root, does in [
        ("ChatPage.qml", "chat", {"press", "release", "tap"}),
        ("MemoPage.qml", "memo", {"press", "release"}),
        ("RecorderPage.qml", "recorder", {"press", "tap"}),
        ("CapturePage.qml", "capPage", {"press", "tap"}),
    ]:
        page = read(name)
        assert f"VolumeKeys {{\n        page: {root}\n" in page, name
        assert "onBack:" in page, name
        handlers = {"press": "onTalkPressed:", "release": "onTalkReleased:", "tap": "onTapped:"}
        for what, handler in handlers.items():
            assert (handler in page) == (what in does), (name, handler)
        # every page tells the child which key does what
        assert "音量" in page, name


def test_the_hook_is_an_aarch64_linux_library():
    magic = HOOK.read_bytes()[:20]
    assert magic[:4] == b"\x7fELF" and magic[4] == 2, "64-bit ELF"
    assert int.from_bytes(magic[18:20], "little") == 183, "EM_AARCH64"
    assert int.from_bytes(magic[16:18], "little") == 3, "ET_DYN, a shared object"
    assert b"_ZN21QQmlApplicationEngine4loadERK4QUrl" in HOOK.read_bytes()


@pytest.mark.skipif(
    not (shutil.which("clang") and list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs Apple clang and rust-lld, the toolchain the hook is built with",
)
def test_the_committed_hook_is_what_the_committed_source_builds(tmp_path):
    for name in ["qt_load_hook.c", "build.sh"]:
        shutil.copy(UNIFIED / name, tmp_path / name)
    built = subprocess.run([str(tmp_path / "build.sh")], capture_output=True, text=True, check=True)

    assert "ELF 64-bit LSB shared object, ARM aarch64" in built.stdout
    assert (tmp_path / "libqthook.so").read_bytes() == HOOK.read_bytes()


def test_the_hook_names_a_state_file_after_the_whole_request_prefix():
    """GET /state/<name> reads /tmp/vibewand-pen-cmd/<name>.json. The prefix has
    eleven letters; the first build counted twelve and answered no_state for every
    file on the pen (2026-12-15), and nothing on this Mac runs the hook's server."""
    source = (UNIFIED / "qt_load_hook.c").read_text(encoding="utf-8")
    assert len("GET /state/") == 11
    assert 'p = g_req + text_len("GET /state/");' in source
    assert "g_req + 12" not in source
    assert '"GET /state/"' in source and '"/tmp/vibewand-pen-cmd/"' in source


def test_the_batch_carries_the_same_bytes_as_the_sources():
    batch = ROOT / "pen-batches" / "unified-1"
    assert (batch / "dicpen").read_bytes() == (ROOT / "pen-scripts" / "dicpen").read_bytes()
    subprocess.run(["sh", "-n", str(UNIFIED / "ask_once.sh")], check=True)

    manifest = [
        line.split("|")
        for line in (batch / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    targets = {path.strip(): mode.strip() for _, path, mode in manifest}
    shipped = [
        (local.strip(), path.strip())
        for local, path, _ in manifest
        if path.strip().startswith("/userdata/vibewand/unified/")
    ]
    assert len(shipped) >= 14, "the hook, the engine, the helpers and the pages"
    for local, path in shipped:
        name = path.removeprefix("/userdata/vibewand/unified/")
        origin = {
            "pentools": UNIFIED / "pentools/pentools",
            "pengame": UNIFIED / "pengame/pengame",
            "share-index.html": ROOT / "src/pen_hub/share/index.html",
        }.get(name, UNIFIED / name)
        assert origin.is_file(), f"{name} is in the batch but has no source: {origin}"
        assert (batch / local).read_bytes() == origin.read_bytes(), name
    # and the other way: nothing shippable is left out (the rules of make.sh)
    for source in UNIFIED.iterdir():
        shippable = source.suffix in (".qml", ".js", ".json", ".cfg", ".so") or source.name in (
            "pentools",
            "sharehttpd",
        )
        if source.suffix == ".sh" and source.name not in (
            "build.sh",
            "share_build.sh",
            "build_arkasr.sh",
            "push_cloud_env.sh",
        ):
            shippable = True
        if shippable:
            assert f"/userdata/vibewand/unified/{source.name}" in targets, source.name
            if source.is_file() and source.name != "pentools":
                assert (batch / source.name).read_bytes() == source.read_bytes(), source.name
    data = UNIFIED / "data"
    for source in data.iterdir() if data.is_dir() else []:
        if source.is_file():
            assert f"/userdata/vibewand/unified/data/{source.name}" in targets, source.name
    # The games' data beside them (not the melodies, which the bake reads), and
    # their engine
    games = UNIFIED / "games"
    shipped_data = (
        sorted(games.glob("*.json")) + sorted((games / "scores").glob("*.json"))
        if games.is_dir()
        else []
    )
    for source in shipped_data:
        where = source.relative_to(UNIFIED).as_posix()
        assert f"/userdata/vibewand/unified/{where}" in targets, where
        assert (batch / where).read_bytes() == source.read_bytes(), where
    assert targets["/userdata/vibewand/unified/pengame"] == "755"
    assert (batch / "pengame").read_bytes() == (UNIFIED / "pengame/pengame").read_bytes()
    # The page both servers serve comes from the package.
    assert (batch / "share-index.html").read_bytes() == (
        ROOT / "src/pen_hub/share/index.html"
    ).read_bytes()
    assert targets["/userdata/vibewand/unified/libqthook.so"] == "755"
    assert targets["/userdata/vibewand/unified/pentools"] == "755"
    assert targets["/userdata/vibewand/unified/arkasr.so"] == "755"
    assert targets["/userdata/vibewand/unified/stop_speech.sh"] == "755"
    assert targets["/userdata/vibewand/unified/capture_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/ask_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/pen_cmd.sh"] == "755"
    assert targets["/userdata/vibewand/unified/recorder_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/sharehttpd"] == "755"
    assert targets["/userdata/vibewand/unified/RecorderPage.qml"] == "644"
    assert targets["/userdata/vibewand/unified/share-index.html"] == "644"
    assert targets["/userdata/vibewand/unified/ChatPage.qml"] == "644"
    assert targets["/userdata/vibewand/unified/audio.cfg"] == "644"
    assert targets["/userdata/system/dicpen"] == "755"
    assert targets["/userdata/vibewand/dicpen"] == "755"
    for path in targets:
        assert path.startswith("/userdata/vibewand/unified/") or path.endswith("/dicpen"), path
    assert "rm -rf /userdata/vibewand/unified" in (batch / "after-rollback.sh").read_text()
    # The pre-flight runs the engine on the pen from RAM before anything is written.
    check = (batch / "check.sh").read_text()
    for probe in [
        '"$b/pentools" health',
        '"$b/pentools" pitch echo=1',
        '"$b/pentools" fx 2',
        "aplay -q -D default -f S16_LE -r 16000 -c 1 -t raw",
        "arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw -d 1",
        # ... and the recorder's helper and the share server from RAM too
        'sh "$b/recorder_once.sh"',
        '"$b/sharehttpd" 127.0.0.1 18799',
        "rec-share-on",
    ]:
        assert probe in check, probe


def test_the_music_room_is_a_batch_of_its_own_with_the_castle_before_it_as_its_backup():
    """`unified-1` keeps the backups of its first day (2026-12-14, before the
    recorder): applied again under that name, its rollback could only take the
    whole castle off the pen. And three sessions write to one pen, so the music
    room travels as `music-1`: what the single system's batch (recorder-1's list
    is the trunk's unified-1) does not have, and the three files where the music
    room added its entry. The recorder's and the speech's files are not touched,
    and `rollback music-1` leaves the rest."""
    batches = ROOT / "pen-batches"
    one, system, music = batches / "unified-1", batches / "recorder-1", batches / "music-1"

    def lines(batch):
        text = (batch / "manifest").read_text()
        return [line for line in text.splitlines() if not line.startswith("#")]

    shared = {"CastleHome.qml", "pen_cmd.sh", "libqthook.so"}
    system_files = {line.split("|")[0].strip() for line in lines(system)}
    # What later features brought: the speech's, 听写's and the games' (pen-batches/games-1).
    later = {
        "memo_once.sh",
        "ShareQr.js",
        "ShareQrPanel.qml",
        "dict_once.sh",
        "DictationPage.qml",
        "DictationRunPage.qml",
        "DictButton.qml",
        "Dictation.js",
        "pengame",
        "games_once.sh",
        "sums_once.sh",
        "recite_once.sh",
        "KeyMenu.qml",
        "GameKit.js",
        "VoiceKit.js",
        "CopycatPage.qml",
        "LanesPage.qml",
        "DancingLinePage.qml",
        "MentalSumsPage.qml",
        "WordCardsPage.qml",
        "PoemChainPage.qml",
        "IdiomChainPage.qml",
    }
    is_later = lambda name: name in later or name.startswith("games/")  # noqa: E731
    expected = [
        line
        for line in lines(one)
        if line.split("|")[0].strip() not in system_files | shared
        and not is_later(line.split("|")[0].strip())
    ] + [line for line in lines(one) if line.split("|")[0].strip() in shared]
    music_files = {line.split("|")[0].strip() for line in lines(music)}
    assert sorted(lines(music)) == sorted(expected)
    assert not (music_files - shared) & system_files
    assert shared <= music_files
    own = {"make.sh", "check.sh", "post.sh", "after-rollback.sh", "manifest"}
    listed = set()
    for line in lines(music):
        local = line.split("|")[0].strip()
        listed.add(local)
        assert (music / local).read_bytes() == (one / local).read_bytes(), local
    everything = {str(f.relative_to(music)) for f in music.rglob("*") if f.is_file()}
    assert everything == own | listed, everything ^ (own | listed)
    assert (music / "check.sh").read_bytes() == (one / "check.sh").read_bytes()
    assert "rm -rf /userdata/vibewand/unified" not in (music / "after-rollback.sh").read_text()
    assert "rm -f /userdata/vibewand/unified/*.qmlc" in (music / "post.sh").read_text()
    assert "rm -rf /userdata/vibewand/unified" in (one / "after-rollback.sh").read_text()
    # A narrow batch stages only its own files: the pre-flight skips what is not there.
    check = (music / "check.sh").read_text()
    for guard in [
        '[ -f "$b/recorder_once.sh" ]',
        '[ -f "$b/$bin" ] || continue',
        '[ ! -f "$b/dicpen" ]',
    ]:
        assert guard in check, guard


def test_the_standalone_brain_asks_the_home_hub_first_and_glm_with_search_after():
    script = UNIFIED / "ask_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/api/little/timo/qa",
        "${GLM_BASE_URL%/}/v1/messages",
        "x-api-key: $GLM_API_KEY",
        "anthropic-version: 2023-06-01",
        "https://api.wsa.cloud.tencent.com/SearchPro",
        '"web_search"',
        "'tool_result'",
        "glm-4.5-air",
        # a refusal that passes is tried once more; the key's own is not
        'while [ "$attempt" -lt 2 ]; do',
        "401|403) return 1 ;;",
        '-m $([ "$attempt" = 1 ] && echo 25 || echo 12)',
    ]:
        assert kept in text, kept
    # It is plain POSIX for the pen's busybox sh, and every tool it calls is on the pen.
    for tool in ["curl -4", "sqlite3 :memory:", "json_each", "readfile(", "speak_once.sh"]:
        assert tool in text, tool


ASK_CURL_STANDIN = r"""#!{python}
import json, os, sys
# curl for the test: away from home, and GLM answers as told, one answer per call.
args = sys.argv[1:]
out = args[args.index("-o") + 1] if "-o" in args else None
url = args[-1]
if url.endswith("/v1/messages"):
    counter = os.environ["FAKE_CALLS"]
    calls = int(open(counter).read() or 0) if os.path.exists(counter) else 0
    open(counter, "w").write(str(calls + 1))
    code, _, text = os.environ["FAKE_GLM"].split(",")[min(calls, 99)].partition(":")
    if out and code == "200":
        open(out, "w").write(
            json.dumps({"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]})
        )
else:
    code = "000"
sys.stdout.write(code)
"""


def run_ask(tmp_path: Path, answers: str) -> tuple[dict, int]:
    """The ask helper on this Mac, away from home, with GLM answering as told."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    curl = bin_dir / "curl"
    curl.write_text(ASK_CURL_STANDIN.replace("{python}", sys.executable), encoding="utf-8")
    curl.chmod(0o755)
    (tmp_path / "cloud.env").write_text('GLM_API_KEY="a-key-for-the-test"\n', encoding="utf-8")
    calls = tmp_path / "calls"
    if calls.exists():
        calls.unlink()
    helper = tmp_path / "ask_once.sh"
    helper.write_text(
        read("ask_once.sh")
        .replace("WORK=/tmp/vibewand-ask-once", f"WORK={tmp_path / 'work'}")
        .replace("VW_DIR=/userdata/vibewand", f"VW_DIR={tmp_path}"),
        encoding="utf-8",
    )
    run = subprocess.run(
        ["sh", str(helper), "恐龙为什么会灭绝？"],
        env={
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "PEN_HUB_CLOUD_ENV": str(tmp_path / "cloud.env"),
            "FAKE_CALLS": str(calls),
            "FAKE_GLM": answers,
        },
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    made = int(calls.read_text()) if calls.exists() else 0
    return json.loads(run.stdout.strip()), made


def test_the_ask_helper_tries_a_passing_refusal_once_more(tmp_path):
    answer, calls = run_ask(tmp_path, "200:因为一颗小行星撞上了地球")
    assert answer == {
        "ok": True,
        "text": "因为一颗小行星撞上了地球",
        "searched": False,
        "source": "glm",
        "error": "",
    }
    assert calls == 1, "an answer at once is not asked for twice"
    # GLM refused twice in a row from the pen on 2026-12-15 and answered a minute later.
    answer, calls = run_ask(tmp_path, "429,200:因为一颗小行星撞上了地球")
    assert answer["ok"] is True and answer["text"] == "因为一颗小行星撞上了地球"
    assert calls == 2
    answer, calls = run_ask(tmp_path, "000")
    assert answer["ok"] is False and answer["error"] == "glm_failed"
    assert calls == 2, "a link that is down is tried once more, then given up"
    answer, calls = run_ask(tmp_path, "401")
    assert answer["ok"] is False and answer["error"] == "glm_failed"
    assert calls == 1, "the key's own refusal is not tried again"


def test_the_capture_helper_reads_through_the_home_hub_and_alone_through_glm_vision():
    script = UNIFIED / "capture_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/api/pen/read-photo",
        "/healthz",
        "v4l2src device=",
        "jpegenc",
        "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "glm-4.6v",
        "data:$mime;base64,",
        '"camera_failed"',
        '"offline"',
    ]:
        assert kept in text, kept


def test_the_voice_helper_records_with_arecord_and_sends_the_wav_to_the_hub():
    for name in ["voice_once.sh", "pen_cmd.sh", "speak_once.sh", "stop_speech.sh"]:
        subprocess.run(["sh", "-n", str(UNIFIED / name)], check=True)

    voice = read("voice_once.sh")
    for kept in [
        "arecord -q -D default -f S16_LE -r 16000 -c 1 -d 12",
        "api/pen/voice-ask",
        'exec "$UNIFIED/memo_once.sh" keep',
        "/healthz",
        '"asr_unavailable"',
        '"no_speech"',
        '"offline"',
    ]:
        assert kept in voice, kept
    assert "paas/v4/audio/transcriptions" not in voice
    # A spoken question gets a spoken answer.
    assert 'ASK_SPEAK=1 exec "$UNIFIED/ask_once.sh"' in voice
    # One script hears for every helper, and the verdict is its exit code.
    assert 'sh "$UNIFIED/hear_once.sh" "$WAV" >"$WORK/asr.txt" 2>"$WORK/asr.err"\near=$?' in voice
    assert "export ARK_PLAN_API_KEY" in voice
    hear = read("hear_once.sh")
    assert 'LD_PRELOAD="$UNIFIED/arkasr.so" ARK_ASR_WAV="$1" /bin/true' in hear
    assert '[ "$attempt" -lt 2 ] && continue' in hear
    # The dispatcher names every verb the QML pages call.
    dispatcher = read("pen_cmd.sh")
    for verb in [
        "health",
        "capture|replay|stop",
        "ask)",
        "voice-start|voice-ask|voice-memo",
        "voices|voices-pick",
        "stop-tts",
    ]:
        assert verb in dispatcher, verb
    speak = read("speak_once.sh")
    assert "speak_once.sh" in speak and '--tts-test "$piece"' in speak
    # the offline pieces are cut at 100 characters, by characters
    assert "length(rest) > 100" in speak


def test_the_speech_helper_prefers_the_plans_voice_and_keeps_the_pens_own():
    speak = read("speak_once.sh")
    for kept in [
        "plan/tts/unidirectional",
        "X-Api-Resource-Id: seed-tts-2.0",
        "'format', 'pcm'",
        "aplay -q -D default -t raw -f S16_LE -r 16000 -c 1",
        "ARK_PLAN_API_KEY",
        # what the plan did not deliver is still said by the pen itself
        '--tts-test "$piece"',
    ]:
        assert kept in speak, kept


def test_stopping_speech_is_one_script_every_helper_calls():
    stop = read("stop_speech.sh")
    for kept in [
        "killall -q aplay",
        r"api\/v3\/plan\/tts",
        '$9 == "--tts-test"',
        "speak_once[.]sh$",
    ]:
        assert kept in stop, kept
    for name in [
        "pen_cmd.sh",
        "voice_once.sh",
        "capture_once.sh",
        "ask_once.sh",
        "voices_once.sh",
    ]:
        helper = read(name)
        assert '"$UNIFIED/stop_speech.sh"' in helper, name
        # no private copy of the list of processes to stop
        assert "$9 ==" not in helper, name


def test_the_ear_is_a_preloaded_constructor_and_its_request_is_well_formed():
    source = read("arkasr.c")
    request = json.loads(c_string_define(source, "FULL_REQUEST_JSON"))
    assert list(request) == ["user", "audio", "request"]
    assert request["audio"] == {
        "format": "wav",
        "codec": "raw",
        "rate": 16000,
        "bits": 16,
        "channel": 1,
    }
    # The request is the service's own sample, the form verified against it on
    # 2026-12-15 (one brace too many in it made the service reject every request).
    assert request["request"]["model_name"] == "bigmodel"
    assert request["request"]["show_utterances"] is True
    assert request["request"]["enable_nonstream"] is False
    # Entered the way libqthook.so is, with no entry point of its own.
    assert "__attribute__((constructor))" in source and "__asm__" not in source
    assert "LD_PRELOAD=.../arkasr.so /bin/true" in source
    assert '"X509_check_host"' in source and '"SSL_ctrl"' in source
    # Small segments: full-size ones vanished on one of the pen's Wi-Fi networks.
    assert "#define TCP_MSS 1200" in source
    assert '#define PATH "/api/v3/plan/sauc/bigmodel_nostream"' in source
    assert '#define RESOURCE "volc.seedasr.sauc.duration"' in source

    magic = EAR.read_bytes()[:20]
    assert magic[:4] == b"\x7fELF" and magic[4] == 2, "64-bit ELF"
    assert int.from_bytes(magic[18:20], "little") == 183, "EM_AARCH64"
    assert int.from_bytes(magic[16:18], "little") == 3, "ET_DYN, a shared object"


@pytest.mark.skipif(
    not (shutil.which("clang") and list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs Apple clang and rust-lld, the toolchain the ear is built with",
)
def test_the_committed_ear_is_what_the_committed_source_builds(tmp_path):
    for name in ["arkasr.c", "build_arkasr.sh"]:
        shutil.copy(UNIFIED / name, tmp_path / name)
    built = subprocess.run(
        [str(tmp_path / "build_arkasr.sh")], capture_output=True, text=True, check=True
    )

    assert "ELF 64-bit LSB shared object, ARM aarch64" in built.stdout
    assert (tmp_path / "arkasr.so").read_bytes() == EAR.read_bytes()


def test_every_fixed_json_line_the_helpers_print_is_well_formed():
    # The pages JSON.parse whatever the hook answers, so one missing brace in a
    # helper's printf (stop-tts lost its "}" once) shows on the pen as a failure.
    checked = 0
    for name in [
        "pen_cmd.sh",
        "voice_once.sh",
        "ask_once.sh",
        "capture_once.sh",
        "voices_once.sh",
    ]:
        helper = read(name)
        for line in re.findall(r"printf '({[^'\n]*?)\\n'", helper):
            if "%" in line:
                continue
            assert json.loads(line)["ok"] in (True, False), (name, line)
            checked += 1
    assert checked >= 8, checked


def test_the_translation_page_is_ours_and_its_helper_works_at_home_and_away():
    # The owner, 2026-12-15: “首页上的对话翻译功能，点进去是原厂，在当前网络下还是
    # 用不了”. The factory page asks the home gateway, so the tile opens ours.
    page = read("TranslatePage.qml")
    assert "PenSettings.page_dialogue_trans" not in page
    for kept in [
        'tr.call("tr-start", tr.dir',
        'tr.call("tr-stop", tr.dir',
        # the key nearer the tip hears Chinese, the other key the foreign language;
        # a tap moves the language on
        'onTalkPressed: tr.startTalk(key === "down" ? "zh" : "other")',
        "onTalkReleased: tr.stopTalk()",
        "onTapped: tr.nextLanguage()",
        "onBack: tr.goBack()",
        '["en", "英语"], ["ja", "日语"], ["fr", "法语"]',
    ]:
        assert kept in page, kept
    assert "对话翻译" in read("CastleHome.qml")

    subprocess.run(["sh", "-n", str(UNIFIED / "translate_once.sh")], check=True)
    helper = read("translate_once.sh")
    for kept in [
        "arecord -q -D default -f S16_LE -r 16000 -c 1 -d 12",
        # at home: the hub hears and interprets
        "api/pen/voice-translate?source=$source&target=$target",
        "/healthz",
        # away from home: the plan hears, GLM interprets (the gateway's prompt),
        # the plan's voice says it
        'sh "$UNIFIED/hear_once.sh" "$WAV"',
        "real-time interpreter translating from",
        "/v1/messages",
        'speak_async "$(cat "$SAID")" "$target"',
        # what the page is told
        '"no_speech"',
        "asr_unavailable",
        "offline",
        "brain_down",
    ]:
        assert kept in helper, kept
    # Away from home the plan's recogniser has Chinese and English only (measured
    # 2026-12-15: Japanese came back as romaji, French wrong).
    refused_away = '*) rm -f "$WAV"; speak_async "出门在外还听不懂这种语言，在家才行" zh'
    assert refused_away in helper
    dispatcher = read("pen_cmd.sh")
    assert (
        "tr-start|tr-stop)" in dispatcher
        and 'exec "$UNIFIED/translate_once.sh" "$verb"' in dispatcher
    )

    speak = read("speak_once.sh")
    for voice in [
        "en_female_allison_uranus_bigtts",
        "ja_female_minimi_uranus_bigtts",
        "fr_female_fr_f47_uranus_bigtts",
        "zh_female_gaolengyujie_uranus_bigtts",
    ]:
        assert voice in speak, voice
    # the pen's own voice has Chinese only
    assert 'if [ "$lang" != "zh" ]; then' in speak


def test_our_pages_ask_the_pen_only_and_never_the_stock_speech():
    for name in [
        "ChatPage.qml",
        "MemoPage.qml",
        "RecorderPage.qml",
        "VoicesPage.qml",
    ]:
        page = read(name)
        assert "http://127.0.0.1:18791/" in page, name
        assert "ttsManager.play(" not in page, name
        assert "PenSettings.pageStack.pop()" in page, name
        assert "hideStockStatusBar: true" in page, name
    assert '"voice-start"' in read("ChatPage.qml") and '"voice-ask"' in read("ChatPage.qml")
    assert '"voice-start"' in read("MemoPage.qml") and '"voice-memo"' in read("MemoPage.qml")


def test_the_home_wifi_icon_lights_up_on_any_connected_ssid_not_just_home_portal():
    """The factory's own signals stay empty at boot — it fills connectSsid and
    netAvailable only inside its manual connect-Wi-Fi flow, so on the
    auto-joined pen the mark sat dim for days while Wi-Fi was up (found by the
    owner on 2026-12-19). The mark therefore reads the minute probe first
    (housekeeping.sh writes net.json, the hook serves it at /state/net) and
    keeps the factory signals as the fallback, so a connect made in the stock
    settings lights it at once."""
    home = read("CastleHome.qml")

    assert 'wifiManager.connectSsid !== ""' in home
    assert "home.wifiConnected" in home
    assert (
        'readonly property bool wifiConnected: netUp || (wifiManager.connectSsid !== "") '
        "|| globalManager.netAvailable" in home
    )
    assert 'Kit.readState("net", function(frame) {' in home
    assert "home.netUp = frame.wifi === 1 || frame.wifi === true" in home
    assert "home.hubSeen = frame.hub === 1 || frame.hub === true" in home
    assert "readonly property bool hubUp: hubSeen || globalManager.netAvailable" in home
    assert "interval: 60000" in home, "one read a minute"
    assert "triggeredOnStart: true" in home
    assert 'import "PenKit.js" as Kit' in home


def test_housekeeping_writes_the_net_probe_for_the_wifi_mark():
    """The probe housekeeping.sh runs once a minute: Wi-Fi is 'wlan0 holds an
    address', the hub is the healthz answer of config.json's api_url — the same
    check the voice path makes. It is written in the background (a curl away
    from home waits up to two seconds, and the supervise loop calls
    housekeeping about three times a second) and moved into place at once, so
    the home never reads half a file."""
    script = UNIFIED.parent / "pen-scripts" / "housekeeping.sh"
    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")

    assert "[ $((now - last)) -ge 60 ] || exit 0" in text, "the probe runs inside the minute gate"
    assert text.index("[ $((now - last)) -ge 60 ] || exit 0") < text.index("net.json.new")
    assert 'ifconfig wlan0 2>/dev/null | grep -q "inet addr" && wifi_up=1' in text
    assert '"$hub_url/healthz"' in text
    assert (
        'printf \'{"wifi":%s,"hub":%s}\\n\' "$wifi_up" "$hub_up" '
        ">/tmp/vibewand-pen-cmd/net.json.new" in text
    )
    assert "mv -f /tmp/vibewand-pen-cmd/net.json.new /tmp/vibewand-pen-cmd/net.json" in text
    assert ") >/dev/null 2>&1 </dev/null &\nexit 0" in text, "the probe never blocks the loop"


HOME_ART = ROOT / "pen-ui" / "assets" / "home"
WIDE, TALL = 148, 96


def png_width(path: Path) -> int:
    """The width a PNG declares in its IHDR chunk."""
    return struct.unpack(">I", path.read_bytes()[16:20])[0]


def test_every_card_has_its_art_and_no_picture_is_too_big_for_one_push():
    """Each card of the home carries a sigil of its own (the owner, 2026-12-15):
    a sigil in gold, a light of its colour and its name in gold, all in
    pen-ui/assets/home/; and every picture of the home is under the size of
    one adb push."""
    cards = cards_of(home_tables())
    names = {"light", "frame", "sig-wifi"}
    names |= {f"{what}{lit}" for what in ("med-46", "med-36") for lit in ("", "-lit")}
    names |= {f"{what}{lit}" for what in ("plate-tall", "plate-wide") for lit in ("", "-lit")}
    names |= {"halo-54", "halo-44"}
    names |= {f"title-{page}" for page in range(6)}
    for key, *_ in cards:
        names |= {f"sig-{key}", f"glow-{key}", f"label-{key}"}
    missing = sorted(name for name in names if not (HOME_ART / f"{name}.png").is_file())
    assert not missing, missing
    too_big = sorted(f.name for f in HOME_ART.glob("*.png") if f.stat().st_size > 45_000)
    assert not too_big, too_big


def test_no_name_is_wider_than_the_room_its_card_gives_it():
    """“很多文字截断了” (the owner, 2026-12-15): on a wide card the name starts
    50 pixels in and stops 8 short of the rule; on a tall card it is centred
    with 4 to spare on either side."""
    for key, _, _, _, _, w, _, *_ in cards_of(home_tables()):
        if int(w) == TALL:
            room = TALL - 8
        else:
            assert int(w) == WIDE, (key, w)
            room = WIDE - 58
        assert png_width(HOME_ART / f"label-{key}.png") <= room, key
    assert not list(HOME_ART.glob("line-*.png")), "no card says more than its name"


def test_the_words_that_name_a_function_are_sixteen_pixels_or_more():
    """AGENTS.md, Product rules (2026-12-15): on the home the words that name a
    function are 16 pixels or more, and nothing a child must read is under 12.
    The names and the lines are drawn by scripts/build_home_art.py at the sizes
    its layers() asks for."""
    art = (ROOT / "scripts" / "build_home_art.py").read_text(encoding="utf-8")
    assert "bake(NAMES[key], 20, 2, gold, True)" in art, "the names of the tall cards"
    assert "bake(NAMES[key], 16, 1.5, gold, True)" in art, "the names of the wide cards"
    assert "bake(title, 13, 2, gold, True)" in art, "the names of the pages"


def test_the_palette_names_only_families_the_pen_has():
    """The few live words of the home (the clock, the battery, the pager) are
    set in a family the pen lists (its stock log prints them at start)."""
    palette = (UNIFIED / "SpellLook.js").read_text(encoding="utf-8")
    for _, family in re.findall(r'"(digits)": "([^"]+)"', palette):
        assert family in {"Noto Serif KR", "Noto Serif JP", "思源宋体", "Gilroy Medium"}, family


def test_home_1_is_the_home_alone_with_its_pictures_and_its_melody():
    """`home-1` is what goes to a pen that carries other sessions' files: the
    home, its parts, every picture it draws with and its melody, each the same
    bytes as its source, and nothing else."""
    batch = ROOT / "pen-batches" / "home-1"
    own = {"make.sh", "check.sh", "post.sh", "after-rollback.sh", "manifest"}
    sources = {name: UNIFIED / name for name in ("CastleHome.qml", "HomeTile.qml", "SpellLook.js")}
    sources["boot-chime.mp3"] = ROOT / "pen-ui" / "assets" / "boot-chime.mp3"
    for picture in HOME_ART.glob("*.png"):
        sources[f"home/{picture.name}"] = picture
    listed = {}
    for line in (batch / "manifest").read_text().splitlines():
        if line.startswith("#"):
            continue
        local, remote, mode = (part.strip() for part in line.split("|"))
        listed[local] = (remote, mode)
        assert (batch / local).read_bytes() == sources[local].read_bytes(), local
    assert set(listed) == set(sources), set(listed) ^ set(sources)
    assert listed["CastleHome.qml"][0] == "/userdata/vibewand/unified/CastleHome.qml"
    assert listed["HomeTile.qml"][0] == "/userdata/vibewand/unified/HomeTile.qml"
    assert listed["home/frame.png"][0] == "/userdata/vibewand/assets/home/frame.png"
    assert listed["boot-chime.mp3"][0] == "/userdata/vibewand/assets/boot-chime.mp3"
    everything = {str(f.relative_to(batch)) for f in batch.rglob("*") if f.is_file()}
    assert everything == own | set(listed), everything ^ (own | set(listed))


def test_dictation_1_is_the_feature_whole_with_its_card_and_the_pictures_that_changed():
    """`dictation-1` carries 听写 whole: the helper, its two pages, their button,
    the hand-over file, the dispatcher and housekeeping with their lines, the
    home with its card, and the fourteen pictures that differ from the trunk
    before it (the three of 听写, the nine of the three cards that became wide
    cards, the first page's name), each the same bytes as its source, and
    nothing else. One apply puts the card and the pages it opens on the pen
    together, and `rollback dictation-1` takes both off."""
    batch = ROOT / "pen-batches" / "dictation-1"
    own = {"make.sh", "check.sh", "post.sh", "after-rollback.sh", "manifest"}
    sources = {
        name: UNIFIED / name
        for name in (
            "dict_once.sh",
            "DictationPage.qml",
            "DictationRunPage.qml",
            "DictButton.qml",
            "Dictation.js",
            "pen_cmd.sh",
            "CastleHome.qml",
        )
    }
    sources["housekeeping.sh"] = ROOT / "pen-scripts" / "housekeeping.sh"
    changed = ("dictation", "words", "history", "settings")
    for key in changed:
        for what in ("glow", "label", "sig"):
            sources[f"home/{what}-{key}.png"] = HOME_ART / f"{what}-{key}.png"
    sources["home/title-0.png"] = HOME_ART / "title-0.png"
    listed = {}
    for line in (batch / "manifest").read_text().splitlines():
        if line.startswith("#"):
            continue
        local, remote, mode = (part.strip() for part in line.split("|"))
        listed[local] = (remote, mode)
        assert (batch / local).read_bytes() == sources[local].read_bytes(), local
    assert set(listed) == set(sources), set(listed) ^ set(sources)
    assert listed["DictationPage.qml"][0] == "/userdata/vibewand/unified/DictationPage.qml"
    assert listed["dict_once.sh"][1] == "755"
    assert listed["CastleHome.qml"][0] == "/userdata/vibewand/unified/CastleHome.qml"
    assert listed["home/sig-dictation.png"][0] == "/userdata/vibewand/assets/home/sig-dictation.png"
    # The home of the batch carries the card that opens the pages of the batch.
    assert '"DictationPage.qml"' in (batch / "CastleHome.qml").read_text(encoding="utf-8")
    everything = {str(f.relative_to(batch)) for f in batch.rglob("*") if f.is_file()}
    assert everything == own | set(listed), everything ^ (own | set(listed))


def test_games_1_is_the_feature_whole_with_its_cards_and_the_pictures_that_changed():
    """`games-1` carries the seven games whole (docs/research/plays/games.md §14):
    the engine, the helpers, the pages and what they share, the games' data,
    the dispatcher with its lines, the home with its two pages, and the
    twenty-three pictures that differ from the trunk before it, each the same
    bytes as its source, and nothing else. One apply puts the cards and the
    pages they open on the pen together, and `rollback games-1` takes both off."""
    batch = ROOT / "pen-batches" / "games-1"
    own = {"make.sh", "check.sh", "post.sh", "after-rollback.sh", "manifest"}
    sources = {
        name: UNIFIED / name
        for name in (
            "games_once.sh",
            "sums_once.sh",
            "recite_once.sh",
            "dict_once.sh",
            "KeyMenu.qml",
            "GameKit.js",
            "VoiceKit.js",
            "CopycatPage.qml",
            "LanesPage.qml",
            "DancingLinePage.qml",
            "MentalSumsPage.qml",
            "WordCardsPage.qml",
            "PoemChainPage.qml",
            "IdiomChainPage.qml",
            "pen_cmd.sh",
            "CastleHome.qml",
        )
    }
    sources["pengame"] = UNIFIED / "pengame" / "pengame"
    for name in ("index.json", "poems.json", "idioms.json", "pinyin.json"):
        sources[f"games/{name}"] = UNIFIED / "games" / name
    for score in sorted((UNIFIED / "games" / "scores").glob("*.json")):
        sources[f"games/scores/{score.name}"] = score
    for key in ("copycat", "lanes", "line", "sums", "cards", "poem", "idiom"):
        for what in ("glow", "label", "sig"):
            sources[f"home/{what}-{key}.png"] = HOME_ART / f"{what}-{key}.png"
    for page in (4, 5):
        sources[f"home/title-{page}.png"] = HOME_ART / f"title-{page}.png"
    listed = {}
    for line in (batch / "manifest").read_text().splitlines():
        if line.startswith("#"):
            continue
        local, remote, mode = (part.strip() for part in line.split("|"))
        listed[local] = (remote, mode)
        assert (batch / local).read_bytes() == sources[local].read_bytes(), local
    assert set(listed) == set(sources), set(listed) ^ set(sources)
    assert len(sources) > 170, "the scores travel with the games"
    for name in (
        "pengame",
        "games_once.sh",
        "sums_once.sh",
        "recite_once.sh",
        "dict_once.sh",
        "pen_cmd.sh",
    ):
        assert listed[name] == (f"/userdata/vibewand/unified/{name}", "755"), name
    assert listed["CastleHome.qml"] == ("/userdata/vibewand/unified/CastleHome.qml", "644")
    assert listed["games/index.json"][0] == "/userdata/vibewand/unified/games/index.json"
    assert listed["home/sig-copycat.png"][0] == "/userdata/vibewand/assets/home/sig-copycat.png"
    # Every file but the helper of 听写, which travels in pieces, is under one USB push.
    for local in listed:
        if local != "dict_once.sh":
            assert (batch / local).stat().st_size <= 49152, local
    # The home of the batch carries every card that opens a page of the batch.
    home = (batch / "CastleHome.qml").read_text(encoding="utf-8")
    for page in (
        "CopycatPage.qml",
        "LanesPage.qml",
        "DancingLinePage.qml",
        "MentalSumsPage.qml",
        "WordCardsPage.qml",
        "PoemChainPage.qml",
        "IdiomChainPage.qml",
    ):
        assert f'"{page}"' in home, page
    # The dispatcher of the batch hands every verb of the games to its helper.
    dispatcher = (batch / "pen_cmd.sh").read_text(encoding="utf-8")
    for line in (
        'game-*) exec "$UNIFIED/games_once.sh" "$verb" ;;',
        'sums-*) exec "$UNIFIED/sums_once.sh" "$verb" ;;',
        'recite-*) exec "$UNIFIED/recite_once.sh" "$verb" ;;',
        'cards-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;',
    ):
        assert line in dispatcher, line
    everything = {str(f.relative_to(batch)) for f in batch.rglob("*") if f.is_file()}
    assert everything == own | set(listed), everything ^ (own | set(listed))
