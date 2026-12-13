"""Requirement R9: a slow brain ends the turn in one failure sentence, inside the turn budget.

Brief section 3: with Hermes stopped, one question gets one failure sentence and
the screen does not stick. Brief section 5: one request ran 235 seconds on the
home Hermes, and R3 allows a child to wait 30 seconds at most.
"""

import asyncio
import time

from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.turns import BRAIN_DOWN, BRAIN_DOWN_FOCUS
from sim.fake_asr import FakeASR, wav_for
from sim.pen_sim import PenSim


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


def is_idle(message) -> bool:
    return isinstance(message, wand.State) and message.status == "idle"


async def connect(hub) -> PenSim:
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    return pen


async def test_a_slow_brain_ends_the_turn_in_one_failure_sentence_inside_the_budget(
    hub_factory, hermes
):
    budget_s = 1.0
    hub = await hub_factory(turn_budget_s=budget_s)
    hermes.mode = "hang"
    hermes.hang_s = 30.0
    pen = await connect(hub)
    try:
        started = time.monotonic()
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        failure = await pen.wait_for(is_spoken, timeout=8.0)
        idle = await pen.wait_for(is_idle, timeout=8.0)
        waited = time.monotonic() - started

        hermes.mode = "ok"
        hermes.rules.append(("几点", "现在是中午十二点。"))
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        answer = await pen.wait_for(is_spoken, timeout=8.0)
    finally:
        await pen.close()

    assert failure.text == BRAIN_DOWN
    assert idle.focus == BRAIN_DOWN_FOCUS
    assert idle.last_text == "现在几点"
    assert waited < budget_s + 0.5
    assert answer.text == "现在是中午十二点。"


async def test_a_brain_that_answers_inside_the_budget_is_heard(hub_factory, hermes):
    hub = await hub_factory(turn_budget_s=1.0)
    hermes.think_s = 0.6
    hermes.rules.append(("几点", "现在是中午十二点。"))
    pen = await connect(hub)
    try:
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        answer = await pen.wait_for(is_spoken, timeout=8.0)
    finally:
        await pen.close()

    assert answer.text == "现在是中午十二点。"


class StuckAsr:
    """A recogniser that never comes back with the question."""

    async def transcribe(self, wav: bytes) -> str:
        await asyncio.Event().wait()


class SlowAsr(FakeASR):
    """The fake recogniser, late with the question every time."""

    def __init__(self, delay_s: float) -> None:
        super().__init__()
        self._delay_s = delay_s

    async def transcribe(self, wav: bytes) -> str:
        await asyncio.sleep(self._delay_s)
        return await super().transcribe(wav)


async def hub_hearing_with(hub_app, hermes, tmp_path, *, asr, turn_budget_s: float):
    """A hub on the rig's defaults, with a recogniser of the test's choosing."""
    settings = Settings(
        bind_host="127.0.0.1",
        tcp_port=0,
        discovery_udp_port=0,
        http_port=0,
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
        memos_path=str(tmp_path / "memos.jsonl"),
        turn_budget_s=turn_budget_s,
    )
    return await hub_app.Hub.start(settings, asr=asr)


async def test_a_recogniser_that_never_answers_ends_the_turn_too(hub_app, hermes, tmp_path):
    hub = await hub_hearing_with(hub_app, hermes, tmp_path, asr=StuckAsr(), turn_budget_s=0.5)
    pen = await connect(hub)
    try:
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        failure = await pen.wait_for(is_spoken, timeout=3.0)
    finally:
        await pen.close()
        await hub.stop()

    assert failure.text == BRAIN_DOWN


async def test_the_budget_starts_when_the_turn_starts_not_when_the_brain_is_asked(
    hub_app, hermes, tmp_path
):
    budget_s, late_s = 1.0, 0.9
    hub = await hub_hearing_with(
        hub_app, hermes, tmp_path, asr=SlowAsr(late_s), turn_budget_s=budget_s
    )
    hermes.mode = "hang"
    hermes.hang_s = 30.0
    pen = await connect(hub)
    try:
        started = time.monotonic()
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        failure = await pen.wait_for(is_spoken, timeout=8.0)
        waited = time.monotonic() - started
    finally:
        await pen.close()
        await hub.stop()

    assert failure.text == BRAIN_DOWN
    # A budget counted from the moment the brain was asked would end at 1.9 s.
    assert waited < budget_s + late_s / 2
