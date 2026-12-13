"""The rig for the revival gateway's requirement checks.

`async with Gateway(...) as gateway:` starts the vendored app the way
`python -m pen_hub.revival` does, in the test's own event loop, on loopback with
ephemeral ports: HTTP, which is where tr.teemo.cn and test01.iot.sogou.com come
to on the pen, and HTTPS, where api.zhiyin.sogou.com comes to. It stops the app
however the block ends. It has no fixtures, so it needs nothing in a conftest.

The HTTPS listener uses a certificate set made by the gateway's own make_certs.
Its leaf carries 127.0.0.1 (generate_certs.py:58), so a client on this machine
can verify it. The Hermes the gateway asks is sim.fake_hermes, and edge-tts and
faster-whisper are swapped for sim.fake_speech, because the real ones reach the
internet. SenseVoice is local and stays real: a check that hears speech names
the model in asr_model_dir.
"""

from __future__ import annotations

import asyncio
import functools
import json
import socket
import ssl
import sys
import tempfile
from types import SimpleNamespace
from typing import Any

import httpx
import uvicorn
import websockets

from pen_hub import revival
from pen_hub.config import Settings
from sim.fake_hermes import FakeHermes
from sim.fake_speech import FakeEdgeTts, FakeFasterWhisper

# 100 ms of 16 kHz S16 LE, the frame size upstream's own test sends.
CHUNK = 3200

_cert_directory = tempfile.TemporaryDirectory(prefix="pen_hub_certs_")


@functools.cache
def _certs() -> dict[str, Any]:
    """One certificate set for the whole run."""
    saved = revival.settings
    revival.settings = Settings(revival_certs_dir=_cert_directory.name)
    try:
        return revival.make_certs()
    finally:
        revival.settings = saved


class Gateway:
    """One running gateway and everything its checks reach.

    The keyword arguments override the settings. `hermes` is the fake Hermes the
    gateway asks, `speech` holds the two fake speech libraries, `http` and
    `https` are clients for the pen's two hosts, and `ask`, `translate`,
    `speak` and `hear` make the pen's four calls. `real_whisper` leaves
    faster-whisper as it is, for a check that has the model in its cache.
    """

    def __init__(self, *, real_whisper: bool = False, **overrides: object) -> None:
        self.hermes = FakeHermes()
        self._real_whisper = real_whisper
        self.speech = SimpleNamespace(edge=FakeEdgeTts(), whisper=FakeFasterWhisper())
        defaults: dict[str, object] = {
            "hermes_base_url": self.hermes.base_url,
            "hermes_api_key": self.hermes.api_key,
            "hermes_model": self.hermes.model,
            # The model loads only in a check that hears speech.
            "asr_model_dir": "no-such-directory",
            "turn_budget_s": 5.0,
        }
        self.settings = Settings(**{**defaults, **overrides})
        self.state: Any = None
        self._servers: list[uvicorn.Server] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._clients: list[httpx.AsyncClient] = []

    async def __aenter__(self) -> Gateway:
        self._saved = (
            revival.settings,
            sys.modules.get("edge_tts"),
            sys.modules.get("faster_whisper"),
        )
        revival.settings = self.settings
        sys.modules["edge_tts"] = self.speech.edge
        if not self._real_whisper:
            sys.modules["faster_whisper"] = self.speech.whisper
        self.hermes.start()
        try:
            await self._listen(_certs())
        except BaseException:
            await self._undo()
            raise
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self._undo()

    async def _listen(self, certs: dict[str, Any]) -> None:
        self.state = revival.upstream.RevivalState()
        app = revival.upstream.create_revival_app(self.state)
        plain = {"host": "127.0.0.1", "port": 0, "log_level": "warning"}
        self.tls = ssl.create_default_context(cafile=certs["ca_pem"])
        listeners = [
            uvicorn.Config(app, **plain),
            uvicorn.Config(
                app, **plain, ssl_certfile=certs["server_cert"], ssl_keyfile=certs["server_key"]
            ),
        ]
        for config in listeners:
            server = uvicorn.Server(config)
            self._servers.append(server)
            self._tasks.append(asyncio.create_task(server.serve()))
        async with asyncio.timeout(20):
            while not all(server.started for server in self._servers):
                await asyncio.sleep(0.05)

        http_port, https_port = (bound_port(server) for server in self._servers)
        self.http = self._client(f"http://127.0.0.1:{http_port}")
        self.https = self._client(f"https://127.0.0.1:{https_port}", verify=self.tls)
        self.wss_url = f"wss://127.0.0.1:{https_port}/wss/asr/v1/streaming_recognize"

    async def _undo(self) -> None:
        for client in self._clients:
            await client.aclose()
        for server in self._servers:
            server.should_exit = True
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self.hermes.stop()
        revival.settings, edge, whisper = self._saved
        sys.modules.pop("edge_tts", None)
        sys.modules.pop("faster_whisper", None)
        if edge is not None:
            sys.modules["edge_tts"] = edge
        if whisper is not None:
            sys.modules["faster_whisper"] = whisper

    def _client(self, base_url: str, **options: Any) -> httpx.AsyncClient:
        client = httpx.AsyncClient(base_url=base_url, trust_env=False, timeout=60, **options)
        self._clients.append(client)
        return client

    async def ask(self, question: str, how: str = "query") -> dict[str, Any]:
        """问百科, in one of the three ways /api/little/timo/qa takes a question
        (PROTOCOL_REPORT.md section 4.4). Returns the `data` object."""
        headers = {"Host": "tr.teemo.cn"}
        route = "/api/little/timo/qa"
        if how == "query":
            response = await self.http.get(route, params={"query_text": question}, headers=headers)
        elif how == "form":
            response = await self.http.post(route, data={"query_text": question}, headers=headers)
        else:
            response = await self.http.post(route, json={"query_text": question}, headers=headers)
        assert response.status_code == 200, response.text
        envelope = response.json()
        assert envelope["code"] == 200
        return envelope["data"]

    async def translate(self, text: str, source: str, target: str) -> str:
        """对话翻译, as the stock app posts it (PROTOCOL_REPORT.md section 4.5)."""
        response = await self.https.post(
            "/apis/mt/v1/translate_text",
            json={
                "config": {"source_language_code": source, "target_language_code": target},
                "text": text,
            },
            headers={"Host": "api.zhiyin.sogou.com"},
        )
        assert response.status_code == 200, response.text
        return response.json()["translated_text"]

    async def speak(self, text: str, language_code: str) -> bytes:
        """在线语音合成, as the stock app posts it (PROTOCOL_REPORT.md section 4.6)."""
        response = await self.https.post(
            "/apis/tts/v1/synthesize",
            json={
                "config": {
                    "audio_config": {"audio_encoding": "MP3", "speaking_rate": 1.0},
                    "voice_config": {"language_code": language_code, "speaker": "female"},
                },
                "input": {"text": text},
            },
            headers={"Host": "api.zhiyin.sogou.com"},
        )
        assert response.status_code == 200, response.text
        return response.content

    async def hear(self, pcm: bytes, language_code: str, *, tap_to_ask: bool = False) -> str:
        """Send one clip to the streaming endpoint over TLS and return the final
        transcript. Hold to talk sends `"{}"` when the key is released. Tap to
        ask (`single_utterance`) says nothing and waits for the server to hear
        the pause (PROTOCOL_REPORT.md section 4.3)."""
        config = {
            "encoding": "LINEAR16",
            "sample_rate_hertz": 16000,
            "language_code": language_code,
        }
        async with (
            asyncio.timeout(30),
            websockets.connect(self.wss_url, ssl=self.tls, proxy=None) as ws,
        ):
            await ws.send(
                json.dumps(
                    {"config": config, "single_utterance": tap_to_ask, "interim_results": True}
                )
            )
            frames = pcm + (bytes(32000) if tap_to_ask else b"")
            for at in range(0, len(frames), CHUNK):
                await ws.send(frames[at : at + CHUNK])
            if not tap_to_ask:
                await ws.send("{}")
            final = ""
            async for message in ws:
                if isinstance(message, bytes):
                    continue
                frame = json.loads(message)
                if frame.get("results") and frame["results"][0].get("is_final"):
                    final = frame["results"][0]["alternatives"][0]["transcript"]
                if frame.get("speech_event_type") == "END_OF_SINGLE_UTTERANCE":
                    break
            return final


def bound_port(server: uvicorn.Server) -> int:
    return server.servers[0].sockets[0].getsockname()[1]


def closed_port() -> int:
    """A port nothing listens on: bind, read the number, let it go."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])
