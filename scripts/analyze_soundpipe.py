#!/usr/bin/env python3
"""How long a sound takes from the engine's clock to the pen's microphone.

    scripts/analyze_soundpipe.py DIR            a report in words
    scripts/analyze_soundpipe.py DIR --json     the same numbers for a program

DIR is what tools/pen_sound_pipe.sh brought back: `mic.raw`, S16 LE mono at
16 kHz, the microphone while `pengame` played a click on every beat of a score
with `latency=0`; `watch.log`, what a watcher on the pen wrote: `rate N` (the
capture's hardware rate), `hw FRAMES WALL_S` (the capture's hardware position
and the wall clock read beside it) and `st SEQ T W` (the engine's state: the
beat T heard at the wall-clock millisecond W); `score.json`, the score.

The report is the sound pipe: for each click heard, the wall time the
microphone heard it (the capture's position against the wall clock, a straight
line through the `hw` lines) minus the wall time the engine's clock said the
beat was heard at (W + (beat − T) · the beat's length), with no latency
assumed. Its middle is what `latency` should be on this pen; its spread says
whether the judge's windows can be kept (docs/research/plays/games.md, §13 P2).
Every click must be heard: a missing first click would pair the rest with the
wrong beats, so then nothing is compared.
"""

from __future__ import annotations

import argparse
import json
import statistics
import struct
import sys
from pathlib import Path

MIC_RATE = 16000
HEAD_MS = 100  # the capture opens with a transient of its own: full scale on 2026-12-19
REFRACTORY_S = 0.3  # two clicks closer than this are one
PEAK_FRACTION = 0.2  # a click rises above a fifth of the loudest one
PEAK_FLOOR = 200  # counts of full scale 32767; the pen's own clicks peaked near 1600 at its mic
NOISE_RISE = 8  # a click stands eight times above the take's middle loudness, which is its room


def clicks(samples: list[int], rate: int = MIC_RATE) -> list[float]:
    """Where the recording's clicks begin, in seconds: the first rise of each."""
    window = max(1, rate // 1000)  # a millisecond
    first = HEAD_MS * window
    if len(samples) <= first:
        return []
    loud = [
        max(abs(x) for x in samples[start : start + window])
        for start in range(first, len(samples), window)
    ]
    peak = max(loud)
    threshold = max(PEAK_FLOOR, NOISE_RISE * statistics.median(loud), peak * PEAK_FRACTION)
    out: list[float] = []
    quiet = True
    for index, value in enumerate(loud):
        if value < threshold:
            quiet = True
            continue
        at = (first // window + index) / 1000
        if quiet and (not out or at - out[-1] >= REFRACTORY_S):
            out.append(at)
        quiet = False
    return out


def parse_watch(text: str) -> tuple[list[tuple[int, float]], list[tuple[int, float, int]], int]:
    """The `hw` lines, the `st` lines, and the capture's rate (16 kHz when not said)."""
    hw: list[tuple[int, float]] = []
    st: list[tuple[int, float, int]] = []
    rate = MIC_RATE
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "rate":
            rate = int(parts[1])
        elif len(parts) >= 3 and parts[0] == "hw":
            hw.append((int(parts[1]), float(parts[2])))
        elif len(parts) >= 4 and parts[0] == "st":
            st.append((int(parts[1]), float(parts[2]), int(parts[3])))
    return hw, st, rate


def fit(points: list[tuple[float, float]]) -> tuple[float, float]:
    """The straight line y = a + b x through the points, least squares."""
    n = len(points)
    if n == 0:
        return 0.0, 1.0
    if n == 1:
        return points[0][1], 1.0
    sx = sum(x for x, _ in points)
    sy = sum(y for _, y in points)
    sxx = sum(x * x for x, _ in points)
    sxy = sum(x * y for x, y in points)
    slope = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    return (sy - slope * sx) / n, slope


def report(data: bytes, watch: str, bpm: float, beats: int) -> dict:
    hw, st, rate = parse_watch(watch)
    samples = list(struct.unpack(f"<{len(data) // 2}h", data[: len(data) // 2 * 2]))
    heard = clicks(samples)
    # The capture's position in seconds of sound against the wall clock.
    a, b = fit([(frames / rate, wall) for frames, wall in hw])
    heard_wall = [a + b * at for at in heard]
    beat_len = 60.0 / bpm
    # The engine's clock: every state line says what beat was heard at W.
    model = [[w / 1000 + (k - t) * beat_len for k in range(beats)] for _, t, w in st]
    model_k = [statistics.median(column) for column in zip(*model, strict=True)] if model else []
    matched = len(heard_wall) if heard_wall and len(heard_wall) == beats and model_k else 0
    pipe = [(heard_wall[k] - model_k[k]) * 1000 for k in range(matched)]
    gaps = [(heard_wall[k] - heard_wall[k - 1]) * 1000 for k in range(1, len(heard_wall))]
    return {
        "clicks_heard": len(heard),
        "clicks_played": beats,
        "matched": matched,
        "pipe_median_ms": statistics.median(pipe) if pipe else None,
        "pipe_mean_ms": statistics.fmean(pipe) if pipe else None,
        "pipe_sd_ms": statistics.pstdev(pipe) if len(pipe) > 1 else None,
        "pipe_min_ms": min(pipe) if pipe else None,
        "pipe_max_ms": max(pipe) if pipe else None,
        "heard_gap_median_ms": statistics.median(gaps) if gaps else None,
        "beat_ms": beat_len * 1000,
        "wall_lines": len(hw),
        "state_lines": len(st),
        "capture_slope": b,
    }


def in_words(result: dict) -> str:
    heard = f"{result['clicks_heard']} of {result['clicks_played']} clicks heard"
    if not result["matched"]:
        return (
            f"{heard}, {result['state_lines']} state lines: "
            "nothing compared (every click must be heard)"
        )
    pipe = result["pipe_median_ms"]
    spread = result["pipe_sd_ms"]
    return (
        f"{heard}, {result['matched']} compared; "
        f"heard {result['heard_gap_median_ms']:.1f} ms apart "
        f"(the beat is {result['beat_ms']:.0f} ms)\n"
        f"the sound reaches the microphone {pipe:.0f} ms after the engine's clock says so "
        f"(mean {result['pipe_mean_ms']:.0f}, spread {spread:.1f}, "
        f"{result['pipe_min_ms']:.0f} to {result['pipe_max_ms']:.0f}); "
        f"{result['wall_lines']} clock lines, the capture's slope {result['capture_slope']:.4f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    score = json.loads((args.directory / "score.json").read_text(encoding="utf-8"))
    result = report(
        (args.directory / "mic.raw").read_bytes(),
        (args.directory / "watch.log").read_text(encoding="utf-8", errors="replace"),
        float(score["bpm"]),
        int(score["len"]),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else in_words(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
