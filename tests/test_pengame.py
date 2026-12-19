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
import signal
import struct
import subprocess
import time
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


def test_with_nothing_to_read_the_keys_with_there_is_no_sound(host, tmp_path):
    """A run without an events file reads the keys' channel, which this Mac has not."""
    state = tmp_path / "state.json"
    assert run(host, "run", f"score={FIX / 'lanes.json'}", "fast=1", f"o={state}") == (2, b"")
    assert not state.exists()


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
def test_what_the_contract_allows_is_played(host, tmp_path, change):
    sc = score("lanes")
    for key, value in change.items():
        if value is None:
            sc.pop(key)
        else:
            sc[key] = value
    rc, x, last = play(host, tmp_path, write_score(tmp_path, sc), "", "latency=0", "pace=0")
    seconds = (sc["countin"] + sc["len"]) * BEAT / 1000 + 0.5
    assert rc == 0 and last["ended"] == "ok" and len(x) == int(seconds * FS), last


# ---- the judging ----


@pytest.mark.parametrize(
    ("offset", "first", "early", "late"),
    [
        (0, "1", 0, 0),
        (19, "1", 0, 0),  # nearer than 20 ms is neither early nor late
        (-50, "1", 1, 0),
        (60, "1", 0, 1),
        (61, "2", 0, 1),
        (130, "2", 0, 1),
        (-140, "2", 1, 0),
        (140, "2", 0, 1),
        (-141, "3", 0, 0),  # outside the window: the press is nothing
        (141, "3", 0, 0),
    ],
)
def test_a_press_is_judged_by_how_far_it_is_from_the_note(
    host, tmp_path, offset, first, early, late
):
    """One press on the last note, at 4000 ms in lane 1, so that nothing is judged after it."""
    rc, _, last = play(
        host, tmp_path, FIX / "lanes.json", lines((4000 + offset, UP, 1)), "latency=0", "pace=0"
    )
    assert rc == 0 and last["notes"] == "333333" + first, last
    assert (last["perfect"], last["good"], last["miss"]) == (
        first == "1",
        first == "2",
        6 + (first == "3"),
    ), "the six notes before it were never pressed"
    assert (last["early"], last["late"]) == (early, late)
    if first != "3":
        assert last["last"] == {"i": 6, "j": int(first), "d": offset}


def test_a_press_outside_the_window_is_empty_and_the_note_misses_later(host, tmp_path):
    """1850 ms is 150 ms before the note at 2000 ms: too early to be anything."""
    rc, x, last = play(
        host,
        tmp_path,
        FIX / "lanes.json",
        lines((1850, UP, 1), (1900, UP, 0)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "3333333", last
    assert (last["perfect"], last["good"], last["miss"], last["score"]) == (0, 0, 7, 0)
    assert (last["early"], last["late"]) == (0, 0), "an empty press is nowhere"
    assert len(x) == 5 * FS, "the round ran to its end"


def test_a_note_nobody_presses_is_a_miss(host, tmp_path):
    rc, _, last = play(host, tmp_path, FIX / "lanes.json", "")
    assert rc == 0 and last["notes"] == "3333333"
    assert (last["combo"], last["max_combo"], last["score"], last["mult"]) == (0, 0, 0, 1)
    assert (last["acc"], last["grade"]) == (0.0, "D")


def test_a_press_far_from_every_note_changes_nothing_and_says_j_zero(host, tmp_path):
    """4700 ms is after the last note's window shut and before the end."""
    _, _, quiet = play(host, tmp_path, FIX / "lanes.json", "", "latency=0", "pace=0")
    rc, _, pressed = play(
        host, tmp_path, FIX / "lanes.json", lines((4700, DOWN, 1)), "latency=0", "pace=0"
    )
    assert rc == 0 and pressed["notes"] == "3333333"
    for key in ("combo", "max_combo", "score", "perfect", "good", "miss", "early", "late", "acc"):
        assert pressed[key] == quiet[key], key
    assert pressed["last"] == {"i": -1, "j": 0, "d": 0}


def test_a_press_in_the_other_lane_is_nothing(host, tmp_path):
    """The note of lane 0 at 500 ms is still open when lane 1 is pressed again."""
    rc, _, last = play(
        host,
        tmp_path,
        FIX / "pair.json",
        lines((500, UP, 1), (520, UP, 0), (560, UP, 1)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "31", last
    assert (last["perfect"], last["good"], last["miss"]) == (1, 0, 1), "the press was nothing"
    assert (last["combo"], last["max_combo"]) == (0, 1), "and it broke no combo"


def test_two_notes_on_one_beat_take_two_presses(host, tmp_path):
    rc, _, last = play(
        host,
        tmp_path,
        FIX / "pair.json",
        lines((500, DOWN, 1), (500, UP, 1)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "11"
    assert (last["combo"], last["max_combo"], last["score"]) == (2, 2, 200)


def test_a_note_of_lane_two_takes_either_key(host, tmp_path):
    sc = score("pair", notes=[[0, 0.5, 2, 72, 0.8, 0, 13], [1, 0.5, 2, 76, 0.8, 0, 13]])
    rc, _, last = play(
        host,
        tmp_path,
        write_score(tmp_path, sc),
        lines((500, UP, 1), (1000, DOWN, 1)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "11"


def test_a_whole_round_counts_scores_and_grades(host, tmp_path):
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", ON_TIME, "latency=0", "pace=0")
    assert rc == 0 and len(x) == 5 * FS, "a count-in beat, eight beats and half a second of tail"
    assert last["phase"] == "done" and last["ended"] == "ok"
    assert last["notes"] == "1111111"
    assert (last["combo"], last["max_combo"]) == (7, 7)
    assert (last["perfect"], last["good"], last["miss"]) == (7, 0, 0)
    assert (last["early"], last["late"]) == (0, 0)
    assert (last["score"], last["mult"], last["total"]) == (700, 1, 7)
    assert last["last"] == {"i": 6, "j": 1, "d": 0}
    assert last["hits"] == [0.0, 1.0, 2.0, 3.0, 4.0, 6.0, 7.0]
    assert (last["acc"], last["grade"]) == (1.0, "S")
    assert 8.9 <= last["t"] <= 9.0, "the ear is in the tail when the last state is written"
    assert abs(last["w"] - time.time() * 1000) < 60000, "w is the wall clock, as Date.now()"
    assert 140 <= last["seq"] <= 170, "the state is written every 33 ms and at every verdict"
    assert np.abs(x[-2:]).max() <= 1 / 32768, "the sound ends in silence"


@pytest.mark.parametrize(("latency", "pace"), [(150, 0.2), (350, 0.1), (0, 0), (-40, 0.3)])
def test_latency_and_pace_move_the_presses_and_not_the_verdicts(host, tmp_path, latency, pace):
    """The engine writes pace seconds ahead of the speaker and the ear is latency
    behind the writing: a press on a note heard at T comes at T + latency - pace."""
    pressed = taps(*[(ms + latency - pace * 1000, key) for ms, key in NOTES])
    rc, x, last = play(
        host, tmp_path, FIX / "lanes.json", pressed, f"latency={latency}", f"pace={pace}"
    )
    assert rc == 0 and last["notes"] == "1111111" and last["score"] == 700, last
    assert len(x) == 5 * FS


def test_the_multiplier_grows_with_the_combo(host, tmp_path):
    notes = [(500 + i * BEAT, DOWN if i % 2 == 0 else UP) for i in range(12)]
    rc, _, last = play(host, tmp_path, FIX / "dozen.json", taps(*notes), "latency=0", "pace=0")
    assert rc == 0 and last["notes"] == "1" * 12
    assert (last["max_combo"], last["mult"]) == (12, 2)
    assert last["score"] == 9 * 100 + 3 * 200, "the tenth hit in a row is worth twice"


def test_an_echo_scores_two_and_one_and_never_multiplies(host, tmp_path):
    """echo.json: four count-in beats, a phrase heard, then answered from 4000 ms."""
    rc, x, last = play(
        host,
        tmp_path,
        FIX / "echo.json",
        taps((4000, DOWN), (5000 + 80, DOWN), (5500, UP)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "1321", last
    assert (last["perfect"], last["good"], last["miss"], last["early"], last["late"]) == (
        2,
        1,
        1,
        0,
        1,
    )
    assert (last["score"], last["mult"]) == (5, 1)
    assert len(x) == int(6.5 * FS), "twelve beats and the tail"


def test_the_state_has_the_fields_of_the_contract_in_their_order(host, tmp_path):
    rc, _, last = play(host, tmp_path, FIX / "lanes.json", ON_TIME, "latency=0", "pace=0")
    text = state_text(tmp_path)
    assert rc == 0 and "\n" not in text and len(text) < 8192, "one line, under 8 KB"
    assert keys_in_order(text) == [
        ["i", "j", "d"],
        [
            "seq",
            "t",
            "w",
            "phase",
            "notes",
            "combo",
            "max_combo",
            "score",
            "mult",
            "perfect",
            "good",
            "miss",
            "early",
            "late",
            "last",
            "hits",
            "x",
            "ended",
            "total",
            "acc",
            "grade",
        ],
    ]
    assert (
        isinstance(last["seq"], int)
        and isinstance(last["w"], int)
        and isinstance(last["score"], int)
    )


# ---- the end ----


def test_both_keys_held_for_quit_ms_end_the_round_as_quit(host, tmp_path):
    held = lines((100, DOWN, 1), (110, UP, 1))
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", held, "latency=150")
    assert rc == 0 and last["ended"] == "quit" and last["notes"] == "3300000", last
    assert (last["acc"], last["grade"]) == (0.0, "D"), "acc and grade come once it has ended"
    # both keys from 110 ms, a second of that, then a fade of 60 ms; by then the
    # ear is 170 ms past the first two notes, which are misses like any other
    assert 1.30 < len(x) / FS < 1.45, len(x) / FS
    assert np.abs(x[-4:]).max() <= 8 / 32768, "the end is silence: it faded"
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", held, "quit_ms=500", "latency=150")
    assert rc == 0 and last["ended"] == "quit" and 0.80 < len(x) / FS < 0.95, len(x) / FS


def test_a_key_let_go_before_quit_ms_does_not_end_the_round(host, tmp_path):
    rc, x, last = play(
        host,
        tmp_path,
        FIX / "lanes.json",
        lines((100, DOWN, 1), (110, UP, 1), (500, DOWN, 0), (520, UP, 0)),
    )
    assert rc == 0 and last["ended"] == "ok" and len(x) == 5 * FS


def test_a_key_held_for_hold_ms_ends_the_round_as_quit(host, tmp_path):
    """One key held long is the way out of a round for a hand on this pen: its two
    keys sit on one resistive ladder, and both down may read as a third voltage."""
    held = lines((100, DOWN, 1))
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", held, "latency=150")
    assert rc == 0 and last["ended"] == "quit" and last["notes"] == "3300000", last
    # held from 100 ms, a second and a half of that, a fade of 60 ms, and the
    # pace of 200 ms that a fast run writes ahead
    assert 1.80 < len(x) / FS < 1.95, len(x) / FS
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", held, "hold_ms=800", "latency=150")
    assert rc == 0 and last["ended"] == "quit" and 1.10 < len(x) / FS < 1.25, len(x) / FS
    rc, x, last = play(host, tmp_path, FIX / "lanes.json", held, "hold_ms=0", "latency=150")
    assert rc == 0 and last["ended"] == "ok" and len(x) == 5 * FS, last


def test_a_key_held_under_hold_ms_is_one_press_and_no_exit(host, tmp_path):
    """A press of 900 ms from 20 ms before its note: that note's press, and the round goes on."""
    rc, x, last = play(
        host, tmp_path, FIX / "lanes.json", lines((480, DOWN, 1), (1380, DOWN, 0)), "latency=150"
    )
    assert rc == 0 and last["ended"] == "ok" and last["notes"][0] == "1" and len(x) == 5 * FS, last


def test_a_quit_says_which_phase_the_round_was_in(host, tmp_path):
    """echo.json counts four beats in. Both keys held for two seconds end the round
    2.2 s after its start, which the ear has heard 0.46 beats into the song: the
    listen phase, the only one that is neither count-in nor done."""
    rc, _, last = play(
        host,
        tmp_path,
        FIX / "echo.json",
        lines((100, DOWN, 1), (110, UP, 1)),
        "quit_ms=2000",
        "hold_ms=0",
        "latency=150",
    )
    assert rc == 0 and last["ended"] == "quit" and last["phase"] == "listen", last
    assert 0 < last["t"] < 1, last["t"]


def test_a_repeated_press_of_a_held_key_is_ignored(host, tmp_path):
    rc, _, last = play(
        host,
        tmp_path,
        FIX / "lanes.json",
        lines((500, DOWN, 1), (505, DOWN, 2), (520, DOWN, 2), (530, DOWN, 1), (1000, UP, 1)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"][:2] == "11" and last["perfect"] == 2, last


def test_a_missed_turn_crashes_a_line_score_and_hits_carry_it_to_the_end(host, tmp_path):
    first_two = [(1000, DOWN, 1), (1500, DOWN, 0), (2000, DOWN, 1), (2500, DOWN, 0)]
    rc, x, crashed = play(
        host, tmp_path, FIX / "line.json", lines(*first_two), "latency=0", "pace=0"
    )
    assert rc == 0 and crashed["ended"] == "crash" and crashed["phase"] == "play"
    assert crashed["notes"] == "1130" and crashed["miss"] == 1
    assert crashed["score"] == 5, "the line stopped 0.28 beats past its fifth beat"
    assert crashed["x"] == pytest.approx(5.3, abs=0.05) and crashed["total"] == 4
    assert 3.15 < len(x) / FS < 3.3, f"{len(x) / FS:.2f} s: the miss at 3.14 s, then the fade"
    assert np.abs(x[-4:]).max() <= 8 / 32768
    assert (crashed["acc"], crashed["grade"]) == (0.5, "D")

    every = taps(*[(ms, DOWN) for ms in (1000, 2000, 3000, 4000)])
    rc, x, last = play(host, tmp_path, FIX / "line.json", every, "latency=0", "pace=0")
    assert rc == 0 and last["ended"] == "ok" and last["notes"] == "1111"
    assert (last["score"], last["x"], last["grade"]) == (8, 8.0, "S")
    assert len(x) == 5 * FS

    forgiving = write_score(tmp_path, score("line", crash=0))
    rc, _, last = play(
        host, tmp_path, forgiving, lines(*first_two, (4000, DOWN, 1)), "latency=0", "pace=0"
    )
    assert rc == 0 and last["ended"] == "ok" and last["notes"] == "1131", last
    assert (last["score"], last["miss"], last["grade"]) == (8, 1, "C")


# ---- what sounds ----


def test_a_hit_sounds_from_the_press_a_soft_miss_at_a_third_and_the_rest_at_their_time(
    host, tmp_path
):
    """sounds.json: a note that sounds when hit at 1.0 s, a chord note at 1.5 s,
    a cue at 2.0 s, and a note at 2.5 s that nobody presses: it sounds at a third
    of its velocity once the ear is 140 ms past it."""
    rc, x, last = play(
        host,
        tmp_path,
        FIX / "sounds.json",
        taps((1000, DOWN)),
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last["notes"] == "13"
    assert np.abs(x[FS // 20 : 950 * FS // 1000]).max() == 0, "silence from the click to the note"
    assert first_sound(x, 900, 1100) == pytest.approx(1000, abs=1000 / FS)
    assert first_sound(x, 1400, 1600) == pytest.approx(1500, abs=1000 / FS)
    # a voice of pt_synth.c is silence on the sample it starts on and rises over
    # its attack, half a millisecond for the block's: the cue is there within that
    assert first_sound(x, 1990, 2010, floor=0.05) == pytest.approx(2000, abs=500 / 1000), "the cue"
    assert first_sound(x, 2550, 2700) == pytest.approx(2640, abs=1000 / FS), "the soft miss"
    hit = np.abs(x[16000:16960]).max()
    soft = np.abs(x[42240:43200]).max()
    assert hit > 0.4 and soft == pytest.approx(hit / 3, rel=0.01), (hit, soft)


def test_the_count_in_is_one_click_a_beat_and_the_first_of_a_bar_is_accented(host, tmp_path):
    rc, x, _ = play(host, tmp_path, FIX / "echo.json", "")
    starts, loud = clicks(x[: 1900 * FS // 1000])
    assert rc == 0 and len(starts) == 4
    # a voice is silence on the sample it starts on: each click is heard from the
    # sample after its beat
    assert list(starts) == [k * BEAT * FS // 1000 + 1 for k in range(4)], starts
    assert loud[0] > 1.3 * loud[1:].max(), loud


# ---- runs that wait in real time ----


def test_the_pacer_keeps_the_engine_pace_seconds_ahead_of_the_speaker(host, tmp_path):
    """1.75 s of sound with pace 0.2 take 1.55 s to write, and no less."""
    started = time.monotonic()
    rc, raw = run(
        host,
        "run",
        f"score={FIX / 'quick.json'}",
        f"events={write_events(tmp_path, '')}",
        "latency=0",
        "pace=0.2",
    )
    took = time.monotonic() - started
    assert rc == 0 and len(raw) == int(1.75 * FS) * 2
    assert 1.3 < took < 2.5, f"{took:.2f} s"


def test_in_real_time_the_verdicts_are_those_of_the_fast_run(host, tmp_path):
    """quick.json runs at 240 bpm: its notes are at 250, 500, 750 and 1000 ms."""
    pressed = taps(
        *[
            (250 + i * 250 + offset + 456 - 200, key)
            for i, (offset, key) in enumerate([(0, DOWN), (-50, UP), (130, DOWN)])
        ]
    )
    _, _, fast = play(host, tmp_path, FIX / "quick.json", pressed)
    state = tmp_path / "real.json"
    rc, raw = run(
        host,
        "run",
        f"score={FIX / 'quick.json'}",
        f"events={write_events(tmp_path, pressed, 'real-events.txt')}",
        f"o={state}",
    )
    real = json.loads(state.read_text())
    assert rc == 0 and len(raw) == int(1.75 * FS) * 2
    for key in (
        "notes",
        "perfect",
        "good",
        "miss",
        "early",
        "late",
        "score",
        "acc",
        "grade",
        "last",
    ):
        assert real[key] == fast[key], key
    assert real["notes"] == "1123", real


def test_sigterm_fades_out_and_ends_the_round_as_quit(host, tmp_path):
    state, out = tmp_path / "state.json", tmp_path / "out.pcm"
    with out.open("wb") as sink:
        round_ = subprocess.Popen(
            [
                host,
                "run",
                f"score={FIX / 'quick.json'}",
                f"events={write_events(tmp_path, '')}",
                f"o={state}",
            ],
            stdout=sink,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.45)
        round_.send_signal(signal.SIGTERM)
        assert round_.wait(timeout=5) == 0
    x = pcm(out.read_bytes())
    last = json.loads(state.read_text())
    assert last["ended"] == "quit" and (last["acc"], last["grade"]) == (0.0, "D")
    assert 0.6 < len(x) / FS < 0.9, (
        f"{len(x) / FS:.2f} s: 0.45 s written, 0.2 s of it ahead, a fade"
    )
    assert np.abs(x[-4:]).max() <= 8 / 32768, "it faded out"


def test_a_reader_that_went_away_ends_the_round_as_quit_with_its_last_state(host, tmp_path):
    """game-stop stops aplay first: the engine must not die of it."""
    state = tmp_path / "state.json"
    round_ = subprocess.Popen(
        [
            host,
            "run",
            f"score={FIX / 'quick.json'}",
            f"events={write_events(tmp_path, '')}",
            f"o={state}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.15)
    round_.stdout.close()
    assert round_.wait(timeout=5) == 0
    assert json.loads(state.read_text())["ended"] == "quit"


# ---- the calibration ----


def calib(host, tmp_path, presses, *args):
    state = tmp_path / "calib.json"
    rc, raw = run(
        host,
        "calib",
        "bpm=120",
        "seconds=2",
        "fast=1",
        f"events={write_events(tmp_path, taps(*presses), 'calib-events.txt')}",
        f"o={state}",
        *args,
    )
    return rc, pcm(raw), json.loads(state.read_text())


def test_the_calibration_measures_how_far_the_presses_are_from_the_beats(host, tmp_path):
    """Four beats at 120 bpm: the presses at 25, 35, 28 and 32 ms after them."""
    rc, x, last = calib(
        host,
        tmp_path,
        [(i * BEAT + d, DOWN) for i, d in enumerate((25, 35, 28, 32))],
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and last == {"ok": True, "done": True, "n": 4, "mean": 30.0, "sd": 3.8}
    starts, loud = clicks(x)
    assert len(starts) == 4 and list(starts) == [k * BEAT * FS // 1000 + 1 for k in range(4)]
    assert loud[0] > 1.3 * loud[1:].max(), "a bar accent on the first"
    assert len(x) == 2 * FS
    # with the defaults the engine is 200 ms ahead and the ear 456 ms behind:
    # a press 20 ms after a click heard at T comes at T + 456 - 200 + 20
    rc, _, last = calib(host, tmp_path, [(i * BEAT + 456 - 200 + 20, DOWN) for i in range(4)])
    assert rc == 0 and last["n"] == 4 and last["mean"] == pytest.approx(20, abs=0.1), last
    assert last["sd"] < 0.1
    rc, _, last = calib(host, tmp_path, [], "latency=0", "pace=0")
    assert rc == 0 and last == {"ok": True, "done": True, "n": 0, "mean": 0.0, "sd": 0.0}


# ---- the keys from the ADC: three samples in a row, and the bands ----


def samples(*readings):
    """An adc file from (ms, counts)."""
    return "".join(f"{ms} {counts}\n" for ms, counts in readings)


def adc_run(host, tmp_path, readings):
    """pair.json with the channel read every 5 ms as given: (exit code, the last state)."""
    state = tmp_path / "state.json"
    rc, raw = run(
        host,
        "run",
        f"score={FIX / 'pair.json'}",
        "fast=1",
        f"adc={write_events(tmp_path, samples(*readings), 'adc.txt')}",
        f"o={state}",
        "latency=0",
        "pace=0",
    )
    assert rc == 0 and len(raw) == 2 * FS * 2
    return json.loads(state.read_text())


def every_5_ms(band):
    """The channel idle from 0 to 995 ms, in the band from 500 to 510 ms."""
    return [(ms, band if 500 <= ms <= 510 else 1018) for ms in range(0, 1000, 5)]


def test_an_adc_press_is_dated_at_the_first_of_its_three_samples(host, tmp_path):
    """Three readings of 音量减 at 355, 360 and 365 ms are a press at 355 ms, 145 ms
    before the note at 500 ms: outside the window, so nothing. Dated at the third
    of them it would have been a good hit, as three readings from 360 ms are."""
    for first, notes in ((355, "33"), (360, "23")):
        readings = [(ms, 170 if first <= ms <= first + 10 else 1018) for ms in range(0, 1000, 5)]
        assert adc_run(host, tmp_path, readings)["notes"] == notes, first


def test_two_samples_in_a_row_do_not_make_a_press(host, tmp_path):
    readings = [(ms, 170 if ms in (500, 505) else 1018) for ms in range(0, 1000, 5)]
    assert adc_run(host, tmp_path, readings)["notes"] == "33"


def test_a_change_from_one_key_to_the_other_is_a_release_and_a_press(host, tmp_path):
    """音量减 from 500 ms, then 音量加 from 600 ms without a rest between: the second
    lands 100 ms after its note, a good hit."""
    readings = [
        (ms, 170 if 500 <= ms < 600 else 10 if 600 <= ms <= 700 else 1018)
        for ms in range(0, 1000, 5)
    ]
    last = adc_run(host, tmp_path, readings)
    assert last["notes"] == "12" and last["last"]["d"] == 100, last


def test_the_keys_as_a_finger_made_them_on_2026_12_19(host, tmp_path):
    """The pen's channel while tools/pen_key_watch.sh ran (docs/evidence/
    2026-12-19T1525-keywatch.log). Both notes of pair.json are at 500 ms, the
    first for 音量减 and the second for 音量加. A finger's 音量减 falls from 195 to
    165 and rises again through 400, 730, 877, 949 and 989: its own note and
    not the other key's. With the boundary at 171, 音量减's own voltage in counts,
    the fall read as the other key and only that one hit. A finger's 音量加 reads
    9, 10 and 11, then rises through 329, 680, 848, 934, 977 and 1000."""
    down = {
        500: 195,
        505: 180,
        510: 170,
        515: 168,
        520: 165,
        525: 195,
        530: 180,
        535: 170,
        540: 168,
        545: 165,
        550: 400,
        555: 730,
        560: 877,
        565: 949,
        570: 989,
    }
    up = {500: 9, 505: 10, 510: 11, 515: 329, 520: 680, 525: 848, 530: 934, 535: 977, 540: 1000}
    for held, notes in ((down, "13"), (up, "31")):
        readings = [(ms, held.get(ms, 1018)) for ms in range(0, 1000, 5)]
        last = adc_run(host, tmp_path, readings)
        assert last["notes"] == notes, (notes, last)


@pytest.mark.parametrize(
    ("counts", "notes"),
    [
        (10, "31"),  # to 90 is 音量加: a finger read it at 8 to 11
        (90, "31"),
        (91, "13"),  # to 262 is 音量减: a finger read it at 165 to 195
        (170, "13"),  # its own voltage in counts, once taken for the boundary
        (195, "13"),
        (262, "13"),
        (263, "33"),  # the home key, the menu key and ESC have no lane
        (458, "33"),
        (459, "33"),
        (653, "33"),
        (654, "33"),
        (884, "33"),
        (885, "33"),  # and above is no key
        (1023, "33"),
    ],
)
def test_the_bands_of_the_channel_name_the_keys(host, tmp_path, counts, notes):
    assert adc_run(host, tmp_path, every_5_ms(counts))["notes"] == notes


# ---- the pen build ----


def test_pengame_is_a_standalone_aarch64_executable_under_the_usb_limit():
    raw = ENGINE.read_bytes()
    said = subprocess.run(["file", str(ENGINE)], capture_output=True, text=True, check=True).stdout
    assert "ELF 64-bit LSB executable, ARM aarch64" in said, said
    assert "statically linked" in said, said
    e_type, e_machine, _, e_entry, phoff = struct.unpack_from("<HHIQQ", raw, 16)
    phnum = struct.unpack_from("<H", raw, 56)[0]
    assert e_type == 2 and e_machine == 183 and e_entry > 0x10000
    kinds = []
    for i in range(phnum):
        p_type, _, p_offset, p_vaddr, _, p_filesz, _, p_align = struct.unpack_from(
            "<IIQQQQQQ", raw, phoff + i * 56
        )
        kinds.append(p_type)
        if p_type == 1:
            assert p_vaddr >= 0x10000 and p_vaddr % 0x10000 == p_offset % 0x10000, (
                "maps on 64 KB pages"
            )
    assert kinds.count(1) >= 2 and 2 not in kinds and 3 not in kinds, (
        "static: no dynamic section, no interpreter"
    )
    assert len(raw) <= USB_LIMIT, f"{len(raw)} bytes is over what USB carries in one file"


@pytest.mark.skipif(
    not list((Path.home() / ".rustup").rglob("rust-lld")),
    reason="needs rust-lld, the linker the pen build uses",
)
def test_the_committed_engine_is_what_the_committed_sources_build(tmp_path):
    """build.sh from a copy of the sources it names gives the committed binary, byte for byte."""
    (tmp_path / "pentools").mkdir()
    (tmp_path / "pengame").mkdir()
    for source in PENT.iterdir():
        if source.name == "pt.h" or (source.name.startswith("pt_") and source.suffix == ".c"):
            (tmp_path / "pentools" / source.name).write_bytes(source.read_bytes())
    for source in SRC.iterdir():
        if source.suffix in (".c", ".h") or source.name == "build.sh":
            (tmp_path / "pengame" / source.name).write_bytes(source.read_bytes())
    built = subprocess.run(
        ["bash", str(tmp_path / "pengame" / "build.sh")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "ELF 64-bit LSB executable, ARM aarch64" in built.stdout
    assert (tmp_path / "pengame" / "pengame").read_bytes() == ENGINE.read_bytes()
