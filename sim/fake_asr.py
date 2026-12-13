"""A SpeechToText double that reads the transcript back out of the WAV it produced."""

from __future__ import annotations

import struct

from pen_hub.contracts import wand

_CHUNK = struct.Struct("<I")
_FMT = struct.Struct("<HHIIHH")


def wav_for(text: str) -> bytes:
    """A valid 16 kHz mono WAV, long enough for the pen to send, carrying `text` in a LIST chunk."""
    pcm = bytes(int(0.3 * wand.BYTES_PER_SECOND))
    comment = text.encode("utf-8")
    # RIFF chunks are word-aligned, so an odd-length comment gets one pad byte.
    info = b"ICMT" + _CHUNK.pack(len(comment)) + comment + bytes(len(comment) & 1)
    body = (
        b"WAVE"
        + b"fmt "
        + struct.pack("<I", _FMT.size)
        + _FMT.pack(1, 1, wand.SAMPLE_RATE, wand.BYTES_PER_SECOND, 2, 16)
        + b"data"
        + struct.pack("<I", len(pcm))
        + pcm
        + b"LIST"
        + struct.pack("<I", 4 + len(info))
        + b"INFO"
        + info
    )
    return b"RIFF" + struct.pack("<I", len(body)) + body


def transcript_in(wav: bytes) -> str:
    at = wav.find(b"ICMT")
    if at < 0:
        return ""
    (size,) = struct.unpack_from("<I", wav, at + 4)
    return wav[at + 8 : at + 8 + size].decode("utf-8")


class FakeASR:
    """Returns the transcript stored by wav_for. Any other audio is silence."""

    def __init__(self) -> None:
        self.calls: list[bytes] = []

    async def transcribe(self, wav: bytes) -> str:
        self.calls.append(wav)
        return transcript_in(wav)
