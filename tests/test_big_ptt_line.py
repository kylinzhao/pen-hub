"""The real pen's ptt_audio is one NDJSON line with the whole WAV in base64.

A second and a half of speech is already a 64 KiB line (32 000 B/s of PCM);
a 20 s clip is several hundred KiB. The wire allows 32 MB
(app.MAX_LINE_BYTES), and the pen's writer pads the WAV with junk chunks
before the audio.
"""

import base64
import json
import struct

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.contracts import wand
from sim.fake_asr import FakeASR
from sim.pen_sim import PenSim

_FMT = struct.Struct("<HHIIHH")
_U32 = struct.Struct("<I")


def _chunk(chunk_id: bytes, body: bytes) -> bytes:
    return chunk_id + _U32.pack(len(body)) + body + bytes(len(body) & 1)


def padded_wav(transcript: str, seconds: float = 20.0) -> bytes:
    """A long recording laid out like the pen's writer lays them out, with the
    transcript in the LIST/INFO chunk the fake recogniser reads back."""
    pcm = bytes(int(seconds * wand.BYTES_PER_SECOND))
    fmt = _chunk(b"fmt ", _FMT.pack(1, 1, wand.SAMPLE_RATE, wand.BYTES_PER_SECOND, 2, 16))
    info = b"INFO" + _chunk(b"ICMT", transcript.encode("utf-8"))
    body = (
        b"WAVE"
        + _chunk(b"JUNK", bytes(28))
        + _chunk(b"FLLR", bytes(4008))
        + fmt
        + b"data"
        + _U32.pack(len(pcm))
        + pcm
        + _chunk(b"LIST", info)
    )
    return b"RIFF" + _U32.pack(len(body)) + body


def ptt_audio_line(wav: bytes, mode: str = "code_input") -> bytes:
    audio_b64 = base64.b64encode(wav).decode("ascii")
    line = json.dumps(
        {
            "type": "ptt_audio",
            "mode": mode,
            "format": wand.PTT_AUDIO_FORMAT,
            "audio_b64": audio_b64,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (line + "\n").encode()


def test_a_whole_clip_in_one_line_parses():
    wav = padded_wav("现在几点")
    line = ptt_audio_line(wav)

    assert len(line) > 500_000, "the real pen sends lines of several hundred KiB"
    message = wand.parse_pen_line(line)

    assert isinstance(message, wand.PttAudio)
    assert message.wav == wav


async def test_a_several_hundred_kib_ptt_line_runs_a_turn(tmp_path):
    settings = Settings(
        bind_host="127.0.0.1",
        tcp_port=0,
        discovery_udp_port=0,
        http_port=0,
        memos_path=str(tmp_path / "memos.jsonl"),
    )

    hub = await Hub.start(settings, asr=FakeASR())
    pen = PenSim()
    try:
        target = await pen.discover(port=hub.discovery_port)
        assert target is not None, "the hub did not answer discovery"
        await pen.connect(*target)
        await pen.wait_for(lambda m: isinstance(m, wand.State))
        pen.send_raw(b'{"type":"ptt_start","mode":"code_input"}\n')
        pen.send_raw(ptt_audio_line(padded_wav("恐龙为什么会灭绝")))

        spoken = await pen.wait_for(lambda m: isinstance(m, wand.TtsSpeak))
        assert spoken.text == "记下了：恐龙为什么会灭绝"
    finally:
        await pen.close()
        await hub.stop()
