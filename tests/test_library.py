"""我的音乐: the library and the player on the pen (pen-unified/lib_once.sh, lib_play.sh).

The pen is not here, so nothing sounds. What these checks hold instead, on
this Mac:

- the helper with the real decoder (mpg123), the real text converter
  (sqlite3) and the real shell it runs under (`LIB_SH`, `/bin/sh` here;
  `dash` is the closest relative of the pen's busybox ash that this Mac has);
- the sound through a stub in place of aplay that reads at the pace of sound
  and counts the bytes, so a chain that is silenced, held or let run shows
  in what the stub read;
- MP3s made here with lame, with ID3v2 tags written by hand in the three
  encodings the helper meets (UTF-8, UTF-16 with a BOM, Latin-1).

What they hold the helper to is docs/research/music.md, sections 3 to 5.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HELPER = UNIFIED / "lib_once.sh"
PLAYER = UNIFIED / "lib_play.sh"
SCRIPTS = [HELPER, PLAYER]
SH = os.environ.get("LIB_SH", "/bin/sh")
USB_LIMIT = 49152  # each file: the cable cannot carry more in one piece
pytestmark = pytest.mark.skipif(
    not (shutil.which("mpg123") and shutil.which("lame") and shutil.which("sqlite3")),
    reason="needs mpg123, lame and sqlite3 on this Mac",
)

STUB_APLAY = """import os, signal, sys, time
# Stands in for aplay: reads stdin and counts the bytes, and never returns
# before the sound it read would have lasted. SIGTERM ends it at once, as the
# pen's killall aplay does. APLAY_LOG gets the byte count.
args = sys.argv[1:]
rate = int(args[args.index("-r") + 1]); ch = int(args[args.index("-c") + 1])
bps = rate * ch * 2
log = os.environ.get("APLAY_LOG")
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
fd = sys.stdin.fileno()
got = 0
t0 = time.monotonic()
while True:
    data = os.read(fd, bps // 20)
    if not data:
        break
    got += len(data)
    if log:
        with open(log, "w") as fh:
            fh.write("%d\\n" % got)
    due = t0 + got / bps
    wait = due - time.monotonic()
    if wait > 0:
        time.sleep(wait)
sys.exit(0)
"""

STUB_FLOCK = """import fcntl, sys
# Stands in for flock where the Mac has none (the pen has util-linux's).
try:
    fcntl.flock(int(sys.argv[-1]), fcntl.LOCK_EX | (fcntl.LOCK_NB if "-n" in sys.argv else 0))
except BlockingIOError:
    sys.exit(1)
"""


def tone(
    path: Path, seconds: int, rate: int = 44100, channels: int = 2, freq: float = 440.0
) -> None:
    """A WAV of a sine, for lame."""
    frames = bytearray()
    for i in range(rate * seconds):
        v = int(0.25 * 32767 * math.sin(2 * math.pi * freq * i / rate))
        frames += struct.pack("<h", v) * channels
    with wave.open(str(path), "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(frames))


def syncsafe(n: int) -> bytes:
    return bytes([(n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F])


def id3_text(enc: bytes, text: str) -> bytes:
    if enc == b"\x03":
        return b"\x03" + text.encode("utf-8") + b"\x00"
    if enc == b"\x01":
        return b"\x01" + b"\xff\xfe" + text.encode("utf-16-le") + b"\x00\x00"
    if enc == b"\x00":
        return b"\x00" + text.encode("latin-1") + b"\x00"
    raise ValueError(enc)


def with_tag(mp3: bytes, *frames: tuple[bytes, bytes]) -> bytes:
    """An ID3v2.3 block in front of the audio: each frame an id and its payload."""
    body = b"".join(
        fid + struct.pack(">I", len(payload)) + b"\x00\x00" + payload for fid, payload in frames
    )
    return b"ID3" + b"\x03\x00" + b"\x00" + syncsafe(len(body)) + body + mp3


def mp3(path: Path, seconds: int, **tone_args) -> bytes:
    """lame makes the audio; the bytes come back for a tag to be put in front."""
    wav = path.with_suffix(".wav")
    tone(wav, seconds, **tone_args)
    subprocess.run(
        ["lame", "-b", "128", "--quiet", str(wav), str(path)],
        check=True,
        timeout=120,
        capture_output=True,
    )
    return path.read_bytes()


@pytest.fixture(scope="session")
def tools(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The stubs, written once a session and run once before any test uses them."""
    root = tmp_path_factory.mktemp("libstubs")
    for name, body in (("aplay", STUB_APLAY), ("flock", STUB_FLOCK)):
        path = root / name
        path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={}, check=False, timeout=60, capture_output=True)
    return root


@pytest.fixture(scope="session")
def songs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, bytes]:
    """MP3s for the tests: 30 s with a UTF-16 tag, 3 s with a UTF-8 one, 3 s mono with a
    Latin-1 one, and one with no tag at all."""
    root = tmp_path_factory.mktemp("libsongs")
    long_raw = mp3(root / "long.mp3", 30)
    short_raw = mp3(root / "short.mp3", 3)
    mono_raw = mp3(root / "mono.mp3", 3, rate=22050, channels=1)
    return {
        "long": with_tag(
            long_raw, (b"TIT2", id3_text(b"\x01", "小星星")), (b"TPE1", id3_text(b"\x01", "王雨然"))
        ),
        "short": with_tag(
            short_raw,
            (b"TIT2", id3_text(b"\x03", "Song One")),
            (b"TPE1", id3_text(b"\x03", "Singer")),
        ),
        "mono": with_tag(
            mono_raw,
            (b"TIT2", id3_text(b"\x00", "Frère Jacques")),
            (b"TPE1", id3_text(b"\x00", "Chanson")),
        ),
        "bare": short_raw,
    }


class Pen:
    """The helper, the folders it writes and the knobs of its stubs."""

    def __init__(self, root: Path, tools: Path) -> None:
        self.lib = root / "music"
        (self.lib / "incoming").mkdir(parents=True)
        self.work = root / "work"
        self.work.mkdir()
        self.log = root / "aplay.log"
        self.env = {
            "PATH": os.defpath,
            "WORK": str(self.work),
            "LIB_DIR": str(self.lib),
            "MPG": shutil.which("mpg123"),
            "APLAY": str(tools / "aplay"),
            "APLAY_LOG": str(self.log),
            "SQLITE": shutil.which("sqlite3"),
            "FLOCK": str(tools / "flock"),
            "SH": SH,
            "UNIFIED": str(UNIFIED),
            "RECORDER": "/usr/bin/true",
            "TICK": "0.2",
        }

    def run(self, verb: str, body: str = "", *args: str) -> dict:
        """One call of the helper, as the hook makes it: its one line of JSON."""
        proc = subprocess.run(
            [SH, str(HELPER), verb, body, *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        return json.loads(proc.stdout)

    def post(self, verb: str, body: str = "") -> dict:
        """A verb whose body the hook saved in a file."""
        (self.work / f"{verb}.in").write_text(body, encoding="utf-8")
        proc = subprocess.run(
            [SH, str(HELPER), verb],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        return json.loads(proc.stdout)

    def upload(self, name: str, data: bytes) -> str:
        """What api/upload leaves: a whole file in incoming/."""
        (self.lib / "incoming" / f"{name}.mp3").write_bytes(data)
        return name

    def wait_state(self, want, timeout: float = 5.0) -> dict:
        until = time.monotonic() + timeout
        state: dict = {}
        while time.monotonic() < until:
            state = self.run("lib-state")
            if want(state):
                return state
            time.sleep(0.1)
        raise AssertionError(f"the state never became what was wanted: {state}")

    def heard(self) -> int:
        """The milliseconds of sound the stub read."""
        return (int(self.log.read_text()) // 176) if self.log.is_file() else 0

    def table(self) -> list[tuple[str, ...]]:
        path = self.lib / "library.tsv"
        return (
            [tuple(line.split("\t")) for line in path.read_text().splitlines()]
            if path.is_file()
            else []
        )

    def count(self, word: str) -> int:
        """How many processes of this test's chain carry `word` on their command line."""
        out = subprocess.run(
            ["ps", "-axo", "command="], capture_output=True, text=True, timeout=10
        ).stdout
        return sum(
            1
            for line in out.splitlines()
            if word in line and "ps -axo" not in line and str(self.lib) in line
        )


@pytest.fixture
def pen(tmp_path: Path, tools: Path) -> Pen:
    return Pen(tmp_path, tools)


def test_the_scripts_are_posix_and_small_enough_for_the_cable():
    for script in SCRIPTS:
        assert script.stat().st_size < USB_LIMIT, script
        subprocess.run([SH, "-n", str(script)], check=True, timeout=10, capture_output=True)
        if shutil.which("dash"):
            subprocess.run(["dash", "-n", str(script)], check=True, timeout=10, capture_output=True)


def test_no_awk_program_joins_a_name_to_a_bracket():
    """The pen's awk is busybox's, and it reads `out (x)` as a call of a function
    `out` (measured on the pen, 2026-12-16: “Call to undefined function”); the
    Mac's awk joins the two. A name that is a bare word, with a space or an
    equals sign before it and a bracket after, is such a call unless awk knows
    the name: so no awk program in the two scripts has one that is not a
    built-in. Checked on the text, as `sh -n` is."""
    builtins = {
        "length",
        "substr",
        "index",
        "split",
        "gsub",
        "sub",
        "match",
        "sprintf",
        "sin",
        "cos",
        "atan2",
        "exp",
        "log",
        "sqrt",
        "int",
        "rand",
        "srand",
        "tolower",
        "toupper",
        "system",
        "close",
        "getline",
    }
    # awk's own words, and the two SQL functions the ID3 reader calls inside a string
    keywords = {"if", "for", "while", "do", "else", "cast", "char"}
    for script in SCRIPTS:
        # comments are prose, where a word before a bracket is English
        code = "\n".join(
            line.split("#", 1)[0] for line in script.read_text(encoding="utf-8").splitlines()
        )
        called = {n for n in re.findall(r"(?<![\w$.])([a-z_][a-z0-9_]*)\s*\(", code)}
        defined = set(re.findall(r"^([a-z_][a-z0-9_]*)\(\)\s*[{(]", code, re.M))
        defined |= set(re.findall(r"function\s+([a-z_][a-z0-9_]*)\s*\(", code))
        assert called <= builtins | keywords | defined, (
            script.name,
            sorted(called - builtins - keywords - defined),
        )


def test_a_file_with_no_answer_is_an_unknown_verb(pen: Pen):
    assert pen.run("lib-nothing") == {"ok": False, "error": "bad_verb"}


def test_an_uploaded_track_is_filed_with_its_tag_and_the_list_shows_it(
    pen: Pen, songs: dict[str, bytes]
):
    pen.upload("aaaabbbb", songs["long"])
    answer = pen.run("lib-add", "aaaabbbb")
    assert answer["ok"] and answer["title"] == "小星星" and answer["artist"] == "王雨然", answer
    assert answer["dur"] == 30
    first = answer["id"]
    assert first.startswith("m") and len(first) == 16
    pen.upload("ccccdddd", songs["short"])
    pen.upload("eeeefaaa", songs["mono"])
    pen.upload("ffffaaaa", songs["bare"])
    time.sleep(1.1)  # an id is a second, and is only used once
    second = pen.run("lib-add", "ccccdddd")["id"]
    third = pen.run("lib-add", "eeeefaaa")["id"]
    fourth = pen.run("lib-add", "ffffaaaa")["id"]
    assert len({first, second, third, fourth}) == 4
    listed = pen.run("lib-list", "1")
    assert [t["id"] for t in listed["tracks"]] == [first, second, third, fourth], listed
    assert [t["n"] for t in listed["tracks"]] == [1, 2, 3, 4]
    assert [t["title"] for t in listed["tracks"]] == [
        "小星星",
        "Song One",
        "Frère Jacques",
        "ffffaaaa",
    ]
    assert listed["count"] == 4 and listed["mode"] == "list" and listed["free"] > 0
    assert listed["tracks"][2]["dur"] == 3
    assert (pen.lib / f"{third}.mp3").is_file()
    assert not any((pen.lib / "incoming").iterdir()), "the parts are gone once filed"


def test_a_page_of_the_list_is_twenty_and_the_rest_comes_on_the_next(
    pen: Pen, songs: dict[str, bytes]
):
    ids = []
    for k in range(21):
        name = f"part{k:02d}aa"
        pen.upload(name, songs["short"])
        ids.append(pen.run("lib-add", name)["id"])
        time.sleep(1.05)
    page = pen.run("lib-list", "1")
    assert page["count"] == 21 and len(page["tracks"]) == 20
    assert pen.run("lib-list", "21")["tracks"][0]["id"] == ids[20]


def test_something_that_is_not_mp3_is_refused_and_gone(pen: Pen):
    (pen.lib / "incoming" / "nopeabcd.mp3").write_bytes(b"this is not an mp3")
    assert pen.run("lib-add", "nopeabcd") == {"ok": False, "error": "not_mp3"}
    assert not (pen.lib / "incoming" / "nopeabcd.mp3").exists()
    assert pen.run("lib-add", "zzzzzzzz") == {"ok": False, "error": "no_such_part"}
    assert pen.run("lib-add", "../etc/passwd") == {"ok": False, "error": "bad_id"}


def test_play_reads_the_place_and_silence_keeps_it(pen: Pen, songs: dict[str, bytes]):
    pen.upload("aaaabbbb", songs["long"])
    track = pen.run("lib-add", "aaaabbbb")["id"]
    answer = pen.run("lib-play", track)
    assert answer["ok"] and answer["phase"] == "playing" and answer["pos"] == 0, answer
    state = pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] > 20)
    assert state["id"] == track and state["total"] == 1150, state
    again = pen.run("lib-play", track)
    assert again == {"ok": True, "id": track, "changed": False}, again
    # the pen's silence: stop_speech.sh ends every aplay
    play_pid = int((pen.work / "player-play.pid").read_text())
    os.kill(play_pid, 15)
    state = pen.wait_state(lambda s: s["phase"] == "stopped")
    place = state["pos"]
    assert 0 < place < 1150
    prefs = json.loads((pen.lib / "prefs.json").read_text())
    assert prefs["pos"][track] == place, prefs
    # a tap goes on from there
    answer = pen.run("lib-play", track)
    assert answer["pos"] == place, answer
    state = pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] >= place)
    assert json.loads((pen.lib / "prefs.json").read_text())["pos"] == {}, "the place is used up"
    pen.run("lib-stop")


def test_pause_holds_the_sound_and_resume_lets_it_go(pen: Pen, songs: dict[str, bytes]):
    pen.upload("aaaabbbb", songs["long"])
    track = pen.run("lib-add", "aaaabbbb")["id"]
    pen.run("lib-play", track)
    pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] > 10)
    assert pen.run("lib-pause") == {"ok": True, "phase": "paused"}
    pen.wait_state(lambda s: s["phase"] == "paused")
    time.sleep(0.6)
    a = pen.heard()
    time.sleep(0.6)
    b = pen.heard()
    assert b - a < 150, f"the sound went on while paused: {b - a} ms"
    assert pen.run("lib-pause") == {"ok": False, "error": "not_playing"}
    assert pen.run("lib-resume") == {"ok": True, "phase": "playing"}
    pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] > 30)
    time.sleep(0.7)
    assert pen.heard() - b > 300, "the sound did not go on"
    pen.run("lib-stop")


def test_stop_by_hand_forgets_the_place_and_ends_everything(pen: Pen, songs: dict[str, bytes]):
    pen.upload("aaaabbbb", songs["long"])
    track = pen.run("lib-add", "aaaabbbb")["id"]
    pen.run("lib-play", track)
    pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] > 10)
    assert pen.run("lib-stop") == {"ok": True, "phase": "idle"}
    assert pen.run("lib-state")["phase"] == "idle"
    assert json.loads((pen.lib / "prefs.json").read_text())["pos"] == {}
    time.sleep(0.5)
    assert pen.count("mpg123") == 0 and pen.count("bin/aplay") == 0, (
        "something of the chain is left"
    )
    assert not (pen.work / "player.pid").exists()


def test_seek_moves_ten_seconds_and_the_step_follows_the_mode(pen: Pen, songs: dict[str, bytes]):
    for name, song in (("aaaabbbb", "long"), ("ccccdddd", "short"), ("eeeefaaa", "mono")):
        pen.upload(name, songs[song])
        pen.run("lib-add", name)
        time.sleep(1.05)
    first, second, third = [t["id"] for t in pen.run("lib-list", "1")["tracks"]]
    pen.run("lib-play", first)
    before = pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] > 5)
    answer = pen.run("lib-seek", "+10")
    # ten seconds is 38.28 frames a second at 44.1 kHz: the place it started from plus that
    assert answer["pos"] - before["pos"] == pytest.approx(383, abs=30), (answer, before)
    pen.wait_state(lambda s: s["phase"] == "playing" and s["pos"] >= answer["pos"])
    answer = pen.run("lib-seek", "-10")
    assert 0 <= answer["pos"] <= 40, answer  # back to near where the first seek started
    pen.run("lib-mode", "list")
    assert pen.run("lib-step", "+1")["id"] == second
    pen.wait_state(lambda s: s["phase"] in ("playing", "idle") and s["id"] == second)
    assert pen.run("lib-seek", "ten") == {"ok": False, "error": "bad_seek"}
    assert pen.run("lib-step", "+2") == {"ok": False, "error": "bad_step"}
    pen.run("lib-mode", "shuffle")
    picks = {pen.run("lib-step", "+1")["id"] for _ in range(12)}
    assert first in picks and second in picks and third in picks, picks
    last = pen.run("lib-state")["id"]
    pen.run("lib-stop")
    assert pen.run("lib-seek", "+10") == {"ok": False, "error": "not_playing"}
    # with nothing on, 下一首 goes on in the list from where it stopped: after the last
    pen.run("lib-mode", "list")
    answer = pen.run("lib-step", "+1")
    order = [first, second, third]
    after = order[(order.index(last) + 1) % 3]
    assert answer["ok"] and answer["id"] == after and answer["pos"] == 0, (answer, last)
    pen.wait_state(lambda s: s["phase"] == "playing")
    pen.run("lib-stop")


def test_the_one_that_plays_is_not_deleted_and_the_others_go(pen: Pen, songs: dict[str, bytes]):
    for name, song in (("aaaabbbb", "long"), ("ccccdddd", "short")):
        pen.upload(name, songs[song])
        pen.run("lib-add", name)
        time.sleep(1.05)
    first, second = [t["id"] for t in pen.run("lib-list", "1")["tracks"]]
    pen.run("lib-play", first)
    pen.wait_state(lambda s: s["phase"] == "playing")
    assert pen.run("lib-delete", first) == {"ok": False, "error": "playing", "id": first}
    assert pen.run("lib-delete", second)["ok"] is True
    assert not (pen.lib / f"{second}.mp3").exists()
    assert [t[0] for t in pen.table()] == [first]
    assert pen.run("lib-list", "1")["count"] == 1
    pen.run("lib-stop")
    assert pen.run("lib-delete", second) == {"ok": False, "error": "no_such_track"}
    assert pen.run("lib-delete", "../x") == {"ok": False, "error": "bad_id"}


def test_the_modes_are_kept_and_a_wrong_one_is_refused(pen: Pen):
    assert pen.run("lib-mode", "shuffle") == {"ok": True, "mode": "shuffle"}
    assert pen.run("lib-list", "1")["mode"] == "shuffle"
    assert pen.run("lib-mode", "wrong") == {"ok": False, "error": "bad_mode"}
    assert pen.run("lib-list", "1")["mode"] == "shuffle"


def test_a_whole_part_left_in_incoming_is_adopted_and_a_part_is_not_touched(
    pen: Pen, songs: dict[str, bytes]
):
    """The hook was down when a part arrived: the next lib-list files it. A
    .part (api/upload's name for a body still coming) is not a track and is
    left alone, as is anything not named the way a part or a track is."""
    pen.upload("aaaabbbb", songs["short"])
    listed = pen.run("lib-list", "1")
    assert listed["count"] == 1 and listed["tracks"][0]["title"] == "Song One"
    assert not (pen.lib / "incoming" / "aaaabbbb.mp3").exists()
    (pen.lib / "incoming" / "bbbbaaaa.part").write_bytes(songs["long"][:5000])
    (pen.lib / "incoming" / "my song.mp3").write_bytes(songs["long"])
    (pen.lib / "incoming" / "nopeabcd.mp3").write_bytes(b"this is not an mp3")
    pen.run("lib-list", "1")
    assert pen.run("lib-list", "1")["count"] == 1
    assert (pen.lib / "incoming" / "bbbbaaaa.part").exists()
    assert (pen.lib / "incoming" / "my song.mp3").exists(), "not ours to judge: left alone"
    assert not (pen.lib / "incoming" / "nopeabcd.mp3").exists(), "not an MP3: gone"


def test_the_hook_file_carries_the_body(pen: Pen, songs: dict[str, bytes]):
    pen.upload("aaaabbbb", songs["short"])
    track = pen.post("lib-add", "aaaabbbb")["id"]
    assert pen.post("lib-play", track)["ok"] is True
    pen.wait_state(lambda s: s["phase"] == "playing")
    pen.post("lib-stop")
    assert pen.run("lib-state")["phase"] == "idle"


def test_nothing_is_left_running_after_each_test(pen: Pen):
    assert pen.count("mpg123") == 0 and pen.count("bin/aplay") == 0


# ---- the pages ----
PAGES = ["LibraryPage.qml", "TrackListPage.qml"]
# The same expression as tests/test_radio.py: anything newer than JavaScript 5.
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")
GLYPHS = r"[\u2300-\u23ff\u25a0-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]"
SKELETON = [
    "import QtQuick 2.9",
    'import "qrc:/sogou/qmls/AppUI"',
    'import "qrc:/sogou/qmls/settings"',
    'import "PenKit.js" as Kit',
    "width: AppTheme.currentTheme.var_screen_width",
    "height: AppTheme.currentTheme.var_screen_height",
    "property bool hideStockStatusBar: true",
    "PenSettings.pageStack.pop()",
]
# The hit boxes of docs/research/music.md section 7 on the player page, as the
# page names them (x, y, width, height); every one is 44 high.
PLAYER_BOXES = {
    "back": (0, 0, 56, 44),
    "before": (0, 24, 44, 44),
    "after": (276, 24, 44, 44),
    "play": (28, 68, 64, 44),
    "stop": (108, 68, 44, 44),
    "back10": (172, 68, 44, 44),
    "on10": (248, 68, 44, 44),
}
WORDS = [("歌单", 8), ("顺序", 69), ("单曲", 130), ("随机", 191), ("传歌", 252)]


def read_page(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", PAGES)
def test_the_pages_are_javascript_5_and_pages_of_the_stock_stack(name):
    page = read_page(name)
    assert not ES6.search(page), name
    assert (UNIFIED / name).stat().st_size < USB_LIMIT, name
    for skeleton in SKELETON:
        assert skeleton in page, (name, skeleton)
    assert "http://" not in page and "ttsManager" not in page, name
    # The pen's font is not known to have the player's glyphs: the marks are drawn.
    assert not re.search(GLYPHS, page), name


def test_the_pages_talk_to_the_pen_through_the_library_verbs_the_dispatcher_knows():
    known = set(re.findall(r"\n    (lib-[a-z]+)\)", read_page("lib_once.sh"))) | {
        "lib-share-on",
        "lib-share-off",
        "lib-remember",
    }
    assert "lib-play" in known and "lib-list" in known
    for name in PAGES:
        called = set(re.findall(r'Kit\.post\("([a-z0-9-]+)"', read_page(name)))
        assert called, name
        assert called <= known, (name, called - known)
        reads = set(re.findall(r'Kit\.readState\("([a-z0-9-]+)"', read_page(name)))
        assert reads <= {"player-state"}, (name, reads)
    player = read_page("LibraryPage.qml")
    for verb in (
        "lib-play",
        "lib-pause",
        "lib-resume",
        "lib-stop",
        "lib-seek",
        "lib-step",
        "lib-mode",
    ):
        assert verb in player, verb
    assert "lib-delete" in read_page("TrackListPage.qml")


def test_the_player_page_leaves_the_music_on_when_it_is_left():
    """The song goes on under the home and every other page (the design, section
    4): only the stop key stops it, by the child's hand. A page that stopped the
    music on its way out would cut every song at the first 返回."""
    for name in PAGES:
        page = read_page(name)
        assert "onDestruction" not in page, name
        assert "Component.onDestruction" not in page, name
    player = read_page("LibraryPage.qml")
    # the only lib-stop is the stop key's branch
    stops = [m.start() for m in re.finditer(r'"lib-stop"', player)]
    assert len(stops) == 1, stops
    assert (
        "else if (kind === 3)" in player
        and "lib-stop" in player[player.index("else if (kind === 3)") :][:120]
    )


def test_the_player_page_reads_the_state_once_a_second_and_only_while_it_shows():
    page = read_page("LibraryPage.qml")
    polls = 0
    for timer in re.findall(r"Timer\s*\{(.*?)\n    \}", page, re.S):
        if "page.refresh()" in timer:
            assert "running: page.visible" in timer, timer
            polls += 1000 // int(re.search(r"interval:\s*(\d+)", timer)[1])
    assert polls == 1, polls


def _boxes_of(page: str) -> dict:
    """The hit boxes as the page declares them: the two tables and the back key."""
    out = {}
    controls = re.search(r"readonly property var controls: \[(.*?)\n    \]", page, re.S)[1]
    rows = re.findall(r'\["([^"]*)",\s+(\d+),\s+(\d+),\s+(\d+)\]', controls)
    assert len(rows) == 6, rows
    kinds = {int(k): (int(x), 0, int(w)) for _, x, w, k in rows}
    out["before"], out["after"] = (0, *kinds[0][::2]), (0, *kinds[1][::2])
    out["before"] = (kinds[0][0], 24, kinds[0][2], 44)
    out["after"] = (kinds[1][0], 24, kinds[1][2], 44)
    out["play"] = (kinds[2][0], 68, kinds[2][2], 44)
    out["stop"] = (kinds[3][0], 68, kinds[3][2], 44)
    out["back10"] = (kinds[4][0], 68, kinds[4][2], 44)
    out["on10"] = (kinds[5][0], 68, kinds[5][2], 44)
    # the two rows' y, as the page places them
    assert "y: 24" in page and "y: 68" in page
    back = re.search(r"id: backArea\s+ x: (\d+)\s+ y: (\d+)\s+ width: (\d+)\s+ height: (\d+)", page)
    assert back, "the back key's target"
    out["back"] = tuple(int(v) for v in back.groups())
    return out


def test_the_player_page_hit_boxes_are_the_design_s():
    """The rule of the product (AGENTS.md): everything a child taps is 44 high or
    more, and the boxes are stated in a test. docs/research/music.md section 7."""
    page = read_page("LibraryPage.qml")
    boxes = _boxes_of(page)
    assert boxes == PLAYER_BOXES, boxes
    words = re.search(r"readonly property var words: \[(.*?)\n    \]", page, re.S)[1]
    got = [(w, int(x)) for w, x in re.findall(r'\["([^"]+)",\s+(\d+),', words)]
    assert got == WORDS, got
    # every word is a strip 58 wide and 44 high at y 126, and the five fill the row 8..310
    assert "y: 126" in page and "width: 58" in page and "height: 44" in page
    xs = [x for _, x in WORDS]
    assert all(b - a == 61 for a, b in zip(xs, xs[1:], strict=False)) and xs[-1] + 58 == 310
    for x, y, w, h in boxes.values():
        assert h >= 44 and w >= 44 and 0 <= x and x + w <= 320 and 0 <= y and y + h <= 170, (
            x,
            y,
            w,
            h,
        )
    # nothing a child taps is under 14; the 12s are the artist, the time and the state
    sizes = sorted(set(int(s) for s in re.findall(r"font\.pixelSize: (\d+)", page)))
    assert min(sizes) >= 12, sizes


def test_the_player_page_shows_what_the_design_shows():
    page = read_page("LibraryPage.qml")
    for shown in ["我的音乐", "返回", "还没有歌", "停了", "歌单", "顺序", "单曲", "随机", "传歌"]:
        assert shown in page, shown
    # the big key is gold when it starts something and dark when it pauses
    assert 'page.phase !== "playing"' in page
    # the QR panel the recorder uses, for 传歌
    assert "ShareQrPanel {" in page and "lib-share-on" in page and "lib-share-off" in page
    # a song silenced before its end is told from one that ended
    assert 'page.phase === "stopped"' in page


def test_the_list_page_shows_one_track_a_row_44_high_and_opens_from_the_player():
    page = read_page("TrackListPage.qml")
    for shown in ["歌单", "返回", "正在读歌单", "笔里还没有歌", "删掉这首歌吗", "删掉", "不删"]:
        assert shown in page, shown
    assert "height: 44" in page and "font.pixelSize: 14" in page
    assert "TrackListPage.qml" in read_page("LibraryPage.qml"), "歌单 opens the list"
    assert "LibraryPage.qml" in read_page("CastleHome.qml"), "the home opens the player"
    assert "Push" not in page and "onPressAndHold" in page, "a long press asks; a tap plays"


def test_the_art_of_the_library_card_is_what_the_pipeline_draws():
    art = (ROOT / "scripts" / "build_home_art.py").read_text(encoding="utf-8")
    assert '@sigil("library")' in art and '"library": "我的音乐"' in art
    assert (
        '"library" in WIDE' in art
        or '"library",' in art[art.index("WIDE = (") : art.index("NAMES = {")]
    )
    for picture in ("sig-library.png", "glow-library.png", "label-library.png"):
        assert (ROOT / "pen-ui" / "assets" / "home" / picture).is_file(), picture


def test_the_share_verbs_reach_the_recorder_as_its_own(pen: Pen, tmp_path: Path):
    """lib-share-on is the recorder's rec-share-on with the library's folder given
    to the server. On 2026-12-18 the owner tapped 传歌 and nothing happened: the
    helper passed `share-on` (the prefix only taken off) and the recorder answered
    unknown_verb. The recorder is stood in for by a script that writes the verb
    it was given, so the name is what is checked."""
    seen = tmp_path / "seen"
    stub = tmp_path / "recorder_once.sh"
    stub.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$1" >"{seen}"\n'
        'printf \'%s\\n\' \'{"ok":true,"share":{"on":true,"url":"http://192.168.50.2/12345678/"}}\'\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    pen.env["RECORDER"] = str(stub)
    assert pen.run("lib-share-on") == {
        "ok": True,
        "share": {"on": True, "url": "http://192.168.50.2/12345678/"},
    }
    assert seen.read_text().splitlines() == ["rec-share-on"], "the recorder hears its own verb"
    assert pen.run("lib-share-off")["ok"] is True
    assert seen.read_text().splitlines() == ["rec-share-off"]


def test_a_song_with_no_tag_is_named_after_its_file_on_the_phone(pen: Pen, songs: dict[str, bytes]):
    """The owner uploaded a song on 2026-12-18 and its name came out as cb0ym81i:
    the file had no TIT2 (only TSSE), the helper fell back to "the file's name",
    and the name it was given was the part's, made up by the server. The page
    now sends the file's name along, the server hands it to lib-add after a
    tab, and that is the fallback (the owner's pick: the name on the phone)."""
    pen.upload("aaaabbbb", songs["bare"])
    # the body as the server sends it since 2026-12-18: the part, a tab, the file's name
    answer = pen.post("lib-add", "aaaabbbb\t小星星.mp3")
    assert answer["ok"] and answer["title"] == "小星星", answer
    assert answer["artist"] == "", "no artist in the file, none invented"
    time.sleep(1.1)
    # a name with the marks a line cannot hold, and spaces to spare
    pen.upload("ccccdddd", songs["bare"])
    answer = pen.post("lib-add", "ccccdddd\t  我的 歌\t名.mp3 \n")
    assert answer["ok"] and answer["title"] == "我的 歌 名", answer
    time.sleep(1.1)
    # the body without the name, as an older server sends it: the part's name, as before
    pen.upload("eeeeffff", songs["bare"])
    answer = pen.post("lib-add", "eeeeffff")
    assert answer["ok"] and answer["title"] == "eeeeffff", answer
    time.sleep(1.1)
    # a tag in the file wins over the file's name
    pen.upload("gggghhhh", songs["long"])
    answer = pen.post("lib-add", "gggghhhh\tsome other name.mp3")
    assert answer["ok"] and answer["title"] == "小星星", answer


def test_the_list_s_free_is_in_bytes_as_the_design_and_the_page_say(pen: Pen, tools: Path):
    """`free` in lib-list is BYTES (docs/research/music.md: `"free":bytes`): the
    page's one `size()` divides by 1,048,576 and the recorder's list gives
    bytes from the server. The helper's `df -k` gives kilobytes, and that is
    what it sent: on 2026-12-18 the owner read “剩余 2.9 MB” on a pen with
    2.86 GB free (2,998,105 taken as bytes). The room check against FREE_MIN
    stays in kilobytes: it is the helper's own comparison."""
    df = tools / "df"
    df.write_text(
        f"#!{sys.executable}\nprint('Filesystem 1K-blocks Used Available Use% Mounted on')\n"
        "print('/dev/mmcblk1p12 3010902 10902 2000000 1% /mnt/sdcard')\n",
        encoding="utf-8",
    )
    df.chmod(0o755)
    pen.env["DF"] = str(df)
    listed = pen.run("lib-list")
    assert listed["free"] == 2_000_000 * 1024, listed["free"]
    # and the room a song needs is still judged in kilobytes: 20 MB must stay
    df.write_text(
        f"#!{sys.executable}\nprint('Filesystem 1K-blocks Used Available Use% Mounted on')\n"
        "print('/dev/mmcblk1p12 3010902 2990902 10000 99% /mnt/sdcard')\n",
        encoding="utf-8",
    )
    listed = pen.run("lib-list")
    assert listed["free"] == 10_000 * 1024, listed["free"]
    pen.env.pop("DF")
