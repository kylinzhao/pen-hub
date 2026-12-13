"""The hub's HTTP door on a raw socket: what a caller can observe.

The door is hand-written, so these checks send bytes a browser or curl would
never send and watch what comes back.
"""

import asyncio
import json

import pytest

from pen_hub.http import HttpServer, Request, Response, Router

HOST = "127.0.0.1"


async def _ok(request: Request) -> Response:
    return Response.json(200, {"ok": True})


async def _boom(request: Request) -> Response:
    raise RuntimeError("a handler bug")


@pytest.fixture
async def door():
    router = Router()
    router.add("GET", "/api/ok", _ok)
    router.add("GET", "/api/boom", _boom)
    server = HttpServer(router)
    await server.start(HOST, 0)
    yield server
    await server.stop()


async def exchange(port: int, raw: bytes) -> bytes | None:
    """Send `raw` and return the response, or None when the door closes without one."""
    reader, writer = await asyncio.open_connection(HOST, port)
    writer.write(raw)
    await writer.drain()
    try:
        return await asyncio.wait_for(reader.read(), timeout=5) or None
    finally:
        writer.close()


async def test_a_broken_handler_answers_500_with_json(door):
    body = await exchange(door.address[1], b"GET /api/boom HTTP/1.1\r\nHost: x\r\n\r\n")

    assert body is not None and body.startswith(b"HTTP/1.1 500 ")
    assert json.loads(body.split(b"\r\n\r\n", 1)[1]) == {"error": "the hub mishandled this request"}


@pytest.mark.parametrize(
    "raw",
    [
        b"this is not http\r\n\r\n",
        b"\x00\x01\x02\r\n\r\n",
        b"POST / HTTP/1.1\r\nContent-Length: nope\r\n\r\n",
    ],
)
async def test_input_that_is_not_a_request_closes_the_connection(door, raw):
    assert await exchange(door.address[1], raw) is None


async def test_the_door_answers_again_after_bad_input(door):
    port = door.address[1]
    assert await exchange(port, b"this is not http\r\n\r\n") is None

    body = await exchange(port, b"GET /api/ok HTTP/1.1\r\nHost: x\r\n\r\n")

    assert body is not None and json.loads(body.split(b"\r\n\r\n", 1)[1]) == {"ok": True}
