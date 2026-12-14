"""吉他调音大师: the tuner of docs/research/plays/tuner.md on the pen.

The pen's microphone, its speaker and its Qt are not here. What can run is the
helper, `pen-unified/tuner_once.sh`, with three programs standing in for the
pen's busybox ones: an `arecord` that feeds the engine a tone a quarter of a
second at a time, an `aplay` that keeps what it reads for as long as it would
sound, and a `killall` that ends programs by name. The helper is pointed at
them through PENT, ARECORD and APLAY (contract 3); they are named tuner-arecord
and so on, so that no other test on a shared machine ends them by accident. The
engine is the real one, built for this Mac (tests/conftest.py). The checks hold:

  the verbs   tuner-start, tuner-stop, tuner-tone and tuner-tone-stop answer at
              once, end what they started, keep the microphone and the speaker
              apart, and refuse a body that is not on the whitelist
  the pages   TunerPage.qml and ChordPage.qml, by what tests/test_unified.py
              holds the other pages to: JavaScript 5 for the pen's Qt 5.9, the
              skeleton of a page, the verbs of pen_cmd.sh, the words of the design
  the chords  data/chords.json: 18 chords for the guitar and for the ukulele,
              every shape sounding the notes of its chord
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from fnmatch import fnmatchcase
from pathlib import Path

import numpy as np
import pytest

from tests.test_pentools import band_power, freq_of, pcm
from tests.test_unified import ES6

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HELPER = UNIFIED / "tuner_once.sh"
STATE = "tuner.json"  # what the page polls: GET /state/tuner
PAGES = ["TunerPage.qml", "ChordPage.qml"]
VERBS = ["tuner-start", "tuner-stop", "tuner-tone", "tuner-tone-stop"]

# The pen's programs as the stubs stand in for them. Each writes a line to
# STUB_LOG when it starts and when it ends: who, what, when.
STUB_ARECORD = """\
import os, signal, sys, time

log = open(os.environ["STUB_LOG"], "a")
def say(event):
    log.write("arecord %s %.6f\\n" % (event, time.time()))
    log.flush()

say("start")
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
pcm = open(os.environ["ARECORD_PCM"], "rb").read()
step = 8000  # a quarter of a second of S16 LE mono at 16 kHz
i = 0
try:
    while True:
        sys.stdout.buffer.write(pcm[i:i + step])
        sys.stdout.buffer.flush()
        i = (i + step) % len(pcm)
        time.sleep(step / 32000)
finally:
    say("exit")
"""
STUB_APLAY = """\
import os, signal, sys, time

log = open(os.environ["STUB_LOG"], "a")
def say(event):
    log.write("aplay %s %.6f\\n" % (event, time.time()))
    log.flush()

say("start")
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
folder = os.environ["APLAY_DIR"]
try:
    data = sys.stdin.buffer.read()
    open(os.path.join(folder, "%03d.raw" % len(os.listdir(folder))), "wb").write(data)
    time.sleep(len(data) / 32000)  # as long as the sound takes
finally:
    say("exit")
"""
STUB_KILLALL = """\
#!/bin/sh
# killall as the pen's busybox has it: killall [-q] NAME... ends every program
# named NAME. A program here is the one this test's own bin/ runs in NAME's
# place (tuner-arecord for arecord), under a name no other test on a shared
# machine ends by accident.
for name; do
    [ "$name" = -q ] && continue
    pkill -f "$KILLALL_DIR/tuner-$name( |\\$)"
done
exit 0
"""

# What the meter hears for each mode and tuning, from tuner.md 3.6: the lowest
# and the highest pitch it looks for, its two thresholds and its two filters.
GUITAR_EAR = "min=55 max=700 thr=0.15 rms=0.004 lp=800 hp=40"
TUNINGS = {
    ("guitar", "std"): GUITAR_EAR,
    ("guitar", "ebd"): GUITAR_EAR,
    ("guitar", "drd"): GUITAR_EAR,
    ("guitar", "dad"): GUITAR_EAR,
    ("guitar", "opd"): GUITAR_EAR,
    ("guitar", "opg"): GUITAR_EAR,
    ("guitar", "ope"): GUITAR_EAR,
    ("guitar", "drc"): "min=50 max=700 thr=0.15 rms=0.004 lp=700 hp=40",
    ("ukulele", "std"): "min=170 max=600 thr=0.12 rms=0.004 lp=1000 hp=40",
    ("violin", "std"): "min=180 max=800 thr=0.12 rms=0.004 lp=1200 hp=60",
    ("chromatic", "std"): "min=55 max=1100 thr=0.15 rms=0.004 lp=0 hp=40",
}

# (verb, body, error): every one has a field that is not on the whitelist, or
# is not a body at all, written the way a shell or a command line would be
# talked into running `touch`. {pwn} is a file in the test's own directory.
REFUSED = [
    ("tuner-start", '{"mode"', "bad_body"),  # seven characters, cut short
    ("tuner-start", "garbag", "bad_body"),
    ("tuner-start", "x'); touch {pwn}; --", "bad_body"),
    ("tuner-start", "touch {pwn}", "bad_body"),
    ("tuner-start", "[1, 2]", "bad_body"),
    ("tuner-start", '{"mode":"x\'); . {pwn}; #\'"}', "bad_mode"),
    ("tuner-start", {"mode": ["guitar"]}, "bad_mode"),
    ("tuner-start", {"mode": "guitar; touch {pwn}"}, "bad_mode"),
    ("tuner-start", {"mode": "$(touch {pwn})"}, "bad_mode"),
    ("tuner-start", {"mode": "guitar`touch {pwn}`"}, "bad_mode"),
    ("tuner-start", {"mode": "guitar\narecord"}, "bad_mode"),
    ("tuner-start", {"mode": "GUITAR"}, "bad_mode"),
    ("tuner-start", {"mode": "guitar", "tuning": "std; touch {pwn}"}, "bad_tuning"),
    ("tuner-start", {"mode": "ukulele", "tuning": "drd"}, "bad_tuning"),
    ("tuner-start", {"mode": "guitar", "a4": "440; touch {pwn}"}, "bad_a4"),
    ("tuner-start", {"mode": "guitar", "a4": 1000}, "bad_a4"),
    ("tuner-start", {"mode": "guitar", "a4": 414}, "bad_a4"),
    ("tuner-start", {"mode": "guitar", "a4": "0440"}, "bad_a4"),
    ("tuner-tone", {"note": "A2; touch {pwn}", "dur": 2}, "bad_note"),
    ("tuner-tone", {"note": "A2\n; touch {pwn}", "dur": 2}, "bad_note"),
    ("tuner-tone", {"note": "H4", "dur": 2}, "bad_note"),
    ("tuner-tone", {"note": "A#9", "dur": 2}, "bad_note"),
    ("tuner-tone", {"note": "A2 B2", "dur": 2}, "bad_note"),
    ("tuner-tone", {"note": "A2", "dur": "2; touch {pwn}"}, "bad_dur"),
    ("tuner-tone", {"note": "A2", "dur": 0}, "bad_dur"),
    ("tuner-tone", {"note": "A2", "dur": 60}, "bad_dur"),
    ("tuner-tone", {"note": "A2", "dur": 2, "a4": "440; touch {pwn}"}, "bad_a4"),
    ("tuner-tone", {"all": "std; touch {pwn}"}, "bad_tuning"),
    ("tuner-tone", {"all": "drd", "mode": "ukulele"}, "bad_tuning"),
    ("tuner-tone", {"all": "std", "mode": "x; touch {pwn}"}, "bad_mode"),
    ("tuner-tone", {"all": "std", "mode": "chromatic"}, "bad_all"),
    ("tuner-tone", {"all": "std", "note": "A2"}, "bad_all"),
    ("tuner-tone", {"notes": "60,64; touch {pwn}"}, "bad_notes"),
    ("tuner-tone", {"notes": "60"}, "bad_notes"),
    ("tuner-tone", {"notes": "12,13,14,15,16,17,18"}, "bad_notes"),
    ("tuner-tone", {"notes": "60,64", "note": "A2"}, "bad_note"),
    ("tuner-tone", {}, "bad_note"),
    ("tuner-x", {"mode": "guitar; touch {pwn}"}, "unknown_verb"),  # seven characters too
    ("tuner-ton", "touch {pwn}", "unknown_verb"),
]


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def cents_off(sound, hz: float) -> float:
    """How far the strongest line of `sound` around `hz` is from it, in cents."""
    return 1200 * math.log2(freq_of(sound, hz * 0.9, hz * 1.1) / hz)


def audible(sound, floor_db: float = -36.0) -> float:
    """For how many seconds `sound` is louder than the floor, counted in 20 ms windows."""
    windows = len(sound) // 320
    loudness = np.sqrt((sound[: windows * 320].reshape(windows, 320) ** 2).mean(axis=1))
    return 0.02 * int((20 * np.log10(loudness + 1e-12) > floor_db).sum())


class Rig:
    """The tuner's verbs, called as the hook's server calls them, and what they leave behind."""

    def __init__(self, shell, env, work, played, log, bin):
        self.shell = shell
        self.env = env
        self.work = work
        self.played_dir = played
        self.log_path = log
        self.bin = str(bin)

    def hear(self, path: Path):
        """What the microphone hears from now on: a raw S16 LE file."""
        self.env["ARECORD_PCM"] = str(path)

    def call(self, verb: str, body=None, dispatcher: bool = False):
        """POST /<verb>: (how long it took, the answer).

        The body goes to WORK/<verb>.in as the hook saves it; then the helper
        runs, through pen_cmd.sh when `dispatcher` is set, and its stdout is the
        answer. A dict is sent as JSON and a str as it is written.
        """
        path = self.work / f"{verb}.in"
        if body is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
        script = UNIFIED / ("pen_cmd.sh" if dispatcher else "tuner_once.sh")
        started = time.monotonic()
        done = subprocess.run(
            [self.shell, str(script), verb], env=self.env, capture_output=True, timeout=15
        )
        assert done.returncode == 0, done.stderr.decode(errors="replace")
        return time.monotonic() - started, json.loads(done.stdout)

    def state(self):
        """The state file as the page reads it; None before the first frame and after a stop."""
        try:
            return json.loads((self.work / STATE).read_text())
        except FileNotFoundError:
            return None

    def wait(self, holds, timeout: float = 5.0):
        """The first state that `holds` sees, polled as a page polls; None when there was none."""
        end = time.monotonic() + timeout
        while True:
            frame = self.state()
            if frame is not None and holds(frame):
                return frame
            if time.monotonic() > end:
                return None
            time.sleep(0.01)

    def running(self, *what):
        """Command lines of the tuner's processes that run now, of the kinds asked for:
        arecord, aplay, the engine as the meter (pitch) or as the synth (synth), and the
        shells of the rounds the helper left behind (round)."""
        marks = {
            "arecord": re.escape(f"{self.bin}/tuner-arecord "),
            "aplay": re.escape(f"{self.bin}/tuner-aplay "),
            "meter": re.escape(f"{self.bin}/tuner-pentools pitch "),
            "synth": re.escape(f"{self.bin}/tuner-pentools synth "),
            "round": r"^\S*sh " + re.escape(str(HELPER)) + r" tuner-",
        }
        kinds = what or tuple(marks)
        found = [re.compile(marks[kind]) for kind in kinds]
        listing = subprocess.run(
            ["ps", "-axwwo", "command="], capture_output=True, text=True, check=True
        ).stdout
        return [line for line in listing.splitlines() if any(mark.search(line) for mark in found)]

    def played(self):
        """What reached the speaker, oldest first: (seconds of sound, the samples)."""
        return [
            (path.stat().st_size / 32000, pcm(path.read_bytes()))
            for path in sorted(self.played_dir.glob("*.raw"))
        ]

    def events(self):
        """The stubs' lines: (who, start or exit, when)."""
        rows = [line.split() for line in self.log_path.read_text().splitlines()]
        return [(who, event, float(when)) for who, event, when in rows]

    def end(self):
        """Stop the tuner of this rig and wait until nothing of it runs any more."""
        subprocess.run([self.shell, str(HELPER), "tuner-stop"], env=self.env, capture_output=True)
        subprocess.run(["pkill", "-f", self.bin], capture_output=True)
        subprocess.run(["pkill", "-f", r"^\S*sh \S*/tuner_once[.]sh tuner-"], capture_output=True)
        end = time.monotonic() + 3
        while self.running() and time.monotonic() < end:
            time.sleep(0.02)
        assert self.running() == [], "a process of the tuner outlived its test"


@pytest.fixture(scope="session")
def stubs(tmp_path_factory, pentools_host):
    """arecord, aplay, killall and the engine as the pen has them, named tuner-*: the helper is
    pointed at them through PENT, ARECORD and APLAY (contract 3), and the killall on PATH
    maps the pen's names to them."""
    bin = tmp_path_factory.mktemp("tuner-bin")
    for name, code in (("tuner-arecord", STUB_ARECORD), ("tuner-aplay", STUB_APLAY)):
        path = bin / name
        path.write_text(f"#!{sys.executable}\n{code}")
        path.chmod(0o755)
    killall = bin / "killall"
    killall.write_text(STUB_KILLALL)
    killall.chmod(0o755)
    (bin / "tuner-pentools").symlink_to(pentools_host)
    return bin


@pytest.fixture(scope="session")
def tones(tmp_path_factory, pentools_host):
    """A note as raw S16 LE from the engine itself: what arecord would hand the meter."""
    folder = tmp_path_factory.mktemp("tuner-tones")

    def render(midi: int) -> Path:
        path = folder / f"{midi}.raw"
        if not path.exists():
            tone = subprocess.run(
                [pentools_host, "synth", "tone", f"midi={midi}", "dur=2"], capture_output=True
            )
            assert tone.returncode == 0, tone.stderr
            path.write_bytes(tone.stdout[: 32000 * 2])  # two whole seconds of the held note
        return path

    return render


@pytest.fixture
def rig(request, tmp_path, stubs, tones):
    """The helper under the shell asked for (sh unless the test names dash)."""
    shell = getattr(request, "param", "sh")
    if shell == "dash" and not Path("/bin/dash").exists():
        pytest.skip("dash is not on this machine")
    work, played, log = tmp_path / "work", tmp_path / "played", tmp_path / "stubs.log"
    work.mkdir()
    played.mkdir()
    log.touch()
    env = {
        **os.environ,
        "PATH": f"{stubs}{os.pathsep}{os.environ.get('PATH', '')}",
        "PENT": str(stubs / "tuner-pentools"),
        "ARECORD": str(stubs / "tuner-arecord"),
        "APLAY": str(stubs / "tuner-aplay"),
        "WORK": str(work),
        "APLAY_DIR": str(played),
        "KILLALL_DIR": str(stubs),
        "STUB_LOG": str(log),
    }
    the_rig = Rig(shell, env, work, played, log, stubs)
    the_rig.hear(tones(45))
    the_rig.end()  # whatever an earlier test or an aborted run left
    yield the_rig
    # Leave nothing running for the next test, whatever this one left.
    the_rig.end()


@pytest.mark.parametrize("midi,note,hz", [(45, "A2", 110.0), (40, "E2", 82.407)])
def test_tuner_start_returns_at_once_and_leaves_a_meter_naming_the_microphone_s_note(
    rig, tones, midi, note, hz
):
    # At once: the verb waits for the meter's first frame and for nothing else.
    # With the stub that is about 50 ms; the meter itself never ends, and the
    # helper's own wait for a frame is bounded at about a second and a half.
    rig.hear(tones(midi))
    took, answer = rig.call("tuner-start", {"mode": "guitar", "tuning": "std", "a4": 440})
    assert answer == {"ok": True, "mode": "guitar", "tuning": "std"}
    assert took < 2.0, took

    first = rig.wait(lambda frame: frame.get("on") == 1)
    assert first["note"] == note and first["n"] == midi and abs(first["f"] - hz) < 0.5
    later = rig.wait(lambda frame: frame["seq"] >= first["seq"] + 10)
    assert later["note"] == note, "the meter keeps writing"

    assert len(rig.running("arecord")) == 1 and len(rig.running("meter")) == 1
    assert len(rig.running("round")) == 1
    meter = rig.running("meter")[0]
    assert meter.endswith(f"pitch r=16000 {GUITAR_EAR} a4=440 frame=2 o={rig.work / STATE}"), meter
    assert rig.running("aplay", "synth") == []

    # A reader never sees half a file, however often it reads while the meter writes.
    for _ in range(300):
        assert "seq" in rig.state()


def test_every_mode_and_tuning_reaches_the_meter_and_a_restart_leaves_one_meter(rig):
    meters = []
    for (mode, tuning), ear in TUNINGS.items():
        _, answer = rig.call("tuner-start", {"mode": mode, "tuning": tuning})
        assert answer == {"ok": True, "mode": mode, "tuning": tuning}
        assert len(rig.running("arecord")) == 1 and len(rig.running("round")) == 1
        meters += rig.running("meter")
        assert f" {ear} " in meters[-1], (mode, tuning, meters[-1])
    assert len(meters) == len(TUNINGS), "every start ended the meter before it"
    assert rig.running("aplay", "synth") == []

    # A calibrated A4 reaches the meter too.
    rig.call("tuner-start", {"mode": "guitar", "a4": 415.5})
    assert " a4=415.5 " in rig.running("meter")[0]


def test_tuner_stop_leaves_no_process_and_no_state(rig):
    rig.call("tuner-start")
    assert rig.wait(lambda frame: frame.get("on") == 1)

    took, answer = rig.call("tuner-stop")
    assert answer == {"ok": True}
    assert took < 2.0, took
    assert rig.running() == []
    assert rig.state() is None
    assert sorted(path.name for path in rig.work.iterdir()) == []

    # With nothing running it is still the same answer: leaving the page sends it twice.
    assert rig.call("tuner-stop")[1] == {"ok": True}
    assert rig.running() == []


def test_a_tone_ends_the_meter_first_and_the_state_says_tone_1_then_tone_0(rig):
    rig.call("tuner-start")
    assert rig.wait(lambda frame: frame.get("on") == 1)

    took, answer = rig.call("tuner-tone", {"note": "A2"})
    assert answer == {"ok": True, "tone": "A2", "midi": 45, "dur": 2}
    assert 0.3 <= took < 2.5, took
    assert rig.running("arecord", "meter") == [], "the microphone is off once the verb answers"
    assert len(rig.running("aplay")) == 1
    assert rig.state() == {"tone": 1, "midi": 45, "note": "A2", "on": 0}

    ended = rig.wait(lambda frame: frame == {"tone": 0, "on": 0}, timeout=6)
    assert ended == {"tone": 0, "on": 0}
    assert rig.running() == []

    # The microphone was let go before the speaker sounded, 0.3 s before as the contract asks.
    exits = [when for who, event, when in rig.events() if (who, event) == ("arecord", "exit")]
    starts = [when for who, event, when in rig.events() if (who, event) == ("aplay", "start")]
    assert len(exits) == 1 and len(starts) == 1 and starts[0] - exits[0] >= 0.28

    # A plucked string in tune, clearly audible for over half of its two seconds
    # (about 1.2 s to -36 dBFS, a fading tail after that), and the round over
    # well inside twice that: not a plink followed by silence, which is what a
    # short ring gives (0.24 s).
    [(seconds, sound)] = rig.played()
    assert 1.0 < audible(sound) < 1.7, seconds
    assert seconds < 4.5, seconds
    assert abs(cents_off(sound, 110.0)) <= 6


def test_the_whole_round_plays_every_string_of_the_tuning_in_turn(rig):
    _, answer = rig.call("tuner-tone", {"all": "std", "mode": "guitar", "dur": 0.3})
    assert answer == {"ok": True, "tone": "all", "tuning": "std", "notes": 6, "dur": 0.3}

    # The state names each string while it sounds, from the 6th to the 1st.
    heard = []
    end = time.monotonic() + 15
    while time.monotonic() < end:
        frame = rig.state()
        if frame == {"tone": 0, "on": 0}:
            break
        if frame and frame.get("tone") == 1 and heard[-1:] != [frame["midi"]]:
            heard.append(frame["midi"])
        time.sleep(0.005)
    assert heard == [40, 45, 50, 55, 59, 64], heard
    assert rig.running() == []

    sounds = rig.played()
    assert len(sounds) == 6
    for midi, (seconds, sound) in zip(heard, sounds, strict=True):
        assert abs(cents_off(sound, 440.0 * 2 ** ((midi - 69) / 12))) <= 6, (midi, seconds)
        assert 0.1 < audible(sound) < 0.6, (midi, seconds)


def test_a_chord_is_strummed_and_the_state_says_tone_1_without_a_string(rig):
    _, answer = rig.call("tuner-tone", {"notes": "60,64,67"})
    assert answer == {"ok": True, "tone": "chord", "notes": 3, "dur": 1.5}
    assert rig.state() == {"tone": 1, "on": 0}
    assert rig.wait(lambda frame: frame == {"tone": 0, "on": 0}, timeout=6)
    assert rig.running() == []
    [(_, sound)] = rig.played()
    assert 0.6 < audible(sound) < 1.5, "the chord rings for about its second and a half"
    for hz in (261.63, 329.63, 392.0):
        assert band_power(sound, hz) > 0.1 * band_power(sound, 261.63), hz


def test_tuner_tone_stop_ends_a_tone_at_once_and_nothing_writes_after_it(rig):
    rig.call("tuner-tone", {"note": "A2", "dur": 6})
    assert rig.state() == {"tone": 1, "midi": 45, "note": "A2", "on": 0}
    assert len(rig.running("aplay")) == 1

    took, answer = rig.call("tuner-tone-stop")
    assert answer == {"ok": True}
    assert took < 2.0, took
    assert rig.state() == {"tone": 0, "on": 0}
    assert rig.running() == []

    # The meter that follows finds the state its own: every read is a frame.
    assert rig.call("tuner-start")[1]["ok"]
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        assert "seq" in rig.state()
        time.sleep(0.005)


def test_the_speaker_stops_before_the_microphone_comes_back(rig):
    rig.call("tuner-tone", {"note": "E4", "dur": 6})
    assert rig.state() == {"tone": 1, "midi": 64, "note": "E4", "on": 0}

    took, answer = rig.call("tuner-start", {"mode": "guitar", "tuning": "std"})
    assert answer == {"ok": True, "mode": "guitar", "tuning": "std"}
    assert 0.3 <= took < 3.0, took
    assert rig.running("aplay", "synth") == []
    exits = [when for who, event, when in rig.events() if (who, event) == ("aplay", "exit")]
    starts = [when for who, event, when in rig.events() if (who, event) == ("arecord", "start")]
    assert len(exits) == 1 and len(starts) == 1 and starts[0] - exits[0] >= 0.28

    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        assert "seq" in rig.state(), "no late tone state overwrites a frame"
        time.sleep(0.005)


def test_a_new_tone_replaces_the_old_one_without_a_tone_0_in_between(rig):
    rig.call("tuner-tone", {"note": "E4", "dur": 6})
    assert rig.state()["midi"] == 64

    _, answer = rig.call("tuner-tone", {"note": "D#2", "dur": 6})
    assert answer == {"ok": True, "tone": "D#2", "midi": 39, "dur": 6}
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        assert rig.state() == {"tone": 1, "midi": 39, "note": "D#2", "on": 0}
        time.sleep(0.005)

    # The first tone was cut short for the second, which is the one sounding.
    starts = [when for who, event, when in rig.events() if (who, event) == ("aplay", "start")]
    exits = [when for who, event, when in rig.events() if (who, event) == ("aplay", "exit")]
    assert len(starts) == 2 and len(exits) == 1
    assert starts[0] < exits[0] < starts[1] and exits[0] - starts[0] < 2.0
    assert len(rig.running("aplay")) == 1


def test_a_request_without_a_body_does_not_reuse_the_last_one_s(rig):
    rig.call("tuner-start", {"mode": "ukulele"})
    assert not (rig.work / "tuner-start.in").exists(), "a body is dropped once it is read"
    assert rig.call("tuner-start")[1] == {"ok": True, "mode": "guitar", "tuning": "std"}


def test_a_meter_that_cannot_start_is_said_so_and_the_next_one_still_can(rig, tmp_path):
    arecord = rig.env["ARECORD"]
    rig.env["ARECORD"] = str(tmp_path / "no-such-arecord")
    took, answer = rig.call("tuner-start")
    assert answer == {"ok": False, "error": "meter_failed"}
    assert took < 5, took
    assert rig.running() == [] and rig.state() is None

    rig.env["ARECORD"] = arecord
    assert rig.call("tuner-start")[1]["ok"]
    assert len(rig.running("meter")) == 1


def planted(body, pwn: Path) -> str:
    """The body as the hook saves it, with every `{pwn}` in it replaced by the file `pwn`."""
    text = body if isinstance(body, str) else json.dumps(body)
    return text.replace("{pwn}", str(pwn))


def test_a_body_that_is_not_on_the_whitelist_is_refused_and_never_runs(rig, tmp_path):
    pwn = tmp_path / "pwned"
    rig.call("tuner-start")
    assert rig.wait(lambda frame: frame.get("on") == 1)

    for verb, body, error in REFUSED:
        _, answer = rig.call(verb, planted(body, pwn))
        assert answer == {"ok": False, "error": error}, body
        assert not pwn.exists(), body
        # The meter from before is untouched: a refused request stops nothing and starts nothing.
        assert len(rig.running("arecord")) == 1 and len(rig.running("meter")) == 1, body
        assert rig.running("aplay", "synth") == [], body
        assert "seq" in rig.state(), body
    assert rig.wait(lambda frame: frame["seq"] > 5)


def test_the_dispatcher_hands_the_tuner_family_to_the_helper(rig):
    """Through pen_cmd.sh the helper works where the pen works (/tmp/vibewand-pen-cmd, which
    the dispatcher fixes), so what runs here is the verb it must refuse: no body is read,
    nothing is started, and its answer comes back the way the hook passes it on."""
    for verb in ("tuner-x", "tuner-ton", "tuner-"):
        _, answer = rig.call(verb, "touch /tmp/pwned", dispatcher=True)
        assert answer == {"ok": False, "error": "unknown_verb"}, verb
    assert not Path("/tmp/pwned").exists()
    assert rig.running() == []


def test_the_dispatcher_has_the_one_line_and_it_sits_before_the_catch_all():
    lines = read("pen_cmd.sh").splitlines()
    line = '    tuner-*) exec "$UNIFIED/tuner_once.sh" "$verb" ;;'
    assert lines.count(line) == 1
    assert lines.index(line) < lines.index("    *)")
    subprocess.run(["sh", "-n", str(UNIFIED / "pen_cmd.sh")], check=True)


def test_the_helper_is_posix_shell_for_the_pens_busybox_ash():
    for shell in ("sh", "bash", "dash"):
        if not Path("/bin", shell).exists():
            continue
        subprocess.run([f"/bin/{shell}", "-n", str(HELPER)], check=True)
    text = read("tuner_once.sh")
    for not_posix in ("local ", "$'", "[[", "==", "function ", "declare ", "source ", "array"):
        assert not_posix not in text, not_posix
    # The pen reads bodies and writes state the way its other helpers do.
    assert "sqlite3 :memory:" in text and "json_extract(" in text
    assert '"o=$STATE"' in text and "mv -f" in text


@pytest.mark.parametrize("rig", ["sh", "dash"], indirect=True)
def test_a_tuning_session_under_the_shell_of_the_pen(rig):
    """One sitting: the meter, a tone, the tone cut short, the meter in another mode, the end."""
    assert rig.call("tuner-start", {"mode": "guitar"})[1]["ok"]
    assert rig.wait(lambda frame: frame.get("on") == 1)["note"] == "A2"

    assert rig.call("tuner-tone", {"note": "A2", "dur": 6})[1]["ok"]
    assert rig.running("arecord", "meter") == []
    assert rig.call("tuner-tone-stop")[1] == {"ok": True}
    assert rig.state() == {"tone": 0, "on": 0} and rig.running() == []

    assert rig.call("tuner-start", {"mode": "ukulele"})[1]["ok"]
    assert " min=170 " in rig.running("meter")[0]
    assert rig.wait(lambda frame: frame.get("seq", 0) > 5)

    assert rig.call("tuner-stop")[1] == {"ok": True}
    assert rig.running() == [] and rig.state() is None


# The chord table (tuner.md 3.7): six majors, seven minors and five sevenths, the
# first-position set of a grade-4 folk book, for the guitar and for the ukulele.
CHORDS = [
    "C",
    "D",
    "E",
    "F",
    "G",
    "A",
    "Am",
    "Bm",
    "Cm",
    "Dm",
    "Em",
    "Fm",
    "Gm",
    "C7",
    "D7",
    "E7",
    "G7",
    "A7",
]
OPEN = {"guitar": [40, 45, 50, 55, 59, 64], "ukulele": [67, 60, 64, 69]}  # E A D G B E; G C E A
STEP = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10)}  # how far the notes sit from the root
ROOT = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# The shapes every chord book prints, as octave.md 4.5 names them.
KNOWN = {
    ("guitar", "C"): [-1, 3, 2, 0, 1, 0],
    ("guitar", "E"): [0, 2, 2, 1, 0, 0],
    ("guitar", "F"): [1, 3, 3, 2, 1, 1],
    ("guitar", "Am"): [-1, 0, 2, 2, 1, 0],
    ("ukulele", "C"): [0, 0, 0, 3],
    ("ukulele", "G"): [0, 2, 3, 2],
    ("ukulele", "Am"): [2, 0, 0, 0],
    ("ukulele", "F"): [2, 0, 1, 0],
}


def test_the_chord_table_has_the_18_chords_for_the_guitar_and_for_the_ukulele():
    rows = json.loads((UNIFIED / "data" / "chords.json").read_text(encoding="utf-8"))
    assert sorted((row["name"], row["inst"]) for row in rows) == sorted(
        (name, inst) for inst in ("guitar", "ukulele") for name in CHORDS
    )
    shapes = {(row["inst"], row["name"]): row for row in rows}
    assert {key: shape["frets"] for key, shape in shapes.items() if key in KNOWN} == KNOWN

    for row in rows:
        where = (row["inst"], row["name"])
        assert set(row) <= {"name", "inst", "frets", "fingers", "barre"}, where
        frets, fingers = row["frets"], row["fingers"]
        strings = OPEN[row["inst"]]
        assert len(frets) == len(fingers) == len(strings), where
        # From the lowest string to the highest: -1 muted, 0 open, 1 to 5 held.
        assert all(-1 <= fret <= 5 for fret in frets), where
        for fret, finger in zip(frets, fingers, strict=True):
            assert (finger == 0) == (fret <= 0) and 0 <= finger <= 4, where

        # A finger holds one fret, and more than one string only as the barre the row names.
        held = {}
        for fret, finger in zip(frets, fingers, strict=True):
            if finger:
                held.setdefault(finger, set()).add(fret)
        for finger, at in held.items():
            if len(at) > 1 or fingers.count(finger) > 1:
                assert finger == 1 and at == {row["barre"]}, where
        if "barre" in row:
            assert held[1] == {row["barre"]} and fingers.count(1) >= 2, where

        # Every string that sounds is a note of the chord, and its root and its
        # third are among them; a seventh has its seventh.
        root, kind = ROOT[row["name"][0]], row["name"][1:]
        tones = {(root + step) % 12 for step in STEP[kind]}
        sounding = {
            (midi + fret) % 12 for midi, fret in zip(strings, frets, strict=True) if fret >= 0
        }
        assert sounding <= tones, (where, sounding, tones)
        for step in (*STEP[kind][:2], *((10,) if kind == "7" else ())):
            assert (root + step) % 12 in sounding, where


# The pages. None of them can run here (the pen's Qt is 5.9 and this Mac has no
# Qt), so they are held to what tests/test_unified.py holds the other pages to,
# and to the helper's contract, which does run above.
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES: what the cable carries at once
# A page: the function that ends its sound, the verb that does it, and the verbs it posts.
SOUND = {
    "TunerPage.qml": ("leave", "tuner-stop", VERBS),
    "ChordPage.qml": ("stop", "tuner-tone-stop", ["tuner-tone", "tuner-tone-stop"]),
}


def posts_of(name: str) -> list[str]:
    """The verbs a page posts to, each once."""
    return sorted(set(re.findall(r'Kit\.post\("([a-z0-9-]+)"', read(name))))


def blocks(page: str, kind: str) -> list[str]:
    """The root-level `kind { ... }` blocks of a page, each as its own text."""
    found, inside = [], None
    for line in page.splitlines():
        if inside is None:
            if line == f"    {kind} {{":
                inside = [line]
        else:
            inside.append(line)
            if line == "    }":
                found.append("\n".join(inside))
                inside = None
    return found


@pytest.mark.parametrize("name", PAGES)
def test_the_pages_are_javascript_5_for_the_pens_qt_5_9(name):
    assert not ES6.search(read(name)), name


# What a page may reach without declaring it: the kit, the stock's singletons,
# JavaScript, and what QML hands a scope (the parent item, a delegate's modelData).
OUTSIDE = {
    "Kit",
    "Math",
    "Qt",
    "PenSettings",
    "AppTheme",
    "Date",
    "JSON",
    "XMLHttpRequest",
    "Number",
    "String",
    "parent",
    "modelData",
    "index",
    "mouse",
    "xhr",
    "e",
}
GROUPS = {"anchors", "font", "border", "transform", "style"}  # QML's grouped properties
KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return"}


def without_strings_and_comments(page: str) -> str:
    page = re.sub(r'"(?:[^"\\]|\\.)*"', '""', page)
    return re.sub(r"//[^\n]*", "", page)


@pytest.mark.parametrize("name", PAGES)
def test_every_name_a_page_reaches_is_declared(name):
    """No Qt here compiles a page, so this stands in for the compiler's first error:
    a name the page uses that nothing declares (a page.barre for a page.chord.barre)."""
    page = without_strings_and_comments(read(name))
    declared = OUTSIDE | GROUPS
    declared |= set(re.findall(r"(?:readonly\s+)?property\s+\w+\s+(\w+)", page))
    declared |= set(re.findall(r"\bfunction\s+(\w+)\s*\(", page))
    declared |= set(re.findall(r"\bid:\s*(\w+)", page))
    declared |= set(re.findall(r"\bvar\s+(\w+)", page))
    declared |= {
        argument.strip()
        for parameters in re.findall(r"function(?:\s+\w+)?\s*\(([^)]*)\)", page)
        for argument in parameters.split(",")
        if argument.strip()
    }
    used = set(re.findall(r"(?<![\w.])([a-z_]\w*)\.[a-z]\w*", page))
    used |= set(re.findall(r"(?<![\w.])([a-z_]\w*)\(", page)) - KEYWORDS
    assert not sorted(used - declared), name
    root = {
        "x",
        "y",
        "width",
        "height",
        "visible",
        "opacity",
        "enabled",
        "scale",
        "rotation",
    }
    root |= set(re.findall(r"(?:readonly\s+)?property\s+\w+\s+(\w+)", page))
    root |= set(re.findall(r"\bfunction\s+(\w+)\s*\(", page))
    assert not sorted(set(re.findall(r"\bpage\.(\w+)", page)) - root), name


@pytest.mark.parametrize("name", PAGES)
def test_each_page_is_a_page_of_the_pen_that_stops_its_sound_when_it_is_left(name):
    page = read(name)
    end, stop, _ = SOUND[name]
    for kept in [
        "import QtQuick 2.9",
        'import "qrc:/sogou/qmls/AppUI"',
        'import "qrc:/sogou/qmls/settings"',
        'import "PenKit.js" as Kit',
        "width: AppTheme.currentTheme.var_screen_width",
        "height: AppTheme.currentTheme.var_screen_height",
        "property bool slidePopEnabled: true",
        "property bool hideStockStatusBar: true",
    ]:
        assert kept in page, kept
    assert "ttsManager.play(" not in page
    # The back pill stops the sound and then pops; the stock's own back gesture
    # pops, and destruction stops the sound then.
    assert re.search(rf"page\.{end}\(\)\s+PenSettings\.pageStack\.pop\(\)", page)
    destruction = re.search(r"Component\.onDestruction: \{(.*?)\n    \}", page, re.S).group(1)
    assert f'Kit.post("{stop}"' in destruction
    # A timer repeats only while the page is in view.
    for timer in blocks(page, "Timer"):
        if "repeat: true" in timer:
            assert "running: visible &&" in timer, timer


@pytest.mark.parametrize("name", PAGES)
def test_each_page_talks_to_the_pen_in_the_tuner_verbs_and_one_state_file(name):
    page = read(name)
    verbs = SOUND[name][2]
    assert posts_of(name) == verbs
    groups = re.findall(r"^ {4}([a-z0-9|*_-]+)\) ", read("pen_cmd.sh"), re.M)
    patterns = [pattern for group in groups for pattern in group.split("|")]
    for verb in verbs:
        assert any(fnmatchcase(verb, pattern) for pattern in patterns), verb
    assert set(re.findall(r'Kit\.readState\("([^"]+)"', page)) == {"tuner"}
    assert re.fullmatch(r"[a-z0-9-]+", "tuner"), "the hook's name for a state file"
    assert 'STATE="$WORK/tuner.json"' in read("tuner_once.sh")


def test_the_tuner_page_shows_the_words_of_the_design():
    page = read("TunerPage.qml")
    for shown in [
        "返回",
        "和弦指法",
        "半音",
        "民谣吉他",
        "尤克里里",
        "小提琴",
        "自动",
        "参考音",
        "全部",
        "停止",
        "Hz",
        "标准调音",
        "降半音",
        "降D",
        "DADGAD",
        "D调开放",
        "G调开放",
        "E调开放",
        "降C",
        "G D A E",
        "拨一下 ",
        "把指针调进绿框",
        "准了",
    ]:
        assert shown in page, shown
    assert 'PenSettings.pageStack.push(Qt.resolvedUrl("ChordPage.qml"))' in page


def test_the_tuner_page_opens_on_an_instrument_and_with_octaves_ring():
    page = read("TunerPage.qml")
    assert 'property string startMode: ""' in page
    assert 'property string readout: "needle"' in page
    assert 'readout === "ring"' in page and "onStartModeChanged" in page


def test_the_chord_page_shows_the_words_of_the_design_and_reads_the_table():
    page = read("ChordPage.qml")
    for shown in [
        "返回",
        "吉他",
        "尤克里里",
        "上一个",
        "下一个",
        "试听·扫弦",
        "停止",
        "食指",
        "中指",
        "无名指",
        "小指",
    ]:
        assert shown in page, shown
    assert 'text: parent.fret < 0 ? "x" : (parent.fret === 0 ? "o" : "")' in page
    assert 'Qt.resolvedUrl("data/chords.json")' in page
    counter = re.search(r'text: "第 "(.*?)\n', page).group(1)
    assert "page.at + 1" in counter and "page.rows.length" in counter
    # The preview adds the frets to the open strings of the instrument's tuning.
    assert "[40, 45, 50, 55, 59, 64]" in page and "[67, 60, 64, 69]" in page


def tunings_in_the_page() -> dict:
    found, mode = {}, None
    for line in read("TunerPage.qml").splitlines():
        instrument = re.match(r'^\s+\["(chromatic|guitar|ukulele|violin)", "[^"]+", \[', line)
        if instrument:
            mode = instrument.group(1)
        # A tuning of the instrument: on its own line, or on the instrument's own line.
        tuning = re.search(r'\["([a-z]+)", "[^"]+", \[([\d, ]*)\]', line)
        if tuning and mode:
            found[(mode, tuning.group(1))] = [int(n) for n in tuning.group(2).split(",") if n]
    return found


def test_the_page_and_the_helper_name_the_same_strings_of_every_tuning():
    helper = {
        (mode, key): [int(n) for n in strings.split()]
        for mode, key, strings in re.findall(
            r'^\s+(guitar|ukulele|violin|chromatic):([a-z]+)\) strings="([^"]*)"',
            read("tuner_once.sh"),
            re.M,
        )
    }
    page = tunings_in_the_page()
    assert page == helper
    assert [key for (mode, key) in page if mode == "guitar"] == [
        "std",
        "ebd",
        "drd",
        "dad",
        "opd",
        "opg",
        "ope",
        "drc",
    ]
    # The four the design spells out in MIDI numbers (tuner.md 3.6).
    assert page[("guitar", "std")] == [40, 45, 50, 55, 59, 64]
    assert page[("guitar", "drc")] == [36, 43, 48, 53, 57, 62]
    assert page[("ukulele", "std")] == [67, 60, 64, 69]
    assert page[("violin", "std")] == [55, 62, 69, 76]


@pytest.mark.parametrize(
    "name", ["TunerPage.qml", "ChordPage.qml", "data/chords.json", "tuner_once.sh"]
)
def test_nothing_is_written_with_a_glyph_the_pens_font_may_not_have(name):
    assert not [c for c in "♯♭♪♫●○◀▶①②③④" if c in read(name)], name


@pytest.mark.parametrize(
    "path",
    [
        *(
            UNIFIED / name
            for name in ("TunerPage.qml", "ChordPage.qml", "data/chords.json", "tuner_once.sh")
        ),
        Path(__file__),
    ],
    ids=lambda path: path.name,
)
def test_every_file_of_the_play_fits_what_the_cable_carries_at_once(path):
    assert path.stat().st_size <= USB_LIMIT, path
