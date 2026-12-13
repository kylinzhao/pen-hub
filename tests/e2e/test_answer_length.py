"""Requirement R3: every answer the pen speaks is at most 200 characters, for a child in grade 4.

Brief section 3 asks for 20 answers, each within 200 characters (raised from the
initial 80 on 2026-12-14). Brief section 5 measured one answer from the home
Hermes at 956 characters with 60 Markdown marks.
"""

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


def is_idle(message) -> bool:
    return isinstance(message, wand.State) and message.status == "idle"


async def ask(pen, question: str):
    """Say one thing, and return the screen state once the hub is done with it."""
    await pen.say(wav_for(question), mode="agent_chat")
    await pen.wait_for(is_spoken)
    return await pen.wait_for(is_idle)


async def connect(hub) -> PenSim:
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    return pen


async def test_a_reply_within_200_characters_is_spoken_as_it_is(hub, pen, hermes):
    hermes.rules.append(("几点", "现在是中午十二点。"))

    await ask(pen, "现在几点")

    assert "".join(pen.spoken()) == "现在是中午十二点。"


async def test_a_long_reply_is_cut_to_200_characters_after_a_sentence(hub, pen, hermes):
    hermes.default_answer = "**恐龙灭绝**🦕的原因有很多。科学家还在研究。" + "证据越来越多。" * 35

    await ask(pen, "恐龙为什么会灭绝")

    reply = "".join(pen.spoken())
    assert reply == "恐龙灭绝的原因有很多。科学家还在研究。" + "证据越来越多。" * 25
    assert len(reply) <= 200


async def test_the_pen_speaks_shows_and_remembers_the_same_cut_reply(hub_factory, hermes):
    hub = await hub_factory(answer_max_chars=10)
    hermes.rules.append(("灭绝", "陨石撞击了地球。火山也喷发了。"))
    pen = await connect(hub)
    try:
        idle = await ask(pen, "恐龙为什么会灭绝")
        spoken = pen.spoken()
        await ask(pen, "还有呢")
    finally:
        await pen.close()

    assert spoken == ["陨石撞击了地球。"]
    assert idle.focus == "陨石撞击了地球。"
    assert idle.last_text == "恐龙为什么会灭绝"
    assert {"role": "assistant", "content": "陨石撞击了地球。"} in hermes.requests[-1]["messages"]


async def test_a_higher_cap_lets_a_long_reply_through_whole(hub_factory, hermes):
    hub = await hub_factory(answer_max_chars=300)
    hermes.default_answer = "这是一段很长的回答。" * 20
    pen = await connect(hub)
    try:
        await ask(pen, "讲点长的")
    finally:
        await pen.close()

    assert "".join(pen.spoken()) == hermes.default_answer
    assert all(len(text) <= wand.PEN_SPEECH_MAX_CHARS for text in pen.spoken())
