"""The plays of the pen's own ground that speak and listen (docs/research/plays/games.md 9):
the helpers `pen-unified/sums_once.sh` and `pen-unified/recite_once.sh` with the
microphone and the hub stubbed; the hub's own route they post to, with the real hub; what
`VoiceKit.js` makes of what was heard; and the data files `scripts/bake_poems.py` bakes.

The helpers run here the way they run on the pen, under `sh`, with every tool they call
and every path they write taken from the environment. arecord copies a WAV the test made
and holds the microphone until the helper ends it; a small HTTP server of Python's own
stands in for the hub; hear_once.sh is a stub that answers with the recogniser's exit
codes. VoiceKit.js runs in Node, as the pages' functions do elsewhere.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys

import pytest

from tests.test_unified import UNIFIED

GAMES = UNIFIED / "games"
TOKEN = "the-token"
SQLITE = shutil.which("sqlite3") or "sqlite3"
CURL = shutil.which("curl") or "curl"
HELPERS = ["sums_once.sh", "recite_once.sh"]


# ---- VoiceKit.js, in Node

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the kit")


def kit_function() -> str:
    """JavaScript that loads VoiceKit.js and the three data files: Kit, poems, idioms
    (every shelf), sounds (a character's own) and heard (each idiom with its sounds)."""
    names = (
        "number sayNumber saySum showSum sounds "
        "lineMatch idiomSounds idiomMatch chain shuffle books menu step"
    ).split()
    return f"""
var fs = require('fs')
var games = {json.dumps(str(GAMES))}
var src = fs.readFileSync({json.dumps(str(UNIFIED / "VoiceKit.js"))}, 'utf8')
var Kit = new Function(src.replace(/^\\.pragma library\\s*$/m, '')
    + '\\nreturn {{{", ".join(f"{name}: {name}" for name in names)}}}')()
var poems = JSON.parse(fs.readFileSync(games + '/poems.json', 'utf8')).poems
var shelves = JSON.parse(fs.readFileSync(games + '/idioms.json', 'utf8')).shelves
var idioms = [].concat.apply([], shelves.map(function(s) {{ return s.idioms }}))
var sounds = Kit.sounds(JSON.parse(fs.readFileSync(games + '/pinyin.json', 'utf8')))
var heard = Kit.idiomSounds(idioms, sounds)
function same(got, want, what) {{
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ': ' + JSON.stringify(got) + ' is not ' + JSON.stringify(want))
}}
function poem(title) {{
    for (var i = 0; i < poems.length; i++)
        if (poems[i].title === title)
            return poems[i]
    throw new Error('no ' + title)
}}
"""


def in_node(script: str) -> None:
    """Run a kit script: it passes when Node says nothing."""
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout == "", done.stderr + done.stdout


@needs_node
def test_a_number_is_read_from_characters_from_digits_with_a_point_and_a_minus():
    in_node(
        kit_function()
        + """
same([Kit.number('二十四'), Kit.number('24'), Kit.number('俩')],
    [24, 24, 2], 'characters, digits, 俩')
same([Kit.number('二百四十'), Kit.number('两万')], [240, 20000], 'larger')
same([Kit.number('零'), Kit.number('十'), Kit.number('十一'), Kit.number('一百零五')],
    [0, 10, 11, 105], 'zeros')
same([Kit.number('一千零一十'), Kit.number('一万零五')], [1010, 10005], 'more zeros')
same([Kit.number('一百二'), Kit.number('一百二十')], [120, 120], 'a hundred and twenty')
same([Kit.number('一千二百三'), Kit.number('一千二百三十')], [1230, 1230], 'as one says it')
same([Kit.number('三点五'), Kit.number('3.5'), Kit.number('零点五')],
    [3.5, 3.5, 0.5], 'a point')
same([Kit.number('负二'), Kit.number('-3.5')], [-2, -3.5], 'a minus')
same([Kit.number('等于八百六十'), Kit.number('我算了一下，是四十八')],
    [860, 48], 'inside what was said')
same(Kit.number('二十四，不对，是三十六'), 36, 'the last word is the answer')
same([Kit.number(''), Kit.number(null), Kit.number('不知道')], [null, null, null], 'no number')
"""
    )


@needs_node
def test_every_number_the_pen_can_say_is_read_back_as_the_same_number():
    in_node(
        kit_function()
        + """
var bad = []
for (var n = 0; n <= 9999; n++) {
    if (Kit.number(Kit.sayNumber(n)) !== n)
        bad.push(n)
}
same(bad, [], 'said and heard again')
same([Kit.sayNumber(860), Kit.sayNumber(105), Kit.sayNumber(10)],
    ['八百六十', '一百零五', '十'], 'how it is said')
same([Kit.sayNumber(110), Kit.sayNumber(3.5), Kit.sayNumber(10005)],
    ['一百一十', '三点五', '一万零五'], 'with a zero in it')
same(Kit.saySum({q: '340+520', a: 860}), '三百四十，加，五百二十，等于几？', 'read: plus')
same(Kit.saySum({q: '560-380'}), '五百六十，减，三百八十，等于几？', 'read: minus')
same(Kit.saySum({q: '7*8'}), '七，乘以，八，等于几？', 'read: times')
same([Kit.saySum({q: '42/7'}), Kit.saySum({q: 'abc'})],
    ['四十二，除以，七，等于几？', ''], 'read: over; a shape it does not know')
same([Kit.showSum({q: '340+520'}), Kit.showSum({q: '560-380'}), Kit.showSum({q: 'abc'})],
    ['340 + 520 =', '560 - 380 =', ''], 'a sum as the page shows it')
same([Kit.showSum({q: '7*8'}), Kit.showSum({q: '42/7'})],
    ['7 乘 8 =', '42 除以 7 ='], 'in words the font has')
"""
    )


@needs_node
def test_a_poem_line_is_matched_by_its_sounds_with_room_for_the_microphone():
    in_node(
        kit_function()
        + """
var line = poem('咏柳').lines[0]
same(Kit.lineMatch(line, '碧玉妆成一树高', sounds), {ok: true, right: 7, of: 7}, 'said right')
// 装 for 妆 is an ear's mistake: the sounds are the same
same(Kit.lineMatch(line, '碧玉装成一树高', sounds).right, 7, "the ear's mistake")
same(Kit.lineMatch(line, '碧玉妆成树高', sounds), {ok: true, right: 6, of: 7}, 'one left out')
same(Kit.lineMatch(line, '下一句是，碧玉妆成一树高。', sounds).right, 7, 'inside a sentence')
same(Kit.lineMatch(line, '二月春风似剪刀', sounds), {ok: false, right: 0, of: 7}, 'another line')
same(Kit.lineMatch(line, '碧玉成树高', sounds), {ok: false, right: 5, of: 7}, 'two left out')
same(Kit.lineMatch(line, '', sounds).ok, false, 'nothing was heard')
var short = poem('敕勒歌').lines[1]
same(short[0], '天似穹庐', 'the line')
same(Kit.lineMatch(short, '天似穹庐', sounds), {ok: true, right: 4, of: 4}, 'four characters')
same(Kit.lineMatch(short, '天似穷庐', sounds).ok, true, 'a homophone')
same(Kit.lineMatch(short, '天似庐', sounds).ok, false, 'one of four left out')
var frost = poem('静夜思').lines[1]
same(Kit.lineMatch(frost, '疑是地上双', sounds), {ok: true, right: 5, of: 5}, '霜 heard as 双')
"""
    )


@needs_node
def test_an_idiom_is_known_by_its_sounds_and_joins_by_the_first_one():
    in_node(
        kit_function()
        + """
same(Kit.idiomMatch('意气风发', 'yi', heard, sounds),
    {ok: true, text: '意气风发', last: 'fa', known: true}, 'a known one')
same(Kit.idiomMatch('一名惊人', 'yi', heard, sounds),
    {ok: true, text: '一鸣惊人', last: 'ren', known: true}, "an ear's mistake")
same(Kit.idiomMatch('我接义不容辞', 'yi', heard, sounds),
    {ok: true, text: '义不容辞', last: 'ci', known: true}, 'a homophone')
var off = Kit.idiomMatch('三心二意', 'yi', heard, sounds)
same([off.ok, off.text, off.known], [false, '三心二意', true], 'known, but not with that sound')
same(Kit.idiomMatch('我想一想', 'yi', heard, sounds), null, 'nothing to join')
var mine = Kit.idiomMatch('医卜星相', 'yi', heard, sounds)
same([mine.ok, mine.text, mine.known], [true, '医卜星相', false], "the child's own, by its sound")
same(Kit.chain('yi', heard).length > 50, true, 'many begin with yi')
same(Kit.chain('yi', heard).every(function(x) { return x[1] === 'yi' }), true, 'all of them')
var mixed = Kit.shuffle([1, 2, 3, 4, 5, 6, 7, 8]).sort()
same(mixed, [1, 2, 3, 4, 5, 6, 7, 8], 'a copy in another order')
"""
    )


@needs_node
def test_the_poem_menu_has_the_textbook_books_and_the_seventy_five():
    in_node(
        kit_function()
        + """
var books = Kit.books(poems)
same(books.map(function(b) { return b.name }),
    ['一上', '一下', '二上', '二下', '三上', '三下', '四上', '四下', '必背 75 首'], 'the books')
same(books[books.length - 1].ids.length, 75, 'the seventy-five')
same(poem('静夜思').book.split(' ').sort(), ['kb17', '一下'], 'in two books')
same([Kit.menu(0, 4).rows, Kit.menu(1, 4).rows, Kit.menu(2, 4).rows, Kit.menu(3, 4).rows],
    [[0, 1, 2], [0, 1, 2], [1, 2, 3], [1, 2, 3]], 'three rows; the window stops at the ends')
same([Kit.menu(0, 2).rows, Kit.menu(1, 2).rows, Kit.menu(0, 1).rows, Kit.menu(0, 0)],
    [[0, 1, -1], [0, 1, -1], [-1, 0, -1], {rows: [-1, -1, -1], place: '0/0', more: false}],
    'a short list: -1 where it has no row')
same([Kit.menu(1, 31).place, Kit.menu(30, 31).place, Kit.menu(0, 31).more, Kit.menu(29, 31).more],
    ['2/31', '31/31', true, false], 'the place and whether more follow')
same([Kit.step(0, -1, 4), Kit.step(3, 1, 4), Kit.step(1, 1, 4)], [3, 0, 2], 'it wraps')
"""
    )


# ---- the data files


def test_the_data_files_are_whole_and_small():
    for name in ("poems.json", "idioms.json", "pinyin.json"):
        assert (GAMES / name).stat().st_size < 48 * 1024, name
    poems = json.loads((GAMES / "poems.json").read_text(encoding="utf-8"))
    sounds = json.loads((GAMES / "pinyin.json").read_text(encoding="utf-8"))["sounds"]
    said = {ch: sound for sound, chars in sounds.items() for ch in chars}

    numbers = sorted(
        int(tag[2:])
        for poem in poems["poems"]
        for tag in poem["book"].split()
        if tag.startswith("kb")
    )
    assert numbers == list(range(1, 76)), "the seventy-five of the appendix, each once"
    assert len(poems["poems"]) == 90
    for poem in poems["poems"]:
        assert set(poem) == {"title", "author", "book", "source", "lines"}, poem["title"]
        assert poem["source"] and poem["lines"], poem["title"]
        for text, pinyin in poem["lines"]:
            chars = [ch for ch in text if "\u3400" <= ch <= "\u9fff"]
            assert pinyin.split() == [said[ch] for ch in chars], (poem["title"], text)
            assert not text.endswith(("，", "。", "？", "！", "；")), text

    idioms = json.loads((GAMES / "idioms.json").read_text(encoding="utf-8"))
    flat = [idiom for shelf in idioms["shelves"] for idiom in shelf["idioms"]]
    assert [shelf["name"] for shelf in idioms["shelves"]] == ["常用", "较常用", "更多"]
    assert len(flat) == 1339 and len({i[0] for i in flat}) == 1339
    for word, first, last in flat:
        assert re.fullmatch(r"[\u4e00-\u9fff]{4}", word), word
        assert re.fullmatch(r"[a-z]{1,6}", first) and re.fullmatch(r"[a-z]{1,6}", last), word
    # The first and last are read from the whole idiom, not a character alone.
    assert [idiom for idiom in flat if idiom[0] == "一目十行"] == [["一目十行", "yi", "hang"]]
    assert [idiom for idiom in flat if idiom[0] == "拔苗助长"] == [["拔苗助长", "ba", "zhang"]]


def test_the_bake_is_what_is_on_disk():
    pytest.importorskip("pypinyin", reason="needs pypinyin: uv run --with pypinyin")
    done = subprocess.run(
        [sys.executable, str(UNIFIED.parent / "scripts/bake_poems.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
