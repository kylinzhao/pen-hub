"""Requirement R3 and brief section 8: how long a reply may be is one setting.

`answer_max_chars` cuts the reply, and Hermes is told the same number in the
system message, so the words and the cut cannot disagree when the owner changes
the setting. Measured on the home Hermes on 2026-12-13: with a prompt that asks
for short plain text the dinosaur answer came back at 76 characters, without
one at 956.
"""

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def test_hermes_is_told_the_cap_the_owner_configured(hub_factory, hermes):
    hub = await hub_factory(answer_max_chars=120)
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None
    await pen.connect(*target)
    try:
        await pen.say(wav_for("你好"), mode="agent_chat")
        await pen.wait_for(is_spoken)
    finally:
        await pen.close()

    told = hermes.requests[-1]["messages"][0]["content"]
    assert "120 个字" in told
    assert "200 个字" not in told
    assert "{max_chars}" not in told
