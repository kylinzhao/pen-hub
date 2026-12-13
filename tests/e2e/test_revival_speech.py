"""The speech route gives the pen MP3 in a woman's voice, whatever the network does.

The stock app saves what /apis/tts/v1/synthesize returns and plays it
(PROTOCOL_REPORT.md, section 4.6). edge-tts reached Microsoft's service 5 of 5
times from the home network (brief section 5). Upstream's second choice was
Windows speech through PowerShell, which left a Mac with a 660 Hz tone.

The checks drive the route with edge-tts swapped for sim.fake_speech, and put a
scripted `say` on the PATH that writes a 440 Hz tone. The MP3 is then decoded
with the real ffmpeg, so the frequency tells which of the three made it.
"""

import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from pen_hub import revival
from tests.revival_rig import Gateway

FFMPEG = shutil.which("ffmpeg")
NEEDS_FFMPEG = pytest.mark.skipif(not FFMPEG, reason="ffmpeg is not on the PATH")

VOICES = [
    ("zh-cmn-Hans-CN", "zh-CN-XiaoxiaoNeural"),
    ("en-US", "en-US-AriaNeural"),
    ("ja-JP", "ja-JP-NanamiNeural"),
    ("fr-FR", "fr-FR-DeniseNeural"),
]
SENTENCE = "家里的大脑现在没有回应，请稍后再问一次。"

SAY_SCRIPT = """#!/bin/sh
# Shaped like the two calls the gateway makes: `say -v ?` and `say -v NAME -o OUT TEXT`.
if [ "$2" = "?" ]; then
    printf '%s\\n' "$FAKE_SAY_LISTING"
    exit 0
fi
    echo "$2" >> "$FAKE_SAY_LOG"
cp "$FAKE_SAY_AUDIO" "$4"
"""


@pytest.fixture(autouse=True)
def voices_read_again():
    """The gateway reads `say -v '?'` once per process, because a Mac's voices
    do not change while it runs. These checks put a different `say` on the PATH."""
    revival._installed_say_voices.cache_clear()
    yield
    revival._installed_say_voices.cache_clear()


def decode(mp3: bytes) -> tuple[int, float]:
    """The dominant frequency in Hz and the length in seconds of an MP3."""
    raw = subprocess.run(
        [
            FFMPEG,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-f",
            "s16le",
            "-ar",
            "16000",
            "pipe:1",
        ],
        input=mp3,
        capture_output=True,
        check=True,
    ).stdout
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64)
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return int(np.argmax(spectrum) * 16000 / len(samples)), len(samples) / 16000


def scripted_say(tmp_path, monkeypatch, listing: str) -> Path:
    """Put a `say` on the PATH that lists `listing` and, for any text, writes a
    half second of 440 Hz. Return the file it notes the voice asked for in."""
    audio = tmp_path / "say.aiff"
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            audio,
        ],
        check=True,
    )
    log = tmp_path / "voices.txt"
    program = tmp_path / "bin"
    program.mkdir()
    (program / "say").write_text(SAY_SCRIPT)
    (program / "say").chmod(0o755)
    monkeypatch.setenv("PATH", f"{program}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_SAY_LISTING", listing)
    monkeypatch.setenv("FAKE_SAY_AUDIO", str(audio))
    monkeypatch.setenv("FAKE_SAY_LOG", str(log))
    return log


@pytest.mark.parametrize(("language_code", "voice"), VOICES)
async def test_edge_tts_is_asked_for_a_woman_s_voice_of_the_language(language_code, voice):
    async with Gateway() as gateway:
        speech = await gateway.speak(SENTENCE, language_code)

    assert speech == gateway.speech.edge.audio
    assert gateway.speech.edge.asked == [{"text": SENTENCE, "voice": voice, "rate": "+0%"}]


@NEEDS_FFMPEG
@pytest.mark.parametrize(("language_code", "voice"), VOICES)
async def test_when_edge_tts_is_down_say_reads_in_a_woman_s_voice_of_the_language(
    tmp_path, monkeypatch, language_code, voice
):
    listing = f"{voice}            xx_XX    # fake\n" + "".join(
        f"{name}            xx_XX    # fake\n"
        for name in ("Tingting", "Meijia", "Samantha", "Karen", "Kyoko", "Amélie")
    )
    log = scripted_say(tmp_path, monkeypatch, listing)
    async with Gateway() as gateway:
        gateway.speech.edge.down = True

        speech = await gateway.speak(SENTENCE, language_code)

    expected = {
        "zh-cmn-Hans-CN": "Tingting",
        "en-US": "Samantha",
        "ja-JP": "Kyoko",
        "fr-FR": "Amélie",
    }
    assert log.read_text().split() == [expected[language_code]]
    assert decode(speech)[0] == pytest.approx(440, abs=15)


@NEEDS_FFMPEG
@pytest.mark.parametrize(
    ("language_code", "listing"),
    [
        ("de-DE", "Kyoko            ja_JP    # fake\n"),
        ("ja-JP", "Tingting            zh_CN    # fake\n"),
    ],
    ids=["no voice known for the language", "that voice is not installed"],
)
async def test_with_no_voice_to_read_it_the_pen_gets_the_tone(
    tmp_path, monkeypatch, language_code, listing
):
    scripted_say(tmp_path, monkeypatch, listing)
    async with Gateway() as gateway:
        gateway.speech.edge.down = True

        speech = await gateway.speak(SENTENCE, language_code)

    assert decode(speech)[0] == pytest.approx(660, abs=15)
    assert decode(speech)[1] == pytest.approx(0.35, abs=0.05)


@NEEDS_FFMPEG
async def test_without_say_on_the_machine_the_pen_still_gets_the_tone(monkeypatch):
    monkeypatch.setenv("PATH", str(Path(FFMPEG).parent))
    async with Gateway() as gateway:
        gateway.speech.edge.down = True

        speech = await gateway.speak(SENTENCE, "zh-cmn-Hans-CN")

    assert decode(speech)[0] == pytest.approx(660, abs=15)


@pytest.mark.skipif(shutil.which("say") is None or not FFMPEG, reason="needs macOS say and ffmpeg")
@pytest.mark.parametrize(
    ("language_code", "sentence"),
    [
        ("zh-cmn-Hans-CN", SENTENCE),
        ("en-US", "The brain at home is not answering right now. Please ask again later."),
        ("ja-JP", "家の脳が今、応答していません。少し後でもう一度聞いてください。"),
        ("fr-FR", "Le cerveau de la maison ne répond pas pour le moment. Réessayez plus tard."),
    ],
)
async def test_the_real_say_reads_each_language_when_edge_tts_is_down(language_code, sentence):
    """Needs the macOS voice for the language. It skips where none is installed."""
    if revival._say_voice(language_code) is None:
        pytest.skip(f"this Mac has no say voice for {language_code}")
    async with Gateway() as gateway:
        gateway.speech.edge.down = True

        speech = await gateway.speak(sentence, language_code)

    hz, seconds = decode(speech)
    assert seconds > 0.6, f"{seconds:.2f} s is not a sentence"
