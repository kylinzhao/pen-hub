"""UDP discovery: the pen broadcasts, the hub answers with its TCP port.

transport.rs:271-318 — one datagram `{"magic":"VIBEWAND_DISCOVER"}` to port
8767; the host answers `{"magic":"VIBEWAND_HOST","port":<tcp>}` from the same
socket, so `ip` can stay absent and the pen uses the sender's address.
"""

from __future__ import annotations

import asyncio
import json
from typing import cast

from pen_hub.contracts.wand import DISCOVERY_MAGIC, DISCOVERY_REPLY_MAGIC


class DiscoveryResponder(asyncio.DatagramProtocol):
    """Replies to every well-formed discovery datagram with the hub's TCP port."""

    def __init__(self, tcp_port: int) -> None:
        self._tcp_port = tcp_port
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self._transport = cast(asyncio.DatagramTransport, transport)

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self._transport is None or not _is_discovery(data):
            return
        reply = {"magic": DISCOVERY_REPLY_MAGIC, "port": self._tcp_port}
        self._transport.sendto(json.dumps(reply).encode("utf-8"), addr)


def _is_discovery(data: bytes) -> bool:
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(payload, dict) and payload.get("magic") == DISCOVERY_MAGIC
