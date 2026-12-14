"""The hub's HTTP door: one route table, one request per connection.

JSON in and out, except for the file downloads under /api/ and the owner's
pages. It runs on the same event loop as the pen transport, so a handler can
touch hub state without locks and await the hub's async ports directly.
Clients that call from other threads (the tests use `asyncio.to_thread`) are
answered concurrently by the loop. New routes are added in one place:
`Router.add`.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit

log = logging.getLogger(__name__)

REQUEST_READ_TIMEOUT_S = 10.0
MAX_BODY_BYTES = 8 * 1024 * 1024


def bearer_matches(headers: Mapping[str, str], token: str) -> bool:
    """Whether the headers carry `token` as a bearer token. With no token configured
    it is False for everyone, so a door that has no token is shut, not open."""
    scheme, _, presented = headers.get("authorization", "").partition(" ")
    return (
        bool(token)
        and scheme.casefold() == "bearer"
        and hmac.compare_digest(presented.encode("utf-8"), token.encode("utf-8"))
    )


@dataclass(frozen=True, slots=True)
class Request:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes
    # Each query parameter's first value, already unescaped.
    query: dict[str, str] = field(default_factory=dict)
    # What follows the path of a route that ends in `/*`.
    rest: str = ""
    # The address the request came from, or "" when the socket named none.
    peer: str = ""


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    body: bytes = b""
    content_type: str = "application/json"
    # Headers beyond Content-Type, Content-Length and Connection, such as a
    # download's Content-Disposition.
    headers: tuple[tuple[str, str], ...] = ()
    # A body made while it is sent, such as a file that arrives in pieces over the
    # cable. `length` is its Content-Length. A stream that stops early leaves the
    # connection short, so a client never takes a part for the whole.
    stream: AsyncIterator[bytes] | None = None
    length: int = 0

    @classmethod
    def json(cls, status: int, payload: object) -> Response:
        return cls(status=status, body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    @classmethod
    def redirect(cls, location: str) -> Response:
        """A 303, so that a browser follows it with a GET even after it posted a form."""
        return cls(303, headers=(("Location", location),))


Handler = Callable[[Request], Awaitable[Response]]
Gate = Callable[[Request], Response | None]


class Router:
    """Maps (method, path) to an async handler; anything unmatched is a 404.

    A path ending in `/*` takes everything under it, and the handler finds what
    follows that path in `Request.rest`.

    The gate, when given, answers before the route table: a Response from it is
    sent as-is and None lets the request through.
    """

    def __init__(self, gate: Gate | None = None) -> None:
        self._routes: dict[tuple[str, str], Handler] = {}
        self._gate = gate

    def add(self, method: str, path: str, handler: Handler) -> None:
        self._routes[(method.upper(), path)] = handler

    async def dispatch(self, request: Request) -> Response:
        try:
            if self._gate is not None:
                refusal = self._gate(request)
                if refusal is not None:
                    return refusal
            handler = self._routes.get((request.method, request.path))
            if handler is None:
                request, handler = self._under(request)
            if handler is None:
                miss = f"no route for {request.method} {request.path}"
                return Response.json(404, {"error": miss})
            return await handler(request)
        except Exception:
            log.exception("%s %s failed", request.method, request.path)
            return Response.json(500, {"error": "the hub mishandled this request"})

    def _under(self, request: Request) -> tuple[Request, Handler | None]:
        """The route whose `/*` path the request falls under, with the rest of its path attached."""
        for (method, path), handler in self._routes.items():
            under = path.removesuffix("*")
            if (
                path != under
                and method == request.method
                and request.path.startswith(under)
                and request.path != under
            ):
                return replace(request, rest=request.path[len(under) :]), handler
        return request, None


class HttpServer:
    def __init__(self, router: Router) -> None:
        self._router = router
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    async def start(self, host: str, port: int) -> None:
        self._server = await asyncio.start_server(self._serve, host, port)

    @property
    def address(self) -> tuple[str, int]:
        assert self._server is not None
        return self._server.sockets[0].getsockname()[:2]

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self._server.wait_closed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._tasks.add(task)
        response: Response | None = None
        try:
            try:
                response = await self._one_request(reader, writer)
            except (
                ConnectionError,
                asyncio.IncompleteReadError,
                asyncio.LimitOverrunError,
                TimeoutError,
                ValueError,
            ):
                response = None
            if response is not None:
                await _write(writer, response)
        finally:
            self._tasks.discard(task)
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _one_request(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> Response | None:
        async with asyncio.timeout(REQUEST_READ_TIMEOUT_S):
            head = await reader.readuntil(b"\r\n\r\n")
            method, path, query, headers = _parse_head(head)
            length = int(headers.get("content-length") or 0)
            if length > MAX_BODY_BYTES:
                raise ValueError("body too large")
            body = await reader.readexactly(length) if length else b""
        peer = writer.get_extra_info("peername")
        request = Request(
            method=method,
            path=path,
            headers=headers,
            body=body,
            query=query,
            peer=peer[0] if isinstance(peer, tuple) else "",
        )
        return await self._router.dispatch(request)


def _parse_head(head: bytes) -> tuple[str, str, dict[str, str], dict[str, str]]:
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split()
    if len(parts) != 3:
        raise ValueError("bad request line")
    method, request_target, _version = parts
    url = urlsplit(request_target)
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        headers[key.strip().lower()] = value.strip()
    query = {name: values[0] for name, values in parse_qs(url.query).items()}
    return method.upper(), url.path, query, headers


def _phrase(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return ""


async def _write(writer: asyncio.StreamWriter, response: Response) -> None:
    size = len(response.body) if response.stream is None else response.length
    head = "\r\n".join(
        [
            f"HTTP/1.1 {response.status} {_phrase(response.status)}",
            f"Content-Type: {response.content_type}",
            *(f"{name}: {value}" for name, value in response.headers),
            f"Content-Length: {size}",
            "Connection: close",
            "",
            "",
        ]
    )
    writer.write(head.encode("latin-1") + response.body)
    await writer.drain()
    if response.stream is None:
        return
    try:
        async for piece in response.stream:
            writer.write(piece)
            await writer.drain()
    except ConnectionError:
        pass  # the client went away; the socket closes below
    except Exception:
        log.exception("a streamed body stopped early")
