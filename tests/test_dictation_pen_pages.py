"""The two pages of 听写 on the pen and what they say to the helper
(docs/research/dictation.md, section 6): where every button stands and how
large its words are, as the rule for a child's screen asks (AGENTS.md, Product
rules); that every verb the pages name is one the helper answers; and the
pages' functions run outside QML, as the home's are."""

import re
import shutil
import subprocess

import pytest

from tests.test_unified import ES6, UNIFIED, own_lines, qml_tree, read

PAGES = ["DictationPage.qml", "DictationRunPage.qml", "DictButton.qml"]

# Where every button stands, as section 6 of the design places it:
# (x, y, width, height).
BOXES = {
    "DictationPage.qml": {
        "todayButton": (8, 52, 96, 44),
        "threeDayButton": (116, 52, 96, 44),
        "sevenDayButton": (224, 52, 96, 44),
        "random50Button": (8, 104, 150, 44),
        "random100Button": (162, 104, 150, 44),
        "wholeButton": (8, 52, 304, 44),
        "englishButton": (8, 52, 64, 44),
        "chineseButton": (78, 52, 64, 44),
        "tenSecondButton": (154, 52, 48, 44),
        "fifteenSecondButton": (208, 52, 48, 44),
        "twentySecondButton": (262, 52, 48, 44),
        "startButton": (8, 104, 304, 44),
    },
    "DictationRunPage.qml": {
        "againButton": (8, 60, 96, 44),
        "hintButton": (112, 60, 96, 44),
        "pauseButton": (216, 60, 96, 44),
        "endButton": (240, 112, 72, 44),
        "prevButton": (248, 0, 64, 44),
        "sayButton": (256, 52, 56, 44),
        "rightButton": (8, 118, 146, 44),
        "wrongButton": (166, 118, 146, 44),
        "encoreButton": (8, 118, 196, 44),
        "homeButton": (212, 118, 100, 44),
        "homeWideButton": (8, 118, 304, 44),
    },
}


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node["children"])


def own(source: str, head: str, ident: str | None = None) -> str:
    """The lines of the first block whose head begins with `head` and that has
    `ident` when one is named."""
    for node in walk(qml_tree(source)[0]):
        if node["head"].startswith(head) and (
            ident is None or re.search(rf"^\s*id:\s*{ident}\s*$", own_lines(source, node), re.M)
        ):
            return own_lines(source, node)
    raise AssertionError(f"no {head} {ident or ''}")


def box(lines: str) -> tuple[int | None, ...]:
    found = [
        re.search(rf"^\s*{key}:\s*(\d+)\s*$", lines, re.M) for key in ("x", "y", "width", "height")
    ]
    return tuple(int(match.group(1)) if match else None for match in found)


@pytest.mark.parametrize("name", PAGES)
def test_the_qml_of_the_dictation_pages_is_javascript_5(name):
    assert not ES6.search(read(name)), name


@pytest.mark.parametrize("name", PAGES[:2])
def test_every_button_stands_where_the_design_places_it(name):
    source = read(name)
    found = {}
    for node in walk(qml_tree(source)[0]):
        if node["head"].startswith("DictButton"):
            lines = own_lines(source, node)
            ident = re.search(r"^\s*id:\s*(\w+)\s*$", lines, re.M)
            assert ident, node["head"]
            found[ident.group(1)] = box(lines)
    assert found == BOXES[name]


@pytest.mark.parametrize("name", PAGES[:2])
def test_the_back_key_is_56_by_44_where_every_page_has_it(name):
    assert box(own(read(name), "MouseArea", "backArea")) == (0, 0, 56, 44)


@pytest.mark.parametrize("name", PAGES)
def test_no_word_is_under_twelve_pixels_and_no_button_s_under_fourteen(name):
    sizes = [int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", read(name))]
    assert sizes and min(sizes) >= 12, sizes
    if name == "DictButton.qml":
        assert "property int size: 16" in read(name)
        assert re.search(r"font\.pixelSize: button\.gold \? 20 : button\.size", read(name))
    else:
        # The words that name an action are 14 or more: every size a page gives
        # a button is 14 or 16, and the 12 and 13 are lines nobody taps.
        assert set(map(int, re.findall(r"^\s*size:\s*(\d+)", read(name), re.M))) <= {14, 16}


def test_a_row_of_the_sources_is_48_high_for_a_finger():
    source = read("DictationPage.qml")
    assert re.search(r"^\s*height:\s*48\s*$", own(source, "delegate: Rectangle"), re.M)
    area = own(source, "MouseArea", "rowArea")
    assert "anchors.fill: parent" in area and "enabled: !modelData.dim" in area


def test_the_run_page_holds_the_screen_while_it_reads_and_leaves_no_thing_running():
    run = read("DictationRunPage.qml")
    assert "property bool slidePopEnabled: false" in run, "a drifting finger leaves no round"
    assert "devManager.setScrBrightTimeTimerEnabled(!on)" in own(run, "function setLit")
    destruction = own(run, "Component.onDestruction:")
    assert "hush()" in destruction and "setLit(false)" in destruction
    for name in PAGES[:2]:
        assert re.search(r"^\s*VolumeKeys \{", read(name), re.M), f"{name} takes the volume keys"


def test_every_verb_the_pages_name_is_one_the_helper_answers():
    helper = (UNIFIED / "dict_once.sh").read_text(encoding="utf-8")
    answered = set(re.findall(r"^\s+(dict-[a-z-]+)\)", helper, re.M))
    named: set[str] = set()
    for name in PAGES[:2]:
        named |= set(re.findall(r"(?:Kit\.post|post)\(\"([a-z-]+)\"", read(name)))
    assert named <= answered, named - answered
    # dict-leave and dict-close are posted through a variable (leave <verb>).
    run = read("DictationRunPage.qml")
    assert '"dict-leave"' in run and '"dict-close"' in run
    assert named == answered - {"dict-state", "dict-prefs", "dict-leave", "dict-close"}, (
        "every verb is used"
    )


# ---- the pages' functions, run outside QML ----


def functions(name: str, on: str) -> str:
    """The functions of a page as JavaScript 5 text, each put on `on`, the
    page's own object as the harness has it."""
    source = read(name)
    found = list(re.finditer(r"\n    function (\w+)\([^)]*\) \{.*?\n    \}\n", source, re.S))
    assert found, name
    return "".join(f.group(0) for f in found) + "".join(
        f"\n{on}.{f.group(1)} = {f.group(1)}" for f in found
    )


needs_node = pytest.mark.skipif(
    not shutil.which("node"), reason="needs Node to run the page's JavaScript"
)


def in_node(script: str) -> None:
    done = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=30, check=True
    )
    assert done.stdout == ""


# The pen as the two pages use it: the hook's door (every call is answered by
# the reply queued for it), the speaker, the screen's switch, the timers.
HARNESS = """
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
var posted = []
var stack = []
var Round = {sid: "", fresh: false, frame: null, title: ""}
var PenSettings = {pageStack: {
    push: function(page) { stack.push(String(page)) },
    pop: function() { stack.push("pop") }}}
var Qt = {resolvedUrl: function(url) { return url }}
var replies = []
var Kit = {post: function(verb, body, onDone) {
    posted.push([verb, body])
    if (!replies.length)
        throw new Error("no reply queued for " + verb)
    replies.shift()(verb, body, onDone)
}}
function clock() {
    var c = {restarts: 0, stops: 0, interval: 0}
    c.restart = function() { c.restarts++ }
    c.stop = function() { c.stops++ }
    c.fire = function() { if (c.onTriggered) c.onTriggered() }
    return c
}
var tts = []
var ttsManager = {
    stop: function() { tts.push("stop") },
    play: function(text, lang) { tts.push(["play", text, lang]) }
}
var lit = []
var devManager = {setScrBrightTimeTimerEnabled: function(on) { lit.push(on) }}
var bar = {width: 304}
function frame(changes) {
    var f = {ok: true, sid: "s", source: "words", scope: "today", phase: "reading",
        paused: false, round: 1,
             pos: 0, count: 3, of: 3, mode: "en", gap: 10, text: "elephant", zh: "大象",
                 hinted: false, hint: "",
             right: 0, wrong: 0, hinted_n: 0, stale: false}
    for (var key in changes) f[key] = changes[key]
    return f
}
function answered(status, data) {
    return function(verb, body, onDone) { onDone(status, data) }
}
function nothing() { return function() {} }
"""

FIRST_PAGE = """
var noticeTimer = clock(), watch = clock()
var page = {view: "sources", counts: {}, rows: [], busy: false, notice: "", source: "",
    sourceName: "",
            scope: "", wordsInRound: 0, mode: "en", gap: 10, running: false, sync: "never",
            scopeNames: {today: "当天", "3d": "三天", "7d": "七天", r50: "随机 50",
                r100: "随机 100"}}
"""

RUN_PAGE = """
var slot = clock(), second = clock(), drain = clock(), noticeTimer = clock()
slot.onTriggered = function() { if (run.reading) run.post("dict-next", {pos: run.frame.pos}) }
var run = {frame: {}, sid: "", backPending: false, leaving: false, lit: false, notice: "",
           movers: ["dict-open", "dict-resume", "dict-next", "dict-continue", "dict-again"]}
Object.defineProperty(run, "reading", {get: function() {
    return run.frame.phase === "reading" && !run.frame.paused }})
"""


@needs_node
def test_the_first_page_shows_its_sources_and_takes_three_taps_to_a_round():
    in_node(
        HARNESS
        + FIRST_PAGE
        + functions("DictationPage.qml", "page")
        + """
var sources = {ok: true, running: false, sync: "done", mode: "zh", gap: 15, wrong: 5,
               words: {today: 12, "3d": 20, "7d": 40, r50: 50, r100: 100, all: 156},
               books: [{id: "wb-0123456789ab", name: "四年级上", count: 20, wrong: 3}],
               frame: frame({phase: "marking", pos: 2, count: 10})}
replies.push(answered(200, sources))
page.refresh()
same(page.rows.map(function(row) { return [row.key, row.name, row.line, row.dim] }), [
    ["resume", "继续上次听写", "对答案 3 / 10", false],
    ["words", "生词本", "今天 12 · 三天 20 · 七天 40 · 共 156", false],
    ["wrong", "错词", "5 个词", false],
    ["book:wb-0123456789ab", "四年级上", "20 词 · 错过 3", false]], "the rows")
same([page.mode, page.gap, page.running, page.sync], ["zh", 15, false, "done"],
    "the last round's choices")

// A round that waits is shown as it stands; one that is over as its score.
same(page.waitingLine(frame({phase: "reading", pos: 2, count: 10})), "3 / 10 · 听写中", "reading")
same(page.waitingLine(frame({phase: "done", right: 7})), "对了 7 个", "done")

// 生词本, 当天: three taps to the setup, and the time it will take.
page.pick(page.rows[1])
same([page.view, page.source, page.sourceName], ["scope", "words", "生词本"], "the scope of 生词本")
page.takeScope("today")
same([page.view, page.scope, page.wordsInRound], ["setup", "today", 12], "setup")
same(page.howLong(), "12 个词，大约 3 分钟", "twelve words at fifteen seconds")
page.gap = 10
same(page.howLong(), "12 个词，大约 2 分钟", "and at ten")

// An empty scope takes no tap and says why; a dim row takes none either.
page.view = "scope"
page.source = "words"
page.counts.words.today = 0
page.takeScope("today")
same([page.view, page.scope, page.notice, noticeTimer.restarts], ["scope", "today",
    "这里还没有生词",
    1], "empty")
page.view = "sources"
page.pick({key: "wrong", dim: true})
same([page.view, page.source], ["sources", "words"], "nothing")
page.pick({key: "book:wb-0123456789ab", name: "四年级上"})
same([page.view, page.source, page.sourceName], ["scope", "book:wb-0123456789ab", "四年级上"],
    "a book")
page.takeScope("")
same([page.view, page.scope, page.wordsInRound, page.roundTitle({source: "book:wb-0123456789ab",
    scope: ""})],
     ["setup", "", 20, "四年级上"], "a book is dictated whole")

// The back key walks the three states back, and then leaves.
page.goBack(); same(page.view, "scope", "back from the setup")
page.goBack(); same(page.view, "sources", "back from the scope")
page.goBack(); same(stack, ["pop"], "back from the sources")
"""
    )


@needs_node
def test_the_first_page_opens_a_round_or_shows_one_that_waits():
    in_node(
        HARNESS
        + """
var noticeTimer = clock(), watch = clock()
var page = {view: "setup", counts: {books: [{id: "wb-0123456789ab", name: "四年级上", count: 20}]},
    rows: [],
            busy: false, notice: "", source: "book:wb-0123456789ab", sourceName: "四年级上",
                scope: "",
            wordsInRound: 20, mode: "en", gap: 10, running: false, sync: "done",
            scopeNames: {today: "当天", "3d": "三天", "7d": "七天", r50: "随机 50",
                r100: "随机 100"}}
"""
        + functions("DictationPage.qml", "page")
        + """
// 开始听写: dict-open with what was picked; the run page is opened with its answer.
replies.push(answered(200, frame({source: "book:wb-0123456789ab", scope: "", count: 20})))
page.start()
same(posted, [["dict-open",
    '{"source":"book:wb-0123456789ab","scope":"","mode":"en","gap":10}']], "the body")
same([Round.sid, Round.fresh, Round.frame.count, Round.title], ["s", true, 20, "四年级上"],
    "what the run page is given")
same([stack, page.busy], [["DictationRunPage.qml"], false], "the run page")

// Nothing to dictate: the page stays and says so.
stack.length = 0
Round.sid = ""
replies.push(answered(200, {ok: false, error: "no_words", frame: null}))
page.start()
same([stack, page.notice, Round.sid], [[], "这里没有能听写的词", ""], "no round")

// The hub did not answer in time: the line says so, all the same.
replies.push(answered(0, null))
page.start()
same([page.notice, page.busy], ["没有开始，请再试一次", false], "a timeout")

// With no word to dictate the start takes no tap at all.
page.wordsInRound = 0
page.start()
same(posted.length, 3, "nothing asked")

// 继续上次听写: the run page resumes the round that waits, titled as it was opened.
page.counts = {frame: frame({sid: "old", source: "words", scope: "7d", phase: "reading",
    paused: true})}
page.pick({key: "resume"})
same([Round.sid, Round.fresh, Round.frame, Round.title], ["old", false, null, "生词本 七天"],
    "resumed")
same(stack, ["DictationRunPage.qml"], "the run page")
"""
    )


@needs_node
def test_a_round_reads_a_slot_at_a_time_and_goes_on_to_the_marking_and_the_score():
    in_node(
        HARNESS
        + RUN_PAGE
        + functions("DictationRunPage.qml", "run")
        + """
// Opened from 开始听写: the first word is read at once, in English, twice.
Round = {sid: "s", fresh: true, frame: frame({}), title: "生词本 当天"}
run.open()
same(tts, ["stop", "stop", ["play", "elephant", "en-US"]], "the first word is read")
same([slot.interval, slot.restarts, drain.restarts, run.lit, lit], [10000, 1, 1, true, [false]],
    "the slot")
second.fire()
same(tts.slice(-1), [["play", "elephant", "en-US"]], "the second reading")

// The end of the slot asks for the next word; its frame reads it.
replies.push(answered(200, frame({pos: 1, text: "apple", zh: "苹果"})))
slot.fire()
same(posted, [["dict-next", '{"sid":"s","pos":0}']], "dict-next")
same(run.frame.pos, 1, "the frame of the next word")
same(tts.slice(-2), ["stop", ["play", "apple", "en-US"]], "the next word is read")
same(lit, [false], "the screen is still held")
same([slot.restarts, drain.restarts], [2, 2], "the slot and the bar start over")

// After the last slot the round goes on to the marking: nothing sounds or moves.
var stops = [slot.stops, second.stops, drain.stops]
replies.push(answered(200, frame({phase: "marking", pos: 0, text: "elephant", zh: "大象"})))
slot.fire()
same([run.frame.phase, run.frame.text, run.frame.zh], ["marking", "elephant", "大象"],
    "the marking")
same(tts.slice(-1), ["stop"], "nothing sounds")
same([slot.stops - stops[0], second.stops - stops[1], drain.stops - stops[2], bar.width], [1, 1,
    1, 304], "nothing moves; the bar is whole")
same(run.markText(), "大象", "the Chinese under the word")
same(lit, [false], "the screen is held through the marking")

// 对了, 错了: a mark each, until the last makes the score.
replies.push(answered(200, frame({phase: "marking", pos: 1, text: "apple", zh: "苹果", right: 1})))
run.mark(true)
same(JSON.parse(posted.slice(-1)[0][1]), {sid: "s", pos: 0, ok: 1}, "a mark")
replies.push(answered(200, frame({phase: "done", pos: 3, right: 1, wrong: 1, hinted_n: 1})))
run.mark(false)
same(JSON.parse(posted.slice(-1)[0][1]), {sid: "s", pos: 1, ok: 0}, "a mark")
same([run.frame.phase, run.scoreLine(), run.lit, lit], ["done", "错了 1 个 · 用了提示 1 个",
    false, [
    false, true]], "the score")

// 错的再听一遍: a new round of the wrong words, read at once.
replies.push(answered(200, frame({round: 2, count: 1, of: 1, text: "apple"})))
run.again()
same(posted.slice(-1)[0], ["dict-again", '{"sid":"s"}'], "dict-again")
same([run.frame.round, tts.slice(-2), slot.restarts, lit.slice(-1)[0]], [2, ["stop", ["play",
    "apple", "en-US"]], 3, false], "read again")

// The back key while it reads leaves: the round waits, and the screen is let go.
replies.push(nothing())
run.goBack()
same([posted.slice(-1)[0], Round.sid, run.leaving, stack, lit.slice(-1)[0]], [
    ["dict-leave", '{"sid":"s"}'], "s", true, ["pop"], true], "left")

// A round that is all right says so, and its back key closes it.
Round.sid = "s"
run.frame = frame({phase: "done", wrong: 0})
same(run.scoreLine(), "全都对了", "all right")
replies.push(nothing())
run.goBack()
same([posted.slice(-1)[0], Round.sid], [["dict-close", '{"sid":"s"}'], ""], "closed")
"""
    )


@needs_node
def test_a_round_that_waits_comes_back_paused_and_the_child_says_when_it_goes_on():
    in_node(
        HARNESS
        + RUN_PAGE
        + functions("DictationRunPage.qml", "run")
        + """
Round = {sid: "s", fresh: false, frame: null, title: "生词本 当天"}
replies.push(answered(200, frame({paused: true})))
run.open()
same(posted, [["dict-resume", '{"sid":"s"}']], "resumed")
same([run.frame.paused, tts, run.lit, slot.restarts], [true, ["stop"], false, 0],
    "nothing is read over a pause")
same(run.hintText(), "已暂停", "the line says so")

// 继续: the word in place is read again and the slot starts over.
replies.push(answered(200, frame({paused: false, pos: 2})))
run.togglePause()
same(posted.slice(-1)[0], ["dict-continue", '{"sid":"s"}'], "dict-continue")
same([run.frame.paused, run.frame.pos, tts.slice(-3), slot.restarts, run.lit],
     [false, 2, ["stop", "stop", ["play", "elephant", "en-US"]], 1, true], "on")

// 暂停, or the screen gone dark: nothing sounds or moves until the child goes on.
var stops = [slot.stops, second.stops]
replies.push(answered(200, frame({paused: true, pos: 2})))
run.togglePause()
// Twice over: at the tap, and again when the answer comes.
same([posted.slice(-1)[0], tts.slice(-1), slot.stops - stops[0], second.stops - stops[1],
    run.lit, lit.slice(-1)], [
    ["dict-pause", '{"sid":"s"}'], ["stop"], 2, 2, false, [true]], "paused")
same(lit.slice(-1)[0], true, "the screen's timer runs again")
same([run.hintText(), run.reading], ["已暂停", false], "still paused")
// A late tick of the timer asks for nothing while the round is paused.
var asks = posted.length
slot.fire()
same(posted.length, asks, "no dict-next over a pause")

// The run page with no round to show goes back at once; one the helper lost too.
Round = {sid: "", fresh: false, frame: null}
stack.length = 0
run.open()
same([stack, posted.length], [["pop"], 3], "nothing to show")
Round = {sid: "gone", fresh: false, frame: null}
replies.push(answered(200, {ok: false, error: "no_session", frame: null}), nothing())
run.open()
same([posted.slice(-2), stack], [
    [["dict-resume", '{"sid":"gone"}'], ["dict-leave", '{"sid":"gone"}']], ["pop", "pop"]],
        "lost: back, and left")
"""
    )


@needs_node
def test_chinese_is_read_by_the_helper_and_the_keys_do_what_the_buttons_do():
    in_node(
        HARNESS
        + RUN_PAGE
        + functions("DictationRunPage.qml", "run")
        + """
// A Chinese round: dict-say reads the word; the page's own speaker is stopped and silent.
Round = {sid: "s", fresh: true, frame: frame({mode: "zh"}), title: "生词本 当天"}
replies.push(nothing())
run.open()
same(posted, [["dict-say", '{"sid":"s","pos":0}']], "dict-say")
same(tts, ["stop"], "the English speaker is not used")
same(run.hintText(), "", "no hint until asked")

// A word with no Chinese is read in English, and the line says so.
run.take("dict-next", frame({pos: 1, mode: "zh", zh: ""}))
same([tts.slice(-1), run.hintText()], [[["play", "elephant", "en-US"]], "没有中文释义，读的是英文"],
    "in English")
same(run.markText(), "没有中文释义", "and in the marking")

// 音量+ is 提示: asked once, and the slot starts over for it.
replies.push(answered(200, frame({pos: 1, mode: "zh", zh: "", hinted: true,
    hint: "e _ _ _ _ _ _ _（8 个字母）"})))
run.keyTapped("up")
same([posted.slice(-1)[0], JSON.parse(posted.slice(-1)[0][1])], [["dict-hint",
    '{"sid":"s","pos":1}'], {sid: "s", pos: 1}], "dict-hint")
same([slot.restarts, run.hintText()], [3, "e _ _ _ _ _ _ _（8 个字母）"],
    "the hint, and the slot over")
var asks = posted.length
run.keyTapped("up")
same([posted.length, slot.restarts], [asks, 3], "a word is hinted once")

// 音量− is 再读: in a Chinese round the helper reads the Chinese again.
replies.push(nothing())
run.take("dict-next", frame({pos: 2, mode: "zh", zh: "老虎", text: "tiger"}))
replies.push(nothing())
run.keyTapped("down")
same([posted.slice(-1)[0], tts.slice(-1)], [["dict-say", '{"sid":"s","pos":2}'], ["stop"]],
    "read again: the helper's, not the page's")

// In the marking the keys are 上一个 and 再读, and 再读 is the English word.
run.take("dict-end", frame({phase: "marking", pos: 1, text: "apple", mode: "zh", zh: "苹果"}))
replies.push(answered(200, frame({phase: "marking", pos: 0, mode: "zh"})))
run.keyTapped("down")
same([posted.slice(-1)[0], run.frame.pos], [["dict-back", '{"sid":"s","pos":1}'], 0], "back")
run.frame = frame({phase: "marking", pos: 0, mode: "zh", text: "elephant", zh: "大象"})
run.keyTapped("up")
same([tts.slice(-1), posted.length], [[["play", "elephant", "en-US"]], asks + 3],
    "the answer, in English")
"""
    )


@needs_node
def test_a_reply_that_comes_late_moves_nothing_and_back_keeps_a_mark_changeable():
    in_node(
        HARNESS
        + RUN_PAGE
        + functions("DictationRunPage.qml", "run")
        + """
// The round is on its fourth word; a reply about the third arrives late.
Round = {sid: "s", fresh: true, frame: frame({pos: 3}), title: "生词本 当天"}
run.open()
var before = run.frame
var plays = tts.length
run.take("dict-say", frame({pos: 2}))
same([run.frame, tts.length - plays], [before, 0],
    "a frame of a word the round is past is not shown")
run.take("dict-hint", frame({pos: 3, stale: true}))
same([run.frame, tts.length - plays], [before, 0], "nor a stale one")

// 结束 ends the reading where it is; the marking takes 对了, and 上一个 goes back.
replies.push(answered(200, frame({phase: "marking", pos: 0, count: 4})))
run.end()
same([posted.slice(-1)[0], run.frame.phase], [["dict-end", '{"sid":"s"}'], "marking"], "ended")
replies.push(answered(200, frame({phase: "marking", pos: 1})))
run.mark(true)
replies.push(answered(200, frame({phase: "marking", pos: 2})))
run.mark(true)
replies.push(answered(200, frame({phase: "marking", pos: 1})))
run.back()
same([posted.slice(-1)[0], run.frame.pos], [["dict-back", '{"sid":"s","pos":2}'], 1], "a word back")
// A frame that goes back with no 上一个 asked is late, not an answer.
run.take("dict-mark", frame({phase: "marking", pos: 0}))
same(run.frame.pos, 1, "not taken")
// 上一个 at the first word asks nothing.
run.frame = frame({phase: "marking", pos: 0})
var asks = posted.length
run.back()
same(posted.length, asks, "nothing to go back to")

// A verb the helper cannot answer says so on the line.
replies.push(answered(200, {ok: false, error: "no_disk", frame: null}))
run.mark(true)
same([run.notice, noticeTimer.restarts], ["没有成功，请再试一次", 1], "the line says it")
"""
    )
