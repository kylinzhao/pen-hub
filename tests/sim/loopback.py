"""The smallest host that satisfies the simulated pen: it says back what it heard.

It exists only to show that the simulator and the fakes can pass a good host
and fail a bad one. It is not the hub and must not grow features.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from pen_hub.contracts import wand
from pen_hub.contracts.wand import DISCOVERY_MAGIC, DISCOVERY_REPLY_MAGIC, parse_pen_line
from sim.fake_asr import FakeASR


class _Discovery(asyncio.DatagramProtocol):
    def __init__(self, host: LoopbackHost) -> None:
        self.host = host
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if DISCOVERY_MAGIC not in data.decode(errors="replace"):
            return
        assert self.transport is not None
        reply = self.host.discovery_reply or {
            "magic": DISCOVERY_REPLY_MAGIC,
            "port": self.host.tcp_port,
        }
        self.transport.sendto(json.dumps(reply).encode(), addr)


class LoopbackHost:
    def __init__(self, *, discovery_reply: dict[str, Any] | None = None) -> None:
        self.discovery_reply = discovery_reply
        self.asr = FakeASR()
        self.lines: list[str] = []
        self.cheat = False  # send a line outside the contract, to prove the simulator notices
        self._udp: asyncio.DatagramTransport | None = None
        self._tcp: asyncio.AbstractServer | None = None

    @property
    def tcp_port(self) -> int:
        assert self._tcp is not None
        return self._tcp.sockets[0].getsockname()[1]

    @property
    def udp_port(self) -> int:
        assert self._udp is not None
        return self._udp.get_extra_info("sockname")[1]

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self._udp, _ = await loop.create_datagram_endpoint(
            lambda: _Discovery(self), local_addr=("127.0.0.1", 0)
        )
        self._tcp = await asyncio.start_server(self._serve, "127.0.0.1", 0)

    async def stop(self) -> None:
        assert self._tcp is not None and self._udp is not None
        self._tcp.close()
        await self._tcp.wait_closed()
        self._udp.close()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        async def say(message: wand.HostMessage) -> None:
            writer.write(message.to_line().encode())

        try:
            while raw := await reader.readline():
                self.lines.append(raw.decode())
                message = parse_pen_line(raw)
                if isinstance(message, wand.Hello):
                    await say(wand.State(model="loopback"))
                    await say(
                        wand.KeyBindings(
                            default_mode={
                                "vol_up": "ptt_code_input",
                                "vol_down": "ptt_agent_chat",
                                "power": "",
                            }
                        )
                    )
                elif isinstance(message, wand.PttAudio):
                    await say(wand.TtsSpeak(text=await self.asr.transcribe(message.wav)))
                elif self.cheat:
                    writer.write(b'{"type":"shout","text":"outside the contract"}\n')
        except ConnectionError:
            pass
        finally:
            writer.close()
