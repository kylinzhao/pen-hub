"""Requirement R3: Hermes is told on every request who it is answering and what it may not do.

Measured on the home Hermes without these words: the answer came in the model's
own persona, one answer ran to 956 characters with 60 Markdown marks, and "关掉
客厅的灯" made it send five commands to real switches over 235 seconds (brief
section 5).
"""

import re

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim

NEVER = r"(?:不能|不要|不许|不得|禁止|绝不)"


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def test_hermes_is_told_about_the_child_before_every_question(hub, pen, hermes):
    await pen.say(wav_for("你好"), mode="agent_chat")
    await pen.wait_for(is_spoken)
    await pen.say(wav_for("恐龙为什么会灭绝"), mode="agent_chat")
    await pen.wait_for(is_spoken)

    assert len(hermes.requests) == 2
    for request in hermes.requests:
        roles = [message["role"] for message in request["messages"]]
        assert roles[0] == "system"
        assert roles[-1] == "user"
    assert [message["role"] for message in hermes.requests[1]["messages"]] == [
        "system",
        "user",
        "assistant",
        "user",
    ]

    told = hermes.requests[1]["messages"][0]["content"]
    for word in ("四年级", "200", "Markdown", "表情符号", "列表", "角色扮演", "不知道"):
        assert word in told


async def test_hermes_is_told_never_to_touch_the_home(hub, pen, hermes):
    await pen.say(wav_for("关掉客厅的灯"), mode="agent_chat")
    await pen.wait_for(is_spoken)

    told = hermes.requests[-1]["messages"][0]["content"]
    for device in ("灯", "开关", "电器"):
        assert device in told
    assert re.search(f"{NEVER}[^。；]{{0,12}}控制[^。；]{{0,12}}设备", told)
    assert re.search(f"{NEVER}[^。；]{{0,12}}运行[^。；]{{0,12}}命令", told)
    assert "先查资料" in told


async def test_a_configured_prompt_is_the_one_hermes_receives(hub_factory, hermes):
    hub = await hub_factory(answer_prompt="你是测试用的大脑。")
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None
    await pen.connect(*target)
    try:
        await pen.say(wav_for("你好"), mode="agent_chat")
        await pen.wait_for(is_spoken)
    finally:
        await pen.close()

    assert hermes.requests[-1]["messages"][0] == {"role": "system", "content": "你是测试用的大脑。"}
