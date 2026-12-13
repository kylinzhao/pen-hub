"""Shared rig for the end-to-end checks: a fake Hermes, the hub, and a simulated pen.

The hub does not exist yet, so every test in this directory is skipped with the
reason until `pen_hub.app` imports. Making them run and pass is the work. Each
test is one requirement from docs/brief.md, stated so it can pass or fail.
"""

from collections.abc import AsyncIterator, Callable

import pytest

from pen_hub.config import Settings
from sim.fake_asr import FakeASR
from sim.fake_hermes import FakeHermes
from sim.pen_sim import PenSim

pytestmark = pytest.mark.e2e

NOT_BUILT = "the hub is not built yet; the first poteto-mode unit makes this run"


@pytest.fixture
async def hermes() -> AsyncIterator[FakeHermes]:
    fake = FakeHermes()
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
def hub_app() -> object:
    return pytest.importorskip("pen_hub.app", reason=NOT_BUILT)


@pytest.fixture
async def hub_factory(hub_app, hermes, tmp_path) -> AsyncIterator[Callable[..., object]]:
    """Builds hubs on loopback with ephemeral ports and a 3 s Hermes timeout."""
    started = []

    async def start(**overrides: object) -> object:
        defaults: dict[str, object] = {
            "bind_host": "127.0.0.1",
            "tcp_port": 0,
            "discovery_udp_port": 0,
            "http_port": 0,
            "hermes_base_url": hermes.base_url,
            "hermes_api_key": hermes.api_key,
            "hermes_timeout_s": 3.0,
            "memos_path": str(tmp_path / f"memos-{len(started)}.jsonl"),
        }
        hub = await hub_app.Hub.start(Settings(**{**defaults, **overrides}), asr=FakeASR())
        started.append(hub)
        return hub

    yield start
    for hub in started:
        await hub.stop()


@pytest.fixture
async def hub(hub_factory) -> object:
    return await hub_factory()


@pytest.fixture
async def pen(hub) -> AsyncIterator[PenSim]:
    sim = PenSim()
    target = await sim.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await sim.connect(*target)
    yield sim
    await sim.close()
