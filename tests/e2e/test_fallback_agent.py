"""Hermes-first, Anthropic-Messages fallback on both the hub and the revival gateway.

When `fallback_base_url` and `fallback_api_key` are set, Hermes still answers
first. If Hermes refuses, errors, returns nothing, or stalls past
`fallback_after_s`, the hub and the revival gateway fail over to the fallback
inside the same turn budget, with the same child prompt, 200-char cap, and
carried conversation history. When both brains fail, the pen still hears the
R9 failure sentence and recovers on the next turn.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

import pytest

from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.fallback import ANTHROPIC_VERSION
from pen_hub.hermes import system_prompt_for
from pen_hub.turns import BRAIN_DOWN, BRAIN_DOWN_FOCUS
from sim.fake_anthropic import FakeAnthropic
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim
from tests.http import call
from tests.revival_rig import Gateway, closed_port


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


@pytest.fixture
async def fallback() -> AsyncIterator[FakeAnthropic]:
    fake = FakeAnthropic(prefix="/api/anthropic")
    fake.start()
    yield fake
    fake.stop()


def fallback_overrides(fallback: FakeAnthropic, **extra: object) -> dict[str, object]:
    return {
        "fallback_base_url": fallback.base_url,
        "fallback_api_key": fallback.api_key,
        "fallback_model": "glm-4.5-air",
        **extra,
    }


# --- Hub (wand mode) ---


async def test_healthy_hermes_answers_and_fallback_gets_zero_requests(
    hub_factory, hermes, fallback
):
    hermes.rules.append(("恐龙", "恐龙生活在很久以前。"))
    fallback.rules.append(("恐龙", "不该由备用大脑回答。"))
    hub = await hub_factory(**fallback_overrides(fallback))
    pen = await connect(hub)
    try:
        await pen.say(wav_for("恐龙什么时候生活"), mode="agent_chat")
        spoken = await pen.wait_for(is_spoken)
    finally:
        await pen.close()

    assert spoken.text == "恐龙生活在很久以前。"
    assert len(hermes.requests) == 1
    assert fallback.requests == []


async def test_hermes_500_fails_over_with_child_prompt_cap_and_carried_history(
    hub_factory, hermes, fallback
):
    hermes.rules.append(("你好", "你好呀，小朋友。"))
    long_reply = "**天空为什么是蓝色的**🌤️因为阳光会散射。" + "蓝光最容易散开。" * 35
    fallback.rules.append(("天空", long_reply))

    hub = await hub_factory(**fallback_overrides(fallback))
    pen = await connect(hub)
    try:
        # First turn goes to Hermes and seeds the conversation history.
        await pen.say(wav_for("你好"), mode="agent_chat")
        assert (await pen.wait_for(is_spoken)).text == "你好呀，小朋友。"
        await pen.wait_for(is_idle)

        # Second turn: Hermes returns 500, so the fallback answers with carried history.
        hermes.mode = "error"
        await pen.say(wav_for("天空为什么是蓝色的"), mode="agent_chat")
        await pen.wait_for(is_idle, timeout=8.0)
        heard = "".join(pen.spoken()[1:])
    finally:
        await pen.close()

    assert "天空为什么是蓝色的" in heard
    assert "**" not in heard
    assert "🌤" not in heard
    assert len(heard) <= 200
    assert len(fallback.requests) == 1
    request = fallback.requests[0]
    headers = fallback.headers[0]
    assert headers["x-api-key"] == fallback.api_key
    assert headers["anthropic-version"] == ANTHROPIC_VERSION
    assert request["model"] == "glm-4.5-air"
    assert request["system"] == system_prompt_for(Settings())
    assert request["messages"] == [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀，小朋友。"},
        {"role": "user", "content": "天空为什么是蓝色的"},
    ]


async def test_hermes_connection_refused_fails_over_to_fallback(hub_factory, fallback):
    fallback.rules.append(("月亮", "月亮绕着地球转。"))
    hub = await hub_factory(
        hermes_base_url=f"http://127.0.0.1:{closed_port()}/v1",
        **fallback_overrides(fallback),
    )
    pen = await connect(hub)
    try:
        await pen.say(wav_for("月亮怎么转"), mode="agent_chat")
        spoken = await pen.wait_for(is_spoken)
    finally:
        await pen.close()

    assert spoken.text == "月亮绕着地球转。"
    assert len(fallback.requests) == 1


async def test_hermes_hang_past_fallback_after_fails_over_inside_turn_budget(
    hub_factory, hermes, fallback
):
    hermes.mode = "hang"
    hermes.hang_s = 30.0
    fallback.rules.append(("彩虹", "阳光穿过小水滴就变成了彩虹。"))

    hub = await hub_factory(
        turn_budget_s=4.0,
        **fallback_overrides(fallback, fallback_after_s=0.4),
    )
    pen = await connect(hub)
    try:
        started = time.monotonic()
        await pen.say(wav_for("彩虹是怎么来的"), mode="agent_chat")
        spoken = await pen.wait_for(is_spoken, timeout=6.0)
        elapsed = time.monotonic() - started
    finally:
        await pen.close()

    assert spoken.text == "阳光穿过小水滴就变成了彩虹。"
    assert 0.35 <= elapsed < 2.5
    assert len(fallback.requests) == 1


async def test_both_hermes_and_fallback_failing_speaks_r9_sentence_and_recovers(
    hub_factory, hermes, fallback
):
    hermes.mode = "error"
    fallback.mode = "error"
    hub = await hub_factory(**fallback_overrides(fallback))
    pen = await connect(hub)
    try:
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        failure = await pen.wait_for(is_spoken)
        idle = await pen.wait_for(is_idle)

        # Next turn recovers once fallback (or Hermes) is back.
        fallback.mode = "ok"
        fallback.rules.append(("现在几点", "现在是下午三点。"))
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        recovered = await pen.wait_for(is_spoken)
    finally:
        await pen.close()

    assert failure.text == BRAIN_DOWN
    assert idle.focus == BRAIN_DOWN_FOCUS
    assert idle.last_text == "现在几点"
    assert recovered.text == "现在是下午三点。"


async def test_healthz_reports_ok_when_hermes_is_down_but_fallback_can_serve(
    hub_factory, hermes, fallback
):
    hub = await hub_factory(**fallback_overrides(fallback))
    hermes.stop()

    status, body = await asyncio.to_thread(call, f"{hub.http_url}/healthz")
    assert (status, json.loads(body)) == (200, {"hermes": "ok"})

    fallback.mode = "error"
    status, body = await asyncio.to_thread(call, f"{hub.http_url}/healthz")
    assert (status, json.loads(body)) == (200, {"hermes": "down"})


# --- Revival gateway (问百科 & 对话翻译) ---


async def test_revival_ask_fails_over_when_hermes_is_down_or_slow(fallback):
    long_reply = "地球绕着太阳转。" + "一年有四季。" * 40
    fallback.rules.append(("地球", long_reply))
    fallback.rules.append(("云", "云是很多小水滴聚在一起。"))

    async with Gateway(
        turn_budget_s=4.0,
        **fallback_overrides(fallback, fallback_after_s=0.4),
    ) as gateway:
        # Hermes 500 -> fallback answers, capped at 200 chars with answer_prompt.
        gateway.hermes.mode = "error"
        data = await gateway.ask("地球怎么转")
        answer = data["answer"]["answer_text"]
        assert answer.startswith("地球绕着太阳转。")
        assert len(answer) <= 200
        assert fallback.requests[-1]["system"] == system_prompt_for(gateway.settings)

        # Hermes hangs past fallback_after_s -> fallback answers inside turn_budget_s.
        gateway.hermes.mode = "hang"
        gateway.hermes.hang_s = 30.0
        started = time.monotonic()
        data = await gateway.ask("云是什么")
        elapsed = time.monotonic() - started
        assert data["answer"]["answer_text"] == "云是很多小水滴聚在一起。"
        assert 0.35 <= elapsed < 2.5

        # Hermes refused -> fallback answers.
        gateway.hermes.stop()
        data = await gateway.ask("云是什么")
        assert data["answer"]["answer_text"] == "云是很多小水滴聚在一起。"


async def test_revival_translate_fails_over_without_sending_hermes_session_header(fallback):
    fallback.rules.append(("你好，很高兴认识你", "Hello, nice to meet you!"))

    async with Gateway(
        hermes_session_id="pen-hub:main",
        translate_timeout_s=4.0,
        **fallback_overrides(fallback, fallback_after_s=0.4),
    ) as gateway:
        gateway.hermes.mode = "error"

        heard = await gateway.translate("你好，很高兴认识你", "zh-cmn-Hans-CN", "en-US")

        assert heard == "Hello, nice to meet you!"
        # Hermes was tried first without X-Hermes-Session-Id.
        assert len(gateway.hermes.headers) == 1
        assert "X-Hermes-Session-Id" not in gateway.hermes.headers[0]
        # Fallback received the interpreter prompt and the speech text.
        request = fallback.requests[-1]
        assert "zh-cmn-Hans-CN" in request["system"]
        assert "en-US" in request["system"]
        assert "interpret" in request["system"]
        assert request["messages"] == [{"role": "user", "content": "你好，很高兴认识你"}]
