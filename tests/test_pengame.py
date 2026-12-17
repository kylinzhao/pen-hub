"""pengame: the engine of the rhythm games.

`docs/research/plays/games.md` §4: a second freestanding program beside
pentools that plays a score through stdout, reads the pen's two side keys at
the moment they go down, judges in the sound's own time and writes a state file
for the page. As tests/test_pentools.py does for the engine, these checks build
the same sources as a program of this Mac and drive it with scripted presses:
in fast runs, where an events file is the clock, and in runs that wait in real
time for the pacer, SIGTERM and a reader that goes away. They hold the pen build
to a standalone executable under the USB limit. What reads the keys on the pen
itself (the ADC channel, the grabbed event device) cannot run here; a file of
the channel's readings stands in for it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "pen-unified" / "pengame"
PENT = ROOT / "pen-unified" / "pentools"
ENGINE = SRC / "pengame"
FIX = Path(__file__).parent / "fixtures" / "pengame"
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES
FS = 16000
BEAT = 500  # ms: the fixtures run at 120 bpm, except quick.json

DOWN, UP = 114, 115  # 音量减 is lane 0, 音量加 lane 1
# lanes.json: when each judged note comes, in ms, and the key that takes it
NOTES = [(500, DOWN), (1000, UP), (1500, DOWN), (2000, UP), (2500, DOWN), (3500, DOWN), (4000, UP)]


@pytest.fixture(scope="session")
def host(tmp_path_factory) -> str:
    """pengame built for this Mac from the sources the pen build uses."""
    out = tmp_path_factory.mktemp("pengame") / "pengame-host"
    subprocess.run(
        [
            "cc",
            "-DPT_HOST",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-o",
            str(out),
            *sorted(SRC.glob("pg_*.c")),
            *(PENT / f"pt_{part}.c" for part in ("libc", "math", "sys", "io", "start")),
        ],
        check=True,
    )
    return str(out)


def run(host, *args, timeout=60):
    """(exit code, stdout) of one command."""
    done = subprocess.run([host, *args], capture_output=True, timeout=timeout)
    return done.returncode, done.stdout


def pcm(raw):
    return np.frombuffer(raw, dtype="<i2").astype(float) / 32768


def score(name, **change):
    """A fixture score as a dict, changed as asked."""
    sc = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
    sc.update(change)
    return sc


def compact(sc):
    return json.dumps(sc, ensure_ascii=False, separators=(",", ":"))


def write_score(tmp_path, sc):
    path = tmp_path / "score.json"
    path.write_text(compact(sc), encoding="utf-8")
    return path


def write_events(tmp_path, text, name="events.txt"):
    path = tmp_path / name
    path.write_text(text)
    return path


def lines(*events):
    """An events file from (ms, code, 1 down or 0 up)."""
    return "".join(f"{ms} {code} {value}\n" for ms, code, value in events)


def taps(*presses):
    """An events file of presses (ms, code), each key let go 20 ms after it went down."""
    return lines(*[e for ms, code in presses for e in ((ms, code, 1), (ms + 20, code, 0))])


ON_TIME = taps(*NOTES)


def play(host, tmp_path, path, events="", *args, timeout=60):
    """One fast run: (exit code, the sound, the last state)."""
    state = tmp_path / "state.json"
    rc, raw = run(
        host,
        "run",
        f"score={path}",
        "fast=1",
        f"events={write_events(tmp_path, events)}",
        f"o={state}",
        *args,
        timeout=timeout,
    )
    assert len(raw) % 2 == 0
    return rc, pcm(raw), json.loads(state.read_text()) if state.exists() else None


def state_text(tmp_path):
    return (tmp_path / "state.json").read_text()


def keys_in_order(text):
    """The keys of a JSON line in the order they are written, the object inside it first."""
    order = []

    def pairs(items):
        order.append([key for key, _ in items])
        return dict(items)

    json.loads(text, object_pairs_hook=pairs)
    return order


def first_sound(x, lo_ms, hi_ms, floor=0):
    """The first sample louder than floor between two times, in ms."""
    lo, hi = lo_ms * FS // 1000, hi_ms * FS // 1000
    loud = np.where(np.abs(x[lo:hi]) > floor)[0]
    assert len(loud), f"nothing louder than {floor} between {lo_ms} and {hi_ms} ms"
    return (lo + loud[0]) * 1000 / FS


def clicks(x):
    """Where each click starts, in samples, and how loud its first 20 ms is. The
    engine writes zeros between the clicks; a click is sound after at least 5 ms
    of silence."""
    sounding = np.abs(x) > 0
    edges = np.diff(np.r_[0, sounding.astype(int), 0])
    starts, ends = np.where(edges == 1)[0], np.where(edges == -1)[0]
    found = [starts[0]]
    for start, end in zip(starts[1:], ends[:-1], strict=False):
        if start - end >= 5 * FS // 1000:
            found.append(start)
    loud = [np.sqrt((x[t : t + 20 * FS // 1000] ** 2).mean()) for t in found]
    return np.array(found), np.array(loud)


# ---- the commands, and what is refused ----


def test_health_names_the_program_and_nothing_else_is_a_command(host):
    assert run(host, "health") == (0, b'{"ok":true,"pengame":"0.1"}\n')
    assert run(host, "nosuch") == (2, b'{"ok":false,"error":"unknown_command"}\n')
    for args in (["run"], ["calib"], ["run", "fast=1"], ["run", "score="]):
        assert run(host, *args) == (2, b""), args


LANES = ["notes", 3]  # the first judged note of lanes.json
BAD_VALUES = [
    (["v"], 2),
    (["kind"], "jazz"),
    (["bpm"], 0),
    (["bpm"], 1000),
    (["len"], 0),
    (["countin"], -1),
    (["countin"], 1.5),
    (["bpb"], 0),
    (["crash"], 2),
    (LANES + [2], 3),  # the lane
    (LANES + [3], 128),  # the pitch
    (LANES + [4], 1.5),  # the velocity
    (LANES + [5], 8),  # the wave
    (LANES + [6], 32),  # a bit that is none of the five
    (LANES + [6], 3),  # judged, and a demo that is never judged
    (LANES + [6], 6),  # a demo that waits for a hit
    (LANES + [6], 9),  # soft when missed, though it does not sound when hit
    (LANES + [6], 17),  # a cue that is judged
    (LANES + [0], -0.5),  # before the song
    (["notes", 0, 0], -0.5),  # the first of all, before the song
    (LANES + [0], 8),  # at done
    (LANES + [0], 7.6),  # it ends after done
    (LANES + [1], -1),  # a negative length
    (["notes"], list(reversed(score("lanes")["notes"]))),  # out of the order of their times
    (["phases", 2, 0], 8),  # done before the end
    (["phases", 2, 1], "play"),  # no done
    (["phases", 0, 1], "listen"),  # the count-in is not first
    (["phases", 1, 0], 9.5),  # out of order
]


@pytest.mark.parametrize(
    ("where", "value"), BAD_VALUES, ids=[f"{where}={value}"[:60] for where, value in BAD_VALUES]
)
def test_a_score_that_breaks_a_rule_is_refused_with_no_sound(host, tmp_path, where, value):
    sc = score("lanes")
    at = sc
    for step in where[:-1]:
        at = at[step]
    at[where[-1]] = value
    state = tmp_path / "state.json"
    assert run(host, "run", f"score={write_score(tmp_path, sc)}", "fast=1", f"o={state}") == (
        2,
        b"",
    )
    assert not state.exists()


LANES_TEXT = compact(score("lanes"))


def without(key):
    return compact({k: v for k, v in score("lanes").items() if k != key})


BAD_TEXTS = [
    ("a key this engine does not know", '{"swing":0.2,' + LANES_TEXT[1:]),
    ("something after the object", LANES_TEXT + " {}"),
    ("not an object", "[" + LANES_TEXT + "]"),
    ("a note of six numbers", LANES_TEXT.replace("[1,0.5,1,74,0.8,0,13]", "[1,0.5,1,74,0.8,0]")),
    ("a string for a number", LANES_TEXT.replace('"bpm":120', '"bpm":"120"')),
    ("no closing brace", LANES_TEXT[:-1]),
    ("no bpm", without("bpm")),
    ("no notes", without("notes")),
    ("nothing", ""),
    ("a missing file", None),
]


@pytest.mark.parametrize(
    "body", [body for _, body in BAD_TEXTS], ids=[name for name, _ in BAD_TEXTS]
)
def test_a_score_that_is_not_well_formed_is_refused_with_no_sound(host, tmp_path, body):
    path = tmp_path / "score.json"  # None: there is no file at all
    if body is not None:
        path.write_text(body)
    state = tmp_path / "state.json"
    assert run(host, "run", f"score={path}", "fast=1", f"o={state}") == (2, b"")
    assert not state.exists()


@pytest.mark.parametrize(
    "change",
    [
        {},
        {"name": '小星星 "test"'},
        {"bpb": None},
        {"countin": 0, "phases": [[0, "play"], [8, "done"]], "notes": score("lanes")["notes"][3:]},
    ],
    ids=["as it is", "a name with a quote", "no beats a bar", "no count-in"],
)
def test_what_the_contract_allows_is_accepted(host, tmp_path, change):
    sc = score("lanes")
    for key, value in change.items():
        if value is None:
            sc.pop(key)
        else:
            sc[key] = value
    state = tmp_path / "state.json"
    assert run(host, "run", f"score={write_score(tmp_path, sc)}", "fast=1", f"o={state}") == (
        0,
        b"",
    )
    assert not state.exists(), "and nothing was played yet"
