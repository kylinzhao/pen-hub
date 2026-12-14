"""百变声灵, the voice changer of the music room (docs/research/plays/voicefx.md).

Nothing of it can run on the pen from here. The page is held to what holds on
paper: JavaScript 5, the skeleton of a page, the verbs it sends, the sprites of
the design. The helper is driven on this Mac inside a pen of stand-ins: an
arecord that writes a WAV at the speed of sound, an aplay that reads one at the
speed of sound and keeps what it read, a killall that knows only this test's
processes, and a pentools that answers as contract.md section 5 promises. The
engine of this tree is held to that same contract at the end of the file, once
it is the engine that contract was written for.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time
from collections import namedtuple
from pathlib import Path

import numpy as np
import pytest

from tests.test_unified import ES6

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
PAGE = UNIFIED / "VoiceFxPage.qml"
HELPER = UNIFIED / "voicefx_once.sh"
DESIGN = ROOT / "docs" / "research" / "plays" / "voicefx.md"
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES
RATE = 16000
# contract.md section 5, in the order of the ids: what the page's thirteen cells are.
VOICES = [
    "original",
    "squeak",
    "duck",
    "alien",
    "robot",
    "choir",
    "echo",
    "ghost",
    "water",
    "drunk",
    "phone",
    "reverse",
    "deep",
]
# The shell closest to the pen's busybox ash that this Mac has.
SHELL = shutil.which("dash") or "/bin/sh"
# A recorder or a player that goes at once: a device that would not open.
REFUSES = shutil.which("false")

STUB_ARECORD = '''\
#!{python}
"""arecord for the tests. The WAV in VFX_TAKE goes into the file named last on
the command line, at the speed of sound, the way alsa's arecord writes one: a
header carrying the size the whole take will have, patched with the true size
only when the recording ends by itself. Told to end, it leaves the header as
it is, which is also what an arecord that was killed leaves behind. It stops
when its source is used up, sooner than the cap. VFX_RECORD_LATE is how many
seconds it waits before it writes anything at all."""
import os
import struct
import sys
import time

args = sys.argv[1:]
rate = int(args[args.index("-r") + 1])
cap = float(args[args.index("-d") + 1])
src = open(os.environ["VFX_TAKE"], "rb").read()
head, body = src[:44], src[44:]
plan = body[: int(cap * rate * 2)]
step = rate * 2 // 10


def header(size):
    return head[:4] + struct.pack("<I", 36 + size) + head[8:40] + struct.pack("<I", size)


time.sleep(float(os.environ.get("VFX_RECORD_LATE", "0")))
with open(args[-1], "wb", buffering=0) as out:
    out.write(header(len(plan)))
    t0 = time.monotonic()
    for at in range(0, len(plan), step):
        out.write(plan[at : at + step])
        time.sleep(max(0.0, t0 + (at + step) / (rate * 2) - time.monotonic()))
    out.seek(0)
    out.write(header(len(plan)))
'''

STUB_APLAY = '''\
#!{python}
"""aplay for the tests. It reads its stdin at the speed of the sound, keeps
what it read in VFX_HEARD.<its pid>, and leaves its pid in VFX_APLAY_PID.
Held with SIGSTOP it reads nothing; let run again it goes on from where it
was, without running to catch up."""
import os
import signal
import struct
import sys
import time

pid = os.getpid()
with open(os.environ["VFX_APLAY_PID"], "w") as note:
    note.write(f"{pid}\\n")
out = open(os.environ["VFX_HEARD"] + f".{pid}", "wb", buffering=0)
data = sys.stdin.buffer
head = data.read(44)
out.write(head)
rate = 16000
if len(head) == 44 and head[:4] == b"RIFF":
    rate = struct.unpack("<I", head[24:28])[0]
per_s = rate * 2
heard = 0
clock = [time.monotonic()]


def let_go(signum, frame):
    clock[0] = time.monotonic() - heard / per_s


signal.signal(signal.SIGCONT, let_go)
while True:
    chunk = data.read(per_s // 10)
    if not chunk:
        break
    out.write(chunk)
    heard += len(chunk)
    time.sleep(max(0.0, clock[0] + heard / per_s - time.monotonic()))
'''

STUB_KILLALL = """\
#!/bin/sh
# killall for the tests: busybox's, narrowed to the programs started from
# VFX_TEST_BIN, so that nothing else on this Mac is ever signalled. It ends
# with 1 when nothing matched, as busybox's does.
vfx_hit=0
for vfx_name in "$@"; do
    case "$vfx_name" in -*) continue ;; esac
    for vfx_pid in $(ps -axww -o pid=,args= \\
        | awk -v p="$VFX_TEST_BIN/$vfx_name" 'index($0, p) {print $1}'); do
        kill "$vfx_pid" 2>/dev/null && vfx_hit=1
    done
done
[ "$vfx_hit" = 1 ]
"""

STUB_ENGINE = '''\
#!{python}
"""pentools as contract.md section 5 promises it, for as long as the engine of
this tree does not. A voice is the take with its samples scaled by 1 - id/40:
every voice a different file, all of one length. The data of a WAV runs to the
end of the file: the sizes in its header are not trusted."""
import struct
import sys
from array import array

args = sys.argv[1:]
raw = sys.stdin.buffer.read()


def say(line, code=0):
    print(line)
    sys.exit(code)


if args[0] == "health":
    say('{"ok":true,"pentools":"0.2-stand-in"}')

if raw[:4] == b"RIFF":
    rate, pcm = struct.unpack_from("<I", raw, 24)[0], raw[44:]
else:
    rate, pcm = 16000, raw
count = len(pcm) // 2
if args[0] == "fx":
    if not args[1].isdigit() or not 1 <= int(args[1]) <= 13:
        sys.exit(2)
    voice = array("h")
    voice.frombytes(pcm[: count * 2])
    gain = 1 - int(args[1]) / 40
    for k in range(count):
        voice[k] = int(voice[k] * gain)
    head = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
    head += struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    sys.stdout.buffer.write(head + b"data" + struct.pack("<I", len(pcm)) + voice.tobytes())
elif not count:
    say('{"ok":false,"error":"too_short"}', 3)
elif args[0] == "level":
    tail = array("h")
    tail.frombytes(pcm[-2 * min(count, rate * 200 // 1000) :])
    say('{"ok":true,"level":%.2f}' % (max(max(tail), -min(tail)) / 32767))
elif args[0] == "info":
    say('{"ok":true,"dur":%.2f,"rate":%d}' % (count / rate, rate))
else:
    say('{"ok":false,"error":"unknown_command"}', 2)
'''

Reply = namedtuple("Reply", "data out err secs")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def wav(samples, rate: int = RATE) -> bytes:
    frames = (np.clip(np.asarray(samples), -1, 1) * 32767).astype("<i2")
    head = b"RIFF" + struct.pack("<I", 36 + frames.nbytes) + b"WAVEfmt "
    head += struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    return head + b"data" + struct.pack("<I", frames.nbytes) + frames.tobytes()


def pcm(raw: bytes):
    """(rate, samples as they are stored) of a WAV."""
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE" and raw[36:40] == b"data", raw[:44]
    return struct.unpack_from("<I", raw, 24)[0], np.frombuffer(raw[44:], dtype="<i2").astype(float)


def speech(seconds: float = 2.5, rate: int = RATE):
    """A take to record: quiet, one loud second in the middle, quiet again."""
    t = np.arange(int(rate * seconds)) / rate
    return np.where((t >= 0.5) & (t < 1.5), 0.8, 0.05) * np.sin(2 * np.pi * 220 * t)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def held(pid: int) -> bool:
    """What ps says of a process: stopped (T) or not."""
    state = subprocess.run(["ps", "-o", "state=", "-p", str(pid)], capture_output=True, text=True)
    return state.stdout.strip().startswith("T")


def until(what, seconds: float = 5.0):
    """Wait for something the pen does on its own, looking fifty times a second."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if what():
            return
        time.sleep(0.02)
    assert what(), f"not within {seconds} s"


STUBS = {
    "arecord": STUB_ARECORD,
    "aplay": STUB_APLAY,
    "killall": STUB_KILLALL,
    "pentools": STUB_ENGINE,
}


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    """The stand-ins, written once a session and launched once there. The first
    launch of a program just written on this Mac took 0.14 s to 3.4 s in trials
    where its second took 0.02 s: too long to sit inside the moment a verb waits.
    A test takes them under names of its own, as links to these."""
    bin = tmp_path_factory.mktemp("vfx-stubs")
    for name, text in STUBS.items():
        (bin / name).write_text(text.replace("{python}", sys.executable), encoding="utf-8")
        (bin / name).chmod(0o755)
    first = [
        subprocess.Popen(
            [str(bin / name)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={"PATH": "/usr/bin:/bin"},
        )
        for name in STUBS
    ]
    for launched in first:
        launched.communicate(input=b"")
    return bin


class Pen:
    """The helper as the hook runs it, on a pen of stand-ins in one directory."""

    def __init__(
        self,
        root: Path,
        stubs: Path,
        engine: Path | None,
        take: bytes,
        record_late: float = 0,
        recorder: Path | None = None,
        player: Path | None = None,
    ):
        self.root = root
        self.bin = root / "bin"
        self.work = root / "work"
        self.helper = root / "unified" / "voicefx_once.sh"
        self.heard = root / "heard"
        self.player_note = root / "aplay.pid"
        self.groups: list[int] = []  # a process group a verb ran in: swept at the end
        for name in ("bin", "work", "unified"):
            (root / name).mkdir()
        for name in STUBS:
            target = engine if name == "pentools" and engine else stubs / name
            os.symlink(target, self.bin / name)
        shutil.copy(HELPER, self.helper)
        shutil.copy(UNIFIED / "audio.cfg", self.helper.parent / "audio.cfg")
        (root / "take.wav").write_bytes(take)
        self.env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "WORK": str(self.work),
            "PENT": str(self.bin / "pentools"),
            "ARECORD": str(self.bin / "arecord"),
            "APLAY": str(self.bin / "aplay"),
            "VFX_TAKE": str(root / "take.wav"),
            "VFX_HEARD": str(self.heard),
            "VFX_APLAY_PID": str(self.player_note),
            "VFX_TEST_BIN": str(self.bin),
        }
        if record_late:
            self.env["VFX_RECORD_LATE"] = str(record_late)
        if recorder:
            self.env["ARECORD"] = str(recorder)
        if player:
            self.env["APLAY"] = str(player)

    def call(self, verb: str, body: str = "") -> Reply:
        """One request as the hook makes it: the body in <verb>.in, and the
        helper's stdout, whole, the answer. What the helper starts detached
        must not hold that stdout open, or the hook would wait for it."""
        (self.work / f"{verb}.in").write_text(body)
        verb_run = subprocess.Popen(
            [SHELL, str(self.helper), verb],
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        self.groups.append(verb_run.pid)
        started = time.monotonic()
        try:
            out, err = verb_run.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            verb_run.kill()
            verb_run.wait()
            raise AssertionError(f"{verb} did not answer in 20 s") from None
        try:
            data = json.loads(out)
        except ValueError:
            raise AssertionError(f"{verb} answered {out!r}; stderr: {err!r}") from None
        return Reply(data, out, err, time.monotonic() - started)

    def state(self) -> dict | None:
        """vfx.json as the page reads it through GET /state/vfx."""
        path = self.work / "vfx.json"
        return json.loads(path.read_text()) if path.is_file() else None

    def voice(self, who: int) -> Path:
        return self.work / "vfx" / f"v{who}.wav"

    def recorder(self) -> int:
        return int((self.work / "vfx" / "rec.pid").read_text())

    def recorder_alive(self) -> bool:
        try:
            return alive(int((self.work / "vfx" / "rec.pid").read_text()))
        except (FileNotFoundError, ValueError):
            return False

    def player(self) -> int:
        """The player the pen started, as the player itself reports it."""
        return int(self.player_note.read_text())

    def played(self, pid: int) -> bytes:
        return Path(f"{self.heard}.{pid}").read_bytes()

    def played_bytes(self, pid: int) -> int:
        return Path(f"{self.heard}.{pid}").stat().st_size

    def running(self, name: str = "") -> list[str]:
        """The stand-ins and the helper's own loops of this pen that ps still shows."""
        listing = subprocess.run(
            ["ps", "-axww", "-o", "pid=,args="], capture_output=True, text=True, check=True
        ).stdout
        marks = (f"{self.bin}/{name}",) if name else (f"{self.bin}/", str(self.helper))
        return [line.strip() for line in listing.splitlines() if any(m in line for m in marks)]

    def silence(self):
        """Whatever a test left, it leaves with the test."""
        for group in self.groups:
            try:
                os.killpg(group, signal.SIGKILL)
            except ProcessLookupError:
                pass


@pytest.fixture
def pen(tmp_path, stubs):
    a_pen = Pen(tmp_path, stubs, None, wav(speech()))
    yield a_pen
    a_pen.silence()


@pytest.fixture
def engine_pen(tmp_path, stubs, pentools_host):
    """The same pen, with the engine of this tree where the stand-in was."""
    skip_before_the_engine(pentools_host)
    a_pen = Pen(tmp_path, stubs, Path(pentools_host), wav(speech()))
    yield a_pen
    a_pen.silence()


def skip_before_the_engine(engine: str):
    """contract.md section 5 is written for pentools 0.2."""
    health = subprocess.run([engine, "health"], capture_output=True, text=True, check=True)
    version = json.loads(health.stdout)["pentools"]
    if version != "0.2":
        pytest.skip(f"pentools in this tree is {version}: voice ids, level and info are not in it")


def record(a_pen: Pen, who: int = 2, seconds: float = 0.6) -> Reply:
    a_pen.call("vfx-start", str(who))
    time.sleep(seconds)
    return a_pen.call("vfx-stop")


# The page and the helper on paper.


def test_the_page_is_javascript_5_for_the_pens_qt_5_9():
    assert not ES6.search(read(PAGE))


def test_the_dispatcher_routes_the_play_to_its_helper():
    lines = read(UNIFIED / "pen_cmd.sh").splitlines()
    line = '    vfx-*) exec "$UNIFIED/voicefx_once.sh" "$verb" ;;'
    assert lines.count(line) == 1
    assert lines.index(line) < lines.index("    *)"), (
        "after the catch-all, no vfx verb would arrive"
    )
    subprocess.run(["sh", "-n", str(UNIFIED / "pen_cmd.sh")], check=True)


def test_the_page_sends_the_seven_verbs_the_helper_answers_and_never_the_fallback():
    page, helper = read(PAGE), read(HELPER)
    sent = set(re.findall(r'(?:Kit\.post|send)\("([a-z-]+)"', page))
    answered = set()
    for label in re.findall(r"^[ \t]+(vfx-[^)\s]+)\)", helper, re.M):
        answered.update(label.split("|"))
    # vfx-state is for a hook without GET /state/<name>: this page reads the state there.
    assert (
        sent
        == answered - {"vfx-state"}
        == {
            "vfx-start",
            "vfx-stop",
            "vfx-play",
            "vfx-pause",
            "vfx-resume",
            "vfx-discard",
            "vfx-cleanup",
        }
    )


def test_the_helper_is_posix_shell_for_the_pens_busybox_ash():
    for shell in {"/bin/sh", SHELL}:
        subprocess.run([shell, "-n", str(HELPER)], check=True)
    assert not re.search(r"\blocal\b|\bdeclare\b|\[\[|\$'", read(HELPER))


def test_the_page_is_a_page_of_the_pen_that_returns_to_the_room():
    page = read(PAGE)
    for kept in [
        "import QtQuick 2.9",
        'import "qrc:/sogou/qmls/AppUI"',
        'import "qrc:/sogou/qmls/settings"',
        'import "PenKit.js" as Kit',
        "width: AppTheme.currentTheme.var_screen_width",
        "height: AppTheme.currentTheme.var_screen_height",
        "property bool slidePopEnabled: true",
        "property bool hideStockStatusBar: true",
        "property string startMode",
        "PenSettings.pageStack.pop()",
        'Kit.readState("vfx"',
    ]:
        assert kept in page, kept
    assert "ttsManager.play(" not in page
    assert page.count('Kit.post("vfx-cleanup"') == 2, (
        "the back pill and the destruction both tidy up"
    )
    assert "Component.onDestruction" in page


def test_the_hold_is_a_timer_of_600_ms_and_a_press_can_be_canceled():
    page = read(PAGE)
    assert ("hold", "600") in re.findall(r"Timer \{\s*id: (\w+)\s*interval: (\d+)", page)
    assert "onCanceled" in page
    assert "onPressed" in page and "onReleased" in page


def test_the_page_shows_what_the_design_shows_in_words():
    page = read(PAGE)
    for shown in [
        "声音魔法屋",
        "按下变声",
        "停下（还剩 ",
        "魔法中",
        "暂停",
        "继续",
        "再放一遍",
        "丢弃",
        "长按丢弃",
        "自己",
        "返回",
    ]:
        assert shown in page, shown
    # The pen's font is not known to have these: the page writes words instead.
    assert not re.search("[\U0001f000-\U0001faff♪♫♯♭●]", page)


def test_the_sprites_are_the_designs_row_by_row_and_letter_by_letter():
    design = read(DESIGN)
    section = design[design.index("### 4.1 Sprites") : design.index("### 4.2 DSP chains")]
    drawn = {}
    for name, who, accent, tail, grid in re.findall(
        r"^(\S+) \((\d+), accent `?(#[0-9a-f]{6})`?\) — ([^:\n]+):\n```\n((?:[.a-e]{16}\n){16})```",
        section,
        re.M,
    ):
        drawn[int(who)] = (
            name,
            accent,
            dict(re.findall(r"([a-e]) (#[0-9a-f]{6})", tail)),
            grid.splitlines(),
        )
    assert sorted(drawn) == list(range(2, 14))
    assert re.search(r"原声 \(1, accent\s+`#8b94c8`\) has no sprite", design)

    on_page = {}
    for who, name, accent, palette, rows, _ in re.findall(
        r'\{ "id": (\d+), "name": "([^"]+)", "accent": "(#[0-9a-f]{6})",\s*'
        r'"pal": \{\s*([^{}]*)\s*\},\s*"rows": \[([^]]*)\],\s*"line": "([^"]*)" \}',
        read(PAGE),
    ):
        on_page[int(who)] = (
            name,
            accent,
            dict(re.findall(r'"([a-e])": "(#[0-9a-f]{6})"', palette)),
            re.findall(r'"([.a-e]{16})"', rows),
        )
    assert sorted(on_page) == list(range(1, 14))
    assert on_page[1] == ("原声", "#8b94c8", {}, [])
    for who in range(2, 14):
        name, accent, palette, rows = on_page[who]
        design_name, design_accent, design_palette, design_rows = drawn[who]
        assert (name, accent, rows) == (design_name, design_accent, design_rows), who
        used = set("".join(rows)) - {"."}
        # The design draws the alien's mouth with a c it gives no colour. The page
        # colours that one letter itself, and nothing else beyond the design.
        uncoloured = used - set(design_palette)
        assert uncoloured == ({"c"} if who == 4 else set()), (who, uncoloured)
        assert set(palette) == set(design_palette) | used, "every colour asked for, and no other"
        assert all(palette[letter] == colour for letter, colour in design_palette.items()), who
        assert len(rows) == 16 and {len(row) for row in rows} == {16}


@pytest.mark.parametrize("added", [PAGE, HELPER, Path(__file__).resolve()])
def test_each_file_added_fits_what_the_cable_carries(added):
    assert added.stat().st_size < USB_LIMIT, added


# The helper on the Mac.


def test_every_verb_answers_what_the_design_says_and_returns_before_the_sound_is_over(pen):
    assert pen.call("vfx-state").data == {"ok": False, "state": "idle"}

    started = pen.call("vfx-start", "2")
    assert started.data == {"ok": True, "state": "recording", "char": 2}
    assert alive(pen.recorder()), "the recorder was still going when the answer came"
    time.sleep(0.6)

    playing = pen.call("vfx-stop")
    assert playing.data == {
        "ok": True,
        "state": "playing",
        "char": 2,
        "dur": pytest.approx(0.78, abs=0.12),
        "ready": 1,
    }
    assert alive(pen.player()), "the player was still going when the answer came"
    assert pen.call("vfx-pause").data == {"ok": True, "state": "paused"}
    assert pen.call("vfx-resume").data == {"ok": True, "state": "playing"}
    assert pen.call("vfx-play", "5").data == {
        "ok": True,
        "state": "playing",
        "char": 5,
        "dur": pytest.approx(0.78, abs=0.12),
    }
    assert pen.call("vfx-state").data == pen.state()
    assert pen.call("vfx-discard").data == {"ok": True, "state": "idle"}
    assert pen.call("vfx-cleanup").data == {"ok": True, "state": "idle"}
    assert max(started.secs, playing.secs) < 1.5


def test_starting_twice_leaves_one_recorder_and_a_new_take(pen):
    pen.call("vfx-start", "3")
    first = pen.recorder()
    time.sleep(0.5)

    assert pen.call("vfx-start", "3").data == {"ok": True, "state": "recording", "char": 3}
    second = pen.recorder()
    assert second != first and not alive(first)
    assert len(pen.running("arecord")) == 1
    # A take is 32000 bytes a second: this one had begun again a moment before the answer.
    assert (pen.work / "vfx" / "rec.wav").stat().st_size < 0.4 * 32000


def test_stopping_plays_the_selected_voice_and_renders_the_twelve_others(pen):
    reply = record(pen, who=2)
    player = pen.player()

    assert reply.data["char"] == 2 and reply.data["ready"] == 1
    until(lambda: not alive(player))
    assert pen.played(player) == pen.voice(2).read_bytes(), "the player was fed voice 2, whole"
    until(lambda: pen.state()["ready"] == 13)
    voices = [pen.voice(who).read_bytes() for who in range(1, 14)]
    assert len(set(voices)) == 13, "every voice is a file of its own"
    until(lambda: pen.state()["state"] == "ended")
    assert pen.state() == {
        "ok": True,
        "state": "ended",
        "char": 2,
        "level": 0,
        "ready": 13,
        "have": list(range(1, 14)),
        "dur": pytest.approx(0.78, abs=0.12),
    }
    assert pen.running() == []


def test_playing_another_voice_ends_the_one_playing_and_feeds_the_new_file(pen):
    record(pen, who=2, seconds=1.2)
    old = pen.player()

    reply = pen.call("vfx-play", "7")
    assert reply.data == {
        "ok": True,
        "state": "playing",
        "char": 7,
        "dur": pytest.approx(1.38, abs=0.15),
    }
    assert not alive(old)
    new = pen.player()
    assert new != old
    until(lambda: not alive(new))
    assert pen.played(new) == pen.voice(7).read_bytes()
    assert pen.voice(7).read_bytes() != pen.voice(2).read_bytes()


def test_a_held_player_reads_nothing_and_goes_on_from_where_it_was(pen):
    record(pen, who=4, seconds=1.2)
    player = pen.player()

    assert pen.call("vfx-pause").data == {"ok": True, "state": "paused"}
    assert held(player)
    at = pen.played_bytes(player)
    time.sleep(0.5)
    assert pen.played_bytes(player) == at
    assert pen.state()["state"] == "paused"

    assert pen.call("vfx-resume").data == {"ok": True, "state": "playing"}
    assert not held(player)
    until(lambda: pen.played_bytes(player) > at + 3200)
    until(lambda: not alive(player))
    assert pen.played(player) == pen.voice(4).read_bytes(), "to the end, and all of it"


def test_a_take_too_short_to_hold_a_word_is_no_speech(tmp_path, stubs):
    # The recorder has written nothing when the take is ended: a microphone slow to start.
    late = Pen(tmp_path, stubs, None, wav(speech()), record_late=0.5)
    try:
        assert late.call("vfx-start", "2").data["ok"]
        assert late.call("vfx-stop").data == {"ok": False, "error": "no_speech"}
        assert late.state() == {
            "ok": True,
            "state": "idle",
            "char": 2,
            "level": 0,
            "ready": 0,
            "have": [],
            "dur": 0,
        }
        assert not (late.work / "vfx").exists() and late.running() == []
    finally:
        late.silence()


def test_a_recorder_that_ended_by_itself_leaves_a_take_for_the_stop(tmp_path, stubs):
    # The stub's source is 0.6 s and the cap is 7 s: the recorder ended first, as at the cap.
    capped = Pen(tmp_path, stubs, None, wav(speech(0.6)))
    try:
        assert capped.call("vfx-start", "2").data["ok"]
        until(lambda: not capped.recorder_alive())
        assert capped.running("arecord") == [], "nothing of the take runs any more"

        reply = capped.call("vfx-stop")
        assert reply.data == {
            "ok": True,
            "state": "playing",
            "char": 2,
            "dur": pytest.approx(0.6, abs=0.1),
            "ready": 1,
        }
        assert alive(capped.player())
    finally:
        capped.silence()


def test_a_microphone_that_will_not_open_is_said_so_and_nothing_is_left(tmp_path, stubs):
    deaf = Pen(tmp_path, stubs, None, wav(speech()), recorder=REFUSES)
    try:
        assert deaf.call("vfx-start", "2").data == {"ok": False, "error": "no_mic"}
        assert deaf.state()["state"] == "idle"
        assert deaf.running() == [] and not (deaf.work / "vfx").exists()
    finally:
        deaf.silence()


def test_a_speaker_that_will_not_open_keeps_the_take_to_replay(tmp_path, stubs):
    mute = Pen(tmp_path, stubs, None, wav(speech()), player=REFUSES)
    try:
        assert mute.call("vfx-start", "2").data["ok"]
        time.sleep(0.6)
        assert mute.call("vfx-stop").data == {"ok": False, "error": "no_speaker"}
        assert mute.voice(2).is_file() and (mute.work / "vfx" / "rec.wav").is_file()
        assert mute.state()["state"] == "ended"
        assert mute.call("vfx-play", "2").data == {"ok": False, "error": "no_speaker"}
        assert mute.running() == []
    finally:
        mute.silence()


def test_the_state_tells_how_loud_and_how_long_the_take_is_while_it_records(pen):
    assert pen.call("vfx-start", "2").data["ok"]
    seen = []
    deadline = time.monotonic() + 2.2
    while time.monotonic() < deadline:
        frame = pen.state()
        if frame and frame["state"] == "recording":
            seen.append(frame)
        time.sleep(0.03)
    assert pen.call("vfx-cleanup").data["ok"]

    levels = [frame["level"] for frame in seen]
    assert len(seen) > 10 and max(frame["dur"] for frame in seen) > 1.6
    assert max(levels) > 0.5, "the loud second was heard"
    assert min(levels) < 0.15 and levels[-1] < 0.15, "quiet before it and after it"
    assert set(seen[0]) == {"ok", "state", "char", "level", "ready", "have", "dur"}


@pytest.mark.parametrize("moment", ["recording", "playing", "paused"])
def test_leaving_the_page_ends_every_process_of_the_play(pen, moment):
    pen.call("vfx-start", "2")
    time.sleep(0.6)
    if moment != "recording":
        pen.call("vfx-stop")
    if moment == "paused":
        pen.call("vfx-pause")
    assert pen.running(), "something was going"

    assert pen.call("vfx-cleanup").data == {"ok": True, "state": "idle"}
    assert pen.running() == [], pen.running()
    time.sleep(0.3)
    assert pen.running() == []
    assert pen.state() == {
        "ok": True,
        "state": "idle",
        "char": 2,
        "level": 0,
        "ready": 0,
        "have": [],
        "dur": 0,
    }
    assert not (pen.work / "vfx").exists()


def test_lost_pid_files_still_end_in_nothing_running(pen):
    pen.call("vfx-start", "2")
    time.sleep(0.3)
    for pid_file in (pen.work / "vfx").glob("*.pid"):
        pid_file.unlink()

    assert pen.call("vfx-cleanup").data["ok"]
    until(lambda: not pen.running())


@pytest.mark.parametrize("body", ["", "0", "14", "99", "-1", " 2", "2;", "two", "1\n2", "../2"])
def test_an_id_that_is_not_one_of_the_thirteen_starts_nothing(pen, body):
    for verb in ("vfx-start", "vfx-play"):
        assert pen.call(verb, body).data == {"ok": False, "error": "bad_char"}, (verb, body)
    assert not (pen.work / "vfx").exists()
    assert pen.running() == []


def test_with_nothing_to_play_or_to_hold_the_answer_says_so(pen):
    assert pen.call("vfx-play", "3").data == {"ok": False, "error": "not_ready"}
    assert pen.call("vfx-pause").data == {"ok": False, "error": "not_playing"}
    assert pen.call("vfx-resume").data == {"ok": False, "error": "not_playing"}
    assert pen.call("vfx-stop").data == {"ok": False, "error": "no_speech"}
    assert pen.call("nosuch").data == {"ok": False, "error": "unknown_verb"}


def test_a_voice_that_is_not_there_is_not_ready_and_nothing_playing_is_stopped(pen):
    record(pen, who=2)
    until(lambda: pen.state()["ready"] == 13)
    pen.voice(9).unlink()

    before = pen.state()["state"]
    started = time.monotonic()
    assert pen.call("vfx-play", "9").data == {"ok": False, "error": "not_ready"}
    assert time.monotonic() - started < 1, "nothing was rendering: nothing to wait for"
    voices = sorted(int(path.stem[1:]) for path in pen.voice(9).parent.glob("v*.wav"))
    assert voices == [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13]
    assert pen.state()["state"] == before, "what was there before was left alone"
    assert pen.call("vfx-play", "8").data["ok"], "the others are still there"


def test_the_verbs_that_end_something_can_be_sent_twice(pen):
    record(pen, who=2, seconds=1.2)
    for _ in range(2):
        assert pen.call("vfx-pause").data == {"ok": True, "state": "paused"}
    for _ in range(2):
        assert pen.call("vfx-resume").data == {"ok": True, "state": "playing"}
    for _ in range(2):
        assert pen.call("vfx-discard").data == {"ok": True, "state": "idle"}
    assert pen.call("vfx-cleanup").data == {"ok": True, "state": "idle"}
    assert pen.running() == [] and pen.state()["state"] == "idle"


# The engine this helper is built on: contract.md section 5.


def test_the_engine_names_the_thirteen_voices_in_the_order_of_the_page(pentools_host):
    skip_before_the_engine(pentools_host)
    listing = json.loads(
        subprocess.run(
            [pentools_host, "fx-list"], capture_output=True, text=True, check=True
        ).stdout
    )
    assert listing == {"effects": VOICES, "ids": list(range(1, 14))}


def test_the_engine_tells_the_level_and_the_length_of_a_wav_whose_header_lies(pentools_host):
    skip_before_the_engine(pentools_host)
    # What arecord leaves when it is ended: the header still carries the size of the take planned.
    stale = bytearray(wav(speech(1.2)))
    struct.pack_into("<I", stale, 4, 36 + 7 * 32000)
    struct.pack_into("<I", stale, 40, 7 * 32000)

    def asked(*args):
        done = subprocess.run(
            [pentools_host, *args], input=bytes(stale), capture_output=True, check=True
        )
        return json.loads(done.stdout)

    # The take ends in its loud second: the level is the peak of its last 200 ms.
    level, info = asked("level", "tail_ms=200"), asked("info")
    assert level["ok"] is True and level["level"] == pytest.approx(0.8, abs=0.05)
    assert info["ok"] is True and info["dur"] == pytest.approx(1.2, abs=0.05)
    assert info["rate"] == RATE


@pytest.mark.parametrize("voice", range(1, 14))
def test_every_voice_answers_a_wav_as_loud_as_the_next_and_never_clips(pentools_host, voice):
    skip_before_the_engine(pentools_host)
    done = subprocess.run(
        [pentools_host, "fx", str(voice)], input=wav(speech(7.0)), capture_output=True
    )

    assert done.returncode == 0, done.stderr
    rate, x = pcm(done.stdout)
    assert rate == RATE and 0.4 * 7 < len(x) / rate < 2.5 * 7, "a length a toy can play"
    assert 3000 - 300 < np.sqrt((x**2).mean()) <= 3000 + 300, "every voice as loud as the next"
    assert np.abs(x).max() <= 29491 and np.isfinite(x).all()


def test_a_take_goes_through_the_engine_and_comes_back_in_every_voice(engine_pen):
    engine_pen.call("vfx-start", "2")
    time.sleep(0.7)
    reply = engine_pen.call("vfx-stop")

    assert reply.data["ok"] and reply.data["char"] == 2
    player = engine_pen.player()
    until(lambda: not alive(player), 15)
    assert engine_pen.played(player) == engine_pen.voice(2).read_bytes()
    until(lambda: engine_pen.state()["ready"] == 13, 30)
    for who in range(1, 14):
        rate, x = pcm(engine_pen.voice(who).read_bytes())
        assert rate == RATE and 0.2 < len(x) / rate < 3
        assert 3000 - 300 < np.sqrt((x**2).mean()) <= 3000 + 300 and np.abs(x).max() <= 29491
    assert engine_pen.call("vfx-cleanup").data == {"ok": True, "state": "idle"}
    until(lambda: not engine_pen.running())
