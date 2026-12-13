"""A simulated TR205 pen: speaks the wire contract from the pen's side.

Mirrors pen-daemon/src/transport.rs (discovery, connect, newline-delimited
JSON) and main.rs (hello, push to talk). `spoken()` is what a person at the
pen would hear.

Run alone with: python -m sim.pen_sim --discover --say "现在几点"
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
from collections.abc import Callable
from typing import Any

from pen_hub.contracts import wand
from pen_hub.contracts.wand import (
    DISCOVERY_MAGIC,
    DISCOVERY_REPLY_MAGIC,
    HostWireMessage,
    Unknown,
    WandMode,
    parse_host_line,
)

WAV_HEADER_BYTES = 44


class _Probe(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.first: asyncio.Future[tuple[bytes, tuple[str, int]]] = (
            asyncio.get_running_loop().create_future()
        )

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if not self.first.done():
            self.first.set_result((data, addr))


class PenSim:
    def __init__(
        self,
        *,
        device: str = "TR205-sim",
        battery: int = 80,
        charging: bool = False,
        volume: int = 80,
        bt_mac: str = "",
        mode: WandMode = "code_input",
    ) -> None:
        self.device = device
        self.battery = battery
        self.charging = charging
        self.volume = volume
        self.bt_mac = bt_mac
        self.mode = mode
        self.received: list[HostWireMessage | Unknown] = []
        self._cursor = 0
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._read_task: asyncio.Task[None] | None = None

    async def discover(
        self, addr: str = "127.0.0.1", port: int = wand.DISCOVERY_UDP_PORT, timeout: float = 0.45
    ) -> tuple[str, int] | None:
        """Send the discovery datagram the pen sends (transport.rs:271-273), read one reply.

        Returns the TCP host and port to connect to, or None when no valid reply arrives.
        The real pen broadcasts; tests pass a unicast address so they never touch a real host.
        """
        loop = asyncio.get_running_loop()
        probe = _Probe()
        transport, _ = await loop.create_datagram_endpoint(lambda: probe, remote_addr=(addr, port))
        try:
            transport.sendto(json.dumps({"magic": DISCOVERY_MAGIC}).encode())
            data, peer = await asyncio.wait_for(probe.first, timeout)
        except TimeoutError:
            return None
        finally:
            transport.close()
        try:
            reply = json.loads(data)
            valid = reply.get("magic") == DISCOVERY_REPLY_MAGIC
        except (ValueError, AttributeError):
            valid = False
        if not valid:
            return None
        # transport.rs:307-318 — the port defaults to 8766, the host to the sender's address.
        offered = reply.get("port")
        tcp_port = offered if isinstance(offered, int) and 0 < offered < 65536 else wand.TCP_PORT
        return (reply.get("ip") or peer[0], tcp_port)

    async def connect(self, addr: str, port: int) -> None:
        """Open the TCP session and send hello, as the daemon does on connect (main.rs:831-843)."""
        self._reader, self._writer = await asyncio.open_connection(addr, port)
        self._read_task = asyncio.create_task(self._read_loop())
        self._send(
            {
                "type": "hello",
                "device": self.device,
                "transport": "wifi",
                "battery": self.battery,
                "charging": self.charging,
                "volume": self.volume,
                "mode": self.mode,
                "bt_mac": self.bt_mac,
            }
        )

    async def say(self, wav: bytes, *, mode: WandMode | None = None) -> None:
        """Hold a volume key, record `wav`, release (main.rs:1772-1801).

        A recording under 160 ms of PCM is dropped on the pen and never sent (audio.rs:15).
        """
        self.mode = mode or self.mode
        self._send({"type": "ptt_start", "mode": self.mode})
        if len(wav) - WAV_HEADER_BYTES >= wand.MIN_PCM_BYTES:
            self._send(
                {
                    "type": "ptt_audio",
                    "mode": self.mode,
                    "format": wand.PTT_AUDIO_FORMAT,
                    "audio_b64": base64.b64encode(wav).decode("ascii"),
                }
            )

    def spoken(self) -> list[str]:
        """Every piece of text the hub asked the pen to say."""
        texts = []
        for message in self.received:
            if isinstance(message, wand.TtsSpeak):
                texts.append(message.text)
            elif isinstance(message, wand.State) and message.speak:
                texts.append(message.speak)
        return texts

    def unknown(self) -> list[Unknown]:
        """Lines the hub sent that fall outside the contract."""
        return [m for m in self.received if isinstance(m, Unknown)]

    async def wait_for(
        self,
        predicate: Callable[[HostWireMessage | Unknown], bool],
        timeout: float = 5.0,
    ) -> HostWireMessage | Unknown:
        """Return the first message after the last one returned that satisfies `predicate`."""

        async def poll() -> HostWireMessage | Unknown:
            while True:
                for i in range(self._cursor, len(self.received)):
                    if predicate(self.received[i]):
                        self._cursor = i + 1
                        return self.received[i]
                await asyncio.sleep(0.01)

        return await asyncio.wait_for(poll(), timeout)

    async def eventually(self, condition: Callable[[], bool], timeout: float = 5.0) -> None:
        """Block until `condition` holds, or raise TimeoutError."""

        async def poll() -> None:
            while not condition():
                await asyncio.sleep(0.01)

        await asyncio.wait_for(poll(), timeout)

    async def close(self) -> None:
        read_task, self._read_task, writer, self._writer = self._read_task, None, self._writer, None
        if read_task is not None:
            read_task.cancel()
            await asyncio.gather(read_task, return_exceptions=True)
        if writer is not None:
            writer.close()
            await writer.wait_closed()

    def send_raw(self, data: bytes) -> None:
        """Put bytes on the wire as they are, to test how the hub handles the malformed."""
        assert self._writer is not None, "call connect() first"
        self._writer.write(data)

    def _send(self, message: dict[str, Any]) -> None:
        assert self._writer is not None, "call connect() first"
        # transport.rs:67-71 — one JSON object per line.
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        self._writer.write(line.encode() + b"\n")

    async def _read_loop(self) -> None:
        assert self._reader is not None
        try:
            while line := await self._reader.readline():
                self.received.append(parse_host_line(line))
        except (asyncio.CancelledError, ConnectionError):
            return


async def _drive(args: argparse.Namespace) -> None:
    from sim.fake_asr import wav_for

    pen = PenSim()
    target: tuple[str, int] | None = (args.addr, args.tcp_port)
    if args.discover:
        target = await pen.discover(args.addr, args.udp_port, timeout=args.timeout)
        if target is None:
            print("no host answered discovery")
            return
    print(f"connecting to {target[0]}:{target[1]}")
    await pen.connect(*target)
    await asyncio.sleep(args.hello_wait)
    await pen.say(wav_for(args.say), mode=args.mode)
    try:
        await pen.eventually(lambda: bool(pen.spoken()), timeout=args.wait)
    except TimeoutError:
        print(f"nothing spoken within {args.wait}s")
    for text in pen.spoken():
        print(f"pen heard: {text}")
    for message in pen.unknown():
        print(f"outside the contract: {message}")
    await pen.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Drive a hub the way the pen does")
    parser.add_argument("--addr", default="127.0.0.1", help="unicast; the real pen broadcasts")
    parser.add_argument("--tcp-port", type=int, default=wand.TCP_PORT)
    parser.add_argument("--udp-port", type=int, default=wand.DISCOVERY_UDP_PORT)
    parser.add_argument(
        "--discover", action="store_true", help="find the TCP port by UDP discovery"
    )
    parser.add_argument("--say", default="你好")
    parser.add_argument("--mode", choices=("code_input", "agent_chat"), default="agent_chat")
    parser.add_argument("--hello-wait", type=float, default=0.5)
    parser.add_argument("--wait", type=float, default=10.0, help="seconds to wait for speech")
    parser.add_argument("--timeout", type=float, default=0.45, help="discovery timeout")
    asyncio.run(_drive(parser.parse_args()))


if __name__ == "__main__":
    main()
