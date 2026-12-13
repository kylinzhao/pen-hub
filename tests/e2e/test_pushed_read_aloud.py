"""Requirement 7, the backend's half: what is pushed to the pen is kept and can be listed.

The pen's half, its 朗读 page, is checked in test_launcher.py.
"""

import asyncio
import json
from datetime import datetime

from sim.pen_sim import PenSim
from tests.http import call

OLDER = "明天记得带红领巾。"
NEWER = "从前有一座山，山里有一座庙。"


async def push(hub, text: str) -> tuple[int, dict]:
    status, body = await asyncio.to_thread(call, f"{hub.http_url}/api/speak", {"text": text})
    return status, json.loads(body)


async def pushed(hub) -> list[dict]:
    _, body = await asyncio.to_thread(call, f"{hub.http_url}/api/readaloud")
    return json.loads(body)["readalouds"]


async def test_every_pushed_text_is_kept_and_the_newest_comes_first(hub, pen):
    assert (await push(hub, OLDER))[0] == 202
    assert (await push(hub, NEWER))[0] == 202

    listed = await pushed(hub)
    assert [item["text"] for item in listed] == [NEWER, OLDER]
    assert len({item["id"] for item in listed}) == 2, "each has an id of its own"
    newest, older = (datetime.fromisoformat(item["created_at"]) for item in listed)
    assert newest >= older


async def test_a_push_that_never_reached_the_pen_is_not_kept(hub_factory):
    hub = await hub_factory()  # no pen is connected to it

    assert await push(hub, "没有人听。") == (409, {"error": "no pen is connected"})
    assert (await push(hub, "   "))[0] == 422
    assert await pushed(hub) == []


async def test_the_pushed_texts_survive_a_restart(hub_factory, tmp_path):
    path = str(tmp_path / "readaloud.jsonl")
    hub = await hub_factory(readaloud_path=path)
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None
    await pen.connect(*target)
    await push(hub, OLDER)
    await pen.close()
    await hub.stop()

    again = await hub_factory(readaloud_path=path)
    try:
        assert [item["text"] for item in await pushed(again)] == [OLDER]
    finally:
        await again.stop()


async def test_the_read_aloud_door_asks_for_the_token(hub_factory):
    hub = await hub_factory(api_token="s3cret")
    try:
        url = f"{hub.http_url}/api/readaloud"
        anonymous = await asyncio.to_thread(call, url)
        presented = await asyncio.to_thread(call, url, headers={"Authorization": "Bearer s3cret"})
        assert (anonymous[0], presented[0]) == (401, 200)
    finally:
        await hub.stop()
