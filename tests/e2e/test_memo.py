"""Requirement 5: hold VOL+ (code_input) and the words are kept, then confirmed out loud."""

import asyncio
import json

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim
from tests.http import call


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def memos_of(hub) -> list[str]:
    _, body = await asyncio.to_thread(call, f"{hub.http_url}/api/memos")
    return [memo["text"] for memo in json.loads(body)["memos"]]


async def file_memo(hub, text: str, headers: dict | None = None) -> tuple[int, bytes]:
    return await asyncio.to_thread(call, f"{hub.http_url}/api/memos", {"text": text}, headers)


async def test_holding_vol_plus_keeps_what_was_said(hub, pen):
    await pen.say(wav_for("明天买牛奶"), mode="code_input")

    spoken = await pen.wait_for(is_spoken)
    assert "明天买牛奶" in spoken.text
    assert await memos_of(hub) == ["明天买牛奶"]


async def test_vol_plus_can_be_pointed_at_hermes_instead(hub_factory, hermes):
    hub = await hub_factory(code_input_route="agent")
    pen = PenSim()
    try:
        target = await pen.discover(port=hub.discovery_port)
        assert target is not None
        await pen.connect(*target)
        await pen.say(wav_for("你好"), mode="code_input")
        await pen.wait_for(is_spoken)
        assert len(hermes.requests) == 1
    finally:
        await pen.close()
        await hub.stop()


async def test_a_program_can_file_a_memo_without_talking(hub):
    status, body = await file_memo(hub, "交电费")
    assert status == 201
    assert json.loads(body)["text"] == "交电费"
    assert await memos_of(hub) == ["交电费"]


async def test_a_repeated_request_keeps_the_memo_once(hub):
    headers = {"Idempotency-Key": "same-request"}
    await file_memo(hub, "交电费", headers)
    await file_memo(hub, "交电费", headers)
    assert await memos_of(hub) == ["交电费"]


async def test_memos_survive_a_restart(hub_factory):
    hub = await hub_factory()
    await file_memo(hub, "续房租")
    path = hub.settings.memos_path
    await hub.stop()

    again = await hub_factory(memos_path=path)
    try:
        assert await memos_of(again) == ["续房租"]
    finally:
        await again.stop()
