"""Requirement 4: hold VOL- (agent_chat), speak, and the pen says Hermes' answer."""

import asyncio
import json

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from tests.http import call


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def test_the_pen_finds_the_hub_and_is_welcomed(hub, pen):
    await pen.wait_for(lambda m: isinstance(m, wand.State))
    assert pen.unknown() == [], "the hub sent something outside the contract"
    status, body = await asyncio.to_thread(call, f"{hub.http_url}/api/status")
    assert status == 200
    assert json.loads(body) == {"pen_connected": True, "battery": 80}


async def test_the_pen_says_the_answer(hub, pen, hermes):
    hermes.rules.append(("几点", "现在是中午十二点。"))
    await pen.say(wav_for("现在几点"), mode="agent_chat")

    spoken = await pen.wait_for(is_spoken)
    assert spoken.text == "现在是中午十二点。"
    assert hermes.requests[-1]["messages"][-1]["content"] == "现在几点"


async def test_a_long_answer_is_spoken_whole_and_never_truncated(hub, pen, hermes):
    hermes.default_answer = "这是一段很长的回答。" * 20
    await pen.say(wav_for("讲点长的"), mode="agent_chat")

    await pen.eventually(lambda: "".join(pen.spoken()) == hermes.default_answer)
    assert all(len(text) <= wand.PEN_SPEECH_MAX_CHARS for text in pen.spoken())


async def test_the_screen_shows_work_while_hermes_thinks(hub, pen, hermes):
    hermes.think_s = 1.0
    await pen.wait_for(lambda m: isinstance(m, wand.State))
    await pen.say(wav_for("现在几点"), mode="agent_chat")

    running = await pen.wait_for(
        lambda m: isinstance(m, wand.State) and m.status == "running", timeout=0.8
    )
    assert running.focus
    idle = await pen.wait_for(lambda m: isinstance(m, wand.State) and m.status == "idle")
    assert idle.last_text == "现在几点"


async def test_the_second_turn_remembers_the_first(hub, pen, hermes):
    await pen.say(wav_for("你好"), mode="agent_chat")
    await pen.wait_for(is_spoken)
    await pen.say(wav_for("我刚才说了什么"), mode="agent_chat")
    await pen.wait_for(is_spoken)

    sent = [message["content"] for message in hermes.requests[-1]["messages"]]
    assert "你好" in sent


async def test_a_very_short_recording_is_ignored_and_the_pen_stays_usable(hub, pen, hermes):
    # The pen sends ptt_start and then nothing when the recording is under 160 ms.
    await pen.say(bytes(44 + 1000), mode="agent_chat")
    await asyncio.sleep(0.2)
    assert hermes.requests == []

    hermes.rules.append(("你好", "你好呀。"))
    await pen.say(wav_for("你好"), mode="agent_chat")
    assert (await pen.wait_for(is_spoken)).text == "你好呀。"
