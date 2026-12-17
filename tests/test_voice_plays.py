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
