"""Measure the speaking pitch of a WAV: is the pen's voice a woman's?

    uv run python scripts/wav_pitch.py FILE.wav [FILE.wav ...]

Voice pitch is what tells a female voice from a male one: an adult woman's
speaking voice has a fundamental frequency around 165 to 255 Hz, a man's
around 85 to 155 Hz. This takes 40 ms frames every 20 ms, keeps the loud
ones, and finds each frame's fundamental by autocorrelation. It prints the
median over the voiced frames and the middle half. Two samples read from the
pen on 2026-12-13 gave 222 Hz and 225 Hz.
"""

from __future__ import annotations

import sys
import wave

import numpy as np

FRAME_S, HOP_S = 0.04, 0.02
LOW_HZ, HIGH_HZ = 60, 400
MIN_CORRELATION = 0.5


def median_pitch(path: str) -> tuple[float, float, float, int, float]:
    """(median Hz, lower quartile, upper quartile, voiced frames, seconds)."""
    with wave.open(path) as wav:
        rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(float) / 32768
    frame, hop = int(FRAME_S * rate), int(HOP_S * rate)
    low, high = rate // HIGH_HZ, rate // LOW_HZ
    loud, pitches = 0.0, []
    for start in range(0, len(samples) - frame, hop):
        segment = samples[start : start + frame] * np.hanning(frame)
        rms = float(np.sqrt(np.mean(segment**2)))
        loud = max(loud, rms)
        if rms < 0.25 * loud:
            continue
        correlation = np.correlate(segment, segment, "full")[frame - 1 :]
        correlation /= correlation[0] + 1e-12
        lag = low + int(np.argmax(correlation[low:high]))
        if correlation[lag] > MIN_CORRELATION:
            pitches.append(rate / lag)
    if not pitches:
        return 0.0, 0.0, 0.0, 0, len(samples) / rate
    q1, median, q3 = np.percentile(np.array(pitches), [25, 50, 75])
    return float(median), float(q1), float(q3), len(pitches), len(samples) / rate


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        sys.exit(__doc__)
    for path in argv[1:]:
        median, q1, q3, voiced, seconds = median_pitch(path)
        voice = (
            "no voiced frames"
            if not voiced
            else "a woman's range"
            if median >= 165
            else "a man's range"
        )
        print(
            f"{path}: {seconds:.2f} s, {voiced} voiced frames, "
            f"median pitch {median:.0f} Hz (middle half {q1:.0f} to {q3:.0f} Hz): {voice}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
