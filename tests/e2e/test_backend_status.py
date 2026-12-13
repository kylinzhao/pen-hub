"""Brief section 1 (家长用后台): the owner sees whether the pen, Hermes and the
revival gateway are working, on one page behind the passphrase."""

import asyncio
import html
import re
from collections.abc import AsyncIterator, Callable

import pytest

from sim.pen_sim import PenSim
from tests.browser import BEHIND_THE_DOOR, get, sign_in


@pytest.fixture
async def a_gateway() -> AsyncIterator[Callable[[int], str]]:
    """A revival gateway on loopback. `await it(status)` answers the address of one
    that answers every request with that status."""
    opened: list[asyncio.AbstractServer] = []

    async def with_status(status: int) -> str:
        async def answer(reader, writer) -> None:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(f"HTTP/1.1 {status} Whatever\r\nContent-Length: 0\r\n\r\n".encode())
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(answer, "127.0.0.1", 0)
        opened.append(server)
        port = server.sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}/tr/wifi/test.do"

    yield with_status
    for server in opened:
        server.close()
    await asyncio.gather(*(server.wait_closed() for server in opened))


async def an_address_nobody_answers() -> str:
    server = await asyncio.start_server(lambda reader, writer: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    return f"http://127.0.0.1:{port}/tr/wifi/test.do"


def said_in(markup: str) -> str:
    """The text of a cell, with its markup out and its runs of text a space apart."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def facts_on(page: str) -> list[list[str]]:
    """The status page, row by row: what is named, and how it is."""
    names = re.findall(r'<th scope="row">(.*?)</th>', page, flags=re.S)
    states = re.findall(r"<td>(.*?)</td>", page, flags=re.S)
    return [[said_in(name), said_in(state)] for name, state in zip(names, states, strict=True)]


async def connect_pen(hub) -> PenSim:
    pen = PenSim(battery=80)
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    return pen


async def test_with_everything_working_the_page_shows_it(hub_factory, hermes, a_gateway):
    hub = await hub_factory(**BEHIND_THE_DOOR, gateway_test_url=await a_gateway(204))
    pen = await connect_pen(hub)
    try:
        page = await get(await sign_in(hub), "/status")
    finally:
        await pen.close()

    assert page.status == 200
    assert facts_on(page.text) == [
        ["笔 孩子手里的这支", "已连接，电量 80%"],
        ["Hermes 回答孩子提问", "正常"],
        ["复活网关 笔上的问百科和对话翻译", "运行中"],
    ]


async def test_with_the_pen_away_and_hermes_down_the_page_shows_that_too(
    hub_factory, hermes, a_gateway
):
    hub = await hub_factory(**BEHIND_THE_DOOR, gateway_test_url=await a_gateway(500))
    browser = await sign_in(hub)
    hermes.stop()

    page = await get(browser, "/status")

    assert facts_on(page.text) == [
        ["笔 孩子手里的这支", "没有连接"],
        ["Hermes 回答孩子提问", "没有回应"],
        ["复活网关 笔上的问百科和对话翻译", "回答 HTTP 500"],
    ]


async def test_a_gateway_nobody_answers_reads_as_not_running(hub_factory, hermes):
    hub = await hub_factory(**BEHIND_THE_DOOR, gateway_test_url=await an_address_nobody_answers())

    page = await get(await sign_in(hub), "/status")

    assert facts_on(page.text)[2] == ["复活网关 笔上的问百科和对话翻译", "未运行"]


async def test_the_pen_having_no_battery_to_report_still_shows_as_connected(hub_factory, hermes):
    hub = await hub_factory(**BEHIND_THE_DOOR)
    pen = PenSim(battery=None)
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None
    await pen.connect(*target)
    try:
        page = await get(await sign_in(hub), "/status")
    finally:
        await pen.close()

    assert facts_on(page.text)[0] == ["笔 孩子手里的这支", "已连接"]
