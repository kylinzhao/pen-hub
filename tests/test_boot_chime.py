"""pen-ui/assets/boot-chime.mp3: the chime the home screen plays once when it appears.

The file is read the way the pen's decoder reads it: frame by frame, from the
MPEG headers, with no decoder in the test.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from scripts.make_boot_chime import LENGTH_SECONDS

CHIME = Path(__file__).resolve().parents[1] / "pen-ui" / "assets" / "boot-chime.mp3"
MAX_BYTES = 44_000  # one adb push; the pen's adbd wedges on anything over 49,152 bytes

VERSIONS = {3: 1, 2: 2, 0: 2.5}  # the two version bits, to the MPEG version
LAYERS = {3: 1, 2: 2, 1: 3}  # the two layer bits, to the layer number
BITRATES = {  # kbps, by (MPEG version, layer); the indexes 0 and 15 are invalid
    (1, 1): (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
    (1, 2): (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
    (1, 3): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    (2, 1): (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
    (2, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    (2, 3): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
RATES = {1: (44100, 48000, 32000), 2: (22050, 24000, 16000), 2.5: (11025, 12000, 8000)}
SAMPLES = {1: 384, 2: 1152, 3: {1: 1152, 2: 576, 2.5: 576}}
SIDE_BYTES = {(1, 1): 17, (1, 2): 32, (2, 1): 9, (2, 2): 17, (2.5, 1): 9, (2.5, 2): 17}


@dataclass(frozen=True)
class Frame:
    """One MPEG audio frame. `spectral_bits` counts the bits of spectral data in it."""

    length: int
    samples: int
    sample_rate: int
    channels: int
    version: float
    layer: int
    spectral_bits: tuple[int, ...]


def spectral_bits(side: bytes, version: float) -> tuple[int, ...]:
    """part2_3_length of each granule of mono Layer III side information.

    A frame of digital silence carries no bits: every spectral value is zero.
    """
    bits = "".join(f"{byte:08b}" for byte in side)
    if version == 1:  # main_data_begin 9, private 5, scfsi 4, then two granules of 59 bits
        return tuple(int(bits[offset : offset + 12], 2) for offset in (18, 77))
    return (int(bits[9:21], 2),)  # main_data_begin 8, private 1, then one granule


def frame_at(data: bytes, start: int) -> Frame | None:
    """The MPEG audio frame that begins at `start`, or None when none does."""
    if start + 4 > len(data) or data[start] != 0xFF or data[start + 1] & 0xE0 != 0xE0:
        return None
    version = VERSIONS.get(data[start + 1] >> 3 & 3)
    layer = LAYERS.get(data[start + 1] >> 1 & 3)
    bitrate_index, rate_index = data[start + 2] >> 4, data[start + 2] >> 2 & 3
    if version is None or layer is None or bitrate_index in (0, 15) or rate_index == 3:
        return None
    bitrate = 1000 * BITRATES[(version, layer)][bitrate_index]
    padding = data[start + 2] >> 1 & 1
    rate = RATES[version][rate_index]
    if layer == 1:
        length = (12 * bitrate // rate + padding) * 4
    else:
        length = (72 if layer == 3 and version != 1 else 144) * bitrate // rate + padding
    channels = 1 if data[start + 3] >> 6 == 3 else 2
    spectral: tuple[int, ...] = ()
    if layer == 3:
        crc = 2 if data[start + 1] & 1 == 0 else 0
        side_begin = start + 4 + crc
        side = data[side_begin : side_begin + SIDE_BYTES[(version, channels)]]
        spectral = spectral_bits(side, version)
    return Frame(
        length=length,
        samples=SAMPLES[layer][version] if layer == 3 else SAMPLES[layer],
        sample_rate=rate,
        channels=channels,
        version=version,
        layer=layer,
        spectral_bits=spectral,
    )


def walk(data: bytes) -> list[Frame]:
    """Every frame of an MPEG audio file. Raise ValueError on any byte outside one."""
    frames: list[Frame] = []
    start = 0
    while start < len(data):
        frame = frame_at(data, start)
        if frame is None:
            raise ValueError(f"no MPEG audio frame begins at byte {start}")
        if start + frame.length > len(data):
            raise ValueError(f"the frame at byte {start} is cut short")
        frames.append(frame)
        start += frame.length
    return frames


def test_the_chime_is_mono_mpeg_audio_within_one_push():
    data = CHIME.read_bytes()
    assert len(data) <= MAX_BYTES
    frames = walk(data)
    assert len({(f.version, f.layer, f.sample_rate, f.channels) for f in frames}) == 1
    assert frames[0].channels == 1


def test_the_chime_lasts_the_intended_time():
    frames = walk(CHIME.read_bytes())
    seconds = sum(f.samples for f in frames) / frames[0].sample_rate
    assert 8 <= seconds <= 10
    assert abs(seconds - LENGTH_SECONDS) < 0.5


def test_the_chime_starts_at_once():
    frames = walk(CHIME.read_bytes())
    assert frames[0].layer == 3
    silence = 0
    for frame in frames:
        if any(frame.spectral_bits):
            break
        silence += frame.samples
    assert silence / frames[0].sample_rate < 0.2


def test_a_frame_of_zeros_reads_silent_and_the_chime_s_first_frame_does_not():
    data = CHIME.read_bytes()
    silent = frame_at(data[:4] + bytes(200), 0)
    assert silent is not None and not any(silent.spectral_bits)
    assert any(frame_at(data, 0).spectral_bits)


def test_a_byte_outside_every_frame_is_rejected():
    with pytest.raises(ValueError):
        walk(CHIME.read_bytes() + b"\x00")
    with pytest.raises(ValueError):
        walk(b"ID3" + CHIME.read_bytes())
