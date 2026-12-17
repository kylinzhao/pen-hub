"""What `scripts/bake_scores.py` bakes, against games.md §3, §6 to §8 and §12.

The pen has no room to compose and the engine is built elsewhere, so what is
checked here is the files themselves: every score valid against §3 and under
48 KB, the same bytes on every bake, the index and the scores in step, the ten
originals tunes and not runs of notes, the sixteen levels and five tiers of
节奏闯关 with the shape §7 gives them.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
GAMES = UNIFIED / "games"
SCORES = GAMES / "scores"
INDEX = GAMES / "index.json"
MAX_BYTES = 48 * 1024
JUDGED, DEMO, ON_HIT, SOFT, CUE = 1, 2, 4, 8, 16


def bake_module():
    """scripts/bake_scores.py as a module, as the tests read its rules from it."""
    spec = importlib.util.spec_from_file_location(
        "bake_scores", ROOT / "scripts" / "bake_scores.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bake():
    return bake_module()


@pytest.fixture(scope="module")
def index() -> list[dict]:
    return json.loads(INDEX.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scores() -> dict[str, dict]:
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(SCORES.glob("*.json"))
    }


def judged(score: dict) -> list:
    return [n for n in score["notes"] if n[6] & JUDGED]


def demos(score: dict) -> list:
    return [n for n in score["notes"] if n[6] & DEMO]


def tune_of(score_id: str) -> str:
    """The melody a lanes score was baked from."""
    return score_id.removeprefix("lanes-").rsplit("-", 1)[0]


# The files.


def test_the_committed_files_are_what_the_bake_bakes_and_two_bakes_agree(bake):
    files = bake.bake()

    assert set(files) == {INDEX} | {SCORES / f"{p.stem}.json" for p in SCORES.glob("*.json")}
    for path, text in files.items():
        assert path.read_text(encoding="utf-8") == text, path.name
    again = bake.bake()
    assert {p.name: t for p, t in again.items()} == {p.name: t for p, t in files.items()}


def test_the_bake_says_so_when_a_file_is_not_what_it_bakes(bake):
    """--check is what a reviewer runs; it must fail on one changed byte."""
    import subprocess
    import sys

    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "bake_scores.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    path = next(iter(sorted(SCORES.glob("*.json"))))
    keep = path.read_bytes()
    try:
        path.write_bytes(keep.replace(b'"v":1', b'"v":2', 1))
        run = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "bake_scores.py"), "--check"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert run.returncode == 1 and "is not what this bakes" in run.stderr
    finally:
        path.write_bytes(keep)


def test_every_score_is_valid_against_section_3_and_small(bake, scores):
    assert len(scores) >= 51
    for id_, score in scores.items():
        assert bake.problems(score) == [], id_
        assert id_ == score["id"] and re.fullmatch(r"[a-z0-9-]{1,40}", id_)
        raw = (SCORES / f"{id_}.json").read_bytes()
        assert len(raw) <= MAX_BYTES and raw.count(b"\n") == 1, id_
        assert b", " not in raw and b'": ' not in raw, f"{id_}: one line, no spaces"


def test_the_index_names_every_score_once_in_the_order_of_the_menus(index, scores):
    assert [entry["order"] for entry in index] == list(range(len(index)))
    assert sorted(entry["id"] for entry in index) == sorted(scores)
    for entry in index:
        score = scores[entry["id"]]
        assert set(entry) >= {"id", "name", "kind", "level", "bpm", "len", "order"}
        assert (entry["kind"], entry["bpm"], entry["len"], entry["name"]) == (
            score["kind"],
            score["bpm"],
            score["len"],
            score["name"],
        )
    kinds = [entry["kind"] for entry in index]
    assert kinds == sorted(kinds, key=lambda kind: {"lanes": 0, "echo": 1, "line": 2}[kind]), (
        "the songs, then 节奏闯关, then 跳舞的线"
    )


# 1. 节奏大师.


def melodies_of(bake) -> dict[str, dict]:
    found = {m["id"]: m for m in bake.load_melodies()[0]}
    found.update({spec[0]: bake.original(*spec) for spec in bake.ORIGINALS})
    return found


def test_every_tune_comes_at_three_densities_and_the_notes_nest(bake, scores):
    tunes = melodies_of(bake)
    by_tune: dict[str, dict[str, dict]] = {}
    for id_, score in scores.items():
        if score["kind"] == "lanes":
            melody_id, level = tune_of(id_), id_.rsplit("-", 1)[1]
            by_tune.setdefault(melody_id, {})[level] = score
    assert len(by_tune) >= 10
    for melody_id, levels in by_tune.items():
        assert sorted(levels) == ["easy", "hard", "normal"], melody_id
        melody = tunes[melody_id]
        notes = melody["melody"]
        taken = {level: [n[:2] for n in judged(score)] for level, score in levels.items()}
        # 稀 the notes on the beats, 中 those and the halves, 密 every note.
        assert taken["easy"] == [[t, d] for t, d, _ in notes if t == int(t)], melody_id
        assert taken["normal"] == [[t, d] for t, d, _ in notes if 2 * t == int(2 * t)], melody_id
        assert taken["hard"] == [[t, d] for t, d, _ in notes], melody_id
        assert len(taken["easy"]) >= 4
        assert len(taken["easy"]) <= len(taken["normal"]) <= len(taken["hard"])
        # the notes the child does not play go on as backing, softer
        played = {(n[0], n[3]) for n in judged(levels["normal"])}
        quiet = [
            n
            for n in levels["normal"]["notes"]
            if n[6] == 0 and n[4] == 0.5 and n[5] != bake.W["wood"]
        ]
        assert {(n[0], n[3]) for n in quiet} == {(t, m) for t, _, m in notes} - played
        assert {s["name"] for s in levels.values()} == {melody["name"]}


def test_a_note_s_lane_is_its_register_in_the_tune(bake, scores):
    tunes = melodies_of(bake)
    for id_, score in scores.items():
        if score["kind"] != "lanes":
            continue
        median = bake.median_pitch(tunes[tune_of(id_)]["melody"])
        for t, _, lane, m, _, _, _ in judged(score):
            assert lane == (0 if m < median else 1), (id_, t)
        for beat in range(score["len"]):
            blocks = [
                n
                for n in score["notes"]
                if n[6] == 0 and n[5] == bake.W["wood"] and int(n[0]) == beat
            ]
            assert any(n[0] == beat for n in blocks), (id_, beat, "a wood block on every beat")
            halves = [n for n in blocks if n[0] != beat]
            assert bool(halves) == id_.endswith("-hard"), (id_, beat, "the halves only at 密")
            if halves:
                assert halves[0][0] == beat + 0.5 and halves[0][4] < blocks[0][4], (id_, beat)
        roots = [n for n in score["notes"] if n[6] == 0 and n[5] != bake.W["wood"] and n[4] == 0.6]
        # the bass follows the melody's chords, the last one cut where the tune ends
        assert [n[:2] + [n[3]] for n in roots] == [
            [c[0], min(c[1], score["len"] - c[0]), c[2]]
            for c in tunes[tune_of(id_)]["chords"]
            if c[0] < score["len"]
        ]


def test_no_two_notes_of_a_tune_come_closer_than_a_quarter_of_a_second(bake, scores):
    for id_, score in scores.items():
        if score["kind"] == "lanes":
            tune = [n[:2] for n in judged(score) if n[6] & SOFT]
            gaps = [b[0] - a[0] for a, b in zip(tune, tune[1:], strict=False)]
            assert min(gaps) * 60000 / score["bpm"] >= bake.MIN_GAP_MS, id_


def test_the_ten_originals_are_tunes_with_a_motif_repeated_and_answered(bake):
    assert len(bake.ORIGINALS) == 10
    for spec in bake.ORIGINALS:
        melody, again = bake.original(*spec), bake.original(*spec)
        assert melody == again, melody["id"]
        family = bake.FAMILIES[spec[2]]
        beats = bake.length_of(melody)
        assert 32 <= beats <= 64 and beats % 16 == 0, melody["name"]
        notes = melody["melody"]
        scale = {(family["tonic"] + step) % 12 for step in family["scale"]}
        assert {m % 12 for _, _, m in notes} <= scale, (melody["name"], "in the pentatonic scale")
        assert melody["style"] == family["lead"] and melody["bpm"] in family["bpm"]
        assert all(bake.LOW <= m <= bake.HIGH for _, _, m in notes), melody["name"]
        # a motif of two bars, repeated later in the tune
        first = [m for t, _, m in notes if t < 8]
        later = [[m for t, _, m in notes if at <= t < at + 8] for at in range(8, beats - 7, 8)]
        assert first in later, (melody["name"], "the motif is not repeated")
        # every phrase of sixteen beats ends on the tonic or the fifth
        tones = [bake.TONIC, bake.FIFTH]
        pitches = {
            bake.pitch(family, degree + 5 * octave) for degree in tones for octave in (0, 1, 2)
        }
        for at in range(16, beats + 1, 16):
            last = max((t, m) for t, d, m in notes if t < at)
            assert last[1] in pitches, (melody["name"], at, "the phrase does not come home")
        assert bake.melody_problems(melody, melody["id"]) == []
        assert melody["source"].startswith("original")


@pytest.mark.parametrize(
    "family,lead,bass",
    [("gufeng", "pluck", "guitar"), ("dianzi", "sine", "organ")],
)
def test_the_two_families_of_originals_sound_as_the_design_says(bake, scores, family, lead, bass):
    ids = [spec[0] for spec in bake.ORIGINALS if spec[2] == family]
    assert len(ids) == 5
    for melody_id in ids:
        score = scores[f"lanes-{melody_id}-normal"]
        waves = {n[5] for n in score["notes"] if n[6] & JUDGED}
        roots = {n[5] for n in score["notes"] if n[6] == 0 and n[4] == 0.6}
        assert (waves, roots) == ({bake.W[lead]}, {bake.W[bass]}), melody_id


# 3. 节奏闯关.


def test_the_sixteen_levels_are_four_of_each_play_denser_and_faster(bake, scores):
    for play, (name, tempi, spans) in bake.LEVELS.items():
        for level in (1, 2, 3, 4):
            score = scores[f"copycat-{play}-{level}"]
            span = spans[level - 1]
            assert score["name"] == f"{name} {bake.NUMERALS[level - 1]}"
            assert score["bpm"] == tempi[level - 1] and score["len"] == 8 * span
            phases = score["phases"]
            assert [p[1] for p in phases] == ["countin"] + ["listen", "answer"] * 4 + ["done"]
            assert [p[0] for p in phases] == [0] + [4 + span * k for k in range(9)]
            heard = [n for n in demos(score)]
            mine = [n for n in judged(score)]
            assert heard and mine, f"copycat-{play}-{level}"
            # the child's notes are the demo's, a phrase later (the two guide
            # hits of 补第三拍 are the demo's alone)
            assert sorted(
                (round((n[0] - span) % (2 * span), 5), n[2], n[3]) for n in mine
            ) == sorted(
                (round(n[0] % (2 * span), 5), n[2], n[3])
                for n in heard
                if n[5] != bake.W["wood"] or n[3] != bake.HIT
            ), f"copycat-{play}-{level}"
            if play == "chop":
                assert [n[0] for n in heard if n[0] < span] == bake.CHOPS[level - 1]
        assert tempi == sorted(tempi) and len(set(tempi)) == 4


def test_every_play_has_four_different_levels_at_a_rising_tempo(bake, scores):
    for play in bake.LEVELS:
        times = [
            [
                n[0] - bake.LEVELS[play][2][level - 1]
                for n in judged(scores[f"copycat-{play}-{level}"])
                if bake.LEVELS[play][2][level - 1] <= n[0] < 2 * bake.LEVELS[play][2][level - 1]
            ]
            for level in (1, 2, 3, 4)
        ]
        assert len({tuple(t) for t in times}) == 4, play


def test_the_five_tiers_of_the_song_take_one_play_s_next_level_at_a_time(bake, scores, index):
    tiers = [entry for entry in index if entry["id"].startswith("copycat-song-")]
    assert [entry["id"] for entry in tiers] == [f"copycat-song-{tier}" for tier, *_ in bake.TIERS]
    assert [bake.TIERS[0][3], bake.TIERS[-1][3]] == [90, 132]
    for number, (tier, _, densities, bpm) in enumerate(bake.TIERS):
        score = scores[f"copycat-song-{tier}"]
        assert score["len"] == 64 and score["bpm"] == bpm
        assert [p[:2] for p in score["phases"]] == [
            [0, "countin"],
            [4, "listen"],
            [36, "answer"],
            [68, "done"],
        ]
        listen = [n for n in score["notes"] if n[0] < 32 and n[6] & (JUDGED | DEMO)]
        answer = [n for n in score["notes"] if n[0] >= 32 and n[6] & (JUDGED | DEMO)]
        assert listen and answer
        assert all(n[6] & DEMO for n in listen)
        assert all(n[6] & JUDGED and not n[6] & DEMO for n in answer)
        if number:
            before = scores[f"copycat-song-{bake.TIERS[number - 1][0]}"]
            assert len(judged(score)) > len(judged(before)) and bpm > bake.TIERS[number - 1][3]
        if number:
            assert all(a >= b for a, b in zip(densities, bake.TIERS[number - 1][2], strict=True))
    assert bake.TIERS[-1][2] == (4, 4, 3, 4)


def test_the_child_never_needs_two_keys_at_once_and_a_line_turn_has_its_ding(bake, scores):
    for id_, score in scores.items():
        times = sorted(n[0] for n in judged(score))
        assert len(times) == len(set(times)), (id_, "two judged notes on one beat")
        if score["kind"] == "line":
            cues = {n[0] for n in score["notes"] if n[6] == CUE}
            assert all(t - 1 in cues for t in times), id_


# The melodies.


def test_the_songs_of_section_6_are_there_except_the_eight_no_score_was_found_for(bake):
    """A tune a child knows that is wrong is worse than one missing (the brief):
    the eight without a score a tool could read are absent and named here."""
    found, missing = bake.load_melodies()
    assert missing == [
        "newspaper",
        "findfriend",
        "dolldance",
        "swanlake",
        "fourswans",
        "jeteveux",
        "hungarian",
        "march",
    ]
    assert [m["id"] for m in found if not m["id"].startswith("line-")] == [
        song for song in bake.SONGS if song not in missing
    ]


def test_every_melody_is_used_once_and_its_source_names_its_origin(bake, index):
    melodies = {p.stem for p in (GAMES / "melodies").glob("*.json")}
    used = [entry["melody"] for entry in index if entry["melody"]]
    assert set(used) == melodies | {spec[0] for spec in bake.ORIGINALS}
    assert all(used.count(melody) == 3 for melody in set(used)), "three densities each"
    for path in sorted((GAMES / "melodies").glob("*.json")):
        melody = json.loads(path.read_text(encoding="utf-8"))
        assert bake.melody_problems(melody, path.stem) == [], path.name
        source = melody["source"]
        assert source.startswith(("public-domain", "original")), path.name
        if source.startswith("public-domain"):
            assert "from memory" in source or "2026-12-17" in source, (path.name, source)
            assert len(source) > 60, "who wrote it, and what it was checked against"
        assert (
            57 <= min(m for _, _, m in melody["melody"])
            and max(m for _, _, m in melody["melody"]) <= 90
        ), (path.name, "in the pen's register")


def test_every_line_stage_is_three_speeds_of_one_track_whose_turns_are_judged(bake, scores, index):
    stages = [entry for entry in index if entry["kind"] == "line"]
    assert [entry["id"] for entry in stages] == [
        f"line-{stage}-{level}"
        for stage in ("starlight", "dunes", "sea", "neon")
        for level in ("easy", "normal", "hard")
    ]
    for entry in stages:
        track, score = entry["track"], scores[entry["id"]]
        cells = track["cells"]
        assert len(cells) == score["len"] and cells[0] == [0, bake.ROWS // 2]
        assert track["cols"] * track["cell"] <= 320 and track["rows"] * track["cell"] <= 126, (
            entry["id"],
            "the track fits under the page's 44 px header",
        )
        assert len({tuple(c) for c in cells}) == len(cells), "never through a cell twice"
        assert all(0 <= x < track["cols"] and 0 <= y < track["rows"] for x, y in cells)
        assert all(
            abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(cells, cells[1:], strict=False)
        )
        turns = [n[0] for n in judged(score)]
        assert turns == bake.turns_of(cells) and turns[0] >= 3
        assert min(b - a for a, b in zip(turns, turns[1:], strict=False)) >= 3, "time to react"
        # a turn is judged in either lane and sounds when hit; the 咚 at it
        # and the 叮 before it are cues, which the engine takes as 16 alone
        assert all(n[2] == 2 and n[6] == JUDGED | ON_HIT for n in judged(score))
        cues = [n[0] for n in score["notes"] if n[6] == CUE]
        assert cues == sorted(cues) and set(cues) == {t for turn in turns for t in (turn - 1, turn)}
    for stage in ("starlight", "dunes", "sea", "neon"):
        three = [entry for entry in stages if entry["melody"] == f"line-{stage}"]
        assert [entry["bpm"] for entry in three] == sorted(entry["bpm"] for entry in three)
        assert len({json.dumps(entry["track"]) for entry in three}) == 1, "one track, three speeds"


# The real engine, when its sources are in this branch: every score plays through it.


ENGINE_SRC = Path(os.environ.get("PENGAME_SRC", UNIFIED / "pengame"))
STATE_KEYS = {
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
}


@pytest.fixture(scope="module")
def pengame(tmp_path_factory) -> str:
    """pengame built for this Mac as its own tests build it (the flag rules of
    pg_score.c are the ones a score must keep)."""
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
            *sorted(ENGINE_SRC.glob("pg_*.c")),
            *(
                UNIFIED / "pentools" / f"pt_{part}.c"
                for part in ("libc", "math", "sys", "io", "start")
            ),
        ],
        check=True,
        capture_output=True,
    )
    return str(out)


def play(host: str, score: Path, events: str, state: Path) -> tuple[int, dict]:
    if state.exists():
        state.unlink()
    events_file = state.with_suffix(".txt")
    events_file.write_text(events)
    done = subprocess.run(
        [
            host,
            "run",
            f"score={score}",
            "fast=1",
            f"events={events_file}",
            f"o={state}",
            "latency=0",
            "pace=0",
        ],
        capture_output=True,
        timeout=120,
    )
    return done.returncode, json.loads(state.read_text())


@pytest.mark.skipif(
    not (ENGINE_SRC / "pg_score.c").is_file(), reason="the engine's sources are not in this branch"
)
def test_every_score_plays_through_the_real_engine(index, pengame, tmp_path):
    """Without a press a round ends (the line's crashes); with a press on every
    judged note, at its time, every one is perfect and the round is S. The
    first run of this found the line scores refused: the engine takes a cue as
    16 alone, and the turns were 17."""
    checked = 0
    for path in sorted(SCORES.glob("*.json")):
        score = json.loads(path.read_text())
        beat_ms = 60000 / score["bpm"]
        code = {0: 114, 1: 115, 2: 115}
        presses = sorted(
            ((score["countin"] + n[0]) * beat_ms, code[n[2]]) for n in score["notes"] if n[6] & 1
        )
        on_time = "".join(f"{ms:.1f} {c} 1\n{ms + 20:.1f} {c} 0\n" for ms, c in presses)
        total = len(presses)

        rc, alone = play(pengame, path, "", tmp_path / "alone.json")
        rc2, hit = play(pengame, path, on_time, tmp_path / "hit.json")

        assert (rc, rc2) == (0, 0), (path.name, alone, hit)
        assert alone["ended"] == ("crash" if score["kind"] == "line" else "ok"), path.name
        assert (hit["ended"], hit["perfect"], hit["miss"], hit["grade"]) == ("ok", total, 0, "S"), (
            path.name,
            hit,
        )
        assert hit["max_combo"] == total and hit["acc"] == 1.0, path.name
        assert STATE_KEYS <= set(hit), path.name
        if score["kind"] == "line":
            assert hit["x"] == score["len"], path.name
        checked += 1
    assert checked == len(index) and checked >= 138
