"""The streaming endpoint hears the pen. 问百科 (R3) and 对话翻译 (R4) both start there.

Brief section 5: SenseVoice for zh, en, ja, ko and yue, faster-whisper for the
rest. The hub measured that a clip with no speech decodes to junk unless it is
stopped first (commit 45e5775), so the gateway keeps that rule. Upstream's
warmup downloaded the whisper model at startup behind a comment saying it would
not (sogou_revival_server.py:236-244), so that model loads only when a language
needs it.
"""

import re
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from pen_hub.wav import parse_wav
from tests.revival_rig import Gateway
from tests.test_sensevoice import NO_SPEECH_CASES

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "asr"
MODEL_DIR = ROOT / "models" / "sensevoice"
MODEL_PRESENT = (MODEL_DIR / "model.int8.onnx").is_file() and (MODEL_DIR / "tokens.txt").is_file()
NEEDS_MODEL = pytest.mark.skipif(
    not MODEL_PRESENT, reason="the SenseVoice model is not fetched; run scripts/fetch_sensevoice.py"
)

CASES = [
    ("shiji_dian.wav", "现在几点"),
    ("mingtian_mai_niunai.wav", "明天买牛奶"),
    ("konglong_weishenme_miejue.wav", "恐龙为什么会灭绝"),
]


def pcm_of(name: str) -> bytes:
    return parse_wav((FIXTURES / name).read_bytes()).pcm


@NEEDS_MODEL
async def test_the_endpoint_hears_the_three_fixtures_with_sensevoice():
    async with Gateway(asr_model_dir=str(MODEL_DIR)) as gateway:
        for name, expected in CASES:
            heard = await gateway.hear(pcm_of(name), "zh-cmn-Hans-CN")

            assert heard == expected, f"{name}: heard {heard!r}, expected {expected!r}"

        assert gateway.speech.whisper.loaded == []
        health = (await gateway.http.get("/health")).json()
        assert health["asr_backend"] == "sensevoice"


@NEEDS_MODEL
async def test_tap_to_ask_ends_when_the_server_hears_the_pause():
    async with Gateway(asr_model_dir=str(MODEL_DIR)) as gateway:
        heard = await gateway.hear(pcm_of("shiji_dian.wav"), "zh-cmn-Hans-CN", tap_to_ask=True)

    assert heard == "现在几点"


@NEEDS_MODEL
async def test_a_clip_with_no_speech_transcribes_to_nothing():
    """The clips the hub measured on this model (tests/test_sensevoice.py). Two
    legs stop them: the energy floor and the rule for a script the pen cannot
    read. 0.5 s of zeros needs the first, loud noise the second."""
    async with Gateway(asr_model_dir=str(MODEL_DIR)) as gateway:
        for name, pcm in NO_SPEECH_CASES:
            heard = await gateway.hear(pcm, "zh-cmn-Hans-CN")

            assert heard == "", f"{name}: heard {heard!r}, expected nothing"


async def test_a_language_outside_sensevoice_is_heard_by_faster_whisper():
    async with Gateway(whisper_model="small") as gateway:
        gateway.speech.whisper.says["fr"] = "Bonjour, comment allez-vous ?"
        assert gateway.speech.whisper.loaded == []

        heard = await gateway.hear(bytes(32000), "fr-FR")

        assert heard == "Bonjour, comment allez-vous ?"
        assert gateway.speech.whisper.loaded == [("small", "cpu", "int8")]
        assert gateway.speech.whisper.asked == ["fr"]
        health = (await gateway.http.get("/health")).json()
        assert health["asr_backend"] == "none"


WHISPER_CACHE = (
    Path.home() / ".cache" / "huggingface" / "hub" / "models--Systran--faster-whisper-base"
)
FRENCH = "Bonjour, aujourd'hui il fait très beau et nous allons au parc."


def _french_clip() -> bytes:
    """FRENCH spoken by macOS `say` in a French voice, as 16 kHz S16 LE."""
    with tempfile.TemporaryDirectory() as scratch:
        aiff = f"{scratch}/speech.aiff"
        subprocess.run(["say", "-v", "Amélie", "-o", aiff, FRENCH], check=True, capture_output=True)
        return subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                aiff,
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "pipe:1",
            ],
            check=True,
            capture_output=True,
        ).stdout


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w ]", " ", text.lower()).split()


async def test_the_real_whisper_model_hears_french():
    """The real library on real, synthesized speech. It needs macOS `say` with a
    French voice, ffmpeg, and the `base` model already in the Hugging Face
    cache, so it never downloads. It skips without them."""
    if not any(WHISPER_CACHE.glob("snapshots/*/model.bin")):
        pytest.skip("the whisper base model is not in the Hugging Face cache")
    try:
        clip = _french_clip()
    except (OSError, subprocess.CalledProcessError) as error:
        pytest.skip(f"this Mac cannot speak French with say and ffmpeg: {error}")

    async with Gateway(real_whisper=True) as gateway:
        started = time.monotonic()
        heard = await gateway.hear(clip, "fr-FR")
        seconds = time.monotonic() - started

    assert _words(heard) == _words(FRENCH)
    assert seconds < 30, f"{seconds:.1f} s for {len(clip) / 32000:.1f} s of speech"
