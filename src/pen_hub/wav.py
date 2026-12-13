"""The WAV the port takes: the pen's push-to-talk recording as PCM.

The pen sends one whole WAV per push-to-talk, 16 kHz mono S16 LE. Its writer
tooling pads RIFF files with extra chunks (`JUNK`, `FLLR`) before `fmt`, so
the payload is found by walking the chunk table, never by assuming byte 44.
This module is the one gate for what `SpeechToText.transcribe` accepts:
anything structurally unusable raises ValueError, which a voice turn answers
with `turns.BRAIN_DOWN`; an empty transcript is how no speech is reported,
and the turn answers that with `turns.NOT_HEARD`.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

_RIFF = b"RIFF"
_WAVE = b"WAVE"
_PCM = 1
_CHUNK_HEADER = struct.Struct("<4sI")
_FMT = struct.Struct("<HHIIHH")


@dataclass(frozen=True, slots=True)
class PcmWav:
    """One usable WAV: the PCM bytes and the format facts the decoder needs."""

    sample_rate: int
    channels: int
    bits_per_sample: int
    pcm: bytes


def parse_wav(wav: bytes) -> PcmWav:
    """Walk the RIFF chunk table of one whole WAV and return its PCM.

    Raises ValueError when the bytes are not a usable recording: not RIFF/WAVE,
    a chunk that runs past the end of the file, a `fmt` chunk shorter than the
    16 bytes a WAV needs, no `fmt` or no `data`, or a format that is not 16 kHz
    mono 16-bit PCM. Trailing chunks after `data` are read but change nothing.
    """
    if len(wav) < 12 or wav[:4] != _RIFF or wav[8:12] != _WAVE:
        raise ValueError("not a RIFF/WAVE file")
    header: tuple[int, int, int, int, int, int] | None = None
    pcm: bytes | None = None
    at = 12
    while at + _CHUNK_HEADER.size <= len(wav):
        chunk_id, size = _CHUNK_HEADER.unpack_from(wav, at)
        end = at + _CHUNK_HEADER.size + size
        if end > len(wav):
            raise ValueError(f"chunk {chunk_id!r} runs past the end of the file")
        body = wav[at + _CHUNK_HEADER.size : end]
        if chunk_id == b"fmt ":
            if len(body) < _FMT.size:
                raise ValueError("the fmt chunk is shorter than the 16 bytes a WAV needs")
            header = _FMT.unpack(body[: _FMT.size])
        elif chunk_id == b"data":
            pcm = body
        at = end + (size & 1)
    if header is None:
        raise ValueError("the file has no fmt chunk")
    if pcm is None:
        raise ValueError("the file has no data chunk")
    sample_rate, channels, bits_per_sample, pcm = _pcm_shape(header, pcm)
    return PcmWav(
        sample_rate=sample_rate,
        channels=channels,
        bits_per_sample=bits_per_sample,
        pcm=pcm,
    )


def _pcm_shape(
    header: tuple[int, int, int, int, int, int], pcm: bytes
) -> tuple[int, int, int, bytes]:
    format_tag, channels, sample_rate, _, _, bits_per_sample = header
    if format_tag != _PCM:
        raise ValueError(f"fmt is format {format_tag}, not PCM")
    if channels != 1:
        raise ValueError(f"the pen records mono, this file has {channels} channels")
    if bits_per_sample != 16:
        raise ValueError(f"the pen records 16-bit samples, this file has {bits_per_sample}-bit")
    if sample_rate != 16000:
        raise ValueError(f"the pen records 16 kHz, this file is {sample_rate} Hz")
    if len(pcm) % 2:
        raise ValueError("the data chunk holds an odd number of bytes, not whole samples")
    return sample_rate, channels, bits_per_sample, pcm
