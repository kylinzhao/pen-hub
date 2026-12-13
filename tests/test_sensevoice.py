"""The real recogniser: built from the settings, what it hears, what it refuses.

The clips that must transcribe to nothing are built here, seeded, so the
checks are deterministic and offline; the fixtures are the positive control.
"""

from pathlib import Path

import numpy as np
import pytest

from pen_hub.config import Settings
from pen_hub.sensevoice import (
    MODEL_FILE,
    TOKENS_FILE,
    SenseVoiceAsr,
    _is_silent,
    _sayable,
)
from pen_hub.wav import parse_wav
from tests.test_wav import wav_bytes

MODEL_DIR = Path("models/sensevoice")
MODEL_PRESENT = (MODEL_DIR / MODEL_FILE).is_file() and (MODEL_DIR / TOKENS_FILE).is_file()
FIXTURES = Path(__file__).resolve().parent / "fixtures/asr"

SPEECH_CASES = [
    ("shiji_dian.wav", "现在几点"),
    ("mingtian_mai_niunai.wav", "明天买牛奶"),
    ("konglong_weishenme_miejue.wav", "恐龙为什么会灭绝"),
]

# The seeded clips the SILENCE_RMS comment measured, plus an empty data chunk.
NO_SPEECH_CASES = [
    ("0.2 s of zeros", bytes(int(0.2 * 32000))),
    ("0.5 s of zeros", bytes(int(0.5 * 32000))),
    ("2 s of zeros", bytes(int(2 * 32000))),
    (
        "1 s of room-level noise, rms 0.001",
        np.random.default_rng(1).integers(-60, 61, 16000).astype(np.int16).tobytes(),
    ),
    (
        "1 s of loud noise, rms 0.142",
        np.random.default_rng(2).integers(-8000, 8001, 16000).astype(np.int16).tobytes(),
    ),
    (
        "1 s of speech-level noise, rms 0.091",
        np.random.default_rng(3).normal(0, 3000, 16000).astype(np.int16).tobytes(),
    ),
    ("an empty data chunk", b""),
]


def test_a_missing_model_directory_is_named_in_the_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(FileNotFoundError, match="PEN_HUB_ASR_MODEL_DIR"):
        SenseVoiceAsr.from_settings(Settings(asr_model_dir="nowhere"))


def test_where_the_silence_floor_sits():
    def rng_pcm(seed: int, low: int, high: int, size: int = 16000) -> bytes:
        return np.random.default_rng(seed).integers(low, high + 1, size).astype(np.int16).tobytes()

    assert _is_silent(parse_wav(wav_bytes(pcm=bytes(int(0.2 * 32000)))))
    assert _is_silent(parse_wav(wav_bytes(pcm=bytes(int(2 * 32000)))))
    assert not _is_silent(parse_wav(wav_bytes(pcm=rng_pcm(1, -60, 60))))
    assert not _is_silent(parse_wav(wav_bytes(pcm=rng_pcm(2, -8000, 8000))))
    assert not _is_silent(parse_wav((FIXTURES / "shiji_dian.wav").read_bytes()))


def test_what_the_sayable_rule_accepts():
    for _, expected in SPEECH_CASES:
        assert _sayable(expected)
    assert _sayable("hello 3")

    assert not _sayable("그")
    assert not _sayable("")
    assert not _sayable("。！？")


@pytest.mark.skipif(
    not MODEL_PRESENT, reason="the SenseVoice model is not fetched; run scripts/fetch_sensevoice.py"
)
async def test_the_real_model_transcribes_speech_and_stays_silent_without_it():
    asr = SenseVoiceAsr.from_settings(Settings())

    for name, expected in SPEECH_CASES:
        wav = (FIXTURES / name).read_bytes()

        heard = await asr.transcribe(wav)

        assert heard == expected, f"{name}: heard {heard!r}, expected {expected!r}"

    for name, pcm in NO_SPEECH_CASES:
        wav = wav_bytes(pcm=pcm)

        heard = await asr.transcribe(wav)

        assert heard == "", f"{name}: heard {heard!r}, expected nothing"
