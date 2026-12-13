"""The SpeechToText port on SenseVoiceSmall int8, run on the hub's own CPU.

The pen sends one whole WAV per push-to-talk; SenseVoice is an offline
recogniser that decodes a clip in one shot. The recogniser object is loaded
once per adapter and is not documented thread-safe, so one adapter runs one
decode at a time (`_gate`); the decode itself runs in a worker thread, the
way HermesAgent's HTTP does, because it would otherwise hold the event loop
for the whole clip. Construction loads the model and blocks for seconds, so
`Hub.start` builds this adapter in a worker thread too. A clip that carries
no speech returns the empty string, which a voice turn answers with
`turns.NOT_HEARD`. The revival gateway reuses the adapter from its own worker
thread through `transcribe_blocking`.
"""

from __future__ import annotations

import asyncio
import re
import threading
from pathlib import Path

import numpy as np

from pen_hub.config import Settings
from pen_hub.wav import PcmWav, parse_wav

MODEL_FILE = "model.int8.onnx"
TOKENS_FILE = "tokens.txt"

# Measured on the fixtures: with ITN the recogniser appends sentence
# punctuation (现在几点？); with it off the transcript is exactly the words
# spoken, which is what Hermes, the memos and the screen all take.
USE_ITN = False

# A push-to-talk with nothing said in it must transcribe to "", or Hermes
# gets a 9 s agent run for noise and the pen a baffling answer. Two cheap
# legs, chosen by measurement on this model (num_threads=2, language auto,
# ITN off), no VAD:
#
# - Upstream's own gate is an energy floor, rms < 0.0008
#   (vibe-coding-wand host-bridge/asr_engine.py, the gate "if rms < 0.0008").
#   Measured: every zeros clip (rms 0.0) decodes to junk - '' at 0.2 s, 嗯 at
#   0.5 s, 그 at 2 s - and the floor catches them all before the decode.
#   Room-level noise passes it (uniform +/-60 has rms 0.00107), which is why
#   the floor alone is not enough.
# - Every noise clip then decodes to junk in a script this product cannot
#   say: uniform +/-60 (rms 0.00107), +/-8000 (rms 0.142) and speech-level
#   gaussian (sd 3000, rms 0.091) all decode to 그. A transcript with no CJK
#   ideograph and no ASCII letter or digit carries nothing sayable - the pen
#   speaks Chinese and names English brands. This is a script rule, not a
#   blacklist.
#
# Measured and rejected: result.lang is no gate, the 0.5 s zeros clip
# reports <|zh|> with 嗯; result.event is <|Speech|> for every clip,
# silence included. silero VAD would add a model file to fetch and ship
# for no clip these two legs miss.
SILENCE_RMS = 0.0008
_SAYABLE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9]")


class SenseVoiceAsr:
    """Decodes whole clips with SenseVoiceSmall int8, one clip at a time."""

    def __init__(self, model_dir: str | Path, *, num_threads: int, language: str) -> None:
        import sherpa_onnx

        directory = Path(model_dir)
        if not directory.is_absolute():
            directory = Path.cwd() / directory
        missing = [name for name in (MODEL_FILE, TOKENS_FILE) if not (directory / name).is_file()]
        if missing:
            raise FileNotFoundError(
                f"{directory} is missing {', '.join(missing)}: fetch the SenseVoice model"
                f" with scripts/fetch_sensevoice.py, or point PEN_HUB_ASR_MODEL_DIR"
                f" at a directory that has it"
            )
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(directory / MODEL_FILE),
            tokens=str(directory / TOKENS_FILE),
            num_threads=num_threads,
            language=language,
            use_itn=USE_ITN,
        )
        # A thread lock and not an asyncio one, because the revival gateway
        # decodes from the worker thread its WebSocket handler owns
        # (pen_hub.revival), while the hub awaits from the event loop.
        self._gate = threading.Lock()

    @classmethod
    def from_settings(cls, settings: Settings) -> SenseVoiceAsr:
        return cls(
            model_dir=settings.asr_model_dir,
            num_threads=settings.asr_num_threads,
            language=settings.asr_language,
        )

    async def transcribe(self, wav: bytes) -> str:
        return await asyncio.to_thread(self.transcribe_blocking, wav)

    def transcribe_blocking(self, wav: bytes) -> str:
        """The same transcript, for a caller that already runs off the event loop."""
        audio = parse_wav(wav)
        if not audio.pcm or _is_silent(audio):
            return ""
        with self._gate:
            return self._decode(audio)

    def _decode(self, audio: PcmWav) -> str:
        # S16 LE to the float32 in [-1, 1) the recognizer feeds on.
        samples = np.frombuffer(audio.pcm, dtype=np.int16).astype(np.float32) / 32768.0
        stream = self._recognizer.create_stream()
        stream.accept_waveform(audio.sample_rate, samples)
        self._recognizer.decode_stream(stream)
        text = stream.result.text
        return text if _sayable(text) else ""


def _is_silent(audio: PcmWav) -> bool:
    """Upstream's energy floor (see SILENCE_RMS's comment for the measurement)."""
    samples = np.frombuffer(audio.pcm, dtype=np.int16).astype(np.float32)
    return float(np.sqrt((samples**2).mean())) / 32768.0 < SILENCE_RMS


def _sayable(text: str) -> bool:
    """Whether a transcript carries anything this pen can say (see the comment
    on SILENCE_RMS for what was measured)."""
    return _SAYABLE.search(text) is not None
