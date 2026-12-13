"""The WAV gate: chunk walking, the shape the pen records, refusal of the rest."""

import struct
from pathlib import Path

import pytest

from pen_hub.wav import parse_wav
from sim.fake_asr import wav_for

_FMT = struct.Struct("<HHIIHH")
_U32 = struct.Struct("<I")
FIXTURES = Path(__file__).resolve().parent / "fixtures/asr"


def _chunk(chunk_id: bytes, body: bytes) -> bytes:
    return chunk_id + _U32.pack(len(body)) + body + bytes(len(body) & 1)


def wav_bytes(
    *,
    before_fmt: bytes = b"",
    after_data: bytes = b"",
    fmt_tag: int = 1,
    channels: int = 1,
    sample_rate: int = 16000,
    bits: int = 16,
    pcm: bytes = b"\x00\x01" * 10,
    declared_data_size: int | None = None,
    fmt_body: bytes | None = None,
) -> bytes:
    """A minimal RIFF/WAVE file with a 44-byte header; callers that pass
    before_fmt or after_data get the padding the pen's writer adds around it."""
    body_of_fmt = (
        _FMT.pack(fmt_tag, channels, sample_rate, sample_rate * 2, channels * 2, bits)
        if fmt_body is None
        else fmt_body
    )
    fmt = _chunk(b"fmt ", body_of_fmt)
    size = len(pcm) if declared_data_size is None else declared_data_size
    data = b"data" + _U32.pack(size) + pcm
    body = b"WAVE" + before_fmt + fmt + data + after_data
    return b"RIFF" + _U32.pack(len(body)) + body


def test_a_plain_wav_parses_to_its_pcm():
    parsed = parse_wav(wav_for("现在几点"))

    assert parsed.sample_rate == 16000
    assert parsed.channels == 1
    assert parsed.bits_per_sample == 16
    assert len(parsed.pcm) == int(0.3 * 32000)


def test_chunks_before_data_do_not_move_the_payload():
    # The pen's writer pads like this: JUNK, then FLLR, then fmt, then data.
    padded = wav_bytes(
        before_fmt=_chunk(b"JUNK", bytes(28)) + _chunk(b"FLLR", bytes(4008)),
    )

    parsed = parse_wav(padded)

    assert parsed.pcm == b"\x00\x01" * 10


def test_a_trailing_chunk_after_data_is_read_but_changes_nothing():
    trailing = wav_bytes(
        after_data=_chunk(b"LIST", b"INFO" + _chunk(b"ICMT", b"ignored")),
        pcm=b"\x02\x03" * 4,
    )

    parsed = parse_wav(trailing)

    assert parsed.pcm == b"\x02\x03" * 4


@pytest.mark.parametrize(
    "path",
    ["shiji_dian.wav", "mingtian_mai_niunai.wav", "konglong_weishenme_miejue.wav"],
)
def test_the_fixture_wavs_the_pen_writer_produced_parse(path):
    raw = (FIXTURES / path).read_bytes()

    parsed = parse_wav(raw)

    assert parsed.sample_rate == 16000
    assert parsed.channels == 1
    assert parsed.bits_per_sample == 16
    # The writer pads, so the audio does not start at byte 44.
    data_at = raw.find(b"data")
    assert data_at == 4088
    assert len(parsed.pcm) == _U32.unpack_from(raw, data_at + 4)[0]


@pytest.mark.parametrize(
    "wav, reason",
    [
        (b"", "not a RIFF/WAVE file"),
        (b"this is not a wav at all", "not a RIFF/WAVE file"),
        (b"RIFF\x04\x00\x00\x00WAVE", "no fmt chunk"),
        (wav_bytes(fmt_body=b"\x01\x00\x02\x00\xd3\x00"), "fmt chunk is shorter"),
        (wav_bytes(declared_data_size=10**6), "runs past the end"),
        (wav_bytes(pcm=b"\x00"), "odd number of bytes"),
        (wav_bytes(fmt_tag=3), "not PCM"),
        (wav_bytes(channels=2), "mono"),
        (wav_bytes(bits=8), "16-bit"),
        (wav_bytes(sample_rate=44100), "16 kHz"),
    ],
)
def test_unusable_input_is_refused_with_the_reason(wav, reason):
    with pytest.raises(ValueError, match=reason):
        parse_wav(wav)


def test_a_wav_without_a_data_chunk_is_refused():
    head = wav_bytes(pcm=b"\x00\x01" * 4)
    wav = head[: head.find(b"data")] + _chunk(b"LIST", b"INFO")

    with pytest.raises(ValueError, match="no data chunk"):
        parse_wav(wav)
