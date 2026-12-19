"""The analyzer of the sound-pipe probe: what it makes of what the pen sends back."""

import json
import math
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_soundpipe as sp  # noqa: E402

BPM = 100.0
BEATS = 16
BEAT = 60.0 / BPM
WALL = 1797600000.0  # the pen's wall clock, in seconds
RATE = 16000


def recording(times: list[float], seconds: float = 10.5) -> bytes:
    """A tenth of a second of a decaying tone from each click, silence elsewhere."""
    out = [0] * int(seconds * RATE)
    for at in times:
        start = int(at * RATE)
        for i in range(RATE // 10):
            if start + i < len(out):
                tone = math.sin(2 * math.pi * 1000 * i / RATE)
                out[start + i] = int(12000 * math.exp(-i / 400) * tone)
    return struct.pack(f"<{len(out)}h", *out)


def watch(first_beat_wall: float) -> str:
    """The pen's watcher: the capture's position against the wall clock, and the
    engine's state (the beat T heard at wall-clock W, with no latency assumed)."""
    lines = ["rate 16000"]
    for n in range(400):  # twenty milliseconds apart for eight seconds
        lines.append(f"hw {int(n * 0.02 * RATE)} {WALL + n * 0.02:.6f}")
    for n in range(80):
        t = n * 0.1
        lines.append(f"st {n} {t:.3f} {int((first_beat_wall + t * BEAT) * 1000)}")
    return "\n".join(lines)


HEARD = [1.15 + BEAT * k for k in range(BEATS)]  # beat 0 sounds at WALL + 1.0, heard 150 ms later
THE_PIPE = sp.report(recording(HEARD), watch(WALL + 1.0), BPM, BEATS)


def test_the_pipe_is_the_distance_between_the_engine_s_clock_and_the_microphone():
    got = THE_PIPE
    assert (got["clicks_heard"], got["matched"]) == (BEATS, BEATS)
    assert abs(got["pipe_median_ms"] - 150) < 3, got
    assert got["pipe_sd_ms"] < 3 and got["pipe_min_ms"] is not None
    assert abs(got["heard_gap_median_ms"] - 600) < 2
    assert (got["wall_lines"], got["state_lines"]) == (400, 80)


def test_a_missing_click_compares_nothing():
    got = sp.report(recording(HEARD[:-1]), watch(WALL + 1.0), BPM, BEATS)
    assert (got["clicks_heard"], got["matched"]) == (BEATS - 1, 0)
    assert "nothing compared" in sp.in_words(got)


def test_a_silent_room_has_no_clicks():
    """The pen's take at volume 0 on 2026-12-17: its loudest count was under a thousand."""
    room = [int(400 * math.sin(i / 7) * math.sin(i / 131)) for i in range(RATE * 2)]
    assert sp.clicks(room) == []
    got = sp.report(struct.pack(f"<{len(room)}h", *room), watch(WALL + 1.0), BPM, BEATS)
    assert (got["clicks_heard"], got["matched"]) == (0, 0)


def test_the_capture_s_opening_transient_is_not_a_click():
    """The take of 2026-12-19 opened with a full-scale spike of the capture's own."""
    opened = bytearray(recording(HEARD))
    spike = struct.pack(f"<{RATE // 10}h", *([32000] * (RATE // 10)))
    opened[: len(spike)] = spike
    got = sp.report(bytes(opened), watch(WALL + 1.0), BPM, BEATS)
    assert (got["clicks_heard"], got["matched"]) == (BEATS, BEATS), got
    assert abs(got["pipe_median_ms"] - 150) < 3, got


def test_the_pen_s_own_clicks_are_heard_above_their_room():
    """The take of 2026-12-19 at 86 %: a room near forty counts with a burst of 126,
    clicks from 800 to 1600 (a floor of 2000 called this take a silent room)."""
    out = [int(59 * math.sin(i / 5) * math.sin(i / 97)) for i in range(int(10.5 * RATE))]
    burst = int(7.5 * RATE)
    out[burst : burst + 320] = [
        int(126 * math.sin(2 * math.pi * 300 * i / RATE)) for i in range(320)
    ]
    for n, at in enumerate(HEARD):
        top = 1612 if n % 4 == 0 else 900 + n
        start = int(at * RATE)
        for i in range(RATE // 50):
            out[start + i] = int(top * math.exp(-i / 300) * math.sin(2 * math.pi * 1000 * i / RATE))
    got = sp.report(struct.pack(f"<{len(out)}h", *out), watch(WALL + 1.0), BPM, BEATS)
    assert (got["clicks_heard"], got["matched"]) == (BEATS, BEATS), got
    assert abs(got["pipe_median_ms"] - 150) < 3, got


def test_no_state_lines_compares_nothing():
    got = sp.report(recording(HEARD), "rate 16000", BPM, BEATS)
    assert (got["matched"], got["state_lines"]) == (0, 0)


def test_the_words_name_the_pipe():
    words = sp.in_words(THE_PIPE)
    assert "16 of 16 clicks heard, 16 compared" in words
    assert "the sound reaches the microphone 15" in words and "ms after the engine's clock" in words


def test_it_runs_on_a_directory(tmp_path: Path):
    (tmp_path / "mic.raw").write_bytes(recording(HEARD))
    (tmp_path / "watch.log").write_text(watch(WALL + 1.0), encoding="utf-8")
    (tmp_path / "score.json").write_text(json.dumps({"bpm": BPM, "len": BEATS}), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "analyze_soundpipe.py"), str(tmp_path), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert abs(json.loads(done.stdout)["pipe_median_ms"] - 150) < 3
