#!/usr/bin/env python3
"""Bake the scores of the rhythm games from melodies and rules.

The rules are docs/research/plays/games.md §3 and §6 to §8.

    uv run python scripts/bake_scores.py            # write pen-unified/games/scores/ and index.json
    uv run python scripts/bake_scores.py --check    # they are what this bakes

The pen has no room to compose, so every score is made here and never by hand
(§3). Nothing depends on the clock, on the machine or on Python's own random:
the ten originals and the four tracks come from a seeded xorshift32, so two
bakes write the same bytes.

1. 节奏大师 (lanes). Every melody of pen-unified/games/melodies/ whose id does not
   start with `line-`, and the ten originals this bake composes, each at three
   densities: 稀 the notes on the beats, 中 those and the halves, 密 every note.
   The notes the child does not play go on as backing, softer, so the song is
   whole at every density. A note's lane is its register: below the tune's
   median pitch is 音量减 (0), at or above it 音量加 (1). A bass note on the root
   of each bar (the melody's chords), a wood block on every beat and, at 密, a
   softer one on the halves. The tempo is slowed until no two notes of the tune
   come closer than 200 ms: two side keys and a child.
2. The ten originals: five 古风 in the major pentatonic with `pluck` over a
   `guitar` bass, five 电子 in the minor pentatonic with `sine` over `organ`. Each
   phrase is a two-bar motif that ends on the fifth and its answer, the same
   rhythm, ending on the tonic; the tune is the phrase, a contrasting one and
   the first again (32 beats: the phrase, then its motif with a second ending;
   64: phrase, second ending, contrast, phrase): a motif repeated and answered,
   never a run of random notes.
3. 节奏闯关 (echo). Four phrases of listen and answer. 切开: the demo cuts a
   backing of two bars and the child cuts at the same beats. 补第三拍: the demo
   gives two hits and the child lands the third at the same distance. 高低对唱:
   the demo sings high and low notes and the child answers with the same. 混合: a
   phrase of each, chained. Four levels of each play, denser and faster, and the
   five tiers of one song, a pattern of 32 beats that takes one play's next
   level at a time, EASY at 90 BPM and REMIX at 132.
4. 跳舞的线 (line). Four original melodies of one note a beat, each laid on a
   grid of 14 px cells by a seeded self-avoiding walk that turns where it can.
   The turns are the judged notes (lane 2, bits 1 and 4: the 咚 sounds when the
   turn is hit), a 咚 (bit 16 alone) at each landing, a 叮 (bit 16 alone) a beat
   before it, and `"crash":1`: the engine takes a cue as 16 alone.

The bake fails when a score or a melody breaks §3 or its own rules (`problems`,
`melody_problems`), over 512 events (what pentools' synth seq takes: the engine
may share its table) or over 48 KB. index.json lists every score in the order of
the menus with `id`, `name`, `kind`, `level`, `bpm`, `len`, `order`, and for the
line scores the stage's track as the page draws it: a cell a beat.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "pen-unified" / "games"
MELODIES = GAMES / "melodies"
SCORES = GAMES / "scores"
INDEX = GAMES / "index.json"
MAX_BYTES = 48 * 1024  # §3
MAX_EVENTS = 512
MIN_GAP_MS = 200  # two side keys and a child
COUNTIN = 4
SEED = 20261217

WAVES = ["sine", "organ", "string", "piano", "pluck", "guitar", "wood", "tanpura"]  # §3
W = {name: number for number, name in enumerate(WAVES)}
BASS = {"pluck": "guitar", "sine": "organ", "organ": "sine"}  # a lead's bass; else the piano's
JUDGED, DEMO, ON_HIT, SOFT, CUE = 1, 2, 4, 8, 16

DENSITIES = [
    ("easy", "稀", lambda t: t == int(t)),
    ("normal", "中", lambda t: 2 * t == int(2 * t)),
    ("hard", "密", lambda t: True),
]
BEAT, HALF = 84, 0.5  # the wood block: its pitch and its velocity

# The public-domain tunes in the order of §6; the originals follow them.
SONGS = [
    "twinkle",
    "ode",
    "molihua",
    "tigers",
    "birthday",
    "jingle",
    "newyear",
    "kangding",
    "newspaper",
    "findfriend",
    "painter",
    "dolldance",
    "tenindians",
    "londonbridge",
    "marylamb",
    "rowboat",
    "bluedanube",
    "skaters",
    "turkish",
    "fur-elise",
    "canon",
    "swanlake",
    "fourswans",
    "minuet",
    "lullaby",
    "auldlangsyne",
    "greensleeves",
    "santalucia",
    "korobeiniki",
    "patrol",
    "jeteveux",
    "hungarian",
    "march",
]

# The originals: id, name, family, length in beats, a number for the seed.
ORIGINALS = [
    ("yuexiaqiao", "月下桥", "gufeng", 48, 1),
    ("liuan", "柳岸闻莺", "gufeng", 48, 2),
    ("zhiyuan", "纸鸢", "gufeng", 64, 3),
    ("liuying", "小扇流萤", "gufeng", 32, 4),
    ("zhulinfeng", "竹林风", "gufeng", 48, 5),
    ("nihongyu", "霓虹雨", "dianzi", 32, 6),
    ("dianliuxing", "电流星", "dianzi", 48, 7),
    ("wuyekuaiche", "午夜快车", "dianzi", 48, 8),
    ("xiangsuye", "像素夜", "dianzi", 64, 9),
    ("hechengqi", "合成器之夏", "dianzi", 48, 10),
]
FAMILIES = {
    # the scale from the tonic, the tonic (MIDI), lead and bass waves, tempi, the
    # rhythms of a two-bar motif (durations that make 8 beats, a long note at the
    # end), the bass roots of its four chords, and how they follow each other.
    "gufeng": {
        "scale": [0, 2, 4, 7, 9],
        "tonic": 62,
        "lead": "pluck",
        "bass": "guitar",
        "bpm": [88, 92, 96],
        "rhythms": [
            [1, 1, 1, 1, 2, 2],
            [0.5, 0.5, 1, 1, 2, 1, 2],
            [1, 0.5, 0.5, 1, 1, 2, 2],
            [2, 1, 1, 0.5, 0.5, 1, 2],
            [1, 1, 2, 0.5, 0.5, 1, 1, 1],
        ],
        "roots": [62, 57, 59, 55],
        "progressions": [[0, 1, 2, 0], [0, 2, 1, 0], [0, 3, 1, 0], [2, 3, 0, 1]],
    },
    "dianzi": {
        "scale": [0, 3, 5, 7, 10],
        "tonic": 57,
        "lead": "sine",
        "bass": "organ",
        "bpm": [104, 112, 120],
        "rhythms": [
            [0.5, 0.5, 1, 0.5, 0.5, 1, 1, 2, 1],
            [1, 0.5, 0.5, 0.5, 0.5, 1, 2, 2],
            [0.5, 0.5, 0.5, 0.5, 1, 1, 2, 1, 1],
            [1, 1, 0.5, 0.5, 1, 0.5, 0.5, 2, 1],
        ],
        "roots": [57, 53, 55, 52],
        "progressions": [[0, 1, 2, 0], [0, 2, 1, 3], [0, 3, 2, 1], [0, 1, 3, 2]],
    },
}
TONIC, THIRD, FIFTH = 0, 2, 3  # scale degrees a phrase may end on
LOW, HIGH = 60, 90  # C4 to F#6: what the pen's small speaker sounds

# 节奏闯关. A phrase is 8 beats. Where the cuts fall at each level of 切开; the
# pairs of 补第三拍 (where the first hit is, how far the second is); the notes of
# 高低对唱 (beat, lane, MIDI), high above 71 and low under it.
CUT, HIT, LAND = 93, 88, 79  # the block that cuts, the two hits, the third one
CHOPS = [
    [0, 1, 2, 3, 4, 5, 6, 7],
    [0, 1, 1.5, 2, 3, 3.5, 4, 5, 5.5, 6, 7, 7.5],
    [0, 1.5, 3, 4, 5.5, 7],
    [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5],
]
TRIOS = [
    [(0, 1), (5, 1)],
    [(0, 0.5), (2, 0.5), (4, 0.5), (6, 0.5)],
    [(0, 1 / 3), (2, 2 / 3), (4, 1 / 3), (6, 2 / 3)],
    [(2.5, 0.5), (6.5, 0.5)],
]
CHOIRS = [
    [
        (0, 1, 79),
        (1, 1, 76),
        (2, 0, 69),
        (3, 1, 76),
        (4, 0, 67),
        (5, 0, 69),
        (6, 1, 79),
        (7, 1, 76),
    ],
    [
        (0, 1, 76),
        (0.5, 1, 79),
        (1, 1, 81),
        (2, 0, 69),
        (2.5, 0, 67),
        (3, 0, 69),
        (4, 1, 81),
        (4.5, 1, 79),
        (5, 1, 76),
        (6, 0, 69),
        (6.5, 0, 67),
        (7, 0, 64),
    ],
    [
        (0, 0, 64),
        (0.5, 0, 67),
        (1, 0, 69),
        (1.5, 0, 71),
        (2, 1, 74),
        (2.5, 1, 76),
        (4, 1, 79),
        (4.5, 1, 76),
        (5, 1, 74),
        (5.5, 0, 71),
        (6, 0, 69),
        (6.5, 0, 67),
    ],
    [
        (0, 0, 64),
        (1, 0, 67),
        (2, 0, 69),
        (2.5, 0, 71),
        (3, 1, 74),
        (4, 1, 76),
        (5, 1, 79),
        (5.5, 1, 81),
        (6, 1, 83),
        (7, 1, 86),
        (8, 1, 86),
        (8.5, 1, 83),
        (9, 1, 81),
        (10, 1, 79),
        (10.5, 1, 76),
        (11, 1, 74),
        (12, 0, 71),
        (13, 0, 69),
        (13.5, 0, 67),
        (14, 0, 64),
        (15, 0, 64),
    ],
]
# 混合: a phrase with all three in it (the cuts, the pair, then the notes), each at
# the level's density, and no two of the child's notes on one beat.
MIXES = {
    1: ([0], (1, 1), [(4, 0, 67), (5, 1, 76), (6, 0, 69), (7, 1, 76)]),
    2: ([0, 3, 7], (1, 0.5), [(4, 1, 76), (4.5, 1, 79), (5, 0, 69), (6, 0, 67), (6.5, 0, 69)]),
    3: (
        [0, 1.5, 3],
        (2, 1 / 3),
        [(4, 1, 79), (4.5, 1, 76), (5, 1, 74), (5.5, 0, 71), (6, 0, 69), (7, 0, 64)],
    ),
    4: (
        [0, 0.5, 1, 3, 3.5, 7],
        (1.5, 0.5),
        [(4, 1, 76), (4.5, 1, 79), (5, 1, 81), (6, 0, 69), (6.5, 0, 67)],
    ),
}
LEVELS = {
    # a play: its name, the tempi of its four levels, how long its phrase is at each
    "chop": ("切开", [96, 100, 104, 120], [8, 8, 8, 8]),
    "trio": ("补第三拍", [96, 100, 104, 112], [8, 8, 8, 8]),
    "choir": ("高低对唱", [92, 100, 104, 108], [8, 8, 8, 16]),
    "remix": ("混合", [96, 108, 120, 132], [8, 8, 8, 8]),
}
NUMERALS = ["一", "二", "三", "四"]
# The five tiers of one song: the tier, its name, the densities of 切开, 补第三拍,
# 高低对唱 and 混合, the tempo. Each tier takes one play's next level.
TIERS = [
    ("easy", "入门", (1, 1, 1, 1), 90),
    ("chop", "切开", (2, 1, 1, 1), 100),
    ("trio", "补拍", (2, 2, 1, 1), 110),
    ("choir", "对唱", (2, 2, 2, 1), 120),
    ("remix", "混合", (4, 4, 3, 4), 132),
]

# 跳舞的线: the four stages (id, name, tempo) and their three speeds.
STAGES = [
    ("starlight", "星夜", 100),
    ("dunes", "沙丘", 96),
    ("sea", "海浪", 104),
    ("neon", "霓虹", 120),
]
SPEEDS = [("easy", "慢", 0.84), ("normal", "中", 1.0), ("hard", "快", 1.2)]
COLS, ROWS, CELL = 22, 9, 14  # the track's grid: 308 by 126 px under the header
DING, DONG = 93, 57  # the 叮 before a turn, the 咚 of landing
LEG = [3, 4, 5, 6, 7]  # how far the line may run between two turns, in beats


class Rng:
    """xorshift32: the same numbers on every Python and every machine."""

    def __init__(self, seed: int):
        self.s = (seed ^ 0x9E3779B9) & 0xFFFFFFFF or 1

    def next(self) -> int:
        x = self.s
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.s = x
        return x

    def below(self, n: int) -> int:
        return self.next() % n

    def pick(self, xs: list):
        return xs[self.below(len(xs))]


def num(x: float):
    """A beat or a velocity as the score writes it: an integer when it is one."""
    r = round(x, 6)
    return int(r) if r == int(r) else r


def note(t, d, lane, midi, vel, wave, bits) -> list:
    return [num(t), num(d), lane, midi, num(vel), W[wave], bits]


def make_score(id_, kind, name, bpm, notes, phases, length, bpb=4, **extra) -> dict:
    notes.sort(key=lambda n: (n[0], 0 if n[6] & JUDGED else 1, n[3]))
    score = {
        "v": 1,
        "id": id_,
        "kind": kind,
        "name": name,
        "bpm": bpm,
        "bpb": bpb,
        "countin": COUNTIN,
        "len": length,
        "notes": notes,
        "phases": [[0, "countin"], *phases, [COUNTIN + length, "done"]],
        **extra,
    }
    bad = problems(score)
    if bad:
        raise SystemExit(f"FAIL {id_}: " + "; ".join(bad[:4]))
    return score


# Melodies.


def melody_problems(melody: dict, id_: str) -> list[str]:
    """What is wrong with a melody against §6 and the bake's own rules."""
    bad = [
        f"no {key}"
        for key in ("id", "name", "source", "bpm", "style", "melody", "chords")
        if key not in melody
    ]
    if bad:
        return bad
    if melody["id"] != id_ or not re.fullmatch(r"[a-z0-9-]{1,40}", id_):
        bad.append("the id is not the file's name")
    if not melody["name"]:
        bad.append("no name")
    if melody["style"] not in W:
        bad.append(f"style {melody['style']} is not a wave")
    if not isinstance(melody["bpm"], int) or not 40 <= melody["bpm"] <= 240:
        bad.append("bpm")
    notes = melody["melody"]
    if not notes:
        return [*bad, "no notes"]
    end = 0
    for n in notes:
        if len(n) != 3 or not (
            n[0] >= 0 and n[1] > 0 and isinstance(n[2], int) and 24 <= n[2] <= 96
        ):
            bad.append(f"a note {n}")
        end = max(end, n[0] + n[1])
    if notes != sorted(notes, key=lambda n: n[0]):
        bad.append("not in time order")
    if notes[0][0] > 1:
        bad.append("the tune does not start in its first beat")
    if any(b[0] < a[0] + a[1] - 1e-6 for a, b in zip(notes, notes[1:], strict=False)):
        bad.append("two notes at once")
    last = 0
    for c in melody["chords"]:
        if len(c) != 3 or not (
            c[0] >= last and c[1] > 0 and isinstance(c[2], int) and 36 <= c[2] <= 64
        ):
            bad.append(f"a chord {c}")
        last = c[0] + c[1]
    if not melody["chords"] or last < end - 1e-6:
        bad.append("the chords do not cover the tune")
    if not melody["source"].startswith(("public-domain", "original", "from memory")):
        bad.append(f"source {melody['source']!r}")
    return bad


def load_melodies() -> tuple[list[dict], list[str]]:
    """The melody files in the order of SONGS, and the songs of §6 without a file."""
    found = {}
    for path in sorted(MELODIES.glob("*.json")):
        melody = json.loads(path.read_text(encoding="utf-8"))
        bad = melody_problems(melody, path.stem)
        if bad:
            raise SystemExit(f"FAIL {path.name}: " + "; ".join(bad))
        found[path.stem] = melody
    order = [id_ for id_ in SONGS if id_ in found]
    order += sorted(id_ for id_ in found if id_ not in SONGS)
    return [found[id_] for id_ in order], [id_ for id_ in SONGS if id_ not in found]


def length_of(melody: dict) -> int:
    return int(-(-max(t + d for t, d, _ in melody["melody"]) // 1))


def pitch(family: dict, degree: int) -> int:
    scale = family["scale"]
    return family["tonic"] + 12 * (degree // len(scale)) + scale[degree % len(scale)]


def contour(rng: Rng, family: dict, count: int, last: int) -> list[int]:
    """`count` scale degrees: a line that climbs to about its middle and comes
    down, by a degree and now and then two, kept within two degrees under its
    last note and an octave and a third over it, moved so that its last note is
    `last` (or its octave) inside what the pen's speaker sounds."""
    width = len(family["scale"])
    degrees = [0]
    for k in range(1, count):
        up = k <= count / 2 and rng.below(4) != 0
        degrees.append(degrees[-1] + (2 if rng.below(8) == 0 else 1) * (1 if up else -1))
    degrees = [max(degrees[-1] - 2, min(degrees[-1] + 6, d)) for d in degrees]
    shift = last - degrees[-1]
    while pitch(family, min(degrees) + shift) < LOW:
        shift += width
    while pitch(family, max(degrees) + shift) > HIGH:
        shift -= width
    return [d + shift for d in degrees]


def motif(rng: Rng, family: dict, at: float, rhythm: list, last: int) -> tuple[list, float]:
    """A two-bar motif from beat `at`: its notes, and the beat after it."""
    notes, t = [], at
    for d, degree in zip(rhythm, contour(rng, family, len(rhythm), last), strict=True):
        notes.append([num(t), num(d), pitch(family, degree)])
        t += d
    return notes, t


def phrase(rng: Rng, family: dict, at: float, rhythm: list, last: int) -> tuple[list, list]:
    """A motif and its answer (the same rhythm, another line, another end): the
    two halves of the phrase."""
    head, end = motif(rng, family, at, rhythm, last)
    tail, _ = motif(rng, family, end, rhythm, TONIC)
    return head, tail


def original(id_: str, name: str, family_name: str, beats: int, number: int) -> dict:
    """An original tune of 32, 48 or 64 beats: see the module's step 2."""
    rng = Rng(SEED + number)
    family = FAMILIES[family_name]
    rhythm_a = rng.pick(family["rhythms"])
    rhythm_b = rng.pick(family["rhythms"][1:] or [rhythm_a])
    head, answer = phrase(rng, family, 0, rhythm_a, FIFTH)
    second, _ = motif(rng, family, 8, rhythm_a, TONIC)
    contrast, contrast_answer = phrase(rng, family, 0, rhythm_b, THIRD)
    # A phrase a motif and its answer; A again is the same notes, A with a second
    # ending is its motif and a new answer. 32 beats A A', 48 A B A, 64 A A' B A.
    a, a2, b = head + answer, head + second, contrast + contrast_answer
    form = {32: [a, a2], 48: [a, b, a], 64: [a, a2, b, a]}[beats]
    melody = [[num(n[0] + 16 * k), n[1], n[2]] for k, half in enumerate(form) for n in half]
    bars = beats // 4
    progression = rng.pick(family["progressions"])
    chords = [
        [bar * 4, 4, family["roots"][0 if bar == bars - 1 else progression[bar % 4]]]
        for bar in range(bars)
    ]
    return {
        "id": id_,
        "name": name,
        "source": f"original (this bake's seeded generator, xorshift32 seed {SEED + number})",
        "bpm": family["bpm"][number % 3],
        "style": family["lead"],
        "melody": melody,
        "chords": chords,
        "bpb": 4,
    }


# 1. 节奏大师.


def median_pitch(notes: list) -> int:
    pitches = sorted(m for _, _, m in notes)
    return pitches[(len(pitches) - 1) // 2]


def lanes(melody: dict) -> list[dict]:
    """The three densities of one tune."""
    notes = melody["melody"]
    median = median_pitch(notes)
    length = length_of(melody)
    wave, bass = melody["style"], BASS.get(melody["style"], "piano")
    gap = min(b[0] - a[0] for a, b in zip(notes, notes[1:], strict=False))
    bpm = min(melody["bpm"], int(60000 / MIN_GAP_MS * gap))
    scores = []
    for level, _, take in DENSITIES:
        out = []
        for t, d, m in notes:
            lane = 0 if m < median else 1
            if take(t):
                out.append(note(t, d, lane, m, 0.9, wave, JUDGED | ON_HIT | SOFT))
            else:
                out.append(note(t, d, lane, m, 0.5, wave, 0))
        for beat in range(length):
            out.append(note(beat, 0.25, 2, BEAT, HALF, "wood", 0))
            if level == "hard":
                out.append(note(beat + 0.5, 0.25, 2, BEAT, HALF * 0.45, "wood", 0))
        for t, beats, root in melody["chords"]:
            if t < length:  # a chord may start where the tune is already over
                out.append(note(t, min(beats, length - t), 2, root, 0.6, bass, 0))
        scores.append(
            make_score(
                f"lanes-{melody['id']}-{level}",
                "lanes",
                melody["name"],
                bpm,
                out,
                [[COUNTIN, "play"]],
                length,
                melody.get("bpb", 4),
            )
        )
    return scores


# 3. 节奏闯关.


def echo_backing(length: int) -> list:
    out = [note(beat, 0.25, 2, BEAT, 0.4, "wood", 0) for beat in range(length)]
    out += [
        note(bar * 4, 4, 2, 48 if bar % 2 == 0 else 55, 0.5, "piano", 0)
        for bar in range(length // 4)
    ]
    return out


def part(play: str, level: int, at: float, demo: bool) -> list:
    """One phrase of a play from beat `at`: the demo's notes (bit 2), or the
    child's (bit 4: they sound when hit) with the guide hits as backing."""
    bits = DEMO if demo else JUDGED | ON_HIT
    guide = DEMO if demo else 0
    out = []
    if play == "chop":
        out = [note(at + t, 0.25, 2, CUT, 0.9, "wood", bits) for t in CHOPS[level - 1]]
    elif play == "trio":
        for start, gap in TRIOS[level - 1]:
            out += [
                note(at + start, 0.25, 2, HIT, 0.9, "wood", guide),
                note(at + start + gap, 0.25, 2, HIT, 0.9, "wood", guide),
                note(at + start + 2 * gap, 0.5, 2, LAND, 1.0, "wood", bits),
            ]
    elif play == "choir":
        out = [note(at + t, 0.5, lane, m, 0.9, "string", bits) for t, lane, m in CHOIRS[level - 1]]
    else:
        cuts, (start, gap), sung = MIXES[level]
        out = [note(at + t, 0.25, 2, CUT, 0.9, "wood", bits) for t in cuts]
        out += [
            note(at + start, 0.25, 2, HIT, 0.9, "wood", guide),
            note(at + start + gap, 0.25, 2, HIT, 0.9, "wood", guide),
            note(at + start + 2 * gap, 0.5, 2, LAND, 1.0, "wood", bits),
        ]
        out += [note(at + t, 0.5, lane, m, 0.9, "string", bits) for t, lane, m in sung]
    return out


def echo_level(play: str, level: int) -> dict:
    """A level of one play: four phrases of listen and answer."""
    name, tempi, spans = LEVELS[play]
    span = spans[level - 1]
    notes, phases = [], []
    for which in range(4):
        start = which * 2 * span
        notes += part(play, level, start, demo=True) + part(play, level, start + span, demo=False)
        phases += [[COUNTIN + start, "listen"], [COUNTIN + start + span, "answer"]]
    notes += echo_backing(8 * span)
    return make_score(
        f"copycat-{play}-{level}",
        "echo",
        f"{name} {NUMERALS[level - 1]}",
        tempi[level - 1],
        notes,
        phases,
        8 * span,
    )


def echo_tier(tier: str, zh: str, densities: tuple, bpm: int) -> dict:
    """One tier of the song: a pattern of 32 beats, a phrase of each play,
    heard whole (listen) and answered whole (answer)."""
    notes = echo_backing(64)
    for at, (play, level) in zip(
        (0, 8, 16, 24), zip(("chop", "trio", "choir", "remix"), densities, strict=True), strict=True
    ):
        notes += part(play, level, at, demo=True) + part(play, level, 32 + at, demo=False)
    return make_score(
        f"copycat-song-{tier}",
        "echo",
        f"一首歌 {zh}",
        bpm,
        notes,
        [[COUNTIN, "listen"], [COUNTIN + 32, "answer"]],
        64,
    )


# 4. 跳舞的线.


def walk(rng: Rng, beats: int) -> list | None:
    """The cells of the track, one a beat: straight on for a leg of three to
    seven cells, then a turn, never through a cell it has been in. A
    self-avoiding walk from the middle of the left edge, east, that backtracks
    when no leg can be laid; None when no way through was found."""
    nodes = 0

    def ahead(cells: list, heading: tuple, length: int) -> list:
        """The next `length` cells in that direction, or [] when one is off the
        grid or already in the walk."""
        line, x, y = [], cells[-1][0] + heading[0], cells[-1][1] + heading[1]
        for _ in range(length):
            if not (0 <= x < COLS and 0 <= y < ROWS) or [x, y] in cells:
                return []
            line.append([x, y])
            x, y = x + heading[0], y + heading[1]
        return line

    def lay(cells: list, heading: tuple) -> list | None:
        nonlocal nodes
        nodes += 1
        if nodes > 100_000:
            return None
        left = beats - len(cells)
        lengths = [LEG[k] for k in range(len(LEG)) if LEG[k] <= left]
        for _ in range(len(lengths)):
            lengths.append(lengths.pop(rng.below(len(lengths))))
        lengths.append(left)  # the last leg may be shorter than the others
        ways = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        for _ in range(4):
            ways.append(ways.pop(rng.below(len(ways))))
        ways = [way for way in ways if way != heading and way != (-heading[0], -heading[1])]
        for length in lengths:
            line = ahead(cells, heading, length)
            if not line:
                continue
            if len(line) == left:
                return cells + line
            for way in ways:
                found = lay(cells + line, way)
                if found:
                    return found
        return None

    return lay([[0, ROWS // 2]], (1, 0))


def turns_of(cells: list) -> list[int]:
    """The beats at which the track turns: a cell entered one way and left another."""
    turns = []
    for k in range(1, len(cells) - 1):
        if (cells[k][0] - cells[k - 1][0], cells[k][1] - cells[k - 1][1]) != (
            cells[k + 1][0] - cells[k][0],
            cells[k + 1][1] - cells[k][1],
        ):
            turns.append(k)
    return turns


def line_stage(melody: dict, level: str, zh: str, scale: float) -> tuple[dict, dict]:
    """One speed of one stage: its score, and what the index says of it."""
    beats = length_of(melody)
    rng = Rng(SEED * 7 + sum(map(ord, melody["id"])))
    cells = walk(rng, beats)
    while cells is None:
        rng.next()
        cells = walk(rng, beats)
    turns = turns_of(cells)
    notes = [note(t, 1, 2, m, 0.8, melody["style"], 0) for t, _, m in melody["melody"]]
    for t in turns:
        notes.append(note(t - 1, 0.25, 2, DING, 0.8, "wood", CUE))
        notes.append(note(t, 0.5, 2, DONG, 1.0, "wood", CUE))
        notes.append(note(t, 0.25, 2, DONG, 0.8, "wood", JUDGED | ON_HIT))
    score = make_score(
        f"{melody['id']}-{level}",  # the melody's id already starts with line-
        "line",
        melody["name"],
        round(melody["bpm"] * scale),
        notes,
        [[COUNTIN, "play"]],
        beats,
        melody.get("bpb", 4),
        crash=1,
    )
    track = {"cell": CELL, "cols": COLS, "rows": ROWS, "cells": cells}
    return score, {"track": track}


# The whole bake.


def bake() -> dict[Path, str]:
    """Every file this bake writes, with its text: the scores, then the index."""
    files_melodies, missing = load_melodies()
    tunes = [m for m in files_melodies if not m["id"].startswith("line-")]
    tunes += [original(*spec) for spec in ORIGINALS]
    lines = [m for m in files_melodies if m["id"].startswith("line-")]
    stage_order = [stage for stage, _, _ in STAGES]
    lines.sort(key=lambda m: stage_order.index(m["id"].removeprefix("line-")))
    zh = {level: name for level, name, _ in DENSITIES}
    scores: list[tuple[dict, dict]] = []
    for melody in tunes:
        for score in lanes(melody):
            level = score["id"].rsplit("-", 1)[1]
            scores.append((score, {"level": level, "zh": zh[level], "melody": melody["id"]}))
    for play in LEVELS:
        scores += [
            (
                echo_level(play, level),
                {"level": str(level), "zh": NUMERALS[level - 1], "melody": ""},
            )
            for level in (1, 2, 3, 4)
        ]
    for tier, tier_zh, densities, bpm in TIERS:
        scores.append(
            (echo_tier(tier, tier_zh, densities, bpm), {"level": tier, "zh": tier_zh, "melody": ""})
        )
    for melody in lines:
        for level, speed_zh, scale in SPEEDS:
            score, more = line_stage(melody, level, speed_zh, scale)
            scores.append((score, {"level": level, "zh": speed_zh, "melody": melody["id"], **more}))
    files, index = {}, []
    for order, (score, more) in enumerate(scores):
        text = json.dumps(score, ensure_ascii=False, separators=(",", ":")) + "\n"
        if len(text.encode()) > MAX_BYTES:
            raise SystemExit(f"FAIL {score['id']}: {len(text.encode())} bytes is over {MAX_BYTES}")
        files[SCORES / f"{score['id']}.json"] = text
        index.append(
            {
                "id": score["id"],
                "name": score["name"],
                "kind": score["kind"],
                "bpm": score["bpm"],
                "len": score["len"],
                "order": order,
                **more,
            }
        )
    files[INDEX] = json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(files[INDEX].encode()) > MAX_BYTES:
        raise SystemExit(f"FAIL {INDEX} is over {MAX_BYTES} bytes")
    if missing:
        print("note: no melody yet for " + ", ".join(missing), file=sys.stderr)
    return files


def problems(score: dict) -> list[str]:
    """What is wrong with a score against §3 and the bake's own rules; [] when it is sound."""
    bad = []
    wanted = {"v", "id", "kind", "name", "bpm", "bpb", "countin", "len", "notes", "phases"}
    kind = score.get("kind")
    if kind == "line":
        wanted |= {"crash"}
    if set(score) != wanted:
        bad.append(f"keys {sorted(set(score) ^ wanted)}")
    if score.get("v") != 1 or not re.fullmatch(r"[a-z0-9-]{1,40}", str(score.get("id"))):
        bad.append("v or id")
    if kind not in ("lanes", "echo", "line"):
        bad.append(f"kind {kind}")
    if not score.get("name"):
        bad.append("no name")
    bpm, bpb, countin, length = (score.get(k) for k in ("bpm", "bpb", "countin", "len"))
    if not (isinstance(bpm, int) and 40 <= bpm <= 240 and isinstance(bpb, int) and 2 <= bpb <= 6):
        bad.append("bpm or bpb")
    if not (isinstance(countin, int) and countin >= 1 and isinstance(length, int) and length >= 1):
        bad.append("countin or len")
    phases = score.get("phases")
    if bad or not phases or phases[0] != [0, "countin"] or phases[-1] != [countin + length, "done"]:
        return [*bad, "phases"]
    middle = phases[1:-1]
    if kind == "echo":
        if [name for _, name in middle] != ["listen", "answer"] * (len(middle) // 2) or len(
            middle
        ) % 2:
            bad.append("listen and answer do not alternate")
    elif middle != [[countin, "play"]] or kind is None:
        bad.append("play")
    if any(b[0] <= a[0] for a, b in zip(phases, phases[1:], strict=False)):
        bad.append("phases out of order")
    if bad:
        return bad
    judged = []
    for n in score["notes"]:
        if len(n) != 7:
            bad.append(f"a note {n}")
            continue
        t, d, lane, m, v, w, f = n
        if not (0 <= t < length and d > 0 and t + d <= length + 1e-6 and lane in (0, 1, 2)):
            bad.append(f"when or where {n}")
        if not (
            isinstance(m, int)
            and 0 <= m <= 127
            and 0 <= v <= 1
            and w in range(len(WAVES))
            and 0 <= f < 32
        ):
            bad.append(f"what it sounds like {n}")
        # as the engine reads them (pg_score.c, flags_ok): a cue is 16 alone,
        # bit 8 is said of a note that sounds when hit
        if f & CUE and f != CUE:
            bad.append(f"a cue is 16 alone {n}")
        if f & SOFT and not f & ON_HIT:
            bad.append(f"bit 8 without bit 4 {n}")
        if f & JUDGED and f & DEMO:
            bad.append(f"judged and demo {n}")
        # a note's t counts from the first beat after the count-in, a phase from the
        # first click (§3)
        heard = [
            p[1] for p, q in zip(phases, phases[1:], strict=False) if p[0] <= t + countin < q[0]
        ]
        if f & JUDGED and kind == "echo" and "answer" not in heard:
            bad.append(f"a judged note outside an answer {n}")
        if f & DEMO and kind == "echo" and "listen" not in heard:
            bad.append(f"a demo note outside a listen {n}")
        if f & JUDGED:
            judged.append(t)
    if not judged:
        bad.append("no judged note")
    if len(set(judged)) != len(judged):
        bad.append("two judged notes at one beat")
    if score["notes"] != sorted(score["notes"], key=lambda n: n[0]):
        bad.append("not in time order")
    if len(score["notes"]) > MAX_EVENTS:
        bad.append(f"{len(score['notes'])} events")
    if kind == "line":
        cues = {n[0] for n in score["notes"] if n[6] == CUE}
        turns = [n for n in score["notes"] if n[6] & JUDGED]
        if score.get("crash") != 1 or any(t - 1 not in cues or t not in cues for t in judged):
            bad.append("a line score crashes, with a ding before every turn and a dong at it")
        if any(n[6] != JUDGED | ON_HIT or n[2] != 2 for n in turns):
            bad.append("a turn is judged in either lane and sounds when hit")
    return bad


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail unless the files are what this bakes"
    )
    args = parser.parse_args()
    files = bake()
    stale = (
        sorted(p.name for p in SCORES.glob("*.json") if p not in files) if SCORES.is_dir() else []
    )
    if stale:
        print(
            f"FAIL {SCORES} holds what this bake does not write: {', '.join(stale)}",
            file=sys.stderr,
        )
        return 1
    if args.check:
        for path, text in files.items():
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                print(f"FAIL {path} is not what this bakes", file=sys.stderr)
                return 1
        return 0
    SCORES.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    scores = [p for p in files if p.parent == SCORES]
    print(
        f"{len(scores)} scores under {SCORES}, {INDEX.name} {len(files[INDEX].encode())} bytes, "
        f"the largest {max(p.stat().st_size for p in scores)} bytes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
