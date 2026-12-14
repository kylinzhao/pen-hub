"""pentools: the audio engine of the music plays.

The plays on `docs/research/plays/` all hear and make sound through one
program on the pen, `pen-unified/pentools/`. The pen has no compiler and no
Python, and the Mac has no cross toolchain, so the engine is built the way
`libqthook.so` is: no target headers, no libc, its own arithmetic and entry
point. Nothing of it can run here for the pen's processor, so these checks do
two things: they build the same sources as a program of this Mac and feed it
the signals a pen would (tones, a plucked string, a voice, silence, noise), and
they hold the pen build to what it must be to start on an aarch64 Linux with
nothing behind it.
"""

from __future__ import annotations

import json
import math
import struct
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "pen-unified" / "pentools"
ENGINE = SRC / "pentools"
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES
FS = 16000


@pytest.fixture(scope="session")
def host(pentools_host):
    """The engine as a program of this Mac (tests/conftest.py)."""
    return pentools_host


def run(host, *args, data=b"", timeout=60):
    """(exit code, stdout) of one command; the caller passes stdin bytes."""
    done = subprocess.run([host, *args], input=data, capture_output=True, timeout=timeout)
    return done.returncode, done.stdout


def pcm(raw):
    return np.frombuffer(raw, dtype="<i2").astype(float) / 32768


def wav(x, rate=FS):
    x = np.clip(np.asarray(x), -1, 1)
    if x.ndim == 1:
        x = x[:, None]
    frames = (x * 32767).astype("<i2")
    head = b"RIFF" + struct.pack("<I", 36 + frames.nbytes) + b"WAVEfmt "
    head += struct.pack(
        "<IHHIIHH", 16, 1, frames.shape[1], rate, rate * frames.nbytes // len(frames), 2, 16
    )
    return head + b"data" + struct.pack("<I", frames.nbytes) + frames.tobytes()


def wav_pcm(raw):
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE" and raw[36:40] == b"data", raw[:44]
    rate = struct.unpack("<I", raw[24:28])[0]
    return pcm(raw[44:]), rate


def tone(f, seconds=1.2, harmonics=(1.0,), noise=0.0, seed=1):
    t = np.arange(int(FS * seconds)) / FS
    x = sum(a * np.sin(2 * np.pi * f * (k + 1) * t) for k, a in enumerate(harmonics))
    if noise:
        x = x + np.random.default_rng(seed).normal(0, noise, len(t))
    x = x / max(1e-9, np.abs(x).max()) * 0.5
    return (x * 32767).astype("<i2").tobytes()


def freq_of(x, lo=30, hi=7000):
    """The strongest frequency of x, by a zero-padded FFT and a parabola."""
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 19))
    hz = np.fft.rfftfreq(1 << 19, 1 / FS)
    band = (hz >= lo) & (hz <= hi)
    k = int(np.argmax(np.where(band, spec, 0)))
    a, b, c = np.log(spec[k - 1 : k + 2] + 1e-12)
    return (k + 0.5 * (a - c) / (a - 2 * b + c)) * FS / (1 << 19)


def band_power(x, centre, width=0.06):
    spec = np.abs(np.fft.rfft(x)) ** 2
    hz = np.fft.rfftfreq(len(x), 1 / FS)
    return spec[(hz >= centre * (1 - width)) & (hz <= centre * (1 + width))].sum()


def frames_of(raw):
    return [json.loads(line) for line in raw.decode().splitlines()]


def heard(host, data, *args):
    """The frames that found a pitch, after the first 100 ms."""
    rc, raw = run(host, "pitch", "echo=1", *args, data=data)
    assert rc == 0
    return [f for f in frames_of(raw) if f["on"] and f["t"] > 0.1], len(frames_of(raw))


def ticks(x):
    """Where each tick starts and how loud its first 30 ms is. The metronome
    writes zeros between ticks; a tick is sound after at least 5 ms of zeros
    (a sine crossing zero leaves a zero sample now and then)."""
    sounding = np.abs(x) > 0
    edges = np.diff(np.r_[0, sounding.astype(int), 0])
    starts, ends = np.where(edges == 1)[0], np.where(edges == -1)[0]
    found = [starts[0]]
    for start, end in zip(starts[1:], ends[:-1], strict=True):
        if start - end >= 5 * FS // 1000:
            found.append(start)
    loud = [np.sqrt((x[t : t + 30 * FS // 1000] ** 2).mean()) for t in found]
    return np.array(found) / FS, np.array(loud)


def glide(f, seconds, vib_hz=0.0, vib_cents=0.0, drift_cents=0.0, level=0.5):
    """A tone whose pitch moves as asked: a vibrato, or a slide of drift_cents."""
    t = np.arange(int(FS * seconds)) / FS
    cents = drift_cents * t / seconds
    if vib_hz:
        cents = cents + vib_cents * np.sin(2 * np.pi * vib_hz * t)
    phase = 2 * np.pi * f * t + 2 * np.pi * f * np.cumsum(2 ** (cents / 1200) - 1) / FS
    return level * np.sin(phase)


def held(host, tone, after=1.0):
    """The last frame of the long-tone analysis of tone followed by silence."""
    rc, raw = run(
        host, "analyz", "hold", "echo=1", data=pcm_bytes(np.r_[tone, np.zeros(int(after * FS))])
    )
    assert rc == 0
    return frames_of(raw)


def pcm_bytes(x):
    return (np.clip(x, -1, 1) * 32000).astype("<i2").tobytes()


def test_a_steady_long_tone_scores_high_and_is_shown_while_it_is_sung(host):
    rows = held(host, glide(220, 4))
    singing = [r for r in rows if r["phase"] == "sing"]
    assert 215 <= len(singing) <= 230, len(singing)  # four seconds, a full window in
    assert rows[-1]["phase"] == "done"
    assert singing[-1]["dur"] == pytest.approx(3.98, abs=0.05)
    assert singing[115]["score"] == 100 and singing[115]["stars"] == 3, "scored from two seconds on"
    final = rows[-1]
    assert (final["off"], final["wob"], final["drift"], final["vib_hz"]) == (0, 0, 0, 0), final
    assert final["score"] == 100 and final["stars"] == 3
    track = np.array(singing[150]["track"])
    assert len(track) == 120 and np.abs(track[:, 1]).max() <= 1, "the last six seconds, flat"


@pytest.mark.parametrize("vib_hz", [5.0, 6.5])
def test_a_vibrato_is_reported_and_never_counted_against_the_note(host, vib_hz):
    final = held(host, glide(220, 4, vib_hz=vib_hz, vib_cents=18))[-1]
    assert abs(final["vib_hz"] - vib_hz) <= 0.3 and final["vib"] > 5, final
    assert final["wob"] < 5 and final["score"] >= 80, final


def test_what_the_long_tone_scores(host):
    flat = held(host, glide(220 * 2 ** (-20 / 1200), 4))[-1]
    assert flat["off"] == -20 and flat["score"] == 60, flat  # 2 a cent off
    sliding = held(host, glide(220, 4, drift_cents=30))[-1]
    assert sliding["off"] == pytest.approx(15, abs=2) and sliding["drift"] == pytest.approx(
        450, abs=30
    ), sliding
    assert sliding["wob"] < 3 and abs(sliding["score"] - 50) <= 2, (
        sliding
    )  # 30 for 15 cents, 20 for the slide
    wandering = held(host, glide(220, 4, vib_hz=1.0, vib_cents=25))[-1]
    assert wandering["vib_hz"] == 0 and wandering["wob"] > 20 and wandering["score"] < 70, wandering
    short = held(host, glide(220, 0.8))[-1]
    assert short["phase"] == "done" and short["score"] == 0, "under two seconds is not judged"
    breath = held(host, np.random.default_rng(9).normal(0, 0.03, 3 * FS))[-1]
    assert breath["phase"] == "idle" and breath["score"] == 0, "breath is not a note"


def test_the_range_counts_a_semitone_once_it_has_been_held(host):
    climb = np.concatenate(
        [glide(440 * 2 ** ((m - 69) / 12), 0.45) for m in range(45, 73)]
    )  # A2 up to C5
    rc, raw = run(host, "analyz", "range", "echo=1", data=pcm_bytes(climb))
    rows = frames_of(raw)
    final = rows[-1]
    assert (final["lo"], final["hi"], final["span"]) == (45, 72, 27), final
    assert final["voice"] == "男高音", final  # from A2 over 27 semitones
    halfway = rows[len(rows) // 2]
    assert halfway["lo"] == 45 and halfway["cur"] > 45 and halfway["hold"] > 0.3
    # a note passed through quickly is not held long enough to count
    passing = np.concatenate([glide(440 * 2 ** ((m - 69) / 12), 0.12) for m in range(45, 60)])
    assert (
        frames_of(run(host, "analyz", "range", "echo=1", data=pcm_bytes(passing))[1])[-1]["span"]
        == 0
    )
    noise = frames_of(
        run(
            host,
            "analyz",
            "range",
            "echo=1",
            data=pcm_bytes(np.random.default_rng(3).normal(0, 0.1, 2 * FS)),
        )[1]
    )[-1]
    assert (noise["lo"], noise["hi"], noise["voice"]) == (0, 0, "")
    child = np.concatenate([glide(440 * 2 ** ((m - 69) / 12), 0.45) for m in range(67, 80)])
    assert (
        frames_of(run(host, "analyz", "range", "echo=1", data=pcm_bytes(child))[1])[-1]["voice"]
        == "童声"
    )


def test_the_scope_tells_the_level_the_onsets_and_the_key(host):
    tone = np.r_[glide(1000, 1), np.zeros(int(0.3 * FS)), glide(440, 0.5)]
    rows = frames_of(run(host, "scope", "echo=1", data=pcm_bytes(tone))[1])
    assert len(rows) == 45, "25 frames a second"
    loud = rows[15]
    for key in ("db", "peakdb", "b", "p", "w", "c", "root", "minor", "conf", "cent", "hit", "h"):
        assert key in loud, key
    assert abs(loud["db"] + 9.0) < 1.5, loud["db"]  # a sine of 0.5
    assert loud["peakdb"] >= loud["db"] - 0.5, (
        loud["db"],
        loud["peakdb"],
    )  # the peak holds, then falls
    assert len(loud["b"]) == len(loud["p"]) == 32 and len(loud["w"]) == 64 and len(loud["c"]) == 12
    assert len(loud["h"]) == 80 and loud["h"][-1] == -60, "eight seconds back it was silent"
    assert rows[-1]["hit"] == 2, "one onset at the start, one after the pause"
    quiet = min(rows[26:38], key=lambda r: r["db"])  # the pause, once the window has left the tone
    # the level is gone at once; the bands fall away in 180 ms
    assert quiet["db"] < -100 and max(quiet["b"]) < 40, (quiet["db"], max(quiet["b"]))

    def chord(notes):
        return sum(glide(440 * 2 ** ((m - 69) / 12), 1) for m in notes) / len(notes)

    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    for notes, name, minor in [
        ((60, 64, 67), "C", 0),
        ((57, 60, 64), "A", 1),
        ((53, 57, 60), "F", 0),
        ((54, 57, 61), "F#", 1),
    ]:
        final = frames_of(run(host, "scope", "echo=1", data=pcm_bytes(chord(notes)))[1])[-1]
        assert (names[final["root"]], final["minor"]) == (name, minor), (notes, final)
        sounding = sorted(range(12), key=lambda i: -final["c"][i])[:3]
        assert sorted(sounding) == sorted(n % 12 for n in notes), (notes, final["c"])


def test_the_arithmetic_is_the_system_s(host):
    rc, raw = run(host, "selftest")
    assert rc == 0
    close = lambda got, want: abs(got - want) <= 1e-12 + 1e-12 * abs(want)  # noqa: E731
    for line in frames_of(raw):
        if "sin" in line:
            x = line["x"]
            assert close(line["sin"], math.sin(x)) and close(line["cos"], math.cos(x)), line
            assert close(line["sqrt"], math.sqrt(abs(x))) and close(line["tanh"], math.tanh(x)), (
                line
            )
            assert close(line["exp"], math.exp(x * 0.02 - 8)), line
        elif "log" in line:
            assert close(line["log"], math.log(line["x"])), line
        else:
            got, want = (
                line["atan2"],
                [
                    math.atan2(1, 1),
                    math.atan2(-1, 0.2),
                    math.atan2(0.3, -2),
                    math.atan2(-5, -0.5),
                    math.atan2(9, 0.01),
                ],
            )
            assert all(close(g, w) for g, w in zip(got, want, strict=True)), line
            # 0.999 to one place is 1.0: the rounding, not a cut-off
            assert line["fmt"] == [123.46, -0.004, 1.0, 7, 440.0], line


@pytest.mark.parametrize(
    "hz,harmonics,note",
    [
        (110.0, (1.0,), "A2"),
        (82.407, (1.0, 0.8, 0.6, 0.5, 0.4), "E2"),  # a guitar's low E
        (82.407, (0.3, 1.0, 0.9, 0.7, 0.5, 0.3), "E2"),  # its first harmonic weaker
        (123.47, (0.2, 1.0, 0.8), "B2"),
        (196.0, (1.0, 0.5, 0.9, 0.3), "G3"),
        (261.63, (1.0,), "C4"),
        (440.0, (1.0, 0.3), "A4"),
        (659.26, (1.0, 0.2), "E5"),
        (1318.51, (1.0,), "E6"),
    ],
)
def test_pitch_names_a_note_to_within_three_cents(host, hz, harmonics, note):
    on, total = heard(host, tone(hz, harmonics=harmonics, noise=0.002))
    assert len(on) >= 0.9 * total
    cents = [1200 * math.log2(f["fraw"] / hz) for f in on]
    assert abs(float(np.median(cents))) <= 3.0, (hz, cents)
    assert {f["note"] for f in on} == {note}
    assert on[-1]["clar"] > 0.9 and abs(on[-1]["f"] - hz) < hz * 0.01


@pytest.mark.parametrize("cents", [-45, -20, 20, 49])
def test_pitch_tells_how_far_out_of_tune_a_note_is(host, cents):
    hz = 220.0 * 2 ** (cents / 1200)
    on, _ = heard(host, tone(hz, noise=0.002))
    measured = [f["cents"] for f in on[len(on) // 3 :]]
    assert abs(float(np.median(measured)) - cents) <= 2.0, measured
    assert on[-1]["n"] == 57 and on[-1]["note"] == "A3"


def test_pitch_stays_silent_on_silence_and_on_noise(host):
    silence = b"\0\0" * FS
    assert heard(host, silence)[0] == []
    noise = (np.random.default_rng(5).normal(0, 3000, FS)).astype("<i2").tobytes()
    assert heard(host, noise)[0] == []
    quiet = (np.sin(2 * np.pi * 110 * np.arange(FS) / FS) * 20).astype("<i2").tobytes()
    assert heard(host, quiet)[0] == [], "under the noise floor of -48 dBFS"


def test_pitch_follows_a_melody(host):
    a, c, e = (
        np.sin(2 * np.pi * hz * np.arange(FS // 2) / FS) * 12000 for hz in (220.0, 261.63, 329.63)
    )
    rc, raw = run(
        host, "pitch", "echo=1", data=b"".join(x.astype("<i2").tobytes() for x in (a, c, e))
    )
    notes = [f["note"] for f in frames_of(raw) if f["on"] and f["t"] > 0.25]
    assert notes[:12] == ["A3"] * 12 and notes[-12:] == ["E4"] * 12


def test_pitch_writes_a_whole_state_file_and_only_every_nth_frame(host, tmp_path):
    state = tmp_path / "pitch.json"
    rc, raw = run(host, "pitch", "echo=1", "frame=4", f"o={state}", data=tone(110.0))
    assert rc == 0
    lines = frames_of(raw)
    assert [f["seq"] for f in lines] == list(range(4, 61, 4)), "every fourth of the 60 frames"
    text = state.read_text()
    assert text == raw.decode().splitlines()[-1] + "\n" or text == raw.decode().splitlines()[-1]
    last = json.loads(text)
    assert last["on"] == 1 and last["note"] == "A2" and abs(last["f"] - 110.0) < 1.0
    assert not (tmp_path / "pitch.json.tmp").exists(), "the rename leaves no temporary behind"


def test_scope_gives_the_wave_and_the_loudness_of_the_bands(host):
    rc, raw = run(host, "scope", "echo=1", "bands=24", data=tone(1000.0, seconds=1.0))
    rows = frames_of(raw)
    assert rc == 0 and len(rows) >= 22  # a second of sound, twenty-five frames of it
    live = rows[len(rows) // 2]
    assert len(live["w"]) == 64 and len(live["b"]) == 32
    assert all(-127 <= v <= 127 for v in live["w"]) and max(live["w"]) > 40, live["w"]
    centre = int(32 * math.log(1000 / 60) / math.log(7800 / 60))
    assert max(live["b"][centre - 1 : centre + 2]) >= 85, live["b"]
    assert sum(live["b"][: max(0, centre - 5)]) < 20 and sum(live["b"][centre + 6 :]) < 20
    rc, raw = run(host, "scope", "echo=1", data=b"\0\0" * FS)
    quiet = frames_of(raw)[-1]
    assert (
        quiet["rms"] == 0 and quiet["on"] == 0 and set(quiet["b"]) == {0} and set(quiet["w"]) == {0}
    )


@pytest.mark.parametrize(
    "args,want",
    [
        (["note=A4", "dur=1"], 440.0),
        (["midi=40", "dur=1"], 82.407),
        (["midi=69", "dur=1", "a4=432"], 432.0),
        (["midi=40", "dur=1", "a4=415"], 415.0 * 2 ** (-29 / 12)),
        (["f=261.63", "dur=1"], 261.63),
        (["midi=60", "dur=1", "timbre=organ"], 261.626),
        (["midi=64", "dur=1", "timbre=string"], 329.628),
        (["midi=60", "dur=0.5", "timbre=piano"], 261.626),
        (["midi=52", "dur=0.2", "timbre=pluck"], 164.814),
        (["midi=52", "dur=0.2", "timbre=guitar"], 164.814),
        (["midi=40", "dur=0.2", "timbre=guitar"], 82.407),
        (["midi=88", "dur=0.2", "timbre=guitar"], 1318.51),
        (["midi=45", "dur=1.5", "timbre=tanpura"], 110.0),
    ],
)
def test_every_timbre_plays_its_note_in_tune(host, args, want):
    rc, raw = run(host, "synth", "tone", "vol=0.8", *args)
    x = pcm(raw)
    assert rc == 0 and 0.15 < np.abs(x).max() <= 0.8, np.abs(x).max()
    middle = x[int(0.05 * FS) : int(0.35 * FS)]
    # the string and the tanpura are a few voices a few cents apart by design
    tolerance = 12 if "string" in args[-1] or "tanpura" in args[-1] else 6
    cents = abs(1200 * math.log2(freq_of(middle, want * 0.8, want * 1.25) / want))
    assert cents <= tolerance, (args, cents)


@pytest.mark.parametrize(
    "notes,want",
    [
        ("A#2", [46]),
        ("Bb3", [58]),
        ("D#2", [39]),
        ("c4", [60]),
        ("A#2,D#3,G#3,C#4", [46, 51, 56, 61]),
        ("Db4", [61]),
        ("60,64,67", [60, 64, 67]),
        ("60 64 67", [60, 64, 67]),
        ("C4,E4,G4", [60, 64, 67]),
    ],
)
def test_notes_are_named_by_number_with_sharps_or_with_flats(host, notes, want):
    rc, raw = run(host, "synth", "scale", f"notes={notes}", "dur=0.2", "gap=0.1")
    x = pcm(raw)
    assert rc == 0 and abs(len(x) / FS - (0.3 * len(want) - 0.1 + 0.5)) < 0.1, (notes, len(x) / FS)
    for i, m in enumerate(want):
        note = x[int((0.05 + 0.3 * i) * FS) : int((0.2 + 0.3 * i) * FS)]
        hz = 440 * 2 ** ((m - 69) / 12)
        assert abs(1200 * math.log2(freq_of(note, hz * 0.94, hz * 1.06) / hz)) <= 6, (notes, i, m)


def test_a_plucked_string_rings_and_gets_softer(host):
    rc, raw = run(host, "synth", "tone", "midi=52", "dur=0.2", "timbre=guitar")
    x = pcm(raw)
    assert 3.0 < len(x) / FS < 4.5
    loud = lambda a: np.sqrt((x[int(a * FS) : int((a + 0.1) * FS)] ** 2).mean())  # noqa: E731
    assert loud(0.05) > 2 * loud(2.5) > 0, "it decays, and is still there after 2.5 s"


def test_a_chord_has_its_notes_and_a_strum_staggers_them(host):
    rc, raw = run(host, "synth", "chord", "notes=C4,E4,G4", "dur=1.2")
    x = pcm(raw)
    spectrum = x[int(0.2 * FS) : int(1.0 * FS)]
    for hz in (261.63, 329.63, 392.0):
        assert band_power(spectrum, hz) > 0.1 * band_power(spectrum, 261.63)
    assert 0.2 < np.abs(x).max() <= 0.8
    assert np.sqrt((x[int(0.2 * FS) : int(1.0 * FS)] ** 2).mean()) > 0.2, "as loud as one note"
    rc, raw = run(
        host, "synth", "chord", "notes=E2,A2,D3,G3,B3,E4", "dur=0.3", "style=strum", "timbre=guitar"
    )
    y = pcm(raw)
    spectrum = y[int(0.3 * FS) : int(0.8 * FS)]
    for hz in (82.407, 110.0, 146.83, 196.0, 246.94, 329.63):
        assert band_power(spectrum, hz, 0.03) > 0.05 * band_power(spectrum, 196.0, 0.03), hz

    # A strum: the low E is alone at first, so its share of the sound is much larger then
    def share(part):
        return band_power(part, 82.407, 0.2) / band_power(part, 2000, 0.9)

    assert share(y[: int(0.012 * FS)]) > 2.5 * share(spectrum)


def test_a_scale_plays_up_and_back_down(host):
    rc, raw = run(
        host, "synth", "scale", "notes=C4,D4,E4,F4,G4,A4,B4,C5", "dur=0.25", "gap=0.05", "updown=1"
    )
    x = pcm(raw)
    assert 4.5 < len(x) / FS < 5.5
    assert abs(freq_of(x[int(0.05 * FS) : int(0.25 * FS)]) - 261.63) < 1
    assert abs(freq_of(x[int(4.25 * FS) : int(4.45 * FS)]) - 261.63) < 1, "back down to the tonic"
    assert abs(freq_of(x[int(2.15 * FS) : int(2.35 * FS)]) - 523.25) < 1


@pytest.mark.parametrize(
    "bpm,sig,sub",
    [
        (120, "4/4", 2),
        (60, "3/4", 4),
        (208, "4/4", 1),
        (20, "2/4", 1),
        (300, "7/8", 4),
        (100, "6/8", 1),
    ],
)
def test_the_metronome_keeps_time(host, tmp_path, bpm, sig, sub):
    cfg = tmp_path / "metro.cfg"
    cfg.write_text(f"bpm={bpm}\nsig={sig}\nsub={sub}\nstop=0\n")
    rc, raw = run(
        host,
        "synth",
        "metro",
        f"bpm={bpm}",
        f"sig={sig}",
        f"sub={sub}",
        "max=6",
        "pace=0",
        f"cfg={cfg}",
    )
    x = pcm(raw)
    assert rc == 0 and 5.9 < len(x) / FS < 6.1
    starts, loud = ticks(x)
    beats = {"4/4": 4, "3/4": 3, "2/4": 2, "7/8": 7, "6/8": 2}[sig]
    beat = 60 / bpm * (1.5 if sig == "6/8" else (0.5 if sig == "7/8" else 1.0))
    assert len(starts) > 6 / (beat / sub) - 2, (len(starts), bpm, sig)
    want = beat / sub
    assert np.abs(np.diff(starts) - want).max() < 1 / FS, np.diff(starts)
    for bar_start in range(0, len(starts) - beats * sub, beats * sub):
        if beat / sub < 0.04:  # ticks closer than 40 ms run into each other in this measure
            continue
        accented = loud[bar_start]
        rest = loud[bar_start + 1 : bar_start + beats * sub]
        # every bar opens on its strongest beat (7/8 has a second one on its fifth eighth)
        assert accented >= 0.98 * rest.max(), (sig, loud[bar_start : bar_start + beats * sub])
        assert accented > 1.15 * rest.min(), "and well above its weakest"


def test_the_metronome_follows_its_control_file(host, tmp_path):
    """A new tempo and a new bar start at the next beat; stop fades out at once."""
    cfg, state = tmp_path / "metro.cfg", tmp_path / "metro.json"
    cfg.write_text("bpm=90\nsig=3/4\nsub=1\nstop=0\n")
    rc, raw = run(
        host,
        "synth",
        "metro",
        "bpm=120",
        "sig=4/4",
        "sub=1",
        "max=2.6",
        "pace=0",
        f"cfg={cfg}",
        f"o={state}",
    )
    starts, _ = ticks(pcm(raw))
    assert abs(starts[0]) < 1e-9 and abs(starts[1] - 0.5) < 1e-9, (
        "the first beat is at the old tempo"
    )
    assert np.allclose(np.diff(starts)[1:], 60 / 90, atol=1e-4), starts
    kept = json.loads(state.read_text())
    assert kept["bpm"] == 90.0 and kept["beats"] == 3 and kept["beat"] == 1 and kept["bar"] == 2, (
        kept
    )
    cfg.write_text("bpm=120\nsig=4/4\nsub=1\nstop=1\n")
    rc, raw = run(
        host, "synth", "metro", "bpm=120", "sig=4/4", "sub=1", "max=3", "pace=0", f"cfg={cfg}"
    )
    x = pcm(raw)
    assert rc == 0 and 0.05 < len(x) / FS < 0.2, (
        f"it stopped after {len(x) / FS:.2f} s, not after a bar"
    )
    assert np.abs(x[-4:]).max() <= 8 / 32768, (
        "the end is silence: it faded (40 dB down in its last 60 ms)"
    )
    assert run(host, "synth", "metro", "sig=no/such", "max=0.1")[0] == 0, "an unknown bar is 4/4"


def test_the_metronome_does_not_run_ahead_of_the_speaker(host):
    started = time.monotonic()
    rc, raw = run(host, "synth", "metro", "bpm=120", "max=1.2", "pace=0.2")
    took = time.monotonic() - started
    x = pcm(raw)
    assert rc == 0 and abs(len(x) / FS - 1.2) < 0.001
    assert took >= 0.7, f"1.2 s of sound took {took:.2f} s: it ran ahead of the speaker"


@pytest.mark.parametrize("timbre", ["sine", "organ", "string", "tanpura"])
def test_the_drone_holds_its_note_until_it_is_stopped(host, tmp_path, timbre):
    cfg, state = tmp_path / "drone.cfg", tmp_path / "drone.json"
    cfg.write_text("stop=0\nvol=0.5\n")
    rc, raw = run(
        host,
        "synth",
        "drone",
        f"timbre={timbre}",
        "midi=45",
        "max=2",
        "pace=0",
        f"cfg={cfg}",
        f"o={state}",
    )
    x = pcm(raw)
    assert rc == 0 and 1.95 < len(x) / FS < 2.05
    assert 0.05 < np.sqrt((x**2).mean()) < 0.5 and np.abs(x).max() < 0.95
    if timbre != "tanpura":
        assert abs(1200 * math.log2(freq_of(x, 80, 150) / 110.0)) < 6
    else:
        assert band_power(x, 110.0) > 0.2 * band_power(x, 165.0), (
            "the fifth and the root are both there"
        )


@pytest.fixture(scope="session")
def voices(host):
    t = np.arange(2 * FS) / FS
    glottal = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 220 * t))
    voice = (
        0.6 * np.sin(2 * np.pi * 700 * t) * glottal + 0.4 * np.sin(2 * np.pi * 1220 * t) * glottal
    )
    voice *= 0.5 + 0.5 * np.clip(np.sin(2 * np.pi * 3 * t) * 3, 0, 1)  # la, la, la
    data = wav(voice / np.abs(voice).max() * 0.6)
    rc, raw = run(host, "fx-list")
    return {name: run(host, "fx", name, data=data)[1] for name in json.loads(raw)["effects"]}


def test_the_thirteen_voices_are_listed_in_the_order_of_the_page(host):
    rc, raw = run(host, "fx-list")
    listed = json.loads(raw)
    assert rc == 0 and listed["ids"] == list(range(1, 14))
    assert listed["effects"] == [
        "original",
        "squeak",
        "duck",
        "alien",
        "robot",
        "choir",
        "echo",
        "ghost",
        "water",
        "drunk",
        "phone",
        "reverse",
        "deep",
    ]


# (name, length as a share of the take, where the voice's strongest line went, in ratios)
VOICES = [
    ("original", 1.0, 1.0),
    ("squeak", 1 / 1.45, 1.45),  # fast, tiny, squeaky
    ("duck", 1 / 1.3, None),  # squeezed through a beak
    ("alien", 1 / 1.12, None),  # ring modulation and sliding
    ("robot", 1.0, None),  # ring modulation: the pitch is gone on purpose
    ("choir", 1.0, 1.0),
    ("echo", 1 / 1.15, 1.15),
    ("ghost", 1 / 0.85, 0.85),  # a vibrato of 3% around it
    ("water", 1 / 0.75, 0.75),
    ("drunk", 1.0, None),  # swaying
    ("phone", 1 / 1.02, 1.02),
    ("reverse", 1.0, 1.0),
    ("deep", 1 / 0.62, 0.62),
]


@pytest.mark.parametrize("name,length,ratio", VOICES)
def test_every_voice_is_as_loud_as_the_next_and_never_clips(host, voices, name, length, ratio):
    y, rate = wav_pcm(voices[name])
    assert rate == FS
    assert abs(len(y) / (2 * FS) - length) < 0.03, len(y) / FS
    rms = np.sqrt((y**2).mean())
    assert 0.085 < rms < 0.105 and np.abs(y).max() <= 0.9, (rms, np.abs(y).max())
    if ratio:
        # the voice's strongest line, the 700 Hz formant of "la", has moved by the ratio
        source, _ = wav_pcm(voices["original"])
        line = freq_of(source[FS // 2 : FS // 2 + FS], 600, 800)
        got = freq_of(y[len(y) // 4 : len(y) // 4 + FS], line * ratio * 0.93, line * ratio * 1.07)
        assert abs(1200 * math.log2(got / (line * ratio))) <= 70, (name, got, line * ratio)


def test_a_voice_answers_to_its_number_and_to_its_name(host, voices):
    for number, name in [(1, "original"), (2, "squeak"), (10, "drunk"), (13, "deep")]:
        take = wav(wav_pcm(voices["original"])[0])
        by_number, _ = wav_pcm(run(host, "fx", str(number), data=take)[1])
        by_name, _ = wav_pcm(voices[name])
        assert len(by_number) == len(by_name), (number, name)
    assert run(host, "fx", "14", data=take)[0] == 2
    assert run(host, "fx", "nosuchvoice", data=take)[0] == 2


def center_hz(y):
    spec = np.abs(np.fft.rfft(y)) ** 2
    hz = np.fft.rfftfreq(len(y), 1 / FS)
    return float((spec * hz).sum() / spec.sum())


def test_the_voices_sound_like_what_they_are(voices):
    """A few of the numbers of the design's section 7 that a signal can show."""
    duck, _ = wav_pcm(voices["duck"])
    middle = duck[len(duck) // 3 : len(duck) // 3 + FS]
    loud = np.convolve(np.abs(middle), np.ones(16) / 16, mode="same")  # a 1 ms envelope
    swings = (loud.max() - loud.min()) / (loud.max() + loud.min())
    assert swings > 0.3, f"the duck flutters: {swings:.2f}"
    phone, _ = wav_pcm(voices["phone"])
    power = np.abs(np.fft.rfft(phone)) ** 2
    hz = np.fft.rfftfreq(len(phone), 1 / FS)
    assert power[hz > 4500].sum() < power.sum() * 10 ** (-2.8), "the handset band ends by 3.3 kHz"
    water, _ = wav_pcm(voices["water"])
    assert center_hz(water) <= 700, "muffled"
    squeak, _ = wav_pcm(voices["squeak"])
    assert center_hz(squeak) > center_hz(wav_pcm(voices["original"])[0]), (
        "the squeak is the brighter one"
    )


def test_reverse_says_it_backwards(voices):
    source, _ = wav_pcm(voices["original"])
    y, _ = wav_pcm(voices["reverse"])
    # the syllables come three to the second: the last third of the voice is now first
    head = np.sqrt((source[: FS // 3] ** 2).mean())
    tail = np.sqrt((source[-FS // 3 :] ** 2).mean())
    y_head = np.sqrt((y[: FS // 3] ** 2).mean())
    y_tail = np.sqrt((y[-FS // 3 :] ** 2).mean())
    assert (head > tail) == (y_head < y_tail)


def test_level_and_info_read_a_recording_being_made(host):
    x = np.sin(2 * np.pi * 220 * np.arange(FS) / FS) * 0.5
    rc, raw = run(host, "info", data=wav(x))
    assert json.loads(raw) == {"ok": True, "dur": 1.0, "rate": FS}
    quiet_then_loud = np.r_[np.zeros(FS), x]
    rc, raw = run(host, "level", "tail_ms=200", data=wav(quiet_then_loud))
    assert json.loads(raw) == {"ok": True, "level": 0.5, "dur": 2.0}, raw
    rc, raw = run(host, "level", data=b"")
    assert rc == 3 and json.loads(raw) == {"ok": False}
    # A recorder that was stopped leaves sizes that lie: the data runs to the end.
    whole = wav(quiet_then_loud)
    stale = whole[:4] + struct.pack("<I", 100) + whole[8:40] + struct.pack("<I", 100) + whole[44:]
    assert json.loads(run(host, "info", data=stale)[1])["dur"] == 2.0
    assert len(wav_pcm(run(host, "fx", "original", data=stale)[1])[0]) == 2 * FS


def test_fx_reads_the_wavs_the_pen_writes(host):
    x = np.sin(2 * np.pi * 220 * np.arange(FS) / FS) * 0.5
    plain = wav(x)
    listing = b"RIFF" + struct.pack("<I", 36 + len(plain) - 44 + 10) + b"WAVE"
    listing += b"LIST" + struct.pack("<I", 5) + b"abcde\0"  # an odd chunk, padded to even
    for data in (plain, listing + plain[12:], wav(np.stack([x, 0.5 * x], 1)), plain[44:]):
        args = ["fx", "original"] + ([] if data is not plain[44:] else ["raw=1"])
        rc, raw = run(host, *args, data=data)
        assert rc == 0
        if data is plain[44:]:
            assert len(raw) == 2 * FS, "raw in, raw out"
        else:
            y, rate = wav_pcm(raw)
            assert rate == FS and len(y) == FS
            assert abs(freq_of(y, 200, 240) - 220) < 0.5
    rc, raw = run(host, "fx", "nosuchvoice", data=plain)
    assert rc == 2 and raw == b""
    assert run(host, "fx", "original", data=wav(x[:20]))[0] == 3, "too short to be a voice"


def test_pentools_is_a_standalone_aarch64_executable():
    raw = ENGINE.read_bytes()
    e_type, e_machine, _, e_entry, phoff = struct.unpack_from("<HHIQQ", raw, 16)
    phnum = struct.unpack_from("<H", raw, 56)[0]
    assert e_type == 2 and e_machine == 183, "an executable for aarch64"
    assert e_entry > 0x10000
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
    not (list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs rust-lld, the linker the pen build uses",
)
def test_the_committed_engine_is_what_the_committed_sources_build(tmp_path):
    for source in SRC.iterdir():
        if source.suffix in (".c", ".h") or source.name == "build.sh":
            (tmp_path / source.name).write_bytes(source.read_bytes())
    built = subprocess.run(
        ["bash", str(tmp_path / "build.sh")], capture_output=True, text=True, check=True
    )
    assert "ELF 64-bit LSB executable, ARM aarch64" in built.stdout
    assert (tmp_path / "pentools").read_bytes() == ENGINE.read_bytes()


# ---- ts: a transport stream in, its elementary stream out ----

AUDIO_PID, VIDEO_PID, PMT_PID = 0x101, 0x102, 0x1001


def ts_packet(pid, payload=b"", pusi=False, adaptation=None):
    """One 188-byte packet. `adaptation` is the flags and their bytes; the field is
    stuffed so that the packet is full, the way an encoder pads a PES packet's end."""
    head = bytes([0x47, (0x40 if pusi else 0) | (pid >> 8), pid & 0xFF])
    if adaptation is None:
        return head + b"\x10" + payload.ljust(184, b"\xff")
    if not payload:  # an adaptation field and nothing else
        return head + b"\x20" + bytes([183]) + adaptation.ljust(183, b"\xff")
    stuffing = 183 - len(adaptation) - len(payload)
    assert stuffing >= 0
    field = (
        bytes([len(adaptation) + stuffing]) + adaptation + b"\xff" * stuffing
    )  # its length, then itself
    return head + bytes([0x30]) + field + payload


def pes_header(stream_id, payload, pts=True):
    body = b"\x21\x00\x00\x00\x00" if pts else b""  # a presentation time stamp
    return (
        bytes([0, 0, 1, stream_id])
        + struct.pack(">H", len(payload) + len(body))
        + (b"\x80\x80" if pts else b"\x80\x00")
        + bytes([len(body)])
        + body
    )


def split(payload, size):
    return [payload[i : i + size] for i in range(0, len(payload), size)]


def build_ts(payload, second_stream=True):
    """A transport stream of `payload` as one audio elementary stream, the way an
    encoder sends one: each PES packet is cut over whole packets, its last packet
    padded through the adaptation field, one middle packet carrying an adaptation
    field too; tables, null packets and a packet with no payload are mixed in,
    and a video stream starts after the first audio PES packet."""
    out = bytearray()
    table = b"\x00\x00\xb0\x0d\x00\x01\xc1\x00\x00" + b"\x00" * 9  # a pointer, then a section
    for n, chunk in enumerate(split(payload, 1200)):
        header = pes_header(0xC0, chunk, pts=n % 2 == 0)
        body = header + chunk
        # The first packet holds the PES header and as much as fits after it.
        cuts = [header + body[len(header) : 184], body[184:364]] + split(body[364:], 184)
        out += ts_packet(0x0000, table, pusi=True)
        out += ts_packet(PMT_PID, table, pusi=True)
        out += ts_packet(0x1FFF, b"", pusi=False)
        if n % 3 == 0:
            out += ts_packet(AUDIO_PID, b"", adaptation=b"\x50" + bytes(range(6)))  # no payload
        for k, piece in enumerate(cuts):
            last = k == len(cuts) - 1
            out += ts_packet(
                AUDIO_PID,
                piece,
                pusi=k == 0,
                adaptation=b"\x00" if (k == 1 or (last and len(piece) < 184)) else None,
            )
        if second_stream and n == 1:
            out += ts_packet(VIDEO_PID, pes_header(0xE0, b"\x00" * 40) + b"\x00" * 40, pusi=True)
            out += ts_packet(VIDEO_PID, b"\x11" * 184)
    return bytes(out)


def test_ts_takes_the_packets_apart_and_gives_the_elementary_stream(host):
    payload = bytes((i * 7 + 3) & 0xFF for i in range(9000))
    rc, out = run(host, "ts", data=build_ts(payload))
    assert rc == 0 and out == payload


def test_ts_finds_its_step_again_after_junk(host):
    payload = bytes((i * 13) & 0xFF for i in range(3000))
    # With auto=0 the input is taken for a transport stream whatever its start.
    rc, out = run(host, "ts", "auto=0", data=b"junk bytes" + build_ts(payload))
    assert rc == 0 and out == payload


def test_ts_passes_a_stream_that_is_not_a_transport_stream(host):
    # The Shanghai, Guangzhou and Shenzhen stations are bare AAC frames already.
    adts = b"\xff\xf1\x4c\x80" + bytes((i * 5) & 0xFF for i in range(9000))
    for data in (adts, adts[:600], b"\x47 only one sync byte", b""):
        rc, out = run(host, "ts", data=data)
        assert rc == 0 and out == data


def test_ts_leaves_the_choice_of_the_stream_to_the_first_one_and_drops_what_is_not_its_payload(
    host,
):
    payload = bytes(range(256)) * 6
    # A continuation before the first PES start is nobody's: the output starts at a frame.
    rc, out = run(host, "ts", data=ts_packet(AUDIO_PID, b"\x99" * 184) + build_ts(payload))
    assert rc == 0 and out == payload
    rc, out = run(host, "ts", data=build_ts(payload, second_stream=False))
    assert rc == 0 and out == payload
    # Three packets short of a whole one: a partial packet at the end writes nothing.
    rc, out = run(host, "ts", data=build_ts(payload) + ts_packet(AUDIO_PID, b"\x00" * 184)[:100])
    assert rc == 0 and out == payload
