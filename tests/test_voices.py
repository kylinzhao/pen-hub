"""The voice the pen speaks with: 音色, chosen on a page of its own.

The Ark Agent Plan's voice (doubao-seed-tts-2.0) had one Chinese voice from the
day the plan was wired in, 高冷御姐, named in speak_once.sh. The owner found it
不好听 and asked on 2026-12-16 for a choice, in 设置. voices.json names the
voices offered; voices_once.sh saves the one picked and plays a sample of it;
speak_once.sh asks the plan for the saved voice; VoicesPage.qml is the page;
SettingsVoiceRow.qml puts 音色 into the factory 设置 page. Nothing of the pen's
side can run here, so the helpers run on this Mac with a plan that answers as
told, and the QML is held to what was measured on the pen's own Qt 5.9.4
(docs/verification.md, 2026-12-16).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
CATALOGUE = UNIFIED / "voices.json"
# How the plan names every voice of its 2.0 model.
PLAN_VOICE = re.compile(r"zh_(female|male)_[a-z0-9]+_uranus_bigtts")
THE_VOICE_BEFORE = "zh_female_gaolengyujie_uranus_bigtts"
PICKED = "zh_female_wenroumama_uranus_bigtts"

# The plan's voice as told: the request is kept, and sound comes, or nothing.
PLAN_STANDIN = """#!/bin/sh
while [ $# -gt 0 ]; do
    if [ "$1" = "--data-binary" ]; then shift; cp "${1#@}" "$FAKE_DIR/req.json"; fi
    shift
done
[ "${FAKE_PLAN:-sound}" = sound ] || exit 0
sleep 0.2
printf '{"code":0,"message":"","data":"%s"}\\n' "$(head -c 3200 /dev/zero | /usr/bin/base64)"
printf '{"code":20000000,"message":"OK"}\\n'
"""
# The pen's own voice: it counts how many pieces it was asked to say.
TTS_STANDIN = '#!/bin/sh\necho "$*" >>"$FAKE_DIR/tts.calls"\n'
# speak_once.sh as the page's helper sees it: what it was asked for is kept,
# and it writes sound, or nothing, or nothing the first time and sound the second.
SPEAK_STANDIN = """#!/bin/sh
echo "$SPEAK_VOICE $SPEAK_PLAN_ONLY $2|$1" >>"$FAKE_DIR/speak.calls"
case "${FAKE_SPEAK:-sound}" in
    sound) ;;
    second) [ "$(wc -l <"$FAKE_DIR/speak.calls" | tr -d ' ')" -ge 2 ] || exit 0 ;;
    *) exit 0 ;;
esac
sleep 0.2
head -c 3200 /dev/zero >"$PEN_SPEAK_WORK/say.pcm"
"""


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def catalogue() -> dict:
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


def stand_in(folder: Path, name: str, source: str) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    path.chmod(0o755)


def lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def run_voice_helper(
    tmp_path: Path, verb: str, body: str = "", *, speak: str = "sound", saved: str = ""
):
    """voices_once.sh on this Mac, beside a stop script and a speak script that answer as told."""
    unified = tmp_path / "unified"
    vw_dir = tmp_path / "vibewand"
    for folder in (unified, vw_dir, tmp_path / "speak-work"):
        folder.mkdir(parents=True)
    (unified / "voices.json").write_bytes(CATALOGUE.read_bytes())
    if saved:
        (vw_dir / "voice.json").write_text(saved, encoding="utf-8")
    (tmp_path / "voices-pick.in").write_text(body, encoding="utf-8")
    helper = read("voices_once.sh").replace("VW_DIR=/userdata/vibewand", f"VW_DIR={vw_dir}")
    stand_in(unified, "voices_once.sh", helper)
    stand_in(unified, "stop_speech.sh", '#!/bin/sh\necho stop >>"$FAKE_DIR/stop.calls"\n')
    stand_in(unified, "speak_once.sh", SPEAK_STANDIN)
    env = {
        **os.environ,
        "WORK": str(tmp_path),
        "PEN_SPEAK_WORK": str(tmp_path / "speak-work"),
        # a sample is waited for six seconds on the pen; here for a second and a half
        "PEN_VOICE_WAITS": "15",
        "FAKE_DIR": str(tmp_path),
        "FAKE_SPEAK": speak,
    }
    run = subprocess.run(
        ["sh", str(unified / "voices_once.sh"), verb],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout), vw_dir


def run_speak(tmp_path: Path, text: str, lang: str = "zh", *, plan: str = "sound", **given: str):
    """speak_once.sh on this Mac, the plan answering as told: what it was asked
    for, how many pieces the pen's own voice was given, and its work folder."""
    unified = tmp_path / "unified"
    vw_dir = tmp_path / "vibewand"
    bin_dir = tmp_path / "bin"
    for folder in (unified, vw_dir, tmp_path / "work"):
        folder.mkdir(parents=True)
    (unified / "voices.json").write_bytes(CATALOGUE.read_bytes())
    helper = (
        read("speak_once.sh")
        .replace("WORK=/tmp/vibewand-capture-once", f"WORK={tmp_path / 'work'}")
        .replace("VW_DIR=/userdata/vibewand", f"VW_DIR={vw_dir}")
    )
    stand_in(unified, "speak_once.sh", helper)
    stand_in(vw_dir, "vibewandd", TTS_STANDIN)
    stand_in(vw_dir, "cloud.env", "ARK_PLAN_API_KEY=a-key-for-the-test\n")
    stand_in(bin_dir, "curl", PLAN_STANDIN)
    stand_in(bin_dir, "aplay", "#!/bin/sh\ncat >/dev/null\n")
    if "saved" in given:
        (vw_dir / "voice.json").write_text(json.dumps({"speaker": given.pop("saved")}))
    if "speak_voice" in given:
        given["SPEAK_VOICE"] = given.pop("speak_voice")
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_DIR": str(tmp_path),
        "FAKE_PLAN": plan,
        **given,
    }
    run = subprocess.run(
        ["sh", str(unified / "speak_once.sh"), text, lang],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    request = tmp_path / "req.json"
    asked = (
        json.loads(request.read_text(encoding="utf-8"))["req_params"] if request.exists() else {}
    )
    return asked, len(lines(tmp_path / "tts.calls")), tmp_path / "work"


def test_the_voices_offered_are_the_plans_and_the_default_is_among_them():
    book = catalogue()
    voices = book["voices"]
    # Four tiles on a page, two on a row, in pages like the home's: the first
    # page was a grid that showed four and said nothing of the six under the
    # fold (the owner, 2026-12-16: “一共就四种音效吗”). Two pages and a bit.
    assert 6 <= len(voices) <= 12
    ids = [voice["id"] for voice in voices]
    assert len(set(ids)) == len(ids)
    for voice in voices:
        assert PLAN_VOICE.fullmatch(voice["id"]), voice
        assert 2 <= len(voice["name"]) <= 6 and voice["sex"] in ("女", "男"), voice
    # A voice is named by what it is, not by a person it pretends to be (the
    # owner, 2026-12-16: “温柔妈妈也太扯了，改成温柔女声”).
    for word in ("妈妈", "爸爸", "姐姐", "哥哥", "弟弟", "妹妹", "御姐", "阿虎", "思思"):
        assert not any(word in voice["name"] for voice in voices), word
    assert [voice["name"] for voice in voices if voice["id"] == PICKED] == ["温柔女声"]
    assert book["default"] in ids
    # the voice the pen had before there was a page is still one of them
    assert THE_VOICE_BEFORE in ids


def test_the_page_is_told_the_voices_and_the_one_in_use(tmp_path):
    book = catalogue()
    answer, _ = run_voice_helper(tmp_path / "nothing-saved", "voices")
    assert answer == {"ok": True, "current": book["default"], "voices": book["voices"]}
    saved = json.dumps({"speaker": PICKED}) + "\n"
    answer, _ = run_voice_helper(tmp_path / "saved", "voices", saved=saved)
    assert answer["current"] == PICKED
    # a saved name that is not a voice's is not the pen's
    saved = json.dumps({"speaker": "x' OR 1=1 --"}) + "\n"
    answer, _ = run_voice_helper(tmp_path / "corrupt", "voices", saved=saved)
    assert answer["current"] == book["default"]


def test_a_voice_that_is_not_one_of_the_list_is_refused_and_nothing_is_played(tmp_path):
    for n, body in enumerate(
        ["zh_female_nobody_uranus_bigtts", "", PICKED + "\nrm -rf /", "index.html"]
    ):
        room = tmp_path / str(n)
        answer, vw_dir = run_voice_helper(room, "voices-pick", body)
        assert answer == {"ok": False, "error": "unknown_voice"}, body
        assert not (vw_dir / "voice.json").exists()
        assert not (room / "speak.calls").exists(), "nothing is played for a voice there is not"


def test_a_voice_picked_is_saved_and_a_sample_of_it_is_played_by_the_plan_alone(tmp_path):
    answer, vw_dir = run_voice_helper(tmp_path, "voices-pick", PICKED)
    assert answer == {"ok": True, "current": PICKED, "heard": True}
    kept = json.loads((vw_dir / "voice.json").read_text(encoding="utf-8"))
    assert kept == {"speaker": PICKED}
    voice, plan_only, said = lines(tmp_path / "speak.calls")[0].split(" ", 2)
    assert (voice, plan_only) == (PICKED, "1"), "the voice asked for, the pen's own kept out"
    language, sample = said.split("|", 1)
    assert language == "zh" and len(sample) >= 12, "a sentence of Chinese, said in Chinese"
    stops = len(lines(tmp_path / "stop.calls"))
    assert stops == 1, "what played before is stopped first, and that is all"


def test_when_the_plan_is_silent_the_choice_is_kept_and_the_page_is_told(tmp_path):
    answer, vw_dir = run_voice_helper(tmp_path, "voices-pick", PICKED, speak="nothing")
    assert answer == {"ok": True, "current": PICKED, "heard": False}
    kept = json.loads((vw_dir / "voice.json").read_text(encoding="utf-8"))
    assert kept == {"speaker": PICKED}
    asked = len(lines(tmp_path / "speak.calls"))
    stops = len(lines(tmp_path / "stop.calls"))
    # asked for twice (a stalled connection is tried once more on a new one),
    # and what might have started is stopped each time and at the end
    assert (asked, stops) == (2, 3), (asked, stops)


def test_a_connection_that_stalls_is_tried_once_more_on_a_new_one(tmp_path):
    # Three of thirteen samples on the pen on 2026-12-16 stalled before their
    # first byte; asked again, each answered in under two seconds.
    answer, vw_dir = run_voice_helper(tmp_path, "voices-pick", PICKED, speak="second")
    assert answer == {"ok": True, "current": PICKED, "heard": True}
    asked = [line.split(" ", 2)[:2] for line in lines(tmp_path / "speak.calls")]
    assert asked == [[PICKED, "1"], [PICKED, "1"]], "the same voice, by the plan alone, twice"
    assert len(lines(tmp_path / "stop.calls")) == 2, "stopped before each try, and that is all"


def test_the_pen_speaks_chinese_in_the_saved_voice_and_other_languages_in_their_own(tmp_path):
    default = catalogue()["default"]
    asked, _, _ = run_speak(tmp_path / "nothing-saved", "你好")
    assert asked["speaker"] == default, "nothing chosen: voices.json's default"
    asked, _, _ = run_speak(tmp_path / "saved", "你好", saved=PICKED)
    assert asked["speaker"] == PICKED
    asked, _, _ = run_speak(tmp_path / "corrupt", "你好", saved="x' OR 1=1 --")
    assert asked["speaker"] == default, "a saved name of any other shape is not the pen's"
    asked, _, _ = run_speak(
        tmp_path / "one-call", "你好", speak_voice="zh_male_tiancaitongsheng_uranus_bigtts"
    )
    asked = asked["speaker"]
    assert asked == "zh_male_tiancaitongsheng_uranus_bigtts", "SPEAK_VOICE names it for one call"
    for lang, voice in [
        ("en", "en_female_allison_uranus_bigtts"),
        ("ja", "ja_female_minimi_uranus_bigtts"),
        ("fr", "fr_female_fr_f47_uranus_bigtts"),
    ]:
        asked, _, _ = run_speak(
            tmp_path / lang, "hello" if lang == "en" else "你好", lang, saved=PICKED
        )
        assert asked["speaker"] == voice, lang


def test_a_sample_is_the_plans_voice_or_nothing_and_an_answer_never_falls_silent(tmp_path):
    _, own_voice, work = run_speak(
        tmp_path / "sample-silent", "你好", plan="nothing", SPEAK_PLAN_ONLY="1"
    )
    assert own_voice == 0, "the pen's own voice does not stand in for a voice being judged"
    _, own_voice, work = run_speak(
        tmp_path / "sample-heard", "你好", plan="sound", SPEAK_PLAN_ONLY="1"
    )
    assert own_voice == 0
    assert (work / "say.pcm").stat().st_size == 3200, "its file of sound stays for the page"
    _, own_voice, work = run_speak(tmp_path / "answer-silent", "你好", plan="nothing")
    assert own_voice >= 1, "what the plan did not deliver is still said by the pen itself"
    assert not (work / "say.pcm").exists(), "and an answer leaves no file of sound behind"


def qml_functions(name: str, *wanted: str) -> str:
    """Functions of a QML file as JavaScript 5 text, to run outside QML."""
    text = read(name)
    out = []
    for function in wanted:
        found = re.search(rf"\n    function {function}\([^)]*\) {{.*?\n    \}}\n", text, re.S)
        assert found, (name, function)
        out.append(found.group(0))
    return "".join(out)


def node(script: str) -> None:
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_a_tap_on_a_tile_keeps_the_voice_and_the_keys_step_through_them():
    script = """
var book = %s
var ANSWER, calls = []
var page = {
    voices: book.voices, current: book.default, saved: book.default, note: "", busy: false,
    shown: 0, perPage: 4, pageCount: Math.ceil(book.voices.length / 4),
    call: function(verb, body, onDone) { calls.push([verb, body]); onDone(200, ANSWER) }
}
var picked = book.voices[4], last = book.voices[book.voices.length - 1]
%s
page.indexOf = indexOf; page.pick = pick; page.step = step; page.goTo = goTo
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
// The plan answers: the voice is the pen's and the line says which.
ANSWER = { ok: true, current: picked.id, heard: true }
page.pick(picked.id, picked.name)
same(calls, [["voices-pick", picked.id]], "the helper is asked for the voice tapped")
same([page.current, page.saved, page.busy], [picked.id, picked.id, false], "it is in use")
same(page.note, "正在用：" + picked.name, "and the line says so")
// While a sample plays nothing else is asked.
page.busy = true
page.pick(last.id, last.name)
same(calls.length, 1, "one voice at a time")
// No network: kept all the same, and said.
page.busy = false
ANSWER = { ok: true, current: last.id, heard: false }
page.pick(last.id, last.name)
same([page.current, page.saved, page.note],
     [last.id, last.id, "没网络，听不到试听，但已经选上"], "kept, and said")
// Refused: the one in use comes back.
ANSWER = { ok: false, error: "unknown_voice" }
page.pick(picked.id, picked.name)
same([page.current, page.saved, page.note],
     [last.id, last.id, "没有选上，请再试一次"], "back to the one in use")
// A tap on a volume key: on from the voice in use, back from the one before it,
// and the page that holds the voice is brought into the window.
page.current = book.voices[7].id
ANSWER = { ok: true, heard: true }
page.step(1)
same([calls[calls.length - 1], page.shown], [["voices-pick", book.voices[8].id], 2],
     "the next voice, on the page that holds it")
page.step(-1)
same([calls[calls.length - 1], page.shown], [["voices-pick", book.voices[7].id], 1],
     "the one before")
// Nothing in use: on from the first, back from the last; past the end it starts again.
page.current = ""
page.step(1)
same([calls[calls.length - 1][1], page.shown], [book.voices[0].id, 0], "on from the first")
page.step(-1)
same(calls[calls.length - 1][1], last.id, "back from the last")
page.current = last.id
page.step(1)
same([calls[calls.length - 1][1], page.shown], [book.voices[0].id, 0],
     "the next after the last is the first")
same(page.indexOf("no-such-voice"), -1, "a voice that is not there")
// The line under a name: the sex, unless the name says it itself.
same([tag("温柔女声", "女"), tag("天才童声", "男"), tag("少儿故事", "女")],
     ["", "男声", "女声"], "the line under")
"""
    # two placeholders: the catalogue, and the page's functions as they are written
    script %= (
        json.dumps(catalogue(), ensure_ascii=False),
        qml_functions("VoicesPage.qml", "indexOf", "pick", "step", "goTo", "tag"),
    )
    node(script)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_a_finger_turns_the_pages_and_picks_the_tile_under_it():
    """The page works as the home does (CastleHome.qml): one area takes the
    touches, a drag of 40 pixels turns the page, anything else is a tap on the
    tile under the finger. Four tiles on a page: the owner saw four and asked
    “一共就四种音效吗” (2026-12-16), so the pager says how many pages there are."""
    script = """
var book = %s
var page = {
    voices: book.voices, shown: 0, perPage: 4, pageCount: Math.ceil(book.voices.length / 4),
    slots: [[8, 32], [164, 32], [8, 80], [164, 80]], tileWidth: 148, tileHeight: 44,
    pressX: 0, dragX: 0, dragging: false, lit: -1, picked: [],
    pick: function(id, name) { this.picked.push(id) }
}
%s
page.tileAt = tileAt; page.press = press; page.move = move
page.release = release; page.cancel = cancel; page.goTo = goTo
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
// The four places of a page: a finger put in the middle of each picks its voice.
page.press(80, 54); page.release(80, 54)
page.press(240, 54); page.release(240, 54)
page.press(80, 102); page.release(80, 102)
page.press(240, 102); page.release(240, 102)
same(page.picked.slice(0, 4), [0, 1, 2, 3].map(function(i) { return book.voices[i].id }),
     "the first page, four tiles")
// Between the tiles, above them, under them and in a corner there is nothing.
same([page.tileAt(160, 54), page.tileAt(80, 30), page.tileAt(80, 126), page.tileAt(2, 2)],
     [-1, -1, -1, -1], "the gaps")
same([page.tileAt(8, 32), page.tileAt(155, 75)], [0, 0], "the edge of a tile is the tile")
page.press(160, 54); page.release(160, 54)
same(page.picked.length, 4, "a tap on nothing picks nothing")
// A finger that moves less than 12 pixels is still a tap; one that moves more is a drag.
page.press(80, 54)
same(page.lit, 0, "the tile under the finger lights")
page.move(86, 54)
same([page.dragging, page.lit], [false, 0], "6 pixels along: still a tap")
page.move(60, 54)
same([page.dragging, page.dragX, page.lit], [true, -20, -1], "20 pixels along: a drag, nothing lit")
page.release(160, 54)
same([page.shown, page.dragging, page.dragX, page.picked.length], [0, false, 0, 4],
     "80 pixels to the right before the first page: resistance, nothing picked")
// To the second page: a drag to the left, and its four places hold the next four.
page.press(240, 54); page.move(180, 54); page.release(180, 54)
same(page.shown, 1, "a drag of 60 pixels turns the page")
page.picked = []
page.press(80, 54); page.release(80, 54)
page.press(240, 102); page.release(240, 102)
same(page.picked, [book.voices[4].id, book.voices[7].id], "the second page")
// And back again with a drag to the right.
page.press(80, 54); page.move(150, 54); page.release(150, 54)
same(page.shown, 0, "a drag back")
// The last page has two tiles: its two lower places hold nothing.
page.goTo(2)
page.picked = []
page.press(80, 54); page.release(80, 54)
page.press(240, 54); page.release(240, 54)
page.press(80, 102); page.release(80, 102)
page.press(240, 102); page.release(240, 102)
same(page.picked, [book.voices[8].id, book.voices[9].id], "two tiles, and two empty places")
// Past the last page a drag meets resistance: a third of its way.
page.press(200, 54); page.move(140, 54)
same([page.dragging, Math.round(page.dragX)], [true, -20], "resistance at the end")
page.release(100, 54)
same(page.shown, 2, "nothing past the last page")
// A cancelled touch leaves nothing.
page.press(80, 54)
page.cancel()
same([page.dragging, page.dragX, page.lit], [false, 0, -1], "a cancelled touch leaves nothing")
// A diamond can only name a page there is.
same([page.goTo(9), page.shown], [undefined, 2], "the ninth page is the last")
same([page.goTo(-1), page.shown], [undefined, 0], "before the first page is the first")
// No tile of another page lies under a finger.
same([page.tileAt(80, 54), page.tileAt(240, 102)], [0, 3], "only the page shown has tiles")
"""
    script %= (
        json.dumps(catalogue(), ensure_ascii=False),
        qml_functions("VoicesPage.qml", "tileAt", "press", "move", "release", "cancel", "goTo"),
    )
    node(script)


def test_the_page_is_made_to_a_childs_finger_and_asks_only_the_pen():
    page = read("VoicesPage.qml")
    # Four tiles on a page, two on a row: each 148 by 44, eight from the edge
    # and from its neighbour, the first row under the header and the second
    # above the line of words and the pager.
    slots = re.search(r"readonly property var slots: (\[\[.*?\]\])", page).group(1)
    assert json.loads(slots) == [[8, 32], [164, 32], [8, 80], [164, 80]]
    for kept in [
        "readonly property int perPage: 4",
        "readonly property int tileWidth: 148",
        "readonly property int tileHeight: 44",
        "readonly property int pagerHeight: 44",
        "readonly property int pageCount: "
        "Math.max(1, Math.ceil(page.voices.length / page.perPage))",
        "x: -page.shown * page.width + page.dragX",
        "clip: true",
    ]:
        assert kept in page, kept
    # One area takes the tiles' touches from under the header to above the
    # pager, and it is the last thing: the pager and the back key are above it.
    at = page.index("onPressed: page.press(mouse.x, mouse.y)")
    gesture = page[at - 200 : at]
    assert "width: 320" in gesture and "height: 98" in gesture and "y: 28" in gesture
    tiles = page[page.index("Repeater {") : page.index("// The line under the tiles")]
    assert "MouseArea" not in tiles, "no tile has an area of its own: a drag is never cut short"
    assert re.search(r"id: backArea\n\s+z: 1", page), "the back key wins over the first tile"
    assert "id: pager\n\n        z: 1" in page
    assert page.index("id: forwardPager") < at, "the keys of the pager are declared before the area"
    assert "text: page.note" in page and 'page.call("voices-pick"' in page
    assert 'page.call("voices", "",' in page, "the list comes from the pen, in one place"
    assert "voices.json" not in page.split("\n", 12)[-1], "the page holds no copy of the list"
    assert "PenSettings.pageStack.pop()" in page and "hideStockStatusBar: true" in page
    assert "http://127.0.0.1:18791/" in page and "ttsManager.play(" not in page


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_the_factory_settings_page_gets_its_voice_row_where_its_cells_are():
    script = """
// A factory page as SysSettingsPage.qml makes it: a GridView of cells 160 by 60
// over a ListModel of 13 rows, each {name, pageId, iconSource}.
function factoryPage(rows, first, second) {
    var model = {
        count: rows, list: [], get: function(i) { return this.list[i] },
        insert: function(i, entry) { this.list.splice(i, 0, entry); this.count++ }
    }
    for (var i = 0; i < rows; i++)
        model.list.push({ name: "row" + i, pageId: i === 0 ? first : i === 1 ? second : 100 + i })
    var content = { children: [], made: [] }
    var grid = {
        cellWidth: 160, cellHeight: 60, width: 320, model: model, contentItem: content,
        get count() { return model.count }
    }
    return { children: [grid], grid: grid }
}
var opened = [], all = []
var Qt = { resolvedUrl: function(url) { return url } }
var PenSettings = { page_user_info: 1, page_wifi_settings: 17, page_sys_settings: 16 }
var icon = "qrc:/sogou/images/auto.png"
var AppTheme = { currentTheme: { icon_auto_play_audio: icon } }
var row = {
    index: 2, pageId: 9001, factoryRows: 13, tileWidth: 156, tileHeight: 56, aboveRows: 2,
    grid: null, cell: null, stack: { push: function(page) { opened.push(page) } }
}
// A view gives every row it makes the height 1 (measured on the pen's Qt), so
// a row made after the area would stand over it: the area is aboveRows high.
var cellArea = {
    createObject: function(parent, at) {
        var cell = {
            parent: parent, x: at.x, y: at.y, z: row.aboveRows, width: row.tileWidth,
            height: row.tileHeight, onClicked: row.open
        }
        all.push(cell)
        return cell
    }
}
%s
row.gridOf = gridOf; row.dress = dress; row.open = open
function same(got, want, what) {
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ": " + JSON.stringify(got) + " is not " + JSON.stringify(want))
}
// The settings page: one row more at index 2, in the shape its delegate reads,
// and one area over that row's cell.
var page = factoryPage(13, PenSettings.page_user_info, PenSettings.page_wifi_settings)
var row2 = { name: "音色", pageId: 9001, iconSource: icon }
same(row.dress(page), true, "dressed")
same([page.grid.count, page.grid.model.list[2]], [14, row2], "the row")
// Where the view puts a row: column times cellWidth, row times cellHeight; and
// above the rows, which stand at 1.
same([all.length, all[0].parent, all[0].x, all[0].y, all[0].width, all[0].height, all[0].z],
     [1, page.grid.contentItem, 0, 60, 156, 56, 2], "the area over the cell")
// Shown again, as after the page of voices is left: nothing is done twice.
same([row.dress(page), page.grid.count, all.length], [false, 14, 1], "once per page")
// Another page of the factory, or anything else, is left alone.
var other = factoryPage(9, 5, 6)
same([row.dress(other), row.dress({ children: [] }), row.dress(null)], [false, false, false],
     "not the settings page")
same([all.length, opened.length], [1, 0], "nothing made, nothing opened")
// A settings page that keeps its grid in a child is found all the same.
var deep = { children: [{ children: [factoryPage(13, 1, 17).grid] }] }
same([row.dress(deep), all.length, all[1].x, all[1].y], [true, 2, 0, 60], "two levels down")
// A tap on the area opens the page of voices.
all[0].onClicked()
same(opened, ["VoicesPage.qml"], "the page opened")
"""
    script %= qml_functions("SettingsVoiceRow.qml", "gridOf", "dress", "open")
    node(script)


def test_the_root_dresses_the_settings_page_and_the_dispatcher_names_the_verbs():
    # The component stands beside the page stack it watches, so the home keeps
    # its own file and its checks (home-1, the cards, nothing that runs at rest).
    root = read("CastleRoot.qml")
    assert "SettingsVoiceRow {\n        stack: stack\n    }" in root
    assert "SettingsVoiceRow" not in read("CastleHome.qml")
    row = read("SettingsVoiceRow.qml")
    for kept in [
        "readonly property int pageId: 9001",
        "readonly property int index: 2",
        "readonly property int tileWidth: 156",
        "readonly property int tileHeight: 56",
        "readonly property int factoryRows: 13",
        "readonly property int aboveRows: 2",
        "z: row.aboveRows",
        "cellArea.createObject(g.contentItem",
        "PenSettings.page_user_info",
        "PenSettings.page_wifi_settings",
        "onCurrentItemChanged: row.dress(row.stack.currentItem)",
    ]:
        assert kept in row, kept
    dispatcher = read("pen_cmd.sh")
    assert "voices|voices-pick)" in dispatcher
    assert 'exec "$UNIFIED/voices_once.sh" "$verb"' in dispatcher
    assert "voices-pick" in read("VoicesPage.qml")
