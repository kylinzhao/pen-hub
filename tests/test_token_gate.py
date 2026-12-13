"""The door with the token gate: what bytes on the socket get back.

The requirement checks pin no-token-401 and right-token-200 on /api/memos;
these pin the rest of the gate's contract at the same boundary.
"""

import asyncio
import json

import pytest

from pen_hub.app import _bearer_gate
from pen_hub.http import HttpServer, Request, Response, Router

HOST = "127.0.0.1"
TOKEN = "s3cret"


async def _ok(request: Request) -> Response:
    return Response.json(200, {"ok": True})


def _door(gate) -> Router:
    router = Router(gate=gate)
    router.add("GET", "/api/ok", _ok)
    router.add("POST", "/api/ok", _ok)
    router.add("GET", "/healthz", _ok)
    return router


@pytest.fixture
async def locked_port():
    server = HttpServer(_door(_bearer_gate(TOKEN)))
    await server.start(HOST, 0)
    yield server.address[1]
    await server.stop()


@pytest.fixture
async def untokened_port():
    server = HttpServer(_door(_bearer_gate("")))
    await server.start(HOST, 0)
    yield server.address[1]
    await server.stop()


async def exchange(port: int, raw: bytes) -> tuple[int, dict]:
    reader, writer = await asyncio.open_connection(HOST, port)
    writer.write(raw)
    await writer.drain()
    try:
        data = await asyncio.wait_for(reader.read(), timeout=5)
    finally:
        writer.close()
    head, _, body = data.partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), json.loads(body)


def raw_request(target: str, *, authorization: str | None = None, method: str = "GET") -> bytes:
    lines = [f"{method} {target} HTTP/1.1", "Host: hub"]
    if authorization is not None:
        lines.append(f"Authorization: {authorization}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


async def test_an_anonymous_api_request_gets_401(locked_port):
    status, body = await exchange(locked_port, raw_request("/api/ok"))

    assert (status, body) == (401, {"error": "missing or wrong bearer token"})


async def test_a_wrong_token_gets_401(locked_port):
    status, body = await exchange(locked_port, raw_request("/api/ok", authorization="Bearer nope"))

    assert (status, body) == (401, {"error": "missing or wrong bearer token"})


async def test_the_right_token_gets_through_on_get(locked_port):
    status, body = await exchange(
        locked_port, raw_request("/api/ok", authorization=f"Bearer {TOKEN}")
    )

    assert (status, body) == (200, {"ok": True})


async def test_the_right_token_gets_through_on_post(locked_port):
    raw = raw_request("/api/ok", authorization=f"Bearer {TOKEN}", method="POST")
    raw += b"{}"

    status, body = await exchange(locked_port, raw)

    assert (status, body) == (200, {"ok": True})


async def test_the_bearer_scheme_is_matched_case_insensitively(locked_port):
    status, body = await exchange(
        locked_port, raw_request("/api/ok", authorization=f"bearer {TOKEN}")
    )

    assert (status, body) == (200, {"ok": True})


async def test_non_ascii_credentials_get_401_not_a_crash(locked_port):
    status, body = await exchange(locked_port, raw_request("/api/ok", authorization="Bearer 明白"))

    assert status == 401


async def test_healthz_stays_open_when_a_token_is_set(locked_port):
    status, body = await exchange(locked_port, raw_request("/healthz"))

    assert (status, body) == (200, {"ok": True})


async def test_a_path_that_only_looks_like_api_is_not_guarded(locked_port):
    status, _ = await exchange(locked_port, raw_request("/apifoo"))

    assert status == 404


async def test_an_empty_token_configures_no_gate(untokened_port):
    status, body = await exchange(untokened_port, raw_request("/api/ok"))

    assert (status, body) == (200, {"ok": True})
