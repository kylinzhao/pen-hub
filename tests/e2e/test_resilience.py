"""The hub stays useful when Hermes is not, and keeps its door to the LAN honest."""

import asyncio
import json

import pytest

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim
from tests.http import call


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def test_a_failing_hermes_still_gets_words_to_the_pen(hub, pen, hermes):
    hermes.mode = "error"
    await pen.say(wav_for("现在几点"), mode="agent_chat")
    spoken = await pen.wait_for(is_spoken)
    assert spoken.text.strip()

    hermes.mode = "ok"
    hermes.rules.append(("你好", "你好呀。"))
    await pen.say(wav_for("你好"), mode="agent_chat")
    assert (await pen.wait_for(is_spoken)).text == "你好呀。"


async def test_a_hanging_hermes_is_given_up_on(hub, pen, hermes):
    hermes.mode = "hang"
    hermes.hang_s = 30.0
    await pen.say(wav_for("现在几点"), mode="agent_chat")

    spoken = await pen.wait_for(is_spoken, timeout=8.0)  # the rig sets a 3 s turn budget
    assert spoken.text.strip()


async def test_garbage_on_the_pen_port_does_not_take_the_hub_down(hub, pen):
    pen.send_raw(b'{"type":"meteor","surprise":true}\nthis is not json\n')
    await pen.say(wav_for("还在吗"), mode="code_input")
    await pen.wait_for(is_spoken)
    assert (await asyncio.to_thread(call, f"{hub.http_url}/healthz"))[0] == 200


async def test_a_reconnecting_pen_is_welcomed_again(hub, pen):
    await pen.wait_for(lambda m: isinstance(m, wand.State))
    await pen.close()

    again = PenSim(battery=50)
    target = await again.discover(port=hub.discovery_port)
    assert target is not None
    await again.connect(*target)
    try:
        await again.wait_for(lambda m: isinstance(m, wand.State))
        status, body = await asyncio.to_thread(call, f"{hub.http_url}/api/status")
        assert json.loads(body) == {"pen_connected": True, "battery": 50}
    finally:
        await again.close()


async def test_the_api_asks_for_the_token_when_one_is_set(hub_factory):
    hub = await hub_factory(api_token="s3cret")
    try:
        url = f"{hub.http_url}/api/memos"
        anonymous = await asyncio.to_thread(call, url)
        presented = await asyncio.to_thread(call, url, headers={"Authorization": "Bearer s3cret"})
        assert (anonymous[0], presented[0]) == (401, 200)
    finally:
        await hub.stop()


async def test_healthz_reports_whether_hermes_answers(hub):
    status, body = await asyncio.to_thread(call, f"{hub.http_url}/healthz")
    assert status == 200
    assert json.loads(body)["hermes"] == "ok"


@pytest.mark.parametrize("path", ["/api/memos", "/api/speak", "/api/status"])
async def test_unknown_routes_are_404_not_crashes(hub, path):
    assert (await asyncio.to_thread(call, f"{hub.http_url}{path}/nope"))[0] == 404
