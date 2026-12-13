"""The SpeechToText port on SenseVoiceSmall int8, run on the hub's own CPU.

The pen sends one whole WAV per push-to-talk; SenseVoice is an offline
recogniser that decodes a clip in one shot. The recogniser object is loaded
once per adapter and is not documented thread-safe, so one adapter runs one
decode at a time (`_gate`); the decode itself runs in a worker thread, the
way HermesAgent's HTTP does, because it would otherwise hold the event loop
for the whole clip. Construction loads the model and blocks for seconds, so
`Hub.start` builds this adapter in a worker thread too.
"""

from __future__ import annotations

import asyncio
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
        self._gate = asyncio.Lock()

    @classmethod
    def from_settings(cls, settings: Settings) -> SenseVoiceAsr:
        return cls(
            model_dir=settings.asr_model_dir,
            num_threads=settings.asr_num_threads,
            language=settings.asr_language,
        )

    async def transcribe(self, wav: bytes) -> str:
        audio = parse_wav(wav)
        if not audio.pcm:
            return ""
        async with self._gate:
            return await asyncio.to_thread(self._decode, audio)

    def _decode(self, audio: PcmWav) -> str:
        # S16 LE to the float32 in [-1, 1) the recognizer feeds on.
        samples = np.frombuffer(audio.pcm, dtype=np.int16).astype(np.float32) / 32768.0
        stream = self._recognizer.create_stream()
        stream.accept_waveform(audio.sample_rate, samples)
        self._recognizer.decode_stream(stream)
        return stream.result.text
