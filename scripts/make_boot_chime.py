#!/usr/bin/env python3
"""Make the pen's boot chime: the celesta opening of Hedwig's Theme as a mono MP3.

    scripts/make_boot_chime.py            write pen-ui/assets/boot-chime.mp3
    scripts/make_boot_chime.py --check    exit 1 when the MP3 is not what this script makes

The tune is the first period of Hedwig's Theme (John Williams, 2001) as its
celesta solo states it: E minor, 3/8, Misterioso with the dotted quarter at 58,
so one eighth lasts 0.34 s. The fourteen notes begin over 6.6 s; the last one
is held to 8.3 s and rings on to 9.6 s. Every note is one struck steel bar: the
bar's own modes, which are far from harmonic, die within 0.3 s and leave a pure
tone with a long tail.

The notes and their durations were read from these sources on 2026-12-15:
  - the published piano solo, Warner-Barham Music 2001 (PFM0224), 3/8, dotted
    quarter = 58: a B4 pickup, then E5 G5 F#5, E5 B5, A5, F#5, E5 G5 F#5,
    D#5 F5, and a B4 tied over the eighth bar.
    https://cothamschoolmusic.files.wordpress.com/2014/09/hedwigs-theme.pdf
  - Youth Music Initiative, letter notes with held notes marked:
    https://blogs.glowscotland.org.uk/sb/public/youthmusicinitiative/uploads/sites/3670/2020/09/09142515/Ipad-Harry-Potter-Full-Keyboard.pdf
  - https://www.piano-keyboard-guide.com/piano-notes-for-harry-potter-theme-song-ludwigs-theme-easy-tutorial/
  - https://latouchemusicale.com/en/hedwigs-theme-piano-notes-letters
  - https://pixseries.com/harry-potter-theme-notations
  - a MIDI of the theme, https://bitmidi.com/harrypotter-mid, in F sharp minor
    with the same durations at double note values.
One easy arrangement keeps the A for a second bar where these have F sharp
(https://www.creativepiano.at/wp-content/uploads/2017/01/Harry-Potter-Hedwigs-Theme-easy-3-4-grade-2b.pdf);
the six above win.

The MP3 is MPEG-2, 22.05 kHz, mono, 32 kbps CBR. A file for the pen travels as
one adb push of at most 44,000 bytes, so 9.6 s allow 36 kbps. At 22.05 kHz
those bits hold twice as much per sample as at 44.1 kHz, and the bar's
partials stay under 9 kHz, inside the 11 kHz Nyquist rate.

Needs lame (LAME, or the macOS default) and Python 3.11 with numpy.
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "pen-ui" / "assets" / "boot-chime.mp3"
DEFAULT_LAME = "/opt/homebrew/bin/lame"
# One push over the pen's USB adb, which wedges on anything over 49,152 bytes.
BUDGET_BYTES = 44_000
SAMPLE_RATE = 22_050
BITRATE_KBPS = 32
LENGTH_SECONDS = 9.6
PEAK_DBFS = -5.5  # the decoded MP3 peaks at -6 dBFS; coding takes about half a dB off
EIGHTH_SECONDS = 60 / 174  # Misterioso, dotted quarter = 58

# The period, (note, eighths). The last note is the B of bar 7 tied over bar 8.
NOTES: list[tuple[str, float]] = [
    ("B4", 1),
    ("E5", 1.5),
    ("G5", 0.5),
    ("F#5", 1),
    ("E5", 2),
    ("B5", 1),
    ("A5", 3),
    ("F#5", 3),
    ("E5", 1.5),
    ("G5", 0.5),
    ("F#5", 1),
    ("D#5", 2),
    ("F5", 1),
    ("B4", 5),
]

# (ratio to the fundamental, level at the strike, ring time relative to the fundamental's).
# 1, 2.756, 5.423 and 8.988 are the modes of a free steel bar; 2 is the body the
# resonator adds. The fifth bar mode lands above the Nyquist rate and is left out.
PARTIALS: list[tuple[float, float, float]] = [
    (1.0, 1.0, 1.0),
    (2.0, 0.2, 0.3),
    (2.756, 0.42, 0.1),
    (5.423, 0.17, 0.035),
    (8.988, 0.06, 0.015),
]
RING_SECONDS = 3.2  # of the fundamental at E5; higher bars ring a little shorter
FADE_SECONDS = 1.0  # the fade out at the end of the file
SEMITONES = {name: step for step, name in enumerate("C C# D D# E F F# G G# A A# B".split())}


def hz(note: str) -> float:
    """Concert pitch of a note such as F#5, with A4 at 440 Hz."""
    return 440.0 * 2 ** ((SEMITONES[note[:-1]] + 12 * (int(note[-1]) - 4) - 9) / 12)


def strike(f0: float, seconds: float, level: float) -> np.ndarray:
    """One bar of f0 Hz struck once, `seconds` long, peaking at `level`."""
    t = np.arange(round(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    ring = RING_SECONDS * (hz("E5") / f0) ** 0.4
    tone = np.zeros_like(t)
    for ratio, amplitude, decay in PARTIALS:
        tau = ring * decay / math.log(1000)  # the slow term falls 60 dB in that time
        envelope = 0.62 * np.exp(-t / tau) + 0.38 * np.exp(-6 * t / tau)
        attack = 0.006 if ratio == 1.0 else 0.0015  # the resonator takes 6 ms to sound
        ramp = 0.5 * (1 - np.cos(np.pi * np.minimum(t / attack, 1)))
        tone += amplitude * envelope * ramp * np.sin(2 * np.pi * f0 * ratio * t)
    return level * tone


def synthesize() -> np.ndarray:
    """The whole chime as float samples, scaled to PEAK_DBFS."""
    mix = np.zeros(round(LENGTH_SECONDS * SAMPLE_RATE))
    start = 0.0
    for note, eighths in NOTES:
        seconds = LENGTH_SECONDS - start
        # A longer note is struck a little harder.
        level = min(0.78 + 0.07 * eighths, 0.99)
        tone = strike(hz(note), seconds, level)
        offset = round(start * SAMPLE_RATE)
        mix[offset : offset + len(tone)] += tone
        start += eighths * EIGHTH_SECONDS
    fade_start = LENGTH_SECONDS - FADE_SECONDS
    t = np.arange(len(mix)) / SAMPLE_RATE
    faded = np.clip((t - fade_start) / FADE_SECONDS, 0, 1)
    mix *= 0.5 + 0.5 * np.cos(np.pi * faded)
    return mix * 10 ** (PEAK_DBFS / 20) / np.max(np.abs(mix))


def check(samples: np.ndarray) -> None:
    """Fail when the mix does not meet what the file promises."""
    peak_dbfs = 20 * math.log10(float(np.max(np.abs(samples))))
    first_sound = float(np.argmax(np.abs(samples) > 0.01)) / SAMPLE_RATE
    tail_dbfs = 20 * math.log10(max(float(np.max(np.abs(samples[-32:]))), 1e-12))
    if len(samples) != round(LENGTH_SECONDS * SAMPLE_RATE) or abs(peak_dbfs - PEAK_DBFS) > 0.01:
        raise SystemExit(f"the mix is {len(samples)} samples at {peak_dbfs:.2f} dBFS")
    if first_sound >= 0.2:
        raise SystemExit(f"the first sound begins at {first_sound:.3f}s")
    if tail_dbfs > -80:
        raise SystemExit(f"the last sample is still at {tail_dbfs:.1f} dBFS")


def encode(lame: str, samples: np.ndarray) -> bytes:
    """Encode mono 16-bit PCM as MP3 with lame, through pipes."""
    pcm = np.round(samples * 32767).astype("<i2").tobytes()
    command = [
        lame,
        "--quiet",
        "-r",
        "-s",
        str(SAMPLE_RATE),
        "-m",
        "m",
        "--cbr",
        "-b",
        str(BITRATE_KBPS),
        "-q",
        "2",
        "-",
        "-",
    ]
    run = subprocess.run(command, input=pcm, capture_output=True, check=False)
    if run.returncode != 0:
        raise RuntimeError(f"lame exited {run.returncode}: {run.stderr.decode(errors='replace')}")
    return run.stdout


def build(lame: str) -> bytes:
    """The bytes of boot-chime.mp3."""
    samples = synthesize()
    check(samples)
    mp3 = encode(lame, samples)
    if len(mp3) > BUDGET_BYTES:
        raise SystemExit(f"boot-chime.mp3 is {len(mp3)} bytes, over the {BUDGET_BYTES} byte budget")
    return mp3


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare pen-ui/assets/boot-chime.mp3 with a fresh build; write nothing",
    )
    parser.add_argument("--lame", default=os.environ.get("LAME", DEFAULT_LAME))
    args = parser.parse_args()

    if not Path(args.lame).is_file():
        print(f"lame not found at {args.lame}: set LAME to its path", file=sys.stderr)
        return 2

    mp3 = build(args.lame)
    if args.check:
        current = TARGET.read_bytes() if TARGET.is_file() else b""
        if current != mp3:
            print(
                "STALE  pen-ui/assets/boot-chime.mp3 is not what scripts/make_boot_chime.py makes; "
                "run scripts/make_boot_chime.py"
            )
            return 1
        print("up to date")
        return 0

    # Stage then rename, so an interrupted run leaves no half-written file.
    staging = TARGET.with_name(".boot-chime.mp3.part")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    staging.write_bytes(mp3)
    staging.replace(TARGET)
    print(
        f"pen-ui/assets/boot-chime.mp3  {len(mp3)} bytes, {LENGTH_SECONDS}s, {SAMPLE_RATE} Hz mono"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
