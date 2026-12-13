"""Checks that the contract module matches what the pen daemon sends and reads.

Each case cites the pen-daemon line it was transcribed from.
"""

import base64
import json
from dataclasses import replace

import pytest

from pen_hub.contracts import wand
from pen_hub.contracts.wand import (
    ApprovalClear,
    ApprovalRequest,
    Hello,
    HostMessage,
    KeyBindings,
    PlayChime,
    PlayWav,
    PttAudio,
    SetVolume,
    State,
    TtsSpeak,
    Unknown,
    parse_host_line,
    parse_pen_line,
    split_for_speech,
)
from sim.fake_asr import wav_for


def line(message: dict) -> str:
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n"


def test_parses_hello_as_the_daemon_sends_it():
    # Same keys as main.rs:833-843.
    assert parse_pen_line(
        line(
            {
                "type": "hello",
                "device": "TR205",
                "transport": "wifi",
                "battery": 77,
                "charging": True,
                "volume": 80,
                "mode": "agent_chat",
                "bt_mac": "AA:BB",
            }
        )
    ) == Hello(
        device="TR205",
        transport="wifi",
        battery=77,
        charging=True,
        volume=80,
        mode="agent_chat",
        bt_mac="AA:BB",
    )


def test_keeps_the_wav_bytes_of_a_push_to_turn():
    wav = wav_for("现在几点")
    message = parse_pen_line(
        line(
            {
                "type": "ptt_audio",
                "mode": "agent_chat",
                "format": "wav_s16le_16k",
                "audio_b64": base64.b64encode(wav).decode(),
            }
        )
    )
    assert message == PttAudio(mode="agent_chat", format="wav_s16le_16k", wav=wav)


def test_a_mode_it_does_not_know_arrives_as_none_rather_than_a_guess():
    assert parse_pen_line(line({"type": "mode_change", "mode": "voice_memo"})).mode is None


@pytest.mark.parametrize(
    "bad",
    [
        "not json\n",
        "[1, 2]\n",
        '{"nope":1}\n',
        '{"type":"meteor"}\n',
        '{"type":"ptt_start","mode":"voice_memo"}\n',
        '{"type":"ptt_audio","mode":"agent_chat"}\n',
        '{"type":"ptt_audio","mode":"agent_chat","audio_b64":"@@@"}\n',
        '{"type":"ptt_audio","mode":"agent_chat","audio_b64":"'
        + base64.b64encode(b"ID3 not a wav").decode()
        + '"}\n',
    ],
)
def test_malformed_lines_become_unknown_instead_of_raising(bad):
    # The hub must survive anything a pen on the LAN sends it.
    assert isinstance(parse_pen_line(bad), Unknown)


def test_tts_speak_is_one_compact_line():
    assert TtsSpeak(text="你好，世界").to_line() == '{"type":"tts_speak","text":"你好，世界"}\n'


def test_state_leaves_out_what_it_does_not_change():
    # main.rs:1083-1113 — an absent key keeps the pen's value, an empty one is ignored.
    assert json.loads(State(status="running", focus="想一想").to_line()) == {
        "type": "state",
        "status": "running",
        "focus": "想一想",
        "speak": "",
    }


def test_approval_audio_policy_survives_the_round_trip():
    # main.rs:1186-1190 — absent speaks "请审批", present and empty is silent, chime only chimes.
    base = ApprovalRequest(id="a1", summary="要开门吗？")
    assert "speak" not in base.to_json()
    assert replace(base, speak="").to_json()["speak"] == ""
    chime_only = replace(base, chime="ding").to_json()
    assert "speak" not in chime_only and chime_only["chime"] == "ding"


@pytest.mark.parametrize(
    "message",
    [
        State(),
        State(status="running", focus="听你说", queued_text="", conversation_title=None),
        TtsSpeak(text="好"),
        PlayWav(wav=b"RIFF....WAVE"),
        PlayChime(kind="deny"),
        SetVolume(volume=55),
        KeyBindings(default_mode={"vol_up": "ptt_code_input", "vol_down": "ptt_memo"}),
        ApprovalRequest(id="a1", summary="要开门吗？", timeout=20, command="open_door"),
        ApprovalClear(),
        ApprovalClear(id="a1"),
    ],
)
def test_every_host_message_round_trips(message: HostMessage):
    assert parse_host_line(message.to_line()) == message


def test_pen_tts_limit_is_what_the_daemon_truncates_at():
    # tts.rs:247-268
    assert wand.PEN_SPEECH_MAX_CHARS == 140


@pytest.mark.parametrize(
    "text",
    [
        "你好。",
        "你好。我是家里的助手，很高兴认识你。有什么可以帮你？",
        "第一句话没有句号" * 40,
        "短。句。很。多。" * 30,
        "Mixed 中文 and English. The pen only has a Chinese voice! Really?",
        "  前后有空白  。\n\n换行之后还有内容；分号也算结束  ",
        "",
        "   ",
    ],
)
def test_speech_pieces_fit_the_pen_and_lose_only_whitespace(text):
    pieces = split_for_speech(text)
    assert all(0 < len(piece) <= wand.PEN_SPEECH_MAX_CHARS for piece in pieces)
    assert "".join("".join(pieces).split()) == "".join(text.split())


def test_short_sentences_are_packed_until_the_limit_forces_a_break():
    # Fewer pieces mean fewer synthesis jobs on the pen.
    assert split_for_speech("第一句。第二句！") == ["第一句。第二句！"]
    assert split_for_speech("一二三四五。六七八九十。", 10) == ["一二三四五。", "六七八九十。"]


def test_a_sentence_longer_than_the_limit_is_cut_where_it_must_be():
    long = "字" * 300
    assert split_for_speech(long) == ["字" * 140, "字" * 140, "字" * 20]
