"""Bake the fretboard diagrams of OCTAVE's 指法 tool: 12 roots x 15 chords x 2 instruments.

The pen has no room to search, so the search runs here (docs/research/plays/octave.md
4.5), and the one voicing that wins each case is written to
pen-unified/data/fret_voicings.json, which OctaveFretPage.qml reads.

    uv run python scripts/bake_fret.py            # write the file
    uv run python scripts/bake_fret.py --check    # the file is what this bakes

The search of 4.5, step by step, with the places where its own checks made it say
more. For each instrument, root and chord:

1. The root string: guitar 6, 5 or 4; ukulele 3, 2 or 1. The root fret R is the
   root's pitch class above the open string, at most 9.
2. A window of four frets that holds R; an open string sounds anywhere. 4.5 names
   [R, R+3] alone. That window cannot give its check for C major (x32010 frets 2
   and 1 under a root at 3), so every window of four frets from R-3 up to R is tried.
3. Every other string takes a chord tone: open, or in the window. On the guitar the
   strings under the root stay muted; the ukulele is reentrant, so its four strings
   all sound. 4.5 takes the fret nearest R on each string; played that way, E major
   comes out 021100 against its check, so every pick is scored and the lowest wins.
4. The score of 4.5: +100 a chord tone that is missing (twice for the root), +8 a
   muted string above the root (every one on the ukulele), +4 a unit of stretch (the
   top fret of the fingered strings minus the bottom one), +3 a finger beyond four,
   +1 a fret of R, -1 an open string. Ties go to the lower R as 4.5 says, then to the
   voicing with more notes that are not a third, the lower top fret, the smaller sum
   of frets. That order is what tells 022100 from 021100.
   4.5 adds +12 when R > 0 and no barre is possible, a barre being two fingered
   strings at R next to each other. Read so, it fails its own checks: it gives
   81010988 for C major and 0775 for the ukulele's G. G major's 320003 has its two
   strings at fret 3 with open strings between, which is what it would punish. So
   the term is kept for what no hand does: four strings on one fret that no finger
   can lie across, with a string left open among them (F minor's 20x222, where
   4.5's own finger rule then gives the barre 244222).
5. Fingers: the strings a barre covers get 1, the rest 2, 3, 4, 5 in order of fret.
   On one fret they run from the low string on, unless finger 1 already holds a
   lower fret: then the string nearest it comes first. So E major is 0-3-2-1-0-0
   and A major x-0-1-2-3-0, as method books show them.
6. When the strings run out (five notes on four ukulele strings), the fifth is left
   out first, then the ninth.

The bake fails when any check of 4.5 fails: guitar C major x32010, E major 022100,
F major 133211, A minor x02210, G major 320003 or 320033; ukulele C 0003, G 0232,
A minor 2000, F 2010. It also fails over 30 KB. Frets are written 6 to 1 on the
guitar and 4 to 1 on the ukulele, x for a muted string; the fingers the same way,
0 for an open or a muted string.
"""

from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "pen-unified/data/fret_voicings.json"
MAX_BYTES = 30 * 1024

INSTRUMENTS = {
    # name: (the written midi of each open string, first to last as written, the strings
    # the root may sit on, whether the strings before the root stay muted)
    "guitar": ([40, 45, 50, 55, 59, 64], (0, 1, 2), True),
    "ukulele": ([67, 60, 64, 69], (1, 2, 3), False),
}
# The chords of design 4.2: the semitones from the root. add9 and nine hold a
# fourteenth so that the ninth rings above the octave in the tables; on a
# fretboard it is the pitch class that matters.
CHORDS = {
    "maj": (0, 4, 7),
    "m": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "six": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9),
    "dom7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "add9": (0, 4, 7, 2),
    "nine": (0, 4, 7, 10, 2),
}
ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# (instrument, root, chord): the shape 4.5 works out, and the string the root is on
CHECKS = {
    ("guitar", "C", "maj"): ("x32010", 5),
    ("guitar", "E", "maj"): ("022100", 6),
    ("guitar", "F", "maj"): ("133211", 6),
    ("guitar", "A", "m"): ("x02210", 5),
    ("guitar", "G", "maj"): ("320003", 6),
    ("ukulele", "C", "maj"): ("0003", 3),
    ("ukulele", "G", "maj"): ("0232", 2),
    ("ukulele", "A", "m"): ("2000", 1),
    ("ukulele", "F", "maj"): ("2010", 2),
}
CHECK_G = ("guitar", "G", "maj")


def barre_across(frets: list[int], r: int) -> bool:
    """Whether one finger can lie across the strings fretted at R: two of them at
    least, and nothing between them that it would have to skip (an open or muted
    string, or a finger below R)."""
    on_r = [s for s, f in enumerate(frets) if f == r]
    if r <= 0 or len(on_r) < 2:
        return False
    return all(frets[s] >= r for s in range(min(on_r), max(on_r) + 1))


def fingers_for(frets: list[int], r: int) -> list[int]:
    """5: the finger on each string, 0 for an open or a muted one. A barre's strings
    get 1 and the rest 2, 3, 4 in order of fret. On one fret they run from the low
    string on, unless finger 1 already holds a lower fret: then the string nearest
    it comes first (E major is 0-3-2-1-0-0, A major x-0-1-2-3-0)."""
    barre = barre_across(frets, r)
    fingers = [0] * len(frets)
    by_fret: dict[int, list[int]] = {}
    for s, f in enumerate(frets):
        if f > 0:
            by_fret.setdefault(f, []).append(s)
    anchor, k = None, 2 if barre else 1
    for f in sorted(by_fret):
        strings = by_fret[f]
        if barre and f == r:
            for s in strings:
                fingers[s] = 1
            continue
        if anchor is not None:
            strings.sort(key=lambda s: (abs(s - anchor), s))
        for s in strings:
            fingers[s] = k
            if k == 1:
                anchor = s
            k += 1
    return fingers


def voicings(instrument: str, root: int, kind: str) -> list[tuple]:
    """Every candidate of one chord with what it is rated on, best first."""
    opens, root_strings, mute_below = INSTRUMENTS[instrument]
    chord = {i % 12 for i in CHORDS[kind]}
    n = len(opens)
    out = []
    for root_at in root_strings:
        r = (root - opens[root_at]) % 12
        if r > 9:
            continue
        # Strings that may sound: the root string and the higher ones; on the
        # ukulele all of them, its high G being above the root anyway.
        sounding = list(range(root_at, n)) if mute_below else list(range(n))
        others = [s for s in sounding if s != root_at]
        # 6: when the strings run out, the fifth is left out first, then the ninth.
        wanted = set(chord)
        for drop in (7, 2):
            if len(wanted) > len(sounding):
                wanted.discard(drop)
        for low in range(max(0, r - 3), r + 1):
            window = range(low, min(low + 4, 10))  # the ninth fret is the last a shape names
            choices = []
            for s in others:
                feasible = [f for f in (0, *window) if (opens[s] + f - root) % 12 in chord]
                feasible.sort(key=lambda f: (abs(f - r), f))
                choices.append([*feasible, -1])
            for pick in itertools.product(*choices):
                frets = [-1] * n
                frets[root_at] = r
                for s, f in zip(others, pick, strict=True):
                    frets[s] = f
                out.append(rate(instrument, root, frets, root_at, r, wanted))
    out.sort()
    return out


def rate(
    instrument: str, root: int, frets: list[int], root_at: int, r: int, wanted: set[int]
) -> tuple:
    """4: the score of one voicing, then what breaks a tie, then the voicing itself."""
    opens, _, mute_below = INSTRUMENTS[instrument]
    n = len(frets)
    # what the strings sound, as intervals from the root
    heard = {(opens[s] + f - root) % 12 for s, f in enumerate(frets) if f >= 0}
    missing = wanted - heard
    score = 100 * len(missing) + (100 if 0 in missing else 0)
    muted_from = root_at + 1 if mute_below else 0
    score += 8 * sum(1 for s in range(muted_from, n) if frets[s] < 0)
    pressed = [s for s, f in enumerate(frets) if f > 0]
    if pressed:
        score += 4 * (max(frets[s] for s in pressed) - min(frets[s] for s in pressed))
    score += 3 * max(0, max(fingers_for(frets, r)) - 4)
    score += r
    score -= frets.count(0)
    score += 12 if (r > 0 and frets.count(r) >= 4 and not barre_across(frets, r)) else 0
    firm = sum(
        1 for s, f in enumerate(frets) if f >= 0 and (opens[s] + f - root) % 12 not in (3, 4)
    )
    top = max(frets[s] for s in pressed) if pressed else 0
    return (score, r, -firm, top, sum(frets[s] for s in pressed), tuple(frets), root_at)


def bake() -> dict:
    """The voicing that wins each of the 360 cases, as the page reads it: a
    root_kind a line, its frets and its fingers as text, first string first."""
    table = {}
    for instrument, (opens, _, _) in INSTRUMENTS.items():
        rows = {}
        for root, name in enumerate(ROOTS):
            for kind in CHORDS:
                frets, fingers = shape(instrument, root, kind)
                rows[f"{name}_{kind}"] = [frets, fingers]
        table[instrument] = {"open": opens, "shapes": rows}
    return table


def shape(instrument: str, root: int, kind: str) -> tuple[str, str]:
    """The winning frets and fingers of one chord, x for a muted string."""
    best = voicings(instrument, root, kind)[0]
    frets, fingers = list(best[5]), fingers_for(list(best[5]), best[1])
    return (
        "".join("x" if f < 0 else str(f) for f in frets),
        "".join(str(f) for f in fingers),
    )


def worked() -> list[str]:
    """What fails among the checks of 4.5: the shape, and the string the root is on."""
    failures = []
    for (instrument, root, kind), (want, root_string) in CHECKS.items():
        at = ROOTS.index(root)
        best = voicings(instrument, at, kind)[0]
        got = "".join("x" if f < 0 else str(f) for f in best[5])
        allowed = (want, "320033") if (instrument, root, kind) == CHECK_G else (want,)
        if got not in allowed:
            failures.append(f"{instrument} {root} {kind}: {got}, not {want}")
        elif len(INSTRUMENTS[instrument][0]) - best[6] != root_string:
            failures.append(
                f"{instrument} {root} {kind}: {got} has no root on string {root_string}"
            )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail unless the file is what this bakes"
    )
    args = parser.parse_args()
    failures = worked()
    for line in failures:
        print(f"FAIL {line}", file=sys.stderr)
    if failures:
        return 1
    table = bake()
    text = json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(text.encode()) > MAX_BYTES:
        print(f"FAIL {len(text.encode())} bytes is over {MAX_BYTES}", file=sys.stderr)
        return 1
    if args.check:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"FAIL {OUT} is not what this bakes", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    shapes = sum(len(part["shapes"]) for part in table.values())
    print(f"{OUT}: {shapes} shapes, {len(text.encode())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
