"""The brain probe behind /healthz: bounded in time, honest in both states.

The requirement check pins the up state through the hub; these pin the probe
itself and the down state's status code and body.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.hermes import PROBE_TIMEOUT_S, HermesAgent
from pen_hub.http import HttpServer
from sim.fake_asr import FakeASR
from sim.fake_hermes import FakeHermes
from tests.http import call


@pytest.fixture
async def hermes() -> AsyncIterator[FakeHermes]:
    fake = FakeHermes()
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
async def silent_brain() -> AsyncIterator[str]:
    """A TCP listener that accepts and never answers, as a hung Hermes would."""
    holds: set[asyncio.Task[None]] = set()

    async def hold(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        holds.add(task)
        try:
            await asyncio.Event().wait()
        finally:
            holds.discard(task)
            writer.close()

    server = await asyncio.start_server(hold, "127.0.0.1", 0)
    yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1"
    server.close()
    for task in holds:
        task.cancel()
    await asyncio.gather(*holds, return_exceptions=True)
    await server.wait_closed()


@pytest.fixture
async def dead_url() -> AsyncIterator[str]:
    """A port that accepted connections until just now; nothing listens anymore."""
    server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1"
    server.close()
    await server.wait_closed()
    yield url


@asynccontextmanager
async def healthz_door(settings: Settings, agent: HermesAgent | None) -> AsyncIterator[str]:
    hub = Hub(settings, asr=FakeASR(), agent=agent)
    server = HttpServer(hub._router)
    await server.start("127.0.0.1", 0)
    yield f"http://127.0.0.1:{server.address[1]}/healthz"
    await server.stop()


async def test_a_reachable_hermes_reads_ok(hermes, tmp_path):
    settings = Settings(
        memos_path=str(tmp_path / "memos.jsonl"),
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
    )
    agent = HermesAgent.from_settings(settings)
    async with healthz_door(settings, agent) as url:
        status, body = await asyncio.to_thread(call, url)

    assert (status, json.loads(body)) == (200, {"hermes": "ok"})
    assert await agent.healthy() is True


async def test_a_refusing_hermes_reads_down(dead_url, tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"), hermes_base_url=dead_url)
    agent = HermesAgent.from_settings(settings)
    async with healthz_door(settings, agent) as url:
        status, body = await asyncio.to_thread(call, url)

    assert (status, json.loads(body)) == (200, {"hermes": "down"})
    assert await agent.healthy() is False


async def test_a_hub_without_an_adapter_reads_down(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    async with healthz_door(settings, None) as url:
        status, body = await asyncio.to_thread(call, url)

    assert (status, json.loads(body)) == (200, {"hermes": "down"})


async def test_a_hanging_hermes_is_given_up_on_within_the_probe_bound(silent_brain, tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"), hermes_base_url=silent_brain)
    agent = HermesAgent.from_settings(settings)
    started = time.monotonic()

    healthy = await agent.healthy()

    elapsed = time.monotonic() - started
    assert healthy is False
    assert elapsed < PROBE_TIMEOUT_S + 1.0
